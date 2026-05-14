"""Tests for ``trader_bot.dashboard.app`` (Phase 5 module 23).

Cover DA1-DA7 cas extrêmes + 20+ tests :

* :class:`TestDashboardConfig` — defaults, from_env, custom overrides.
* :class:`TestCreateApp` — DA1, DA2, DA3, custom config, persistence
  stash, repeated factory.
* :class:`TestHealthEndpoint` — DA4, DA5 (degraded), custom path,
  operating_mode echo, both modes.
* :class:`TestLifespan` — DA6 startup+shutdown logs, idempotent close.
* :class:`TestCORS` — DA7 cross-origin, env override.
* :class:`TestDependencyInjection` — direct ``get_persistence`` call,
  override via ``app.state.persistence``.

Engagement #2 (anti-monotonicité) : 2 operating_mode x health
ok/degraded x CORS default/custom.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from tests.dashboard._factories import make_dashboard_config, make_persistence
from trader_bot.dashboard import (
    DashboardConfig,
    HealthResponse,
    create_app,
    get_persistence,
)
from trader_bot.dashboard.app import _ALLOWED_MODES, _ENV_CORS_ORIGINS


# ---------------------------------------------------------------------------
# Fixtures.
# ---------------------------------------------------------------------------
@pytest.fixture()
def paper_persistence(tmp_path: Path) -> Any:
    """A fresh PAPER_TRADING PersistenceStore."""
    store = make_persistence(tmp_path, operating_mode="PAPER_TRADING")
    yield store
    store.close()


@pytest.fixture()
def backtest_persistence(tmp_path: Path) -> Any:
    """A fresh BACKTEST PersistenceStore."""
    store = make_persistence(
        tmp_path,
        operating_mode="BACKTEST",
        db_name="bt.db",
    )
    yield store
    store.close()


# ---------------------------------------------------------------------------
# TestDashboardConfig.
# ---------------------------------------------------------------------------
class TestDashboardConfig:
    """DashboardConfig dataclass — defaults, from_env, custom."""

    def test_defaults(self) -> None:
        cfg = DashboardConfig()
        assert cfg.operating_mode == "PAPER_TRADING"
        assert cfg.cors_origins == ("*",)
        assert cfg.health_endpoint == "/healthz"
        assert cfg.api_prefix == "/api"
        assert cfg.web_prefix == ""

    def test_frozen(self) -> None:
        from dataclasses import FrozenInstanceError

        cfg = DashboardConfig()
        with pytest.raises(FrozenInstanceError):
            cfg.operating_mode = "BACKTEST"  # type: ignore[misc]

    def test_from_env_no_override(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.delenv(_ENV_CORS_ORIGINS, raising=False)
        cfg = DashboardConfig.from_env(operating_mode="BACKTEST")
        assert cfg.operating_mode == "BACKTEST"
        assert cfg.cors_origins == ("*",)

    def test_from_env_with_cors_override(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setenv(
            _ENV_CORS_ORIGINS,
            "http://localhost:3000,https://dashboard.local",
        )
        cfg = DashboardConfig.from_env()
        assert cfg.cors_origins == (
            "http://localhost:3000",
            "https://dashboard.local",
        )

    def test_from_env_empty_string_falls_back_to_default(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setenv(_ENV_CORS_ORIGINS, "   ")
        cfg = DashboardConfig.from_env()
        assert cfg.cors_origins == ("*",)

    def test_from_env_with_defaults_override(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.delenv(_ENV_CORS_ORIGINS, raising=False)
        base = DashboardConfig(
            cors_origins=("https://example.test",),
            health_endpoint="/api/health",
        )
        cfg = DashboardConfig.from_env(defaults=base)
        assert cfg.cors_origins == ("https://example.test",)
        assert cfg.health_endpoint == "/api/health"

    def test_from_env_only_blanks_in_csv(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        # All-empty CSV entries (comma soup) → defaults preserved.
        monkeypatch.setenv(_ENV_CORS_ORIGINS, ", , ,")
        cfg = DashboardConfig.from_env()
        assert cfg.cors_origins == ("*",)

    def test_allowed_modes_constant(self) -> None:
        assert frozenset({"PAPER_TRADING", "BACKTEST"}) == _ALLOWED_MODES


# ---------------------------------------------------------------------------
# TestCreateApp.
# ---------------------------------------------------------------------------
class TestCreateApp:
    """create_app factory — DA1, DA2, DA3 + stash/state."""

    def test_da1_create_app_paper_mode_success(
        self, paper_persistence: Any,
    ) -> None:
        app = create_app(paper_persistence)
        assert isinstance(app, FastAPI)
        assert app.state.persistence is paper_persistence
        assert app.state.config.operating_mode == "PAPER_TRADING"

    def test_da2_create_app_backtest_mode_success(
        self, backtest_persistence: Any,
    ) -> None:
        app = create_app(
            backtest_persistence,
            DashboardConfig(operating_mode="BACKTEST"),
        )
        assert isinstance(app, FastAPI)
        assert app.state.persistence is backtest_persistence
        assert app.state.config.operating_mode == "BACKTEST"

    def test_da3_create_app_pilot_mode_raises(
        self, paper_persistence: Any,
    ) -> None:
        bad_cfg = DashboardConfig.__new__(DashboardConfig)
        # Bypass dataclass __init__ to inject an invalid mode (frozen
        # dataclass refuses normal assignment, but the factory check
        # is what we exercise here).
        object.__setattr__(bad_cfg, "operating_mode", "PILOT")
        object.__setattr__(bad_cfg, "cors_origins", ("*",))
        object.__setattr__(bad_cfg, "health_endpoint", "/healthz")
        object.__setattr__(bad_cfg, "api_prefix", "/api")
        object.__setattr__(bad_cfg, "web_prefix", "")
        with pytest.raises(ValueError, match="PILOT"):
            create_app(paper_persistence, bad_cfg)

    def test_create_app_autonomous_mode_raises(
        self, paper_persistence: Any,
    ) -> None:
        bad_cfg = DashboardConfig.__new__(DashboardConfig)
        object.__setattr__(bad_cfg, "operating_mode", "AUTONOMOUS")
        object.__setattr__(bad_cfg, "cors_origins", ("*",))
        object.__setattr__(bad_cfg, "health_endpoint", "/healthz")
        object.__setattr__(bad_cfg, "api_prefix", "/api")
        object.__setattr__(bad_cfg, "web_prefix", "")
        with pytest.raises(ValueError, match="AUTONOMOUS"):
            create_app(paper_persistence, bad_cfg)

    def test_create_app_default_config_used_when_none(
        self, paper_persistence: Any,
    ) -> None:
        app = create_app(paper_persistence, config=None)
        assert app.state.config.operating_mode == "PAPER_TRADING"
        assert app.state.config.cors_origins == ("*",)

    def test_create_app_custom_config_propagated(
        self, paper_persistence: Any,
    ) -> None:
        cfg = make_dashboard_config(
            cors_origins=("https://x.test",),
            health_endpoint="/api/live",
        )
        app = create_app(paper_persistence, cfg)
        assert app.state.config is cfg


# ---------------------------------------------------------------------------
# TestHealthEndpoint.
# ---------------------------------------------------------------------------
class TestHealthEndpoint:
    """GET /healthz — DA4, DA5 + cohérence opérationnelle."""

    def test_da4_health_endpoint_returns_ok(
        self, paper_persistence: Any,
    ) -> None:
        app = create_app(paper_persistence)
        with TestClient(app) as client:
            r = client.get("/healthz")
        assert r.status_code == 200
        payload = r.json()
        assert payload["status"] == "ok"
        assert payload["schema_version"] >= 1
        assert payload["operating_mode"] == "PAPER_TRADING"

    def test_health_endpoint_backtest_mode(
        self, backtest_persistence: Any,
    ) -> None:
        app = create_app(
            backtest_persistence,
            DashboardConfig(operating_mode="BACKTEST"),
        )
        with TestClient(app) as client:
            r = client.get("/healthz")
        assert r.status_code == 200
        assert r.json()["operating_mode"] == "BACKTEST"

    def test_da5_health_endpoint_degraded_on_schema_error(
        self, paper_persistence: Any,
    ) -> None:
        # Simulate persistence raising on get_schema_version.
        class _BrokenStore:
            def get_schema_version(self) -> int:
                raise RuntimeError("simulated SQLite read failure")

            def close(self) -> None:
                pass

        app = create_app(paper_persistence)
        app.state.persistence = _BrokenStore()
        with TestClient(app) as client:
            r = client.get("/healthz")
        assert r.status_code == 200
        body = r.json()
        assert body["status"] == "degraded"
        assert body["schema_version"] == 0
        assert body["operating_mode"] == "PAPER_TRADING"

    def test_health_endpoint_custom_path(
        self, paper_persistence: Any,
    ) -> None:
        cfg = make_dashboard_config(health_endpoint="/api/live")
        app = create_app(paper_persistence, cfg)
        with TestClient(app) as client:
            r_default = client.get("/healthz")
            r_custom = client.get("/api/live")
        assert r_default.status_code == 404
        assert r_custom.status_code == 200
        assert r_custom.json()["status"] == "ok"

    def test_health_response_pydantic_validation(self) -> None:
        # Direct Pydantic model checks (degraded-only valid status values).
        ok = HealthResponse(
            status="ok", schema_version=1, operating_mode="PAPER_TRADING",
        )
        assert ok.status == "ok"
        with pytest.raises(ValidationError):
            HealthResponse(
                status="MAYBE",  # type: ignore[arg-type]
                schema_version=1,
                operating_mode="PAPER_TRADING",
            )

    def test_health_response_invalid_operating_mode(self) -> None:
        # Phase 6+ DEC-029 — DashboardOperatingMode is an alias for the
        # central 4-value OperatingMode (PH6-D7 strict superset). Pydantic
        # therefore accepts PILOT / AUTONOMOUS at the type level ; the
        # runtime refusal lives in :func:`create_app` (DA-Q7). The
        # boundary value tested here is a string outside the four valid
        # modes, which Pydantic still rejects.
        with pytest.raises(ValidationError):
            HealthResponse(
                status="ok",
                schema_version=1,
                operating_mode="FROBNICATE",  # type: ignore[arg-type]
            )


# ---------------------------------------------------------------------------
# TestLifespan.
# ---------------------------------------------------------------------------
class TestLifespan:
    """Lifespan async context manager — startup + shutdown logs + close."""

    def test_da6_lifespan_logs_startup_and_shutdown(
        self,
        paper_persistence: Any,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        from loguru import logger as loguru_logger

        records: list[str] = []
        handler_id = loguru_logger.add(
            lambda message: records.append(message.record["message"]),
            level="INFO",
        )
        try:
            app = create_app(paper_persistence)
            with TestClient(app):
                pass  # startup runs on enter, shutdown on exit.
        finally:
            loguru_logger.remove(handler_id)
        joined = " | ".join(records)
        assert "starting" in joined
        assert "stopping" in joined

    def test_lifespan_calls_close_idempotent(
        self, tmp_path: Path,
    ) -> None:
        store = make_persistence(tmp_path)
        app = create_app(store)
        with TestClient(app):
            pass
        # After lifespan shutdown, close() ran; calling again is a no-op
        # (DEC-017 contract — idempotent).
        store.close()
        store.close()

    def test_lifespan_yields_in_normal_path(
        self, paper_persistence: Any,
    ) -> None:
        # Smoke: TestClient enters lifespan; a GET inside the context
        # confirms ``yield`` happens between startup and shutdown.
        app = create_app(paper_persistence)
        with TestClient(app) as client:
            r = client.get("/healthz")
            assert r.status_code == 200


# ---------------------------------------------------------------------------
# TestCORS.
# ---------------------------------------------------------------------------
class TestCORS:
    """CORS middleware — DA7 + env override."""

    def test_da7_cors_allows_cross_origin_request(
        self, paper_persistence: Any,
    ) -> None:
        app = create_app(paper_persistence)
        with TestClient(app) as client:
            r = client.get(
                "/healthz",
                headers={"Origin": "http://localhost:3000"},
            )
        assert r.status_code == 200
        # FastAPI/Starlette echoes the origin (or ``*`` for wildcard).
        assert r.headers.get("access-control-allow-origin") in {
            "*",
            "http://localhost:3000",
        }

    def test_cors_restricted_origin_via_config(
        self, paper_persistence: Any,
    ) -> None:
        cfg = make_dashboard_config(
            cors_origins=("https://allowed.test",),
        )
        app = create_app(paper_persistence, cfg)
        with TestClient(app) as client:
            r_allowed = client.options(
                "/healthz",
                headers={
                    "Origin": "https://allowed.test",
                    "Access-Control-Request-Method": "GET",
                },
            )
            r_denied = client.options(
                "/healthz",
                headers={
                    "Origin": "https://denied.test",
                    "Access-Control-Request-Method": "GET",
                },
            )
        # Allowed origin echoed back; denied origin gets no
        # access-control-allow-origin header.
        assert r_allowed.headers.get("access-control-allow-origin") == (
            "https://allowed.test"
        )
        assert "access-control-allow-origin" not in {
            k.lower() for k in r_denied.headers
        } or r_denied.headers.get("access-control-allow-origin") != (
            "https://denied.test"
        )

    def test_cors_from_env_override_propagates(
        self,
        paper_persistence: Any,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setenv(
            _ENV_CORS_ORIGINS,
            "https://a.test,https://b.test",
        )
        cfg = DashboardConfig.from_env()
        app = create_app(paper_persistence, cfg)
        assert app.state.config.cors_origins == (
            "https://a.test",
            "https://b.test",
        )


# ---------------------------------------------------------------------------
# TestDependencyInjection.
# ---------------------------------------------------------------------------
class TestDependencyInjection:
    """get_persistence dependency — direct call + override."""

    def test_get_persistence_returns_app_state_instance(
        self, paper_persistence: Any,
    ) -> None:
        app = create_app(paper_persistence)
        # Build a fake Request-like object exposing .app.state.persistence.

        class _FakeRequest:
            def __init__(self, app: FastAPI) -> None:
                self.app = app

        req = _FakeRequest(app)
        got = get_persistence(req)  # type: ignore[arg-type]
        assert got is paper_persistence

    def test_get_persistence_override_via_state(
        self, paper_persistence: Any, tmp_path: Path,
    ) -> None:
        app = create_app(paper_persistence)
        other = make_persistence(tmp_path, db_name="other.db")
        try:
            # Drop the connection so it lazy-reopens in the request
            # thread (SQLite stdlib uses ``check_same_thread=True``).
            other.close()
            app.state.persistence = other
            with TestClient(app) as client:
                r = client.get("/healthz")
            assert r.status_code == 200
            assert r.json()["schema_version"] == 1
        finally:
            other.close()
