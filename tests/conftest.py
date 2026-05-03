"""Shared pytest fixtures for the data layer tests.

We deliberately avoid hitting the network in unit tests; everything
needed is a small synthetic OHLCV frame. Integration tests that actually
call yfinance / Wikipedia live behind ``@pytest.mark.integration``.
"""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from loguru import logger as _loguru_logger


# ---------------------------------------------------------------------------
# Logging — bridge loguru into pytest's caplog
# ---------------------------------------------------------------------------
@pytest.fixture
def loguru_caplog(caplog: pytest.LogCaptureFixture) -> pytest.LogCaptureFixture:
    """Pipe loguru records into pytest's ``caplog``.

    The trader-bot codebase uses loguru, which bypasses stdlib logging.
    Vanilla ``caplog`` therefore sees nothing emitted via
    ``trader_bot.utils.logging.logger``. This fixture installs a
    temporary loguru sink that re-emits each record through the stdlib
    root logger, where ``caplog`` catches it.

    Use this fixture (rather than ``caplog`` directly) whenever a test
    needs to assert on a WARNING / ERROR / DEBUG level produced by the
    code under test. Asserting on level (not just on side effects)
    locks the contract — a future refactor that downgrades a WARNING
    to DEBUG would be silent without it.
    """

    class _PropagateHandler(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            logging.getLogger(record.name).handle(record)

    sink_id = _loguru_logger.add(_PropagateHandler(), format="{message}", level=0)
    caplog.set_level(logging.DEBUG)
    try:
        yield caplog
    finally:
        _loguru_logger.remove(sink_id)


# ---------------------------------------------------------------------------
# Synthetic OHLCV frames
# ---------------------------------------------------------------------------
@pytest.fixture
def synthetic_daily() -> pd.DataFrame:
    """30 daily bars of synthetic OHLCV.

    Close follows a deterministic sine + drift; volume is constant.
    Index covers 2024-01-02 .. 2024-02-12 (business days).
    """
    rng = pd.bdate_range("2024-01-02", periods=30, freq="B")
    n = len(rng)
    base = 100.0 + np.linspace(0, 6, n) + 2 * np.sin(np.arange(n) / 3)
    close = pd.Series(base, index=rng)
    open_ = close.shift(1).fillna(close.iloc[0]) + 0.1
    high = pd.concat([open_, close], axis=1).max(axis=1) + 0.5
    low = pd.concat([open_, close], axis=1).min(axis=1) - 0.5
    volume = pd.Series(1_000_000, index=rng, dtype="int64")
    return pd.DataFrame(
        {
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "volume": volume,
        },
        index=rng,
    )


@pytest.fixture
def synthetic_split_event(synthetic_daily: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Synthetic OHLCV + a single 2-for-1 split mid-series.

    The split occurs on the 11th bar (so 10 bars precede it). Returns
    ``(raw, actions)``. The raw frame already reflects the **post-split**
    price level on and after the split date, so back-adjustment should
    halve the first 10 bars.
    """
    raw = synthetic_daily.copy()
    split_date = raw.index[10]
    raw.loc[split_date:, ["open", "high", "low", "close"]] /= 2.0
    raw.loc[split_date:, "volume"] *= 2

    actions = pd.DataFrame(
        {
            "dividends": [0.0],
            "splits": [2.0],
        },
        index=pd.DatetimeIndex([split_date], name="date"),
    )
    return raw, actions


@pytest.fixture
def synthetic_dividend_event(synthetic_daily: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Synthetic OHLCV + a single ex-dividend event mid-series."""
    raw = synthetic_daily.copy()
    div_date = raw.index[15]
    div = 1.0  # USD per share
    # Simulate the ex-div price drop by subtracting the dividend from
    # the open of the ex-day; downstream prices follow.
    raw.loc[div_date:, ["open", "high", "low", "close"]] -= div

    actions = pd.DataFrame(
        {"dividends": [div], "splits": [0.0]},
        index=pd.DatetimeIndex([div_date], name="date"),
    )
    return raw, actions


# ---------------------------------------------------------------------------
# Filesystem fixtures
# ---------------------------------------------------------------------------
@pytest.fixture
def tmp_cache_dir(tmp_path: Path) -> Path:
    """Isolated cache directory per test."""
    return tmp_path / "cache"
