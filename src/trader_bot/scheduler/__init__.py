"""Scheduler layer — Phase 4 module 17.

Façade :mod:`apscheduler` pour orchestrer le triggering temporel des
jobs Phase 4 (weekly signal eval vendredi 22h Brussels + daily exec
mon-fri 15h30 Brussels). Pas de business logic ici — module 19
``pipeline/live.py`` fournira les callbacks.

Per ``docs/briefs/brief_scheduler_jobs_v1_0.md`` v1.0 + 2 implementation
notes Strategist acquittées (namespace discipline JobEvent + mapping
MISSED côté caller module 19).
"""

from __future__ import annotations

from trader_bot.scheduler.jobs import (
    JobEvent,
    JobEventKind,
    JobName,
    JobScheduler,
    JobSchedulerConfig,
    OperatingMode,
    SchedulerError,
)

__all__ = [
    "JobEvent",
    "JobEventKind",
    "JobName",
    "JobScheduler",
    "JobSchedulerConfig",
    "OperatingMode",
    "SchedulerError",
]
