"""v2.0_scoring — Signal scoring 0-100 multi-critères (module 39 v2.0 / DEC-044).

source : brief `docs/briefs/brief_module_39_signals_scoring_tradingview_v2_0.md`
+ Jean-Yves mandat scoring 2026-05-15 + LSL Miss_Monde p.7 « Il faut donc
sélectionner les actions qui ont, certes, ces 4 critères, mais sans pour
autant en exiger une forme parfaite. »

Architecture (RFC-1 GO 2026-05-15) : coexiste avec `evaluate_filter_*_v2`
boolean (mode `charter_version="v2.0"`) ; les fonctions scorées
``evaluate_filter_*_v2_scored`` sont appelées explicitement par les
consommateurs scoring (signals persistence, dashboard endpoints,
backfill script). PAS de dispatcher interne dans ``filters.py``.

Pondération : Filter B 60 pts + Filter C 30 pts + Filter D 10 pts +
bonus/malus ±10 pts → score_total clampé [0, ``scoring.total_max``]
(default 100, lu depuis YAML — DEC-050 module 44 / RFC-4 fix Bug #4 :
pré-DEC-050 le clamp hardcodé était 110 alors que YAML
``scoring.total_max: 100`` était ignoré, d'où 9 racines DB legacy
103-105 affichées "103/100" trompeur).

Niveaux : ≥ 90 quasi-parfaite, 75-89 bonne, 60-74 partielle, < 60 faible.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from trader_bot.strategy.config import ScoringConfig, StrategyConfig
from trader_bot.strategy.filters_v2_lsl import (
    _detect_pattern_type,
    _v2_cfg,
    _validate_rim_recovery,
    _validate_ta_3_points_on_pivot,
)
from trader_bot.strategy.pattern_dates import (
    AnnotationDates as _AnnotationDatesFromPatternDates,
)
from trader_bot.strategy.pattern_dates import (
    compute_annotation_dates as _compute_annotation_dates_pattern,
)
from trader_bot.strategy.types import Pivot
from trader_bot.utils.logging import logger

LEVEL_QUASI_PARFAITE = "miss_monde_quasi_parfaite"
LEVEL_BONNE = "bonne_opportunite"
LEVEL_PARTIELLE = "partielle"
LEVEL_FAIBLE = "faible"


@dataclass(frozen=True, slots=True)
class CriterionScore:
    """One scoring criterion outcome.

    Attributes:
        name: criterion key (``"b1"``, ``"b2"``, ..., ``"d6"``,
            ``"bonus_ta_1bis"``, ``"bonus_tb_compression"``,
            ``"malus_parabolic"``).
        score: integer score awarded (0..max_score).
        max_score: maximum possible for this criterion (e.g. 10 for b1,
            5 for c3, etc.). Malus criteria use negative scores.
        value: raw numeric/categorical measurement
            (e.g. gain pct, touches count, pattern_type string).
        reason: short human-readable explanation.
    """

    name: str
    score: int
    max_score: int
    value: Any
    reason: str


@dataclass(frozen=True, slots=True)
class FilterScoreBreakdown:
    """Subscore for one filter (B/C/D)."""

    filter_name: str
    score: int
    max_score: int
    criteria: tuple[CriterionScore, ...]


# DEC-047 module 42 / RFC-6 — ``AnnotationDates`` moved to
# ``strategy/pattern_dates.py`` (Items 2/3/4 fusion). Re-exported here
# for backward compat with callers importing from scoring.py.
AnnotationDates = _AnnotationDatesFromPatternDates


@dataclass(frozen=True, slots=True)
class SignalScore:
    """Complete scoring breakdown for a signal — RFC-7 schema.

    Attributes:
        score_total: 0..110 with bonus/malus applied.
        score_filter_b: 0..60.
        score_filter_c: 0..30.
        score_filter_d: 0..10.
        score_bonus: 0..10 (positive, added to total).
        score_malus: 0..10 (positive value, subtracted from total).
        level: ``LEVEL_QUASI_PARFAITE`` / ``LEVEL_BONNE`` /
            ``LEVEL_PARTIELLE`` / ``LEVEL_FAIBLE``.
        breakdown: full list of every criterion evaluated (B + C + D +
            bonus + malus). The schema is documented in
            ``state/persistence.py`` for the SQLite
            ``signals.score_breakdown_json`` column.
        annotation_dates: ISO dates for LWC chart annotations
            (DEC-045 module 40 v2.0 / RFC-1).
    """

    score_total: int
    score_filter_b: int
    score_filter_c: int
    score_filter_d: int
    score_bonus: int
    score_malus: int
    level: str
    breakdown: tuple[CriterionScore, ...] = field(default_factory=tuple)
    annotation_dates: AnnotationDates = field(
        default_factory=lambda: AnnotationDates(
            None, None, None, None, None, None,
        ),
    )

    def to_json(self) -> str:
        """Serialize to the canonical RFC-7 schema for SQLite storage."""
        payload: dict[str, Any] = {}
        for crit in self.breakdown:
            payload[crit.name] = {
                "score": crit.score,
                "max_score": crit.max_score,
                "value": _json_safe(crit.value),
                "reason": crit.reason,
            }
        payload["total"] = self.score_total
        payload["level"] = self.level
        payload["score_filter_b"] = self.score_filter_b
        payload["score_filter_c"] = self.score_filter_c
        payload["score_filter_d"] = self.score_filter_d
        payload["score_bonus"] = self.score_bonus
        payload["score_malus"] = self.score_malus
        return json.dumps(payload, ensure_ascii=False, sort_keys=True)


def _json_safe(value: Any) -> Any:
    """Coerce numpy / pandas scalar types to native Python for JSON."""
    if value is None:
        return None
    if isinstance(value, bool | int | str):
        return value
    if isinstance(value, float):
        return value
    if hasattr(value, "item"):
        return value.item()
    return str(value)


def _resolve_scoring_cfg(config: StrategyConfig) -> ScoringConfig:
    """Return ``config.charter_v2_lsl.scoring`` or defaults."""
    v2 = _v2_cfg(config)
    return v2.scoring or ScoringConfig()


# ===========================================================================
# Filter B scoring (60 pts) — 6 criteria x 10 pts
# ===========================================================================
def evaluate_filter_b_v2_scored(
    weekly: pd.DataFrame,
    daily: pd.DataFrame,
    *,
    config: StrategyConfig,
    ref_date: pd.Timestamp,
    pivot_detector: Any = None,
) -> FilterScoreBreakdown:
    """v2.0_scoring — Filter B Miss Monde pattern scored 0-60.

    Each criterion graded 0/5/10 per brief §3.2:
        b1 trend haussière — 0 si gain<5% / 5 si 5-15% / 10 si >15%
        b2 personnalité — 0 si 0 barres / 5 si 1 / 10 si ≥2
        b3 pattern type — 10 TA/TB / 5 zone grise / 0 non classifié
        b4 pivot — 0 si <2 touches / 5 si 2 / 10 si ≥3
        b5 BB stables — 0 si slope >2%/sem / 5 si 1-2% / 10 si <1%
        b6 micro base — 10 si <5% / 7 si 5-15% / 5 si 15-30% / 0 si >30%
    """
    v2 = _v2_cfg(config)
    cfg_b = v2.filter_b_pattern
    scoring = _resolve_scoring_cfg(config)
    weights = scoring.filter_b_weights

    criteria: list[CriterionScore] = []

    # DEC-050.3 module 44 Round 3.3 Item 2 — F2 fix : `_detect_pattern_type`
    # appelé AVANT `_score_b1_trend` pour passer `pattern_type` au
    # scoring b1. La gate RFC-3 pre-pattern uptrend (DEC-050) est
    # appliquée UNIQUEMENT pour `pattern_type=TA` (convention chartiste
    # LSL : TB peut être latérale post-bear, pas besoin d'uptrend strict).
    pattern = _detect_pattern_type(weekly, ref_date, cfg_b.b3_pattern_type)

    # B1 — trend haussière (gate RFC-3 conditionnée sur pattern_type)
    b1_score, b1_value, b1_reason = _score_b1_trend(
        weekly, ref_date, cfg_b.b1_trend, weights.b1_trend,
        pattern_type=pattern.pattern_type,
    )
    criteria.append(CriterionScore(
        name="b1", score=b1_score, max_score=weights.b1_trend,
        value=b1_value, reason=b1_reason,
    ))

    # B3 — pattern type scoring (pattern déjà détecté ci-dessus)
    b3_score, b3_reason = _score_b3_pattern_type(
        pattern, cfg_b.b3_pattern_type, weights.b3_pattern_type,
    )
    criteria.append(CriterionScore(
        name="b3", score=b3_score, max_score=weights.b3_pattern_type,
        value={"pattern_type": pattern.pattern_type,
               "drawdown_pct": pattern.max_drawdown},
        reason=b3_reason,
    ))

    # B2 — personnalité (barres fortes)
    b2_score, b2_value, b2_reason = _score_b2_personnalite(
        weekly, ref_date, cfg_b.b2_personnalite, weights.b2_personnalite,
    )
    criteria.append(CriterionScore(
        name="b2", score=b2_score, max_score=weights.b2_personnalite,
        value=b2_value, reason=b2_reason,
    ))

    # B4 — pivot horizontal
    # DEC-046bis / RFC-1 — propagate ref_date so the detector scans
    # the pre-BO lookback window (was a silent bug in DEC-044 masked
    # by lookback=78 ; rendered observable by DEC-046 lookback=32).
    b4_score, b4_value, b4_reason = _score_b4_pivot(
        weekly, pivot_detector, weights.b4_pivot,
        ref_date=ref_date,
    )
    criteria.append(CriterionScore(
        name="b4", score=b4_score, max_score=weights.b4_pivot,
        value=b4_value, reason=b4_reason,
    ))

    # B5 — BB stables
    b5_score, b5_value, b5_reason = _score_b5_bb_stables(
        weekly, ref_date, cfg_b.b5_bb_stables, weights.b5_bb_stables,
    )
    criteria.append(CriterionScore(
        name="b5", score=b5_score, max_score=weights.b5_bb_stables,
        value=b5_value, reason=b5_reason,
    ))

    # B6 — micro base (TA-graded; TB gets full marks per LSL exempt)
    pivot_val: float | None = None
    if isinstance(b4_value, dict):
        pivot_val = b4_value.get("pivot_value")
    b6_score, b6_value, b6_reason = _score_b6_micro_base(
        daily, ref_date, pivot_val, cfg_b.b6_micro_base,
        weights.b6_micro_base, pattern_type=pattern.pattern_type,
    )
    criteria.append(CriterionScore(
        name="b6", score=b6_score, max_score=weights.b6_micro_base,
        value=b6_value, reason=b6_reason,
    ))

    total = sum(c.score for c in criteria)
    max_total = sum(c.max_score for c in criteria)
    return FilterScoreBreakdown(
        filter_name="FILTER_B_V2_LSL_SCORED",
        score=total, max_score=max_total,
        criteria=tuple(criteria),
    )


def _score_b1_trend(
    weekly: pd.DataFrame, ref_date: pd.Timestamp, cfg: Any, max_score: int,
    *,
    pattern_type: str | None = None,
) -> tuple[int, dict[str, Any], str]:
    """Score b1 0/5/10 based on gain over trend_duration_min_weeks.

    Brief §3.2 : <5% → 0 / 5-15% → max/2 / >15% → max.

    DEC-050 module 44 / RFC-3 — b1 reinforcement (Bug #3 brief).
    Le brief module 44 §2 Item 5 référence cette fonction comme
    ``_score_b1_zone_ascendante`` ; le nom réel ``_score_b1_trend``
    est conservé (alignement Strategist GO Round 3 — cohérence
    anglaise + concision + 0 impact externe car appelée uniquement
    depuis ``compute_signal_score``).

    NEW (DEC-050) : avant le scoring final gain-based, on valide la
    zone ascendante pré-pattern sur ``pre_pattern_uptrend_weeks``
    (default 12). REJET si slope (numpy.polyfit deg=1) < seuil
    ``min_slope_pct_per_week`` OU drawdown pré-pattern >
    ``max_pre_pattern_drawdown_pct`` (exclus post-crash recovery
    type JEN.BR 2021 = 36→19→30€ avec drawdown 47%).

    ``pre_pattern_uptrend_weeks: 0`` désactive le renforcement
    (compat legacy callers / tests fixture v1.1 pre-DEC-050).

    DEC-050.3 Round 3.3 Item 2 / F2 fix — Le gate RFC-3 est appliqué
    UNIQUEMENT pour ``pattern_type=TA`` (convention chartiste LSL :
    TA = Tasse-Anse exige zone ascendante préalable durable
    Miss_Monde p.7 ; TB = Tight Base peut être latérale post-bear
    sans uptrend strict, e.g. PKBK Jan 2014 = consolidation propre
    suivant rebond, slope pré-base -0.12%/w est légitime). Le YAML
    ``apply_to_pattern_types`` permet de configurer la liste des
    pattern_types soumis au gate (default ``["TA"]``). Pour
    rétrocompat tests v1.1 ou ``pattern_type=None``, le gate
    s'applique aussi (preserve legacy behavior).
    """
    sub = weekly.loc[weekly.index <= ref_date]
    duration = cfg.trend_duration_min_weeks
    if len(sub) < duration + 50:
        return 0, {"gain_pct": None}, "insufficient history for SMA50 + trend"
    if len(sub) < duration + 1:
        return 0, {"gain_pct": None}, "insufficient history for gain"

    sma20 = sub["close"].rolling(20).mean()
    sma50 = sub["close"].rolling(50).mean()
    sma_ok = bool(sma20.iloc[-1] > sma50.iloc[-1])

    gain = (
        float(sub["close"].iloc[-1]) - float(sub["close"].iloc[-duration - 1])
    ) / float(sub["close"].iloc[-duration - 1])

    if not sma_ok:
        return 0, {"gain_pct": gain, "sma_ok": False}, (
            f"SMA20 not above SMA50 (gain {gain * 100:.1f}%)"
        )

    # DEC-050 module 44 / RFC-3 — pre-pattern uptrend gate.
    # DEC-050.3 Round 3.3 Item 2 / F2 — appliqué uniquement aux
    # pattern_types listés dans cfg.apply_to_pattern_types (default
    # ["TA"]). TB exempt (convention chartiste : TB peut être latérale
    # post-bear sans uptrend pré-pattern). Pattern_type=None preserve
    # legacy v1.1 behavior (gate s'applique).
    pre_weeks = int(getattr(cfg, "pre_pattern_uptrend_weeks", 0))
    apply_types = getattr(cfg, "apply_to_pattern_types", None) or ["TA"]
    gate_applies = (
        pattern_type is None or pattern_type in apply_types
    )
    if pre_weeks > 0 and gate_applies and len(sub) >= duration + pre_weeks + 1:
        pattern_start_idx = -(duration + 1)
        slice_pre = sub["close"].iloc[
            pattern_start_idx - pre_weeks: pattern_start_idx + 1
        ]
        if len(slice_pre) >= 2:
            x = np.arange(len(slice_pre), dtype=float)
            y = slice_pre.to_numpy(dtype=float)
            slope, _intercept = np.polyfit(x, y, 1)
            mean_price = float(slice_pre.mean())
            slope_pct = (
                float(slope) / mean_price if mean_price > 0 else 0.0
            )
            min_slope = float(
                getattr(cfg, "min_slope_pct_per_week", 0.0),
            )
            if slope_pct < min_slope:
                return 0, {
                    "gain_pct": gain,
                    "sma_ok": True,
                    "slope_pct_per_week": slope_pct,
                    "pre_pattern_uptrend_weeks": pre_weeks,
                }, (
                    f"no pre-pattern uptrend (slope "
                    f"{slope_pct * 100:.2f}%/w < "
                    f"{min_slope * 100:.2f}%/w)"
                )
            max_close = float(slice_pre.max())
            min_close = float(slice_pre.min())
            if max_close > 0:
                drawdown_pre = (max_close - min_close) / max_close
                max_dd = float(
                    getattr(
                        cfg, "max_pre_pattern_drawdown_pct", 1.0,
                    ),
                )
                if drawdown_pre > max_dd:
                    return 0, {
                        "gain_pct": gain,
                        "sma_ok": True,
                        "slope_pct_per_week": slope_pct,
                        "drawdown_pre_pct": drawdown_pre,
                    }, (
                        f"post-crash recovery rejected "
                        f"(drawdown {drawdown_pre * 100:.1f}% > "
                        f"{max_dd * 100:.0f}%)"
                    )

    if gain < 0.05:
        score = 0
        reason = f"gain {gain * 100:.1f}% < 5%"
    elif gain < 0.15:
        score = max_score // 2
        reason = f"gain {gain * 100:.1f}% in 5-15%"
    else:
        score = max_score
        reason = f"gain {gain * 100:.1f}% >= 15%"

    return score, {"gain_pct": gain, "sma_ok": True}, reason


def _score_b2_personnalite(
    weekly: pd.DataFrame, ref_date: pd.Timestamp, cfg: Any, max_score: int,
) -> tuple[int, dict[str, Any], str]:
    """Score b2 0/5/10 based on count of strong weekly bars.

    Brief §3.2 : 0 barres → 0 / 1 barre → max/2 / ≥2 barres → max.
    """
    sub = weekly.loc[weekly.index <= ref_date]
    if len(sub) < cfg.lookback_pre_consolidation_weeks + 1:
        return 0, {"strong_bars": 0}, "insufficient weekly history"
    window = sub.tail(cfg.lookback_pre_consolidation_weeks)
    if len(window) < 2:
        return 0, {"strong_bars": 0}, "window too short"

    pct_changes = (window["close"] / window["close"].shift(1)) - 1.0
    strong = int((pct_changes >= cfg.strong_bar_gain_pct).sum())

    if strong == 0:
        score = 0
        reason = "0 barres fortes"
    elif strong == 1:
        score = max_score // 2
        reason = "1 barre forte"
    else:
        score = max_score
        reason = f"{strong} barres fortes >=2"

    return score, {"strong_bars": strong,
                   "threshold_pct": cfg.strong_bar_gain_pct}, reason


def _score_b3_pattern_type(
    pattern: Any, cfg: Any, max_score: int,
) -> tuple[int, str]:
    """Score b3 0/5/10 based on TA/TB classification.

    Brief §3.2 : TA OR TB → max / zone grise (drawdown in [TB, TA])
    → max/2 / unclassified → 0.

    Note: ``_detect_pattern_type`` always returns "TA" or "TB" in its
    threshold ranges and "AMBIGUOUS" only for too-short history. Brief
    "zone grise" 10-15% is captured by a separate test (drawdown in
    [tb_max, ta_min)) which the helper currently subsumes into TA
    (lenient). We re-derive here for scoring transparency.
    """
    dd = pattern.max_drawdown
    if pattern.pattern_type == "AMBIGUOUS":
        return 0, "ambiguous (insufficient history)"
    if dd >= cfg.ta_min_drawdown or dd <= cfg.tb_max_drawdown:
        return max_score, f"{pattern.pattern_type} drawdown {dd * 100:.1f}%"
    # Zone grise: drawdown ∈ (tb_max, ta_min). _detect_pattern_type
    # never lands here under current logic but kept for completeness.
    return max_score // 2, f"zone grise drawdown {dd * 100:.1f}%"


def _score_b4_pivot(
    weekly: pd.DataFrame,
    pivot_detector: Any,
    max_score: int,
    *,
    ref_date: pd.Timestamp,
) -> tuple[int, dict[str, Any], str]:
    """Score b4 0/5/10 based on pivot touches.

    Brief §3.2 : <2 touches → 0 / 2 touches → max/2 / ≥3 → max.
    The ``Pivot.touches`` field carries the touch count.

    DEC-046bis module 41-bis / RFC-1 — ``weekly`` is sliced to
    ``[:ref_date]`` BEFORE invoking ``pivot_detector`` so the
    detector scans the lookback window ending at the evaluation
    Friday (cohérent _score_b1/b2/b5/b6 family ; pattern exact match
    line 274 _score_b1_trend). Required kwarg-only ``ref_date``
    (RFC-4) — no default, to prevent silent re-introduction of the
    pre-fix bug where ``pivot_detector(weekly_full)`` scanned the
    most recent ``lookback_weeks`` of a backfill dataframe instead
    of the per-signal pre-BO window.
    """
    if pivot_detector is None:
        return 0, {"pivot_value": None, "touches": 0}, "no pivot detector"
    weekly_sliced = weekly.loc[weekly.index <= ref_date]
    try:
        pivot = pivot_detector(weekly_sliced)
    except Exception as err:
        return 0, {"pivot_value": None, "touches": 0, "error": str(err)}, (
            "pivot detector raised"
        )
    if pivot is None:
        return 0, {"pivot_value": None, "touches": 0}, "no pivot found"

    raw_touches = getattr(pivot, "touches", None)
    if isinstance(raw_touches, int):
        n_touches = raw_touches
    elif raw_touches is None:
        n_touches = 0
    else:
        n_touches = len(raw_touches)

    if n_touches < 2:
        score = 0
        reason = f"{n_touches} touches < 2"
    elif n_touches == 2:
        score = max_score // 2
        reason = "2 touches (minimum)"
    else:
        score = max_score
        reason = f"{n_touches} touches >= 3"

    return score, {"pivot_value": pivot.value, "touches": n_touches}, reason


def _score_b5_bb_stables(
    weekly: pd.DataFrame, ref_date: pd.Timestamp, cfg: Any, max_score: int,
) -> tuple[int, dict[str, Any], str]:
    """Score b5 0/5/10 based on SMA20 weekly slope %/week.

    Brief §3.2 : slope >2%/sem → 0 / 1-2%/sem → max/2 / <1%/sem → max.
    Scans for the best (lowest-slope) window of ``cfg.window`` weeks
    in the last 20 weekly bars.
    """
    sub = weekly.loc[weekly.index <= ref_date]
    window = cfg.bb_width_stability_window_weeks
    if len(sub) < 20 + window:
        return 0, {"slope_pct_per_week": None}, "insufficient history"

    sma20 = sub["close"].rolling(20).mean()
    scan_n = min(20, len(sma20) - 1)
    best_slope: float | None = None
    for end_offset in range(scan_n - window + 1):
        end_idx = -1 - end_offset
        start_idx = end_idx - window + 1
        sma_slice = sma20.iloc[start_idx: end_idx + 1].dropna()
        if len(sma_slice) < window or sma_slice.iloc[0] == 0:
            continue
        slope = abs(
            sma_slice.iloc[-1] - sma_slice.iloc[0],
        ) / abs(sma_slice.iloc[0]) / window
        if best_slope is None or slope < best_slope:
            best_slope = float(slope)

    if best_slope is None:
        return 0, {"slope_pct_per_week": None}, "no valid window"

    if best_slope > 0.02:
        score = 0
        reason = f"slope {best_slope * 100:.2f}%/sem > 2%"
    elif best_slope > 0.01:
        score = max_score // 2
        reason = f"slope {best_slope * 100:.2f}%/sem in 1-2%"
    else:
        score = max_score
        reason = f"slope {best_slope * 100:.2f}%/sem < 1%"

    return score, {"slope_pct_per_week": best_slope}, reason


def _score_b6_micro_base(  # noqa: PLR0912
    daily: pd.DataFrame,
    ref_date: pd.Timestamp,
    pivot_value: float | None,
    cfg: Any,
    max_score: int,
    *,
    pattern_type: str,
) -> tuple[int, dict[str, Any], str]:
    """Score b6 based on amplitude micro base relative to pivot.

    Brief §3.2 : amplitude <5% → max / 5-15% → 7/10 / 15-30% → 5/10 /
    >30% → 0. TB pattern: LSL "pas requise" → max (no penalty).
    """
    if pattern_type == "TB":
        return max_score, {"amplitude_rel_pct": None, "exempt": True}, (
            "TB pattern exempt (5_elements p.6)"
        )

    if pivot_value is None or pivot_value <= 0:
        return 0, {"amplitude_rel_pct": None}, "no pivot for micro base"

    sub = daily.loc[daily.index <= ref_date]
    if len(sub) < 6:
        return 0, {"amplitude_rel_pct": None}, "insufficient daily history"

    scan_window = sub.iloc[-31:-1]
    if len(scan_window) < 5:
        return 0, {"amplitude_rel_pct": None}, "scan window too short"

    pivot_cap = pivot_value * (1 + cfg.distance_pivot_max_pct)
    best_amp: float | None = None
    for end_idx in range(len(scan_window) - 1, 3, -1):
        cand = scan_window.iloc[end_idx - 4: end_idx + 1]
        if len(cand) < 5:
            continue
        if not (cand["high"] <= pivot_cap).all():
            continue
        cand_low = float(cand["low"].min())
        cand_amp = (pivot_value - cand_low) / pivot_value
        if cand_amp <= 0:
            continue
        if best_amp is None or cand_amp < best_amp:
            best_amp = cand_amp

    if best_amp is None:
        return 0, {"amplitude_rel_pct": None}, "no valid micro base"

    # max_score = 10 → grading 10 / 7 / 5 / 0
    if best_amp < 0.05:
        score = max_score
        reason = f"amplitude {best_amp * 100:.1f}% < 5%"
    elif best_amp < 0.15:
        score = max(7 * max_score // 10, 0)
        reason = f"amplitude {best_amp * 100:.1f}% in 5-15%"
    elif best_amp < 0.30:
        score = max_score // 2
        reason = f"amplitude {best_amp * 100:.1f}% in 15-30%"
    else:
        score = 0
        reason = f"amplitude {best_amp * 100:.1f}% > 30%"

    return score, {"amplitude_rel_pct": best_amp}, reason


# ===========================================================================
# Filter C scoring (30 pts) — 4 criteria
# ===========================================================================
def evaluate_filter_c_v2_scored(
    daily: pd.DataFrame,
    pivot: Pivot,
    *,
    config: StrategyConfig,
    breakout_date: pd.Timestamp,
) -> FilterScoreBreakdown:
    """v2.0_scoring — Filter C breakout validation scored 0-30.

    Brief §3.3 grading scans the 5 daily bars of the breakout week and
    awards the score on the bar with the BEST aggregate of c1+c2+c3+c4.
    """
    from trader_bot.strategy.filters import _build_breakout_candle  # noqa: PLC0415

    v2 = _v2_cfg(config)
    cfg_c = v2.filter_c_breakout
    scoring = _resolve_scoring_cfg(config)
    weights = scoring.filter_c_weights

    pivot_v = pivot.value
    full = daily.loc[daily.index <= breakout_date]
    week_bars = full.tail(5)

    best: tuple[int, list[CriterionScore]] | None = None

    for daily_ts in week_bars.index:
        try:
            bar = _build_breakout_candle(daily, daily_ts)
        except (KeyError, ValueError, IndexError):
            continue

        crits: list[CriterionScore] = []

        # c1 close > pivot — graded by distance%
        distance = (bar.close - pivot_v) / pivot_v if pivot_v > 0 else 0.0
        c1_score, c1_reason = _grade_c1(distance, weights.c1_close_above)
        crits.append(CriterionScore(
            name="c1", score=c1_score, max_score=weights.c1_close_above,
            value={"distance_pct": distance, "close": bar.close,
                   "pivot": pivot_v}, reason=c1_reason,
        ))

        # c2 volume — graded by vol/MA20 ratio
        vol_ratio = (
            bar.volume / bar.vol_ma_20d if bar.vol_ma_20d > 0 else 0.0
        )
        c2_score, c2_reason = _grade_c2(vol_ratio, weights.c2_volume)
        crits.append(CriterionScore(
            name="c2", score=c2_score, max_score=weights.c2_volume,
            value={"vol_ratio": vol_ratio}, reason=c2_reason,
        ))

        # c3 belle chandelle
        green = bar.close > bar.open
        body_to_range = (
            bar.body / bar.total_range if bar.total_range > 0 else 0.0
        )
        c3_score, c3_reason = _grade_c3(
            green, body_to_range, weights.c3_candle,
        )
        crits.append(CriterionScore(
            name="c3", score=c3_score, max_score=weights.c3_candle,
            value={"green": green, "body_to_range": body_to_range},
            reason=c3_reason,
        ))

        # c4 distance pivot règle 1/1
        c4_score, c4_value, c4_reason = _grade_c4(
            daily, daily_ts, pivot_v, cfg_c, weights.c4_distance_pivot,
        )
        crits.append(CriterionScore(
            name="c4", score=c4_score, max_score=weights.c4_distance_pivot,
            value=c4_value, reason=c4_reason,
        ))

        total = sum(c.score for c in crits)
        if best is None or total > best[0]:
            best = (total, crits)

    if best is None:
        # No valid daily bar — emit zero-criterion breakdown
        empty_crits = [
            CriterionScore("c1", 0, weights.c1_close_above, None,
                           "no daily bars"),
            CriterionScore("c2", 0, weights.c2_volume, None, "no daily bars"),
            CriterionScore("c3", 0, weights.c3_candle, None, "no daily bars"),
            CriterionScore("c4", 0, weights.c4_distance_pivot, None,
                           "no daily bars"),
        ]
        return FilterScoreBreakdown(
            filter_name="FILTER_C_V2_LSL_SCORED",
            score=0,
            max_score=(weights.c1_close_above + weights.c2_volume
                       + weights.c3_candle + weights.c4_distance_pivot),
            criteria=tuple(empty_crits),
        )

    total, crits_best = best
    return FilterScoreBreakdown(
        filter_name="FILTER_C_V2_LSL_SCORED",
        score=total,
        max_score=sum(c.max_score for c in crits_best),
        criteria=tuple(crits_best),
    )


def _grade_c1(distance: float, max_score: int) -> tuple[int, str]:
    """Brief §3.3 c1 : <0.5% → 0 / 0.5-2% → max/2 / 2-5% → max."""
    if distance < 0.005:
        return 0, f"distance {distance * 100:.2f}% < 0.5%"
    if distance < 0.02:
        return max_score // 2, f"distance {distance * 100:.2f}% in 0.5-2%"
    return max_score, f"distance {distance * 100:.2f}% >= 2%"


def _grade_c2(vol_ratio: float, max_score: int) -> tuple[int, str]:
    """Brief §3.3 c2 : <1x → 0 / 1-1.5x → max/2 / ≥1.5x → max."""
    if vol_ratio < 1.0:
        return 0, f"vol ratio {vol_ratio:.2f}x < 1.0x"
    if vol_ratio < 1.5:
        return max_score // 2, f"vol ratio {vol_ratio:.2f}x in 1.0-1.5x"
    return max_score, f"vol ratio {vol_ratio:.2f}x >= 1.5x"


def _grade_c3(
    green: bool, body_to_range: float, max_score: int,
) -> tuple[int, str]:
    """Brief §3.3 c3 : red → 0 / green body<40% → 3/5 / green body≥40% → max."""
    if not green:
        return 0, "red candle"
    if body_to_range < 0.40:
        # max_score=5 → 3; rounded for arbitrary max
        return max(3 * max_score // 5, 0), (
            f"green body {body_to_range * 100:.1f}% < 40%"
        )
    return max_score, f"green body {body_to_range * 100:.1f}% >= 40%"


def _grade_c4(
    daily: pd.DataFrame,
    breakout_date: pd.Timestamp,
    pivot_value: float,
    cfg_c: Any,
    max_score: int,
) -> tuple[int, dict[str, Any], str]:
    """Brief §3.3 c4 : ≤1x amplitude → max / 1-2x → 3/5 / >2x (parabolic) → 0.

    Computes ``amplitude_micro_base = pivot - lowest_5d_pre_breakout``
    then ratio ``(close - pivot) / amplitude``.
    """
    sub = daily.loc[daily.index <= breakout_date]
    lookback = cfg_c.c4_micro_base_lookback_days
    if len(sub) < lookback + 1 or pivot_value <= 0:
        return 0, {"ratio": None}, "insufficient history"
    pre = sub.iloc[-(lookback + 1):-1]
    low_n = float(pre["low"].min())
    amplitude = pivot_value - low_n
    if amplitude <= 0:
        return 0, {"ratio": None}, "no positive amplitude"
    close = float(sub["close"].iloc[-1])
    excess = close - pivot_value
    ratio = excess / amplitude

    if ratio <= 1.0:
        return max_score, {"ratio": ratio, "amplitude": amplitude}, (
            f"ratio {ratio:.2f}x <= 1.0x (règle 1/1)"
        )
    if ratio <= 2.0:
        return max(3 * max_score // 5, 0), (
            {"ratio": ratio, "amplitude": amplitude}
        ), f"ratio {ratio:.2f}x in 1-2x"
    return 0, {"ratio": ratio, "amplitude": amplitude}, (
        f"ratio {ratio:.2f}x > 2x (parabolic)"
    )


# ===========================================================================
# Filter D scoring (10 pts) — 1 criterion (d6 liquidity)
# ===========================================================================
def evaluate_filter_d_v2_scored(
    daily: pd.DataFrame,
    *,
    config: StrategyConfig,
    breakout_date: pd.Timestamp,
) -> FilterScoreBreakdown:
    """v2.0_scoring — Filter D defensive minimal scored 0-10.

    Brief §3.4 d6 : vol_avg_20d ≥ 100 → max / sinon 0 (binaire absolu).
    """
    v2 = _v2_cfg(config)
    cfg_d = v2.filter_d_exclusions
    scoring = _resolve_scoring_cfg(config)
    weights = scoring.filter_d_weights

    sub = daily.loc[daily.index <= breakout_date]
    if len(sub) < 21:
        avg_vol: float | None = None
    else:
        avg_vol = float(sub["volume"].iloc[-21:-1].mean())

    threshold = cfg_d.d6_min_avg_volume_20d_eur
    if avg_vol is None:
        d6_score = 0
        reason = "insufficient history"
    elif avg_vol >= threshold:
        d6_score = weights.d6_liquidity
        reason = f"vol_avg_20d {avg_vol:.0f} >= {threshold}"
    else:
        d6_score = 0
        reason = f"vol_avg_20d {avg_vol:.0f} < {threshold}"

    crit = CriterionScore(
        name="d6", score=d6_score, max_score=weights.d6_liquidity,
        value={"vol_avg_20d": avg_vol, "threshold": threshold},
        reason=reason,
    )
    return FilterScoreBreakdown(
        filter_name="FILTER_D_V2_LSL_SCORED",
        score=d6_score, max_score=weights.d6_liquidity,
        criteria=(crit,),
    )


# ===========================================================================
# Bonus / Malus
# ===========================================================================
def _evaluate_bonus_malus(
    weekly: pd.DataFrame,
    ref_date: pd.Timestamp,
    pattern_type: str,
    pattern_drawdown: float,
    b2_strong_bars: int,
    bb_width_cv: float | None,
    config: ScoringConfig,
) -> tuple[list[CriterionScore], int, int]:
    """Compute bonus + malus per brief §3.5.

    Returns ``(criteria, bonus_total, malus_total)`` where ``malus_total``
    is a positive value subtracted from total in compose step.
    """
    bm = config.bonus_malus
    criteria: list[CriterionScore] = []
    bonus = 0
    malus = 0

    # Bonus TA "1bis" : TA + ≥1 barre forte terminant la tasse
    if pattern_type == "TA":
        sub = weekly.loc[weekly.index <= ref_date]
        tail = sub.tail(bm.ta_1bis_lookback_weeks)
        if len(tail) >= 2:
            pct_changes = (tail["close"] / tail["close"].shift(1)) - 1.0
            strong_terminal = int((pct_changes >= 0.05).sum())
            if strong_terminal >= bm.ta_1bis_strong_bars_min:
                criteria.append(CriterionScore(
                    name="bonus_ta_1bis", score=bm.bonus_ta_1bis,
                    max_score=bm.bonus_ta_1bis,
                    value={"terminal_strong_bars": strong_terminal},
                    reason=f"TA + {strong_terminal} barres fortes terminales",
                ))
                bonus += bm.bonus_ta_1bis
            else:
                criteria.append(CriterionScore(
                    name="bonus_ta_1bis", score=0,
                    max_score=bm.bonus_ta_1bis,
                    value={"terminal_strong_bars": strong_terminal},
                    reason="TA mais pas de barres fortes terminales",
                ))
        else:
            criteria.append(CriterionScore(
                name="bonus_ta_1bis", score=0,
                max_score=bm.bonus_ta_1bis,
                value={"terminal_strong_bars": 0},
                reason="TA pattern but insufficient terminal history",
            ))
    else:
        criteria.append(CriterionScore(
            name="bonus_ta_1bis", score=0,
            max_score=bm.bonus_ta_1bis,
            value={"pattern_type": pattern_type},
            reason="not TA pattern",
        ))

    # Bonus TB compression : TB + BB width CV < threshold
    if pattern_type == "TB" and bb_width_cv is not None and (
        bb_width_cv < bm.tb_compression_cv_max
    ):
        criteria.append(CriterionScore(
            name="bonus_tb_compression", score=bm.bonus_tb_compression,
            max_score=bm.bonus_tb_compression,
            value={"bb_cv": bb_width_cv,
                   "threshold": bm.tb_compression_cv_max},
            reason=f"TB compression BB CV {bb_width_cv:.3f} < "
                   f"{bm.tb_compression_cv_max:.2f}",
        ))
        bonus += bm.bonus_tb_compression
    else:
        criteria.append(CriterionScore(
            name="bonus_tb_compression", score=0,
            max_score=bm.bonus_tb_compression,
            value={"bb_cv": bb_width_cv, "pattern_type": pattern_type},
            reason="not TB or BB CV above threshold",
        ))

    # Malus parabolic : gain pré-base > 30% sur 24 sem
    sub = weekly.loc[weekly.index <= ref_date]
    window_w = bm.parabolic_pre_base_window_weeks
    if len(sub) >= window_w + 1:
        gain_pre = (
            float(sub["close"].iloc[-1])
            - float(sub["close"].iloc[-window_w - 1])
        ) / float(sub["close"].iloc[-window_w - 1])
        if gain_pre > bm.parabolic_pre_base_gain_pct:
            criteria.append(CriterionScore(
                name="malus_parabolic", score=-bm.malus_parabolic,
                max_score=bm.malus_parabolic,
                value={"gain_pre_base_pct": gain_pre},
                reason=f"parabolic gain {gain_pre * 100:.1f}% > "
                       f"{bm.parabolic_pre_base_gain_pct * 100:.0f}% "
                       f"sur {window_w}sem",
            ))
            malus += bm.malus_parabolic
        else:
            criteria.append(CriterionScore(
                name="malus_parabolic", score=0,
                max_score=bm.malus_parabolic,
                value={"gain_pre_base_pct": gain_pre},
                reason=f"gain pre-base {gain_pre * 100:.1f}% OK",
            ))
    else:
        criteria.append(CriterionScore(
            name="malus_parabolic", score=0,
            max_score=bm.malus_parabolic,
            value={"gain_pre_base_pct": None},
            reason="insufficient history for parabolic check",
        ))

    # Track unused b2/drawdown args for diagnostic / future use.
    _ = (b2_strong_bars, pattern_drawdown)
    return criteria, bonus, malus


# ===========================================================================
# Compose SignalScore — orchestration
# ===========================================================================
def compute_signal_score(
    weekly: pd.DataFrame,
    daily: pd.DataFrame,
    pivot: Pivot | None,
    *,
    config: StrategyConfig,
    ref_date: pd.Timestamp,
    breakout_date: pd.Timestamp,
    pivot_detector: Any = None,
) -> SignalScore:
    """Compose full signal score (Filter B + C + D + bonus/malus).

    Args:
        weekly: weekly OHLCV indexed by Timestamp.
        daily: daily OHLCV indexed by Timestamp.
        pivot: pre-detected pivot (or ``None``; ``pivot_detector`` may
            still locate one for b4 scoring).
        config: loaded ``StrategyConfig`` (typically v2.0 YAML).
        ref_date: weekly evaluation timestamp (Friday close of BO week).
        breakout_date: breakout week Friday timestamp (==ref_date in
            most cases).
        pivot_detector: callable for b4 scoring (used for touches count).

    Returns:
        :class:`SignalScore` with score_total clamped to
        ``[0, scoring.total_max]`` (default 100, YAML-driven —
        DEC-050 module 44 / RFC-4).
    """
    scoring = _resolve_scoring_cfg(config)

    # DEC-046ter module 41-ter / RFC-1 Option A — Filter C pivot
    # sharing fix. Detect the pivot upstream UNE SEULE FOIS (slice
    # to ref_date, cohérent module 41-bis _score_b4_pivot pattern)
    # so the same pivot is used by ``b4`` AND propagated to Filter C
    # via ``effective_pivot``. Pre-fix : ``effective_pivot = pivot``
    # left ``effective_pivot=None`` for backfill callers that pass
    # ``pivot=None``, triggering Filter C bypass "no pivot" → gate
    # downgrade clamp 75 → 74 (catastrophic regression post-DEC-046bis
    # revealed by propriétaire backfill 2026-05-17 : 0/11 ex DEC-042
    # preserved, 0 signal ≥ 75 sur 8956). External ``pivot`` arg
    # keeps priority (RFC-2 fallback semantic).
    detected_pivot: Pivot | None = pivot
    if detected_pivot is None and pivot_detector is not None:
        weekly_sliced = weekly.loc[weekly.index <= ref_date]
        try:
            detected_pivot = pivot_detector(weekly_sliced)
        except Exception as err:
            # RFC-3 silent fail cohérent _score_b4_pivot pattern :
            # logger.debug pour audit sans polluer logs production
            # (tickers problématiques nombreux backfill univers européen).
            logger.debug(
                "compute_signal_score pivot_detector raised on "
                "ref_date={}: {}", ref_date, err,
            )
            detected_pivot = None

    b = evaluate_filter_b_v2_scored(
        weekly, daily, config=config, ref_date=ref_date,
        pivot_detector=pivot_detector,
    )

    # DEC-046ter / RFC-1 — use upstream-detected pivot when caller did
    # not pre-supply one. External arg keeps priority (test compat +
    # explicit pre-detection use cases).
    effective_pivot = detected_pivot

    if effective_pivot is None:
        c_score = 0
        c = FilterScoreBreakdown(
            filter_name="FILTER_C_V2_LSL_SCORED",
            score=0,
            max_score=(scoring.filter_c_weights.c1_close_above
                       + scoring.filter_c_weights.c2_volume
                       + scoring.filter_c_weights.c3_candle
                       + scoring.filter_c_weights.c4_distance_pivot),
            criteria=(
                CriterionScore("c1", 0,
                               scoring.filter_c_weights.c1_close_above,
                               None, "no pivot"),
                CriterionScore("c2", 0, scoring.filter_c_weights.c2_volume,
                               None, "no pivot"),
                CriterionScore("c3", 0, scoring.filter_c_weights.c3_candle,
                               None, "no pivot"),
                CriterionScore("c4", 0,
                               scoring.filter_c_weights.c4_distance_pivot,
                               None, "no pivot"),
            ),
        )
    else:
        c = evaluate_filter_c_v2_scored(
            daily, effective_pivot, config=config,
            breakout_date=breakout_date,
        )
        c_score = c.score

    d = evaluate_filter_d_v2_scored(
        daily, config=config, breakout_date=breakout_date,
    )

    # Extract pattern data + BB CV for bonus/malus.
    v2 = _v2_cfg(config)
    pattern = _detect_pattern_type(
        weekly, ref_date, v2.filter_b_pattern.b3_pattern_type,
    )

    # DEC-050 module 44 / RFC-2 — rim recovery validator pré-BO.
    # Bug #2 brief : convention LSL exige lèvre droite proche du pivot
    # AVANT cassure (cas PPC 2014-03-14 pivot 17.52€, lèvre droite
    # ~17.0€, puis BO direct 19.14€). Si rim recovery échoue,
    # downgrade pattern_type → AMBIGUOUS (cohérent RFC-1 chartiste-
    # fidèle, pas nouveau gate score=0). Bonus TA/TB ne s'appliquent
    # plus (pattern_type AMBIGUOUS) + b3 scoring sera 0.
    rim_cfg = getattr(v2, "breakout_validation", None)
    rim_required = bool(getattr(rim_cfg, "rim_recovery_required", False))
    if (
        rim_required
        and rim_cfg is not None
        and detected_pivot is not None
        and pattern.pattern_type in ("TA", "TB")
        and not _validate_rim_recovery(
            weekly, ref_date, detected_pivot, rim_cfg,
        )
    ):
        pattern = pattern.__class__(
            pattern_type="AMBIGUOUS",
            max_drawdown=pattern.max_drawdown,
            pre_consolidation_high=pattern.pre_consolidation_high,
            consolidation_low=pattern.consolidation_low,
        )

    # DEC-050.3 module 44 Round 3.3 Item 4 / F5 — TA 3-points structurel
    # Miss Monde authentique. Convention propriétaire 2026-05-18 :
    # left_rim_cup + right_rim_cup + right_rim_anse doivent TOUS être
    # proches du pivot. Si pattern TA détecté mais 3-points fail →
    # downgrade AMBIGUOUS (résout F4 PPC out-of-distribution Round 3.2).
    # Appliqué UNIQUEMENT pattern_type=TA (TB latérale différente).
    b3_cfg = v2.filter_b_pattern.b3_pattern_type
    three_points_required = bool(
        getattr(b3_cfg, "ta_3_points_required", False),
    )
    if (
        three_points_required
        and detected_pivot is not None
        and pattern.pattern_type == "TA"
        and not _validate_ta_3_points_on_pivot(
            weekly, ref_date, detected_pivot, b3_cfg,
        )
    ):
        pattern = pattern.__class__(
            pattern_type="AMBIGUOUS",
            max_drawdown=pattern.max_drawdown,
            pre_consolidation_high=pattern.pre_consolidation_high,
            consolidation_low=pattern.consolidation_low,
        )

    # DEC-051 module 45 / Round 3.4 Item 2 — Bug A fix annotations ordre.
    # Pre-compute annotations pour valider ordre temporel pivot/peak/BO.
    # Si inversion détectée (e.g. peak < first_touch) → downgrade pattern
    # AMBIGUOUS car le pattern chartiste est structurellement incohérent.
    if (
        detected_pivot is not None
        and pattern.pattern_type in ("TA", "TB")
    ):
        try:
            anno_preview = compute_annotation_dates(
                detected_pivot, weekly, daily, breakout_date,
                b1_trend_duration_weeks=(
                    v2.filter_b_pattern.b1_trend.trend_duration_min_weeks
                ),
            )
            if not anno_preview.annotations_order_valid:
                logger.info(
                    "compute_signal_score Bug A downgrade pattern → "
                    "AMBIGUOUS ref_date={} reason={}",
                    ref_date, anno_preview.annotations_order_reason,
                )
                pattern = pattern.__class__(
                    pattern_type="AMBIGUOUS",
                    max_drawdown=pattern.max_drawdown,
                    pre_consolidation_high=pattern.pre_consolidation_high,
                    consolidation_low=pattern.consolidation_low,
                )
        except Exception as err:
            # Silent fail cohérent pivot_detector pattern existant.
            logger.debug(
                "compute_signal_score Bug A check raised ref_date={}: {}",
                ref_date, err,
            )

    bb_cv = _compute_bb_width_cv(
        weekly, ref_date, v2.filter_b_pattern.b5_bb_stables,
    )
    b2_strong_bars = 0
    for crit in b.criteria:
        if crit.name == "b2" and isinstance(crit.value, dict):
            b2_strong_bars = int(crit.value.get("strong_bars", 0) or 0)
            break

    bm_criteria, bonus_total, malus_total = _evaluate_bonus_malus(
        weekly, ref_date,
        pattern_type=pattern.pattern_type,
        pattern_drawdown=pattern.max_drawdown,
        b2_strong_bars=b2_strong_bars,
        bb_width_cv=bb_cv,
        config=scoring,
    )

    raw_total = b.score + c_score + d.score + bonus_total - malus_total
    # DEC-050 module 44 / RFC-4 — cap YAML-driven (default 100, brief
    # Bug #4). Pré-DEC-050 le clamp hardcodé était 110 (bonus ta_1bis 5
    # + bonus tb_compression 5 = +10 ignorait scoring.total_max=100 YAML).
    raw_total_pre_gate = max(0, min(scoring.total_max, raw_total))

    # DEC-046 module 41 / RFC-2 — Filter C obligatoire gate.
    # Quand Filter B passe (pattern OK : score_filter_b >= 30) mais
    # Filter C est nul (aucun BO realise : score_filter_c == 0) ET le
    # score brut dépasserait le seuil ``bonne_opportunite`` (75),
    # on injecte un CriterionScore négatif (visible breakdown JSON)
    # qui clamp le score final au seuil ``partielle - 1`` du level
    # enum, soit ``levels.bonne_opportunite - 1``.
    gate_threshold = scoring.levels.bonne_opportunite  # 75 default
    b_pass_threshold = 30  # half of Filter B max 60 — pattern formé
    gate_criterion: CriterionScore | None = None
    score_total = raw_total_pre_gate
    if (
        c_score == 0
        and b.score >= b_pass_threshold
        and raw_total_pre_gate >= gate_threshold
    ):
        gate_delta = -(raw_total_pre_gate - (gate_threshold - 1))
        score_total = max(0, raw_total_pre_gate + gate_delta)
        gate_criterion = CriterionScore(
            name="gate_filter_c_required",
            score=gate_delta,
            max_score=0,
            value={
                "raw_total_pre_gate": raw_total_pre_gate,
                "filter_c_score": c_score,
                "filter_b_score": b.score,
                "gate_threshold": gate_threshold,
            },
            reason=(
                f"Filter C obligatoire pour score >= {gate_threshold} — "
                f"aucun BO realise (filter_c=0/30), pattern formé "
                f"(filter_b={b.score}/60). Downgrade {raw_total_pre_gate} "
                f"-> {score_total} (partielle)."
            ),
        )

    level = _determine_level(score_total, scoring.levels)

    breakdown_items: list[CriterionScore] = [
        *b.criteria, *c.criteria, *d.criteria, *bm_criteria,
    ]
    if gate_criterion is not None:
        breakdown_items.append(gate_criterion)
    breakdown = tuple(breakdown_items)

    # DEC-045 module 40 v2.0 / RFC-1 — compute annotation dates from the
    # detected pivot's first/last touches (chartiste-fidèle vs naive
    # ``bo - lookback_weeks`` arithmetic).
    # DEC-047bis module 42-bis / RFC-1 Option A — pass ``daily`` so
    # ``compute_annotation_dates`` orchestre ``validate_breakout_chartiste``
    # interne et expose ``bo_chartiste_date`` + ``pattern_high`` via
    # ``AnnotationDates`` (single source wire SQLite, fix issue #1
    # DEC-047 CONDITIONAL post-backfill #4 0 % peuplement).
    annotation_dates = compute_annotation_dates(
        effective_pivot, weekly, daily, breakout_date,
        b1_trend_duration_weeks=v2.filter_b_pattern.b1_trend.trend_duration_min_weeks,
    )

    return SignalScore(
        score_total=score_total,
        score_filter_b=b.score,
        score_filter_c=c_score,
        score_filter_d=d.score,
        score_bonus=bonus_total,
        score_malus=malus_total,
        level=level,
        breakdown=breakdown,
        annotation_dates=annotation_dates,
    )


def compute_annotation_dates(
    pivot: Pivot | None,
    weekly: pd.DataFrame,
    daily: pd.DataFrame | None,
    breakout_date: pd.Timestamp,
    *,
    b1_trend_duration_weeks: int,
) -> AnnotationDates:
    """Compute LWC chart annotation dates — DEC-047bis enriched delegate.

    DEC-047 module 42 / RFC-6 — implementation moved to
    :mod:`trader_bot.strategy.pattern_dates`. This thin wrapper keeps
    the scoring.py public API while delegating to the chartiste-
    fidèle implementation.

    DEC-047bis module 42-bis / RFC-1 Option A — ``daily`` arg added
    so the delegated implementation can orchestrate
    ``validate_breakout_chartiste`` and populate
    ``bo_chartiste_date`` + ``pattern_high`` in the returned
    :class:`AnnotationDates`.

    Args:
        pivot: detected pivot (or ``None``).
        weekly: weekly OHLCV (required for peak detection).
        daily: daily OHLCV (DEC-047bis required for BO validation,
            ``None`` skips validation).
        breakout_date: BO weekly Friday timestamp.
        b1_trend_duration_weeks: pre-pattern trend window length.
    """
    return _compute_annotation_dates_pattern(
        pivot, weekly, daily, breakout_date,
        b1_trend_duration_weeks=b1_trend_duration_weeks,
    )


def _compute_bb_width_cv(
    weekly: pd.DataFrame, ref_date: pd.Timestamp, cfg: Any,
) -> float | None:
    """Best (lowest) BB width CV among scanned windows. None if N/A."""
    sub = weekly.loc[weekly.index <= ref_date]
    window = cfg.bb_width_stability_window_weeks
    if len(sub) < 20 + window:
        return None
    sma20 = sub["close"].rolling(20).mean()
    rolling_std = sub["close"].rolling(20).std()
    bb_width = 4 * rolling_std / sma20
    scan_n = min(20, len(bb_width) - 1)
    best_cv: float | None = None
    for end_offset in range(scan_n - window + 1):
        end_idx = -1 - end_offset
        start_idx = end_idx - window + 1
        slc = bb_width.iloc[start_idx: end_idx + 1].dropna()
        if len(slc) < window or slc.mean() == 0:
            continue
        cv = float(slc.std() / slc.mean())
        if best_cv is None or cv < best_cv:
            best_cv = cv
    return best_cv


def _determine_level(score: int, levels: Any) -> str:
    """Brief §3.6 thresholds."""
    if score >= levels.miss_monde_quasi_parfaite:
        return LEVEL_QUASI_PARFAITE
    if score >= levels.bonne_opportunite:
        return LEVEL_BONNE
    if score >= levels.partielle:
        return LEVEL_PARTIELLE
    return LEVEL_FAIBLE


__all__ = [
    "LEVEL_BONNE",
    "LEVEL_FAIBLE",
    "LEVEL_PARTIELLE",
    "LEVEL_QUASI_PARFAITE",
    "AnnotationDates",
    "CriterionScore",
    "FilterScoreBreakdown",
    "SignalScore",
    "compute_annotation_dates",
    "compute_signal_score",
    "evaluate_filter_b_v2_scored",
    "evaluate_filter_c_v2_scored",
    "evaluate_filter_d_v2_scored",
]
