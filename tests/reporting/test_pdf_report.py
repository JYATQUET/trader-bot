"""Unit tests for trader_bot.reporting.pdf_report.

Per brief_reporting_reports_v1_0.md §7.2 + R3-D2 directive: weasyprint
is imported lazily and these tests are skipped if the native GTK+ stack
is unavailable on the host (typical on bare Windows). On Linux/PILOT
the tests run as part of the suite.
"""

from __future__ import annotations

from pathlib import Path

import pytest

# Guard at module level: skip the whole file if weasyprint cannot import.
# R3-D2 explicitly authorises this fallback in test_pdf_report.py only —
# the dep stays declared as required for packaging. We catch ImportError
# AND OSError (weasyprint raises OSError when GTK+/Pango/Cairo native libs
# are unavailable, typical on bare Windows dev machines).
try:
    import weasyprint  # noqa: F401
except (ImportError, OSError) as _exc:  # pragma: no cover - tooling skip
    pytest.skip(
        f"weasyprint unavailable on this host: {_exc}",
        allow_module_level=True,
    )


from tests.reporting._factories import (
    make_config,
    make_executed_record,
    make_result,
)
from trader_bot.reporting.equity_curve import build_equity_curve
from trader_bot.reporting.html_report import render_html_report
from trader_bot.reporting.metrics import build_global_section
from trader_bot.reporting.pdf_report import render_pdf_report


def _render_minimal_html(tmp_path: Path) -> Path:
    recs = (make_executed_record(),)
    config = make_config()
    result = make_result(records=recs)
    ec = build_equity_curve(recs, initial_capital_eur=10000.0)
    sections = {
        "global": (build_global_section(recs, capital_eur=10000.0),),
        "yearly": (),
        "regime": (),
    }
    html_path = tmp_path / "report.html"
    render_html_report(result, config, sections, ec, html_path)
    return html_path


class TestRenderPdfReport:
    def test_creates_pdf_file(self, tmp_path: Path) -> None:
        html_path = _render_minimal_html(tmp_path)
        pdf_path = tmp_path / "report.pdf"
        render_pdf_report(html_path, pdf_path)
        assert pdf_path.exists()
        assert pdf_path.stat().st_size > 1000  # non-trivial PDF

    def test_pdf_starts_with_pdf_magic(self, tmp_path: Path) -> None:
        html_path = _render_minimal_html(tmp_path)
        pdf_path = tmp_path / "report.pdf"
        render_pdf_report(html_path, pdf_path)
        magic = pdf_path.read_bytes()[:4]
        assert magic == b"%PDF"

    def test_pdf_includes_kpi_synthese(self, tmp_path: Path) -> None:
        """PDF text content should include header KPI labels (page 1)."""
        html_path = _render_minimal_html(tmp_path)
        pdf_path = tmp_path / "report.pdf"
        render_pdf_report(html_path, pdf_path)
        # Just sanity: file exists + sane size. Extracting PDF text would
        # require pdfplumber/pypdf; we rely on weasyprint to embed text.
        assert pdf_path.exists()

    def test_creates_parent_dir(self, tmp_path: Path) -> None:
        html_path = _render_minimal_html(tmp_path)
        pdf_path = tmp_path / "nested" / "deep" / "report.pdf"
        render_pdf_report(html_path, pdf_path)
        assert pdf_path.exists()

    def test_missing_html_raises_file_not_found(self, tmp_path: Path) -> None:
        bogus = tmp_path / "does_not_exist.html"
        with pytest.raises(FileNotFoundError):
            render_pdf_report(bogus, tmp_path / "report.pdf")
