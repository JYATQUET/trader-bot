"""Unit tests for trader_bot.strategy.state_machine.

29 cases per ``docs/brief_state_machine.md`` §8:

* §8.1 helpers (10 tests)
* §8.2 phase cases C1-C12 + supplementary (12 tests)
* §8.3 invariants (4 tests)
* §8.4 input validation (3 tests)

Synthetic fixtures only (no yfinance). Symbolic test descriptions per
the strategist's engagement: each test names the constraint it
exercises, fixtures are constructed to satisfy those constraints.
"""

from __future__ import annotations

import dataclasses
import random
from dataclasses import FrozenInstanceError
from datetime import date

import pytest

from trader_bot.strategy.state_machine import (
    apply_gap_at_open,
    check_exit_via_physical_stop,
    create_initial_state,
    update_physical_stop_with_monotonicity,
    update_position_daily,
)
from trader_bot.strategy.types import (
    DailyBar,
    ExitAction,
    Phase,
    TradeContext,
    TradeState,
    UpdateResult,
)


# ---------------------------------------------------------------------------
# Fixture factories — symbolic constraints only
# ---------------------------------------------------------------------------
def _ctx(
    *,
    entry_price: float = 100.0,
    stop_initial: float = 95.0,
    qty_initial: int = 100,
    ticker: str = "TEST",
    entry_date: date = date(2025, 4, 4),
) -> TradeContext:
    """Build a TradeContext from a few primary numbers.

    R_initial, R1, R2 are derived to keep tests focused on the
    constraint being exercised, not on numeric bookkeeping. Defaults
    yield: r_initial=5, target_r1=105, target_r2=110.
    """
    r_initial = entry_price - stop_initial
    return TradeContext(
        ticker=ticker,
        entry_date=entry_date,
        entry_price=entry_price,
        stop_initial=stop_initial,
        r_initial=r_initial,
        qty_initial=qty_initial,
        target_r1=entry_price + r_initial,
        target_r2=entry_price + 2 * r_initial,
    )


def _bar(
    *,
    open_: float,
    high: float,
    low: float,
    close: float,
    bar_date: date = date(2025, 4, 7),
    volume: float = 1_000_000,
) -> DailyBar:
    return DailyBar(
        date=bar_date,
        open=open_,
        high=high,
        low=low,
        close=close,
        volume=volume,
    )


def _initial_state(ctx: TradeContext) -> TradeState:
    return create_initial_state(ctx)


# ===========================================================================
# §8.1 — Helpers (10 tests)
# ===========================================================================
class TestCreateInitialState:
    def test_nominal(self) -> None:
        ctx = _ctx()
        state = create_initial_state(ctx)
        assert state.phase is Phase.OPEN_RISK
        assert state.qty == ctx.qty_initial
        assert state.mental_stop == ctx.stop_initial
        assert state.physical_stop is None


class TestUpdatePhysicalStopWithMonotonicity:
    def test_first_placement(self) -> None:
        state = TradeState(
            phase=Phase.OPEN_RISK, qty=100, mental_stop=95.0, physical_stop=None
        )
        new_state, event = update_physical_stop_with_monotonicity(state, 94.5)
        assert new_state.physical_stop == 94.5
        assert event is not None
        assert event.event_type == "STOP_PHYSICAL_PLACED"
        assert event.payload["placed_at"] == 94.5
        assert event.payload["previous"] is None

    def test_raise_higher(self) -> None:
        state = TradeState(
            phase=Phase.OPEN_FREE, qty=50, mental_stop=None, physical_stop=98.0
        )
        new_state, event = update_physical_stop_with_monotonicity(state, 99.0)
        assert new_state.physical_stop == 99.0
        assert event is not None
        assert event.event_type == "STOP_PHYSICAL_UPDATED"
        assert event.payload["previous"] == 98.0

    def test_refuse_descent(self) -> None:
        """INV-3 — a physical stop never descends."""
        state = TradeState(
            phase=Phase.OPEN_FREE, qty=50, mental_stop=None, physical_stop=98.0
        )
        new_state, event = update_physical_stop_with_monotonicity(state, 95.0)
        assert new_state is state  # unchanged reference allowed for no-op
        assert new_state.physical_stop == 98.0
        assert event is None

    def test_equal_is_noop(self) -> None:
        state = TradeState(
            phase=Phase.OPEN_FREE, qty=50, mental_stop=None, physical_stop=98.0
        )
        new_state, event = update_physical_stop_with_monotonicity(state, 98.0)
        assert new_state.physical_stop == 98.0
        assert event is None


