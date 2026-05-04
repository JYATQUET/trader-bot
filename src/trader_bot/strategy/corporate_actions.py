"""Corporate-actions evaluator — Phase 3b module 7.

Implements the daily corporate-actions sweep called by the runner
(module 11, future) **before** ``state_machine.update_position_daily``
or ``exit_engine.update_position_daily``. The runner orchestrates the
loop; this module is pure and stateless between calls.

Algorithm (D14 sequence, brief §4.1, locked Round 2):

    Step 1 — detect events at ``today`` (split / dividend in actions slice)
    Step 2 — apply split FIRST → mutates ``state.qty`` only (DEC-B)
    Step 3 — delisting check (priority): no-data ≥ 5 days → forced exit
    Step 4 — earnings avoidance (P0/P1 only, CA-Q9): eve detection or
             FAIL-CLOSED on STALE/UNKNOWN → forced exit
    Step 5 — dividend tracing (no mutation, all phases)
    Step 6 — return

At most ONE forced exit per call — Step 3 and Step 4 short-circuit
return when triggered.

Brief amendments owner-approved during Round implem (Option A — same
discipline as module 6):

* Brief draft used ``ExitAction(reason, price, qty, date)`` but the
  shipped :class:`ExitAction` (modules 4-5) carries
  ``(qty, execution_price, reason)`` — no ``date`` field. The bar
  date lives in ``event.payload["ohlcv_date"]`` (CA-Q18 convention).
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from fractions import Fraction
from typing import Literal

import pandas as pd

from trader_bot.data.earnings import EarningsCalendar, check_earnings_freshness

from .types import (
    Clock,
    CorporateActionResult,
    DailyBar,
    ExitAction,
    Phase,
    StateMachineEvent,
    TradeContext,
    TradeState,
)

DELISTING_THRESHOLD_DAYS: int = 5  # CA-Q12
EARNINGS_FRESHNESS_DAYS: int = 7  # CA-Q8
SPLIT_FRACTION_DENOM_LIMIT: int = 10_000  # CA-Q10
EARNINGS_GATING_PHASES: frozenset[Phase] = frozenset(
    {Phase.OPEN_RISK, Phase.OPEN_HALF_BE}
)  # CA-Q9


def evaluate_corporate_actions(
    ctx: TradeContext,
    state: TradeState,
    today: date,
    bar: DailyBar | None,
    earnings_calendar: EarningsCalendar,
    actions_window: pd.DataFrame,
    consecutive_no_data_days: int,
    last_known_close: float,
    last_known_close_date: date,
    clock: Clock,
) -> CorporateActionResult:
    """Evaluate corporate actions for one open trade at date ``today``.

    Pre-conditions (caller's responsibility — module 11 runner):

    * ``state.phase != Phase.CLOSED``.
    * ``today`` is a trading day per ``clock``.
    * ``actions_window`` is a slice of ``OHLCVBundle.actions`` for the
      ticker (may be empty for ``today`` — no event).
    * ``bar`` may be ``None`` when ``consecutive_no_data_days >= 5``.

    Post-conditions:

    * ``result.new_context is ctx`` (DEC-B identity guarantee).
    * At most one ``exit_action`` populated.
    * Pure: no I/O, no logging, no side effects.

    Args:
        ctx: Open trade's frozen context (INV-1 — never mutated here).
        state: Open trade's current state.
        today: Trading day being evaluated.
        bar: :class:`DailyBar` of ``today`` or ``None`` (delisting).
        earnings_calendar: Run-frozen :class:`EarningsCalendar` from
            ``data.earnings.fetch_earnings_calendar`` (CA-Q15).
        actions_window: ``OHLCVBundle.actions`` slice indexed by date,
            with ``"Stock Splits"`` and ``"Dividends"`` columns
            (CA-Q16).
        consecutive_no_data_days: Counter maintained by the runner —
            number of consecutive trading days without a bar for this
            ticker (P1 from Round 2).
        last_known_close: Most recent close before ``today`` (P2).
        last_known_close_date: Date of ``last_known_close`` (P2).
        clock: :class:`Clock` Protocol — runner-provided trading-day
            calendar (CA-Q17).

    Returns:
        :class:`CorporateActionResult` — see §3.1 of the brief.
    """
    events: list[StateMachineEvent] = []

    # ── Step 1: detect events at `today` ──────────────────────────
    split_ratio = _read_split_ratio(actions_window, today)
    dividend_amt = _read_dividend_amount(actions_window, today)

    # ── Step 2: apply split FIRST (mutates state.qty only — DEC-B) ─
    if split_ratio is not None:
        state, split_event = _apply_split(state, ctx.ticker, split_ratio, today)
        events.append(split_event)

    # ── Step 3: delisting (highest priority) ──────────────────────
    if consecutive_no_data_days >= DELISTING_THRESHOLD_DAYS:
        state, exit_action, delist_event = _forced_exit_delisted(
            ctx,
            state,
            today,
            last_known_close,
            last_known_close_date,
            consecutive_no_data_days,
        )
        events.append(delist_event)
        return CorporateActionResult(
            new_context=ctx,
            new_state=state,
            events=tuple(events),
            exit_action=exit_action,
        )

    # ── Step 4: earnings avoidance (P0/P1 only — CA-Q9) ───────────
    if state.phase in EARNINGS_GATING_PHASES:
        freshness = check_earnings_freshness(
            earnings_calendar,
            ctx.ticker,
            today,
            max_age_days=EARNINGS_FRESHNESS_DAYS,
        )

        if freshness.must_block:
            # FAIL-CLOSED on STALE/UNKNOWN.
            exit_price = bar.close if bar is not None else last_known_close
            state, exit_action, earn_event = _forced_exit_earnings(
                ctx,
                state,
                today,
                exit_price,
                eve_reason="stale_calendar",
                stale_status=freshness.status,
            )
            events.append(earn_event)
            return CorporateActionResult(
                new_context=ctx,
                new_state=state,
                events=tuple(events),
                exit_action=exit_action,
            )

        # Calendar fresh — check the next earnings.
        next_e = earnings_calendar.next_earnings_after(ctx.ticker, today)
        if next_e is not None:
            eve = clock.previous_trading_day(next_e.earnings_date)
            if today == eve:
                exit_price = bar.close if bar is not None else last_known_close
                state, exit_action, earn_event = _forced_exit_earnings(
                    ctx,
                    state,
                    today,
                    exit_price,
                    eve_reason="detected",
                    earnings_date=next_e.earnings_date,
                )
                events.append(earn_event)
                return CorporateActionResult(
                    new_context=ctx,
                    new_state=state,
                    events=tuple(events),
                    exit_action=exit_action,
                )

    # ── Step 5: dividend tracing (no mutation, all phases) ────────
    if dividend_amt is not None:
        events.append(
            StateMachineEvent(
                event_type="DIVIDEND_RECORDED",
                payload={
                    "ohlcv_date": today,
                    "ticker": ctx.ticker,
                    "dividend_per_share": dividend_amt,
                    "qty_at_ex_date": state.qty,
                    "gross_amount_usd": dividend_amt * state.qty,
                },
            )
        )

    # ── Step 6: return without forced exit ────────────────────────
    return CorporateActionResult(
        new_context=ctx,
        new_state=state,
        events=tuple(events),
        exit_action=None,
    )


# ---------------------------------------------------------------------------
# Helpers — event detection
# ---------------------------------------------------------------------------
def _read_split_ratio(actions: pd.DataFrame, day: date) -> float | None:
    """Read ``"Stock Splits"`` on ``day``. Returns ratio if > 0, else ``None``.

    yfinance convention: 4-for-1 → 4.0 ; 1-for-10 reverse → 0.1 ;
    3-for-2 → 1.5 ; no split → 0.0 (or row absent).
    """
    try:
        ratio = float(actions.loc[day, "Stock Splits"])
    except (KeyError, IndexError):
        return None
    if ratio <= 0.0:
        return None
    return ratio


def _read_dividend_amount(actions: pd.DataFrame, day: date) -> float | None:
    """Read ``"Dividends"`` on ``day``. Returns USD/share if > 0, else ``None``."""
    try:
        amt = float(actions.loc[day, "Dividends"])
    except (KeyError, IndexError):
        return None
    if amt <= 0.0:
        return None
    return amt


# ---------------------------------------------------------------------------
# Helpers — split application (DEC-B, CA-Q5, CA-Q10, CA-Q19)
# ---------------------------------------------------------------------------
def _apply_split(
    state: TradeState,
    ticker: str,
    ratio: float,
    day: date,
) -> tuple[TradeState, StateMachineEvent]:
    """Apply a split — mutates ``state.qty`` only.

    DEC-B: :class:`TradeContext` is **never** mutated. Bundle adjusted
    (Q7) handles price/level equivalence by construction at fetch
    time; the only runtime side-effect is the share count.

    CA-Q10 arithmetic: cast through :class:`fractions.Fraction` so
    fractional ratios (e.g. 7-for-3 = 2.333…) are exact. ``int()``
    floors for non-negative numerators (state.qty ≥ 0 always); the
    fractional residue is reported as ``cash_in_lieu_shares`` per
    CA-Q5.

    CA-Q19: ``state.qty == 0`` is defensive — emits an event with
    ``qty_old = qty_new = 0`` and ``cash_in_lieu_shares = 0.0``,
    never raises.
    """
    f_ratio = Fraction(ratio).limit_denominator(SPLIT_FRACTION_DENOM_LIMIT)
    new_qty_frac = Fraction(state.qty) * f_ratio
    new_qty = int(new_qty_frac)
    cash_in_lieu = float(new_qty_frac - new_qty)
    new_state = replace(state, qty=new_qty)
    event = StateMachineEvent(
        event_type="SPLIT_APPLIED",
        payload={
            "ohlcv_date": day,
            "ticker": ticker,
            "ratio": ratio,
            "qty_old": state.qty,
            "qty_new": new_qty,
            "cash_in_lieu_shares": cash_in_lieu,
        },
    )
    return new_state, event


# ---------------------------------------------------------------------------
# Helpers — forced exits
# ---------------------------------------------------------------------------
def _forced_exit_earnings(
    ctx: TradeContext,
    state: TradeState,
    day: date,
    exit_price: float,
    eve_reason: Literal["detected", "stale_calendar"],
    earnings_date: date | None = None,
    stale_status: Literal["STALE", "UNKNOWN"] | None = None,
) -> tuple[TradeState, ExitAction, StateMachineEvent]:
    """Build the forced-exit triple for an eve-of-earnings or FAIL-CLOSED case.

    ``ExitAction`` shape per shipped types (Option A owner): no
    ``date`` field — bar date lives in event payload (``ohlcv_date``,
    CA-Q18).
    """
    qty_exited = state.qty
    phase_at_exit = state.phase.name

    new_state = replace(state, phase=Phase.CLOSED, qty=0)
    exit_action = ExitAction(
        qty=qty_exited,
        execution_price=exit_price,
        reason="FORCED_EARNINGS",
    )
    event = StateMachineEvent(
        event_type="FORCED_EXIT_EARNINGS",
        payload={
            "ohlcv_date": day,
            "ticker": ctx.ticker,
            "exit_price": exit_price,
            "qty_exited": qty_exited,
            "phase_at_exit": phase_at_exit,
            "eve_reason": eve_reason,
            "earnings_date": earnings_date,
            "stale_status": stale_status,
        },
    )
    return new_state, exit_action, event


def _forced_exit_delisted(
    ctx: TradeContext,
    state: TradeState,
    day: date,
    last_close: float,
    last_close_date: date,
    no_data_days: int,
) -> tuple[TradeState, ExitAction, StateMachineEvent]:
    """Build the forced-exit triple after ``no_data_days >= 5`` (CA-Q12)."""
    qty_exited = state.qty
    phase_at_exit = state.phase.name

    new_state = replace(state, phase=Phase.CLOSED, qty=0)
    exit_action = ExitAction(
        qty=qty_exited,
        execution_price=last_close,
        reason="FORCED_DELISTED",
    )
    event = StateMachineEvent(
        event_type="FORCED_EXIT_DELISTED",
        payload={
            "ohlcv_date": day,
            "ticker": ctx.ticker,
            "exit_price": last_close,
            "last_known_close_date": last_close_date,
            "qty_exited": qty_exited,
            "phase_at_exit": phase_at_exit,
            "consecutive_no_data_days": no_data_days,
        },
    )
    return new_state, exit_action, event


__all__ = ["evaluate_corporate_actions"]
