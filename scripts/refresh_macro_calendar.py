"""Refresh ``configs/macro_calendar.yaml``.

Sources:
    * **FOMC** — best-effort scrape of
      https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm,
      with a hand-curated fallback per year (`_FOMC_FALLBACK`). The
      fallback is the trustworthy source and must be kept in sync with
      the Fed's announcements when new years are added.
    * **NFP** — computed deterministically: first Friday of each month at
      8:30 AM Eastern (DST-aware), shifted by one business day when the
      first Friday falls on a US federal holiday.
    * **US elections** — hand-curated (rare events).

Annual maintenance (every Q1):
    1. Visit https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm
       and verify the next year is published.
    2. Update ``_FOMC_FALLBACK`` below to include the new year.
    3. Run::

           python scripts/refresh_macro_calendar.py --years 2026,2027

    4. Commit the resulting ``configs/macro_calendar.yaml`` diff.

Usage::

    python scripts/refresh_macro_calendar.py [--years 2026,2027] [--output PATH]
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
import yaml
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from trader_bot.utils.logging import configure_logging, logger  # noqa: E402

ET = ZoneInfo("America/New_York")
USER_AGENT = (
    "trader-bot/0.1.0 (refresh_macro_calendar; contact: tanvide@gmail.com)"
)
FED_FOMC_URL = "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"

DEFAULT_OUTPUT = ROOT / "configs" / "macro_calendar.yaml"
DEFAULT_YEARS = (2026, 2027)
SNAPSHOT_TTL_DAYS = 365  # Q1 expires_at = fetched_at + 12 months

# US federal holidays observed by the BLS (where NFP releases). Only the
# subset that may collide with first-Friday-of-the-month NFP releases is
# strictly required, but the full list is kept here for clarity.
US_FEDERAL_HOLIDAYS_2026: frozenset[date] = frozenset(
    {
        date(2026, 1, 1),    # New Year's Day
        date(2026, 1, 19),   # MLK Day
        date(2026, 2, 16),   # Presidents Day
        date(2026, 5, 25),   # Memorial Day
        date(2026, 6, 19),   # Juneteenth
        date(2026, 7, 3),    # Independence Day observed (Jul 4 = Saturday)
        date(2026, 9, 7),    # Labor Day
        date(2026, 10, 12),  # Columbus Day
        date(2026, 11, 11),  # Veterans Day
        date(2026, 11, 26),  # Thanksgiving
        date(2026, 12, 25),  # Christmas
    }
)
US_FEDERAL_HOLIDAYS_2027: frozenset[date] = frozenset(
    {
        date(2027, 1, 1),    # New Year's Day (Friday — collides with NFP)
        date(2027, 1, 18),
        date(2027, 2, 15),
        date(2027, 5, 31),
        date(2027, 6, 18),   # Juneteenth observed (Jun 19 = Saturday)
        date(2027, 7, 5),    # Independence Day observed (Jul 4 = Sunday)
        date(2027, 9, 6),
        date(2027, 10, 11),
        date(2027, 11, 11),
        date(2027, 11, 25),
        date(2027, 12, 24),  # Christmas observed (Dec 25 = Saturday)
    }
)
HOLIDAY_SETS_BY_YEAR: dict[int, frozenset[date]] = {
    2026: US_FEDERAL_HOLIDAYS_2026,
    2027: US_FEDERAL_HOLIDAYS_2027,
}

# Hand-curated FOMC meeting dates (the SECOND day of each two-day meeting,
# when the policy statement is released at 14:00 ET). Source:
#   https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm
# Update annually as new years are announced.
_FOMC_FALLBACK: dict[int, list[date]] = {
    2026: [
        date(2026, 1, 28),
        date(2026, 3, 18),
        date(2026, 4, 29),
        date(2026, 6, 17),
        date(2026, 7, 29),
        date(2026, 9, 16),
        date(2026, 10, 28),
        date(2026, 12, 9),
    ],
    # 2027: TENTATIVE — Fed publishes the schedule mid-2026; verify and
    # replace with official dates when announced.
    2027: [
        date(2027, 1, 27),
        date(2027, 3, 17),
        date(2027, 4, 28),
        date(2027, 6, 16),
        date(2027, 7, 28),
        date(2027, 9, 15),
        date(2027, 10, 27),
        date(2027, 12, 8),
    ],
}

# US presidential & midterm elections (date only — events not tied to a
# market session, but useful for FILTER D6 buffers).
_ELECTIONS: tuple[date, ...] = (
    date(2026, 11, 3),   # midterm
    date(2028, 11, 7),   # presidential
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _et_to_utc(d: date, hour: int, minute: int) -> datetime:
    """Convert (calendar date, ET hour:minute) to a tz-aware UTC datetime."""
    et_dt = datetime.combine(d, time(hour=hour, minute=minute), tzinfo=ET)
    return et_dt.astimezone(UTC)


def _format_utc(dt: datetime) -> str:
    """Render a UTC datetime as ``YYYY-MM-DDTHH:MM:SSZ``."""
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _first_friday(year: int, month: int) -> date:
    """Return the first Friday of (year, month)."""
    d = date(year, month, 1)
    offset = (4 - d.weekday()) % 7  # Friday = weekday 4
    return d + timedelta(days=offset)


def _shift_if_holiday(d: date, holidays: frozenset[date]) -> date:
    """If ``d`` is a US federal holiday, push to the next non-holiday weekday.

    BLS occasionally releases NFP on the prior Thursday when Friday is a
    holiday, but this is inconsistent year to year. We shift forward
    (Monday) for predictability — the FILTER D6 buffer is ±24 h, so a
    one-business-day approximation is fine.
    """
    if d not in holidays:
        return d
    cursor = d + timedelta(days=1)
    while cursor.weekday() >= 5 or cursor in holidays:
        cursor += timedelta(days=1)
    return cursor


# ---------------------------------------------------------------------------
# NFP: deterministic first-Friday rule
# ---------------------------------------------------------------------------
def compute_nfp_dates(year: int) -> list[datetime]:
    """Return the 12 NFP release datetimes (UTC, DST-aware) for ``year``."""
    holidays = HOLIDAY_SETS_BY_YEAR.get(year, frozenset())
    out: list[datetime] = []
    for month in range(1, 13):
        d = _shift_if_holiday(_first_friday(year, month), holidays)
        out.append(_et_to_utc(d, hour=8, minute=30))
    return out


# ---------------------------------------------------------------------------
# FOMC: scrape with hand-curated fallback
# ---------------------------------------------------------------------------
def fetch_fomc_dates(year: int) -> list[datetime]:
    """Return release datetimes (UTC) for the year's FOMC meetings.

    Tries the Fed website first; on any failure, falls back to the
    hand-curated list ``_FOMC_FALLBACK``. The release time is fixed at
    14:00 ET on the second day of each meeting.
    """
    scraped = _try_scrape_fomc(year)
    days: list[date]
    if scraped:
        days = scraped
        logger.info("FOMC {} — scraped {} meetings", year, len(days))
    else:
        days = _FOMC_FALLBACK.get(year, [])
        if not days:
            msg = (
                f"No FOMC data available for {year}. Update _FOMC_FALLBACK "
                f"in {Path(__file__).name} or improve _try_scrape_fomc."
            )
            raise RuntimeError(msg)
        logger.warning(
            "FOMC {} — using hand-curated fallback ({} meetings)", year, len(days)
        )
    return [_et_to_utc(d, hour=14, minute=0) for d in days]


def _try_scrape_fomc(year: int) -> list[date] | None:
    """Best-effort scrape of the Fed FOMC calendar page.

    The Fed page mixes layouts year-to-year; we look for ``fomc-meeting``
    rows under the year heading. Returns ``None`` on any failure so the
    caller can fall back gracefully.
    """
    try:
        r = requests.get(
            FED_FOMC_URL,
            headers={"User-Agent": USER_AGENT, "Accept": "text/html"},
            timeout=30,
        )
        r.raise_for_status()
    except (requests.RequestException, requests.Timeout) as err:
        logger.warning("FOMC scrape HTTP failure: {}", err)
        return None

    try:
        return _parse_fomc_html(r.text, year)
    except Exception as err:
        # Best-effort parsing — fall through to hand-curated fallback.
        logger.warning("FOMC scrape parsing failed: {}", err)
        return None


_MONTH_TO_NUM = {
    name.lower(): idx
    for idx, name in enumerate(
        [
            "January",
            "February",
            "March",
            "April",
            "May",
            "June",
            "July",
            "August",
            "September",
            "October",
            "November",
            "December",
        ],
        start=1,
    )
}


def _parse_fomc_html(html: str, year: int) -> list[date] | None:
    """Extract a year's FOMC meeting dates from the Fed page HTML.

    Looks for the ``panel-{year}`` block (or any element whose id
    contains the year), then for ``fomc-meeting__month`` /
    ``fomc-meeting__date`` cells. Returns the second day of each meeting
    (release day).
    """
    soup = BeautifulSoup(html, "html.parser")
    container = (
        soup.find(id=f"panel-{year}")
        or soup.find(id=f"fomc-{year}")
        or soup.find(attrs={"data-year": str(year)})
    )
    if container is None:
        return None

    months = container.find_all(class_=re.compile(r"fomc-meeting__month"))
    days = container.find_all(class_=re.compile(r"fomc-meeting__date"))
    if not months or len(months) != len(days):
        return None

    out: list[date] = []
    for month_el, day_el in zip(months, days, strict=True):
        month_text = month_el.get_text(strip=True).split("/")[-1].strip()
        month_num = _MONTH_TO_NUM.get(month_text.lower())
        if month_num is None:
            return None
        day_text = day_el.get_text(strip=True).replace("*", "").strip()
        # Expected forms: "27-28", "1-2", "30-31", "29 (unscheduled)".
        # The Fed page uses HYPHEN, EN DASH, or EM DASH between days.
        m = re.search(r"(\d{1,2})[–—\-](\d{1,2})", day_text)
        if not m:
            continue
        last_day = int(m.group(2))
        out.append(date(year, month_num, last_day))
    return out or None


# ---------------------------------------------------------------------------
# YAML write
# ---------------------------------------------------------------------------
def refresh_macro_calendar_yaml(
    target: Path,
    years: list[int],
    *,
    elections: tuple[date, ...] = _ELECTIONS,
    snapshot_ttl_days: int = SNAPSHOT_TTL_DAYS,
) -> dict[str, str]:
    """Generate the YAML and overwrite ``target``.

    Returns a summary dict with counts and timestamps.
    """
    fomc_events: list[datetime] = []
    nfp_events: list[datetime] = []
    for y in years:
        fomc_events.extend(fetch_fomc_dates(y))
        nfp_events.extend(compute_nfp_dates(y))

    fomc_events.sort()
    nfp_events.sort()

    fetched_at = datetime.now(UTC).replace(microsecond=0)
    expires_at = fetched_at + timedelta(days=snapshot_ttl_days)

    payload = {
        "snapshot": {
            "fetched_at": _format_utc(fetched_at),
            "expires_at": _format_utc(expires_at),
            "fomc_count": len(fomc_events),
            "nfp_count": len(nfp_events),
            "elections_count": len(elections),
            "years_covered": list(years),
        },
        "fomc": [_format_utc(dt) for dt in fomc_events],
        "nfp": [_format_utc(dt) for dt in nfp_events],
        "elections": [d.isoformat() for d in elections],
    }

    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        yaml.safe_dump(payload, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    return {
        "fetched_at": payload["snapshot"]["fetched_at"],
        "expires_at": payload["snapshot"]["expires_at"],
        "fomc_count": str(len(fomc_events)),
        "nfp_count": str(len(nfp_events)),
        "years_covered": ",".join(str(y) for y in years),
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _parse_years(value: str) -> list[int]:
    return sorted({int(part.strip()) for part in value.split(",") if part.strip()})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Refresh configs/macro_calendar.yaml (FOMC + NFP + elections)"
    )
    parser.add_argument(
        "--years",
        type=_parse_years,
        default=list(DEFAULT_YEARS),
        help=f"Comma-separated years (default: {','.join(map(str, DEFAULT_YEARS))})",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"Output YAML path (default: {DEFAULT_OUTPUT})",
    )
    args = parser.parse_args(argv)

    configure_logging()
    summary = refresh_macro_calendar_yaml(args.output, args.years)
    print(
        f"Wrote {args.output}\n"
        f"  years        : {summary['years_covered']}\n"
        f"  FOMC events  : {summary['fomc_count']}\n"
        f"  NFP events   : {summary['nfp_count']}\n"
        f"  fetched_at   : {summary['fetched_at']}\n"
        f"  expires_at   : {summary['expires_at']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
