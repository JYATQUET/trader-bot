"""Reporting layer — Phase 3b modules 13 + 14.

Pure-compute analytics + presentation layer on top of a
``BacktestResult``:

* :mod:`metrics` — ``PerformanceMetrics`` + ``PhaseReachRates`` +
  ``ReportSection`` builders (module 13, DEC-014).
* :mod:`regimes` — market regime (BULL / BEAR / UNKNOWN) detection
  from SPY history and trade bucketing (module 13, DEC-014).
* :mod:`equity_curve` — realized equity curve + max drawdown +
  monthly returns (module 13, DEC-014).
* :mod:`json_export` — ``metrics.json`` / ``equity_curve.csv`` /
  ``regimes.csv`` (module 14).
* :mod:`html_report` — single-file HTML via jinja2 + Plotly (module 14).
* :mod:`pdf_report` — HTML → PDF via weasyprint (module 14).

The wrapper :func:`generate_report` orchestrates the whole pipeline:
serialised core files (module 12), additional JSON, HTML, and PDF —
returning a :class:`ReportArtifacts` summary.

Per ``docs/briefs/brief_reporting_reports_v1_0.md`` v1.0 + 4 mini-
directives R3-D1..D4 (GO Round 3 commit ``4381f9c``).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import pandas as pd

from trader_bot.backtest.output import serialize_result
from trader_bot.backtest.types import BacktestConfig, BacktestResult
from trader_bot.reporting.equity_curve import build_equity_curve
from trader_bot.reporting.html_report import render_html_report
from trader_bot.reporting.json_export import (
    serialize_equity_curve_csv,
    serialize_metrics_json,
    serialize_regimes_csv,
)
from trader_bot.reporting.metrics import (
    build_global_section,
    build_regime_sections,
    build_yearly_sections,
)
from trader_bot.reporting.pdf_report import render_pdf_report
from trader_bot.reporting.regimes import compute_market_regimes

ReportFormat = Literal["html", "pdf", "json"]
_ALLOWED_FORMATS: frozenset[str] = frozenset({"html", "pdf", "json"})


@dataclass(frozen=True, slots=True)
class ReportArtifacts:
    """Paths and counters for every artifact produced by
    :func:`generate_report`.

    Per brief §3.1. ``html_path`` / ``pdf_path`` are ``None`` when the
    matching format was not requested.
    """

    output_dir: Path
    # Core (from output.serialize_result, module 12).
    records_path: Path
    events_path: Path
    metadata_path: Path
    config_path: Path
    # Additional JSON / CSV (module 14).
    metrics_path: Path
    equity_curve_path: Path
    regimes_path: Path
    # HTML / PDF.
    html_path: Path | None
    pdf_path: Path | None
    # Counters.
    n_records: int
    n_events: int
    formats_produced: tuple[ReportFormat, ...]


def generate_report(
    result: BacktestResult,
    config: BacktestConfig,
    spy_history: pd.DataFrame,
    output_dir: Path,
    *,
    formats: list[ReportFormat] | None = None,
    rf_annual: float = 0.0,
    top_n_trades: int = 10,
    initial_capital_eur: float | None = None,
) -> ReportArtifacts:
    """Orchestrate the whole reporting pipeline (REPRT-Q1 lock).

    Steps (brief §6 REPRT-Q1) :

    1. :func:`serialize_result` produces ``records.jsonl`` /
       ``events.jsonl`` / ``metadata.json`` / ``config.yaml``.
    2. Module 13 builds metrics + regimes + equity curve.
    3. :func:`serialize_metrics_json`, :func:`serialize_equity_curve_csv`,
       :func:`serialize_regimes_csv` produce the 3 additional files.
    4. If ``"html"`` ∈ ``formats``: :func:`render_html_report`.
    5. If ``"pdf"`` ∈ ``formats``: :func:`render_pdf_report` (requires
       step 4 to have produced the HTML).
    6. Returns the aggregated :class:`ReportArtifacts`.

    Args:
        result: Output of ``run_backtest``.
        config: Config used to run the backtest.
        spy_history: SPY OHLC ``DataFrame`` indexed by date (caller
            responsibility — REPRT-Q2 lock, no internal fetch).
        output_dir: Target directory (auto-created — DR10).
        formats: Subset of ``{"html", "pdf", "json"}``. ``None`` means
            all three. Empty list raises ``ValueError`` (REPRT-Q10).
        rf_annual: Risk-free rate used in Sharpe annualisation.
        top_n_trades: Top / bottom N for the winners / losers tables.
        initial_capital_eur: Optional override for the capital basis
            (otherwise derived from the first trade's ``risk_budget_eur``
            scaled by ``portfolio`` config; safe default 10000.0).

    Raises:
        ValueError: If ``formats`` is empty or contains an invalid
            element (R3-D4 — two distinct runtime checks).
    """
    if formats is None:
        formats = ["html", "pdf", "json"]
    _validate_formats(formats)
    output_dir.mkdir(parents=True, exist_ok=True)

    # 1. Core 4 files via module 12.
    serial = serialize_result(result, config, output_dir)

    # 2. Module-13 derived analytics.
    capital_eur = initial_capital_eur if initial_capital_eur is not None else 10000.0
    regimes_series = compute_market_regimes(spy_history)
    global_sec = build_global_section(
        result.records, capital_eur=capital_eur, rf_annual=rf_annual,
    )
    yearly_secs = build_yearly_sections(
        result.records, capital_eur=capital_eur, rf_annual=rf_annual,
    )
    regime_secs = build_regime_sections(
        result.records, regimes_series, capital_eur=capital_eur,
        rf_annual=rf_annual,
    )
    equity_curve = build_equity_curve(
        result.records, initial_capital_eur=capital_eur,
        start_date=result.metadata.start_date,
        end_date=result.metadata.end_date,
    )

    # 3. Additional JSON / CSV.
    metrics_path = output_dir / "metrics.json"
    equity_csv_path = output_dir / "equity_curve.csv"
    regimes_csv_path = output_dir / "regimes.csv"
    serialize_metrics_json(global_sec, yearly_secs, regime_secs, metrics_path)
    serialize_equity_curve_csv(equity_curve, equity_csv_path)
    serialize_regimes_csv(regimes_series, regimes_csv_path)

    # 4 & 5. HTML + PDF.
    html_path: Path | None = None
    pdf_path: Path | None = None
    if "html" in formats or "pdf" in formats:
        html_path = output_dir / "report.html"
        render_html_report(
            result=result, config=config,
            sections={
                "global": (global_sec,),
                "yearly": yearly_secs,
                "regime": regime_secs,
            },
            equity_curve=equity_curve,
            output_path=html_path,
            top_n_trades=top_n_trades,
        )

    if "pdf" in formats:
        pdf_path = output_dir / "report.pdf"
        render_pdf_report(html_path=html_path, output_path=pdf_path)  # type: ignore[arg-type]

    # If only "pdf" requested without "html", we still need the HTML
    # rendered (above), but we may want to delete it on caller demand.
    # v1.0 lock: keep HTML on disk when "pdf" requested — single source.

    # If "html" was not in formats but we built it for PDF, surface the
    # path only if user explicitly asked for html. Otherwise discard.
    if "html" not in formats:
        html_path = None

    return ReportArtifacts(
        output_dir=output_dir,
        records_path=serial.records_path,
        events_path=serial.events_path,
        metadata_path=serial.metadata_path,
        config_path=serial.config_path,
        metrics_path=metrics_path,
        equity_curve_path=equity_csv_path,
        regimes_path=regimes_csv_path,
        html_path=html_path,
        pdf_path=pdf_path,
        n_records=serial.n_records,
        n_events=serial.n_events,
        formats_produced=tuple(formats),
    )


def _validate_formats(formats: list[ReportFormat]) -> None:
    """Two distinct checks per R3-D4 (empty list + invalid element)."""
    if len(formats) == 0:
        raise ValueError("formats must not be empty")
    invalid = [f for f in formats if f not in _ALLOWED_FORMATS]
    if invalid:
        raise ValueError(
            f"invalid format(s): {invalid!r}; allowed: {sorted(_ALLOWED_FORMATS)}",
        )


__all__ = [
    "ReportArtifacts",
    "ReportFormat",
    "generate_report",
]
