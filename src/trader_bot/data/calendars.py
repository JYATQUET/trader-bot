"""Macro / earnings calendars used by FILTER D.

Phase 1 ships only the **macro calendar** loader (FOMC, NFP, US elections),
together with a **freshness check** that flags upcoming staleness.

Single source of truth (architectural invariant)
-----------------------------------------------
The status / freshness flags exposed by :class:`MacroFreshnessReport`
are computed **exactly once per evaluation cycle** by
:func:`check_macro_freshness` in this module.

Downstream consumers — currently `strategy.filters` (FILTER D6) and
later `safety.kill_switches` (Phase 5) — **must not** recompute
freshness. They take a :class:`MacroFreshnessReport` as input and act
on its fields (``status``, ``must_block_in_pilot``,
``expires_at_imminent``). Re-computing would introduce drift between
the agent's pipeline view and the alerting / safety view. Tests assert
the contract by injecting a single report instance into both layers.

Policy (locked decision Q3 + Phase 2 clarifications)
----------------------------------------------------
The calendar YAML is **maintained manually by the owner** (re-run
``scripts/refresh_macro_calendar.py`` annually). This module's job is to
load it and report a structured freshness status; routing to logs vs
alerts vs kill switches is the caller's responsibility.

Status values returned by :func:`check_macro_freshness`:

* ``MISSING`` — file not found or empty.
* ``STALE``  — every event listed is in the past (``latest_event < today``).
* ``EXPIRING_SOON`` — the latest event is within ``warn_days`` of today.
* ``FRESH``  — at least ``warn_days`` of runway.

A second flag, ``expires_at_imminent``, is set independently when
``snapshot.expires_at - today < 60`` days, regardless of status.

Mode-routing convention (to be enforced by callers in later phases)
-------------------------------------------------------------------
* ``BACKTEST`` / ``PAPER_TRADING``: any non-FRESH status → WARN log
  (FAIL-OPEN — does not block trades).
* ``PAPER_TRADING+``: any non-FRESH status → HIGH alert (Phase 5 wiring).
* ``PILOT`` / ``AUTONOMOUS``: ``STALE`` or ``MISSING`` → **KILL switch**
  at startup. ``EXPIRING_SOON`` → HIGH alert.

Earnings calendar uses a different policy (FAIL-CLOSED) and lives in a
later module.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Literal

import yaml

from trader_bot.utils.logging import logger

WARN_DAYS_BEFORE_EMPTY: int = 60
EXPIRES_WARN_DAYS: int = 60

FreshnessStatus = Literal["FRESH", "EXPIRING_SOON", "STALE", "MISSING"]


@dataclass(frozen=True, slots=True)
class MacroCalendar:
    """Loaded macro calendar (UTC instants for FOMC/NFP, dates for elections)."""

    fomc: tuple[datetime, ...]
    nfp: tuple[datetime, ...]
    elections: tuple[date, ...]
    snapshot: dict[str, object] = field(default_factory=dict)

    def latest_event_date(self) -> date | None:
        """Return the latest event date across all categories (UTC)."""
        candidates: list[date] = []
        for ts in self.fomc:
            candidates.append(ts.date())
        for ts in self.nfp:
            candidates.append(ts.date())
        candidates.extend(self.elections)
        return max(candidates) if candidates else None

    def expires_at(self) -> date | None:
        """Return ``snapshot.expires_at`` parsed to a date, if present."""
        raw = self.snapshot.get("expires_at")
        if not raw:
            return None
        try:
            return _parse_iso_datetime(str(raw)).date()
        except ValueError:
            try:
                return date.fromisoformat(str(raw).strip())
            except ValueError:
                return None


@dataclass(frozen=True, slots=True)
class MacroFreshnessReport:
    """Outcome of :func:`check_macro_freshness`."""

    status: FreshnessStatus
    days_until_empty: int | None
    latest_event: date | None
    expires_at_imminent: bool
    expires_at: date | None
    message: str

    @property
    def needs_attention(self) -> bool:
        return self.status != "FRESH" or self.expires_at_imminent

    @property
    def must_block_in_pilot(self) -> bool:
        """True if the status would warrant a KILL switch in PILOT/AUTONOMOUS."""
        return self.status in {"STALE", "MISSING"}


# ---------------------------------------------------------------------------
# loader
# ---------------------------------------------------------------------------
def load_macro_calendar(path: str | Path) -> MacroCalendar | None:
    """Load a macro calendar YAML file.

    Args:
        path: Path to ``configs/macro_calendar.yaml``.

    Returns:
        :class:`MacroCalendar`, or ``None`` if the file does not exist
        (the caller should treat this as ``status = MISSING``).
    """
    p = Path(path)
    if not p.is_file():
        logger.warning("macro calendar file not found: {}", p)
        return None

    payload = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    return MacroCalendar(
        fomc=tuple(_parse_iso_datetimes(payload.get("fomc") or [])),
        nfp=tuple(_parse_iso_datetimes(payload.get("nfp") or [])),
        elections=tuple(_parse_iso_dates(payload.get("elections") or [])),
        snapshot=dict(payload.get("snapshot") or {}),
    )


# ---------------------------------------------------------------------------
# freshness check
# ---------------------------------------------------------------------------
def check_macro_freshness(
    calendar: MacroCalendar | None,
    today: date | None = None,
    warn_days: int = WARN_DAYS_BEFORE_EMPTY,
    expires_warn_days: int = EXPIRES_WARN_DAYS,
) -> MacroFreshnessReport:
    """Return a structured freshness report for ``calendar``.

    Args:
        calendar: Loaded calendar, or ``None`` if the file was missing.
        today: Reference date. Defaults to UTC today.
        warn_days: Trigger ``EXPIRING_SOON`` when the latest event is
            less than this many days away. Default 60.
        expires_warn_days: Trigger the ``expires_at_imminent`` flag when
            ``snapshot.expires_at`` is less than this many days away.
            Default 60.

    Returns:
        :class:`MacroFreshnessReport`. See module docstring for the
        mode-routing convention callers must apply.
    """
    ref = today or datetime.now(UTC).date()

    if calendar is None:
        msg = "macro calendar file is missing"
        logger.warning(msg)
        return MacroFreshnessReport(
            status="MISSING",
            days_until_empty=None,
            latest_event=None,
            expires_at_imminent=False,
            expires_at=None,
            message=msg,
        )

    expires_at = calendar.expires_at()
    expires_imminent = (
        expires_at is not None and (expires_at - ref).days < expires_warn_days
    )
    if expires_imminent:
        logger.warning(
            "macro calendar snapshot expires soon: expires_at={} ({} days ahead)",
            expires_at.isoformat(),
            (expires_at - ref).days,
        )

    latest = calendar.latest_event_date()
    if latest is None:
        msg = "macro calendar is empty"
        logger.warning(msg)
        return MacroFreshnessReport(
            status="MISSING",
            days_until_empty=None,
            latest_event=None,
            expires_at_imminent=expires_imminent,
            expires_at=expires_at,
            message=msg,
        )

    days = (latest - ref).days
    if days < 0:
        msg = (
            f"macro calendar is STALE: latest event = {latest.isoformat()}, "
            f"{abs(days)} day(s) in the past."
        )
        logger.warning(msg)
        return MacroFreshnessReport(
            status="STALE",
            days_until_empty=days,
            latest_event=latest,
            expires_at_imminent=expires_imminent,
            expires_at=expires_at,
            message=msg,
        )
    if days < warn_days:
        msg = (
            f"macro calendar nearly empty: latest event = {latest.isoformat()}, "
            f"{days} day(s) ahead (threshold = {warn_days})."
        )
        logger.warning(msg)
        return MacroFreshnessReport(
            status="EXPIRING_SOON",
            days_until_empty=days,
            latest_event=latest,
            expires_at_imminent=expires_imminent,
            expires_at=expires_at,
            message=msg,
        )

    return MacroFreshnessReport(
        status="FRESH",
        days_until_empty=days,
        latest_event=latest,
        expires_at_imminent=expires_imminent,
        expires_at=expires_at,
        message=f"OK — {days} days of runway",
    )


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _parse_iso_datetimes(values: list[str]) -> list[datetime]:
    return [_parse_iso_datetime(str(v)) for v in values]


def _parse_iso_datetime(value: str) -> datetime:
    s = value.strip().replace("Z", "+00:00")
    return datetime.fromisoformat(s)


def _parse_iso_dates(values: list[str]) -> list[date]:
    return [date.fromisoformat(str(v).strip()) for v in values]


__all__ = [
    "EXPIRES_WARN_DAYS",
    "WARN_DAYS_BEFORE_EMPTY",
    "MacroCalendar",
    "MacroFreshnessReport",
    "check_macro_freshness",
    "load_macro_calendar",
]


# Re-exported to silence unused-import warnings if a future refactor needs it.
_ = timedelta
