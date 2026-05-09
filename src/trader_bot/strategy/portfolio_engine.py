"""Friday-close portfolio orchestration — Phase 3b module 9.

Implements the weekly portfolio layer called by the runner (module 11,
future) at every Friday close. Three public entry points:

* :func:`build_portfolio_state` — snapshot the portfolio at a given
  evaluation moment.
* :func:`build_pending_orders` — materialise :class:`PendingOrder`
  from raw :class:`Signal` by freezing ``risk_budget_eur`` and
  ``fx_rate_usd_per_eur`` (DEC-A).
* :func:`select_orders` — apply hard limits (max_positions,
  max_exposure, sufficient_capital) and produce a deterministic
  selection.

Per ``docs/briefs/brief_portfolio_engine_v1_0.md`` §1-§4 (POR-Q1..Q16
+ R2-1..R2-8 + DEC-A locked):

* Module **pure**: no I/O, no logging, events tuple in result.
* Decisions are **deterministic** under ``selection_seed`` (INV-P4).
* Capital is **fixed** for the backtest (B3.5, INV-P2) — no
  compounding.
* No eviction (B3.3), no ticker cool-down (B3.4), no FX hedge (B3.6).
* Single-pass sequential iteration (INV-P5) — no re-allocation post
  rejection.

Brief amendments owner-approved during Round 4 pre-code review:

* IDEA-012 closed in this cycle (Cycle 1, commit 4fde0e2): module 6
  events renamed to SCREAMING_SNAKE_CASE. ``StateMachineEventType``
  carries 17 values pre-module-9, +2 (``ORDER_ACCEPTED`` /
  ``ORDER_REJECTED``) → 19 total.
* Surface #2 alpha-1: ``PortfolioConfig`` ADDS to ``StrategyConfig`` ;
  the legacy ``portfolio_rules`` dict is preserved for Phase 5
  placeholders.
"""

from __future__ import annotations

import math
import random
from collections.abc import Mapping
from datetime import date

# Forward declaration — PortfolioConfig lives in strategy.config to keep
# the YAML-backed Pydantic surface centralised. We import it lazily inside
# the public functions to avoid a circular dependency
# (strategy.config → strategy.types is OK, but importing config at module
# scope here would pull in the full strategy YAML loader for free even
# when callers only need the bare functions). Type hints use a string
# alias to keep ruff/mypy happy without a runtime import.
from .config import PortfolioConfig
from .types import (
    AcceptedOrder,
    OpenPositionView,
    PendingOrder,
    PortfolioState,
    RejectionRecord,
    SelectionResult,
    Signal,
    StateMachineEvent,
    TradeContext,
    TradeState,
)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def build_portfolio_state(
    open_trades: tuple[tuple[TradeContext, TradeState], ...],
    last_close_provider: Mapping[str, float],
    fx_rate_usd_per_eur: float,
    valuation_date: date,
    capital_reference_eur: float,
) -> PortfolioState:
    """Construct the :class:`PortfolioState` at a given evaluation moment.

    Args:
        open_trades: Tuple of ``(ctx, state)`` for each currently open
            trade. Trades with ``state.phase == Phase.CLOSED`` MUST be
            filtered upstream (caller responsibility — POR-Q4).
        last_close_provider: Mapping ``ticker → most recent daily close
            in USD``. Must contain an entry for every ticker in
            ``open_trades`` (else :class:`KeyError`).
        fx_rate_usd_per_eur: Current FX rate at ``valuation_date``.
            Asserted ``> 0`` (POR-Q14 upstream guarantee — runner
            FAIL-CLOSED).
        valuation_date: Date of the snapshot (typically Friday).
        capital_reference_eur: Backtest-fixed capital (B3.5, INV-P2).

    Returns:
        :class:`PortfolioState` with ``market_value_eur`` computed for
        each open position.

    Raises:
        ValueError: If ``fx_rate_usd_per_eur <= 0`` or
            ``capital_reference_eur <= 0``.
        KeyError: If a ticker in ``open_trades`` is missing from
            ``last_close_provider``.
    """
    if math.isnan(fx_rate_usd_per_eur) or fx_rate_usd_per_eur <= 0:
        msg = (
            f"fx_rate_usd_per_eur must be > 0 and finite, got {fx_rate_usd_per_eur} "
            f"(runner POR-Q14 FAIL-CLOSED contract)"
        )
        raise ValueError(msg)
    if capital_reference_eur <= 0:
        msg = (
            f"capital_reference_eur must be > 0, got {capital_reference_eur} "
            f"(B3.5, INV-P2 — backtest-fixed reference capital)"
        )
        raise ValueError(msg)

    open_positions = tuple(
        OpenPositionView(
            ticker=ctx.ticker,
            qty=state.qty,
            last_close_usd=last_close_provider[ctx.ticker],
            market_value_eur=(
                state.qty * last_close_provider[ctx.ticker] * fx_rate_usd_per_eur
            ),
        )
        for ctx, state in open_trades
    )

    return PortfolioState(
        capital_reference_eur=capital_reference_eur,
        open_positions=open_positions,
        fx_rate_usd_per_eur=fx_rate_usd_per_eur,
        valuation_date=valuation_date,
    )


