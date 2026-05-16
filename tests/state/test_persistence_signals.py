"""Tests for signals + signal_validations persistence (DEC-044 / module 39 v2.0).

RFC-2 additive : tables ``signals`` + ``signal_validations`` créées via
``CREATE TABLE IF NOT EXISTS``. SCHEMA_VERSION inchangé.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from trader_bot.state.persistence import (
    PersistenceStore,
    SignalRecord,
)


@pytest.fixture
def store(tmp_path: Path) -> PersistenceStore:
    db_path = tmp_path / "test_signals.db"
    return PersistenceStore(db_path, operating_mode="BACKTEST")


def _sample_signal(score: int = 85, ticker: str = "COR.LS") -> SignalRecord:
    now = datetime.now(tz=UTC)
    return SignalRecord(
        signal_id=None,
        ticker=ticker,
        market="EURONEXT_LIS",
        date_bo_weekly="2013-11-01",
        date_bo_daily="2013-10-31",
        pattern_type="TB",
        pivot_eur=2.10,
        entry_eur=2.14,
        stop_loss_eur=2.02,
        r_amplitude_pct=5.6,
        r1_target_eur=2.22,
        r2_target_eur=2.30,
        r3_target_eur=None,
        r_initial_pct=5.6,
        score_total=score,
        score_filter_b=52,
        score_filter_c=24,
        score_filter_d=10,
        score_bonus=5,
        score_malus=0,
        score_breakdown_json='{"total": 91}',
        level="miss_monde_quasi_parfaite",
        charter_version="v2.0_scoring",
        detected_at=now,
        created_at=now,
    )


class TestSignalsPersistence:
    def test_schema_version_unchanged(self, store: PersistenceStore) -> None:
        """RFC-2 additif : SCHEMA_VERSION reste 1, pas de bump."""
        assert store.get_schema_version() == 1

    def test_insert_signal_returns_id(self, store: PersistenceStore) -> None:
        sid = store.insert_signal(_sample_signal())
        assert sid > 0

    def test_insert_signal_creates_pending_validation(
        self, store: PersistenceStore,
    ) -> None:
        sid = store.insert_signal(_sample_signal())
        v = store.get_latest_signal_validation(sid)
        assert v is not None
        assert v.status == "pending"
        assert v.validated_by == "jean-yves"

    def test_get_signal_by_id(self, store: PersistenceStore) -> None:
        sid = store.insert_signal(_sample_signal(score=92))
        got = store.get_signal_by_id(sid)
        assert got is not None
        assert got.signal_id == sid
        assert got.ticker == "COR.LS"
        assert got.score_total == 92
        assert got.pattern_type == "TB"

    def test_list_signals_min_score_filter(
        self, store: PersistenceStore,
    ) -> None:
        store.insert_signal(_sample_signal(score=92))
        store.insert_signal(_sample_signal(score=65))
        store.insert_signal(_sample_signal(score=40))
        rows, total = store.list_signals(min_score=75)
        assert total == 1
        assert rows[0].score_total == 92

    def test_list_signals_ticker_filter(
        self, store: PersistenceStore,
    ) -> None:
        store.insert_signal(_sample_signal(ticker="COR.LS"))
        store.insert_signal(_sample_signal(ticker="ADOC.PA"))
        rows, total = store.list_signals(ticker="ADOC.PA")
        assert total == 1
        assert rows[0].ticker == "ADOC.PA"

    def test_list_signals_ordered_by_score_desc(
        self, store: PersistenceStore,
    ) -> None:
        store.insert_signal(_sample_signal(score=70))
        store.insert_signal(_sample_signal(score=95))
        store.insert_signal(_sample_signal(score=82))
        rows, total = store.list_signals()
        assert total == 3
        assert [r.score_total for r in rows] == [95, 82, 70]

    def test_set_signal_validation(self, store: PersistenceStore) -> None:
        sid = store.insert_signal(_sample_signal())
        vid = store.set_signal_validation(
            sid, status="validated", notes="TB clean BO",
        )
        assert vid > 0
        latest = store.get_latest_signal_validation(sid)
        assert latest is not None
        assert latest.status == "validated"
        assert latest.notes == "TB clean BO"

    def test_set_signal_validation_rejects_invalid_status(
        self, store: PersistenceStore,
    ) -> None:
        sid = store.insert_signal(_sample_signal())
        with pytest.raises(ValueError):
            store.set_signal_validation(sid, status="bogus")

    def test_list_signals_status_filter(
        self, store: PersistenceStore,
    ) -> None:
        sid1 = store.insert_signal(_sample_signal(ticker="A"))
        sid2 = store.insert_signal(_sample_signal(ticker="B"))
        store.set_signal_validation(sid1, status="validated")
        store.set_signal_validation(sid2, status="rejected")
        rows, total = store.list_signals(status="validated")
        assert total == 1
        assert rows[0].signal_id == sid1

    def test_count_signals_total(self, store: PersistenceStore) -> None:
        assert store.count_signals() == 0
        store.insert_signal(_sample_signal())
        store.insert_signal(_sample_signal())
        assert store.count_signals() == 2

    def test_get_signal_not_found(self, store: PersistenceStore) -> None:
        assert store.get_signal_by_id(99999) is None
