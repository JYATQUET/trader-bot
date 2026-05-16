"""Dashboard endpoints — Phase 5 modules 24 + 25 + Phase 13 module 39.

* Module 24 (:mod:`trader_bot.dashboard.endpoints.audit`) — read-only
  API endpoints over :class:`PersistenceStore` audit tables.
* Module 25 (:mod:`trader_bot.dashboard.endpoints.web`) — read-only
  HTML pages (Jinja2 + Plotly + Bootstrap CDN) for the dashboard UI.
* Module 39 (:mod:`trader_bot.dashboard.endpoints.signals`) — scoring
  v2.0 signals list + detail + validate/reject endpoints (DEC-044).
"""

from trader_bot.dashboard.endpoints.audit import (
    audit_router,
    extend_app_with_audit_router,
)
from trader_bot.dashboard.endpoints.ohlcv import (
    extend_app_with_ohlcv_router,
    ohlcv_router,
)
from trader_bot.dashboard.endpoints.signals import (
    extend_app_with_signals_router,
    signals_router,
)
from trader_bot.dashboard.endpoints.web import (
    extend_app_with_web_router,
    web_router,
)

__all__ = [
    "audit_router",
    "extend_app_with_audit_router",
    "extend_app_with_ohlcv_router",
    "extend_app_with_signals_router",
    "extend_app_with_web_router",
    "ohlcv_router",
    "signals_router",
    "web_router",
]
