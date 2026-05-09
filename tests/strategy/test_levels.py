"""Unit tests for trader_bot.strategy.levels."""

from __future__ import annotations

import logging
import math
from datetime import date

import numpy as np
import pandas as pd
import pytest

from trader_bot.strategy.config import StrategyConfig
from trader_bot.strategy.levels import (
    TradeLevels,
    _compute_entry_max,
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
    def test_entry_ref_matches_yaml_constant(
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


# ===========================================================================
# entry_max — 1/1 rule (B2-LEV.1 to B2-LEV.10)
# ===========================================================================
def _make_daily_for_entry_max(
    lows_before: list[float],
    *,
    breakout_low: float = 99.0,
    breakout_close: float = 100.0,
) -> tuple[pd.DataFrame, pd.Timestamp]:
    """Build a daily frame with ``len(lows_before)`` bars before the
    breakout plus one breakout bar.

    Returns (frame, breakout_date).
    """
    n_before = len(lows_before)
    idx = pd.bdate_range("2025-04-01", periods=n_before + 1, freq="B")
    closes = [*[low + 0.5 for low in lows_before], breakout_close]
    lows = [*lows_before, breakout_low]
    df = pd.DataFrame(
        {
            "open": [c - 0.1 for c in closes],
            "high": [c + 0.5 for c in closes],
            "low": lows,
            "close": closes,
            "volume": np.full(n_before + 1, 1_000_000, dtype="int64"),
        },
        index=idx,
    )
    return df, idx[-1]


class TestEntryMax:
    """Direct tests of the 1/1-rule helper.

    The eight cases mirror brief_levels_entry_max.md §6. The "pivot" in
    the formula is :class:`Pivot`'s ``value`` (the detected horizontal
    breakout level), not ``entry_ref`` — see B2-LEV.4 (v2).
    """

    def test_nominal(self) -> None:
        # pivot=100, lows uniformes 95, K=10  → entry_max = 105
        daily, brk = _make_daily_for_entry_max([95.0] * 10)
        em = _compute_entry_max(daily, brk, pivot_level=100.0, lookback=10)
        assert em == pytest.approx(105.0)

    def test_deep_base(self) -> None:
        # pivot=100, low_min=90 in window  → entry_max = 110
        lows = [95.0, 95.0, 95.0, 90.0, 95.0, 95.0, 95.0, 95.0, 95.0, 95.0]
        daily, brk = _make_daily_for_entry_max(lows)
        em = _compute_entry_max(daily, brk, pivot_level=100.0, lookback=10)
        assert em == pytest.approx(110.0)

    def test_tight_base(self) -> None:
        # pivot=100, low_min=98 in window  → entry_max = 102
        daily, brk = _make_daily_for_entry_max([98.0] * 10)
        em = _compute_entry_max(daily, brk, pivot_level=100.0, lookback=10)
        assert em == pytest.approx(102.0)

    def test_breakout_low_excluded_from_window(self) -> None:
        """B2-LEV.2 — fenêtre EXCLUSIVE du breakout candle."""
        # 10 bars-before all at low=95; breakout day low=80 (deep) — must be ignored.
        daily, brk = _make_daily_for_entry_max([95.0] * 10, breakout_low=80.0)
        em = _compute_entry_max(daily, brk, pivot_level=100.0, lookback=10)
        # If we erroneously included the breakout: low_min=80 → em=120.
        # Correct (exclusive): low_min=95 → em=105.
        assert em == pytest.approx(105.0)

    def test_low_above_pivot_returns_nan(
        self, loguru_caplog: pytest.LogCaptureFixture
    ) -> None:
        """B2-LEV.5 — low_micro_base ≥ pivot → NaN + WARNING log.

        The level assertion locks the "WARNING not DEBUG" contract:
        a future refactor that downgrades the diagnostic would fail
        this test instead of going unnoticed.
        """
        daily, brk = _make_daily_for_entry_max([101.0] * 10)
        em = _compute_entry_max(daily, brk, pivot_level=100.0, lookback=10)
        assert math.isnan(em)

        warnings = [
            r for r in loguru_caplog.records if r.levelno == logging.WARNING
        ]
        levels = [r.levelname for r in loguru_caplog.records]
        assert len(warnings) == 1, f"expected exactly one WARNING; got {levels}"
        assert "low_micro_base" in warnings[0].message
        assert "entry_max" in warnings[0].message

    def test_insufficient_history_returns_nan(
        self, loguru_caplog: pytest.LogCaptureFixture
    ) -> None:
        """B2-LEV.6 — fewer than K bars before breakout → NaN + WARNING log.

        Level assertion locks "WARNING not DEBUG" (same rationale as
        ``test_low_above_pivot_returns_nan``).
        """
        daily, brk = _make_daily_for_entry_max([95.0] * 7)  # only 7 < K=10
        em = _compute_entry_max(daily, brk, pivot_level=100.0, lookback=10)
        assert math.isnan(em)

        warnings = [
            r for r in loguru_caplog.records if r.levelno == logging.WARNING
        ]
        levels = [r.levelname for r in loguru_caplog.records]
        assert len(warnings) == 1, f"expected exactly one WARNING; got {levels}"
        assert "insufficient" in warnings[0].message
        assert "entry_max" in warnings[0].message

    def test_immutability_when_appending_post_breakout_bar(
        self, strategy_config: StrategyConfig
    ) -> None:
        """B2-LEV.7 — entry_max is fixed at signal_date.

        Bars added at or after ``breakout_date`` must not change the
        computed entry_max. This is the load-bearing invariant for
        PendingOrder transport (state_machine_design §2.2).
        """
        # 10 bars-before lows=95; breakout bar close=100, low=99.
        daily, brk = _make_daily_for_entry_max([95.0] * 10)

        before = compute_trade_levels(
            daily=daily,
            pivot=_pivot(100.0),
            config=strategy_config,
            breakout_date=brk,
        )

        # Append one bar AFTER breakout (Tuesday), with absurdly deep low=70.
        next_idx = pd.bdate_range(brk, periods=2, freq="B")[-1]
        appended = pd.DataFrame(
            {
                "open": [99.0],
                "high": [101.0],
                "low": [70.0],
                "close": [100.5],
                "volume": [1_000_000],
            },
            index=[next_idx],
        )
        daily_extended = pd.concat([daily, appended])

        after = compute_trade_levels(
            daily=daily_extended,
            pivot=_pivot(100.0),
            config=strategy_config,
            breakout_date=brk,  # SAME breakout_date
        )
        assert before.entry_max == pytest.approx(after.entry_max)
        assert before.entry_max == pytest.approx(105.0)  # sanity

    def test_lookback_monotonicity(self) -> None:
        """K-extrêmes — increasing K can only lower (or equal) the
        micro-base low → entry_max non-decreasing in K."""
        # 60 bars before breakout: 57 oldest at low=85, 3 newest at low=95.
        lows = [85.0] * 57 + [95.0, 95.0, 95.0]
        daily, brk = _make_daily_for_entry_max(lows)

        em_k3 = _compute_entry_max(daily, brk, pivot_level=100.0, lookback=3)
        em_k60 = _compute_entry_max(daily, brk, pivot_level=100.0, lookback=60)

        # K=3: window = 3 most recent (lows=95). em = 100 + (100-95) = 105.
        # K=60: window includes the deeper 85 lows. em = 100 + (100-85) = 115.
        assert em_k3 == pytest.approx(105.0)
        assert em_k60 == pytest.approx(115.0)
        assert em_k60 >= em_k3
