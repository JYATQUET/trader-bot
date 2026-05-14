"""Non-intrusive audit of FILTER A1 — Phase 7 module 30.

Per DEC-030 escalation post UE10 BLOCKED : universe extension Phase
7 didn't resolve IDEA-025 because **FILTER A1 vetoes systematically**
every week on the 2020-2024 backtest. This script analyses *why*
without touching ``strategy/filters.py`` (DEC-001 charter immuable).

Pipeline :

1. Fetch three Yahoo Finance indices via
   :class:`trader_bot.data.providers.YFinanceProvider` (cached) :

   * ``^GSPC`` (S&P 500) — weekly bars for A1+A2.
   * ``^IXIC`` (Nasdaq Composite) — weekly bars for A1+A2.
   * ``^VIX`` (volatility index) — daily bars for A4.

2. For each Friday ``ref_date`` in ``[start+warmup, end]``, call the
   public :func:`trader_bot.strategy.filters.evaluate_filter_a`
   helper with safe stubs (synthetic FRESH macro report ; the
   strategy's real bearish pivot detector — so A3 reports the same
   value the live runner would observe).

3. Extract per-week sub-decomposition :
   ``result.sub_results["a1"]`` (overall A1) plus
   ``result.details["a1"] = {"gspc": bool, "ixic": bool}`` plus the
   other sub-conditions (a2/a3/a4 + VIX close) for context.

4. Aggregate per calendar year and render three deterministic
   artefacts in ``out/audit_filter_a1_<YYYY-MM-DD>/`` :

   * ``audit_report.md`` — human-readable Markdown table per year.
   * ``audit_metrics.json`` — structured JSON metrics.
   * ``audit_chart.html`` — Plotly time-series A1 sub-conditions.

**Zero modification** to ``strategy/filters.py`` or
``configs/strategy_shl_us_v1.1.yaml`` (PH7-D6 / PH7-D8). Output is
**data-only** ; the script never proposes charter changes — Jean-Yves
arbitrates.

Usage::

    python scripts/audit_filter_a1.py \\
        --start 2015-01-01 --end 2024-12-31 \\
        [--output-dir out/audit_filter_a1_custom]
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

# Allow running as a script without installing the package.
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402

from trader_bot.data.cache import OHLCVCache  # noqa: E402
from trader_bot.data.calendars import MacroFreshnessReport  # noqa: E402
from trader_bot.data.providers import YFinanceProvider  # noqa: E402
from trader_bot.strategy.config import (  # noqa: E402
    StrategyConfig,
    load_strategy_config,
)
from trader_bot.strategy.filters import evaluate_filter_a  # noqa: E402
from trader_bot.strategy.pivot import (  # noqa: E402
    Pivot,
    detect_pivot_horizontal,
)
from trader_bot.utils.logging import configure_logging, logger  # noqa: E402

# ---------------------------------------------------------------------------
# Constants — runner mirror for A3 pivot detector parameters.
# ---------------------------------------------------------------------------
_INDEX_GSPC = "^GSPC"
_INDEX_IXIC = "^IXIC"
_INDEX_VIX = "^VIX"
# DEC-037 / module 34 v1.1 — pivot params sourced from
# ``StrategyConfig.filter_a_macro.a3_no_major_pivot_break_down
# .pivot_definition`` (YAML single source of truth).

_DEFAULT_START = date(2015, 1, 1)
_DEFAULT_END = date(2024, 12, 31)
#: A1 requires the last 4 weekly bars above SMA20w — we need at least
#: 20 + 4 = 24 weekly bars of history before the first ref_date.
_WARMUP_DAYS = 250


# ---------------------------------------------------------------------------
# Helpers.
# ---------------------------------------------------------------------------
def _synthetic_fresh_macro_report() -> MacroFreshnessReport:
    """Return a placeholder FRESH macro report.

    FILTER A's combine rule (lines 82-83 of ``strategy/filters.py``)
    explicitly excludes the macro calendar from the AND — the report
    is only logged for diagnostics. We pass a far-future FRESH report
    so A1/A2/A3/A4 are evaluated on their own merits.
    """
    return MacroFreshnessReport(
        status="FRESH",
        days_until_empty=365,
        latest_event=date(2099, 12, 31),
        expires_at_imminent=False,
        expires_at=date(2099, 12, 31),
        message="audit-time placeholder",
    )


def _make_bearish_pivot_detector(
    strategy: StrategyConfig,
) -> Callable[[pd.DataFrame], Pivot | None]:
    """Mirror :func:`trader_bot.backtest.runner._make_pivot_detector`.

    Per DEC-037 / module 34 v1.1, the A3 pivot detector parameters
    come from ``StrategyConfig`` rather than hardcoded constants.
    """
    params = strategy.filter_a_macro.a3_no_major_pivot_break_down.pivot_definition

    def _detector(weekly: pd.DataFrame) -> Pivot | None:
        try:
            return detect_pivot_horizontal(
                weekly,
                lookback_weeks=params.lookback_weeks,
                min_touches=params.min_touches,
                max_spread_pct=params.max_spread_pct,
                min_separation_weeks=params.min_separation_weeks,
                side="bearish",  # type: ignore[arg-type]
            )
        except Exception as err:
            logger.warning("pivot detector raised: {}", err)
            return None

    return _detector


def _to_weekly(daily: pd.DataFrame) -> pd.DataFrame:
    """Resample daily OHLCV → weekly bars ending Friday (Wall-Street
    convention used by the SHL-US strategy)."""
    if daily.empty:
        return daily
    # Yahoo Finance daily indices are tz-naive ; resample W-FRI gives
    # weekly bars with the last trading day of each week.
    agg = {
        "open": "first", "high": "max", "low": "min",
        "close": "last", "volume": "sum",
    }
    available = {k: v for k, v in agg.items() if k in daily.columns}
    return daily.resample("W-FRI").agg(available).dropna(how="all")


def _fridays_in_range(start: date, end: date) -> list[pd.Timestamp]:
    """All Fridays in ``[start, end]`` as ``pd.Timestamp``."""
    span = pd.date_range(start=start, end=end, freq="W-FRI")
    return list(span)


# ---------------------------------------------------------------------------
# Audit data model.
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class WeeklyAuditRow:
    """One week's slice of the FILTER A audit."""

    ref_date: date
    a1_gspc: bool
    a1_ixic: bool
    a1_overall: bool
    a2: bool
    a3: bool
    a4: bool
    vix_close: float | None
    filter_a_passed: bool


