"""Shared factories for module 14 reporting tests.

Per engagement #1 (symbolique) — fixtures minimales TradeRecord /
BacktestResult / BacktestConfig avec champs réalistes pour exercer
``generate_report`` + ``render_html_report`` + ``render_pdf_report``.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path

import pandas as pd

from trader_bot.backtest.types import (
    BacktestConfig,
    BacktestMetadata,
    BacktestResult,
)
from trader_bot.strategy.config import PortfolioConfig, load_strategy_config
from trader_bot.strategy.types import (
    ExitLeg,
    Phase,
    TradeEvent,
    TradeRecord,
)


def make_executed_record(
    *,
    trade_id: str = "t1",
    ticker: str = "AAPL",
    signal_date: date = date(2024, 1, 5),
    entry_date: date = date(2024, 1, 8),
    exit_date: date = date(2024, 1, 19),
    pnl_r: float = 1.5,
    pnl_eur: float = 75.0,
    max_phase: Phase = Phase.OPEN_FREE,
    exit_reason: str = "TARGET",
) -> TradeRecord:
    return TradeRecord(
        trade_id=trade_id, ticker=ticker,
        signal_date=signal_date, breakout_date=signal_date,
        entry_date=entry_date, exit_date=exit_date,
        duration_days=(exit_date - entry_date).days if entry_date else 0,
        duration_weeks=0,
        entry_price=100.0, stop_initial=95.0,
        r_initial=5.0, qty_initial=10,
        target_r1=105.0, target_r2=110.0,
        entry_max=102.0, pivot=100.0,
        exit_price_avg=100.0 + pnl_r,
        exits=(
            ExitLeg(leg_date=exit_date, price=100.0 + pnl_r,
                    qty=10, reason=exit_reason),  # type: ignore[arg-type]
        ),
        pnl_r=pnl_r, pnl_dollars=pnl_eur, pnl_eur=pnl_eur,
        pnl_pct=pnl_eur / 1000.0,
        max_phase_reached=max_phase,
        final_regime=None, n_regime_changes=0,
        exit_reason=exit_reason,  # type: ignore[arg-type]
        splits_applied=(),
        event_ids=(f"evt-{trade_id}",), score_at_signal=80.0,
        risk_budget_eur=100.0, fx_rate_usd_per_eur=1.1,
    )


def make_cancelled_record(
    *,
    trade_id: str = "c1",
    signal_date: date = date(2024, 1, 10),
    reason: str = "CANCELLED_GAP",
) -> TradeRecord:
    return TradeRecord(
        trade_id=trade_id, ticker="AAPL",
        signal_date=signal_date, breakout_date=signal_date,
        entry_date=None, exit_date=None,
        duration_days=None, duration_weeks=None,
        entry_price=None, stop_initial=None,
        r_initial=None, qty_initial=None,
        target_r1=None, target_r2=None,
        entry_max=102.0, pivot=100.0,
        exit_price_avg=None, exits=(),
        pnl_r=0.0, pnl_dollars=0.0, pnl_eur=0.0, pnl_pct=0.0,
        max_phase_reached=None,
        final_regime=None, n_regime_changes=0,
        exit_reason=reason,  # type: ignore[arg-type]
        splits_applied=(),
        event_ids=(), score_at_signal=80.0,
        risk_budget_eur=100.0, fx_rate_usd_per_eur=1.1,
    )


def make_event(event_id: str = "evt-t1", trade_id: str = "t1") -> TradeEvent:
    return TradeEvent(
        event_id=event_id, trade_id=trade_id, ticker="AAPL",
        timestamp=date(2024, 1, 5),
        event_type="ORDER_EXECUTED",
        payload={"ohlcv_date": date(2024, 1, 5), "ticker": "AAPL"},
    )


def make_metadata(
    *,
    n_records: int = 1,
    n_executed: int = 1,
    n_cancelled: int = 0,
    run_id: str = "00000000-0000-4000-8000-000000000001",
    start_date: date = date(2024, 1, 2),
    end_date: date = date(2024, 12, 31),
) -> BacktestMetadata:
    now = datetime(2024, 12, 31, 23, 0, 0, tzinfo=UTC)
    return BacktestMetadata(
        run_id=run_id, config_hash="a" * 64,
        universe_snapshot_date=start_date,
        universe_size=3,
        start_date=start_date, end_date=end_date,
        started_at=now, completed_at=now, duration_seconds=10.0,
        n_trades_total=n_records,
        n_trades_executed=n_executed,
        n_trades_cancelled=n_cancelled,
        n_trades_end_of_backtest=0,
    )


def make_result(
    records: tuple[TradeRecord, ...] = (),
    events: tuple[TradeEvent, ...] = (),
    *,
    start_date: date = date(2024, 1, 2),
    end_date: date = date(2024, 12, 31),
) -> BacktestResult:
    md = make_metadata(
        n_records=len(records),
        n_executed=sum(
            1 for r in records if not r.exit_reason.startswith("CANCELLED")
        ),
        n_cancelled=sum(
            1 for r in records if r.exit_reason.startswith("CANCELLED")
        ),
        start_date=start_date, end_date=end_date,
    )
    return BacktestResult(records=records, events=events, metadata=md)


def make_config() -> BacktestConfig:
    strategy_cfg = load_strategy_config(
        Path("configs/strategy_shl_us_v1.1.yaml"),
    )
    return BacktestConfig(
        start_date=date(2024, 1, 2),
        end_date=date(2024, 12, 31),
        warm_up_years=0,
        universe_source="configs/universe_sp500_nasdaq100.yaml",
        strategy=strategy_cfg,
        portfolio=PortfolioConfig(),
        log_level="INFO",
        selection_seed=42,
        output_dir=None,
    )


def make_spy_history(
    *,
    start: str = "2023-04-01",
    periods: int = 400,
) -> pd.DataFrame:
    """SPY-like daily history long enough to clear the 200-SMA warm-up."""
    idx = pd.bdate_range(start, periods=periods, freq="B")
    closes = [400.0 + i * 0.3 for i in range(periods)]
    return pd.DataFrame({"close": closes}, index=idx)
