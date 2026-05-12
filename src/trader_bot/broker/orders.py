"""Business-logic broker layer — Phase 4 module 16.

Per ``docs/briefs/brief_broker_orders_v1_0.md`` v1.0 (Round 2 verdict
READY ✅ + 3 implementation notes acquittées sans lock).

This module is **stateless pure compute**. It converts a Friday-frozen
:class:`PendingOrder` (strategy Phase 3a) into a bracket of ib_insync
orders ready to be placed by ``IBPaperClient.place_order`` (module 15)
and persisted by ``PersistenceStore.upsert_order`` (module 18) — both
calls living in the module 19 orchestrator. The module 16 surface :

* :class:`OrderBuildError` — raised on any conversion failure
  (caller maps to ``CancellationReason`` via the orchestrator —
  ORD-Q10 §6 lock).
* :class:`OrderLeg` — one leg of the bracket (contract + order +
  metadata).
* :class:`IBBracketRequest` — the full bracket (entry + stop +
  target_r1 + target_r2 + shared OCA group).
* :func:`adjusted_to_raw_price` — undo split adjustment for IB
  placement (CLAUDE.md décision 7 immuable).
* :func:`compute_quantity_for_budget` — share count from EUR risk
  budget x FX / R-per-share.
* :func:`build_ib_bracket` — orchestrator of the above.

OCA semantic per Strategist lock §ORD-Q3 + grep #4-bis :
``ocaGroup="OCA-{trade_id}"`` + ``ocaType=1`` (Cancel With Block —
strictest mode) on stop / R1 / R2. Entry standalone (ocaGroup="").

FAIL-CLOSED contract : every required price / FX / qty path that
cannot be resolved → :class:`OrderBuildError`. No partial placement.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from ib_insync import Contract, LimitOrder, Order, Stock, StopOrder

from trader_bot.strategy.types import PendingOrder, SplitEvent
from trader_bot.utils.logging import logger

# ---------------------------------------------------------------------------
# Module-level constants (Strategist ORD-Q7 lock — EPS = 0.001).
# ---------------------------------------------------------------------------
ENTRY_PIVOT_OFFSET_EPS: float = 0.001
"""Fallback offset when ``PendingOrder.entry_max`` is NaN (LEV.5/LEV.6).

``entry_limit = pivot * (1 + ENTRY_PIVOT_OFFSET_EPS)``. 0.1 % above
pivot is a conservative tilt aligning with the SHL-US v1.1 spirit."""

OCA_TYPE_CANCEL_WITH_BLOCK: int = 1
"""IB OCA semantic 1 = Cancel With Block (strictest — full
cancellation of remaining legs when any leg fills). Verified Round 2
grep #4-bis on ``ib_insync/order.py:32-33``."""

# ---------------------------------------------------------------------------
# Public types.
# ---------------------------------------------------------------------------
OrderLegKind = Literal["LMT_ENTRY", "STP_LOSS", "LMT_R1", "LMT_R2"]
"""4 leg kinds for an SHL-US v1.1 bracket. MKT_EXIT (``orders_ledger.
order_type`` 5th value) is reserved for module 19 forced-exits."""


class OrderBuildError(RuntimeError):
    """Raised when a :class:`PendingOrder` cannot be converted into an
    IB bracket.

    Caller (module 19 orchestrator) maps the failure to a
    ``CancellationReason`` (ORD-Q10 §6 lock) :

    * ``"qty_zero"`` → ``CANCELLED_QTY_ZERO``
    * ``"invalid_pivot"`` → ``CANCELLED_INVALID_R`` (pivot=0 makes R
      uncomputable)
    * ``"invalid_r"`` → ``CANCELLED_INVALID_R``
    * ``"invalid_fx"`` → ``CANCELLED_NO_DATA`` (FX missing/zero)
    * ``"missing_split"`` → ``CANCELLED_NO_DATA``
    """


@dataclass(frozen=True, slots=True)
class OrderLeg:
    """One leg of a bracket — built but not yet placed."""

    kind: OrderLegKind
    contract: Contract
    order: Order
    client_order_id: str
    quantity: int
    limit_price: float | None
    stop_price: float | None
    leg_oca_group: str


