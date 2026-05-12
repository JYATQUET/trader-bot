"""State persistence layer — Phase 4 module 18.

SQLite-backed audit + state recovery façade for the paper trader. Per
``docs/briefs/brief_state_persistence_v1_0.md`` v1.0 + Strategist lock
v1.1 §6.1 (L1-L4).
"""

from __future__ import annotations

from trader_bot.state.persistence import (
    EVENT_TYPES,
    EXIT_REASON_VALUES,
    ORDER_STATUS_VALUES,
    PHASE_VALUES,
    REGIME_VALUES,
    EventRecord,
    KillSeverity,
    KillSwitchTrigger,
    LifecycleCycleType,
    OperatingMode,
    OrderLedgerEntry,
    OrderLedgerType,
    OrderSide,
    PersistenceError,
    PersistenceStore,
    RunRecord,
    RunStatus,
    TradeStateSnapshot,
)

__all__ = [
    "EVENT_TYPES",
    "EXIT_REASON_VALUES",
    "ORDER_STATUS_VALUES",
    "PHASE_VALUES",
    "REGIME_VALUES",
    "EventRecord",
    "KillSeverity",
    "KillSwitchTrigger",
    "LifecycleCycleType",
    "OperatingMode",
    "OrderLedgerEntry",
    "OrderLedgerType",
    "OrderSide",
    "PersistenceError",
    "PersistenceStore",
    "RunRecord",
    "RunStatus",
    "TradeStateSnapshot",
]
