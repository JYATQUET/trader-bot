"""Tests for ``trader_bot.dashboard.endpoints.audit`` (Phase 5 module 24).

Cover AU1-AU10 cas extrêmes + 25+ tests :

* :class:`TestExtension` — AU10 helper mount.
* :class:`TestEvents` — AU1, AU2, AU3 + filters/pagination.
* :class:`TestTrades` — AU4, AU5 + by_id 200/404 + phase precedence.
* :class:`TestRuns` — AU6 + by_id 200/404 + pagination.
* :class:`TestKillSwitches` — AU7 + filters/pagination.
* :class:`TestValidation` — AU8 limit > 500 → 422.
* :class:`TestErrorHandling` — AU9 PersistenceError → 500.
* :class:`TestPydanticConversion` — dataclass → response model + signal
  date str→date coercion (AU-Q10).

Engagement #2 (anti-monotonicité) : 5 endpoints x paginate x filters
x success/404/500.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.dashboard._factories import (
    make_persistence,
    make_seeded_persistence,
)
from trader_bot.dashboard import create_app
from trader_bot.dashboard.endpoints import (
    audit_router,
    extend_app_with_audit_router,
)
from trader_bot.dashboard.endpoints.audit import (
    EventResponse,
    KillSwitchTriggerResponse,
    PaginatedResponse,
    RunResponse,
    _event_to_response,
    _kill_to_response,
    _run_to_response,
    _trade_to_response,
)
from trader_bot.state.persistence import (
    EventRecord,
    KillSwitchTrigger,
    PersistenceError,
    TradeStateSnapshot,
)


# ---------------------------------------------------------------------------
# Fixtures.
# ---------------------------------------------------------------------------
@pytest.fixture()
def seeded_persistence(tmp_path: Path) -> Any:
    store = make_seeded_persistence(tmp_path)
    yield store
    store.close()


@pytest.fixture()
def empty_persistence(tmp_path: Path) -> Any:
    store = make_persistence(tmp_path, db_name="empty.db")
    yield store
    store.close()


@pytest.fixture()
def seeded_client(seeded_persistence: Any) -> Any:
    app = create_app(seeded_persistence)
    extend_app_with_audit_router(app)
    with TestClient(app) as client:
        yield client


@pytest.fixture()
def empty_client(empty_persistence: Any) -> Any:
    app = create_app(empty_persistence)
    extend_app_with_audit_router(app)
    with TestClient(app) as client:
        yield client


# ---------------------------------------------------------------------------
# TestExtension.
# ---------------------------------------------------------------------------
class TestExtension:
    """AU10 — extend_app_with_audit_router mounts the routes."""

    def test_au10_extension_mounts_routes(
        self, empty_persistence: Any,
    ) -> None:
        app = create_app(empty_persistence)
        # Before extension: no /api routes.
        before = {getattr(r, "path", None) for r in app.routes}
        assert "/api/events" not in before
        extend_app_with_audit_router(app)
        after = {getattr(r, "path", None) for r in app.routes}
        assert {
            "/api/events", "/api/trades", "/api/trades/{trade_id}",
            "/api/runs", "/api/runs/{run_id}", "/api/kill_switches",
        }.issubset(after)

    def test_audit_router_prefix_and_tags(self) -> None:
        assert audit_router.prefix == "/api"
        # Each route advertises the "audit" tag.
        for route in audit_router.routes:
            assert "audit" in getattr(route, "tags", [])


# ---------------------------------------------------------------------------
# TestEvents.
# ---------------------------------------------------------------------------
class TestEvents:
    """AU1-AU3 + filters/pagination combinatorics."""

    def test_au1_events_empty_returns_empty_list(
        self, empty_client: Any,
    ) -> None:
        r = empty_client.get("/api/events")
        assert r.status_code == 200
        body = r.json()
        assert body["items"] == []
        assert body["total"] == 0
        assert body["limit"] == 50
        assert body["offset"] == 0

    def test_au2_events_with_filters(self, seeded_client: Any) -> None:
        # Filter by event_type.
        r = seeded_client.get(
            "/api/events", params={"event_type": "SIGNAL_DETECTED"},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["total"] == 1
        assert body["items"][0]["event_type"] == "SIGNAL_DETECTED"

    def test_events_filter_by_run_id(self, seeded_client: Any) -> None:
        r = seeded_client.get("/api/events", params={"run_id": "run-00"})
        assert r.status_code == 200
        body = r.json()
        assert body["total"] >= 1
        for item in body["items"]:
            assert item["run_id"] == "run-00"

    def test_events_filter_by_trade_id(self, seeded_client: Any) -> None:
        r = seeded_client.get(
            "/api/events", params={"trade_id": "trade-00"},
        )
        assert r.status_code == 200
        assert all(
            it["trade_id"] == "trade-00" for it in r.json()["items"]
        )

    def test_events_since_until(self, seeded_client: Any) -> None:
        r = seeded_client.get(
            "/api/events",
            params={
                "since": "2026-05-12T10:30:00+00:00",
                "until": "2026-05-12T13:30:00+00:00",
            },
        )
        assert r.status_code == 200
        # Hours 1h+(within range)..4h+ included → 3 rows expected.
        assert r.json()["total"] == 3

    def test_au3_events_pagination(self, seeded_client: Any) -> None:
        page1 = seeded_client.get(
            "/api/events", params={"limit": 2, "offset": 0},
        ).json()
        page2 = seeded_client.get(
            "/api/events", params={"limit": 2, "offset": 2},
        ).json()
        page3 = seeded_client.get(
            "/api/events", params={"limit": 2, "offset": 4},
        ).json()
        assert page1["total"] == 6
        assert page2["total"] == 6
        assert len(page1["items"]) == 2
        assert len(page2["items"]) == 2
        assert len(page3["items"]) == 2
        # Disjoint events.
        ids = (
            {i["event_id"] for i in page1["items"]}
            | {i["event_id"] for i in page2["items"]}
            | {i["event_id"] for i in page3["items"]}
        )
        assert len(ids) == 6


# ---------------------------------------------------------------------------
# TestTrades.
# ---------------------------------------------------------------------------
class TestTrades:
    """AU4 only_active + AU5 by_id 404 + pagination + phase precedence."""

    def test_au4_trades_active_filter(self, seeded_client: Any) -> None:
        r = seeded_client.get("/api/trades", params={"only_active": True})
        assert r.status_code == 200
        body = r.json()
        # 3 actives out of 4 seeded (trade-03 is CLOSED).
        assert body["total"] == 3
        assert all(it["phase"] != "CLOSED" for it in body["items"])

    def test_trades_no_filter_returns_all(self, seeded_client: Any) -> None:
        r = seeded_client.get("/api/trades")
        body = r.json()
        assert body["total"] == 4
        assert len(body["items"]) == 4

    def test_trades_ticker_filter(self, seeded_client: Any) -> None:
        r = seeded_client.get("/api/trades", params={"ticker": "AAPL"})
        body = r.json()
        # AAPL on trade-00 and trade-03.
        assert body["total"] == 2
        assert all(it["ticker"] == "AAPL" for it in body["items"])

    def test_trades_phase_wins_over_only_active(
        self, seeded_client: Any,
    ) -> None:
        # L2 precedence: explicit phase=CLOSED returns CLOSED even with
        # only_active=True (which would normally filter out CLOSED).
        r = seeded_client.get(
            "/api/trades",
            params={"phase": "CLOSED", "only_active": True},
        )
        body = r.json()
        assert body["total"] == 1
        assert body["items"][0]["phase"] == "CLOSED"

    def test_au5_trade_not_found_404(self, seeded_client: Any) -> None:
        r = seeded_client.get("/api/trades/does-not-exist")
        assert r.status_code == 404
        assert "not found" in r.json()["detail"]

    def test_trade_by_id_200(self, seeded_client: Any) -> None:
        r = seeded_client.get("/api/trades/trade-00")
        assert r.status_code == 200
        body = r.json()
        assert body["trade_id"] == "trade-00"
        # signal_date coerced str → date ISO format.
        assert body["signal_date"] == "2026-05-09"

    def test_trades_pagination(self, seeded_client: Any) -> None:
        page1 = seeded_client.get(
            "/api/trades", params={"limit": 2, "offset": 0},
        ).json()
        page2 = seeded_client.get(
            "/api/trades", params={"limit": 2, "offset": 2},
        ).json()
        assert page1["total"] == 4
        assert len(page1["items"]) == 2
        assert len(page2["items"]) == 2
        assert ({i["trade_id"] for i in page1["items"]}
                & {i["trade_id"] for i in page2["items"]}) == set()


# ---------------------------------------------------------------------------
# TestRuns.
# ---------------------------------------------------------------------------
class TestRuns:
    """AU6 filter status + by_id 200/404 + pagination."""

    def test_au6_runs_filter_status(self, seeded_client: Any) -> None:
        r = seeded_client.get("/api/runs", params={"status": "COMPLETED"})
        assert r.status_code == 200
        body = r.json()
        assert body["total"] == 1
        assert body["items"][0]["run_id"] == "run-00"
        assert body["items"][0]["status"] == "COMPLETED"

    def test_runs_filter_cycle_type(self, seeded_client: Any) -> None:
        r = seeded_client.get(
            "/api/runs", params={"cycle_type": "WEEKLY"},
        )
        body = r.json()
        assert body["total"] == 1
        assert body["items"][0]["cycle_type"] == "WEEKLY"

    def test_runs_no_filters(self, seeded_client: Any) -> None:
        r = seeded_client.get("/api/runs")
        body = r.json()
        assert body["total"] == 3
        assert len(body["items"]) == 3

    def test_run_by_id_200(self, seeded_client: Any) -> None:
        r = seeded_client.get("/api/runs/run-00")
        assert r.status_code == 200
        body = r.json()
        assert body["run_id"] == "run-00"
        assert body["status"] == "COMPLETED"
        assert body["n_signals_eval"] == 2

    def test_run_by_id_404(self, seeded_client: Any) -> None:
        r = seeded_client.get("/api/runs/unknown")
        assert r.status_code == 404
        assert "not found" in r.json()["detail"]

    def test_runs_pagination(self, seeded_client: Any) -> None:
        page1 = seeded_client.get(
            "/api/runs", params={"limit": 2, "offset": 0},
        ).json()
        page2 = seeded_client.get(
            "/api/runs", params={"limit": 2, "offset": 2},
        ).json()
        assert page1["total"] == 3
        assert len(page1["items"]) == 2
        assert len(page2["items"]) == 1


# ---------------------------------------------------------------------------
# TestKillSwitches.
# ---------------------------------------------------------------------------
class TestKillSwitches:
    """AU7 only_unresolved + severity + switch_name + pagination."""

    def test_au7_kill_switches_unresolved(
        self, seeded_client: Any,
    ) -> None:
        r = seeded_client.get(
            "/api/kill_switches", params={"only_unresolved": True},
        )
        assert r.status_code == 200
        body = r.json()
        # kill-01 + kill-03 unresolved (kill-02 resolved).
        assert body["total"] == 2
        assert all(it["resolved_at"] is None for it in body["items"])

    def test_kill_switches_severity_filter(
        self, seeded_client: Any,
    ) -> None:
        r = seeded_client.get(
            "/api/kill_switches", params={"severity": "CRITICAL"},
        )
        body = r.json()
        assert body["total"] == 1
        assert body["items"][0]["severity"] == "CRITICAL"

    def test_kill_switches_switch_name_filter(
        self, seeded_client: Any,
    ) -> None:
        r = seeded_client.get(
            "/api/kill_switches", params={"switch_name": "MACRO_STALE"},
        )
        body = r.json()
        assert body["total"] == 1
        assert body["items"][0]["switch_name"] == "MACRO_STALE"

    def test_kill_switches_no_filters(self, seeded_client: Any) -> None:
        r = seeded_client.get("/api/kill_switches")
        body = r.json()
        assert body["total"] == 3
        assert len(body["items"]) == 3

    def test_kill_switches_pagination(self, seeded_client: Any) -> None:
        page1 = seeded_client.get(
            "/api/kill_switches", params={"limit": 2, "offset": 0},
        ).json()
        page2 = seeded_client.get(
            "/api/kill_switches", params={"limit": 2, "offset": 2},
        ).json()
        assert page1["total"] == 3
        assert len(page1["items"]) == 2
        assert len(page2["items"]) == 1


# ---------------------------------------------------------------------------
# TestValidation.
# ---------------------------------------------------------------------------
class TestValidation:
    """AU8 limit > 500 → 422 + invalid query params."""

    def test_au8_limit_too_high_422(self, seeded_client: Any) -> None:
        r = seeded_client.get("/api/events", params={"limit": 501})
        assert r.status_code == 422

    def test_limit_zero_422(self, seeded_client: Any) -> None:
        r = seeded_client.get("/api/events", params={"limit": 0})
        assert r.status_code == 422

    def test_negative_offset_422(self, seeded_client: Any) -> None:
        r = seeded_client.get("/api/events", params={"offset": -1})
        assert r.status_code == 422

    def test_invalid_datetime_422(self, seeded_client: Any) -> None:
        r = seeded_client.get(
            "/api/events", params={"since": "not-a-datetime"},
        )
        assert r.status_code == 422

    def test_invalid_run_status_422(self, seeded_client: Any) -> None:
        r = seeded_client.get("/api/runs", params={"status": "MAYBE"})
        assert r.status_code == 422

    def test_invalid_kill_severity_422(self, seeded_client: Any) -> None:
        r = seeded_client.get(
            "/api/kill_switches", params={"severity": "FATAL"},
        )
        assert r.status_code == 422


# ---------------------------------------------------------------------------
# TestErrorHandling.
# ---------------------------------------------------------------------------
class TestErrorHandling:
    """AU9 PersistenceError → 500 with generic detail."""

    def test_au9_persistence_error_500(
        self, seeded_persistence: Any,
    ) -> None:
        class _BrokenStore:
            def get_schema_version(self) -> int:
                return 1

            def query_events(self, **_: Any) -> Any:
                raise PersistenceError("simulated DB corruption")

            def close(self) -> None:
                pass

        app = create_app(seeded_persistence)
        extend_app_with_audit_router(app)
        app.state.persistence = _BrokenStore()
        with TestClient(app) as client:
            r = client.get("/api/events")
        assert r.status_code == 500
        # Generic detail — does NOT leak SQL.
        assert r.json()["detail"] == "persistence error"

    def test_unexpected_error_500(self, seeded_persistence: Any) -> None:
        class _BrokenStore:
            def get_schema_version(self) -> int:
                return 1

            def list_runs(self, **_: Any) -> Any:
                raise RuntimeError("kernel panic")

            def close(self) -> None:
                pass

        app = create_app(seeded_persistence)
        extend_app_with_audit_router(app)
        app.state.persistence = _BrokenStore()
        with TestClient(app) as client:
            r = client.get("/api/runs")
        assert r.status_code == 500
        assert r.json()["detail"] == "persistence error"


# ---------------------------------------------------------------------------
# TestPydanticConversion.
# ---------------------------------------------------------------------------
class TestPydanticConversion:
    """AU-Q10 — DEC-017 dataclass → Pydantic response coercion."""

    def test_signal_date_str_coerced_to_date(self) -> None:
        snapshot = TradeStateSnapshot(
            trade_id="tx", ticker="AAPL", signal_date="2026-05-09",
            breakout_date="2026-05-10", entry_date="2026-05-11",
            exit_date=None, phase="OPEN_RISK", current_regime="STAIRS",
            entry_price=100.0, stop_current=95.0,
            target_r1=105.0, target_r2=110.0,
            qty_initial=10, qty_remaining=10,
            pnl_r=0.0, pnl_eur=0.0, risk_budget_eur=100.0,
            fx_rate_used=1.1,
            last_update_at=datetime(2026, 5, 13, 9, 0, tzinfo=UTC),
            exit_reason=None,
        )
        response = _trade_to_response(snapshot)
        assert response.signal_date == date(2026, 5, 9)
        assert response.breakout_date == date(2026, 5, 10)
        assert response.entry_date == date(2026, 5, 11)
        assert response.exit_date is None

    def test_event_to_response_round_trip(self) -> None:
        record = EventRecord(
            event_id="e-1", timestamp=datetime(2026, 5, 12, tzinfo=UTC),
            run_id="r-1", trade_id="t-1",
            event_type="ORDER_FILLED", payload={"k": 1},
        )
        response = _event_to_response(record)
        assert isinstance(response, EventResponse)
        assert response.event_id == record.event_id
        assert response.payload == {"k": 1}

    def test_run_to_response_round_trip(self) -> None:
        from trader_bot.state.persistence import RunRecord

        record = RunRecord(
            run_id="r-1", started_at=datetime(2026, 5, 12, tzinfo=UTC),
            completed_at=None, cycle_type="WEEKLY",
            config_hash="h" * 64, universe_size=20,
            n_signals_eval=0, n_orders_placed=0,
            status="IN_PROGRESS", error_msg=None,
        )
        response = _run_to_response(record)
        assert isinstance(response, RunResponse)
        assert response.status == "IN_PROGRESS"

    def test_kill_to_response_round_trip(self) -> None:
        trigger = KillSwitchTrigger(
            trigger_id="k-1",
            triggered_at=datetime(2026, 5, 12, tzinfo=UTC),
            switch_name="MACRO_STALE", severity="HIGH",
            reason="macro stale", resolved_at=None,
            resolution_note=None,
        )
        response = _kill_to_response(trigger)
        assert isinstance(response, KillSwitchTriggerResponse)
        assert response.severity == "HIGH"

    def test_paginated_response_frozen(self) -> None:
        from pydantic import ValidationError

        empty = PaginatedResponse(
            items=[], total=0, limit=50, offset=0,
        )
        with pytest.raises(ValidationError):
            empty.total = 99  # type: ignore[misc]
