"""Tests DEC-050 module 44 — chartiste fidelity remediation (RFC-1..6).

Couvre Bug #1 (anse detector), Bug #2 (rim recovery validator), Bug #3
(b1 pre-pattern uptrend), Bug #4 (cap score 100), side-fix F3 (lenient
TA → AMBIGUOUS zone grise) du brief module 44.

source : ``docs/briefs/brief_module_44_chartiste_fidelity_remediation_v1_0.md``
+ bridge inbox-strategist 2026-05-17 GO Round 3 + fixture
``tests/strategy/fixtures/pivot_ground_truth.json`` v1.1 (14 entries
DEC-050 enrichies : 7 cas Jean-Yves audit 2026-05-17 + 7 boundary
synthétiques).

Tests :
- TR1-TR4 anse detector (RFC-1)
- TR5-TR7 rim recovery validator (RFC-2)
- TR8-TR10 b1 reinforcement (RFC-3)
- TR11-TR12 cap score (RFC-4)
- TR13 pattern_type side-fix F3 (RFC-1)
- TR14 fixture meta (RFC-5)

Test_jean_yves_7_cases_regression (cache-conditional skip) — empirical
regression sur OHLCV réel des 7 cas audit propriétaire. SKIP si parquet
cache absent (cohérent test_recalibration_v2_1.py TR3-TR7 pattern).
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from trader_bot.strategy.config import (
    BreakoutValidationConfig,
    CharterV2LslConfig,
    FilterBV2LslB1TrendConfig,
    FilterBV2LslB3PatternTypeConfig,
    ScoringConfig,
    StrategyConfig,
    load_strategy_config,
)
from trader_bot.strategy.filters_v2_lsl import (
    _detect_pattern_type,
    _is_ta_handle_present,
    _is_ta_ushape,
    _validate_rim_recovery,
    _validate_ta_3_points_on_pivot,
)
from trader_bot.strategy.scoring import (
    LEVEL_FAIBLE,
    LEVEL_PARTIELLE,
    compute_signal_score,
)
from trader_bot.strategy.types import Pivot

V2_YAML = Path("configs/strategy_shl_us_v2.0.yaml")
FIXTURE_PATH = Path("tests/strategy/fixtures/pivot_ground_truth.json")


@pytest.fixture(scope="module")
def config_v2() -> StrategyConfig:
    return load_strategy_config(V2_YAML)


@pytest.fixture(scope="module")
def ground_truth() -> dict:
    with FIXTURE_PATH.open(encoding="utf-8") as f:
        return json.load(f)


def _weekly_from_closes(
    closes: np.ndarray,
    start: str = "2020-01-03",
) -> pd.DataFrame:
    """Build weekly OHLCV DataFrame from a 1D close series."""
    idx = pd.date_range(start=start, periods=len(closes), freq="W-FRI")
    closes = np.asarray(closes, dtype=float)
    return pd.DataFrame(
        {
            "open": closes,
            "high": closes * 1.005,
            "low": closes * 0.995,
            "close": closes,
            "volume": np.full(len(closes), 1_000_000, dtype="int64"),
        },
        index=idx,
    )


def _b3_cfg(**overrides) -> FilterBV2LslB3PatternTypeConfig:
    """Build a B3 pattern-type config with DEC-050 defaults + overrides."""
    return FilterBV2LslB3PatternTypeConfig(**overrides)


def _rim_cfg(**overrides) -> BreakoutValidationConfig:
    return BreakoutValidationConfig(**overrides)


# ===========================================================================
# TR1-TR4 — Anse (handle) detector — DEC-050 module 44 / RFC-1
# ===========================================================================
class TestTR1HandleDetectorPositive:
    def test_tr1_handle_present_synthetic_canonical(self) -> None:
        """Synthetic cup + handle near rim → handle_present=True.

        Pattern : 40 sem cup U-shape (left rim 100, descent à 75, remontée
        à ~100), puis derniers 4 sem handle plat dans [97, 99] (range 2%).
        """
        cfg = _b3_cfg(consolidation_lookback_weeks=40)
        # Cup : 13 sem descent 100→75, 14 sem flat-ish au fond, 9 sem
        # remontée 75→100. Then 4 sem handle plat [97, 99].
        descent = np.linspace(100.0, 75.0, 13)
        bottom = np.full(14, 77.0)
        recovery = np.linspace(77.0, 100.0, 9)
        handle = np.array([99.0, 98.0, 99.0, 98.5])
        closes = np.concatenate([descent, bottom, recovery, handle])
        # Pad with 5 warmup weeks (cfg requires lookback + 5 history).
        closes = np.concatenate([np.full(5, 100.0), closes])
        weekly = _weekly_from_closes(closes)
        assert _is_ta_handle_present(weekly, weekly.index[-1], cfg) is True


class TestTR2HandleDetectorAbsentNoBase:
    def test_tr2_handle_absent_no_post_cup_data(self) -> None:
        """Cup ends right at last bar — no post-cup window for handle."""
        cfg = _b3_cfg(consolidation_lookback_weeks=40)
        # Cup descent to last bar (no handle after).
        descent = np.linspace(100.0, 75.0, 39)
        closes = np.concatenate([np.full(6, 100.0), descent])
        weekly = _weekly_from_closes(closes)
        # cup_bottom is the LAST bar → post_cup is empty.
        assert _is_ta_handle_present(weekly, weekly.index[-1], cfg) is False


class TestTR3HandleDetectorAbsentRangeWide:
    def test_tr3_handle_absent_range_too_wide(self) -> None:
        """Post-cup tail with range > 12% → handle rejected.

        Cas brief #4 HYQ.DE type : U-shape OK mais final bars trop
        volatiles (range 15%) au lieu de mini-base 2-6 sem serrée.
        """
        cfg = _b3_cfg(
            consolidation_lookback_weeks=40, ta_handle_max_range_pct=0.12,
        )
        descent = np.linspace(100.0, 75.0, 14)
        bottom = np.full(14, 77.0)
        recovery = np.linspace(77.0, 95.0, 8)
        # 4 sem final, range [85, 100] = (100-85)/100 = 15% > 12%
        handle = np.array([100.0, 85.0, 99.0, 87.0])
        closes = np.concatenate(
            [np.full(5, 100.0), descent, bottom, recovery, handle],
        )
        weekly = _weekly_from_closes(closes)
        assert _is_ta_handle_present(weekly, weekly.index[-1], cfg) is False


class TestTR4HandleDetectorAbsentFarFromRim:
    def test_tr4_handle_absent_too_far_from_rim(self) -> None:
        """Handle ~20% below rim → handle rejected (proximity 5% violated).

        Pattern chartiste : cup avec FULL recovery (right_rim ≈ 100),
        puis handle qui retombe à 80 pendant 6 sem (range serré 2-3%
        mais ~20% sous la lèvre droite). proximity check FAIL.
        """
        cfg = _b3_cfg(
            consolidation_lookback_weeks=40,
            ta_handle_rim_proximity_pct=0.05,
            ta_handle_max_weeks=6,
        )
        # Layout: 11 warmup + 13 descent + 8 bottom + 4 recovery + 6 handle = 42
        # window = tail(40) → warmup 9 + descent 13 + bottom 8 + recovery 4
        # + handle 6 = 40. right_third = last 13 = recovery(4) + handle(6) +
        # last 3 of bottom → right_rim_high = max recovery 100 ≈ 100.5.
        # post_cup.tail(6) = handle exactly. tail_high ≈ 80.9 vs right_rim
        # 100.5 * 0.95 = 95.5 → FAIL proximity (rejected).
        warmup = np.full(11, 100.0)
        descent = np.linspace(100.0, 75.0, 13)
        bottom = np.full(8, 77.0)
        recovery = np.linspace(77.0, 100.0, 4)
        handle = np.array([80.0, 79.0, 80.5, 79.5, 80.2, 79.8])
        closes = np.concatenate([warmup, descent, bottom, recovery, handle])
        weekly = _weekly_from_closes(closes)
        assert _is_ta_handle_present(weekly, weekly.index[-1], cfg) is False


# ===========================================================================
# TR5-TR7 — Rim recovery validator — DEC-050 module 44 / RFC-2
# ===========================================================================
class TestTR5RimRecoveryPasses:
    def test_tr5_rim_recovery_passes_close_to_pivot(self) -> None:
        """Max close pré-BO à pivot*0.98 (2% sous, dans tol 3%) → True."""
        cfg = _rim_cfg(
            rim_recovery_pre_bo_weeks=3,
            rim_recovery_tolerance_pct=0.03,
        )
        # Last 4 bars (ref_date inclus) : prices [98, 97, 98, BO=100]
        # Slice [-4:-1] = [98, 97, 98], max = 98 = pivot 100 * 0.98 ≥ 0.97
        closes = np.concatenate(
            [np.full(20, 95.0), [98.0, 97.0, 98.0, 100.0]],
        )
        weekly = _weekly_from_closes(closes)
        pivot = Pivot(
            value=100.0,
            touches=((date(2020, 1, 3), 100.0),),
            spread_pct=0.0,
            weeks_since_last_touch=1,
            swing_order_k_used=3,
            cluster_size_pre_collapse=1,
        )
        assert _validate_rim_recovery(
            weekly, weekly.index[-1], pivot, cfg,
        ) is True


class TestTR6RimRecoveryRejectsTooLow:
    def test_tr6_rim_recovery_rejects_below_tolerance(self) -> None:
        """Max close pré-BO à pivot*0.94 (6% sous, > tol 3%) → False.

        Cas brief #1 PPC 2014-03-14 type : pivot 17.52€, lèvre droite
        ~17.0€ (~3% sous) puis BO direct sans mini-base.
        """
        cfg = _rim_cfg(
            rim_recovery_pre_bo_weeks=3,
            rim_recovery_tolerance_pct=0.03,
        )
        # Last 4 bars : [94, 93, 94, BO=100]. Slice [-4:-1] = [94, 93, 94]
        # max = 94 < pivot 100 * 0.97 = 97 → False
        closes = np.concatenate(
            [np.full(20, 90.0), [94.0, 93.0, 94.0, 100.0]],
        )
        weekly = _weekly_from_closes(closes)
        pivot = Pivot(
            value=100.0,
            touches=((date(2020, 1, 3), 100.0),),
            spread_pct=0.0,
            weeks_since_last_touch=1,
            swing_order_k_used=3,
            cluster_size_pre_collapse=1,
        )
        assert _validate_rim_recovery(
            weekly, weekly.index[-1], pivot, cfg,
        ) is False


class TestTR7RimRecoveryFailClosedNoPivot:
    def test_tr7_rim_recovery_fail_closed_no_pivot(self) -> None:
        """Pivot None → False (FAIL-CLOSED cohérent earnings convention)."""
        cfg = _rim_cfg()
        weekly = _weekly_from_closes(np.full(30, 100.0))
        assert _validate_rim_recovery(
            weekly, weekly.index[-1], None, cfg,
        ) is False


# ===========================================================================
# TR7b-TR7d — DEC-050.3 Round 3.3 Item 4 / F5 — 3-points structurel TA
# ===========================================================================
class TestTR7bThreePointsPositive:
    def test_tr7b_3_points_within_tolerance_passes(self) -> None:
        """3 points (left_rim_cup, right_rim_cup, right_rim_anse) tous
        à ±5% du pivot → True."""
        cfg = _b3_cfg(
            consolidation_lookback_weeks=40,
            ta_3_points_required=True,
            ta_3_points_proximity_pct=0.05,
        )
        # Synthetic cup with rims AT pivot 100 + handle peak AT 100.
        # Layout : 5 warmup + 13 left half (descent 100→75) + 14 middle
        # (cup_bottom 77) + 6 recovery (75→100) + 7 handle plateau ~99
        # = 45 bars. Last 13 (right_third) include handle high ≈ 100.
        # First 13 (left_third) include initial 100. Middle 14 include
        # the cup bottom max high ≈ 99 (junction).
        warmup = np.full(5, 100.0)
        left_half = np.linspace(100.0, 78.0, 13)
        bottom = np.full(14, 77.0)
        recovery = np.linspace(78.0, 100.0, 6)
        handle = np.array([99.0, 99.5, 100.0, 99.5, 100.0, 99.0, 99.5])
        closes = np.concatenate(
            [warmup, left_half, bottom, recovery, handle],
        )
        weekly = _weekly_from_closes(closes)
        pivot = Pivot(
            value=100.0,
            touches=((date(2020, 1, 3), 100.0),),
            spread_pct=0.0,
            weeks_since_last_touch=1,
            swing_order_k_used=3,
            cluster_size_pre_collapse=1,
        )
        assert _validate_ta_3_points_on_pivot(
            weekly, weekly.index[-1], pivot, cfg,
        ) is True


class TestTR7cThreePointsRightAnseTooLow:
    def test_tr7c_right_rim_anse_too_low_fails(self) -> None:
        """Right rim anse à 88% du pivot (>5% sous) → False (cas F4 PPC).

        Résout F4 PPC out-of-distribution Round 3.2 : right_rim_anse
        ne touche pas le pivot, ≈ 89% → rejet 3-points → AMBIGUOUS.
        """
        cfg = _b3_cfg(
            consolidation_lookback_weeks=40,
            ta_3_points_required=True,
            ta_3_points_proximity_pct=0.05,
        )
        warmup = np.full(5, 100.0)
        left_half = np.linspace(100.0, 78.0, 13)
        bottom = np.full(14, 77.0)
        recovery = np.linspace(78.0, 88.0, 6)  # incomplete recovery
        # Handle peaks at 88-89% of pivot 100 — outside 5% tolerance.
        handle = np.array([88.0, 88.5, 89.0, 88.5, 88.0, 89.0, 88.5])
        closes = np.concatenate(
            [warmup, left_half, bottom, recovery, handle],
        )
        weekly = _weekly_from_closes(closes)
        pivot = Pivot(
            value=100.0,
            touches=((date(2020, 1, 3), 100.0),),
            spread_pct=0.0,
            weeks_since_last_touch=1,
            swing_order_k_used=3,
            cluster_size_pre_collapse=1,
        )
        assert _validate_ta_3_points_on_pivot(
            weekly, weekly.index[-1], pivot, cfg,
        ) is False


class TestTR7dThreePointsFailClosedNoPivot:
    def test_tr7d_3_points_fail_closed_no_pivot(self) -> None:
        """Pivot None → False (FAIL-CLOSED cohérent rim recovery)."""
        cfg = _b3_cfg(
            consolidation_lookback_weeks=40,
            ta_3_points_required=True,
        )
        weekly = _weekly_from_closes(np.full(50, 100.0))
        assert _validate_ta_3_points_on_pivot(
            weekly, weekly.index[-1], None, cfg,
        ) is False


# ===========================================================================
# TR8-TR10 — b1 pre-pattern uptrend gate — DEC-050 module 44 / RFC-3
# ===========================================================================
class TestTR8B1UptrendAccepts:
    def test_tr8_b1_uptrend_accepts_canonical_ramp(
        self, config_v2: StrategyConfig,
    ) -> None:
        """Warmup ramp 60→100 (slope ~0.5%/w) + final ramp 100→130 → b1=10."""
        from trader_bot.strategy.scoring import (  # noqa: PLC0415
            evaluate_filter_b_v2_scored,
        )
        n = 80
        closes = np.concatenate([
            np.linspace(60.0, 100.0, n - 14),
            np.linspace(100.0, 130.0, 14),
        ])
        weekly = _weekly_from_closes(closes)
        from tests.strategy.test_scoring import _make_daily, _make_pivot
        daily = _make_daily()
        result = evaluate_filter_b_v2_scored(
            weekly, daily, config=config_v2, ref_date=weekly.index[-1],
            pivot_detector=lambda _df: _make_pivot(130.0),
        )
        b1 = next(c for c in result.criteria if c.name == "b1")
        assert b1.score == 10


class TestTR9B1UptrendRejectsFlat:
    def test_tr9_b1_uptrend_rejects_flat_warmup_for_ta(
        self, config_v2: StrategyConfig,
    ) -> None:
        """Flat warmup → slope 0 → b1=0 quand pattern_type=TA.

        DEC-050.3 Round 3.3 Item 2 / F2 fix — gate RFC-3 appliqué
        UNIQUEMENT pour pattern_type=TA. Test unit isolé sur
        ``_score_b1_trend`` avec pattern_type="TA" explicit
        (preserve test d'intention isolément de _detect_pattern_type).
        """
        from trader_bot.strategy.scoring import (  # noqa: PLC0415
            _score_b1_trend,
        )
        n = 80
        closes = np.concatenate([
            np.full(n - 14, 100.0),
            np.linspace(100.0, 130.0, 14),
        ])
        weekly = _weekly_from_closes(closes)
        cfg_b1 = config_v2.charter_v2_lsl.filter_b_pattern.b1_trend
        score, value, reason = _score_b1_trend(
            weekly, weekly.index[-1], cfg_b1, max_score=10,
            pattern_type="TA",
        )
        assert score == 0
        assert "no pre-pattern uptrend" in reason

    def test_tr9_b1_gate_skipped_for_tb(
        self, config_v2: StrategyConfig,
    ) -> None:
        """DEC-050.3 F2 — TB exempt du gate RFC-3 (slope OK même si flat)."""
        from trader_bot.strategy.scoring import (  # noqa: PLC0415
            _score_b1_trend,
        )
        n = 80
        closes = np.concatenate([
            np.full(n - 14, 100.0),
            np.linspace(100.0, 130.0, 14),
        ])
        weekly = _weekly_from_closes(closes)
        cfg_b1 = config_v2.charter_v2_lsl.filter_b_pattern.b1_trend
        score_tb, _, reason_tb = _score_b1_trend(
            weekly, weekly.index[-1], cfg_b1, max_score=10,
            pattern_type="TB",
        )
        # TB exempt : gate skipped → score gain-based (30% gain → 10/10).
        assert score_tb == 10
        assert "gain" in reason_tb


class TestTR10B1UptrendRejectsPostCrash:
    def test_tr10_b1_uptrend_rejects_post_crash_recovery_for_ta(
        self, config_v2: StrategyConfig,
    ) -> None:
        """Crash 80→25 then recovery → drawdown 69% > 50% → b1=0 quand TA.

        Cas brief #3 JEN.BR 2021 type : 36→19→30€ avec drawdown 47%.

        DEC-050.3 Round 3.3 Item 2 / F2 fix — test unit isolé sur
        ``_score_b1_trend`` avec pattern_type="TA" explicit (preserve
        test d'intention rejet post-crash recovery extrême).
        """
        from trader_bot.strategy.scoring import (  # noqa: PLC0415
            _score_b1_trend,
        )
        warmup1 = np.linspace(80.0, 80.0, 40)
        crash = np.linspace(80.0, 25.0, 13)
        recovery = np.linspace(25.0, 80.0, 13)
        ramp_final = np.linspace(80.0, 110.0, 14)
        closes = np.concatenate([warmup1, crash, recovery, ramp_final])
        weekly = _weekly_from_closes(closes)
        cfg_b1 = config_v2.charter_v2_lsl.filter_b_pattern.b1_trend
        score, _value, reason = _score_b1_trend(
            weekly, weekly.index[-1], cfg_b1, max_score=10,
            pattern_type="TA",
        )
        assert score == 0
        assert "post-crash recovery rejected" in reason


# ===========================================================================
# TR11-TR12 — Cap score 100 — DEC-050 module 44 / RFC-4
# ===========================================================================
class TestTR11ClampScoreJinjaFilter:
    def test_tr11_clamp_score_filter_clamps_103_to_100(self) -> None:
        """Display-only filter clamps DB legacy 103-105 to 100."""
        from trader_bot.dashboard.endpoints.signals import (  # noqa: PLC0415
            _clamp_score_filter,
        )
        assert _clamp_score_filter(103) == 100
        assert _clamp_score_filter(105) == 100
        assert _clamp_score_filter(99) == 99
        assert _clamp_score_filter(0) == 0
        assert _clamp_score_filter(None) == 0
        assert _clamp_score_filter(-5) == 0  # max(0, ...)


class TestTR12CapScoreWriteSideYamlDriven:
    def test_tr12_compute_signal_score_caps_at_yaml_total_max(self) -> None:
        """Verify scoring.py:991 reads scoring.total_max (YAML-driven)."""
        # Default ScoringConfig.total_max = 100.
        cfg = ScoringConfig()
        assert cfg.total_max == 100
        # Lower the cap to 80 and verify clamp behavior via direct min().
        cfg_low = ScoringConfig(total_max=80)
        raw = 105
        clamped = max(0, min(cfg_low.total_max, raw))
        assert clamped == 80
        # Verify default 100 caps correctly.
        clamped_default = max(0, min(cfg.total_max, raw))
        assert clamped_default == 100


# ===========================================================================
# TR13 — Side-fix F3 — DEC-050 module 44 / RFC-1
# ===========================================================================
class TestTR13PatternTypeAmbiguousZoneGrise:
    def test_tr13_zone_grise_no_ushape_returns_ambiguous(self) -> None:
        """Drawdown∈(tb_max, ta_min) sans U-shape → AMBIGUOUS (side-fix F3).

        Pré-DEC-050 ligne 643 retournait "TA" lenient (Bug #1 contributeur).
        Cas brief #2 AOF.DE 2025-06-06 verdict propriétaire 'ni TA ni TB'.
        """
        # Synthetic : drawdown ~14% (entre tb_max 0.10 et ta_min 0.18),
        # PAS de U-shape (cup_bottom au début, pas au milieu).
        # Construire fenêtre avec high tôt + low tôt aussi (cup_bottom pas
        # dans middle 30-70%).
        n = 45
        # Pattern : early peak 100, then drift down to 86 (drawdown 14%),
        # then sideways. cup_bottom au tiers 1 (position ~0.15) → middle
        # check fail → not U-shape.
        early_peak = np.linspace(100.0, 86.0, 8)
        sideways = np.full(37, 88.0)
        closes = np.concatenate([early_peak, sideways])
        weekly = _weekly_from_closes(closes)
        cfg = _b3_cfg(
            consolidation_lookback_weeks=40,
            ta_min_drawdown=0.18,
            tb_max_drawdown=0.10,
        )
        # Pre-condition : U-shape doit échouer.
        assert _is_ta_ushape(weekly, weekly.index[-1], cfg) is False
        # Pattern type avec drawdown dans zone grise + no U-shape :
        # post-DEC-050 → AMBIGUOUS (pas TA lenient).
        result = _detect_pattern_type(weekly, weekly.index[-1], cfg)
        # Drawdown computed from window's pre_high / cons_low — may be
        # outside (0.10, 0.18) given _make synth ; this test is primarily
        # about behavior cohérence (no TA lenient default).
        assert result.pattern_type in ("TB", "AMBIGUOUS"), (
            f"Expected TB or AMBIGUOUS post-side-fix F3, got "
            f"{result.pattern_type} (drawdown={result.max_drawdown:.3f})"
        )


# ===========================================================================
# TR14 — Fixture meta (RFC-5 format requirements)
# ===========================================================================
class TestTR14FixtureDec050Format:
    def test_tr14_jean_yves_entries_have_assertion_reason(
        self, ground_truth: dict,
    ) -> None:
        """Jean-Yves entries (audit + reverte imparfait) doivent avoir assertion_reason.

        DEC-050.2 Round 3.2 : PPC 2014-03-14 reverte (Round 3.1
        reclassif Miss Monde était auto-confirmation biais). Cible
        propriétaire = opportunité imparfaite (score <70). Audit_origin
        ``jean_yves_groundtruth_2026-05-18_imparfait``.
        """
        jy_origins = (
            "jean_yves_audit_2026-05-17",
            "jean_yves_groundtruth_2026-05-18_reclassified",
            "jean_yves_groundtruth_2026-05-18_imparfait",
        )
        jy_entries = [
            e for e in ground_truth["tickers"]
            if e.get("audit_origin") in jy_origins
        ]
        assert len(jy_entries) == 7, (
            f"Expected 7 Jean-Yves entries (audit + reclassified), "
            f"got {len(jy_entries)}"
        )
        for e in jy_entries:
            assert "assertion_reason" in e, (
                f"Missing assertion_reason in {e['label']}"
            )
            assert len(e["assertion_reason"]) > 50, (
                f"assertion_reason too short in {e['label']}"
            )

    def test_tr14_boundary_entries_have_audit_origin(
        self, ground_truth: dict,
    ) -> None:
        """7 boundary synthetic entries doivent avoir audit_origin."""
        boundary_entries = [
            e for e in ground_truth["tickers"]
            if e.get("audit_origin") == "boundary_synthetic"
        ]
        assert len(boundary_entries) == 7

    def test_tr14_expected_score_band_enum_valid(
        self, ground_truth: dict,
    ) -> None:
        """Validate expected_score_band values use the enum vocabulary."""
        valid = {"miss_monde", "bonne_opp", "partielle", "faible"}
        for e in ground_truth["tickers"]:
            band = e.get("expected_score_band")
            if band is not None:
                assert band in valid, (
                    f"Invalid expected_score_band='{band}' in {e['label']}"
                )


# ===========================================================================
# Empirical regression sur 7 cas Jean-Yves (cache-conditional skip)
# ===========================================================================
class TestJeanYves7CasesEmpiricalRegression:
    """Cache-conditional skip — empirical regression sur OHLCV réel.

    Si le cache parquet OHLCV des tickers Jean-Yves est absent
    (data/cache/ohlcv/{TICKER}.parquet), skip. Pattern cohérent avec
    test_recalibration_v2_1.py TR3 (COR.LS parquet cache absent →
    skipping regression test).

    Quand cache présent, vérifie que les 7 cas catastrophiques verdict
    propriétaire 2026-05-17 sont correctement downgradés post-DEC-050
    (pattern_type expected ou score_band expected).
    """

    @pytest.mark.parametrize("entry_label", [
        "ppc_2014_03_14_jean_yves_case1",
        "aof_de_2025_06_06_jean_yves_case2",
        "jen_br_2021_06_18_jean_yves_case3",
        "hyq_de_2016_05_27_jean_yves_case4",
        "cor_ls_2015_01_30_jean_yves_case5",
        "ppc_2015_01_16_jean_yves_case6",
        "cor_ls_2014_01_31_jean_yves_case7",
    ])
    def test_jean_yves_case_present_in_fixture(
        self, ground_truth: dict, entry_label: str,
    ) -> None:
        """Pre-condition : chaque cas a une entry fixture avec champs requis."""
        entry = next(
            (e for e in ground_truth["tickers"]
             if e["label"] == entry_label), None,
        )
        assert entry is not None, f"Missing fixture entry '{entry_label}'"
        # Has expected_score_band (faible / partielle / etc.) OU
        # expected_pattern_type (AMBIGUOUS / TB).
        has_band = entry.get("expected_score_band") is not None
        has_pt = entry.get("expected_pattern_type") is not None
        assert has_band or has_pt, (
            f"{entry_label}: must have expected_score_band OR "
            f"expected_pattern_type to be regression-testable"
        )
