"""Unit tests for trader_bot.strategy.score."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest

from trader_bot.strategy.config import StrategyConfig
from trader_bot.strategy.levels import compute_trade_levels
from trader_bot.strategy.score import (
    DEFAULT_WEIGHTS,
    StrategyScore,
    _inverse_linear_clamp,
    _linear_clamp,
    compute_score,
)
from trader_bot.strategy.types import Pivot


def _pivot(value: float) -> Pivot:
    return Pivot(
        value=value,
        touches=((date(2025, 2, 14), value), (date(2025, 4, 18), value)),
        spread_pct=0.005,
        weeks_since_last_touch=2,
        swing_order_k_used=2,
        cluster_size_pre_collapse=2,
    )


def _build_realistic_inputs(
    weekly_n: int = 80, daily_n: int = 30
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Build a (weekly, daily) pair that exercises every score component.

    Weekly: smooth uptrend +60 % over 26 weeks, flat top in the last 5
    weeks (good momentum, tight base, low BB width).
    Daily: 30 bars near 99-100; the last bar is a clean breakout above
    100 with 3x volume.
    """
    weekly_idx = pd.date_range("2024-01-05", periods=weekly_n, freq="W-FRI")
    rng = np.random.RandomState(0)
    leg_up = 100.0 + np.linspace(0, 65, weekly_n - 5)  # +65 %
    flat_top = 165.0 + rng.uniform(-0.3, 0.3, 5)
    closes_w = np.concatenate([leg_up, flat_top])
    weekly = pd.DataFrame(
        {
            "open": np.concatenate([[closes_w[0]], closes_w[:-1]]),
            "high": closes_w + 1.0,
            "low": closes_w - 1.0,
            "close": closes_w,
            "volume": np.full(weekly_n, 5_000_000, dtype="int64"),
        },
        index=weekly_idx,
    )

    daily_idx = pd.bdate_range("2025-04-01", periods=daily_n, freq="B")
    rng2 = np.random.RandomState(1)
    base = 99.0 + rng2.uniform(-0.3, 0.3, daily_n - 1)
    daily_close = np.append(base, 102.0)  # final breakout
    daily = pd.DataFrame(
        {
            "open": np.append(base, 99.7),
            "high": np.append(base + 0.4, 102.3),
            "low": np.append(base - 0.4, 99.5),
            "close": daily_close,
            "volume": np.append(
                np.full(daily_n - 1, 1_000_000, dtype="int64"), 3_000_000
            ),
        },
        index=daily_idx,
    )
    return weekly, daily


# ===========================================================================
# Component clamping
# ===========================================================================
class TestComponentClamping:
    def test_all_components_in_unit_interval(
        self, strategy_config: StrategyConfig
    ) -> None:
        weekly, daily = _build_realistic_inputs()
        pivot = _pivot(100.0)
        levels = compute_trade_levels(
            daily=daily,
            pivot=pivot,
            config=strategy_config,
            breakout_date=daily.index[-1],
        )
        score = compute_score(
            weekly=weekly,
            daily=daily,
            pivot=pivot,
            levels=levels,
            config=strategy_config,
            breakout_date=daily.index[-1],
        )
        for field in ("momentum", "volume", "tightness", "r_quality", "mm_align"):
            value = getattr(score, field)
            assert 0.0 <= value <= 1.0, f"{field}={value} out of [0, 1]"
        assert 0.0 <= score.composite <= 1.0


class TestComponentMonotonicity:
    def test_volume_score_increases_with_volume_ratio(
        self, strategy_config: StrategyConfig
    ) -> None:
        weekly, daily = _build_realistic_inputs()
        pivot = _pivot(100.0)
        levels = compute_trade_levels(
            daily=daily,
            pivot=pivot,
            config=strategy_config,
            breakout_date=daily.index[-1],
        )

        s_low = compute_score(
            weekly=weekly,
            daily=_with_breakout_volume(daily, 1_500_000),
            pivot=pivot,
            levels=levels,
            config=strategy_config,
            breakout_date=daily.index[-1],
        )
        s_high = compute_score(
            weekly=weekly,
            daily=_with_breakout_volume(daily, 5_000_000),
            pivot=pivot,
            levels=levels,
            config=strategy_config,
            breakout_date=daily.index[-1],
        )
        assert s_high.volume > s_low.volume
        assert s_high.composite >= s_low.composite

    def test_r_quality_decreases_when_r_pct_grows(
        self, strategy_config: StrategyConfig
    ) -> None:
        weekly, daily = _build_realistic_inputs()
        pivot = _pivot(100.0)
        levels_tight = compute_trade_levels(
            daily=daily,
            pivot=pivot,
            config=strategy_config,
            breakout_date=daily.index[-1],
        )
        # Synthesize a higher R by using a wider 5-day low range
        wide_lows = daily.copy()
        wide_lows.iloc[-5:, wide_lows.columns.get_loc("low")] = (
            wide_lows.iloc[-5:]["close"].to_numpy() - 5.0
        )
        levels_wide = compute_trade_levels(
            daily=wide_lows,
            pivot=pivot,
            config=strategy_config,
            breakout_date=wide_lows.index[-1],
        )
        s_tight = compute_score(
            weekly=weekly,
            daily=daily,
            pivot=pivot,
            levels=levels_tight,
            config=strategy_config,
            breakout_date=daily.index[-1],
        )
        s_wide = compute_score(
            weekly=weekly,
            daily=daily,
            pivot=pivot,
            levels=levels_wide,
            config=strategy_config,
            breakout_date=daily.index[-1],
        )
        assert s_tight.r_quality > s_wide.r_quality


