"""Tests for ``scripts/audit_filters_bcd.py`` (Phase 8 module 32).

Cover BCD1-BCD8 cas extrêmes + helpers + edge cases :

* BCD1 — sweep distribution per sub-condition (aggregation correct).
* BCD2 — cache reuse via direct parquet read (PH8-D2 strict).
* BCD3 — suspect #1 identification (lowest pass rate).
* BCD4 — earnings stub bypass smoke test (BCD-Q7).
* BCD5 — 3 output files created (md + json + html).
* BCD6 — empty A-passing tuples → graceful no-op.
* BCD7 — custom output_dir respected.
* BCD8 — ticker without cache → skip with WARN log.

Cache is written by the test fixtures as tiny parquet files (no
yfinance, no network).
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import scripts.audit_filters_bcd as audit_mod
from scripts.audit_filters_bcd import (
    DistributionBuckets,
    TupleAuditRow,
    _aggregate,
    _bucket,
    _fridays_in_year,
    _read_parquet_cache,
    _select_tickers,
    _synthetic_fresh_macro_report,
    _to_weekly,
    audit_filters_bcd,
)


# ---------------------------------------------------------------------------
# Fixtures.
# ---------------------------------------------------------------------------
def _write_fake_parquet(
    cache_dir: Path,
    ticker: str,
    *,
    start: str = "2020-01-02",  # 4-year window — plenty of A1 warmup.
    end: str = "2024-12-31",
    base: float = 100.0,
    drift: float = 0.0005,
    vol: float = 0.01,
    seed: int = 0,
) -> Path:
    """Write a small daily-OHLCV parquet under ``cache_dir/daily/``."""
    target_dir = cache_dir / "daily"
    target_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed if seed else hash(ticker) % 10_000)
    days = pd.date_range(start=start, end=end, freq="B")
    n = len(days)
    log_ret = rng.normal(loc=drift, scale=vol, size=n)
    close = base * np.exp(np.cumsum(log_ret))
    high = close * (1 + np.abs(rng.normal(0, vol / 2, n)))
    low = close * (1 - np.abs(rng.normal(0, vol / 2, n)))
    open_ = close * (1 + rng.normal(0, vol / 4, n))
    volume = rng.integers(1_000_000, 10_000_000, n)
    df = pd.DataFrame(
        {
            "open": open_, "high": high, "low": low,
            "close": close, "volume": volume,
        },
        index=days,
    )
    path = target_dir / f"{ticker}.parquet"
    df.to_parquet(path)
    return path


@pytest.fixture()
def fake_cache(tmp_path: Path) -> Path:
    """Build a tiny parquet cache : 3 indices + 5 tickers.

    Indices are strongly bull-trending (high drift, low vol) so
    FILTER A passes most Fridays — exercises the audit happy path.
    """
    cache = tmp_path / "cache" / "ohlcv"
    # Bullish indices : high drift + low vol → A1/A2 pass often.
    _write_fake_parquet(
        cache, "^GSPC", base=4000.0, drift=0.001, vol=0.005, seed=1,
    )
    _write_fake_parquet(
        cache, "^IXIC", base=14000.0, drift=0.001, vol=0.005, seed=2,
    )
    # VIX low + tight clamp → A4 (< 25) consistently passes.
    # Negative drift counteracts the cumulative-vol creep over a
    # 5-year synthetic window so the close stays well below 25.
    _write_fake_parquet(
        cache, "^VIX", base=12.0, drift=-0.0001, vol=0.005, seed=3,
    )
    for ticker in ("AAPL", "MSFT", "GOOGL", "NVDA", "AMZN"):
        _write_fake_parquet(cache, ticker, base=200, drift=0.0008, vol=0.01)
    return cache


@pytest.fixture()
def fake_universe_yaml(tmp_path: Path) -> Path:
    """Write a single-source universe YAML pointing at the fixture tickers."""
    path = tmp_path / "universe_mini.yaml"
    import yaml
    path.write_text(yaml.safe_dump({
        "sp500": ["AAPL", "MSFT", "GOOGL", "NVDA", "AMZN"],
        "nasdaq100": [],
    }))
    return path


# ---------------------------------------------------------------------------
# Unit helpers.
# ---------------------------------------------------------------------------
class TestHelpers:
    def test_bucket_thresholds(self) -> None:
        assert _bucket(0.0) == "CRITICAL"
        assert _bucket(4.99) == "CRITICAL"
        assert _bucket(5.0) == "SUSPECT"
        assert _bucket(19.9) == "SUSPECT"
        assert _bucket(20.0) == "NORMAL"
        assert _bucket(49.9) == "NORMAL"
        assert _bucket(50.0) == "PASSING"
        assert _bucket(99.9) == "PASSING"

    def test_synthetic_fresh_macro_report(self) -> None:
        rep = _synthetic_fresh_macro_report()
        assert rep.status == "FRESH"
        assert rep.expires_at_imminent is False

    def test_to_weekly_empty(self) -> None:
        assert _to_weekly(pd.DataFrame()).empty

    def test_fridays_in_year(self) -> None:
        f24 = _fridays_in_year(2024)
        # 2024 has 52 Fridays.
        assert len(f24) == 52
        assert all(ts.dayofweek == 4 for ts in f24)


# ---------------------------------------------------------------------------
# Cache reuse — BCD2.
# ---------------------------------------------------------------------------
class TestBCD2CacheReuse:
    def test_bcd2_read_parquet_cache_hit(self, fake_cache: Path) -> None:
        df = _read_parquet_cache("AAPL", fake_cache)
        assert df is not None
        assert not df.empty
        assert {"open", "high", "low", "close", "volume"}.issubset(df.columns)

    def test_bcd2_read_parquet_cache_miss_returns_none(
        self, fake_cache: Path,
    ) -> None:
        df = _read_parquet_cache("UNKNOWN", fake_cache)
        assert df is None


# ---------------------------------------------------------------------------
# Aggregation — BCD1 + BCD3.
# ---------------------------------------------------------------------------
def _make_row(
    *, ticker: str = "AAA", ref_date: date | None = None,
    **overrides: bool,
) -> TupleAuditRow:
    row = TupleAuditRow(ticker=ticker, ref_date=ref_date or date(2024, 1, 5))
    for k, v in overrides.items():
        setattr(row, k, v)
    return row


class TestBCD1Aggregation:
    def test_bcd1_aggregate_empty(self) -> None:
        metrics = _aggregate([])
        assert metrics["overall"]["n_tuples"] == 0
        assert metrics["overall"]["n_c_eligible"] == 0
        # All buckets still rendered with 0/0 → division-by-zero safe via max(1).
        for entry in metrics["filter_b"]:
            assert entry["pct"] == 0.0

    def test_bcd1_aggregate_b_overall_count(self) -> None:
        rows = [
            _make_row(b1=True, b2=True, b3=True, b4=True, b_passed=True),
            _make_row(b1=False, b2=True, b3=True, b4=False, b_passed=False),
        ]
        metrics = _aggregate(rows)
        b_overall = next(
            b for b in metrics["filter_b"] if b["sub"] == "B_overall"
        )
        assert b_overall["pass_count"] == 1
        assert b_overall["pct"] == 50.0

    def test_bcd1_c_eligibility_denominator(self) -> None:
        rows = [
            _make_row(c_evaluable=True, c1=True, c_passed=True),
            _make_row(c_evaluable=True, c1=False, c_passed=False),
            _make_row(c_evaluable=False),
        ]
        metrics = _aggregate(rows)
        elig = metrics["c_eligibility"]
        assert elig["pass_count"] == 2
        assert elig["eval_count"] == 3
        # C sub-conditions use the 2-eligible denominator, not 3.
        c1 = next(c for c in metrics["filter_c"] if c["sub"] == "c1")
        assert c1["eval_count"] == 2
        assert c1["pct"] == 50.0


class TestBCD3SuspectRanking:
    def test_bcd3_suspect_first_lowest_pass_rate(self) -> None:
        # 4 rows : every B/C/D sub-condition gets a distinct pass-rate
        # to make ordering deterministic.
        rows = [
            _make_row(
                b1=True, b2=True, b3=True, b4=True,
                d1=True, d2=True, d3=False, d4=True, d5=True, d6=True,
                c_evaluable=True, c1=True, c2=True, c3=True, c4=True,
            ),
            _make_row(
                b1=True, b2=True, b3=True, b4=True,
                d1=True, d2=True, d3=False, d4=True, d5=True, d6=True,
                c_evaluable=True, c1=True, c2=True, c3=True, c4=True,
            ),
            _make_row(
                b1=True, b2=True, b3=True, b4=False,
                d1=True, d2=True, d3=False, d4=True, d5=True, d6=True,
                c_evaluable=True, c1=True, c2=True, c3=True, c4=True,
            ),
            _make_row(
                b1=True, b2=True, b3=True, b4=False,
                d1=True, d2=True, d3=False, d4=True, d5=True, d6=True,
                c_evaluable=True, c1=True, c2=True, c3=True, c4=True,
            ),
        ]
        metrics = _aggregate(rows)
        ranking = metrics["suspect_ranking"]
        # d3 has 0/4 = 0% (CRITICAL) ; b4 has 2/4 = 50% (PASSING).
        # d3 must be the most-restrictive sub.
        assert ranking[0]["sub"] == "d3"
        assert ranking[0]["pct"] == 0.0
        assert ranking[0]["bucket"] == "CRITICAL"
        # b4 ranks below d3 because 50% > 0%.
        idx_b4 = next(
            i for i, b in enumerate(ranking) if b["sub"] == "b4"
        )
        idx_d3 = next(
            i for i, b in enumerate(ranking) if b["sub"] == "d3"
        )
        assert idx_d3 < idx_b4


# ---------------------------------------------------------------------------
# End-to-end smoke — BCD5 / BCD7 / BCD8.
# ---------------------------------------------------------------------------
class TestEndToEnd:
    def test_bcd5_three_output_files_created(
        self, fake_cache: Path, fake_universe_yaml: Path, tmp_path: Path,
    ) -> None:
        out = tmp_path / "out"
        result = audit_filters_bcd(
            universe_yaml=fake_universe_yaml,
            max_tickers=5, year=2024,
            output_dir=out, cache_dir=fake_cache,
        )
        assert (out / "audit_report.md").exists()
        assert (out / "audit_metrics.json").exists()
        assert (out / "audit_chart.html").exists()
        # The earnings smoke + metrics blocks are returned.
        assert "metrics" in result
        assert "earnings_smoke" in result

    def test_bcd7_custom_output_dir(
        self, fake_cache: Path, fake_universe_yaml: Path, tmp_path: Path,
    ) -> None:
        out = tmp_path / "deep" / "place"
        result = audit_filters_bcd(
            universe_yaml=fake_universe_yaml,
            max_tickers=5, year=2024,
            output_dir=out, cache_dir=fake_cache,
        )
        assert result["output_dir"] == out
        assert (out / "audit_report.md").exists()

    def test_bcd8_ticker_without_cache_skipped(
        self, fake_cache: Path, tmp_path: Path,
    ) -> None:
        # Universe references a ticker we did NOT cache.
        import yaml
        univ = tmp_path / "universe_with_missing.yaml"
        univ.write_text(yaml.safe_dump({
            "sp500": ["AAPL", "NOT_CACHED"], "nasdaq100": [],
        }))
        result = audit_filters_bcd(
            universe_yaml=univ, max_tickers=10, year=2024,
            output_dir=tmp_path / "out", cache_dir=fake_cache,
        )
        # The 1 cached ticker (AAPL) is the only one swept ;
        # NOT_CACHED is logged as missing and skipped.
        assert result["n_tickers"] == 1

    def test_bcd4_earnings_smoke_returns_d2_true_with_stub(
        self, fake_cache: Path, fake_universe_yaml: Path, tmp_path: Path,
    ) -> None:
        result = audit_filters_bcd(
            universe_yaml=fake_universe_yaml,
            max_tickers=5, year=2024,
            output_dir=tmp_path / "out", cache_dir=fake_cache,
        )
        smoke = result["earnings_smoke"]
        # Synthetic GBM data is bullish enough on average for FILTER A
        # to pass at least once → smoke test runs to completion.
        if smoke.get("status") == "ok":
            # d2 must be True when the stub returns date(2099, 1, 1) ;
            # otherwise hypothesis C would be confirmed (we'd expect
            # the audit to surface this prominently).
            assert smoke["d2"] is True
            assert smoke["d2_details"]["next_earnings"] == "2099-01-01"
        else:
            # Edge case : the synthetic data fails A every Friday so
            # no smoke test ran. Status is documented either way.
            assert smoke["status"] in {
                "no_eligible_friday", "skipped", "error",
            }


# ---------------------------------------------------------------------------
# JSON schema sanity.
# ---------------------------------------------------------------------------
class TestJSONSchema:
    def test_json_schema_version_1_0(
        self, fake_cache: Path, fake_universe_yaml: Path, tmp_path: Path,
    ) -> None:
        out = tmp_path / "out"
        audit_filters_bcd(
            universe_yaml=fake_universe_yaml,
            max_tickers=5, year=2024,
            output_dir=out, cache_dir=fake_cache,
        )
        payload = json.loads(
            (out / "audit_metrics.json").read_text(encoding="utf-8"),
        )
        assert payload["schema_version"] == "1.0"
        assert payload["year"] == 2024
        assert "metrics" in payload
        assert "earnings_stub_smoke" in payload


# ---------------------------------------------------------------------------
# Markdown sections present.
# ---------------------------------------------------------------------------
class TestMarkdownSections:
    def test_md_has_three_sections(
        self, fake_cache: Path, fake_universe_yaml: Path, tmp_path: Path,
    ) -> None:
        out = tmp_path / "out"
        audit_filters_bcd(
            universe_yaml=fake_universe_yaml,
            max_tickers=5, year=2024,
            output_dir=out, cache_dir=fake_cache,
        )
        md = (out / "audit_report.md").read_text(encoding="utf-8")
        assert "Section 1 — FILTER B distribution" in md
        assert "Section 2 — FILTER D distribution" in md
        assert "Section 3 — FILTER C eligibility & distribution" in md
        assert "Suspect ranking" in md
        assert "Earnings stub bypass smoke test" in md


# ---------------------------------------------------------------------------
# Plotly rendering — Bucket D acceptable.
# ---------------------------------------------------------------------------
class TestPlotly:
    def test_plotly_empty_ranking(self, tmp_path: Path) -> None:
        out = tmp_path / "empty.html"
        audit_mod._render_plotly_bar(
            metrics={"suspect_ranking": []}, output_path=out,
        )
        assert out.exists()
        assert "No data" in out.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# Universe loader routing.
# ---------------------------------------------------------------------------
class TestUniverseLoader:
    def test_select_tickers_single_source(
        self, fake_universe_yaml: Path,
    ) -> None:
        tickers = _select_tickers(fake_universe_yaml, max_tickers=3)
        assert len(tickers) == 3

    def test_select_tickers_no_cap(self, fake_universe_yaml: Path) -> None:
        tickers = _select_tickers(fake_universe_yaml, max_tickers=0)
        # max_tickers <= 0 → no cap.
        assert len(tickers) == 5


# ---------------------------------------------------------------------------
# DistributionBuckets dataclass smoke.
# ---------------------------------------------------------------------------
class TestDistributionBuckets:
    def test_to_dict_round_trip(self) -> None:
        b = DistributionBuckets(
            sub="b4", pass_count=63, eval_count=5748,
            pct=1.1, bucket="CRITICAL",
        )
        d = b.to_dict()
        assert d == {
            "sub": "b4", "pass_count": 63, "eval_count": 5748,
            "pct": 1.1, "bucket": "CRITICAL",
        }


# ---------------------------------------------------------------------------
# A-passing identification — error path.
# ---------------------------------------------------------------------------
class TestIdentifyAPassingErrors:
    def test_missing_index_parquet_raises_file_not_found(
        self, tmp_path: Path,
    ) -> None:
        from scripts.audit_filters_bcd import _identify_a_passing_weeks

        from trader_bot.strategy.config import load_strategy_config

        empty_cache = tmp_path / "empty_cache"
        (empty_cache / "daily").mkdir(parents=True)
        cfg = load_strategy_config(
            Path("configs/strategy_shl_us_v1.1.yaml"),
        )
        with pytest.raises(FileNotFoundError, match="Missing index"):
            _identify_a_passing_weeks(
                cache_dir=empty_cache, year=2024, config=cfg,
            )


# ---------------------------------------------------------------------------
# Pivot detectors — defensive paths.
# ---------------------------------------------------------------------------
class TestPivotDetectorDefensive:
    def test_bullish_detector_returns_none_on_empty_input(self) -> None:
        from scripts.audit_filters_bcd import _bullish_pivot_detector

        from trader_bot.strategy.config import load_strategy_config

        config = load_strategy_config()
        detector = _bullish_pivot_detector(config)
        result = detector(pd.DataFrame())
        assert result is None

    def test_bearish_detector_returns_none_on_empty_input(self) -> None:
        from scripts.audit_filters_bcd import _bearish_pivot_detector

        from trader_bot.strategy.config import load_strategy_config

        config = load_strategy_config()
        detector = _bearish_pivot_detector(config)
        result = detector(pd.DataFrame())
        assert result is None


# ---------------------------------------------------------------------------
# CLI smoke — main() path.
# ---------------------------------------------------------------------------
class TestCLI:
    def test_main_invokes_audit_with_args(
        self,
        fake_cache: Path,
        fake_universe_yaml: Path,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        captured: dict[str, object] = {}

        def _fake_audit(**kwargs: object) -> dict[str, object]:
            captured.update(kwargs)
            return {
                "output_dir": kwargs.get("output_dir", tmp_path / "out"),
                "metrics": {
                    "overall": {
                        "n_tuples": 0, "n_c_eligible": 0,
                        "c_eligibility_pct": 0.0,
                    },
                },
                "earnings_smoke": {"status": "no_eligible_friday"},
                "n_tickers": 5,
                "n_tuples": 0,
            }

        monkeypatch.setattr(
            audit_mod, "audit_filters_bcd", _fake_audit,
        )
        rc = audit_mod.main([
            "--universe-yaml", str(fake_universe_yaml),
            "--max-tickers", "5",
            "--year", "2024",
            "--output-dir", str(tmp_path / "cli_out"),
            "--cache-dir", str(fake_cache),
        ])
        assert rc == 0
        assert captured["year"] == 2024
        assert captured["max_tickers"] == 5


# ---------------------------------------------------------------------------
# Earnings smoke helper — direct invocation with fake cache.
# ---------------------------------------------------------------------------
class TestEarningsSmokeHelper:
    def test_skipped_when_ticker_not_cached(
        self, fake_cache: Path, tmp_path: Path,
    ) -> None:
        from scripts.audit_filters_bcd import _earnings_stub_smoke_test

        from trader_bot.strategy.config import load_strategy_config

        cfg = load_strategy_config(
            Path("configs/strategy_shl_us_v1.1.yaml"),
        )
        result = _earnings_stub_smoke_test(
            ticker="DOES_NOT_EXIST",
            cache_dir=fake_cache,
            config=cfg,
            a_passing_weeks=[pd.Timestamp(2024, 1, 5)],
        )
        assert result["status"] == "skipped"

    def test_no_eligible_friday_when_empty_weeks(
        self, fake_cache: Path,
    ) -> None:
        from scripts.audit_filters_bcd import _earnings_stub_smoke_test

        from trader_bot.strategy.config import load_strategy_config

        cfg = load_strategy_config(
            Path("configs/strategy_shl_us_v1.1.yaml"),
        )
        result = _earnings_stub_smoke_test(
            ticker="AAPL",
            cache_dir=fake_cache,
            config=cfg,
            a_passing_weeks=[],  # empty.
        )
        assert result["status"] == "no_eligible_friday"
