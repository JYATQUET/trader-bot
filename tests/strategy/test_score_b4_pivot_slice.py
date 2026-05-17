"""Tests bug fix `_score_b4_pivot` slice à `<= ref_date` — module 41-bis / DEC-046bis.

Covers :
* RFC-1 / Item 2 — `_score_b4_pivot` slices weekly to ``[:ref_date]``
  before calling ``pivot_detector``.
* RFC-3 / Item 4 — 4 NEW tests :
    1. ``test_b4_slices_weekly_to_ref_date`` — mock pivot_detector
       asserts the input dataframe is bounded by ``ref_date``.
    2. ``test_b4_pre_fix_bug_repro`` — sentinel proving the pre-fix
       failure mode (full weekly → wrong scan window → None) is now
       impossible after the fix.
    3. ``test_b4_cluster_b_nov2013_synthetic_with_2025_tail`` —
       empirical regression for DEC-046 OBLIGATOIRE #4 cluster
       Corticeira B (touches around index 50-70, plate tail
       2014-2025, ref_date=2013-11-15 ⇒ pivot ≈ 2.10).
    4. ``test_compute_signal_score_propagates_ref_date_to_b4`` —
       end-to-end via ``compute_signal_score`` confirming caller
       update.
* RFC-2 bonus — ``test_filter_b_scoring_helpers_accept_ref_date``
  architectural invariant via ``inspect.signature`` (every Filter B
  ``_score_*`` helper must accept ``ref_date``).

Cf. brief `docs/briefs/brief_module_41bis_score_b4_pivot_slice_v1_0.md`
and Round 2 review commit ``0cbdc81``.
"""

from __future__ import annotations

import inspect
from datetime import date as date_t
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from trader_bot.strategy.config import (
    StrategyConfig,
    load_strategy_config,
)
from trader_bot.strategy.pivot import detect_pivot_horizontal
from trader_bot.strategy.scoring import (
    _score_b1_trend,
    _score_b2_personnalite,
    _score_b4_pivot,
    _score_b5_bb_stables,
    _score_b6_micro_base,
    compute_signal_score,
)
from trader_bot.strategy.types import Pivot

V2_YAML = Path("configs/strategy_shl_us_v2.0.yaml")


@pytest.fixture(scope="module")
def config_v2() -> StrategyConfig:
    return load_strategy_config(V2_YAML)


# ---------------------------------------------------------------------------
# Helpers — synthetic builders covering the bug scenario.
# ---------------------------------------------------------------------------
def _make_weekly_with_touches_then_tail(
    pivot_value: float,
    n_total_weeks: int,
    touch_indices: tuple[int, ...],
    tail_low_value: float,
) -> pd.DataFrame:
    """Weekly series with pivot touches followed by a plate tail.

    Replicates the COR.LS cluster B backfill scenario : touches form
    a pattern in the past (indices 50-70 ≈ 2013), then a flat tail
    (indices 100+ ≈ 2014-2025) where the pivot is no longer relevant.

    Pre-fix bug : pivot_detector(weekly_full) scans the most recent
    ``lookback_weeks`` (= the tail) → no pivot at ``pivot_value``.
    Post-fix : pivot_detector(weekly_sliced[:ref_date]) scans the
    pre-BO window → pivot detected at ``pivot_value``.
    """
    closes = np.full(n_total_weeks, tail_low_value, dtype=float)
    highs = closes * 1.005
    lows = closes * 0.99
    for idx in touch_indices:
        highs[idx] = pivot_value
        closes[idx] = pivot_value * 0.998
    idx = pd.date_range("2012-01-06", periods=n_total_weeks, freq="W-FRI")
    return pd.DataFrame(
        {"open": closes, "high": highs, "low": lows,
         "close": closes,
         "volume": np.full(n_total_weeks, 1_000_000, dtype="int64")},
        index=idx,
    )


def _make_daily_minimal(
    start: str = "2012-06-01", n: int = 200, base: float = 100.0,
) -> pd.DataFrame:
    idx = pd.date_range(start=start, periods=n, freq="B")
    closes = np.full(n, base, dtype=float)
    return pd.DataFrame(
        {"open": closes, "high": closes * 1.01, "low": closes * 0.99,
         "close": closes,
         "volume": np.full(n, 100_000, dtype="int64")},
        index=idx,
    )


def _make_pivot(value: float = 100.0, n_touches: int = 3) -> Pivot:
    touches = tuple(
        (date_t(2013, 1, 7 + i), value) for i in range(n_touches)
    )
    return Pivot(
        value=value, touches=touches, spread_pct=0.01,
        weeks_since_last_touch=1, swing_order_k_used=2,
        cluster_size_pre_collapse=n_touches, side="bullish",
    )


