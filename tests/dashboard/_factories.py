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


def make_full_seeded_persistence(
    tmp_path: Path,
    *,
    operating_mode: OperatingMode = "PAPER_TRADING",
    db_name: str = "web_full_seeded.db",
    base_dt: datetime | None = None,
) -> PersistenceStore:
    """Return a :class:`PersistenceStore` seeded for web-dashboard tests.

    Module 25 extension : populates the same five audit tables as
    :func:`make_seeded_persistence` but with **wider P&L distribution
    and explicit timestamps** so the overview KPIs (initial / current
    capital, signals today, closed 30d, last run) yield non-trivial
    values.

    Args:
        tmp_path: pytest fixture.
        operating_mode: PAPER_TRADING / BACKTEST.
        db_name: SQLite file name under ``tmp_path``.
        base_dt: Optional anchor for ``last_update_at`` and event
            timestamps. Default ``datetime(2026, 5, 12, 9, 0, UTC)``.
            Tests use this to align with ``_today_us_market`` outputs.
    """
    base = base_dt or datetime(2026, 5, 12, 9, 0, tzinfo=UTC)
    store = make_persistence(
        tmp_path, operating_mode=operating_mode, db_name=db_name,
    )

    # runs : 3 with distinct cycle_type + status mix.
    store.start_run(
        run_id="run-w01", cycle_type="WEEKLY",
        config_hash="h" * 64, universe_size=25,
    )
    store.complete_run(
        run_id="run-w01", n_signals_eval=4, n_orders_placed=3,
    )
    store.start_run(
        run_id="run-d02", cycle_type="DAILY",
        config_hash="h" * 64, universe_size=25,
    )
    store.complete_run(
        run_id="run-d02", n_signals_eval=1, n_orders_placed=0,
    )
    store.start_run(
        run_id="run-d03", cycle_type="DAILY",
        config_hash="h" * 64, universe_size=25,
    )
    # Leave run-d03 IN_PROGRESS so "last run" KPI shows IN_PROGRESS.

    # trades_state : 5 rows with realistic P&L mix.
    trades: list[TradeStateSnapshot] = [
        TradeStateSnapshot(
            trade_id="t-w01-AAPL", ticker="AAPL",
            signal_date="2026-05-09", breakout_date="2026-05-09",
            entry_date="2026-05-10", exit_date="2026-05-13",
            phase="CLOSED", current_regime="STAIRS",
            entry_price=180.0, stop_current=175.0,
            target_r1=190.0, target_r2=200.0,
            qty_initial=10, qty_remaining=0,
            pnl_r=1.5, pnl_eur=150.0, risk_budget_eur=100.0,
            fx_rate_used=1.1,
            last_update_at=base + timedelta(days=1),
            exit_reason="TARGET",
        ),
        TradeStateSnapshot(
            trade_id="t-w02-MSFT", ticker="MSFT",
            signal_date="2026-05-09", breakout_date="2026-05-10",
            entry_date="2026-05-11", exit_date="2026-05-13",
            phase="CLOSED", current_regime="STAIRS",
            entry_price=420.0, stop_current=410.0,
            target_r1=440.0, target_r2=460.0,
            qty_initial=4, qty_remaining=0,
            pnl_r=-1.0, pnl_eur=-100.0, risk_budget_eur=100.0,
            fx_rate_used=1.1,
            last_update_at=base + timedelta(days=2),
            exit_reason="STOP_PHYSICAL",
        ),
        TradeStateSnapshot(
            trade_id="t-w03-NVDA", ticker="NVDA",
            signal_date="2026-05-10", breakout_date="2026-05-11",
            entry_date="2026-05-12", exit_date=None,
            phase="OPEN_RISK", current_regime="STAIRS",
            entry_price=900.0, stop_current=860.0,
            target_r1=940.0, target_r2=980.0,
            qty_initial=2, qty_remaining=2,
            pnl_r=0.0, pnl_eur=0.0, risk_budget_eur=100.0,
            fx_rate_used=1.1,
            last_update_at=base + timedelta(days=3),
            exit_reason=None,
        ),
        TradeStateSnapshot(
            trade_id="t-w04-GOOGL", ticker="GOOGL",
            signal_date="2026-05-10", breakout_date="2026-05-11",
            entry_date="2026-05-12", exit_date=None,
            phase="TRAILING", current_regime="STAIRS",
            entry_price=160.0, stop_current=158.0,
            target_r1=165.0, target_r2=170.0,
            qty_initial=12, qty_remaining=6,
            pnl_r=0.5, pnl_eur=50.0, risk_budget_eur=100.0,
            fx_rate_used=1.1,
            last_update_at=base + timedelta(days=4),
            exit_reason=None,
        ),
        TradeStateSnapshot(
            trade_id="t-w05-AMD", ticker="AMD",
            signal_date="2026-05-11", breakout_date=None,
            entry_date=None, exit_date=None,
            phase="OPEN_FREE", current_regime="STAIRS",
            entry_price=170.0, stop_current=165.0,
            target_r1=180.0, target_r2=190.0,
            qty_initial=8, qty_remaining=8,
            pnl_r=0.2, pnl_eur=20.0, risk_budget_eur=100.0,
            fx_rate_used=1.1,
            last_update_at=base + timedelta(days=5),
            exit_reason=None,
        ),
    ]
    for t in trades:
        store.upsert_trade_state(t)

    # events_ledger : 6 SIGNAL_DETECTED + 2 ORDER_FILLED.
    events = [
        # SIGNAL_DETECTED — recent (within today-1d window for KPI #4
        # depending on test base_dt vs _today_us_market).
        EventRecord(
            event_id="evt-sig-1",
            timestamp=base + timedelta(days=4, hours=2),
            run_id="run-d02", trade_id="t-w03-NVDA",
            event_type="SIGNAL_DETECTED",
            payload={"ticker": "NVDA", "kind": "B3"},
        ),
        EventRecord(
            event_id="evt-sig-2",
            timestamp=base + timedelta(days=5, hours=2),
            run_id="run-d03", trade_id="t-w05-AMD",
            event_type="SIGNAL_DETECTED",
            payload={"ticker": "AMD", "kind": "B3"},
        ),
        EventRecord(
            event_id="evt-fill-1",
            timestamp=base + timedelta(days=3),
            run_id="run-d02", trade_id="t-w03-NVDA",
            event_type="ORDER_FILLED", payload={"qty": 2},
        ),
        EventRecord(
            event_id="evt-fill-2",
            timestamp=base + timedelta(days=4),
            run_id="run-d02", trade_id="t-w04-GOOGL",
            event_type="ORDER_FILLED", payload={"qty": 12},
        ),
        EventRecord(
            event_id="evt-phase-1",
            timestamp=base + timedelta(days=4, hours=4),
            run_id="run-d02", trade_id="t-w04-GOOGL",
            event_type="PHASE_TRANSITION",
            payload={"from": "OPEN_HALF_BE", "to": "TRAILING"},
        ),
        EventRecord(
            event_id="evt-run-1",
            timestamp=base + timedelta(days=5),
            run_id="run-d03", trade_id=None,
            event_type="RUN_STARTED", payload={"cycle": "DAILY"},
        ),
    ]
    for ev in events:
        store.append_event(ev)

    # kill_switches_log : 2 unresolved + 1 resolved.
    triggers = [
        KillSwitchTrigger(
            trigger_id="kill-w01", triggered_at=base,
            switch_name="MACRO_STALE", severity="HIGH",
            reason="macro 70 days stale",
            resolved_at=None, resolution_note=None,
        ),
        KillSwitchTrigger(
            trigger_id="kill-w02",
            triggered_at=base + timedelta(days=1),
            switch_name="EARNINGS_GAP", severity="CRITICAL",
            reason="earnings overlap +1d",
            resolved_at=base + timedelta(days=1, hours=2),
            resolution_note="ack manual",
        ),
        KillSwitchTrigger(
            trigger_id="kill-w03",
            triggered_at=base + timedelta(days=2),
            switch_name="BROKER_DISCONNECT", severity="WARN",
            reason="ib gateway lost",
            resolved_at=None, resolution_note=None,
        ),
    ]
    for t in triggers:
        store.record_kill_trigger(t)

    return store


__all__ = [
    "make_dashboard_config",
    "make_full_seeded_persistence",
    "make_persistence",
    "make_seeded_persistence",
]
