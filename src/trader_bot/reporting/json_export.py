"""JSON / CSV additional exports — Phase 3b module 14.

Per ``brief_reporting_reports_v1_0.md`` §3.2 + REPRT-Q4..Q6.

Three pure I/O frontier functions that complement the 4 core files
produced by :func:`trader_bot.backtest.output.serialize_result`:

* :func:`serialize_metrics_json` — ``metrics.json`` with global/yearly/
  regime ReportSection tuple.
* :func:`serialize_equity_curve_csv` — ``equity_curve.csv``
  (``date,capital_eur,drawdown_pct``).
* :func:`serialize_regimes_csv` — ``regimes.csv`` (``date,regime``).
"""

from __future__ import annotations

import csv
import json
import math
from dataclasses import asdict, is_dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from trader_bot.reporting.types import EquityCurve, ReportSection


def _scalar_to_json(value: Any) -> Any:
    """Coerce a scalar/dataclass/dict/list to a JSON-native value.

    Mirror of ``backtest.output._scalar_to_json`` (DEC-013) — kept
    private to each module to preserve encapsulation per Round 3
    directive R3-D1 (no cross-module private import).
    """
    if value is None or isinstance(value, bool | int | str):
        return value
    if isinstance(value, float):
        # NaN / inf must be serialised as null for strict JSON compliance.
        if math.isnan(value) or math.isinf(value):
            return None
        return value
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if is_dataclass(value) and not isinstance(value, type):
        return {k: _scalar_to_json(v) for k, v in asdict(value).items()}
    if isinstance(value, dict):
        return {str(k): _scalar_to_json(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_scalar_to_json(v) for v in value]
    # Enum / pydantic / unknown — fall back to ``str``.
    return str(value)


def serialize_metrics_json(
    global_section: ReportSection,
    yearly_sections: tuple[ReportSection, ...],
    regime_sections: tuple[ReportSection, ...],
    output_path: Path,
) -> None:
    """Serialise sections to ``metrics.json`` per REPRT-Q4 schema.

    Top-level structure (locked v1.0)::

        {
          "schema_version": "1.0",
          "global": {<ReportSection>},
          "yearly": [{"year": <int>, "section": {<ReportSection>}}, ...],
          "regime": [{"regime": <str>, "section": {<ReportSection>}}, ...]
        }

    NaN ``sharpe_annualized`` (DR2) is serialised as JSON ``null``.

    Args:
        global_section: Single global :class:`ReportSection`.
        yearly_sections: Tuple of yearly sections (one per year).
        regime_sections: Tuple of regime sections (BULL / BEAR /
            UNKNOWN — only those with at least one trade).
        output_path: Target path for the JSON file (parent dir must
            exist).
    """
    yearly_payload = [
        {
            "year": _extract_year(sec),
            "section": _scalar_to_json(sec),
        }
        for sec in yearly_sections
    ]
    regime_payload = [
        {
            "regime": sec.name,
            "section": _scalar_to_json(sec),
        }
        for sec in regime_sections
    ]
    payload = {
        "schema_version": "1.0",
        "global": _scalar_to_json(global_section),
        "yearly": yearly_payload,
        "regime": regime_payload,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)


def _extract_year(section: ReportSection) -> int | None:
    """Try to interpret ``section.name`` as a year (e.g. ``"2024"``)."""
    try:
        return int(section.name)
    except (ValueError, TypeError):
        return None


def serialize_equity_curve_csv(
    equity_curve: EquityCurve,
    output_path: Path,
) -> None:
    """Write ``equity_curve.csv`` per REPRT-Q5 (3 columns).

    Columns: ``date,capital_eur,drawdown_pct``. Dates ISO ``YYYY-MM-DD``.
    Empty curve → header-only file.

    Args:
        equity_curve: :class:`EquityCurve` (tuples).
        output_path: Target path (parent dir must exist).
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["date", "capital_eur", "drawdown_pct"])
        for d, cap, dd in zip(
            equity_curve.dates,
            equity_curve.capital_eur,
            equity_curve.drawdown_pct,
            strict=True,
        ):
            writer.writerow([d.isoformat(), f"{cap:.6f}", f"{dd:.6f}"])


def serialize_regimes_csv(
    regimes: pd.Series,
    output_path: Path,
) -> None:
    """Write ``regimes.csv`` per REPRT-Q6 (2 columns).

    Columns: ``date,regime`` (BULL/BEAR/UNKNOWN). Empty Series → header-only
    file. Non-canonical values are coerced to ``UNKNOWN`` (defensive).

    Args:
        regimes: Output of
            :func:`trader_bot.reporting.regimes.compute_market_regimes`.
        output_path: Target path (parent dir must exist).
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["date", "regime"])
        for ts, value in regimes.items():
            iso = pd.Timestamp(ts).date().isoformat()
            label = value if value in ("BULL", "BEAR", "UNKNOWN") else "UNKNOWN"
            writer.writerow([iso, label])


__all__ = [
    "serialize_equity_curve_csv",
    "serialize_metrics_json",
    "serialize_regimes_csv",
]