class TestCheckExitViaPhysicalStop:
    def test_no_physical_stop_returns_none(self) -> None:
        state = TradeState(
            phase=Phase.OPEN_RISK, qty=100, mental_stop=95.0, physical_stop=None
        )
        bar = _bar(open_=100, high=101, low=94, close=99)
        assert check_exit_via_physical_stop(state, bar) is None

    def test_low_above_stop_returns_none(self) -> None:
        state = TradeState(
            phase=Phase.OPEN_FREE, qty=50, mental_stop=None, physical_stop=98.0
        )
        bar = _bar(open_=100, high=101, low=99, close=100)
        assert check_exit_via_physical_stop(state, bar) is None

    def test_low_at_or_below_stop_returns_exit(self) -> None:
        state = TradeState(
            phase=Phase.OPEN_FREE, qty=50, mental_stop=None, physical_stop=98.0
        )
        bar = _bar(open_=100, high=101, low=97.5, close=98)
        action = check_exit_via_physical_stop(state, bar)
        assert isinstance(action, ExitAction)
        assert action.qty == 50
        assert action.execution_price == 98.0
        assert action.reason == "STOP_PHYSICAL"


class TestApplyGapAtOpen:
    def test_normal_gap_returns_none(self) -> None:
        ctx = _ctx()  # entry=100, R=5
        state = _initial_state(ctx)
        # Open a hair above prior — no material gap.
        bar = _bar(open_=100.5, high=102.0, low=99.0, close=101.0)
        assert apply_gap_at_open(state, ctx, bar) is None

    def test_gap_up_past_r1_in_p0(self) -> None:
        """C1 helper-level — open >= R1 + 0.5R triggers exit at open in P0."""
        ctx = _ctx()  # R1=105, threshold default 0.5R = 2.5 → trigger at open ≥ 107.5
        state = _initial_state(ctx)
        bar = _bar(open_=108.0, high=109.0, low=107.5, close=108.5)
        result = apply_gap_at_open(state, ctx, bar)
        assert result is not None
        assert result.exit_action is not None
        assert result.exit_action.execution_price == 108.0
        assert result.exit_action.reason == "GAP_UP"
        assert result.new_state.phase is Phase.OPEN_HALF_BE
        # Half qty exited.
        assert result.exit_action.qty == ctx.qty_initial // 2

    def test_gap_up_past_r2_in_p1(self) -> None:
        """P1 + open >= R2 + 0.5R → P1 → P3, place physical_stop = BE, no exit."""
        ctx = _ctx()  # R2=110, threshold 0.5R = 2.5 → trigger at open ≥ 112.5
        p1_state = TradeState(
            phase=Phase.OPEN_HALF_BE,
            qty=ctx.qty_initial // 2,
            mental_stop=ctx.entry_price,
            physical_stop=None,
        )
        bar = _bar(open_=113.0, high=114.0, low=112.5, close=113.5)
        result = apply_gap_at_open(p1_state, ctx, bar)
        assert result is not None
        assert result.new_state.phase is Phase.OPEN_FREE
        assert result.new_state.physical_stop == ctx.entry_price
        assert result.new_state.qty == p1_state.qty  # no exit
        assert result.exit_action is None
        event_types = [e.event_type for e in result.events]
        assert "R2_HIT" in event_types
        assert "STOP_PHYSICAL_PLACED" in event_types

    def test_gap_down_in_p1(self) -> None:
        """P1 + open <= BE - 0.5R → exit remaining 50% at open, → CLOSED."""
        ctx = _ctx()  # entry=100, threshold 2.5 → trigger at open ≤ 97.5
        p1_state = TradeState(
            phase=Phase.OPEN_HALF_BE,
            qty=ctx.qty_initial // 2,
            mental_stop=ctx.entry_price,
            physical_stop=None,
        )
        bar = _bar(open_=97.0, high=98.0, low=96.0, close=97.5)
        result = apply_gap_at_open(p1_state, ctx, bar)
        assert result is not None
        assert result.new_state.phase is Phase.CLOSED
        assert result.exit_action is not None
        assert result.exit_action.qty == p1_state.qty
        assert result.exit_action.execution_price == 97.0
        assert result.exit_action.reason == "GAP_DOWN"

    def test_gap_up_past_r2_in_p2_replaces_stop(self) -> None:
        """P2 + open >= R2 + 0.5R → P2 → P3, replace physical_stop = BE, no exit."""
        ctx = _ctx()
        p2_state = TradeState(
            phase=Phase.OPEN_HALF_BE_PHYSICAL,
            qty=ctx.qty_initial // 2,
            mental_stop=None,
            physical_stop=98.0,
        )
        bar = _bar(open_=113.0, high=114.0, low=112.5, close=113.5)
        result = apply_gap_at_open(p2_state, ctx, bar)
        assert result is not None
        assert result.new_state.phase is Phase.OPEN_FREE
        assert result.new_state.physical_stop == ctx.entry_price  # = 100, replaces 98
        assert result.exit_action is None
        event_types = [e.event_type for e in result.events]
        assert "R2_HIT" in event_types
        assert "STOP_PHYSICAL_UPDATED" in event_types

    def test_gap_down_in_p2_below_stop(self) -> None:
        """P2 + open <= physical_stop - 0.5R → exit at open, → CLOSED."""
        ctx = _ctx()
        p2_state = TradeState(
            phase=Phase.OPEN_HALF_BE_PHYSICAL,
            qty=ctx.qty_initial // 2,
            mental_stop=None,
            physical_stop=98.0,
        )
        # Threshold = 0.5 * r_initial = 2.5 → trigger at open ≤ 95.5.
        bar = _bar(open_=95.0, high=96.0, low=94.0, close=95.5)
        result = apply_gap_at_open(p2_state, ctx, bar)
        assert result is not None
        assert result.new_state.phase is Phase.CLOSED
        assert result.exit_action is not None
        assert result.exit_action.execution_price == 95.0
        assert result.exit_action.reason == "GAP_DOWN"

    def test_gap_down_in_p3_below_be(self) -> None:
        """P3 + open <= entry_price - 0.5R → exit at open, → CLOSED."""
        ctx = _ctx()
        p3_state = TradeState(
            phase=Phase.OPEN_FREE,
            qty=ctx.qty_initial // 2,
            mental_stop=None,
            physical_stop=ctx.entry_price,  # 100
        )
        # entry - 0.5R = 100 - 2.5 = 97.5 → trigger at open ≤ 97.5
        bar = _bar(open_=97.0, high=98.0, low=96.5, close=97.0)
        result = apply_gap_at_open(p3_state, ctx, bar)
        assert result is not None
        assert result.new_state.phase is Phase.CLOSED
        assert result.exit_action is not None
        assert result.exit_action.execution_price == 97.0
        assert result.exit_action.reason == "GAP_DOWN"

    def test_apply_gap_on_closed_state_raises(self) -> None:
        ctx = _ctx()
        closed = TradeState(
            phase=Phase.CLOSED, qty=0, mental_stop=None, physical_stop=None
        )
        bar = _bar(open_=100, high=101, low=99, close=100)
        with pytest.raises(ValueError, match=r"CLOSED"):
            apply_gap_at_open(closed, ctx, bar)

    def test_apply_gap_on_trailing_state_raises(self) -> None:
        ctx = _ctx()
        trailing = TradeState(
            phase=Phase.TRAILING, qty=50, mental_stop=None, physical_stop=100.0
        )
        bar = _bar(open_=101, high=102, low=100, close=101)
        with pytest.raises(NotImplementedError, match=r"TRAILING"):
            apply_gap_at_open(trailing, ctx, bar)


