"""Dashboard signals endpoints — module 39 v2.0 / DEC-044 Items 5-7.

source: brief module 39 v2.0 §4 Items 5-7 + Trader RFC-4/RFC-6/RFC-9.

Routes :
* ``GET /signals`` — list page with vanilla JS slider (RFC-6, no htmx).
* ``GET /signals/{id}`` — detail page with TradingView widget tv.js
  + score breakdown + sections 1-9 (RFC-8 placeholders for sections
  depending on module 38).
* ``POST /signals/{id}/validate`` — Jean-Yves accepts the signal.
* ``POST /signals/{id}/reject`` — Jean-Yves rejects the signal.

All read endpoints are :class:`HTMLResponse`. POST endpoints redirect
back to ``/signals/{id}`` after persistence.
"""

from __future__ import annotations

import json
import os
from datetime import UTC, date, datetime, timedelta
from importlib.resources import files
from typing import Any

from fastapi import APIRouter, Depends, FastAPI, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from trader_bot.dashboard.app import get_persistence
from trader_bot.dashboard.tradingview import ticker_yf_to_tv
from trader_bot.state.persistence import PersistenceStore
from trader_bot.utils.logging import logger

_TEMPLATES_DIR = files("trader_bot.dashboard").joinpath("templates")
_templates = Jinja2Templates(directory=str(_TEMPLATES_DIR))


def _dmy_filter(value: str | None) -> str:
    """Reformat ISO ``YYYY-MM-DD`` -> ``DD-MM-YYYY`` (Jean-Yves 2026-05-16).

    Returns the input unchanged when not a valid ISO date prefix.
    """
    if not value or not isinstance(value, str) or len(value) < 10:
        return value or ""
    head = value[:10]
    if head[4] != "-" or head[7] != "-":
        return value
    return f"{head[8:10]}-{head[5:7]}-{head[0:4]}"


_templates.env.filters["dmy"] = _dmy_filter


# DEC-050 module 44 / RFC-4 — cap score display clamp [0, 100].
# Backward compat 9 racines DB legacy 103-105 affichées 100 (raw conservé
# en DB pour audit). Filter Jinja appliqué aux 6 occurrences templates
# `signals_list.html` + `signal_detail.html` (`{{ x | clamp_score }}`).
_SCORE_DISPLAY_MAX: int = 100


def _clamp_score_filter(
    value: int | None, max_score: int = _SCORE_DISPLAY_MAX,
) -> int:
    """Clamp legacy DB score values to display max (DEC-050 / RFC-4)."""
    if value is None:
        return 0
    return max(0, min(int(max_score), int(value)))


_templates.env.filters["clamp_score"] = _clamp_score_filter

_DEFAULT_MIN_SCORE: int = 75
_DEFAULT_LIMIT: int = 100

signals_router = APIRouter(tags=["signals"])


def _level_badge_class(level: str) -> str:
    """Bootstrap badge class for the level enum."""
    return {
        "miss_monde_quasi_parfaite": "bg-success",
        "bonne_opportunite": "bg-primary",
        "partielle": "bg-warning text-dark",
        "faible": "bg-secondary",
    }.get(level, "bg-secondary")


def _level_label(level: str) -> str:
    """Human-readable French label for the level enum."""
    return {
        "miss_monde_quasi_parfaite": "Miss Monde quasi-parfaite",
        "bonne_opportunite": "Bonne opportunité",
        "partielle": "Opportunité partielle",
        "faible": "Setup faible",
    }.get(level, level)


def _base_context(
    request: Request, persistence: PersistenceStore, *, active_page: str,
) -> dict[str, Any]:
    """Header context shared with module 25 ``web.py``."""
    try:
        schema_version = persistence.get_schema_version()
    except Exception as exc:
        logger.warning("schema_version probe failed: {}", exc)
        schema_version = 0
    operating_mode = getattr(
        getattr(request.app.state, "config", None),
        "operating_mode",
        "PAPER_TRADING",
    )
    return {
        "request": request,
        "active_page": active_page,
        "operating_mode": operating_mode,
        "schema_version": schema_version,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }


@signals_router.get("/signals", response_class=HTMLResponse)
def signals_list(
    request: Request,
    persistence: PersistenceStore = Depends(get_persistence),  # noqa: B008
    min_score: int = Query(_DEFAULT_MIN_SCORE, ge=0, le=_SCORE_DISPLAY_MAX),
    ticker: str | None = Query(None, max_length=20),
    pattern_type: str | None = Query(None),
    status: str | None = Query(None),
    limit: int = Query(_DEFAULT_LIMIT, ge=1, le=500),
    offset: int = Query(0, ge=0),
    include_followups: bool = Query(False),
) -> HTMLResponse:
    """List signals filtered by score / ticker / pattern / validation status.

    Brief §4 Item 5 + RFC-6 : vanilla JS slider (no htmx CDN).

    DEC-049 module 43 / RFC-5 — ``include_followups`` defaults to
    ``False`` (Roots only mode) : the table shows 1 row per cluster
    racine with a "+N follow-ups" badge. Toggle to ``True`` to show
    every signal including follow-ups (legacy behavior + audit).

    Note: HTML form sends empty strings when "—" placeholder is selected.
    We coerce empty strings to None and validate enum values manually
    to avoid Pydantic rejecting empty form submissions with 422.
    """
    # Coerce empty form strings to None + validate enum membership.
    if ticker is not None:
        ticker_clean = ticker.strip()
        ticker = ticker_clean if ticker_clean else None
    if pattern_type not in ("TA", "TB", "AMBIGUOUS"):
        pattern_type = None
    if status not in ("pending", "validated", "rejected", "traded"):
        status = None

    rows, total = persistence.list_signals(
        min_score=min_score, ticker=ticker, pattern_type=pattern_type,
        status=status, limit=limit, offset=offset,
        include_followups=include_followups,
    )
    # Attach pre-computed display fields.
    enriched: list[dict[str, Any]] = []
    for row in rows:
        latest = persistence.get_latest_signal_validation(
            row.signal_id or 0,
        )
        # DEC-049 module 43 / RFC-5 — follow-ups counter on root rows
        # (UI "+N follow-ups" badge). Roots only mode : count is N (n
        # follow-ups attached to this root). Show all mode : count is
        # 0 for follow-ups themselves, N for roots.
        follow_ups_count = 0
        if row.cluster_root_signal_id is None and row.signal_id is not None:
            follow_ups_count = persistence.count_followups(row.signal_id)
        enriched.append({
            "signal": row,
            "level_badge_class": _level_badge_class(row.level),
            "level_label": _level_label(row.level),
            "status": latest.status if latest else "pending",
            "follow_ups_count": follow_ups_count,
        })
    ctx = _base_context(request, persistence, active_page="signals_list")
    ctx.update({
        "signals": enriched,
        "total": total,
        "min_score": min_score,
        "ticker_filter": ticker or "",
        "pattern_filter": pattern_type or "",
        "status_filter": status or "",
        "limit": limit,
        "offset": offset,
        "include_followups": include_followups,
    })
    return _templates.TemplateResponse(request, "signals_list.html", ctx)


