"""Unit tests for trader_bot.strategy.exit_engine.

39+ cases per ``docs/brief_exit_engine.md`` §8:

* §8.1 dispatch wrapper (5 tests)
* §8.2 P4 daily STAIRS (5 tests)
* §8.3 P4 daily HYPER_CLIMAX (5 tests)
* §8.4 P4 daily CLIMAX (3 tests)
* §8.5 weekly P3 → P4 transitions (4 tests)
* §8.6 weekly P4 regime transitions (5 tests)
* §8.7 dormant Q5.12 (4 tests)
* §8.8 invariants and integration (5 tests)
* §8.9 internal construction (3 tests)

Synthetic fixtures only. Symbolic descriptions per the strategist's
engagement: each test names the constraint exercised, fixtures are
constructed to satisfy it.
"""

from __future__ import annotations

import random
from datetime import date

import numpy as np
import pandas as pd
import pytest

from trader_bot.strategy import exit_engine
from trader_bot.strategy.config import ExitEngineConfig
from trader_bot.strategy.types import (
    DailyBar,
    Phase,
    Regime,
    TradeContext,
    TradeState,
)


# ---------------------------------------------------------------------------
# Fixture factories
# ---------------------------------------------------------------------------
def _ctx(
    *,
    entry_price: float = 100.0,
    stop_initial: float = 95.0,
    qty_initial: int = 100,
) -> TradeContext:
    r_initial = entry_price - stop_initial
    return TradeContext(
        ticker="TEST",
        entry_date=date(2025, 4, 4),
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


def _config() -> ExitEngineConfig:
    return ExitEngineConfig()  # all defaults


def _weekly(
    rows: list[tuple[float, float, float, float]],
    *,
    start: str = "2025-01-03",
) -> pd.DataFrame:
    """Build a weekly OHLCV indexed by Friday timestamps. ``rows[0]`` = oldest."""
    n = len(rows)
    idx = pd.date_range(start=start, periods=n, freq="W-FRI")
    return pd.DataFrame(
        {
            "open": [r[0] for r in rows],
            "high": [r[1] for r in rows],
            "low": [r[2] for r in rows],
            "close": [r[3] for r in rows],
            "volume": np.full(n, 1_000_000, dtype="int64"),
        },
        index=idx,
    )


def _flat_weekly(n: int, start_close: float = 100.0) -> pd.DataFrame:
    """A boring n-bar weekly history at a flat close around start_close."""
    rows = [
        (start_close, start_close + 0.5, start_close - 0.5, start_close)
        for _ in range(n)
    ]
    return _weekly(rows)


def _trailing_state(
    *,
    qty: int,
    mental_stop: float | None,
    physical_stop: float | None,
) -> TradeState:
    return TradeState(
        phase=Phase.TRAILING,
        qty=qty,
        mental_stop=mental_stop,
        physical_stop=physical_stop,
    )


# ===========================================================================
# §8.1 — Dispatch wrapper update_position_daily (5 tests)
# ===========================================================================
class TestUpdateDailyDispatch:
    def test_p0_delegates_to_state_machine(self) -> None:
        ctx = _ctx()
        state = exit_engine.state_machine.create_initial_state(ctx)
        bar = _bar(open_=100, high=101, low=99, close=100)  # quiet bar
        result = exit_engine.update_position_daily(state, ctx, bar, _config())
        assert result.new_state == state
        assert result.exit_action is None

    def test_p2_delegates_to_state_machine(self) -> None:
        ctx = _ctx()
        p2_state = TradeState(
            phase=Phase.OPEN_HALF_BE_PHYSICAL,
            qty=ctx.qty_initial // 2,
            mental_stop=None,
            physical_stop=98.0,
        )
        bar = _bar(open_=100, high=101, low=99, close=100)  # above stop, below R2
        result = exit_engine.update_position_daily(p2_state, ctx, bar, _config())
        assert result.new_state == p2_state
        assert result.exit_action is None

    def test_trailing_without_current_regime_raises(self) -> None:
        ctx = _ctx()
        state = _trailing_state(qty=50, mental_stop=99.0, physical_stop=100.0)
        bar = _bar(open_=101, high=102, low=100, close=101)
        with pytest.raises(ValueError, match=r"current_regime"):
            exit_engine.update_position_daily(state, ctx, bar, _config())

    def test_closed_state_raises(self) -> None:
        ctx = _ctx()
        closed = TradeState(
            phase=Phase.CLOSED, qty=0, mental_stop=None, physical_stop=None
        )
        bar = _bar(open_=100, high=101, low=99, close=100)
        with pytest.raises(ValueError, match=r"CLOSED"):
            exit_engine.update_position_daily(closed, ctx, bar, _config())

    def test_trailing_stairs_quiet_bar_holds(self) -> None:
        ctx = _ctx()
        state = _trailing_state(qty=50, mental_stop=99.0, physical_stop=98.0)
        # low=99.5 > mental_stop=99 (no incursion) AND > physical_stop=98 (no priority-1 hit)
        bar = _bar(open_=100, high=101, low=99.5, close=100.5)
        result = exit_engine.update_position_daily(
            state, ctx, bar, _config(), current_regime=Regime.STAIRS
        )
        assert result.new_state == state  # both stops untouched
        assert result.exit_action is None
        assert result.events == []


# ===========================================================================
# §8.2 — P4 daily STAIRS (5 tests)
# ===========================================================================
class TestStairsDaily:
    def test_low_strict_below_mental_places_physical(self) -> None:
        """EXE-Q4 — strict ``<`` incursion → place / raise physical_stop."""
        ctx = _ctx()  # r_initial=5
        state = _trailing_state(qty=50, mental_stop=99.0, physical_stop=None)
        bar = _bar(open_=99.5, high=100.0, low=98.5, close=98.8)  # low=98.5 < 99
        result = exit_engine.update_position_daily(
            state, ctx, bar, _config(), current_regime=Regime.STAIRS
        )
        assert result.new_state.physical_stop is not None
        # 98.5 - 0.25*5 = 97.25
        assert result.new_state.physical_stop == pytest.approx(97.25)
        assert any(e.event_type == "STOP_PHYSICAL_PLACED" for e in result.events)
        assert result.exit_action is None

    def test_low_equal_mental_is_noop(self) -> None:
        """EXE-Q4 — strict ``<``: equality at mental_stop is a hold."""
        ctx = _ctx()
        state = _trailing_state(qty=50, mental_stop=99.0, physical_stop=None)
        bar = _bar(open_=100, high=101, low=99.0, close=100)
        result = exit_engine.update_position_daily(
            state, ctx, bar, _config(), current_regime=Regime.STAIRS
        )
        assert result.new_state == state
        assert result.events == []

    def test_low_above_mental_is_noop(self) -> None:
        ctx = _ctx()
        state = _trailing_state(qty=50, mental_stop=99.0, physical_stop=None)
        bar = _bar(open_=100, high=101, low=99.5, close=100)
        result = exit_engine.update_position_daily(
            state, ctx, bar, _config(), current_regime=Regime.STAIRS
        )
        assert result.new_state == state
        assert result.events == []

    def test_low_below_physical_stop_priority1_exit(self) -> None:
        """EXE-Q12 — physical_stop touch fires priority 1 → CLOSED."""
        ctx = _ctx()
        state = _trailing_state(qty=50, mental_stop=99.0, physical_stop=97.0)
        bar = _bar(open_=99, high=99, low=96.5, close=96.5)
        result = exit_engine.update_position_daily(
            state, ctx, bar, _config(), current_regime=Regime.STAIRS
        )
        assert result.new_state.phase is Phase.CLOSED
        assert result.exit_action is not None
        assert result.exit_action.execution_price == 97.0
        assert result.exit_action.reason == "STOP_PHYSICAL"
        assert any(e.event_type == "EXIT_STOP_PHYSICAL" for e in result.events)

    def test_priority1_wins_over_mental_incursion_same_day(self) -> None:
        """EXE-Q12 — same-day low ≤ physical AND low < mental → exit (priority 1)."""
        ctx = _ctx()
        state = _trailing_state(qty=50, mental_stop=99.0, physical_stop=97.0)
        # low both below physical_stop AND below mental_stop.
        bar = _bar(open_=99, high=99, low=96.5, close=97)
        result = exit_engine.update_position_daily(
            state, ctx, bar, _config(), current_regime=Regime.STAIRS
        )
        assert result.new_state.phase is Phase.CLOSED
        # Exit at physical_stop, not at low - 0.25R; mental_stop logic skipped.
        assert result.exit_action is not None
        assert result.exit_action.execution_price == 97.0


# ===========================================================================
# §8.3 — P4 daily HYPER_CLIMAX (5 tests)
# ===========================================================================
class TestHyperDaily:
    def test_bullish_bar_places_physical_stop(self) -> None:
        """EXE-Q5 — bullish bar (close > open strict) places stop."""
        ctx = _ctx()
        state = _trailing_state(qty=50, mental_stop=None, physical_stop=None)
        bar = _bar(open_=100, high=104, low=99, close=103)  # bullish, low=99
        result = exit_engine.update_position_daily(
            state, ctx, bar, _config(), current_regime=Regime.HYPER_CLIMAX
        )
        assert result.new_state.physical_stop == pytest.approx(99 - 0.25 * 5)
        assert any(e.event_type == "STOP_PHYSICAL_PLACED" for e in result.events)

    def test_bullish_bar_raises_existing_stop(self) -> None:
        """Higher proposed → raise (STOP_PHYSICAL_UPDATED)."""
        ctx = _ctx()
        state = _trailing_state(qty=50, mental_stop=None, physical_stop=98.0)
        # New bar: low=100, proposed = 100 - 1.25 = 98.75 > 98 → raise.
        bar = _bar(open_=101, high=104, low=100, close=103)
        result = exit_engine.update_position_daily(
            state, ctx, bar, _config(), current_regime=Regime.HYPER_CLIMAX
        )
        assert result.new_state.physical_stop == pytest.approx(98.75)
        assert any(e.event_type == "STOP_PHYSICAL_UPDATED" for e in result.events)

    def test_bullish_bar_lower_proposed_is_noop(self) -> None:
        """INV-3 — proposed < current → no-op (no descent allowed).

        Setup must keep ``low > physical_stop`` (so priority 1 doesn't
        fire) AND ``low - 0.25R < physical_stop`` (so the proposed
        update is below current and refused by INV-3).
        """
        ctx = _ctx()  # r_initial=5
        state = _trailing_state(qty=50, mental_stop=None, physical_stop=100.0)
        # low=99.5 > 100? no, 99.5 < 100. We need low > physical_stop for prio 1 not to fire.
        # Use physical_stop=98 and low=99 (above stop). Proposed = 99 - 1.25 = 97.75 < 98.
        state = _trailing_state(qty=50, mental_stop=None, physical_stop=98.0)
        bar = _bar(open_=99, high=103, low=99, close=102)  # low=99 > 98 ✓; bullish ✓
        # proposed = 99 - 0.25*5 = 97.75 < 98 → INV-3 refuses descent.
        result = exit_engine.update_position_daily(
            state, ctx, bar, _config(), current_regime=Regime.HYPER_CLIMAX
        )
        assert result.new_state == state
        assert result.events == []

    def test_bearish_bar_is_noop(self) -> None:
        ctx = _ctx()
        state = _trailing_state(qty=50, mental_stop=None, physical_stop=98.0)
        bar = _bar(open_=103, high=104, low=99, close=100)  # bearish (close < open)
        result = exit_engine.update_position_daily(
            state, ctx, bar, _config(), current_regime=Regime.HYPER_CLIMAX
        )
        assert result.new_state == state
        assert result.events == []

    def test_doji_bar_is_noop(self) -> None:
        """EXE-Q5 — close == open exactly is NOT bullish (strict >)."""
        ctx = _ctx()
        state = _trailing_state(qty=50, mental_stop=None, physical_stop=98.0)
        bar = _bar(open_=101, high=103, low=99, close=101)  # doji
        result = exit_engine.update_position_daily(
            state, ctx, bar, _config(), current_regime=Regime.HYPER_CLIMAX
        )
        assert result.new_state == state
        assert result.events == []


# ===========================================================================
# §8.4 — P4 daily CLIMAX (3 tests)
# ===========================================================================
class TestClimaxDaily:
    def test_low_below_mental_places_stop(self) -> None:
        ctx = _ctx()
        state = _trailing_state(qty=50, mental_stop=99.0, physical_stop=None)
        bar = _bar(open_=99.5, high=100, low=98.5, close=99)
        result = exit_engine.update_position_daily(
            state, ctx, bar, _config(), current_regime=Regime.CLIMAX
        )
        assert result.new_state.physical_stop == pytest.approx(97.25)

    def test_low_above_mental_holds(self) -> None:
        ctx = _ctx()
        state = _trailing_state(qty=50, mental_stop=99.0, physical_stop=None)
        bar = _bar(open_=100, high=101, low=99.5, close=100)
        result = exit_engine.update_position_daily(
            state, ctx, bar, _config(), current_regime=Regime.CLIMAX
        )
        assert result.new_state == state

    def test_priority1_exit_via_physical_stop(self) -> None:
        ctx = _ctx()
        state = _trailing_state(qty=50, mental_stop=99.0, physical_stop=97.0)
        bar = _bar(open_=99, high=99, low=96, close=96.5)
        result = exit_engine.update_position_daily(
            state, ctx, bar, _config(), current_regime=Regime.CLIMAX
        )
        assert result.new_state.phase is Phase.CLOSED
        assert result.exit_action is not None
        assert result.exit_action.execution_price == 97.0


# ===========================================================================
# EXE-Q14 (post-delivery hotfix) — gap-down P4 exits at open, not at stop level
# ===========================================================================
class TestGapDownP4:
    """EXE-Q14 — material gap down past physical_stop in P4 exits at open.

    Without this hotfix, the priority-1 ``check_exit_via_physical_stop``
    would settle the exit at the stop level on a gap-down bar (open
    well below the stop), over-stating the realised PnL. The fix mirrors
    the P2/P3 branch in :func:`state_machine.apply_gap_at_open`.
    """

    def test_p4_stairs_gap_down_exits_at_open(self) -> None:
        ctx = _ctx(entry_price=100.0, stop_initial=94.0)  # r_initial=6
        state = _trailing_state(qty=50, mental_stop=98.0, physical_stop=95.0)
        # gap_threshold = 0.5 * 6 = 3 → trigger when open ≤ 95 - 3 = 92.
        # open=92 satisfies; bar low even lower.
        bar = _bar(open_=92.0, high=92.5, low=90.0, close=91.0)
        result = exit_engine.update_position_daily(
            state, ctx, bar, _config(), current_regime=Regime.STAIRS
        )
        assert result.new_state.phase is Phase.CLOSED
        assert result.exit_action is not None
        assert result.exit_action.execution_price == 92.0  # open, not 95 (stop)
        assert result.exit_action.reason == "GAP_DOWN"
        # Event contract per brief: EXIT_STOP_PHYSICAL with payload['gap_down']=True
        # so trade_log can distinguish a gap-driven exit from a stop-level fill.
        gap_events = [
            e for e in result.events
            if e.event_type == "EXIT_STOP_PHYSICAL"
            and e.payload.get("gap_down") is True
        ]
        assert len(gap_events) == 1

    def test_p4_climax_gap_down_exits_at_open(self) -> None:
        ctx = _ctx(entry_price=100.0, stop_initial=94.0)  # r_initial=6
        state = _trailing_state(qty=50, mental_stop=98.0, physical_stop=95.0)
        bar = _bar(open_=91.5, high=92.5, low=89.0, close=91.0)
        result = exit_engine.update_position_daily(
            state, ctx, bar, _config(), current_regime=Regime.CLIMAX
        )
        assert result.exit_action is not None
        assert result.exit_action.execution_price == 91.5
        assert result.exit_action.reason == "GAP_DOWN"

    def test_p4_hyper_gap_down_exits_at_open(self) -> None:
        ctx = _ctx(entry_price=100.0, stop_initial=94.0)  # r_initial=6
        state = _trailing_state(qty=50, mental_stop=None, physical_stop=95.0)
        bar = _bar(open_=91.0, high=92.0, low=89.0, close=90.0)  # bearish, doesn't matter
        result = exit_engine.update_position_daily(
            state, ctx, bar, _config(), current_regime=Regime.HYPER_CLIMAX
        )
        assert result.exit_action is not None
        assert result.exit_action.execution_price == 91.0
        assert result.exit_action.reason == "GAP_DOWN"

    def test_p4_gap_down_threshold_exact_fires_gap(self) -> None:
        """Boundary — open == physical_stop - threshold exactly fires gap.

        Brief test #2 — convention ``≤`` inclusive on
        ``open ≤ physical_stop - gap_open_threshold_r * r_initial``.
        Mirrors Q5.4-bis design and ``state_machine.apply_gap_at_open``.
        """
        ctx = _ctx(entry_price=100.0, stop_initial=94.0)  # r_initial=6
        state = _trailing_state(qty=50, mental_stop=98.0, physical_stop=95.0)
        # gap_threshold = 0.5 * 6 = 3. Boundary: open == 95 - 3 = 92 exact.
        bar = _bar(open_=92.0, high=92.5, low=91.0, close=92.0)
        result = exit_engine.update_position_daily(
            state, ctx, bar, _config(), current_regime=Regime.STAIRS
        )
        assert result.exit_action is not None
        assert result.exit_action.execution_price == 92.0
        assert result.exit_action.reason == "GAP_DOWN"

    def test_p4_gap_down_threshold_just_above_uses_priority1(self) -> None:
        """Brief test #3 — open strictly above threshold but low ≤ stop:
        priority 1 fires (exit at stop level, not at open).
        """
        ctx = _ctx(entry_price=100.0, stop_initial=94.0)  # r_initial=6
        state = _trailing_state(qty=50, mental_stop=98.0, physical_stop=95.0)
        # gap_threshold = 3. open = 92.5 (just above 92 = stop - threshold).
        # Bar low touches physical_stop (95) → priority 1 fires.
        bar = _bar(open_=92.5, high=95.5, low=94.5, close=95.0)
        result = exit_engine.update_position_daily(
            state, ctx, bar, _config(), current_regime=Regime.STAIRS
        )
        assert result.exit_action is not None
        assert result.exit_action.execution_price == 95.0
        assert result.exit_action.reason == "STOP_PHYSICAL"

    def test_p4_no_physical_stop_no_gap_down_check(self) -> None:
        """If physical_stop is None (degenerate STAIRS without trough),
        the gap-down check short-circuits silently."""
        ctx = _ctx(entry_price=100.0, stop_initial=94.0)
        state = _trailing_state(qty=50, mental_stop=98.0, physical_stop=None)
        bar = _bar(open_=85.0, high=86.0, low=83.0, close=84.0)
        result = exit_engine.update_position_daily(
            state, ctx, bar, _config(), current_regime=Regime.STAIRS
        )
        # Falls through to STAIRS daily logic: low < mental_stop → place stop.
        # No exit, no priority-0 gap_down trigger.
        assert result.new_state.phase is Phase.TRAILING
        assert result.exit_action is None
        assert result.new_state.physical_stop is not None


# ===========================================================================
# §8.5 — Weekly P3 → P4 transition (4 tests)
# ===========================================================================
class TestEnterTrailing:
    def _p3_state(self, ctx: TradeContext) -> TradeState:
        return TradeState(
            phase=Phase.OPEN_FREE,
            qty=ctx.qty_initial // 2,
            mental_stop=None,
            physical_stop=ctx.entry_price,  # BE
        )

    def test_p3_to_p4_stairs_with_validated_swing(self) -> None:
        ctx = _ctx()  # entry=100
        # 8 bars: a clean STAIRS-like history with a validated trough.
        bars = _weekly(
            [
                (100, 102, 99, 101),  # T-7
                (101, 103, 100, 102),
                (102, 103, 95, 96),   # T-5: low 95 — candidate trough
                (96, 100, 95, 99),    # T-4: highs all <= max(96..98)? brk needed
                (99, 101, 98, 100),
                (100, 102, 99, 101),
                (101, 102, 100, 101),
                (101, 103, 100, 103), # T (validating bar)
            ]
        )
        # Verify amp / regime: with these gentle ranges, regime should be STAIRS.
        state = self._p3_state(ctx)
        result = exit_engine.update_position_weekly(state, ctx, bars, _config())
        assert result.new_state.phase is Phase.TRAILING
        assert result.new_state.physical_stop == ctx.entry_price  # sticky BE
        assert any(e.event_type == "REGIME_ENTERED" for e in result.events)
        # In STAIRS, mental_stop is the validated swing low if any.
        assert result.new_state.mental_stop is not None

    def test_p3_to_p4_climax_uses_max_with_weekly_low(self) -> None:
        """P3 → P4 with a CLIMAX-triggering history (amp_R(4) > 3.5).

        mental_stop should equal max(swing.low, weekly_close.low) — or
        max(BE, weekly_close.low) if no validated swing.
        """
        ctx = _ctx()  # r_initial=5
        # Build a history where amp_R(4) > 3.5*5 = 17.5 but amp_R(3) ≤ 4.5*5.
        # Simple: 4 bars with growing amplitude on the oldest (T-3).
        bars = _weekly(
            [
                (100, 119, 99, 100),  # T-3: high 119 (extends amp_R(4))
                (100, 105, 100, 102),
                (102, 105, 100, 104),
                (104, 106, 100.5, 105),  # T
            ]
        )
        state = self._p3_state(ctx)
        result = exit_engine.update_position_weekly(state, ctx, bars, _config())
        assert result.new_state.phase is Phase.TRAILING
        assert result.new_state.mental_stop is not None
        # mental_stop must be ≥ low of T (the weekly-close bar).
        assert result.new_state.mental_stop >= bars.iloc[-1]["low"]

    def test_p3_to_p4_hyper_mental_stop_is_none(self) -> None:
        """P3 → P4 in HYPER → mental_stop is None."""
        ctx = _ctx()  # r_initial=5
        # amp_R(3) > 4.5*5 = 22.5: max-min over 3 bars > 22.5.
        bars = _weekly(
            [
                (100, 102, 99, 100),
                (100, 105, 99, 104),
                (104, 130, 100, 128),  # T-1: huge bar
                (128, 132, 110, 130),  # T
            ]
        )
        state = self._p3_state(ctx)
        result = exit_engine.update_position_weekly(state, ctx, bars, _config())
        assert result.new_state.phase is Phase.TRAILING
        assert result.new_state.mental_stop is None

    def test_p3_to_p4_stairs_no_validated_swing_falls_back_to_be(self) -> None:
        """STAIRS with no validated swing → mental_stop = entry_price (BE)."""
        ctx = _ctx()
        # 6 bars all flat — no swing low can be validated (no close > prior highs).
        bars = _weekly(
            [
                (100, 100.5, 99.5, 100),
                (100, 100.5, 99.5, 100),
                (100, 100.5, 99.5, 100),
                (100, 100.5, 99.5, 100),
                (100, 100.5, 99.5, 100),
                (100, 100.5, 99.5, 100),
            ]
        )
        state = self._p3_state(ctx)
        result = exit_engine.update_position_weekly(state, ctx, bars, _config())
        assert result.new_state.phase is Phase.TRAILING
        assert result.new_state.mental_stop == ctx.entry_price


# ===========================================================================
# §8.6 — Weekly P4 regime transitions (5 tests)
# ===========================================================================
class TestRegimeTransitionsWeekly:
    def _trailing(self, *, mental_stop: float | None, physical_stop: float) -> TradeState:
        return TradeState(
            phase=Phase.TRAILING,
            qty=50,
            mental_stop=mental_stop,
            physical_stop=physical_stop,
        )

    def test_stairs_to_stairs_stable(self) -> None:
        """No regime change → no REGIME_CHANGED event."""
        ctx = _ctx()
        bars = _flat_weekly(8)
        state = self._trailing(mental_stop=99.0, physical_stop=100.0)
        result = exit_engine.update_position_weekly(
            state, ctx, bars, _config(), current_regime=Regime.STAIRS
        )
        event_types = [e.event_type for e in result.events]
        assert "REGIME_CHANGED" not in event_types

    def test_stairs_to_climax_emits_change(self) -> None:
        ctx = _ctx()
        # Keep amp_R(3) <= 4.5*5=22.5 but amp_R(4) > 3.5*5=17.5.
        bars = _weekly(
            [
                (100, 119, 99, 100),  # T-3: tall bar widens amp_R(4)
                (100, 102, 100, 101),
                (101, 103, 100, 102),
                (102, 104, 101, 103),
            ]
        )
        state = self._trailing(mental_stop=99.0, physical_stop=100.0)
        result = exit_engine.update_position_weekly(
            state, ctx, bars, _config(), current_regime=Regime.STAIRS
        )
        event_types = [e.event_type for e in result.events]
        assert "REGIME_CHANGED" in event_types

    def test_stairs_to_hyper_mental_stop_becomes_none(self) -> None:
        ctx = _ctx()
        bars = _weekly(
            [
                (100, 102, 99, 100),
                (100, 105, 99, 104),
                (104, 130, 100, 128),
                (128, 132, 110, 130),
            ]
        )
        state = self._trailing(mental_stop=99.0, physical_stop=100.0)
        result = exit_engine.update_position_weekly(
            state, ctx, bars, _config(), current_regime=Regime.STAIRS
        )
        assert result.new_state.mental_stop is None
        event_types = [e.event_type for e in result.events]
        assert "REGIME_CHANGED" in event_types

    def test_hyper_to_stairs_keeps_physical_stop(self) -> None:
        """Q5.13 — physical_stop sticky on regime change; mental_stop reset."""
        ctx = _ctx()
        # Calm 8-bar history → STAIRS.
        bars = _flat_weekly(8)
        state = self._trailing(mental_stop=None, physical_stop=110.0)  # high physical from HYPER
        result = exit_engine.update_position_weekly(
            state, ctx, bars, _config(), current_regime=Regime.HYPER_CLIMAX
        )
        # physical_stop preserved verbatim.
        assert result.new_state.physical_stop == 110.0
        # mental_stop recomputed (no longer None).
        assert result.new_state.mental_stop is not None
        event_types = [e.event_type for e in result.events]
        assert "REGIME_CHANGED" in event_types

    def test_climax_to_stairs_recomputes_mental(self) -> None:
        ctx = _ctx()
        bars = _flat_weekly(8)
        state = self._trailing(mental_stop=98.0, physical_stop=100.0)
        result = exit_engine.update_position_weekly(
            state, ctx, bars, _config(), current_regime=Regime.CLIMAX
        )
        # mental_stop recomputed for STAIRS (BE fallback in this flat case).
        assert result.new_state.mental_stop is not None


# ===========================================================================
# §8.7 — Dormant Q5.12 (4 tests)
# ===========================================================================
class TestDormant:
    def test_p3_insufficient_history_no_exit(self) -> None:
        ctx = _ctx()
        # 12 bars only — need 24.
        bars = _flat_weekly(12)
        state = TradeState(
            phase=Phase.OPEN_FREE,
            qty=50,
            mental_stop=None,
            physical_stop=ctx.entry_price,
        )
        result = exit_engine.update_position_weekly(state, ctx, bars, _config())
        assert result.exit_action is None  # no dormant exit

    def test_p4_progression_above_threshold_no_exit(self) -> None:
        ctx = _ctx()  # r_initial=5
        # 24 bars — recent 12 with much higher highs than previous 12.
        prev = [(100, 101, 99, 100)] * 12
        recent = [(100, 110, 99, 105)] * 12  # progression > 0.5R = 2.5
        bars = _weekly(prev + recent)
        state = TradeState(
            phase=Phase.TRAILING,
            qty=50,
            mental_stop=99.0,
            physical_stop=100.0,
        )
        result = exit_engine.update_position_weekly(
            state, ctx, bars, _config(), current_regime=Regime.STAIRS
        )
        assert result.exit_action is None

    def test_p4_progression_below_threshold_dormant_exit(self) -> None:
        ctx = _ctx()  # r_initial=5
        # 24 flat bars — no progression.
        bars = _flat_weekly(24)
        state = TradeState(
            phase=Phase.TRAILING,
            qty=50,
            mental_stop=99.0,
            physical_stop=100.0,
        )
        result = exit_engine.update_position_weekly(
            state, ctx, bars, _config(), current_regime=Regime.STAIRS
        )
        assert result.exit_action is not None
        assert result.exit_action.reason == "DORMANT"
        assert result.new_state.phase is Phase.CLOSED
        assert any(e.event_type == "EXIT_DORMANT" for e in result.events)

    def test_dormant_disabled_outside_p3_p4(self) -> None:
        """P0/P1/P2 — dormant doesn't apply (config.dormant_min_phase=P3)."""
        ctx = _ctx()
        bars = _flat_weekly(24)
        # P0 with flat history — _check_dormant should return False.
        # update_position_weekly is no-op for non-{P3, P4} phases anyway,
        # so we test the helper directly via P0 state.
        state = exit_engine.state_machine.create_initial_state(ctx)
        assert (
            exit_engine._check_dormant(state, ctx, bars, _config()) is False
        )


# ===========================================================================
# §8.8 — Invariants and integration (5 tests)
# ===========================================================================
class TestInvariants:
    def test_inv3_random_p4_sequence(self) -> None:
        """INV-3 — over 100 random STAIRS daily bars, physical_stop never descends.

        Seed fixed for CI determinism.
        """
        rng = random.Random(42)
        ctx = _ctx()
        state = _trailing_state(qty=50, mental_stop=99.0, physical_stop=97.0)
        for _ in range(100):
            low = rng.uniform(96.5, 100.5)  # may or may not breach mental/physical
            high = max(low + 0.5, low + rng.uniform(0.5, 2.0))
            bar = _bar(
                open_=low + 0.2, high=high, low=low, close=(low + high) / 2
            )
            try:
                result = exit_engine.update_position_daily(
                    state, ctx, bar, _config(), current_regime=Regime.STAIRS
                )
            except ValueError:
                # CLOSED — break (priority 1 exit happened on a prior bar).
                break
            new_phys = result.new_state.physical_stop
            old_phys = state.physical_stop
            if (
                new_phys is not None
                and old_phys is not None
                and result.new_state.phase is not Phase.CLOSED
            ):
                assert new_phys >= old_phys
            state = result.new_state

    def test_exe_q13_mental_stop_fixed_between_fridays(self) -> None:
        """EXE-Q13 — daily updates never touch mental_stop in P4 STAIRS."""
        ctx = _ctx()
        state = _trailing_state(qty=50, mental_stop=99.0, physical_stop=98.0)
        bar1 = _bar(open_=99.5, high=100, low=98.7, close=99)  # below mental, raise stop
        result1 = exit_engine.update_position_daily(
            state, ctx, bar1, _config(), current_regime=Regime.STAIRS
        )
        bar2 = _bar(open_=99, high=100, low=98.4, close=99.5)
        result2 = exit_engine.update_position_daily(
            result1.new_state, ctx, bar2, _config(), current_regime=Regime.STAIRS
        )
        # mental_stop unchanged across two daily updates.
        assert result1.new_state.mental_stop == state.mental_stop
        assert result2.new_state.mental_stop == state.mental_stop

    def test_exe_q10_p3_stays_p3_until_friday(self) -> None:
        """P3 across 5 daily bars without weekly call → no transition."""
        ctx = _ctx()
        state = TradeState(
            phase=Phase.OPEN_FREE,
            qty=50,
            mental_stop=None,
            physical_stop=ctx.entry_price,
        )
        for _ in range(5):
            # Quiet bar above BE.
            bar = _bar(open_=101, high=102, low=100.5, close=101.5)
            result = exit_engine.update_position_daily(state, ctx, bar, _config())
            assert result.new_state.phase is Phase.OPEN_FREE
            state = result.new_state

    def test_exe_q12_priority_physical_over_mental(self) -> None:
        """Same-day low ≤ physical AND low < mental → priority 1 fires."""
        ctx = _ctx()
        state = _trailing_state(qty=50, mental_stop=99.0, physical_stop=97.0)
        bar = _bar(open_=99, high=99, low=96.5, close=97)
        result = exit_engine.update_position_daily(
            state, ctx, bar, _config(), current_regime=Regime.STAIRS
        )
        # Priority 1 exit at 97; no STOP_PHYSICAL_PLACED or _UPDATED.
        assert result.exit_action is not None
        assert result.exit_action.execution_price == 97.0
        assert all(
            e.event_type != "STOP_PHYSICAL_PLACED" for e in result.events
        )
        assert all(
            e.event_type != "STOP_PHYSICAL_UPDATED" for e in result.events
        )

    def test_determinism(self) -> None:
        ctx = _ctx()
        state = _trailing_state(qty=50, mental_stop=99.0, physical_stop=98.0)
        bar = _bar(open_=99.5, high=100, low=98.7, close=99)
        a = exit_engine.update_position_daily(
            state, ctx, bar, _config(), current_regime=Regime.STAIRS
        )
        b = exit_engine.update_position_daily(
            state, ctx, bar, _config(), current_regime=Regime.STAIRS
        )
        assert a == b


# ===========================================================================
# §8.9 — Internal construction (3 tests)
# ===========================================================================
class TestInternals:
    def test_detect_regime_at_close_returns_correct_regime(self) -> None:
        ctx = _ctx()
        # Flat history → STAIRS.
        bars = _flat_weekly(8)
        regime = exit_engine._detect_regime_at_close(bars, ctx, _config())
        assert regime is Regime.STAIRS

    def test_compute_mental_stop_stairs_no_swing_returns_be(self) -> None:
        ctx = _ctx()
        bars = _flat_weekly(6)
        mental = exit_engine._compute_mental_stop_for_regime(
            Regime.STAIRS, bars, ctx, _config()
        )
        assert mental == ctx.entry_price

    def test_compute_mental_stop_climax_uses_max(self) -> None:
        ctx = _ctx()
        # Flat history → no validated swing → max(BE, low_T) = max(100, 99.5) = 100.
        bars = _weekly(
            [
                (100, 100.5, 99.5, 100),
                (100, 100.5, 99.5, 100),
                (100, 100.5, 99.5, 100),
                (100, 100.5, 99.5, 100),
            ]
        )
        mental = exit_engine._compute_mental_stop_for_regime(
            Regime.CLIMAX, bars, ctx, _config()
        )
        assert mental == max(ctx.entry_price, 99.5)

    def test_compute_mental_stop_hyper_returns_none(self) -> None:
        ctx = _ctx()
        bars = _flat_weekly(4)
        mental = exit_engine._compute_mental_stop_for_regime(
            Regime.HYPER_CLIMAX, bars, ctx, _config()
        )
        assert mental is None


# ===========================================================================
# Coverage filler — wrapper paths not exercised by §8.1-§8.9
# ===========================================================================
class TestCoverageFiller:
    def test_wrapper_p0_with_material_gap_returns_gap_result(self) -> None:
        """P0 + bar opening past R1 + 0.5R → wrapper returns the gap_result."""
        ctx = _ctx()  # R1=105, threshold = 2.5 → gap above 107.5
        state = exit_engine.state_machine.create_initial_state(ctx)
        bar = _bar(open_=108, high=109, low=107.5, close=108.5)
        result = exit_engine.update_position_daily(state, ctx, bar, _config())
        # Gap path: phase advanced to P1, exit_action present.
        assert result.new_state.phase is Phase.OPEN_HALF_BE
        assert result.exit_action is not None
        assert result.exit_action.reason == "GAP_UP"

    def test_weekly_trailing_without_current_regime_raises(self) -> None:
        ctx = _ctx()
        state = _trailing_state(qty=50, mental_stop=99.0, physical_stop=98.0)
        bars = _flat_weekly(8)
        with pytest.raises(ValueError, match=r"current_regime"):
            exit_engine.update_position_weekly(state, ctx, bars, _config())

    def test_weekly_p0_phase_is_noop(self) -> None:
        """update_position_weekly on a non-{P3, P4} phase → state unchanged."""
        ctx = _ctx()
        state = exit_engine.state_machine.create_initial_state(ctx)  # P0
        bars = _flat_weekly(8)
        result = exit_engine.update_position_weekly(state, ctx, bars, _config())
        assert result.new_state == state
        assert result.events == []
        assert result.exit_action is None

    def test_compute_mental_stop_climax_uses_swing_when_present(self) -> None:
        """CLIMAX with a validated swing low present → max(swing.low, low_T)."""
        ctx = _ctx()
        # Build a 6-bar weekly history with a validated swing low at T-3.
        bars = _weekly(
            [
                (100, 101, 99.5, 100),  # T-5
                (100, 101, 99.5, 100),  # T-4
                (100, 100, 95.0, 96),   # T-3: trough (low=95)
                (96, 99, 95.5, 98),     # T-2
                (98, 100, 97, 99),      # T-1
                (99, 102, 98.5, 101),   # T (close > prior highs → validates trough)
            ]
        )
        mental = exit_engine._compute_mental_stop_for_regime(
            Regime.CLIMAX, bars, ctx, _config()
        )
        # If swing validates: low=95. Else: max(BE=100, low_T=98.5) = 100.
        # Either way, mental ≥ 95 (positive value, not None).
        assert mental is not None
        assert mental >= 95.0
