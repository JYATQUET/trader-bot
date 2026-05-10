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
from trader_bot.data.providers import (
    OHLCVBundle,
    YFinanceProvider,
    _extract_actions,
    _resample_adj_close_to_weekly,
    _scale_to_adjusted,
)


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


# ===========================================================================
# Audit N+3 — coverage gap fixes (Bucket B + C + engagement #2,
# see docs/audits/audit_providers.md)
# ===========================================================================
class TestProvidersAuditN3:
    """Synthetic in-memory tests covering legacy/modern cache paths,
    `_normalise_yf_frame` fallbacks, and engagement #2 OR-half coverage.
    No new parquets, all yfinance calls mocked (interdits §13)."""

    # ----------------- Bucket B — modern cache path -----------------
    def test_from_cache_modern_path_with_adj_close_column(
        self,
        tmp_cache_dir: Path,
        monkeypatch: pytest.MonkeyPatch,
        synthetic_daily: pd.DataFrame,
    ) -> None:
        """l. 213-216: cache containing the modern ``adj_close`` column
        triggers `_scale_to_adjusted` on cache-hit path."""
        from trader_bot.data import providers as prov_mod

        cache = OHLCVCache(root=tmp_cache_dir)
        # Build a modern cache frame: synthetic_daily + adj_close column
        # simulating a 5 % dividend discount.
        cached_frame = synthetic_daily.copy()
        cached_frame["adj_close"] = cached_frame["close"] * 0.95
        cache.put("AAPL", "daily", cached_frame)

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
        # Network never hit (cache hit) AND adjusted is scaled by 0.95
        # (proof that line 216 _scale_to_adjusted was invoked, not the
        # legacy else-branch which would have set adjusted = sliced_raw).
        assert sentinel["called"] is False
        assert not bundle.adj_close.empty
        np.testing.assert_allclose(
            bundle.adjusted["close"].to_numpy(),
            bundle.raw["close"].to_numpy() * 0.95,
            rtol=1e-9,
        )

    # ----------------- Bucket C — _from_cache empty guard ------------
    def test_from_cache_returns_none_when_cached_ohlcv_is_empty(
        self,
        tmp_cache_dir: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """l. 197-198: when the cache returns an empty OHLCV frame,
        `_from_cache` returns None and the provider falls back to network."""
        from unittest.mock import MagicMock

        from trader_bot.data import providers as prov_mod

        # Use a MagicMock cache returning (empty_df, empty_actions, meta).

        mock_cache = MagicMock(spec=OHLCVCache)
        mock_cache.get.return_value = (
            pd.DataFrame(),  # empty ohlcv
            pd.DataFrame(),  # empty actions
            {},  # meta
        )

        called = {"n": 0}

        def fake_download(*_a: object, **_kw: object) -> pd.DataFrame:
            called["n"] += 1
            return _make_yf_response_frame()

        monkeypatch.setattr(prov_mod.yf, "download", fake_download)
        provider = YFinanceProvider(cache=mock_cache)
        provider.fetch_ohlcv(
            "AAPL",
            start=date(2024, 1, 2),
            end=date(2024, 1, 13),
            frequency="daily",
        )
        # Network was hit (proof that _from_cache returned None on empty).
        assert called["n"] == 1

    # ----------------- Bucket C — _normalise_yf_frame branches -------
    def test_normalise_yf_frame_no_rename_when_splits_already_present(
        self,
        tmp_cache_dir: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """l. 292 False side: a frame already carrying ``splits`` (lower-case,
        no `Stock Splits` upstream) is left as-is — no rename branch taken."""
        from trader_bot.data import providers as prov_mod

        idx = pd.bdate_range("2024-01-02", periods=10, freq="B")
        base = np.linspace(100, 110, len(idx))
        # Frame with `Splits` (capitalised, lowercases to `splits`) already.
        # No `Stock Splits` ⇒ rename guard False side.
        df = pd.DataFrame(
            {
                "Open": base,
                "High": base + 1,
                "Low": base - 1,
                "Close": base + 0.5,
                "Adj Close": base + 0.5,
                "Volume": np.full(len(idx), 1_000_000, dtype="int64"),
                "Dividends": 0.0,
                "Splits": 0.0,  # already named splits (post-lowercase)
            },
            index=idx,
        )
        df.index.name = "Date"
        monkeypatch.setattr(prov_mod.yf, "download", lambda *a, **kw: df.copy())

        provider = YFinanceProvider(cache=None)
        bundle = provider.fetch_ohlcv(
            "AAPL",
            start=date(2024, 1, 2),
            end=date(2024, 1, 13),
            frequency="daily",
        )
        # No `stock_splits` was present so no rename happened — but the
        # frame should still parse correctly.
        assert isinstance(bundle, OHLCVBundle)
        assert bundle.actions.empty  # all events are 0.0

    def test_normalise_yf_frame_coerces_non_datetime_index(
        self,
        tmp_cache_dir: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """l. 294-295: a frame whose index is not a `DatetimeIndex` is
        coerced via `pd.to_datetime`."""
        from trader_bot.data import providers as prov_mod

        # Build a frame with a plain Index of date strings (not DatetimeIndex).
        date_strs = [f"2024-01-{d:02d}" for d in (2, 3, 4, 5, 8, 9, 10, 11, 12, 15)]
        plain_idx = pd.Index(date_strs)
        base = np.linspace(100, 110, len(plain_idx))
        df = pd.DataFrame(
            {
                "Open": base,
                "High": base + 1,
                "Low": base - 1,
                "Close": base + 0.5,
                "Adj Close": base + 0.5,
                "Volume": np.full(len(plain_idx), 1_000_000, dtype="int64"),
                "Dividends": 0.0,
                "Stock Splits": 0.0,
            },
            index=plain_idx,
        )
        monkeypatch.setattr(prov_mod.yf, "download", lambda *a, **kw: df.copy())

        provider = YFinanceProvider(cache=None)
        bundle = provider.fetch_ohlcv(
            "AAPL",
            start=date(2024, 1, 2),
            end=date(2024, 1, 15),
            frequency="daily",
        )
        # The coerced index must now be a DatetimeIndex.
        assert isinstance(bundle.raw.index, pd.DatetimeIndex)

    def test_normalise_yf_frame_falls_back_adj_close_to_close_when_missing(
        self,
        tmp_cache_dir: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """l. 298-299: a frame missing `adj_close` falls back to `close`."""
        from trader_bot.data import providers as prov_mod

        idx = pd.bdate_range("2024-01-02", periods=10, freq="B")
        base = np.linspace(100, 110, len(idx))
        df = pd.DataFrame(
            {
                "Open": base,
                "High": base + 1,
                "Low": base - 1,
                "Close": base + 0.5,
                # NO `Adj Close` — fallback expected
                "Volume": np.full(len(idx), 1_000_000, dtype="int64"),
                "Dividends": 0.0,
                "Stock Splits": 0.0,
            },
            index=idx,
        )
        df.index.name = "Date"
        monkeypatch.setattr(prov_mod.yf, "download", lambda *a, **kw: df.copy())

        provider = YFinanceProvider(cache=None)
        bundle = provider.fetch_ohlcv(
            "AAPL",
            start=date(2024, 1, 2),
            end=date(2024, 1, 13),
            frequency="daily",
        )
        # adj_close was filled from close ⇒ they are equal.
        np.testing.assert_array_equal(
            bundle.adj_close.to_numpy(),
            bundle.raw["close"].to_numpy(),
        )

    # ----------------- Engagement #2 — OR halves explicit ------------
    def test_yfinance_returning_none_raises_after_retries(
        self,
        tmp_cache_dir: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """l. 258 OR half `df is None`: yfinance returning None must
        trigger the same RuntimeError path as the empty case (engagement #2
        anti-monotonicity)."""
        from trader_bot.data import providers as prov_mod

        monkeypatch.setattr(prov_mod.yf, "download", lambda *a, **kw: None)
        provider = YFinanceProvider(cache=None, retries=1, backoff_s=0.0)
        with pytest.raises(RuntimeError, match="exhausted retries"):
            provider.fetch_ohlcv(
                "AAPL",
                start=date(2024, 1, 2),
                end=date(2024, 1, 13),
                frequency="daily",
            )

    def test_from_cache_returns_none_when_cache_starts_after_request_start(
        self,
        tmp_cache_dir: Path,
        monkeypatch: pytest.MonkeyPatch,
        synthetic_daily: pd.DataFrame,
    ) -> None:
        """l. 202 OR half `idx_min > start`: a cache whose first date is
        AFTER the request start date is unusable — fall back to network
        (engagement #2 anti-monotonicity)."""
        from trader_bot.data import providers as prov_mod

        cache = OHLCVCache(root=tmp_cache_dir)
        # Cache covers only the LAST 5 bars of synthetic_daily.
        cache.put("AAPL", "daily", synthetic_daily.iloc[-5:])

        called = {"n": 0}

        def fake_download(*_a: object, **_kw: object) -> pd.DataFrame:
            called["n"] += 1
            return _make_yf_response_frame()

        monkeypatch.setattr(prov_mod.yf, "download", fake_download)
        provider = YFinanceProvider(cache=cache)
        provider.fetch_ohlcv(
            "AAPL",
            # Request the FULL range (cache.idx_min > request.start).
            start=synthetic_daily.index[0].date(),
            end=synthetic_daily.index[-1].date(),
            frequency="daily",
        )
        assert called["n"] == 1  # network was hit


# ---------------------------------------------------------------------------
# Bucket C — direct unit tests on private helpers
# ---------------------------------------------------------------------------
def test_scale_to_adjusted_returns_copy_when_raw_empty() -> None:
    """l. 317-318: empty raw DataFrame returns a copy (not the original)."""
    raw = pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
    adj_close = pd.Series(dtype=float)
    result = _scale_to_adjusted(raw, adj_close)
    assert result.empty
    assert result is not raw  # `.copy()` returns a distinct frame


def test_resample_adj_close_to_weekly_returns_copy_when_empty() -> None:
    """l. 331-332: empty adj_close series returns a copy."""
    adj_close = pd.Series(dtype=float)
    weekly_index = pd.DatetimeIndex([])
    result = _resample_adj_close_to_weekly(adj_close, weekly_index)
    assert result.empty
    assert result is not adj_close


def test_extract_actions_no_cols_returns_empty_frame() -> None:
    """l. 340-341: a frame with neither `dividends` nor `splits` columns
    yields an empty actions frame with the expected schema."""
    df = pd.DataFrame(
        {"open": [100.0], "high": [101.0], "low": [99.0], "close": [100.5]}
    )
    result = _extract_actions(df)
    assert result.empty
    assert list(result.columns) == ["dividends", "splits"]


def test_extract_actions_fills_missing_dividends() -> None:
    """l. 343-344: a frame with only `splits` gets `dividends = 0.0`."""
    idx = pd.bdate_range("2024-01-02", periods=3, freq="B")
    df = pd.DataFrame({"splits": [0.0, 2.0, 0.0]}, index=idx)
    result = _extract_actions(df)
    # Only the non-zero split row survives the final mask.
    assert len(result) == 1
    assert result["dividends"].iloc[0] == 0.0
    assert result["splits"].iloc[0] == 2.0


def test_extract_actions_fills_missing_splits() -> None:
    """l. 345-346: a frame with only `dividends` gets `splits = 0.0`."""
    idx = pd.bdate_range("2024-01-02", periods=3, freq="B")
    df = pd.DataFrame({"dividends": [0.0, 0.5, 0.0]}, index=idx)
    result = _extract_actions(df)
    assert len(result) == 1
    assert result["dividends"].iloc[0] == 0.5
    assert result["splits"].iloc[0] == 0.0
