"""Typed loader for ``configs/strategy_shl_us_v1.1.yaml``.

A thin pydantic-backed view over the YAML, validated at load time.
Strategy parameters live in YAML (single source of truth — locked by
the owner; magic numbers in code are forbidden). This module just
parses and exposes them.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

DEFAULT_CONFIG_PATH = Path("configs/strategy_shl_us_v1.1.yaml")


# ---------------------------------------------------------------------------
# Sub-models — only the keys the filters/levels modules actually consume.
# Unmodelled keys are tolerated and accessible via the raw payload.
# ---------------------------------------------------------------------------
class _BaseModel(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)


# --- FILTER A -------------------------------------------------------------
class FilterAVixConfig(_BaseModel):
    ticker: str = "^VIX"


class FilterAA3PivotDefinition(_BaseModel):
    """A3 — bearish-pivot-break detector parameters.

    Locked v5 / Option E: A3 uses ``min_separation_weeks=3`` (vs B3=5),
    because bearish support pivots are typically tested at higher
    frequency than bullish resistance pivots in the SHL-US universe.
    """

    type: str = "low"
    lookback_weeks: int = 26
    min_touches: int = 2
    max_spread_pct: float = 0.02
    min_separation_weeks: int = 3


class FilterAA3Config(_BaseModel):
    pivot_definition: FilterAA3PivotDefinition = FilterAA3PivotDefinition()


class FilterAConfig(_BaseModel):
    a3_no_major_pivot_break_down: FilterAA3Config = FilterAA3Config()
    a4_vix_below_threshold: FilterAVixConfig = FilterAVixConfig()


# --- FILTER B -------------------------------------------------------------
class FilterBB1Config(_BaseModel):
    """B1 — strong bull trend numeric thresholds."""

    b1c_gain_26w_min_pct: float = 0.30
    b1d_higher_lows_min: int = 6
    b1d_lookback_weeks: int = 9


class FilterBB3PivotParams(_BaseModel):
    """B3 — bullish pivot (clean horizontal resistance) detector parameters.

    DEC-037 / module 34 v1.1 lock — defaults aligned with the empirical
    ADOCIA breakout 2014-09-26 sweep (cf. ``docs/briefs/
    brief_fix_pivot_detector_v1_1.md``). Earlier hardcoded constants
    (``lookback_weeks=26``, ``max_spread_pct=0.015``) were too strict
    for Minervini-style multi-month consolidation bases.
    """

    lookback_weeks: int = 35
    min_touches: int = 2
    max_spread_pct: float = 0.15
    min_separation_weeks: int = 5


class FilterBB3CleanPivotConfig(_BaseModel):
    """B3 — clean pivot detector configuration (function + params)."""

    params: FilterBB3PivotParams = FilterBB3PivotParams()


class FilterBB4Params(_BaseModel):
    """B4 — tight micro-base (daily) threshold parameters.

    DEC-039 / module 36 lock (Jean-Yves "go b" 2026-05-14, bundle
    beta+gamma) -- eliminates the two ``0.03`` hardcoded magic numbers
    in ``_evaluate_b4`` (filters.py:466 + filters.py:469), CLAUDE.md
    "Pas de magic numbers : tout en YAML".

    Trader Agent #2 Round 2 sweep proved that **no value of
    ``b4a_range_pct`` in [0.03, 0.15] unlocks a single signal** on the
    4 canonical tickers tested. Even disabling b4 entirely leaves
    b2 and c3 as next bottlenecks. The default ``0.10`` is therefore
    an architectural placeholder ; the empirical resolution lives in
    Phase 12 big picture review gamma (multi-filter sweep).
    """

    b4a_range_pct: float = 0.10
    b4b_distance_pct: float = 0.03


class FilterBB4TightMicroBaseConfig(_BaseModel):
    """B4 — tight micro-base configuration (function + params)."""

    params: FilterBB4Params = FilterBB4Params()


class FilterBPatternConfig(_BaseModel):
    b1_strong_bull_trend: FilterBB1Config = FilterBB1Config()
    b3_clean_pivot: FilterBB3CleanPivotConfig = FilterBB3CleanPivotConfig()
    b4_tight_micro_base: FilterBB4TightMicroBaseConfig = FilterBB4TightMicroBaseConfig()


# ===========================================================================
# Charter v2.0 LSL-faithful (DEC-040 / module 37bis)
# ---------------------------------------------------------------------------
# Source : 7 PDFs Le Speculateur Libre (LSL) francophone, rapport
# comparatif "docs/audits/comparison_charter_v1.1_vs_LSL_formation.md".
# Jean-Yves "go A" 2026-05-14 + counter-propositions Trader Round 2
# (charter_version param, scope split, exits differes module 38).
#
# DISCIPLINE source-traceability : chaque champ est annote
# "source: <PDF> p.<N>" ou "source: Strategist convention (extra-LSL)
# + justification". Pattern strict 1st application.
# ===========================================================================


class FilterAV2LslConfig(_BaseModel):
    """v2.0 LSL — Filter A market health (default OFF, optional warning).

    source: Strategist convention (extra-LSL) — LSL ne definit pas
    Filter A automatique. Le formateur utilise screeners + analyse
    qualitative. En mode automatise, garde-fou defensif optionnel.
    """

    enabled: bool = False  # default OFF v2.0 (extra-LSL annote)
    warning_only: bool = True
    spx_above_sma200: bool = True
    nasdaq_above_sma200: bool = True
    vix_threshold: float = 30.0


class FilterBV2LslB1TrendConfig(_BaseModel):
    """v2.0 LSL — B1 tendance haussiere de fond.

    source: Miss_Monde p.2 critere 4 + 5_elements p.2 element 1 +
    Boik Fonctionnement_du_Marche p.311 (avance >= 3 mois + >= 40%
    assoupli 30% par Strategist post-Round 2).
    """

    weekly_sma20_above_sma50: bool = True
    trend_duration_min_weeks: int = 13
    trend_gain_min_pct: float = 0.30
    max_overlap_ratio: float = 0.6
    # DEC-050 module 44 / RFC-3 — b1 reinforcement (Bug #3 brief).
    # Convention LSL : zone ascendante établie sur N sem AVANT le début
    # pattern (vs "récupération post-bear-trap"). Cas brief JEN.BR 2021 :
    # crash 36€ → 19€ mars 2020 puis remontée à 30€ valide pré-DEC-050
    # b1 gain ≥ 15% + sma_ok à tort. Post-DEC-050 : linregress slope
    # (numpy.polyfit deg=1 fallback scipy) + max_pre_pattern_drawdown
    # excluant post-crash recovery (drawdown ~47% > 30% → rejet).
    # ``pre_pattern_uptrend_weeks: 0`` désactive (compat legacy callers).
    pre_pattern_uptrend_weeks: int = 12
    min_slope_pct_per_week: float = 0.005          # +0.5%/sem mini
    max_pre_pattern_drawdown_pct: float = 0.30     # exclus crash ≥ 30%
    # DEC-050.3 module 44 Round 3.3 Item 2 / F2 fix — gate RFC-3
    # appliquée UNIQUEMENT aux pattern_types listés (default ["TA"]).
    # Convention chartiste : TA exige zone ascendante préalable (Miss
    # Monde p.7) ; TB peut être latérale post-bear (consolidation
    # propre suivant rebond), pas besoin uptrend strict.
    apply_to_pattern_types: list[str] = Field(default_factory=lambda: ["TA"])


class FilterBV2LslB2PersonnaliteConfig(_BaseModel):
    """v2.0 LSL — B2 personnalite (barres fortes hebdo pre-consolidation).

    source: Miss_Monde p.3 critere 1 — "des barres de hausses fortes
    en hebdo. Une action possedant des barres de hausse significative
    est une action avec une bonne personnalite". Seuils empiriques.
    """

    enabled_for_ta: bool = True
    enabled_for_tb: bool = True
    min_strong_bars: int = 2
    strong_bar_gain_pct: float = 0.05
    lookback_pre_consolidation_weeks: int = 26


class FilterBV2LslB3PatternTypeConfig(_BaseModel):
    """v2.0 LSL — B3 pattern type detection (TA vs TB).

    source: Miss_Monde p.2 + p.23 — distinction Tasse & Anse vs Tight Base.
    Seuils drawdown empiriques (LSL qualitatif).

    DEC-047bis module 42-bis / RFC-2 — U-shape discriminant Cluster A.
    Tuning simple module 42 (lookback 30→40 + ta_min_drawdown 0.15→0.18)
    insuffisant pour discriminer TA "tasse longue" (avril-déc 2011 =
    ~36 sem, drawdown ~22 %) vs TB latérale serrée. U-shape adds
    3 chartiste criteria : rim equality + cup_bottom middle position.
    """

    ta_min_drawdown: float = 0.15
    tb_max_drawdown: float = 0.10
    consolidation_lookback_weeks: int = 30
    # DEC-047bis module 42-bis / RFC-2 — U-shape discriminant (TA priority).
    ushape_rim_equality_pct: float = 0.05
    ushape_cup_bottom_min_position: float = 0.30
    ushape_cup_bottom_max_position: float = 0.70
    # DEC-050 module 44 / RFC-1 — anse (handle) detector + side-fix F3.
    # source: brief module 44 §1 Bug #1 + LSL Miss_Monde p.7 convention
    # TA = Tasse-ET-Anse. Pre-DEC-050 le _is_ta_ushape ne validait que
    # la tasse (rim + cup_bottom + drawdown) sans exiger la poignée
    # finale. Le _is_ta_handle_present add-on scan une mini-base 2-6
    # sem près de la lèvre droite pré-BO (range/max < 12% + tail_high
    # ≥ right_rim * (1 - rim_proximity)). Kill-switch defensive
    # ta_handle_required: true par défaut, false toggle YAML pour
    # escape hatch over-rejection Round 3.1 propriétaire.
    ta_handle_required: bool = True
    ta_handle_min_weeks: int = 2
    ta_handle_max_weeks: int = 6
    ta_handle_rim_proximity_pct: float = 0.05
    ta_handle_max_range_pct: float = 0.12
    # DEC-050.3 module 44 Round 3.3 Item 4 / F5 — 3-points structurel TA
    # Miss Monde authentique (propriétaire chartiste 2026-05-18).
    # Convention TA : left_rim_cup + right_rim_cup + right_rim_anse
    # doivent TOUS être proches du pivot (Miss_Monde p.7 + clarification
    # propriétaire). Tolérance "rarement parfait mais proche" → 5%
    # default. Kill-switch ``ta_3_points_required`` permet escape hatch
    # Round 3.3.1 over-rejection.
    # Cas brief : résout F4 PPC out-of-distribution (PPC right_rim_anse
    # ne touche pas pivot → 3-points fail → AMBIGUOUS).
    ta_3_points_required: bool = True
    ta_3_points_proximity_pct: float = 0.05  # 5% tolerance (rarement parfait)
    # DEC-051 module 45 / Round 3.4 Item 3 — Bug B fix TB strict authentique.
    # Bug B propriétaire 2026-05-18 : 61/64 Miss Monde post Round 3.3 sont
    # TB classifiées à tort (95%) avec range énorme (cas LOTB.BR 2024-08-30
    # range 31% sur 32 sem = pas TB chartiste). Convention chartiste TB :
    # base latérale serrée range < 12% + BB CV < 5% + durée 4-12 sem.
    # Si TB candidate (drawdown <= tb_max_drawdown) sans ces 3 critères →
    # downgrade AMBIGUOUS. Kill-switch ``tb_authentic_required`` toggle.
    tb_authentic_required: bool = True
    tb_max_range_pct: float = 0.12        # range max consolidation
    tb_max_bb_cv: float = 0.05            # BB width CV strict
    tb_duration_min_weeks: int = 4        # durée min consolidation
    # DEC-051.3 Round 3.4.3 Item 3 — relax 12→32 (empirique PKBK 27 sem,
    # COR.LS 32 sem ground truth). 12 sem chartiste-théorique mais
    # empirique TB réelles 20-32 sem (diagnostic Round 3.4.2 probe).
    tb_duration_max_weeks: int = 32


class FilterBV2LslB4PivotConfig(_BaseModel):
    """v2.0 LSL — B4 pivot horizontal haussier.

    source: 5_elements p.2 element 2 + Miss_Monde commentaires.
    min_touches=2 PRESERVE (DEC-037 Phase 10 acceptance — ADOCIA
    detection). LSL "a de nombreuses reprises" qualitatif ; min=3
    empiriquement re-bloque ADOCIA (verifie Phase 10).

    DEC-046 module 41 / RFC-3 — ``min_pattern_weeks`` reject pivots
    whose touch span is too short to form a proper LSL TA/TB pattern.
    ``None`` (default) preserves legacy v1.1 callers.
    """

    # DEC-050.3 module 44 Round 3.3 Item 1.3 — defaults Pydantic
    # alignés sur YAML (probe Variant E sur ADOC.PA + DBV.PA Sept 2014).
    lookback_weeks: int = 35
    min_touches: int = 2  # DEC-037 preserve — ADOCIA detection
    max_spread_pct: float = 0.15
    min_separation_weeks: int = 5
    min_pattern_weeks: int | None = None
    # NEW DEC-050.3 — placeholder pour futurs callers (déjà supporté par
    # detect_pivot_horizontal kwarg). Les valeurs YAML pilotent en
    # production ; defaults Pydantic restent legacy v1.1 compat.
    # DEC-051 module 45 / Round 3.4 Item 1 — kill-switch algorithm
    # detect_pivot_chartiste vs detect_pivot_horizontal legacy.
    # source: brief Round 3.4 Strategist GO Option B (nouvelle fonction
    # + switch YAML, legacy preservé). 6 hypothèses H1-H6 validées
    # 11/11 cas univers DB audit visuel Étape 1.
    pivot_algorithm: str = "legacy"  # "legacy" | "chartiste"
    chartiste_lookback_max_weeks: int = 52
    chartiste_pre_pattern_weeks: int = 13
    chartiste_pivot_to_sommet_tol_pct: float = 0.05  # H2
    chartiste_c1_max_distance_pct: float = 0.05       # H6
    chartiste_min_touches: int = 2                    # H3
    chartiste_touches_tolerance_pct: float = 0.02


class FilterBV2LslB5BBStablesConfig(_BaseModel):
    """v2.0 LSL — B5 Bandes Bollinger stables.

    source: Miss_Monde p.5 critere 3 — "Les bandes de bollinger
    doivent etre stables (evoluent a l'horizontal)". Refonte vs v1.1
    qui utilisait BB width <= 20e percentile (mon invention).
    Implementation pente SMA20 + cv BB width sur fenetre.
    """

    sma20_slope_max_abs_pct_per_week: float = 0.01
    bb_width_stability_window_weeks: int = 6
    bb_width_stability_cv_max: float = 0.20
    bb_width_stability_cv_max_tb: float = 0.10
    enabled_for_ta: bool = True
    enabled_for_tb: bool = True


class FilterBV2LslB6MicroBaseConfig(_BaseModel):
    """v2.0 LSL — B6 micro base serree (TA seulement, TB exempt).

    source: Miss_Monde p.4 critere 2 + 5_elements p.3 element 3 +
    5_elements p.6 — "Dans le cas Tight Base, la presence d'une
    micro base n'est pas requise". Amplitude relative au pivot.
    """

    amplitude_micro_base_max_pct: float = 0.05
    enabled_for_ta: bool = True
    enabled_for_tb: bool = False
    distance_pivot_max_pct: float = 0.03


class FilterBV2LslConfig(_BaseModel):
    """v2.0 LSL — Filter B Miss Monde pattern (TA + TB)."""

    b1_trend: FilterBV2LslB1TrendConfig = FilterBV2LslB1TrendConfig()
    b2_personnalite: FilterBV2LslB2PersonnaliteConfig = (
        FilterBV2LslB2PersonnaliteConfig()
    )
    b3_pattern_type: FilterBV2LslB3PatternTypeConfig = (
        FilterBV2LslB3PatternTypeConfig()
    )
    b4_pivot: FilterBV2LslB4PivotConfig = FilterBV2LslB4PivotConfig()
    b5_bb_stables: FilterBV2LslB5BBStablesConfig = FilterBV2LslB5BBStablesConfig()
    b6_micro_base: FilterBV2LslB6MicroBaseConfig = FilterBV2LslB6MicroBaseConfig()


class FilterCV2LslConfig(_BaseModel):
    """v2.0 LSL — Filter C breakout validation.

    source: 5_elements p.4 elements 4-5 + Miss_Monde p.5 critere 5 +
    Breakouts complet + Sizer_le_R p.4 (regle 1/1). c3 body
    assoupli 0.40 (LSL qualitatif "belle chandelle") vs v1.1 0.60.
    """

    c1_close_above_pivot_min_pct: float = 0.005
    c2_volume_min_ratio_vs_ma20: float = 1.5
    c3_body_to_range_min: float = 0.40
    c3_body_to_mean_min_ratio: float = 1.0
    c4_use_relative_1_1_rule: bool = True
    c4_micro_base_lookback_days: int = 5
    c4_tolerance_pct: float = 0.0


class FilterDV2LslConfig(_BaseModel):
    """v2.0 LSL — Filter D exclusions (reduit vs v1.1).

    source: Sizer_le_R p.11-12 (regle -1.5) + Miss_Monde p.14 F.RAMA
    (liquidite minimum). SUPPRESSIONS vs v1.1 : d1 climax (LSL = exit),
    d2 earnings (LSL = catalyseur), d4/d5 (extra-LSL).
    """

    d3_use_relative_minus_1_5_rule: bool = True
    d3_adjust_to_nearest_pattern_low: bool = True
    d6_min_avg_volume_20d_eur: int = 50000


class ScoringWeightsBConfig(_BaseModel):
    """v2.0_scoring — Filter B weights (60 pts max).

    source: brief module 39 v2.0 §3.2 + Miss_Monde p.7 LSL qualitatif
    multi-criteres "sans pour autant en exiger une forme parfaite".
    """

    b1_trend: int = 10
    b2_personnalite: int = 10
    b3_pattern_type: int = 10
    b4_pivot: int = 10
    b5_bb_stables: int = 10
    b6_micro_base: int = 10


class ScoringWeightsCConfig(_BaseModel):
    """v2.0_scoring — Filter C weights (30 pts max).

    source: brief module 39 v2.0 §3.3.
    """

    c1_close_above: int = 10
    c2_volume: int = 10
    c3_candle: int = 5
    c4_distance_pivot: int = 5


class ScoringWeightsDConfig(_BaseModel):
    """v2.0_scoring — Filter D weights (10 pts max).

    source: brief module 39 v2.0 §3.4.
    """

    d6_liquidity: int = 10


class ScoringBonusMalusConfig(_BaseModel):
    """v2.0_scoring — Bonus/Malus (+/-10 pts).

    source: brief module 39 v2.0 §3.5 + module 37septies cluster C
    Corticeira faux positif point haut (malus parabolic).
    """

    bonus_ta_1bis: int = 5
    bonus_tb_compression: int = 5
    malus_parabolic: int = 10
    parabolic_pre_base_gain_pct: float = 0.30
    parabolic_pre_base_window_weeks: int = 24
    tb_compression_cv_max: float = 0.20
    ta_1bis_strong_bars_min: int = 1
    ta_1bis_lookback_weeks: int = 4


class ScoringLevelsConfig(_BaseModel):
    """v2.0_scoring — Score thresholds for UI badges.

    source: brief module 39 v2.0 §3.6.
    """

    miss_monde_quasi_parfaite: int = 90
    bonne_opportunite: int = 75
    partielle: int = 60


class ScoringConfig(_BaseModel):
    """v2.0_scoring — root scoring config.

    source: brief module 39 v2.0 §3.7 + Jean-Yves mandat scoring
    2026-05-15. Pondérations 60/30/10 + bonus/malus calibrées sur
    11 exemples canoniques DEC-042.
    """

    enabled: bool = True
    total_max: int = 100
    filter_b_weights: ScoringWeightsBConfig = ScoringWeightsBConfig()
    filter_c_weights: ScoringWeightsCConfig = ScoringWeightsCConfig()
    filter_d_weights: ScoringWeightsDConfig = ScoringWeightsDConfig()
    bonus_malus: ScoringBonusMalusConfig = ScoringBonusMalusConfig()
    levels: ScoringLevelsConfig = ScoringLevelsConfig()


class BreakoutValidationConfig(_BaseModel):
    """v2.0 LSL — Breakout validation (rim recovery pré-BO).

    DEC-050 module 44 / RFC-2 — Bug #2 brief : convention LSL exige
    que la lèvre droite revienne près du pivot (= début zone
    ascendante) et forme une mini-base ``rim_recovery_pre_bo_weeks``
    AVANT le breakout. Sans cette validation, n'importe quel rebound
    post-cup_bottom est faussement BO TA.

    Cas brief : PPC 2014-03-14 pivot 17.52€, lèvre droite ~17.0€
    (50¢ en-dessous, > tolerance 3%), puis BO direct à 19.14€ sans
    mini-base anse. Post-DEC-050 : ``_validate_rim_recovery`` retourne
    False → ``compute_signal_score`` downgrade ``pattern_type``
    AMBIGUOUS (cohérent RFC-1 chartiste-fidèle).

    Kill-switch defensive ``rim_recovery_required: true`` par défaut
    (chartiste-fidèle). Toggle False disponible YAML escape hatch
    Round 3.1 propriétaire si over-rejection légitimes constatée.
    """

    rim_recovery_required: bool = True
    rim_recovery_pre_bo_weeks: int = 3
    rim_recovery_tolerance_pct: float = 0.03


class ClusterDedupConfig(_BaseModel):
    """v2.0 LSL-faithful charter — déduplication clusters temporels.

    DEC-049 module 43 / RFC-3 — fenêtre adaptive par pattern_type.

    Convention LSL : 1 trade par BO confirmé, N-1 signaux consécutifs =
    follow-throughs algorithmiques (pas re-entrées). Le helper
    :func:`trader_bot.state.cluster_dedup.compute_cluster_root_id`
    lit ``window_weeks_by_pattern_type`` pour décider si un signal
    nouveau est racine ou follow-up d'une racine existante.

    source: finding empirique propriétaire 2026-05-17 (inbox-trader
    line 13601) : Cluster B nov 2013 = 11 sem TB (fenêtre 8w couvre
    majorité), Cluster C COR.LS 2014-2015 = 16 sem TA avec gaps.
    """

    enabled: bool = True
    window_weeks_by_pattern_type: dict[str, int] = Field(
        default_factory=lambda: {
            "TB": 8,
            "TA": 16,
            "AMBIGUOUS": 8,
            "default": 8,
        },
    )


class CharterV2LslConfig(_BaseModel):
    """v2.0 LSL-faithful charter root config.

    source: docs/audits/comparison_charter_v1.1_vs_LSL_formation.md
    + 7 PDFs LSL formation. Pattern source-traceability strict.
    """

    filter_a_market_health: FilterAV2LslConfig = FilterAV2LslConfig()
    filter_b_pattern: FilterBV2LslConfig = FilterBV2LslConfig()
    filter_c_breakout: FilterCV2LslConfig = FilterCV2LslConfig()
    filter_d_exclusions: FilterDV2LslConfig = FilterDV2LslConfig()
    scoring: ScoringConfig | None = None
    # DEC-049 module 43 / RFC-3 — déduplication clusters temporels.
    cluster_dedup: ClusterDedupConfig = ClusterDedupConfig()
    # DEC-050 module 44 / RFC-2 — rim recovery validator pré-BO.
    breakout_validation: BreakoutValidationConfig = BreakoutValidationConfig()


# --- FILTER C -------------------------------------------------------------
class FilterCDistanceCheck(_BaseModel):
    threshold_low_pct: float = 0.05
    threshold_high_pct: float = 0.08
    last_2d_range_max_pct: float = 0.02


class FilterCBreakoutConfig(_BaseModel):
    c4_distance_check: FilterCDistanceCheck = FilterCDistanceCheck()


# --- FILTER D -------------------------------------------------------------
class FilterDClimaxRun(_BaseModel):
    consecutive_up_weeks: int = 6
    gain_max_pct: float = 0.50


class FilterDEarnings(_BaseModel):
    days_buffer: int = 7
    fail_closed_if_unknown: bool = True


class FilterDDistance(_BaseModel):
    min_pct: float = 0.02
    max_pct: float = 0.08


class FilterDLiquidity(_BaseModel):
    min_avg_volume_20d: int = 500_000


class FilterDMinPrice(_BaseModel):
    min_close_usd: float = 10.0


class FilterDMacroBlackout(_BaseModel):
    fomc_buffer_hours: int = 48
    nfp_buffer_hours: int = 24
    election_buffer_days: int = 14


class FilterDExclusionsConfig(_BaseModel):
    d1_no_climax_run: FilterDClimaxRun = FilterDClimaxRun()
    d2_no_earnings_imminent: FilterDEarnings = FilterDEarnings()
    d3_distance_in_range: FilterDDistance = FilterDDistance()
    d4_min_liquidity: FilterDLiquidity = FilterDLiquidity()
    d5_min_price: FilterDMinPrice = FilterDMinPrice()
    d6_no_macro_blackout: FilterDMacroBlackout = FilterDMacroBlackout()


# --- Indicators -----------------------------------------------------------
class IndicatorsConfig(_BaseModel):
    sma_weekly_short: int = 20
    sma_weekly_long: int = 50
    sma_daily_short: int = 20
    sma_daily_long: int = 50
    bb_period: int = 20
    bb_num_std: float = 2.0
    bb_width_lookback_weeks: int = 60
    bb_width_percentile: float = 0.20


# --- Trade levels (entry / stop / take-profit) ---------------------------
class TradeLevelsEntry(_BaseModel):
    reference_pct_above_close: float = 0.005


class TradeLevelsEntryMax(_BaseModel):
    """1/1 rule — Monday-open ceiling for PENDING -> OPEN_RISK.

    The Phase 3 execution model (state_machine_design.md §2.3) rejects
    a Monday-open price strictly above ``entry_max`` to enforce the
    "1/1" rule from the formation: the breakout entry stays valid only
    if Monday's open price has not added more than the micro-base
    amplitude above the pivot. ``lookback_daily_bars`` (K) is the
    window of business-day bars strictly preceding the breakout candle
    over which the micro-base low is taken.
    """

    lookback_daily_bars: int = Field(default=10, ge=3, le=60)


class TradeLevelsStopLossClose(_BaseModel):
    """Stop formula when the breakout candle is *close* to the pivot."""

    formula: str = ""  # descriptive; not consumed by code
    r_buffer_factor: float = 0.25


class TradeLevelsStopLossFar(_BaseModel):
    """Stop formula when the breakout candle is *far* from the pivot."""

    pivot_factor: float = 0.985


class TradeLevelsStopLoss(_BaseModel):
    if_close_to_pivot: TradeLevelsStopLossClose = TradeLevelsStopLossClose()
    if_far_from_pivot: TradeLevelsStopLossFar = TradeLevelsStopLossFar()


class TakeProfitTarget(_BaseModel):
    r_multiple: float
    action: str = ""
    sell_fraction: float | None = None


class TradeLevelsTakeProfit(_BaseModel):
    r1: TakeProfitTarget = TakeProfitTarget(
        r_multiple=1.0, action="sell 50%", sell_fraction=0.50
    )
    r2: TakeProfitTarget = TakeProfitTarget(
        r_multiple=2.0, action="move stop to BE"
    )
    r3_plus: dict[str, Any] = Field(default_factory=dict)


class TradeLevelsConfig(_BaseModel):
    entry: TradeLevelsEntry = TradeLevelsEntry()
    entry_max: TradeLevelsEntryMax = TradeLevelsEntryMax()
    stop_loss: TradeLevelsStopLoss = TradeLevelsStopLoss()
    take_profit: TradeLevelsTakeProfit = TradeLevelsTakeProfit()


# --- Sizing ---------------------------------------------------------------
class SizingConfig(_BaseModel):
    risk_per_trade_pct: float = 0.007
    no_fallback_eurusd: bool = True


# --- Score ----------------------------------------------------------------
class ScoreConfig(_BaseModel):
    """Caps used by ``compute_score`` to clamp components to [0, 1]."""

    volume_ratio_ceiling: float = 4.0
    momentum_gain_ceiling: float = 1.0
    mm_align_range_ceiling_pct: float = 0.03


# --- Exit engine (Phase 3b — Q5 weekly stairs + state machine) ------------
class ExitEngineConfig(_BaseModel):
    """Parameters consumed by the exit engine (modules 2-5/14).

    The full anticipated structure is laid out in
    ``docs/q5_weekly_stairs_design.md`` §12.2. This model is built up
    incrementally as each sub-module ships — start with what
    ``swing_lows.py`` (module 2) needs, the rest land with their
    respective modules (``regimes.py``, ``state_machine.py``,
    ``exit_engine.py``). Adding a new field here is intentionally
    cheap: the model is open for extension, never closed.

    Attributes:
        swing_low_k_max: Lookback window (in weekly bars, exclusive of
            the validating bar) for the swing-low detector — Q5.10
            locked default 5. Bounds: ``ge=2`` (k_max=1 makes the
            window trivially a single candidate); ``le=20`` (≈ 5
            months of weekly bars, beyond which the level is
            structural resistance handled by ``pivot.py``).
        hyper_climax_amp_3w: HYPER branch 1 threshold — max-min
            amplitude over 3 weekly bars (in R-units). Default 4.5
            per spec §6.2. Strict ``>`` per REG-Q1.
        hyper_climax_bar_threshold_r: HYPER branch 2 first conjunct —
            bar T range in R-units. Default 3.0.
        hyper_climax_gain_2w: HYPER branch 2 second conjunct —
            directional close-to-close gain over 2 weeks **ending at
            T-1** (i.e. closes T-3 → T-1, T excluded), in R-units.
            Default 4.5. Q5.14 v2 lock — earlier specs used an
            ``amp_R``-based metric that was monotone in N and
            therefore subsumed by branch 1 (``amplitude_R(3)``); the
            v1.2 rectification switches to a directional gain
            anchored before T to break that monotonicity.
        climax_amp_4w: CLIMAX threshold — max-min amplitude over 4
            weekly bars (in R-units). Default 3.5.
        gap_open_threshold_r: Q5.4-bis — magnitude (in R-units) of an
            open-vs-prior-level gap that triggers ``apply_gap_at_open``
            to execute at the opening price (favourable or
            unfavourable). Default 0.5.
        stop_physical_r_offset: Q5.5 — offset (in R-units) below the
            triggering bar's low when the state machine places a
            physical stop after a stop traversal. ``physical_stop =
            low - stop_physical_r_offset * r_initial``. Default 0.25.
        dormant_window_recent_weeks: Q5.12 — size (weekly bars) of
            the *recent* window whose progression in R-units is
            compared against the *previous* window. Default 12.
        dormant_window_previous_weeks: Q5.12 — size (weekly bars) of
            the *previous* window. Default 12. With both windows at
            12 weeks, dormancy needs 24 weekly bars of history.
        dormant_progression_r: Q5.12 — progression threshold in
            R-units below which the trade is considered dormant
            and exited at the Friday close. Default 0.5.
        dormant_min_phase: Q5.12 — informational only. The minimum
            phase from which dormancy is evaluated. Hard-coded in
            ``exit_engine._check_dormant`` as ``{P3, P4}``; relax
            this YAML field together with the implementation if you
            want dormancy to apply earlier.
    """

    swing_low_k_max: int = Field(default=5, ge=2, le=20)
    hyper_climax_amp_3w: float = Field(default=4.5, gt=0)
    hyper_climax_bar_threshold_r: float = Field(default=3.0, gt=0)
    hyper_climax_gain_2w: float = Field(default=4.5, gt=0)
    climax_amp_4w: float = Field(default=3.5, gt=0)
    # State machine (Phase 3b module 4 — q5_weekly_stairs §8.3 + Q5.4-bis + Q5.5).
    gap_open_threshold_r: float = Field(default=0.5, gt=0)
    stop_physical_r_offset: float = Field(default=0.25, gt=0)
    # Exit engine — dormant Q5.12 (Phase 3b module 5).
    dormant_window_recent_weeks: int = Field(default=12, ge=4, le=52)
    dormant_window_previous_weeks: int = Field(default=12, ge=4, le=52)
    dormant_progression_r: float = Field(default=0.5, ge=0.0)
    dormant_min_phase: str = Field(default="P3", pattern=r"^P[0-4]$")


# ---------------------------------------------------------------------------
# Portfolio engine — Phase 3b module 9
# ---------------------------------------------------------------------------
class PortfolioConfig(_BaseModel):
    """Portfolio engine parameters (B3.5 + INV-P1).

    Inherits from :class:`_BaseModel` (``extra="ignore"``,
    ``frozen=True``), like all other strategy configs.

    INV-P1 (validator): ``risk_per_trade_pct x max_positions ≤ 6 %``.
    Theoretical maximum drawdown for a moderate profile — beyond this
    the simultaneous catastrophe risk is unacceptable.

    Attributes:
        initial_capital_eur: Fixed reference capital (B3.5).
        max_positions: Maximum concurrent open positions
            (INV-P1 factor).
        max_exposure_pct: Hard exposure ceiling, % of capital.
        risk_per_trade_pct: 1R budget, % of capital (INV-P1 factor).
        selection_seed: Seed for deterministic tie-break (INV-P4).
        exposure_buffer_pct: Safety buffer below ``max_exposure_pct``.
            Default 0.0 (no buffer Phase 3b). Re-instruct via YAML
            if backtest reveals frequent overshoots > 35 %.
    """

    initial_capital_eur: float = Field(default=10000.0, gt=0)
    max_positions: int = Field(default=6, ge=1, le=20)
    max_exposure_pct: float = Field(default=30.0, gt=0, le=100)
    risk_per_trade_pct: float = Field(default=1.0, gt=0, le=10)
    selection_seed: int = Field(default=42, ge=0)
    exposure_buffer_pct: float = Field(default=0.0, ge=0.0, le=10.0)

    @model_validator(mode="after")
    def _check_inv_p1(self) -> PortfolioConfig:
        total_risk_pct = self.risk_per_trade_pct * self.max_positions
        if total_risk_pct > 6.0:
            msg = (
                f"INV-P1 violated: risk_per_trade_pct x max_positions "
                f"= {total_risk_pct:.2f}% > 6.0% "
                f"(theoretical max drawdown for moderate profile)"
            )
            raise ValueError(msg)
        return self


# ---------------------------------------------------------------------------
# Top-level
# ---------------------------------------------------------------------------
class StrategyConfig(_BaseModel):
    """Typed strategy configuration view."""

    strategy_id: str
    description: str = ""
    horizon: str = ""
    timeframe_signal: str = "weekly"
    timeframe_execution: str = "daily"

    filter_a_macro: FilterAConfig = FilterAConfig()
    filter_b_pattern: FilterBPatternConfig = FilterBPatternConfig()
    filter_c_breakout: FilterCBreakoutConfig = FilterCBreakoutConfig()
    filter_d_exclusions: FilterDExclusionsConfig = FilterDExclusionsConfig()
    # v2.0 LSL-faithful charter (DEC-040 module 37bis). Optional —
    # populated only when loading configs/strategy_shl_us_v2.0.yaml.
    # When None, all evaluate_filter_* called with charter_version="v2.0"
    # fall back to module defaults from the typed configs above.
    charter_v2_lsl: CharterV2LslConfig | None = None
    indicators: IndicatorsConfig = IndicatorsConfig()
    sizing: SizingConfig = SizingConfig()
    trade_levels: TradeLevelsConfig = TradeLevelsConfig()
    score: ScoreConfig = ScoreConfig()
    exit_engine: ExitEngineConfig = ExitEngineConfig()
    portfolio: PortfolioConfig = PortfolioConfig()
    # Legacy catch-all for unmodelled portfolio_rules YAML keys
    # (max_per_sector, drawdown_alerts.* — Phase 5 placeholders).
    # The typed ``portfolio`` field above is what module 9 actually
    # consumes ; this dict stays for backward-compat (Surface #2 alpha-1).
    portfolio_rules: dict[str, Any] = Field(default_factory=dict)
    exit_logic: dict[str, Any] = Field(default_factory=dict)

    # Raw payload kept for keys we have not modelled yet (descriptive
    # filter strings, exit weekly stairs, etc.). Code that needs them
    # reads from here to keep migration to fully-modelled config painless.
    raw: dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Loader
# ---------------------------------------------------------------------------
def load_strategy_config(
    path: str | Path = DEFAULT_CONFIG_PATH,
) -> StrategyConfig:
    """Load and validate the strategy YAML.

    Args:
        path: Path to ``strategy_shl_us_v1.1.yaml``. Defaults to the
            repo's standard location.

    Returns:
        A frozen :class:`StrategyConfig` instance.

    Raises:
        FileNotFoundError: If the YAML is missing.
        pydantic.ValidationError: If a typed field has the wrong shape.
    """
    p = Path(path)
    if not p.is_file():
        msg = f"strategy config not found: {p}"
        raise FileNotFoundError(msg)
    payload = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    payload.setdefault("raw", {}).update(payload)
    return StrategyConfig(**payload)


__all__ = [
    "DEFAULT_CONFIG_PATH",
    # v2.0 LSL-faithful (DEC-040 module 37bis)
    "CharterV2LslConfig",
    "ClusterDedupConfig",
    "FilterAA3Config",
    "FilterAA3PivotDefinition",
    "FilterAConfig",
    "FilterAV2LslConfig",
    "FilterBB1Config",
    "FilterBB3CleanPivotConfig",
    "FilterBB3PivotParams",
    "FilterBB4Params",
    "FilterBB4TightMicroBaseConfig",
    "FilterBPatternConfig",
    "FilterBV2LslB1TrendConfig",
    "FilterBV2LslB2PersonnaliteConfig",
    "FilterBV2LslB3PatternTypeConfig",
    "FilterBV2LslB4PivotConfig",
    "FilterBV2LslB5BBStablesConfig",
    "FilterBV2LslB6MicroBaseConfig",
    "FilterBV2LslConfig",
    "FilterCBreakoutConfig",
    "FilterCV2LslConfig",
    "FilterDExclusionsConfig",
    "FilterDV2LslConfig",
    "IndicatorsConfig",
    "ScoreConfig",
    "ScoringBonusMalusConfig",
    "ScoringConfig",
    "ScoringLevelsConfig",
    "ScoringWeightsBConfig",
    "ScoringWeightsCConfig",
    "ScoringWeightsDConfig",
    "SizingConfig",
    "StrategyConfig",
    "TakeProfitTarget",
    "TradeLevelsConfig",
    "TradeLevelsEntry",
    "TradeLevelsStopLoss",
    "TradeLevelsStopLossClose",
    "TradeLevelsStopLossFar",
    "TradeLevelsTakeProfit",
    "load_strategy_config",
]
