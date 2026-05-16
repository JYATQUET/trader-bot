"""Tests LWC template render — module 40 v2.0 / DEC-045 Item 4 + Item 6.

Covers acceptance #5 (LWC charge + dessine markers + price line),
#6 (setVisibleRange centre BO ± 2 ans), #7 (feature flag fallback).
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from trader_bot.dashboard.app import DashboardConfig, create_app
from trader_bot.dashboard.endpoints import (
    extend_app_with_audit_router,
    extend_app_with_ohlcv_router,
    extend_app_with_signals_router,
    extend_app_with_web_router,
)
from trader_bot.state.persistence import PersistenceStore, SignalRecord


@pytest.fixture
def store(tmp_path: Path) -> PersistenceStore:
    return PersistenceStore(tmp_path / "lwc.db", operating_mode="BACKTEST")


@pytest.fixture
def client(store: PersistenceStore) -> TestClient:
    cfg = DashboardConfig(operating_mode="BACKTEST")
    app = create_app(store, config=cfg)
    extend_app_with_audit_router(app)
    extend_app_with_web_router(app)
    extend_app_with_signals_router(app)
    extend_app_with_ohlcv_router(app)
    return TestClient(app)


def _insert_signal_with_annotations(
    store: PersistenceStore,
) -> int:
    now = datetime.now(tz=UTC)
    return store.insert_signal(SignalRecord(
        signal_id=None, ticker="COR.LS", market="EURONEXT_LIS",
        date_bo_weekly="2013-11-01", date_bo_daily="2013-10-31",
        pattern_type="TB", pivot_eur=2.10,
        entry_eur=2.14, stop_loss_eur=2.02, r_amplitude_pct=5.6,
        r1_target_eur=2.22, r2_target_eur=2.30, r3_target_eur=None,
        r_initial_pct=5.6,
        score_total=92, score_filter_b=52,
        score_filter_c=24, score_filter_d=10,
        score_bonus=5, score_malus=0,
        score_breakdown_json='{"total": 92, "b1": {"score": 10}}',
        level="miss_monde_quasi_parfaite",
        charter_version="v2.0_scoring",
        detected_at=now, created_at=now,
        annotation_1_start_date="2013-04-13",
        annotation_1_end_date="2013-07-12",
        annotation_2a_date="2013-07-12",
        annotation_2b_date="2013-10-25",
        pivot_first_touch_date="2013-07-12",
        pivot_last_touch_date="2013-10-25",
    ))


class TestLWCTemplateRender:
    def test_lwc_script_tag_present(
        self, client: TestClient, store: PersistenceStore,
    ) -> None:
        sid = _insert_signal_with_annotations(store)
        resp = client.get(f"/signals/{sid}")
        assert resp.status_code == 200
        # RFC-4 — CDN unpkg @4.2.0 + SRI sha384 + crossorigin anonymous.
        assert "unpkg.com/lightweight-charts@4.2.0" in resp.text
        assert "integrity=\"sha384-" in resp.text
        assert "crossorigin=\"anonymous\"" in resp.text

    def test_self_host_fallback_in_onerror(
        self, client: TestClient, store: PersistenceStore,
    ) -> None:
        """RFC-4 Option A — onerror auto-loads /static/lightweight_charts/."""
        sid = _insert_signal_with_annotations(store)
        resp = client.get(f"/signals/{sid}")
        assert "/static/lightweight_charts/" in resp.text

    def test_bo_date_passed_to_template(
        self, client: TestClient, store: PersistenceStore,
    ) -> None:
        """BO date is the single source of truth for chart markers
        (Jean-Yves audit R7 2026-05-16) — annotations 1/2a/2b are
        computed client-side via ``BO - {44, 24, 1}`` weeks heuristic
        in :file:`signal_detail.html drawAnnotations`. SQLite
        ``annotation_*_date`` fields remain persisted for the future
        module 41 scoring recalibration audit, but are NOT injected
        into the chart rendering as long as
        :func:`detect_pivot_horizontal` ``lookback_weeks=78`` produces
        zone-historical false positives.
        """
        sid = _insert_signal_with_annotations(store)
        resp = client.get(f"/signals/{sid}")
        assert "2013-11-01" in resp.text  # BO date present

    def test_lwc_visible_range_iso(
        self, client: TestClient, store: PersistenceStore,
    ) -> None:
        """RFC-5/6 — visible window computed server-side ISO strict."""
        sid = _insert_signal_with_annotations(store)
        resp = client.get(f"/signals/{sid}")
        # BO 2013-11-01 ± 2 years backwards (2011-11-02) + 180 days forward.
        assert "2011-11-02" in resp.text  # lwc_visible_from_iso
        assert "2014-04-30" in resp.text  # lwc_visible_to_iso

    def test_pivot_price_line_emitted(
        self, client: TestClient, store: PersistenceStore,
    ) -> None:
        """RFC-7 MVP — createPriceLine renders pivot value."""
        sid = _insert_signal_with_annotations(store)
        resp = client.get(f"/signals/{sid}")
        assert "createPriceLine" in resp.text

    def test_tv_js_fallback_container_present(
        self, client: TestClient, store: PersistenceStore,
    ) -> None:
        """RFC-8 — tv.js fallback container exists but hidden by default."""
        sid = _insert_signal_with_annotations(store)
        resp = client.get(f"/signals/{sid}")
        assert 'id="tradingview_widget_container"' in resp.text
        assert 'display:none' in resp.text.replace(" ", "")

    def test_ohlcv_fetch_url_in_template(
        self, client: TestClient, store: PersistenceStore,
    ) -> None:
        """RFC-2 + Item 2 — frontend fetches /api/ohlcv/{ticker}."""
        sid = _insert_signal_with_annotations(store)
        resp = client.get(f"/signals/{sid}")
        assert "/api/ohlcv/" in resp.text


class TestLWCScoringAnnotationsIntegration:
    def test_signal_persisted_with_annotations(
        self, store: PersistenceStore,
    ) -> None:
        """Round-trip : insert + retrieve preserves the 6 new columns."""
        sid = _insert_signal_with_annotations(store)
        got = store.get_signal_by_id(sid)
        assert got is not None
        assert got.annotation_1_start_date == "2013-04-13"
        assert got.annotation_1_end_date == "2013-07-12"
        assert got.annotation_2a_date == "2013-07-12"
        assert got.annotation_2b_date == "2013-10-25"
        assert got.pivot_first_touch_date == "2013-07-12"
        assert got.pivot_last_touch_date == "2013-10-25"

    def test_signal_without_annotations_backward_compat(
        self, store: PersistenceStore,
    ) -> None:
        """Pre-DEC-045 signals (no annotation fields) still insert/retrieve."""
        now = datetime.now(tz=UTC)
        sid = store.insert_signal(SignalRecord(
            signal_id=None, ticker="OLD.PA", market=None,
            date_bo_weekly="2020-01-01", date_bo_daily=None,
            pattern_type=None, pivot_eur=None, entry_eur=None,
            stop_loss_eur=None, r_amplitude_pct=None,
            r1_target_eur=None, r2_target_eur=None, r3_target_eur=None,
            r_initial_pct=None,
            score_total=50, score_filter_b=30, score_filter_c=10,
            score_filter_d=10, score_bonus=0, score_malus=0,
            score_breakdown_json="{}", level="faible",
            charter_version="v2.0_scoring",
            detected_at=now, created_at=now,
            # All 6 annotation/pivot dates left as defaults (None).
        ))
        got = store.get_signal_by_id(sid)
        assert got is not None
        assert got.annotation_1_start_date is None
        assert got.pivot_first_touch_date is None