@dataclass(frozen=True, slots=True)
class IBBracketRequest:
    """A complete bracket ready to place : entry + stop + R1 + R2."""

    trade_id: str
    ticker: str
    entry: OrderLeg
    stop: OrderLeg
    target_r1: OrderLeg
    target_r2: OrderLeg
    oca_group: str


# ---------------------------------------------------------------------------
# Public pure helpers.
# ---------------------------------------------------------------------------
def adjusted_to_raw_price(
    adjusted_price: float,
    splits_since: tuple[SplitEvent, ...],
) -> float:
    """Reverse the split adjustment to recover the raw market price.

    Per Strategist ORD-Q8 lock : ``SplitEvent.ratio = qty_new /
    qty_old``. For an AAPL 4-for-1 split, ratio = 4. yfinance stores
    adjusted prices that retro-divide pre-split bars by the ratio ;
    IB expects the raw price observed in the market. So we
    **multiply** by the cumulative product of split ratios since
    the price was emitted.

    Args:
        adjusted_price: Price stored in cache (adjusted).
        splits_since: Tuple of ``SplitEvent`` that occurred strictly
            after the price was emitted (typically since
            ``pending.signal_date``).

    Returns:
        Raw (non-adjusted) price suitable for ``LimitOrder.lmtPrice``
        or ``StopOrder.stopPrice``.

    Raises:
        OrderBuildError: If a split has ratio ``<= 0`` (defensive —
            never observed in practice).
    """
    factor = 1.0
    for split in splits_since:
        if split.ratio <= 0:
            msg = (
                f"adjusted_to_raw_price: invalid split ratio "
                f"{split.ratio} on {split.split_date}"
            )
            raise OrderBuildError(msg)
        factor *= float(split.ratio)
    return adjusted_price * factor


