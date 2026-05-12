"""Test factories for module 18 state persistence tests.

Per engagement #1 (symbolique) — cohérent pattern factories
``tests/broker/_factories.py`` DEC-016 + ``tests/reporting/_factories.py``
DEC-014/015. Builders pour ``RunRecord`` / ``TradeStateSnapshot`` /
``OrderLedgerEntry`` / ``EventRecord`` / ``KillSwitchTrigger`` avec
défauts réalistes.
"""

from __future__ import annotations

from datetime import UTC, datetime

from trader_bot.state import (
    EventRecord,
    KillSwitchTrigger,
    OrderLedgerEntry,
    RunRecord,
    TradeStateSnapshot,
)


def _now() -> datetime:
    return datetime(2026, 5, 12, 14, 30, 0, tzinfo=UTC)


def make_run(
    *,
    run_id: str = "run-1",
    cycle_type: str = "WEEKLY",
    status: str = "IN_PROGRESS",
    n_signals_eval: int = 0,
    n_orders_placed: int = 0,
    completed_at: datetime | None = None,
    error_msg: str | None = None,
) -> RunRecord:
    return RunRecord(
        run_id=run_id, started_at=_now(),
        completed_at=completed_at,
        cycle_type=cycle_type,  # type: ignore[arg-type]
        config_hash="a" * 64, universe_size=20,
        n_signals_eval=n_signals_eval,
        n_orders_placed=n_orders_placed,
        status=status,  # type: ignore[arg-type]
        error_msg=error_msg,
    )


def make_trade_state(
    *,
    trade_id: str = "trade-1",
    ticker: str = "AAPL",
    phase: str = "OPEN_RISK",
    current_regime: str | None = None,
    exit_reason: str | None = None,
    entry_date: str | None = "2026-05-12",
    exit_date: str | None = None,
    pnl_r: float = 0.0,
    pnl_eur: float = 0.0,
) -> TradeStateSnapshot:
    return TradeStateSnapshot(
        trade_id=trade_id, ticker=ticker,
        signal_date="2026-05-09",
        breakout_date="2026-05-09",
        entry_date=entry_date,
        exit_date=exit_date,
        phase=phase,
        current_regime=current_regime,
        entry_price=100.0, stop_current=95.0,
        target_r1=105.0, target_r2=110.0,
        qty_initial=10, qty_remaining=10,
        pnl_r=pnl_r, pnl_eur=pnl_eur,
        risk_budget_eur=100.0, fx_rate_used=1.1,
        last_update_at=_now(),
        exit_reason=exit_reason,
    )


def make_order(
    *,
    client_order_id: str = "coid-1",
    trade_id: str = "trade-1",
    status: str = "SUBMITTED",
    ib_order_id: int | None = 1001,
    order_type: str = "LMT_ENTRY",
    side: str = "BUY",
    filled_quantity: int = 0,
    avg_fill_price: float | None = None,
    reject_reason: str | None = None,
) -> OrderLedgerEntry:
    return OrderLedgerEntry(
        client_order_id=client_order_id,
        trade_id=trade_id,
        ib_order_id=ib_order_id,
        ticker="AAPL",
        order_type=order_type,  # type: ignore[arg-type]
        side=side,  # type: ignore[arg-type]
        quantity=10,
        limit_price=100.0,
        stop_price=None,
        status=status,
        avg_fill_price=avg_fill_price,
        filled_quantity=filled_quantity,
        submitted_at=_now(),
        last_update_at=_now(),
        reject_reason=reject_reason,
    )


def make_event(
    *,
    event_id: str = "evt-1",
    event_type: str = "SIGNAL_DETECTED",
    run_id: str | None = "run-1",
    trade_id: str | None = "trade-1",
    payload: dict | None = None,
) -> EventRecord:
    return EventRecord(
        event_id=event_id, timestamp=_now(),
        run_id=run_id, trade_id=trade_id,
        event_type=event_type,
        payload=payload or {"ticker": "AAPL"},
    )


def make_kill_trigger(
    *,
    trigger_id: str = "kill-1",
    switch_name: str = "MACRO_STALE",
    severity: str = "HIGH",
    reason: str = "macro calendar 90 days stale",
    resolved_at: datetime | None = None,
    resolution_note: str | None = None,
) -> KillSwitchTrigger:
    return KillSwitchTrigger(
        trigger_id=trigger_id, triggered_at=_now(),
        switch_name=switch_name,
        severity=severity,  # type: ignore[arg-type]
        reason=reason,
        resolved_at=resolved_at,
        resolution_note=resolution_note,
    )
