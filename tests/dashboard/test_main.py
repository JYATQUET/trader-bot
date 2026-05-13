"""Tests for ``trader_bot.dashboard.main`` (Phase 5 module 26 — final core).

Cover DM1-DM6 cas extrêmes from the brief + R3-D1 corrected workflow
+ Strategist mini-directive ValueError catch unifié.

* :class:`TestDashboardRunDefaults` — DM1 (default args + uvicorn.run
  mock).
* :class:`TestDashboardRunCustomArgs` — DM2 (custom host/port/reload).
* :class:`TestDashboardRunValidation` — DM3 (port out of range) +
  bonus port=0 / port=70000.
* :class:`TestDashboardRunPersistenceMissing` — DM4 (path inexistant
  → Exit(1)).
* :class:`TestDashboardRunModeRefused` — DM5 (PILOT / AUTONOMOUS via
  env → ValueError catched → Exit(1)).
* :class:`TestRouterMounting` — DM6 (audit + web routers mounted
  post-assembly).
* :class:`TestCliIntegration` — CliRunner end-to-end smoke + help.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

import trader_bot.dashboard.main as dashboard_main
from tests.dashboard._factories import make_persistence
from trader_bot.cli import app as root_cli
from trader_bot.dashboard.main import (
    _DEFAULT_HOST,
    _DEFAULT_PORT,
    _ENV_OPERATING_MODE,
    dashboard_app,
    dashboard_run,
)


# ---------------------------------------------------------------------------
# Fixtures.
# ---------------------------------------------------------------------------
@pytest.fixture()
def seeded_db(tmp_path: Path) -> Path:
    """Return a path to a real SQLite state.db seeded by PersistenceStore."""
    store = make_persistence(tmp_path, db_name="state.db")
    store.close()
    db_path = tmp_path / "state.db"
    assert db_path.exists()
    return db_path


@pytest.fixture()
def uvicorn_spy(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Patch ``uvicorn.run`` so tests never start a real server.

    PH5-D27 lock — no actual uvicorn launch in pytest. Returns a
    mutable dict whose ``calls`` list captures every invocation.
    """
    calls: list[dict[str, Any]] = []

    def _fake_run(app_arg: Any, **kwargs: Any) -> None:
        calls.append({"app": app_arg, **kwargs})

    monkeypatch.setattr(
        "trader_bot.dashboard.main.uvicorn.run", _fake_run,
    )
    return calls