def compute_quantity_for_budget(
    *,
    risk_budget_eur: float,
    fx_rate_usd_per_eur: float,
    r_per_share_usd: float,
    lot_size: int = 1,
) -> int:
    """Compute the share count for the given risk budget.

    Formula : ``qty = floor((risk_budget_eur * fx_rate) /
    r_per_share_usd)`` then round down to a multiple of ``lot_size``.

    Args:
        risk_budget_eur: Budget allocated in EUR (B3.5 portfolio).
        fx_rate_usd_per_eur: USD per EUR frozen Friday close
            (Q4 lock).
        r_per_share_usd: ``pivot - stop_initial`` (USD per share).
        lot_size: Minimum quantum (default 1).

    Returns:
        Integer share count (>= 0).

    Raises:
        OrderBuildError: On invalid inputs (FX ≤ 0, r_per_share ≤ 0,
            lot_size ≤ 0). Caller raises ``CANCELLED_QTY_ZERO`` if
            the result is 0.
    """
    if fx_rate_usd_per_eur <= 0:
        msg = (
            f"compute_quantity_for_budget: invalid fx_rate "
            f"{fx_rate_usd_per_eur} (Q4 FAIL-CLOSED)"
        )
        raise OrderBuildError(msg)
    if r_per_share_usd <= 0:
        msg = (
            f"compute_quantity_for_budget: invalid r_per_share_usd "
            f"{r_per_share_usd}"
        )
        raise OrderBuildError(msg)
    if lot_size < 1:
        msg = f"compute_quantity_for_budget: lot_size must be >= 1, got {lot_size}"
        raise OrderBuildError(msg)
    budget_usd = float(risk_budget_eur) * float(fx_rate_usd_per_eur)
    raw_qty = math.floor(budget_usd / float(r_per_share_usd))
    if raw_qty <= 0:
        return 0
    return (raw_qty // lot_size) * lot_size


# ---------------------------------------------------------------------------
# Private helpers.
# ---------------------------------------------------------------------------
def _build_oca_group_id(trade_id: str) -> str:
    """OCA group id (ORD-Q4 lock format ``"OCA-{trade_id}"``)."""
    return f"OCA-{trade_id}"


def _make_client_order_id(trade_id: str, leg: OrderLegKind) -> str:
    """Stable orderRef for idempotency (ORD-Q5 lock)."""
    return f"{trade_id}-{leg}"


def _build_entry_order(qty: int, limit_price: float) -> LimitOrder:
    """LimitOrder BUY entry (standalone — no OCA)."""
    return LimitOrder("BUY", qty, limit_price)


def _build_stop_order(qty: int, stop_price: float, oca_group: str) -> StopOrder:
    """StopOrder SELL stop-loss attached to the OCA group."""
    order = StopOrder("SELL", qty, stop_price)
    order.ocaGroup = oca_group
    order.ocaType = OCA_TYPE_CANCEL_WITH_BLOCK
    return order


def _build_target_order(
    qty: int, limit_price: float, oca_group: str,
) -> LimitOrder:
    """LimitOrder SELL target attached to the OCA group."""
    order = LimitOrder("SELL", qty, limit_price)
    order.ocaGroup = oca_group
    order.ocaType = OCA_TYPE_CANCEL_WITH_BLOCK
    return order


def _resolve_entry_limit(pending: PendingOrder) -> float:
    """Pick the entry LMT price (entry_max if finite, else fallback)."""
    if not math.isnan(pending.entry_max):
        return float(pending.entry_max)
    if pending.pivot <= 0:
        msg = (
            f"_resolve_entry_limit: invalid pivot {pending.pivot} "
            f"for ticker {pending.ticker} (entry_max NaN, no fallback "
            f"available)"
        )
        raise OrderBuildError(msg)
    return float(pending.pivot) * (1.0 + ENTRY_PIVOT_OFFSET_EPS)


# ---------------------------------------------------------------------------
# Public orchestrator.
# ---------------------------------------------------------------------------
def build_ib_bracket(
    pending: PendingOrder,
    *,
    trade_id: str,
    splits_since_signal: tuple[SplitEvent, ...] = (),
    lot_size: int = 1,
) -> IBBracketRequest:
    """Convert a :class:`PendingOrder` into an :class:`IBBracketRequest`.

    Pipeline :

    1. Resolve entry / stop / R1 / R2 **adjusted** prices from
       ``pending`` (entry_max fallback per ORD-Q7).
    2. Convert each to raw via :func:`adjusted_to_raw_price` and the
       provided ``splits_since_signal`` (cumulative product).
    3. Compute share quantity via
       :func:`compute_quantity_for_budget` ; raise
       ``OrderBuildError("qty_zero")`` if ``< 1``.
    4. Split quantity for R1 / R2 : ``r1_qty = qty // 2``,
       ``r2_qty = qty - r1_qty``.
    5. Build the 4 ib_insync orders, stamp ``orderRef`` with the
       client_order_id, attach stop / R1 / R2 to the OCA group
       (``ocaType=1`` Cancel With Block).

    Args:
        pending: Friday-frozen signal (9 fields per
            ``strategy/types.py:470-516``).
        trade_id: UUID generated by caller (module 19) — used for
            ``client_order_id`` and OCA group.
        splits_since_signal: Stock splits between ``pending.signal_date``
            and execution.
        lot_size: Minimum share quantum (default 1, ORD-Q6).

    Returns:
        :class:`IBBracketRequest` ready for module 19 to place +
        persist.

    Raises:
        OrderBuildError: On any failure (invalid pivot / FX / R /
            qty < 1 / split with ratio <= 0).
    """
    if pending.pivot <= 0:
        msg = (
            f"build_ib_bracket: invalid pivot {pending.pivot} for "
            f"ticker {pending.ticker} (must be > 0)"
        )
        raise OrderBuildError(msg)

    # 1. Adjusted prices (pivot-anchored R per SHL-US v1.1 convention).
    r_adjusted = float(pending.pivot) - float(pending.stop_initial)
    if r_adjusted <= 0:
        msg = (
            f"build_ib_bracket: invalid R = pivot - stop_initial = "
            f"{r_adjusted} (must be > 0 for a long bracket)"
        )
        raise OrderBuildError(msg)
    entry_adjusted = _resolve_entry_limit(pending)
    stop_adjusted = float(pending.stop_initial)
    r1_adjusted = float(pending.pivot) + r_adjusted
    r2_adjusted = float(pending.pivot) + 2.0 * r_adjusted

    # 2. Adjusted -> raw (CLAUDE.md décision 7).
    entry_raw = adjusted_to_raw_price(entry_adjusted, splits_since_signal)
    stop_raw = adjusted_to_raw_price(stop_adjusted, splits_since_signal)
    r1_raw = adjusted_to_raw_price(r1_adjusted, splits_since_signal)
    r2_raw = adjusted_to_raw_price(r2_adjusted, splits_since_signal)
    r_raw = adjusted_to_raw_price(r_adjusted, splits_since_signal)

    # 3. Quantity in raw-price USD space.
    qty = compute_quantity_for_budget(
        risk_budget_eur=pending.risk_budget_eur,
        fx_rate_usd_per_eur=pending.fx_rate_usd_per_eur,
        r_per_share_usd=r_raw,
        lot_size=lot_size,
    )
    if qty < 1:
        msg = (
            f"build_ib_bracket: qty=0 after rounding for ticker "
            f"{pending.ticker} (budget={pending.risk_budget_eur} EUR, "
            f"fx={pending.fx_rate_usd_per_eur}, R={r_raw} USD)"
        )
        raise OrderBuildError(msg)

    # 4. Split quantity for R1 / R2 (R1 = half, R2 = remainder).
    r1_qty = qty // 2
    r2_qty = qty - r1_qty
    # If qty == 1, r1_qty=0 — R1 collapses to a zero-qty order which
    # IB rejects. SHL-US v1.1 implicitly requires qty >= 2 to support
    # a half-position scale-out at R1.
    if r1_qty < 1:
        msg = (
            f"build_ib_bracket: qty={qty} too small to split R1/R2 "
            f"(need qty >= 2 for half-position scale-out)"
        )
        raise OrderBuildError(msg)

    # 5. Build legs.
    contract: Contract = Stock(pending.ticker, "SMART", "USD")
    oca_group = _build_oca_group_id(trade_id)

    entry_order = _build_entry_order(qty, entry_raw)
    entry_order.orderRef = _make_client_order_id(trade_id, "LMT_ENTRY")

    stop_order = _build_stop_order(qty, stop_raw, oca_group)
    stop_order.orderRef = _make_client_order_id(trade_id, "STP_LOSS")

    r1_order = _build_target_order(r1_qty, r1_raw, oca_group)
    r1_order.orderRef = _make_client_order_id(trade_id, "LMT_R1")

    r2_order = _build_target_order(r2_qty, r2_raw, oca_group)
    r2_order.orderRef = _make_client_order_id(trade_id, "LMT_R2")

    entry_leg = OrderLeg(
        kind="LMT_ENTRY", contract=contract, order=entry_order,
        client_order_id=entry_order.orderRef, quantity=qty,
        limit_price=entry_raw, stop_price=None, leg_oca_group="",
    )
    stop_leg = OrderLeg(
        kind="STP_LOSS", contract=contract, order=stop_order,
        client_order_id=stop_order.orderRef, quantity=qty,
        limit_price=None, stop_price=stop_raw, leg_oca_group=oca_group,
    )
    r1_leg = OrderLeg(
        kind="LMT_R1", contract=contract, order=r1_order,
        client_order_id=r1_order.orderRef, quantity=r1_qty,
        limit_price=r1_raw, stop_price=None, leg_oca_group=oca_group,
    )
    r2_leg = OrderLeg(
        kind="LMT_R2", contract=contract, order=r2_order,
        client_order_id=r2_order.orderRef, quantity=r2_qty,
        limit_price=r2_raw, stop_price=None, leg_oca_group=oca_group,
    )

    logger.bind(
        event="bracket_built", trade_id=trade_id,
        ticker=pending.ticker, qty=qty, entry=entry_raw,
        stop=stop_raw, r1=r1_raw, r2=r2_raw, oca_group=oca_group,
    ).info(
        "build_ib_bracket trade_id={} ticker={} qty={} entry={:.4f} "
        "stop={:.4f} R1={:.4f} R2={:.4f}",
        trade_id, pending.ticker, qty, entry_raw, stop_raw,
        r1_raw, r2_raw,
    )

    return IBBracketRequest(
        trade_id=trade_id, ticker=pending.ticker,
        entry=entry_leg, stop=stop_leg,
        target_r1=r1_leg, target_r2=r2_leg,
        oca_group=oca_group,
    )


__all__ = [
    "ENTRY_PIVOT_OFFSET_EPS",
    "OCA_TYPE_CANCEL_WITH_BLOCK",
    "IBBracketRequest",
    "OrderBuildError",
    "OrderLeg",
    "OrderLegKind",
    "adjusted_to_raw_price",
    "build_ib_bracket",
    "compute_quantity_for_budget",
]
