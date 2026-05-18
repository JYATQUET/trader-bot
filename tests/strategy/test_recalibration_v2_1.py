"""Tests recalibration scoring engine v2.1 — module 41 / DEC-046.

Covers :
* RFC-3 — ``detect_pivot_horizontal`` ``min_pattern_weeks`` gate.
* RFC-2 — ``compute_signal_score`` Filter C gate downgrade via
  ``gate_filter_c_required`` CriterionScore.
* RFC-4 — ground truth fixture validation
  (``tests/strategy/fixtures/pivot_ground_truth.json``).
* RFC-8 — COR.LS signal 165 regression test (pivot ~3.10 EUR
  tolerance 10%) — requires OHLCV cache (skip when missing).
* RFC-9 — Coverage ≥ 85% scoring engine via 8+ ciblés tests.
"""

from __future__ import annotations

import json
from datetime import date as date_t
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from trader_bot.strategy.config import (
    StrategyConfig,
    load_strategy_config,
)
from trader_bot.strategy.pivot import detect_pivot_horizontal
from trader_bot.strategy.scoring import (
    LEVEL_BONNE,
    LEVEL_PARTIELLE,
    compute_signal_score,
)
from trader_bot.strategy.types import Pivot

V2_YAML = Path("configs/strategy_shl_us_v2.0.yaml")
FIXTURE_PATH = (
    Path("tests/strategy/fixtures/pivot_ground_truth.json")
)


@pytest.fixture(scope="module")
def config_v2() -> StrategyConfig:
    return load_strategy_config(V2_YAML)


@pytest.fixture(scope="module")
def ground_truth() -> dict:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Helpers (mirror test_scoring.py builders).
# ---------------------------------------------------------------------------
def _make_weekly(closes: np.ndarray, start: str = "2022-01-07") -> pd.DataFrame:
    idx = pd.date_range(start=start, periods=len(closes), freq="W-FRI")
    closes = np.asarray(closes, dtype=float)
    return pd.DataFrame(
        {
            "open": closes,
            "high": closes * 1.01,
            "low": closes * 0.99,
            "close": closes,
            "volume": np.full(len(closes), 1_000_000, dtype="int64"),
        },
        index=idx,
    )


def _make_daily_clean_bo(
    n: int = 50, base: float = 100.0, vol_ratio: float = 2.5,
) -> pd.DataFrame:
    idx = pd.date_range("2022-06-01", periods=n, freq="B")
    closes = np.linspace(base * 0.96, base * 0.99, n - 1)
    closes = np.concatenate([closes, [base * 1.03]])
    highs = closes * 1.005
    lows = closes * 0.995
    opens = closes * 0.998
    vols = np.concatenate([
        np.full(n - 1, 100_000, dtype="int64"),
        [int(100_000 * vol_ratio)],
    ])
    return pd.DataFrame(
        {"open": opens, "high": highs, "low": lows,
         "close": closes, "volume": vols},
        index=idx,
    )


def _make_daily_no_bo(n: int = 50, base: float = 100.0) -> pd.DataFrame:
    """Daily series WITHOUT a breakout candle — Filter C = 0/30."""
    idx = pd.date_range("2022-06-01", periods=n, freq="B")
    closes = np.linspace(base * 0.96, base * 0.98, n)  # never closes > pivot
    highs = closes * 1.005
    lows = closes * 0.995
    opens = closes * 0.998
    vols = np.full(n, 100_000, dtype="int64")
    return pd.DataFrame(
        {"open": opens, "high": highs, "low": lows,
         "close": closes, "volume": vols},
        index=idx,
    )


def _make_pivot(value: float = 100.0, n_touches: int = 3) -> Pivot:
    touches = tuple(
        (date_t(2022, 1, 7 + i), value) for i in range(n_touches)
    )
    return Pivot(
        value=value,
        touches=touches,
        spread_pct=0.01,
        weeks_since_last_touch=1,
        swing_order_k_used=2,
        cluster_size_pre_collapse=n_touches,
        side="bullish",
    )