# ===========================================================================
# TS-B4-1 — RFC-3 test #1 : slicing happens before pivot_detector
# ===========================================================================
class TestB4SlicesWeeklyToRefDate:
    def test_b4_slices_weekly_before_calling_detector(self) -> None:
        """Mock pivot_detector asserts the input weekly is bounded."""
        ref_date = pd.Timestamp("2013-11-15")
        captured: dict = {}

        def _spy_detector(weekly: pd.DataFrame):
            captured["max_index"] = weekly.index.max()
            captured["n_rows"] = len(weekly)
            return _make_pivot(2.10, n_touches=3)

        weekly = _make_weekly_with_touches_then_tail(
            pivot_value=2.10, n_total_weeks=700,
            touch_indices=(70, 85, 95), tail_low_value=1.50,
        )
        # Full weekly spans 2012-01-06 through ~2025 — way past ref_date.
        assert weekly.index.max() > ref_date

        score, value, _reason = _score_b4_pivot(
            weekly, _spy_detector, max_score=10, ref_date=ref_date,
        )
        # Detector saw a bounded window.
        assert captured["max_index"] <= ref_date
        # Sliced row count strictly less than the full weekly.
        assert captured["n_rows"] < len(weekly)
        assert score == 10  # 3 touches ≥ 3 → max
        assert value["pivot_value"] == pytest.approx(2.10)


# ===========================================================================
# TS-B4-2 — RFC-3 test #2 : pre-fix bug repro sentinel
# ===========================================================================
class TestB4PreFixBugRepro:
    def test_b4_unsliced_scenario_real_detector_returns_none(
        self, config_v2: StrategyConfig,
    ) -> None:
        """Sentinel : if the slice were skipped, the real pivot
        detector on the full weekly would scan the tail (no touches)
        and return None. This proves the pre-fix bug behaviour exists
        in the underlying detector — and that the fix's slicing is
        what saves us.
        """
        weekly = _make_weekly_with_touches_then_tail(
            pivot_value=2.10, n_total_weeks=700,
            touch_indices=(70, 85, 95), tail_low_value=1.50,
        )
        cfg_b4 = config_v2.charter_v2_lsl.filter_b_pattern.b4_pivot

        # PRE-FIX behaviour : detector on FULL weekly (no slice).
        pivot_unsliced = detect_pivot_horizontal(
            weekly,
            lookback_weeks=cfg_b4.lookback_weeks,
            min_touches=cfg_b4.min_touches,
            max_spread_pct=cfg_b4.max_spread_pct,
            min_separation_weeks=cfg_b4.min_separation_weeks,
            side="bullish",
            min_pattern_weeks=cfg_b4.min_pattern_weeks,
        )
        # Tail is flat plate at 2.50 → no touches at 2.10 in the
        # recent lookback_weeks window → no pivot.
        assert pivot_unsliced is None

        # POST-FIX behaviour : slice to ref_date capturing touches.
        ref_date = pd.Timestamp("2013-11-15")
        weekly_sliced = weekly.loc[weekly.index <= ref_date]
        pivot_sliced = detect_pivot_horizontal(
            weekly_sliced,
            lookback_weeks=cfg_b4.lookback_weeks,
            min_touches=cfg_b4.min_touches,
            max_spread_pct=cfg_b4.max_spread_pct,
            min_separation_weeks=cfg_b4.min_separation_weeks,
            side="bullish",
            min_pattern_weeks=cfg_b4.min_pattern_weeks,
        )
        # Sliced window contains touches at 2.10 → pivot detected.
        assert pivot_sliced is not None
        assert pivot_sliced.value == pytest.approx(2.10, rel=0.05)


# ===========================================================================
# TS-B4-3 — RFC-3 test #3 : cluster B regression synthetic
# ===========================================================================
class TestB4ClusterBNov2013Synthetic:
    def test_b4_cluster_b_nov2013_synthetic_with_2025_tail(
        self, config_v2: StrategyConfig,
    ) -> None:
        """DEC-046 #4 OBLIGATOIRE — synthetic cluster B regression.

        Replicates the COR.LS Cluster B nov 2013 scenario inside a
        weekly dataframe spanning 2012-01-06 through ~2025. Touches
        at indices 60/80/95 form the chartiste pivot 2.10. Tail
        (indices 100+) is a flat plate at 2.50 — no touches at 2.10.

        Pre-fix : ``_score_b4_pivot(weekly_full, ...)`` would scan
        the tail and return ``pivot_value=None``.
        Post-fix : slice to ref_date=2013-11-15 ⇒ touches captured
        ⇒ pivot ≈ 2.10 detected, score 10/10.
        """
        weekly = _make_weekly_with_touches_then_tail(
            pivot_value=2.10, n_total_weeks=700,
            touch_indices=(70, 85, 95), tail_low_value=1.50,
        )
        ref_date = pd.Timestamp("2013-11-15")

        cfg_b4 = config_v2.charter_v2_lsl.filter_b_pattern.b4_pivot

        def _v2_detector(w: pd.DataFrame):
            try:
                return detect_pivot_horizontal(
                    w,
                    lookback_weeks=cfg_b4.lookback_weeks,
                    min_touches=cfg_b4.min_touches,
                    max_spread_pct=cfg_b4.max_spread_pct,
                    min_separation_weeks=cfg_b4.min_separation_weeks,
                    side="bullish",
                    min_pattern_weeks=cfg_b4.min_pattern_weeks,
                )
            except Exception:
                return None

        score, value, _reason = _score_b4_pivot(
            weekly, _v2_detector, max_score=10, ref_date=ref_date,
        )
        assert value["pivot_value"] is not None, (
            "Cluster B regression : pivot must be detected post-fix"
        )
        assert value["pivot_value"] == pytest.approx(2.10, rel=0.05)
        assert score == 10  # ≥3 touches


