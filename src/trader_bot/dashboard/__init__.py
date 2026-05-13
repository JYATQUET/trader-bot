"""Dashboard layer — Phase 5 modules 23-26.

Module 23: FastAPI app setup + lifespan + dependency injection
(this module — :mod:`trader_bot.dashboard.app`).

Future Phase 5 modules:

* Module 24: audit API endpoints (read-only) attaching to
  ``DashboardConfig.api_prefix``.
* Module 25: web endpoints + jinja2 templates attaching to
  ``DashboardConfig.web_prefix``.
* Module 26: CLI entry point invoking uvicorn.

Public surface re-exported here for convenience::

    from trader_bot.dashboard import create_app, DashboardConfig

    app = create_app(persistence, DashboardConfig(operating_mode="PAPER_TRADING"))
"""

from trader_bot.dashboard.app import (
    DashboardConfig,
    DashboardOperatingMode,
    HealthResponse,
    create_app,
    get_persistence,
)

__all__ = [
    "DashboardConfig",
    "DashboardOperatingMode",
    "HealthResponse",
    "create_app",
    "get_persistence",
]