# ---------------------------------------------------------------------------
# Core audit logic.
# ---------------------------------------------------------------------------
def _evaluate_a_per_week(
    *,
    sp500_weekly: pd.DataFrame,
    nasdaq_weekly: pd.DataFrame,
    vix_daily: pd.DataFrame,
    config: StrategyConfig,
    ref_dates: list[pd.Timestamp],
) -> list[WeeklyAuditRow]:
    """Run :func:`evaluate_filter_a` for every Friday in ``ref_dates``.

    Args:
        sp500_weekly: ``^GSPC`` weekly bars (close + OHLCV columns).
        nasdaq_weekly: ``^IXIC`` weekly bars.
        vix_daily: ``^VIX`` daily bars (close required).
        config: Loaded :class:`StrategyConfig`.
        ref_dates: Iterable of Friday ``pd.Timestamp`` values.

    Returns:
        One :class:`WeeklyAuditRow` per ref_date that produced a
        valid evaluation (rows where ``evaluate_filter_a`` raises are
        logged and skipped).
    """
    macro_report = _synthetic_fresh_macro_report()
    pivot_detector = _make_bearish_pivot_detector(config)
    rows: list[WeeklyAuditRow] = []
    for ref_date in ref_dates:
        try:
            result = evaluate_filter_a(
                sp500_weekly=sp500_weekly,
                nasdaq_weekly=nasdaq_weekly,
                vix_daily=vix_daily,
                macro_report=macro_report,
                config=config,
                ref_date=ref_date,
                a3_pivot_detector=pivot_detector,
            )
        except Exception as err:
            logger.warning(
                "evaluate_filter_a raised on {}: {} — skipping",
                ref_date.date(), err,
            )
            continue
        a1_details = result.details.get("a1", {}) or {}
        a4_details = result.details.get("a4", {}) or {}
        rows.append(WeeklyAuditRow(
            ref_date=ref_date.date(),
            a1_gspc=bool(a1_details.get("gspc", False)),
            a1_ixic=bool(a1_details.get("ixic", False)),
            a1_overall=bool(result.sub_results.get("a1", False)),
            a2=bool(result.sub_results.get("a2", False)),
            a3=bool(result.sub_results.get("a3", False)),
            a4=bool(result.sub_results.get("a4", False)),
            vix_close=(
                float(a4_details["vix_close"])
                if a4_details.get("vix_close") is not None else None
            ),
            filter_a_passed=bool(result.passed),
        ))
    return rows


