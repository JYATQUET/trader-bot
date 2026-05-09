"""Test fixtures for the backtest layer (Phase 3b module 10).

Provides:

* :func:`fake_cache` — temp-dir :class:`OHLCVCache` for isolated tests.
* :func:`make_workdays` — N consecutive weekdays from a start date
  (skips week-ends).
* :func:`make_daily_ohlcv` — synthetic adjusted daily OHLCV
  :class:`pd.DataFrame` indexed on workdays.
* :func:`make_actions_df` — :class:`pd.DataFrame` with ``dividends`` /
  ``splits`` columns (project convention, lower-case).
* :func:`make_fx_series` — synthetic EURUSD close
  :class:`pd.Series` over a workday index.
* :func:`populate_cache` — inject test data into a :class:`OHLCVCache`
  via the public ``put`` method.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from trader_bot.data.cache import OHLCVCache


def make_workdays(start: date, n: int) -> list[date]:
    """Return ``n`` consecutive weekdays starting at ``start``."""
    out: list[date] = []
    d = start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def make_daily_ohlcv(
    start: date,
    n_days: int,
    *,
    base_price: float = 100.0,
    drift: float = 0.0,
    volume: float = 1_000_000.0,
) -> pd.DataFrame:
    """Synthetic adjusted daily OHLCV with simple drift.

    Skips week-ends. Columns ``open, high, low, close, volume``
    (lower-case — project convention). Index is timezone-naïve
    :class:`pd.DatetimeIndex`.
    """
    days = make_workdays(start, n_days)
    closes = np.array([base_price + drift * i for i in range(n_days)])
    opens = closes - 0.5
    highs = closes + 1.0
    lows = closes - 1.0
    return pd.DataFrame(
        {
            "open": opens,
            "high": highs,
            "low": lows,
            "close": closes,
            "volume": np.full(n_days, volume),
        },
        index=pd.DatetimeIndex([pd.Timestamp(d) for d in days]),
    )


def make_actions_df(
    *,
    splits: Mapping[date, float] | None = None,
    dividends: Mapping[date, float] | None = None,
) -> pd.DataFrame:
    """Build an actions :class:`pd.DataFrame` with ``dividends`` / ``splits``.

    Project convention (cf ``data.providers._extract_actions``):
    lower-case columns, sparse index containing only event dates.
    """
    splits = splits or {}
    dividends = dividends or {}
    all_dates = sorted(set(splits) | set(dividends))
    if not all_dates:
        return pd.DataFrame(columns=["dividends", "splits"])
    return pd.DataFrame(
        {
            "dividends": [dividends.get(d, 0.0) for d in all_dates],
            "splits": [splits.get(d, 0.0) for d in all_dates],
        },
        index=pd.DatetimeIndex([pd.Timestamp(d) for d in all_dates]),
    )


def make_fx_series(
    start: date,
    n_days: int,
    *,
    base_rate: float = 1.10,
) -> pd.DataFrame:
    """Build a daily OHLCV-shaped fixture for the EURUSD ticker.

    Returned as a DataFrame because ``OHLCVCache.get(...)`` always
    delivers a DataFrame ; ``DataFeeder._load_fx_series`` then reads
    the ``close`` column.
    """
    days = make_workdays(start, n_days)
    closes = np.full(n_days, base_rate)
    return pd.DataFrame(
        {
            "open": closes,
            "high": closes,
            "low": closes,
            "close": closes,
            "volume": np.zeros(n_days),
        },
        index=pd.DatetimeIndex([pd.Timestamp(d) for d in days]),
    )


def populate_cache(
    cache: OHLCVCache,
    ticker: str,
    ohlcv: pd.DataFrame,
    actions: pd.DataFrame | None = None,
) -> None:
    """Persist a (ohlcv, actions) bundle through the cache's public API."""
    cache.put(ticker, "daily", ohlcv, actions=actions, metadata={"src": "test"})


@pytest.fixture
def fake_cache(tmp_path: Path) -> OHLCVCache:
    """Disposable :class:`OHLCVCache` rooted at the test's tmp_path."""
    return OHLCVCache(root=tmp_path / "cache")
