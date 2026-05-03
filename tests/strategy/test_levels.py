"""Unit tests for trader_bot.strategy.levels."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest

from trader_bot.strategy.config import StrategyConfig
from trader_bot.strategy.levels import (
    TradeLevels,
    compute_share_count,
    compute_trade_levels,
)
from trader_bot.strategy.types import Pivot


def _pivot(value: float) -> Pivot:
    return Pivot(
        value=value,
        touches=((date(2025, 2, 14), value * 0.998), (date(2025, 4, 18), value * 1.001)),
        spread_pct=0.005,
        weeks_since_last_touch=2,
        swing_order_k_used=2,
        cluster_size_pre_collapse=2,
    )


def _make_daily(closes: list[float], lows: list[float] | None = None) -> pd.DataFrame:
    n = len(closes)
    idx = pd.bdate_range("2025-04-01", periods=n, freq="B")
    if lows is None:
        lows = [c - 0.5 for c in closes]
    return pd.DataFrame(
        {
            "open": [c - 0.1 for c in closes],
            "high": [c + 0.5 for c in closes],
            "low": lows,
            "close": closes,
            "volume": np.full(n, 1_000_000, dtype="int64"),
        },
        index=idx,
    )


# ===========================================================================
# Entry levels
# ===========================================================================
class TestEntryLevels:
    def test_entry_trigger_max_ref_match_yaml_constants(
        self, strategy_config: StrategyConfig
    ) -> None:
        # Pivot value 100, daily closes near 99 → distance < 5 % → close-to-pivot stop
        daily = _make_daily([99.0, 99.5, 99.7, 99.8, 99.9])
        result = compute_trade_levels(
            daily=daily,
            pivot=_pivot(100.0),
            config=strategy_config,
            breakout_date=daily.index[-1],
        )
        close = 99.9
        assert result.entry_trigger == pytest.approx(close * 1.003)
        assert result.entry_max == pytest.approx(close * 1.008)
        assert result.entry_ref == pytest.approx(close * 1.005)


# ===========================================================================
# Stop loss — "close to pivot"
# ===========================================================================
class TestStopCloseToPivot:
    def test_stop_uses_5d_low_with_buffer(
        self, strategy_config: StrategyConfig
    ) -> None:
        # 5-day lows include 98.0 (the deepest); pivot at 100 → close 100, distance 0
        # entry_ref = 100 * 1.005 = 100.5
        # R = (100.5 - 98) / (1 - 0.25) = 2.5 / 0.75 = 3.333...
        # stop = 100.5 - 3.333... = 97.166...
        daily = _make_daily(
            [99.0, 99.5, 99.7, 99.5, 100.0],
            lows=[98.5, 98.2, 98.0, 98.5, 98.5],
        )
        result = compute_trade_levels(
            daily=daily,
            pivot=_pivot(100.0),
            config=strategy_config,
            breakout_date=daily.index[-1],
        )
        assert result.stop_method == "close_to_pivot"
        assert result.r_usd == pytest.approx((100.0 * 1.005 - 98.0) / 0.75)
        assert result.stop_loss == pytest.approx(100.0 * 1.005 - result.r_usd)
        assert result.details["low_5d"] == 98.0
        assert result.details["r_buffer_factor"] == 0.25

    def test_target_r1_r2_are_entry_plus_multiples(
        self, strategy_config: StrategyConfig
    ) -> None:
        daily = _make_daily(
            [99.0, 99.5, 99.7, 99.5, 100.0],
            lows=[98.5, 98.2, 98.0, 98.5, 98.5],
        )
        r = compute_trade_levels(
            daily=daily,
            pivot=_pivot(100.0),
            config=strategy_config,
            breakout_date=daily.index[-1],
        )
        assert r.target_r1 == pytest.approx(r.entry_ref + 1 * r.r_usd)
        assert r.target_r2 == pytest.approx(r.entry_ref + 2 * r.r_usd)


# ===========================================================================
# Stop loss — "far from pivot"
# ===========================================================================
class TestStopFarFromPivot:
    def test_stop_uses_pivot_factor_when_far(
        self, strategy_config: StrategyConfig
    ) -> None:
        # Pivot = 90; close = 100 → distance = 11 % > 5 % threshold
        # stop = 90 * 0.985 = 88.65
        daily = _make_daily([99.0, 99.5, 99.7, 99.8, 100.0])
        result = compute_trade_levels(
            daily=daily,
            pivot=_pivot(90.0),
            config=strategy_config,
            breakout_date=daily.index[-1],
        )
        assert result.stop_method == "far_from_pivot"
        assert result.stop_loss == pytest.approx(90.0 * 0.985)
        assert result.details["pivot_factor"] == 0.985


# ===========================================================================
# Validation
# ===========================================================================
class TestValidation:
    def test_raises_when_too_few_bars(
        self, strategy_config: StrategyConfig
    ) -> None:
        daily = _make_daily([100.0, 100.5])
        with pytest.raises(ValueError, match="needs 5 daily bars"):
            compute_trade_levels(
                daily=daily,
                pivot=_pivot(100.0),
                config=strategy_config,
                breakout_date=daily.index[-1],
            )

    def test_raises_when_pivot_zero(
        self, strategy_config: StrategyConfig
    ) -> None:
        daily = _make_daily([99.0, 99.5, 99.7, 99.5, 100.0])
        with pytest.raises(ValueError, match=r"pivot\.value must be > 0"):
            compute_trade_levels(
                daily=daily,
                pivot=_pivot(0.0),
                config=strategy_config,
                breakout_date=daily.index[-1],
            )

    def test_raises_when_5d_low_above_entry_ref(
        self, strategy_config: StrategyConfig
    ) -> None:
        # 5d lows above entry_ref → cannot place a stop below entry
        daily = _make_daily(
            [99.0, 99.5, 99.7, 99.5, 100.0],
            lows=[105.0, 105.0, 105.0, 105.0, 105.0],  # above entry_ref ~100.5
        )
        with pytest.raises(ValueError, match="cannot place a stop below entry"):
            compute_trade_levels(
                daily=daily,
                pivot=_pivot(100.0),
                config=strategy_config,
                breakout_date=daily.index[-1],
            )


# ===========================================================================
# Sizing
# ===========================================================================
class TestSizing:
    def test_basic_sizing(self, strategy_config: StrategyConfig) -> None:
        # capital_eur = 10_000, risk_pct = 0.007, usd_per_eur = 1.08 (EUR/USD)
        # risk_eur = 70 ; risk_usd = 70 / 0.926 ≈ 75.59
        # R_usd = 3.0  →  n_shares = floor(75.59 / 3.0) = 25
        n = compute_share_count(
            capital_eur=10_000.0,
            r_usd=3.0,
            usd_per_eur=1.08,
            config=strategy_config,
        )
        expected = int((10_000.0 * 0.007 * 1.08) // 3.0)
        assert n == expected
        assert n > 0

    def test_no_eurusd_returns_zero(self, strategy_config: StrategyConfig) -> None:
        """Locked Q4: no rate → no trade."""
        n = compute_share_count(
            capital_eur=10_000.0,
            r_usd=3.0,
            usd_per_eur=None,
            config=strategy_config,
        )
        assert n == 0

    def test_negative_r_returns_zero(self, strategy_config: StrategyConfig) -> None:
        n = compute_share_count(
            capital_eur=10_000.0,
            r_usd=-1.0,
            usd_per_eur=1.08,
            config=strategy_config,
        )
        assert n == 0

    def test_invalid_eurusd_returns_zero(
        self, strategy_config: StrategyConfig
    ) -> None:
        n = compute_share_count(
            capital_eur=10_000.0,
            r_usd=3.0,
            usd_per_eur=0.0,
            config=strategy_config,
        )
        assert n == 0
        n2 = compute_share_count(
            capital_eur=10_000.0,
            r_usd=3.0,
            usd_per_eur=-1.0,
            config=strategy_config,
        )
        assert n2 == 0

    def test_no_fallback_disabled_raises_when_rate_none(
        self, strategy_config: StrategyConfig
    ) -> None:
        # Construct an alternate config with no_fallback_eurusd=False to
        # exercise the override path.
        override = strategy_config.model_copy(
            update={
                "sizing": strategy_config.sizing.model_copy(
                    update={"no_fallback_eurusd": False}
                )
            }
        )
        with pytest.raises(ValueError, match="no_fallback_eurusd=False"):
            compute_share_count(
                capital_eur=10_000.0,
                r_usd=3.0,
                usd_per_eur=None,
                config=override,
            )


class TestTradeLevelsDataclass:
    def test_levels_are_immutable(self, strategy_config: StrategyConfig) -> None:
        daily = _make_daily([99.0, 99.5, 99.7, 99.5, 100.0])
        result: TradeLevels = compute_trade_levels(
            daily=daily,
            pivot=_pivot(100.0),
            config=strategy_config,
            breakout_date=daily.index[-1],
        )
        with pytest.raises(AttributeError):
            result.entry_ref = 999.0  # type: ignore[misc]
