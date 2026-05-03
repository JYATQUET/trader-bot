"""Unit tests for trader_bot.data.calendars (macro calendar)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
import yaml

from trader_bot.data.calendars import (
    WARN_DAYS_BEFORE_EMPTY,
    check_macro_freshness,
    load_macro_calendar,
)


def _write_yaml(path: Path, payload: dict[str, object]) -> None:
    path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")


class TestLoadMacroCalendar:
    def test_returns_none_when_file_missing(self, tmp_path: Path) -> None:
        assert load_macro_calendar(tmp_path / "missing.yaml") is None

    def test_parses_full_payload(self, tmp_path: Path) -> None:
        target = tmp_path / "macro.yaml"
        _write_yaml(
            target,
            {
                "snapshot": {"fetched_at": "2025-01-01T00:00:00Z"},
                "fomc": ["2025-01-29T19:00:00Z"],
                "nfp": ["2025-02-07T13:30:00Z"],
                "elections": ["2026-11-03"],
            },
        )
        cal = load_macro_calendar(target)
        assert cal is not None
        assert len(cal.fomc) == 1
        assert cal.fomc[0].year == 2025
        assert len(cal.nfp) == 1
        assert cal.elections == (date(2026, 11, 3),)
        assert cal.snapshot["fetched_at"] == "2025-01-01T00:00:00Z"

    def test_handles_empty_yaml(self, tmp_path: Path) -> None:
        target = tmp_path / "macro.yaml"
        target.write_text("", encoding="utf-8")
        cal = load_macro_calendar(target)
        assert cal is not None
        assert cal.fomc == ()
        assert cal.nfp == ()
        assert cal.elections == ()


class TestLatestEventDate:
    def test_latest_across_categories(self, tmp_path: Path) -> None:
        target = tmp_path / "macro.yaml"
        _write_yaml(
            target,
            {
                "fomc": ["2025-06-18T18:00:00Z"],
                "nfp": ["2025-09-05T12:30:00Z"],
                "elections": ["2026-11-03"],
            },
        )
        cal = load_macro_calendar(target)
        assert cal is not None
        assert cal.latest_event_date() == date(2026, 11, 3)

    def test_latest_returns_none_when_empty(self, tmp_path: Path) -> None:
        target = tmp_path / "macro.yaml"
        target.write_text("", encoding="utf-8")
        cal = load_macro_calendar(target)
        assert cal is not None
        assert cal.latest_event_date() is None


class TestCheckMacroFreshness:
    def test_missing_returns_status_missing(self) -> None:
        report = check_macro_freshness(None, today=date(2025, 1, 1))
        assert report.status == "MISSING"
        assert report.needs_attention is True
        assert report.latest_event is None

    def test_empty_calendar_is_missing(self, tmp_path: Path) -> None:
        target = tmp_path / "macro.yaml"
        target.write_text("", encoding="utf-8")
        cal = load_macro_calendar(target)
        report = check_macro_freshness(cal, today=date(2025, 1, 1))
        assert report.status == "MISSING"

    def test_fresh_when_runway_above_warn(self, tmp_path: Path) -> None:
        # Latest event 90 days from "today" → above 60-day threshold
        target = tmp_path / "macro.yaml"
        _write_yaml(target, {"fomc": ["2025-04-01T00:00:00Z"]})
        cal = load_macro_calendar(target)
        report = check_macro_freshness(cal, today=date(2025, 1, 1))
        assert report.status == "FRESH"
        assert report.days_until_empty == 90
        assert report.needs_attention is False

    def test_expiring_soon_when_runway_below_warn(self, tmp_path: Path) -> None:
        target = tmp_path / "macro.yaml"
        _write_yaml(target, {"nfp": ["2025-02-15T13:30:00Z"]})  # 45 days
        cal = load_macro_calendar(target)
        report = check_macro_freshness(cal, today=date(2025, 1, 1))
        assert report.status == "EXPIRING_SOON"
        assert report.days_until_empty == 45
        assert "nearly empty" in report.message.lower()

    def test_warn_threshold_is_configurable(self, tmp_path: Path) -> None:
        target = tmp_path / "macro.yaml"
        _write_yaml(target, {"fomc": ["2025-03-15T18:00:00Z"]})  # 73 days
        cal = load_macro_calendar(target)
        # Default 60-day threshold ⇒ FRESH
        assert (
            check_macro_freshness(cal, today=date(2025, 1, 1)).status == "FRESH"
        )
        # 90-day threshold ⇒ EXPIRING_SOON
        assert (
            check_macro_freshness(
                cal, today=date(2025, 1, 1), warn_days=90
            ).status
            == "EXPIRING_SOON"
        )

    def test_warn_days_default_is_60(self) -> None:
        assert WARN_DAYS_BEFORE_EMPTY == 60

    def test_stale_when_all_events_in_past(self, tmp_path: Path) -> None:
        target = tmp_path / "macro.yaml"
        _write_yaml(target, {"fomc": ["2024-01-29T19:00:00Z"]})
        cal = load_macro_calendar(target)
        report = check_macro_freshness(cal, today=date(2026, 5, 2))
        assert report.status == "STALE"
        assert report.must_block_in_pilot is True
        assert report.days_until_empty is not None
        assert report.days_until_empty < 0

    def test_missing_must_block_in_pilot(self) -> None:
        report = check_macro_freshness(None, today=date(2026, 5, 2))
        assert report.status == "MISSING"
        assert report.must_block_in_pilot is True

    def test_fresh_does_not_block(self, tmp_path: Path) -> None:
        target = tmp_path / "macro.yaml"
        _write_yaml(target, {"fomc": ["2026-09-01T18:00:00Z"]})
        cal = load_macro_calendar(target)
        report = check_macro_freshness(cal, today=date(2026, 5, 2))
        assert report.status == "FRESH"
        assert report.must_block_in_pilot is False
        assert report.needs_attention is False

    def test_expires_at_imminent_flag(self, tmp_path: Path) -> None:
        target = tmp_path / "macro.yaml"
        _write_yaml(
            target,
            {
                "snapshot": {"expires_at": "2026-06-15T00:00:00Z"},
                "fomc": ["2026-09-01T18:00:00Z"],
            },
        )
        cal = load_macro_calendar(target)
        # 44 days until expires_at < 60 → flag set, even though status is FRESH
        report = check_macro_freshness(cal, today=date(2026, 5, 2))
        assert report.status == "FRESH"
        assert report.expires_at_imminent is True
        assert report.expires_at == date(2026, 6, 15)
        assert report.needs_attention is True

    def test_expires_at_far_future_no_flag(self, tmp_path: Path) -> None:
        target = tmp_path / "macro.yaml"
        _write_yaml(
            target,
            {
                "snapshot": {"expires_at": "2027-05-02T00:00:00Z"},
                "fomc": ["2026-09-01T18:00:00Z"],
            },
        )
        cal = load_macro_calendar(target)
        report = check_macro_freshness(cal, today=date(2026, 5, 2))
        assert report.status == "FRESH"
        assert report.expires_at_imminent is False
        assert report.needs_attention is False

    def test_expires_at_invalid_string_returns_none(self, tmp_path: Path) -> None:
        target = tmp_path / "macro.yaml"
        _write_yaml(
            target,
            {
                "snapshot": {"expires_at": "not-a-date"},
                "fomc": ["2026-09-01T18:00:00Z"],
            },
        )
        cal = load_macro_calendar(target)
        assert cal is not None
        assert cal.expires_at() is None

    def test_repo_seed_yaml_loads(self) -> None:
        seed = Path("configs/macro_calendar.yaml")
        if not seed.is_file():
            pytest.skip("seed YAML not present")
        cal = load_macro_calendar(seed)
        assert cal is not None
        # Sanity: at least one FOMC entry in the seed and expires_at parseable
        assert len(cal.fomc) >= 1
        assert cal.expires_at() is not None