def build_pending_orders(
    signals: tuple[Signal, ...],
    portfolio_state: PortfolioState,
    config: PortfolioConfig,
) -> tuple[PendingOrder, ...]:
    """Materialise :class:`PendingOrder` from raw :class:`Signal` (DEC-A).

    The portfolio engine is responsible for setting the 2 fields that
    distinguish :class:`PendingOrder` from :class:`Signal`:

    * ``risk_budget_eur = capital_reference_eur x risk_per_trade_pct / 100``
    * ``fx_rate_usd_per_eur = portfolio_state.fx_rate_usd_per_eur``

    Both are **identical for every signal at a given Friday** (B3.5
    fixed capital, POR-Q6 single FX rate per evaluation moment).

    Args:
        signals: Raw signals from Phase 2 filters (7 fields each).
        portfolio_state: Current state. Provides
            ``fx_rate_usd_per_eur``.
        config: Portfolio configuration. Provides
            ``initial_capital_eur`` and ``risk_per_trade_pct``.

    Returns:
        Tuple of :class:`PendingOrder`, same length and order as
        ``signals`` (no filtering or reordering at this stage —
        :func:`select_orders` handles that).
    """
    risk_budget_eur = (
        config.initial_capital_eur * config.risk_per_trade_pct / 100.0
    )
    fx_rate = portfolio_state.fx_rate_usd_per_eur

    return tuple(
        PendingOrder(
            ticker=s.ticker,
            signal_date=s.signal_date,
            breakout_date=s.breakout_date,
            pivot=s.pivot,
            stop_initial=s.stop_initial,
            entry_max=s.entry_max,
            score=s.score,
            risk_budget_eur=risk_budget_eur,
            fx_rate_usd_per_eur=fx_rate,
        )
        for s in signals
    )


