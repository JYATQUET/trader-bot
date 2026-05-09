"""Per-ticker earnings calendar with FAIL-CLOSED freshness policy.

Phase 1 work-item delayed — upstream dependency for Phase 3b module 7
(``strategy.corporate_actions``). Pattern transposed from
:mod:`trader_bot.data.calendars` (``MacroCalendar`` /
``MacroFreshnessReport``) but with the inverse policy: any uncertainty
on a ticker's earnings calendar **blocks** P0/P1 risk actions for that
ticker (CA-Q8 lock).

Architectural invariants (CA-Q15)
---------------------------------
* :class:`EarningsCalendar` is **frozen for the run** — built once at
  backtest start by :func:`fetch_earnings_calendar`, consumed without
  mutation thereafter. Re-fetching mid-run violates reproducibility.
* :func:`check_earnings_freshness` reads only the calendar fields; it
  never re-fetches. Single source of truth.

Brief-vs-code arbitrages (Round implémentation, owner DEC):

* **Option-alpha** (E-1) : the cache layer is a self-contained file-I/O
  helper rooted at ``cache/earnings/{TICKER}.json``, NOT the
  ``OHLCVCache`` class from ``data/cache.py`` (which is OHLCV-specific
  with no TTL semantics). TTL via ``Path.stat().st_mtime``.
* **Option I** (E-2) : ``pandas_market_calendars`` is a hard dependency
  (added to ``pyproject.toml``).
* **Option L** (E-3) : retry uses the linear backoff pattern from
  ``data/providers.py`` — ``time.sleep(base_delay_s * attempt)`` —
  rather than the brief's exponential 1s/3s/9s. Default ``base_delay_s
  = 1.5`` echoes ``providers._DEFAULT_BACKOFF_S``.
* **Option A** is N/A here (no ``ExitAction`` consumed).
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal, TypeVar

import pandas as pd
import pandas_market_calendars as mcal

from trader_bot.utils.logging import logger

T = TypeVar("T")

DEFAULT_CACHE_DIR: Path = Path("cache/earnings")
DEFAULT_HORIZON_BACK_DAYS: int = 30
DEFAULT_HORIZON_FORWARD_DAYS: int = 365
DEFAULT_MAX_AGE_DAYS: int = 7  # CA-Q8
DEFAULT_TTL_SECONDS: int = 24 * 3600  # ED-Q3
DEFAULT_MAX_RETRIES: int = 3  # ED-Q5
DEFAULT_BACKOFF_S: float = 1.5  # cohérent providers._DEFAULT_BACKOFF_S (Option L)
DEFAULT_MARKET_CALENDAR: str = "NYSE"

EarningsFreshnessStatus = Literal["FRESH", "STALE", "UNKNOWN"]


# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class EarningsEntry:
    """A single earnings event for one ticker.

    Invariants:
    * ``earnings_date`` is a US trading day, snapped via
      ``next_trading_day`` from ``raw_date`` (ED-Q4).
    * ``raw_date`` is the original yfinance Earnings Date with timezone
      stripped — kept for diagnostics only.
    * ``fetched_at`` is the UTC datetime of the most recent successful
      fetch for this ticker.
    """

    ticker: str
    earnings_date: date
    raw_date: date
    fetched_at: datetime


@dataclass(frozen=True, slots=True)
class EarningsCalendar:
    """Per-ticker earnings calendar, frozen for the run (CA-Q15).

    Invariants:
    * ``entries[ticker]`` is a tuple of :class:`EarningsEntry` sorted
      ascending by ``earnings_date``.
    * Per-ticker entries already exclude events outside
      ``[today - horizon_back_days, today + horizon_forward_days]``.
    * ``fetched_at`` = max over all per-ticker fetched_at (most recent
      successful fetch across the whole calendar). When all fetches
      fail, set to ``datetime.now(UTC)`` at construction time
      (degenerate but representable — every ticker queried will report
      ``UNKNOWN``).
    * A ticker absent from ``entries`` was either never attempted or
      failed all retries (ED-Q5 fallback). Tested via
      :meth:`is_known`.
    """

    entries: dict[str, tuple[EarningsEntry, ...]]
    fetched_at: datetime

    def next_earnings_after(self, ticker: str, ref: date) -> EarningsEntry | None:
        """Return the next :class:`EarningsEntry` strictly after ``ref``.

        Returns ``None`` if the ticker is absent from the calendar or
        no entry exists with ``earnings_date > ref``.
        """
        ticker_entries = self.entries.get(ticker)
        if not ticker_entries:
            return None
        for entry in ticker_entries:  # already sorted asc by construction
            if entry.earnings_date > ref:
                return entry
        return None

    def is_known(self, ticker: str) -> bool:
        """Return ``True`` iff ``ticker`` was successfully fetched.

        Distinct from "has upcoming earnings": a known ticker may have
        an empty tuple (no earnings within horizon).
        """
        return ticker in self.entries

    def latest_fetch_age_days(self, today: date) -> int:
        """Integer days between ``today`` and the calendar's fetched_at (UTC date)."""
        fetched_date = self.fetched_at.astimezone(UTC).date()
        return (today - fetched_date).days


