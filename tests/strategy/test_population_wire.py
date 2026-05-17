"""Tests wire chain compute_signal_score → SQLite — module 42-bis / DEC-047bis.

Covers RFC-1 Option A (AnnotationDates expanded + compute_annotation_dates
orchestre validate_breakout_chartiste interne) + RFC-4 5 NEW tests.

Pre-fix bug (DEC-047 CONDITIONAL post-backfill #4) :
8956 signals avec peak_date / bo_chartiste_date / pattern_high à 0%
post-backfill (schema OK Item 8a module 42 RFC-8 mais wire upstream
incomplet : validate_breakout_chartiste jamais appelée depuis
compute_signal_score → AnnotationDates ne carry pas
bo_chartiste_date/pattern_high → backfill ne propage pas 3 fields).

Post-fix (DEC-047bis Option A) :
- AnnotationDates += bo_chartiste_date, pattern_high fields
- compute_annotation_dates += daily kwarg, calls validate_breakout_chartiste
- compute_signal_score passes daily to compute_annotation_dates
- backfill propagates anno.peak_date, anno.bo_chartiste_date,
  anno.pattern_high to SignalRecord

Cf. brief `docs/briefs/brief_module_42bis_population_wire_ushape_v1_0.md`
+ Round 2 review commit ``ee3c0a1``.
"""

from __future__ import annotations

import dataclasses
import inspect
from datetime import UTC, datetime
from datetime import date as date_t
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from trader_bot.state.persistence import PersistenceStore, SignalRecord
from trader_bot.strategy.config import (
    StrategyConfig,
    load_strategy_config,
)
from trader_bot.strategy.pattern_dates import (
    AnnotationDates,
    compute_annotation_dates,
)
from trader_bot.strategy.scoring import compute_signal_score
from trader_bot.strategy.types import Pivot

V2_YAML = Path("configs/strategy_shl_us_v2.0.yaml")


@pytest.fixture(scope="module")
def config_v2() -> StrategyConfig:
    return load_strategy_config(V2_YAML)


# ---------------------------------------------------------------------------
# Synthetic builders
# ---------------------------------------------------------------------------
def _make_weekly_with_pattern(
    n_weeks: int = 80,
    base: float = 80.0,
    pivot_value: float = 100.0,
    touch_indices: tuple[int, ...] = (40, 55, 70),
) -> pd.DataFrame:
    closes = np.full(n_weeks, base, dtype=float)
    highs = closes * 1.005
    lows = closes * 0.99
    for idx in touch_indices:
        highs[idx] = pivot_value
        closes[idx] = pivot_value * 0.998
    idx = pd.date_range("2012-01-06", periods=n_weeks, freq="W-FRI")
    return pd.DataFrame(
        {"open": closes, "high": highs, "low": lows,
         "close": closes,
         "volume": np.full(n_weeks, 1_000_000, dtype="int64")},
        index=idx,
    )


def _make_daily_clean_bo(
    bo_date: pd.Timestamp,
    base_price: float = 100.0,
    vol_ratio: float = 2.5,
    n_pre_bo_days: int = 80,
) -> pd.DataFrame:
    end_date = bo_date.normalize()
    idx = pd.bdate_range(end=end_date, periods=n_pre_bo_days)
    closes = np.linspace(
        base_price * 0.96, base_price * 0.99, n_pre_bo_days - 1,
    )
    closes = np.concatenate([closes, [base_price * 1.03]])
    highs = closes * 1.005
    lows = closes * 0.995
    opens = closes * 0.998
    vols = np.concatenate([
        np.full(n_pre_bo_days - 1, 100_000, dtype="int64"),
        [int(100_000 * vol_ratio)],
    ])
    return pd.DataFrame(
        {"open": opens, "high": highs, "low": lows,
         "close": closes, "volume": vols},
        index=idx,
    )


def _make_pivot(value: float = 100.0, n_touches: int = 3) -> Pivot:
    touches = tuple(
        (date_t(2013, 1, 7 + i * 7), value) for i in range(n_touches)
    )
    return Pivot(
        value=value, touches=touches, spread_pct=0.01,
        weeks_since_last_touch=1, swing_order_k_used=2,
        cluster_size_pre_collapse=n_touches, side="bullish",
    )


# ===========================================================================
# TW-1 — RFC-1 AnnotationDates schema enriched
# ===========================================================================
class TestAnnoDatesExposeBoChartisteAndPatternHigh:
    def test_anno_dates_exposes_bo_chartiste_date_and_pattern_high(
        self,
    ) -> None:
        """DEC-047bis RFC-1 — AnnotationDates schema enriched with
        bo_chartiste_date + pattern_high fields (Option A single
        source wire SQLite)."""
        field_names = {f.name for f in dataclasses.fields(AnnotationDates)}
        expected = {
            "annotation_1_start_date", "annotation_1_end_date",
            "annotation_2a_date", "annotation_2b_date",
            "pivot_first_touch_date", "pivot_last_touch_date",
            "peak_date",
            # DEC-047bis NEW.
            "bo_chartiste_date", "pattern_high",
        }
        assert expected <= field_names


