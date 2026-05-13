"""Dashboard endpoints — Phase 5 modules 24 + 25.

* Module 24 (:mod:`trader_bot.dashboard.endpoints.audit`) — read-only
  API endpoints over :class:`PersistenceStore` audit tables.
* Module 25 (:mod:`trader_bot.dashboard.endpoints.web`) — read-only
  HTML pages (Jinja2 + Plotly + Bootstrap CDN) for the dashboard UI.

Public re-exports::

    from trader_bot.dashboard.endpoints import (
        audit_router,
        extend_app_with_audit_router,
        web_router,
        extend_app_with_web_router,
    )
"""

from trader_bot.dashboard.endpoints.audit import (
    audit_router,
    extend_app_with_audit_router,
)
from trader_bot.dashboard.endpoints.web import (
    extend_app_with_web_router,
    web_router,
)

__all__ = [
    "audit_router",
    "extend_app_with_audit_router",
    "extend_app_with_web_router",
    "web_router",
]
