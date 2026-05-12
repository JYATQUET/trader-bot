"""Broker layer — Phase 4 IBKR paper trader.

Module 15 (``ib_paper.py``): primitives client (connect, place_order,
get_positions, ...). Module 16 (``orders.py``): business logic
conversion ``PendingOrder → IBBracketRequest`` (stateless pure
compute, no I/O sortant). Module 17 (``scheduler/jobs.py``):
apscheduler cron jobs (futur). Module 19 (``pipeline/live.py``) :
orchestrateur final qui appelle module 16 → module 15 → module 18.

Per ``docs/briefs/brief_broker_ib_paper_v1_0.md`` v1.0 + Strategist
lock v1.1 L1+L2 (module 15) + brief_broker_orders_v1_0.md v1.0
(module 16).
"""

from __future__ import annotations

from trader_bot.broker.ib_paper import (
    IBAccountSummary,
    IBConnectionError,
    IBLike,
    IBPaperClient,
    IBPaperConfig,
    IBPlacementResult,
    IBPositionSnapshot,
    OperatingMode,
    OrderStatus,
)
from trader_bot.broker.orders import (
    ENTRY_PIVOT_OFFSET_EPS,
    OCA_TYPE_CANCEL_WITH_BLOCK,
    IBBracketRequest,
    OrderBuildError,
    OrderLeg,
    OrderLegKind,
    adjusted_to_raw_price,
    build_ib_bracket,
    compute_quantity_for_budget,
)

__all__ = [
    "ENTRY_PIVOT_OFFSET_EPS",
    "OCA_TYPE_CANCEL_WITH_BLOCK",
    "IBAccountSummary",
    "IBBracketRequest",
    "IBConnectionError",
    "IBLike",
    "IBPaperClient",
    "IBPaperConfig",
    "IBPlacementResult",
    "IBPositionSnapshot",
    "OperatingMode",
    "OrderBuildError",
    "OrderLeg",
    "OrderLegKind",
    "OrderStatus",
    "adjusted_to_raw_price",
    "build_ib_bracket",
    "compute_quantity_for_budget",
]
