"""PDF report rendering — Phase 3b module 14.

Per ``brief_reporting_reports_v1_0.md`` §3.4 + design v1.0 §7.

Thin wrapper around :mod:`weasyprint` that converts the rendered
``report.html`` into a print-optimised ``report.pdf`` using the
``report_print.css`` stylesheet bundled with the package.

``weasyprint`` is imported lazily so that the rest of the package
remains importable on systems where the GTK+/Pango/Cairo native stack
is not available (e.g. bare Windows dev machines). On Linux/PILOT
production, ``apt install libpango-1.0-0 libcairo2`` is required.
"""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path


def render_pdf_report(
    html_path: Path,
    output_path: Path,
) -> None:
    """Convert ``html_path`` → ``output_path`` via weasyprint.

    The print CSS bundled under ``reporting/templates/report_print.css``
    is applied on top of the styles already embedded in the HTML.
    weasyprint resolves relative assets (Plotly/DataTables CDN) from
    ``html_path.parent``.

    Args:
        html_path: Path to the rendered ``report.html`` (must exist).
        output_path: Target ``.pdf`` path (parent dir auto-created).

    Raises:
        FileNotFoundError: If ``html_path`` does not exist.
        ImportError: If ``weasyprint`` fails to import (missing native
            libraries on Windows). The caller can catch this and skip
            PDF generation gracefully.
    """
    if not html_path.exists():
        raise FileNotFoundError(f"HTML report not found: {html_path}")

    # Lazy import — weasyprint requires GTK+ native libs that may not be
    # available on developer Windows machines. The dep is still declared
    # as required in pyproject.toml for packaging/Linux PILOT.
    from weasyprint import CSS, HTML  # noqa: PLC0415

    print_css_path = files("trader_bot.reporting").joinpath(
        "templates/report_print.css",
    )
    css = CSS(string=Path(str(print_css_path)).read_text(encoding="utf-8"))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    HTML(filename=str(html_path)).write_pdf(
        target=str(output_path), stylesheets=[css],
    )


__all__ = ["render_pdf_report"]
