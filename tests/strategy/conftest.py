"""Strategy-layer test fixtures.

Synthetic OHLCV designed to make each FILTER independently testable:

* :data:`bullish_weekly` — 80 weekly bars in a clean uptrend (passes B1).
* :data:`flat_weekly` — 80 weekly bars sideways (passes B2 — long base).
* :data:`bullish_macro_weekly` — index proxy that passes A1 + A2.
* :data:`bearish_macro_weekly` — index proxy that fails A1.
* :data:`vix_calm` / :data:`vix_panic` — VIX series.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from trader_bot.data.calendars import (
    MacroCalendar,
    MacroFreshnessReport,
    check_macro_freshness,
    load_macro_calendar,
)
from trader_bot.strategy.config import StrategyConfig, load_strategy_config


# ---------------------------------------------------------------------------
# Strategy config (load once)
# ---------------------------------------------------------------------------
@pytest.fixture(scope="session")
def strategy_config() -> StrategyConfig:
    return load_strategy_config(Path("configs/strategy_shl_us_v1.1.yaml"))


# ---------------------------------------------------------------------------
# Macro freshness (FRESH report — used by D6)
# ---------------------------------------------------------------------------
@pytest.fixture
def fresh_macro_report() -> MacroFreshnessReport:
    """A FRESH report computed against the repo seed YAML."""
    cal = load_macro_calendar(Path("configs/macro_calendar.yaml"))
    return check_macro_freshness(cal, today=datetime(2026, 5, 2).date())


@pytest.fixture
def loaded_macro_calendar() -> MacroCalendar | None:
    return load_macro_calendar(Path("configs/macro_calendar.yaml"))


# ---------------------------------------------------------------------------
# Synthetic weekly OHLCV — uptrend (passes B1, fails B2 base)
# ---------------------------------------------------------------------------
def _build_weekly(closes: np.ndarray, start: str = "2024-01-05") -> pd.DataFrame:
    n = len(closes)
    idx = pd.date_range(start, periods=n, freq="W-FRI")
    opens = np.concatenate([[closes[0]], closes[:-1]])
    highs = np.maximum(opens, closes) + 1.0
    lows = np.minimum(opens, closes) - 1.0
    volumes = np.full(n, 1_000_000, dtype="int64")
    return pd.DataFrame(
        {
            "open": opens,
            "high": highs,
            "low": lows,
            "close": closes,
            "volume": volumes,
        },
        index=idx,
    )


@pytest.fixture
def bullish_weekly() -> pd.DataFrame:
    """80 weekly bars in a clean uptrend with monotonically rising lows."""
    closes = 100.0 + np.arange(80) * 1.5  # +120 % over 80 weeks
    return _build_weekly(closes)


@pytest.fixture
def flat_weekly() -> pd.DataFrame:
    """80 weekly bars in a tight horizontal channel near 200 (passes B2)."""
    rng = np.random.RandomState(42)
    base = 200.0 + rng.uniform(-1.5, 1.5, 80)  # ±0.75 % range
    return _build_weekly(base)


@pytest.fixture
def bullish_then_flat_weekly() -> pd.DataFrame:
    """Long uptrend then 30-bar flat top — typical Miss Monde pattern."""
    rng = np.random.RandomState(7)
    leg_up = 100.0 + np.arange(50) * 2.0  # +100 % strong leg
    flat = 200.0 + rng.uniform(-1.0, 1.0, 30)
    return _build_weekly(np.concatenate([leg_up, flat]))


# ---------------------------------------------------------------------------
# Macro index frames (FILTER A)
# ---------------------------------------------------------------------------
@pytest.fixture
def bullish_macro_weekly() -> pd.DataFrame:
    """Index proxy: monotonic uptrend (passes A1 + A2)."""
    closes = 4_500.0 + np.arange(60) * 25.0
    return _build_weekly(closes)


@pytest.fixture
def bearish_macro_weekly() -> pd.DataFrame:
    """Index proxy: declining (fails A1)."""
    closes = 5_000.0 - np.arange(60) * 30.0
    return _build_weekly(closes)


# ---------------------------------------------------------------------------
# VIX
# ---------------------------------------------------------------------------
@pytest.fixture
def vix_calm() -> pd.DataFrame:
    """VIX hovering ~16 (passes A4)."""
    n = 60
    idx = pd.bdate_range("2025-01-02", periods=n, freq="B")
    closes = np.full(n, 16.0)
    return pd.DataFrame(
        {
            "open": closes,
            "high": closes + 1,
            "low": closes - 1,
            "close": closes,
            "volume": np.zeros(n, dtype="int64"),
        },
        index=idx,
    )


@pytest.fixture
def vix_panic() -> pd.DataFrame:
    """VIX at 35 (fails A4)."""
    n = 60
    idx = pd.bdate_range("2025-01-02", periods=n, freq="B")
    closes = np.full(n, 35.0)
    return pd.DataFrame(
        {
            "open": closes,
            "high": closes + 1,
            "low": closes - 1,
            "close": closes,
            "volume": np.zeros(n, dtype="int64"),
        },
        index=idx,
    )


# ---------------------------------------------------------------------------
# Synthetic daily OHLCV around a breakout candle
# ---------------------------------------------------------------------------
@pytest.fixture
def breakout_daily() -> pd.DataFrame:
    """30 daily bars; the LAST bar is a clean breakout above 100.

    Bars 0-28: flat near 99 (low volume, small body)
    Bar 29 (breakout): open 99.7, close 102, high 102.2, low 99.5, volume 3x avg.
    """
    n = 30
    idx = pd.bdate_range("2025-04-01", periods=n, freq="B")
    rng = np.random.RandomState(1)
    base_close = 99.0 + rng.uniform(-0.3, 0.3, n)
    open_ = base_close - 0.1
    high = base_close + 0.4
    low = base_close - 0.4
    close = base_close.copy()
    volume = np.full(n, 1_000_000, dtype="int64")

    # Replace last bar with the breakout candle
    close[-1] = 102.0
    open_[-1] = 99.7
    high[-1] = 102.3
    low[-1] = 99.5
    volume[-1] = 3_000_000  # 3x avg

    return pd.DataFrame(
        {
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "volume": volume,
        },
        index=idx,
    )


@pytest.fixture
def thin_daily() -> pd.DataFrame:
    """30 daily bars at $5 (fails D5 min price) and 100k avg volume (fails D4)."""
    n = 30
    idx = pd.bdate_range("2025-04-01", periods=n, freq="B")
    closes = np.full(n, 5.0)
    return pd.DataFrame(
        {
            "open": closes,
            "high": closes + 0.05,
            "low": closes - 0.05,
            "close": closes,
            "volume": np.full(n, 100_000, dtype="int64"),
        },
        index=idx,
    )