# ---------------------------------------------------------------------------
# TestDashboardRunDefaults — DM1.
# ---------------------------------------------------------------------------
class TestDashboardRunDefaults:
    """DM1 — default args → uvicorn.run called with PAPER_TRADING."""

    def test_dm1_default_args_invoke_uvicorn(
        self,
        seeded_db: Path,
        uvicorn_spy: list[dict[str, Any]],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.delenv(_ENV_OPERATING_MODE, raising=False)
        dashboard_run(
            host=_DEFAULT_HOST,
            port=_DEFAULT_PORT,
            reload=False,
            persistence_path=seeded_db,
        )
        assert len(uvicorn_spy) == 1
        call = uvicorn_spy[0]
        assert call["host"] == _DEFAULT_HOST
        assert call["port"] == _DEFAULT_PORT
        assert call["reload"] is False
        # The FastAPI app instance is the first positional argument.
        from fastapi import FastAPI
        assert isinstance(call["app"], FastAPI)
        assert call["app"].state.config.operating_mode == "PAPER_TRADING"


# ---------------------------------------------------------------------------
# TestDashboardRunCustomArgs — DM2.
# ---------------------------------------------------------------------------
class TestDashboardRunCustomArgs:
    """DM2 — custom host/port/reload propagate to uvicorn.run."""

    def test_dm2_custom_kwargs_propagate(
        self,
        seeded_db: Path,
        uvicorn_spy: list[dict[str, Any]],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.delenv(_ENV_OPERATING_MODE, raising=False)
        dashboard_run(
            host="0.0.0.0",
            port=9000,
            reload=True,
            persistence_path=seeded_db,
        )
        call = uvicorn_spy[0]
        assert call["host"] == "0.0.0.0"
        assert call["port"] == 9000
        assert call["reload"] is True

    def test_backtest_mode_via_env_accepted(
        self,
        seeded_db: Path,
        uvicorn_spy: list[dict[str, Any]],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        # Re-seed DB in BACKTEST mode so PersistenceStore re-opens cleanly.
        # The DB created by the fixture was PAPER_TRADING but module 18
        # only stores the mode in meta on first seed ; reopening with
        # BACKTEST is allowed.
        monkeypatch.setenv(_ENV_OPERATING_MODE, "BACKTEST")
        dashboard_run(
            host=_DEFAULT_HOST, port=_DEFAULT_PORT,
            reload=False, persistence_path=seeded_db,
        )
        assert len(uvicorn_spy) == 1
        assert (
            uvicorn_spy[0]["app"].state.config.operating_mode == "BACKTEST"
        )


# ---------------------------------------------------------------------------
# TestDashboardRunValidation — DM3 + bonus.
# ---------------------------------------------------------------------------
class TestDashboardRunValidation:
    """DM3 — port out of range raises via typer Option(min/max)."""

    def test_dm3_port_too_high_rejected_by_cli(
        self,
        seeded_db: Path,
        uvicorn_spy: list[dict[str, Any]],
    ) -> None:
        runner = CliRunner()
        result = runner.invoke(
            root_cli,
            [
                "dashboard", "run",
                "--port", "70000",
                "--persistence-path", str(seeded_db),
            ],
        )
        # typer Option(min=1, max=65535) → exit 2 via click validation.
        assert result.exit_code != 0
        assert len(uvicorn_spy) == 0

    def test_port_zero_rejected_by_cli(
        self,
        seeded_db: Path,
        uvicorn_spy: list[dict[str, Any]],
    ) -> None:
        runner = CliRunner()
        result = runner.invoke(
            root_cli,
            [
                "dashboard", "run",
                "--port", "0",
                "--persistence-path", str(seeded_db),
            ],
        )
        assert result.exit_code != 0
        assert len(uvicorn_spy) == 0

    def test_port_max_accepted(
        self,
        seeded_db: Path,
        uvicorn_spy: list[dict[str, Any]],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.delenv(_ENV_OPERATING_MODE, raising=False)
        dashboard_run(
            host=_DEFAULT_HOST,
            port=65535,
            reload=False,
            persistence_path=seeded_db,
        )
        assert uvicorn_spy[0]["port"] == 65535


# ---------------------------------------------------------------------------
# TestDashboardRunPersistenceMissing — DM4.
# ---------------------------------------------------------------------------
class TestDashboardRunPersistenceMissing:
    """DM4 — persistence path inexistant → typer.Exit(1) with logged error."""

    def test_dm4_missing_persistence_path_exits_1(
        self,
        tmp_path: Path,
        uvicorn_spy: list[dict[str, Any]],
    ) -> None:
        import typer

        bogus = tmp_path / "does_not_exist.db"
        assert not bogus.exists()
        with pytest.raises(typer.Exit) as exc_info:
            dashboard_run(
                host=_DEFAULT_HOST,
                port=_DEFAULT_PORT,
                reload=False,
                persistence_path=bogus,
            )
        assert exc_info.value.exit_code == 1
        assert len(uvicorn_spy) == 0


# ---------------------------------------------------------------------------
# TestDashboardRunModeRefused — DM5.
# ---------------------------------------------------------------------------
class TestDashboardRunModeRefused:
    """DM5 — TRADER_BOT_OPERATING_MODE=PILOT → ValueError → Exit(1)."""

    def test_dm5_pilot_mode_refused(
        self,
        seeded_db: Path,
        uvicorn_spy: list[dict[str, Any]],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        import typer

        monkeypatch.setenv(_ENV_OPERATING_MODE, "PILOT")
        with pytest.raises(typer.Exit) as exc_info:
            dashboard_run(
                host=_DEFAULT_HOST,
                port=_DEFAULT_PORT,
                reload=False,
                persistence_path=seeded_db,
            )
        assert exc_info.value.exit_code == 1
        # PR1 raise from PersistenceStore is the first source. Either
        # message is acceptable per the unified-catch contract.
        assert exc_info.value.__cause__ is not None
        assert isinstance(exc_info.value.__cause__, ValueError)
        assert len(uvicorn_spy) == 0

    def test_autonomous_mode_refused(
        self,
        seeded_db: Path,
        uvicorn_spy: list[dict[str, Any]],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        import typer

        monkeypatch.setenv(_ENV_OPERATING_MODE, "AUTONOMOUS")
        with pytest.raises(typer.Exit) as exc_info:
            dashboard_run(
                host=_DEFAULT_HOST,
                port=_DEFAULT_PORT,
                reload=False,
                persistence_path=seeded_db,
            )
        assert exc_info.value.exit_code == 1
        assert isinstance(exc_info.value.__cause__, ValueError)
        assert len(uvicorn_spy) == 0


# ---------------------------------------------------------------------------
# TestRouterMounting — DM6.
# ---------------------------------------------------------------------------
class TestRouterMounting:
    """DM6 — audit + web routers mounted post create_app."""

    def test_dm6_routers_mounted_on_app(
        self,
        seeded_db: Path,
        uvicorn_spy: list[dict[str, Any]],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.delenv(_ENV_OPERATING_MODE, raising=False)
        dashboard_run(
            host=_DEFAULT_HOST,
            port=_DEFAULT_PORT,
            reload=False,
            persistence_path=seeded_db,
        )
        app = uvicorn_spy[0]["app"]
        paths = {getattr(r, "path", None) for r in app.routes}
        # Module 23 health endpoint.
        assert "/healthz" in paths
        # Module 24 audit endpoints (sampled).
        for p in ("/api/events", "/api/trades", "/api/runs",
                  "/api/kill_switches"):
            assert p in paths, f"audit route {p} missing"
        # Module 25 web pages (sampled).
        for p in ("/", "/signals/today", "/positions/active",
                  "/history/30d", "/kill-switches/log"):
            assert p in paths, f"web route {p} missing"


# ---------------------------------------------------------------------------
# TestCliIntegration — end-to-end help + sub-app wiring.
# ---------------------------------------------------------------------------
class TestCliIntegration:
    """End-to-end smoke via :class:`CliRunner` (PH5-D26 sub-typer)."""

    def test_root_help_lists_dashboard_subcommand(self) -> None:
        runner = CliRunner()
        result = runner.invoke(root_cli, ["--help"])
        assert result.exit_code == 0
        assert "dashboard" in result.stdout

    def test_dashboard_help_lists_run(self) -> None:
        runner = CliRunner()
        result = runner.invoke(root_cli, ["dashboard", "--help"])
        assert result.exit_code == 0
        assert "run" in result.stdout

    def test_dashboard_run_help_lists_options(self) -> None:
        runner = CliRunner()
        result = runner.invoke(root_cli, ["dashboard", "run", "--help"])
        assert result.exit_code == 0
        assert "--host" in result.stdout
        assert "--port" in result.stdout
        assert "--reload" in result.stdout
        assert "--persistence-path" in result.stdout

    def test_dashboard_app_is_typer_instance(self) -> None:
        import typer
        assert isinstance(dashboard_app, typer.Typer)

    def test_default_constants_match_strategist_locks(self) -> None:
        # DM-Q1/DM-Q2/DM-Q4/DM-Q5 verbatim against R3-D1 lock.
        assert dashboard_main._DEFAULT_HOST == "127.0.0.1"
        assert dashboard_main._DEFAULT_PORT == 8000
        assert str(dashboard_main._DEFAULT_PERSISTENCE_PATH).replace(
            "\\", "/",
        ).endswith("data/state.db")
        assert dashboard_main._ENV_OPERATING_MODE == (
            "TRADER_BOT_OPERATING_MODE"
        )
        assert dashboard_main._DEFAULT_OPERATING_MODE == "PAPER_TRADING"
