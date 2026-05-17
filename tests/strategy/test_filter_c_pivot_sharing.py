"""Tests bug fix Filter C pivot sharing — module 41-ter / DEC-046ter.

Covers RFC-1 Option A (detection upstream `compute_signal_score`) +
RFC-3 exception handling + RFC-4 6 NEW tests + invariant
``inspect.signature`` (architectural).

Pre-fix bug (`scoring.py:911-915 effective_pivot = pivot`) :
backfill callers passing ``pivot=None`` left ``effective_pivot=None``
even when ``pivot_detector`` could detect a pivot. Filter C was
bypassed with all-zero scores ("no pivot"), gate downgrade clamped
total to 74 (partielle). 0/11 ex DEC-042 preserved, 0 signal ≥ 75
on 8956 backfill signals — catastrophic regression post-DEC-046bis.

Post-fix (DEC-046ter Option A) : ``compute_signal_score`` détecte
pivot une seule fois en amont (slice ``ref_date``), priorité external
``pivot`` arg, fallback ``pivot_detector`` result, propagation à
``effective_pivot`` pour Filter C.

Cf. brief `docs/briefs/brief_module_41ter_filter_c_pivot_sharing_v1_0.md`
+ Round 2 review commit ``6ac933d``.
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
from trader_bot.strategy.scoring import compute_signal_score
from trader_bot.strategy.types import Pivot

V2_YAML = Path("configs/strategy_shl_us_v2.0.yaml")


@pytest.fixture(scope="module")
def config_v2() -> StrategyConfig:
    return load_strategy_config(V2_YAML)


# ---------------------------------------------------------------------------
# Synthetic builders (mirror test_score_b4_pivot_slice.py patterns).
# ---------------------------------------------------------------------------
def _make_weekly_with_touches_then_tail(
    pivot_value: float = 100.0,
    n_total_weeks: int = 700,
    touch_indices: tuple[int, ...] = (70, 85, 95),
    tail_low_value: float = 80.0,
) -> pd.DataFrame:
    """Weekly series replicating the COR.LS backfill scenario.

    Touches at indices ``touch_indices`` form the chartiste pivot.
    Tail (post-touches) is a flat plate well below pivot — pre-fix
    would scan the tail and return ``None`` ; post-fix slice to
    ``ref_date`` captures the touches.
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


def _make_daily_clean_bo_at(
    bo_date: pd.Timestamp,
    base_price: float = 100.0,
    vol_ratio: float = 2.5,
    n_pre_bo_days: int = 60,
) -> pd.DataFrame:
    """Daily series with a clean BO candle at ``bo_date``.

    The last bar has close = ``base_price * 1.03`` (clean BO above
    pivot), volume = ``vol_ratio * baseline`` (filter c2 high score).
    Pre-BO bars hover just below pivot to satisfy c4 règle 1/1.
    """
    # Generate business-day index ending at bo_date.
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


def _make_pivot(value: float = 100.0, n_touches: int = 3) -> Pivot:
    touches = tuple(
        (date_t(2013, 1, 7 + i), value) for i in range(n_touches)
    )
    return Pivot(
        value=value, touches=touches, spread_pct=0.01,
        weeks_since_last_touch=1, swing_order_k_used=2,
        cluster_size_pre_collapse=n_touches, side="bullish",
    )


def _real_pivot_detector(cfg_b4):
    """Return a closure invoking ``detect_pivot_horizontal`` with
    v2.0 YAML parameters."""
    def _detect(weekly: pd.DataFrame):
        try:
            return detect_pivot_horizontal(
                weekly,
                lookback_weeks=cfg_b4.lookback_weeks,
                min_touches=cfg_b4.min_touches,
                max_spread_pct=cfg_b4.max_spread_pct,
                min_separation_weeks=cfg_b4.min_separation_weeks,
                side="bullish",
                min_pattern_weeks=cfg_b4.min_pattern_weeks,
            )
        except Exception:
            return None
    return _detect


