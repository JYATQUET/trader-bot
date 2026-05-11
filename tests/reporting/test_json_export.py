"""Unit tests for trader_bot.reporting.json_export.

Per brief_reporting_reports_v1_0.md §7.2 + REPRT-Q4..Q6.
"""

from __future__ import annotations

import csv
import json
import math
from datetime import date
from pathlib import Path

import pandas as pd

from tests.reporting._factories import make_executed_record
from trader_bot.reporting.equity_curve import build_equity_curve
from trader_bot.reporting.json_export import (
    _scalar_to_json,
    serialize_equity_curve_csv,
    serialize_metrics_json,
    serialize_regimes_csv,
)
from trader_bot.reporting.metrics import (
    build_global_section,
    build_regime_sections,
    build_yearly_sections,
)
from trader_bot.reporting.regimes import compute_market_regimes


class TestSerializeMetricsJson:
    def test_top_level_schema_keys(self, tmp_path: Path) -> None:
        recs = (make_executed_record(),)
        global_sec = build_global_section(recs, capital_eur=10000.0)
        yearly_secs = build_yearly_sections(recs, capital_eur=10000.0)
        # build a tiny SPY just to bucket; not necessary for this test.
        spy = pd.DataFrame(
            {"close": [400.0] * 5},
            index=pd.bdate_range("2024-01-02", periods=5, freq="B"),
        )
        regimes_series = compute_market_regimes(spy)
        regime_secs = build_regime_sections(
            recs, regimes_series, capital_eur=10000.0,
        )
        out = tmp_path / "metrics.json"
        serialize_metrics_json(global_sec, yearly_secs, regime_secs, out)
        data = json.loads(out.read_text(encoding="utf-8"))
        assert data["schema_version"] == "1.0"
        assert "global" in data
        assert "yearly" in data
        assert "regime" in data
        assert isinstance(data["yearly"], list)
        assert isinstance(data["regime"], list)

    def test_handles_nan_sharpe_as_null(self, tmp_path: Path) -> None:
        """DR2: single trade → NaN Sharpe → JSON null."""
        recs = (make_executed_record(),)  # Only 1 trade → Sharpe = NaN
        global_sec = build_global_section(recs, capital_eur=10000.0)
        out = tmp_path / "metrics.json"
        serialize_metrics_json(global_sec, (), (), out)
        data = json.loads(out.read_text(encoding="utf-8"))
        sharpe = data["global"]["metrics"]["sharpe_annualized"]
        assert sharpe is None  # NaN → null in JSON

    def test_yearly_year_extracted_when_name_is_int_str(
        self, tmp_path: Path,
    ) -> None:
        recs = (
            make_executed_record(
                trade_id="t1", signal_date=date(2024, 1, 5),
                entry_date=date(2024, 1, 10), exit_date=date(2024, 1, 15),
            ),
        )
        yearly_secs = build_yearly_sections(recs, capital_eur=10000.0)
        out = tmp_path / "metrics.json"
        serialize_metrics_json(
            build_global_section(recs, capital_eur=10000.0),
            yearly_secs, (), out,
        )
        data = json.loads(out.read_text(encoding="utf-8"))
        assert data["yearly"][0]["year"] == 2024

    def test_yearly_year_none_when_name_not_int(
        self, tmp_path: Path,
    ) -> None:
        """If somehow a section has a non-numeric name, year=None."""
        # We can't easily construct a non-numeric yearly section via the
        # public API, so build manually using a global section instead.
        recs = (make_executed_record(),)
        global_sec = build_global_section(recs, capital_eur=10000.0)
        # Pretend it's a yearly section by passing through serialize.
        out = tmp_path / "metrics.json"
        serialize_metrics_json(global_sec, (global_sec,), (), out)
        data = json.loads(out.read_text(encoding="utf-8"))
        # global_sec.name == "Global" → not int → year=None.
        assert data["yearly"][0]["year"] is None

    def test_regime_entries_carry_section_name(
        self, tmp_path: Path,
    ) -> None:
        recs = (make_executed_record(),)
        # Build long enough SPY to clear warm-up.
        idx = pd.bdate_range("2023-04-01", periods=300, freq="B")
        spy = pd.DataFrame({"close": [400.0 + i * 0.5 for i in range(300)]},
                            index=idx)
        regimes_series = compute_market_regimes(spy)
        regime_secs = build_regime_sections(
            recs, regimes_series, capital_eur=10000.0,
        )
        out = tmp_path / "metrics.json"
        serialize_metrics_json(
            build_global_section(recs, capital_eur=10000.0),
            (), regime_secs, out,
        )
        data = json.loads(out.read_text(encoding="utf-8"))
        for entry in data["regime"]:
            assert entry["regime"] in {"BULL", "BEAR", "UNKNOWN"}
            assert "section" in entry

    def test_creates_parent_dir(self, tmp_path: Path) -> None:
        """Output path's parent dir is auto-created."""
        recs = (make_executed_record(),)
        out = tmp_path / "nested" / "deep" / "metrics.json"
        serialize_metrics_json(
            build_global_section(recs, capital_eur=10000.0),
            (), (), out,
        )
        assert out.exists()


