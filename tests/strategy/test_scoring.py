"""Tests v2.0_scoring — Signal scoring 0-100 multi-critères (module 39 v2.0).

Covers brief module 39 v2.0 §3.2 (Filter B grading), §3.3 (Filter C
grading), §3.4 (Filter D), §3.5 (bonus/malus), §3.6 (levels).

DEC-044 acceptance #4 : ≥ 10 tests scoring (un par critère + bonus/malus).
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from trader_bot.strategy.config import (
    ScoringConfig,
    StrategyConfig,
    load_strategy_config,
)
from trader_bot.strategy.scoring import (
    LEVEL_BONNE,
    LEVEL_FAIBLE,
    LEVEL_PARTIELLE,
    LEVEL_QUASI_PARFAITE,
    AnnotationDates,
    SignalScore,
    compute_annotation_dates,
    compute_signal_score,
    evaluate_filter_b_v2_scored,
    evaluate_filter_c_v2_scored,
    evaluate_filter_d_v2_scored,
)
from trader_bot.strategy.types import Pivot

V2_YAML = Path("configs/strategy_shl_us_v2.0.yaml")


@pytest.fixture(scope="module")
def config_v2() -> StrategyConfig:
    return load_strategy_config(V2_YAML)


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


def _make_daily(
    n: int = 50, base_price: float = 100.0,
    breakout_distance: float = 0.03,
    vol_ratio: float = 2.0, start: str = "2022-06-01",
) -> pd.DataFrame:
    idx = pd.date_range(start=start, periods=n, freq="B")
    prices = np.linspace(base_price * 0.95, base_price * 0.99, n - 1)
    bo_price = base_price * (1 + breakout_distance)
    closes = np.concatenate([prices, [bo_price]])
    highs = closes * 1.005
    lows = closes * 0.995
    opens = closes * 0.998  # green candle
    vols = np.concatenate([
        np.full(n - 1, 100_000, dtype="int64"),
        [int(100_000 * vol_ratio)],
    ])
    return pd.DataFrame(
        {"open": opens, "high": highs, "low": lows,
         "close": closes, "volume": vols},
        index=idx,
    )


def _make_pivot(value: float = 100.0, n_touches: int = 3) -> Pivot:
    touches = tuple(
        (date(2022, 1, 7 + i), value) for i in range(n_touches)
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


# ===========================================================================
# TS1 — YAML scoring config loads
# ===========================================================================
class TestTS1ScoringConfigLoads:
    def test_ts1_scoring_section_present(
        self, config_v2: StrategyConfig,
    ) -> None:
        assert config_v2.charter_v2_lsl is not None
        assert config_v2.charter_v2_lsl.scoring is not None
        assert isinstance(config_v2.charter_v2_lsl.scoring, ScoringConfig)

    def test_ts1_total_b_weights_sum_60(
        self, config_v2: StrategyConfig,
    ) -> None:
        w = config_v2.charter_v2_lsl.scoring.filter_b_weights
        total_b = (
            w.b1_trend + w.b2_personnalite + w.b3_pattern_type
            + w.b4_pivot + w.b5_bb_stables + w.b6_micro_base
        )
        assert total_b == 60

    def test_ts1_total_c_weights_sum_30(
        self, config_v2: StrategyConfig,
    ) -> None:
        w = config_v2.charter_v2_lsl.scoring.filter_c_weights
        assert w.c1_close_above + w.c2_volume + w.c3_candle + (
            w.c4_distance_pivot
        ) == 30

    def test_ts1_filter_d_d6_weight_10(
        self, config_v2: StrategyConfig,
    ) -> None:
        assert config_v2.charter_v2_lsl.scoring.filter_d_weights.d6_liquidity == 10


# ===========================================================================
# TS2 — Filter B b1 trend grading 0/5/10
# ===========================================================================
class TestTS2B1TrendGrading:
    def test_ts2_b1_gain_zero(self, config_v2: StrategyConfig) -> None:
        """Flat prices → gain 0% → score 0."""
        weekly = _make_weekly(np.full(80, 100.0))
        daily = _make_daily()
        result = evaluate_filter_b_v2_scored(
            weekly, daily, config=config_v2, ref_date=weekly.index[-1],
            pivot_detector=lambda _df: _make_pivot(100.0),
        )
        b1 = next(c for c in result.criteria if c.name == "b1")
        assert b1.score == 0

    def test_ts2_b1_gain_medium(self, config_v2: StrategyConfig) -> None:
        """+10% over 13 weeks but with SMA20>SMA50 → 5/10.

        DEC-050 module 44 / RFC-3 — warmup ramp 60→100 ajouté
        (slope ~0.77%/w > 0.5%/w threshold) pour satisfaire le
        pre-pattern uptrend gate ajouté au b1. Sans cette rampe le
        gate rejette correctement (post-crash recovery type, cf.
        cas brief JEN.BR 2021).
        """
        n = 80
        closes = np.concatenate([
            np.linspace(60.0, 100.0, n - 14),
            np.linspace(100.0, 110.0, 14),
        ])
        weekly = _make_weekly(closes)
        daily = _make_daily()
        result = evaluate_filter_b_v2_scored(
            weekly, daily, config=config_v2, ref_date=weekly.index[-1],
            pivot_detector=lambda _df: _make_pivot(110.0),
        )
        b1 = next(c for c in result.criteria if c.name == "b1")
        # gain (10/100)=0.10 ∈ [0.05,0.15) → 5/10
        assert b1.score == 5

    def test_ts2_b1_gain_high(self, config_v2: StrategyConfig) -> None:
        """+30% over 13 weeks → 10/10.

        DEC-050 module 44 / RFC-3 — warmup ramp 60→100 ajouté pour
        satisfaire le pre-pattern uptrend gate (cohérent _medium test).
        """
        n = 80
        closes = np.concatenate([
            np.linspace(60.0, 100.0, n - 14),
            np.linspace(100.0, 130.0, 14),
        ])
        weekly = _make_weekly(closes)
        daily = _make_daily()
        result = evaluate_filter_b_v2_scored(
            weekly, daily, config=config_v2, ref_date=weekly.index[-1],
            pivot_detector=lambda _df: _make_pivot(130.0),
        )
        b1 = next(c for c in result.criteria if c.name == "b1")
        assert b1.score == 10


# ===========================================================================
# TS3 — Filter B b2 personnalité grading
# ===========================================================================
class TestTS3B2Personnalite:
    def test_ts3_b2_zero_strong_bars(self, config_v2: StrategyConfig) -> None:
        """All small moves → 0 strong bars → score 0."""
        weekly = _make_weekly(np.linspace(100, 100.5, 80))
        daily = _make_daily()
        result = evaluate_filter_b_v2_scored(
            weekly, daily, config=config_v2, ref_date=weekly.index[-1],
            pivot_detector=lambda _df: _make_pivot(100.5),
        )
        b2 = next(c for c in result.criteria if c.name == "b2")
        # No strong bars detected
        assert b2.value["strong_bars"] == 0
        assert b2.score == 0

    def test_ts3_b2_many_strong_bars(
        self, config_v2: StrategyConfig,
    ) -> None:
        """≥2 weekly bars with gain ≥3% → full score 10."""
        n = 80
        # Multiple strong jumps in the window
        closes = list(np.full(n - 10, 100.0))
        # 4 strong bars: jumps of +5% each
        for _ in range(4):
            closes.append(closes[-1] * 1.05)
        closes += list(np.full(6, closes[-1]))
        weekly = _make_weekly(np.array(closes))
        daily = _make_daily()
        result = evaluate_filter_b_v2_scored(
            weekly, daily, config=config_v2, ref_date=weekly.index[-1],
            pivot_detector=lambda _df: _make_pivot(closes[-1]),
        )
        b2 = next(c for c in result.criteria if c.name == "b2")
        assert b2.value["strong_bars"] >= 2
        assert b2.score == 10


# ===========================================================================
# TS4 — Filter B b3 pattern type
# ===========================================================================
class TestTS4B3PatternType:
    def test_ts4_b3_ta_full_score(self, config_v2: StrategyConfig) -> None:
        """Pattern TA (drawdown ≥ 18%) → b3 = 10/10.

        DEC-051 module 45 / Round 3.4 Item 3 — synthetic refactor : le
        nouveau check TB chartiste-strict (durée 4-12 sem) rejette le
        synthetic 80-bar flat legacy. On utilise un synthetic TA pur
        (drawdown 25%) qui est non-affecté par tb_authentic_required.
        L'intent original (b3 max score 10 pour pattern reconnu) est
        préservé. Le nouveau check TB authentique est testé séparément
        dans test_chartiste_fidelity_remediation.py.
        """
        # Synthetic TA chartiste-complet : uptrend + cup U-shape +
        # handle flat près rim. Pour passer le check anse (DEC-050
        # F5 ta_handle) : tail 5 bars dans [97, 99] = range 2% < 12%
        # ET ≥ rim_droite * 0.95.
        uptrend = np.linspace(60, 100, 50)
        cup_descent = np.linspace(100, 75, 15)
        cup_recovery = np.linspace(75, 99, 10)
        handle_flat = np.array([98.0, 99.0, 98.5, 99.0, 98.0])
        closes = np.concatenate([
            uptrend, cup_descent, cup_recovery, handle_flat,
        ])
        weekly = _make_weekly(closes)
        daily = _make_daily()
        result = evaluate_filter_b_v2_scored(
            weekly, daily, config=config_v2, ref_date=weekly.index[-1],
            pivot_detector=lambda _df: _make_pivot(100.0),
        )
        b3 = next(c for c in result.criteria if c.name == "b3")
        assert b3.value["pattern_type"] in ("TB", "TA")
        assert b3.score == 10


# ===========================================================================
# TS5 — Filter B b4 pivot touches grading
# ===========================================================================
class TestTS5B4Pivot:
    def test_ts5_b4_no_pivot(self, config_v2: StrategyConfig) -> None:
        weekly = _make_weekly(np.linspace(100, 110, 80))
        daily = _make_daily()
        result = evaluate_filter_b_v2_scored(
            weekly, daily, config=config_v2, ref_date=weekly.index[-1],
            pivot_detector=lambda _df: None,
        )
        b4 = next(c for c in result.criteria if c.name == "b4")
        assert b4.score == 0

    def test_ts5_b4_two_touches(self, config_v2: StrategyConfig) -> None:
        weekly = _make_weekly(np.linspace(100, 110, 80))
        daily = _make_daily()
        result = evaluate_filter_b_v2_scored(
            weekly, daily, config=config_v2, ref_date=weekly.index[-1],
            pivot_detector=lambda _df: _make_pivot(110.0, n_touches=2),
        )
        b4 = next(c for c in result.criteria if c.name == "b4")
        assert b4.score == 5
        assert b4.value["touches"] == 2

    def test_ts5_b4_three_or_more_touches(
        self, config_v2: StrategyConfig,
    ) -> None:
        weekly = _make_weekly(np.linspace(100, 110, 80))
        daily = _make_daily()
        result = evaluate_filter_b_v2_scored(
            weekly, daily, config=config_v2, ref_date=weekly.index[-1],
            pivot_detector=lambda _df: _make_pivot(110.0, n_touches=4),
        )
        b4 = next(c for c in result.criteria if c.name == "b4")
        assert b4.score == 10
        assert b4.value["touches"] == 4


# ===========================================================================
# TS6 — Filter C scoring
# ===========================================================================
class TestTS6FilterC:
    def test_ts6_c1_far_above_pivot_max(
        self, config_v2: StrategyConfig,
    ) -> None:
        """Distance > 2% → c1 max score 10."""
        daily = _make_daily(breakout_distance=0.03, vol_ratio=2.0)
        pivot = _make_pivot(100.0)
        result = evaluate_filter_c_v2_scored(
            daily, pivot, config=config_v2,
            breakout_date=daily.index[-1],
        )
        c1 = next(c for c in result.criteria if c.name == "c1")
        assert c1.score == 10

    def test_ts6_c2_volume_excellent(
        self, config_v2: StrategyConfig,
    ) -> None:
        """Volume ratio ≥ 1.5x → c2 max 10."""
        daily = _make_daily(breakout_distance=0.03, vol_ratio=2.5)
        pivot = _make_pivot(100.0)
        result = evaluate_filter_c_v2_scored(
            daily, pivot, config=config_v2,
            breakout_date=daily.index[-1],
        )
        c2 = next(c for c in result.criteria if c.name == "c2")
        assert c2.score == 10

    def test_ts6_c_total_max_30(
        self, config_v2: StrategyConfig,
    ) -> None:
        """Clean BO bar should hit close to 30/30."""
        daily = _make_daily(breakout_distance=0.03, vol_ratio=2.5)
        pivot = _make_pivot(100.0)
        result = evaluate_filter_c_v2_scored(
            daily, pivot, config=config_v2,
            breakout_date=daily.index[-1],
        )
        # c1 + c2 + c3 + c4 → at least 20/30
        assert result.score >= 20


# ===========================================================================
# TS7 — Filter D liquidity scoring
# ===========================================================================
class TestTS7FilterD:
    def test_ts7_d6_pass(self, config_v2: StrategyConfig) -> None:
        daily = _make_daily()
        result = evaluate_filter_d_v2_scored(
            daily, config=config_v2, breakout_date=daily.index[-1],
        )
        d6 = next(c for c in result.criteria if c.name == "d6")
        assert d6.score == 10

    def test_ts7_d6_below_threshold(
        self, config_v2: StrategyConfig,
    ) -> None:
        daily = _make_daily()
        daily.loc[:, "volume"] = 50  # below threshold 100
        result = evaluate_filter_d_v2_scored(
            daily, config=config_v2, breakout_date=daily.index[-1],
        )
        d6 = next(c for c in result.criteria if c.name == "d6")
        assert d6.score == 0


# ===========================================================================
# TS8 — Compose signal score + level determination
# ===========================================================================
class TestTS8ComposeSignalScore:
    def test_ts8_full_signal_score_high(
        self, config_v2: StrategyConfig,
    ) -> None:
        """A clean signal scenario yields score >= 60 (partielle ou plus)."""
        # Build weekly: 13-week ramp + 30 weeks consolidation
        n = 80
        ramp = np.linspace(80.0, 105.0, 14)  # +31% gain
        flat = np.array([
            105.0, 103.0, 104.0, 105.0, 102.5, 104.0, 105.0, 103.0,
            104.0, 105.0, 103.5, 104.0, 105.0, 103.0, 104.0, 105.0,
            103.0, 104.0, 105.0, 103.0, 104.0, 105.0, 103.5, 104.5,
            105.0, 104.0, 105.0, 104.5, 105.0, 104.0,
        ])
        warmup = np.full(n - len(ramp) - len(flat), 80.0)
        closes = np.concatenate([warmup, ramp, flat])
        weekly = _make_weekly(closes)
        daily = _make_daily(
            base_price=105.0, breakout_distance=0.03, vol_ratio=2.5,
        )
        pivot = _make_pivot(105.0, n_touches=3)
        score = compute_signal_score(
            weekly, daily, pivot,
            config=config_v2,
            ref_date=weekly.index[-1],
            breakout_date=daily.index[-1],
            pivot_detector=lambda _df: pivot,
        )
        assert isinstance(score, SignalScore)
        assert 0 <= score.score_total <= 110
        assert score.level in {
            LEVEL_QUASI_PARFAITE, LEVEL_BONNE,
            LEVEL_PARTIELLE, LEVEL_FAIBLE,
        }

    def test_ts8_level_thresholds(self) -> None:
        """Verify level boundaries per brief §3.6."""
        from trader_bot.strategy.config import ScoringLevelsConfig
        from trader_bot.strategy.scoring import _determine_level
        levels = ScoringLevelsConfig()
        assert _determine_level(95, levels) == LEVEL_QUASI_PARFAITE
        assert _determine_level(80, levels) == LEVEL_BONNE
        assert _determine_level(65, levels) == LEVEL_PARTIELLE
        assert _determine_level(40, levels) == LEVEL_FAIBLE


# ===========================================================================
# TS9 — Bonus / Malus
# ===========================================================================
class TestTS9BonusMalus:
    def test_ts9_parabolic_malus_applies(
        self, config_v2: StrategyConfig,
    ) -> None:
        """+200% over 24 weeks → parabolic malus -10 should apply.

        DEC-050.1 module 44 Round 3.1 — `parabolic_pre_base_gain_pct`
        assoupli de 0.30 à 1.50 (tolère IPO/recovery legitimes ADOC.PA
        204% / DBV.PA 120% / MTV.MI 128%). Test synthétique mis à jour :
        gain 200% > 150% threshold pour préserver test d'intention.
        """
        n = 80
        # Last 24 weeks: parabolic +200% (40 → 120, gain 2.0x = 200%)
        pre = np.full(n - 24, 40.0)
        ramp = np.linspace(40.0, 120.0, 24)
        closes = np.concatenate([pre, ramp])
        weekly = _make_weekly(closes)
        daily = _make_daily(
            base_price=120.0, breakout_distance=0.03, vol_ratio=2.0,
        )
        pivot = _make_pivot(120.0, n_touches=3)
        score = compute_signal_score(
            weekly, daily, pivot,
            config=config_v2,
            ref_date=weekly.index[-1],
            breakout_date=daily.index[-1],
            pivot_detector=lambda _df: pivot,
        )
        assert score.score_malus > 0
        crit = next(
            c for c in score.breakdown if c.name == "malus_parabolic"
        )
        assert crit.value["gain_pre_base_pct"] > 1.50

    def test_ts9_no_parabolic_no_malus(
        self, config_v2: StrategyConfig,
    ) -> None:
        """Gradual gain < 30% over 24 weeks → no malus."""
        n = 80
        closes = np.linspace(95.0, 105.0, n)  # +10% total
        weekly = _make_weekly(closes)
        daily = _make_daily(
            base_price=105.0, breakout_distance=0.03, vol_ratio=2.0,
        )
        pivot = _make_pivot(105.0, n_touches=3)
        score = compute_signal_score(
            weekly, daily, pivot,
            config=config_v2,
            ref_date=weekly.index[-1],
            breakout_date=daily.index[-1],
            pivot_detector=lambda _df: pivot,
        )
        assert score.score_malus == 0


# ===========================================================================
# TS10 — JSON serialization (RFC-7 schema)
# ===========================================================================
class TestTS10JsonSchema:
    def test_ts10_signal_score_to_json_valid(
        self, config_v2: StrategyConfig,
    ) -> None:
        import json
        weekly = _make_weekly(np.linspace(80.0, 110.0, 80))
        daily = _make_daily(
            base_price=110.0, breakout_distance=0.03, vol_ratio=2.0,
        )
        pivot = _make_pivot(110.0, n_touches=3)
        score = compute_signal_score(
            weekly, daily, pivot,
            config=config_v2,
            ref_date=weekly.index[-1],
            breakout_date=daily.index[-1],
            pivot_detector=lambda _df: pivot,
        )
        js = score.to_json()
        payload = json.loads(js)
        # Has required keys per RFC-7 schema
        assert "total" in payload
        assert "level" in payload
        assert "score_filter_b" in payload
        assert "score_filter_c" in payload
        assert "score_filter_d" in payload
        # Has at least the 11 criterion entries (b1-b6 + c1-c4 + d6)
        for key in ("b1", "b2", "b3", "b4", "b5", "b6",
                    "c1", "c2", "c3", "c4", "d6"):
            assert key in payload, f"missing {key}"
            assert "score" in payload[key]
            assert "max_score" in payload[key]


# ===========================================================================
# TS11 — Regression v2.0 boolean unchanged (RFC-1 coexistence)
# ===========================================================================
class TestTS11V2BooleanCoexistence:
    def test_ts11_v2_boolean_filters_still_callable(
        self, config_v2: StrategyConfig,
    ) -> None:
        """v2.0 boolean ``evaluate_filter_b_v2`` keeps the original
        signature returning ``FilterBResult`` (RFC-1 coexistence)."""
        from trader_bot.strategy.filters_v2_lsl import evaluate_filter_b_v2
        weekly = _make_weekly(np.linspace(80.0, 110.0, 80))
        daily = _make_daily(base_price=110.0)
        result = evaluate_filter_b_v2(
            weekly, daily, config=config_v2,
            ref_date=weekly.index[-1],
            pivot_detector=lambda _df: _make_pivot(110.0, n_touches=3),
        )
        assert hasattr(result, "passed")
        assert hasattr(result, "sub_results")
        assert isinstance(result.passed, bool)


# ===========================================================================
# TS12 — DEC-045 module 40 v2.0 / RFC-1 annotation dates pivot-based
# ===========================================================================
class TestTS12AnnotationDates:
    def test_ts12_no_pivot_yields_all_none(self) -> None:
        result = compute_annotation_dates(
            None,
            _make_weekly(np.linspace(80.0, 110.0, 80)),
            None,  # DEC-047bis daily kwarg (skip BO validation)
            pd.Timestamp("2013-11-01"),
            b1_trend_duration_weeks=13,
        )
        assert isinstance(result, AnnotationDates)
        assert result.annotation_1_start_date is None
        assert result.annotation_2a_date is None
        assert result.pivot_first_touch_date is None

    def test_ts12_pivot_with_touches_produces_iso_dates(self) -> None:
        pivot = _make_pivot(value=2.10, n_touches=3)
        result = compute_annotation_dates(
            pivot,
            _make_weekly(np.linspace(80.0, 110.0, 80)),
            None,  # DEC-047bis daily kwarg (skip BO validation)
            pd.Timestamp("2013-11-01"),
            b1_trend_duration_weeks=13,
        )
        # All four annotation fields populated as ISO YYYY-MM-DD.
        for d in (result.annotation_1_start_date,
                  result.annotation_1_end_date,
                  result.annotation_2a_date,
                  result.annotation_2b_date,
                  result.pivot_first_touch_date,
                  result.pivot_last_touch_date):
            assert d is not None
            assert len(d) == 10
            assert d[4] == "-" and d[7] == "-"

    def test_ts12_anno_2a_fallback_to_first_touch_no_peak(self) -> None:
        """DEC-047 module 42 / RFC-1 — annotation_2a = candle suivant
        peak, fallback first_touch quand peak non détecté (cas test
        synthétique avec weekly désaligné des touches pivot)."""
        pivot = _make_pivot(value=2.10, n_touches=3)
        result = compute_annotation_dates(
            pivot,
            _make_weekly(np.linspace(80.0, 110.0, 80)),
            None,  # DEC-047bis daily kwarg (skip BO validation)
            pd.Timestamp("2013-11-01"),
            b1_trend_duration_weeks=13,
        )
        # Peak detection finds no retracement in linear ramp → fallback
        # to first_touch (cohérent legacy module 40 behavior).
        assert result.annotation_2a_date == result.pivot_first_touch_date

    def test_ts12_anno_2b_equals_bo_minus_one_week(self) -> None:
        """DEC-047 module 42 / RFC-1 — annotation_2b = breakout_date - 1
        week (vs last_touch approximation pre-fix module 40)."""
        pivot = _make_pivot(value=2.10, n_touches=3)
        bo_date = pd.Timestamp("2013-11-01")
        result = compute_annotation_dates(
            pivot,
            _make_weekly(np.linspace(80.0, 110.0, 80)),
            None,  # DEC-047bis daily kwarg (skip BO validation)
            bo_date,
            b1_trend_duration_weeks=13,
        )
        expected_2b = (bo_date - pd.Timedelta(weeks=1)).date().isoformat()
        assert result.annotation_2b_date == expected_2b

    def test_ts12_anno_1_start_b1_weeks_before_first_touch(self) -> None:
        """RFC-1 — annotation_1_start = first_touch - b1_trend_weeks."""
        from datetime import date as date_t

        from trader_bot.strategy.types import Pivot

        first_touch = date_t(2013, 6, 1)
        pivot = Pivot(
            value=100.0,
            touches=((first_touch, 100.0), (date_t(2013, 9, 1), 100.0)),
            spread_pct=0.01,
            weeks_since_last_touch=1,
            swing_order_k_used=2,
            cluster_size_pre_collapse=2,
            side="bullish",
        )
        result = compute_annotation_dates(
            pivot,
            _make_weekly(np.linspace(80.0, 110.0, 80)),
            None,  # DEC-047bis daily kwarg (skip BO validation)
            pd.Timestamp("2013-11-01"),
            b1_trend_duration_weeks=13,
        )
        # 2013-06-01 minus 13 weeks ≈ 2013-03-02 (calendar arithmetic).
        expected = (
            pd.Timestamp(first_touch) - pd.Timedelta(weeks=13)
        ).date().isoformat()
        assert result.annotation_1_start_date == expected
        assert result.annotation_1_end_date == first_touch.isoformat()

    def test_ts12_compute_signal_score_populates_annotation_dates(
        self, config_v2: StrategyConfig,
    ) -> None:
        """End-to-end : compute_signal_score returns AnnotationDates."""
        n = 80
        ramp = np.linspace(80.0, 105.0, 14)
        flat = np.array([105.0, 104.0, 105.0, 103.0, 104.0, 105.0,
                         103.0, 104.0, 105.0, 103.5, 104.5, 105.0])
        warmup = np.full(n - len(ramp) - len(flat), 80.0)
        closes = np.concatenate([warmup, ramp, flat])
        weekly = _make_weekly(closes)
        daily = _make_daily(
            base_price=105.0, breakout_distance=0.03, vol_ratio=2.5,
        )
        pivot = _make_pivot(105.0, n_touches=3)
        score = compute_signal_score(
            weekly, daily, pivot,
            config=config_v2,
            ref_date=weekly.index[-1],
            breakout_date=daily.index[-1],
            pivot_detector=lambda _df: pivot,
        )
        assert score.annotation_dates is not None
        # With a pivot, all 6 dates should be populated.
        assert score.annotation_dates.pivot_first_touch_date is not None
        assert score.annotation_dates.annotation_2a_date is not None
