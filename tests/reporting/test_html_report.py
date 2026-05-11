"""Unit tests for trader_bot.reporting.html_report.

Per brief_reporting_reports_v1_0.md §7.2 + DR1/DR2/DR4/DR5/DR7/DR8/DR9.
"""

from __future__ import annotations

import time
from datetime import date
from pathlib import Path

import pandas as pd

from tests.reporting._factories import (
    make_cancelled_record,
    make_config,
    make_event,
    make_executed_record,
    make_result,
    make_spy_history,
)
from trader_bot.reporting.equity_curve import build_equity_curve
from trader_bot.reporting.html_report import render_html_report
from trader_bot.reporting.metrics import (
    build_global_section,
    build_regime_sections,
    build_yearly_sections,
)
from trader_bot.reporting.regimes import compute_market_regimes


def _build_artifacts(
    records: tuple,
    *,
    capital: float = 10000.0,
    with_spy: bool = True,
):
    config = make_config()
    result = make_result(records=records, events=(make_event(),) if records else ())
    spy = make_spy_history() if with_spy else pd.DataFrame()
    regimes_series = compute_market_regimes(spy)
    global_sec = build_global_section(records, capital_eur=capital)
    yearly_secs = build_yearly_sections(records, capital_eur=capital)
    regime_secs = build_regime_sections(records, regimes_series, capital_eur=capital)
    ec = build_equity_curve(
        records, initial_capital_eur=capital,
        start_date=result.metadata.start_date,
        end_date=result.metadata.end_date,
    )
    return config, result, ec, {
        "global": (global_sec,),
        "yearly": yearly_secs,
        "regime": regime_secs,
    }