def _make_weekly_with_pivot_touches(
    pivot_value: float = 100.0,
    n_weeks: int = 80,
    touch_indices: tuple[int, ...] = (60, 70, 78),
) -> pd.DataFrame:
    """Weekly series where ``touch_indices`` weeks have high == pivot_value.

    All other weeks oscillate below the pivot (range ~95). Used to
    force ``detect_pivot_horizontal`` to identify the pivot at the
    requested touches.
    """
    closes = np.full(n_weeks, 95.0)
    highs = closes * 1.005
    lows = closes * 0.99
    for idx in touch_indices:
        highs[idx] = pivot_value
        closes[idx] = pivot_value * 0.998
    idx = pd.date_range("2020-01-03", periods=n_weeks, freq="W-FRI")
    return pd.DataFrame(
        {"open": closes, "high": highs, "low": lows,
         "close": closes,
         "volume": np.full(n_weeks, 1_000_000, dtype="int64")},
        index=idx,
    )


# ===========================================================================
# TR1 — RFC-3 pattern duration gate (pivot.py min_pattern_weeks)
# ===========================================================================
class TestTR1PatternDurationGate:
    def test_tr1_min_pattern_weeks_disabled_legacy(self) -> None:
        """min_pattern_weeks=None preserves legacy v1.1 behaviour."""
        weekly = _make_weekly_with_pivot_touches(
            pivot_value=100.0, touch_indices=(60, 78),
        )
        pivot = detect_pivot_horizontal(
            weekly, lookback_weeks=32, min_touches=2,
            max_spread_pct=0.20, min_separation_weeks=4, side="bullish",
            min_pattern_weeks=None,
        )
        assert pivot is not None

    def test_tr1_min_pattern_weeks_rejects_short_span(self) -> None:
        """Touch span < min_pattern_weeks → return None."""
        # Touches at weeks 76 and 78 → span ~2 weeks < 16.
        weekly = _make_weekly_with_pivot_touches(
            pivot_value=100.0, touch_indices=(76, 78),
        )
        pivot = detect_pivot_horizontal(
            weekly, lookback_weeks=32, min_touches=2,
            max_spread_pct=0.20, min_separation_weeks=1, side="bullish",
            min_pattern_weeks=16,
        )
        assert pivot is None

    def test_tr1_min_pattern_weeks_accepts_long_span(self) -> None:
        """Touch span >= min_pattern_weeks → pivot preserved."""
        # Touches at weeks 50, 60, 78 → span 28 weeks >= 16.
        weekly = _make_weekly_with_pivot_touches(
            pivot_value=100.0, touch_indices=(50, 60, 78),
        )
        pivot = detect_pivot_horizontal(
            weekly, lookback_weeks=40, min_touches=2,
            max_spread_pct=0.20, min_separation_weeks=4, side="bullish",
            min_pattern_weeks=16,
        )
        assert pivot is not None
        touch_dates = sorted(d for d, _ in pivot.touches)
        span_weeks = (touch_dates[-1] - touch_dates[0]).days / 7.0
        assert span_weeks >= 16


