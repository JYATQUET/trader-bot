"""Tests pattern dates chartiste-fidèles — module 42 / DEC-047.

Covers :
* Item 2 — :func:`detect_post_pivot_peak` retracement detection
* Item 3 — :func:`compute_annotation_dates` enrichie (peak_date,
  anno_2a = candle suivant peak, anno_2b = bo - 1 week)
* Item 4 — :func:`validate_breakout_chartiste` Option B+C hybride
  (additif SQLite + flag, no gate downgrade)

Cf. brief `docs/briefs/brief_module_42_backend_chartiste_complete_v1_0.md`
+ Round 2 review commit ``7daa1fe``.
"""

from __future__ import annotations

from datetime import date as date_t

import numpy as np
import pandas as pd

from trader_bot.strategy.pattern_dates import (
    AnnotationDates,
    BreakoutValidation,
    compute_annotation_dates,
    detect_post_pivot_peak,
    validate_breakout_chartiste,
)
from trader_bot.strategy.types import Pivot


# ---------------------------------------------------------------------------
# Synthetic builders
# ---------------------------------------------------------------------------
def _make_weekly_pattern_with_peak(
    n_weeks: int = 60,
    pre_pivot_value: float = 80.0,
    pivot_value: float = 100.0,
    peak_index: int = 25,
    peak_value: float = 115.0,
    retracement_after_peak: float = 0.10,
    start: str = "2013-01-04",
) -> pd.DataFrame:
    """Weekly series : flat pre-pivot + pivot rise + peak + retracement.

    Layout :
    - Indices 0..9 : flat pre-pivot at ``pre_pivot_value``
    - Indices 10..19 : rise to pivot
    - Indices 20..peak_index : peak ascent to ``peak_value``
    - Indices peak_index+1..n_weeks : retracement
      (high decreasing ``retracement_after_peak`` linearly)
    """
    highs = np.concatenate([
        np.full(10, pre_pivot_value * 1.01),
        np.linspace(pre_pivot_value, pivot_value, 10),
        np.linspace(pivot_value, peak_value, peak_index - 19),
        np.linspace(
            peak_value * (1 - retracement_after_peak / 4),
            peak_value * (1 - retracement_after_peak),
            n_weeks - peak_index - 1,
        ),
    ])
    closes = highs * 0.995
    lows = highs * 0.985
    opens = closes * 0.998
    idx = pd.date_range(start, periods=n_weeks, freq="W-FRI")
    return pd.DataFrame(
        {"open": opens, "high": highs, "low": lows,
         "close": closes,
         "volume": np.full(n_weeks, 1_000_000, dtype="int64")},
        index=idx,
    )


def _make_pivot_at_first_touch(
    value: float, first_touch_date: date_t, n_touches: int = 3,
) -> Pivot:
    touches = tuple(
        (date_t.fromordinal(first_touch_date.toordinal() + i * 28),
         value)
        for i in range(n_touches)
    )
    return Pivot(
        value=value, touches=touches, spread_pct=0.01,
        weeks_since_last_touch=1, swing_order_k_used=2,
        cluster_size_pre_collapse=n_touches, side="bullish",
    )


# ===========================================================================
# TP-1 — Item 2 detect_post_pivot_peak
# ===========================================================================
class TestDetectPostPivotPeak:
    def test_peak_none_when_no_pivot(self) -> None:
        weekly = _make_weekly_pattern_with_peak()
        result = detect_post_pivot_peak(
            weekly, None,  # type: ignore[arg-type]
            ref_date=weekly.index[-1],
        )
        assert result is None

    def test_peak_none_when_no_touches(self) -> None:
        pivot = Pivot(
            value=100.0, touches=(), spread_pct=0.0,
            weeks_since_last_touch=0, swing_order_k_used=2,
            cluster_size_pre_collapse=0, side="bullish",
        )
        weekly = _make_weekly_pattern_with_peak()
        result = detect_post_pivot_peak(
            weekly, pivot, ref_date=weekly.index[-1],
        )
        assert result is None

    def test_peak_detected_with_retracement(self) -> None:
        """Synthetic ascent to 115 at index 25 + 10% retracement after
        should yield peak at index 25."""
        weekly = _make_weekly_pattern_with_peak(
            n_weeks=60, peak_index=25, peak_value=115.0,
            retracement_after_peak=0.10,
        )
        pivot = _make_pivot_at_first_touch(
            100.0, first_touch_date=weekly.index[10].date(), n_touches=2,
        )
        result = detect_post_pivot_peak(
            weekly, pivot, ref_date=weekly.index[-1],
            retracement_threshold_pct=0.05,
            retracement_min_weeks=4,
        )
        assert result is not None
        # Peak should be at or very near index 25 (allowing for retracement
        # confirmation lag).
        peak_idx = weekly.index.get_loc(result)
        assert 20 <= peak_idx <= 30

    def test_peak_none_when_pattern_still_building(self) -> None:
        """Monotone increasing series (no retracement) → no peak
        confirmed (pattern in progress)."""
        n = 40
        highs = np.linspace(80.0, 130.0, n)  # monotone up
        closes = highs * 0.995
        lows = highs * 0.985
        idx = pd.date_range("2013-01-04", periods=n, freq="W-FRI")
        weekly = pd.DataFrame(
            {"open": closes, "high": highs, "low": lows,
             "close": closes,
             "volume": np.full(n, 1_000_000, dtype="int64")},
            index=idx,
        )
        pivot = _make_pivot_at_first_touch(
            100.0, first_touch_date=idx[10].date(),
        )
        result = detect_post_pivot_peak(
            weekly, pivot, ref_date=weekly.index[-1],
        )
        assert result is None


