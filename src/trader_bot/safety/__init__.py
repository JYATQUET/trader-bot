"""Safety layer — Phase 5 modules 21 + 22.

Module 21 : kill switches automated (CE FICHIER + ``kill_switches.py``).
Module 22 (next brief) : alerts routing (Email / Slack / Telegram).

Per ``docs/briefs/brief_kill_switches_v1_0.md`` v1.0 + 10 KS-Q AGREE
strict + 2 écarts mineurs §6 acquittés (KillSwitchTrigger 7 fields +
OperatingMode Literal 4 valeurs local superset — IDEA-027 P3 Phase 6+
centralisation utils/types.py).
"""

from __future__ import annotations

from trader_bot.safety.kill_switches import (
    KillSwitchConfig,
    KillSwitchEvaluator,
    OperatingMode,
    SwitchName,
    evaluate_kill_switches,
)

__all__ = [
    "KillSwitchConfig",
    "KillSwitchEvaluator",
    "OperatingMode",
    "SwitchName",
    "evaluate_kill_switches",
]
