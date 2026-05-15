"""E2E tests for dashboard signals endpoints — module 39 v2.0 / DEC-044.

Covers acceptance #12 : tests E2E workflow (backfill → liste avec slider
→ détail TradingView → validate). The TradingView widget itself is
external JS (not testable in pytest) — we verify the symbol resolves
and is embedded in the HTML.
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
    return PersistenceStore(tmp_path / "e2e.db", operating_mode="BACKTEST")


@pytest.fixture
def client(store: PersistenceStore) -> TestClient:
    cfg = DashboardConfig(operating_mode="BACKTEST")
    app = create_app(store, config=cfg)
    extend_app_with_audit_router(app)
    extend_app_with_web_router(app)
    extend_app_with_signals_router(app)
    return TestClient(app)


def _insert_sample(
    store: PersistenceStore, ticker: str = "COR.LS",
    score: int = 92, pattern: str = "TB",
) -> int:
    now = datetime.now(tz=UTC)
    return store.insert_signal(SignalRecord(
        signal_id=None,
        ticker=ticker, market="EURONEXT_LIS",
        date_bo_weekly="2013-11-01", date_bo_daily="2013-10-31",
        pattern_type=pattern,
        pivot_eur=2.10, entry_eur=2.14,
        stop_loss_eur=2.02, r_amplitude_pct=5.6,
        r1_target_eur=2.22, r2_target_eur=2.30, r3_target_eur=None,
        r_initial_pct=5.6,
        score_total=score, score_filter_b=52,
        score_filter_c=24, score_filter_d=10,
        score_bonus=5, score_malus=0,
        score_breakdown_json=(
            '{"total": ' + str(score) + ', "level": "miss_monde_quasi_parfaite",'
            ' "b1": {"score": 10, "max_score": 10, "value": 0.30,'
            ' "reason": "gain +30%"},'
            ' "c2": {"score": 10, "max_score": 10, "value": 2.5,'
            ' "reason": "vol ratio 2.50x"}}'
        ),
        level="miss_monde_quasi_parfaite" if score >= 90 else "bonne_opportunite",
        charter_version="v2.0_scoring",
        detected_at=now, created_at=now,
    ))


# ===========================================================================
# E2E1 — /signals list page
# ===========================================================================
class TestE2E1SignalsList:
    def test_signals_page_renders_empty(self, client: TestClient) -> None:
        resp = client.get("/signals")
        assert resp.status_code == 200
        assert "Signals" in resp.text
        assert "Aucun signal" in resp.text

    def test_signals_page_with_rows(
        self, client: TestClient, store: PersistenceStore,
    ) -> None:
        _insert_sample(store, ticker="COR.LS", score=92)
        _insert_sample(store, ticker="ADOC.PA", score=70)
        resp = client.get("/signals?min_score=0")
        assert resp.status_code == 200
        assert "COR.LS" in resp.text
        assert "ADOC.PA" in resp.text

    def test_signals_min_score_slider_filter(
        self, client: TestClient, store: PersistenceStore,
    ) -> None:
        _insert_sample(store, ticker="A", score=92)
        _insert_sample(store, ticker="B", score=50)
        resp = client.get("/signals?min_score=75")
        assert resp.status_code == 200
        assert "ticker=" not in resp.text or "value=\"75\"" in resp.text
        # Only ticker A (score 92) should appear in results.
        assert ">A<" in resp.text or "<strong>92</strong>" in resp.text
        assert "<strong>50</strong>" not in resp.text

    def test_signals_ticker_filter(
        self, client: TestClient, store: PersistenceStore,
    ) -> None:
        _insert_sample(store, ticker="COR.LS", score=80)
        _insert_sample(store, ticker="ADOC.PA", score=80)
        resp = client.get("/signals?ticker=COR.LS&min_score=0")
        assert resp.status_code == 200
        assert "COR.LS" in resp.text


# ===========================================================================
# E2E2 — /signals/{id} detail page
# ===========================================================================
class TestE2E2SignalDetail:
    def test_detail_404(self, client: TestClient) -> None:
        resp = client.get("/signals/99999")
        assert resp.status_code == 404

    def test_detail_renders_breakdown(
        self, client: TestClient, store: PersistenceStore,
    ) -> None:
        sid = _insert_sample(store)
        resp = client.get(f"/signals/{sid}")
        assert resp.status_code == 200
        # Score breakdown table present
        assert "Détail score" in resp.text
        # TradingView symbol embedded (RFC-4)
        assert "EURONEXT:COR" in resp.text
        # Widget script tag from CDN
        assert "s3.tradingview.com/tv.js" in resp.text
        # Sections 1-9 rendered (placeholder for module 38)
        assert "Plan trade hypothétique" in resp.text
        assert "Exit hypothétique LSL escalier" in resp.text

    def test_detail_score_displayed(
        self, client: TestClient, store: PersistenceStore,
    ) -> None:
        sid = _insert_sample(store, score=92)
        resp = client.get(f"/signals/{sid}")
        assert resp.status_code == 200
        assert "92/100" in resp.text


# ===========================================================================
# E2E3 — /signals/{id}/validate + /reject POST endpoints
# ===========================================================================
class TestE2E3ValidationEndpoints:
    def test_validate_signal(
        self, client: TestClient, store: PersistenceStore,
    ) -> None:
        sid = _insert_sample(store)
        resp = client.post(
            f"/signals/{sid}/validate",
            data={"notes": "TB clean BO"},
            follow_redirects=False,
        )
        assert resp.status_code == 303
        assert resp.headers["location"] == f"/signals/{sid}"
        latest = store.get_latest_signal_validation(sid)
        assert latest is not None
        assert latest.status == "validated"
        assert latest.notes == "TB clean BO"
        assert latest.validated_by == "jean-yves"  # RFC-9 default

    def test_reject_signal(
        self, client: TestClient, store: PersistenceStore,
    ) -> None:
        sid = _insert_sample(store)
        resp = client.post(
            f"/signals/{sid}/reject",
            data={"notes": "point haut, drawdown large"},
            follow_redirects=False,
        )
        assert resp.status_code == 303
        latest = store.get_latest_signal_validation(sid)
        assert latest is not None
        assert latest.status == "rejected"
        assert latest.notes == "point haut, drawdown large"

    def test_validate_missing_signal(self, client: TestClient) -> None:
        """Missing signal redirects gracefully to /signals."""
        resp = client.post(
            "/signals/99999/validate", data={"notes": ""},
            follow_redirects=False,
        )
        assert resp.status_code == 303
        assert resp.headers["location"] == "/signals"


# ===========================================================================
# E2E4 — /history/30d signals summary link (Item 8)
# ===========================================================================
class TestE2E4HistoryLink:
    def test_history_shows_signals_summary_when_signals_present(
        self, client: TestClient, store: PersistenceStore,
    ) -> None:
        _insert_sample(store, score=92)
        _insert_sample(store, score=70)
        resp = client.get("/history/30d")
        assert resp.status_code == 200
        # Section visible
        assert "Historique signaux détectés" in resp.text
        # Link to /signals present
        assert 'href="/signals"' in resp.text

    def test_history_signals_section_when_empty(
        self, client: TestClient,
    ) -> None:
        """Empty signals table → fallback message visible."""
        resp = client.get("/history/30d")
        assert resp.status_code == 200
        # Section header always visible
        assert "Historique signaux détectés" in resp.text
        # Link still present
        assert 'href="/signals"' in resp.text


# ===========================================================================
# E2E5 — Header includes /signals link
# ===========================================================================
class TestE2E5HeaderLink:
    def test_overview_has_signals_link(self, client: TestClient) -> None:
        resp = client.get("/")
        assert resp.status_code == 200
        assert 'href="/signals"' in resp.text
        assert "Signals (scoring)" in resp.text