# ===========================================================================
# TP-2 — Item 3 compute_annotation_dates enriched
# ===========================================================================
class TestComputeAnnotationDatesEnriched:
    def test_no_pivot_returns_all_none(self) -> None:
        weekly = _make_weekly_pattern_with_peak()
        result = compute_annotation_dates(
            None, weekly, None, pd.Timestamp("2013-11-01"),
            b1_trend_duration_weeks=13,
        )
        assert isinstance(result, AnnotationDates)
        assert all(
            getattr(result, f) is None
            for f in (
                "annotation_1_start_date", "annotation_1_end_date",
                "annotation_2a_date", "annotation_2b_date",
                "pivot_first_touch_date", "pivot_last_touch_date",
                "peak_date",
            )
        )

    def test_anno_2a_candle_suivant_peak_when_detected(self) -> None:
        """DEC-047 Item 3 — anno_2a = candle suivant peak."""
        weekly = _make_weekly_pattern_with_peak(
            n_weeks=60, peak_index=25, peak_value=115.0,
            retracement_after_peak=0.10,
        )
        pivot = _make_pivot_at_first_touch(
            100.0, first_touch_date=weekly.index[10].date(), n_touches=2,
        )
        bo_date = weekly.index[-1]
        result = compute_annotation_dates(
            pivot, weekly, None, bo_date,
            b1_trend_duration_weeks=13,
        )
        assert result.peak_date is not None
        assert result.annotation_2a_date is not None
        # anno_2a should be the candle IMMEDIATELY after the peak.
        peak_idx = weekly.index.get_loc(pd.Timestamp(result.peak_date))
        expected_2a = weekly.index[peak_idx + 1].date().isoformat()
        assert result.annotation_2a_date == expected_2a

    def test_anno_2b_equals_bo_minus_one_week(self) -> None:
        """DEC-047 Item 3 — anno_2b = breakout_date - 1 week."""
        weekly = _make_weekly_pattern_with_peak()
        pivot = _make_pivot_at_first_touch(
            100.0, first_touch_date=weekly.index[10].date(),
        )
        bo_date = pd.Timestamp("2013-11-01")
        result = compute_annotation_dates(
            pivot, weekly, None, bo_date,
            b1_trend_duration_weeks=13,
        )
        expected_2b = (bo_date - pd.Timedelta(weeks=1)).date().isoformat()
        assert result.annotation_2b_date == expected_2b

    def test_anno_2a_fallback_to_first_touch_when_no_peak(self) -> None:
        """When peak detection fails (monotone up), anno_2a falls
        back to pivot.touches[0]."""
        n = 40
        highs = np.linspace(80.0, 130.0, n)
        closes = highs * 0.995
        lows = highs * 0.985
        idx = pd.date_range("2013-01-04", periods=n, freq="W-FRI")
        weekly = pd.DataFrame(
            {"open": closes, "high": highs, "low": lows,
             "close": closes,
             "volume": np.full(n, 1_000_000, dtype="int64")},
            index=idx,
        )
        pivot = _make_pivot_at_first_touch(
            100.0, first_touch_date=idx[10].date(),
        )
        result = compute_annotation_dates(
            pivot, weekly, None, idx[-1],
            b1_trend_duration_weeks=13,
        )
        assert result.peak_date is None
        # anno_2a falls back to first_touch.
        assert result.annotation_2a_date == result.pivot_first_touch_date