# ===========================================================================
# Composite & weights
# ===========================================================================
class TestCompositeAndWeights:
    def test_composite_is_weighted_mean_of_components(
        self, strategy_config: StrategyConfig
    ) -> None:
        weekly, daily = _build_realistic_inputs()
        pivot = _pivot(100.0)
        levels = compute_trade_levels(
            daily=daily,
            pivot=pivot,
            config=strategy_config,
            breakout_date=daily.index[-1],
        )
        score = compute_score(
            weekly=weekly,
            daily=daily,
            pivot=pivot,
            levels=levels,
            config=strategy_config,
            breakout_date=daily.index[-1],
        )
        expected = sum(
            score.weights[k] * getattr(score, k)
            for k in ("momentum", "volume", "tightness", "r_quality", "mm_align")
        )
        assert score.composite == pytest.approx(expected)

    def test_default_weights_sum_to_one(self) -> None:
        assert sum(DEFAULT_WEIGHTS.values()) == pytest.approx(1.0)

    def test_custom_weights_renormalised(
        self, strategy_config: StrategyConfig
    ) -> None:
        weekly, daily = _build_realistic_inputs()
        pivot = _pivot(100.0)
        levels = compute_trade_levels(
            daily=daily,
            pivot=pivot,
            config=strategy_config,
            breakout_date=daily.index[-1],
        )
        # Triple-weight momentum; others kept equal.
        custom = {
            "momentum": 3.0,
            "volume": 1.0,
            "tightness": 1.0,
            "r_quality": 1.0,
            "mm_align": 1.0,
        }
        score = compute_score(
            weekly=weekly,
            daily=daily,
            pivot=pivot,
            levels=levels,
            config=strategy_config,
            breakout_date=daily.index[-1],
            weights=custom,
        )
        # Weights renormalised to sum to 1.0
        assert sum(score.weights.values()) == pytest.approx(1.0)
        assert score.weights["momentum"] == pytest.approx(3.0 / 7.0)

    @pytest.mark.parametrize(
        "bad_weights",
        [
            {"momentum": 1.0},  # wrong keys
            {"momentum": -1, "volume": 1, "tightness": 1, "r_quality": 1, "mm_align": 1},
            {"momentum": 0, "volume": 0, "tightness": 0, "r_quality": 0, "mm_align": 0},
        ],
    )
    def test_invalid_weights_raise(
        self,
        strategy_config: StrategyConfig,
        bad_weights: dict[str, float],
    ) -> None:
        weekly, daily = _build_realistic_inputs()
        pivot = _pivot(100.0)
        levels = compute_trade_levels(
            daily=daily,
            pivot=pivot,
            config=strategy_config,
            breakout_date=daily.index[-1],
        )
        with pytest.raises(ValueError):
            compute_score(
                weekly=weekly,
                daily=daily,
                pivot=pivot,
                levels=levels,
                config=strategy_config,
                breakout_date=daily.index[-1],
                weights=bad_weights,
            )


# ===========================================================================
# Edge cases (insufficient history)
# ===========================================================================
class TestEdgeCases:
    def test_insufficient_history_yields_zero_components(
        self, strategy_config: StrategyConfig
    ) -> None:
        # Tiny weekly + daily ⇒ momentum/volume/tightness fall to 0
        weekly = pd.DataFrame(
            {
                "open": [100.0],
                "high": [101.0],
                "low": [99.0],
                "close": [100.0],
                "volume": [1_000_000],
            },
            index=pd.date_range("2025-04-04", periods=1, freq="W-FRI"),
        )
        daily = pd.DataFrame(
            {
                "open": [99.0, 99.5, 99.7, 99.5, 100.0],
                "high": [100.0, 100.5, 100.7, 100.5, 102.0],
                "low": [98.5, 99.0, 99.2, 99.0, 99.5],
                "close": [99.0, 99.5, 99.7, 99.5, 102.0],
                "volume": [1_000_000] * 5,
            },
            index=pd.bdate_range("2025-04-21", periods=5, freq="B"),
        )
        pivot = _pivot(100.0)
        levels = compute_trade_levels(
            daily=daily,
            pivot=pivot,
            config=strategy_config,
            breakout_date=daily.index[-1],
        )
        score: StrategyScore = compute_score(
            weekly=weekly,
            daily=daily,
            pivot=pivot,
            levels=levels,
            config=strategy_config,
            breakout_date=daily.index[-1],
        )
        assert score.momentum == 0.0
        assert score.volume == 0.0
        assert score.tightness == 0.0


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _with_breakout_volume(daily: pd.DataFrame, vol: int) -> pd.DataFrame:
    out = daily.copy()
    out.iloc[-1, out.columns.get_loc("volume")] = vol
    return out


