"""State persistence layer — Phase 4 module 18 + Phase 6+ module 27/28.

SQLite-backed audit + state recovery façade for the paper trader. Per
``docs/briefs/brief_state_persistence_v1_0.md`` v1.0 + Strategist lock
v1.1 §6.1 (L1-L4) + Phase 6+ lock v2.0 DEC-028 (thread-safety) +
Phase 6+ DEC-029 (OperatingMode central :mod:`trader_bot.state.types`).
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
    OrderLedgerEntry,
    OrderLedgerType,
    OrderSide,
    PersistenceError,
    PersistenceStore,
    RunRecord,
    RunStatus,
    TradeStateSnapshot,
)
from trader_bot.state.types import (
    OPERATING_MODES,
    OPERATING_MODES_REFUSED_BY_BROKER,
    OPERATING_MODES_REFUSED_BY_DASHBOARD,
    OPERATING_MODES_REFUSED_BY_PERSISTENCE,
    OperatingMode,
)

__all__ = [
    "EVENT_TYPES",
    "EXIT_REASON_VALUES",
    "OPERATING_MODES",
    "OPERATING_MODES_REFUSED_BY_BROKER",
    "OPERATING_MODES_REFUSED_BY_DASHBOARD",
    "OPERATING_MODES_REFUSED_BY_PERSISTENCE",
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