@dataclass(frozen=True, slots=True)
class EarningsFreshnessReport:
    """Per-ticker freshness check outcome.

    Invariants:
    * ``status == "FRESH"``   ⇒ ``age_days is not None and age_days <= max_age_days``.
    * ``status == "STALE"``   ⇒ ``age_days is not None and age_days > max_age_days``.
    * ``status == "UNKNOWN"`` ⇒ ``age_days is None`` (ticker not in calendar).
    """

    ticker: str
    status: EarningsFreshnessStatus
    age_days: int | None
    message: str

    @property
    def must_block(self) -> bool:
        """FAIL-CLOSED policy (CA-Q8): block on STALE or UNKNOWN."""
        return self.status in {"STALE", "UNKNOWN"}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def fetch_earnings_calendar(
    tickers: Iterable[str],
    today: date | None = None,
    cache_dir: Path | None = None,
    horizon_back_days: int = DEFAULT_HORIZON_BACK_DAYS,
    horizon_forward_days: int = DEFAULT_HORIZON_FORWARD_DAYS,
    market_calendar: str = DEFAULT_MARKET_CALENDAR,
    cache_ttl_seconds: int = DEFAULT_TTL_SECONDS,
    max_retries: int = DEFAULT_MAX_RETRIES,
    base_delay_s: float = DEFAULT_BACKOFF_S,
    yf_ticker_factory: Callable[[str], Any] | None = None,
) -> EarningsCalendar:
    """Build an :class:`EarningsCalendar` for ``tickers`` (CA-Q15 snapshot).

    For each ticker:
    1. Try the on-disk cache (``cache_dir/{TICKER}.json``). If present
       and younger than ``cache_ttl_seconds``, reuse it.
    2. Otherwise call ``yfinance.Ticker(ticker).earnings_dates`` with
       linear-backoff retry (``max_retries`` attempts, delay
       ``base_delay_s * attempt`` seconds — Option L per owner).
    3. Filter raw dates to the
       ``[today - horizon_back_days, today + horizon_forward_days]``
       window (ED-Q2).
    4. Snap each raw date to the next NYSE trading day via
       :mod:`pandas_market_calendars` (ED-Q4).
    5. Persist successful fetches to disk for the next run (TTL 24 h).

    Tickers whose fetch failed definitively (3 retries all exhausted,
    or ``earnings_dates`` returned ``None`` / empty) are **absent**
    from ``calendar.entries`` — they will report ``UNKNOWN`` via
    :func:`check_earnings_freshness` (FAIL-CLOSED).

    Args:
        tickers: Iterable of tickers to fetch (S&P 500 + Nasdaq 100
            universe in production).
        today: Reference date for horizon filtering. Defaults to UTC
            today.
        cache_dir: Directory rooting the per-ticker JSON cache.
            Defaults to ``cache/earnings``.
        horizon_back_days: Days backward to keep (default 30, ED-Q2).
        horizon_forward_days: Days forward to keep (default 365, ED-Q2).
        market_calendar: ``pandas_market_calendars`` name (default
            ``"NYSE"``).
        cache_ttl_seconds: Cache freshness threshold in seconds
            (default 24 * 3600, ED-Q3).
        max_retries: Number of attempts on yfinance failure (default 3,
            ED-Q5).
        base_delay_s: Linear-backoff base delay in seconds (default
            1.5, cohérent providers — Option L).
        yf_ticker_factory: Test seam — callable returning an object
            that exposes a ``earnings_dates`` attribute. Defaults to
            ``yfinance.Ticker``.

    Returns:
        :class:`EarningsCalendar`, immutable for the rest of the run.

    Raises:
        Never. Failures are encoded as ticker absence.
    """
    today = today or datetime.now(UTC).date()
    cache_dir = cache_dir or DEFAULT_CACHE_DIR
    market_cal = mcal.get_calendar(market_calendar)
    yf_ticker_factory = yf_ticker_factory or _default_yf_ticker_factory

    entries_by_ticker: dict[str, tuple[EarningsEntry, ...]] = {}
    fetch_timestamps: list[datetime] = []

    for ticker in tickers:
        # 1. Try on-disk cache (TTL 24 h).
        cached = _load_cache(ticker, cache_dir, ttl_seconds=cache_ttl_seconds)
        if cached is not None:
            entries_by_ticker[ticker] = cached.entries
            fetch_timestamps.append(cached.fetched_at)
            continue

        # 2. Cache miss: fetch from yfinance with linear backoff.
        result = _fetch_one_ticker(
            ticker=ticker,
            today=today,
            horizon_back_days=horizon_back_days,
            horizon_forward_days=horizon_forward_days,
            market_calendar=market_cal,
            max_retries=max_retries,
            base_delay_s=base_delay_s,
            yf_ticker_factory=yf_ticker_factory,
        )
        if result is None:
            # Definitive failure ⇒ ticker absent ⇒ UNKNOWN (FAIL-CLOSED).
            continue

        entries, fetched_at = result
        entries_by_ticker[ticker] = entries
        fetch_timestamps.append(fetched_at)

        # 3. Persist for next run (best-effort; never raises into caller).
        _save_cache(ticker, entries, fetched_at, cache_dir)

    latest_fetched_at = (
        max(fetch_timestamps) if fetch_timestamps else datetime.now(UTC)
    )

    return EarningsCalendar(
        entries=entries_by_ticker,
        fetched_at=latest_fetched_at,
    )