def _aggregate_per_year(rows: list[WeeklyAuditRow]) -> dict[int, dict[str, Any]]:
    """Aggregate audit rows by calendar year."""
    by_year: dict[int, list[WeeklyAuditRow]] = {}
    for row in rows:
        by_year.setdefault(row.ref_date.year, []).append(row)
    metrics: dict[int, dict[str, Any]] = {}
    for year, group in sorted(by_year.items()):
        n = len(group)
        if n == 0:
            continue
        metrics[year] = {
            "n_weeks": n,
            "a1_overall_pass": sum(r.a1_overall for r in group),
            "a1_gspc_pass": sum(r.a1_gspc for r in group),
            "a1_ixic_pass": sum(r.a1_ixic for r in group),
            "a2_pass": sum(r.a2 for r in group),
            "a3_pass": sum(r.a3 for r in group),
            "a4_pass": sum(r.a4 for r in group),
            "filter_a_pass": sum(r.filter_a_passed for r in group),
            "a1_overall_pct": round(
                100.0 * sum(r.a1_overall for r in group) / n, 1,
            ),
            "a1_gspc_pct": round(
                100.0 * sum(r.a1_gspc for r in group) / n, 1,
            ),
            "a1_ixic_pct": round(
                100.0 * sum(r.a1_ixic for r in group) / n, 1,
            ),
            "filter_a_pct": round(
                100.0 * sum(r.filter_a_passed for r in group) / n, 1,
            ),
            "vix_mean": (
                round(
                    sum(
                        r.vix_close for r in group
                        if r.vix_close is not None
                    ) / max(
                        sum(1 for r in group if r.vix_close is not None), 1,
                    ), 2,
                )
                if any(r.vix_close is not None for r in group)
                else None
            ),
        }
    return metrics


def _aggregate_overall(rows: list[WeeklyAuditRow]) -> dict[str, Any]:
    """Aggregate global statistics across all weeks."""
    n = len(rows)
    if n == 0:
        return {"n_weeks": 0}
    return {
        "n_weeks": n,
        "a1_overall_pct": round(
            100.0 * sum(r.a1_overall for r in rows) / n, 1,
        ),
        "a1_gspc_pct": round(100.0 * sum(r.a1_gspc for r in rows) / n, 1),
        "a1_ixic_pct": round(100.0 * sum(r.a1_ixic for r in rows) / n, 1),
        "a2_pct": round(100.0 * sum(r.a2 for r in rows) / n, 1),
        "a3_pct": round(100.0 * sum(r.a3 for r in rows) / n, 1),
        "a4_pct": round(100.0 * sum(r.a4 for r in rows) / n, 1),
        "filter_a_pct": round(
            100.0 * sum(r.filter_a_passed for r in rows) / n, 1,
        ),
    }