@signals_router.get("/signals/{signal_id}", response_class=HTMLResponse)
def signal_detail(
    signal_id: int,
    request: Request,
    persistence: PersistenceStore = Depends(get_persistence),  # noqa: B008
) -> HTMLResponse:
    """Signal detail page : TradingView widget + score breakdown + sections."""
    signal = persistence.get_signal_by_id(signal_id)
    if signal is None:
        return HTMLResponse(
            "<h1>404 — signal not found</h1>", status_code=404,
        )
    validation = persistence.get_latest_signal_validation(signal_id)
    breakdown: dict[str, Any] = {}
    try:
        breakdown = json.loads(signal.score_breakdown_json or "{}")
    except json.JSONDecodeError:
        logger.warning(
            "signal {} breakdown_json invalid; using empty dict", signal_id,
        )
    tv_symbol = ticker_yf_to_tv(signal.ticker)

    # DEC-045 module 40 v2.0 / RFC-5 + RFC-6 — pre-compute LWC visible
    # window server-side (BO ± 2 ans avant, 6 mois après) ISO strict.
    try:
        bo_date = date.fromisoformat(signal.date_bo_weekly)
    except ValueError:
        bo_date = datetime.now(UTC).date()
    lwc_from = (bo_date - timedelta(days=2 * 365)).isoformat()
    lwc_to = (bo_date + timedelta(days=180)).isoformat()
    # RFC-2 — autodetect chart_engine côté JS, ENV var override
    # ``DASHBOARD_CHART_ENGINE=tv_js`` pour debug régression.
    chart_engine_override = os.getenv("DASHBOARD_CHART_ENGINE", "")

    ctx = _base_context(request, persistence, active_page="signals_detail")
    ctx.update({
        "signal": signal,
        "validation": validation,
        "validation_status": validation.status if validation else "pending",
        "tv_symbol": tv_symbol,
        "level_badge_class": _level_badge_class(signal.level),
        "level_label": _level_label(signal.level),
        "breakdown": breakdown,
        "lwc_visible_from_iso": lwc_from,
        "lwc_visible_to_iso": lwc_to,
        "chart_engine": chart_engine_override,
    })
    return _templates.TemplateResponse(request, "signal_detail.html", ctx)


async def _read_notes(request: Request) -> str:
    """Read ``notes`` field from URL-encoded body without python-multipart.

    Parses ``application/x-www-form-urlencoded`` manually via
    :func:`urllib.parse.parse_qs` so the dashboard does not depend
    on python-multipart (only required for ``multipart/form-data``).
    """
    from urllib.parse import parse_qs  # noqa: PLC0415
    try:
        body = await request.body()
    except Exception:
        return ""
    if not body:
        return ""
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        return ""
    parsed = parse_qs(text, keep_blank_values=True)
    values = parsed.get("notes", [])
    return values[0] if values else ""


@signals_router.post("/signals/{signal_id}/validate")
async def signal_validate(
    signal_id: int,
    request: Request,
    persistence: PersistenceStore = Depends(get_persistence),  # noqa: B008
) -> RedirectResponse:
    """Mark a signal as ``'validated'`` with optional notes."""
    if persistence.get_signal_by_id(signal_id) is None:
        return RedirectResponse(url="/signals", status_code=303)
    notes = (await _read_notes(request)).strip()
    persistence.set_signal_validation(
        signal_id, status="validated",
        notes=notes or None,
        validated_by="jean-yves",
    )
    return RedirectResponse(url=f"/signals/{signal_id}", status_code=303)


@signals_router.post("/signals/{signal_id}/reject")
async def signal_reject(
    signal_id: int,
    request: Request,
    persistence: PersistenceStore = Depends(get_persistence),  # noqa: B008
) -> RedirectResponse:
    """Mark a signal as ``'rejected'`` with optional notes."""
    if persistence.get_signal_by_id(signal_id) is None:
        return RedirectResponse(url="/signals", status_code=303)
    notes = (await _read_notes(request)).strip()
    persistence.set_signal_validation(
        signal_id, status="rejected",
        notes=notes or None,
        validated_by="jean-yves",
    )
    return RedirectResponse(url=f"/signals/{signal_id}", status_code=303)


def extend_app_with_signals_router(app: FastAPI) -> None:
    """Mount :data:`signals_router` (PH5-D22 same pattern as web_router)."""
    app.include_router(signals_router)
    logger.bind(
        event="signals_router_mounted",
        n_routes=len(signals_router.routes),
    ).info(
        "Signals router mounted ({} routes)", len(signals_router.routes),
    )


__all__ = [
    "extend_app_with_signals_router",
    "signals_router",
]