# ===========================================================================
# §8.2 — Phase cases C1-C12 + supplementary (12 tests)
# ===========================================================================
class TestPhaseTransitions:
    """Cases C1-C5 from design Q5 §9 + supplementary scenarios.

    Each test's docstring names the constraint exercised; fixture
    values are derived to satisfy those constraints with R=1 (or
    convenient multiples) for arithmetic clarity.
    """

    # -----------------------------------------------------------------
    # C1 — P0 + gap up to open ≥ R1 + 0.5R → exit 50% at open, → P1
    # -----------------------------------------------------------------
    def test_c1_p0_gap_up_r1(self) -> None:
        ctx = _ctx()  # R1=105, threshold = 102.5? no, R1 + 0.5R = 107.5
        state = _initial_state(ctx)
        bar = _bar(open_=108.0, high=109.0, low=107.5, close=108.5)
        result = apply_gap_at_open(state, ctx, bar)
        assert result is not None
        assert result.new_state.phase is Phase.OPEN_HALF_BE
        assert result.new_state.qty == ctx.qty_initial // 2
        assert result.exit_action is not None
        assert result.exit_action.execution_price == 108.0
        # Realised gain on the half: open - entry = +8 = +1.6 R per share.
        per_share_r = (
            result.exit_action.execution_price - ctx.entry_price
        ) / ctx.r_initial
        assert per_share_r > 0.5  # exceed the gap threshold materially

    # -----------------------------------------------------------------
    # C2 — P0 + gap down to open ≤ stop_initial - 0.5R → full exit at open
    # -----------------------------------------------------------------
    def test_c2_p0_gap_down(self) -> None:
        ctx = _ctx()  # stop=95, 0.5R below = 92.5
        state = _initial_state(ctx)
        bar = _bar(open_=92.0, high=93.0, low=91.0, close=92.0)
        result = apply_gap_at_open(state, ctx, bar)
        assert result is not None
        assert result.new_state.phase is Phase.CLOSED
        assert result.new_state.qty == 0
        assert result.exit_action is not None
        assert result.exit_action.qty == ctx.qty_initial
        assert result.exit_action.reason == "GAP_DOWN"
        # Loss > -1R since we exit below stop_initial.
        per_share_r = (
            result.exit_action.execution_price - ctx.entry_price
        ) / ctx.r_initial
        assert per_share_r < -1.0

    # -----------------------------------------------------------------
    # C3 — P0 + same-bar low ≤ stop_initial AND high ≥ R1 → pessimist stop wins
    # -----------------------------------------------------------------
    def test_c3_p0_same_bar_stop_and_target(self) -> None:
        ctx = _ctx()  # stop=95, R1=105
        state = _initial_state(ctx)
        # Wild bar: low=94 (under stop), high=106 (over R1), close=100.
        bar = _bar(open_=100, high=106.0, low=94.0, close=100.0)
        # No gap (open at entry = 100). Run normal daily logic.
        assert apply_gap_at_open(state, ctx, bar) is None
        result = update_position_daily(state, ctx, bar)
        # Pessimism: stop wins → physical_stop placed, stays in P0.
        # No same-day exit on the newly placed physical stop (SM-Q7).
        assert result.new_state.phase is Phase.OPEN_RISK
        assert result.new_state.physical_stop is not None
        assert result.new_state.physical_stop < bar.low  # SM-Q7 by construction
        assert result.exit_action is None
        # Verify R1_HIT was NOT emitted.
        event_types = [e.event_type for e in result.events]
        assert "R1_HIT" not in event_types
        assert "STOP_PHYSICAL_PLACED" in event_types

    # -----------------------------------------------------------------
    # C4 — P0 + gap up massive to open ≥ R2 + 0.5R → P0 → P3 directly
    # -----------------------------------------------------------------
    def test_c4_p0_gap_up_massive(self) -> None:
        ctx = _ctx()  # R2=110, threshold R2 + 0.5R = 112.5
        state = _initial_state(ctx)
        bar = _bar(open_=113.0, high=115.0, low=112.5, close=114.0)
        result = apply_gap_at_open(state, ctx, bar)
        assert result is not None
        # Skip P1 + P2 → directly P3.
        assert result.new_state.phase is Phase.OPEN_FREE
        assert result.new_state.qty == ctx.qty_initial - ctx.qty_initial // 2
        # Physical stop placed at entry_price (BE).
        assert result.new_state.physical_stop == ctx.entry_price
        assert result.new_state.mental_stop is None
        assert result.exit_action is not None
        assert result.exit_action.execution_price == 113.0
        # Both R1_HIT and R2_HIT events emitted.
        event_types = [e.event_type for e in result.events]
        assert "R1_HIT" in event_types
        assert "R2_HIT" in event_types
        assert "STOP_PHYSICAL_PLACED" in event_types

    # -----------------------------------------------------------------
    # C5 — P1 + bar low ≤ entry_price (BE traversed) → P1 → P2, NO same-day exit
    # -----------------------------------------------------------------
    def test_c5_p1_be_traversed_no_same_day_exit(self) -> None:
        """SM-Q7: physical stop placed during this bar cannot exit same-day."""
        ctx = _ctx()  # entry=100
        # Manually construct P1 state.
        p1_state = TradeState(
            phase=Phase.OPEN_HALF_BE,
            qty=ctx.qty_initial // 2,
            mental_stop=ctx.entry_price,  # = 100 (BE)
            physical_stop=None,
        )
        # Bar: low=98 (≤ BE), no gap, close=99.
        bar = _bar(open_=100, high=101, low=98.0, close=99.0)
        assert apply_gap_at_open(p1_state, ctx, bar) is None
        result = update_position_daily(p1_state, ctx, bar)

        # Transition P1 → P2 with physical_stop placed.
        assert result.new_state.phase is Phase.OPEN_HALF_BE_PHYSICAL
        assert result.new_state.physical_stop is not None
        # SM-Q7 by construction: physical_stop = low - 0.25R < low.
        assert result.new_state.physical_stop < bar.low
        # No same-day exit.
        assert result.exit_action is None

        # Now next bar: low ≤ physical_stop → exit at physical_stop, → CLOSED.
        next_bar = _bar(
            open_=99,
            high=99,
            low=result.new_state.physical_stop - 0.1,
            close=result.new_state.physical_stop - 0.05,
        )
        next_result = update_position_daily(result.new_state, ctx, next_bar)
        assert next_result.new_state.phase is Phase.CLOSED
        assert next_result.exit_action is not None
        assert next_result.exit_action.reason == "STOP_PHYSICAL"
        assert next_result.exit_action.execution_price == result.new_state.physical_stop

    # -----------------------------------------------------------------
    # Supp — P1 + R2 hit → P1 → P3 (skips P2), physical_stop = BE, no exit
    # -----------------------------------------------------------------
    def test_p1_r2_hit_jumps_to_p3(self) -> None:
        ctx = _ctx()  # R2=110
        p1_state = TradeState(
            phase=Phase.OPEN_HALF_BE,
            qty=ctx.qty_initial // 2,
            mental_stop=ctx.entry_price,
            physical_stop=None,
        )
        # Bar: high ≥ R2, low above BE (no traversal).
        bar = _bar(open_=105, high=110.5, low=104, close=109)
        result = update_position_daily(p1_state, ctx, bar)
        assert result.new_state.phase is Phase.OPEN_FREE
        assert result.new_state.physical_stop == ctx.entry_price
        assert result.new_state.mental_stop is None
        # Same qty (no further exit on R2 in P1).
        assert result.new_state.qty == p1_state.qty
        assert result.exit_action is None

    # -----------------------------------------------------------------
    # Supp — P1 same-bar BE traversed AND R2 hit: pessimist BE wins → P2
    # -----------------------------------------------------------------
    def test_p1_same_bar_be_and_r2_pessimist_wins_be(self) -> None:
        ctx = _ctx()
        p1_state = TradeState(
            phase=Phase.OPEN_HALF_BE,
            qty=ctx.qty_initial // 2,
            mental_stop=ctx.entry_price,
            physical_stop=None,
        )
        # Wild bar: low=98 (under BE) AND high=111 (over R2).
        bar = _bar(open_=100, high=111.0, low=98.0, close=100.0)
        result = update_position_daily(p1_state, ctx, bar)
        # BE wins → P2 (not P3).
        assert result.new_state.phase is Phase.OPEN_HALF_BE_PHYSICAL
        # No R2_HIT event since BE traversal short-circuits.
        event_types = [e.event_type for e in result.events]
        assert "R2_HIT" not in event_types
        assert "BE_TRAVERSED" in event_types

    # -----------------------------------------------------------------
    # Supp — P2 + low ≤ physical_stop → exit via priority 1, CLOSED
    # -----------------------------------------------------------------
    def test_p2_physical_stop_hit(self) -> None:
        ctx = _ctx()  # entry=100, R=5
        # P2 state with physical stop at 98 (e.g., low 98.25 - 0.25*5 = … ; we just set it).
        p2_state = TradeState(
            phase=Phase.OPEN_HALF_BE_PHYSICAL,
            qty=ctx.qty_initial // 2,
            mental_stop=None,
            physical_stop=98.0,
        )
        bar = _bar(open_=99, high=100, low=97.5, close=98.5)
        result = update_position_daily(p2_state, ctx, bar)
        assert result.new_state.phase is Phase.CLOSED
        assert result.exit_action is not None
        assert result.exit_action.execution_price == 98.0
        assert result.exit_action.reason == "STOP_PHYSICAL"

    # -----------------------------------------------------------------
    # Supp — P2 + R2 hit (without touching physical_stop) → P3, replace stop=BE
    # -----------------------------------------------------------------
    def test_p2_r2_hit_replaces_stop(self) -> None:
        ctx = _ctx()
        p2_state = TradeState(
            phase=Phase.OPEN_HALF_BE_PHYSICAL,
            qty=ctx.qty_initial // 2,
            mental_stop=None,
            physical_stop=98.0,
        )
        # Bar: low above physical stop (no priority-1 exit), high ≥ R2.
        bar = _bar(open_=104, high=110.5, low=99, close=109.5)
        result = update_position_daily(p2_state, ctx, bar)
        assert result.new_state.phase is Phase.OPEN_FREE
        assert result.new_state.physical_stop == ctx.entry_price  # 100
        assert result.new_state.physical_stop > 98.0  # monotone up

    # -----------------------------------------------------------------
    # Supp — P3 + low ≤ BE → exit via priority 1 at BE, CLOSED
    # -----------------------------------------------------------------
    def test_p3_be_stop_hit(self) -> None:
        ctx = _ctx()  # entry=100
        p3_state = TradeState(
            phase=Phase.OPEN_FREE,
            qty=ctx.qty_initial // 2,
            mental_stop=None,
            physical_stop=ctx.entry_price,
        )
        bar = _bar(open_=101, high=101, low=99.5, close=100)
        result = update_position_daily(p3_state, ctx, bar)
        assert result.new_state.phase is Phase.CLOSED
        assert result.exit_action is not None
        assert result.exit_action.execution_price == ctx.entry_price
        # Net trade ≈ 0 R per share on this half (BE), per design §3.5.

    # -----------------------------------------------------------------
    # Supp — P3 + 5 days low > BE → stays in P3 every bar (no transition)
    # -----------------------------------------------------------------
    def test_p3_holds_until_friday_evaluation(self) -> None:
        ctx = _ctx()
        state = TradeState(
            phase=Phase.OPEN_FREE,
            qty=ctx.qty_initial // 2,
            mental_stop=None,
            physical_stop=ctx.entry_price,
        )
        for day in range(5):
            bar = _bar(open_=101 + day, high=103 + day, low=100.5 + day, close=102 + day)
            result = update_position_daily(state, ctx, bar)
            assert result.new_state.phase is Phase.OPEN_FREE
            assert result.exit_action is None
            state = result.new_state

    # -----------------------------------------------------------------
    # Supp — quiet bars yield no transition / no event in P1 and P2
    # -----------------------------------------------------------------
    def test_p1_quiet_bar_holds(self) -> None:
        """P1 + bar entirely above BE and below R2 → no transition, no event."""
        ctx = _ctx()
        p1_state = TradeState(
            phase=Phase.OPEN_HALF_BE,
            qty=ctx.qty_initial // 2,
            mental_stop=ctx.entry_price,
            physical_stop=None,
        )
        bar = _bar(open_=104, high=108, low=101, close=107)  # above BE, below R2
        result = update_position_daily(p1_state, ctx, bar)
        assert result.new_state == p1_state
        assert result.events == []
        assert result.exit_action is None

    def test_p2_quiet_bar_holds(self) -> None:
        """P2 + bar above physical stop, below R2 → no transition, no event."""
        ctx = _ctx()
        p2_state = TradeState(
            phase=Phase.OPEN_HALF_BE_PHYSICAL,
            qty=ctx.qty_initial // 2,
            mental_stop=None,
            physical_stop=98.0,
        )
        bar = _bar(open_=101, high=108, low=99, close=107)  # above 98, below R2=110
        result = update_position_daily(p2_state, ctx, bar)
        assert result.new_state == p2_state
        assert result.events == []
        assert result.exit_action is None

    def test_p2_apply_gap_normal_returns_none(self) -> None:
        """P2 + normal gap (neither up past R2 nor down past stop-threshold) → None."""
        ctx = _ctx()
        p2_state = TradeState(
            phase=Phase.OPEN_HALF_BE_PHYSICAL,
            qty=ctx.qty_initial // 2,
            mental_stop=None,
            physical_stop=98.0,
        )
        bar = _bar(open_=101, high=103, low=99, close=102)
        assert apply_gap_at_open(p2_state, ctx, bar) is None

    def test_p3_apply_gap_normal_returns_none(self) -> None:
        """P3 + normal gap (open above BE - threshold) → None."""
        ctx = _ctx()
        p3_state = TradeState(
            phase=Phase.OPEN_FREE,
            qty=ctx.qty_initial // 2,
            mental_stop=None,
            physical_stop=ctx.entry_price,
        )
        bar = _bar(open_=99, high=102, low=98.5, close=101)  # open=99 > 97.5 threshold
        assert apply_gap_at_open(p3_state, ctx, bar) is None

    # -----------------------------------------------------------------
    # Supp — TRAILING phase → NotImplementedError
    # -----------------------------------------------------------------
    def test_trailing_phase_raises_not_implemented(self) -> None:
        ctx = _ctx()
        trailing_state = TradeState(
            phase=Phase.TRAILING,
            qty=50,
            mental_stop=None,
            physical_stop=ctx.entry_price,
        )
        bar = _bar(open_=101, high=102, low=100, close=101)
        with pytest.raises(NotImplementedError, match=r"TRAILING"):
            update_position_daily(trailing_state, ctx, bar)


