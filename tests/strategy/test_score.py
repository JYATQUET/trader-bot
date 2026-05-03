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