# ===========================================================================
# TS-B4-4 — RFC-3 test #4 : end-to-end propagation via compute_signal_score
# ===========================================================================
class TestComputeSignalScorePropagatesRefDate:
    def test_compute_signal_score_propagates_ref_date_to_b4(
        self, config_v2: StrategyConfig,
    ) -> None:
        """End-to-end : compute_signal_score(weekly_full, ref_date=...)
        triggers _score_b4_pivot with ref_date AND yields a non-None
        pivot_value in the b4 criterion breakdown.
        """
        weekly = _make_weekly_with_touches_then_tail(
            pivot_value=2.10, n_total_weeks=700,
            touch_indices=(70, 85, 95), tail_low_value=1.50,
        )
        # daily can be sparse — b6 will skip or zero ; we only need
        # b4 to be populated correctly for this end-to-end check.
        daily = _make_daily_minimal(start="2012-06-01", n=500, base=2.50)

        ref_date = pd.Timestamp("2013-11-15")
        cfg_b4 = config_v2.charter_v2_lsl.filter_b_pattern.b4_pivot

        def _detector(w: pd.DataFrame):
            try:
                return detect_pivot_horizontal(
                    w,
                    lookback_weeks=cfg_b4.lookback_weeks,
                    min_touches=cfg_b4.min_touches,
                    max_spread_pct=cfg_b4.max_spread_pct,
                    min_separation_weeks=cfg_b4.min_separation_weeks,
                    side="bullish",
                    min_pattern_weeks=cfg_b4.min_pattern_weeks,
                )
            except Exception:
                return None

        score = compute_signal_score(
            weekly, daily, pivot=None,
            config=config_v2,
            ref_date=ref_date,
            breakout_date=ref_date,
            pivot_detector=_detector,
        )
        b4_crit = next(
            c for c in score.breakdown if c.name == "b4"
        )
        assert b4_crit.value["pivot_value"] is not None, (
            "End-to-end : b4 criterion must surface a real pivot "
            "value when ref_date is correctly propagated."
        )
        assert b4_crit.value["pivot_value"] == pytest.approx(
            2.10, rel=0.05,
        )


# ===========================================================================
# TS-B4-5 — RFC-2 bonus : architectural invariant via inspect.signature
# ===========================================================================
class TestFilterBHelpersArchitecturalInvariant:
    """RFC-2 bonus defensive test — every Filter B `_score_*` helper
    must accept ``ref_date`` so future helpers can't silently
    re-introduce the unsliced-weekly bug.

    ``_score_b3_pattern_type`` is exempt : it takes a pre-detected
    pattern dataclass (no weekly access).
    """

    _FILTER_B_HELPERS = (
        _score_b1_trend,
        _score_b2_personnalite,
        _score_b4_pivot,
        _score_b5_bb_stables,
        _score_b6_micro_base,
    )

    @pytest.mark.parametrize("helper", _FILTER_B_HELPERS)
    def test_helper_accepts_ref_date(self, helper) -> None:
        sig = inspect.signature(helper)
        assert "ref_date" in sig.parameters, (
            f"{helper.__name__} must accept a ``ref_date`` parameter "
            f"(architectural invariant — prevents unsliced-weekly bug "
            f"regression, cf. DEC-046bis module 41-bis)."
        )

    def test_b4_ref_date_is_kwarg_only_required(self) -> None:
        """RFC-4 — ``ref_date`` must be keyword-only AND required
        (no default) to prevent silent bug re-introduction."""
        sig = inspect.signature(_score_b4_pivot)
        ref_date_param = sig.parameters["ref_date"]
        assert ref_date_param.kind == inspect.Parameter.KEYWORD_ONLY
        assert ref_date_param.default is inspect.Parameter.empty