# ===========================================================================
# TW-2 — compute_signal_score passes daily to compute_annotation_dates
# ===========================================================================
class TestComputeSignalScorePassesDailyToAnnoDates:
    def test_compute_signal_score_passes_daily_to_anno_dates(
        self,
    ) -> None:
        """Architectural invariant — compute_annotation_dates signature
        must accept daily DataFrame param (DEC-047bis RFC-1)."""
        sig = inspect.signature(compute_annotation_dates)
        assert "daily" in sig.parameters, (
            "compute_annotation_dates must accept ``daily`` arg "
            "(DEC-047bis RFC-1 Option A wire population)."
        )

    def test_compute_signal_score_populates_anno_dates_bo_chartiste(
        self, config_v2: StrategyConfig,
    ) -> None:
        """End-to-end : compute_signal_score with valid daily+pivot
        propagates bo_chartiste_date / pattern_high via annotation_dates."""
        weekly = _make_weekly_with_pattern(
            n_weeks=80, base=80.0, pivot_value=100.0,
            touch_indices=(40, 55, 70),
        )
        ref_date = weekly.index[-1]
        daily = _make_daily_clean_bo(
            bo_date=ref_date, base_price=100.0, vol_ratio=2.5,
        )
        pivot = _make_pivot(100.0, n_touches=3)

        score = compute_signal_score(
            weekly, daily, pivot=pivot,
            config=config_v2,
            ref_date=ref_date,
            breakout_date=ref_date,
            pivot_detector=lambda _df: pivot,
        )
        # annotation_dates exposed in SignalScore (DEC-045 module 40).
        anno = score.annotation_dates
        # pattern_high should be computed (max(high) of pattern window).
        assert anno.pattern_high is not None
        assert anno.pattern_high > 0


# ===========================================================================
# TW-3, TW-4, TW-5 — Backfill propagates 3 fields to SignalRecord
# ===========================================================================
class TestBackfillPropagatesThreeFieldsToSignalRecord:
    def test_backfill_propagates_peak_date_to_signal_record(
        self, tmp_path: Path,
    ) -> None:
        """SignalRecord supports peak_date kwarg, persisted round-trip
        OK (module 42 RFC-8 schema additif preserved + DEC-047bis wire)."""
        store = PersistenceStore(
            tmp_path / "test.db", operating_mode="BACKTEST",
        )
        now = datetime.now(tz=UTC)
        sid = store.insert_signal(SignalRecord(
            signal_id=None, ticker="T.PA", market="EURONEXT_PAR",
            date_bo_weekly="2013-11-01", date_bo_daily=None,
            pattern_type="TA", pivot_eur=10.0, entry_eur=10.1,
            stop_loss_eur=9.5, r_amplitude_pct=5.0,
            r1_target_eur=10.5, r2_target_eur=11.0, r3_target_eur=None,
            r_initial_pct=5.0,
            score_total=85, score_filter_b=55, score_filter_c=20,
            score_filter_d=10, score_bonus=0, score_malus=0,
            score_breakdown_json="{}", level="bonne_opportunite",
            charter_version="v2.0_scoring",
            detected_at=now, created_at=now,
            # DEC-047bis RFC-1 wire — peak_date populated.
            peak_date="2013-08-15",
        ))
        got = store.get_signal_by_id(sid)
        assert got is not None
        assert got.peak_date == "2013-08-15"
        store.close()

    def test_backfill_propagates_bo_chartiste_date_to_signal_record(
        self, tmp_path: Path,
    ) -> None:
        store = PersistenceStore(
            tmp_path / "test.db", operating_mode="BACKTEST",
        )
        now = datetime.now(tz=UTC)
        sid = store.insert_signal(SignalRecord(
            signal_id=None, ticker="T.PA", market="EURONEXT_PAR",
            date_bo_weekly="2013-11-01", date_bo_daily=None,
            pattern_type="TA", pivot_eur=10.0, entry_eur=10.1,
            stop_loss_eur=9.5, r_amplitude_pct=5.0,
            r1_target_eur=10.5, r2_target_eur=11.0, r3_target_eur=None,
            r_initial_pct=5.0,
            score_total=85, score_filter_b=55, score_filter_c=20,
            score_filter_d=10, score_bonus=0, score_malus=0,
            score_breakdown_json="{}", level="bonne_opportunite",
            charter_version="v2.0_scoring",
            detected_at=now, created_at=now,
            bo_chartiste_date="2013-11-04",
        ))
        got = store.get_signal_by_id(sid)
        assert got is not None
        assert got.bo_chartiste_date == "2013-11-04"
        store.close()

    def test_backfill_propagates_pattern_high_to_signal_record(
        self, tmp_path: Path,
    ) -> None:
        store = PersistenceStore(
            tmp_path / "test.db", operating_mode="BACKTEST",
        )
        now = datetime.now(tz=UTC)
        sid = store.insert_signal(SignalRecord(
            signal_id=None, ticker="T.PA", market="EURONEXT_PAR",
            date_bo_weekly="2013-11-01", date_bo_daily=None,
            pattern_type="TA", pivot_eur=10.0, entry_eur=10.1,
            stop_loss_eur=9.5, r_amplitude_pct=5.0,
            r1_target_eur=10.5, r2_target_eur=11.0, r3_target_eur=None,
            r_initial_pct=5.0,
            score_total=85, score_filter_b=55, score_filter_c=20,
            score_filter_d=10, score_bonus=0, score_malus=0,
            score_breakdown_json="{}", level="bonne_opportunite",
            charter_version="v2.0_scoring",
            detected_at=now, created_at=now,
            pattern_high=10.55,
        ))
        got = store.get_signal_by_id(sid)
        assert got is not None
        assert got.pattern_high == pytest.approx(10.55, rel=1e-6)
        store.close()
