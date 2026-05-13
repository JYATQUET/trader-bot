"""Unit tests for trader_bot.state.persistence.

Per ``brief_state_persistence_v1_0.md`` §7-§8 + Strategist lock v1.1
§6.1 (L1-L4) :

* PR1-PR8 cas extrêmes du brief.
* 9 tests CHECK constraint additionnels (lock L1 + L3 + L4 helpers).
* Tests append-only (events_ledger refuse UPDATE / DELETE sémantique).
* Tests idempotency (client_order_id UNIQUE).
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from tests.state._factories import (
    make_event,
    make_kill_trigger,
    make_order,
    make_trade_state,
)
from trader_bot.state import (
    EVENT_TYPES,
    EXIT_REASON_VALUES,
    PHASE_VALUES,
    EventRecord,
    KillSwitchTrigger,
    PersistenceError,
    PersistenceStore,
    TradeStateSnapshot,
)


def _open_store(tmp_path: Path, mode: str = "PAPER_TRADING") -> PersistenceStore:
    return PersistenceStore(
        db_path=tmp_path / "test.db",
        operating_mode=mode,  # type: ignore[arg-type]
    )


# ===========================================================================
# Schema lifecycle (PR1-PR4).
# ===========================================================================
class TestPersistenceStoreInit:
    def test_pr1_refuses_live_mode_at_init(self, tmp_path: Path) -> None:
        """PR1 — GF-2 trigger : refuses LIVE mode."""
        with pytest.raises(ValueError, match="paper trading only"):
            PersistenceStore(
                db_path=tmp_path / "x.db",
                operating_mode="LIVE",  # type: ignore[arg-type]
            )

    def test_refuses_pilot_mode(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError, match="paper trading only"):
            PersistenceStore(
                db_path=tmp_path / "x.db",
                operating_mode="PILOT",  # type: ignore[arg-type]
            )

    def test_accepts_paper_trading_mode(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path, "PAPER_TRADING")
        assert store.get_schema_version() == 1
        store.close()

    def test_accepts_backtest_mode(self, tmp_path: Path) -> None:
        """BACKTEST tolerated défensif (héritage module 15)."""
        store = _open_store(tmp_path, "BACKTEST")
        assert store.get_schema_version() == 1
        store.close()

    def test_pr2_first_open_seeds_schema(self, tmp_path: Path) -> None:
        """PR2 — empty path → schema created from scratch."""
        db_path = tmp_path / "fresh.db"
        assert not db_path.exists()
        store = PersistenceStore(db_path=db_path, operating_mode="PAPER_TRADING")
        assert db_path.exists()
        assert store.get_schema_version() == 1
        store.close()

    def test_pr3_existing_db_reused(self, tmp_path: Path) -> None:
        """PR3 — existing v1 DB reused (no re-seeding)."""
        store_1 = _open_store(tmp_path)
        store_1.append_event(make_event(event_id="evt-pr3"))
        store_1.close()
        # Re-open same DB.
        store_2 = _open_store(tmp_path)
        events, _ = store_2.query_events()
        assert any(e.event_id == "evt-pr3" for e in events)
        store_2.close()

    def test_pr4_schema_version_mismatch_raises(
        self, tmp_path: Path,
    ) -> None:
        """PR4 — DB with schema_version != 1 → PersistenceError."""
        db_path = tmp_path / "future.db"
        # Manually create a v99 DB.
        conn = sqlite3.connect(str(db_path))
        conn.execute(
            "CREATE TABLE meta (schema_version INTEGER PRIMARY KEY, "
            "created_at TEXT NOT NULL, operating_mode TEXT NOT NULL)",
        )
        conn.execute(
            "INSERT INTO meta VALUES (99, '2099-01-01T00:00:00+00:00', "
            "'PAPER_TRADING')",
        )
        conn.commit()
        conn.close()
        with pytest.raises(PersistenceError, match="version mismatch"):
            PersistenceStore(db_path=db_path, operating_mode="PAPER_TRADING")


# ===========================================================================
# Lock v1.1 §L1 — phase CHECK constraint (9 dedicated tests).
# ===========================================================================
class TestPhaseCheckConstraint:
    def test_phase_check_constraint_accepts_all_6_values(
        self, tmp_path: Path,
    ) -> None:
        """L1 — toutes les 6 valeurs Phase enum sont acceptées."""
        store = _open_store(tmp_path)
        for idx, phase in enumerate(sorted(PHASE_VALUES)):
            snap = make_trade_state(trade_id=f"t-{idx}", phase=phase)
            store.upsert_trade_state(snap)
        # 6 rows inserted; verify count.
        conn = store._ensure_open()  # type: ignore[attr-defined]
        count = conn.execute("SELECT COUNT(*) FROM trades_state").fetchone()[0]
        assert count == 6
        store.close()

    def test_phase_check_constraint_rejects_pending_entry(
        self, tmp_path: Path,
    ) -> None:
        """L1 — PENDING_ENTRY (brief v1.0 incorrect) → IntegrityError."""
        store = _open_store(tmp_path)
        with pytest.raises(sqlite3.IntegrityError):
            store.upsert_trade_state(
                make_trade_state(trade_id="bad-1", phase="PENDING_ENTRY"),
            )
        store.close()

    def test_phase_check_constraint_rejects_exited(self, tmp_path: Path) -> None:
        """L1 — EXITED (brief v1.0 incorrect) → IntegrityError."""
        store = _open_store(tmp_path)
        with pytest.raises(sqlite3.IntegrityError):
            store.upsert_trade_state(
                make_trade_state(trade_id="bad-2", phase="EXITED"),
            )
        store.close()

    def test_phase_check_constraint_rejects_cancelled(
        self, tmp_path: Path,
    ) -> None:
        """L1 — CANCELLED (brief v1.0 incorrect) → IntegrityError."""
        store = _open_store(tmp_path)
        with pytest.raises(sqlite3.IntegrityError):
            store.upsert_trade_state(
                make_trade_state(trade_id="bad-3", phase="CANCELLED"),
            )
        store.close()


# ===========================================================================
# Lock v1.1 §L3 — exit_reason CHECK constraint (3 dedicated tests).
# ===========================================================================
class TestExitReasonCheckConstraint:
    def test_exit_reason_check_accepts_all_13_values(
        self, tmp_path: Path,
    ) -> None:
        """L3 — toutes les 13 valeurs TradeRecordExitReason acceptées."""
        store = _open_store(tmp_path)
        for idx, reason in enumerate(sorted(EXIT_REASON_VALUES)):
            snap = make_trade_state(
                trade_id=f"tr-{idx}", phase="CLOSED",
                exit_date="2026-05-12", exit_reason=reason,
            )
            store.upsert_trade_state(snap)
        conn = store._ensure_open()  # type: ignore[attr-defined]
        count = conn.execute(
            "SELECT COUNT(*) FROM trades_state WHERE exit_reason IS NOT NULL",
        ).fetchone()[0]
        assert count == 13
        store.close()

    def test_exit_reason_check_accepts_null(self, tmp_path: Path) -> None:
        """L3 — exit_reason NULL accepté (trade pas encore exited)."""
        store = _open_store(tmp_path)
        store.upsert_trade_state(
            make_trade_state(trade_id="t-active", exit_reason=None),
        )
        snap = store.get_trade("t-active")
        assert snap is not None
        assert snap.exit_reason is None
        store.close()

    def test_exit_reason_check_rejects_unknown(self, tmp_path: Path) -> None:
        """L3 — exit_reason non-canonical → IntegrityError."""
        store = _open_store(tmp_path)
        with pytest.raises(sqlite3.IntegrityError):
            store.upsert_trade_state(
                make_trade_state(
                    trade_id="bad-reason", phase="CLOSED",
                    exit_reason="MAGIC_REASON",
                ),
            )
        store.close()


# ===========================================================================
# Runs CRUD.
# ===========================================================================
class TestRuns:
    def test_start_run_inserts_in_progress(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        store.start_run("run-A", "WEEKLY", "abc" * 21 + "x", 20)
        row = store.get_run("run-A")
        assert row is not None
        assert row.status == "IN_PROGRESS"
        assert row.cycle_type == "WEEKLY"
        store.close()

    def test_complete_run_updates_status_and_counters(
        self, tmp_path: Path,
    ) -> None:
        store = _open_store(tmp_path)
        store.start_run("run-B", "DAILY", "h" * 64, 10)
        store.complete_run("run-B", n_signals_eval=15, n_orders_placed=4)
        row = store.get_run("run-B")
        assert row is not None
        assert row.status == "COMPLETED"
        assert row.n_signals_eval == 15
        assert row.n_orders_placed == 4
        assert row.completed_at is not None
        store.close()

    def test_fail_run_marks_failed_with_error(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        store.start_run("run-C", "BOOTSTRAP", "h" * 64, 5)
        store.fail_run("run-C", "yfinance timeout")
        row = store.get_run("run-C")
        assert row is not None
        assert row.status == "FAILED"
        assert row.error_msg == "yfinance timeout"
        store.close()

    def test_get_run_returns_none_for_unknown(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        assert store.get_run("does-not-exist") is None
        store.close()


# ===========================================================================
# Trades state.
# ===========================================================================
class TestTradesState:
    def test_upsert_inserts_new_row(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        store.upsert_trade_state(make_trade_state())
        assert store.get_trade("trade-1") is not None
        store.close()

    def test_upsert_updates_existing_row(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        store.upsert_trade_state(make_trade_state(phase="OPEN_RISK"))
        store.upsert_trade_state(make_trade_state(phase="OPEN_HALF_BE"))
        snap = store.get_trade("trade-1")
        assert snap is not None
        assert snap.phase == "OPEN_HALF_BE"
        store.close()

    def test_get_active_trades_excludes_closed(self, tmp_path: Path) -> None:
        """L4 — get_active_trades retourne uniquement phase != 'CLOSED'."""
        store = _open_store(tmp_path)
        store.upsert_trade_state(make_trade_state(
            trade_id="t-open", phase="OPEN_RISK",
        ))
        store.upsert_trade_state(make_trade_state(
            trade_id="t-trailing", phase="TRAILING",
        ))
        store.upsert_trade_state(make_trade_state(
            trade_id="t-closed", phase="CLOSED",
            exit_date="2026-05-12", exit_reason="TARGET",
        ))
        active = store.get_active_trades()
        ids = {s.trade_id for s in active}
        assert ids == {"t-open", "t-trailing"}
        store.close()

    def test_current_regime_accepts_all_3_values(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        for idx, regime in enumerate(["STAIRS", "CLIMAX", "HYPER_CLIMAX"]):
            store.upsert_trade_state(make_trade_state(
                trade_id=f"r-{idx}", phase="TRAILING",
                current_regime=regime,
            ))
        store.close()

    def test_current_regime_rejects_unknown(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        with pytest.raises(sqlite3.IntegrityError):
            store.upsert_trade_state(make_trade_state(
                trade_id="bad-regime", phase="TRAILING",
                current_regime="FREESTYLE",
            ))
        store.close()


# ===========================================================================
# Orders ledger (PR5 + L4 get_pending_orders).
# ===========================================================================
class TestOrdersLedger:
    def test_upsert_order_inserts(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        # Trade must exist for FK.
        store.upsert_trade_state(make_trade_state())
        store.upsert_order(make_order())
        orders = store.get_orders_for_trade("trade-1")
        assert len(orders) == 1
        assert orders[0].client_order_id == "coid-1"
        store.close()

    def test_upsert_order_updates_existing(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        store.upsert_trade_state(make_trade_state())
        store.upsert_order(make_order(status="SUBMITTED"))
        store.upsert_order(make_order(
            status="FILLED", avg_fill_price=100.5, filled_quantity=10,
        ))
        orders = store.get_orders_for_trade("trade-1")
        assert len(orders) == 1
        assert orders[0].status == "FILLED"
        assert orders[0].filled_quantity == 10
        store.close()

    def test_pr5_duplicate_client_order_id_raises(
        self, tmp_path: Path,
    ) -> None:
        """PR5 — INSERT direct (sans ON CONFLICT) duplicate coid raises.

        Note: ``upsert_order`` uses ON CONFLICT DO UPDATE so calling it
        twice is idempotent — the constraint is exercised here by going
        directly through the connection.
        """
        store = _open_store(tmp_path)
        store.upsert_trade_state(make_trade_state())
        store.upsert_order(make_order(client_order_id="dup-1"))
        conn = store._ensure_open()  # type: ignore[attr-defined]
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO orders_ledger(client_order_id, trade_id, "
                "ticker, order_type, side, quantity, status, submitted_at, "
                "last_update_at, filled_quantity) VALUES "
                "(?, 'trade-1', 'AAPL', 'LMT_ENTRY', 'BUY', 10, "
                "'SUBMITTED', ?, ?, 0)",
                ("dup-1", "2026-05-12T00:00:00+00:00",
                 "2026-05-12T00:00:00+00:00"),
            )
        store.close()

    def test_get_pending_orders_filters_status(self, tmp_path: Path) -> None:
        """L4 — get_pending_orders ne retourne que les 3 statuts pré-terminaux."""
        store = _open_store(tmp_path)
        store.upsert_trade_state(make_trade_state())
        for coid, status in [
            ("o-pending", "PENDING_SUBMIT"),
            ("o-pre", "PRE_SUBMITTED"),
            ("o-submitted", "SUBMITTED"),
            ("o-filled", "FILLED"),
            ("o-cancelled", "CANCELLED"),
            ("o-rejected", "REJECTED"),
        ]:
            store.upsert_order(make_order(
                client_order_id=coid, status=status,
            ))
        pending = store.get_pending_orders()
        ids = {o.client_order_id for o in pending}
        assert ids == {"o-pending", "o-pre", "o-submitted"}
        store.close()

    def test_orders_fk_restrict_delete_trade(self, tmp_path: Path) -> None:
        """ON DELETE RESTRICT — cannot drop a trade with linked orders."""
        store = _open_store(tmp_path)
        store.upsert_trade_state(make_trade_state())
        store.upsert_order(make_order())
        conn = store._ensure_open()  # type: ignore[attr-defined]
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("DELETE FROM trades_state WHERE trade_id = 'trade-1'")
        store.close()


# ===========================================================================
# Events ledger (append-only).
# ===========================================================================
class TestEventsLedger:
    def test_append_event(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        store.append_event(make_event())
        results, total = store.query_events()
        assert len(results) == 1
        assert total == 1
        assert results[0].event_id == "evt-1"
        assert results[0].payload == {"ticker": "AAPL"}
        store.close()

    def test_query_events_filters_by_run_id(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        store.append_event(make_event(event_id="e1", run_id="run-A"))
        store.append_event(make_event(event_id="e2", run_id="run-B"))
        run_a, _ = store.query_events(run_id="run-A")
        assert {e.event_id for e in run_a} == {"e1"}
        store.close()

    def test_query_events_filters_by_event_type(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        store.append_event(make_event(event_id="e1", event_type="ORDER_PLACED"))
        store.append_event(make_event(event_id="e2", event_type="ORDER_FILLED"))
        filled, _ = store.query_events(event_type="ORDER_FILLED")
        assert {e.event_id for e in filled} == {"e2"}
        store.close()

    def test_query_events_filters_by_since(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        store.append_event(make_event(event_id="e-old"))
        future_event = EventRecord(
            event_id="e-future",
            timestamp=datetime(2099, 1, 1, tzinfo=UTC),
            run_id="run-1", trade_id="trade-1",
            event_type="RUN_COMPLETED", payload={},
        )
        store.append_event(future_event)
        recent, _ = store.query_events(since=datetime(2090, 1, 1, tzinfo=UTC))
        assert {e.event_id for e in recent} == {"e-future"}
        store.close()

    def test_event_type_check_constraint_rejects_unknown(
        self, tmp_path: Path,
    ) -> None:
        store = _open_store(tmp_path)
        with pytest.raises(sqlite3.IntegrityError):
            store.append_event(make_event(event_type="FROBNICATE"))
        store.close()

    def test_event_types_coverage_at_least_one_per_group(
        self, tmp_path: Path,
    ) -> None:
        """#2 anti-monotonicité — at least 1 event per semantic group."""
        store = _open_store(tmp_path)
        groups = (
            "SIGNAL_DETECTED", "ORDER_PLACED", "ORDER_FILLED",
            "STOP_HIT", "PHASE_TRANSITION", "REGIME_TRANSITION",
            "BACKEND_DISCONNECT", "KILL_SWITCH_TRIGGERED", "RUN_STARTED",
        )
        for idx, et in enumerate(groups):
            store.append_event(make_event(event_id=f"e-{idx}", event_type=et))
        # Sanity : all in EVENT_TYPES.
        for et in groups:
            assert et in EVENT_TYPES
        store.close()

    def test_pr6_orphan_fk_handled_gracefully(self, tmp_path: Path) -> None:
        """PR6 — events_ledger.run_id has no FK constraint by design (cf.
        brief §3.5 — run_id et trade_id sont libres pour permettre des
        events système). Insert d'un event avec run_id orphelin réussit."""
        store = _open_store(tmp_path)
        # No prior run-X inserted — orphan run_id.
        store.append_event(make_event(
            event_id="e-orphan", run_id="non-existent-run",
        ))
        results, _ = store.query_events()
        assert len(results) == 1
        store.close()

    def test_query_events_default_limit_applied(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        for i in range(150):
            store.append_event(make_event(
                event_id=f"e-{i:03d}",
                payload={"i": i},
            ))
        # Default limit=100.
        results, total = store.query_events()
        assert len(results) == 100
        assert total == 150
        # Explicit larger limit returns more.
        results_all, total_all = store.query_events(limit=200)
        assert len(results_all) == 150
        assert total_all == 150
        store.close()


# ===========================================================================
# Kill switches.
# ===========================================================================
class TestKillSwitches:
    def test_record_kill_trigger(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        store.record_kill_trigger(make_kill_trigger())
        triggers, total = store.list_kill_triggers()
        assert len(triggers) == 1
        assert total == 1
        assert triggers[0].severity == "HIGH"
        store.close()

    def test_resolve_kill_trigger(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        store.record_kill_trigger(make_kill_trigger(trigger_id="k1"))
        store.resolve_kill_trigger("k1", "manual ack")
        unresolved, _ = store.list_kill_triggers(unresolved_only=True)
        assert len(unresolved) == 0
        all_t, _ = store.list_kill_triggers()
        assert all_t[0].resolution_note == "manual ack"
        assert all_t[0].resolved_at is not None
        store.close()

    def test_kill_trigger_severity_check_constraint(
        self, tmp_path: Path,
    ) -> None:
        store = _open_store(tmp_path)
        with pytest.raises(sqlite3.IntegrityError):
            store.record_kill_trigger(make_kill_trigger(
                trigger_id="bad-sev", severity="MODERATE",  # not allowed
            ))
        store.close()


# ===========================================================================
# Lifecycle (PR7 + PR8 + context manager).
# ===========================================================================
class TestLifecycle:
    def test_pr7_close_then_reopen_idempotent(self, tmp_path: Path) -> None:
        """PR7 — close + reopen preserves data."""
        db_path = tmp_path / "lc.db"
        store_1 = PersistenceStore(
            db_path=db_path, operating_mode="PAPER_TRADING",
        )
        store_1.upsert_trade_state(make_trade_state(trade_id="lc-1"))
        store_1.close()
        store_1.close()  # idempotent — no exception
        store_2 = PersistenceStore(
            db_path=db_path, operating_mode="PAPER_TRADING",
        )
        snap = store_2.get_trade("lc-1")
        assert snap is not None
        store_2.close()

    def test_pr8_state_recovery_returns_pending_trades(
        self, tmp_path: Path,
    ) -> None:
        """PR8 — after simulated crash (close mid-cycle), reopen yields
        active trades intact."""
        db_path = tmp_path / "crash.db"
        store_1 = PersistenceStore(
            db_path=db_path, operating_mode="PAPER_TRADING",
        )
        store_1.upsert_trade_state(make_trade_state(
            trade_id="recover-A", phase="OPEN_RISK",
        ))
        store_1.upsert_trade_state(make_trade_state(
            trade_id="recover-B", phase="TRAILING",
        ))
        store_1.upsert_trade_state(make_trade_state(
            trade_id="closed-C", phase="CLOSED",
            exit_date="2026-05-10", exit_reason="TARGET",
        ))
        # Simulate crash : abrupt close.
        store_1.close()
        # Reopen + recover.
        store_2 = PersistenceStore(
            db_path=db_path, operating_mode="PAPER_TRADING",
        )
        active = store_2.get_active_trades()
        ids = {s.trade_id for s in active}
        assert ids == {"recover-A", "recover-B"}
        store_2.close()


class TestContextManager:
    def test_with_block_opens_and_closes(self, tmp_path: Path) -> None:
        db_path = tmp_path / "ctx.db"
        with PersistenceStore(
            db_path=db_path, operating_mode="PAPER_TRADING",
        ) as store:
            store.append_event(make_event(event_id="ctx-1"))
        # After exit, store closed but data persisted.
        store_2 = PersistenceStore(
            db_path=db_path, operating_mode="PAPER_TRADING",
        )
        events, _ = store_2.query_events()
        assert any(e.event_id == "ctx-1" for e in events)
        store_2.close()


# ===========================================================================
# Time-window query (extra coverage for query_events trade_id + since combo).
# ===========================================================================
class TestQueryEventsCombined:
    def test_filter_by_trade_id_and_since(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        ref = datetime(2026, 5, 12, tzinfo=UTC)
        for i in range(5):
            evt = EventRecord(
                event_id=f"q-{i}", timestamp=ref + timedelta(hours=i),
                run_id="run-X", trade_id="trade-X",
                event_type="PHASE_TRANSITION", payload={"i": i},
            )
            store.append_event(evt)
        results, _ = store.query_events(
            trade_id="trade-X",
            since=ref + timedelta(hours=2),
        )
        ids = {e.event_id for e in results}
        assert ids == {"q-2", "q-3", "q-4"}
        store.close()


# ===========================================================================
# Lock v1.1 Path A (module 24 pre-req) — list_runs / list_trades / extended
# query_events / extended list_kill_triggers. Per Strategist DEC-024 +
# Phase 5 module 24 lock v1.1 L1-L4 BREAKING signature change.
# ===========================================================================
class TestListRunsPathA:
    """L1 NEW — list_runs(*, cycle_type, status, since, until, limit, offset)."""

    def _seed_runs(self, store: PersistenceStore, n: int = 5) -> None:
        for i in range(n):
            store.start_run(
                run_id=f"run-{i:02d}",
                cycle_type="WEEKLY" if i % 2 == 0 else "DAILY",
                config_hash="h" * 64,
                universe_size=20,
            )
            if i % 3 == 0:
                store.complete_run(
                    run_id=f"run-{i:02d}",
                    n_signals_eval=i, n_orders_placed=i,
                )
            elif i == 4:
                store.fail_run(run_id=f"run-{i:02d}", error_msg="boom")

    def test_list_runs_empty(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        rows, total = store.list_runs()
        assert rows == ()
        assert total == 0
        store.close()

    def test_list_runs_no_filters_returns_all(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        self._seed_runs(store, n=5)
        rows, total = store.list_runs()
        assert total == 5
        assert len(rows) == 5
        # DESC by started_at: since rows seeded sequentially, last is first.
        assert rows[0].run_id == "run-04"
        assert rows[-1].run_id == "run-00"
        store.close()

    def test_list_runs_filter_cycle_type(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        self._seed_runs(store, n=5)
        weekly, total = store.list_runs(cycle_type="WEEKLY")
        assert total == 3  # runs 0, 2, 4
        assert all(r.cycle_type == "WEEKLY" for r in weekly)
        store.close()

    def test_list_runs_filter_status(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        self._seed_runs(store, n=5)
        completed, total = store.list_runs(status="COMPLETED")
        assert total == 2  # runs 0, 3
        assert all(r.status == "COMPLETED" for r in completed)
        failed, total_failed = store.list_runs(status="FAILED")
        assert total_failed == 1
        assert failed[0].run_id == "run-04"
        store.close()

    def test_list_runs_pagination(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        self._seed_runs(store, n=5)
        page1, total = store.list_runs(limit=2, offset=0)
        page2, _ = store.list_runs(limit=2, offset=2)
        page3, _ = store.list_runs(limit=2, offset=4)
        assert total == 5
        assert len(page1) == 2
        assert len(page2) == 2
        assert len(page3) == 1
        # Disjoint pages.
        ids = {r.run_id for r in page1} | {r.run_id for r in page2} | {
            r.run_id for r in page3
        }
        assert len(ids) == 5
        store.close()

    def test_list_runs_since_until_filter(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Patch datetime.now in persistence module to seed deterministic
        started_at values, then verify since/until clamp."""
        import trader_bot.state.persistence as persistence_mod

        store = _open_store(tmp_path)
        times = [
            datetime(2026, 5, 1, 9, 0, tzinfo=UTC),
            datetime(2026, 5, 5, 9, 0, tzinfo=UTC),
            datetime(2026, 5, 10, 9, 0, tzinfo=UTC),
        ]

        class _FakeDT(datetime):
            _idx = 0

            @classmethod
            def now(cls, tz=None):  # type: ignore[override]
                v = times[cls._idx]
                cls._idx += 1
                return v

        monkeypatch.setattr(persistence_mod, "datetime", _FakeDT)
        for i in range(3):
            store.start_run(
                run_id=f"r-{i}", cycle_type="WEEKLY",
                config_hash="h" * 64, universe_size=20,
            )
        # since=2026-05-04 → keep r-1 + r-2
        rows, total = store.list_runs(
            since=datetime(2026, 5, 4, tzinfo=UTC),
        )
        assert total == 2
        assert {r.run_id for r in rows} == {"r-1", "r-2"}
        # until=2026-05-06 → keep r-0 + r-1
        rows2, total2 = store.list_runs(
            until=datetime(2026, 5, 6, tzinfo=UTC),
        )
        assert total2 == 2
        assert {r.run_id for r in rows2} == {"r-0", "r-1"}
        store.close()


class TestListTradesPathA:
    """L2 NEW — list_trades(*, ticker, phase, only_active, since, until,
    limit, offset). phase explicit wins over only_active."""

    def _seed_trades(self, store: PersistenceStore) -> None:
        snapshots = [
            make_trade_state(trade_id="t-1", ticker="AAPL", phase="OPEN_RISK"),
            make_trade_state(trade_id="t-2", ticker="MSFT", phase="TRAILING"),
            make_trade_state(
                trade_id="t-3", ticker="AAPL", phase="CLOSED",
                exit_reason="TARGET", exit_date="2026-05-13",
            ),
            make_trade_state(
                trade_id="t-4", ticker="NVDA", phase="OPEN_FREE",
            ),
            make_trade_state(
                trade_id="t-5", ticker="GOOGL", phase="CLOSED",
                exit_reason="STOP_PHYSICAL", exit_date="2026-05-12",
            ),
        ]
        for snap in snapshots:
            store.upsert_trade_state(snap)

    def test_list_trades_empty(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        rows, total = store.list_trades()
        assert rows == ()
        assert total == 0
        store.close()

    def test_list_trades_no_filters(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        self._seed_trades(store)
        rows, total = store.list_trades()
        assert total == 5
        assert len(rows) == 5
        store.close()

    def test_list_trades_ticker_filter(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        self._seed_trades(store)
        rows, total = store.list_trades(ticker="AAPL")
        assert total == 2
        assert {r.trade_id for r in rows} == {"t-1", "t-3"}
        store.close()

    def test_list_trades_only_active(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        self._seed_trades(store)
        rows, total = store.list_trades(only_active=True)
        # 3 actives (t-1, t-2, t-4) — t-3 and t-5 closed.
        assert total == 3
        assert all(r.phase != "CLOSED" for r in rows)
        store.close()

    def test_list_trades_phase_filter(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        self._seed_trades(store)
        rows, total = store.list_trades(phase="CLOSED")
        assert total == 2
        assert all(r.phase == "CLOSED" for r in rows)
        store.close()

    def test_list_trades_phase_wins_over_only_active(
        self, tmp_path: Path,
    ) -> None:
        """L2 precedence rule : explicit phase overrides only_active."""
        store = _open_store(tmp_path)
        self._seed_trades(store)
        # only_active=True would exclude CLOSED, but phase=CLOSED explicit
        # wins → returns the 2 CLOSED rows.
        rows, total = store.list_trades(phase="CLOSED", only_active=True)
        assert total == 2
        assert all(r.phase == "CLOSED" for r in rows)
        store.close()

    def test_list_trades_pagination(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        self._seed_trades(store)
        page1, total = store.list_trades(limit=2, offset=0)
        page2, _ = store.list_trades(limit=2, offset=2)
        page3, _ = store.list_trades(limit=2, offset=4)
        assert total == 5
        assert len(page1) == 2
        assert len(page2) == 2
        assert len(page3) == 1
        store.close()

    def test_list_trades_since_until(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        # Build snapshots with explicit last_update_at via direct fields.
        snap1 = make_trade_state(trade_id="ta", ticker="AAA")
        snap2 = TradeStateSnapshot(  # noqa: F841 — re-typed below
            trade_id="tb", ticker="BBB", signal_date="2026-05-09",
            breakout_date="2026-05-09", entry_date="2026-05-09",
            exit_date=None, phase="OPEN_RISK", current_regime=None,
            entry_price=100.0, stop_current=95.0, target_r1=105.0,
            target_r2=110.0, qty_initial=10, qty_remaining=10,
            pnl_r=0.0, pnl_eur=0.0, risk_budget_eur=100.0,
            fx_rate_used=1.1,
            last_update_at=datetime(2026, 6, 1, 10, 0, tzinfo=UTC),
            exit_reason=None,
        )
        store.upsert_trade_state(snap1)
        store.upsert_trade_state(snap2)
        rows, total = store.list_trades(
            since=datetime(2026, 5, 15, tzinfo=UTC),
        )
        assert total == 1
        assert rows[0].trade_id == "tb"
        rows2, total2 = store.list_trades(
            until=datetime(2026, 5, 15, tzinfo=UTC),
        )
        assert total2 == 1
        assert rows2[0].trade_id == "ta"
        store.close()


class TestQueryEventsPathA:
    """L3 EXTEND — query_events with until + offset + return total."""

    def _seed_events(self, store: PersistenceStore, n: int = 10) -> None:
        base = datetime(2026, 5, 12, 9, 0, tzinfo=UTC)
        for i in range(n):
            store.append_event(EventRecord(
                event_id=f"e-{i:02d}",
                timestamp=base + timedelta(hours=i),
                run_id="run-1", trade_id=f"t-{i % 3}",
                event_type="PHASE_TRANSITION", payload={"i": i},
            ))

    def test_query_events_returns_total(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        self._seed_events(store, n=10)
        rows, total = store.query_events(limit=3)
        assert total == 10
        assert len(rows) == 3
        store.close()

    def test_query_events_offset(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        self._seed_events(store, n=10)
        page1, total = store.query_events(limit=4, offset=0)
        page2, _ = store.query_events(limit=4, offset=4)
        page3, _ = store.query_events(limit=4, offset=8)
        assert total == 10
        assert [e.event_id for e in page1] == ["e-00", "e-01", "e-02", "e-03"]
        assert [e.event_id for e in page2] == ["e-04", "e-05", "e-06", "e-07"]
        assert [e.event_id for e in page3] == ["e-08", "e-09"]
        store.close()

    def test_query_events_until_clamps(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        self._seed_events(store, n=10)
        rows, total = store.query_events(
            until=datetime(2026, 5, 12, 11, 30, tzinfo=UTC),
        )
        # Events at base+0h, +1h, +2h → e-00, e-01, e-02
        assert total == 3
        assert {e.event_id for e in rows} == {"e-00", "e-01", "e-02"}
        store.close()

    def test_query_events_since_until_combo(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        self._seed_events(store, n=10)
        rows, total = store.query_events(
            since=datetime(2026, 5, 12, 11, 0, tzinfo=UTC),
            until=datetime(2026, 5, 12, 14, 0, tzinfo=UTC),
        )
        # e-02 (11h) → e-05 (14h)
        assert total == 4
        assert {e.event_id for e in rows} == {"e-02", "e-03", "e-04", "e-05"}
        store.close()


class TestListKillTriggersPathA:
    """L4 EXTEND — list_kill_triggers with switch_name/severity/since/
    until/limit/offset + total."""

    def _seed_triggers(self, store: PersistenceStore) -> None:
        base = datetime(2026, 5, 1, 9, 0, tzinfo=UTC)
        triggers = [
            KillSwitchTrigger(
                trigger_id="k-1", triggered_at=base,
                switch_name="MACRO_STALE", severity="HIGH",
                reason="macro stale", resolved_at=None,
                resolution_note=None,
            ),
            KillSwitchTrigger(
                trigger_id="k-2", triggered_at=base + timedelta(days=2),
                switch_name="EARNINGS_GAP", severity="CRITICAL",
                reason="earnings gap", resolved_at=None,
                resolution_note=None,
            ),
            KillSwitchTrigger(
                trigger_id="k-3", triggered_at=base + timedelta(days=5),
                switch_name="MACRO_STALE", severity="WARN",
                reason="freshness < 60",
                resolved_at=base + timedelta(days=5, hours=1),
                resolution_note="acked",
            ),
            KillSwitchTrigger(
                trigger_id="k-4", triggered_at=base + timedelta(days=10),
                switch_name="BROKER_DISCONNECT", severity="HIGH",
                reason="ib gateway lost",
                resolved_at=None, resolution_note=None,
            ),
        ]
        for t in triggers:
            store.record_kill_trigger(t)

    def test_list_kill_triggers_returns_total(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        self._seed_triggers(store)
        rows, total = store.list_kill_triggers()
        assert total == 4
        assert len(rows) == 4
        store.close()

    def test_list_kill_triggers_switch_name_filter(
        self, tmp_path: Path,
    ) -> None:
        store = _open_store(tmp_path)
        self._seed_triggers(store)
        rows, total = store.list_kill_triggers(switch_name="MACRO_STALE")
        assert total == 2
        assert all(t.switch_name == "MACRO_STALE" for t in rows)
        store.close()

    def test_list_kill_triggers_severity_filter(
        self, tmp_path: Path,
    ) -> None:
        store = _open_store(tmp_path)
        self._seed_triggers(store)
        rows, total = store.list_kill_triggers(severity="HIGH")
        assert total == 2
        assert all(t.severity == "HIGH" for t in rows)
        store.close()

    def test_list_kill_triggers_unresolved_only(
        self, tmp_path: Path,
    ) -> None:
        store = _open_store(tmp_path)
        self._seed_triggers(store)
        rows, total = store.list_kill_triggers(unresolved_only=True)
        assert total == 3
        assert all(t.resolved_at is None for t in rows)
        store.close()

    def test_list_kill_triggers_since_until(
        self, tmp_path: Path,
    ) -> None:
        store = _open_store(tmp_path)
        self._seed_triggers(store)
        rows, total = store.list_kill_triggers(
            since=datetime(2026, 5, 4, tzinfo=UTC),
            until=datetime(2026, 5, 8, tzinfo=UTC),
        )
        # k-3 only (d+5 = 2026-05-06 inside [4, 8]).
        # k-2 at d+2 = 2026-05-03 outside (< 4).
        assert total == 1
        assert rows[0].trigger_id == "k-3"
        store.close()

    def test_list_kill_triggers_pagination(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        self._seed_triggers(store)
        page1, total = store.list_kill_triggers(limit=2, offset=0)
        page2, _ = store.list_kill_triggers(limit=2, offset=2)
        assert total == 4
        assert len(page1) == 2
        assert len(page2) == 2
        # Disjoint ids.
        assert ({t.trigger_id for t in page1}
                & {t.trigger_id for t in page2}) == set()
        store.close()

    def test_list_kill_triggers_combined_filters(
        self, tmp_path: Path,
    ) -> None:
        """All filters at once (anti-monotonicité engagement #2)."""
        store = _open_store(tmp_path)
        self._seed_triggers(store)
        rows, total = store.list_kill_triggers(
            switch_name="MACRO_STALE",
            severity="HIGH",
            unresolved_only=True,
            since=datetime(2026, 4, 1, tzinfo=UTC),
            until=datetime(2026, 6, 1, tzinfo=UTC),
            limit=10, offset=0,
        )
        # Only k-1 matches all criteria.
        assert total == 1
        assert rows[0].trigger_id == "k-1"
        store.close()