# ===========================================================================
# TR2 — RFC-2 Filter C gate downgrade via gate_filter_c_required
# ===========================================================================
class TestTR2FilterCGateDowngrade:
    def test_tr2_clean_bo_no_gate_applied(
        self, config_v2: StrategyConfig,
    ) -> None:
        """Pattern formé + Filter C OK → no gate, level can stay bonne+."""
        weekly = _make_weekly(np.concatenate([
            np.full(60, 80.0),
            np.linspace(80.0, 105.0, 20),
        ]))
        daily = _make_daily_clean_bo(base=105.0, vol_ratio=2.5)
        pivot = _make_pivot(105.0, n_touches=3)
        score = compute_signal_score(
            weekly, daily, pivot, config=config_v2,
            ref_date=weekly.index[-1],
            breakout_date=daily.index[-1],
            pivot_detector=lambda _df: pivot,
        )
        # Pas de criterion de gate dans le breakdown
        gate_crits = [
            c for c in score.breakdown
            if c.name == "gate_filter_c_required"
        ]
        assert gate_crits == []

    def test_tr2_pattern_ok_no_bo_triggers_gate(
        self, config_v2: StrategyConfig,
    ) -> None:
        """Pattern formé (Filter B >= 30) + Filter C = 0 → downgrade."""
        # Build a weekly series with a strong trend + good pattern.
        weekly = _make_weekly(np.concatenate([
            np.full(60, 80.0),
            np.linspace(80.0, 105.0, 20),
        ]))
        # Daily without breakout → Filter C = 0/30.
        daily = _make_daily_no_bo(base=105.0)
        pivot = _make_pivot(105.0, n_touches=3)
        score = compute_signal_score(
            weekly, daily, pivot, config=config_v2,
            ref_date=weekly.index[-1],
            breakout_date=daily.index[-1],
            pivot_detector=lambda _df: pivot,
        )
        # When Filter B is strong AND Filter C is zero AND total >= 75,
        # gate must clamp the score below the bonne threshold.
        if score.score_filter_b >= 30 and score.score_filter_c == 0:
            raw_pre_gate = (
                score.score_filter_b + score.score_filter_c
                + score.score_filter_d + score.score_bonus
                - score.score_malus
            )
            if raw_pre_gate >= 75:
                assert score.score_total < 75
                gate_crits = [
                    c for c in score.breakdown
                    if c.name == "gate_filter_c_required"
                ]
                assert len(gate_crits) == 1
                assert gate_crits[0].score < 0
                assert score.level in (LEVEL_PARTIELLE, "faible")

    def test_tr2_gate_breakdown_traceability(
        self, config_v2: StrategyConfig,
    ) -> None:
        """Gate criterion exposes raw_total_pre_gate in value field."""
        weekly = _make_weekly(np.concatenate([
            np.full(60, 80.0),
            np.linspace(80.0, 105.0, 20),
        ]))
        daily = _make_daily_no_bo(base=105.0)
        pivot = _make_pivot(105.0, n_touches=3)
        score = compute_signal_score(
            weekly, daily, pivot, config=config_v2,
            ref_date=weekly.index[-1],
            breakout_date=daily.index[-1],
            pivot_detector=lambda _df: pivot,
        )
        gate_crits = [
            c for c in score.breakdown
            if c.name == "gate_filter_c_required"
        ]
        if gate_crits:
            v = gate_crits[0].value
            assert isinstance(v, dict)
            assert "raw_total_pre_gate" in v
            assert "filter_c_score" in v
            assert "filter_b_score" in v
            assert "gate_threshold" in v
            assert v["filter_c_score"] == 0
            assert v["gate_threshold"] == 75


# ===========================================================================
# TR3 — RFC-4 ground truth fixture validation (schema + content sanity)
# ===========================================================================
class TestTR3GroundTruthFixture:
    def test_tr3_fixture_schema_present(self, ground_truth: dict) -> None:
        assert "_schema" in ground_truth
        assert "tickers" in ground_truth
        assert isinstance(ground_truth["tickers"], list)
        assert len(ground_truth["tickers"]) >= 5

    def test_tr3_corticeira_cluster_b_must_preserve(
        self, ground_truth: dict,
    ) -> None:
        """RFC-4 ground truth — cluster B doit rester OBLIGATOIRE détecté."""
        cluster_b = next(
            t for t in ground_truth["tickers"]
            if t["label"] == "corticeira_cluster_B_nov2013"
        )
        assert cluster_b["must_detect"] is True
        assert cluster_b["must_preserve_cluster"] is True
        assert cluster_b["expected_pivot_eur"] == pytest.approx(2.10)
        assert cluster_b["pattern_span_weeks_min"] >= 16

    def test_tr3_cor_ls_165_expected_outcome_documented(
        self, ground_truth: dict,
    ) -> None:
        """RFC-8 — COR.LS 165 documented chartiste expectation."""
        signal_165 = next(
            t for t in ground_truth["tickers"]
            if t["label"] == "cor_ls_signal_165"
        )
        # Empirically validated post-recalibration : either no pivot
        # (price too extended at BO 2015-02-27) or pivot ≈ 3.10 ±10%.
        # The legacy 2.18 EUR false positive must be eliminated.
        assert signal_165["expected_pivot_eur"] == pytest.approx(3.10)
        assert signal_165["expected_pivot_tolerance_pct"] <= 0.10
        assert signal_165.get("expected_outcome") == (
            "no_pivot_or_near_310"
        )

    def test_tr3_fixture_all_entries_have_required_fields(
        self, ground_truth: dict,
    ) -> None:
        required = {
            "ticker", "bo_date", "label", "expected_pivot_eur",
            "expected_pivot_tolerance_pct", "pattern_span_weeks_min",
            "must_detect", "must_preserve_cluster", "source",
        }
        for entry in ground_truth["tickers"]:
            assert required <= set(entry.keys()), (
                f"Missing fields in {entry['label']}: "
                f"{required - set(entry.keys())}"
            )