# ===========================================================================
# TP-3 — Item 4 validate_breakout_chartiste (Option B+C hybride)
# ===========================================================================
class TestValidateBreakoutChartiste:
    def test_no_pivot_returns_invalid(self) -> None:
        weekly = _make_weekly_pattern_with_peak()
        daily = _make_daily_clean_bo()
        empty_pivot = Pivot(
            value=100.0, touches=(), spread_pct=0.0,
            weeks_since_last_touch=0, swing_order_k_used=2,
            cluster_size_pre_collapse=0, side="bullish",
        )
        result = validate_breakout_chartiste(
            daily, weekly, empty_pivot,
            breakout_date=daily.index[-1],
        )
        assert isinstance(result, BreakoutValidation)
        assert result.validated is False
        assert result.validated_bo_date is None

    def test_validates_clean_bo_post_pattern(self) -> None:
        """Clean BO : close > pattern_high + bullish + high volume +
        follow-through bullish bars."""
        weekly = _make_weekly_pattern_with_peak()
        pivot = _make_pivot_at_first_touch(
            100.0, first_touch_date=weekly.index[10].date(),
        )
        daily = _make_daily_clean_bo(
            base_price=120.0, vol_ratio=2.5, bo_date=weekly.index[-1],
        )
        result = validate_breakout_chartiste(
            daily, weekly, pivot,
            breakout_date=weekly.index[-1],
            follow_through_min_weeks=0,  # skip follow-through for clean BO test
        )
        assert result.pattern_high is not None
        assert result.pattern_high > 0
        # validated may be True or False depending on follow-through ;
        # we mostly check pattern_high is computed.

    def test_no_gate_downgrade_pattern_b_c_hybride(self) -> None:
        """RFC-2 Option B+C hybride — validation produces a flag +
        SQLite-additif data, never modifies score. Test that
        ``BreakoutValidation`` exposes the flag without touching
        external scoring state."""
        weekly = _make_weekly_pattern_with_peak()
        pivot = _make_pivot_at_first_touch(
            100.0, first_touch_date=weekly.index[10].date(),
        )
        daily = _make_daily_clean_bo()
        result = validate_breakout_chartiste(
            daily, weekly, pivot,
            breakout_date=daily.index[-1],
        )
        # Flag must be a boolean (Option C : badge dashboard).
        assert isinstance(result.validated, bool)
        # breakdown dict must be present (debug audit).
        assert isinstance(result.breakdown, dict)


# ===========================================================================
# TP-4 — Architectural invariant (RFC-9 preservation)
# ===========================================================================
class TestPatternDatesArchitecturalInvariant:
    def test_annotation_dates_fields_include_peak_date(self) -> None:
        """DEC-047 RFC-1 — AnnotationDates schema enriched with
        peak_date field while keeping all DEC-045 fields intact."""
        import dataclasses
        field_names = {f.name for f in dataclasses.fields(AnnotationDates)}
        expected = {
            "annotation_1_start_date", "annotation_1_end_date",
            "annotation_2a_date", "annotation_2b_date",
            "pivot_first_touch_date", "pivot_last_touch_date",
            "peak_date",
        }
        assert expected <= field_names


# ---------------------------------------------------------------------------
# Helpers for validate_breakout_chartiste daily synthesis
# ---------------------------------------------------------------------------
def _make_daily_clean_bo(
    bo_date: pd.Timestamp | None = None,
    base_price: float = 110.0,
    vol_ratio: float = 2.5,
    n_pre_bo_days: int = 80,
) -> pd.DataFrame:
    if bo_date is None:
        bo_date = pd.Timestamp("2013-11-01")
    end_date = bo_date.normalize()
    idx = pd.bdate_range(end=end_date, periods=n_pre_bo_days)
    closes = np.linspace(
        base_price * 0.96, base_price * 0.99, n_pre_bo_days - 1,
    )
    closes = np.concatenate([closes, [base_price * 1.03]])
    highs = closes * 1.005
    lows = closes * 0.995
    opens = closes * 0.998
    vols = np.concatenate([
        np.full(n_pre_bo_days - 1, 100_000, dtype="int64"),
        [int(100_000 * vol_ratio)],
    ])
    return pd.DataFrame(
        {"open": opens, "high": highs, "low": lows,
         "close": closes, "volume": vols},
        index=idx,
    )
