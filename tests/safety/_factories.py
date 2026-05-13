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
    "MockEmailBackend",
    "MockSlackBackend",
    "MockTelegramBackend",
    "deterministic_trigger_id_factory",
    "fixed_now",
    "make_alerts_config",
    "make_evaluator",
    "make_expiring_soon_macro",
    "make_fresh_macro",
    "make_kill_switch_trigger",
    "make_missing_macro",
    "make_stale_macro",
]


# ---------------------------------------------------------------------------
# Module 22 alerts factories.
# ---------------------------------------------------------------------------
from dataclasses import dataclass, field  # noqa: E402

from trader_bot.safety.alerts import AlertChannel, AlertsConfig  # noqa: E402
from trader_bot.state.persistence import KillSeverity, KillSwitchTrigger  # noqa: E402


def make_alerts_config(
    *,
    warn: tuple[AlertChannel, ...] = (),
    high: tuple[AlertChannel, ...] = ("EMAIL",),
    critical: tuple[AlertChannel, ...] = ("EMAIL", "SLACK", "TELEGRAM"),
    overrides: dict[str, tuple[AlertChannel, ...]] | None = None,
) -> AlertsConfig:
    return AlertsConfig(
        warn_channels=warn,
        high_channels=high,
        critical_channels=critical,
        per_switch_overrides=overrides or {},
    )


def make_kill_switch_trigger(
    *,
    trigger_id: str = "trigger-1",
    switch_name: str = "MACRO_STALE",
    severity: KillSeverity = "CRITICAL",
    reason: str = "Macro calendar STALE 5 days past expiry",
) -> KillSwitchTrigger:
    return KillSwitchTrigger(
        trigger_id=trigger_id,
        triggered_at=fixed_now(),
        switch_name=switch_name,
        severity=severity,
        reason=reason,
        resolved_at=None,
        resolution_note=None,
    )


@dataclass(slots=True)
class _MockBackendBase:
    """Base mock backend recording send() calls and optionally raising."""

    channel: AlertChannel = "EMAIL"  # overridden in subclasses
    raise_on_send: Exception | None = None
    sends: list[tuple[str, str, KillSwitchTrigger]] = field(default_factory=list)

    def send(
        self,
        *,
        title: str,
        body: str,
        trigger: KillSwitchTrigger,
    ) -> None:
        if self.raise_on_send is not None:
            raise self.raise_on_send
        self.sends.append((title, body, trigger))


@dataclass(slots=True)
class MockEmailBackend(_MockBackendBase):
    channel: AlertChannel = "EMAIL"


@dataclass(slots=True)
class MockSlackBackend(_MockBackendBase):
    channel: AlertChannel = "SLACK"


@dataclass(slots=True)
class MockTelegramBackend(_MockBackendBase):
    channel: AlertChannel = "TELEGRAM"
