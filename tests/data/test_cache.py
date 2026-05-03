"""Unit tests for trader_bot.data.cache.OHLCVCache."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from trader_bot.data.cache import OHLCVCache


class TestOHLCVCache:
    def test_has_returns_false_when_empty(self, tmp_cache_dir: Path) -> None:
        cache = OHLCVCache(root=tmp_cache_dir)
        assert cache.has("AAPL", "daily") is False
        assert cache.get("AAPL", "daily") is None
        assert cache.last_date("AAPL", "daily") is None

    def test_put_then_get_roundtrip(
        self,
        tmp_cache_dir: Path,
        synthetic_daily: pd.DataFrame,
    ) -> None:
        cache = OHLCVCache(root=tmp_cache_dir)
        actions = pd.DataFrame(
            {"dividends": [0.5], "splits": [0.0]},
            index=pd.DatetimeIndex(["2024-01-15"], name="date"),
        )
        cache.put("AAPL", "daily", synthetic_daily, actions, {"provider": "test"})
        assert cache.has("AAPL", "daily") is True

        result = cache.get("AAPL", "daily")
        assert result is not None
        ohlcv, got_actions, meta = result
        # parquet does not preserve DatetimeIndex.freq; ignore in comparison
        pd.testing.assert_frame_equal(ohlcv, synthetic_daily, check_freq=False)
        pd.testing.assert_frame_equal(got_actions, actions, check_freq=False)
        assert meta["provider"] == "test"
        assert meta["ticker"] == "AAPL"
        assert meta["frequency"] == "daily"
        assert "written_at" in meta

    def test_put_overwrites_existing(
        self,
        tmp_cache_dir: Path,
        synthetic_daily: pd.DataFrame,
    ) -> None:
        cache = OHLCVCache(root=tmp_cache_dir)
        cache.put("AAPL", "daily", synthetic_daily.iloc[:5])
        cache.put("AAPL", "daily", synthetic_daily.iloc[:10])
        result = cache.get("AAPL", "daily")
        assert result is not None
        ohlcv, _, _ = result
        assert len(ohlcv) == 10

    def test_put_clears_actions_when_empty(
        self,
        tmp_cache_dir: Path,
        synthetic_daily: pd.DataFrame,
    ) -> None:
        cache = OHLCVCache(root=tmp_cache_dir)
        actions = pd.DataFrame(
            {"dividends": [0.5], "splits": [0.0]},
            index=pd.DatetimeIndex(["2024-01-15"], name="date"),
        )
        cache.put("AAPL", "daily", synthetic_daily, actions)
        # Re-write without actions
        cache.put("AAPL", "daily", synthetic_daily, actions=None)
        result = cache.get("AAPL", "daily")
        assert result is not None
        _, got_actions, _ = result
        assert got_actions.empty

    def test_last_date_returns_max_index(
        self,
        tmp_cache_dir: Path,
        synthetic_daily: pd.DataFrame,
    ) -> None:
        cache = OHLCVCache(root=tmp_cache_dir)
        cache.put("AAPL", "daily", synthetic_daily)
        assert cache.last_date("AAPL", "daily") == synthetic_daily.index.max()

    def test_safe_filename_handles_dots(
        self,
        tmp_cache_dir: Path,
        synthetic_daily: pd.DataFrame,
    ) -> None:
        cache = OHLCVCache(root=tmp_cache_dir)
        cache.put("BRK.B", "daily", synthetic_daily)
        # File should exist with dot replaced
        files = list((tmp_cache_dir / "ohlcv" / "daily").glob("*.parquet"))
        assert any("BRK-B" in f.name for f in files)
        # And get() must still work with the original ticker
        assert cache.get("BRK.B", "daily") is not None

    def test_invalid_frequency_raises(self, tmp_cache_dir: Path) -> None:
        cache = OHLCVCache(root=tmp_cache_dir)
        with pytest.raises(ValueError, match="Unsupported frequency"):
            cache.has("AAPL", "monthly")

    def test_separates_daily_and_weekly(
        self,
        tmp_cache_dir: Path,
        synthetic_daily: pd.DataFrame,
    ) -> None:
        cache = OHLCVCache(root=tmp_cache_dir)
        cache.put("AAPL", "daily", synthetic_daily)
        assert cache.has("AAPL", "daily") is True
        assert cache.has("AAPL", "weekly") is False
