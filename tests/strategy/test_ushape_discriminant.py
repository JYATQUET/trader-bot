"""Tests U-shape discriminant — module 42-bis / DEC-047bis RFC-2 + RFC-3.

Covers :
* RFC-2 — `_is_ta_ushape()` algorithm + YAML configurable thresholds
* RFC-3 — `_detect_pattern_type` U-shape priority + threshold fallback
* RFC-4 — 8 NEW tests (7 synthetic + 1 empirical cluster_a_cor_ls_jan2012
  cache-conditional skip)

Pre-fix bug (DEC-047 CONDITIONAL post-backfill #4) :
Cluster A COR.LS jan 2012 still classified `pattern_type=TB` score 90-98
post-module 42 simple tuning (consolidation_lookback 30→40 +
ta_min_drawdown 0.15→0.18 insuffisant).

Post-fix (DEC-047bis RFC-2 + RFC-3) :
U-shape discriminant identifie tasse chartiste U-shape (rim equality +
cup_bottom middle position + drawdown threshold + duration) →
reclassif `pattern_type=TA` priority avant threshold-based fallback.

Cf. brief `docs/briefs/brief_module_42bis_population_wire_ushape_v1_0.md`
+ Round 2 review commit ``ee3c0a1``.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from trader_bot.strategy.config import (
    StrategyConfig,
    load_strategy_config,
)
from trader_bot.strategy.filters_v2_lsl import (
    _detect_pattern_type,
    _is_ta_ushape,
)

V2_YAML = Path("configs/strategy_shl_us_v2.0.yaml")


@pytest.fixture(scope="module")
def config_v2() -> StrategyConfig:
    return load_strategy_config(V2_YAML)


@pytest.fixture(scope="module")
def cfg_b3(config_v2: StrategyConfig):
    return config_v2.charter_v2_lsl.filter_b_pattern.b3_pattern_type


# ---------------------------------------------------------------------------
# Synthetic builders — U-shape vs flat consolidation
# ---------------------------------------------------------------------------
def _make_weekly_ushape(
    n_weeks: int = 50,
    left_rim: float = 100.0,
    right_rim: float = 100.5,  # within 5 % equality
    cup_bottom: float = 78.0,  # 22 % drawdown
    cup_bottom_position: float = 0.50,  # middle 50 %
    lookback: int = 32,  # DEC-050.3 module 44 Round 3.3 Item 3 (vs 40 DEC-047)
) -> pd.DataFrame:
    """Synthetic U-shape with rim peaks INSIDE the lookback window.

    The detector slices ``weekly.tail(lookback)``. To ensure the rim
    peaks are detected, place them within the last ``lookback`` bars
    of the dataframe.
    """
    baseline = (left_rim + cup_bottom) / 2.0
    closes = np.full(n_weeks, baseline, dtype=float)
    highs = closes * 1.005
    lows = closes * 0.995
    # Place rims inside the lookback window (last ``lookback`` bars).
    lookback_start = max(0, n_weeks - lookback)
    # Left rim peak on first bar of lookback window (and next 2 bars).
    highs[lookback_start] = left_rim
    if lookback_start + 1 < n_weeks:
        highs[lookback_start + 1] = left_rim * 0.999
    # Right rim peak on last bar (and 2nd-to-last for redundancy).
    highs[-1] = right_rim
    highs[-2] = right_rim * 0.999
    # Cup bottom low at cup_bottom_position of the LOOKBACK window.
    cup_idx_in_lookback = max(
        0, min(lookback - 1, int(lookback * cup_bottom_position)),
    )
    cup_global_idx = lookback_start + cup_idx_in_lookback
    lows[cup_global_idx] = cup_bottom

    idx = pd.date_range("2011-04-01", periods=n_weeks, freq="W-FRI")
    return pd.DataFrame(
        {"open": closes, "high": highs, "low": lows, "close": closes,
         "volume": np.full(n_weeks, 1_000_000, dtype="int64")},
        index=idx,
    )


def _make_weekly_flat_tb(
    n_weeks: int = 50,
    base: float = 100.0,
    band_pct: float = 0.05,
) -> pd.DataFrame:
    """Synthetic flat TB consolidation : oscillation ± band_pct around base."""
    rng = np.random.default_rng(42)
    noise = rng.uniform(-band_pct, band_pct, n_weeks)
    closes = base * (1 + noise)
    highs = closes * 1.005
    lows = closes * 0.995
    idx = pd.date_range("2013-01-04", periods=n_weeks, freq="W-FRI")
    return pd.DataFrame(
        {"open": closes, "high": highs, "low": lows, "close": closes,
         "volume": np.full(n_weeks, 1_000_000, dtype="int64")},
        index=idx,
    )


# ===========================================================================
# TU-1 — RFC-2 U-shape positive case (cup detected)
# ===========================================================================
class TestUshapeDetectedWhenUshapePattern:
    def test_ushape_detected_when_u_shape_pattern(self, cfg_b3) -> None:
        weekly = _make_weekly_ushape(
            n_weeks=50, left_rim=100.0, right_rim=100.5,
            cup_bottom=78.0, cup_bottom_position=0.50,
        )
        result = _is_ta_ushape(
            weekly, ref_date=weekly.index[-1], cfg=cfg_b3,
        )
        assert result is True


# ===========================================================================
# TU-2 — RFC-2 U-shape negative case (flat TB)
# ===========================================================================
class TestUshapeNotDetectedWhenFlatConsolidation:
    def test_ushape_not_detected_when_flat_consolidation(
        self, cfg_b3,
    ) -> None:
        """Flat TB (oscillation ± 5 %) → no rim/cup structure → False."""
        weekly = _make_weekly_flat_tb(n_weeks=50, base=100.0, band_pct=0.05)
        result = _is_ta_ushape(
            weekly, ref_date=weekly.index[-1], cfg=cfg_b3,
        )
        assert result is False


# ===========================================================================
# TU-3 — RFC-2 rim equality threshold respected
# ===========================================================================
class TestUshapeRimEqualityThresholdRespected:
    def test_ushape_rim_equality_threshold_respected(
        self, cfg_b3,
    ) -> None:
        """Right rim 30 % higher than left → rim equality violated
        (default 5 %) → False even if cup_bottom + drawdown OK."""
        weekly = _make_weekly_ushape(
            n_weeks=50, left_rim=100.0,
            right_rim=130.0,  # 30 % > 5 % threshold
            cup_bottom=78.0, cup_bottom_position=0.50,
        )
        result = _is_ta_ushape(
            weekly, ref_date=weekly.index[-1], cfg=cfg_b3,
        )
        assert result is False


# ===========================================================================
# TU-4 — RFC-2 cup bottom position validation
# ===========================================================================
class TestUshapeCupBottomPositionValidation:
    def test_ushape_cup_bottom_position_too_early_rejected(
        self, cfg_b3,
    ) -> None:
        """Cup bottom at position 0.10 (outside default [0.30, 0.70])
        → False."""
        weekly = _make_weekly_ushape(
            n_weeks=50, left_rim=100.0, right_rim=100.5,
            cup_bottom=78.0, cup_bottom_position=0.10,
        )
        result = _is_ta_ushape(
            weekly, ref_date=weekly.index[-1], cfg=cfg_b3,
        )
        assert result is False

    def test_ushape_cup_bottom_position_too_late_rejected(
        self, cfg_b3,
    ) -> None:
        """Cup bottom at position 0.90 (outside default [0.30, 0.70])
        → False."""
        weekly = _make_weekly_ushape(
            n_weeks=50, left_rim=100.0, right_rim=100.5,
            cup_bottom=78.0, cup_bottom_position=0.90,
        )
        result = _is_ta_ushape(
            weekly, ref_date=weekly.index[-1], cfg=cfg_b3,
        )
        assert result is False


# ===========================================================================
# TU-5 — RFC-2 drawdown threshold enforced
# ===========================================================================
class TestUshapeDrawdownThresholdEnforced:
    def test_ushape_drawdown_threshold_enforced(
        self, cfg_b3,
    ) -> None:
        """Cup_bottom 95 (5 % drawdown < 0.18 threshold) → False even
        with valid rim/cup position."""
        weekly = _make_weekly_ushape(
            n_weeks=50, left_rim=100.0, right_rim=100.5,
            cup_bottom=95.0,  # 5 % drawdown < ta_min_drawdown 0.18
            cup_bottom_position=0.50,
        )
        result = _is_ta_ushape(
            weekly, ref_date=weekly.index[-1], cfg=cfg_b3,
        )
        assert result is False


# ===========================================================================
# TU-6 — RFC-3 _detect_pattern_type returns TA when U-shape detected
# ===========================================================================
class TestDetectPatternTypeReturnsTaWhenUshape:
    def test_detect_pattern_type_returns_ta_when_ushape_detected(
        self, cfg_b3,
    ) -> None:
        weekly = _make_weekly_ushape(
            n_weeks=50, left_rim=100.0, right_rim=100.5,
            cup_bottom=78.0, cup_bottom_position=0.50,
        )
        result = _detect_pattern_type(
            weekly, ref_date=weekly.index[-1], cfg=cfg_b3,
        )
        assert result.pattern_type == "TA"


# ===========================================================================
# TU-7 — RFC-3 protection DEC-046 #4 : preserves TB when no U-shape
# ===========================================================================
class TestDetectPatternTypeReturnsTbWhenNoUshapeLowDrawdown:
    def test_detect_pattern_type_returns_tb_when_no_ushape_low_drawdown(
        self, cfg_b3,
    ) -> None:
        """Cluster B-like : flat TB consolidation ± 5 % + no U-shape →
        preserved TB classification (DEC-046 #4 obligatoire preservation).

        DEC-051 module 45 / Round 3.4 Item 3 — Override
        ``tb_authentic_required=False`` pour préserver l'intent
        original (= U-shape discriminant priority + TB threshold). Le
        nouveau check chartiste TB authentique (durée 4-12 sem) est
        testé séparément dans test_chartiste_fidelity_remediation.py.
        Le synthetic 50-sem flat band 5% est intentionnellement
        long pour ce test de protection DEC-046 (réel Cluster B 28
        sem). La régression Cluster B sera mesurée empiriquement
        propriétaire post backfill #9.
        """
        from dataclasses import replace
        weekly = _make_weekly_flat_tb(
            n_weeks=50, base=100.0, band_pct=0.05,
        )
        # Pydantic v2 frozen → utiliser model_copy avec update
        cfg_override = cfg_b3.model_copy(
            update={"tb_authentic_required": False},
        )
        result = _detect_pattern_type(
            weekly, ref_date=weekly.index[-1], cfg=cfg_override,
        )
        # Drawdown < tb_max_drawdown threshold + U-shape false → TB.
        assert result.pattern_type == "TB"


# ===========================================================================
# TU-8 — Empirical regression Cluster A COR.LS jan 2012 (cache-conditional)
# ===========================================================================
@pytest.mark.skipif(
    not Path("cache/ohlcv/COR.LS/daily.parquet").is_file()
    and not Path("cache/COR.LS/daily.parquet").is_file(),
    reason="COR.LS parquet cache absent — skipping empirical regression",
)
class TestClusterACorLsJan2012ClassifiedTa:
    def test_cluster_a_cor_ls_jan2012_classified_ta(
        self, cfg_b3,
    ) -> None:
        """RFC-4 empirical regression — Cluster A COR.LS jan 2012
        (tasse avril-déc 2011 + anse jan 2012) doit être classifié TA
        post-DEC-047bis U-shape discriminant."""
        from trader_bot.data.cache import OHLCVCache

        cache_root = (
            Path("cache") if Path("cache/COR.LS/daily.parquet").is_file()
            else Path("cache/ohlcv")
        )
        cache = OHLCVCache(cache_root)
        cached = cache.get("COR.LS", "daily")
        assert cached is not None
        daily, _, _ = cached
        rules = {"open": "first", "high": "max", "low": "min",
                 "close": "last", "volume": "sum"}
        weekly = daily.resample("W-FRI").agg(rules).dropna()
        ref_date = pd.Timestamp("2012-01-13")
        result = _detect_pattern_type(weekly, ref_date=ref_date, cfg=cfg_b3)
        # Post-DEC-047bis : U-shape detected on tasse avril-déc 2011
        # → reclassif TA (vs TB pre-fix).
        assert result.pattern_type == "TA", (
            f"Cluster A COR.LS jan 2012 must be classified TA post-"
            f"DEC-047bis U-shape discriminant, got {result.pattern_type}"
        )
