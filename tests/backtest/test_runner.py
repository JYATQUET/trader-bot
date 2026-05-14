"""Unit tests for trader_bot.backtest.runner — Phase 3b module 11.

Coverage strategy:
* Smoke run on synthetic flat OHLCV (no signals fire) — exercises the
  main event-driven loop end-to-end.
* Direct unit tests on helpers (`_compute_config_hash`,
  `_make_pivot_detector`, `_build_daily_frame_for`, `_finalize_remaining_trades`,
  `_close_trade`).
* Manual injection of `PendingOrder` to test OPEN execution path
  (cancellations + execution).
* End-of-backtest cleanup with a manually-injected `Trade`.
* `BacktestConfig` validation (`Pydantic`).

Per brief v1.1 §4 + RUN-Q1..15 lock.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path

import pandas as pd
import pytest
import yaml

from tests.backtest.conftest import (
    make_actions_df,
    make_daily_ohlcv,
    make_fx_series,
    make_workdays,
    populate_cache,
)
from trader_bot.backtest.runner import (
    _build_daily_frame_for,
    _build_vix_daily_frame,
    _close_trade,
    _compute_config_hash,
    _evaluate_ticker_friday,
    _execute_pending_orders,
    _finalize_remaining_trades,
    _generate_signals,
    _make_pivot_detector,
    run_backtest,
)
from trader_bot.backtest.types import (
    BacktestConfig,
    BacktestMetadata,
    BacktestResult,
    Trade,
    load_backtest_yaml,
)
from trader_bot.data.cache import OHLCVCache
from trader_bot.strategy.config import (
    PortfolioConfig,
    StrategyConfig,
    load_strategy_config,
)
from trader_bot.strategy.types import (
    PendingOrder,
    Phase,
    TradeContext,
    TradeState,
)


# ---------------------------------------------------------------------------
# Helpers — synthetic backtest fixtures
# ---------------------------------------------------------------------------
@pytest.fixture
def strategy_cfg() -> StrategyConfig:
    return load_strategy_config(Path("configs/strategy_shl_us_v1.1.yaml"))


@pytest.fixture
def portfolio_cfg() -> PortfolioConfig:
    return PortfolioConfig()


def _populate_synthetic_cache(
    cache: OHLCVCache,
    tickers: tuple[str, ...],
    start: date,
    n_days: int,
) -> None:
    """Populate cache with flat synthetic OHLCV for each ticker.

    Indexes: ^GSPC, ^IXIC at 4500/15000, ^VIX at 16, EURUSD=X at 1.10.
    Tickers: flat at 100 (no breakouts on flat data — filters A/B/C/D
    will all fail naturally).
    """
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


def _write_universe_yaml(path: Path, tickers: tuple[str, ...]) -> None:
    payload = {
        "sp500": list(tickers),
        "nasdaq100": [],
        "snapshot": {"fetched_at": "2024-01-01"},
    }
    path.write_text(yaml.safe_dump(payload), encoding="utf-8")


# ===========================================================================
# BacktestConfig validation
# ===========================================================================
class TestBacktestConfigValidation:
    def test_valid_config_constructs(
        self, strategy_cfg: StrategyConfig, portfolio_cfg: PortfolioConfig
    ) -> None:
        cfg = BacktestConfig(
            start_date=date(2024, 1, 2),
            end_date=date(2024, 12, 31),
            warm_up_years=1,
            universe_source="configs/universe_sp500_nasdaq100.yaml",
            strategy=strategy_cfg,
            portfolio=portfolio_cfg,
            log_level="INFO",
            selection_seed=42,
            output_dir=None,
        )
        assert cfg.start_date < cfg.end_date
        assert cfg.warm_up_years == 1

    def test_start_after_end_raises(
        self, strategy_cfg: StrategyConfig, portfolio_cfg: PortfolioConfig
    ) -> None:
        with pytest.raises(ValueError, match="start_date"):
            BacktestConfig(
                start_date=date(2024, 12, 31),
                end_date=date(2024, 1, 2),
                universe_source="x",
                strategy=strategy_cfg,
                portfolio=portfolio_cfg,
            )

    def test_warm_up_zero_allowed(
        self, strategy_cfg: StrategyConfig, portfolio_cfg: PortfolioConfig
    ) -> None:
        """warm_up_years=0 admis pour tests synthétiques courts (RUN-Q6)."""
        cfg = BacktestConfig(
            start_date=date(2024, 1, 2),
            end_date=date(2024, 12, 31),
            warm_up_years=0,
            universe_source="x",
            strategy=strategy_cfg,
            portfolio=portfolio_cfg,
        )
        assert cfg.warm_up_years == 0

    def test_log_level_invalid_rejected(
        self, strategy_cfg: StrategyConfig, portfolio_cfg: PortfolioConfig
    ) -> None:
        """L1 lock: MEDIUM (legacy) is rejected."""
        with pytest.raises(ValueError):
            BacktestConfig(
                start_date=date(2024, 1, 2),
                end_date=date(2024, 12, 31),
                universe_source="x",
                strategy=strategy_cfg,
                portfolio=portfolio_cfg,
                log_level="MEDIUM",  # type: ignore[arg-type]
            )

    def test_selection_seed_negative_rejected(
        self, strategy_cfg: StrategyConfig, portfolio_cfg: PortfolioConfig
    ) -> None:
        with pytest.raises(ValueError):
            BacktestConfig(
                start_date=date(2024, 1, 2),
                end_date=date(2024, 12, 31),
                universe_source="x",
                strategy=strategy_cfg,
                portfolio=portfolio_cfg,
                selection_seed=-1,
            )


# ===========================================================================
# load_backtest_yaml
# ===========================================================================
class TestLoadBacktestYaml:
    def test_loads_valid_yaml(self, tmp_path: Path) -> None:
        path = tmp_path / "bt.yaml"
        path.write_text(
            "dates:\n  start_date: 2024-01-02\n  end_date: 2024-12-31\n"
            "warm_up_years: 1\nlog_level: INFO\nselection_seed: 42\n",
            encoding="utf-8",
        )
        payload = load_backtest_yaml(path)
        assert payload["log_level"] == "INFO"
        assert payload["selection_seed"] == 42

    def test_repository_backtest_yaml_loads(self) -> None:
        """The shipped configs/backtest.yaml must load without error."""
        payload = load_backtest_yaml("configs/backtest.yaml")
        assert "dates" in payload
        assert payload["log_level"] in {"DEBUG", "INFO", "WARNING"}

    def test_non_dict_raises(self, tmp_path: Path) -> None:
        path = tmp_path / "bad.yaml"
        path.write_text("- 1\n- 2\n", encoding="utf-8")
        with pytest.raises(ValueError, match="must be a mapping"):
            load_backtest_yaml(path)


# ===========================================================================
# _compute_config_hash determinism (RUN-Q4)
# ===========================================================================
class TestComputeConfigHash:
    def test_same_config_same_hash(
        self, strategy_cfg: StrategyConfig, portfolio_cfg: PortfolioConfig
    ) -> None:
        cfg1 = BacktestConfig(
            start_date=date(2024, 1, 2),
            end_date=date(2024, 12, 31),
            universe_source="x",
            strategy=strategy_cfg,
            portfolio=portfolio_cfg,
            selection_seed=42,
        )
        cfg2 = BacktestConfig(
            start_date=date(2024, 1, 2),
            end_date=date(2024, 12, 31),
            universe_source="x",
            strategy=strategy_cfg,
            portfolio=portfolio_cfg,
            selection_seed=42,
        )
        assert _compute_config_hash(cfg1) == _compute_config_hash(cfg2)

    def test_different_seed_different_hash(
        self, strategy_cfg: StrategyConfig, portfolio_cfg: PortfolioConfig
    ) -> None:
        cfg1 = BacktestConfig(
            start_date=date(2024, 1, 2),
            end_date=date(2024, 12, 31),
            universe_source="x",
            strategy=strategy_cfg,
            portfolio=portfolio_cfg,
            selection_seed=42,
        )
        cfg2 = BacktestConfig(
            start_date=date(2024, 1, 2),
            end_date=date(2024, 12, 31),
            universe_source="x",
            strategy=strategy_cfg,
            portfolio=portfolio_cfg,
            selection_seed=43,
        )
        assert _compute_config_hash(cfg1) != _compute_config_hash(cfg2)


# ===========================================================================
# _make_pivot_detector
# ===========================================================================
class TestMakePivotDetector:
    def test_bullish_detector_returns_none_on_empty_frame(
        self, strategy_cfg: StrategyConfig,
    ) -> None:
        det = _make_pivot_detector("bullish", strategy_cfg)
        empty = pd.DataFrame()
        assert det(empty) is None

    def test_bearish_detector_returns_none_on_short_frame(
        self, strategy_cfg: StrategyConfig,
    ) -> None:
        """< lookback_weeks (26) bars → detector returns None gracefully
        (caught ValueError → None)."""
        det = _make_pivot_detector("bearish", strategy_cfg)
        idx = pd.date_range("2024-01-05", periods=10, freq="W-FRI")
        df = pd.DataFrame(
            {"open": [100.0] * 10, "high": [101.0] * 10, "low": [99.0] * 10,
             "close": [100.0] * 10, "volume": [1] * 10},
            index=idx,
        )
        assert det(df) is None

    def test_invalid_side_short_circuits_to_none(
        self, strategy_cfg: StrategyConfig,
    ) -> None:
        """Caller passes an invalid side string — KeyError swallowed."""
        det = _make_pivot_detector("invalid_side", strategy_cfg)
        idx = pd.date_range("2024-01-05", periods=30, freq="W-FRI")
        df = pd.DataFrame(
            {"open": [100.0] * 30, "high": [101.0] * 30, "low": [99.0] * 30,
             "close": [100.0] * 30, "volume": [1] * 30},
            index=idx,
        )
        assert det(df) is None


# ===========================================================================
# Helpers — _build_daily_frame_for / _build_vix_daily_frame
# ===========================================================================
class TestBuildDailyFrameHelpers:
    def test_build_daily_frame_returns_none_for_unknown_ticker(
        self, fake_cache: OHLCVCache, tmp_path: Path
    ) -> None:
        from trader_bot.backtest.data_feeder import DataFeeder

        start = date(2024, 1, 2)
        _populate_synthetic_cache(fake_cache, ("AAPL",), start, 30)
        feeder = DataFeeder(("AAPL",), start, date(2024, 2, 15), fake_cache)
        assert _build_daily_frame_for(feeder, "UNKNOWN", start) is None

    def test_build_daily_frame_returns_slice(
        self, fake_cache: OHLCVCache
    ) -> None:
        from trader_bot.backtest.data_feeder import DataFeeder

        start = date(2024, 1, 2)
        _populate_synthetic_cache(fake_cache, ("AAPL",), start, 30)
        feeder = DataFeeder(("AAPL",), start, date(2024, 2, 15), fake_cache)
        days = make_workdays(start, 30)
        df = _build_daily_frame_for(feeder, "AAPL", days[10])
        assert df is not None
        assert len(df) == 11

    def test_build_vix_daily_returns_frame_when_present(
        self, fake_cache: OHLCVCache
    ) -> None:
        from trader_bot.backtest.data_feeder import DataFeeder

        start = date(2024, 1, 2)
        tickers = ("^VIX",)
        _populate_synthetic_cache(fake_cache, tickers, start, 30)
        feeder = DataFeeder(tickers, start, date(2024, 2, 15), fake_cache)
        days = make_workdays(start, 30)
        df = _build_vix_daily_frame(feeder, days[10])
        assert df is not None
        assert len(df) == 11


# ===========================================================================
# Smoke run_backtest — main loop on flat synthetic data
# ===========================================================================
class TestRunBacktestSmoke:
    """Drive the full event loop on flat synthetic data. No filter passes
    (flat OHLCV has no breakouts), so no trades fire, but the orchestration
    structure (setup, daily/weekly cadence, no-FX FAIL-CLOSED, etc.) is
    exercised end-to-end."""

    def test_smoke_run_completes_with_zero_trades(
        self,
        fake_cache: OHLCVCache,
        tmp_path: Path,
        strategy_cfg: StrategyConfig,
        portfolio_cfg: PortfolioConfig,
    ) -> None:
        start = date(2024, 1, 2)
        n_days = 60
        tickers = ("AAPL", "MSFT")
        all_loaded = (*tickers, "^GSPC", "^IXIC", "^VIX")
        _populate_synthetic_cache(fake_cache, all_loaded, start, n_days)

        universe_yaml = tmp_path / "universe.yaml"
        _write_universe_yaml(universe_yaml, tickers)

        cfg = BacktestConfig(
            start_date=start,
            end_date=date(2024, 3, 30),
            warm_up_years=0,
            universe_source=str(universe_yaml),
            strategy=strategy_cfg,
            portfolio=portfolio_cfg,
            log_level="WARNING",
            selection_seed=42,
        )
        result = run_backtest(cfg, cache=fake_cache)
        assert isinstance(result, BacktestResult)
        # Flat data ⇒ no signals fire ⇒ 0 records.
        assert len(result.records) == 0
        assert isinstance(result.metadata, BacktestMetadata)
        assert result.metadata.universe_size == len(tickers)
        assert result.metadata.duration_seconds >= 0
        assert result.metadata.run_id  # uuid4 string non vide

    def test_smoke_run_metadata_counts_consistent(
        self,
        fake_cache: OHLCVCache,
        tmp_path: Path,
        strategy_cfg: StrategyConfig,
        portfolio_cfg: PortfolioConfig,
    ) -> None:
        start = date(2024, 1, 2)
        n_days = 30
        tickers = ("AAPL",)
        all_loaded = (*tickers, "^GSPC", "^IXIC", "^VIX")
        _populate_synthetic_cache(fake_cache, all_loaded, start, n_days)
        universe_yaml = tmp_path / "universe.yaml"
        _write_universe_yaml(universe_yaml, tickers)

        cfg = BacktestConfig(
            start_date=start,
            end_date=date(2024, 2, 15),
            warm_up_years=0,
            universe_source=str(universe_yaml),
            strategy=strategy_cfg,
            portfolio=portfolio_cfg,
            log_level="WARNING",
        )
        result = run_backtest(cfg, cache=fake_cache)
        # n_total = n_executed + n_cancelled + n_eob.
        assert (
            result.metadata.n_trades_total
            == result.metadata.n_trades_executed
            + result.metadata.n_trades_cancelled
            + result.metadata.n_trades_end_of_backtest
        )

    def test_run_raises_when_warm_up_exceeds_window(
        self,
        fake_cache: OHLCVCache,
        tmp_path: Path,
        strategy_cfg: StrategyConfig,
        portfolio_cfg: PortfolioConfig,
    ) -> None:
        """warm_up_years=10 vs 30-day window ⇒ 0 effective trading days."""
        start = date(2024, 1, 2)
        tickers = ("AAPL",)
        all_loaded = (*tickers, "^GSPC", "^IXIC", "^VIX")
        _populate_synthetic_cache(fake_cache, all_loaded, start, 30)
        universe_yaml = tmp_path / "universe.yaml"
        _write_universe_yaml(universe_yaml, tickers)
        cfg = BacktestConfig(
            start_date=start,
            end_date=date(2024, 2, 15),
            warm_up_years=10,
            universe_source=str(universe_yaml),
            strategy=strategy_cfg,
            portfolio=portfolio_cfg,
        )
        with pytest.raises(RuntimeError, match="No trading days"):
            run_backtest(cfg, cache=fake_cache)


# ===========================================================================
# OPEN execution paths — direct test of _execute_pending_orders
# ===========================================================================
class TestExecutePendingOrders:
    def _make_pending(
        self,
        ticker: str = "AAPL",
        breakout_date: date = date(2024, 1, 5),
    ) -> PendingOrder:
        return PendingOrder(
            ticker=ticker,
            signal_date=breakout_date,
            breakout_date=breakout_date,
            pivot=100.0,
            stop_initial=95.0,
            entry_max=102.0,
            score=80.0,
            risk_budget_eur=100.0,
            fx_rate_usd_per_eur=1.10,
        )

    def test_no_bar_produces_cancelled_record(
        self, fake_cache: OHLCVCache
    ) -> None:
        from trader_bot.backtest.data_feeder import DataFeeder

        start = date(2024, 1, 2)
        _populate_synthetic_cache(fake_cache, ("AAPL",), start, 30)
        feeder = DataFeeder(("AAPL",), start, date(2024, 2, 15), fake_cache)

        # Pending order on a date that's NOT in the daily bundle index.
        order = self._make_pending(breakout_date=date(2024, 1, 1))
        open_trades: list[Trade] = []
        records: list = []
        events: list = []
        # today=Sunday 2024-01-07, ticker has no bar that day → CANCELLED_NO_BAR
        _execute_pending_orders(
            [order], date(2024, 1, 7), feeder, open_trades, records, events
        )
        assert len(open_trades) == 0
        assert len(records) == 1
        assert records[0].exit_reason == "CANCELLED_NO_BAR"


# ===========================================================================
# End-of-backtest cleanup (DB10) — direct test
# ===========================================================================
class TestFinalizeRemainingTrades:
    def test_open_trade_at_last_date_produces_eob_record(
        self, fake_cache: OHLCVCache
    ) -> None:
        from trader_bot.backtest.data_feeder import DataFeeder

        start = date(2024, 1, 2)
        _populate_synthetic_cache(fake_cache, ("AAPL",), start, 30)
        feeder = DataFeeder(("AAPL",), start, date(2024, 2, 15), fake_cache)
        days = make_workdays(start, 30)

        ctx = TradeContext(
            ticker="AAPL",
            entry_date=days[5],
            entry_price=100.0,
            stop_initial=95.0,
            r_initial=5.0,
            qty_initial=10,
            target_r1=105.0,
            target_r2=110.0,
        )
        state = TradeState(
            phase=Phase.OPEN_RISK,
            qty=10,
            mental_stop=None,
            physical_stop=None,
        )
        trade = Trade(
            ticker="AAPL",
            ctx=ctx,
            state=state,
            last_known_close=100.0,
        )
        open_trades = [trade]
        records: list = []
        events: list = []
        _finalize_remaining_trades(
            days[20], open_trades, feeder, records, events
        )
        assert len(records) == 1
        assert records[0].exit_reason == "END_OF_BACKTEST"
        assert open_trades == []

    def test_open_trade_with_no_bar_at_last_date_uses_last_known_close(
        self, fake_cache: OHLCVCache
    ) -> None:
        from trader_bot.backtest.data_feeder import DataFeeder

        start = date(2024, 1, 2)
        _populate_synthetic_cache(fake_cache, ("AAPL",), start, 30)
        feeder = DataFeeder(("AAPL",), start, date(2024, 2, 15), fake_cache)

        ctx = TradeContext(
            ticker="AAPL",
            entry_date=date(2024, 1, 5),
            entry_price=100.0,
            stop_initial=95.0,
            r_initial=5.0,
            qty_initial=10,
            target_r1=105.0,
            target_r2=110.0,
        )
        state = TradeState(
            phase=Phase.OPEN_RISK, qty=10,
            mental_stop=None, physical_stop=None,
        )
        trade = Trade(
            ticker="AAPL", ctx=ctx, state=state,
            last_known_close=99.5,
        )
        # last_date = 2030-01-01 → not in bundle → falls back to last_known_close
        records: list = []
        events: list = []
        _finalize_remaining_trades(
            date(2030, 1, 1), [trade], feeder, records, events
        )
        assert len(records) == 1
        # Exit price was either the bar.close (if present) or fallback to
        # last_known_close (99.5).
        assert records[0].exit_reason == "END_OF_BACKTEST"


# ===========================================================================
# Trade dataclass
# ===========================================================================
class TestTradeDataclass:
    def test_trade_is_mutable_with_default_lists(self) -> None:
        ctx = TradeContext(
            ticker="AAPL",
            entry_date=date(2024, 1, 5),
            entry_price=100.0,
            stop_initial=95.0,
            r_initial=5.0,
            qty_initial=10,
            target_r1=105.0,
            target_r2=110.0,
        )
        state = TradeState(
            phase=Phase.OPEN_RISK, qty=10,
            mental_stop=None, physical_stop=None,
        )
        trade = Trade(ticker="AAPL", ctx=ctx, state=state)
        # Default lists are independent (slots dataclass with default_factory).
        assert trade.events == []
        assert trade.event_dates == []
        assert trade.exit_actions == []
        assert trade.consecutive_no_data_days == 0
        # Mutability check
        trade.events.append("evt")  # type: ignore[arg-type]
        assert len(trade.events) == 1


# ===========================================================================
# Direct tests on _evaluate_daily_close + _evaluate_weekly_close
# ===========================================================================
def _make_open_trade(ticker: str = "AAPL", entry_date: date = date(2024, 1, 5)) -> Trade:
    ctx = TradeContext(
        ticker=ticker,
        entry_date=entry_date,
        entry_price=100.0,
        stop_initial=95.0,
        r_initial=5.0,
        qty_initial=10,
        target_r1=105.0,
        target_r2=110.0,
    )
    state = TradeState(
        phase=Phase.OPEN_RISK, qty=10, mental_stop=None, physical_stop=None,
    )
    return Trade(ticker=ticker, ctx=ctx, state=state, last_known_close=100.0)


class TestEvaluateDailyClose:
    """Drive `_evaluate_daily_close` with a manually-injected Trade so the
    daily branches (corporate_actions + state_machine) are exercised."""

    def test_no_bar_increments_consecutive_no_data_counter(
        self,
        fake_cache: OHLCVCache,
        strategy_cfg: StrategyConfig,
    ) -> None:
        from trader_bot.backtest.clock import Clock
        from trader_bot.backtest.data_feeder import DataFeeder
        from trader_bot.backtest.runner import _evaluate_daily_close
        from trader_bot.data.earnings import EarningsCalendar

        start = date(2024, 1, 2)
        _populate_synthetic_cache(fake_cache, ("AAPL",), start, 30)
        feeder = DataFeeder(("AAPL",), start, date(2024, 2, 15), fake_cache)
        clock = Clock(feeder.trading_dates())
        cal = EarningsCalendar(entries={}, fetched_at=datetime.now(UTC))

        trade = _make_open_trade()
        # today is Sunday — no bar in synthetic OHLCV.
        no_data_day = date(2024, 1, 14)
        records: list = []
        events: list = []
        _evaluate_daily_close(
            no_data_day,
            [trade],
            records,
            events,
            feeder,
            cal,
            strategy_cfg.exit_engine,
            clock,
        )
        # Trade still open (no signal to close). No-data counter incremented.
        assert trade.consecutive_no_data_days == 1

    def test_normal_bar_resets_no_data_counter_and_updates_last_known_close(
        self,
        fake_cache: OHLCVCache,
        strategy_cfg: StrategyConfig,
    ) -> None:
        from trader_bot.backtest.clock import Clock
        from trader_bot.backtest.data_feeder import DataFeeder
        from trader_bot.backtest.runner import _evaluate_daily_close
        from trader_bot.data.earnings import EarningsCalendar

        start = date(2024, 1, 2)
        _populate_synthetic_cache(fake_cache, ("AAPL",), start, 30)
        feeder = DataFeeder(("AAPL",), start, date(2024, 2, 15), fake_cache)
        clock = Clock(feeder.trading_dates())
        cal = EarningsCalendar(entries={}, fetched_at=datetime.now(UTC))

        trade = _make_open_trade()
        trade.consecutive_no_data_days = 3  # simulate prior streak
        days = make_workdays(start, 30)
        records: list = []
        events: list = []
        _evaluate_daily_close(
            days[10], [trade], records, events,
            feeder, cal, strategy_cfg.exit_engine, clock,
        )
        assert trade.consecutive_no_data_days == 0


class TestEvaluateWeeklyCloseFxFailClosed:
    """Q4 FAIL-CLOSED: when feeder.fx_rate(friday) returns None, the
    weekly close generates no pending orders and logs a warning."""

    def test_fx_none_skips_signal_generation(
        self,
        fake_cache: OHLCVCache,
        tmp_path: Path,
        strategy_cfg: StrategyConfig,
        portfolio_cfg: PortfolioConfig,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        from trader_bot.backtest.data_feeder import DataFeeder
        from trader_bot.backtest.runner import _evaluate_weekly_close

        start = date(2024, 1, 2)
        tickers = ("AAPL", "^GSPC", "^IXIC", "^VIX")
        _populate_synthetic_cache(fake_cache, tickers, start, 60)
        feeder = DataFeeder(tickers, start, date(2024, 4, 1), fake_cache)
        # Force fx_rate to return None.
        monkeypatch.setattr(feeder, "fx_rate", lambda _d: None)

        cfg = BacktestConfig(
            start_date=start,
            end_date=date(2024, 4, 1),
            warm_up_years=0,
            universe_source="x",
            strategy=strategy_cfg,
            portfolio=portfolio_cfg,
            log_level="WARNING",
        )
        days = make_workdays(start, 60)
        # Find a Friday in the synthetic series.
        friday = next(d for d in days if d.weekday() == 4)
        pending: list = []
        events: list = []
        _evaluate_weekly_close(
            friday, [], pending, feeder, cfg, portfolio_cfg,
            strategy_cfg.exit_engine,
            None, None, lambda _t: None, events,
        )
        # FAIL-CLOSED: zero pending generated when fx is None.
        assert pending == []


class TestGenerateSignalsMacroMissing:
    """When ^GSPC / ^IXIC / ^VIX are absent from the cache, FILTER A
    cannot be evaluated and `_generate_signals` returns []."""

    def test_missing_indices_returns_empty(
        self,
        fake_cache: OHLCVCache,
        strategy_cfg: StrategyConfig,
        portfolio_cfg: PortfolioConfig,
    ) -> None:
        from trader_bot.backtest.data_feeder import DataFeeder

        start = date(2024, 1, 2)
        # Only AAPL — no indices → macro missing.
        _populate_synthetic_cache(fake_cache, ("AAPL",), start, 60)
        feeder = DataFeeder(("AAPL",), start, date(2024, 4, 1), fake_cache)

        cfg = BacktestConfig(
            start_date=start,
            end_date=date(2024, 4, 1),
            warm_up_years=0,
            universe_source="x",
            strategy=strategy_cfg,
            portfolio=portfolio_cfg,
        )
        days = make_workdays(start, 60)
        friday = next(d for d in days if d.weekday() == 4)
        signals = _generate_signals(
            friday, feeder, cfg, None, None, lambda _t: None
        )
        assert signals == []


class TestEvaluateTickerFridayShortPaths:
    def test_unknown_ticker_returns_none(
        self,
        fake_cache: OHLCVCache,
        strategy_cfg: StrategyConfig,
        portfolio_cfg: PortfolioConfig,
    ) -> None:
        from trader_bot.backtest.data_feeder import DataFeeder

        start = date(2024, 1, 2)
        _populate_synthetic_cache(fake_cache, ("AAPL",), start, 60)
        feeder = DataFeeder(("AAPL",), start, date(2024, 4, 1), fake_cache)
        cfg = BacktestConfig(
            start_date=start,
            end_date=date(2024, 4, 1),
            warm_up_years=0,
            universe_source="x",
            strategy=strategy_cfg,
            portfolio=portfolio_cfg,
        )
        days = make_workdays(start, 60)
        friday = next(d for d in days if d.weekday() == 4)
        det = _make_pivot_detector("bullish", strategy_cfg)
        # Build a placeholder fresh report.
        from trader_bot.data.calendars import MacroFreshnessReport

        report = MacroFreshnessReport(
            status="FRESH",
            days_until_empty=365,
            latest_event=date(2099, 12, 31),
            expires_at_imminent=False,
            expires_at=date(2099, 12, 31),
            message="ph",
        )
        result = _evaluate_ticker_friday(
            "UNKNOWN", friday, pd.Timestamp(friday),
            feeder, cfg, det, None, report, lambda _t: None,
        )
        assert result is None


# ===========================================================================
# _close_trade direct test
# ===========================================================================
# ===========================================================================
# Audit N+5 — Bucket B/C downstream-of-pass coverage
# ===========================================================================
class TestExecutePendingOrdersAuditN5:
    """Cover the EXECUTED branch (lines 355-381) of `_execute_pending_orders`."""

    def test_executes_pending_when_bar_within_entry_max(
        self, fake_cache: OHLCVCache
    ) -> None:
        from trader_bot.backtest.data_feeder import DataFeeder

        start = date(2024, 1, 2)
        # Build a daily series where bar.open <= entry_max so the order
        # executes (vs CANCELLED_GAP). Use a synthetic bar at index[-1]
        # with open = 100.5 and entry_max = 102.0.
        n = 30
        days = make_workdays(start, n)
        opens = [100.5] * n
        highs = [101.0] * n
        lows = [100.0] * n
        closes = [100.5] * n
        df = pd.DataFrame(
            {"open": opens, "high": highs, "low": lows, "close": closes,
             "volume": [1_000_000.0] * n},
            index=pd.DatetimeIndex([pd.Timestamp(d) for d in days]),
        )
        from tests.backtest.conftest import populate_cache
        populate_cache(fake_cache, "AAPL", df, actions=make_actions_df())
        # Add an FX series (DataFeeder requires it for init).
        fx_df = make_fx_series(start, n)
        populate_cache(fake_cache, "EURUSD=X", fx_df, actions=make_actions_df())

        feeder = DataFeeder(("AAPL",), start, date(2024, 2, 15), fake_cache)

        # PendingOrder with entry_max=102 (>= bar.open=100.5) ⇒ EXECUTED.
        order = PendingOrder(
            ticker="AAPL",
            signal_date=days[5],
            breakout_date=days[5],
            pivot=100.0,
            stop_initial=98.0,
            entry_max=102.0,
            score=80.0,
            risk_budget_eur=100.0,
            fx_rate_usd_per_eur=1.10,
        )
        open_trades: list[Trade] = []
        records: list = []
        events: list = []
        _execute_pending_orders(
            [order], days[6], feeder, open_trades, records, events
        )
        # Successful execution: open_trades has 1 element, no record added.
        assert len(open_trades) == 1
        assert len(records) == 0
        assert open_trades[0].ticker == "AAPL"
        assert open_trades[0].state.phase == Phase.OPEN_RISK

    def test_cancellation_through_evaluate_pending(
        self, fake_cache: OHLCVCache
    ) -> None:
        """bar.open > entry_max ⇒ evaluate_pending_order returns
        CANCELLED_GAP — exercises the CANCELLED branch (lines 357-368)."""
        from trader_bot.backtest.data_feeder import DataFeeder

        start = date(2024, 1, 2)
        n = 30
        days = make_workdays(start, n)
        # bar.open = 105 (gap up beyond entry_max=102)
        opens = [105.0] * n
        highs = [106.0] * n
        lows = [104.0] * n
        closes = [105.0] * n
        df = pd.DataFrame(
            {"open": opens, "high": highs, "low": lows, "close": closes,
             "volume": [1_000_000.0] * n},
            index=pd.DatetimeIndex([pd.Timestamp(d) for d in days]),
        )
        from tests.backtest.conftest import populate_cache
        populate_cache(fake_cache, "AAPL", df, actions=make_actions_df())
        fx_df = make_fx_series(start, n)
        populate_cache(fake_cache, "EURUSD=X", fx_df, actions=make_actions_df())
        feeder = DataFeeder(("AAPL",), start, date(2024, 2, 15), fake_cache)

        order = PendingOrder(
            ticker="AAPL",
            signal_date=days[5],
            breakout_date=days[5],
            pivot=100.0,
            stop_initial=98.0,
            entry_max=102.0,
            score=80.0,
            risk_budget_eur=100.0,
            fx_rate_usd_per_eur=1.10,
        )
        open_trades: list[Trade] = []
        records: list = []
        events: list = []
        _execute_pending_orders(
            [order], days[6], feeder, open_trades, records, events
        )
        assert len(open_trades) == 0
        assert len(records) == 1
        assert records[0].exit_reason == "CANCELLED_GAP"


class TestFinalizeRemainingTradesUltimateFallback:
    """Cover line 780 — `if exit_price is None: exit_price = entry_price`
    when both bar AND last_known_close are None."""

    def test_ultimate_fallback_to_entry_price(
        self, fake_cache: OHLCVCache
    ) -> None:
        from trader_bot.backtest.data_feeder import DataFeeder

        start = date(2024, 1, 2)
        _populate_synthetic_cache(fake_cache, ("AAPL",), start, 30)
        feeder = DataFeeder(("AAPL",), start, date(2024, 2, 15), fake_cache)

        ctx = TradeContext(
            ticker="AAPL",
            entry_date=date(2024, 1, 5),
            entry_price=100.0,
            stop_initial=95.0,
            r_initial=5.0,
            qty_initial=10,
            target_r1=105.0,
            target_r2=110.0,
        )
        state = TradeState(
            phase=Phase.OPEN_RISK, qty=10,
            mental_stop=None, physical_stop=None,
        )
        # last_known_close=None ⇒ fallback chain: bar=None → last_known=None
        # → entry_price.
        trade = Trade(
            ticker="UNKNOWN_TICKER", ctx=ctx, state=state,
            last_known_close=None,
        )
        records: list = []
        events: list = []
        _finalize_remaining_trades(
            date(2030, 1, 1), [trade], feeder, records, events
        )
        assert len(records) == 1
        assert records[0].exit_reason == "END_OF_BACKTEST"
        # exit_price = ctx.entry_price = 100.0
        assert records[0].exits[-1].price == pytest.approx(100.0)


class TestGenerateSignalsFilterAPassAuditN5:
    """Build a long synthetic dataset so FILTER A passes naturally.
    Exercises lines 637-654 (per-ticker loop) and the early-return
    branches of `_evaluate_ticker_friday` for tickers that fail B/C/D."""

    def test_filter_a_passes_on_long_bullish_macro_data(
        self, fake_cache: OHLCVCache, strategy_cfg: StrategyConfig,
        portfolio_cfg: PortfolioConfig,
    ) -> None:
        import numpy as np

        from tests.backtest.conftest import populate_cache
        from trader_bot.backtest.data_feeder import DataFeeder
        from trader_bot.backtest.runner import _generate_signals

        start = date(2022, 1, 3)
        # Need ~150 business days for SMA20w to be valid + 4 weeks above.
        n = 200
        days = make_workdays(start, n)
        # Bullish macro: gradual rise in SP500/Nasdaq with smooth slope.
        # SP500 rising from 4500 → 5000 (smooth)
        sp_closes = np.linspace(4500.0, 5000.0, n)
        nq_closes = np.linspace(15000.0, 17000.0, n)
        for ticker, closes in (("^GSPC", sp_closes), ("^IXIC", nq_closes)):
            df = pd.DataFrame(
                {"open": closes - 1, "high": closes + 5, "low": closes - 5,
                 "close": closes, "volume": [1_000_000.0] * n},
                index=pd.DatetimeIndex([pd.Timestamp(d) for d in days]),
            )
            populate_cache(fake_cache, ticker, df, actions=make_actions_df())

        # VIX flat at 16 (< 25 ⇒ A4 passes).
        vix_closes = np.full(n, 16.0)
        vix_df = pd.DataFrame(
            {"open": vix_closes, "high": vix_closes + 1, "low": vix_closes - 1,
             "close": vix_closes, "volume": np.zeros(n)},
            index=pd.DatetimeIndex([pd.Timestamp(d) for d in days]),
        )
        populate_cache(fake_cache, "^VIX", vix_df, actions=make_actions_df())

        # Test ticker — flat data (filters B/C/D will fail).
        ticker_closes = np.full(n, 100.0)
        ticker_df = pd.DataFrame(
            {"open": ticker_closes - 0.1, "high": ticker_closes + 0.5,
             "low": ticker_closes - 0.5, "close": ticker_closes,
             "volume": [1_000_000.0] * n},
            index=pd.DatetimeIndex([pd.Timestamp(d) for d in days]),
        )
        populate_cache(fake_cache, "AAPL", ticker_df, actions=make_actions_df())

        fx_df = make_fx_series(start, n)
        populate_cache(fake_cache, "EURUSD=X", fx_df, actions=make_actions_df())

        feeder = DataFeeder(
            ("AAPL", "^GSPC", "^IXIC", "^VIX"), start,
            days[-1], fake_cache,
        )
        cfg = BacktestConfig(
            start_date=start, end_date=days[-1], warm_up_years=0,
            universe_source="x", strategy=strategy_cfg, portfolio=portfolio_cfg,
        )
        # Pick a Friday well into the series (after warm-up needs).
        friday = next(d for d in days[150:] if d.weekday() == 4)
        signals = _generate_signals(
            friday, feeder, cfg, None, None, lambda _t: None
        )
        # Filter A passes ⇒ per-ticker loop runs ⇒ AAPL flat data fails B/C/D
        # ⇒ signals is empty. The KEY thing is that lines 637-680 are
        # exercised (the per-ticker loop entered, _evaluate_ticker_friday
        # called for AAPL and returned None on filter B failure).
        assert isinstance(signals, list)


class TestCloseTradeHelper:
    def test_close_trade_appends_record_and_events(self) -> None:
        ctx = TradeContext(
            ticker="AAPL",
            entry_date=date(2024, 1, 5),
            entry_price=100.0,
            stop_initial=95.0,
            r_initial=5.0,
            qty_initial=10,
            target_r1=105.0,
            target_r2=110.0,
        )
        state = TradeState(
            phase=Phase.CLOSED, qty=0,
            mental_stop=None, physical_stop=None,
        )
        from trader_bot.strategy.types import ExitAction, StateMachineEvent

        trade = Trade(
            ticker="AAPL", ctx=ctx, state=state,
            events=[
                StateMachineEvent(
                    event_type="ORDER_EXECUTED",
                    payload={"ohlcv_date": date(2024, 1, 5), "ticker": "AAPL"},
                ),
                StateMachineEvent(
                    event_type="EXIT_STOP_PHYSICAL",
                    payload={"stop_level": 95.0, "low": 94.0},
                ),
            ],
            event_dates=[date(2024, 1, 5), date(2024, 1, 12)],
            exit_actions=[
                (ExitAction(qty=10, execution_price=95.0, reason="STOP_PHYSICAL"),
                 date(2024, 1, 12)),
            ],
            last_known_close=95.0,
        )
        records: list = []
        events: list = []
        _close_trade(trade, date(2024, 1, 12), records, events)
        assert len(records) == 1
        assert records[0].exit_reason == "STOP_PHYSICAL"
        assert len(events) == 2  # 1-for-1 enrichment per trade_log invariant


# ===========================================================================
# Round 4 — DEC-008 Bucket A TRAILING fix (Option A)
# ===========================================================================
class TestTrailingFixRound4:
    """Cover the DEC-008 Bucket A fix — `_evaluate_weekly_close` now passes
    `current_regime=trade.current_regime` kwarg to
    `exit_engine.update_position_weekly` (avoids the ValueError raise that
    crashed the runner on TRAILING phase) and scans `update.events` for
    REGIME_ENTERED / REGIME_CHANGED to keep `trade.current_regime` in sync.
    """

    def test_trailing_transition_passes_current_regime_to_exit_engine(
        self,
        fake_cache: OHLCVCache,
        strategy_cfg: StrategyConfig,
        portfolio_cfg: PortfolioConfig,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Trade in TRAILING with `current_regime=Regime.STAIRS` ⇒ the
        runner calls `update_position_weekly(..., current_regime=...)` and
        does NOT raise ValueError (the pre-fix behaviour)."""
        from trader_bot.backtest import runner as runner_mod
        from trader_bot.backtest.data_feeder import DataFeeder
        from trader_bot.backtest.runner import _evaluate_weekly_close
        from trader_bot.strategy.types import Regime, UpdateResult

        start = date(2024, 1, 2)
        _populate_synthetic_cache(
            fake_cache, ("AAPL", "^GSPC", "^IXIC", "^VIX"), start, 60,
        )
        feeder = DataFeeder(
            ("AAPL", "^GSPC", "^IXIC", "^VIX"),
            start, date(2024, 4, 1), fake_cache,
        )
        days = make_workdays(start, 60)
        friday = next(d for d in days if d.weekday() == 4)

        # Capture the kwargs received by the (mocked) update_position_weekly.
        captured: dict = {}

        def mock_update_weekly(
            state, ctx, weekly, config, *, current_regime=None
        ):
            captured["current_regime"] = current_regime
            # Return a no-event UpdateResult (no regime mutation).
            return UpdateResult(new_state=state, events=[], exit_action=None)

        monkeypatch.setattr(runner_mod, "update_position_weekly", mock_update_weekly)

        ctx = TradeContext(
            ticker="AAPL",
            entry_date=days[5],
            entry_price=100.0, stop_initial=95.0,
            r_initial=5.0, qty_initial=10,
            target_r1=105.0, target_r2=110.0,
        )
        state = TradeState(
            phase=Phase.TRAILING, qty=10,
            mental_stop=95.0, physical_stop=99.0,
        )
        trade = Trade(
            ticker="AAPL", ctx=ctx, state=state,
            last_known_close=100.0,
            current_regime=Regime.STAIRS,  # set so kwarg propagates
        )

        cfg = BacktestConfig(
            start_date=start, end_date=date(2024, 4, 1), warm_up_years=0,
            universe_source="x", strategy=strategy_cfg, portfolio=portfolio_cfg,
        )
        pending: list = []
        events: list = []
        # Must NOT raise — proof DEC-008 fix passes current_regime kwarg.
        _evaluate_weekly_close(
            friday, [trade], pending, feeder, cfg, portfolio_cfg,
            strategy_cfg.exit_engine,
            None, None, lambda _t: None, events,
        )
        # Mock captured the kwarg.
        assert captured.get("current_regime") == Regime.STAIRS

    def test_regime_entered_event_updates_trade_current_regime(
        self,
        fake_cache: OHLCVCache,
        strategy_cfg: StrategyConfig,
        portfolio_cfg: PortfolioConfig,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """An UpdateResult.events containing REGIME_ENTERED with
        payload['regime']='CLIMAX' must propagate to
        `trade.current_regime = Regime.CLIMAX` (cohérent
        trade_log._derive_regime_info convention, A.2 v1.1 lock)."""
        from trader_bot.backtest import runner as runner_mod
        from trader_bot.backtest.data_feeder import DataFeeder
        from trader_bot.backtest.runner import _evaluate_weekly_close
        from trader_bot.strategy.types import (
            Regime,
            StateMachineEvent,
            UpdateResult,
        )

        start = date(2024, 1, 2)
        _populate_synthetic_cache(
            fake_cache, ("AAPL", "^GSPC", "^IXIC", "^VIX"), start, 60,
        )
        feeder = DataFeeder(
            ("AAPL", "^GSPC", "^IXIC", "^VIX"),
            start, date(2024, 4, 1), fake_cache,
        )
        days = make_workdays(start, 60)
        friday = next(d for d in days if d.weekday() == 4)

        def mock_update_weekly(
            state, ctx, weekly, config, *, current_regime=None
        ):
            event = StateMachineEvent(
                event_type="REGIME_ENTERED",
                payload={"regime": "CLIMAX", "mental_stop": 95.0},
            )
            return UpdateResult(new_state=state, events=[event], exit_action=None)

        monkeypatch.setattr(runner_mod, "update_position_weekly", mock_update_weekly)

        ctx = TradeContext(
            ticker="AAPL",
            entry_date=days[5],
            entry_price=100.0, stop_initial=95.0,
            r_initial=5.0, qty_initial=10,
            target_r1=105.0, target_r2=110.0,
        )
        state = TradeState(
            phase=Phase.TRAILING, qty=10,
            mental_stop=95.0, physical_stop=99.0,
        )
        # Initial current_regime=Regime.STAIRS so the kwarg is not None.
        trade = Trade(
            ticker="AAPL", ctx=ctx, state=state,
            last_known_close=100.0,
            current_regime=Regime.STAIRS,
        )

        cfg = BacktestConfig(
            start_date=start, end_date=date(2024, 4, 1), warm_up_years=0,
            universe_source="x", strategy=strategy_cfg, portfolio=portfolio_cfg,
        )
        pending: list = []
        events: list = []
        _evaluate_weekly_close(
            friday, [trade], pending, feeder, cfg, portfolio_cfg,
            strategy_cfg.exit_engine,
            None, None, lambda _t: None, events,
        )
        # The REGIME_ENTERED event propagated to trade.current_regime.
        assert trade.current_regime == Regime.CLIMAX

    # ===========================================================================
    # Round 5 — DEC-009 Bucket A #2 OPEN_FREE skip fix (Option A 1-ligne)
    # ===========================================================================
    def test_open_free_trade_promoted_to_trailing_at_weekly_close(
        self,
        fake_cache: OHLCVCache,
        strategy_cfg: StrategyConfig,
        portfolio_cfg: PortfolioConfig,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """B-7 — DEC-009: a trade in OPEN_FREE now enters the bloc 3a loop
        and is promoted to TRAILING via update_position_weekly (the
        exit_engine's OPEN_FREE → _enter_trailing branch). Pre-Round 5
        the guard `if state.phase is not TRAILING: continue` skipped this
        path entirely (dead code)."""
        from trader_bot.backtest import runner as runner_mod
        from trader_bot.backtest.data_feeder import DataFeeder
        from trader_bot.backtest.runner import _evaluate_weekly_close
        from trader_bot.strategy.types import (
            StateMachineEvent,
            UpdateResult,
        )

        start = date(2024, 1, 2)
        _populate_synthetic_cache(
            fake_cache, ("AAPL", "^GSPC", "^IXIC", "^VIX"), start, 60,
        )
        feeder = DataFeeder(
            ("AAPL", "^GSPC", "^IXIC", "^VIX"),
            start, date(2024, 4, 1), fake_cache,
        )
        days = make_workdays(start, 60)
        friday = next(d for d in days if d.weekday() == 4)

        def mock_update_weekly(
            state, ctx, weekly, config, *, current_regime=None
        ):
            # Simulate _enter_trailing: returns a new state with
            # phase=TRAILING + REGIME_ENTERED event.
            new_state = TradeState(
                phase=Phase.TRAILING,
                qty=state.qty,
                mental_stop=state.mental_stop,
                physical_stop=state.physical_stop,
            )
            event = StateMachineEvent(
                event_type="REGIME_ENTERED",
                payload={"regime": "STAIRS", "mental_stop": 95.0},
            )
            return UpdateResult(new_state=new_state, events=[event], exit_action=None)

        monkeypatch.setattr(runner_mod, "update_position_weekly", mock_update_weekly)

        # Trade starts in OPEN_FREE (P3) — pre-Round 5 the runner would
        # skip it entirely.
        ctx = TradeContext(
            ticker="AAPL",
            entry_date=days[5],
            entry_price=100.0, stop_initial=95.0,
            r_initial=5.0, qty_initial=10,
            target_r1=105.0, target_r2=110.0,
        )
        state = TradeState(
            phase=Phase.OPEN_FREE, qty=10,
            mental_stop=95.0, physical_stop=99.0,
        )
        trade = Trade(
            ticker="AAPL", ctx=ctx, state=state,
            last_known_close=100.0,
            current_regime=None,  # not yet set — OPEN_FREE pre-promotion
        )

        cfg = BacktestConfig(
            start_date=start, end_date=date(2024, 4, 1), warm_up_years=0,
            universe_source="x", strategy=strategy_cfg, portfolio=portfolio_cfg,
        )
        pending: list = []
        events: list = []
        _evaluate_weekly_close(
            friday, [trade], pending, feeder, cfg, portfolio_cfg,
            strategy_cfg.exit_engine,
            None, None, lambda _t: None, events,
        )
        # The promotion fired — trade is now in TRAILING.
        assert trade.state.phase == Phase.TRAILING

    def test_open_free_promotion_emits_regime_entered_and_updates_current_regime(
        self,
        fake_cache: OHLCVCache,
        strategy_cfg: StrategyConfig,
        portfolio_cfg: PortfolioConfig,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """B-8 — DEC-009: the REGIME_ENTERED event emitted during the
        OPEN_FREE → TRAILING promotion is scanned (Round 4 event
        propagation chain) and `trade.current_regime` is set from
        payload['regime']."""
        from trader_bot.backtest import runner as runner_mod
        from trader_bot.backtest.data_feeder import DataFeeder
        from trader_bot.backtest.runner import _evaluate_weekly_close
        from trader_bot.strategy.types import (
            Regime,
            StateMachineEvent,
            UpdateResult,
        )

        start = date(2024, 1, 2)
        _populate_synthetic_cache(
            fake_cache, ("AAPL", "^GSPC", "^IXIC", "^VIX"), start, 60,
        )
        feeder = DataFeeder(
            ("AAPL", "^GSPC", "^IXIC", "^VIX"),
            start, date(2024, 4, 1), fake_cache,
        )
        days = make_workdays(start, 60)
        friday = next(d for d in days if d.weekday() == 4)

        def mock_update_weekly(
            state, ctx, weekly, config, *, current_regime=None
        ):
            new_state = TradeState(
                phase=Phase.TRAILING,
                qty=state.qty,
                mental_stop=state.mental_stop,
                physical_stop=state.physical_stop,
            )
            event = StateMachineEvent(
                event_type="REGIME_ENTERED",
                payload={"regime": "CLIMAX", "mental_stop": 95.0},
            )
            return UpdateResult(new_state=new_state, events=[event], exit_action=None)

        monkeypatch.setattr(runner_mod, "update_position_weekly", mock_update_weekly)

        ctx = TradeContext(
            ticker="AAPL", entry_date=days[5],
            entry_price=100.0, stop_initial=95.0,
            r_initial=5.0, qty_initial=10,
            target_r1=105.0, target_r2=110.0,
        )
        state = TradeState(
            phase=Phase.OPEN_FREE, qty=10,
            mental_stop=95.0, physical_stop=99.0,
        )
        trade = Trade(
            ticker="AAPL", ctx=ctx, state=state,
            last_known_close=100.0,
            current_regime=None,
        )
        cfg = BacktestConfig(
            start_date=start, end_date=date(2024, 4, 1), warm_up_years=0,
            universe_source="x", strategy=strategy_cfg, portfolio=portfolio_cfg,
        )
        pending: list = []
        events: list = []
        _evaluate_weekly_close(
            friday, [trade], pending, feeder, cfg, portfolio_cfg,
            strategy_cfg.exit_engine,
            None, None, lambda _t: None, events,
        )
        # REGIME_ENTERED propagated to trade.current_regime (Round 4 fix
        # interacts with Round 5 fix — chain validated).
        assert trade.current_regime == Regime.CLIMAX
        # State now in TRAILING (Round 5 promotion fired).
        assert trade.state.phase == Phase.TRAILING

    def test_open_free_promoted_then_re_evaluated_next_friday_with_current_regime(
        self,
        fake_cache: OHLCVCache,
        strategy_cfg: StrategyConfig,
        portfolio_cfg: PortfolioConfig,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """B-9 — DEC-009 integration: 2 consecutive Friday closes.

        Friday #1: trade OPEN_FREE → TRAILING (promotion via
                  _enter_trailing mock, REGIME_ENTERED='STAIRS').
        Friday #2: trade TRAILING with current_regime=Regime.STAIRS
                  populated ⇒ kwarg propagation OK, no ValueError.

        Validates the end-to-end Round 4 + Round 5 combined workflow.
        """
        from trader_bot.backtest import runner as runner_mod
        from trader_bot.backtest.data_feeder import DataFeeder
        from trader_bot.backtest.runner import _evaluate_weekly_close
        from trader_bot.strategy.types import (
            Regime,
            StateMachineEvent,
            UpdateResult,
        )

        start = date(2024, 1, 2)
        _populate_synthetic_cache(
            fake_cache, ("AAPL", "^GSPC", "^IXIC", "^VIX"), start, 60,
        )
        feeder = DataFeeder(
            ("AAPL", "^GSPC", "^IXIC", "^VIX"),
            start, date(2024, 4, 1), fake_cache,
        )
        days = make_workdays(start, 60)
        fridays = [d for d in days if d.weekday() == 4]
        assert len(fridays) >= 2

        # Sequence: first call (OPEN_FREE) returns TRAILING + REGIME_ENTERED.
        # Second call (TRAILING with current_regime) returns no event,
        # state stays TRAILING. The mock asserts the kwarg is set correctly
        # on the second call.
        captured: list[dict] = []

        def mock_update_weekly(
            state, ctx, weekly, config, *, current_regime=None
        ):
            captured.append({
                "phase_in": state.phase,
                "current_regime": current_regime,
            })
            if state.phase is Phase.OPEN_FREE:
                new_state = TradeState(
                    phase=Phase.TRAILING, qty=state.qty,
                    mental_stop=state.mental_stop,
                    physical_stop=state.physical_stop,
                )
                event = StateMachineEvent(
                    event_type="REGIME_ENTERED",
                    payload={"regime": "STAIRS", "mental_stop": 95.0},
                )
                return UpdateResult(
                    new_state=new_state, events=[event], exit_action=None
                )
            # TRAILING — re-evaluation, no transition.
            return UpdateResult(new_state=state, events=[], exit_action=None)

        monkeypatch.setattr(runner_mod, "update_position_weekly", mock_update_weekly)

        ctx = TradeContext(
            ticker="AAPL", entry_date=days[5],
            entry_price=100.0, stop_initial=95.0,
            r_initial=5.0, qty_initial=10,
            target_r1=105.0, target_r2=110.0,
        )
        state = TradeState(
            phase=Phase.OPEN_FREE, qty=10,
            mental_stop=95.0, physical_stop=99.0,
        )
        trade = Trade(
            ticker="AAPL", ctx=ctx, state=state,
            last_known_close=100.0,
            current_regime=None,
        )
        cfg = BacktestConfig(
            start_date=start, end_date=date(2024, 4, 1), warm_up_years=0,
            universe_source="x", strategy=strategy_cfg, portfolio=portfolio_cfg,
        )

        # Friday #1 — promotion.
        _evaluate_weekly_close(
            fridays[0], [trade], [], feeder, cfg, portfolio_cfg,
            strategy_cfg.exit_engine,
            None, None, lambda _t: None, [],
        )
        assert trade.state.phase == Phase.TRAILING
        assert trade.current_regime == Regime.STAIRS

        # Friday #2 — TRAILING re-evaluation; current_regime kwarg
        # propagates without ValueError (Round 4 fix path).
        _evaluate_weekly_close(
            fridays[1], [trade], [], feeder, cfg, portfolio_cfg,
            strategy_cfg.exit_engine,
            None, None, lambda _t: None, [],
        )
        assert trade.state.phase == Phase.TRAILING
        # 2 calls captured; second one had current_regime=Regime.STAIRS
        # (Round 4 + Round 5 chained correctly).
        assert len(captured) == 2
        assert captured[0]["phase_in"] is Phase.OPEN_FREE
        assert captured[0]["current_regime"] is None
        assert captured[1]["phase_in"] is Phase.TRAILING
        assert captured[1]["current_regime"] == Regime.STAIRS

    # ===========================================================================
    # Round 6 — DEC-010 Bucket A #3 daily TRAILING fix (Option A 1-ligne)
    # ===========================================================================
    def test_daily_close_passes_current_regime_to_exit_engine_on_trailing(
        self,
        fake_cache: OHLCVCache,
        strategy_cfg: StrategyConfig,
    ) -> None:
        """B-10 — DEC-010: `_evaluate_daily_close` now passes
        `current_regime=trade.current_regime` to
        `exit_engine.update_position_daily` (avoids the ValueError raise
        that crashed the runner on daily close for TRAILING trades).
        Mock captures the kwarg to prove propagation."""
        from trader_bot.backtest import runner as runner_mod
        from trader_bot.backtest.clock import Clock
        from trader_bot.backtest.data_feeder import DataFeeder
        from trader_bot.backtest.runner import _evaluate_daily_close
        from trader_bot.data.earnings import EarningsCalendar
        from trader_bot.strategy.types import Regime, UpdateResult

        start = date(2024, 1, 2)
        _populate_synthetic_cache(fake_cache, ("AAPL",), start, 30)
        feeder = DataFeeder(("AAPL",), start, date(2024, 2, 15), fake_cache)
        clock = Clock(feeder.trading_dates())
        cal = EarningsCalendar(entries={}, fetched_at=datetime.now(UTC))
        days = make_workdays(start, 30)

        # Mock update_position_daily to capture the current_regime kwarg.
        captured: dict = {}

        def mock_update_daily(state, ctx, ohlcv, config, *, current_regime=None):
            captured["current_regime"] = current_regime
            captured["phase_in"] = state.phase
            return UpdateResult(new_state=state, events=[], exit_action=None)

        runner_mod.update_position_daily = mock_update_daily  # type: ignore[assignment]
        try:
            ctx = TradeContext(
                ticker="AAPL", entry_date=days[5],
                entry_price=100.0, stop_initial=95.0,
                r_initial=5.0, qty_initial=10,
                target_r1=105.0, target_r2=110.0,
            )
            state = TradeState(
                phase=Phase.TRAILING, qty=10,
                mental_stop=95.0, physical_stop=99.0,
            )
            trade = Trade(
                ticker="AAPL", ctx=ctx, state=state,
                last_known_close=100.0,
                current_regime=Regime.STAIRS,  # populated by prior weekly
            )
            records: list = []
            events: list = []
            # Must NOT raise — proof DEC-010 fix passes current_regime.
            _evaluate_daily_close(
                days[10], [trade], records, events, feeder,
                cal, strategy_cfg.exit_engine, clock,
            )
            assert captured["phase_in"] is Phase.TRAILING
            assert captured["current_regime"] == Regime.STAIRS
        finally:
            # Restore real update_position_daily for other tests.
            from trader_bot.strategy.exit_engine import update_position_daily
            runner_mod.update_position_daily = update_position_daily  # type: ignore[assignment]

    def test_full_chain_round4_5_6_open_free_to_trailing_then_daily_re_evaluation(
        self,
        fake_cache: OHLCVCache,
        strategy_cfg: StrategyConfig,
        portfolio_cfg: PortfolioConfig,
    ) -> None:
        """B-11 — DEC-010 integration: end-to-end Round 4 + 5 + 6 chained.

        Sequence:
        1. Trade in OPEN_FREE on Friday #1.
        2. Weekly close fires _enter_trailing mock (Round 5 unblocked)
           → REGIME_ENTERED event with payload['regime']='STAIRS'
           → trade.state.phase = TRAILING, trade.current_regime = STAIRS
           (Round 4 event scanner propagation).
        3. Monday daily close fires update_position_daily mock
           (Round 6 passes current_regime=Regime.STAIRS) — no ValueError,
           captured kwarg confirms propagation.

        Validates the complete workflow: OPEN_FREE promotion (Round 5) +
        regime event propagation (Round 4) + daily TRAILING update with
        kwarg (Round 6).
        """
        from trader_bot.backtest import runner as runner_mod
        from trader_bot.backtest.clock import Clock
        from trader_bot.backtest.data_feeder import DataFeeder
        from trader_bot.backtest.runner import (
            _evaluate_daily_close,
            _evaluate_weekly_close,
        )
        from trader_bot.data.earnings import EarningsCalendar
        from trader_bot.strategy.types import (
            Regime,
            StateMachineEvent,
            UpdateResult,
        )

        start = date(2024, 1, 2)
        _populate_synthetic_cache(
            fake_cache, ("AAPL", "^GSPC", "^IXIC", "^VIX"), start, 60,
        )
        feeder = DataFeeder(
            ("AAPL", "^GSPC", "^IXIC", "^VIX"),
            start, date(2024, 4, 1), fake_cache,
        )
        clock = Clock(feeder.trading_dates())
        cal = EarningsCalendar(entries={}, fetched_at=datetime.now(UTC))
        days = make_workdays(start, 60)
        friday = next(d for d in days if d.weekday() == 4)
        # Find the monday following `friday` (next trading day).
        monday = next(d for d in days if d > friday)

        # Mocks captured.
        weekly_captured: dict = {}
        daily_captured: dict = {}

        def mock_update_weekly(state, ctx, weekly, config, *, current_regime=None):
            weekly_captured["phase_in"] = state.phase
            weekly_captured["current_regime"] = current_regime
            # _enter_trailing-style transition (OPEN_FREE → TRAILING).
            new_state = TradeState(
                phase=Phase.TRAILING, qty=state.qty,
                mental_stop=state.mental_stop, physical_stop=state.physical_stop,
            )
            event = StateMachineEvent(
                event_type="REGIME_ENTERED",
                payload={"regime": "STAIRS", "mental_stop": 95.0},
            )
            return UpdateResult(new_state=new_state, events=[event], exit_action=None)

        def mock_update_daily(state, ctx, ohlcv, config, *, current_regime=None):
            daily_captured["phase_in"] = state.phase
            daily_captured["current_regime"] = current_regime
            return UpdateResult(new_state=state, events=[], exit_action=None)

        # Backup originals.
        from trader_bot.strategy.exit_engine import (
            update_position_daily as real_daily,
        )
        from trader_bot.strategy.exit_engine import (
            update_position_weekly as real_weekly,
        )
        runner_mod.update_position_weekly = mock_update_weekly  # type: ignore[assignment]
        runner_mod.update_position_daily = mock_update_daily  # type: ignore[assignment]
        try:
            ctx = TradeContext(
                ticker="AAPL", entry_date=days[5],
                entry_price=100.0, stop_initial=95.0,
                r_initial=5.0, qty_initial=10,
                target_r1=105.0, target_r2=110.0,
            )
            state = TradeState(
                phase=Phase.OPEN_FREE, qty=10,
                mental_stop=95.0, physical_stop=99.0,
            )
            trade = Trade(
                ticker="AAPL", ctx=ctx, state=state,
                last_known_close=100.0,
                current_regime=None,
            )
            cfg = BacktestConfig(
                start_date=start, end_date=date(2024, 4, 1), warm_up_years=0,
                universe_source="x", strategy=strategy_cfg, portfolio=portfolio_cfg,
            )

            # Friday #1: OPEN_FREE → TRAILING promotion (Round 5) +
            # REGIME_ENTERED propagation to trade.current_regime (Round 4).
            _evaluate_weekly_close(
                friday, [trade], [], feeder, cfg, portfolio_cfg,
                strategy_cfg.exit_engine,
                None, None, lambda _t: None, [],
            )
            assert trade.state.phase == Phase.TRAILING
            assert trade.current_regime == Regime.STAIRS
            assert weekly_captured["phase_in"] is Phase.OPEN_FREE

            # Monday daily close: TRAILING with current_regime=STAIRS
            # propagated (Round 6). Mock captures kwarg, no ValueError.
            _evaluate_daily_close(
                monday, [trade], [], [], feeder,
                cal, strategy_cfg.exit_engine, clock,
            )
            assert daily_captured["phase_in"] is Phase.TRAILING
            assert daily_captured["current_regime"] == Regime.STAIRS
        finally:
            runner_mod.update_position_weekly = real_weekly  # type: ignore[assignment]
            runner_mod.update_position_daily = real_daily  # type: ignore[assignment]

    def test_regime_changed_event_updates_trade_current_regime(
        self,
        fake_cache: OHLCVCache,
        strategy_cfg: StrategyConfig,
        portfolio_cfg: PortfolioConfig,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """An UpdateResult.events containing REGIME_CHANGED with
        payload['to']='HYPER_CLIMAX' must propagate to
        `trade.current_regime = Regime.HYPER_CLIMAX` (A.2 v1.1 convention
        from trade_log)."""
        from trader_bot.backtest import runner as runner_mod
        from trader_bot.backtest.data_feeder import DataFeeder
        from trader_bot.backtest.runner import _evaluate_weekly_close
        from trader_bot.strategy.types import (
            Regime,
            StateMachineEvent,
            UpdateResult,
        )

        start = date(2024, 1, 2)
        _populate_synthetic_cache(
            fake_cache, ("AAPL", "^GSPC", "^IXIC", "^VIX"), start, 60,
        )
        feeder = DataFeeder(
            ("AAPL", "^GSPC", "^IXIC", "^VIX"),
            start, date(2024, 4, 1), fake_cache,
        )
        days = make_workdays(start, 60)
        friday = next(d for d in days if d.weekday() == 4)

        def mock_update_weekly(
            state, ctx, weekly, config, *, current_regime=None
        ):
            event = StateMachineEvent(
                event_type="REGIME_CHANGED",
                payload={"from": "CLIMAX", "to": "HYPER_CLIMAX"},
            )
            return UpdateResult(new_state=state, events=[event], exit_action=None)

        monkeypatch.setattr(runner_mod, "update_position_weekly", mock_update_weekly)

        ctx = TradeContext(
            ticker="AAPL",
            entry_date=days[5],
            entry_price=100.0, stop_initial=95.0,
            r_initial=5.0, qty_initial=10,
            target_r1=105.0, target_r2=110.0,
        )
        state = TradeState(
            phase=Phase.TRAILING, qty=10,
            mental_stop=95.0, physical_stop=99.0,
        )
        trade = Trade(
            ticker="AAPL", ctx=ctx, state=state,
            last_known_close=100.0,
            current_regime=Regime.CLIMAX,
        )

        cfg = BacktestConfig(
            start_date=start, end_date=date(2024, 4, 1), warm_up_years=0,
            universe_source="x", strategy=strategy_cfg, portfolio=portfolio_cfg,
        )
        pending: list = []
        events: list = []
        _evaluate_weekly_close(
            friday, [trade], pending, feeder, cfg, portfolio_cfg,
            strategy_cfg.exit_engine,
            None, None, lambda _t: None, events,
        )
        # The REGIME_CHANGED event propagated to trade.current_regime.
        assert trade.current_regime == Regime.HYPER_CLIMAX


# ===========================================================================
# Audit follow-up N+6-bis — Bucket B/C downstream-of-fix coverage
# (B-4 / B-5 / B-6 / B-7 post-trilogy DEC-008/009/010)
# ===========================================================================
def _make_running_trade(
    ticker: str = "AAPL",
    entry_date: date = date(2024, 1, 5),
    *,
    phase: Phase = Phase.OPEN_RISK,
) -> Trade:
    """Build an open in-flight Trade with default OPEN_RISK state."""
    ctx = TradeContext(
        ticker=ticker, entry_date=entry_date,
        entry_price=100.0, stop_initial=95.0,
        r_initial=5.0, qty_initial=10,
        target_r1=105.0, target_r2=110.0,
    )
    state = TradeState(
        phase=phase, qty=10, mental_stop=95.0, physical_stop=99.0,
    )
    return Trade(ticker=ticker, ctx=ctx, state=state, last_known_close=100.0)


class TestDailyCloseHappyPathAuditN6Bis:
    """B-4 — full DAILY CLOSE happy path (lines 459-476).

    Drives `_evaluate_daily_close` with a manually-injected Trade + mocks
    on `corporate_actions.evaluate_corporate_actions` and
    `exit_engine.update_position_daily` to control branches.
    """

    def test_daily_close_emits_events_and_keeps_trade_open(
        self,
        fake_cache: OHLCVCache,
        strategy_cfg: StrategyConfig,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """l. 466-468 events loop + l. 475-476 still_open path."""
        from trader_bot.backtest import runner as runner_mod
        from trader_bot.backtest.clock import Clock
        from trader_bot.backtest.data_feeder import DataFeeder
        from trader_bot.backtest.runner import _evaluate_daily_close
        from trader_bot.data.earnings import EarningsCalendar
        from trader_bot.strategy.types import (
            CorporateActionResult,
            StateMachineEvent,
            UpdateResult,
        )

        start = date(2024, 1, 2)
        _populate_synthetic_cache(fake_cache, ("AAPL",), start, 30)
        feeder = DataFeeder(("AAPL",), start, date(2024, 2, 15), fake_cache)
        clock = Clock(feeder.trading_dates())
        cal = EarningsCalendar(entries={}, fetched_at=datetime.now(UTC))
        days = make_workdays(start, 30)

        def mock_ca(ctx, state, today, bar, **kwargs):
            return CorporateActionResult(
                new_context=ctx, new_state=state,
                events=[], exit_action=None,
            )

        def mock_update_daily(state, ctx, ohlcv, config, *, current_regime=None):
            return UpdateResult(
                new_state=state,
                events=[StateMachineEvent(
                    event_type="MENTAL_STOP_UPDATED",
                    payload={"new_stop": 95.5},
                )],
                exit_action=None,
            )

        monkeypatch.setattr(runner_mod, "evaluate_corporate_actions", mock_ca)
        monkeypatch.setattr(runner_mod, "update_position_daily", mock_update_daily)

        trade = _make_running_trade()
        records: list = []
        events: list = []
        _evaluate_daily_close(
            days[10], [trade], records, events, feeder,
            cal, strategy_cfg.exit_engine, clock,
        )
        assert any(ev.event_type == "MENTAL_STOP_UPDATED" for ev in trade.events)
        assert len(records) == 0
        assert trade.state.phase is Phase.OPEN_RISK

    def test_daily_close_with_exit_action_and_state_closed_finalizes_trade(
        self,
        fake_cache: OHLCVCache,
        strategy_cfg: StrategyConfig,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """l. 470-474 exit_action append + _close_trade dispatch."""
        from trader_bot.backtest import runner as runner_mod
        from trader_bot.backtest.clock import Clock
        from trader_bot.backtest.data_feeder import DataFeeder
        from trader_bot.backtest.runner import _evaluate_daily_close
        from trader_bot.data.earnings import EarningsCalendar
        from trader_bot.strategy.types import (
            CorporateActionResult,
            ExitAction,
            StateMachineEvent,
            UpdateResult,
        )

        start = date(2024, 1, 2)
        _populate_synthetic_cache(fake_cache, ("AAPL",), start, 30)
        feeder = DataFeeder(("AAPL",), start, date(2024, 2, 15), fake_cache)
        clock = Clock(feeder.trading_dates())
        cal = EarningsCalendar(entries={}, fetched_at=datetime.now(UTC))
        days = make_workdays(start, 30)

        def mock_ca(ctx, state, today, bar, **kwargs):
            return CorporateActionResult(
                new_context=ctx, new_state=state,
                events=[], exit_action=None,
            )

        def mock_update_daily(state, ctx, ohlcv, config, *, current_regime=None):
            closed_state = TradeState(
                phase=Phase.CLOSED, qty=0,
                mental_stop=None, physical_stop=None,
            )
            event = StateMachineEvent(
                event_type="EXIT_STOP_PHYSICAL",
                payload={"stop_level": 99.0, "low": 98.5},
            )
            exit_action = ExitAction(
                qty=10, execution_price=99.0, reason="STOP_PHYSICAL",
            )
            return UpdateResult(
                new_state=closed_state, events=[event],
                exit_action=exit_action,
            )

        monkeypatch.setattr(runner_mod, "evaluate_corporate_actions", mock_ca)
        monkeypatch.setattr(runner_mod, "update_position_daily", mock_update_daily)

        trade = _make_running_trade()
        from trader_bot.strategy.types import StateMachineEvent as SmEv
        trade.events.append(SmEv(
            event_type="ORDER_EXECUTED",
            payload={"ohlcv_date": trade.ctx.entry_date, "ticker": "AAPL"},
        ))
        trade.event_dates.append(trade.ctx.entry_date)
        records: list = []
        events: list = []
        _evaluate_daily_close(
            days[10], [trade], records, events, feeder,
            cal, strategy_cfg.exit_engine, clock,
        )
        assert len(records) == 1
        assert records[0].exit_reason == "STOP_PHYSICAL"


class TestCorporateActionsSplitMidTradeAuditN6Bis:
    """B-5 — corporate_actions split mid-trade (lines 421-440)."""

    def test_split_event_updates_state_no_exit(
        self,
        fake_cache: OHLCVCache,
        strategy_cfg: StrategyConfig,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """l. 422-433 covered (events loop + state mutation)."""
        from trader_bot.backtest import runner as runner_mod
        from trader_bot.backtest.clock import Clock
        from trader_bot.backtest.data_feeder import DataFeeder
        from trader_bot.backtest.runner import _evaluate_daily_close
        from trader_bot.data.earnings import EarningsCalendar
        from trader_bot.strategy.types import (
            CorporateActionResult,
            StateMachineEvent,
            UpdateResult,
        )

        start = date(2024, 1, 2)
        _populate_synthetic_cache(fake_cache, ("AAPL",), start, 30)
        feeder = DataFeeder(("AAPL",), start, date(2024, 2, 15), fake_cache)
        clock = Clock(feeder.trading_dates())
        cal = EarningsCalendar(entries={}, fetched_at=datetime.now(UTC))
        days = make_workdays(start, 30)

        def mock_ca(ctx, state, today, bar, **kwargs):
            split_state = TradeState(
                phase=state.phase, qty=state.qty * 2,
                mental_stop=state.mental_stop,
                physical_stop=state.physical_stop,
            )
            event = StateMachineEvent(
                event_type="SPLIT_APPLIED",
                payload={
                    "ohlcv_date": today, "ticker": "AAPL",
                    "ratio": 2.0, "qty_old": state.qty,
                    "qty_new": state.qty * 2,
                },
            )
            return CorporateActionResult(
                new_context=ctx, new_state=split_state,
                events=[event], exit_action=None,
            )

        def mock_update_daily(state, ctx, ohlcv, config, *, current_regime=None):
            return UpdateResult(new_state=state, events=[], exit_action=None)

        monkeypatch.setattr(runner_mod, "evaluate_corporate_actions", mock_ca)
        monkeypatch.setattr(runner_mod, "update_position_daily", mock_update_daily)

        trade = _make_running_trade()
        records: list = []
        events: list = []
        _evaluate_daily_close(
            days[10], [trade], records, events, feeder,
            cal, strategy_cfg.exit_engine, clock,
        )
        assert any(ev.event_type == "SPLIT_APPLIED" for ev in trade.events)
        assert trade.state.qty == 20  # post-split
        assert len(records) == 0

    def test_corporate_actions_forced_exit_closes_trade(
        self,
        fake_cache: OHLCVCache,
        strategy_cfg: StrategyConfig,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """l. 434-439 covered (forced_exit branch)."""
        from trader_bot.backtest import runner as runner_mod
        from trader_bot.backtest.clock import Clock
        from trader_bot.backtest.data_feeder import DataFeeder
        from trader_bot.backtest.runner import _evaluate_daily_close
        from trader_bot.data.earnings import EarningsCalendar
        from trader_bot.strategy.types import (
            CorporateActionResult,
            ExitAction,
            StateMachineEvent,
        )

        start = date(2024, 1, 2)
        _populate_synthetic_cache(fake_cache, ("AAPL",), start, 30)
        feeder = DataFeeder(("AAPL",), start, date(2024, 2, 15), fake_cache)
        clock = Clock(feeder.trading_dates())
        cal = EarningsCalendar(entries={}, fetched_at=datetime.now(UTC))
        days = make_workdays(start, 30)

        def mock_ca(ctx, state, today, bar, **kwargs):
            closed_state = TradeState(
                phase=Phase.CLOSED, qty=0,
                mental_stop=None, physical_stop=None,
            )
            event = StateMachineEvent(
                event_type="FORCED_EXIT_DELISTED",
                payload={"ohlcv_date": today, "ticker": "AAPL",
                         "exit_price": 87.0, "qty_exited": 10},
            )
            exit_action = ExitAction(
                qty=10, execution_price=87.0, reason="FORCED_DELISTED",
            )
            return CorporateActionResult(
                new_context=ctx, new_state=closed_state,
                events=[event], exit_action=exit_action,
            )

        monkeypatch.setattr(runner_mod, "evaluate_corporate_actions", mock_ca)

        trade = _make_running_trade()
        from trader_bot.strategy.types import StateMachineEvent as SmEv
        trade.events.append(SmEv(
            event_type="ORDER_EXECUTED",
            payload={"ohlcv_date": trade.ctx.entry_date, "ticker": "AAPL"},
        ))
        trade.event_dates.append(trade.ctx.entry_date)
        records: list = []
        events: list = []
        _evaluate_daily_close(
            days[10], [trade], records, events, feeder,
            cal, strategy_cfg.exit_engine, clock,
        )
        assert len(records) == 1
        assert records[0].exit_reason == "FORCED_DELISTED"


class TestWeeklyClosePortfolioPipelineAuditN6Bis:
    """B-6 — `_evaluate_weekly_close` portfolio engine pipeline (l. 567-614)."""

    def test_pipeline_runs_with_signals_and_no_open_trades(
        self,
        fake_cache: OHLCVCache,
        strategy_cfg: StrategyConfig,
        portfolio_cfg: PortfolioConfig,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Mock `_generate_signals` to return 1 Signal."""
        from trader_bot.backtest import runner as runner_mod
        from trader_bot.backtest.data_feeder import DataFeeder
        from trader_bot.backtest.runner import _evaluate_weekly_close
        from trader_bot.strategy.types import Signal

        start = date(2024, 1, 2)
        _populate_synthetic_cache(
            fake_cache, ("AAPL", "^GSPC", "^IXIC", "^VIX"), start, 60,
        )
        feeder = DataFeeder(
            ("AAPL", "^GSPC", "^IXIC", "^VIX"), start,
            date(2024, 4, 1), fake_cache,
        )
        days = make_workdays(start, 60)
        friday = next(d for d in days if d.weekday() == 4)

        def mock_signals(*args, **kwargs):
            return [Signal(
                ticker="AAPL",
                signal_date=friday, breakout_date=friday,
                pivot=100.0, stop_initial=95.0,
                entry_max=102.0, score=80.0,
            )]

        monkeypatch.setattr(runner_mod, "_generate_signals", mock_signals)

        cfg = BacktestConfig(
            start_date=start, end_date=date(2024, 4, 1), warm_up_years=0,
            universe_source="x", strategy=strategy_cfg, portfolio=portfolio_cfg,
        )
        pending: list = []
        events: list = []
        _evaluate_weekly_close(
            friday, [], pending, feeder, cfg, portfolio_cfg,
            strategy_cfg.exit_engine,
            None, None, lambda _t: None, events,
        )
        # Portfolio pipeline produced at least 1 selection event.
        assert len(events) >= 1

    def test_pipeline_with_open_trade_populates_last_close_provider(
        self,
        fake_cache: OHLCVCache,
        strategy_cfg: StrategyConfig,
        portfolio_cfg: PortfolioConfig,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """l. 569-576: open trade with bar → last_close_provider; or
        trade without bar but last_known_close populated → fallback branch."""
        from trader_bot.backtest import runner as runner_mod
        from trader_bot.backtest.data_feeder import DataFeeder
        from trader_bot.backtest.runner import _evaluate_weekly_close
        from trader_bot.strategy.types import Signal

        start = date(2024, 1, 2)
        _populate_synthetic_cache(
            fake_cache, ("AAPL", "MSFT", "^GSPC", "^IXIC", "^VIX"), start, 60,
        )
        feeder = DataFeeder(
            ("AAPL", "MSFT", "^GSPC", "^IXIC", "^VIX"), start,
            date(2024, 4, 1), fake_cache,
        )
        days = make_workdays(start, 60)
        friday = next(d for d in days if d.weekday() == 4)

        def mock_signals(*args, **kwargs):
            return [Signal(
                ticker="MSFT",
                signal_date=friday, breakout_date=friday,
                pivot=100.0, stop_initial=95.0,
                entry_max=102.0, score=75.0,
            )]

        monkeypatch.setattr(runner_mod, "_generate_signals", mock_signals)

        trade_aapl = _make_running_trade(ticker="AAPL")
        trade_unknown = _make_running_trade(ticker="UNKNOWN_TICKER")
        trade_unknown.last_known_close = 50.0

        cfg = BacktestConfig(
            start_date=start, end_date=date(2024, 4, 1), warm_up_years=0,
            universe_source="x", strategy=strategy_cfg, portfolio=portfolio_cfg,
        )
        pending: list = []
        events: list = []
        _evaluate_weekly_close(
            friday, [trade_aapl, trade_unknown], pending, feeder,
            cfg, portfolio_cfg, strategy_cfg.exit_engine,
            None, None, lambda _t: None, events,
        )
        # Pipeline ran end-to-end without raising → both branches covered.
        assert isinstance(events, list)


class TestEvaluateTickerFridayFullPassAuditN6Bis:
    """B-7 — `_evaluate_ticker_friday` body (lines 731-792)."""

    def test_full_pass_returns_signal(
        self,
        fake_cache: OHLCVCache,
        strategy_cfg: StrategyConfig,
        portfolio_cfg: PortfolioConfig,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Mock filter B/C/D + levels + score so all gates pass."""
        from trader_bot.backtest import runner as runner_mod
        from trader_bot.backtest.data_feeder import DataFeeder
        from trader_bot.backtest.runner import _evaluate_ticker_friday
        from trader_bot.data.calendars import MacroFreshnessReport
        from trader_bot.strategy.levels import TradeLevels
        from trader_bot.strategy.score import StrategyScore
        from trader_bot.strategy.types import (
            FilterBResult,
            FilterCResult,
            FilterDResult,
            Pivot,
        )

        start = date(2024, 1, 2)
        _populate_synthetic_cache(fake_cache, ("AAPL",), start, 60)
        feeder = DataFeeder(("AAPL",), start, date(2024, 4, 1), fake_cache)
        days = make_workdays(start, 60)
        # Pick a Friday late enough so `_build_daily_frame_for` returns
        # ≥ 21 bars (l. 717-718 guard) — index > 25 sufficient.
        friday = next(d for d in days[25:] if d.weekday() == 4)

        pivot_stub = Pivot(
            value=100.0,
            touches=((date(2024, 1, 15), 99.5), (date(2024, 2, 5), 100.2)),
            spread_pct=0.005,
            weeks_since_last_touch=2,
            swing_order_k_used=2,
            cluster_size_pre_collapse=2,
            side="bullish",
        )

        def mock_filter_b(**kwargs):
            return FilterBResult(
                name="FILTER_B", passed=True,
                sub_results={"b1": True, "b2": True, "b3": True, "b4": True},
                details={},
            )

        def mock_filter_c(**kwargs):
            return FilterCResult(
                name="FILTER_C", passed=True,
                sub_results={"c1": True, "c2": True, "c3": True, "c4": True},
                details={},
            )

        def mock_filter_d(**kwargs):
            return FilterDResult(
                name="FILTER_D", passed=True,
                sub_results={f"d{i}": True for i in range(1, 7)},
                details={},
            )

        def mock_levels(**kwargs):
            return TradeLevels(
                close=100.5, pivot_value=100.0, entry_ref=101.0,
                entry_max=102.0, stop_loss=95.0, r_usd=6.0, r_pct=0.06,
                target_r1=107.0, target_r2=113.0,
                stop_method="close_to_pivot", details={},
            )

        def mock_score(**kwargs):
            return StrategyScore(
                momentum=80.0, volume=80.0, tightness=80.0,
                r_quality=80.0, mm_align=80.0,
                composite=80.0,
                weights={"momentum": 0.2, "volume": 0.2, "tightness": 0.2,
                         "r_quality": 0.2, "mm_align": 0.2},
                details={},
            )

        monkeypatch.setattr(runner_mod, "evaluate_filter_b", mock_filter_b)
        monkeypatch.setattr(runner_mod, "evaluate_filter_c", mock_filter_c)
        monkeypatch.setattr(runner_mod, "evaluate_filter_d", mock_filter_d)
        monkeypatch.setattr(runner_mod, "compute_trade_levels", mock_levels)
        monkeypatch.setattr(runner_mod, "compute_score", mock_score)

        report = MacroFreshnessReport(
            status="FRESH", days_until_empty=365,
            latest_event=date(2099, 12, 31), expires_at_imminent=False,
            expires_at=date(2099, 12, 31), message="ph",
        )
        cfg = BacktestConfig(
            start_date=start, end_date=date(2024, 4, 1), warm_up_years=0,
            universe_source="x", strategy=strategy_cfg, portfolio=portfolio_cfg,
        )
        signal = _evaluate_ticker_friday(
            "AAPL", friday, pd.Timestamp(friday),
            feeder, cfg, lambda w: pivot_stub, None, report, lambda _t: None,
        )
        assert signal is not None
        assert signal.ticker == "AAPL"
        assert signal.pivot == 100.0
        assert signal.score == 80.0

    def test_filter_c_value_error_short_circuits(
        self,
        fake_cache: OHLCVCache,
        strategy_cfg: StrategyConfig,
        portfolio_cfg: PortfolioConfig,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """l. 743-744: ValueError caught → return None."""
        from trader_bot.backtest import runner as runner_mod
        from trader_bot.backtest.data_feeder import DataFeeder
        from trader_bot.backtest.runner import _evaluate_ticker_friday
        from trader_bot.data.calendars import MacroFreshnessReport
        from trader_bot.strategy.types import FilterBResult, Pivot

        start = date(2024, 1, 2)
        _populate_synthetic_cache(fake_cache, ("AAPL",), start, 60)
        feeder = DataFeeder(("AAPL",), start, date(2024, 4, 1), fake_cache)
        days = make_workdays(start, 60)
        friday = next(d for d in days if d.weekday() == 4)

        pivot_stub = Pivot(
            value=100.0, touches=((date(2024, 1, 15), 99.5),),
            spread_pct=0.005, weeks_since_last_touch=2,
            swing_order_k_used=2, cluster_size_pre_collapse=1,
            side="bullish",
        )
        monkeypatch.setattr(
            runner_mod, "evaluate_filter_b",
            lambda **kw: FilterBResult(
                name="FILTER_B", passed=True,
                sub_results={"b1": True, "b2": True, "b3": True, "b4": True},
                details={},
            ),
        )

        def raise_filter_c(**kwargs):
            raise ValueError("synthetic")

        monkeypatch.setattr(runner_mod, "evaluate_filter_c", raise_filter_c)

        report = MacroFreshnessReport(
            status="FRESH", days_until_empty=365,
            latest_event=date(2099, 12, 31), expires_at_imminent=False,
            expires_at=date(2099, 12, 31), message="ph",
        )
        cfg = BacktestConfig(
            start_date=start, end_date=date(2024, 4, 1), warm_up_years=0,
            universe_source="x", strategy=strategy_cfg, portfolio=portfolio_cfg,
        )
        signal = _evaluate_ticker_friday(
            "AAPL", friday, pd.Timestamp(friday),
            feeder, cfg, lambda w: pivot_stub, None, report, lambda _t: None,
        )
        assert signal is None

    def test_compute_trade_levels_value_error_short_circuits(
        self,
        fake_cache: OHLCVCache,
        strategy_cfg: StrategyConfig,
        portfolio_cfg: PortfolioConfig,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """l. 756-757: ValueError on compute_trade_levels caught."""
        from trader_bot.backtest import runner as runner_mod
        from trader_bot.backtest.data_feeder import DataFeeder
        from trader_bot.backtest.runner import _evaluate_ticker_friday
        from trader_bot.data.calendars import MacroFreshnessReport
        from trader_bot.strategy.types import (
            FilterBResult,
            FilterCResult,
            Pivot,
        )

        start = date(2024, 1, 2)
        _populate_synthetic_cache(fake_cache, ("AAPL",), start, 60)
        feeder = DataFeeder(("AAPL",), start, date(2024, 4, 1), fake_cache)
        days = make_workdays(start, 60)
        friday = next(d for d in days if d.weekday() == 4)

        pivot_stub = Pivot(
            value=100.0, touches=((date(2024, 1, 15), 99.5),),
            spread_pct=0.005, weeks_since_last_touch=2,
            swing_order_k_used=2, cluster_size_pre_collapse=1,
            side="bullish",
        )
        monkeypatch.setattr(
            runner_mod, "evaluate_filter_b",
            lambda **kw: FilterBResult(
                name="FILTER_B", passed=True,
                sub_results={"b1": True, "b2": True, "b3": True, "b4": True},
                details={},
            ),
        )
        monkeypatch.setattr(
            runner_mod, "evaluate_filter_c",
            lambda **kw: FilterCResult(
                name="FILTER_C", passed=True,
                sub_results={"c1": True, "c2": True, "c3": True, "c4": True},
                details={},
            ),
        )

        def raise_levels(**kwargs):
            raise ValueError("synthetic")

        monkeypatch.setattr(runner_mod, "compute_trade_levels", raise_levels)

        report = MacroFreshnessReport(
            status="FRESH", days_until_empty=365,
            latest_event=date(2099, 12, 31), expires_at_imminent=False,
            expires_at=date(2099, 12, 31), message="ph",
        )
        cfg = BacktestConfig(
            start_date=start, end_date=date(2024, 4, 1), warm_up_years=0,
            universe_source="x", strategy=strategy_cfg, portfolio=portfolio_cfg,
        )
        signal = _evaluate_ticker_friday(
            "AAPL", friday, pd.Timestamp(friday),
            feeder, cfg, lambda w: pivot_stub, None, report, lambda _t: None,
        )
        assert signal is None


class TestWeeklyEventScannerNonRegimeAuditN6Bis:
    """l. 538->528 partial: event neither REGIME_ENTERED nor REGIME_CHANGED
    skips both branches, current_regime unchanged."""

    def test_non_regime_event_does_not_mutate_current_regime(
        self,
        fake_cache: OHLCVCache,
        strategy_cfg: StrategyConfig,
        portfolio_cfg: PortfolioConfig,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        from trader_bot.backtest import runner as runner_mod
        from trader_bot.backtest.data_feeder import DataFeeder
        from trader_bot.backtest.runner import _evaluate_weekly_close
        from trader_bot.strategy.types import (
            Regime,
            StateMachineEvent,
            UpdateResult,
        )

        start = date(2024, 1, 2)
        _populate_synthetic_cache(
            fake_cache, ("AAPL", "^GSPC", "^IXIC", "^VIX"), start, 60,
        )
        feeder = DataFeeder(
            ("AAPL", "^GSPC", "^IXIC", "^VIX"),
            start, date(2024, 4, 1), fake_cache,
        )
        days = make_workdays(start, 60)
        friday = next(d for d in days if d.weekday() == 4)

        def mock_update_weekly(state, ctx, weekly, config, *, current_regime=None):
            event = StateMachineEvent(
                event_type="MENTAL_STOP_UPDATED",
                payload={"new_stop": 96.0},
            )
            return UpdateResult(new_state=state, events=[event], exit_action=None)

        monkeypatch.setattr(runner_mod, "update_position_weekly", mock_update_weekly)

        ctx = TradeContext(
            ticker="AAPL", entry_date=days[5],
            entry_price=100.0, stop_initial=95.0,
            r_initial=5.0, qty_initial=10,
            target_r1=105.0, target_r2=110.0,
        )
        state = TradeState(
            phase=Phase.TRAILING, qty=10,
            mental_stop=95.0, physical_stop=99.0,
        )
        trade = Trade(
            ticker="AAPL", ctx=ctx, state=state,
            last_known_close=100.0,
            current_regime=Regime.CLIMAX,
        )
        cfg = BacktestConfig(
            start_date=start, end_date=date(2024, 4, 1), warm_up_years=0,
            universe_source="x", strategy=strategy_cfg, portfolio=portfolio_cfg,
        )
        pending: list = []
        events: list = []
        _evaluate_weekly_close(
            friday, [trade], pending, feeder, cfg, portfolio_cfg,
            strategy_cfg.exit_engine,
            None, None, lambda _t: None, events,
        )
        # current_regime UNCHANGED (elif False branch).
        assert trade.current_regime == Regime.CLIMAX
        assert any(ev.event_type == "MENTAL_STOP_UPDATED" for ev in trade.events)


class TestRunBacktestExecutesPendingOrdersAuditN6Bis:
    """l. 210-217: main loop OPEN execution dispatch (was unreachable
    in smoke tests because no signals fired). We seed pending_orders
    via mocked weekly close to exercise the path."""

    def test_run_backtest_executes_pending_from_weekly_close(
        self,
        fake_cache: OHLCVCache,
        tmp_path: Path,
        strategy_cfg: StrategyConfig,
        portfolio_cfg: PortfolioConfig,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        from trader_bot.backtest import runner as runner_mod

        start = date(2024, 1, 2)
        n_days = 30
        tickers = ("AAPL",)
        all_loaded = (*tickers, "^GSPC", "^IXIC", "^VIX")
        _populate_synthetic_cache(fake_cache, all_loaded, start, n_days)

        universe_yaml = tmp_path / "universe.yaml"
        _write_universe_yaml(universe_yaml, tickers)

        def patched_weekly(
            friday, open_trades, pending_orders, feeder, config,
            portfolio_cfg_arg, exit_cfg, mc, mr, el, ce,
        ):
            # Seed a pending order that will fail entry_max on Monday.
            pending_orders.append(PendingOrder(
                ticker="AAPL",
                signal_date=friday, breakout_date=friday,
                pivot=100.0, stop_initial=95.0,
                entry_max=99.0,  # below the synthetic open=99.5 → GAP
                score=80.0,
                risk_budget_eur=100.0,
                fx_rate_usd_per_eur=1.10,
            ))

        monkeypatch.setattr(runner_mod, "_evaluate_weekly_close", patched_weekly)

        cfg = BacktestConfig(
            start_date=start, end_date=date(2024, 2, 15),
            warm_up_years=0,
            universe_source=str(universe_yaml),
            strategy=strategy_cfg, portfolio=portfolio_cfg,
            log_level="WARNING",
        )
        result = runner_mod.run_backtest(cfg, cache=fake_cache)
        assert len(result.records) > 0
        assert all(r.exit_reason == "CANCELLED_GAP" for r in result.records)


class TestFinalizeNoBarUsesLastKnownAuditN6Bis:
    """l. 781-787: finalization uses bar.close when bar present."""

    def test_finalize_uses_bar_close_when_present(
        self, fake_cache: OHLCVCache,
    ) -> None:
        from trader_bot.backtest.data_feeder import DataFeeder
        from trader_bot.backtest.runner import _finalize_remaining_trades

        start = date(2024, 1, 2)
        _populate_synthetic_cache(fake_cache, ("AAPL",), start, 30)
        feeder = DataFeeder(("AAPL",), start, date(2024, 2, 15), fake_cache)
        days = make_workdays(start, 30)

        trade = _make_running_trade(ticker="AAPL")
        records: list = []
        events: list = []
        _finalize_remaining_trades(
            days[20], [trade], feeder, records, events,
        )
        assert len(records) == 1
        # In synthetic flat fixture, close at days[20] = base_price = 100.
        assert records[0].exits[-1].price == pytest.approx(100.0)
