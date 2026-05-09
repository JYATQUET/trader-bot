"""Tests for ``backtest.data_feeder`` (Phase 3b module 10 part 2/2).

Plan covers the 28 cases from ``docs/briefs/brief_data_feeder_v1_1.md``
§6.2 in 9 sections.
"""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import pytest

from trader_bot.backtest.clock import Clock
from trader_bot.backtest.data_feeder import DataFeeder
from trader_bot.data.cache import OHLCVCache
from trader_bot.strategy.types import DailyBar

from .conftest import (
    make_actions_df,
    make_daily_ohlcv,
    make_fx_series,
    make_workdays,
    populate_cache,
)

WEEK1_MON = date(2026, 5, 4)
START = WEEK1_MON
END = date(2026, 5, 22)  # ~3 weeks of weekdays


def _seed_minimal_cache(cache: OHLCVCache, *, fx: bool = True) -> None:
    """Populate cache with one ticker (AAPL) + EURUSD FX."""
    aapl_df = make_daily_ohlcv(WEEK1_MON, 15)
    populate_cache(cache, "AAPL", aapl_df, actions=make_actions_df())
    if fx:
        fx_df = make_fx_series(WEEK1_MON, 15)
        populate_cache(cache, "EURUSD=X", fx_df, actions=make_actions_df())


# ===========================================================================
# Section 1 — Ctor success path (4 tests)
# ===========================================================================
def test_section1_1_ctor_nominal_multi_tickers(fake_cache: OHLCVCache) -> None:
    for t in ("AAPL", "MSFT", "GOOG"):
        populate_cache(fake_cache, t, make_daily_ohlcv(WEEK1_MON, 15))
    populate_cache(fake_cache, "EURUSD=X", make_fx_series(WEEK1_MON, 15))

    feeder = DataFeeder(("AAPL", "MSFT", "GOOG"), START, END, fake_cache)

    assert set(feeder.effective_universe) == {"AAPL", "MSFT", "GOOG"}
    assert feeder.start_date == START
    assert feeder.end_date == END


def test_section1_2_ctor_fx_cache_hit(fake_cache: OHLCVCache) -> None:
    """FX present in cache → no yfinance fallback used."""
    _seed_minimal_cache(fake_cache, fx=True)
    feeder = DataFeeder(("AAPL",), START, END, fake_cache)
    # FX rate is filled at init for at least one trading date.
    rate = feeder.fx_rate(WEEK1_MON)
    assert rate is not None and rate > 0


def test_section1_3_ctor_trading_dates_union(fake_cache: OHLCVCache) -> None:
    """Different IPO dates ⇒ trading_dates is the UNION (not intersection)."""
    aapl_df = make_daily_ohlcv(WEEK1_MON, 10)            # weeks 1-2
    new_df = make_daily_ohlcv(date(2026, 5, 18), 5)      # week 3 only
    populate_cache(fake_cache, "AAPL", aapl_df)
    populate_cache(fake_cache, "NEWCO", new_df)
    populate_cache(fake_cache, "EURUSD=X", make_fx_series(WEEK1_MON, 15))

    feeder = DataFeeder(("AAPL", "NEWCO"), START, END, fake_cache)
    td = feeder.trading_dates()
    # 10 AAPL workdays union 5 NEWCO workdays = 15 (disjoint here).
    assert WEEK1_MON in td
    assert date(2026, 5, 18) in td
    assert td == tuple(sorted(td))  # sorted asc


def test_section1_4_effective_universe_sorted(fake_cache: OHLCVCache) -> None:
    for t in ("ZETA", "ALPHA", "MIDX"):
        populate_cache(fake_cache, t, make_daily_ohlcv(WEEK1_MON, 10))
    populate_cache(fake_cache, "EURUSD=X", make_fx_series(WEEK1_MON, 10))
    feeder = DataFeeder(("ZETA", "ALPHA", "MIDX"), START, END, fake_cache)
    assert feeder.effective_universe == ("ALPHA", "MIDX", "ZETA")


# ===========================================================================
# Section 2 — Ctor cache miss tolerant DEC-B (3 tests)
# ===========================================================================
def test_section2_5_partial_cache_miss_tolerated(fake_cache: OHLCVCache) -> None:
    """2 of 3 tickers present → effective_universe = 2 tickers, init OK."""
    populate_cache(fake_cache, "AAPL", make_daily_ohlcv(WEEK1_MON, 10))
    populate_cache(fake_cache, "MSFT", make_daily_ohlcv(WEEK1_MON, 10))
    # GOOG absent.
    populate_cache(fake_cache, "EURUSD=X", make_fx_series(WEEK1_MON, 10))

    feeder = DataFeeder(("AAPL", "MSFT", "GOOG"), START, END, fake_cache)
    assert set(feeder.effective_universe) == {"AAPL", "MSFT"}


