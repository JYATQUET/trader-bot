"""Unit tests for trader_bot.reporting.regimes.

Per brief §7.2 + DR3.
"""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest

from trader_bot.reporting.regimes import (
    bucket_trades_by_regime,
    compute_market_regimes,
)
from trader_bot.strategy.types import Phase, TradeRecord


def _make_spy_history(closes: list[float], start: str = "2023-01-02") -> pd.DataFrame:
    n = len(closes)
    idx = pd.bdate_range(start, periods=n, freq="B")
    return pd.DataFrame({"close": closes}, index=idx)


def _make_record(
    *, signal_date: date, entry_date: date | None = None, cancelled: bool = False,
    trade_id: str = "t",
) -> TradeRecord:
    return TradeRecord(
        trade_id=trade_id, ticker="AAPL",
        signal_date=signal_date,
        breakout_date=signal_date,
        entry_date=entry_date,
        exit_date=None if cancelled else date(2024, 12, 31),
        duration_days=None, duration_weeks=None,
        entry_price=None if cancelled else 100.0,
        stop_initial=None if cancelled else 95.0,
        r_initial=None if cancelled else 5.0,
        qty_initial=None if cancelled else 10,
        target_r1=None, target_r2=None,
        entry_max=102.0, pivot=100.0,
        exit_price_avg=None, exits=(),
        pnl_r=0.0, pnl_dollars=0.0, pnl_eur=0.0, pnl_pct=0.0,
        max_phase_reached=None if cancelled else Phase.OPEN_RISK,
        final_regime=None, n_regime_changes=0,
        exit_reason="CANCELLED_GAP" if cancelled else "TARGET",  # type: ignore[arg-type]
        splits_applied=(), event_ids=(),
        score_at_signal=80.0,
        risk_budget_eur=100.0, fx_rate_usd_per_eur=1.1,
    )


class TestComputeMarketRegimes:
    def test_bull_when_spy_above_sma200(self) -> None:
        # 250 days rising linearly above SMA.
        closes = [400.0 + i * 0.5 for i in range(250)]
        spy = _make_spy_history(closes)
        regimes = compute_market_regimes(spy, sma_period=200)
        # Last value should be BULL (close > SMA).
        assert regimes.iloc[-1] == "BULL"

    def test_bear_when_spy_below_sma200(self) -> None:
        # First 200 days rising, then crash to below SMA.
        closes = [400.0 + i * 0.5 for i in range(200)] + [400.0] * 50
        spy = _make_spy_history(closes)
        regimes = compute_market_regimes(spy, sma_period=200)
        # Last value should be BEAR (close 400 < SMA which is higher).
        assert regimes.iloc[-1] == "BEAR"

    def test_unknown_during_warmup(self) -> None:
        closes = [400.0 + i * 0.5 for i in range(50)]  # < 200 → all warm-up
        spy = _make_spy_history(closes)
        regimes = compute_market_regimes(spy, sma_period=200)
        # All UNKNOWN during warm-up.
        assert (regimes == "UNKNOWN").all()

    def test_dr3_all_spy_missing_returns_empty_series(self) -> None:
        """DR3: empty SPY DataFrame → empty regimes Series."""
        empty = pd.DataFrame()
        regimes = compute_market_regimes(empty)
        assert regimes.empty

    def test_dr3_spy_without_close_returns_empty(self) -> None:
        spy = pd.DataFrame({"high": [100.0]}, index=pd.DatetimeIndex(["2024-01-02"]))
        regimes = compute_market_regimes(spy)
        assert regimes.empty

    def test_spy_gap_forward_fills_last_known_regime(self) -> None:
        """§4.2: mid-series NaN close → forward-fill BULL/BEAR (not UNKNOWN)."""
        # 250 days rising, then inject 5 NaN closes mid-series.
        closes_list: list[float] = [400.0 + i * 0.5 for i in range(250)]
        # The last regime before the gap is BULL.
        spy = _make_spy_history(closes_list)
        # Inject NaN for 5 consecutive days far past warm-up (e.g. at index 220-224).
        spy.iloc[220:225] = np.nan
        regimes = compute_market_regimes(spy, sma_period=200)
        # After warm-up (200 bars), gap region should be BULL (forward-filled).
        gap_regimes = regimes.iloc[220:225]
        assert (gap_regimes == "BULL").all()


