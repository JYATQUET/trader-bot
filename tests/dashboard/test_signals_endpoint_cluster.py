"""TR8 dashboard test — Roots only filter + Show all toggle.

Covers DEC-049 module 43 / RFC-5 UI :

* Default GET /signals → include_followups=False → only roots in HTML.
* GET /signals?include_followups=1 → all rows including follow-ups.
* Counter "+N follow-ups" badge rendered on root rows.

source: brief module 43 v1.0 + Strategist GO Round 3 RFC-5 acquittement.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from trader_bot.dashboard.app import DashboardConfig, create_app
from trader_bot.dashboard.endpoints import (
    extend_app_with_audit_router,
    extend_app_with_signals_router,
    extend_app_with_web_router,
)
from trader_bot.state.persistence import PersistenceStore, SignalRecord


@pytest.fixture
def store(tmp_path: Path) -> PersistenceStore:
    return PersistenceStore(tmp_path / "cluster_e2e.db", operating_mode="BACKTEST")


@pytest.fixture
def client(store: PersistenceStore) -> TestClient:
    cfg = DashboardConfig(operating_mode="BACKTEST")
    app = create_app(store, config=cfg)
    extend_app_with_audit_router(app)
    extend_app_with_web_router(app)
    extend_app_with_signals_router(app)
    return TestClient(app)


def _insert_with_cluster(
    store: PersistenceStore,
    *,
    date_bo: str,
    cluster_root: int | None = None,
    score: int = 85,
) -> int:
    now = datetime.now(tz=UTC)
    return store.insert_signal(SignalRecord(
        signal_id=None,
        ticker="COR.LS", market="EURONEXT_LIS",
        date_bo_weekly=date_bo, date_bo_daily=None,
        pattern_type="TB",
        pivot_eur=2.10, entry_eur=None, stop_loss_eur=None,
        r_amplitude_pct=None, r1_target_eur=None, r2_target_eur=None,
        r3_target_eur=None, r_initial_pct=None,
        score_total=score, score_filter_b=50, score_filter_c=25,
        score_filter_d=10, score_bonus=0, score_malus=0,
        score_breakdown_json='{}',
        level="bonne_opportunite",
        charter_version="v2.0_scoring",
        detected_at=now, created_at=now,
        cluster_root_signal_id=cluster_root,
    ))


class TestDashboardRootsOnlyFilterDefault:
    def test_default_request_returns_roots_only_with_badge(
        self,
        store: PersistenceStore,
        client: TestClient,
    ) -> None:
        """GET /signals defaults to Roots only — follow-up rows hidden
        and root rows show '+N follow-ups' badge."""
        id_root = _insert_with_cluster(store, date_bo="2013-11-01")
        _insert_with_cluster(
            store, date_bo="2013-12-06", cluster_root=id_root,
        )
        _insert_with_cluster(
            store, date_bo="2013-12-20", cluster_root=id_root,
        )

        resp = client.get("/signals?min_score=0")
        assert resp.status_code == 200
        html = resp.text
        # Root should be there.
        assert f"#{id_root}" in html
        # Counter badge — 2 follow-ups.
        assert "+2 follow-ups" in html
        # Only 1 row in the table (the root).
        assert html.count("Details</a>") == 1
        # Roots only badge in header.
        assert "Roots only (DEC-049)" in html


class TestDashboardShowAllToggle:
    def test_include_followups_true_returns_all(
        self,
        store: PersistenceStore,
        client: TestClient,
    ) -> None:
        """GET /signals?include_followups=1 returns root + follow-ups."""
        id_root = _insert_with_cluster(store, date_bo="2013-11-01")
        id_fu1 = _insert_with_cluster(
            store, date_bo="2013-12-06", cluster_root=id_root,
        )
        id_fu2 = _insert_with_cluster(
            store, date_bo="2013-12-20", cluster_root=id_root,
        )

        resp = client.get("/signals?min_score=0&include_followups=1")
        assert resp.status_code == 200
        html = resp.text
        for sid in (id_root, id_fu1, id_fu2):
            assert f"#{sid}" in html
        # 3 rows visible (root + 2 follow-ups).
        assert html.count("Details</a>") == 3
        # Show all badge in header.
        assert "Show all (incl. follow-ups)" in html
        # Follow-up rows show "↳ root #" badge.
        assert f"root #{id_root}" in html
