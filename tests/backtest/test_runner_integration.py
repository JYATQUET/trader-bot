"""Integration tests for run_backtest — Phase 3b module 11.

End-to-end smoke run on synthetic OHLCV with breakout-shaped data
designed to drive the full pipeline (filters → portfolio → execution
→ daily close → end-of-backtest cleanup).

Per brief v1.0 §7.3 / v1.1 §4 — mini-backtest 3 tickers / few months.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from tests.backtest.conftest import make_actions_df, make_fx_series, make_workdays
from trader_bot.backtest.runner import run_backtest
from trader_bot.backtest.types import BacktestConfig, BacktestResult
from trader_bot.data.cache import OHLCVCache
from trader_bot.strategy.config import PortfolioConfig, load_strategy_config


def _make_breakout_daily(
    start: date, n_days: int, *, base_price: float, breakout_at: int,
    breakout_pct: float = 0.05,
) -> pd.DataFrame:
    """Build a synthetic daily series with a breakout at index ``breakout_at``."""
    days = make_workdays(start, n_days)
    closes = np.full(n_days, base_price)
    if breakout_at < n_days:
        # Last bar = breakout
        closes[breakout_at:] = base_price * (1 + breakout_pct)
    opens = closes - 0.2
    highs = closes + 0.5
    lows = closes - 0.5
    volumes = np.full(n_days, 1_000_000.0)
    if breakout_at < n_days:
        volumes[breakout_at:] = 3_000_000.0
    return pd.DataFrame(
        {
            "open": opens,
            "high": highs,
            "low": lows,
            "close": closes,
            "volume": volumes,
        },
        index=pd.DatetimeIndex([pd.Timestamp(d) for d in days]),
    )


def _populate_breakout_cache(
    cache: OHLCVCache,
    tickers: tuple[str, ...],
    start: date,
    n_days: int,
) -> None:
    """Populate a cache with breakout-shaped data for tickers + indices."""
    from tests.backtest.conftest import make_daily_ohlcv, populate_cache

    for ticker in tickers:
        if ticker == "^GSPC":
            ohlcv = make_daily_ohlcv(start, n_days, base_price=4500.0, drift=1.0)
        elif ticker == "^IXIC":
            ohlcv = make_daily_ohlcv(start, n_days, base_price=15000.0, drift=2.0)
        elif ticker == "^VIX":
            ohlcv = make_daily_ohlcv(start, n_days, base_price=16.0)
        else:
            ohlcv = _make_breakout_daily(
                start, n_days, base_price=100.0, breakout_at=n_days - 5
            )
        populate_cache(cache, ticker, ohlcv, actions=make_actions_df())
    fx_df = make_fx_series(start, n_days)
    populate_cache(cache, "EURUSD=X", fx_df, actions=make_actions_df())


@pytest.fixture
def populate_cache():  # type: ignore[no-untyped-def]
    from tests.backtest.conftest import populate_cache as _pc

    return _pc


# ---------------------------------------------------------------------------
# Mini-backtest integration test
# ---------------------------------------------------------------------------
def test_mini_backtest_3_tickers_synthetic_completes(
    fake_cache: OHLCVCache, tmp_path: Path
) -> None:
    """Run a 3-ticker / 3-month backtest with a single breakout near the
    end. Verifies that the full run completes, returns a valid
    BacktestResult, and that the metadata invariants hold (DB10 cleanup
    keeps n_total = sum of sub-counters)."""
    start = date(2024, 1, 2)
    n_days = 60
    tickers = ("AAPL", "MSFT", "GOOG")
    all_loaded = (*tickers, "^GSPC", "^IXIC", "^VIX")
    _populate_breakout_cache(fake_cache, all_loaded, start, n_days)

    universe_yaml = tmp_path / "universe.yaml"
    universe_yaml.write_text(
        yaml.safe_dump(
            {
                "sp500": list(tickers),
                "nasdaq100": [],
                "snapshot": {"fetched_at": "2024-01-01"},
            }
        ),
        encoding="utf-8",
    )

    cfg = BacktestConfig(
        start_date=start,
        end_date=date(2024, 3, 30),
        warm_up_years=0,
        universe_source=str(universe_yaml),
        strategy=load_strategy_config(Path("configs/strategy_shl_us_v1.1.yaml")),
        portfolio=PortfolioConfig(),
        log_level="WARNING",
        selection_seed=42,
    )
    result = run_backtest(cfg, cache=fake_cache)

    assert isinstance(result, BacktestResult)
    assert result.metadata.universe_size == len(tickers)
    # metadata counter invariant
    assert (
        result.metadata.n_trades_total
        == result.metadata.n_trades_executed
        + result.metadata.n_trades_cancelled
        + result.metadata.n_trades_end_of_backtest
    )
    # run_id is a non-empty uuid4 string
    assert len(result.metadata.run_id) >= 32
    # config_hash is a 64-char SHA256 hex
    assert len(result.metadata.config_hash) == 64