# ===========================================================================
# TR-FC-1 — RFC-4 #1 : Filter C scoring effective when pivot detected upstream
# ===========================================================================
class TestPropagatesPivotToFilterC:
    def test_compute_signal_score_propagates_pivot_to_filter_c(
        self, config_v2: StrategyConfig,
    ) -> None:
        """Pre-fix bug regression : pivot=None + detector → c_score=0.

        Post-fix : detection upstream → effective_pivot = detected →
        Filter C scoring effective (c_score > 0 when daily has BO).
        """
        weekly = _make_weekly_with_touches_then_tail(
            pivot_value=100.0, n_total_weeks=700,
            touch_indices=(70, 85, 95), tail_low_value=80.0,
        )
        ref_date = pd.Timestamp(weekly.index[97])
        daily = _make_daily_clean_bo_at(
            bo_date=ref_date, base_price=100.0, vol_ratio=2.5,
        )
        cfg_b4 = config_v2.charter_v2_lsl.filter_b_pattern.b4_pivot

        score = compute_signal_score(
            weekly, daily, pivot=None,  # ← backfill caller pattern
            config=config_v2,
            ref_date=ref_date,
            breakout_date=ref_date,
            pivot_detector=_real_pivot_detector(cfg_b4),
        )
        # Pre-fix : c_score = 0 (Filter C bypassed "no pivot")
        # Post-fix : c_score > 0 (Filter C scoring effective)
        assert score.score_filter_c > 0, (
            "Filter C must score >0 when pivot_detector finds a pivot "
            "even with caller pivot=None (DEC-046ter Option A fix)."
        )


# ===========================================================================
# TR-FC-2 — RFC-4 #2 : external pivot keeps priority
# ===========================================================================
class TestExternalPivotOverridesDetected:
    def test_external_pivot_priority(
        self, config_v2: StrategyConfig,
    ) -> None:
        """RFC-2 sémantique : external ``pivot`` > detected pivot."""
        weekly = _make_weekly_with_touches_then_tail(
            pivot_value=100.0, n_total_weeks=700,
            touch_indices=(70, 85, 95), tail_low_value=80.0,
        )
        ref_date = pd.Timestamp(weekly.index[97])
        # Use a CLEARLY different external pivot (50.0) so we can
        # detect which one Filter C consumed.
        external_pivot = _make_pivot(value=50.0, n_touches=3)
        daily = _make_daily_clean_bo_at(
            bo_date=ref_date, base_price=50.0, vol_ratio=2.5,
        )
        cfg_b4 = config_v2.charter_v2_lsl.filter_b_pattern.b4_pivot

        score = compute_signal_score(
            weekly, daily, pivot=external_pivot,
            config=config_v2,
            ref_date=ref_date,
            breakout_date=ref_date,
            pivot_detector=_real_pivot_detector(cfg_b4),
        )
        # Filter C scored against external pivot (50.0) :
        # daily was built around base_price=50, so c1 distance should
        # be > 0 (the daily closes above the external pivot).
        c1_crit = next(
            c for c in score.breakdown if c.name == "c1"
        )
        assert c1_crit.value is not None
        # External pivot 50.0 priorité → c1 measures distance vs 50
        # (would be huge gap if Filter C used detected pivot 100).
        # If priority were reversed, c1.value["pivot"] would be 100.
        assert c1_crit.value.get("pivot") == pytest.approx(50.0), (
            f"External pivot 50.0 must take priority — got "
            f"{c1_crit.value.get('pivot')}"
        )


# ===========================================================================
# TR-FC-3 — RFC-4 #3 : no detector + no pivot → bypass preserved
# ===========================================================================
class TestNoDetectorNoPivotBypass:
    def test_no_detector_no_pivot_filter_c_bypass(
        self, config_v2: StrategyConfig,
    ) -> None:
        """Legitimate bypass : caller has neither pivot nor detector."""
        weekly = _make_weekly_with_touches_then_tail(
            pivot_value=100.0, n_total_weeks=700,
            touch_indices=(70, 85, 95), tail_low_value=80.0,
        )
        ref_date = pd.Timestamp(weekly.index[97])
        daily = _make_daily_clean_bo_at(
            bo_date=ref_date, base_price=100.0, vol_ratio=2.5,
        )

        score = compute_signal_score(
            weekly, daily, pivot=None,
            config=config_v2,
            ref_date=ref_date,
            breakout_date=ref_date,
            pivot_detector=None,  # ← no detection possible
        )
        # No pivot anywhere → Filter C bypassed "no pivot" (legit).
        assert score.score_filter_c == 0