def select_orders(
    pending: tuple[PendingOrder, ...],
    portfolio_state: PortfolioState,
    config: PortfolioConfig,
) -> SelectionResult:
    """Select :class:`PendingOrder` for Monday execution under hard limits.

    Algorithm (per brief §4.3):

    1. Sort ``pending`` by ticker (deterministic input ordering,
       POR-Q11).
    2. Decorate with ``rng.random()`` seeded by
       ``config.selection_seed`` (B3.1).
    3. Sort by ``(-score, rng_value)`` ascending → highest-score first.
    4. Iterate sequentially (INV-P5), applying hard limits in order:

       * ``REJECTED_POSITIONS_LIMIT`` —
         ``len(accepted) >= max_positions - n_open``.
       * ``REJECTED_INSUFFICIENT_CAPITAL`` — ``qty_proposed == 0``.
       * ``REJECTED_EXPOSURE_LIMIT`` —
         ``cumul + signal > max_exposure_pct - exposure_buffer_pct``
         (POR-Q13 strict ``>``).

    5. Emit one ``ORDER_ACCEPTED`` / ``ORDER_REJECTED`` event per
       order with the §3.10 payload schema.

    Pure function. Deterministic given ``(pending, portfolio_state,
    config)``. No I/O, no logging, no side effects.

    Args:
        pending: Materialised :class:`PendingOrder` from
            :func:`build_pending_orders`.
        portfolio_state: Current state. Provides ``n_open_positions``
            and ``total_exposure_pct``.
        config: Portfolio configuration. Provides ``max_positions``,
            ``max_exposure_pct``, ``exposure_buffer_pct``,
            ``selection_seed``.

    Returns:
        :class:`SelectionResult` with ``accepted``, ``rejected``, and
        ``events`` tuples.
    """
    # 1. Trivial case — no signals to evaluate.
    if not pending:
        return SelectionResult(accepted=(), rejected=(), events=())

    # 2. Sort by ticker (POR-Q11 — fix the input order deterministically
    #    BEFORE seeded randomisation, so the rng draws against a stable
    #    ordering whatever the caller iteration order looked like).
    sorted_by_ticker = sorted(pending, key=lambda o: o.ticker)

    # 3. Seeded tie-break (B3.1).
    rng = random.Random(config.selection_seed)
    decorated = [
        (o.score, rng.random(), idx, o)
        for idx, o in enumerate(sorted_by_ticker)
    ]
    # Sort by score descending, then rng value ascending (deterministic
    # under ``selection_seed`` — INV-P4).
    decorated.sort(key=lambda x: (-x[0], x[1]))
    sorted_signals = [d[3] for d in decorated]

    # 4. Setup local accumulators.
    slots_remaining = config.max_positions - portfolio_state.n_open_positions
    effective_max_exposure = (
        config.max_exposure_pct - config.exposure_buffer_pct
    )
    cumulative_exposure_pct = portfolio_state.total_exposure_pct
    fx_rate = portfolio_state.fx_rate_usd_per_eur
    risk_budget_eur = (
        config.initial_capital_eur * config.risk_per_trade_pct / 100.0
    )

    accepted: list[AcceptedOrder] = []
    rejected: list[RejectionRecord] = []
    events: list[StateMachineEvent] = []

    # 5. Sequential iteration (POR-Q12 — `continue`, no early break).
    for rank, order in enumerate(sorted_signals):
        # 5a. POSITIONS_LIMIT.
        if len(accepted) >= slots_remaining:
            rec = RejectionRecord(
                pending_order=order,
                reason="REJECTED_POSITIONS_LIMIT",
                cumulative_exposure_pct_at_eval=cumulative_exposure_pct,
                proposed_qty=0,
            )
            rejected.append(rec)
            events.append(_make_rejected_event(order, rec, portfolio_state))
            continue

        # 5b. Compute theoretical qty (POR-Q3 — R candidat, distinct
        #     from the R réel computed by order_engine on Monday open).
        qty_proposed = _compute_proposed_qty(
            risk_budget_eur=risk_budget_eur,
            r_candidate_usd=order.pivot - order.stop_initial,
            fx_rate=fx_rate,
        )
        if qty_proposed == 0:
            rec = RejectionRecord(
                pending_order=order,
                reason="REJECTED_INSUFFICIENT_CAPITAL",
                cumulative_exposure_pct_at_eval=cumulative_exposure_pct,
                proposed_qty=0,
            )
            rejected.append(rec)
            events.append(_make_rejected_event(order, rec, portfolio_state))
            continue

        # 5c. Compute prospective exposure increment.
        signal_exposure_eur = qty_proposed * order.pivot * fx_rate
        signal_exposure_pct = (
            100.0 * signal_exposure_eur / config.initial_capital_eur
        )

        # 5d. EXPOSURE_LIMIT (POR-Q13 strict ``>`` + buffer).
        if (
            cumulative_exposure_pct + signal_exposure_pct
            > effective_max_exposure
        ):
            rec = RejectionRecord(
                pending_order=order,
                reason="REJECTED_EXPOSURE_LIMIT",
                cumulative_exposure_pct_at_eval=cumulative_exposure_pct,
                proposed_qty=qty_proposed,
            )
            rejected.append(rec)
            events.append(_make_rejected_event(order, rec, portfolio_state))
            continue

        # 5e. All checks passed — accept the order.
        cumulative_exposure_pct += signal_exposure_pct
        acc = AcceptedOrder(
            pending_order=order,
            qty_proposed=qty_proposed,
            estimated_exposure_eur=signal_exposure_eur,
            rank=rank,
        )
        accepted.append(acc)
        events.append(
            _make_accepted_event(acc, cumulative_exposure_pct, portfolio_state)
        )

    return SelectionResult(
        accepted=tuple(accepted),
        rejected=tuple(rejected),
        events=tuple(events),
    )


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------
def _compute_proposed_qty(
    risk_budget_eur: float,
    r_candidate_usd: float,
    fx_rate: float,
) -> int:
    """Compute the theoretical share count for portfolio sizing.

    NOT the executed qty — :func:`order_engine.evaluate_pending_order`
    recomputes the qty at execution time on Monday with the **real**
    fill price (ORD-Q5). The two computations are semantically
    distinct by construction (R candidat = ``pivot - stop_initial``
    vs R réel = ``bar.open - stop_initial``). Documented duplication
    per POR-Q3 / brief §5.2.

    Returns ``0`` defensively when ``r_candidate_usd <= 0`` (should
    not happen for filtered signals — guards against pathological
    :class:`PendingOrder`).
    """
    if r_candidate_usd <= 0:
        return 0
    r_eur = r_candidate_usd * fx_rate
    # ``int()`` truncates toward 0 — equivalent to floor for r_eur > 0.
    return int(risk_budget_eur / r_eur)


def _make_accepted_event(
    accepted: AcceptedOrder,
    cumulative_exposure_pct_after: float,
    state: PortfolioState,
) -> StateMachineEvent:
    """Build the ``ORDER_ACCEPTED`` event with the §3.10 payload schema."""
    return StateMachineEvent(
        event_type="ORDER_ACCEPTED",
        payload={
            "ohlcv_date": state.valuation_date,
            "ticker": accepted.pending_order.ticker,
            "signal_date": accepted.pending_order.signal_date,
            "score": accepted.pending_order.score,
            "qty_proposed": accepted.qty_proposed,
            "estimated_exposure_eur": accepted.estimated_exposure_eur,
            "rank": accepted.rank,
            "cumulative_exposure_pct_after": cumulative_exposure_pct_after,
        },
    )


def _make_rejected_event(
    order: PendingOrder,
    rec: RejectionRecord,
    state: PortfolioState,
) -> StateMachineEvent:
    """Build the ``ORDER_REJECTED`` event with the §3.10 payload schema."""
    return StateMachineEvent(
        event_type="ORDER_REJECTED",
        payload={
            "ohlcv_date": state.valuation_date,
            "ticker": order.ticker,
            "signal_date": order.signal_date,
            "score": order.score,
            "reason": rec.reason,
            "cumulative_exposure_pct_at_eval": rec.cumulative_exposure_pct_at_eval,
            "proposed_qty": rec.proposed_qty,
        },
    )


__all__ = ["build_pending_orders", "build_portfolio_state", "select_orders"]
