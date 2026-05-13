"""Dashboard audit endpoints — Phase 5 module 24.

Per ``docs/briefs/brief_dashboard_audit_v1_0.md`` v1.0 + 10 AU-Q
AGREE strict + lock v1.1 module 18 §L1-§L4 (paginated query helpers).
Read-only API consuming :class:`PersistenceStore` (DEC-017) for
audit views. Mounted on the FastAPI app built by
:func:`trader_bot.dashboard.create_app` (DEC-024).

**Contrats** (PH5-D18..D22) :

* **PH5-D18** — Read-only strict v1.0. All routes are ``GET``.
* **PH5-D19** — Pagination uniforme ``limit / offset`` (default 50,
  max 500) via ``fastapi.Query(ge=…, le=…)``.
* **PH5-D20** — Pydantic v2 response models, frozen via
  ``ConfigDict(frozen=True)``.
* **PH5-D21** — Dependency injection via ``Depends(get_persistence)``
  (DEC-024 héritage).
* **PH5-D22** — Mount via :func:`extend_app_with_audit_router` ; the
  caller (CLI module 26 or tests) calls this AFTER ``create_app`` to
  add audit routes without modifying ``app.py`` (DEC-024 verrouillé).

**Endpoints** :

* ``GET /api/events`` — query events_ledger with filters + pagination.
* ``GET /api/trades`` — query trades_state with filters + pagination.
* ``GET /api/trades/{trade_id}`` — fetch a single trade (404 if missing).
* ``GET /api/runs`` — query runs with filters + pagination.
* ``GET /api/runs/{run_id}`` — fetch a single run (404 if missing).
* ``GET /api/kill_switches`` — query kill_switches_log with filters +
  pagination.

Errors :

* ``404`` — path id (trade_id/run_id) not found.
* ``422`` — FastAPI auto-validation on query params (limit > 500,
  invalid datetime, …).
* ``500`` — :class:`PersistenceError` or unexpected SQLite error
  (logged with full detail, response body generic to avoid leaking
  SQL internals — AU-Q8 lock).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query
from pydantic import BaseModel, ConfigDict

from trader_bot.dashboard.app import get_persistence
from trader_bot.state.persistence import (
    EventRecord,
    KillSwitchTrigger,
    PersistenceError,
    PersistenceStore,
    RunRecord,
    TradeStateSnapshot,
)
from trader_bot.utils.logging import logger

# ---------------------------------------------------------------------------
# Pagination constants (PH5-D19 + AU-Q2 lock).
# ---------------------------------------------------------------------------
_DEFAULT_LIMIT: int = 50
_MAX_LIMIT: int = 500


# ---------------------------------------------------------------------------
# Pydantic v2 response models (PH5-D20 + AU-Q9 frozen via ConfigDict).
# ---------------------------------------------------------------------------
class EventResponse(BaseModel):
    """Mirror of :class:`EventRecord` (DEC-017) for ``/api/events``."""

    model_config = ConfigDict(frozen=True)

    event_id: str
    timestamp: datetime
    run_id: str | None
    trade_id: str | None
    event_type: str
    payload: dict[str, Any]


class TradeStateResponse(BaseModel):
    """Mirror of :class:`TradeStateSnapshot` for ``/api/trades``.

    Date fields ``signal_date`` / ``breakout_date`` / ``entry_date`` /
    ``exit_date`` are stored as ISO ``str`` in DEC-017 ; Pydantic v2
    coerces them to ``date`` automatically when the format matches
    ``YYYY-MM-DD`` (AU-Q10 lock).
    """

    model_config = ConfigDict(frozen=True)

    trade_id: str
    ticker: str
    signal_date: date
    breakout_date: date | None
    entry_date: date | None
    exit_date: date | None
    phase: str
    current_regime: str | None
    entry_price: float | None
    stop_current: float | None
    target_r1: float | None
    target_r2: float | None
    qty_initial: int | None
    qty_remaining: int | None
    pnl_r: float
    pnl_eur: float
    risk_budget_eur: float
    fx_rate_used: float
    last_update_at: datetime
    exit_reason: str | None


class RunResponse(BaseModel):
    """Mirror of :class:`RunRecord` for ``/api/runs``."""

    model_config = ConfigDict(frozen=True)

    run_id: str
    started_at: datetime
    completed_at: datetime | None
    cycle_type: str
    config_hash: str
    universe_size: int
    n_signals_eval: int
    n_orders_placed: int
    status: str
    error_msg: str | None


class KillSwitchTriggerResponse(BaseModel):
    """Mirror of :class:`KillSwitchTrigger` for ``/api/kill_switches``."""

    model_config = ConfigDict(frozen=True)

    trigger_id: str
    triggered_at: datetime
    switch_name: str
    severity: str
    reason: str
    resolved_at: datetime | None
    resolution_note: str | None


class PaginatedResponse(BaseModel):
    """Generic paginated envelope for list endpoints (PH5-D19 + AU-Q4)."""

    model_config = ConfigDict(frozen=True)

    items: list[
        EventResponse
        | TradeStateResponse
        | RunResponse
        | KillSwitchTriggerResponse
    ]
    total: int
    limit: int
    offset: int


# ---------------------------------------------------------------------------
# Conversion helpers (DEC-017 dataclass → Pydantic response — AU-Q10).
# ---------------------------------------------------------------------------
def _event_to_response(record: EventRecord) -> EventResponse:
    return EventResponse.model_validate(
        {
            "event_id": record.event_id,
            "timestamp": record.timestamp,
            "run_id": record.run_id,
            "trade_id": record.trade_id,
            "event_type": record.event_type,
            "payload": record.payload,
        },
    )


def _trade_to_response(snapshot: TradeStateSnapshot) -> TradeStateResponse:
    return TradeStateResponse.model_validate(
        {
            "trade_id": snapshot.trade_id,
            "ticker": snapshot.ticker,
            "signal_date": snapshot.signal_date,
            "breakout_date": snapshot.breakout_date,
            "entry_date": snapshot.entry_date,
            "exit_date": snapshot.exit_date,
            "phase": snapshot.phase,
            "current_regime": snapshot.current_regime,
            "entry_price": snapshot.entry_price,
            "stop_current": snapshot.stop_current,
            "target_r1": snapshot.target_r1,
            "target_r2": snapshot.target_r2,
            "qty_initial": snapshot.qty_initial,
            "qty_remaining": snapshot.qty_remaining,
            "pnl_r": snapshot.pnl_r,
            "pnl_eur": snapshot.pnl_eur,
            "risk_budget_eur": snapshot.risk_budget_eur,
            "fx_rate_used": snapshot.fx_rate_used,
            "last_update_at": snapshot.last_update_at,
            "exit_reason": snapshot.exit_reason,
        },
    )


def _run_to_response(record: RunRecord) -> RunResponse:
    return RunResponse.model_validate(
        {
            "run_id": record.run_id,
            "started_at": record.started_at,
            "completed_at": record.completed_at,
            "cycle_type": record.cycle_type,
            "config_hash": record.config_hash,
            "universe_size": record.universe_size,
            "n_signals_eval": record.n_signals_eval,
            "n_orders_placed": record.n_orders_placed,
            "status": record.status,
            "error_msg": record.error_msg,
        },
    )


def _kill_to_response(
    trigger: KillSwitchTrigger,
) -> KillSwitchTriggerResponse:
    return KillSwitchTriggerResponse.model_validate(
        {
            "trigger_id": trigger.trigger_id,
            "triggered_at": trigger.triggered_at,
            "switch_name": trigger.switch_name,
            "severity": trigger.severity,
            "reason": trigger.reason,
            "resolved_at": trigger.resolved_at,
            "resolution_note": trigger.resolution_note,
        },
    )


def _wrap_persistence_call(
    endpoint: str, fn: Any, *args: Any, **kwargs: Any,
) -> Any:
    """Run a persistence query, surfacing 500 on :class:`PersistenceError`
    or unexpected ``sqlite3`` failures while keeping the response body
    generic (AU-Q8 lock — never leak SQL detail in HTTP responses).
    """
    try:
        return fn(*args, **kwargs)
    except PersistenceError as exc:
        logger.bind(
            event="audit_persistence_error",
            endpoint=endpoint,
            error=str(exc),
        ).error("/api {} persistence error: {}", endpoint, exc)
        raise HTTPException(
            status_code=500, detail="persistence error",
        ) from exc
    except Exception as exc:
        logger.bind(
            event="audit_unexpected_error",
            endpoint=endpoint,
            error=str(exc),
            error_type=type(exc).__name__,
        ).error("/api {} unexpected error: {}", endpoint, exc)
        raise HTTPException(
            status_code=500, detail="persistence error",
        ) from exc


# ---------------------------------------------------------------------------
# Router.
# ---------------------------------------------------------------------------
audit_router = APIRouter(prefix="/api", tags=["audit"])


# ---------------------------------------------------------------------------
# /api/events.
# ---------------------------------------------------------------------------
@audit_router.get("/events", response_model=PaginatedResponse)
def get_events(
    persistence: PersistenceStore = Depends(get_persistence),
    *,
    run_id: str | None = Query(default=None),
    trade_id: str | None = Query(default=None),
    event_type: str | None = Query(default=None),
    since: datetime | None = Query(default=None),
    until: datetime | None = Query(default=None),
    limit: int = Query(default=_DEFAULT_LIMIT, ge=1, le=_MAX_LIMIT),
    offset: int = Query(default=0, ge=0),
) -> PaginatedResponse:
    """GET /api/events — query ``events_ledger`` with filters + pagination."""
    rows, total = _wrap_persistence_call(
        "events",
        persistence.query_events,
        run_id=run_id, trade_id=trade_id, event_type=event_type,
        since=since, until=until, limit=limit, offset=offset,
    )
    items = [_event_to_response(r) for r in rows]
    logger.bind(
        event="audit_events", endpoint="/api/events",
        n_results=len(items), total=total,
    ).debug("/api/events returned {} of {}", len(items), total)
    return PaginatedResponse(
        items=list(items), total=total, limit=limit, offset=offset,
    )


# ---------------------------------------------------------------------------
# /api/trades.
# ---------------------------------------------------------------------------
@audit_router.get("/trades", response_model=PaginatedResponse)
def get_trades(
    persistence: PersistenceStore = Depends(get_persistence),
    *,
    ticker: str | None = Query(default=None),
    phase: str | None = Query(default=None),
    only_active: bool = Query(default=False),
    since: datetime | None = Query(default=None),
    until: datetime | None = Query(default=None),
    limit: int = Query(default=_DEFAULT_LIMIT, ge=1, le=_MAX_LIMIT),
    offset: int = Query(default=0, ge=0),
) -> PaginatedResponse:
    """GET /api/trades — query ``trades_state`` with filters + pagination.

    Per L2 precedence rule, an explicit ``phase`` query overrides
    ``only_active`` (the latter is silently ignored when ``phase`` is
    set).
    """
    rows, total = _wrap_persistence_call(
        "trades",
        persistence.list_trades,
        ticker=ticker, phase=phase, only_active=only_active,
        since=since, until=until, limit=limit, offset=offset,
    )
    items = [_trade_to_response(r) for r in rows]
    logger.bind(
        event="audit_trades", endpoint="/api/trades",
        n_results=len(items), total=total,
    ).debug("/api/trades returned {} of {}", len(items), total)
    return PaginatedResponse(
        items=list(items), total=total, limit=limit, offset=offset,
    )


@audit_router.get("/trades/{trade_id}", response_model=TradeStateResponse)
def get_trade_by_id(
    trade_id: str,
    persistence: PersistenceStore = Depends(get_persistence),
) -> TradeStateResponse:
    """GET /api/trades/{trade_id} — single trade or 404."""
    snapshot = _wrap_persistence_call(
        "trades/{id}", persistence.get_trade, trade_id,
    )
    if snapshot is None:
        raise HTTPException(
            status_code=404, detail=f"trade {trade_id!r} not found",
        )
    return _trade_to_response(snapshot)


# ---------------------------------------------------------------------------
# /api/runs.
# ---------------------------------------------------------------------------
@audit_router.get("/runs", response_model=PaginatedResponse)
def get_runs(
    persistence: PersistenceStore = Depends(get_persistence),
    *,
    cycle_type: Literal["WEEKLY", "DAILY", "BOOTSTRAP"] | None = Query(
        default=None,
    ),
    status: Literal[
        "IN_PROGRESS", "COMPLETED", "FAILED", "KILLED",
    ] | None = Query(default=None),
    since: datetime | None = Query(default=None),
    until: datetime | None = Query(default=None),
    limit: int = Query(default=_DEFAULT_LIMIT, ge=1, le=_MAX_LIMIT),
    offset: int = Query(default=0, ge=0),
) -> PaginatedResponse:
    """GET /api/runs — query ``runs`` with filters + pagination."""
    rows, total = _wrap_persistence_call(
        "runs",
        persistence.list_runs,
        cycle_type=cycle_type, status=status,
        since=since, until=until, limit=limit, offset=offset,
    )
    items = [_run_to_response(r) for r in rows]
    logger.bind(
        event="audit_runs", endpoint="/api/runs",
        n_results=len(items), total=total,
    ).debug("/api/runs returned {} of {}", len(items), total)
    return PaginatedResponse(
        items=list(items), total=total, limit=limit, offset=offset,
    )


@audit_router.get("/runs/{run_id}", response_model=RunResponse)
def get_run_by_id(
    run_id: str,
    persistence: PersistenceStore = Depends(get_persistence),
) -> RunResponse:
    """GET /api/runs/{run_id} — single run or 404."""
    record = _wrap_persistence_call(
        "runs/{id}", persistence.get_run, run_id,
    )
    if record is None:
        raise HTTPException(
            status_code=404, detail=f"run {run_id!r} not found",
        )
    return _run_to_response(record)


# ---------------------------------------------------------------------------
# /api/kill_switches.
# ---------------------------------------------------------------------------
@audit_router.get("/kill_switches", response_model=PaginatedResponse)
def get_kill_switches(
    persistence: PersistenceStore = Depends(get_persistence),
    *,
    switch_name: str | None = Query(default=None),
    severity: Literal["WARN", "HIGH", "CRITICAL"] | None = Query(
        default=None,
    ),
    only_unresolved: bool = Query(default=False),
    since: datetime | None = Query(default=None),
    until: datetime | None = Query(default=None),
    limit: int = Query(default=_DEFAULT_LIMIT, ge=1, le=_MAX_LIMIT),
    offset: int = Query(default=0, ge=0),
) -> PaginatedResponse:
    """GET /api/kill_switches — query ``kill_switches_log`` with filters."""
    rows, total = _wrap_persistence_call(
        "kill_switches",
        persistence.list_kill_triggers,
        switch_name=switch_name, severity=severity,
        unresolved_only=only_unresolved,
        since=since, until=until, limit=limit, offset=offset,
    )
    items = [_kill_to_response(r) for r in rows]
    logger.bind(
        event="audit_kill_switches", endpoint="/api/kill_switches",
        n_results=len(items), total=total,
    ).debug("/api/kill_switches returned {} of {}", len(items), total)
    return PaginatedResponse(
        items=list(items), total=total, limit=limit, offset=offset,
    )


# ---------------------------------------------------------------------------
# Public extension helper (PH5-D22 — PAS de modif app.py verrouillé).
# ---------------------------------------------------------------------------
def extend_app_with_audit_router(app: FastAPI) -> None:
    """Mount :data:`audit_router` on the given :class:`FastAPI` app.

    Per PH5-D22 — the dashboard app factory (:func:`trader_bot.dashboard.
    create_app`, DEC-024) is locked. To attach audit endpoints, the
    caller (module 26 CLI or tests) invokes this helper post-create::

        from trader_bot.dashboard import create_app
        from trader_bot.dashboard.endpoints import extend_app_with_audit_router

        app = create_app(persistence)
        extend_app_with_audit_router(app)
    """
    app.include_router(audit_router)
    logger.bind(
        event="audit_router_mounted",
        prefix=audit_router.prefix,
        n_routes=len(audit_router.routes),
    ).info(
        "Audit router mounted (prefix={}, {} routes)",
        audit_router.prefix, len(audit_router.routes),
    )


__all__ = [
    "EventResponse",
    "KillSwitchTriggerResponse",
    "PaginatedResponse",
    "RunResponse",
    "TradeStateResponse",
    "audit_router",
    "extend_app_with_audit_router",
]