# ---------------------------------------------------------------------------
# Renderers.
# ---------------------------------------------------------------------------
def _render_markdown(
    *,
    rows: list[WeeklyAuditRow],  # noqa: ARG001 — kept for API symmetry
    per_year: dict[int, dict[str, Any]],
    overall: dict[str, Any],
    start: date,
    end: date,
    output_path: Path,
) -> None:
    """Render the human-readable audit report."""
    lines: list[str] = []
    lines.append(
        "# FILTER A audit — Phase 7 module 30 (DEC-030 escalation)",
    )
    lines.append("")
    lines.append(f"**Period** : {start.isoformat()} → {end.isoformat()}")
    lines.append(f"**Weekly bars evaluated** : {overall.get('n_weeks', 0)}")
    lines.append(
        f"**Generated** : {datetime.now(UTC).isoformat(timespec='seconds')}",
    )
    lines.append("")
    lines.append("## Global distribution")
    lines.append("")
    lines.append(
        "| Sub-condition | Pass % | Notes |\n"
        "|---|---|---|",
    )
    lines.append(
        f"| A1 overall (^GSPC ∧ ^IXIC > SMA20w · 4 weeks) "
        f"| **{overall.get('a1_overall_pct', 0.0)}%** "
        f"| systematic veto when False |",
    )
    lines.append(
        f"| A1 ^GSPC alone | {overall.get('a1_gspc_pct', 0.0)}% "
        f"| only S&P 500 above SMA20w · 4 weeks |",
    )
    lines.append(
        f"| A1 ^IXIC alone | {overall.get('a1_ixic_pct', 0.0)}% "
        f"| only Nasdaq Composite above SMA20w · 4 weeks |",
    )
    lines.append(
        f"| A2 (SMA20w slope positive both indices) "
        f"| {overall.get('a2_pct', 0.0)}% | |",
    )
    lines.append(
        f"| A3 (no bearish pivot break, last 8 weeks) "
        f"| {overall.get('a3_pct', 0.0)}% | |",
    )
    lines.append(
        f"| A4 (VIX < 25) | {overall.get('a4_pct', 0.0)}% | |",
    )
    lines.append(
        f"| **FILTER A overall (all sub-conds AND)** "
        f"| **{overall.get('filter_a_pct', 0.0)}%** "
        f"| the gate that the live agent observes |",
    )
    lines.append("")
    lines.append("## Per-year distribution")
    lines.append("")
    lines.append(
        "| Year | Weeks | A1 overall % | A1 GSPC % | A1 IXIC % "
        "| FILTER A % | Mean VIX |\n"
        "|---|---|---|---|---|---|---|",
    )
    for year, m in per_year.items():
        vix_mean = m.get("vix_mean")
        vix_str = f"{vix_mean:.2f}" if vix_mean is not None else "—"
        lines.append(
            f"| {year} | {m['n_weeks']} "
            f"| {m['a1_overall_pct']}% "
            f"| {m['a1_gspc_pct']}% "
            f"| {m['a1_ixic_pct']}% "
            f"| {m['filter_a_pct']}% "
            f"| {vix_str} |",
        )
    lines.append("")
    lines.append("## How to read this report")
    lines.append("")
    lines.append(
        "* **A1 overall** is the AND of ``a1_gspc`` and "
        "``a1_ixic`` — both indices must close above their 20-week "
        "SMA for 4 consecutive weeks. A low overall % despite either "
        "single-index column being high indicates the *combined* "
        "condition is the bottleneck (one index pulls the other down).",
    )
    lines.append(
        "* **FILTER A %** is the live gate the agent observes "
        "(``A1 ∧ A2 ∧ A3 ∧ A4``). When this is 0%, **no signals are "
        "ever evaluated** by FILTER B/C/D — which is the root cause "
        "behind the UE10 BLOCKED outcome (DEC-030).",
    )
    lines.append(
        "* The report is **data only** (PH7-D8) — no charter "
        "recommendation. Jean-Yves arbitrates based on these numbers.",
    )
    output_path.write_text("\n".join(lines), encoding="utf-8")


