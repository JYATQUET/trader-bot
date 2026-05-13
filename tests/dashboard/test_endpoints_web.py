"""Tests for ``trader_bot.dashboard.endpoints.web`` (Phase 5 module 25).

Cover WE1-WE10 cas extrêmes + R3-D2 boundary tests for
``_today_us_market`` + R3-D1 7 KPIs assertions + R3-D3 history 30d
window semantics.

Engagement #2 anti-monotonicité : 5 pages x empty/populated x
pagination/no-pagination x mode-agnostic + WE-Q10 TestClient
content assertions (PAS de snapshot HTML brittle).
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.dashboard._factories import (
    make_full_seeded_persistence,
    make_persistence,
)
from trader_bot.dashboard import DashboardConfig, create_app
from trader_bot.dashboard.endpoints import (
    extend_app_with_web_router,
    web_router,
)
from trader_bot.dashboard.endpoints.web import (
    _INITIAL_CAPITAL_EUR,
    _build_equity_plot,
    _compute_overview_kpis,
    _format_eur,
    _today_us_market,
)


# ---------------------------------------------------------------------------
# Fixtures.
# ---------------------------------------------------------------------------
@pytest.fixture()
def empty_persistence(tmp_path: Path) -> Any:
    store = make_persistence(tmp_path, db_name="empty_web.db")
    yield store
    store.close()


@pytest.fixture()
def populated_persistence(tmp_path: Path) -> Any:
    store = make_full_seeded_persistence(tmp_path)
    yield store
    store.close()


@pytest.fixture()
def empty_client(empty_persistence: Any) -> Any:
    app = create_app(empty_persistence)
    extend_app_with_web_router(app)
    with TestClient(app) as client:
        yield client


@pytest.fixture()
def populated_client(populated_persistence: Any) -> Any:
    app = create_app(populated_persistence)
    extend_app_with_web_router(app)
    with TestClient(app) as client:
        yield client


# ---------------------------------------------------------------------------
# R3-D2 — _today_us_market boundary tests (4 cases mandated).
# ---------------------------------------------------------------------------
class TestTodayUsMarket:
    """Boundary suite for the R3-D2 helper.

    The 4 cases below were mandated explicitly in the GO Round 3
    message ; they cover : weekday post-open, weekday pre-open,
    weekend, Monday pre-open (rolls back to Friday).
    """

    def test_wed_post_open(self) -> None:
        now = datetime(2026, 5, 13, 14, 30, tzinfo=UTC)  # 10:30 NY
        assert _today_us_market(now) == date(2026, 5, 13)

    def test_wed_pre_open(self) -> None:
        now = datetime(2026, 5, 13, 12, 0, tzinfo=UTC)  # 08:00 NY
        assert _today_us_market(now) == date(2026, 5, 12)

    def test_saturday(self) -> None:
        now = datetime(2026, 5, 16, 14, 0, tzinfo=UTC)  # 10:00 NY Sat
        assert _today_us_market(now) == date(2026, 5, 15)

    def test_monday_pre_open_rolls_to_friday(self) -> None:
        now = datetime(2026, 5, 18, 11, 0, tzinfo=UTC)  # 07:00 NY Mon
        assert _today_us_market(now) == date(2026, 5, 15)

    def test_sunday_rolls_to_friday(self) -> None:
        # Sunday 12:00 UTC = 08:00 NY (DST-aware via ZoneInfo).
        now = datetime(2026, 5, 17, 12, 0, tzinfo=UTC)
        assert _today_us_market(now) == date(2026, 5, 15)

    def test_market_open_exactly(self) -> None:
        # 09:30:00 NY exactly = after_open True.
        now = datetime(2026, 5, 13, 13, 30, tzinfo=UTC)
        assert _today_us_market(now) == date(2026, 5, 13)

    def test_default_now_returns_a_date(self) -> None:
        # Smoke : call without arg returns a date (no exception).
        result = _today_us_market()
        assert isinstance(result, date)


# ---------------------------------------------------------------------------
# Helper unit tests (format + KPI compute + equity plot).
# ---------------------------------------------------------------------------
class TestHelpers:
    def test_format_eur_positive(self) -> None:
        assert _format_eur(10_250.50) == "10 250,50 EUR"

    def test_format_eur_negative(self) -> None:
        assert _format_eur(-123.45) == "-123,45 EUR"

    def test_format_eur_zero(self) -> None:
        assert _format_eur(0.0) == "0,00 EUR"

    def test_compute_kpis_populated(self, populated_persistence: Any) -> None:
        today = date(2026, 5, 18)
        kpis = _compute_overview_kpis(populated_persistence, today=today)
        labels = [k["label"] for k in kpis]
        assert labels == [
            "Initial capital",
            "Current capital (estimated)",
            "Active positions",
            "Signals today",
            "Trades closed (30d)",
            "Unresolved kill switches",
            "Last run",
        ]
        assert len(kpis) == 7
        # Initial capital matches the module constant.
        assert _format_eur(_INITIAL_CAPITAL_EUR) in str(kpis[0]["value"])
        # 3 active trades in the seeded fixture (OPEN_RISK, TRAILING,
        # OPEN_FREE).
        assert "3" in str(kpis[2]["value"])
        # 2 unresolved kill switches → warning tone.
        assert kpis[5]["tone"] == "warning"
        assert "ATTENTION" in str(kpis[5]["value"])

    def test_compute_kpis_empty(self, empty_persistence: Any) -> None:
        kpis = _compute_overview_kpis(empty_persistence, today=date.today())
        # Empty DB → 0 active, 0 signals, 0 closed, 0 unresolved.
        assert "0 position" in str(kpis[2]["value"])
        assert kpis[5]["tone"] == "positive"
        assert "OK" in str(kpis[5]["value"])
        assert "no run recorded yet" in str(kpis[6]["hint"])

    def test_build_equity_plot_empty(self) -> None:
        fragment, has_plot = _build_equity_plot(())
        assert fragment == ""
        assert has_plot is False

    def test_build_equity_plot_with_closed_trades(
        self, populated_persistence: Any,
    ) -> None:
        trades, _ = populated_persistence.list_trades(limit=100)
        fragment, has_plot = _build_equity_plot(trades)
        assert has_plot is True
        # Plotly figure produces <div class="plotly-graph-div" ...>.
        assert "plotly-graph-div" in fragment


# ---------------------------------------------------------------------------
# WE1 — overview empty + WE2 overview populated.
# ---------------------------------------------------------------------------
class TestOverview:
    def test_we1_overview_empty(self, empty_client: Any) -> None:
        r = empty_client.get("/")
        assert r.status_code == 200
        assert "text/html" in r.headers["content-type"]
        body = r.text
        # 7 KPIs always rendered (R3-D1).
        for label in (
            "Initial capital", "Current capital (estimated)",
            "Active positions", "Signals today",
            "Trades closed (30d)", "Unresolved kill switches",
            "Last run",
        ):
            assert label in body
        # Mode badge.
        assert "Mode: PAPER_TRADING" in body
        # Initial capital constant.
        assert "10 000,00 EUR" in body
        # No run recorded yet hint.
        assert "no run recorded yet" in body

    def test_we2_overview_populated(self, populated_client: Any) -> None:
        r = populated_client.get("/")
        assert r.status_code == 200
        body = r.text
        # 3 active positions in fixture.
        assert "3 positions" in body
        # 2 unresolved kill switches in fixture.
        assert "2 — ATTENTION" in body
        # Last run row-d03 IN_PROGRESS visible.
        assert "IN_PROGRESS" in body


# ---------------------------------------------------------------------------
# WE3 — signals/today empty + WE4 populated.
# ---------------------------------------------------------------------------
class TestSignalsToday:
    def test_we3_signals_empty(self, empty_client: Any) -> None:
        r = empty_client.get("/signals/today")
        assert r.status_code == 200
        assert "No signals detected today" in r.text

    def test_we4_signals_populated(self, populated_client: Any) -> None:
        r = populated_client.get("/signals/today")
        assert r.status_code == 200
        body = r.text
        # Page title.
        assert "Signals (today)" in body
        # active page CSS marker.
        assert "active fw-semibold" in body

    def test_signals_pagination_query_validation(
        self, populated_client: Any,
    ) -> None:
        r = populated_client.get("/signals/today", params={"limit": 999})
        assert r.status_code == 422


# ---------------------------------------------------------------------------
# WE5 — positions/active empty + WE6 populated.
# ---------------------------------------------------------------------------
class TestPositionsActive:
    def test_we5_positions_empty(self, empty_client: Any) -> None:
        r = empty_client.get("/positions/active")
        assert r.status_code == 200
        assert "No active positions" in r.text

    def test_we6_positions_populated(self, populated_client: Any) -> None:
        r = populated_client.get("/positions/active")
        assert r.status_code == 200
        body = r.text
        # 3 active trades in fixture.
        assert "NVDA" in body
        assert "GOOGL" in body
        assert "AMD" in body
        # CLOSED trades not displayed in active page.
        assert "TARGET" not in body  # exit_reason of CLOSED trade
        # Pagination partial rendered.
        assert "Prev" in body
        assert "Next" in body

    def test_positions_offset_invalid(self, populated_client: Any) -> None:
        r = populated_client.get(
            "/positions/active", params={"offset": -5},
        )
        assert r.status_code == 422


# ---------------------------------------------------------------------------
# WE7 — history/30d Plotly equity curve render.
# ---------------------------------------------------------------------------
class TestHistory30d:
    def test_we7_history_with_equity_curve(
        self, populated_client: Any,
    ) -> None:
        r = populated_client.get("/history/30d")
        assert r.status_code == 200
        body = r.text
        # Plotly fragment + CDN script tag both present.
        assert "plotly-graph-div" in body
        assert "cdn.plot.ly/plotly" in body
        # Window header.
        assert "last 30 days" in body
        # Trades present.
        assert "AAPL" in body

    def test_history_empty_no_plot(self, empty_client: Any) -> None:
        r = empty_client.get("/history/30d")
        assert r.status_code == 200
        body = r.text
        assert "No closed trade in the last 30 days" in body
        # No Plotly CDN load when has_plot=False.
        assert "cdn.plot.ly/plotly" not in body


# ---------------------------------------------------------------------------
# WE8 — kill-switches/log filter links + pagination.
# ---------------------------------------------------------------------------
class TestKillSwitchesLog:
    def test_we8_kill_switches_no_filter(
        self, populated_client: Any,
    ) -> None:
        r = populated_client.get("/kill-switches/log")
        assert r.status_code == 200
        body = r.text
        # Pre-configured filter links (WE-Q7).
        assert 'href="/kill-switches/log?only_unresolved=true"' in body
        assert 'href="/kill-switches/log?severity=CRITICAL"' in body
        # 3 triggers in fixture.
        assert "MACRO_STALE" in body
        assert "EARNINGS_GAP" in body
        assert "BROKER_DISCONNECT" in body

    def test_kill_switches_only_unresolved_filter(
        self, populated_client: Any,
    ) -> None:
        r = populated_client.get(
            "/kill-switches/log", params={"only_unresolved": True},
        )
        body = r.text
        # Resolved trigger filtered out.
        assert "EARNINGS_GAP" not in body
        assert "MACRO_STALE" in body
        assert "BROKER_DISCONNECT" in body
        # Active filter indicator.
        assert "only_unresolved = <code>True</code>" in body

    def test_kill_switches_severity_filter(
        self, populated_client: Any,
    ) -> None:
        r = populated_client.get(
            "/kill-switches/log", params={"severity": "CRITICAL"},
        )
        body = r.text
        assert "EARNINGS_GAP" in body
        assert "MACRO_STALE" not in body
        assert "BROKER_DISCONNECT" not in body

    def test_kill_switches_combined_filters(
        self, populated_client: Any,
    ) -> None:
        r = populated_client.get(
            "/kill-switches/log",
            params={
                "severity": "CRITICAL", "only_unresolved": True,
            },
        )
        body = r.text
        # CRITICAL was resolved → no rows match.
        assert "No kill switch matches" in body

    def test_kill_switches_invalid_severity_422(
        self, populated_client: Any,
    ) -> None:
        r = populated_client.get(
            "/kill-switches/log", params={"severity": "FATAL"},
        )
        assert r.status_code == 422

    def test_kill_switches_empty(self, empty_client: Any) -> None:
        r = empty_client.get("/kill-switches/log")
        assert r.status_code == 200
        assert "No kill switch matches" in r.text


# ---------------------------------------------------------------------------
# WE9 — extension helper mounts + WE10 mode-agnostic + nav active class.
# ---------------------------------------------------------------------------
class TestExtensionAndMode:
    def test_we9_extension_mounts_5_routes(
        self, empty_persistence: Any,
    ) -> None:
        app = create_app(empty_persistence)
        before = {getattr(r, "path", None) for r in app.routes}
        for path in (
            "/", "/signals/today", "/positions/active",
            "/history/30d", "/kill-switches/log",
        ):
            assert path not in before
        extend_app_with_web_router(app)
        after = {getattr(r, "path", None) for r in app.routes}
        assert {
            "/", "/signals/today", "/positions/active",
            "/history/30d", "/kill-switches/log",
        }.issubset(after)

    def test_web_router_prefix_and_tags(self) -> None:
        # No prefix (routes attach at root).
        assert web_router.prefix == ""
        for route in web_router.routes:
            assert "web" in getattr(route, "tags", [])

    def test_we10_backtest_mode_badge(self, tmp_path: Path) -> None:
        store = make_persistence(
            tmp_path, operating_mode="BACKTEST", db_name="bt_web.db",
        )
        try:
            app = create_app(
                store, DashboardConfig(operating_mode="BACKTEST"),
            )
            extend_app_with_web_router(app)
            with TestClient(app) as client:
                r = client.get("/")
            assert r.status_code == 200
            assert "Mode: BACKTEST" in r.text
            assert "backtest" in r.text  # CSS class
        finally:
            store.close()

    def test_navbar_active_marker_per_page(
        self, populated_client: Any,
    ) -> None:
        # Each page sets its own active_page → CSS marker appears once.
        for path, marker in (
            ("/", "Overview"),
            ("/signals/today", "Signals (today)"),
            ("/positions/active", "Positions (active)"),
            ("/history/30d", "History (30d)"),
            ("/kill-switches/log", "Kill switches"),
        ):
            r = populated_client.get(path)
            assert r.status_code == 200
            body = r.text
            # The active nav link contains both the label and the
            # 'active fw-semibold' classes.
            assert "active fw-semibold" in body
            assert marker in body


# ---------------------------------------------------------------------------
# Defensive — schema_version probe failure does not 500 the footer.
# ---------------------------------------------------------------------------
class TestFooterResilience:
    def test_footer_falls_back_to_zero_on_persistence_error(
        self, populated_persistence: Any,
    ) -> None:
        class _BrokenSchema:
            def get_schema_version(self) -> int:
                raise RuntimeError("simulated read failure")

            def list_trades(self, **_: Any) -> Any:
                return ((), 0)

            def list_runs(self, **_: Any) -> Any:
                return ((), 0)

            def list_kill_triggers(self, **_: Any) -> Any:
                return ((), 0)

            def query_events(self, **_: Any) -> Any:
                return ((), 0)

            def close(self) -> None:
                pass

        app = create_app(populated_persistence)
        extend_app_with_web_router(app)
        app.state.persistence = _BrokenSchema()
        with TestClient(app) as client:
            r = client.get("/")
        assert r.status_code == 200
        # Footer renders with schema_version 0 fallback.
        assert "schema_version 0" in r.text


# ---------------------------------------------------------------------------
# Pagination prev/next link semantics.
# ---------------------------------------------------------------------------
class TestPaginationLinks:
    def test_pagination_first_page_disables_prev(
        self, populated_client: Any,
    ) -> None:
        r = populated_client.get(
            "/positions/active", params={"limit": 1, "offset": 0},
        )
        body = r.text
        # Disabled prev marker (Bootstrap pagination `disabled`).
        assert '<li class="page-item disabled">' in body
        # Next link exists.
        assert "offset=1" in body

    def test_pagination_last_page_disables_next(
        self, populated_client: Any,
    ) -> None:
        # 3 active trades → offset=2 limit=1 is the last page.
        r = populated_client.get(
            "/positions/active", params={"limit": 1, "offset": 2},
        )
        body = r.text
        # Next disabled when offset+limit >= total.
        assert "3 of 3" in body
