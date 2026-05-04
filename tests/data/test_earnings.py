"""Tests for ``data.earnings`` (Phase 1 work-item delayed for module 7).

Covers the 12 documented edge cases (E1-E12) from
``docs/briefs/brief_earnings.md`` §5 plus freshness API and structural
invariants. yfinance is replaced by a stub factory throughout (no
network calls).
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from dataclasses import FrozenInstanceError
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from trader_bot.data import earnings as earnings_module
from trader_bot.data.earnings import (
    EarningsCalendar,
    EarningsEntry,
    EarningsFreshnessReport,
    check_earnings_freshness,
    fetch_earnings_calendar,
)


# ---------------------------------------------------------------------------
# Test factories
# ---------------------------------------------------------------------------
def _make_earnings_dates_df(dates: Iterable[date]) -> pd.DataFrame:
    """Build a fake ``yfinance.Ticker.earnings_dates`` DataFrame.

    yfinance returns a DataFrame indexed on tz-aware Timestamps with
    columns like ``EPS Estimate / Reported / Surprise(%)``. The brief
    only consumes the index (ED-Q1).
    """
    idx = pd.DatetimeIndex(
        [pd.Timestamp(d, tz="America/New_York") for d in dates],
        name="Earnings Date",
    )
    return pd.DataFrame({"EPS Estimate": [None] * len(idx)}, index=idx)


class _StubTicker:
    """Callable seam emulating ``yfinance.Ticker(ticker)``.

    Modes (set via class-level state):
    * ``return_value``: a DataFrame to return on every access.
    * ``raise_with``: an exception class to raise on every access.
    * ``sequence``: an iterator yielding (DataFrame | exception | None) per access.
    """

    def __init__(
        self,
        *,
        return_value: pd.DataFrame | None = None,
        raise_with: type[Exception] | None = None,
        sequence: list[pd.DataFrame | type[Exception] | None] | None = None,
    ) -> None:
        self.return_value = return_value
        self.raise_with = raise_with
        self.sequence = list(sequence) if sequence is not None else None
        self.access_count = 0

    @property
    def earnings_dates(self) -> pd.DataFrame | None:
        self.access_count += 1
        if self.sequence is not None:
            item = self.sequence.pop(0)
            if isinstance(item, type) and issubclass(item, Exception):
                raise item("simulated failure")
            return item
        if self.raise_with is not None:
            raise self.raise_with("simulated failure")
        return self.return_value


def _make_factory(ticker_to_stub: dict[str, _StubTicker]) -> Callable[[str], Any]:
    def factory(ticker: str) -> _StubTicker:
        if ticker not in ticker_to_stub:
            stub = _StubTicker(return_value=None)
            ticker_to_stub[ticker] = stub
        return ticker_to_stub[ticker]

    return factory


@pytest.fixture(autouse=True)
def _no_real_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    """Neutralise time.sleep so retry tests stay fast."""
    monkeypatch.setattr(earnings_module.time, "sleep", lambda *_a, **_k: None)


@pytest.fixture
def tmp_cache_dir(tmp_path: Path) -> Path:
    return tmp_path / "earnings_cache"


TODAY = date(2026, 5, 4)  # Monday


# ---------------------------------------------------------------------------
# E1 — nominal multi-ticker fetch
# ---------------------------------------------------------------------------
def test_e1_nominal_multi_ticker_fetch(tmp_cache_dir: Path) -> None:
    """Two tickers, each with a couple of earnings ⇒ calendar well-formed."""
    aapl_dates = [date(2026, 7, 27), date(2026, 10, 26)]  # Mondays, no holiday issue
    msft_dates = [date(2026, 7, 21), date(2026, 10, 20)]  # Tuesdays
    factory = _make_factory(
        {
            "AAPL": _StubTicker(return_value=_make_earnings_dates_df(aapl_dates)),
            "MSFT": _StubTicker(return_value=_make_earnings_dates_df(msft_dates)),
        }
    )

    cal = fetch_earnings_calendar(
        ["AAPL", "MSFT"],
        today=TODAY,
        cache_dir=tmp_cache_dir,
        yf_ticker_factory=factory,
    )

    assert isinstance(cal, EarningsCalendar)
    assert cal.is_known("AAPL")
    assert cal.is_known("MSFT")
    assert len(cal.entries["AAPL"]) == 2
    assert len(cal.entries["MSFT"]) == 2
    # Sorted ascending.
    aapl = cal.entries["AAPL"]
    assert aapl[0].earnings_date < aapl[1].earnings_date
    # All entries carry ticker + raw_date + fetched_at.
    for e in aapl:
        assert e.ticker == "AAPL"
        assert e.fetched_at.tzinfo is not None
        assert isinstance(e.raw_date, date)


# ---------------------------------------------------------------------------
# E2 — ticker fetched but zero earnings inside horizon
# ---------------------------------------------------------------------------
def test_e2_known_but_quiet_ticker_returns_empty_tuple(tmp_cache_dir: Path) -> None:
    """yfinance returns rows but all outside horizon ⇒ is_known True, entries empty."""
    far_past = [TODAY - timedelta(days=400)]  # well outside horizon_back=30
    factory = _make_factory(
        {"OLDCO": _StubTicker(return_value=_make_earnings_dates_df(far_past))}
    )
    cal = fetch_earnings_calendar(
        ["OLDCO"], today=TODAY, cache_dir=tmp_cache_dir, yf_ticker_factory=factory
    )
    assert cal.is_known("OLDCO")
    assert cal.entries["OLDCO"] == ()


# ---------------------------------------------------------------------------
# E3 — yfinance returns None or empty
# ---------------------------------------------------------------------------
def test_e3_none_makes_ticker_unknown(tmp_cache_dir: Path) -> None:
    factory = _make_factory({"NONE": _StubTicker(return_value=None)})
    cal = fetch_earnings_calendar(
        ["NONE"], today=TODAY, cache_dir=tmp_cache_dir, yf_ticker_factory=factory
    )
    assert not cal.is_known("NONE")


def test_e3bis_empty_dataframe_makes_ticker_unknown(tmp_cache_dir: Path) -> None:
    factory = _make_factory(
        {"EMPTY": _StubTicker(return_value=pd.DataFrame())}
    )
    cal = fetch_earnings_calendar(
        ["EMPTY"], today=TODAY, cache_dir=tmp_cache_dir, yf_ticker_factory=factory
    )
    assert not cal.is_known("EMPTY")


# ---------------------------------------------------------------------------
# E4 — transient exception then success on 2nd attempt
# ---------------------------------------------------------------------------
def test_e4_transient_exception_then_success(tmp_cache_dir: Path) -> None:
    df_ok = _make_earnings_dates_df([date(2026, 8, 10)])
    stub = _StubTicker(sequence=[ConnectionError, df_ok])
    factory = _make_factory({"FLAKY": stub})

    cal = fetch_earnings_calendar(
        ["FLAKY"], today=TODAY, cache_dir=tmp_cache_dir, yf_ticker_factory=factory
    )
    assert cal.is_known("FLAKY")
    assert len(cal.entries["FLAKY"]) == 1
    assert stub.access_count == 2  # 1 fail + 1 success


# ---------------------------------------------------------------------------
# E5 — definitive failure (3 retries exhausted)
# ---------------------------------------------------------------------------
def test_e5_definitive_failure_makes_ticker_unknown(tmp_cache_dir: Path) -> None:
    stub = _StubTicker(raise_with=RuntimeError)
    factory = _make_factory({"DEAD": stub})
    cal = fetch_earnings_calendar(
        ["DEAD"], today=TODAY, cache_dir=tmp_cache_dir, yf_ticker_factory=factory
    )
    assert not cal.is_known("DEAD")
    assert stub.access_count == 3  # max_retries default


# ---------------------------------------------------------------------------
# E6 — raw_date = Saturday → snap to Monday
# ---------------------------------------------------------------------------
def test_e6_saturday_snaps_to_monday(tmp_cache_dir: Path) -> None:
    saturday = date(2026, 5, 9)  # Saturday
    monday = date(2026, 5, 11)
    factory = _make_factory(
        {"SAT": _StubTicker(return_value=_make_earnings_dates_df([saturday]))}
    )
    cal = fetch_earnings_calendar(
        ["SAT"], today=TODAY, cache_dir=tmp_cache_dir, yf_ticker_factory=factory
    )
    entry = cal.entries["SAT"][0]
    assert entry.raw_date == saturday          # original preserved
    assert entry.earnings_date == monday       # snapped


# ---------------------------------------------------------------------------
# E7 — raw_date = Good Friday (US holiday) → next trading day = Monday
# ---------------------------------------------------------------------------
def test_e7_good_friday_snaps_to_monday(tmp_cache_dir: Path) -> None:
    good_friday_2024 = date(2024, 3, 29)
    monday_after = date(2024, 4, 1)
    # Use a today that places Good Friday inside horizon-back-365 to keep it.
    today_2024 = date(2024, 4, 5)
    factory = _make_factory(
        {"GF": _StubTicker(return_value=_make_earnings_dates_df([good_friday_2024]))}
    )
    cal = fetch_earnings_calendar(
        ["GF"],
        today=today_2024,
        cache_dir=tmp_cache_dir,
        yf_ticker_factory=factory,
    )
    entry = cal.entries["GF"][0]
    assert entry.raw_date == good_friday_2024
    assert entry.earnings_date == monday_after


# ---------------------------------------------------------------------------
# E8 — past beyond horizon_back filtered out
# ---------------------------------------------------------------------------
def test_e8_past_beyond_horizon_filtered(tmp_cache_dir: Path) -> None:
    in_window = TODAY - timedelta(days=10)  # within back=30
    out_window = TODAY - timedelta(days=60)  # beyond back=30
    factory = _make_factory(
        {
            "MIX": _StubTicker(
                return_value=_make_earnings_dates_df([out_window, in_window])
            )
        }
    )
    cal = fetch_earnings_calendar(
        ["MIX"], today=TODAY, cache_dir=tmp_cache_dir, yf_ticker_factory=factory
    )
    raw_dates = {e.raw_date for e in cal.entries["MIX"]}
    assert in_window in raw_dates
    assert out_window not in raw_dates


# ---------------------------------------------------------------------------
# E9 — future beyond horizon_forward filtered out
# ---------------------------------------------------------------------------
def test_e9_future_beyond_horizon_filtered(tmp_cache_dir: Path) -> None:
    in_window = TODAY + timedelta(days=200)
    out_window = TODAY + timedelta(days=400)
    factory = _make_factory(
        {
            "FAR": _StubTicker(
                return_value=_make_earnings_dates_df([in_window, out_window])
            )
        }
    )
    cal = fetch_earnings_calendar(
        ["FAR"], today=TODAY, cache_dir=tmp_cache_dir, yf_ticker_factory=factory
    )
    raw_dates = {e.raw_date for e in cal.entries["FAR"]}
    assert in_window in raw_dates
    assert out_window not in raw_dates


# ---------------------------------------------------------------------------
# E10 — recent cache hit ⇒ no yfinance call
# ---------------------------------------------------------------------------
def test_e10_recent_cache_hit_skips_yfinance(tmp_cache_dir: Path) -> None:
    df = _make_earnings_dates_df([date(2026, 8, 10)])
    stub = _StubTicker(return_value=df)
    factory = _make_factory({"AAPL": stub})

    # First call populates cache.
    fetch_earnings_calendar(
        ["AAPL"], today=TODAY, cache_dir=tmp_cache_dir, yf_ticker_factory=factory
    )
    assert stub.access_count == 1

    # Second call within TTL ⇒ cache hit, no new yfinance access.
    cal2 = fetch_earnings_calendar(
        ["AAPL"], today=TODAY, cache_dir=tmp_cache_dir, yf_ticker_factory=factory
    )
    assert stub.access_count == 1  # unchanged
    assert cal2.is_known("AAPL")
    assert len(cal2.entries["AAPL"]) == 1


# ---------------------------------------------------------------------------
# E11 — stale cache ⇒ re-fetch
# ---------------------------------------------------------------------------
def test_e11_stale_cache_triggers_refetch(tmp_cache_dir: Path) -> None:
    df = _make_earnings_dates_df([date(2026, 8, 10)])
    stub = _StubTicker(return_value=df)
    factory = _make_factory({"AAPL": stub})

    # Seed cache.
    fetch_earnings_calendar(
        ["AAPL"], today=TODAY, cache_dir=tmp_cache_dir, yf_ticker_factory=factory
    )
    assert stub.access_count == 1

    # Re-fetch with TTL=-1 ⇒ cache always stale (avoids mtime-resolution flake).
    fetch_earnings_calendar(
        ["AAPL"],
        today=TODAY,
        cache_dir=tmp_cache_dir,
        yf_ticker_factory=factory,
        cache_ttl_seconds=-1,
    )
    assert stub.access_count == 2


# ---------------------------------------------------------------------------
# next_earnings_after — sorted lookup
# ---------------------------------------------------------------------------
def test_next_earnings_after_returns_first_strict(tmp_cache_dir: Path) -> None:
    d1, d2, d3 = date(2026, 6, 15), date(2026, 9, 14), date(2026, 12, 14)
    factory = _make_factory(
        {"AAPL": _StubTicker(return_value=_make_earnings_dates_df([d1, d2, d3]))}
    )
    cal = fetch_earnings_calendar(
        ["AAPL"], today=TODAY, cache_dir=tmp_cache_dir, yf_ticker_factory=factory
    )
    nxt = cal.next_earnings_after("AAPL", date(2026, 6, 15))  # strict >
    assert nxt is not None and nxt.earnings_date == d2
    nxt2 = cal.next_earnings_after("AAPL", date(2025, 1, 1))
    assert nxt2 is not None and nxt2.earnings_date == d1
    after_last = cal.next_earnings_after("AAPL", date(2030, 1, 1))
    assert after_last is None
    unknown = cal.next_earnings_after("ZZZ", TODAY)
    assert unknown is None


def test_is_known_distinguishes_quiet_from_unknown(tmp_cache_dir: Path) -> None:
    far_past = [TODAY - timedelta(days=500)]
    factory = _make_factory(
        {
            "OLD": _StubTicker(return_value=_make_earnings_dates_df(far_past)),
            "GONE": _StubTicker(return_value=None),
        }
    )
    cal = fetch_earnings_calendar(
        ["OLD", "GONE"],
        today=TODAY,
        cache_dir=tmp_cache_dir,
        yf_ticker_factory=factory,
    )
    assert cal.is_known("OLD") is True
    assert cal.entries["OLD"] == ()
    assert cal.is_known("GONE") is False
    assert "GONE" not in cal.entries


# ---------------------------------------------------------------------------
# check_earnings_freshness — 3 statuses
# ---------------------------------------------------------------------------
def test_freshness_fresh_does_not_block() -> None:
    cal = EarningsCalendar(
        entries={"AAPL": ()},
        fetched_at=datetime(2026, 5, 4, 12, 0, tzinfo=UTC),
    )
    rep = check_earnings_freshness(cal, "AAPL", today=date(2026, 5, 5), max_age_days=7)
    assert rep.status == "FRESH"
    assert rep.must_block is False
    assert rep.age_days == 1


def test_freshness_stale_blocks() -> None:
    cal = EarningsCalendar(
        entries={"AAPL": ()},
        fetched_at=datetime(2026, 4, 1, 12, 0, tzinfo=UTC),
    )
    rep = check_earnings_freshness(cal, "AAPL", today=date(2026, 5, 4), max_age_days=7)
    assert rep.status == "STALE"
    assert rep.must_block is True
    assert rep.age_days is not None and rep.age_days > 7


def test_freshness_unknown_blocks_with_age_none() -> None:
    cal = EarningsCalendar(
        entries={},
        fetched_at=datetime(2026, 5, 4, tzinfo=UTC),
    )
    rep = check_earnings_freshness(cal, "ZZZ", today=date(2026, 5, 4), max_age_days=7)
    assert rep.status == "UNKNOWN"
    assert rep.must_block is True
    assert rep.age_days is None


# ---------------------------------------------------------------------------
# E12 — every ticker fails
# ---------------------------------------------------------------------------
def test_e12_all_tickers_fail_calendar_usable(tmp_cache_dir: Path) -> None:
    factory = _make_factory(
        {
            "A": _StubTicker(raise_with=RuntimeError),
            "B": _StubTicker(return_value=None),
        }
    )
    cal = fetch_earnings_calendar(
        ["A", "B"], today=TODAY, cache_dir=tmp_cache_dir, yf_ticker_factory=factory
    )
    assert cal.entries == {}
    # Every checked ticker is UNKNOWN.
    rep_a = check_earnings_freshness(cal, "A", today=TODAY)
    rep_b = check_earnings_freshness(cal, "B", today=TODAY)
    assert rep_a.status == "UNKNOWN"
    assert rep_b.status == "UNKNOWN"


# ---------------------------------------------------------------------------
# Structural — frozen + slots
# ---------------------------------------------------------------------------
def test_dataclasses_are_frozen_and_slots() -> None:
    e = EarningsEntry(
        ticker="AAPL",
        earnings_date=date(2026, 7, 27),
        raw_date=date(2026, 7, 27),
        fetched_at=datetime.now(UTC),
    )
    cal = EarningsCalendar(entries={"AAPL": (e,)}, fetched_at=datetime.now(UTC))
    rep = EarningsFreshnessReport(
        ticker="AAPL", status="FRESH", age_days=1, message="ok"
    )
    # Slots present on each class (frozen+slots discipline).
    for obj in (e, cal, rep):
        assert hasattr(obj, "__slots__")
    # Frozen: any attempt to mutate an existing field raises.
    with pytest.raises((FrozenInstanceError, AttributeError)):
        e.ticker = "MUT"  # type: ignore[misc]
    with pytest.raises((FrozenInstanceError, AttributeError)):
        cal.fetched_at = datetime.now(UTC)  # type: ignore[misc]
    with pytest.raises((FrozenInstanceError, AttributeError)):
        rep.status = "FRESH"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# Cache file format — round-trip survives tooling
# ---------------------------------------------------------------------------
def test_cache_file_is_json_with_expected_schema(tmp_cache_dir: Path) -> None:
    df = _make_earnings_dates_df([date(2026, 8, 10)])
    factory = _make_factory({"AAPL": _StubTicker(return_value=df)})
    fetch_earnings_calendar(
        ["AAPL"], today=TODAY, cache_dir=tmp_cache_dir, yf_ticker_factory=factory
    )
    cache_file = tmp_cache_dir / "AAPL.json"
    assert cache_file.is_file()
    payload = json.loads(cache_file.read_text(encoding="utf-8"))
    assert "entries" in payload
    assert "fetched_at" in payload
    assert payload["entries"][0].keys() == {
        "ticker",
        "earnings_date",
        "raw_date",
        "fetched_at",
    }


# ---------------------------------------------------------------------------
# must_block invariant — explicit guard for FAIL-CLOSED routing
# ---------------------------------------------------------------------------
def test_must_block_property_matches_status() -> None:
    fresh = EarningsFreshnessReport(ticker="A", status="FRESH", age_days=0, message="")
    stale = EarningsFreshnessReport(ticker="A", status="STALE", age_days=10, message="")
    unk = EarningsFreshnessReport(ticker="A", status="UNKNOWN", age_days=None, message="")
    assert fresh.must_block is False
    assert stale.must_block is True
    assert unk.must_block is True