def test_section2_6_empty_window_after_slice_skipped(fake_cache: OHLCVCache) -> None:
    """Ticker present in cache but its bars are pre-start → silently skipped."""
    early_df = make_daily_ohlcv(date(2025, 1, 6), 10)  # well before START
    populate_cache(fake_cache, "DELISTED", early_df)
    populate_cache(fake_cache, "AAPL", make_daily_ohlcv(WEEK1_MON, 10))
    populate_cache(fake_cache, "EURUSD=X", make_fx_series(WEEK1_MON, 10))

    feeder = DataFeeder(("AAPL", "DELISTED"), START, END, fake_cache)
    assert feeder.effective_universe == ("AAPL",)


def test_section2_7_zero_tickers_loaded_raises(fake_cache: OHLCVCache) -> None:
    """All universe tickers cache miss → RuntimeError with breakdown."""
    populate_cache(fake_cache, "EURUSD=X", make_fx_series(WEEK1_MON, 10))
    with pytest.raises(RuntimeError, match=r"no tickers loaded"):
        DataFeeder(("AAPL", "MSFT"), START, END, fake_cache)


# ===========================================================================
# Section 3 — Ctor FX (3 tests)
# ===========================================================================
def test_section3_8_fx_cache_miss_yfinance_fallback_ok(
    fake_cache: OHLCVCache,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """FX cache miss → yfinance fallback returning a DataFrame succeeds."""
    populate_cache(fake_cache, "AAPL", make_daily_ohlcv(WEEK1_MON, 10))

    fake_yf_df = pd.DataFrame(
        {
            "Open": [1.10] * 10,
            "High": [1.10] * 10,
            "Low": [1.10] * 10,
            "Close": [1.10] * 10,
            "Volume": [0] * 10,
        },
        index=pd.DatetimeIndex(
            [pd.Timestamp(d) for d in make_workdays(WEEK1_MON, 10)]
        ),
    )

    class _FakeTicker:
        def history(self, **_: object) -> pd.DataFrame:
            return fake_yf_df

    class _FakeYf:
        @staticmethod
        def Ticker(_t: str) -> _FakeTicker:  # noqa: N802 — yfinance API name
            return _FakeTicker()

    import sys
    monkeypatch.setitem(sys.modules, "yfinance", _FakeYf)

    feeder = DataFeeder(("AAPL",), START, END, fake_cache)
    assert feeder.fx_rate(WEEK1_MON) == pytest.approx(1.10)


def test_section3_9_fx_cache_miss_yfinance_raises(
    fake_cache: OHLCVCache,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """FX cache miss + yfinance error → RuntimeError fatal."""
    populate_cache(fake_cache, "AAPL", make_daily_ohlcv(WEEK1_MON, 10))

    class _BadTicker:
        def history(self, **_: object) -> pd.DataFrame:
            msg = "simulated network failure"
            raise RuntimeError(msg)

    class _BadYf:
        @staticmethod
        def Ticker(_t: str) -> _BadTicker:  # noqa: N802 — yfinance API name
            return _BadTicker()

    import sys
    monkeypatch.setitem(sys.modules, "yfinance", _BadYf)

    with pytest.raises(RuntimeError, match=r"cannot fetch FX series"):
        DataFeeder(("AAPL",), START, END, fake_cache)


def test_section3_10_fx_cache_miss_yfinance_empty_raises(
    fake_cache: OHLCVCache,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    populate_cache(fake_cache, "AAPL", make_daily_ohlcv(WEEK1_MON, 10))

    class _EmptyTicker:
        def history(self, **_: object) -> pd.DataFrame:
            return pd.DataFrame()

    class _EmptyYf:
        @staticmethod
        def Ticker(_t: str) -> _EmptyTicker:  # noqa: N802 — yfinance API name
            return _EmptyTicker()

    import sys
    monkeypatch.setitem(sys.modules, "yfinance", _EmptyYf)

    with pytest.raises(RuntimeError, match=r"empty FX series"):
        DataFeeder(("AAPL",), START, END, fake_cache)


# ===========================================================================
# Section 4 — trading_dates (1 test)
# ===========================================================================
def test_section4_11_trading_dates_consumable_by_clock(
    fake_cache: OHLCVCache,
) -> None:
    _seed_minimal_cache(fake_cache)
    feeder = DataFeeder(("AAPL",), START, END, fake_cache)
    clock = Clock(feeder.trading_dates())
    # Smoke check: a known trading date is recognised.
    assert clock.is_trading_day(WEEK1_MON)


# ===========================================================================
# Section 5 — bar_at (4 tests)
# ===========================================================================
def test_section5_12_bar_at_normal_returns_dailybar(fake_cache: OHLCVCache) -> None:
    _seed_minimal_cache(fake_cache)
    feeder = DataFeeder(("AAPL",), START, END, fake_cache)
    bar = feeder.bar_at("AAPL", WEEK1_MON)
    assert bar is not None
    assert isinstance(bar, DailyBar)
    assert bar.date == WEEK1_MON
    assert bar.open > 0 and bar.close > 0
    assert bar.high >= bar.close >= bar.low


def test_section5_13_bar_at_absent_ticker_returns_none(fake_cache: OHLCVCache) -> None:
    _seed_minimal_cache(fake_cache)
    feeder = DataFeeder(("AAPL",), START, END, fake_cache)
    assert feeder.bar_at("UNKNOWN", WEEK1_MON) is None


def test_section5_14_bar_at_pre_ipo_returns_none(fake_cache: OHLCVCache) -> None:
    """Ticker IPO post-START → bar requested earlier → None."""
    ipo_df = make_daily_ohlcv(date(2026, 5, 18), 5)
    populate_cache(fake_cache, "NEWCO", ipo_df)
    populate_cache(fake_cache, "AAPL", make_daily_ohlcv(WEEK1_MON, 15))
    populate_cache(fake_cache, "EURUSD=X", make_fx_series(WEEK1_MON, 15))
    feeder = DataFeeder(("AAPL", "NEWCO"), START, END, fake_cache)
    assert feeder.bar_at("NEWCO", WEEK1_MON) is None  # before IPO date


def test_section5_15_bar_at_nan_ohlc_returns_none(fake_cache: OHLCVCache) -> None:
    """Defensive: NaN OHLC values → bar_at returns None."""
    df = make_daily_ohlcv(WEEK1_MON, 5)
    df.loc[df.index[2], "close"] = float("nan")
    populate_cache(fake_cache, "NANCO", df)
    populate_cache(fake_cache, "EURUSD=X", make_fx_series(WEEK1_MON, 5))
    feeder = DataFeeder(("NANCO",), START, END, fake_cache)
    assert feeder.bar_at("NANCO", df.index[2].date()) is None


# ===========================================================================
# Section 6 — weekly_history (4 tests)
# ===========================================================================
def test_section6_16_weekly_history_friday_nominal(fake_cache: OHLCVCache) -> None:
    _seed_minimal_cache(fake_cache)
    feeder = DataFeeder(("AAPL",), START, END, fake_cache)
    fri = date(2026, 5, 8)
    weekly = feeder.weekly_history("AAPL", fri)
    assert weekly is not None
    assert not weekly.empty
    assert set(weekly.columns) >= {"open", "high", "low", "close", "volume"}
    # Last row should be at or before the requested Friday.
    assert weekly.index[-1].date() <= fri


def test_section6_17_weekly_history_absent_ticker(fake_cache: OHLCVCache) -> None:
    _seed_minimal_cache(fake_cache)
    feeder = DataFeeder(("AAPL",), START, END, fake_cache)
    assert feeder.weekly_history("UNKNOWN", date(2026, 5, 8)) is None


def test_section6_18_weekly_history_recent_ipo_short_df(fake_cache: OHLCVCache) -> None:
    """Recent IPO → weekly history short (caller filters via MIN_HISTORY_WEEKS)."""
    ipo_df = make_daily_ohlcv(date(2026, 5, 18), 5)  # 1 week
    populate_cache(fake_cache, "NEWCO", ipo_df)
    populate_cache(fake_cache, "EURUSD=X", make_fx_series(WEEK1_MON, 15))
    feeder = DataFeeder(("NEWCO",), START, END, fake_cache)
    weekly = feeder.weekly_history("NEWCO", date(2026, 5, 22))
    assert weekly is not None
    # Only 1 weekly bar expected for 1 week of data.
    assert len(weekly) <= 2


def test_section6_19_weekly_history_returns_defensive_copy(
    fake_cache: OHLCVCache,
) -> None:
    """Mutation by the caller must not leak into the internal weekly bundle."""
    _seed_minimal_cache(fake_cache)
    feeder = DataFeeder(("AAPL",), START, END, fake_cache)
    fri = date(2026, 5, 8)
    weekly = feeder.weekly_history("AAPL", fri)
    assert weekly is not None
    weekly.loc[weekly.index[-1], "close"] = -999.0  # mutate the copy

    fresh = feeder.weekly_history("AAPL", fri)
    assert fresh is not None
    assert fresh.iloc[-1]["close"] != -999.0


# ===========================================================================
# Section 7 — fx_rate (4 tests)
# ===========================================================================
def test_section7_20_fx_rate_normal_weekday(fake_cache: OHLCVCache) -> None:
    _seed_minimal_cache(fake_cache)
    feeder = DataFeeder(("AAPL",), START, END, fake_cache)
    rate = feeder.fx_rate(WEEK1_MON)
    assert rate is not None and rate > 0


def test_section7_21_fx_rate_weekend_outside_index_returns_none(
    fake_cache: OHLCVCache,
) -> None:
    """fx_rate on a weekend day not in trading_dates index → None.

    Forward-fill operates over the trading-day index only ; queries
    outside that index return None. Brief §3.2 contract.
    """
    _seed_minimal_cache(fake_cache)
    feeder = DataFeeder(("AAPL",), START, END, fake_cache)
    sat = date(2026, 5, 9)  # Saturday — not in trading_dates index
    assert feeder.fx_rate(sat) is None


def test_section7_22_fx_rate_before_first_known(fake_cache: OHLCVCache) -> None:
    _seed_minimal_cache(fake_cache)
    feeder = DataFeeder(("AAPL",), START, END, fake_cache)
    # Day before the first trading day → out of index.
    assert feeder.fx_rate(date(2026, 4, 1)) is None


def test_section7_23_fx_rate_after_last_known(fake_cache: OHLCVCache) -> None:
    _seed_minimal_cache(fake_cache)
    feeder = DataFeeder(("AAPL",), START, END, fake_cache)
    assert feeder.fx_rate(date(2027, 1, 1)) is None


# ===========================================================================
# Section 8 — actions_window (DEC-A, 3 tests)
# ===========================================================================
def test_section8_24_actions_window_with_split(fake_cache: OHLCVCache) -> None:
    split_day = date(2026, 5, 13)
    aapl_df = make_daily_ohlcv(WEEK1_MON, 15)
    actions = make_actions_df(splits={split_day: 4.0})
    populate_cache(fake_cache, "AAPL", aapl_df, actions=actions)
    populate_cache(fake_cache, "EURUSD=X", make_fx_series(WEEK1_MON, 15))

    feeder = DataFeeder(("AAPL",), START, END, fake_cache)
    window = feeder.actions_window("AAPL", WEEK1_MON, date(2026, 5, 22))
    assert not window.empty
    assert "splits" in window.columns
    assert window.loc[pd.Timestamp(split_day), "splits"] == pytest.approx(4.0)


def test_section8_25_actions_window_absent_ticker_empty(fake_cache: OHLCVCache) -> None:
    _seed_minimal_cache(fake_cache)
    feeder = DataFeeder(("AAPL",), START, END, fake_cache)
    out = feeder.actions_window("UNKNOWN", WEEK1_MON, date(2026, 5, 22))
    assert isinstance(out, pd.DataFrame)
    assert out.empty


def test_section8_26_actions_window_defensive_copy(fake_cache: OHLCVCache) -> None:
    split_day = date(2026, 5, 13)
    populate_cache(
        fake_cache, "AAPL", make_daily_ohlcv(WEEK1_MON, 15),
        actions=make_actions_df(splits={split_day: 4.0}),
    )
    populate_cache(fake_cache, "EURUSD=X", make_fx_series(WEEK1_MON, 15))
    feeder = DataFeeder(("AAPL",), START, END, fake_cache)

    win = feeder.actions_window("AAPL", WEEK1_MON, date(2026, 5, 22))
    win.loc[pd.Timestamp(split_day), "splits"] = -1.0  # mutate the copy

    fresh = feeder.actions_window("AAPL", WEEK1_MON, date(2026, 5, 22))
    assert fresh.loc[pd.Timestamp(split_day), "splits"] == pytest.approx(4.0)


# ===========================================================================
# Section 9 — Métadonnées + integration smoke (2 tests)
# ===========================================================================
def test_section9_27_effective_universe_immutable_tuple(fake_cache: OHLCVCache) -> None:
    _seed_minimal_cache(fake_cache)
    feeder = DataFeeder(("AAPL",), START, END, fake_cache)
    assert isinstance(feeder.effective_universe, tuple)
    assert feeder.effective_universe == ("AAPL",)
    with pytest.raises(TypeError):
        feeder.effective_universe[0] = "MUT"  # type: ignore[index]


def test_section9_28_integration_smoke_clock_consumes_trading_dates(
    fake_cache: OHLCVCache,
) -> None:
    """End-to-end mini: feeder → Clock → is_friday on a known Friday."""
    _seed_minimal_cache(fake_cache)
    feeder = DataFeeder(("AAPL",), START, END, fake_cache)
    clock = Clock(feeder.trading_dates())
    assert clock.is_friday(date(2026, 5, 8)) is True
    # is_trading_day for any loaded weekday must be True.
    for offset in range(5):
        d = WEEK1_MON + timedelta(days=offset)
        if d.weekday() < 5:
            assert clock.is_trading_day(d)
