"""Tests for ``strategy.corporate_actions`` (Phase 3b module 7).

Plan covers the 34 cases from ``docs/briefs/brief_corporate_actions.md``
§6.3 organised in 6 categories + 1 integration test, plus structural
bonus regressors (frozen+slots, identity DEC-B over a long loop).

Naming arbitrages applied (per owner DEC, Round implem):

* Brief draft used ``ExitAction(reason, price, qty, date)`` — actual
  shipped type carries ``(qty, execution_price, reason)`` (modules 1-5).
  No ``date`` attribute — bar date lives in
  ``event.payload["ohlcv_date"]`` (CA-Q18).
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError, replace
from datetime import UTC, date, datetime, timedelta

import pandas as pd
import pytest

from trader_bot.data.earnings import EarningsCalendar, EarningsEntry
from trader_bot.strategy.corporate_actions import evaluate_corporate_actions
from trader_bot.strategy.state_machine import update_position_daily
from trader_bot.strategy.types import (
    Clock,
    CorporateActionResult,
    DailyBar,
    Phase,
    TradeContext,
    TradeState,
)


# ---------------------------------------------------------------------------
# Factories
# ---------------------------------------------------------------------------
def make_trade_context(
    *,
    ticker: str = "AAPL",
    entry_price: float = 100.0,
    stop_initial: float = 90.0,
    qty_initial: int = 10,
    entry_date: date = date(2026, 5, 1),
) -> TradeContext:
    r_initial = entry_price - stop_initial
    return TradeContext(
        ticker=ticker,
        entry_date=entry_date,
        entry_price=entry_price,
        stop_initial=stop_initial,
        r_initial=r_initial,
        qty_initial=qty_initial,
        target_r1=entry_price + r_initial,
        target_r2=entry_price + 2.0 * r_initial,
    )


def make_trade_state(
    *,
    phase: Phase = Phase.OPEN_RISK,
    qty: int = 10,
    mental_stop: float | None = 90.0,
    physical_stop: float | None = None,
) -> TradeState:
    return TradeState(
        phase=phase,
        qty=qty,
        mental_stop=mental_stop,
        physical_stop=physical_stop,
    )


def make_daily_bar(
    *,
    bar_date: date,
    open_value: float = 100.0,
    high: float | None = None,
    low: float | None = None,
    close: float = 100.0,
    volume: float = 1_000_000.0,
) -> DailyBar:
    return DailyBar(
        date=bar_date,
        open=open_value,
        high=high if high is not None else max(open_value, close) + 0.5,
        low=low if low is not None else min(open_value, close) - 0.5,
        close=close,
        volume=volume,
    )


def make_actions_df(
    *,
    splits: dict[date, float] | None = None,
    dividends: dict[date, float] | None = None,
) -> pd.DataFrame:
    splits = splits or {}
    dividends = dividends or {}
    all_dates = sorted(set(splits.keys()) | set(dividends.keys()))
    if not all_dates:
        # Empty but well-typed.
        return pd.DataFrame(columns=["Stock Splits", "Dividends"])
    rows = {
        "Stock Splits": [splits.get(d, 0.0) for d in all_dates],
        "Dividends": [dividends.get(d, 0.0) for d in all_dates],
    }
    return pd.DataFrame(rows, index=pd.Index(all_dates, name="date"))


def make_earnings_calendar(
    *,
    entries: dict[str, list[date]] | None = None,
    fetched_at: datetime | None = None,
) -> EarningsCalendar:
    fetched_at = fetched_at or datetime(2026, 5, 4, 12, 0, tzinfo=UTC)
    by_ticker: dict[str, tuple[EarningsEntry, ...]] = {}
    for ticker, days in (entries or {}).items():
        items = tuple(
            EarningsEntry(
                ticker=ticker,
                earnings_date=d,
                raw_date=d,
                fetched_at=fetched_at,
            )
            for d in sorted(days)
        )
        by_ticker[ticker] = items
    return EarningsCalendar(entries=by_ticker, fetched_at=fetched_at)


class _StubClock:
    """Implements :class:`Clock` skipping week-ends + supplied holidays.

    Conforms to the extended Protocol (R2-1, brief module 10): 4
    methods total. The 2 added by module 10 (``is_friday``,
    ``is_trading_day``) are unused by ``corporate_actions`` itself but
    declared here so the stub remains a valid ``Clock`` instance under
    ``@runtime_checkable`` (B-1 arbitrage v1.1).
    """

    def __init__(self, holidays: list[date] | None = None) -> None:
        self.holidays = set(holidays or ())

    def _is_trading(self, day: date) -> bool:
        return day.weekday() < 5 and day not in self.holidays

    def previous_trading_day(self, day: date) -> date:
        d = day - timedelta(days=1)
        while not self._is_trading(d):
            d -= timedelta(days=1)
        return d

    def next_trading_day(self, day: date) -> date:
        d = day + timedelta(days=1)
        while not self._is_trading(d):
            d += timedelta(days=1)
        return d

    def is_friday(self, day: date) -> bool:
        # Friday weekday + not a holiday = a real Friday trading day.
        return day.weekday() == 4 and self._is_trading(day)

    def is_trading_day(self, day: date) -> bool:
        return self._is_trading(day)


def make_clock(holidays: list[date] | None = None) -> Clock:
    return _StubClock(holidays)


# ---------------------------------------------------------------------------
# Default invocation envelope (sane no-op defaults)
# ---------------------------------------------------------------------------
TODAY = date(2026, 5, 4)  # Monday


def _eval(
    *,
    ctx: TradeContext | None = None,
    state: TradeState | None = None,
    today: date = TODAY,
    bar: DailyBar | None = None,
    earnings_calendar: EarningsCalendar | None = None,
    actions_window: pd.DataFrame | None = None,
    consecutive_no_data_days: int = 0,
    last_known_close: float = 100.0,
    last_known_close_date: date | None = None,
    clock: Clock | None = None,
) -> CorporateActionResult:
    """Wrapper with sane defaults so each test states only its variation."""
    ctx = ctx or make_trade_context()
    state = state or make_trade_state(qty=ctx.qty_initial)
    bar = bar if bar is not None else make_daily_bar(bar_date=today, close=100.0)
    earnings_calendar = earnings_calendar if earnings_calendar is not None else (
        make_earnings_calendar(entries={ctx.ticker: []})
    )
    actions_window = (
        actions_window if actions_window is not None else make_actions_df()
    )
    last_known_close_date = last_known_close_date or (today - timedelta(days=1))
    clock = clock or make_clock()
    return evaluate_corporate_actions(
        ctx=ctx,
        state=state,
        today=today,
        bar=bar,
        earnings_calendar=earnings_calendar,
        actions_window=actions_window,
        consecutive_no_data_days=consecutive_no_data_days,
        last_known_close=last_known_close,
        last_known_close_date=last_known_close_date,
        clock=clock,
    )


# ===========================================================================
# Catégorie 1 — Splits (9 tests)
# ===========================================================================
def test_1_split_4_for_1_nominal() -> None:
    ctx = make_trade_context(qty_initial=10)
    state = make_trade_state(qty=10)
    actions = make_actions_df(splits={TODAY: 4.0})

    result = _eval(ctx=ctx, state=state, actions_window=actions)

    assert result.new_context is ctx
    assert result.new_state.qty == 40
    assert result.exit_action is None
    assert len(result.events) == 1
    ev = result.events[0]
    assert ev.event_type == "SPLIT_APPLIED"
    assert ev.payload == {
        "ohlcv_date": TODAY,
        "ticker": "AAPL",
        "ratio": 4.0,
        "qty_old": 10,
        "qty_new": 40,
        "cash_in_lieu_shares": 0.0,
    }


def test_2_split_reverse_1_for_10_with_residue() -> None:
    state = make_trade_state(qty=53)
    actions = make_actions_df(splits={TODAY: 0.1})

    result = _eval(state=state, actions_window=actions)

    assert result.new_state.qty == 5
    assert result.events[0].payload["cash_in_lieu_shares"] == pytest.approx(0.3)


def test_3_split_3_for_2_clean() -> None:
    state = make_trade_state(qty=10)
    actions = make_actions_df(splits={TODAY: 1.5})

    result = _eval(state=state, actions_window=actions)

    assert result.new_state.qty == 15
    assert result.events[0].payload["cash_in_lieu_shares"] == pytest.approx(0.0)


def test_4_split_7_for_3_fraction_precision() -> None:
    state = make_trade_state(qty=10)
    # 7-for-3 ⇒ ratio ≈ 2.3333…  ⇒  qty 10 * 7/3 = 70/3 = 23.333…
    ratio_7for3 = 7.0 / 3.0
    actions = make_actions_df(splits={TODAY: ratio_7for3})

    result = _eval(state=state, actions_window=actions)

    assert result.new_state.qty == 23
    # Fraction(2.3333…).limit_denominator(10000) yields a rational close to 7/3.
    assert result.events[0].payload["cash_in_lieu_shares"] == pytest.approx(
        1.0 / 3.0, abs=1e-3
    )


@pytest.mark.parametrize(
    "phase",
    [Phase.OPEN_RISK, Phase.OPEN_HALF_BE, Phase.OPEN_HALF_BE_PHYSICAL, Phase.OPEN_FREE],
)
def test_5_to_8_split_preserves_phase(phase: Phase) -> None:
    """Tests 5-8: split mutates qty only, phase preserved (P0-P3)."""
    physical = 95.0 if phase in {Phase.OPEN_HALF_BE_PHYSICAL, Phase.OPEN_FREE} else None
    mental = 90.0 if phase is Phase.OPEN_RISK else (
        100.0 if phase is Phase.OPEN_HALF_BE else None
    )
    state = make_trade_state(
        phase=phase, qty=10, mental_stop=mental, physical_stop=physical
    )
    actions = make_actions_df(splits={TODAY: 4.0})

    result = _eval(state=state, actions_window=actions)

    assert result.new_state.phase is phase
    assert result.new_state.qty == 40
    # mental/physical stops numerically untouched (DEC-B).
    assert result.new_state.mental_stop == state.mental_stop
    assert result.new_state.physical_stop == state.physical_stop


def test_9_split_in_p4_trailing_qok_q3bis() -> None:
    """Q3-bis: module callable in P4 — split applied, phase preserved."""
    state = make_trade_state(
        phase=Phase.TRAILING, qty=10, mental_stop=92.0, physical_stop=92.0
    )
    actions = make_actions_df(splits={TODAY: 4.0})

    result = _eval(state=state, actions_window=actions)

    assert result.new_state.phase is Phase.TRAILING
    assert result.new_state.qty == 40
    assert result.exit_action is None


# ===========================================================================
# Catégorie 2 — Earnings forced exit (10 tests)
# ===========================================================================
def test_10_eve_of_earnings_p0_forces_exit() -> None:
    """Eve detected en P0 ⇒ FORCED_EARNINGS at bar.close."""
    earnings_day = TODAY + timedelta(days=1)  # Tuesday — eve = Monday (TODAY)
    cal = make_earnings_calendar(entries={"AAPL": [earnings_day]})
    bar = make_daily_bar(bar_date=TODAY, close=104.0)

    result = _eval(state=make_trade_state(phase=Phase.OPEN_RISK, qty=10),
                   bar=bar, earnings_calendar=cal)

    assert result.exit_action is not None
    assert result.exit_action.reason == "FORCED_EARNINGS"
    assert result.exit_action.execution_price == pytest.approx(104.0)
    assert result.exit_action.qty == 10
    assert result.new_state.phase is Phase.CLOSED
    assert result.new_state.qty == 0
    payload = result.events[-1].payload
    assert payload["eve_reason"] == "detected"
    assert payload["earnings_date"] == earnings_day
    assert payload["stale_status"] is None
    assert payload["phase_at_exit"] == "OPEN_RISK"


def test_11_eve_of_earnings_p1_forces_exit() -> None:
    earnings_day = TODAY + timedelta(days=1)
    cal = make_earnings_calendar(entries={"AAPL": [earnings_day]})
    bar = make_daily_bar(bar_date=TODAY, close=105.0)

    result = _eval(state=make_trade_state(phase=Phase.OPEN_HALF_BE, qty=5),
                   bar=bar, earnings_calendar=cal)

    assert result.exit_action is not None
    assert result.exit_action.reason == "FORCED_EARNINGS"
    assert result.new_state.phase is Phase.CLOSED
    assert result.events[-1].payload["phase_at_exit"] == "OPEN_HALF_BE"


@pytest.mark.parametrize(
    "phase",
    [Phase.OPEN_HALF_BE_PHYSICAL, Phase.OPEN_FREE, Phase.TRAILING],
)
def test_12_to_14_earnings_no_exit_in_p2_p3_p4(phase: Phase) -> None:
    """Tests 12-14: P2/P3/P4 ⇒ no automatic earnings exit (CA-Q9)."""
    earnings_day = TODAY + timedelta(days=1)
    cal = make_earnings_calendar(entries={"AAPL": [earnings_day]})

    result = _eval(state=make_trade_state(phase=phase, qty=5,
                                          mental_stop=None, physical_stop=95.0),
                   earnings_calendar=cal)

    assert result.exit_action is None
    assert result.new_state.phase is phase


def test_15_stale_calendar_p0_forces_exit() -> None:
    # fetched_at 30 days ago ⇒ STALE for max_age_days=7.
    cal = EarningsCalendar(
        entries={"AAPL": ()},
        fetched_at=datetime(2026, 4, 1, tzinfo=UTC),
    )
    bar = make_daily_bar(bar_date=TODAY, close=101.0)

    result = _eval(bar=bar, earnings_calendar=cal)

    assert result.exit_action is not None
    assert result.exit_action.reason == "FORCED_EARNINGS"
    payload = result.events[-1].payload
    assert payload["eve_reason"] == "stale_calendar"
    assert payload["stale_status"] == "STALE"
    assert payload["earnings_date"] is None


def test_16_unknown_calendar_p0_forces_exit() -> None:
    cal = make_earnings_calendar(entries={})  # AAPL absent ⇒ UNKNOWN
    bar = make_daily_bar(bar_date=TODAY, close=101.5)

    result = _eval(bar=bar, earnings_calendar=cal)

    assert result.exit_action is not None
    assert result.events[-1].payload["stale_status"] == "UNKNOWN"


def test_17_calendar_fresh_no_upcoming_no_exit() -> None:
    cal = make_earnings_calendar(entries={"AAPL": []})  # known but quiet
    result = _eval(earnings_calendar=cal)
    assert result.exit_action is None
    assert result.events == ()


def test_18_earnings_in_two_days_no_exit_today() -> None:
    earnings_day = TODAY + timedelta(days=2)
    cal = make_earnings_calendar(entries={"AAPL": [earnings_day]})
    result = _eval(earnings_calendar=cal)
    assert result.exit_action is None


def test_19_earnings_after_holiday_eve_is_thursday() -> None:
    """Earnings = Friday with Friday a market holiday → eve = Thursday."""
    friday = date(2026, 5, 8)  # Friday
    thursday = date(2026, 5, 7)
    earnings_day = friday
    cal = make_earnings_calendar(entries={"AAPL": [earnings_day]})
    clock = make_clock(holidays=[friday])  # Friday holiday → previous_trading = Thursday
    bar = make_daily_bar(bar_date=thursday, close=110.0)

    result = _eval(today=thursday, bar=bar, earnings_calendar=cal, clock=clock)

    assert result.exit_action is not None
    assert result.exit_action.execution_price == pytest.approx(110.0)
    assert result.events[-1].payload["earnings_date"] == friday


# ===========================================================================
# Catégorie 3 — Delisting (5 tests)
# ===========================================================================
def test_20_delisting_threshold_p0_forces_exit() -> None:
    last_close_date = TODAY - timedelta(days=7)
    result = _eval(
        bar=None,
        consecutive_no_data_days=5,
        last_known_close=99.5,
        last_known_close_date=last_close_date,
    )
    assert result.exit_action is not None
    assert result.exit_action.reason == "FORCED_DELISTED"
    assert result.exit_action.execution_price == pytest.approx(99.5)
    assert result.new_state.phase is Phase.CLOSED
    payload = result.events[-1].payload
    assert payload["consecutive_no_data_days"] == 5
    assert payload["last_known_close_date"] == last_close_date


def test_21_below_delisting_threshold_no_exit() -> None:
    result = _eval(consecutive_no_data_days=4)
    assert result.exit_action is None
    assert result.new_state.phase is Phase.OPEN_RISK


def test_22_above_delisting_threshold_forces_exit() -> None:
    result = _eval(
        bar=None,
        consecutive_no_data_days=10,
        last_known_close=88.0,
        last_known_close_date=TODAY - timedelta(days=14),
    )
    assert result.exit_action is not None
    assert result.exit_action.reason == "FORCED_DELISTED"


def test_23_delisting_in_p3_forces_exit() -> None:
    state = make_trade_state(phase=Phase.OPEN_FREE, qty=5,
                             mental_stop=None, physical_stop=100.0)
    result = _eval(
        state=state,
        bar=None,
        consecutive_no_data_days=6,
        last_known_close=97.0,
        last_known_close_date=TODAY - timedelta(days=8),
    )
    assert result.exit_action is not None
    assert result.exit_action.reason == "FORCED_DELISTED"
    assert result.events[-1].payload["phase_at_exit"] == "OPEN_FREE"


def test_24_delisting_priority_over_earnings() -> None:
    """Step 3 priority: DELISTED early-returns before earnings is evaluated."""
    earnings_day = TODAY + timedelta(days=1)
    cal = make_earnings_calendar(entries={"AAPL": [earnings_day]})
    result = _eval(
        bar=None,
        earnings_calendar=cal,
        consecutive_no_data_days=5,
        last_known_close=95.0,
    )
    assert result.exit_action is not None
    assert result.exit_action.reason == "FORCED_DELISTED"
    # Single event: only delisting (earnings step never reached).
    assert all(e.event_type == "FORCED_EXIT_DELISTED" for e in result.events)


# ===========================================================================
# Catégorie 4 — Dividends (3 tests)
# ===========================================================================
def test_25_dividend_recorded_no_state_mutation() -> None:
    state = make_trade_state(phase=Phase.OPEN_RISK, qty=20, mental_stop=90.0)
    actions = make_actions_df(dividends={TODAY: 0.42})

    result = _eval(state=state, actions_window=actions)

    assert result.exit_action is None
    assert result.new_state.qty == 20
    assert result.new_state.phase is Phase.OPEN_RISK
    assert result.new_state.mental_stop == 90.0
    assert len(result.events) == 1
    payload = result.events[0].payload
    assert payload == {
        "ohlcv_date": TODAY,
        "ticker": "AAPL",
        "dividend_per_share": 0.42,
        "qty_at_ex_date": 20,
        "gross_amount_usd": pytest.approx(0.42 * 20),
    }


def test_26_dividend_recorded_in_p4() -> None:
    state = make_trade_state(phase=Phase.TRAILING, qty=15,
                             mental_stop=None, physical_stop=92.0)
    actions = make_actions_df(dividends={TODAY: 0.30})
    result = _eval(state=state, actions_window=actions)
    assert result.exit_action is None
    assert result.events[0].event_type == "DIVIDEND_RECORDED"
    assert result.new_state.phase is Phase.TRAILING


def test_27_zero_dividend_emits_no_event() -> None:
    """Defensive: a 0.0 dividend row (shouldn't happen with mask) emits nothing."""
    actions = make_actions_df(dividends={TODAY: 0.0})
    result = _eval(actions_window=actions)
    assert result.events == ()
    assert result.exit_action is None


# ===========================================================================
# Catégorie 5 — Séquençage D14 (4 tests)
# ===========================================================================
def test_28_d14a_eve_at_close_jminus1_split_irrelevant() -> None:
    """Eve detected at J-1 ⇒ exit J-1; split scheduled at J never reached for this trade."""
    earnings_day = TODAY + timedelta(days=1)
    cal = make_earnings_calendar(entries={"AAPL": [earnings_day]})
    # No split today (J-1) — only future split would fire on J after the exit.
    actions = make_actions_df(splits={earnings_day: 4.0})
    bar = make_daily_bar(bar_date=TODAY, close=104.0)

    result = _eval(bar=bar, actions_window=actions, earnings_calendar=cal)

    assert result.exit_action is not None
    assert result.new_state.phase is Phase.CLOSED
    # Only the forced-earnings event (split was on J, not TODAY).
    assert all(e.event_type == "FORCED_EXIT_EARNINGS" for e in result.events)


def test_29_d14b_split_then_earnings_uses_post_split_qty() -> None:
    """Split J + eve of earnings J+1 ⇒ qty post-split (40) is exited."""
    earnings_day = TODAY + timedelta(days=1)
    cal = make_earnings_calendar(entries={"AAPL": [earnings_day]})
    actions = make_actions_df(splits={TODAY: 4.0})
    bar = make_daily_bar(bar_date=TODAY, close=27.0)  # post-split price grid
    state = make_trade_state(qty=10)

    result = _eval(state=state, bar=bar,
                   actions_window=actions, earnings_calendar=cal)

    assert result.exit_action is not None
    assert result.exit_action.qty == 40         # post-split
    assert result.exit_action.reason == "FORCED_EARNINGS"
    types = [e.event_type for e in result.events]
    assert types == ["SPLIT_APPLIED", "FORCED_EXIT_EARNINGS"]


def test_30_d14c_split_then_dividend_uses_post_split_qty() -> None:
    actions = make_actions_df(splits={TODAY: 4.0}, dividends={TODAY: 0.10})
    state = make_trade_state(qty=10)

    result = _eval(state=state, actions_window=actions)

    assert result.exit_action is None
    types = [e.event_type for e in result.events]
    assert types == ["SPLIT_APPLIED", "DIVIDEND_RECORDED"]
    div = result.events[1].payload
    assert div["qty_at_ex_date"] == 40           # post-split
    assert div["gross_amount_usd"] == pytest.approx(0.10 * 40)


def test_31_d14d_split_earnings_dividend_dividend_skipped() -> None:
    """Split + earnings eve + dividend same day ⇒ split + forced exit ; dividend not recorded."""
    earnings_day = TODAY + timedelta(days=1)
    cal = make_earnings_calendar(entries={"AAPL": [earnings_day]})
    actions = make_actions_df(splits={TODAY: 4.0}, dividends={TODAY: 0.50})
    bar = make_daily_bar(bar_date=TODAY, close=27.0)
    state = make_trade_state(qty=10)

    result = _eval(state=state, bar=bar,
                   actions_window=actions, earnings_calendar=cal)

    types = [e.event_type for e in result.events]
    assert types == ["SPLIT_APPLIED", "FORCED_EXIT_EARNINGS"]
    assert "DIVIDEND_RECORDED" not in types
    assert result.exit_action is not None
    assert result.exit_action.qty == 40


# ===========================================================================
# Catégorie 6 — Edge cases & invariants (2 tests)
# ===========================================================================
def test_32_no_event_returns_unchanged_identity() -> None:
    ctx = make_trade_context()
    state = make_trade_state(qty=10)

    result = _eval(ctx=ctx, state=state)

    assert result.new_context is ctx
    assert result.new_state == state
    assert result.events == ()
    assert result.exit_action is None


def test_33_inv1_strict_over_100_days() -> None:
    """Loop 100 trading days with splits + dividends — ctx identity preserved.

    Trade evaluated in P3 (OPEN_FREE) so earnings step is skipped per
    CA-Q9 gating (would otherwise FAIL-CLOSED on the fixed-fetched_at
    calendar after 7 days). Splits + dividends remain active in all
    phases (Q3-bis), which is what we want to stress here.
    """
    ctx = make_trade_context(qty_initial=100)
    state = make_trade_state(
        phase=Phase.OPEN_FREE, qty=100, mental_stop=None, physical_stop=ctx.entry_price,
    )
    cal = make_earnings_calendar(entries={"AAPL": []})

    splits_seq = {date(2026, 6, 15): 2.0, date(2026, 7, 22): 1.5}
    div_seq = {date(2026, 6, 28): 0.42, date(2026, 8, 5): 0.45}
    actions = make_actions_df(splits=splits_seq, dividends=div_seq)

    start = date(2026, 6, 1)
    for offset in range(100):
        day = start + timedelta(days=offset)
        if day.weekday() >= 5:
            continue
        bar = make_daily_bar(bar_date=day, close=100.0)
        result = _eval(
            ctx=ctx,
            state=state,
            today=day,
            bar=bar,
            actions_window=actions,
            earnings_calendar=cal,
        )
        # Hard identity assertion: ctx never re-created.
        assert result.new_context is ctx
        state = result.new_state

    # After two splits (2.0 then 1.5) qty should be 100*2=200, then 200*1.5=300.
    assert state.qty == 300
    assert state.phase is Phase.OPEN_FREE


# ===========================================================================
# Intégration — module 7 → module 4 (1 test)
# ===========================================================================
def test_34_split_then_update_position_daily_does_not_break() -> None:
    """Module 7 split + module 4 daily update on the next bar work in concert."""
    # Post-split bundle adjusted: levels already on the post-split grid.
    ctx = make_trade_context(
        ticker="AAPL", entry_price=25.0, stop_initial=22.5, qty_initial=10
    )
    state_pre = make_trade_state(phase=Phase.OPEN_RISK, qty=10, mental_stop=22.5)
    actions = make_actions_df(splits={TODAY: 4.0})
    bar_today = make_daily_bar(bar_date=TODAY, open_value=26.0, close=27.0,
                               high=27.2, low=25.5)

    res = _eval(ctx=ctx, state=state_pre, bar=bar_today, actions_window=actions)

    assert res.new_context is ctx
    assert res.new_state.qty == 40
    assert res.new_state.phase is Phase.OPEN_RISK
    assert res.exit_action is None

    # Now feed the next-day bar to update_position_daily — must not crash and
    # must remain in OPEN_RISK (close < target_r1 = 27.5).
    next_day = TODAY + timedelta(days=1)
    bar_next = make_daily_bar(bar_date=next_day, open_value=27.0, close=27.4,
                              high=27.4, low=26.5)
    update = update_position_daily(res.new_state, res.new_context, bar_next)
    assert update.new_state.phase is Phase.OPEN_RISK  # close < 27.5
    assert update.new_state.qty == 40
    assert update.exit_action is None


# ===========================================================================
# Bonus — structural regressors
# ===========================================================================
def test_bonus_a_corporate_action_result_is_frozen_slots() -> None:
    res = _eval()
    assert hasattr(res, "__slots__")
    with pytest.raises((FrozenInstanceError, AttributeError)):
        res.exit_action = None  # type: ignore[misc]


def test_bonus_b_evaluate_is_callable_in_p4_q3bis() -> None:
    """Q3-bis sanity: P4 with no events ⇒ no-op return (not raise)."""
    state = make_trade_state(phase=Phase.TRAILING, qty=5,
                             mental_stop=None, physical_stop=92.0)
    result = _eval(state=state)
    assert result.new_state.phase is Phase.TRAILING
    assert result.exit_action is None


def test_bonus_c_state_replace_propagates_phase_closed() -> None:
    """Sanity: replace(state, phase=Phase.CLOSED, qty=0) succeeds (TradeState frozen)."""
    state = make_trade_state(qty=10)
    closed = replace(state, phase=Phase.CLOSED, qty=0)
    assert closed.phase is Phase.CLOSED
    assert closed.qty == 0


def test_bonus_d_event_payloads_use_ohlcv_date_key() -> None:
    """CA-Q18 convention echo: every emitted event payload carries 'ohlcv_date'."""
    earnings_day = TODAY + timedelta(days=1)
    cal = make_earnings_calendar(entries={"AAPL": [earnings_day]})
    actions = make_actions_df(splits={TODAY: 4.0}, dividends={TODAY: 0.05})
    res = _eval(actions_window=actions, earnings_calendar=cal,
                bar=make_daily_bar(bar_date=TODAY, close=27.0))
    for ev in res.events:
        assert "ohlcv_date" in ev.payload
        assert ev.payload["ohlcv_date"] == TODAY


def test_bonus_e_qty_zero_split_is_safe_caq19() -> None:
    """CA-Q19 defensive: qty=0 split emits event with all zeros, no raise."""
    state = make_trade_state(qty=0)
    actions = make_actions_df(splits={TODAY: 4.0})
    res = _eval(state=state, actions_window=actions)
    payload = res.events[0].payload
    assert payload["qty_old"] == 0
    assert payload["qty_new"] == 0
    assert payload["cash_in_lieu_shares"] == pytest.approx(0.0)
