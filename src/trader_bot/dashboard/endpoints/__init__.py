"""Dashboard endpoints — Phase 5 modules 24 + 25.

* Module 24 (this module): ``audit`` — read-only API endpoints over
  :class:`PersistenceStore` audit tables. See
  :mod:`trader_bot.dashboard.endpoints.audit`.
* Module 25 (next): ``web`` — jinja2 HTML templates for the dashboard
  UI.

Public re-exports::

    from trader_bot.dashboard.endpoints import (
        audit_router,
        extend_app_with_audit_router,
    )
"""

from trader_bot.dashboard.endpoints.audit import (
    audit_router,
    extend_app_with_audit_router,
)

__all__ = ["audit_router", "extend_app_with_audit_router"]
