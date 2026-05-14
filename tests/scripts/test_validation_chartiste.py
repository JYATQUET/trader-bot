"""Tests for ``scripts/validation_chartiste.py`` (Phase 9 module 33).

Cover VC1-VC5 cas extrêmes + helpers + edge cases :

* VC1 — single-ticker fetch + parse OHLCV → DataFrame valid.
* VC2 — sweep distribution per sub-condition (pass-rates dict valid).
* VC3 — trade signal detection round-trip on synthetic strong setup.
* VC4 — empty data range / no fetch → graceful raise.
* VC5 — three output artefacts created (markdown + json + html).

Cache is written by the test fixtures as tiny parquet files (no
yfinance, no network — pattern hérité module 32).
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import scripts.validation_chartiste as vc_mod
from scripts.validation_chartiste import (
    ADOCIA_ANNOTATIONS,
    WeekRow,
    _b,
    _diagnose_suspect,
    _ensure_cached_range,
    _focus_weeks,
    _fridays_between,
    validate_chartiste,
)


# ---------------------------------------------------------------------------
# Fixtures.
# ---------------------------------------------------------------------------
def _write_fake_parquet(
    cache_dir: Path,
    ticker: str,
    *,
    start: str = "2013-01-02",
    end: str = "2014-12-31",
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
    df.index.name = "date"
    path = target_dir / f"{ticker}.parquet"
    df.to_parquet(path)
    return path


@pytest.fixture()
def fake_cache(tmp_path: Path) -> Path:
    """Build a tiny parquet cache : 3 indices + 1 single ticker.

    Bullish indices (high drift, low vol) → FILTER A passes ; VIX
    clamped low → A4 < 25. Ticker base trending modest.
    """
    cache = tmp_path / "cache" / "ohlcv"
    _write_fake_parquet(
        cache, "^GSPC", base=4000.0, drift=0.001, vol=0.005, seed=1,
    )
    _write_fake_parquet(
        cache, "^IXIC", base=14000.0, drift=0.001, vol=0.005, seed=2,
    )
    _write_fake_parquet(
        cache, "^VIX", base=12.0, drift=-0.0001, vol=0.005, seed=3,
    )
    _write_fake_parquet(cache, "ADOC.PA", base=10.0, drift=0.001, vol=0.01)
    return cache


# ---------------------------------------------------------------------------
# Unit helpers — small surface coverage.
# ---------------------------------------------------------------------------
class TestHelpers:
    def test_b_true_false(self) -> None:
        assert _b(True) == "✓"
        assert _b(False) == "·"

    def test_fridays_between_basic(self) -> None:
        out = _fridays_between(date(2014, 1, 1), date(2014, 1, 31))
        # January 2014 has 5 Fridays (3, 10, 17, 24, 31).
        assert len(out) == 5
        assert all(ts.dayofweek == 4 for ts in out)

    def test_fridays_between_empty_range(self) -> None:
        out = _fridays_between(date(2014, 1, 6), date(2014, 1, 8))
        # Mon-Wed → no Friday.
        assert out == []

    def test_adocia_annotations_dates(self) -> None:
        assert "Point 3 (breakout candle volume 2000k+)" in ADOCIA_ANNOTATIONS
        assert ADOCIA_ANNOTATIONS[
            "Point 3 (breakout candle volume 2000k+)"
        ] == date(2014, 9, 26)


# ---------------------------------------------------------------------------
# Diagnosis — VC1 helper coverage.
# ---------------------------------------------------------------------------
class TestDiagnoseSuspect:
    def test_diagnose_empty(self) -> None:
        out = _diagnose_suspect([])
        assert out["suspect"] is None
        assert set(out["pass_rates"]) == {
            "b1", "b2", "b3", "b4",
            "d1", "d2", "d3", "d4", "d5", "d6",
            "c1", "c2", "c3", "c4",
        }
        assert all(v is None for v in out["pass_rates"].values())

    def test_diagnose_excludes_non_a_rows(self) -> None:
        rows = [
            WeekRow(friday=date(2014, 1, 3), a_passed=False, b1=True),
            WeekRow(friday=date(2014, 1, 10), a_passed=True, b1=True),
        ]
        out = _diagnose_suspect(rows)
        # b1 = 1/1 since only one A-passing row counts.
        assert out["pass_rates"]["b1"] == 100.0

    def test_diagnose_picks_lowest_pass_rate(self) -> None:
        rows = [
            WeekRow(
                friday=date(2014, 1, 3), a_passed=True,
                b1=True, b2=False, b3=True, b4=True,
                d1=True, d2=True, d3=True, d4=True, d5=True, d6=True,
                c_evaluable=True,
                c1=True, c2=True, c3=True, c4=True,
            ),
            WeekRow(
                friday=date(2014, 1, 10), a_passed=True,
                b1=True, b2=False, b3=True, b4=True,
                d1=True, d2=True, d3=True, d4=True, d5=True, d6=True,
                c_evaluable=True,
                c1=True, c2=True, c3=True, c4=True,
            ),
        ]
        out = _diagnose_suspect(rows)
        # b2 = 0/2 → lowest.
        assert out["suspect"] == {"sub": "b2", "pass_rate_pct": 0.0}

    def test_diagnose_c_eligible_denominator(self) -> None:
        rows = [
            WeekRow(
                friday=date(2014, 1, 3), a_passed=True,
                c_evaluable=True, c1=True,
            ),
            WeekRow(
                friday=date(2014, 1, 10), a_passed=True,
                c_evaluable=False,  # not counted in C denom.
            ),
        ]
        out = _diagnose_suspect(rows)
        # c1 = 1/1 (only one eligible row).
        assert out["pass_rates"]["c1"] == 100.0


# ---------------------------------------------------------------------------
# Focus weeks — markdown rendering selection.
# ---------------------------------------------------------------------------
class TestFocusWeeks:
    def test_focus_includes_radius_around_annotations(self) -> None:
        rows = [
            WeekRow(friday=date(2014, 1, 3)),       # far away.
            WeekRow(friday=date(2014, 9, 5)),       # within 5 weeks of Sept 12.
            WeekRow(friday=date(2014, 9, 26)),      # = Point 3.
            WeekRow(friday=date(2014, 12, 19)),     # far away.
        ]
        annotations = {
            "Point 2": date(2014, 9, 12),
            "Point 3": date(2014, 9, 26),
        }
        focus = _focus_weeks(rows, annotations, radius_weeks=5)
        fridays = {r.friday for r in focus}
        assert date(2014, 9, 5) in fridays
        assert date(2014, 9, 26) in fridays
        assert date(2014, 1, 3) not in fridays
        assert date(2014, 12, 19) not in fridays

    def test_focus_always_includes_signal_weeks(self) -> None:
        rows = [
            WeekRow(friday=date(2013, 6, 7), signal_emitted=True),  # far from annot.
            WeekRow(friday=date(2014, 6, 6)),
        ]
        focus = _focus_weeks(
            rows, {"P1": date(2014, 9, 26)}, radius_weeks=2,
        )
        assert any(r.signal_emitted for r in focus)

    def test_focus_empty(self) -> None:
        assert _focus_weeks([], {"P": date(2014, 1, 1)}) == []


# ---------------------------------------------------------------------------
# Cache helper — VC1 + VC4.
# ---------------------------------------------------------------------------
class TestEnsureCachedRange:
    def test_vc1_cache_hit_full_range(self, fake_cache: Path) -> None:
        df = _ensure_cached_range(
            ticker="ADOC.PA", start=date(2013, 1, 2), end=date(2014, 12, 31),
            cache_dir=fake_cache, fetch_if_missing=False,
        )
        assert not df.empty
        assert {"open", "high", "low", "close", "volume"}.issubset(df.columns)

    def test_vc4_missing_no_fetch_raises(self, fake_cache: Path) -> None:
        with pytest.raises(FileNotFoundError, match="not cached"):
            _ensure_cached_range(
                ticker="UNKNOWN.PA",
                start=date(2013, 1, 1), end=date(2014, 12, 31),
                cache_dir=fake_cache, fetch_if_missing=False,
            )

    def test_vc4_partial_cache_no_fetch_returns_cached(
        self, fake_cache: Path,
    ) -> None:
        # Request wider range than cache → falls back to cached frame
        # because fetch_if_missing is False.
        df = _ensure_cached_range(
            ticker="ADOC.PA",
            start=date(2010, 1, 1), end=date(2014, 12, 31),
            cache_dir=fake_cache, fetch_if_missing=False,
        )
        assert not df.empty
        # Cache doesn't cover 2010 — but we return what we have.
        assert df.index.min().date() >= date(2013, 1, 1)


# ---------------------------------------------------------------------------
# End-to-end run — VC2 / VC5.
# ---------------------------------------------------------------------------
class TestValidateChartiste:
    def test_vc5_three_artefacts_created(
        self, fake_cache: Path, tmp_path: Path,
    ) -> None:
        out_dir = tmp_path / "out_validation"
        result = validate_chartiste(
            ticker="ADOC.PA",
            start=date(2013, 6, 1), end=date(2014, 6, 1),
            output_dir=out_dir, cache_dir=fake_cache,
            fetch_if_missing=False,
            annotations={"Mid-window": date(2014, 1, 17)},
        )
        assert (out_dir / "validation_report.md").exists()
        assert (out_dir / "validation_metrics.json").exists()
        assert (out_dir / "validation_chart.html").exists()
        # Report and JSON consistent.
        payload = json.loads(
            (out_dir / "validation_metrics.json").read_text(encoding="utf-8"),
        )
        assert payload["ticker"] == "ADOC.PA"
        assert payload["verdict"] in {"DETECTED", "NOT_DETECTED"}
        assert payload["n_weeks"] == result["n_weeks"]
        assert payload["n_signals"] == result["n_signals"]

    def test_vc2_pass_rates_dict_complete(
        self, fake_cache: Path, tmp_path: Path,
    ) -> None:
        result = validate_chartiste(
            ticker="ADOC.PA",
            start=date(2013, 6, 1), end=date(2014, 6, 1),
            output_dir=tmp_path / "out_v2", cache_dir=fake_cache,
            fetch_if_missing=False,
            annotations={"Mid": date(2014, 1, 17)},
        )
        rates = result["diagnosis"]["pass_rates"]
        assert set(rates) == {
            "b1", "b2", "b3", "b4",
            "d1", "d2", "d3", "d4", "d5", "d6",
            "c1", "c2", "c3", "c4",
        }

    def test_vc3_signal_detection_round_trip(
        self, fake_cache: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Force a synthetic signal by patching _evaluate_week to emit one.

        Verifies the full pipeline (output rendering + verdict) handles a
        DETECTED case correctly.
        """
        real_eval = vc_mod._evaluate_week

        def _fake_eval(*args: object, **kwargs: object) -> WeekRow:
            row = real_eval(*args, **kwargs)
            # Pin a single signal on a deterministic date.
            if row.friday == date(2014, 1, 17):
                row.a_passed = True
                row.b_passed = True
                row.c_passed = True
                row.d_passed = True
                row.b_pivot_present = True
                row.c_evaluable = True
                row.signal_emitted = True
                row.entry_ref = 12.5
                row.stop_loss = 11.0
                row.target_1r = 14.0
                row.target_2r = 15.5
            return row

        monkeypatch.setattr(vc_mod, "_evaluate_week", _fake_eval)
        out_dir = tmp_path / "out_v3"
        result = validate_chartiste(
            ticker="ADOC.PA",
            start=date(2013, 6, 1), end=date(2014, 6, 1),
            output_dir=out_dir, cache_dir=fake_cache,
            fetch_if_missing=False,
            annotations={"Mid": date(2014, 1, 17)},
        )
        assert result["verdict"] == "DETECTED"
        assert result["n_signals"] == 1
        report_md = (out_dir / "validation_report.md").read_text(
            encoding="utf-8",
        )
        assert "✅ DETECTED" in report_md
        assert "12.50" in report_md  # entry_ref rendered.

    def test_vc4_no_data_in_range_graceful(
        self, fake_cache: Path, tmp_path: Path,
    ) -> None:
        """Window before any cached data → 0 weeks, NOT_DETECTED."""
        # Cache starts 2013-01-02 ; ask for pre-2010 window.
        result = validate_chartiste(
            ticker="ADOC.PA",
            start=date(2009, 1, 1), end=date(2009, 12, 31),
            output_dir=tmp_path / "out_v4", cache_dir=fake_cache,
            fetch_if_missing=False,
            annotations={"P": date(2009, 6, 15)},
        )
        assert result["verdict"] == "NOT_DETECTED"
        assert result["n_weeks"] == 0
        assert result["n_signals"] == 0

    def test_no_fetch_missing_ticker_raises(
        self, fake_cache: Path, tmp_path: Path,
    ) -> None:
        with pytest.raises(FileNotFoundError):
            validate_chartiste(
                ticker="DOESNOTEXIST.PA",
                start=date(2014, 1, 1), end=date(2014, 6, 1),
                output_dir=tmp_path / "out_x", cache_dir=fake_cache,
                fetch_if_missing=False,
                annotations={"P": date(2014, 3, 14)},
            )
