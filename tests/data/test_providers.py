"""Unit + integration tests for trader_bot.data.providers.YFinanceProvider.

Unit tests fully mock yfinance so they run offline. Integration tests hit
the live yfinance API and cover:

* AAPL 4-for-1 split on 2020-08-31 (locked decision Q7) — basic structure.
* Three back-adjustment cross-checks against ``yfinance auto_adjust=True``
  with **tolerance 0.1 %** (Phase 2 clarification):
    - AAPL 2020 (split + dividends)
    - MSFT 2023 (dividends only, no split)
    - NVDA 2024 (10-for-1 split on 2024-06-10)
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yfinance as yf

from trader_bot.data.cache import OHLCVCache
from trader_bot.data.providers import OHLCVBundle, YFinanceProvider


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _make_yf_response_frame() -> pd.DataFrame:
    """Build a frame shaped like yfinance.download() returns.

    yfinance returns columns: Open, High, Low, Close, Adj Close, Volume,
    Dividends, Stock Splits — capitalised, with date index.
    """
    idx = pd.bdate_range("2024-01-02", periods=10, freq="B")
    base = np.linspace(100, 110, len(idx))
    df = pd.DataFrame(
        {
            "Open": base,
            "High": base + 1,
            "Low": base - 1,
            "Close": base + 0.5,
            "Adj Close": base + 0.5,
            "Volume": np.full(len(idx), 1_000_000, dtype="int64"),
            "Dividends": 0.0,
            "Stock Splits": 0.0,
        },
        index=idx,
    )
    df.index.name = "Date"
    return df


# ---------------------------------------------------------------------------
# Unit tests (mocked yfinance)
# ---------------------------------------------------------------------------
class TestYFinanceProviderUnit:
    def test_fetch_daily_normalises_columns_and_writes_cache(
        self,
        tmp_cache_dir: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        from trader_bot.data import providers as prov_mod

        fake = _make_yf_response_frame()
        monkeypatch.setattr(
            prov_mod.yf, "download", lambda *args, **kwargs: fake.copy()
        )

        cache = OHLCVCache(root=tmp_cache_dir)
        provider = YFinanceProvider(cache=cache)
        bundle = provider.fetch_ohlcv(
            "AAPL",
            start=date(2024, 1, 2),
            end=date(2024, 1, 13),
            frequency="daily",
        )
        assert isinstance(bundle, OHLCVBundle)
        assert bundle.ticker == "AAPL"
        assert bundle.frequency == "daily"
        assert list(bundle.raw.columns) == [
            "open",
            "high",
            "low",
            "close",
            "volume",
        ]
        assert bundle.actions.empty
        assert cache.has("AAPL", "daily")

    def test_fetch_weekly_resamples_to_friday(
        self,
        tmp_cache_dir: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        from trader_bot.data import providers as prov_mod

        fake = _make_yf_response_frame()
        monkeypatch.setattr(
            prov_mod.yf, "download", lambda *args, **kwargs: fake.copy()
        )

        provider = YFinanceProvider(cache=None)
        bundle = provider.fetch_ohlcv(
            "AAPL",
            start=date(2024, 1, 2),
            end=date(2024, 1, 13),
            frequency="weekly",
        )
        assert (bundle.raw.index.dayofweek == 4).all()
        assert len(bundle.raw) <= len(fake)

    def test_split_event_extracted_into_actions(
        self,
        tmp_cache_dir: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        from trader_bot.data import providers as prov_mod

        fake = _make_yf_response_frame()
        # Inject a 2-for-1 split event on the 5th bar.
        # yfinance's ``Close`` is already split-adjusted upstream, so we do
        # NOT re-scale prices here — only the event flag matters.
        split_date = fake.index[5]
        fake.loc[split_date, "Stock Splits"] = 2.0

        monkeypatch.setattr(
            prov_mod.yf, "download", lambda *args, **kwargs: fake.copy()
        )

        provider = YFinanceProvider(cache=None)
        bundle = provider.fetch_ohlcv(
            "AAPL",
            start=date(2024, 1, 2),
            end=date(2024, 1, 13),
            frequency="daily",
        )
        assert not bundle.actions.empty
        assert bundle.actions.loc[split_date, "splits"] == 2.0

    def test_adjusted_uses_adj_close_ratio(
        self,
        tmp_cache_dir: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        from trader_bot.data import providers as prov_mod

        fake = _make_yf_response_frame()
        # Make Adj Close differ from Close to simulate dividend adjustment:
        # adj_close = close * 0.95 (uniform 5% discount).
        fake["Adj Close"] = fake["Close"] * 0.95

        monkeypatch.setattr(
            prov_mod.yf, "download", lambda *args, **kwargs: fake.copy()
        )

        provider = YFinanceProvider(cache=None)
        bundle = provider.fetch_ohlcv(
            "AAPL",
            start=date(2024, 1, 2),
            end=date(2024, 1, 13),
            frequency="daily",
        )
        # adjusted OHLC = raw OHLC * (adj_close / close) = raw * 0.95
        np.testing.assert_allclose(
            bundle.adjusted["close"].to_numpy(),
            bundle.raw["close"].to_numpy() * 0.95,
        )
        np.testing.assert_allclose(
            bundle.adjusted["high"].to_numpy(),
            bundle.raw["high"].to_numpy() * 0.95,
        )
        # Volume left untouched (yfinance reports it identically).
        np.testing.assert_array_equal(
            bundle.adjusted["volume"].to_numpy(),
            bundle.raw["volume"].to_numpy(),
        )

    def test_retries_then_succeeds(
        self,
        tmp_cache_dir: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        from trader_bot.data import providers as prov_mod

        attempts = {"count": 0}

        def flaky(*_a: object, **_kw: object) -> pd.DataFrame:
            attempts["count"] += 1
            if attempts["count"] < 2:
                msg = "transient"
                raise RuntimeError(msg)
            return _make_yf_response_frame()

        monkeypatch.setattr(prov_mod.yf, "download", flaky)
        provider = YFinanceProvider(cache=None, retries=3, backoff_s=0.0)
        bundle = provider.fetch_ohlcv(
            "AAPL",
            start=date(2024, 1, 2),
            end=date(2024, 1, 13),
            frequency="daily",
        )
        assert not bundle.raw.empty
        assert attempts["count"] == 2

    def test_retries_exhausted_raises(
        self,
        tmp_cache_dir: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        from trader_bot.data import providers as prov_mod

        def always_fail(*_a: object, **_kw: object) -> pd.DataFrame:
            msg = "boom"
            raise RuntimeError(msg)

        monkeypatch.setattr(prov_mod.yf, "download", always_fail)
        provider = YFinanceProvider(cache=None, retries=2, backoff_s=0.0)
        with pytest.raises(RuntimeError, match="exhausted retries"):
            provider.fetch_ohlcv(
                "AAPL",
                start=date(2024, 1, 2),
                end=date(2024, 1, 13),
                frequency="daily",
            )

    def test_cache_hit_avoids_network(
        self,
        tmp_cache_dir: Path,
        monkeypatch: pytest.MonkeyPatch,
        synthetic_daily: pd.DataFrame,
    ) -> None:
        from trader_bot.data import providers as prov_mod

        cache = OHLCVCache(root=tmp_cache_dir)
        cache.put("AAPL", "daily", synthetic_daily)

        sentinel = {"called": False}

        def boom(*_a: object, **_kw: object) -> pd.DataFrame:
            sentinel["called"] = True
            msg = "should not be called"
            raise AssertionError(msg)

        monkeypatch.setattr(prov_mod.yf, "download", boom)
        provider = YFinanceProvider(cache=cache)
        bundle = provider.fetch_ohlcv(
            "AAPL",
            start=synthetic_daily.index.min().date(),
            end=synthetic_daily.index.max().date(),
            frequency="daily",
        )
        assert sentinel["called"] is False
        assert not bundle.raw.empty

    def test_partial_cache_falls_back_to_network(
        self,
        tmp_cache_dir: Path,
        monkeypatch: pytest.MonkeyPatch,
        synthetic_daily: pd.DataFrame,
    ) -> None:
        from trader_bot.data import providers as prov_mod

        cache = OHLCVCache(root=tmp_cache_dir)
        # Cache only covers part of the requested range.
        cache.put("AAPL", "daily", synthetic_daily.iloc[:5])

        called = {"n": 0}

        def fake_download(*_a: object, **_kw: object) -> pd.DataFrame:
            called["n"] += 1
            return _make_yf_response_frame()

        monkeypatch.setattr(prov_mod.yf, "download", fake_download)
        provider = YFinanceProvider(cache=cache)
        provider.fetch_ohlcv(
            "AAPL",
            start=synthetic_daily.index[0].date(),
            end=synthetic_daily.index[-1].date(),
            frequency="daily",
        )
        assert called["n"] == 1  # network was hit

    def test_empty_yfinance_response_raises(
        self,
        tmp_cache_dir: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        from trader_bot.data import providers as prov_mod

        empty = pd.DataFrame()
        monkeypatch.setattr(prov_mod.yf, "download", lambda *a, **kw: empty)
        provider = YFinanceProvider(cache=None, retries=1, backoff_s=0.0)
        with pytest.raises(RuntimeError, match="exhausted retries"):
            provider.fetch_ohlcv(
                "AAPL",
                start=date(2024, 1, 2),
                end=date(2024, 1, 13),
                frequency="daily",
            )

    def test_weekly_actions_resampling(
        self,
        tmp_cache_dir: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        from trader_bot.data import providers as prov_mod

        # Two events in the same week ⇒ should appear in a single weekly bucket.
        idx = pd.bdate_range("2024-01-02", periods=20, freq="B")
        df = pd.DataFrame(
            {
                "Open": np.linspace(100, 110, 20),
                "High": np.linspace(101, 111, 20),
                "Low": np.linspace(99, 109, 20),
                "Close": np.linspace(100, 110, 20),
                "Adj Close": np.linspace(100, 110, 20),
                "Volume": np.full(20, 1_000_000, dtype="int64"),
                "Dividends": 0.0,
                "Stock Splits": 0.0,
            },
            index=idx,
        )
        df.index.name = "Date"
        # Inject events on Tue + Thu of week 2 (resamples to same Friday)
        df.loc[idx[6], "Stock Splits"] = 2.0  # Tue
        df.loc[idx[8], "Dividends"] = 0.5  # Thu

        monkeypatch.setattr(prov_mod.yf, "download", lambda *a, **kw: df.copy())

        provider = YFinanceProvider(cache=None)
        bundle = provider.fetch_ohlcv(
            "AAPL",
            start=idx[0].date(),
            end=idx[-1].date(),
            frequency="weekly",
        )
        assert not bundle.actions.empty
        assert (bundle.actions["splits"] == 2.0).any()
        assert (bundle.actions["dividends"] == 0.5).any()

    def test_refresh_forces_network(
        self,
        tmp_cache_dir: Path,
        monkeypatch: pytest.MonkeyPatch,
        synthetic_daily: pd.DataFrame,
    ) -> None:
        from trader_bot.data import providers as prov_mod

        cache = OHLCVCache(root=tmp_cache_dir)
        cache.put("AAPL", "daily", synthetic_daily)

        called = {"n": 0}

        def fake_download(*_a: object, **_kw: object) -> pd.DataFrame:
            called["n"] += 1
            return _make_yf_response_frame()

        monkeypatch.setattr(prov_mod.yf, "download", fake_download)
        provider = YFinanceProvider(cache=cache)
        provider.fetch_ohlcv(
            "AAPL",
            start=date(2024, 1, 2),
            end=date(2024, 1, 13),
            frequency="daily",
            refresh=True,
        )
        assert called["n"] == 1


# ---------------------------------------------------------------------------
# Integration test — AAPL 2020 4-for-1 split (locked decision Q7)
# ---------------------------------------------------------------------------
@pytest.mark.integration
def test_aapl_2020_split_event_present(tmp_path: Path) -> None:
    """The 4-for-1 split on 2020-08-31 must be visible in ``actions``.

    Locked decision Q7: this test must exist in Phase 1. The numerical
    correctness of the back-adjustment is validated by the dedicated
    ``test_back_adjustment_matches_yfinance_*`` integration tests below.
    """
    cache = OHLCVCache(root=tmp_path / "cache")
    provider = YFinanceProvider(cache=cache, retries=3)
    bundle = provider.fetch_ohlcv(
        "AAPL",
        start=date(2020, 8, 1),
        end=date(2020, 9, 30),
        frequency="daily",
        refresh=True,
    )

    assert not bundle.actions.empty
    split_date = pd.Timestamp("2020-08-31")
    nearby = bundle.actions.loc[
        bundle.actions.index >= split_date - pd.Timedelta(days=1)
    ]
    assert (nearby["splits"] == 4.0).any(), (
        f"Expected 4-for-1 split around 2020-08-31; got actions:\n"
        f"{bundle.actions}"
    )


# ---------------------------------------------------------------------------
# Integration tests — back-adjustment cross-check vs yfinance auto_adjust=True
# (Phase 2 clarification, tolerance 0.1 %)
# ---------------------------------------------------------------------------
def _fetch_yfinance_auto_adjusted(
    ticker: str, start: date, end: date
) -> pd.DataFrame:
    """Fetch the ``auto_adjust=True`` series directly from yfinance."""
    end_exclusive = (pd.Timestamp(end) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    df = yf.download(
        tickers=ticker,
        start=pd.Timestamp(start).strftime("%Y-%m-%d"),
        end=end_exclusive,
        interval="1d",
        auto_adjust=True,
        actions=False,
        progress=False,
        threads=False,
    )
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]
    df.index = pd.to_datetime(df.index).tz_localize(None)
    return df


def _assert_back_adjustment_matches_yfinance(
    ticker: str,
    start: date,
    end: date,
    tolerance: float,
    tmp_path: Path,
) -> None:
    """Compare our back-adjusted close to ``yfinance auto_adjust=True``."""
    cache = OHLCVCache(root=tmp_path / "cache")
    provider = YFinanceProvider(cache=cache, retries=3)
    bundle = provider.fetch_ohlcv(
        ticker, start=start, end=end, frequency="daily", refresh=True
    )
    yf_adj = _fetch_yfinance_auto_adjusted(ticker, start, end)

    common_idx = bundle.adjusted.index.intersection(yf_adj.index)
    assert len(common_idx) > 10, f"too few common bars for {ticker}"
    our_close = bundle.adjusted.loc[common_idx, "close"].astype(float)
    yf_close = yf_adj.loc[common_idx, "close"].astype(float)

    rel_err = (our_close - yf_close).abs() / yf_close.abs()
    max_err = float(rel_err.max())
    assert max_err < tolerance, (
        f"{ticker}: back-adjustment drifted vs yfinance auto_adjust=True. "
        f"max rel err = {max_err:.4%} (tolerance = {tolerance:.4%}). "
        f"Top 5 worst:\n{rel_err.sort_values(ascending=False).head().to_string()}"
    )


@pytest.mark.integration
def test_back_adjustment_matches_yfinance_aapl_2020(tmp_path: Path) -> None:
    """AAPL 2020 — 4-for-1 split + quarterly dividends.

    Tolerance 0.1 % per Phase 2 clarification.
    """
    _assert_back_adjustment_matches_yfinance(
        "AAPL",
        start=date(2020, 1, 2),
        end=date(2020, 12, 31),
        tolerance=0.001,
        tmp_path=tmp_path,
    )


@pytest.mark.integration
def test_back_adjustment_matches_yfinance_msft_2023(tmp_path: Path) -> None:
    """MSFT 2023 — dividends only, no split.

    Tolerance 0.1 % per Phase 2 clarification.
    """
    _assert_back_adjustment_matches_yfinance(
        "MSFT",
        start=date(2023, 1, 3),
        end=date(2023, 12, 29),
        tolerance=0.001,
        tmp_path=tmp_path,
    )


@pytest.mark.integration
def test_back_adjustment_matches_yfinance_nvda_2024(tmp_path: Path) -> None:
    """NVDA 2024 — 10-for-1 split on 2024-06-10 + quarterly dividends.

    Tolerance 0.1 % per Phase 2 clarification.
    """
    _assert_back_adjustment_matches_yfinance(
        "NVDA",
        start=date(2024, 1, 2),
        end=date(2024, 12, 31),
        tolerance=0.001,
        tmp_path=tmp_path,
    )
