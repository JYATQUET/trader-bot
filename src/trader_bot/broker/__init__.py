"""Broker layer — Phase 4 IBKR paper trader.

Module 15 (``ib_paper.py``): primitives client (connect, place_order,
get_positions, ...). Module 16 (``orders.py``, next brief): business
logic conversion ``StrategyOrder → IB Order``. Module 17
(``scheduler/jobs.py``): apscheduler cron jobs orchestrating broker
calls.

Per ``docs/briefs/brief_broker_ib_paper_v1_0.md`` v1.0 + Strategist
lock v1.1 L1+L2.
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

__all__ = [
    "IBAccountSummary",
    "IBConnectionError",
    "IBLike",
    "IBPaperClient",
    "IBPaperConfig",
    "IBPlacementResult",
    "IBPositionSnapshot",
    "OperatingMode",
    "OrderStatus",
]