class TestRenderHtmlReport:
    def test_produces_single_file(self, tmp_path: Path) -> None:
        recs = (make_executed_record(),)
        config, result, ec, sections = _build_artifacts(recs)
        out = tmp_path / "report.html"
        render_html_report(result, config, sections, ec, out)
        assert out.exists() and out.stat().st_size > 1000

    def test_html_has_kpi_header(self, tmp_path: Path) -> None:
        recs = (make_executed_record(),)
        config, result, ec, sections = _build_artifacts(recs)
        out = tmp_path / "report.html"
        render_html_report(result, config, sections, ec, out)
        html = out.read_text(encoding="utf-8")
        # Header text shows KPI labels.
        assert "Win rate" in html
        assert "Expectancy" in html
        assert "Sharpe" in html
        assert result.metadata.run_id in html

    def test_html_has_global_section_with_plotly_div(
        self, tmp_path: Path,
    ) -> None:
        recs = (make_executed_record(),)
        config, result, ec, sections = _build_artifacts(recs)
        out = tmp_path / "report.html"
        render_html_report(result, config, sections, ec, out)
        html = out.read_text(encoding="utf-8")
        # Plotly figures use <div class="plotly-graph-div" ...>.
        assert "plotly-graph-div" in html
        # Plotly CDN script.
        assert "cdn.plot.ly/plotly" in html

    def test_html_has_yearly_subsections(self, tmp_path: Path) -> None:
        recs = (
            make_executed_record(
                trade_id="t1", entry_date=date(2024, 1, 5),
                exit_date=date(2024, 1, 10),
            ),
            make_executed_record(
                trade_id="t2", entry_date=date(2023, 5, 5),
                exit_date=date(2023, 5, 10),
                signal_date=date(2023, 5, 1),
            ),
        )
        config, result, ec, sections = _build_artifacts(recs)
        out = tmp_path / "report.html"
        render_html_report(result, config, sections, ec, out)
        html = out.read_text(encoding="utf-8")
        # Section "Yearly breakdown" is present.
        assert "Yearly breakdown" in html
        assert "2024" in html or "2023" in html

    def test_html_has_regime_subsections(self, tmp_path: Path) -> None:
        recs = (make_executed_record(),)
        config, result, ec, sections = _build_artifacts(recs)
        out = tmp_path / "report.html"
        render_html_report(result, config, sections, ec, out)
        html = out.read_text(encoding="utf-8")
        assert "Market regime breakdown" in html

    def test_html_top_trades_table_respects_top_n(
        self, tmp_path: Path,
    ) -> None:
        recs = tuple(
            make_executed_record(
                trade_id=f"t{i}", pnl_r=float(i), pnl_eur=float(i * 50),
                exit_date=date(2024, 1, 5 + i),
            )
            for i in range(1, 8)
        )
        config, result, ec, sections = _build_artifacts(recs)
        out = tmp_path / "report.html"
        render_html_report(result, config, sections, ec, out, top_n_trades=3)
        html = out.read_text(encoding="utf-8")
        # Title shows "Top 3 winners / losers".
        assert "Top 3 winners" in html

    def test_html_full_table_renders_all_trades(self, tmp_path: Path) -> None:
        recs = tuple(
            make_executed_record(
                trade_id=f"t{i}", exit_date=date(2024, 1, 5 + i),
                pnl_eur=10.0,
            )
            for i in range(1, 6)
        )
        config, result, ec, sections = _build_artifacts(recs)
        out = tmp_path / "report.html"
        render_html_report(result, config, sections, ec, out)
        html = out.read_text(encoding="utf-8")
        assert 'id="trades-table"' in html
        for i in range(1, 6):
            assert f"t{i}" in html

    def test_dr1_no_executed_trades_displays_skip_message(
        self, tmp_path: Path,
    ) -> None:
        """DR1: all CANCELLED → Global section shows skip message."""
        recs = (
            make_cancelled_record(trade_id="c1"),
            make_cancelled_record(trade_id="c2"),
        )
        config, result, ec, sections = _build_artifacts(recs)
        out = tmp_path / "report.html"
        render_html_report(result, config, sections, ec, out)
        html = out.read_text(encoding="utf-8")
        assert "No executed trades" in html

    def test_dr2_nan_sharpe_displays_na(self, tmp_path: Path) -> None:
        """DR2: single trade → NaN Sharpe → 'N/A' shown."""
        recs = (make_executed_record(),)
        config, result, ec, sections = _build_artifacts(recs)
        out = tmp_path / "report.html"
        render_html_report(result, config, sections, ec, out)
        html = out.read_text(encoding="utf-8")
        # The Sharpe row in the metrics table should display N/A.
        assert "N/A" in html

    def test_dr8_negative_equity_renders_without_clipping(
        self, tmp_path: Path,
    ) -> None:
        """DR8: equity goes below zero → no exception, renders."""
        recs = (
            make_executed_record(
                trade_id="t1", exit_date=date(2024, 1, 5), pnl_eur=-12000.0,
            ),
        )
        config, result, ec, sections = _build_artifacts(recs)
        out = tmp_path / "report.html"
        render_html_report(result, config, sections, ec, out)
        # File created without exception.
        assert out.exists()

    def test_dr9_full_table_perf_under_5s_for_1000_trades(
        self, tmp_path: Path,
    ) -> None:
        """DR9: 1000-trade run renders in reasonable time."""
        import datetime as dt
        base = date(2024, 1, 2)
        recs = tuple(
            make_executed_record(
                trade_id=f"t{i}",
                signal_date=base + dt.timedelta(days=i),
                entry_date=base + dt.timedelta(days=i + 1),
                exit_date=base + dt.timedelta(days=i + 5),
                pnl_r=float(i % 5 - 2),
                pnl_eur=float((i % 5 - 2) * 10),
            )
            for i in range(1000)
        )
        config, result, ec, sections = _build_artifacts(recs)
        out = tmp_path / "report.html"
        t0 = time.monotonic()
        render_html_report(result, config, sections, ec, out)
        elapsed = time.monotonic() - t0
        assert elapsed < 5.0, f"render took {elapsed:.2f}s"
        # File generated and not empty.
        assert out.stat().st_size > 10000

    def test_dr7_delisted_annotation_in_top_trades(
        self, tmp_path: Path,
    ) -> None:
        """DR7: a delisted ticker shows the 'delisted' class in HTML."""
        recs = (
            make_executed_record(
                trade_id="d1", ticker="DEAD", pnl_r=2.0, pnl_eur=200.0,
                exit_reason="DELISTED",
            ),
        )
        config, result, ec, sections = _build_artifacts(recs)
        out = tmp_path / "report.html"
        render_html_report(result, config, sections, ec, out)
        html = out.read_text(encoding="utf-8")
        # The ticker cell should have the delisted CSS class.
        assert 'class="delisted"' in html or "class='delisted'" in html

    def test_empty_records_full_table_shows_empty_message(
        self, tmp_path: Path,
    ) -> None:
        """0 records → 'No trades in this backtest.' message."""
        config, result, ec, sections = _build_artifacts(())
        out = tmp_path / "report.html"
        render_html_report(result, config, sections, ec, out)
        html = out.read_text(encoding="utf-8")
        assert "No trades in this backtest" in html

    def test_empty_global_tuple_renders_with_skip_message(
        self, tmp_path: Path,
    ) -> None:
        """Caller passes sections['global']=() → no global section data
        but still produces an HTML file (g=None branch)."""
        config, result, ec, _ = _build_artifacts(())
        sections = {"global": (), "yearly": (), "regime": ()}
        out = tmp_path / "report.html"
        render_html_report(result, config, sections, ec, out)
        assert out.exists()

    def test_render_with_empty_equity_curve_handles_heatmap(
        self, tmp_path: Path,
    ) -> None:
        """Empty EquityCurve → heatmap shows 'no equity data' msg
        and report still renders."""
        from trader_bot.reporting.types import EquityCurve

        recs = (make_executed_record(),)
        config, result, _, sections = _build_artifacts(recs)
        # Override to empty.
        empty_ec = EquityCurve(dates=(), capital_eur=(), drawdown_pct=())
        # When equity curve is empty, n_executed > 0 still triggers
        # the visuals path → heatmap / scatter fall-back messages exercised.
        out = tmp_path / "report.html"
        render_html_report(result, config, sections, empty_ec, out)
        html = out.read_text(encoding="utf-8")
        assert "No equity data" in html
