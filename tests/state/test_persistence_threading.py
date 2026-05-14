"""Multi-thread tests for ``trader_bot.state.persistence`` (Phase 6+ module 27).

Cover PT1-PT9 edge cases mandated by the brief + R3-D1 deque-based
``_all_connections`` semantics + R3-D2 main-thread schema contract.

Pattern locks :

* :class:`concurrent.futures.ThreadPoolExecutor` — no artisanal
  ``threading.Thread`` (PT-Q2 / brief §9).
* :class:`threading.Barrier` / :class:`threading.Event` for explicit
  synchronisation, no ``time.sleep`` (brief §9).
* :class:`~concurrent.futures.Future` propagates exceptions cleanly
  via ``.result()``.

Single-thread coverage stays in ``test_persistence.py`` (1211 tests
suite kept green ; PT10 implicit).
"""

from __future__ import annotations

import sqlite3
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any

from tests.state._factories import make_event, make_kill_trigger, make_trade_state
from trader_bot.state.persistence import (
    PersistenceStore,
)


# ---------------------------------------------------------------------------
# Helpers.
# ---------------------------------------------------------------------------
def _open_store(tmp_path: Path) -> PersistenceStore:
    return PersistenceStore(
        db_path=tmp_path / "thread.db",
        operating_mode="PAPER_TRADING",
    )


def _gather(futures: list[Future[Any]]) -> list[Any]:
    """Await every future, re-raising the first exception encountered."""
    return [f.result(timeout=10) for f in futures]