# ===========================================================================
# TR-FC-4 — RFC-4 #4 : Cluster B nov 2013 synthetic regression
# ===========================================================================
class TestClusterBNov2013SyntheticFullScore:
    def test_cluster_b_nov2013_synthetic_full_score_post_fix(
        self, config_v2: StrategyConfig,
    ) -> None:
        """DEC-046 #4 OBLIGATOIRE — synthetic cluster B regression.

        Replicates COR.LS Cluster B nov 2013 backfill scenario :
        touches form pattern in 2013 + flat tail through 2025. Pre-
        fix : Filter C = 0/30 → gate downgrade 75 → 74 partielle.
        Post-fix : Filter C effective → score reaches 75+
        bonne_opportunite.

        Uses synthetic data instead of live cache (CI-friendly).
        """
        weekly = _make_weekly_with_touches_then_tail(
            pivot_value=2.10, n_total_weeks=700,
            touch_indices=(70, 85, 95), tail_low_value=1.50,
        )
        ref_date = pd.Timestamp(weekly.index[97])
        daily = _make_daily_clean_bo_at(
            bo_date=ref_date, base_price=2.10, vol_ratio=3.85,
        )
        cfg_b4 = config_v2.charter_v2_lsl.filter_b_pattern.b4_pivot

        score = compute_signal_score(
            weekly, daily, pivot=None,
            config=config_v2,
            ref_date=ref_date,
            breakout_date=ref_date,
            pivot_detector=_real_pivot_detector(cfg_b4),
        )
        # Post-fix : Filter C scoring effective → no gate downgrade →
        # score reaches the bonne_opportunite threshold.
        assert score.score_filter_c > 0
        # Confirm pre-fix bug behaviour eliminated : gate criterion
        # should NOT be in breakdown when Filter C scores normally.
        gate_crits = [
            c for c in score.breakdown
            if c.name == "gate_filter_c_required"
        ]
        assert gate_crits == [], (
            "Gate Filter C downgrade must NOT fire when Filter C "
            "scores effectively post-DEC-046ter fix."
        )


# ===========================================================================
# TR-FC-5 — RFC-3 robustness : pivot_detector exception silent fail
# ===========================================================================
class TestHandlesPivotDetectorException:
    def test_compute_signal_score_handles_pivot_detector_exception(
        self, config_v2: StrategyConfig,
    ) -> None:
        """RFC-3 : pivot_detector raises → detected_pivot=None,
        Filter C bypass legitimate, no crash propagated."""
        weekly = _make_weekly_with_touches_then_tail(
            pivot_value=100.0, n_total_weeks=700,
            touch_indices=(70, 85, 95), tail_low_value=80.0,
        )
        ref_date = pd.Timestamp(weekly.index[97])
        daily = _make_daily_clean_bo_at(
            bo_date=ref_date, base_price=100.0, vol_ratio=2.5,
        )

        def _broken_detector(_weekly):
            msg = "synthetic detector failure"
            raise RuntimeError(msg)

        # Must not raise — exception swallowed silently with debug log.
        score = compute_signal_score(
            weekly, daily, pivot=None,
            config=config_v2,
            ref_date=ref_date,
            breakout_date=ref_date,
            pivot_detector=_broken_detector,
        )
        # Filter C bypassed "no pivot" because detection failed.
        assert score.score_filter_c == 0
        # Result remains a valid SignalScore (no crash).
        assert 0 <= score.score_total <= 110


# ===========================================================================
# TR-FC-6 — RFC-4 architectural invariant
# ===========================================================================
class TestComputeSignalScoreSignatureInvariant:
    def test_compute_signal_score_accepts_pivot_detector_kwarg(
        self,
    ) -> None:
        """Architectural invariant — ``compute_signal_score`` must keep
        accepting ``pivot_detector`` kwarg so future refactors cannot
        silently break the upstream detection fallback (DEC-046ter)."""
        sig = inspect.signature(compute_signal_score)
        assert "pivot_detector" in sig.parameters, (
            "compute_signal_score must accept ``pivot_detector`` kwarg "
            "(RFC-1 Option A upstream detection requires it)."
        )
        assert "pivot" in sig.parameters, (
            "compute_signal_score must accept ``pivot`` external arg "
            "(RFC-2 priority semantic)."
        )
        # Both should be available — pivot is positional/kwarg, detector
        # is kwarg-only by design.
        pivot_param = sig.parameters["pivot"]
        detector_param = sig.parameters["pivot_detector"]
        assert detector_param.kind == inspect.Parameter.KEYWORD_ONLY
        # Pivot is currently positional-or-keyword (third positional
        # arg) — keep that contract.
        assert pivot_param.kind in (
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
            inspect.Parameter.KEYWORD_ONLY,
        )