def _render_json(
    *,
    overall: dict[str, Any],
    per_year: dict[int, dict[str, Any]],
    start: date,
    end: date,
    output_path: Path,
    n_rows: int,
) -> None:
    """Render structured metrics for downstream tooling."""
    payload = {
        "schema_version": "1.0",
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "period": {
            "start": start.isoformat(),
            "end": end.isoformat(),
            "n_weekly_bars": n_rows,
        },
        "overall": overall,
        "per_year": {str(year): m for year, m in per_year.items()},
    }
    output_path.write_text(
        json.dumps(payload, indent=2, sort_keys=False),
        encoding="utf-8",
    )


def _render_plotly(
    *,
    rows: list[WeeklyAuditRow],
    output_path: Path,
) -> None:
    """Render a Plotly time-series of A1 sub-conditions per week."""
    if not rows:
        output_path.write_text(
            "<html><body><p>No data to plot.</p></body></html>",
            encoding="utf-8",
        )
        return
    xs = [r.ref_date for r in rows]
    y_a1_overall = [int(r.a1_overall) for r in rows]
    y_a1_gspc = [int(r.a1_gspc) for r in rows]
    y_a1_ixic = [int(r.a1_ixic) for r in rows]
    y_filter_a = [int(r.filter_a_passed) for r in rows]
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=xs, y=y_a1_overall, mode="lines", name="A1 overall (gspc ∧ ixic)",
        line={"color": "#1a3a5c", "width": 2},
    ))
    fig.add_trace(go.Scatter(
        x=xs, y=y_a1_gspc, mode="lines", name="A1 ^GSPC alone",
        line={"color": "#3a6ea5", "dash": "dot"},
    ))
    fig.add_trace(go.Scatter(
        x=xs, y=y_a1_ixic, mode="lines", name="A1 ^IXIC alone",
        line={"color": "#5a8fcf", "dash": "dot"},
    ))
    fig.add_trace(go.Scatter(
        x=xs, y=y_filter_a, mode="lines", name="FILTER A overall (a1∧a2∧a3∧a4)",
        line={"color": "#b04545", "width": 1},
    ))
    fig.update_layout(
        title=(
            "FILTER A1 audit — weekly sub-conditions "
            f"({rows[0].ref_date} → {rows[-1].ref_date})"
        ),
        xaxis_title="Friday ref_date",
        yaxis_title="condition value (0 = veto / 1 = pass)",
        height=520, margin={"t": 60, "b": 50, "l": 60, "r": 30},
    )
    fig.update_yaxes(tickvals=[0, 1])
    output_path.write_text(
        fig.to_html(include_plotlyjs="cdn", full_html=True),
        encoding="utf-8",
    )


