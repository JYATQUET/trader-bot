"""Tests for ``scripts/audit_filter_a1.py`` (Phase 7 module 30).

Cover FA1-FA6 cas extrêmes + parser defensive + Plotly empty path :

* FA1 — Audit 10-year-window happy path with mocked OHLCV.
* FA2 — 3 output files created (Markdown + JSON + HTML).
* FA3 — Sub-conditions distribution per year + GSPC/IXIC breakdown.
* FA4 — Custom ``output_dir`` parameter respected.
* FA5 — Empty / inverted date range → ``ValueError``.
* FA6 — Network mocked (provider stub returns synthetic bars,
  no real ``yfinance`` call).

Network is intercepted by passing a custom ``YFinanceProvider``-like
mock to :func:`scripts.audit_filter_a1.audit_filter_a1` (``provider``
keyword argument). **Zero network in CI** — pattern Phase 1 yfinance.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
import scripts.audit_filter_a1 as audit_mod
from scripts.audit_filter_a1 import (
    WeeklyAuditRow,
    _aggregate_overall,
    _aggregate_per_year,
    _fridays_in_range,
    _synthetic_fresh_macro_report,
    _to_weekly,
    audit_filter_a1,
)


# ---------------------------------------------------------------------------
# Helpers.
# ---------------------------------------------------------------------------
def _synthesize_daily_bars(
    *,
    start: date,
    end: date,
    base_price: float = 4000.0,
    drift: float = 0.0002,
    vol: float = 0.005,
    seed: int = 42,
) -> pd.DataFrame:
    """Generate synthetic daily OHLCV bars (geometric Brownian-ish).

    Deterministic via ``seed``. Used by the mock provider so tests
    never touch the network.
    """
    rng = np.random.default_rng(seed)
    days = pd.date_range(start=start, end=end, freq="B")
    n = len(days)
    log_returns = rng.normal(loc=drift, scale=vol, size=n)
    close = base_price * np.exp(np.cumsum(log_returns))
    high = close * (1 + np.abs(rng.normal(0, vol / 2, n)))
    low = close * (1 - np.abs(rng.normal(0, vol / 2, n)))
    open_ = close * (1 + rng.normal(0, vol / 4, n))
    volume = rng.integers(1_000_000, 10_000_000, n)
    return pd.DataFrame(
        {
            "open": open_, "high": high, "low": low,
            "close": close, "volume": volume,
        },
        index=days,
    )


class _MockProvider:
    """Drop-in replacement for :class:`YFinanceProvider` (mock)."""

    def __init__(self) -> None:
        self.fetch_calls: list[tuple[str, date, date]] = []

    def fetch_ohlcv(
        self, ticker: str, start: date, end: date,
        frequency: str = "daily", *,
        use_cache: bool = True, refresh: bool = False,
    ) -> Any:
        self.fetch_calls.append((ticker, start, end))
        # Distinct baselines per index to keep sanity checks meaningful.
        baselines = {
            "^GSPC": 4000.0, "^IXIC": 14000.0, "^VIX": 18.0,
        }
        df = _synthesize_daily_bars(
            start=start, end=end,
            base_price=baselines.get(ticker, 100.0),
            seed=hash(ticker) % 10_000,
            vol=0.003 if ticker != "^VIX" else 0.04,
        )

        class _Bundle:
            raw = df
            adjusted = df

        return _Bundle()


# ---------------------------------------------------------------------------
# FA5 — Empty / inverted range guard.
# ---------------------------------------------------------------------------
class TestFA5DateRange:
    def test_fa5_inverted_range_raises(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError, match="must be on or after"):
            audit_filter_a1(
                start=date(2024, 1, 1), end=date(2023, 1, 1),
                output_dir=tmp_path / "out",
                provider=_MockProvider(),
            )


# ---------------------------------------------------------------------------
# FA1 — Happy path with mocked provider.
# ---------------------------------------------------------------------------
class TestFA1HappyPath:
    def test_fa1_audit_default_window_runs(self, tmp_path: Path) -> None:
        provider = _MockProvider()
        result = audit_filter_a1(
            start=date(2020, 1, 1), end=date(2022, 12, 31),
            output_dir=tmp_path / "out",
            provider=provider,
        )
        assert result["n_weeks"] > 100
        assert "overall" in result
        assert "per_year" in result
        # 3 indices fetched once (R3-D1 lock).
        fetched_tickers = {ticker for ticker, _, _ in provider.fetch_calls}
        assert fetched_tickers == {"^GSPC", "^IXIC", "^VIX"}

    def test_fa1_overall_pct_is_valid_range(self, tmp_path: Path) -> None:
        result = audit_filter_a1(
            start=date(2020, 1, 1), end=date(2021, 12, 31),
            output_dir=tmp_path / "out", provider=_MockProvider(),
        )
        overall = result["overall"]
        for key in (
            "a1_overall_pct", "a1_gspc_pct", "a1_ixic_pct",
            "a2_pct", "a4_pct", "filter_a_pct",
        ):
            assert 0.0 <= overall[key] <= 100.0, key


# ---------------------------------------------------------------------------
# FA2 — Output files created.
# ---------------------------------------------------------------------------
class TestFA2OutputFiles:
    def test_fa2_three_files_created(self, tmp_path: Path) -> None:
        out = tmp_path / "audit_out"
        audit_filter_a1(
            start=date(2020, 1, 1), end=date(2021, 6, 30),
            output_dir=out, provider=_MockProvider(),
        )
        assert (out / "audit_report.md").exists()
        assert (out / "audit_metrics.json").exists()
        assert (out / "audit_chart.html").exists()

    def test_markdown_has_global_distribution_section(
        self, tmp_path: Path,
    ) -> None:
        out = tmp_path / "audit_out"
        audit_filter_a1(
            start=date(2020, 1, 1), end=date(2020, 12, 31),
            output_dir=out, provider=_MockProvider(),
        )
        md = (out / "audit_report.md").read_text(encoding="utf-8")
        assert "Global distribution" in md
        assert "Per-year distribution" in md
        assert "FILTER A overall" in md

    def test_json_schema_version_1_0(self, tmp_path: Path) -> None:
        out = tmp_path / "audit_out"
        audit_filter_a1(
            start=date(2020, 1, 1), end=date(2020, 12, 31),
            output_dir=out, provider=_MockProvider(),
        )
        payload = json.loads(
            (out / "audit_metrics.json").read_text(encoding="utf-8"),
        )
        assert payload["schema_version"] == "1.0"
        assert payload["period"]["start"] == "2020-01-01"
        assert payload["period"]["end"] == "2020-12-31"
        assert "overall" in payload
        assert "per_year" in payload

    def test_plotly_chart_is_full_html(self, tmp_path: Path) -> None:
        out = tmp_path / "audit_out"
        audit_filter_a1(
            start=date(2020, 1, 1), end=date(2020, 12, 31),
            output_dir=out, provider=_MockProvider(),
        )
        html = (out / "audit_chart.html").read_text(encoding="utf-8")
        assert "<html" in html.lower()
        assert "plotly" in html.lower()


# ---------------------------------------------------------------------------
# FA3 — Sub-conditions distribution per year.
# ---------------------------------------------------------------------------
class TestFA3SubConditionsDistribution:
    def test_fa3_per_year_metrics_structure(self, tmp_path: Path) -> None:
        result = audit_filter_a1(
            start=date(2020, 1, 1), end=date(2022, 12, 31),
            output_dir=tmp_path / "out", provider=_MockProvider(),
        )
        per_year = result["per_year"]
        # At least 2020 + 2021 + 2022 should produce entries.
        assert 2020 in per_year
        for year_metrics in per_year.values():
            for key in (
                "n_weeks", "a1_overall_pct", "a1_gspc_pct",
                "a1_ixic_pct", "filter_a_pct",
            ):
                assert key in year_metrics

    def test_gspc_ixic_breakdown_present(self, tmp_path: Path) -> None:
        result = audit_filter_a1(
            start=date(2020, 1, 1), end=date(2021, 12, 31),
            output_dir=tmp_path / "out", provider=_MockProvider(),
        )
        overall = result["overall"]
        # A1 overall ≤ min(GSPC alone, IXIC alone) since it's the AND.
        assert overall["a1_overall_pct"] <= overall["a1_gspc_pct"] + 0.01
        assert overall["a1_overall_pct"] <= overall["a1_ixic_pct"] + 0.01


# ---------------------------------------------------------------------------
# FA4 — Custom output_dir respected.
# ---------------------------------------------------------------------------
class TestFA4CustomOutputDir:
    def test_fa4_custom_output_dir_used(self, tmp_path: Path) -> None:
        custom = tmp_path / "very" / "deep" / "place"
        result = audit_filter_a1(
            start=date(2020, 1, 1), end=date(2020, 12, 31),
            output_dir=custom, provider=_MockProvider(),
        )
        assert result["output_dir"] == custom
        assert custom.exists()
        assert (custom / "audit_report.md").exists()


# ---------------------------------------------------------------------------
# FA6 — Network mocked (no real provider call).
# ---------------------------------------------------------------------------
class TestFA6NetworkMocked:
    def test_fa6_mock_provider_used_no_real_fetch(
        self, tmp_path: Path,
    ) -> None:
        provider = _MockProvider()
        audit_filter_a1(
            start=date(2020, 1, 1), end=date(2020, 6, 30),
            output_dir=tmp_path / "out", provider=provider,
        )
        # Exactly 3 fetches — one per index.
        assert len(provider.fetch_calls) == 3
        # No HTTP exception, no network in CI.
        tickers = [ticker for ticker, _, _ in provider.fetch_calls]
        assert sorted(tickers) == ["^GSPC", "^IXIC", "^VIX"]


# ---------------------------------------------------------------------------
# Unit tests on helpers.
# ---------------------------------------------------------------------------
class TestHelpers:
    def test_synthetic_fresh_macro_report(self) -> None:
        report = _synthetic_fresh_macro_report()
        assert report.status == "FRESH"
        assert report.expires_at_imminent is False
        # ``message`` mentions the audit context.
        assert "audit" in report.message.lower()

    def test_fridays_in_range(self) -> None:
        fridays = _fridays_in_range(
            date(2024, 1, 1), date(2024, 1, 31),
        )
        # January 2024 has Fridays on 5, 12, 19, 26.
        assert len(fridays) == 4
        assert all(ts.dayofweek == 4 for ts in fridays)  # Friday.

    def test_to_weekly_aggregates_daily_to_friday(self) -> None:
        daily = _synthesize_daily_bars(
            start=date(2024, 1, 1), end=date(2024, 1, 31),
        )
        weekly = _to_weekly(daily)
        # Weekly bars end on Friday (W-FRI).
        assert all(ts.dayofweek == 4 for ts in weekly.index)
        # Each weekly bar's high >= close (sanity).
        assert (weekly["high"] >= weekly["close"]).all()

    def test_to_weekly_empty_input_returns_empty(self) -> None:
        empty = pd.DataFrame()
        out = _to_weekly(empty)
        assert out.empty

    def test_aggregate_per_year_empty(self) -> None:
        assert _aggregate_per_year([]) == {}

    def test_aggregate_overall_empty(self) -> None:
        overall = _aggregate_overall([])
        assert overall == {"n_weeks": 0}

    def test_aggregate_overall_with_rows(self) -> None:
        rows = [
            WeeklyAuditRow(
                ref_date=date(2024, 1, 5),
                a1_gspc=True, a1_ixic=True, a1_overall=True,
                a2=True, a3=True, a4=True,
                vix_close=15.0, filter_a_passed=True,
            ),
            WeeklyAuditRow(
                ref_date=date(2024, 1, 12),
                a1_gspc=True, a1_ixic=False, a1_overall=False,
                a2=False, a3=True, a4=True,
                vix_close=22.0, filter_a_passed=False,
            ),
        ]
        overall = _aggregate_overall(rows)
        assert overall["n_weeks"] == 2
        assert overall["a1_overall_pct"] == 50.0
        assert overall["a1_gspc_pct"] == 100.0
        assert overall["a1_ixic_pct"] == 50.0
        assert overall["a2_pct"] == 50.0
        assert overall["a3_pct"] == 100.0
        assert overall["a4_pct"] == 100.0
        assert overall["filter_a_pct"] == 50.0


# ---------------------------------------------------------------------------
# Empty-data fetch guard.
# ---------------------------------------------------------------------------
class TestEmptyDataFetch:
    def test_empty_fetch_raises_value_error(self, tmp_path: Path) -> None:
        class _EmptyProvider:
            def fetch_ohlcv(self, *args: Any, **kwargs: Any) -> Any:
                class _B:
                    raw = pd.DataFrame()
                    adjusted = pd.DataFrame()
                return _B()

        with pytest.raises(ValueError, match="returned no data"):
            audit_filter_a1(
                start=date(2020, 1, 1), end=date(2020, 12, 31),
                output_dir=tmp_path / "out",
                provider=_EmptyProvider(),
            )


# ---------------------------------------------------------------------------
# Plotly empty rows path.
# ---------------------------------------------------------------------------
class TestPlotlyEmpty:
    def test_render_plotly_empty_rows(self, tmp_path: Path) -> None:
        out = tmp_path / "empty.html"
        audit_mod._render_plotly(rows=[], output_path=out)
        assert out.exists()
        assert "No data" in out.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# CLI smoke.
# ---------------------------------------------------------------------------
class TestCLI:
    def test_main_with_mocked_provider(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    ) -> None:
        # Patch the default provider construction in the audit_filter_a1
        # function via the cache root pointing to tmp_path. The test
        # uses a deliberate window short enough to stay fast.
        provider = _MockProvider()

        def _fake_audit(**kwargs: Any) -> dict[str, Any]:
            kwargs.setdefault("provider", provider)
            kwargs.setdefault("output_dir", tmp_path / "cli_out")
            return audit_filter_a1(**kwargs)

        monkeypatch.setattr(audit_mod, "audit_filter_a1", _fake_audit)
        rc = audit_mod.main([
            "--start", "2024-01-01",
            "--end", "2024-06-30",
            "--output-dir", str(tmp_path / "cli_out"),
        ])
        assert rc == 0
        assert (tmp_path / "cli_out" / "audit_report.md").exists()