def check_earnings_freshness(
    calendar: EarningsCalendar,
    ticker: str,
    today: date,
    max_age_days: int = DEFAULT_MAX_AGE_DAYS,
) -> EarningsFreshnessReport:
    """Per-ticker freshness check (CA-Q8 lock = 7 days).

    Logic:
    * If ``ticker not in calendar.entries`` → ``UNKNOWN`` (fetch failure
      or never attempted).
    * Elif ``age_days > max_age_days`` → ``STALE``.
    * Else → ``FRESH``.

    Args:
        calendar: Run-frozen :class:`EarningsCalendar` (CA-Q15).
        ticker: Ticker to check.
        today: Current trading day.
        max_age_days: Freshness threshold (default 7, CA-Q8).

    Returns:
        :class:`EarningsFreshnessReport` carrying ``must_block`` for
        FAIL-CLOSED routing.
    """
    if not calendar.is_known(ticker):
        return EarningsFreshnessReport(
            ticker=ticker,
            status="UNKNOWN",
            age_days=None,
            message=(
                f"ticker {ticker} not in earnings calendar (fetch failed or never "
                f"attempted) — FAIL-CLOSED"
            ),
        )

    age = calendar.latest_fetch_age_days(today)
    if age > max_age_days:
        return EarningsFreshnessReport(
            ticker=ticker,
            status="STALE",
            age_days=age,
            message=(
                f"earnings calendar for {ticker} is {age} days old "
                f"(threshold {max_age_days}) — FAIL-CLOSED"
            ),
        )

    return EarningsFreshnessReport(
        ticker=ticker,
        status="FRESH",
        age_days=age,
        message=f"earnings calendar for {ticker} fetched {age} days ago",
    )


# ---------------------------------------------------------------------------
# Helpers — fetching
# ---------------------------------------------------------------------------
def _default_yf_ticker_factory(ticker: str) -> Any:
    """Lazy-import yfinance so test paths can avoid the network dependency."""
    import yfinance as yf  # noqa: PLC0415

    return yf.Ticker(ticker)


def _fetch_one_ticker(
    *,
    ticker: str,
    today: date,
    horizon_back_days: int,
    horizon_forward_days: int,
    market_calendar: Any,
    max_retries: int,
    base_delay_s: float,
    yf_ticker_factory: Callable[[str], Any],
) -> tuple[tuple[EarningsEntry, ...], datetime] | None:
    """Fetch + normalise one ticker. Returns ``None`` on definitive failure (ED-Q5)."""

    def _do_fetch() -> pd.DataFrame | None:
        return yf_ticker_factory(ticker).earnings_dates

    df = _retry_with_backoff(_do_fetch, max_retries=max_retries, base_delay_s=base_delay_s)
    if df is None or df.empty:
        return None

    fetched_at = datetime.now(UTC)
    horizon_low = today - timedelta(days=horizon_back_days)
    horizon_high = today + timedelta(days=horizon_forward_days)

    entries: list[EarningsEntry] = []
    for ts in df.index:
        raw_d = pd.Timestamp(ts).date()  # strip timezone, keep date.
        if raw_d < horizon_low or raw_d > horizon_high:
            continue
        snapped = _to_next_trading_day(raw_d, market_calendar)
        entries.append(
            EarningsEntry(
                ticker=ticker,
                earnings_date=snapped,
                raw_date=raw_d,
                fetched_at=fetched_at,
            )
        )
    entries.sort(key=lambda e: e.earnings_date)
    return tuple(entries), fetched_at


