"""Type aliases for the ``state`` package — Phase 6+ module 28.

Per IDEA-027 P2 (Phase 6+) — this module hosts the single source of
truth for :data:`OperatingMode` (formerly declared as a 2-value
``Literal`` local to several modules and a 4-value ``Literal`` in
``safety/kill_switches.py``). Promoting it to a central
:class:`TypeAlias` removes drift risk and makes refusal-set
membership semantics explicit via the four frozensets defined below.

Strategist mini-directives Round 3 :

* **R3-D1** — Scope extended to **7 modules** (brief §4.2 listed 5 ;
  ``scheduler/jobs.py`` and ``pipeline/live.py`` were also using a
  local 2-value Literal and have been migrated).
* **R3-D2** — ``dashboard.app`` keeps a ``DashboardOperatingMode``
  backward-compat alias pointing at :data:`OperatingMode` so
  pre-DEC-029 callers still import the legacy name.

This module has **no runtime dependencies** other than :mod:`typing`,
which keeps it leaf-importable from every other package.
"""

from __future__ import annotations

from typing import Literal, TypeAlias, get_args

#: Operating mode of the bot. Strict 4-valeurs Literal.
OperatingMode: TypeAlias = Literal[
    "PAPER_TRADING",
    "BACKTEST",
    "PILOT",
    "AUTONOMOUS",
]

#: All four valid operating modes (introspected from
#: :data:`OperatingMode` via :func:`typing.get_args`).
OPERATING_MODES: frozenset[OperatingMode] = frozenset(get_args(OperatingMode))

#: Modes refused by :class:`trader_bot.state.persistence.PersistenceStore`
#: at construction time (DEC-017 PR1 — paper-trading or backtest only).
OPERATING_MODES_REFUSED_BY_PERSISTENCE: frozenset[OperatingMode] = frozenset(
    ("PILOT", "AUTONOMOUS"),
)

#: Modes refused by :func:`trader_bot.dashboard.create_app` (DEC-024
#: DA-Q7 — same charter as PersistenceStore: PAPER + BACKTEST only).
OPERATING_MODES_REFUSED_BY_DASHBOARD: frozenset[OperatingMode] = frozenset(
    ("PILOT", "AUTONOMOUS"),
)

#: Modes refused by :class:`trader_bot.broker.ib_paper.IBPaperBroker`
#: (DEC-016 GF-2 — paper trading exclusivement, BACKTEST aussi refusé
#: car le broker ne doit pas être instancié hors mode PAPER_TRADING).
OPERATING_MODES_REFUSED_BY_BROKER: frozenset[OperatingMode] = frozenset(
    ("BACKTEST", "PILOT", "AUTONOMOUS"),
)


__all__ = [
    "OPERATING_MODES",
    "OPERATING_MODES_REFUSED_BY_BROKER",
    "OPERATING_MODES_REFUSED_BY_DASHBOARD",
    "OPERATING_MODES_REFUSED_BY_PERSISTENCE",
    "OperatingMode",
]
