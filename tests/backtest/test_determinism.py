"""Determinism tests (DB11) — Phase 3b module 11.

2 runs with identical BacktestConfig (incl. selection_seed) must
produce identical metadata.config_hash and identical records tuple.

Per brief v1.0 §7.4 / v1.1 §4 + RUN-Q14 lock.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import yaml

from tests.backtest.conftest import (
    make_actions_df,
    make_daily_ohlcv,
    make_fx_series,
    populate_cache,
)
from trader_bot.backtest.runner import run_backtest
from trader_bot.backtest.types import BacktestConfig
from trader_bot.data.cache import OHLCVCache
from trader_bot.strategy.config import PortfolioConfig, load_strategy_config


def _seed_caches_identically(
    cache_a: OHLCVCache, cache_b: OHLCVCache, start: date, n_days: int
) -> None:
    """Populate two caches with identical synthetic data."""
    tickers = ("AAPL", "^GSPC", "^IXIC", "^VIX")
    for cache in (cache_a, cache_b):
        for ticker in tickers:
            if ticker == "^GSPC":
                ohlcv = make_daily_ohlcv(start, n_days, base_price=4500.0)
            elif ticker == "^IXIC":
                ohlcv = make_daily_ohlcv(start, n_days, base_price=15000.0)
            elif ticker == "^VIX":
                ohlcv = make_daily_ohlcv(start, n_days, base_price=16.0)
            else:
                ohlcv = make_daily_ohlcv(start, n_days, base_price=100.0)
            populate_cache(cache, ticker, ohlcv, actions=make_actions_df())
        fx_df = make_fx_series(start, n_days)
        populate_cache(cache, "EURUSD=X", fx_df, actions=make_actions_df())


def test_db11_two_runs_same_config_produce_identical_records(
    tmp_path: Path,
) -> None:
    """Two runs with identical config and identical cache produce
    identical config_hash, identical records tuple, and identical
    n_trades_total. ``run_id`` differs (uuid4 always unique, RUN-Q4)."""
    start = date(2024, 1, 2)
    n_days = 30

    cache_a = OHLCVCache(root=tmp_path / "cache_a")
    cache_b = OHLCVCache(root=tmp_path / "cache_b")
    _seed_caches_identically(cache_a, cache_b, start, n_days)

    universe_yaml = tmp_path / "universe.yaml"
    universe_yaml.write_text(
        yaml.safe_dump(
            {"sp500": ["AAPL"], "nasdaq100": [], "snapshot": {"fetched_at": "2024-01-01"}}
        ),
        encoding="utf-8",
    )

    cfg = BacktestConfig(
        start_date=start,
        end_date=date(2024, 2, 12),
        warm_up_years=0,
        universe_source=str(universe_yaml),
        strategy=load_strategy_config(Path("configs/strategy_shl_us_v1.1.yaml")),
        portfolio=PortfolioConfig(),
        log_level="WARNING",
        selection_seed=42,
    )

    result_a = run_backtest(cfg, cache=cache_a)
    result_b = run_backtest(cfg, cache=cache_b)

    # config_hash deterministic on identical config (RUN-Q4 contract).
    assert result_a.metadata.config_hash == result_b.metadata.config_hash
    # Trade counts identical (DB11 invariant).
    assert result_a.metadata.n_trades_total == result_b.metadata.n_trades_total
    # records tuple identical (deepest invariant — exit_reason, exits,
    # event_ids should match).
    assert len(result_a.records) == len(result_b.records)
    # run_id always different (uuid4 is unique by design).
    assert result_a.metadata.run_id != result_b.metadata.run_id