class TestSerializeEquityCurveCsv:
    def test_columns_exact_per_reprt_q5(self, tmp_path: Path) -> None:
        recs = (
            make_executed_record(
                exit_date=date(2024, 1, 5), pnl_eur=100.0,
            ),
        )
        ec = build_equity_curve(recs, initial_capital_eur=10000.0)
        out = tmp_path / "equity_curve.csv"
        serialize_equity_curve_csv(ec, out)
        with out.open(encoding="utf-8") as fh:
            reader = csv.reader(fh)
            header = next(reader)
        assert header == ["date", "capital_eur", "drawdown_pct"]

    def test_empty_curve_header_only(self, tmp_path: Path) -> None:
        from trader_bot.reporting.types import EquityCurve

        ec = EquityCurve(dates=(), capital_eur=(), drawdown_pct=())
        out = tmp_path / "equity_curve.csv"
        serialize_equity_curve_csv(ec, out)
        # Header line present; no further rows.
        lines = out.read_text(encoding="utf-8").splitlines()
        assert lines == ["date,capital_eur,drawdown_pct"]

    def test_iso_date_format(self, tmp_path: Path) -> None:
        recs = (
            make_executed_record(
                exit_date=date(2024, 3, 15), pnl_eur=100.0,
            ),
        )
        ec = build_equity_curve(recs, initial_capital_eur=10000.0)
        out = tmp_path / "equity_curve.csv"
        serialize_equity_curve_csv(ec, out)
        df = pd.read_csv(out)
        # ISO format YYYY-MM-DD parseable by pandas.
        parsed = pd.to_datetime(df["date"])
        assert parsed.notna().all()

    def test_roundtrip_via_pandas(self, tmp_path: Path) -> None:
        recs = (
            make_executed_record(
                trade_id="t1", exit_date=date(2024, 1, 5), pnl_eur=100.0,
            ),
            make_executed_record(
                trade_id="t2", exit_date=date(2024, 1, 10), pnl_eur=-30.0,
            ),
        )
        ec = build_equity_curve(recs, initial_capital_eur=10000.0)
        out = tmp_path / "equity_curve.csv"
        serialize_equity_curve_csv(ec, out)
        df = pd.read_csv(out)
        assert list(df.columns) == ["date", "capital_eur", "drawdown_pct"]
        assert len(df) == len(ec.dates)


class TestSerializeRegimesCsv:
    def test_columns_exact_per_reprt_q6(self, tmp_path: Path) -> None:
        idx = pd.date_range("2024-01-01", periods=5, freq="D")
        regimes = pd.Series(["BULL"] * 5, index=idx, dtype=object)
        out = tmp_path / "regimes.csv"
        serialize_regimes_csv(regimes, out)
        with out.open(encoding="utf-8") as fh:
            reader = csv.reader(fh)
            header = next(reader)
        assert header == ["date", "regime"]

    def test_empty_series_header_only(self, tmp_path: Path) -> None:
        regimes = pd.Series(dtype=object)
        out = tmp_path / "regimes.csv"
        serialize_regimes_csv(regimes, out)
        lines = out.read_text(encoding="utf-8").splitlines()
        assert lines == ["date,regime"]

    def test_coerces_non_canonical_to_unknown(self, tmp_path: Path) -> None:
        """Defensive: foreign regime values fall back to UNKNOWN."""
        idx = pd.date_range("2024-01-01", periods=3, freq="D")
        regimes = pd.Series(["BULL", "FOO", "BEAR"], index=idx, dtype=object)
        out = tmp_path / "regimes.csv"
        serialize_regimes_csv(regimes, out)
        df = pd.read_csv(out)
        assert df.loc[1, "regime"] == "UNKNOWN"


class TestScalarToJson:
    def test_scalar_primitives(self) -> None:
        assert _scalar_to_json(1) == 1
        assert _scalar_to_json(1.5) == 1.5
        assert _scalar_to_json("a") == "a"
        assert _scalar_to_json(None) is None
        assert _scalar_to_json(True) is True

    def test_nan_and_inf_become_null(self) -> None:
        assert _scalar_to_json(math.nan) is None
        assert _scalar_to_json(math.inf) is None
        assert _scalar_to_json(-math.inf) is None

    def test_date_becomes_iso_string(self) -> None:
        assert _scalar_to_json(date(2024, 1, 5)) == "2024-01-05"

    def test_dict_and_list_recurse(self) -> None:
        d = {"a": [1, 2.5, math.nan]}
        out = _scalar_to_json(d)
        assert out == {"a": [1, 2.5, None]}

    def test_unknown_falls_back_to_str(self) -> None:
        class Custom:
            def __str__(self) -> str:
                return "custom-repr"

        assert _scalar_to_json(Custom()) == "custom-repr"

    def test_datetime_becomes_iso_string(self) -> None:
        from datetime import datetime

        dt = datetime(2024, 5, 11, 14, 30, 0)
        out = _scalar_to_json(dt)
        assert isinstance(out, str)
        assert out.startswith("2024-05-11T14:30:00")

    def test_tuple_becomes_list(self) -> None:
        assert _scalar_to_json((1, 2, 3)) == [1, 2, 3]