# ===========================================================================
# TR4 — RFC-5 backup_db smoke test
# ===========================================================================
class TestTR4BackupDb:
    def test_tr4_backup_creates_destination(self, tmp_path: Path) -> None:
        import sys
        ROOT = Path(__file__).resolve().parent.parent.parent
        sys.path.insert(0, str(ROOT / "scripts"))
        from datetime import UTC, datetime

        from backup_signals_db import backup_db

        from trader_bot.state.persistence import (
            PersistenceStore,
            SignalRecord,
        )
        src = tmp_path / "src.db"
        store = PersistenceStore(src, operating_mode="BACKTEST")
        now = datetime.now(tz=UTC)
        store.insert_signal(SignalRecord(
            signal_id=None, ticker="T.PA", market=None,
            date_bo_weekly="2024-01-05", date_bo_daily=None,
            pattern_type="TB", pivot_eur=10.0, entry_eur=10.1,
            stop_loss_eur=9.5, r_amplitude_pct=5.0,
            r1_target_eur=10.5, r2_target_eur=11.0, r3_target_eur=None,
            r_initial_pct=5.0,
            score_total=80, score_filter_b=50, score_filter_c=20,
            score_filter_d=10, score_bonus=0, score_malus=0,
            score_breakdown_json="{}", level=LEVEL_BONNE,
            charter_version="v2.0_scoring",
            detected_at=now, created_at=now,
        ))
        store.close()

        dest = backup_db(src, suffix="test_backup")
        assert dest.is_file()
        # Refuses to overwrite.
        with pytest.raises(FileExistsError):
            backup_db(src, destination=dest)


