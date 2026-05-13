"""Safety layer — Phase 5 modules 21 + 22.

Module 21 : kill switches automated (``kill_switches.py``).
Module 22 : alerts routing (``alerts.py``) — Email / Slack / Telegram
via stdlib backends + ENV vars credentials.

Per ``docs/briefs/brief_kill_switches_v1_0.md`` v1.0 + 10 KS-Q AGREE
(DEC-022) + ``docs/briefs/brief_alerts_v1_0.md`` v1.0 + 10 AL-Q AGREE.
"""

from __future__ import annotations

from trader_bot.safety.alerts import (
    AlertBackend,
    AlertChannel,
    AlertOutcome,
    AlertsConfig,
    EmailBackend,
    SlackBackend,
    TelegramBackend,
    build_default_backends,
    route_alert,
)
from trader_bot.safety.kill_switches import (
    KillSwitchConfig,
    KillSwitchEvaluator,
    OperatingMode,
    SwitchName,
    evaluate_kill_switches,
)

__all__ = [
    "AlertBackend",
    "AlertChannel",
    "AlertOutcome",
    "AlertsConfig",
    "EmailBackend",
    "KillSwitchConfig",
    "KillSwitchEvaluator",
    "OperatingMode",
    "SlackBackend",
    "SwitchName",
    "TelegramBackend",
    "build_default_backends",
    "evaluate_kill_switches",
    "route_alert",
]
