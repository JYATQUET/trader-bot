"""Dashboard web endpoints — Phase 5 module 25.

Per ``docs/briefs/brief_dashboard_web_v1_0.md`` v1.0 + 10 WE-Q AGREE
strict + Strategist R3-D1/D2/D3 mini-directives (Round 3 GO).

* **R3-D1** — 7 KPIs Overview list verrouillée (capital initial,
  capital actuel, active positions, signals today, closed 30d,
  unresolved kill switches, last run).
* **R3-D2** — :func:`_today_us_market` helper privé inline avec
  fallback NY-timezone pre-09:30 → previous weekday.
* **R3-D3** — History 30d window = ``today_us_market - 30 days`` with
  ``list_trades(since=window_start)`` on ``last_update_at`` sort key
  (DEC-025 convention durable).

**Contrats** (PH5-D18..D24) :

* **PH5-D23** — Read-only HTML pages strict v1.0. All routes ``GET``.
* **PH5-D24** — Static assets via CDN only (Bootstrap + Plotly + jQuery
  + DataTables). NO ``static/`` dir.
* Mount via :func:`extend_app_with_web_router` (PH5-D22 — PAS de modif
  ``dashboard/app.py`` DEC-024 verrouillé).
* Auth = **AUCUNE** v1.0 (PH5-Q6 lock).
* Mode-agnostic (PAPER_TRADING or BACKTEST — DEC-024 héritage).

**Pages** (5) :

* ``GET /`` — overview avec 7 KPIs (R3-D1).
* ``GET /signals/today`` — events_ledger ``SIGNAL_DETECTED`` depuis
  ``today_us_market() - 1 jour``.
* ``GET /positions/active`` — ``list_trades(only_active=True)``.
* ``GET /history/30d`` — trades + Plotly equity curve sur fenêtre
  30 jours (R3-D3 last_update_at).
* ``GET /kill-switches/log`` — ``list_kill_triggers`` filtré par
  ``only_unresolved`` + ``severity`` (WE-Q7 pre-configured links).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from importlib.resources import files
from typing import Literal
from zoneinfo import ZoneInfo

import plotly.graph_objects as go
from fastapi import APIRouter, Depends, FastAPI, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from trader_bot.dashboard.app import get_persistence
from trader_bot.state.persistence import PersistenceStore, TradeStateSnapshot
from trader_bot.utils.logging import logger

# ---------------------------------------------------------------------------
# Constants (PH5 + R3-D1).
# ---------------------------------------------------------------------------
#: CLAUDE.md immuable : Jean-Yves opens paper trading with 10 000 EUR.
#: DashboardConfig DEC-024 ne porte pas ce champ ; on le centralise ici
#: pour la KPI #1 (R3-D1). Ne modifie pas DashboardConfig verrouillé.
_INITIAL_CAPITAL_EUR: float = 10_000.0

#: R3-D2 — NY market timezone for ``_today_us_market``.
_NY_TZ = ZoneInfo("America/New_York")
_US_MARKET_OPEN_HOUR: int = 9
_US_MARKET_OPEN_MINUTE: int = 30

#: R3-D3 — Window length for ``/history/30d``.
_HISTORY_WINDOW_DAYS: int = 30

#: Pagination defaults (cohérent module 24 audit endpoints).
_DEFAULT_LIMIT: int = 50
_MAX_LIMIT: int = 500

#: Path-resolved Jinja2 templates directory (importlib.resources ensures
#: the wheel ships templates next to ``__init__.py``).
_TEMPLATES_DIR = files("trader_bot.dashboard").joinpath("templates")
_templates = Jinja2Templates(directory=str(_TEMPLATES_DIR))


# ---------------------------------------------------------------------------
# Helpers — date / context / KPI computation.
# ---------------------------------------------------------------------------
def _today_us_market(now: datetime | None = None) -> date:
    """Return US trading "today" from a NY-timezone perspective.

    Semantics v1.0 (PAS de calendar US holidays — Phase 6+ si besoin) :

    * NY weekday Mon-Fri + heure NY >= 09:30 → date NY courante.
    * Pre-09:30 weekday → previous trading day (typically yesterday,
      or Friday if Monday morning).
    * Weekend → previous Friday.

    Args:
        now: Optional injected ``datetime`` (timezone-aware ; default
            :func:`datetime.now` in ``ZoneInfo("America/New_York")``).
            Tests use this seam to verify boundary behaviour.

    Returns:
        The US "today" :class:`date`.
    """
    if now is None:
        now = datetime.now(_NY_TZ)
    ny_now = now.astimezone(_NY_TZ)
    today = ny_now.date()
    after_open = (
        ny_now.hour > _US_MARKET_OPEN_HOUR
        or (
            ny_now.hour == _US_MARKET_OPEN_HOUR
            and ny_now.minute >= _US_MARKET_OPEN_MINUTE
        )
    )
    if today.weekday() < 5 and after_open:
        return today
    while today.weekday() >= 5:
        today = today.fromordinal(today.toordinal() - 1)
    if not after_open and today == ny_now.date():
        today = today.fromordinal(today.toordinal() - 1)
        while today.weekday() >= 5:
            today = today.fromordinal(today.toordinal() - 1)
    return today


def _build_signals_summary(
    persistence: PersistenceStore,
) -> dict[str, object] | None:
    """DEC-044 Item 8 — aggregates for the /history signals section.

    Returns ``None`` when there are zero signals (template shows
    fallback "backfill" message). Otherwise returns dict with keys
    ``total``, ``validated``, ``above_75``, ``avg_score``.
    """
    try:
        total = persistence.count_signals()
    except Exception as exc:
        logger.warning("count_signals() raised: {}", exc)
        return None
    if total == 0:
        return None
    try:
        _validated_rows, validated_total = persistence.list_signals(
            status="validated", limit=1,
        )
        _above_rows, above_total = persistence.list_signals(
            min_score=75, limit=1,
        )
        all_rows, _ = persistence.list_signals(limit=10_000)
    except Exception as exc:
        logger.warning("list_signals() raised: {}", exc)
        return None
    avg_score: float | None = None
    if all_rows:
        avg_score = sum(r.score_total for r in all_rows) / len(all_rows)
    return {
        "total": total,
        "validated": validated_total,
        "above_75": above_total,
        "avg_score": avg_score,
    }


def _base_context(
    request: Request,
    persistence: PersistenceStore,
    *,
    active_page: str,
) -> dict[str, object]:
    """Build the context shared by every page (header + footer)."""
    try:
        schema_version = persistence.get_schema_version()
    except Exception as exc:
        logger.bind(event="web_schema_version_degraded", error=str(exc)).warning(
            "schema_version probe raised {}; footer falls back to 0", exc,
        )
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


def _format_eur(value: float) -> str:
    """Format a float as ``"<n> <NNN>,<DD> EUR"`` (FR-style decimal).

    Thousands separator = ASCII space, decimal separator = comma,
    suffix = ``" EUR"``. Used by KPI cards on the overview page.
    """
    abs_v = abs(value)
    integer_part = int(abs_v)
    decimal_part = round((abs_v - integer_part) * 100)
    sign = "-" if value < 0 else ""
    integer_str = f"{integer_part:,}".replace(",", " ")
    return f"{sign}{integer_str},{decimal_part:02d} EUR"


def _compute_overview_kpis(
    persistence: PersistenceStore,
    *,
    today: date,
) -> list[dict[str, object]]:
    """Return the 7 KPIs locked by R3-D1 for the overview page."""
    # KPI #3 — active positions.
    _, n_active = persistence.list_trades(
        only_active=True, limit=_MAX_LIMIT,
    )

    # KPI #2 — current capital estimated.
    all_trades, _ = persistence.list_trades(limit=_MAX_LIMIT)
    pnl_total_eur = sum(t.pnl_eur for t in all_trades)
    current_capital = _INITIAL_CAPITAL_EUR + pnl_total_eur
    pct = (
        (pnl_total_eur / _INITIAL_CAPITAL_EUR * 100.0)
        if _INITIAL_CAPITAL_EUR > 0
        else 0.0
    )
    current_capital_tone: Literal["positive", "negative", "default"] = (
        "positive" if pnl_total_eur > 0
        else "negative" if pnl_total_eur < 0
        else "default"
    )

    # KPI #4 — signals today (events_ledger SIGNAL_DETECTED since today-1d).
    since_dt = datetime.combine(
        today - timedelta(days=1), datetime.min.time(),
    ).replace(tzinfo=UTC)
    _, n_signals = persistence.query_events(
        event_type="SIGNAL_DETECTED", since=since_dt, limit=_MAX_LIMIT,
    )

    # KPI #5 — closed trades over the last 30 days.
    closed_since = datetime.combine(
        today - timedelta(days=_HISTORY_WINDOW_DAYS),
        datetime.min.time(),
    ).replace(tzinfo=UTC)
    _, n_closed_30d = persistence.list_trades(
        phase="CLOSED", since=closed_since, limit=_MAX_LIMIT,
    )

    # KPI #6 — unresolved kill switches.
    _, n_unresolved = persistence.list_kill_triggers(
        unresolved_only=True, limit=_MAX_LIMIT,
    )
    kill_tone: Literal["positive", "warning"] = (
        "positive" if n_unresolved == 0 else "warning"
    )
    kill_value = (
        "0 — OK" if n_unresolved == 0
        else f"{n_unresolved} — ATTENTION"
    )

    # KPI #7 — last run.
    last_runs, _ = persistence.list_runs(limit=1)
    if last_runs:
        last_run = last_runs[0]
        last_run_value = (
            f"{last_run.started_at.isoformat(timespec='minutes')} — "
            f"{last_run.status}"
        )
        last_run_hint = f"cycle_type={last_run.cycle_type}"
    else:
        last_run_value = "—"
        last_run_hint = "no run recorded yet"

    return [
        {
            "label": "Initial capital",
            "value": _format_eur(_INITIAL_CAPITAL_EUR),
            "tone": "default",
            "hint": "CLAUDE.md immuable",
        },
        {
            "label": "Current capital (estimated)",
            "value": (
                f"{_format_eur(current_capital)} "
                f"({pct:+.2f}%)"
            ),
            "tone": current_capital_tone,
            "hint": (
                f"sum pnl_eur over {len(all_trades)} trade"
                f"{'' if len(all_trades) == 1 else 's'}"
            ),
        },
        {
            "label": "Active positions",
            "value": (
                f"{n_active} position{'' if n_active == 1 else 's'}"
            ),
            "tone": "default",
            "hint": "phase != CLOSED",
        },
        {
            "label": "Signals today",
            "value": (
                f"{n_signals} signal{'' if n_signals == 1 else 's'}"
            ),
            "tone": "default",
            "hint": f"event_type=SIGNAL_DETECTED since {today - timedelta(days=1)}",
        },
        {
            "label": "Trades closed (30d)",
            "value": (
                f"{n_closed_30d} trade{'' if n_closed_30d == 1 else 's'}"
            ),
            "tone": "default",
            "hint": f"phase=CLOSED since {today - timedelta(days=_HISTORY_WINDOW_DAYS)}",
        },
        {
            "label": "Unresolved kill switches",
            "value": kill_value,
            "tone": kill_tone,
            "hint": "resolved_at IS NULL",
        },
        {
            "label": "Last run",
            "value": last_run_value,
            "tone": "default",
            "hint": last_run_hint,
        },
    ]


def _build_equity_plot(
    trades: tuple[TradeStateSnapshot, ...],
) -> tuple[str, bool]:
    """Build a Plotly cumulative equity-curve fragment (R3-D3 / WE-Q6).

    Args:
        trades: Trades ordered by ``last_update_at`` (any direction).
            Only ``phase == "CLOSED"`` snapshots contribute realised
            P&L to the curve.

    Returns:
        ``(html_fragment, has_plot)`` — ``html_fragment`` is the
        ``go.Figure.to_html(include_plotlyjs=False, full_html=False)``
        output (empty string when ``has_plot`` is False) ; ``has_plot``
        is ``True`` iff at least one closed trade in the window
        contributed.
    """
    closed = [t for t in trades if t.phase == "CLOSED"]
    if not closed:
        return "", False
    # Sort by last_update_at ASC for cumulative plotting.
    closed_sorted = sorted(closed, key=lambda t: t.last_update_at)
    xs = [t.last_update_at for t in closed_sorted]
    cumulative: list[float] = []
    running = 0.0
    for t in closed_sorted:
        running += t.pnl_eur
        cumulative.append(running)
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=xs, y=cumulative, mode="lines+markers", name="Cumulative P&L",
        line={"color": "#1a3a5c"},
    ))
    fig.update_layout(
        title="Cumulative realised P&L (EUR) — last 30 days",
        xaxis_title="last_update_at",
        yaxis_title="cumulative pnl_eur (EUR)",
        height=380, margin={"t": 60, "b": 50, "l": 60, "r": 30},
    )
    return fig.to_html(include_plotlyjs=False, full_html=False), True


# ---------------------------------------------------------------------------
# Router.
# ---------------------------------------------------------------------------
web_router = APIRouter(tags=["web"])


# ---------------------------------------------------------------------------
# GET / — overview.
# ---------------------------------------------------------------------------
@web_router.get("/", response_class=HTMLResponse)
def overview(
    request: Request,
    persistence: PersistenceStore = Depends(get_persistence),
) -> HTMLResponse:
    """GET / — overview page with the 7 KPIs locked by R3-D1."""
    today = _today_us_market()
    kpis = _compute_overview_kpis(persistence, today=today)
    ctx = _base_context(request, persistence, active_page="overview")
    ctx["kpis"] = kpis
    logger.bind(
        event="web_overview", endpoint="/", n_kpis=len(kpis),
    ).debug("/ rendered ({} KPIs)", len(kpis))
    return _templates.TemplateResponse(request, "overview.html", ctx)


# ---------------------------------------------------------------------------
# GET /signals/today.
# ---------------------------------------------------------------------------
@web_router.get("/signals/today", response_class=HTMLResponse)
def signals_today(
    request: Request,
    persistence: PersistenceStore = Depends(get_persistence),
    *,
    limit: int = Query(default=_DEFAULT_LIMIT, ge=1, le=_MAX_LIMIT),
    offset: int = Query(default=0, ge=0),
) -> HTMLResponse:
    """GET /signals/today — events_ledger SIGNAL_DETECTED since today-1d."""
    today = _today_us_market()
    since_dt = datetime.combine(
        today - timedelta(days=1), datetime.min.time(),
    ).replace(tzinfo=UTC)
    signals, total = persistence.query_events(
        event_type="SIGNAL_DETECTED", since=since_dt,
        limit=limit, offset=offset,
    )
    ctx = _base_context(request, persistence, active_page="signals_today")
    ctx.update(
        signals=list(signals), today=today, total=total,
        limit=limit, offset=offset, items_count=len(signals),
        base_path="/signals/today", extra_qs="",
    )
    logger.bind(
        event="web_signals_today", endpoint="/signals/today",
        n_signals=len(signals), total=total,
    ).debug("/signals/today rendered ({} of {})", len(signals), total)
    return _templates.TemplateResponse(request, "signals_today.html", ctx)


# ---------------------------------------------------------------------------
# GET /positions/active.
# ---------------------------------------------------------------------------
@web_router.get("/positions/active", response_class=HTMLResponse)
def positions_active(
    request: Request,
    persistence: PersistenceStore = Depends(get_persistence),
    *,
    limit: int = Query(default=_DEFAULT_LIMIT, ge=1, le=_MAX_LIMIT),
    offset: int = Query(default=0, ge=0),
) -> HTMLResponse:
    """GET /positions/active — list_trades(only_active=True) (WE-Q5)."""
    trades, total = persistence.list_trades(
        only_active=True, limit=limit, offset=offset,
    )
    ctx = _base_context(request, persistence, active_page="positions_active")
    ctx.update(
        trades=list(trades), total=total,
        limit=limit, offset=offset, items_count=len(trades),
        base_path="/positions/active", extra_qs="",
    )
    logger.bind(
        event="web_positions_active", endpoint="/positions/active",
        n_trades=len(trades), total=total,
    ).debug("/positions/active rendered ({} of {})", len(trades), total)
    return _templates.TemplateResponse(request, "positions_active.html", ctx)


# ---------------------------------------------------------------------------
# GET /history/30d.
# ---------------------------------------------------------------------------
@web_router.get("/history/30d", response_class=HTMLResponse)
def history_30d(
    request: Request,
    persistence: PersistenceStore = Depends(get_persistence),
    *,
    limit: int = Query(default=_DEFAULT_LIMIT, ge=1, le=_MAX_LIMIT),
    offset: int = Query(default=0, ge=0),
) -> HTMLResponse:
    """GET /history/30d — trades over last 30 days + Plotly equity curve.

    Per R3-D3 lock : window starts at ``today_us_market - 30 days`` and
    filters ``list_trades`` on the ``last_update_at`` sort key
    (DEC-025 convention durable).
    """
    today = _today_us_market()
    window_start = today - timedelta(days=_HISTORY_WINDOW_DAYS)
    window_start_dt = datetime.combine(
        window_start, datetime.min.time(),
    ).replace(tzinfo=UTC)
    trades, total = persistence.list_trades(
        since=window_start_dt, limit=limit, offset=offset,
    )
    # For the equity curve we fetch the full window irrespective of
    # the page's limit (max 500) so the curve doesn't truncate at
    # offset=0 limit=50.
    all_window_trades, _ = persistence.list_trades(
        since=window_start_dt, limit=_MAX_LIMIT,
    )
    equity_plot_html, has_plot = _build_equity_plot(all_window_trades)
    # DEC-044 module 39 v2.0 Item 8 — signals summary section at the
    # bottom of /history/30d. Fails open : if the signals tables are
    # empty or queries fail, summary is None and the template renders
    # a fallback message.
    signals_summary = _build_signals_summary(persistence)
    ctx = _base_context(request, persistence, active_page="history_30d")
    ctx.update(
        trades=list(trades), total=total,
        limit=limit, offset=offset, items_count=len(trades),
        equity_plot_html=equity_plot_html, has_plot=has_plot,
        today=today, window_start=window_start,
        base_path="/history/30d", extra_qs="",
        signals_summary=signals_summary,
    )
    logger.bind(
        event="web_history_30d", endpoint="/history/30d",
        n_trades=len(trades), total=total, has_plot=has_plot,
    ).debug("/history/30d rendered ({} of {}, plot={})", len(trades), total, has_plot)
    return _templates.TemplateResponse(request, "history_30d.html", ctx)


# ---------------------------------------------------------------------------
# GET /kill-switches/log.
# ---------------------------------------------------------------------------
@web_router.get("/kill-switches/log", response_class=HTMLResponse)
def kill_switches_log(
    request: Request,
    persistence: PersistenceStore = Depends(get_persistence),
    *,
    only_unresolved: bool = Query(default=False),
    severity: Literal["WARN", "HIGH", "CRITICAL"] | None = Query(
        default=None,
    ),
    limit: int = Query(default=_DEFAULT_LIMIT, ge=1, le=_MAX_LIMIT),
    offset: int = Query(default=0, ge=0),
) -> HTMLResponse:
    """GET /kill-switches/log — list_kill_triggers + WE-Q7 filter links."""
    triggers, total = persistence.list_kill_triggers(
        unresolved_only=only_unresolved,
        severity=severity,
        limit=limit, offset=offset,
    )
    qs_parts: list[str] = []
    if only_unresolved:
        qs_parts.append("only_unresolved=true")
    if severity is not None:
        qs_parts.append(f"severity={severity}")
    extra_qs = ("&" + "&".join(qs_parts)) if qs_parts else ""
    ctx = _base_context(request, persistence, active_page="kill_switches_log")
    ctx.update(
        triggers=list(triggers), total=total,
        limit=limit, offset=offset, items_count=len(triggers),
        only_unresolved=only_unresolved, severity=severity,
        base_path="/kill-switches/log", extra_qs=extra_qs,
    )
    logger.bind(
        event="web_kill_switches", endpoint="/kill-switches/log",
        n_triggers=len(triggers), total=total,
        only_unresolved=only_unresolved, severity=severity,
    ).debug(
        "/kill-switches/log rendered ({} of {})", len(triggers), total,
    )
    return _templates.TemplateResponse(request, "kill_switches.html", ctx)


# ---------------------------------------------------------------------------
# Public extension helper (PH5-D22 — PAS de modif app.py verrouillé).
# ---------------------------------------------------------------------------
def extend_app_with_web_router(app: FastAPI) -> None:
    """Mount :data:`web_router` on the given :class:`FastAPI` app.

    Per PH5-D22 — same pattern as
    :func:`trader_bot.dashboard.endpoints.audit.extend_app_with_audit_router`.
    Callers (module 26 CLI or tests) invoke this helper post-create::

        from trader_bot.dashboard import create_app
        from trader_bot.dashboard.endpoints import (
            extend_app_with_audit_router,
            extend_app_with_web_router,
        )

        app = create_app(persistence)
        extend_app_with_audit_router(app)
        extend_app_with_web_router(app)
    """
    app.include_router(web_router)
    logger.bind(
        event="web_router_mounted",
        n_routes=len(web_router.routes),
    ).info(
        "Web router mounted ({} routes)", len(web_router.routes),
    )


__all__ = [
    "extend_app_with_web_router",
    "web_router",
]
