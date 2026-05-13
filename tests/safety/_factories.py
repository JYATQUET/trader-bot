"""Test factories for module 21 safety tests.

Per engagement #1 (symbolique) — MockEvaluator + MacroFreshnessReport
builders (FRESH / EXPIRING_SOON / STALE / MISSING) + deterministic
trigger_id factory.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from itertools import count

from trader_bot.data.calendars import MacroFreshnessReport
from trader_bot.safety.kill_switches import (
    KillSwitchConfig,
    KillSwitchEvaluator,
    OperatingMode,
)


def make_evaluator(
    *,
    operating_mode: OperatingMode = "PAPER_TRADING",
    config: KillSwitchConfig | None = None,
) -> KillSwitchEvaluator:
    return KillSwitchEvaluator(
        config=config or KillSwitchConfig(),
        operating_mode=operating_mode,
    )


def make_fresh_macro() -> MacroFreshnessReport:
    return MacroFreshnessReport(
        status="FRESH",
        days_until_empty=180,
        latest_event=date(2026, 9, 1),
        expires_at_imminent=False,
        expires_at=date(2026, 11, 9),
        message="FRESH 180 days remaining",
    )


def make_expiring_soon_macro() -> MacroFreshnessReport:
    return MacroFreshnessReport(
        status="EXPIRING_SOON",
        days_until_empty=45,
        latest_event=date(2026, 6, 1),
        expires_at_imminent=True,
        expires_at=date(2026, 6, 28),
        message="EXPIRING_SOON < 60 days",
    )


def make_stale_macro() -> MacroFreshnessReport:
    return MacroFreshnessReport(
        status="STALE",
        days_until_empty=-5,
        latest_event=date(2026, 5, 1),
        expires_at_imminent=True,
        expires_at=date(2026, 5, 8),
        message="STALE 5 days past expiry",
    )


def make_missing_macro() -> MacroFreshnessReport:
    return MacroFreshnessReport(
        status="MISSING",
        days_until_empty=None,
        latest_event=None,
        expires_at_imminent=True,
        expires_at=None,
        message="macro calendar file missing",
    )


def deterministic_trigger_id_factory() -> object:
    """Return a callable producing 'trigger-1', 'trigger-2', ..."""
    counter = count(1)

    def _next() -> str:
        return f"trigger-{next(counter)}"

    return _next


def fixed_now() -> datetime:
    return datetime(2026, 5, 13, 14, 30, 0, tzinfo=UTC)


__all__ = [
    "deterministic_trigger_id_factory",
    "fixed_now",
    "make_evaluator",
    "make_expiring_soon_macro",
    "make_fresh_macro",
    "make_missing_macro",
    "make_stale_macro",
]
