"""Dashboard CLI launcher — Phase 5 module 26 (last core module).

Per ``docs/briefs/brief_dashboard_main_v1_0.md`` v1.0 + 7 DM-Q AGREE
strict + Strategist R3-D1 mini-directive (Round 3 GO).

Exposes a sub-typer ``dashboard`` mounted on the root CLI (cf.
:mod:`trader_bot.cli`) with the single command::

    trader-bot dashboard run [--host 127.0.0.1] [--port 8000]
                             [--reload] [--persistence-path ./data/state.db]

The command :

1. Validates the persistence path exists (else logs + ``typer.Exit(1)``).
2. Reads ``operating_mode`` from the env var
   ``TRADER_BOT_OPERATING_MODE`` (default ``PAPER_TRADING``) —
   PH5-D28.
3. Builds the :class:`PersistenceStore` (DEC-017 — PR1 raise PILOT /
   AUTONOMOUS).
4. Builds the :class:`DashboardConfig` + invokes
   :func:`trader_bot.dashboard.create_app` (DEC-024 — DA-Q7 raise
   PILOT, unreachable in practice when PR1 already raised).
5. Mounts the audit + web routers (DEC-025 + DEC-026).
6. Starts uvicorn (PH5-D27 — tests mock ``uvicorn.run`` via
   ``monkeypatch.setattr``).

**Contracts** :

* **PH5-D26** — Sub-typer pattern (cohérent ``data_app`` /
  ``universe_app`` Phase 1).
* **PH5-D27** — Tests never invoke uvicorn for real (mocked).
* **PH5-D28** — ``operating_mode`` injected via env var.
* GF-1 — pas de push.
* Mode-aware GF-2 héritage : refus dur PILOT / AUTONOMOUS via
  PR1 / DA-Q7 (ValueError unifié dans le ``try/except``).
"""

from __future__ import annotations

import os
from pathlib import Path

import typer
import uvicorn

from trader_bot.dashboard.app import DashboardConfig, create_app
from trader_bot.dashboard.endpoints import (
    extend_app_with_audit_router,
    extend_app_with_ohlcv_router,
    extend_app_with_signals_router,
    extend_app_with_web_router,
)
from trader_bot.dashboard.static_assets import extend_app_with_static_assets
from trader_bot.state.persistence import PersistenceStore
from trader_bot.state.types import OperatingMode
from trader_bot.utils.logging import configure_logging, logger

# ---------------------------------------------------------------------------
# Defaults (DM-Q1..5 locks).
# ---------------------------------------------------------------------------
_DEFAULT_HOST: str = "127.0.0.1"                       # DM-Q1 localhost
_DEFAULT_PORT: int = 8000                              # DM-Q2 IANA non-priv
_DEFAULT_PERSISTENCE_PATH: Path = Path("./data/state.db")  # DM-Q4
_ENV_OPERATING_MODE: str = "TRADER_BOT_OPERATING_MODE"     # DM-Q5
_DEFAULT_OPERATING_MODE: OperatingMode = "PAPER_TRADING"


dashboard_app = typer.Typer(help="Dashboard server commands")


# ---------------------------------------------------------------------------
# Sub-command: trader-bot dashboard run [...]
# ---------------------------------------------------------------------------
@dashboard_app.command("run")
def dashboard_run(
    host: str = typer.Option(_DEFAULT_HOST, help="Host interface to bind"),
    port: int = typer.Option(
        _DEFAULT_PORT, min=1, max=65535, help="TCP port (1-65535)",
    ),
    reload: bool = typer.Option(
        False, help="Enable uvicorn auto-reload (dev only)",
    ),
    persistence_path: Path = typer.Option(
        _DEFAULT_PERSISTENCE_PATH,
        help="Path to the SQLite state.db (must exist)",
    ),
) -> None:
    """Run the dashboard FastAPI server via uvicorn.

    Per Strategist R3-D1 lock — operating_mode is read from the env
    var ``TRADER_BOT_OPERATING_MODE`` (default ``PAPER_TRADING``).
    Refusal of ``PILOT`` / ``AUTONOMOUS`` modes is delegated to
    :class:`PersistenceStore` (DEC-017 PR1) and :func:`create_app`
    (DEC-024 DA-Q7) ; both raise :class:`ValueError`, which is caught
    once and surfaced as ``typer.Exit(1)`` with a logged error.
    """
    configure_logging()
    if not persistence_path.exists():
        logger.bind(
            event="dashboard_persistence_missing",
            path=str(persistence_path),
        ).error(
            "Persistence path not found: {}", persistence_path,
        )
        raise typer.Exit(code=1)

    operating_mode = os.environ.get(
        _ENV_OPERATING_MODE, _DEFAULT_OPERATING_MODE,
    )
    try:
        store = PersistenceStore(
            db_path=persistence_path,
            operating_mode=operating_mode,  # type: ignore[arg-type]
        )  # DEC-017 PR1 raise on PILOT / AUTONOMOUS.
        config = DashboardConfig(
            operating_mode=operating_mode,  # type: ignore[arg-type]
        )
        app = create_app(store, config=config)  # DEC-024 DA-Q7 raise.
        extend_app_with_audit_router(app)
        extend_app_with_web_router(app)
        extend_app_with_signals_router(app)
        extend_app_with_ohlcv_router(app)
        extend_app_with_static_assets(app)
    except ValueError as exc:
        logger.bind(
            event="dashboard_refused",
            error=str(exc),
            operating_mode=operating_mode,
        ).error("Dashboard refused to start: {}", exc)
        raise typer.Exit(code=1) from exc

    logger.bind(
        event="dashboard_starting",
        host=host, port=port, reload=reload,
        operating_mode=operating_mode,
        persistence_path=str(persistence_path),
    ).info(
        "Dashboard starting on {}:{} mode={} reload={}",
        host, port, operating_mode, reload,
    )
    uvicorn.run(app, host=host, port=port, reload=reload)


__all__ = [
    "dashboard_app",
    "dashboard_run",
]