# ===========================================================================
# §8.3 — Invariants (4 tests)
# ===========================================================================
class TestInvariants:
    def test_inv1_trade_context_frozen(self) -> None:
        """INV-1 — TradeContext is frozen; mutation raises."""
        ctx = _ctx()
        with pytest.raises(FrozenInstanceError):
            ctx.entry_price = 999.0  # type: ignore[misc]

    def test_inv1_trade_context_unchanged_after_ops(self) -> None:
        """INV-1 — running multiple ops never mutates the context."""
        ctx = _ctx()
        snapshot = dataclasses.replace(ctx)
        state = create_initial_state(ctx)
        bar = _bar(open_=100, high=101, low=99, close=100)
        update_position_daily(state, ctx, bar)
        apply_gap_at_open(state, ctx, bar)
        check_exit_via_physical_stop(state, bar)
        update_physical_stop_with_monotonicity(state, 95.0)
        # ctx fields unchanged.
        assert ctx == snapshot

    def test_inv3_random_sequence_monotone(self) -> None:
        """INV-3 — over 100 random monotonicity calls, no descent."""
        rng = random.Random(42)
        state = TradeState(
            phase=Phase.OPEN_FREE, qty=50, mental_stop=None, physical_stop=95.0
        )
        for _ in range(100):
            proposed = state.physical_stop + rng.uniform(-2.0, 2.0)  # may descend
            new_state, _event = update_physical_stop_with_monotonicity(state, proposed)
            assert new_state.physical_stop is not None
            assert new_state.physical_stop >= state.physical_stop  # INV-3
            state = new_state

    def test_inv4_no_multi_phase_transition_per_bar_outside_c4(self) -> None:
        """INV-4 — a non-gap bar never transitions more than one step at a time.

        The C4 special case (P0 → P3 directly via gap) is the
        documented exception; this test covers the non-gap path.
        """
        ctx = _ctx()
        # P0 with normal R1 hit (no gap): P0 → P1 (single step).
        state = _initial_state(ctx)
        bar = _bar(open_=100, high=106, low=99, close=105)
        result = update_position_daily(state, ctx, bar)
        assert result.new_state.phase is Phase.OPEN_HALF_BE  # P1, not P2 or P3

    def test_determinism(self) -> None:
        """Same input → same output across two consecutive calls."""
        ctx = _ctx()
        state = _initial_state(ctx)
        bar = _bar(open_=100, high=106, low=99, close=105)
        a = update_position_daily(state, ctx, bar)
        b = update_position_daily(state, ctx, bar)
        assert a == b


