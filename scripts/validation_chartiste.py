"""Validation chartiste empirique — Phase 9 module 33.

Single-ticker chartist validation : test SHL-US v1.1 detection on a
known textbook setup (ADOCIA.PA breakout sept. 2014, reference
chartist training case).

Per R3-D1 (Strategist 2026-05-14): **new script** distinct from
``scripts/audit_filters_bcd.py`` — preserves DEC-033 lock + cleaner
separation of concerns (audit = aggregated bucket distribution ;
validation = per-week diagnostic + trade signal verdict).

Helpers reused via direct import from ``audit_filters_bcd`` :
``_read_parquet_cache``, ``_to_weekly``, ``_bullish_pivot_detector``,
``_bearish_pivot_detector``, ``_synthetic_fresh_macro_report``,
``_STUB_EARNINGS_DATE``, ``_INDEX_GSPC/_IXIC/_VIX``.

R3-D2 — fetch extensions allowed v1.0 :
* Indices ^GSPC / ^IXIC / ^VIX cached 2014-04-28 → 2024-12-31 — the
  fetch extension 2013-01-01 → 2014-04-27 is performed by this
  script via :class:`YFinanceProvider` when ``fetch_if_missing=True``.
* ADOC.PA absent — fetched on-demand same way.

Output : three deterministic artefacts under
``out/validation_chartiste_<ticker>_<year>_<run-date>/`` —
``validation_report.md``, ``validation_metrics.json`` and
``validation_chart.html`` (Plotly candle chart with chartist
annotations overlay).

Output is **data-only** (PH7-D8 héritage) — the script never
proposes charter changes. Jean-Yves arbitrates from the verdict.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

# Allow running as a script without installing the package.
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
from scripts.audit_filters_bcd import (  # noqa: E402
    _INDEX_GSPC,
    _INDEX_IXIC,
    _INDEX_VIX,
    _STUB_EARNINGS_DATE,
    _bearish_pivot_detector,
    _bullish_pivot_detector,
    _read_parquet_cache,
    _synthetic_fresh_macro_report,
    _to_weekly,
)

from trader_bot.data.cache import OHLCVCache  # noqa: E402
from trader_bot.data.calendars import MacroFreshnessReport  # noqa: E402
from trader_bot.data.providers import YFinanceProvider  # noqa: E402
from trader_bot.strategy.config import (  # noqa: E402
    StrategyConfig,
    load_strategy_config,
)
from trader_bot.strategy.filters import (  # noqa: E402
    evaluate_filter_a,
    evaluate_filter_b,
    evaluate_filter_c,
    evaluate_filter_d,
)
from trader_bot.strategy.levels import compute_trade_levels  # noqa: E402
from trader_bot.strategy.pivot import Pivot  # noqa: E402
from trader_bot.utils.logging import configure_logging, logger  # noqa: E402

# ---------------------------------------------------------------------------
# Chartist annotations (Jean-Yves chart formation 2026-05-14).
# Dates anchor the textbook ADOCIA.PA setup — these are the
# *reference* dates the chartist drew on the chart ; the bot needs
# to detect a signal at or after Point 3 (breakout candle).
# ---------------------------------------------------------------------------
ADOCIA_ANNOTATIONS: dict[str, date] = {
    "Point 1 (spike volume pivot formation)": date(2014, 2, 14),
    "Point 1bis (consolidation start)": date(2014, 4, 11),
    "Point 2 (triangle ascendant base)": date(2014, 9, 12),
    "Point 3 (breakout candle volume 2000k+)": date(2014, 9, 26),
}


# ---------------------------------------------------------------------------
# Per-week diagnostic row.
# ---------------------------------------------------------------------------
@dataclass(slots=True)
class WeekRow:
    """One Friday slice of the validation (A + B + D + C-if-eligible)."""

    friday: date
    a_passed: bool = False
    b1: bool = False
    b2: bool = False
    b3: bool = False
    b4: bool = False
    b_passed: bool = False
    b_pivot_present: bool = False
    d1: bool = False
    d2: bool = False
    d3: bool = False
    d4: bool = False
    d5: bool = False
    d6: bool = False
    d_passed: bool = False
    c_evaluable: bool = False
    c1: bool = False
    c2: bool = False
    c3: bool = False
    c4: bool = False
    c_passed: bool = False
    signal_emitted: bool = False
    entry_ref: float | None = None
    stop_loss: float | None = None
    target_1r: float | None = None
    target_2r: float | None = None
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        out = asdict(self)
        out["friday"] = self.friday.isoformat()
        return out


# ---------------------------------------------------------------------------
# Cache extension (R3-D2) — fetch via YFinanceProvider when allowed.
# ---------------------------------------------------------------------------
def _ensure_cached_range(
    *,
    ticker: str,
    start: date,
    end: date,
    cache_dir: Path,
    fetch_if_missing: bool,
) -> pd.DataFrame:
    """Read parquet cache ; fetch from yfinance when range is short or absent."""
    df = _read_parquet_cache(ticker, cache_dir)
    if df is not None and not df.empty:
        # Make tz-naive for comparison.
        cached_min = df.index.min().date()
        cached_max = df.index.max().date()
        if cached_min <= start and cached_max >= end:
            return df
        logger.info(
            "{} cache covers {}..{} — extending to {}..{}",
            ticker, cached_min, cached_max, start, end,
        )
    if not fetch_if_missing:
        if df is None:
            msg = f"{ticker} not cached and fetch_if_missing=False"
            raise FileNotFoundError(msg)
        return df
    cache = OHLCVCache(cache_dir)
    provider = YFinanceProvider(cache=cache)
    bundle = provider.fetch_ohlcv(
        ticker, start, end, frequency="daily", refresh=True,
    )
    fresh = bundle.raw.copy()
    fresh.columns = [str(c).lower() for c in fresh.columns]
    return fresh


def _fridays_between(start: date, end: date) -> list[pd.Timestamp]:
    return list(
        pd.date_range(
            start=pd.Timestamp(start), end=pd.Timestamp(end), freq="W-FRI",
        ),
    )


# ---------------------------------------------------------------------------
# Per-week evaluation : A + B/D independent + C gated on B's pivot.
# ---------------------------------------------------------------------------
def _evaluate_week(  # noqa: PLR0912, PLR0915
    *,
    friday: pd.Timestamp,
    ticker: str,
    daily: pd.DataFrame,
    weekly: pd.DataFrame,
    sp500_weekly: pd.DataFrame,
    nasdaq_weekly: pd.DataFrame,
    vix_daily: pd.DataFrame,
    config: StrategyConfig,
    macro_report: MacroFreshnessReport,
    earnings_lookup: Callable[[str], date | None],
    bullish_detector: Callable[[pd.DataFrame], Pivot | None],
    bearish_detector: Callable[[pd.DataFrame], Pivot | None],
    charter_version: str = "v1.1",
) -> WeekRow:
    """Evaluate a single Friday slice. Mirrors signal_eval_production.

    ``charter_version`` (DEC-040 module 37bis) routes to the v2.0
    LSL-faithful filter branch when "v2.0". Default "v1.1" preserves
    DEC-036 module 33 behaviour.
    """
    row = WeekRow(friday=friday.date())

    # ---------- FILTER A (macro gate).
    try:
        a_result = evaluate_filter_a(
            sp500_weekly=sp500_weekly,
            nasdaq_weekly=nasdaq_weekly,
            vix_daily=vix_daily,
            macro_report=macro_report,
            config=config,
            ref_date=friday,
            a3_pivot_detector=bearish_detector,
            charter_version=charter_version,  # type: ignore[arg-type]
        )
        row.a_passed = bool(a_result.passed)
    except Exception as exc:
        row.error = f"A raised: {exc}"
        return row

    if not row.a_passed:
        return row

    # ---------- FILTER B.
    try:
        b_result = evaluate_filter_b(
            weekly=weekly, daily=daily, config=config, ref_date=friday,
            pivot_detector=bullish_detector,
            charter_version=charter_version,  # type: ignore[arg-type]
        )
        row.b1 = bool(b_result.sub_results.get("b1", False))
        row.b2 = bool(b_result.sub_results.get("b2", False))
        row.b3 = bool(b_result.sub_results.get("b3", False))
        row.b4 = bool(b_result.sub_results.get("b4", False))
        row.b_passed = bool(b_result.passed)
    except Exception as exc:
        row.error = f"B raised: {exc}"
        return row

    pivot = bullish_detector(weekly)
    row.b_pivot_present = pivot is not None

    # ---------- FILTER D (independent of B for sub-conditions ;
    # entry/stop levels need a pivot).
    levels = None
    if pivot is not None:
        if charter_version == "v2.0":
            # DEC-040 v2.0 LSL : compute via regles 1/1 and -1.5
            # (Sizer_le_R p.4 + p.11-12) instead of v1.1 compute_trade_levels
            # which has DEC-001 hardcoded "low_micro_base last 5 days"
            # incompatible with parabolic run-up patterns (e.g. ADOCIA).
            from trader_bot.strategy.filters_v2_lsl import (
                compute_lsl_trade_levels,
            )
            try:
                lsl_levels = compute_lsl_trade_levels(
                    daily=daily, pivot_value=pivot.value, breakout_date=friday,
                )
                if lsl_levels is not None and lsl_levels.close > 0:
                    entry_pct = (
                        lsl_levels.entry_ref - lsl_levels.close
                    ) / lsl_levels.close
                    stop_pct = (
                        lsl_levels.close - lsl_levels.stop_loss
                    ) / lsl_levels.close
                    # Re-pack as v1.1 levels for downstream compatibility
                    # (only the close + entry_ref + stop_loss + targets fields).
                    from types import SimpleNamespace
                    levels = SimpleNamespace(
                        close=lsl_levels.close,
                        entry_ref=lsl_levels.entry_ref,
                        stop_loss=lsl_levels.stop_loss,
                        target_1r=lsl_levels.target_1r,
                        target_2r=lsl_levels.target_2r,
                    )
                else:
                    entry_pct = stop_pct = None
            except Exception as exc:
                logger.debug(
                    "compute_lsl_trade_levels raised on {}: {}",
                    friday.date(), exc,
                )
                entry_pct = stop_pct = None
        else:
            try:
                levels = compute_trade_levels(
                    daily=daily, pivot=pivot, config=config,
                    breakout_date=friday,
                )
                if levels.close > 0:
                    entry_pct = (
                        levels.entry_ref - levels.close
                    ) / levels.close
                    stop_pct = (
                        levels.close - levels.stop_loss
                    ) / levels.close
                else:
                    entry_pct = stop_pct = None
                    levels = None
            except Exception as exc:
                logger.debug(
                    "compute_trade_levels raised on {}: {}",
                    friday.date(), exc,
                )
                entry_pct = stop_pct = None
                levels = None
    else:
        entry_pct = stop_pct = None

    try:
        d_result = evaluate_filter_d(
            daily=daily, weekly=weekly, ticker=ticker, config=config,
            breakout_date=friday, macro_calendar=None,
            macro_report=macro_report, earnings_lookup=earnings_lookup,
            entry_pct_above_close=entry_pct, stop_pct_below_close=stop_pct,
            charter_version=charter_version,  # type: ignore[arg-type]
        )
        for i in range(1, 7):
            setattr(row, f"d{i}", bool(d_result.sub_results.get(f"d{i}", False)))
        row.d_passed = bool(d_result.passed)
    except Exception as exc:
        row.error = f"D raised: {exc}"
        return row

    # ---------- FILTER C (gated on B's pivot — R3-D1 module 32).
    if pivot is None:
        row.c_evaluable = False
        return row
    row.c_evaluable = True
    try:
        c_result = evaluate_filter_c(
            daily=daily, pivot=pivot, config=config, breakout_date=friday,
            charter_version=charter_version,  # type: ignore[arg-type]
        )
        row.c1 = bool(c_result.sub_results.get("c1", False))
        row.c2 = bool(c_result.sub_results.get("c2", False))
        row.c3 = bool(c_result.sub_results.get("c3", False))
        row.c4 = bool(c_result.sub_results.get("c4", False))
        row.c_passed = bool(c_result.passed)
    except Exception as exc:
        row.error = f"C raised: {exc}"
        return row

    # ---------- Trade signal verdict — all 4 filters + pivot + levels.
    if (
        row.a_passed and row.b_passed and row.c_passed and row.d_passed
        and levels is not None
    ):
        row.signal_emitted = True
        row.entry_ref = float(levels.entry_ref)
        row.stop_loss = float(levels.stop_loss)
        row.target_1r = float(levels.target_1r)
        row.target_2r = float(levels.target_2r)

    return row


# ---------------------------------------------------------------------------
# Suspect diagnosis when no signal is emitted.
# ---------------------------------------------------------------------------
def _diagnose_suspect(rows: list[WeekRow]) -> dict[str, Any]:
    """Identify lowest pass-rate sub-condition over A-passing weeks."""
    subs = [
        "b1", "b2", "b3", "b4",
        "d1", "d2", "d3", "d4", "d5", "d6",
        "c1", "c2", "c3", "c4",
    ]
    denominator = dict.fromkeys(subs, 0)
    pass_count = dict.fromkeys(subs, 0)
    for r in rows:
        if not r.a_passed:
            continue
        for sub in ("b1", "b2", "b3", "b4"):
            denominator[sub] += 1
            if getattr(r, sub):
                pass_count[sub] += 1
        for sub in ("d1", "d2", "d3", "d4", "d5", "d6"):
            denominator[sub] += 1
            if getattr(r, sub):
                pass_count[sub] += 1
        if r.c_evaluable:
            for sub in ("c1", "c2", "c3", "c4"):
                denominator[sub] += 1
                if getattr(r, sub):
                    pass_count[sub] += 1
    pass_rates: dict[str, float | None] = {}
    for sub in subs:
        if denominator[sub] > 0:
            pass_rates[sub] = round(
                100.0 * pass_count[sub] / denominator[sub], 1,
            )
        else:
            pass_rates[sub] = None
    eligible = [
        (sub, rate) for sub, rate in pass_rates.items()
        if rate is not None
    ]
    eligible.sort(key=lambda kv: kv[1])
    suspect = (
        {"sub": eligible[0][0], "pass_rate_pct": eligible[0][1]}
        if eligible else None
    )
    return {"suspect": suspect, "pass_rates": pass_rates}


# ---------------------------------------------------------------------------
# Renderers.
# ---------------------------------------------------------------------------
def _focus_weeks(
    rows: list[WeekRow], annotations: dict[str, date], radius_weeks: int = 5,
) -> list[WeekRow]:
    """Subset of rows around annotation dates + any signal week.

    Returns the rows whose Friday falls within ``radius_weeks`` of any
    annotation date, plus every row where a signal was emitted.
    """
    if not rows:
        return []
    focus_dates = list(annotations.values())
    delta_days = radius_weeks * 7
    out: list[WeekRow] = []
    for r in rows:
        if r.signal_emitted:
            out.append(r)
            continue
        for ann_date in focus_dates:
            if abs((r.friday - ann_date).days) <= delta_days:
                out.append(r)
                break
    return out


def _render_markdown(  # noqa: PLR0915
    *,
    ticker: str,
    rows: list[WeekRow],
    signals: list[WeekRow],
    diagnosis: dict[str, Any],
    annotations: dict[str, date],
    start: date,
    end: date,
    output_path: Path,
) -> None:
    """Write a Markdown report with verdict + week-by-week diagnostic."""
    lines: list[str] = []
    n_weeks = len(rows)
    n_a_passing = sum(1 for r in rows if r.a_passed)
    verdict_str = "✅ DETECTED" if signals else "❌ NOT DETECTED"
    lines.append(
        "# Validation chartiste — Phase 9 module 33 "
        f"({ticker})",
    )
    lines.append("")
    lines.append(f"**Ticker** : `{ticker}`")
    lines.append(f"**Window** : {start.isoformat()} → {end.isoformat()}")
    lines.append(f"**Fridays evaluated** : {n_weeks}")
    lines.append(f"**FILTER A passing weeks** : {n_a_passing}")
    lines.append(f"**Signals emitted** : {len(signals)}")
    lines.append(
        f"**Generated** : {datetime.now(UTC).isoformat(timespec='seconds')}",
    )
    lines.append("")
    lines.append("## VERDICT")
    lines.append("")
    lines.append(f"### {verdict_str}")
    lines.append("")
    if signals:
        lines.append(
            "The bot **emitted at least one trade signal** within the "
            "audit window — the SHL-US v1.1 strategy detects the "
            "chartist textbook setup. The 5 stats audits (modules "
            "29-32-bis) were biased by periods/universes that do not "
            "exhibit this kind of growth-mid-cap base breakout.",
        )
        lines.append("")
        lines.append("### Trade signals emitted")
        lines.append("")
        lines.append(
            "| Friday | Entry ref | Stop | Target 1R | Target 2R |",
        )
        lines.append("|---|---|---|---|---|")
        for s in signals:
            lines.append(
                f"| {s.friday.isoformat()} | "
                f"{s.entry_ref:.2f} | {s.stop_loss:.2f} | "
                f"{s.target_1r:.2f} | {s.target_2r:.2f} |",
            )
        lines.append("")
    else:
        lines.append(
            "The bot **did NOT emit a single trade signal** across "
            f"{n_weeks} Friday slices in the window. A specific "
            "sub-condition blocks the textbook setup — see the "
            "diagnosis section.",
        )
        lines.append("")
        suspect = diagnosis.get("suspect")
        if suspect is not None:
            lines.append(
                "### Suspect sub-condition (lowest pass-rate)",
            )
            lines.append("")
            lines.append(
                f"`{suspect['sub']}` — {suspect['pass_rate_pct']} % "
                "pass rate over A-passing weeks.",
            )
            lines.append("")

    lines.append("## Chartist annotations vs bot detection")
    lines.append("")
    lines.append("| Annotation | Date | Bot row | Pivot ? | B / C / D | Signal ? |")
    lines.append("|---|---|---|---|---|---|")
    by_friday = {r.friday: r for r in rows}
    for label, ann_date in annotations.items():
        # Find Friday on or after the annotation date.
        nearest = next(
            (r for r in rows if r.friday >= ann_date), None,
        )
        if nearest is None:
            lines.append(
                f"| {label} | {ann_date.isoformat()} | (out of range) "
                "| — | — | — |",
            )
            continue
        bcd = (
            f"B={nearest.b_passed} C={nearest.c_passed} D={nearest.d_passed}"
        )
        lines.append(
            f"| {label} | {ann_date.isoformat()} | "
            f"{nearest.friday.isoformat()} | "
            f"{'✓' if nearest.b_pivot_present else '✗'} | {bcd} | "
            f"{'✅' if nearest.signal_emitted else '❌'} |",
        )
    lines.append("")
    _ = by_friday

    lines.append("## Per-week sub-conditions (focus window ± 5 weeks)")
    lines.append("")
    focus = _focus_weeks(rows, annotations, radius_weeks=5)
    lines.append(
        "| Friday | A | B1 | B2 | B3 | B4 | B-pass | Piv | "
        "D1 | D2 | D3 | D4 | D5 | D6 | D-pass | "
        "C-elig | C1 | C2 | C3 | C4 | C-pass | Signal |",
    )
    lines.append(
        "|" + "---|" * 22,
    )
    for r in focus:
        cells = [
            r.friday.isoformat(),
            _b(r.a_passed),
            _b(r.b1), _b(r.b2), _b(r.b3), _b(r.b4), _b(r.b_passed),
            "✓" if r.b_pivot_present else "✗",
            _b(r.d1), _b(r.d2), _b(r.d3), _b(r.d4), _b(r.d5), _b(r.d6),
            _b(r.d_passed),
            "✓" if r.c_evaluable else "✗",
            _b(r.c1), _b(r.c2), _b(r.c3), _b(r.c4), _b(r.c_passed),
            "✅" if r.signal_emitted else ("·" if not r.a_passed else "❌"),
        ]
        lines.append("| " + " | ".join(cells) + " |")
    lines.append("")
    lines.append("## Sub-condition pass-rates (A-passing weeks only)")
    lines.append("")
    lines.append("| Sub | Pass-rate (%) |")
    lines.append("|---|---|")
    for sub, rate in diagnosis["pass_rates"].items():
        lines.append(f"| {sub} | {rate} |")
    lines.append("")
    lines.append("## How to read this report")
    lines.append("")
    lines.append(
        "* **A** = macro bullish gate (^GSPC + ^IXIC + ^VIX). "
        "Weeks where A fails are excluded from sub-condition rate "
        "denominators — the validation isolates per-ticker filters.",
    )
    lines.append(
        "* **B / C / D** = per-ticker filters (base + breakout + "
        "exclusions). C is gated on B yielding a bullish pivot "
        "(R3-D1 héritage module 32).",
    )
    lines.append(
        "* **Signal** = a trade signal is emitted when *every* filter "
        "passes and ``compute_trade_levels`` returns valid entry / "
        "stop / targets. This is the same definition the live "
        "Friday pipeline uses (signal_eval_production DEC-021).",
    )
    output_path.write_text("\n".join(lines), encoding="utf-8")


def _b(value: bool) -> str:
    return "✓" if value else "·"


def _render_json(
    *,
    ticker: str,
    start: date,
    end: date,
    rows: list[WeekRow],
    signals: list[WeekRow],
    diagnosis: dict[str, Any],
    annotations: dict[str, date],
    output_path: Path,
) -> None:
    payload = {
        "schema_version": "1.0",
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "ticker": ticker,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "verdict": "DETECTED" if signals else "NOT_DETECTED",
        "n_weeks": len(rows),
        "n_signals": len(signals),
        "signals": [s.to_dict() for s in signals],
        "diagnosis": diagnosis,
        "annotations": {k: v.isoformat() for k, v in annotations.items()},
        "rows": [r.to_dict() for r in rows],
    }
    output_path.write_text(
        json.dumps(payload, indent=2, sort_keys=False),
        encoding="utf-8",
    )


def _render_plotly(
    *,
    ticker: str,
    daily: pd.DataFrame,
    rows: list[WeekRow],
    annotations: dict[str, date],
    output_path: Path,
) -> None:
    """Candle chart + annotations + signal markers."""
    if daily.empty:
        output_path.write_text(
            "<html><body><p>No data.</p></body></html>",
            encoding="utf-8",
        )
        return
    fig = go.Figure(
        data=[
            go.Candlestick(
                x=daily.index,
                open=daily["open"], high=daily["high"],
                low=daily["low"], close=daily["close"],
                name=ticker,
            ),
        ],
    )
    # Chartist annotation vertical lines (use add_shape to avoid
    # plotly add_vline Timestamp arithmetic incompatibility).
    if not daily.empty:
        y_min = float(daily["low"].min())
        y_max = float(daily["high"].max())
        for label, ann_date in annotations.items():
            ann_iso = ann_date.isoformat()
            fig.add_shape(
                type="line",
                x0=ann_iso, x1=ann_iso,
                y0=y_min, y1=y_max,
                line={"color": "#888", "dash": "dot", "width": 1},
            )
            fig.add_annotation(
                x=ann_iso, y=y_max,
                text=label, showarrow=False,
                yanchor="bottom", textangle=-30,
                font={"size": 10, "color": "#444"},
            )
    # Signal markers.
    sig_rows = [r for r in rows if r.signal_emitted]
    if sig_rows:
        fig.add_trace(
            go.Scatter(
                x=[pd.Timestamp(r.friday) for r in sig_rows],
                y=[r.entry_ref for r in sig_rows],
                mode="markers",
                marker={
                    "color": "#3a8a4a", "size": 14, "symbol": "diamond",
                },
                name="trade signal emitted",
                text=[
                    f"entry={r.entry_ref:.2f} stop={r.stop_loss:.2f}"
                    for r in sig_rows
                ],
            ),
        )
    fig.update_layout(
        title=f"Validation chartiste — {ticker}",
        xaxis_title="date",
        yaxis_title="price",
        xaxis_rangeslider_visible=False,
        height=620,
        margin={"t": 60, "b": 40, "l": 50, "r": 30},
    )
    output_path.write_text(
        fig.to_html(include_plotlyjs="cdn", full_html=True),
        encoding="utf-8",
    )


# ---------------------------------------------------------------------------
# Top-level entry point.
# ---------------------------------------------------------------------------
def validate_chartiste(
    *,
    ticker: str = "ADOC.PA",
    start: date = date(2013, 1, 1),
    end: date = date(2014, 12, 31),
    output_dir: Path | None = None,
    cache_dir: Path = Path("cache/ohlcv"),
    fetch_if_missing: bool = True,
    strategy_yaml: Path | None = None,
    annotations: dict[str, date] | None = None,
    charter_version: str = "v1.1",
) -> dict[str, Any]:
    """Run single-ticker chartist validation.

    Args:
        ticker: yfinance symbol (e.g. ``"ADOC.PA"``).
        start: Window start (inclusive).
        end: Window end (inclusive).
        output_dir: Override output location ; defaults to
            ``out/validation_chartiste_<slug>_<start.year>_<run-date>/``.
        cache_dir: parquet cache root.
        fetch_if_missing: When True, fetch via :class:`YFinanceProvider`
            if the cache is absent or short of the requested range.
        strategy_yaml: Override strategy config path.
        annotations: Override chartist annotations dict.

    Returns:
        A dict with the verdict, per-week rows, signal list, and
        diagnosis. ``output_dir`` is populated with three artefacts.
    """
    if strategy_yaml is None:
        strategy_yaml = ROOT / "configs" / "strategy_shl_us_v1.1.yaml"
    config = load_strategy_config(strategy_yaml)

    if annotations is None:
        annotations = ADOCIA_ANNOTATIONS

    daily = _ensure_cached_range(
        ticker=ticker, start=start, end=end,
        cache_dir=cache_dir, fetch_if_missing=fetch_if_missing,
    )
    gspc = _ensure_cached_range(
        ticker=_INDEX_GSPC, start=start, end=end,
        cache_dir=cache_dir, fetch_if_missing=fetch_if_missing,
    )
    ixic = _ensure_cached_range(
        ticker=_INDEX_IXIC, start=start, end=end,
        cache_dir=cache_dir, fetch_if_missing=fetch_if_missing,
    )
    vix = _ensure_cached_range(
        ticker=_INDEX_VIX, start=start, end=end,
        cache_dir=cache_dir, fetch_if_missing=fetch_if_missing,
    )
    sp500_weekly = _to_weekly(gspc)
    nasdaq_weekly = _to_weekly(ixic)

    macro_report = _synthetic_fresh_macro_report()
    earnings_lookup = (lambda _t: _STUB_EARNINGS_DATE)  # noqa: E731
    bullish_detector = _bullish_pivot_detector(config)
    bearish_detector = _bearish_pivot_detector(config)

    rows: list[WeekRow] = []
    for friday in _fridays_between(start, end):
        if friday not in sp500_weekly.index:
            continue
        if friday not in nasdaq_weekly.index:
            continue
        daily_slice = daily.loc[daily.index <= friday]
        if len(daily_slice) < 21:
            continue
        weekly = _to_weekly(daily_slice)
        if weekly.empty or friday not in weekly.index:
            continue
        row = _evaluate_week(
            friday=friday, ticker=ticker,
            daily=daily_slice, weekly=weekly,
            sp500_weekly=sp500_weekly.loc[sp500_weekly.index <= friday],
            nasdaq_weekly=nasdaq_weekly.loc[nasdaq_weekly.index <= friday],
            vix_daily=vix.loc[vix.index <= friday],
            config=config, macro_report=macro_report,
            earnings_lookup=earnings_lookup,
            bullish_detector=bullish_detector,
            bearish_detector=bearish_detector,
            charter_version=charter_version,
        )
        rows.append(row)

    signals = [r for r in rows if r.signal_emitted]
    diagnosis = _diagnose_suspect(rows)

    if output_dir is None:
        slug = ticker.replace(".", "_").replace("^", "").lower()
        output_dir = (
            ROOT / "out"
            / f"validation_chartiste_{slug}_{start.year}_"
            f"{datetime.now(UTC).strftime('%Y-%m-%d')}"
        )
    output_dir.mkdir(parents=True, exist_ok=True)
    _render_markdown(
        ticker=ticker, rows=rows, signals=signals, diagnosis=diagnosis,
        annotations=annotations, start=start, end=end,
        output_path=output_dir / "validation_report.md",
    )
    _render_json(
        ticker=ticker, start=start, end=end,
        rows=rows, signals=signals, diagnosis=diagnosis,
        annotations=annotations,
        output_path=output_dir / "validation_metrics.json",
    )
    _render_plotly(
        ticker=ticker, daily=daily, rows=rows, annotations=annotations,
        output_path=output_dir / "validation_chart.html",
    )
    logger.info(
        "validation_chartiste {} wrote 3 artefacts to {} "
        "(n_weeks={}, n_signals={}, suspect={})",
        ticker, output_dir, len(rows), len(signals),
        diagnosis.get("suspect"),
    )
    return {
        "ticker": ticker, "start": start, "end": end,
        "verdict": "DETECTED" if signals else "NOT_DETECTED",
        "n_weeks": len(rows),
        "n_signals": len(signals),
        "signals": signals,
        "rows": rows,
        "diagnosis": diagnosis,
        "output_dir": output_dir,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Single-ticker chartist validation — Phase 9 module 33. "
            "Per-week diagnostic + trade signal verdict."
        ),
    )
    parser.add_argument("--ticker", type=str, default="ADOC.PA")
    parser.add_argument("--start", type=str, default="2013-01-01")
    parser.add_argument("--end", type=str, default="2014-12-31")
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument(
        "--cache-dir", type=Path,
        default=ROOT / "cache" / "ohlcv",
    )
    parser.add_argument(
        "--no-fetch", action="store_true",
        help="Refuse to fetch ; rely entirely on existing parquet cache.",
    )
    args = parser.parse_args(argv)

    configure_logging()
    start_d = date.fromisoformat(args.start)
    end_d = date.fromisoformat(args.end)
    result = validate_chartiste(
        ticker=args.ticker, start=start_d, end=end_d,
        output_dir=args.output_dir, cache_dir=args.cache_dir,
        fetch_if_missing=not args.no_fetch,
    )
    print(
        f"validation_chartiste {result['ticker']} done: "
        f"verdict={result['verdict']} n_weeks={result['n_weeks']} "
        f"n_signals={result['n_signals']}",
    )
    if result["diagnosis"].get("suspect"):
        s = result["diagnosis"]["suspect"]
        print(f"Suspect sub-condition: {s['sub']} ({s['pass_rate_pct']} %)")
    print(f"Artefacts: {result['output_dir']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