# ===========================================================================
# Audit N+3 — coverage gap fixes (Bucket B + C, see docs/audits/audit_score.md)
# ===========================================================================
class TestSufficientHistoryAuditN3:
    """Bucket B — `compute_score` else branches reachable with realistic
    breakout windows that the existing `_build_realistic_inputs` (80 weeks
    starting 2024-01-05) does not provide, given the daily fixture's
    breakout_date in May 2025 (which truncates the weekly slice)."""

    def test_tightness_else_path_with_long_weekly_history(
        self, strategy_config: StrategyConfig
    ) -> None:
        """l. 143-149: with bb_widths post-dropna ≥ 60 (bb_period=20,
        bb_width_lookback_weeks=60 ⇒ need ≥ ~80 raw weekly bars in
        weekly_close), tightness is computed via percentile rank rather
        than the 0.0 fallback."""
        n = 100
        weekly_idx = pd.date_range("2023-01-06", periods=n, freq="W-FRI")
        rng = np.random.RandomState(0)
        # Smooth uptrend with mild volatility for non-degenerate BB widths.
        closes = 100.0 + np.linspace(0, 70, n) + rng.uniform(-1.5, 1.5, n)
        weekly = pd.DataFrame(
            {
                "open": np.concatenate([[closes[0]], closes[:-1]]),
                "high": closes + 1.0,
                "low": closes - 1.0,
                "close": closes,
                "volume": np.full(n, 5_000_000, dtype="int64"),
            },
            index=weekly_idx,
        )
        _, daily = _build_realistic_inputs()
        pivot = _pivot(100.0)
        levels = compute_trade_levels(
            daily=daily,
            pivot=pivot,
            config=strategy_config,
            breakout_date=daily.index[-1],
        )
        score = compute_score(
            weekly=weekly,
            daily=daily,
            pivot=pivot,
            levels=levels,
            config=strategy_config,
            breakout_date=daily.index[-1],
        )
        # Sufficient history ⇒ percentile rank computed (proof of else
        # branch). In the True (insufficient) branch this would be None.
        assert score.details["bb_width_percentile_rank"] is not None
        assert 0.0 <= score.tightness <= 1.0

    def test_mm_align_uses_ceiling_when_daily_truncated_below_5(
        self, strategy_config: StrategyConfig
    ) -> None:
        """l. 159-160: when the daily slice up to breakout_date has < 5
        bars, mm_align falls back to mm_ceiling and the
        `_inverse_linear_clamp(mm_ceiling, 0, mm_ceiling)` returns 0.0."""
        weekly, daily_full = _build_realistic_inputs()
        pivot = _pivot(100.0)
        # Compute levels with the full daily fixture (compute_trade_levels
        # needs >= 21 bars for entry_max calc).
        levels = compute_trade_levels(
            daily=daily_full,
            pivot=pivot,
            config=strategy_config,
            breakout_date=daily_full.index[-1],
        )
        # Truncate daily to 4 bars for compute_score — sub_daily.tail(5)
        # will return only 4 bars ⇒ `len < 5` True branch hits.
        daily_short = daily_full.iloc[-4:]
        score = compute_score(
            weekly=weekly,
            daily=daily_short,
            pivot=pivot,
            levels=levels,
            config=strategy_config,
            breakout_date=daily_short.index[-1],
        )
        mm_ceiling = strategy_config.score.mm_align_range_ceiling_pct
        assert score.details["micro_range_pct"] == mm_ceiling
        # _inverse_linear_clamp(mm_ceiling, 0.0, mm_ceiling) ⇒ value >= worst
        # ⇒ returns 0.0 (already-covered branch).
        assert score.mm_align == 0.0


# ---------------------------------------------------------------------------
# Bucket B + C — direct helper unit tests (DEC-002 convention admis :
# imports privés acceptés pour couvrir les branches helper)
# ---------------------------------------------------------------------------
def test_inverse_linear_clamp_value_at_or_below_best_returns_one() -> None:
    """l. 219-220 (Bucket B): `_inverse_linear_clamp` returns 1.0 when
    value <= best (chemin optimal — e.g. r_quality avec r_pct ≤ d3.min_pct,
    OR mm_align avec micro_range = 0)."""
    result = _inverse_linear_clamp(value=0.01, best=0.02, worst=0.08)
    assert result == 1.0


def test_linear_clamp_returns_zero_when_high_le_low() -> None:
    """l. 203-204 (Bucket C): defensive guard against degenerate config
    where ceiling <= floor returns 0.0."""
    result = _linear_clamp(value=0.5, low=10.0, high=5.0)
    assert result == 0.0


def test_inverse_linear_clamp_returns_zero_when_worst_le_best() -> None:
    """l. 217-218 (Bucket C): defensive guard against degenerate config
    where worst <= best returns 0.0 (mirror of `_linear_clamp` guard)."""
    result = _inverse_linear_clamp(value=0.5, best=10.0, worst=5.0)
    assert result == 0.0