# ===========================================================================
# §8.4 — Input validation (3 tests)
# ===========================================================================
class TestInputValidation:
    def test_closed_state_raises(self) -> None:
        ctx = _ctx()
        closed = TradeState(
            phase=Phase.CLOSED, qty=0, mental_stop=None, physical_stop=None
        )
        bar = _bar(open_=100, high=101, low=99, close=100)
        with pytest.raises(ValueError, match=r"CLOSED"):
            update_position_daily(closed, ctx, bar)

    def test_trailing_phase_raises_not_implemented_dedicated(self) -> None:
        # Already covered in §8.2 but re-asserted under the input-validation
        # heading for §8.4 traceability.
        ctx = _ctx()
        trailing = TradeState(
            phase=Phase.TRAILING, qty=50, mental_stop=None, physical_stop=100.0
        )
        bar = _bar(open_=101, high=102, low=100, close=101)
        with pytest.raises(NotImplementedError):
            update_position_daily(trailing, ctx, bar)

    def test_malformed_bar_low_above_high_raises(self) -> None:
        ctx = _ctx()
        state = _initial_state(ctx)
        bad_bar = _bar(open_=100, high=99, low=100, close=99.5)  # low > high
        with pytest.raises(ValueError, match=r"malformed bar"):
            update_position_daily(state, ctx, bad_bar)


# ===========================================================================
# Sanity — UpdateResult shape
# ===========================================================================
class TestUpdateResultShape:
    def test_update_result_is_a_dataclass(self) -> None:
        ctx = _ctx()
        state = _initial_state(ctx)
        bar = _bar(open_=100, high=101, low=99, close=100)
        result = update_position_daily(state, ctx, bar)
        assert isinstance(result, UpdateResult)
        # Frozen.
        with pytest.raises(FrozenInstanceError):
            result.exit_action = None  # type: ignore[misc]
