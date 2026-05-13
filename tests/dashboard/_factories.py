"""Test factories for module 23/24 dashboard tests.

Per engagement #1 (symbolique) — :class:`PersistenceStore` builder
backed by ``tmp_path`` (DEC-017 pattern reused from modules 18/21)
plus a minimal :class:`DashboardConfig` builder for anti-monotonicity.

Module 24 extension : :func:`make_seeded_persistence` populates a fresh
store with deterministic rows across all 5 audit tables (events,
trades, runs, orders, kill_switches) so endpoint tests can exercise
filters + pagination without per-test seeding boilerplate.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from trader_bot.dashboard.app import DashboardConfig, DashboardOperatingMode
from trader_bot.state.persistence import (
    EventRecord,
    KillSwitchTrigger,
    OperatingMode,
    PersistenceStore,
    TradeStateSnapshot,
)


def make_persistence(
    tmp_path: Path,
    *,
    operating_mode: OperatingMode = "PAPER_TRADING",
    db_name: str = "dashboard_test.db",
) -> PersistenceStore:
    """Return a :class:`PersistenceStore` over a fresh SQLite file.

    Args:
        tmp_path: pytest ``tmp_path`` fixture.
        operating_mode: ``PAPER_TRADING`` or ``BACKTEST`` (DEC-017
            accepts both).
        db_name: File name under ``tmp_path``.
    """
    return PersistenceStore(
        db_path=tmp_path / db_name,
        operating_mode=operating_mode,
    )


def make_dashboard_config(
    *,
    operating_mode: DashboardOperatingMode = "PAPER_TRADING",
    cors_origins: tuple[str, ...] = ("*",),
    health_endpoint: str = "/healthz",
) -> DashboardConfig:
    """Return a frozen :class:`DashboardConfig` with overridable defaults."""
    return DashboardConfig(
        operating_mode=operating_mode,
        cors_origins=cors_origins,
        health_endpoint=health_endpoint,
    )


_BASE_TS = datetime(2026, 5, 12, 9, 0, tzinfo=UTC)


def make_seeded_persistence(
    tmp_path: Path,
    *,
    operating_mode: OperatingMode = "PAPER_TRADING",
    n_runs: int = 3,
    n_trades: int = 4,
    n_events: int = 6,
    n_triggers: int = 3,
    db_name: str = "audit_seeded.db",
) -> PersistenceStore:
    """Return a :class:`PersistenceStore` pre-populated with audit data.

    Deterministic seed (cohérent #1 symbolique factories) :

    * ``runs`` : 3 rows alternating cycle_type WEEKLY/DAILY/BOOTSTRAP,
      first marked COMPLETED, second IN_PROGRESS, third FAILED.
    * ``trades_state`` : 4 rows on tickers AAPL/MSFT/NVDA/AAPL with
      phases OPEN_RISK / TRAILING / OPEN_FREE / CLOSED.
    * ``events_ledger`` : 6 rows spread across event_types, run_ids,
      trade_ids, timestamps (1h apart).
    * ``kill_switches_log`` : 3 rows (MACRO_STALE HIGH, EARNINGS_GAP
      CRITICAL resolved, BROKER_DISCONNECT WARN).
    """
    store = make_persistence(
        tmp_path, operating_mode=operating_mode, db_name=db_name,
    )

    # runs.
    cycles = ["WEEKLY", "DAILY", "BOOTSTRAP"]
    for i in range(n_runs):
        store.start_run(
            run_id=f"run-{i:02d}",
            cycle_type=cycles[i % len(cycles)],  # type: ignore[arg-type]
            config_hash="h" * 64,
            universe_size=20,
        )
    if n_runs >= 1:
        store.complete_run(
            run_id="run-00", n_signals_eval=2, n_orders_placed=1,
        )
    if n_runs >= 3:
        store.fail_run(run_id="run-02", error_msg="simulated failure")

    # trades_state.
    tickers = ["AAPL", "MSFT", "NVDA", "AAPL"]
    phases = ["OPEN_RISK", "TRAILING", "OPEN_FREE", "CLOSED"]
    exit_reasons: list[str | None] = [None, None, None, "TARGET"]
    for i in range(n_trades):
        snapshot = TradeStateSnapshot(
            trade_id=f"trade-{i:02d}", ticker=tickers[i % len(tickers)],
            signal_date="2026-05-09",
            breakout_date="2026-05-09",
            entry_date="2026-05-10",
            exit_date="2026-05-13" if phases[i] == "CLOSED" else None,
            phase=phases[i % len(phases)],
            current_regime="STAIRS",
            entry_price=100.0 + i, stop_current=95.0 + i,
            target_r1=105.0 + i, target_r2=110.0 + i,
            qty_initial=10, qty_remaining=10 if phases[i] != "CLOSED" else 0,
            pnl_r=0.0, pnl_eur=0.0, risk_budget_eur=100.0,
            fx_rate_used=1.1,
            last_update_at=_BASE_TS + timedelta(hours=i),
            exit_reason=exit_reasons[i % len(exit_reasons)],
        )
        store.upsert_trade_state(snapshot)

    # events_ledger.
    event_types = [
        "SIGNAL_DETECTED", "ORDER_PLACED", "ORDER_FILLED",
        "PHASE_TRANSITION", "STOP_HIT", "RUN_COMPLETED",
    ]
    for i in range(n_events):
        event = EventRecord(
            event_id=f"evt-{i:02d}",
            timestamp=_BASE_TS + timedelta(hours=i),
            run_id=f"run-{i % max(n_runs, 1):02d}",
            trade_id=f"trade-{i % max(n_trades, 1):02d}",
            event_type=event_types[i % len(event_types)],
            payload={"i": i},
        )
        store.append_event(event)

    # kill_switches_log.
    triggers = [
        KillSwitchTrigger(
            trigger_id="kill-01", triggered_at=_BASE_TS,
            switch_name="MACRO_STALE", severity="HIGH",
            reason="macro stale", resolved_at=None,
            resolution_note=None,
        ),
        KillSwitchTrigger(
            trigger_id="kill-02",
            triggered_at=_BASE_TS + timedelta(hours=2),
            switch_name="EARNINGS_GAP", severity="CRITICAL",
            reason="earnings gap",
            resolved_at=_BASE_TS + timedelta(hours=3),
            resolution_note="acked manually",
        ),
        KillSwitchTrigger(
            trigger_id="kill-03",
            triggered_at=_BASE_TS + timedelta(hours=4),
            switch_name="BROKER_DISCONNECT", severity="WARN",
            reason="ib lost",
            resolved_at=None, resolution_note=None,
        ),
    ]
    for trigger in triggers[:n_triggers]:
        store.record_kill_trigger(trigger)

    return store


__all__ = [
    "make_dashboard_config",
    "make_persistence",
    "make_seeded_persistence",
]