# ---------------------------------------------------------------------------
# Top-level entry point.
# ---------------------------------------------------------------------------
def audit_filter_a1(
    *,
    start: date = _DEFAULT_START,
    end: date = _DEFAULT_END,
    output_dir: Path | None = None,
    provider: YFinanceProvider | None = None,
    strategy_yaml: Path | None = None,
) -> dict[str, Any]:
    """Run the FILTER A1 audit and write artefacts.

    Args:
        start: Inclusive start date for the audit window.
        end: Inclusive end date.
        output_dir: Override output dir. Defaults to
            ``out/audit_filter_a1_<YYYY-MM-DD>``.
        provider: Override the OHLCV provider (tests pass a mock).
        strategy_yaml: Override the path to the strategy YAML.

    Returns:
        Dict with ``overall`` + ``per_year`` metrics + the resolved
        ``output_dir``.

    Raises:
        ValueError: If the audit window is empty or the data fetch
            returns no usable bars.
    """
    if end < start:
        msg = f"end ({end}) must be on or after start ({start})"
        raise ValueError(msg)

    if provider is None:
        cache = OHLCVCache(root=ROOT / "cache")
        provider = YFinanceProvider(cache=cache)
    if strategy_yaml is None:
        strategy_yaml = ROOT / "configs" / "strategy_shl_us_v1.1.yaml"
    config = load_strategy_config(strategy_yaml)

    fetch_start = date.fromordinal(start.toordinal() - _WARMUP_DAYS)
    logger.info(
        "audit_filter_a1 fetching 3 indices [{}..{}] (warmup {} days)",
        fetch_start, end, _WARMUP_DAYS,
    )
    gspc_daily = provider.fetch_ohlcv(_INDEX_GSPC, fetch_start, end).raw
    ixic_daily = provider.fetch_ohlcv(_INDEX_IXIC, fetch_start, end).raw
    vix_daily = provider.fetch_ohlcv(_INDEX_VIX, fetch_start, end).raw

    if gspc_daily.empty or ixic_daily.empty or vix_daily.empty:
        msg = (
            f"One of the indices returned no data: "
            f"gspc={len(gspc_daily)}, ixic={len(ixic_daily)}, "
            f"vix={len(vix_daily)}"
        )
        raise ValueError(msg)

    sp500_weekly = _to_weekly(gspc_daily)
    nasdaq_weekly = _to_weekly(ixic_daily)

    ref_dates = [
        ts for ts in _fridays_in_range(start, end)
        if ts in sp500_weekly.index and ts in nasdaq_weekly.index
    ]
    logger.info(
        "audit_filter_a1 evaluating FILTER A on {} Friday ref_dates",
        len(ref_dates),
    )

    rows = _evaluate_a_per_week(
        sp500_weekly=sp500_weekly,
        nasdaq_weekly=nasdaq_weekly,
        vix_daily=vix_daily,
        config=config,
        ref_dates=ref_dates,
    )
    per_year = _aggregate_per_year(rows)
    overall = _aggregate_overall(rows)

    if output_dir is None:
        output_dir = (
            ROOT / "out"
            / f"audit_filter_a1_{datetime.now(UTC).strftime('%Y-%m-%d')}"
        )
    output_dir.mkdir(parents=True, exist_ok=True)
    _render_markdown(
        rows=rows, per_year=per_year, overall=overall,
        start=start, end=end,
        output_path=output_dir / "audit_report.md",
    )
    _render_json(
        overall=overall, per_year=per_year,
        start=start, end=end,
        output_path=output_dir / "audit_metrics.json",
        n_rows=len(rows),
    )
    _render_plotly(rows=rows, output_path=output_dir / "audit_chart.html")
    logger.info(
        "audit_filter_a1 wrote 3 artefacts to {} (FILTER A pass {}%)",
        output_dir, overall.get("filter_a_pct", 0.0),
    )
    return {
        "overall": overall,
        "per_year": per_year,
        "output_dir": output_dir,
        "n_weeks": len(rows),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Non-intrusive audit of FILTER A1 over a date range.",
    )
    parser.add_argument(
        "--start", default=_DEFAULT_START.isoformat(),
        help=f"ISO start date (default {_DEFAULT_START.isoformat()}).",
    )
    parser.add_argument(
        "--end", default=_DEFAULT_END.isoformat(),
        help=f"ISO end date (default {_DEFAULT_END.isoformat()}).",
    )
    parser.add_argument(
        "--output-dir", type=Path, default=None,
        help="Override output dir.",
    )
    args = parser.parse_args(argv)

    configure_logging()
    start = date.fromisoformat(args.start)
    end = date.fromisoformat(args.end)
    result = audit_filter_a1(
        start=start, end=end, output_dir=args.output_dir,
    )
    print(
        f"FILTER A audit done: {result['n_weeks']} weeks evaluated, "
        f"FILTER A pass {result['overall'].get('filter_a_pct', 0.0)}%",
    )
    print(f"Artefacts: {result['output_dir']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