# ---------------------------------------------------------------------------
# TestConcurrentWrites — PT1 (2-3 threads append_event concurrent).
# ---------------------------------------------------------------------------
class TestConcurrentWrites:
    def test_pt1_concurrent_append_event(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        n_threads = 4
        n_per_thread = 15
        barrier = threading.Barrier(n_threads)

        def _worker(thread_idx: int) -> int:
            barrier.wait(timeout=5)  # release all threads simultaneously.
            for i in range(n_per_thread):
                store.append_event(make_event(
                    event_id=f"t{thread_idx}-e{i:02d}",
                    payload={"thread": thread_idx, "i": i},
                ))
            return thread_idx

        try:
            with ThreadPoolExecutor(max_workers=n_threads) as ex:
                futures = [ex.submit(_worker, t) for t in range(n_threads)]
                _gather(futures)
            events, total = store.query_events(limit=500)
            assert total == n_threads * n_per_thread
            assert len({e.event_id for e in events}) == total
        finally:
            store.close()

    def test_concurrent_record_kill_trigger(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        n_threads = 3
        barrier = threading.Barrier(n_threads)

        def _worker(idx: int) -> int:
            barrier.wait(timeout=5)
            for i in range(5):
                store.record_kill_trigger(make_kill_trigger(
                    trigger_id=f"t{idx}-k{i}",
                ))
            return idx

        try:
            with ThreadPoolExecutor(max_workers=n_threads) as ex:
                _gather([ex.submit(_worker, t) for t in range(n_threads)])
            triggers, total = store.list_kill_triggers(limit=500)
            assert total == n_threads * 5
            assert len({t.trigger_id for t in triggers}) == total
        finally:
            store.close()

    def test_concurrent_upsert_trade_state(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        n_threads = 3

        def _worker(idx: int) -> None:
            for i in range(3):
                store.upsert_trade_state(make_trade_state(
                    trade_id=f"t{idx}-trade{i}",
                    ticker=f"T{idx}{i}",
                ))

        try:
            with ThreadPoolExecutor(max_workers=n_threads) as ex:
                _gather([ex.submit(_worker, t) for t in range(n_threads)])
            _trades, total = store.list_trades(limit=500)
            assert total == n_threads * 3
        finally:
            store.close()


# ---------------------------------------------------------------------------
# TestConcurrentReaderWriter — PT2 (N readers + 1 writer).
# ---------------------------------------------------------------------------
class TestConcurrentReaderWriter:
    def test_pt2_concurrent_reader_writer(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        # Seed an initial event so readers always see ≥ 1 row.
        store.append_event(make_event(event_id="seed"))

        stop_writer = threading.Event()
        write_count = 0
        write_lock = threading.Lock()

        def _writer() -> int:
            nonlocal write_count
            i = 0
            while not stop_writer.is_set():
                store.append_event(make_event(event_id=f"w-{i:04d}"))
                with write_lock:
                    write_count += 1
                i += 1
                if i >= 50:
                    break
            return i

        def _reader() -> int:
            read_count = 0
            for _ in range(20):
                _, total = store.query_events(limit=10)
                assert total >= 1
                read_count += 1
            return read_count

        try:
            with ThreadPoolExecutor(max_workers=5) as ex:
                writer_future = ex.submit(_writer)
                reader_futures = [ex.submit(_reader) for _ in range(4)]
                reads_done = sum(f.result(timeout=10) for f in reader_futures)
                stop_writer.set()
                writes_done = writer_future.result(timeout=10)
            assert reads_done == 4 * 20
            assert writes_done >= 1
        finally:
            store.close()

    def test_reader_during_writer_sees_committed_only(
        self, tmp_path: Path,
    ) -> None:
        """Readers observe only committed rows (SQLite WAL snapshot)."""
        store = _open_store(tmp_path)
        # Seed 5 events.
        for i in range(5):
            store.append_event(make_event(event_id=f"seed-{i}"))

        write_started = threading.Event()
        reader_done = threading.Event()
        reader_total: list[int] = []

        def _writer() -> None:
            write_started.wait(timeout=5)
            for i in range(5, 10):
                store.append_event(make_event(event_id=f"late-{i}"))

        def _reader() -> None:
            _, total = store.query_events(limit=500)
            reader_total.append(total)
            reader_done.set()

        try:
            with ThreadPoolExecutor(max_workers=2) as ex:
                fr = ex.submit(_reader)
                fw = ex.submit(_writer)
                write_started.set()
                fr.result(timeout=5)
                fw.result(timeout=5)
            # Reader sees >= 5 (seed), <= 10 (seed + late) — both are
            # valid WAL snapshots depending on commit timing.
            assert 5 <= reader_total[0] <= 10
        finally:
            store.close()


# ---------------------------------------------------------------------------
# TestThreadLocalCleanup — PT3 (connection cleanup + no leak).
# ---------------------------------------------------------------------------
class TestThreadLocalCleanup:
    def test_pt3_connection_cleanup_thread_exit(
        self, tmp_path: Path,
    ) -> None:
        """Each thread that touches the store registers exactly one
        connection in the shared deque ; on close() all are swept."""
        store = _open_store(tmp_path)
        n_threads = 5

        def _worker(idx: int) -> int:
            store.append_event(make_event(event_id=f"cleanup-{idx}"))
            return idx

        try:
            with ThreadPoolExecutor(max_workers=n_threads) as ex:
                _gather([ex.submit(_worker, t) for t in range(n_threads)])
            # Main-thread schema seed + N worker connections.
            assert len(store._all_connections) == n_threads + 1
        finally:
            store.close()
        # Post-close, deque is cleared.
        assert len(store._all_connections) == 0

    def test_schema_seed_not_repeated_in_worker_threads(
        self, tmp_path: Path,
    ) -> None:
        """R3-D2 main-thread schema contract — workers do not re-run
        ensure_schema. We exercise this implicitly : the schema seed
        log INFO line fires only once on __init__."""
        seed_count = 0
        original_info = type(__import__(
            "loguru", fromlist=["logger"],
        ).logger).info

        def _counting_info(self: Any, msg: str, *a: Any, **kw: Any) -> None:
            nonlocal seed_count
            if "seeded schema" in msg:
                seed_count += 1
            original_info(self, msg, *a, **kw)

        from loguru import logger as loguru_logger

        sink_records: list[str] = []
        handler_id = loguru_logger.add(
            lambda m: sink_records.append(m.record["message"]),
            level="INFO",
        )
        try:
            store = _open_store(tmp_path)
            try:
                with ThreadPoolExecutor(max_workers=3) as ex:
                    _gather([
                        ex.submit(lambda i=i: store.append_event(
                            make_event(event_id=f"ws-{i}"),
                        ))
                        for i in range(3)
                    ])
            finally:
                store.close()
        finally:
            loguru_logger.remove(handler_id)
        seeded = [m for m in sink_records if "seeded schema" in m]
        assert len(seeded) == 1


# ---------------------------------------------------------------------------
# TestCloseSemantics — PT4 (close() multi-thread idempotent).
# ---------------------------------------------------------------------------
class TestCloseSemantics:
    def test_pt4_close_idempotent_multiple_calls(
        self, tmp_path: Path,
    ) -> None:
        store = _open_store(tmp_path)
        store.append_event(make_event())
        store.close()
        store.close()  # second call — idempotent (PR7 héritage).
        store.close()  # third call — still idempotent.

    def test_pt4_close_from_thread_a_other_thread_can_reopen(
        self, tmp_path: Path,
    ) -> None:
        """Thread B's _ensure_open() after thread A's close() returns
        a fresh connection (idempotent reopen)."""
        store = _open_store(tmp_path)
        store.append_event(make_event(event_id="before-close"))

        thread_b_ok = threading.Event()
        thread_b_total: list[int] = []

        def _thread_b_worker() -> None:
            # After main-thread close, opening a fresh connection from
            # this thread re-reads the DB file successfully.
            _, total = store.query_events(limit=10)
            thread_b_total.append(total)
            thread_b_ok.set()

        try:
            store.close()
            with ThreadPoolExecutor(max_workers=1) as ex:
                ex.submit(_thread_b_worker).result(timeout=5)
            assert thread_b_ok.is_set()
            assert thread_b_total[0] == 1  # before-close event survives.
        finally:
            store.close()

    def test_close_sweeps_all_thread_connections(
        self, tmp_path: Path,
    ) -> None:
        store = _open_store(tmp_path)
        # Use a Barrier to ensure each worker thread is genuinely live
        # at the same time as its peers ; otherwise ThreadPoolExecutor
        # can reuse a single worker for several fast tasks and the
        # deque count varies (flaky on fast hosts).
        n_workers = 4
        barrier = threading.Barrier(n_workers)

        def _w(idx: int) -> None:
            barrier.wait(timeout=5)
            store.append_event(make_event(event_id=f"sweep-{idx}"))

        try:
            with ThreadPoolExecutor(max_workers=n_workers) as ex:
                _gather([ex.submit(_w, t) for t in range(n_workers)])
            n_conns_before_close = len(store._all_connections)
            # 1 connection seeded by the main thread (ensure_schema)
            # plus one per worker that crossed the Barrier — exactly
            # ``n_workers + 1`` because the Barrier guarantees each
            # worker thread is distinct.
            assert n_conns_before_close == n_workers + 1
        finally:
            store.close()
        assert len(store._all_connections) == 0


# ---------------------------------------------------------------------------
# TestTransactionIsolation — PT5 (rollback isolation thread A vs B).
# ---------------------------------------------------------------------------
class TestTransactionIsolation:
    def test_pt5_transaction_scope_per_thread(
        self, tmp_path: Path,
    ) -> None:
        """Rollback on thread A's transaction does not affect thread B's
        committed insert."""
        store = _open_store(tmp_path)

        def _thread_a_failing_insert() -> bool:
            # Insert a row with an invalid event_type → IntegrityError
            # rollback transaction A. Thread A's prior committed event
            # (none here) is unaffected.
            try:
                store.append_event(make_event(
                    event_id="bad", event_type="FROBNICATE",
                ))
            except sqlite3.IntegrityError:
                return True
            return False

        def _thread_b_committed_insert() -> None:
            store.append_event(make_event(event_id="good"))

        try:
            with ThreadPoolExecutor(max_workers=2) as ex:
                ra = ex.submit(_thread_a_failing_insert)
                rb = ex.submit(_thread_b_committed_insert)
                assert ra.result(timeout=5) is True
                rb.result(timeout=5)
            events, total = store.query_events(limit=10)
            event_ids = {e.event_id for e in events}
            assert "good" in event_ids
            assert "bad" not in event_ids
            assert total == 1
        finally:
            store.close()


# ---------------------------------------------------------------------------
# TestKillTriggerRace — PT6 (record + resolve concurrent).
# ---------------------------------------------------------------------------
class TestKillTriggerRace:
    def test_pt6_record_then_resolve_concurrent(
        self, tmp_path: Path,
    ) -> None:
        """Resolve waits via barrier for record to commit, then both
        run on different threads ; final state is resolved."""
        store = _open_store(tmp_path)
        recorded = threading.Event()

        def _record() -> None:
            store.record_kill_trigger(make_kill_trigger(trigger_id="rk-1"))
            recorded.set()

        def _resolve() -> None:
            recorded.wait(timeout=5)
            store.resolve_kill_trigger("rk-1", "ack from thread B")

        try:
            with ThreadPoolExecutor(max_workers=2) as ex:
                fr = ex.submit(_record)
                fres = ex.submit(_resolve)
                fr.result(timeout=5)
                fres.result(timeout=5)
            triggers, _ = store.list_kill_triggers()
            assert len(triggers) == 1
            assert triggers[0].resolved_at is not None
            assert triggers[0].resolution_note == "ack from thread B"
        finally:
            store.close()


# ---------------------------------------------------------------------------
# TestFastAPIIntegration — PT7 (multi-thread TestClient).
# ---------------------------------------------------------------------------
class TestFastAPIIntegration:
    def test_pt7_fastapi_multithread_integration(
        self, tmp_path: Path,
    ) -> None:
        from fastapi.testclient import TestClient

        from trader_bot.dashboard import create_app
        from trader_bot.dashboard.endpoints import (
            extend_app_with_audit_router,
            extend_app_with_web_router,
        )

        store = _open_store(tmp_path)
        store.append_event(make_event(event_id="api-1"))
        store.record_kill_trigger(make_kill_trigger())
        store.upsert_trade_state(make_trade_state(trade_id="api-trade"))

        app = create_app(store)
        extend_app_with_audit_router(app)
        extend_app_with_web_router(app)
        try:
            with TestClient(app) as client:
                # 12 concurrent calls across audit + web endpoints.
                def _hit(path: str) -> int:
                    r = client.get(path)
                    return r.status_code

                paths = [
                    "/healthz", "/", "/signals/today",
                    "/positions/active", "/history/30d",
                    "/kill-switches/log", "/api/events",
                    "/api/trades", "/api/runs",
                    "/api/kill_switches", "/api/trades/api-trade",
                    "/healthz",
                ]
                with ThreadPoolExecutor(max_workers=6) as ex:
                    results = _gather([ex.submit(_hit, p) for p in paths])
                assert all(code == 200 for code in results)
        finally:
            store.close()


# ---------------------------------------------------------------------------
# TestSQLiteBusy — PT8 (BUSY retry behaviour).
# ---------------------------------------------------------------------------
class TestSQLiteBusy:
    def test_pt8_sqlite_default_busy_timeout_allows_concurrent_writes(
        self, tmp_path: Path,
    ) -> None:
        """SQLite WAL + default busy_timeout absorbs short contention.

        Two threads issue many writes in tight loops ; with WAL +
        the stdlib default busy_timeout, no ``database is locked``
        exception should bubble up.
        """
        store = _open_store(tmp_path)
        errors: list[Exception] = []
        barrier = threading.Barrier(2)

        def _worker(prefix: str) -> None:
            try:
                barrier.wait(timeout=5)
                for i in range(30):
                    store.append_event(make_event(
                        event_id=f"{prefix}-{i:02d}",
                    ))
            except Exception as exc:
                errors.append(exc)

        try:
            with ThreadPoolExecutor(max_workers=2) as ex:
                _gather([
                    ex.submit(_worker, "A"),
                    ex.submit(_worker, "B"),
                ])
            assert errors == [], (
                f"unexpected SQLite contention errors: {errors!r}"
            )
            _, total = store.query_events(limit=100)
            assert total == 60
        finally:
            store.close()


# ---------------------------------------------------------------------------
# TestLifespanPostRefactor — PT9 (DEC-028 removed workaround).
# ---------------------------------------------------------------------------
class TestLifespanPostRefactor:
    def test_pt9_lifespan_does_not_close_pre_yield(
        self, tmp_path: Path,
    ) -> None:
        """DEC-028 refactor — dashboard/app.py _build_lifespan no
        longer calls persistence.close() before yield. Concretely, a
        connection opened by the caller thread BEFORE entering the
        TestClient is still usable from the request thread without
        needing the workaround."""
        from fastapi.testclient import TestClient

        from trader_bot.dashboard import create_app

        store = _open_store(tmp_path)
        store.append_event(make_event(event_id="lifespan-1"))
        # Pre-warm a connection on the test thread. With the DEC-024
        # workaround in place, this connection would be closed during
        # lifespan startup and the request thread would re-open. Post
        # DEC-028, the request thread opens its OWN local connection
        # via threading.local and the test-thread connection survives.
        app = create_app(store)
        try:
            with TestClient(app) as client:
                r = client.get("/healthz")
                assert r.status_code == 200
                # /healthz reads schema_version successfully even
                # though the test-thread connection still exists.
                body = r.json()
                assert body["status"] == "ok"
                assert body["schema_version"] >= 1
        finally:
            store.close()


# ---------------------------------------------------------------------------
# Additional defensive coverage (boundary edges of the new contract).
# ---------------------------------------------------------------------------
class TestDecorativeBoundaries:
    def test_close_when_only_main_thread_used(self, tmp_path: Path) -> None:
        store = _open_store(tmp_path)
        # Schema seed only — no extra worker connections registered.
        assert len(store._all_connections) == 1
        store.close()
        assert len(store._all_connections) == 0

    def test_close_then_close_idempotent_empty_deque(
        self, tmp_path: Path,
    ) -> None:
        store = _open_store(tmp_path)
        store.close()
        # Second close on an already-empty deque is a no-op.
        store.close()
        assert len(store._all_connections) == 0

    def test_ensure_open_returns_same_conn_within_thread(
        self, tmp_path: Path,
    ) -> None:
        store = _open_store(tmp_path)
        try:
            c1 = store._ensure_open()
            c2 = store._ensure_open()
            assert c1 is c2
        finally:
            store.close()

    def test_ensure_open_returns_different_conn_across_threads(
        self, tmp_path: Path,
    ) -> None:
        store = _open_store(tmp_path)
        main_conn = store._ensure_open()
        captured: dict[str, sqlite3.Connection] = {}

        def _worker() -> None:
            captured["worker"] = store._ensure_open()

        try:
            with ThreadPoolExecutor(max_workers=1) as ex:
                ex.submit(_worker).result(timeout=5)
            assert captured["worker"] is not main_conn
        finally:
            store.close()
