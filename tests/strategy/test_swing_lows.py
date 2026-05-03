"""Unit tests for trader_bot.strategy.swing_lows.

Cover the 11 mandatory cases from ``docs/brief_swing_lows.md`` §7.
Synthetic fixtures only — Q5 §10 anchors (NVDA / ENPH / AAPL) are
reserved for manual TV validation by the owner, not for unit tests.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from trader_bot.strategy.swing_lows import find_validated_swing_low
from trader_bot.strategy.types import SwingLow


# ---------------------------------------------------------------------------
# Fixture factory
# ---------------------------------------------------------------------------
def _make_weekly_bars(
    lows: list[float],
    closes: list[float],
    highs: list[float] | None = None,
    *,
    start: str = "2025-01-03",
) -> pd.DataFrame:
    """Build a weekly OHLCV DataFrame indexed by Friday timestamps.

    ``lows``, ``closes`` (and ``highs`` if provided) are aligned by
    position, with ``[0]`` = oldest week. The last entry is the
    "validating bar" T; preceding entries form the lookback.

    ``highs`` defaults to ``[max(close, low) + 0.5 for ...]`` so the
    series is internally consistent for test cases that don't care
    about specific high values.
    """
    n = len(lows)
    assert len(closes) == n, "lows and closes must have the same length"
    if highs is None:
        highs = [max(c, lo) + 0.5 for c, lo in zip(closes, lows, strict=True)]
    else:
        assert len(highs) == n, "highs must align with lows/closes"

    idx = pd.date_range(start=start, periods=n, freq="W-FRI")
    opens = [(c + lo) / 2.0 for c, lo in zip(closes, lows, strict=True)]
    return pd.DataFrame(
        {
            "open": opens,
            "high": highs,
            "low": lows,
            "close": closes,
            "volume": np.full(n, 1_000_000, dtype="int64"),
        },
        index=idx,
    )


# ===========================================================================
# 11 mandatory cases
# ===========================================================================
class TestFindValidatedSwingLow:
    """Brief §7 — eleven mandatory cases."""

    # -----------------------------------------------------------------
    # 1 — Nominal: trough at T-3, validated cleanly
    # -----------------------------------------------------------------
    def test_nominal_trough_3_bars_back(self) -> None:
        # 6 bars: T-5, T-4, T-3, T-2, T-1, T. Trough at T-3 (low=95).
        # Highs in [T-2, T-1] are 100 and 103 → max_high_between = 103.
        # close_T = 104 > 103 ✓ and > close_t_star=96 ✓.
        bars = _make_weekly_bars(
            lows=[100.0, 99.0, 95.0, 98.0, 99.0, 99.0],
            closes=[101.0, 100.0, 96.0, 99.0, 100.0, 104.0],
            highs=[102.0, 101.0, 97.0, 100.0, 103.0, 105.0],
        )
        as_of = bars.index[-1]
        result = find_validated_swing_low(bars, as_of=as_of, k_max=5)

        assert result is not None
        assert result.low == pytest.approx(95.0)
        assert result.bar_date == bars.index[-4]  # T-3
        assert result.validated_at == as_of

    # -----------------------------------------------------------------
    # 2 — close(T) ≤ close(t_star) ⇒ rejected
    # -----------------------------------------------------------------
    def test_rejected_when_close_below_trough_close(self) -> None:
        # Trough candidate at T-2 (close=98). close_T=97 → fails cond. 3.
        bars = _make_weekly_bars(
            lows=[100.0, 99.0, 95.0, 98.0],
            closes=[101.0, 100.0, 98.0, 97.0],
        )
        as_of = bars.index[-1]
        assert find_validated_swing_low(bars, as_of=as_of, k_max=3) is None

    # -----------------------------------------------------------------
    # 3 — close(T) ≤ max_high_between ⇒ rejected
    # -----------------------------------------------------------------
    def test_rejected_when_close_below_max_high_between(self) -> None:
        # Trough at T-2 (low=95). T-1 has high=110; close_T=108 ≤ 110
        # ⇒ condition 2 (close > max_high_between) fails.
        bars = _make_weekly_bars(
            lows=[100.0, 95.0, 98.0, 99.0],
            closes=[101.0, 96.0, 99.0, 108.0],
            highs=[102.0, 97.0, 110.0, 109.0],
        )
        as_of = bars.index[-1]
        assert find_validated_swing_low(bars, as_of=as_of, k_max=3) is None

    # -----------------------------------------------------------------
    # 4 — SWING-Q2 edge: t_star = T-1, between-window empty, validates
    # -----------------------------------------------------------------
    def test_q2_edge_t_star_is_t_minus_one_validates(self) -> None:
        # k_max=3, the only minimum is the immediately previous bar.
        # Between-window is empty (t_star = T-1) → vacuous truth.
        # close_T must beat close_t_star.
        bars = _make_weekly_bars(
            lows=[100.0, 99.0, 98.0, 95.0, 99.0],
            closes=[100.0, 99.5, 98.5, 96.0, 100.0],
        )
        as_of = bars.index[-1]
        result = find_validated_swing_low(bars, as_of=as_of, k_max=3)

        assert result is not None
        assert result.bar_date == bars.index[-2]  # T-1
        assert result.low == pytest.approx(95.0)

    # -----------------------------------------------------------------
    # 5 — SWING-Q2 edge: t_star = T-1 but close_T ≤ close_t_star
    # -----------------------------------------------------------------
    def test_q2_edge_t_star_is_t_minus_one_close_too_low(self) -> None:
        # Same shape, but close_T = close_t_star → fails condition 3.
        bars = _make_weekly_bars(
            lows=[100.0, 99.0, 98.0, 95.0, 99.0],
            closes=[100.0, 99.5, 98.5, 96.0, 96.0],
        )
        as_of = bars.index[-1]
        assert find_validated_swing_low(bars, as_of=as_of, k_max=3) is None

    # -----------------------------------------------------------------
    # 6 — Tie-break left-strict: oldest of two equal lows wins
    # -----------------------------------------------------------------
    def test_tie_break_left_strict(self) -> None:
        # Two bars in the window share low=95. Window covers T-5..T-1.
        # Oldest among the ties (the earlier index) must win.
        bars = _make_weekly_bars(
            lows=[100.0, 95.0, 98.0, 95.0, 99.0, 99.0],
            closes=[101.0, 96.0, 99.0, 96.0, 100.0, 105.0],
            highs=[102.0, 97.0, 100.0, 97.0, 101.0, 106.0],
        )
        as_of = bars.index[-1]
        result = find_validated_swing_low(bars, as_of=as_of, k_max=5)

        assert result is not None
        # Expected: the earliest bar with low=95, i.e. position 1 = T-4.
        assert result.bar_date == bars.index[1]
        assert result.low == pytest.approx(95.0)

    # -----------------------------------------------------------------
    # 7 — SWING-Q4: insufficient history → silent None
    # -----------------------------------------------------------------
    def test_q4_insufficient_history_returns_none_silently(self) -> None:
        # Only 4 bars total, k_max=5 ⇒ need ≥ 6 ⇒ None.
        bars = _make_weekly_bars(
            lows=[100.0, 99.0, 98.0, 99.0],
            closes=[101.0, 100.0, 99.0, 102.0],
        )
        as_of = bars.index[-1]
        # No raise, no log assertion (the function is pure-no-IO).
        assert find_validated_swing_low(bars, as_of=as_of, k_max=5) is None

    # -----------------------------------------------------------------
    # 8 — SWING-Q5: as_of earlier than index[-1] → ValueError
    # -----------------------------------------------------------------
    def test_q5_as_of_before_last_index_raises(self) -> None:
        bars = _make_weekly_bars(
            lows=[100.0, 99.0, 98.0, 95.0, 99.0, 100.0],
            closes=[101.0, 100.0, 99.0, 96.0, 100.0, 105.0],
        )
        as_of = bars.index[-2]  # earlier than last
        with pytest.raises(ValueError, match=r"must equal weekly_bars\.index"):
            find_validated_swing_low(bars, as_of=as_of, k_max=3)

    # -----------------------------------------------------------------
    # 9 — SWING-Q5: as_of not in the index at all → ValueError
    # -----------------------------------------------------------------
    def test_q5_as_of_not_in_index_raises(self) -> None:
        bars = _make_weekly_bars(
            lows=[100.0, 99.0, 98.0, 99.0],
            closes=[101.0, 100.0, 99.0, 102.0],
        )
        as_of = pd.Timestamp("2099-12-31")  # absent on purpose
        with pytest.raises(ValueError, match=r"must equal weekly_bars\.index"):
            find_validated_swing_low(bars, as_of=as_of, k_max=3)

    # -----------------------------------------------------------------
    # 10 — k_max parameter: smaller window changes the result
    # -----------------------------------------------------------------
    def test_kmax_smaller_window_changes_result(self) -> None:
        # Same fixture as test #1; with k_max=2 the window covers only
        # T-2 and T-1, so the deep low at T-3 is invisible.
        bars = _make_weekly_bars(
            lows=[100.0, 99.0, 95.0, 98.0, 99.0, 99.0],
            closes=[101.0, 100.0, 96.0, 99.0, 100.0, 104.0],
            highs=[102.0, 101.0, 97.0, 100.0, 103.0, 105.0],
        )
        as_of = bars.index[-1]

        result_k5 = find_validated_swing_low(bars, as_of=as_of, k_max=5)
        result_k2 = find_validated_swing_low(bars, as_of=as_of, k_max=2)

        assert result_k5 is not None
        assert result_k5.low == pytest.approx(95.0)

        # k_max=2: window = {T-2, T-1}. Trough = T-2 (low=98).
        # close_T=104 > close_t_star=99 ✓; max_high_between (only T-1) = 103.
        # close_T=104 > 103 ✓ → validated, but at T-2 with low=98.
        assert result_k2 is not None
        assert result_k2.low == pytest.approx(98.0)
        assert result_k2.bar_date == bars.index[-3]  # T-2

        assert result_k5.bar_date != result_k2.bar_date

    # -----------------------------------------------------------------
    # 11 — Determinism: two calls on the same input return equal results
    # -----------------------------------------------------------------
    def test_determinism(self) -> None:
        bars = _make_weekly_bars(
            lows=[100.0, 99.0, 95.0, 98.0, 99.0, 99.0],
            closes=[101.0, 100.0, 96.0, 99.0, 100.0, 104.0],
            highs=[102.0, 101.0, 97.0, 100.0, 103.0, 105.0],
        )
        as_of = bars.index[-1]
        a = find_validated_swing_low(bars, as_of=as_of, k_max=5)
        b = find_validated_swing_low(bars, as_of=as_of, k_max=5)

        assert isinstance(a, SwingLow)
        assert isinstance(b, SwingLow)
        assert a == b
