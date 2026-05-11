"""Backtest-layer types — Phase 3b module 11 (companion to runner.py).

Per ``docs/briefs/brief_backtest_runner_v1_0.md`` §3.2 + v1.1 lock §L1
(``log_level`` aligned on loguru standard ``Literal["DEBUG", "INFO",
"WARNING"]``). Per RUN-Q5 lock: types live in this dedicated
``backtest/types.py`` (not ``strategy/types.py`` which is already large).

Public surface:

* :class:`BacktestConfig` — frozen Pydantic, top-level config.
* :class:`BacktestMetadata` — frozen dataclass, run identity + counters.
* :class:`BacktestResult` — frozen dataclass, immutable output bundle.
* :class:`Trade` — **mutable** slots dataclass, internal state tracker
  during the event-driven loop (RUN-Q1 Option B).
* :func:`load_backtest_yaml` — YAML → ``dict`` loader (caller composes
  the final :class:`BacktestConfig` with a strategy + portfolio config).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from trader_bot.strategy.config import PortfolioConfig, StrategyConfig
from trader_bot.strategy.types import (
    Regime,
    StateMachineEvent,
    TradeContext,
    TradeEvent,
    TradeRecord,
    TradeState,
)

LogLevel = Literal["DEBUG", "INFO", "WARNING"]


class BacktestConfig(BaseModel):
    """Top-level backtest configuration (frozen, Pydantic-validated).

    Attributes:
        start_date: Inclusive start of the simulation window.
        end_date: Inclusive end of the simulation window.
        warm_up_years: Years before signals are emitted (default 1
            per B4.3). Validator allows 0 for short synthetic tests.
        universe_source: Path to a universe YAML file (consumed by
            :func:`trader_bot.data.universe.load_universe_yaml`).
        strategy: Loaded :class:`StrategyConfig`.
        portfolio: Loaded :class:`PortfolioConfig`.
        log_level: Loguru level for the runner's own emissions
            (v1.1 lock L1 — aligned on loguru standard).
        selection_seed: Top-level convenience override for
            ``portfolio.selection_seed`` (RUN-Q14 + INV-P4).
        output_dir: Reserved for module 12 (sérialisation). Documented
            but ignored by the runner v1.0 (RUN-Q15).
    """

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    start_date: date
    end_date: date
    warm_up_years: int = Field(default=1, ge=0)
    universe_source: str | Path
    strategy: StrategyConfig
    portfolio: PortfolioConfig
    log_level: LogLevel = "INFO"
    selection_seed: int = Field(default=42, ge=0)
    output_dir: Path | None = None

    @model_validator(mode="after")
    def _check_dates(self) -> BacktestConfig:
        if self.start_date > self.end_date:
            msg = (
                f"start_date {self.start_date} must be <= end_date "
                f"{self.end_date}"
            )
            raise ValueError(msg)
        return self


@dataclass(frozen=True, slots=True)
class BacktestMetadata:
    """Run identity + counters (immutable post-run)."""

    run_id: str
    config_hash: str
    universe_snapshot_date: date
    universe_size: int
    start_date: date
    end_date: date
    started_at: datetime
    completed_at: datetime
    duration_seconds: float
    n_trades_total: int
    n_trades_executed: int
    n_trades_cancelled: int
    n_trades_end_of_backtest: int


@dataclass(frozen=True, slots=True)
class BacktestResult:
    """Immutable output bundle of a backtest run."""

    records: tuple[TradeRecord, ...]
    events: tuple[TradeEvent, ...]
    metadata: BacktestMetadata


@dataclass(frozen=True, slots=True)
class SerializeReport:
    """Report returned by :func:`output.serialize_result` (module 12).

    Per DEC-013 v1.1 lock §L3 (5ème dataclass de ``backtest/types.py``,
    cohérent pattern « ajout autorisé » établi par Round 4 fix Bucket A
    avec ``Trade.current_regime``).

    Attributes:
        output_dir: Directory containing the 4 serialised files.
        records_path: Absolute path to ``records.jsonl``.
        events_path: Absolute path to ``events.jsonl``.
        metadata_path: Absolute path to ``metadata.json``.
        config_path: Absolute path to ``config.yaml``.
        n_records: Number of ``TradeRecord`` written (== len(records.jsonl)).
        n_events: Number of ``TradeEvent`` written (== len(events.jsonl)).
        bytes_written: Sum of the 4 files' sizes in bytes.
        records_sha256: SHA256 hex digest of ``records.jsonl``.
        events_sha256: SHA256 hex digest of ``events.jsonl``.
        metadata_sha256: SHA256 hex digest of ``metadata.json``.
        config_sha256: SHA256 hex digest of ``config.yaml``.
    """

    output_dir: Path
    records_path: Path
    events_path: Path
    metadata_path: Path
    config_path: Path
    n_records: int
    n_events: int
    bytes_written: int
    records_sha256: str
    events_sha256: str
    metadata_sha256: str
    config_sha256: str


@dataclass(slots=True)
class Trade:
    """Mutable in-flight trade record used during the event loop.

    NOT frozen — ``state`` evolves over time (Phase transitions,
    ``physical_stop`` adjustments, etc.). The final immutable
    :class:`TradeRecord` is built via :func:`trade_log.build_trade_record`
    when the trade closes (or at end-of-backtest).

    Per RUN-Q1 (Option B) lock + brief v1.0 §3.3.

    Attributes:
        ticker: Symbol the trade is on.
        ctx: Frozen :class:`TradeContext` (entry-time invariants).
        state: Current :class:`TradeState` (mutates as time passes).
        events: Accumulated :class:`StateMachineEvent` for this trade.
        event_dates: Bar date for each event (1-for-1 with ``events``,
            cf. A.5 v1.1 ``trade_log`` lock).
        exit_actions: ``(ExitAction, date)`` pairs accumulated as the
            trade closes (typically 0-2 legs).
        last_known_close: USD close at the most recent bar where the
            ticker had data — used as fallback exit price when the
            very last bar is missing (RUN-Q7).
        consecutive_no_data_days: Counter for the delisting forced-exit
            (CA-Q12, threshold 5 days).
        current_regime: P4 regime tracker (DEC-008 Round 4 fix Bucket A
            TRAILING). Set to ``None`` while ``state.phase`` is not yet
            ``TRAILING``; populated from the latest ``REGIME_ENTERED``
            (or ``REGIME_CHANGED``) event emitted by
            ``exit_engine.update_position_weekly``. The runner reads this
            field back as the ``current_regime=`` kwarg on the next
            Friday close to satisfy the API contract (cf.
            ``exit_engine.py:182-188``).
    """

    ticker: str
    ctx: TradeContext
    state: TradeState
    events: list[StateMachineEvent] = field(default_factory=list)
    event_dates: list[date] = field(default_factory=list)
    exit_actions: list[tuple[Any, date]] = field(default_factory=list)
    last_known_close: float | None = None
    consecutive_no_data_days: int = 0
    current_regime: Regime | None = None


def load_backtest_yaml(path: str | Path) -> dict[str, Any]:
    """Read a ``configs/backtest.yaml`` file into a raw dict.

    Returns the raw mapping for the caller to compose with
    :class:`StrategyConfig` and :class:`PortfolioConfig` instances
    before instantiating :class:`BacktestConfig` (the YAML deliberately
    does not embed the strategy / portfolio sub-configs — those live in
    ``configs/strategy_shl_us_v1.1.yaml`` and are loaded separately).
    """
    text = Path(path).read_text(encoding="utf-8")
    payload = yaml.safe_load(text) or {}
    if not isinstance(payload, dict):
        msg = f"backtest YAML at {path} must be a mapping, got {type(payload).__name__}"
        raise ValueError(msg)
    return payload


__all__ = [
    "BacktestConfig",
    "BacktestMetadata",
    "BacktestResult",
    "LogLevel",
    "SerializeReport",
    "Trade",
    "load_backtest_yaml",
]