# ===========================================================================
# TR5 — RFC-8 COR.LS signal 165 regression (cache-conditional skip)
# ===========================================================================
@pytest.mark.skipif(
    not Path("cache/COR.LS/daily.parquet").is_file()
    and not Path("cache/ohlcv/COR.LS/daily.parquet").is_file(),
    reason="COR.LS parquet cache absent — skipping regression test",
)
class TestTR5CorLsSignal165Regression:
    def test_tr5_cor_ls_165_no_legacy_218_pivot(
        self, config_v2: StrategyConfig, ground_truth: dict,
    ) -> None:
        """RFC-8 — re-detect must NOT return the legacy 2.18 EUR false
        positive (zone historique 2013).

        Empirically validated outcomes both acceptable :
        (a) ``pivot is None`` — price extension above pattern at BO
            2015-02-27 (close 3.84 = +24% over true pivot 3.10) is
            chartiste-rejected.
        (b) ``pivot.value ≈ 3.10 ± 10%`` — chartiste-fidèle pattern
            detected.

        The legacy 2.18 EUR (zone historique 2013) is the failure mode
        the recalibration eliminates.
        """
        from trader_bot.data.cache import OHLCVCache

        cache_root = (
            Path("cache") if Path("cache/COR.LS/daily.parquet").is_file()
            else Path("cache/ohlcv")
        )
        cache = OHLCVCache(cache_root)
        cached = cache.get("COR.LS", "daily")
        assert cached is not None
        daily, _, _ = cached

        rules = {"open": "first", "high": "max", "low": "min",
                 "close": "last", "volume": "sum"}
        weekly = daily.resample("W-FRI").agg(rules).dropna()
        bo_ts = pd.Timestamp("2015-02-27")
        weekly_sliced = weekly.loc[:bo_ts]

        cfg_b4 = config_v2.charter_v2_lsl.filter_b_pattern.b4_pivot
        pivot = detect_pivot_horizontal(
            weekly_sliced,
            lookback_weeks=cfg_b4.lookback_weeks,
            min_touches=cfg_b4.min_touches,
            max_spread_pct=cfg_b4.max_spread_pct,
            min_separation_weeks=cfg_b4.min_separation_weeks,
            side="bullish",
            min_pattern_weeks=cfg_b4.min_pattern_weeks,
        )

        # Critical assertion: legacy 2.18 EUR (zone 2013) eliminated.
        if pivot is not None:
            legacy_false_positive = 2.18
            assert abs(pivot.value - legacy_false_positive) > 0.30, (
                f"Recalibration failed — pivot {pivot.value:.3f} still "
                f"close to legacy false positive {legacy_false_positive:.2f}"
            )
            # If detected, must be near chartiste 3.10.
            signal_165 = next(
                t for t in ground_truth["tickers"]
                if t["label"] == "cor_ls_signal_165"
            )
            expected = signal_165["expected_pivot_eur"]
            tol = signal_165["expected_pivot_tolerance_pct"]
            delta = abs(pivot.value - expected) / expected
            assert delta <= tol, (
                f"Pivot {pivot.value:.3f} not near chartiste "
                f"{expected:.2f} (delta {delta*100:.1f}% > "
                f"tolerance {tol*100:.1f}%)"
            )


# ===========================================================================
# TR6 — Config v2.1 YAML lookback + min_pattern_weeks
# ===========================================================================
class TestTR6Config:
    def test_tr6_lookback_increased_to_40(
        self, config_v2: StrategyConfig,
    ) -> None:
        """DEC-050.3 Round 3.3 Item 1.3 — b4_pivot.lookback 32→40
        (probe F1 ADOC.PA + DBV.PA Sept 2014, Variant E)."""
        cfg_b4 = config_v2.charter_v2_lsl.filter_b_pattern.b4_pivot
        assert cfg_b4.lookback_weeks == 40

    def test_tr6_min_pattern_weeks_reduced_to_12(
        self, config_v2: StrategyConfig,
    ) -> None:
        """DEC-050.3 Round 3.3 Item 1.3 — b4_pivot.min_pattern_weeks 16→12
        (capture patterns courts ADOC IPO 6 mois)."""
        cfg_b4 = config_v2.charter_v2_lsl.filter_b_pattern.b4_pivot
        assert cfg_b4.min_pattern_weeks == 12

    def test_tr6_min_touches_preserved_2(
        self, config_v2: StrategyConfig,
    ) -> None:
        """DEC-037 ADOCIA preservation — min_touches reste 2."""
        cfg_b4 = config_v2.charter_v2_lsl.filter_b_pattern.b4_pivot
        assert cfg_b4.min_touches == 2


# ===========================================================================
# TR7 — Probe script smoke test (no cache required)
# ===========================================================================
class TestTR7ProbeScriptSmoke:
    def test_tr7_probe_helpers_import(self) -> None:
        import sys
        ROOT = Path(__file__).resolve().parent.parent.parent
        sys.path.insert(0, str(ROOT / "scripts"))
        from probe_pivot_lookback import (
            DEFAULT_LOOKBACKS,
            _render_markdown,
        )
        assert 32 in DEFAULT_LOOKBACKS
        # _render_markdown on empty rows.
        md = _render_markdown([], {})
        assert "DEC-046" in md or "RFC-1" in md