def _to_next_trading_day(raw_date: date, market_calendar: Any) -> date:
    """Snap ``raw_date`` to the next NYSE trading day.

    Idempotent if ``raw_date`` is already a trading day. Falls back to
    ``raw_date`` itself in the pathological case where 10+ consecutive
    non-trading days follow (defensive — should never happen on NYSE).
    """
    valid_days = market_calendar.valid_days(
        start_date=raw_date,
        end_date=raw_date + timedelta(days=10),
    )
    if len(valid_days) == 0:
        return raw_date
    return pd.Timestamp(valid_days[0]).date()


def _retry_with_backoff(
    fn: Callable[[], T],
    max_retries: int = DEFAULT_MAX_RETRIES,
    base_delay_s: float = DEFAULT_BACKOFF_S,
) -> T | None:
    """Linear-backoff retry (Option L per owner — cohérent ``data/providers.py``).

    Sleeps ``base_delay_s * attempt`` seconds before the next retry,
    so attempts ``1, 2, 3`` with default 1.5 yield delays ``1.5s, 3s,
    4.5s``. Returns ``None`` on definitive failure (no exception
    raised — encapsulation per ED-Q5).
    """
    last_err: Exception | None = None
    for attempt in range(1, max_retries + 1):
        try:
            return fn()
        except Exception as err:  # encapsulation requise par ED-Q5
            last_err = err
            logger.warning(
                "earnings fetch failed (attempt {}/{}): {}",
                attempt,
                max_retries,
                err,
            )
            if attempt < max_retries:
                time.sleep(base_delay_s * attempt)
    logger.warning("earnings fetch exhausted retries: {}", last_err)
    return None


# ---------------------------------------------------------------------------
# Helpers — disk cache (Option-alpha per owner — bypass OHLCVCache)
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class _CachedEarnings:
    entries: tuple[EarningsEntry, ...]
    fetched_at: datetime


def _ticker_cache_path(ticker: str, cache_dir: Path) -> Path:
    safe = ticker.replace(".", "-").replace("/", "_").upper()
    return cache_dir / f"{safe}.json"


def _load_cache(
    ticker: str,
    cache_dir: Path,
    ttl_seconds: int = DEFAULT_TTL_SECONDS,
) -> _CachedEarnings | None:
    """Read the per-ticker cache if present and fresh, else ``None``."""
    path = _ticker_cache_path(ticker, cache_dir)
    if not path.is_file():
        return None
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return None
    age_s = time.time() - mtime
    if age_s > ttl_seconds:
        return None

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as err:
        logger.warning("earnings cache read failed for {}: {}", ticker, err)
        return None

    try:
        entries = tuple(
            EarningsEntry(
                ticker=row["ticker"],
                earnings_date=date.fromisoformat(row["earnings_date"]),
                raw_date=date.fromisoformat(row["raw_date"]),
                fetched_at=datetime.fromisoformat(row["fetched_at"]),
            )
            for row in payload["entries"]
        )
        fetched_at = datetime.fromisoformat(payload["fetched_at"])
    except (KeyError, ValueError) as err:
        logger.warning("earnings cache parse failed for {}: {}", ticker, err)
        return None

    return _CachedEarnings(entries=entries, fetched_at=fetched_at)


def _save_cache(
    ticker: str,
    entries: tuple[EarningsEntry, ...],
    fetched_at: datetime,
    cache_dir: Path,
) -> None:
    """Persist a successful fetch. Best-effort: never raises."""
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "entries": [
                {
                    "ticker": e.ticker,
                    "earnings_date": e.earnings_date.isoformat(),
                    "raw_date": e.raw_date.isoformat(),
                    "fetched_at": e.fetched_at.isoformat(),
                }
                for e in entries
            ],
            "fetched_at": fetched_at.isoformat(),
        }
        path = _ticker_cache_path(ticker, cache_dir)
        # Atomic write via temp + rename (defensive against crashes mid-write).
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        tmp.replace(path)
    except OSError as err:
        logger.warning("earnings cache write failed for {}: {}", ticker, err)


__all__ = [
    "DEFAULT_BACKOFF_S",
    "DEFAULT_CACHE_DIR",
    "DEFAULT_HORIZON_BACK_DAYS",
    "DEFAULT_HORIZON_FORWARD_DAYS",
    "DEFAULT_MARKET_CALENDAR",
    "DEFAULT_MAX_AGE_DAYS",
    "DEFAULT_MAX_RETRIES",
    "DEFAULT_TTL_SECONDS",
    "EarningsCalendar",
    "EarningsEntry",
    "EarningsFreshnessReport",
    "EarningsFreshnessStatus",
    "check_earnings_freshness",
    "fetch_earnings_calendar",
]
