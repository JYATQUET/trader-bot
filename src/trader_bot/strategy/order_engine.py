"""PENDING → OPEN_RISK | CANCELLED transition (Phase 3b module 6).

Implements the rule-1/1 evaluation that runs at the open of the first
trading day following a Friday signal. The module is **pure**:

* No I/O, no logging, no global state.
* Deterministic single-shot evaluation per :class:`PendingOrder` —
  the runner orchestrates the per-position loop (ORD-Q1).
* All events are returned inside :class:`OrderEvaluationResult.events`
  for downstream serialisation by ``trade_log`` (module 8).

Locked decisions (cf. ``docs/brief_order_engine.md`` §2):

* ORD-Q1 — Single-evaluation API.
* ORD-Q2 — No slot/exposure check (portfolio_engine boundary).
* ORD-Q4 — ``stop_initial`` is consumed verbatim (no shift).
* ORD-Q5 — ``qty_initial`` is recomputed at execution with the actual
  R (preserves the 1R risk budget when there is a gap up).
* ORD-Q9 — ``bar.open <= entry_max`` is **inclusive** (cancels only
  on strict ``>``).
* ORD-Q10 — Single-shot, no retry, no holiday handling (caller's job).

The brief was authored against the abstract spec; two naming
adjustments were applied during implementation per the owner's
arbitrage:

* :class:`TradeContext` fields are ``target_r1`` / ``target_r2``
  (already shipped in modules 1-5), not ``r1`` / ``r2``.
* :class:`StateMachineEvent` has no ``date`` attribute — the bar date
  goes inside the payload under the ``ohlcv_date`` key (modules 1-5
  convention).
"""

from __future__ import annotations

import math
from datetime import date

from .state_machine import create_initial_state
from .types import (
    CancellationReason,
    DailyBar,
    OrderEvaluationResult,
    PendingOrder,
    StateMachineEvent,
    TradeContext,
)


def evaluate_pending_order(
    order: PendingOrder,
    bar: DailyBar,
    today: date,
) -> OrderEvaluationResult:
    """Evaluate a Friday-frozen ``PendingOrder`` at the next-day open.

    Applies the 1/1 rule (formation source: Sizer_le_R...): if
    ``bar.open <= order.entry_max`` the order is filled at
    ``bar.open``; otherwise it is cancelled with reason
    ``CANCELLED_GAP``. Five guard-rails are evaluated in order and
    short-circuit on the first hit:

    1. ``entry_max`` is NaN → ``CANCELLED_INVALID_ENTRY_MAX``
       (LEV.5 / LEV.6 propagation).
    2. ``bar.open`` is NaN or ``None`` → ``CANCELLED_NO_DATA``.
    3. ``bar.open > entry_max`` → ``CANCELLED_GAP`` (ORD-Q9 inclusive
       on the success branch).
    4. ``r_initial = entry_price - stop_initial <= 0`` →
       ``CANCELLED_INVALID_R`` (theoretically unreachable when filters
       upstream are correct; kept as a defensive guard).
    5. ``qty_initial = floor(risk_budget_eur / (R * fx)) <= 0`` →
       ``CANCELLED_QTY_ZERO``.

    On success, :func:`create_initial_state` (module 4) is reused so
    the ``OPEN_RISK`` invariants remain in a single source of truth.

    Args:
        order: Friday-close-frozen pending order.
        bar: Daily bar at ``today`` (typically next-day open).
        today: Evaluation date (caller-supplied — the runner is
            responsible for skipping non-trading days; ORD-Q10).

    Returns:
        :class:`OrderEvaluationResult` carrying the outcome, the
        original order, exactly one event, and the trade context +
        initial state (EXECUTED) or the cancellation reason +
        cancellation date (CANCELLED).
    """
    # 1. entry_max validity (LEV.5 / LEV.6 — NaN propagates here).
    if math.isnan(order.entry_max):
        return _cancel(
            order,
            today,
            "CANCELLED_INVALID_ENTRY_MAX",
            attempted_open=None,
        )

    # 2. bar.open availability (None or NaN ⇒ no evaluation possible).
    if bar.open is None or math.isnan(bar.open):
        return _cancel(
            order,
            today,
            "CANCELLED_NO_DATA",
            attempted_open=None,
        )

    # 3. Rule 1/1 — gap above entry_max cancels (ORD-Q9 inclusive on <=).
    if bar.open > order.entry_max:
        return _cancel(
            order,
            today,
            "CANCELLED_GAP",
            attempted_open=bar.open,
        )

    # 4. R_initial computed at the actual fill price (ORD-Q5).
    entry_price = bar.open
    r_initial = entry_price - order.stop_initial
    if r_initial <= 0:
        return _cancel(
            order,
            today,
            "CANCELLED_INVALID_R",
            attempted_open=bar.open,
        )

    # 5. Position sizing in EUR (1R budget, ORD-Q5).
    r_eur = r_initial * order.fx_rate_usd_per_eur
    # int() truncates toward 0 — equivalent to floor for r_eur > 0.
    qty_initial = int(order.risk_budget_eur / r_eur)
    if qty_initial <= 0:
        return _cancel(
            order,
            today,
            "CANCELLED_QTY_ZERO",
            attempted_open=bar.open,
        )

    # 6. TradeContext frozen (INV-1).
    target_r1 = entry_price + r_initial
    target_r2 = entry_price + 2.0 * r_initial
    ctx = TradeContext(
        ticker=order.ticker,
        entry_date=today,
        entry_price=entry_price,
        stop_initial=order.stop_initial,
        r_initial=r_initial,
        qty_initial=qty_initial,
        target_r1=target_r1,
        target_r2=target_r2,
    )

    # 7. Initial state via the module-4 factory (SSOT for OPEN_RISK).
    initial_state = create_initial_state(ctx)

    # 8. ORDER_EXECUTED event.
    event = StateMachineEvent(
        event_type="ORDER_EXECUTED",
        payload={
            "ohlcv_date": today,
            "ticker": order.ticker,
            "entry_price": entry_price,
            "stop_initial": order.stop_initial,
            "r_initial": r_initial,
            "qty_initial": qty_initial,
            "target_r1": target_r1,
            "target_r2": target_r2,
            "fx_rate_usd_per_eur": order.fx_rate_usd_per_eur,
            "risk_budget_eur": order.risk_budget_eur,
        },
    )

    return OrderEvaluationResult(
        outcome="EXECUTED",
        order=order,
        events=(event,),
        trade_context=ctx,
        initial_state=initial_state,
        cancellation_reason=None,
        cancellation_date=None,
    )


def _cancel(
    order: PendingOrder,
    today: date,
    reason: CancellationReason,
    attempted_open: float | None,
) -> OrderEvaluationResult:
    """Build an ``OrderEvaluationResult`` for the CANCELLED branch."""
    event = StateMachineEvent(
        event_type="ORDER_CANCELLED",
        payload={
            "ohlcv_date": today,
            "ticker": order.ticker,
            "reason": reason,
            "attempted_open": attempted_open,
            "entry_max": order.entry_max,  # may be NaN — kept as-is.
        },
    )
    return OrderEvaluationResult(
        outcome="CANCELLED",
        order=order,
        events=(event,),
        trade_context=None,
        initial_state=None,
        cancellation_reason=reason,
        cancellation_date=today,
    )


__all__ = ["evaluate_pending_order"]
