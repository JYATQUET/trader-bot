"""HTML report rendering — Phase 3b module 14.

Per ``brief_reporting_reports_v1_0.md`` §3.3 + design v1.0 §6.

Single-file HTML report combining jinja2 template + Plotly visuals
(CDN-loaded, no offline bundle). DataTables.net for client-side
pagination of the full trades table (REPRT-Q9 lock).

Public API: :func:`render_html_report`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from importlib.resources import files
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from jinja2 import Environment, FileSystemLoader, select_autoescape

from trader_bot.backtest.types import BacktestConfig, BacktestResult
from trader_bot.reporting.types import EquityCurve, ReportSection
from trader_bot.strategy.types import TradeRecord

_DELISTED_REASONS: frozenset[str] = frozenset({"DELISTED", "BANKRUPTCY"})


@dataclass(frozen=True, slots=True)
class _TradeRow:
    """View-only adapter for jinja2 — adds is_delisted flag (DR7)."""

    trade_id: str
    ticker: str
    signal_date: date | None
    entry_date: date | None
    exit_date: date | None
    pnl_r: float
    pnl_eur: float
    exit_reason: str
    is_delisted: bool


def render_html_report(
    result: BacktestResult,
    config: BacktestConfig,  # noqa: ARG001 — kept for brief §3.3 API stability
    sections: dict[str, tuple[ReportSection, ...]],
    equity_curve: EquityCurve,
    output_path: Path,
    *,
    top_n_trades: int = 10,
) -> None:
    """Render single-file ``report.html`` per brief §3.3.

    Args:
        result: Backtest result (records + events + metadata).
        config: Backtest config (used for header info).
        sections: Mapping ``{"global": (...), "yearly": (...),
            "regime": (...)}``. Empty tuples allowed.
        equity_curve: Equity curve for Plotly figures.
        output_path: Target HTML file path.
        top_n_trades: How many trades to show in winners / losers
            tables (default 10, REPRT-Q9).
    """
    env = _build_jinja_env()
    template = env.get_template("report.html.j2")

    global_sec = sections.get("global", ())
    yearly_sec = sections.get("yearly", ())
    regime_sec = sections.get("regime", ())

    g = global_sec[0] if global_sec else None

    n_executed = g.metrics.n_trades_executed if g is not None else 0
    executed_records = tuple(
        r for r in result.records
        if not r.exit_reason.startswith("CANCELLED")
    )

    # Plotly visuals — only build if there's at least one executed.
    if n_executed > 0:
        equity_div = _plotly_equity_curve(equity_curve)
        drawdown_div = _plotly_drawdown(equity_curve)
        distrib_div = _plotly_distribution(executed_records)
        heatmap_div = _plotly_monthly_heatmap(equity_curve)
        scatter_div = _plotly_r_duration_scatter(executed_records)
        metrics_table_html = _metrics_table_html(g) if g else ""
        phase_reach_html = _phase_reach_table_html(g) if g else ""
    else:
        equity_div = ""
        drawdown_div = ""
        distrib_div = ""
        heatmap_div = ""
        scatter_div = ""
        metrics_table_html = ""
        phase_reach_html = ""

    # Top N winners / losers (DR1 → empty tables).
    sorted_by_r = sorted(executed_records, key=lambda r: r.pnl_r, reverse=True)
    top_winners = [_to_row(r) for r in sorted_by_r[:top_n_trades] if r.pnl_r > 0]
    top_losers = [
        _to_row(r) for r in sorted(executed_records, key=lambda r: r.pnl_r)[:top_n_trades]
        if r.pnl_r < 0
    ]
    full_table_rows = [_to_row(r) for r in result.records]

    # Yearly view payload — pre-render metrics tables to keep template simple.
    yearly_view = [
        {
            "name": sec.name,
            "n_trades": sec.n_trades,
            "period_start": sec.period_start.isoformat() if sec.period_start else "-",
            "period_end": sec.period_end.isoformat() if sec.period_end else "-",
            "metrics_html": _metrics_table_html(sec),
        }
        for sec in yearly_sec
    ]
    regime_view = [
        {
            "name": sec.name,
            "n_trades": sec.n_trades,
            "metrics_html": _metrics_table_html(sec) if sec.n_trades > 0 else "",
        }
        for sec in regime_sec
    ]

    rendered = template.render(
        run_id=result.metadata.run_id,
        period_start=result.metadata.start_date.isoformat(),
        period_end=result.metadata.end_date.isoformat(),
        duration_seconds=f"{result.metadata.duration_seconds:.1f}",
        config_hash=result.metadata.config_hash,
        kpi_n_executed=n_executed,
        kpi_winrate=_fmt_pct(g.metrics.winrate) if g else "—",
        kpi_expectancy_r=_fmt_float(g.metrics.expectancy_r) if g else "—",
        kpi_sharpe=_fmt_float(g.metrics.sharpe_annualized) if g else "—",
        n_executed=n_executed,
        equity_curve_div=equity_div,
        drawdown_div=drawdown_div,
        distribution_div=distrib_div,
        heatmap_div=heatmap_div,
        scatter_div=scatter_div,
        metrics_table_html=metrics_table_html,
        phase_reach_html=phase_reach_html,
        yearly_sections=yearly_view,
        regime_sections=regime_view,
        top_n=top_n_trades,
        top_winners=top_winners,
        top_losers=top_losers,
        full_table_rows=full_table_rows,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(rendered, encoding="utf-8")


def _build_jinja_env() -> Environment:
    """Build a jinja2 env loading templates via ``importlib.resources``.

    Per R3-D3 directive: templates packaged via hatch
    ``force-include``. We resolve at runtime through
    ``importlib.resources.files(...)`` so source layout and installed
    wheel layout both work.
    """
    templates_dir = files("trader_bot.reporting").joinpath("templates")
    return Environment(
        loader=FileSystemLoader(str(templates_dir)),
        autoescape=select_autoescape(["html", "xml"]),
        keep_trailing_newline=True,
    )


def _to_row(r: TradeRecord) -> _TradeRow:
    return _TradeRow(
        trade_id=r.trade_id,
        ticker=r.ticker,
        signal_date=r.signal_date,
        entry_date=r.entry_date,
        exit_date=r.exit_date,
        pnl_r=r.pnl_r,
        pnl_eur=r.pnl_eur,
        exit_reason=r.exit_reason,
        is_delisted=r.exit_reason in _DELISTED_REASONS,
    )


def _fmt_float(value: float) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "N/A"
    return f"{value:.3f}"


def _fmt_pct(value: float) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "N/A"
    return f"{value * 100:.1f}%"


def _plotly_equity_curve(ec: EquityCurve) -> str:
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=list(ec.dates), y=list(ec.capital_eur), mode="lines", name="Equity",
        line={"color": "#1a3a5c"},
    ))
    fig.update_layout(title="Equity curve", xaxis_title="Date",
                      yaxis_title="Capital (EUR)", height=380)
    return fig.to_html(include_plotlyjs=False, full_html=False)


def _plotly_drawdown(ec: EquityCurve) -> str:
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=list(ec.dates), y=list(ec.drawdown_pct), mode="lines",
        name="Drawdown %", line={"color": "#b04545"},
        fill="tozeroy", fillcolor="rgba(176,69,69,0.2)",
    ))
    fig.update_layout(title="Drawdown (%)", xaxis_title="Date",
                      yaxis_title="DD %", height=300)
    return fig.to_html(include_plotlyjs=False, full_html=False)


def _plotly_distribution(records: tuple[TradeRecord, ...]) -> str:
    pnl_r = [r.pnl_r for r in records]
    fig = px.histogram(pnl_r, nbins=30, title="P&L distribution (R)")
    fig.update_layout(xaxis_title="pnl_r", yaxis_title="count", height=300,
                      showlegend=False)
    return fig.to_html(include_plotlyjs=False, full_html=False)


def _plotly_monthly_heatmap(ec: EquityCurve) -> str:
    if not ec.dates:
        return "<div class='empty-msg'>No equity data.</div>"
    df = pd.DataFrame(
        {"date": list(ec.dates), "capital": list(ec.capital_eur)},
    )
    df["date"] = pd.to_datetime(df["date"])
    df = df.set_index("date")
    monthly = df["capital"].resample("ME").last().pct_change().dropna()
    if monthly.empty:
        return "<div class='empty-msg'>Insufficient data for monthly heatmap.</div>"
    pivot = pd.DataFrame({
        "year": monthly.index.year, "month": monthly.index.month,
        "ret": monthly.values * 100,
    }).pivot(index="year", columns="month", values="ret")
    fig = px.imshow(
        pivot, color_continuous_scale="RdYlGn", aspect="auto",
        labels={"color": "Return %"}, title="Monthly returns heatmap",
    )
    fig.update_layout(height=300)
    return fig.to_html(include_plotlyjs=False, full_html=False)


def _plotly_r_duration_scatter(records: tuple[TradeRecord, ...]) -> str:
    pts = [(r.duration_days or 0, r.pnl_r, r.ticker) for r in records]
    if not pts:
        return "<div class='empty-msg'>No trades to plot.</div>"
    xs, ys, names = zip(*pts, strict=True)
    fig = go.Figure(go.Scatter(
        x=list(xs), y=list(ys), mode="markers", text=list(names),
        marker={"color": "#1a3a5c", "size": 7, "opacity": 0.6},
    ))
    fig.update_layout(title="R vs duration", xaxis_title="Duration (days)",
                      yaxis_title="pnl_r", height=320)
    return fig.to_html(include_plotlyjs=False, full_html=False)


def _metrics_table_html(section: ReportSection) -> str:
    m = section.metrics
    rows = [
        ("Trades executed", m.n_trades_executed),
        ("Trades cancelled", m.n_trades_cancelled),
        ("Wins / Losses / BE", f"{m.n_wins} / {m.n_losses} / {m.n_breakeven}"),
        ("Win rate", _fmt_pct(m.winrate)),
        ("Expectancy (R)", _fmt_float(m.expectancy_r)),
        ("Expectancy (EUR)", _fmt_float(m.expectancy_eur)),
        ("Profit factor", _fmt_float(m.profit_factor)),
        ("Avg win (R) / Avg loss (R)",
         f"{_fmt_float(m.avg_win_r)} / {_fmt_float(m.avg_loss_r)}"),
        ("Largest win (R) / largest loss (R)",
         f"{_fmt_float(m.largest_win_r)} / {_fmt_float(m.largest_loss_r)}"),
        ("Sharpe (annualised)", _fmt_float(m.sharpe_annualized)),
        ("Max drawdown (EUR)", _fmt_float(m.max_drawdown_eur)),
        ("Max drawdown (%)", _fmt_pct(m.max_drawdown_pct / 100.0)
            if not math.isnan(m.max_drawdown_pct) else "N/A"),
        ("Max DD duration (days)", m.max_drawdown_duration_days),
        ("Avg / median duration (days)",
         f"{_fmt_float(m.avg_duration_days)} / {_fmt_float(m.median_duration_days)}"),
    ]
    body = "".join(f"<tr><th>{k}</th><td>{v}</td></tr>" for k, v in rows)
    return f"<table class='metrics'>{body}</table>"


def _phase_reach_table_html(section: ReportSection) -> str:
    p = section.phase_reaches
    rows = [
        ("Reached R1", _fmt_pct(p.pct_reached_r1)),
        ("Reached BE traversed", _fmt_pct(p.pct_reached_be_traversed)),
        ("Reached R2", _fmt_pct(p.pct_reached_r2)),
        ("Reached P4 (trailing)", _fmt_pct(p.pct_reached_p4)),
        ("P4 STAIRS", _fmt_pct(p.pct_p4_stairs)),
        ("P4 CLIMAX", _fmt_pct(p.pct_p4_climax)),
        ("P4 HYPER", _fmt_pct(p.pct_p4_hyper)),
    ]
    body = "".join(f"<tr><th>{k}</th><td>{v}</td></tr>" for k, v in rows)
    return f"<table class='metrics'>{body}</table>"


__all__ = ["render_html_report"]