class TestBucketTradesByRegime:
    @pytest.fixture
    def synthetic_regimes(self) -> pd.Series:
        idx = pd.date_range("2024-01-01", periods=10, freq="D")
        values = ["BULL"] * 5 + ["BEAR"] * 5
        return pd.Series(values, index=idx, dtype=object)

    def test_executed_trade_bucketed_by_entry_date(
        self, synthetic_regimes: pd.Series,
    ) -> None:
        rec = _make_record(
            signal_date=date(2024, 1, 1),
            entry_date=date(2024, 1, 3),
        )
        buckets = bucket_trades_by_regime((rec,), synthetic_regimes)
        # Jan 3 is a BULL day.
        assert rec in buckets["BULL"]
        assert rec not in buckets["BEAR"]
        assert rec not in buckets["UNKNOWN"]

    def test_cancelled_trade_bucketed_by_signal_date(
        self, synthetic_regimes: pd.Series,
    ) -> None:
        rec = _make_record(
            signal_date=date(2024, 1, 8),  # BEAR period
            cancelled=True,
        )
        buckets = bucket_trades_by_regime((rec,), synthetic_regimes)
        assert rec in buckets["BEAR"]

    def test_missing_regime_date_forwards_fill(
        self, synthetic_regimes: pd.Series,
    ) -> None:
        # Use a date AFTER the regimes index (no exact match).
        rec = _make_record(
            signal_date=date(2024, 1, 1),
            entry_date=date(2024, 1, 20),  # well past Jan 10 (last index)
        )
        buckets = bucket_trades_by_regime((rec,), synthetic_regimes)
        # Last known regime is BEAR (last 5 days).
        assert rec in buckets["BEAR"]

    def test_empty_regimes_all_unknown(self) -> None:
        rec = _make_record(
            signal_date=date(2024, 1, 1),
            entry_date=date(2024, 1, 3),
        )
        empty = pd.Series(dtype=object)
        buckets = bucket_trades_by_regime((rec,), empty)
        assert rec in buckets["UNKNOWN"]

    def test_three_buckets_always_present(
        self, synthetic_regimes: pd.Series,
    ) -> None:
        """All 3 keys (BULL/BEAR/UNKNOWN) present, even if some empty."""
        buckets = bucket_trades_by_regime((), synthetic_regimes)
        assert set(buckets.keys()) == {"BULL", "BEAR", "UNKNOWN"}
        assert buckets["BULL"] == ()
        assert buckets["BEAR"] == ()
        assert buckets["UNKNOWN"] == ()

    def test_ref_date_before_all_regimes_returns_unknown(
        self, synthetic_regimes: pd.Series,
    ) -> None:
        """Cover _regime_at fallback when no earlier regime exists."""
        # synthetic_regimes starts on 2024-01-01; use a date strictly before.
        rec = _make_record(
            signal_date=date(2023, 6, 1),
            entry_date=date(2023, 6, 5),
        )
        buckets = bucket_trades_by_regime((rec,), synthetic_regimes)
        assert rec in buckets["UNKNOWN"]

    def test_sma_period_one_covers_no_warmup_branch(self) -> None:
        """Cover compute_market_regimes branch where n_warmup == 0
        (SMA valid from the first bar). sma_period=1 → SMA == close."""
        closes = [400.0, 401.0, 402.0, 403.0]
        idx = pd.bdate_range("2024-01-02", periods=len(closes), freq="B")
        spy = pd.DataFrame({"close": closes}, index=idx)
        regimes = compute_market_regimes(spy, sma_period=1)
        # close == SMA → BEAR (close <= SMA via the <= branch).
        assert (regimes == "BEAR").all()
