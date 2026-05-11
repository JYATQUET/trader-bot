"""Integration tests for trader_bot.reporting.generate_report.

Per brief_reporting_reports_v1_0.md §7.2 + REPRT-Q1 / Q10 + R3-D4.

These tests orchestrate the whole pipeline (serialize_result + module 13
analytics + JSON/CSV exports + HTML). PDF generation is exercised via
``test_pdf_report.py`` only and is skipped here on hosts where weasyprint
cannot load its native libraries.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from tests.reporting._factories import (
    make_cancelled_record,
    make_config,
    make_event,
    make_executed_record,
    make_result,
    make_spy_history,
)
from trader_bot.reporting import (
    ReportArtifacts,
    generate_report,
)


def _weasyprint_available() -> bool:
    try:
        import weasyprint  # noqa: F401

        return True
    except (ImportError, OSError):
        return False


# ---------------------------------------------------------------------------
# Format validation (R3-D4 — two distinct tests).
# ---------------------------------------------------------------------------
class TestFormatValidation:
    def test_empty_formats_raises_value_error(self, tmp_path: Path) -> None:
        """REPRT-Q10 / R3-D4: empty formats list → ValueError."""
        recs = (make_executed_record(),)
        with pytest.raises(ValueError, match="must not be empty"):
            generate_report(
                make_result(records=recs),
                make_config(),
                make_spy_history(),
                tmp_path / "out",
                formats=[],
            )

    def test_invalid_format_raises_value_error(self, tmp_path: Path) -> None:
        """R3-D4: invalid string in formats → ValueError."""
        recs = (make_executed_record(),)
        with pytest.raises(ValueError, match="invalid format"):
            generate_report(
                make_result(records=recs),
                make_config(),
                make_spy_history(),
                tmp_path / "out",
                formats=["html", "xml"],  # type: ignore[list-item]
            )


# ---------------------------------------------------------------------------
# Artifact production / DR10.
# ---------------------------------------------------------------------------
class TestGenerateReportArtifacts:
    def test_produces_all_artifacts_json_format(self, tmp_path: Path) -> None:
        """JSON-only run: 4 core files + 3 additional = 7, no html/pdf."""
        recs = (make_executed_record(),)
        artifacts = generate_report(
            make_result(records=recs, events=(make_event(),)),
            make_config(),
            make_spy_history(),
            tmp_path / "out",
            formats=["json"],
        )
        assert isinstance(artifacts, ReportArtifacts)
        # Core 4.
        assert artifacts.records_path.exists()
        assert artifacts.events_path.exists()
        assert artifacts.metadata_path.exists()
        assert artifacts.config_path.exists()
        # Additional 3.
        assert artifacts.metrics_path.exists()
        assert artifacts.equity_curve_path.exists()
        assert artifacts.regimes_path.exists()
        # No HTML / PDF.
        assert artifacts.html_path is None
        assert artifacts.pdf_path is None
        assert artifacts.formats_produced == ("json",)

    def test_html_only_returns_no_pdf_path(self, tmp_path: Path) -> None:
        recs = (make_executed_record(),)
        artifacts = generate_report(
            make_result(records=recs, events=(make_event(),)),
            make_config(),
            make_spy_history(),
            tmp_path / "out",
            formats=["html", "json"],
        )
        assert artifacts.html_path is not None
        assert artifacts.html_path.exists()
        assert artifacts.pdf_path is None

    def test_dr10_output_dir_created_automatically(
        self, tmp_path: Path,
    ) -> None:
        recs = (make_executed_record(),)
        target = tmp_path / "nested" / "deep" / "report-dir"
        assert not target.exists()
        artifacts = generate_report(
            make_result(records=recs, events=(make_event(),)),
            make_config(),
            make_spy_history(),
            target,
            formats=["json"],
        )
        assert target.is_dir()
        assert artifacts.output_dir == target

    def test_orchestrates_serialize_result_n_records_consistent(
        self, tmp_path: Path,
    ) -> None:
        """REPRT-Q1: generate_report calls serialize_result; the
        returned n_records matches input + records.jsonl line count."""
        recs = (
            make_executed_record(trade_id="t1"),
            make_executed_record(
                trade_id="t2", exit_date=date(2024, 2, 10),
            ),
            make_cancelled_record(trade_id="c1"),
        )
        artifacts = generate_report(
            make_result(records=recs, events=(make_event(),)),
            make_config(),
            make_spy_history(),
            tmp_path / "out",
            formats=["json"],
        )
        assert artifacts.n_records == 3
        # records.jsonl line count matches.
        lines = artifacts.records_path.read_text(
            encoding="utf-8",
        ).splitlines()
        assert len(lines) == 3

    def test_consistency_run_id_in_metadata_and_html(
        self, tmp_path: Path,
    ) -> None:
        recs = (make_executed_record(),)
        artifacts = generate_report(
            make_result(records=recs, events=(make_event(),)),
            make_config(),
            make_spy_history(),
            tmp_path / "out",
            formats=["html", "json"],
        )
        metadata = json.loads(
            artifacts.metadata_path.read_text(encoding="utf-8"),
        )
        run_id = metadata["run_id"]
        html = artifacts.html_path.read_text(encoding="utf-8")  # type: ignore[union-attr]
        assert run_id in html

    @pytest.mark.skipif(
        not _weasyprint_available(),
        reason="weasyprint unavailable on this host (GTK+ stack missing)",
    )
    def test_pdf_format_produces_pdf_when_available(
        self, tmp_path: Path,
    ) -> None:
        recs = (make_executed_record(),)
        artifacts = generate_report(
            make_result(records=recs, events=(make_event(),)),
            make_config(),
            make_spy_history(),
            tmp_path / "out",
            formats=["pdf", "json"],
        )
        assert artifacts.pdf_path is not None
        assert artifacts.pdf_path.exists()

    def test_default_formats_is_all_three(self, tmp_path: Path) -> None:
        """Default formats=None → ["html", "pdf", "json"]. On Windows
        without weasyprint, default would crash on PDF — so we only
        check via formats_produced when weasyprint is missing by
        passing it explicitly."""
        recs = (make_executed_record(),)
        # Skip PDF on Windows by passing explicit formats; the default
        # behaviour is exercised on Linux/PILOT.
        if _weasyprint_available():
            artifacts = generate_report(
                make_result(records=recs, events=(make_event(),)),
                make_config(),
                make_spy_history(),
                tmp_path / "out",
            )
            assert artifacts.formats_produced == ("html", "pdf", "json")
        else:
            artifacts = generate_report(
                make_result(records=recs, events=(make_event(),)),
                make_config(),
                make_spy_history(),
                tmp_path / "out",
                formats=["html", "json"],
            )
            assert "html" in artifacts.formats_produced
            assert "json" in artifacts.formats_produced

    def test_initial_capital_eur_override_propagates(
        self, tmp_path: Path,
    ) -> None:
        recs = (make_executed_record(),)
        artifacts = generate_report(
            make_result(records=recs, events=(make_event(),)),
            make_config(),
            make_spy_history(),
            tmp_path / "out",
            formats=["json"],
            initial_capital_eur=50000.0,
        )
        # The equity_curve.csv first capital_eur should reflect override.
        first_line = artifacts.equity_curve_path.read_text(
            encoding="utf-8",
        ).splitlines()[1]
        # 50000 starting + 75 trade pnl_eur = 50075 (or 50075.0).
        assert "50075" in first_line or "50000" in first_line
