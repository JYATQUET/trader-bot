"""v2.0 LSL-faithful filter implementations (DEC-040 / module 37bis).

Source : 7 PDFs Le Speculateur Libre (LSL) formation chartiste. Rapport
comparatif : ``docs/audits/comparison_charter_v1.1_vs_LSL_formation.md``.

This module hosts the v2.0 branch of ``evaluate_filter_a/b/c/d`` —
called from ``strategy/filters.py`` when ``charter_version="v2.0"``.
The v1.1 branch stays in ``filters.py`` untouched (preserves 1349
Phase 2-3 tests + cascade callers via default ``charter_version="v1.1"``).

KEY differences vs v1.1 (cf. rapport comparatif §3) :

* Filter A is **OFF by default** (LSL has no automated macro gate).
* Filter B uses TA/TB pattern type detection (Miss_Monde p.2 + p.23).
* B2 long-base BB-percentile + 5-week tightness REMOVED (Strategist
  invention non-LSL). Replaced by:
  - B2 personnalite (Miss_Monde p.3 critere 1 — barres fortes hebdo
    pre-consolidation)
  - B5 BB stables (Miss_Monde p.5 critere 3 — pente SMA20 + cv BB
    width, PAS percentile)
* B6 micro base relative au pivot (TA only, TB exempt per
  5_elements p.6).
* C4 regle 1/1 (Sizer_le_R p.4) replaces v1.1 distance check 5-8%.
* D filter REDUCED : d1 climax (LSL = exit) + d2 earnings (LSL =
  catalyseur) + d4 + d5 SUPPRESSED. d3 regle -1.5 + d6 liquidity
  preserved.

ADOCIA detection : min_touches=2 (DEC-037 Phase 10 PRESERVED). 3
empirically re-blocks ADOCIA per Trader Round 2 FB-Q5 catch.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd

from trader_bot.data.calendars import MacroFreshnessReport
from trader_bot.strategy.config import (
    CharterV2LslConfig,
    StrategyConfig,
)
from trader_bot.strategy.types import (
    FilterAResult,
    FilterBResult,
    FilterCResult,
    FilterDResult,
    Pivot,
)
from trader_bot.utils.logging import logger


@dataclass(frozen=True, slots=True)
class _PatternTypeDetection:
    """Result of TA vs TB pattern type detection."""

    pattern_type: str  # "TA", "TB", or "AMBIGUOUS"
    max_drawdown: float
    pre_consolidation_high: float
    consolidation_low: float


# ---------------------------------------------------------------------------
# Resolve v2.0 config
# ---------------------------------------------------------------------------
def _v2_cfg(config: StrategyConfig) -> CharterV2LslConfig:
    """Return ``config.charter_v2_lsl`` or a default ``CharterV2LslConfig``.

    Loading ``configs/strategy_shl_us_v2.0.yaml`` populates the field ;
    loading ``configs/strategy_shl_us_v1.1.yaml`` leaves it ``None`` and
    we fall back to defaults (still LSL-faithful per typed config
    dataclasses).
    """
    return config.charter_v2_lsl or CharterV2LslConfig()


# ===========================================================================
# FILTER A v2.0 — OFF default (LSL: no automated macro gate)
# ===========================================================================
def evaluate_filter_a_v2(
    sp500_weekly: pd.DataFrame,
    nasdaq_weekly: pd.DataFrame,
    vix_daily: pd.DataFrame,
    *,
    config: StrategyConfig,
    ref_date: pd.Timestamp,
) -> FilterAResult:
    """v2.0 LSL — Filter A market health (default OFF).

    source: Strategist convention (extra-LSL). LSL does not specify an
    automated macro gate. Default returns ``passed=True`` ; when
    ``enabled=True`` and ``warning_only=False`` performs a soft check
    using SMA200 weekly + VIX threshold.
    """
    v2 = _v2_cfg(config)
    cfg_a = v2.filter_a_market_health
    if not cfg_a.enabled:
        return FilterAResult(
            name="FILTER_A_V2_LSL",
            passed=True,
            sub_results={"a_disabled": True},
            details={"note": "LSL filter A OFF default (extra-LSL annote)"},
        )

    # When enabled — soft check (SMA200 + VIX)
    sub: dict[str, bool] = {}
    details: dict[str, Any] = {}

    if cfg_a.spx_above_sma200:
        sub["spx_sma200"] = _above_sma_at(sp500_weekly, ref_date, period=200)
    if cfg_a.nasdaq_above_sma200:
        sub["nasdaq_sma200"] = _above_sma_at(nasdaq_weekly, ref_date, period=200)

    vix_close = _last_close_at_or_before_v2(vix_daily, ref_date)
    sub["vix_below_threshold"] = (
        vix_close is not None and vix_close < cfg_a.vix_threshold
    )
    details["vix_close"] = vix_close

    all_ok = all(sub.values())
    passed = all_ok if not cfg_a.warning_only else True
    if not all_ok and cfg_a.warning_only:
        logger.warning(
            "FILTER A v2.0 warning_only — soft check failed sub={} on={}",
            sub, ref_date,
        )

    return FilterAResult(
        name="FILTER_A_V2_LSL",
        passed=passed,
        sub_results=sub,
        details=details,
    )


# ===========================================================================
# FILTER B v2.0 — Miss Monde pattern (TA + TB)
# ===========================================================================
def evaluate_filter_b_v2(  # noqa: PLR0915
    weekly: pd.DataFrame,
    daily: pd.DataFrame,
    *,
    config: StrategyConfig,
    ref_date: pd.Timestamp,
    pivot_detector: Any = None,
) -> FilterBResult:
    """v2.0 LSL — Filter B Miss Monde pattern with TA/TB distinction.

    Sub-criteria (AND, gated by pattern_type):
        B1 — trend haussiere de fond (Miss_Monde p.2)
        B2 — personnalite barres fortes (Miss_Monde p.3, conditional)
        B3 — pattern type (TA vs TB) (Miss_Monde p.2 + p.23)
        B4 — pivot horizontal (5_elements p.2, min_touches=2 DEC-037)
        B5 — BB stables (Miss_Monde p.5)
        B6 — micro base serree (TA only, 5_elements p.6 TB exempt)
    """
    v2 = _v2_cfg(config)
    cfg_b = v2.filter_b_pattern
    sub: dict[str, bool] = {}
    details: dict[str, Any] = {}

    # B1 — trend haussiere de fond
    b1_ok, b1_details = _evaluate_b1_v2(weekly, ref_date, cfg_b.b1_trend)
    sub["b1"] = b1_ok
    details["b1"] = b1_details

    # B3 — pattern type detection (TA vs TB) FIRST to gate B2/B5/B6
    pattern = _detect_pattern_type(
        weekly, ref_date, cfg_b.b3_pattern_type,
    )
    sub["b3_pattern_type"] = pattern.pattern_type in ("TA", "TB")
    details["b3"] = {
        "pattern_type": pattern.pattern_type,
        "max_drawdown": pattern.max_drawdown,
    }

    # B2 — personnalite (after pattern type known)
    cfg_b2 = cfg_b.b2_personnalite
    is_ta = pattern.pattern_type == "TA"
    is_tb = pattern.pattern_type == "TB"
    b2_required = (is_ta and cfg_b2.enabled_for_ta) or (
        is_tb and cfg_b2.enabled_for_tb
    )
    if b2_required:
        b2_ok = _evaluate_b2_personnalite(
            weekly, ref_date, cfg_b2,
        )
        sub["b2"] = b2_ok
        details["b2"] = {"checked": True, "passed": b2_ok}
    else:
        sub["b2"] = True
        details["b2"] = {"checked": False, "reason": "not required for pattern"}

    # B4 — pivot horizontal
    pivot: Pivot | None = None
    if pivot_detector is not None:
        try:
            pivot = pivot_detector(weekly)
        except Exception as err:
            logger.warning("pivot detector failed: {}", err)
            pivot = None
    sub["b4"] = pivot is not None
    details["b4"] = {"pivot_value": pivot.value if pivot else None}

    # B5 — BB stables
    cfg_b5 = cfg_b.b5_bb_stables
    b5_required = (is_ta and cfg_b5.enabled_for_ta) or (
        is_tb and cfg_b5.enabled_for_tb
    )
    if b5_required:
        b5_ok = _evaluate_b5_bb_stables(
            weekly, ref_date, cfg_b5, is_tb=is_tb,
        )
        sub["b5"] = b5_ok
        details["b5"] = {"checked": True, "passed": b5_ok}
    else:
        sub["b5"] = True
        details["b5"] = {"checked": False, "reason": "not required for pattern"}

    # B6 — micro base serree (TA only, TB exempt per 5_elements p.6)
    cfg_b6 = cfg_b.b6_micro_base
    b6_required = (is_ta and cfg_b6.enabled_for_ta) or (
        is_tb and cfg_b6.enabled_for_tb
    )
    if b6_required and pivot is not None:
        b6_ok = _evaluate_b6_micro_base(
            daily, ref_date, pivot.value, cfg_b6,
        )
        sub["b6"] = b6_ok
        details["b6"] = {"checked": True, "passed": b6_ok}
    elif not b6_required:
        sub["b6"] = True
        details["b6"] = {"checked": False, "reason": "TB exempt"}
    else:
        sub["b6"] = False
        details["b6"] = {"checked": False, "reason": "no pivot"}

    passed = all(sub.values())
    return FilterBResult(
        name="FILTER_B_V2_LSL",
        passed=passed,
        sub_results=sub,
        details=details,
    )


# ===========================================================================
# FILTER C v2.0 — Breakout validation + regle 1/1
# ===========================================================================
def evaluate_filter_c_v2(  # noqa: PLR0915
    daily: pd.DataFrame,
    pivot: Pivot,
    *,
    config: StrategyConfig,
    breakout_date: pd.Timestamp,
) -> FilterCResult:
    """v2.0 LSL — Filter C breakout validation, **daily-aware loop**.

    DEC-041bis / module 37quater (option δ) — refonte sémantique.

    source: Breakouts.pdf p.6 « Un breakout peut mettre plusieurs jours
    à se mettre en place » + p.27 graph DAILY « chandelle entière au-
    dessus du pivot » + p.46 « Construction sur plusieurs séances en
    journalier ».

    The previous v2.0 implementation evaluated only the Friday weekly
    candle aggregate, which masks the **daily candle** that actually
    looks like a clean breakout (high volume + green + close above
    pivot inside règle 1/1). LSL chartiste qualitatif accepts ANY day
    of the breakout WEEK that satisfies the strict criteria.

    Sub-criteria (AND on **at least one** of the 5 daily candles of
    the breakout week ending ``breakout_date``):
        c1 — daily close > pivot AND distance >= c1_close_above_pivot_min_pct
        c2 — daily volume >= c2_volume_min_ratio_vs_ma20 * MA20
        c3 — daily green candle (close > open, body/range, body/mean)
        c4 — règle 1/1 LSL (Sizer_le_R p.4) on the candidate daily

    The "breakout day" reported in details is the FIRST day in the
    week that satisfies all 4. ``breakout_date`` is the Friday close ;
    we scan the 5 daily bars ending on it (Mon-Fri).
    """
    from trader_bot.strategy.filters import _build_breakout_candle  # noqa: PLC0415

    v2 = _v2_cfg(config)
    cfg_c = v2.filter_c_breakout
    sub: dict[str, bool] = {}
    details: dict[str, Any] = {}

    pivot_v = pivot.value
    full = daily.loc[daily.index <= breakout_date]
    # Last 5 daily bars = breakout week (assuming breakout_date is Friday).
    # When fewer than 5 bars are available we evaluate whatever we have.
    week_bars = full.tail(5)
    if len(week_bars) == 0:
        return FilterCResult(
            name="FILTER_C_V2_LSL",
            passed=False,
            sub_results={"c1": False, "c2": False, "c3": False, "c4": False},
            details={"reason": "no daily bars for breakout week"},
        )

    detection_day = None
    detection_record: dict[str, Any] | None = None

    for daily_ts in week_bars.index:
        try:
            bar = _build_breakout_candle(daily, daily_ts)
        except (KeyError, ValueError, IndexError):
            # not enough history for a clean candle build → skip.
            continue
        distance = (bar.close - pivot_v) / pivot_v
        c1a = bar.close > pivot_v
        c1b = distance >= cfg_c.c1_close_above_pivot_min_pct
        c1_ok = bool(c1a and c1b)
        c2_ok = bool(
            bar.vol_ma_20d > 0
            and bar.volume >= cfg_c.c2_volume_min_ratio_vs_ma20 * bar.vol_ma_20d,
        )
        c3a = bar.close > bar.open
        c3b = (
            bar.body / bar.total_range >= cfg_c.c3_body_to_range_min
            if bar.total_range > 0 else False
        )
        c3c = (
            bar.body >= cfg_c.c3_body_to_mean_min_ratio * bar.mean_body_20d
            if bar.mean_body_20d > 0 else False
        )
        c3_ok = bool(c3a and c3b and c3c)
        if cfg_c.c4_use_relative_1_1_rule:
            c4_ok = _evaluate_c4_regle_1_1(
                daily, daily_ts, pivot_v,
                lookback_days=cfg_c.c4_micro_base_lookback_days,
                tolerance_pct=cfg_c.c4_tolerance_pct,
            )
        else:
            c4_ok = True
        if c1_ok and c2_ok and c3_ok and c4_ok:
            detection_day = daily_ts
            detection_record = {
                "c1": True, "c2": True, "c3": True, "c4": True,
                "vol_ratio": bar.volume / bar.vol_ma_20d if bar.vol_ma_20d else None,
                "distance_pct": distance,
            }
            break

    if detection_day is not None:
        sub["c1"] = sub["c2"] = sub["c3"] = sub["c4"] = True
        details["detection_day"] = detection_day.date().isoformat()
        details["c_record"] = detection_record
        passed = True
    else:
        # No daily candle satisfied all 4. Re-build the Friday close
        # bar metrics for diagnostic transparency (which sub blocks).
        bar = _build_breakout_candle(daily, breakout_date)
        distance = (bar.close - pivot_v) / pivot_v
        c1a = bar.close > pivot_v
        c1b = distance >= cfg_c.c1_close_above_pivot_min_pct
        sub["c1"] = bool(c1a and c1b)
        details["c1"] = {"c1a": c1a, "c1b": c1b, "distance_pct": distance}
        sub["c2"] = bool(
            bar.vol_ma_20d > 0
            and bar.volume >= cfg_c.c2_volume_min_ratio_vs_ma20 * bar.vol_ma_20d,
        )
        details["c2"] = {
            "vol_ratio": bar.volume / bar.vol_ma_20d if bar.vol_ma_20d else None,
        }
        c3a = bar.close > bar.open
        c3b = (
            bar.body / bar.total_range >= cfg_c.c3_body_to_range_min
            if bar.total_range > 0 else False
        )
        c3c = (
            bar.body >= cfg_c.c3_body_to_mean_min_ratio * bar.mean_body_20d
            if bar.mean_body_20d > 0 else False
        )
        sub["c3"] = bool(c3a and c3b and c3c)
        details["c3"] = {"c3a": c3a, "c3b": c3b, "c3c": c3c}
        # c4 — règle 1/1 LSL on Friday (diagnostic only when no daily passed)
        if cfg_c.c4_use_relative_1_1_rule:
            c4_ok = _evaluate_c4_regle_1_1(
                daily, breakout_date, pivot_v,
                lookback_days=cfg_c.c4_micro_base_lookback_days,
                tolerance_pct=cfg_c.c4_tolerance_pct,
            )
            sub["c4"] = c4_ok
            details["c4"] = {"regle_1_1": c4_ok, "distance_pct": distance}
        else:
            sub["c4"] = True
            details["c4"] = {"checked": False}
        passed = False

    return FilterCResult(
        name="FILTER_C_V2_LSL",
        passed=passed,
        sub_results=sub,
        details=details,
    )


# ===========================================================================
# FILTER D v2.0 — Reduced exclusions (d3 + d6 only)
# ===========================================================================
def evaluate_filter_d_v2(
    daily: pd.DataFrame,
    *,
    ticker: str,  # noqa: ARG001 — kept for signature parity with v1.1
    config: StrategyConfig,
    breakout_date: pd.Timestamp,
    macro_report: MacroFreshnessReport,
    entry_pct_above_close: float | None = None,
    stop_pct_below_close: float | None = None,
) -> FilterDResult:
    """v2.0 LSL — Filter D reduced (d3 regle -1.5 + d6 liquidity).

    SUPPRESSIONS vs v1.1 :
        - d1 climax (LSL = exit rule, not entry)
        - d2 earnings (LSL = breakout catalyst possible)
        - d4 / d5 (Strategist invention extra-LSL)
    """
    v2 = _v2_cfg(config)
    cfg_d = v2.filter_d_exclusions
    sub: dict[str, bool] = {}
    details: dict[str, Any] = {}

    # d3 — distance entry-stop reasonable (regle -1.5 LSL relative)
    # source: Jean-Yves screening permissif 2026-05-15 — d3 N'EST PLUS
    # un gating filter (Jean-Yves gere position sizing manuellement).
    # On COMPUTE le r_pct pour info mais on retourne TRUE (pass-through).
    if entry_pct_above_close is None or stop_pct_below_close is None:
        sub["d3"] = True  # screening pass-through
        details["d3"] = {"reason": "entry/stop not provided — pass-through"}
    else:
        r_pct = entry_pct_above_close + stop_pct_below_close
        sub["d3"] = True  # screening pass-through
        details["d3"] = {"r_pct": r_pct, "regle_minus_1_5": True}

    # d6 — liquidity minimum (very low threshold for screening)
    avg_vol = _avg_volume_20d_v2(daily, breakout_date)
    sub["d6"] = (
        avg_vol is not None
        and avg_vol >= cfg_d.d6_min_avg_volume_20d_eur
    )
    details["d6"] = {
        "avg_vol_20d": avg_vol,
        "macro_status": macro_report.status,
    }

    passed = all(sub.values())
    return FilterDResult(
        name="FILTER_D_V2_LSL",
        passed=passed,
        sub_results=sub,
        details=details,
    )


# ===========================================================================
# Helpers
# ===========================================================================
def _above_sma_at(
    weekly: pd.DataFrame, ref_date: pd.Timestamp, *, period: int,
) -> bool:
    """Check close > SMA(period) at ref_date."""
    sub = weekly.loc[weekly.index <= ref_date]
    if len(sub) < period:
        return False
    sma_val = sub["close"].tail(period).mean()
    last_close = float(sub["close"].iloc[-1])
    return last_close > sma_val


def _last_close_at_or_before_v2(
    daily: pd.DataFrame, ref_date: pd.Timestamp,
) -> float | None:
    sub = daily.loc[daily.index <= ref_date]
    if sub.empty:
        return None
    return float(sub["close"].iloc[-1])


def _evaluate_b1_v2(
    weekly: pd.DataFrame, ref_date: pd.Timestamp, cfg: Any,
) -> tuple[bool, dict[str, Any]]:
    """v2.0 B1 — trend haussiere de fond (Miss_Monde + Boik)."""
    sub = weekly.loc[weekly.index <= ref_date]
    duration = cfg.trend_duration_min_weeks
    if len(sub) < duration + 50:  # need SMA50 warmup
        return False, {"reason": "insufficient history"}

    # SMA20 > SMA50 alignment
    sma20 = sub["close"].rolling(20).mean()
    sma50 = sub["close"].rolling(50).mean()
    sma_ok = bool(sma20.iloc[-1] > sma50.iloc[-1])

    # Gain >= trend_gain_min_pct over duration weeks
    if len(sub) < duration + 1:
        return False, {"reason": "insufficient history for gain"}
    gain = (
        float(sub["close"].iloc[-1]) - float(sub["close"].iloc[-duration - 1])
    ) / float(sub["close"].iloc[-duration - 1])
    gain_ok = gain >= cfg.trend_gain_min_pct

    # max_overlap_ratio — count weekly bars whose high <= prev high
    # over recent trend
    recent = sub.tail(duration)
    if len(recent) >= 2:
        prev = recent["high"].shift(1)
        overlap = (recent["high"] <= prev).sum() / len(recent)
        overlap_ok = float(overlap) <= cfg.max_overlap_ratio
    else:
        overlap_ok = True

    passed = sma_ok and gain_ok and overlap_ok
    return passed, {
        "sma_ok": sma_ok, "gain": gain, "gain_ok": gain_ok,
        "overlap_ok": overlap_ok,
    }


def _is_ta_ushape(
    weekly: pd.DataFrame,
    ref_date: pd.Timestamp,
    cfg: Any,
) -> bool:
    """DEC-047bis module 42-bis / RFC-2 — U-shape discriminant TA.

    Convention chartiste LSL Miss_Monde p.7 : TA "tasse" = U-shape avec
    bord gauche ≈ bord droit + fond profond au milieu temporel + anse
    finale. TB = base latérale serrée (consolidation plate sans U-shape).

    Critères U-shape (3 chartiste) :
    1. left_rim = max(high) sur le premier tiers de la fenêtre
    2. right_rim = max(high) sur le dernier tiers
    3. cup_bottom = min(low) entre les deux tiers (middle ratio
       ``cup_bottom_min_position`` à ``cup_bottom_max_position`` de la
       fenêtre, default 30-70 %)
    4. left_rim ≈ right_rim (tolérance ``ushape_rim_equality_pct``,
       default 5 %)
    5. Drawdown left_rim → cup_bottom ≥ ``ta_min_drawdown`` (existing)
    6. Duration window ≥ ``consolidation_lookback_weeks`` (existing,
       garanti par slice tail)

    Returns ``True`` si tous critères satisfaits ; ``False`` sinon.

    Bénéfice protection DEC-046 #4 : Cluster B nov 2013 (drawdown ~10 %
    + base latérale serrée) → U-shape false → preserved TB classification.
    Cluster A jan 2012 (drawdown ~22 % + tasse U-shape avril-déc 2011)
    → U-shape true → reclassif TA.
    """
    sub = weekly.loc[weekly.index <= ref_date]
    lookback = cfg.consolidation_lookback_weeks
    if len(sub) < lookback + 5:
        return False

    window = sub.tail(lookback)
    if len(window) < 6:
        return False

    # Split window into thirds for rim detection.
    third = max(1, len(window) // 3)
    left_third = window.iloc[:third]
    right_third = window.iloc[-third:]

    left_rim = float(left_third["high"].max())
    right_rim = float(right_third["high"].max())
    if left_rim <= 0:
        return False

    # Rim equality check.
    rim_diff_pct = abs(left_rim - right_rim) / left_rim
    if rim_diff_pct > cfg.ushape_rim_equality_pct:
        return False

    # Cup bottom : min(low) anywhere in window.
    cup_bottom = float(window["low"].min())
    cup_bottom_idx = int(window["low"].argmin())
    cup_position = cup_bottom_idx / max(1, len(window) - 1)

    # Cup bottom must sit in the middle band of the window.
    if not (
        cfg.ushape_cup_bottom_min_position
        <= cup_position
        <= cfg.ushape_cup_bottom_max_position
    ):
        return False

    # Drawdown left_rim → cup_bottom must reach ta_min_drawdown.
    drawdown = (left_rim - cup_bottom) / left_rim
    return drawdown >= cfg.ta_min_drawdown


def _is_ta_handle_present(
    weekly: pd.DataFrame,
    ref_date: pd.Timestamp,
    cfg: Any,
) -> bool:
    """DEC-050 module 44 / RFC-1 — TA handle (anse) discriminant.

    Convention chartiste LSL Miss_Monde p.7 : TA = Tasse-ET-Anse. Pré-
    DEC-050 le détecteur ne validait que la tasse (cf. ``_is_ta_ushape``)
    sans exiger la poignée finale. Bug #1 brief module 44 : HYQ.DE
    2016 (U-shape jan-juin + BO vertical 27-05 sans anse) faussement
    classifié TA. Le handle scan une mini-base 2-6 sem près de la lèvre
    droite pré-BO :

    1. Slice ``post_cup`` = barres après ``cup_bottom_idx`` (descente
       U-shape OK, on cherche l'anse dans la phase remontée).
    2. ``tail`` = derniers ``ta_handle_max_weeks`` barres pré-ref_date.
       Doit contenir ≥ ``ta_handle_min_weeks`` barres (sinon pas assez
       d'historique pour une anse propre).
    3. Mini-base : ``(tail_high - tail_low) / tail_high
       < ta_handle_max_range_pct`` (plage anse contenue).
    4. Proximité rim droite : ``tail_high ≥ right_rim *
       (1 - ta_handle_rim_proximity_pct)`` (l'anse doit toucher la
       lèvre droite, pas être 20% sous).

    Kill-switch defensive ``ta_handle_required: true`` par défaut
    (chartiste-fidèle). Toggle ``false`` disponible YAML pour escape
    hatch Round 3.1 propriétaire si over-rejection constatée empirique.

    Returns ``True`` si tous critères satisfaits ; ``False`` sinon
    (cas brief : HYQ.DE 2016-05-27 → False, AOF.DE 2025-06-06 → False).
    """
    sub = weekly.loc[weekly.index <= ref_date]
    lookback = cfg.consolidation_lookback_weeks
    if len(sub) < lookback + 5:
        return False
    window = sub.tail(lookback)
    if len(window) < cfg.ta_handle_min_weeks + 1:
        return False

    third = max(1, len(window) // 3)
    right_third = window.iloc[-third:]
    right_rim = float(right_third["high"].max())
    if right_rim <= 0:
        return False

    cup_bottom_idx = int(window["low"].argmin())
    post_cup = window.iloc[cup_bottom_idx + 1:]
    if len(post_cup) < cfg.ta_handle_min_weeks:
        return False

    tail = post_cup.tail(cfg.ta_handle_max_weeks)
    if len(tail) < cfg.ta_handle_min_weeks:
        return False

    tail_high = float(tail["high"].max())
    tail_low = float(tail["low"].min())
    if tail_high <= 0:
        return False

    handle_range = (tail_high - tail_low) / tail_high
    if handle_range > cfg.ta_handle_max_range_pct:
        return False

    return tail_high >= right_rim * (1.0 - cfg.ta_handle_rim_proximity_pct)


def _validate_ta_3_points_on_pivot(
    weekly: pd.DataFrame,
    ref_date: pd.Timestamp,
    pivot: Pivot | None,
    cfg: Any,
) -> bool:
    """DEC-050.3 module 44 Round 3.3 Item 4 / F5 — TA 3-points structurel.

    Convention chartiste TA Miss Monde authentique (propriétaire
    clarification 2026-05-18) :

    .. code-block:: text

       "1"            right_rim_cup        right_rim_anse
       left_rim_cup   = left_rim_anse           |
            |               |                   v
            v               v                  BO ↗
            ↘   (cup)    ↗ ↘  (anse) ↗
              ↘        ↗     ↘    ↗
       ═══════════════════════════ PIVOT
                  cup_bottom

    3 points structurels doivent TOUS être proches du pivot :
    1. ``left_rim_cup`` = max(high) sur le premier tiers de la fenêtre
    2. ``right_rim_cup`` = max(high) sur le tiers central (= jonction
       descente cup / remontée vers anse)
    3. ``right_rim_anse`` = max(high) sur le dernier tiers (= lèvre
       droite anse pré-BO)

    Tolérance propriétaire : "rarement parfait mais proche" →
    ``ta_3_points_proximity_pct`` (default 5%).

    FAIL-CLOSED si ``pivot is None`` (impossible mesurer proximité).

    Cas brief : résout F4 PPC out-of-distribution (PPC right_rim_anse
    ne touche pas pivot, ≈ 89% du pivot → fail proximity → AMBIGUOUS).

    Returns ``True`` si les 3 points ∈ [pivot * (1 - tol), pivot *
    (1 + tol)] ; ``False`` sinon (downstream : downgrade pattern
    AMBIGUOUS via ``compute_signal_score``).
    """
    if pivot is None or pivot.value <= 0:
        return False
    sub = weekly.loc[weekly.index <= ref_date]
    lookback = cfg.consolidation_lookback_weeks
    if len(sub) < lookback + 5:
        return False
    window = sub.tail(lookback)
    handle_max = int(getattr(cfg, "ta_handle_max_weeks", 6))
    if len(window) < (handle_max + 9):
        return False

    cup_bottom_idx = int(window["low"].argmin())
    if cup_bottom_idx < 2 or cup_bottom_idx >= len(window) - handle_max:
        # cup_bottom doit être ni en début (pas de left_rim) ni en
        # fin (handle window doit suivre).
        return False

    # 1) left_rim_cup = max(high) sur la phase descendante pré-cup_bottom
    left_rim_cup = float(
        window.iloc[:cup_bottom_idx]["high"].max(),
    )
    # 2) right_rim_cup = max(high) phase recovery post-cup_bottom,
    #    EXCLUS la handle window (les derniers handle_max bars).
    post_cup_recovery = window.iloc[
        cup_bottom_idx + 1: len(window) - handle_max
    ]
    if len(post_cup_recovery) == 0:
        return False
    right_rim_cup = float(post_cup_recovery["high"].max())
    # 3) right_rim_anse = max(high) sur la handle window (derniers
    #    handle_max bars pré-BO).
    right_rim_anse = float(window.tail(handle_max)["high"].max())

    tolerance = cfg.ta_3_points_proximity_pct
    pivot_low = pivot.value * (1.0 - tolerance)
    pivot_high = pivot.value * (1.0 + tolerance)

    return (
        pivot_low <= left_rim_cup <= pivot_high
        and pivot_low <= right_rim_cup <= pivot_high
        and pivot_low <= right_rim_anse <= pivot_high
    )


def _is_tb_authentic(
    weekly: pd.DataFrame,
    ref_date: pd.Timestamp,
    cfg: Any,
) -> bool:
    """DEC-051 module 45 / Round 3.4 Item 3 — TB strict authentique.

    Bug B propriétaire 2026-05-18 : 61/64 Miss Monde post Round 3.3 sont
    TB classifiées à tort (95%) avec range énorme. Cas révélateur
    LOTB.BR 2024-08-30 : drawdown 4.3% (≤ tb_max_drawdown 0.10 = TB
    candidate) MAIS range 31% sur 32 sem (= consolidation latérale
    large, pas TB chartiste serrée).

    Convention chartiste LSL TB authentique :
    1. **Range** : ``(max(high) - min(low)) / median(close) <
       tb_max_range_pct`` (default 12%)
    2. **BB CV** : BB width CV stable < ``tb_max_bb_cv`` (default 5%)
    3. **Durée** : ``tb_duration_min_weeks <= duration <=
       tb_duration_max_weeks`` (default 4-12 sem)

    L'algorithme utilise la même fenêtre que ``_detect_pattern_type``
    (``consolidation_lookback_weeks`` tail), MAIS détecte
    automatiquement la durée effective de la consolidation tight
    (continue tail jusqu'au breakout violation) pour distinguer une
    vraie TB serrée d'une consolidation longue large.

    Returns ``True`` si TB authentique chartiste, ``False`` sinon
    (downstream : ``_detect_pattern_type`` downgrade AMBIGUOUS).
    """
    sub = weekly.loc[weekly.index <= ref_date]
    lookback = cfg.consolidation_lookback_weeks
    if len(sub) < lookback + 5:
        return False
    window = sub.tail(lookback)

    # Step 1 : détecter la durée tight tail (en partant de ref_date
    # vers le passé, jusqu'à sortie de la bande médiane).
    band_pct = cfg.tb_max_range_pct / 2.0
    median_recent = float(
        window["close"].tail(min(8, len(window))).median(),
    )
    if median_recent <= 0:
        return False
    upper = median_recent * (1 + band_pct)
    lower = median_recent * (1 - band_pct)
    # DEC-051.3 / Round 3.4.3 Item 1 — Bug #1 fix : exclure BO bar du
    # tight_count. Pre-fix : closes_rev incluait la dernière barre
    # (= BO close), souvent hors-band quand BO ferme au-dessus de la
    # consolidation. → tight_count=0 systématique (cas LOTB.BR 2015,
    # ADOC.PA 2014, DBV.PA 2014). Diagnostic Round 3.4.2 probe TB.
    closes_rev = list(reversed(window["close"].iloc[:-1].tolist()))
    tight_count = 0
    for close in closes_rev:
        if lower <= close <= upper:
            tight_count += 1
        else:
            break

    # Step 2 : durée tight doit être dans [min, max] sem.
    if not (
        cfg.tb_duration_min_weeks
        <= tight_count
        <= cfg.tb_duration_max_weeks
    ):
        return False

    # Step 3 : range + BB CV calculés SUR LA TIGHT ZONE uniquement
    # (pas sur le lookback complet). C'est le scoping chartiste-correct :
    # la zone TB est définie par la tight tail, pas par la fenêtre
    # arbitraire de détection.
    # DEC-051.3 / Round 3.4.3 Item 1 — exclure BO bar également de la
    # tight_zone (cohérent avec tight_count qui ignore BO).
    tight_zone = window.iloc[:-1].tail(tight_count)
    high_max = float(tight_zone["high"].max())
    low_min = float(tight_zone["low"].min())
    tight_median = float(tight_zone["close"].median())
    if tight_median <= 0:
        return False
    range_pct = (high_max - low_min) / tight_median
    if range_pct > cfg.tb_max_range_pct:
        return False

    # BB CV : besoin de SMA20 sliding sur full history (pour smoothing
    # stable) + CV mesurée SUR LA TIGHT ZONE uniquement (chartiste-
    # correct = la TB est mesurée sur sa propre zone, pas mélangée avec
    # pré-tight).
    # DEC-051.3 / Round 3.4.3 Item 2 — Bug #2 fix : compute BB width sur
    # full history puis tail(tight_count). Pre-fix bb_window=20 hardcoded
    # donnait NaN (1 valid SMA20 point) ; intermediate fix bb_window=47
    # incluait pré-tight → CV gonflée. Le scoping correct est :
    # smoothing sur sub (≥ 20 bars), CV sur tight zone uniquement.
    if len(sub) < 21:  # besoin 20 bars + 1 pour rolling stable
        return False
    sma20_full = sub["close"].rolling(20).mean()
    rolling_std_full = sub["close"].rolling(20).std()
    bb_width_full = (4 * rolling_std_full / sma20_full).dropna()
    # tight zone : derniers tight_count bars de bb_width (en excluant
    # potentiellement BO bar via shift d'1 si BO inclus dans sub).
    # NB : bb_width est aligné sur sub.index → tail(tight_count + 1)
    # capture la zone tight + BO ; on prend [:-1] pour exclure BO.
    bb_width_tight = bb_width_full.iloc[:-1].tail(tight_count)
    if len(bb_width_tight) < 2 or bb_width_tight.mean() <= 0:
        return False
    bb_cv = float(bb_width_tight.std() / bb_width_tight.mean())
    return bb_cv <= cfg.tb_max_bb_cv


def _validate_rim_recovery(
    weekly: pd.DataFrame,
    ref_date: pd.Timestamp,
    pivot: Pivot | None,
    cfg: Any,
) -> bool:
    """DEC-050 module 44 / RFC-2 — rim recovery validator pré-BO.

    Convention LSL Miss_Monde p.7 : la lèvre droite doit revenir près
    du pivot (= début zone ascendante) et former une mini-base de
    ``rim_recovery_pre_bo_weeks`` AVANT le breakout. Sans cette
    validation, n'importe quel rebound post-cup_bottom devient un
    BO TA faussement.

    Algorithme :
    1. Slice ``[ref_date - pre_bo_weeks, ref_date)`` — EXCLUS la barre
       BO elle-même (ref_date) car on évalue le rim AVANT cassure.
    2. ``max_close_pre_bo = max(close)`` sur le slice.
    3. PASS si ``max_close_pre_bo >= pivot.value *
       (1 - rim_recovery_tolerance_pct)`` (tolérance défaut 3%).

    FAIL-CLOSED si ``pivot is None`` (pas de pivot = pas de rim
    recovery possible — cohérent FAIL-CLOSED earnings CLAUDE.md).

    Cas brief : PPC 2014-03-14 pivot 17.52€, lèvre droite ~17.0€
    (~3% en-dessous, dépend de la tolérance YAML) puis BO direct
    à 19.14€ → False expected (downgrade AMBIGUOUS).

    Returns ``True`` si rim recovery satisfaite ; ``False`` sinon
    (downstream : ``compute_signal_score`` downgrade pattern_type
    AMBIGUOUS).
    """
    if pivot is None or pivot.value <= 0:
        return False
    sub = weekly.loc[weekly.index <= ref_date]
    pre_bo_weeks = cfg.rim_recovery_pre_bo_weeks
    tolerance = cfg.rim_recovery_tolerance_pct
    if pre_bo_weeks <= 0:
        return True  # disabled — equivalent to "always pass"
    if len(sub) < pre_bo_weeks + 1:
        return False
    # Slice [ref_date - pre_bo_weeks, ref_date) — EXCLUS ref_date.
    slice_pre_bo = sub["close"].iloc[-(pre_bo_weeks + 1):-1]
    if len(slice_pre_bo) == 0:
        return False
    max_close_pre_bo = float(slice_pre_bo.max())
    return max_close_pre_bo >= pivot.value * (1.0 - tolerance)


def _detect_pattern_type(
    weekly: pd.DataFrame, ref_date: pd.Timestamp, cfg: Any,
) -> _PatternTypeDetection:
    """Detect TA (Tasse & Anse) vs TB (Tight Base) on consolidation window.

    DEC-047bis module 42-bis / RFC-3 — U-shape discriminant first (TA
    priority), threshold-based fallback.

    DEC-050 module 44 / RFC-1 — TA = U-shape AND handle present (Bug #1
    brief). Kill-switch ``ta_handle_required`` (default True) — quand
    True, l'absence d'anse force AMBIGUOUS (pas TA lenient). Side-fix
    F3 : la zone grise drawdown∈(tb_max, ta_min) sans U-shape retourne
    désormais AMBIGUOUS au lieu de "TA lenient" (cas AOF.DE 2025 "ni
    TA ni TB" type — pré-DEC-050 le code line 643 acceptait TA à tort).
    """
    sub = weekly.loc[weekly.index <= ref_date]
    lookback = cfg.consolidation_lookback_weeks
    if len(sub) < lookback + 5:
        return _PatternTypeDetection(
            pattern_type="AMBIGUOUS",
            max_drawdown=0.0,
            pre_consolidation_high=0.0,
            consolidation_low=0.0,
        )

    window = sub.tail(lookback)
    pre_high = float(window["high"].iloc[: lookback // 2].max())
    cons_low = float(window["low"].iloc[lookback // 2:].min())
    if pre_high <= 0:
        return _PatternTypeDetection(
            pattern_type="AMBIGUOUS", max_drawdown=0.0,
            pre_consolidation_high=0.0, consolidation_low=0.0,
        )
    drawdown = (pre_high - cons_low) / pre_high

    # DEC-047bis RFC-3 + DEC-050 RFC-1 — U-shape priority + handle gate.
    # TA = U-shape AND handle present (Miss_Monde p.7). Kill-switch
    # ta_handle_required (default True) — quand False, le handle check
    # est skip (escape hatch Round 3.1 over-rejection propriétaire).
    if _is_ta_ushape(weekly, ref_date, cfg):
        handle_required = getattr(cfg, "ta_handle_required", True)
        if (not handle_required) or _is_ta_handle_present(
            weekly, ref_date, cfg,
        ):
            return _PatternTypeDetection(
                pattern_type="TA",
                max_drawdown=drawdown,
                pre_consolidation_high=pre_high,
                consolidation_low=cons_low,
            )
        # U-shape OK mais anse absente — downgrade AMBIGUOUS (cas Bug #1
        # HYQ.DE 2016-05-27 type tasse-sans-anse).
        return _PatternTypeDetection(
            pattern_type="AMBIGUOUS",
            max_drawdown=drawdown,
            pre_consolidation_high=pre_high,
            consolidation_low=cons_low,
        )

    # Threshold-based fallback (DEC-050 RFC-1 side-fix F3 : zone grise
    # → AMBIGUOUS au lieu de TA lenient).
    if drawdown >= cfg.ta_min_drawdown:
        pattern = "TA"
    elif drawdown <= cfg.tb_max_drawdown:
        pattern = "TB"
    else:
        # DEC-050 RFC-1 side-fix F3 — zone grise (entre tb_max et
        # ta_min) sans U-shape → AMBIGUOUS chartiste-fidèle (cas
        # AOF.DE 2025-06-06 verdict propriétaire "ni TA ni TB").
        # Pré-DEC-050 : pattern = "TA"  # lenient (Bug #1 contributeur).
        pattern = "AMBIGUOUS"

    # DEC-051 module 45 / Round 3.4 Item 3 — Bug B fix TB strict authentique.
    # TB candidate (drawdown <= tb_max_drawdown) ne passe que si
    # range + BB CV + durée respectent la convention chartiste TB serrée.
    # Cas révélateur LOTB.BR 2024-08-30 (drawdown 4.3% OK MAIS range 31%
    # = pas TB chartiste) → downgrade AMBIGUOUS.
    tb_authentic_required = bool(
        getattr(cfg, "tb_authentic_required", False),
    )
    if (
        tb_authentic_required
        and pattern == "TB"
        and not _is_tb_authentic(weekly, ref_date, cfg)
    ):
        pattern = "AMBIGUOUS"

    return _PatternTypeDetection(
        pattern_type=pattern,
        max_drawdown=drawdown,
        pre_consolidation_high=pre_high,
        consolidation_low=cons_low,
    )


def _evaluate_b2_personnalite(
    weekly: pd.DataFrame, ref_date: pd.Timestamp, cfg: Any,
) -> bool:
    """v2.0 B2 — count weekly bars with gain >= strong_bar_gain_pct."""
    sub = weekly.loc[weekly.index <= ref_date]
    if len(sub) < cfg.lookback_pre_consolidation_weeks + 1:
        return False
    window = sub.tail(cfg.lookback_pre_consolidation_weeks)
    if len(window) < 2:
        return False
    pct_changes = (window["close"] / window["close"].shift(1)) - 1.0
    strong = (pct_changes >= cfg.strong_bar_gain_pct).sum()
    return int(strong) >= cfg.min_strong_bars


def _evaluate_b5_bb_stables(
    weekly: pd.DataFrame, ref_date: pd.Timestamp, cfg: Any, *, is_tb: bool,
) -> bool:
    """v2.0 B5 — SMA20 slope flat + BB width CV stable.

    Scans for any ``window``-week sub-window in the last 20 weekly bars
    (excluding the most recent run-up that often pollutes immediate
    pre-breakout stats). LSL fidelity : the consolidation may be
    1-4 weeks before the breakout candle when a parabolic run-up
    precedes (cf. ADOCIA 2014 — consolidation Apr-Aug, run-up Sept
    12-26).
    """
    sub = weekly.loc[weekly.index <= ref_date]
    window = cfg.bb_width_stability_window_weeks
    if len(sub) < 20 + window:
        return False

    sma20 = sub["close"].rolling(20).mean()
    rolling_std = sub["close"].rolling(20).std()
    bb_width = 4 * rolling_std / sma20
    cv_max = (
        cfg.bb_width_stability_cv_max_tb if is_tb
        else cfg.bb_width_stability_cv_max
    )
    slope_max = cfg.sma20_slope_max_abs_pct_per_week

    scan_n = min(20, len(bb_width) - 1)  # last 20 weekly bars
    # Try sub-windows from oldest to newest within the scan range.
    # Accept the FIRST window that satisfies both slope and CV checks.
    for end_offset in range(scan_n - window + 1):
        # window bars ending at index (-1 - end_offset)
        end_idx = -1 - end_offset
        start_idx = end_idx - window + 1
        sma_slice = sma20.iloc[start_idx: end_idx + 1].dropna()
        bb_slice = bb_width.iloc[start_idx: end_idx + 1].dropna()
        if len(sma_slice) < window or len(bb_slice) < window:
            continue
        if sma_slice.iloc[0] == 0 or bb_slice.mean() == 0:
            continue
        slope_pct = abs(
            sma_slice.iloc[-1] - sma_slice.iloc[0],
        ) / abs(sma_slice.iloc[0]) / window
        cv = float(bb_slice.std() / bb_slice.mean())
        if slope_pct <= slope_max and cv <= cv_max:
            return True
    return False


def _evaluate_b6_micro_base(
    daily: pd.DataFrame, ref_date: pd.Timestamp, pivot_value: float, cfg: Any,
) -> bool:
    """v2.0 B6 — amplitude micro base relative au pivot.

    source: Miss_Monde p.4 + Sizer_le_R p.4 — micro base = pivot - low.

    Implementation : scans the last 30 trading days for a 5-day window
    where every daily high stays below the pivot (with the
    ``distance_pivot_max_pct`` tolerance). If such a window exists,
    the amplitude is measured on it (last-found wins, i.e. closest to
    breakout). LSL micro base may be 1-4 weeks before breakout when a
    parabolic run-up precedes the breakout candle (e.g. ADOCIA 2014
    consolidation Aug 22 - Sept 5 then run-up Sept 12-26).
    """
    sub = daily.loc[daily.index <= ref_date]
    if len(sub) < 6 or pivot_value <= 0:
        return False

    # Scan last 30 days (excluding the breakout day itself) for a 5-day
    # window where all highs <= pivot * (1 + distance_pivot_max_pct).
    scan_window = sub.iloc[-31:-1]  # up to 30 days before breakout
    if len(scan_window) < 5:
        return False

    pivot_cap = pivot_value * (1 + cfg.distance_pivot_max_pct)
    # Scan all candidate 5-day windows where every high stays under
    # ``pivot_cap`` and pick the tightest (smallest pivot - low).
    best_amplitude: float | None = None
    for end_idx in range(len(scan_window) - 1, 3, -1):
        candidate = scan_window.iloc[end_idx - 4: end_idx + 1]
        if len(candidate) < 5:
            continue
        if not (candidate["high"] <= pivot_cap).all():
            continue
        cand_low = float(candidate["low"].min())
        cand_amp = (pivot_value - cand_low) / pivot_value
        if cand_amp <= 0:
            continue
        if best_amplitude is None or cand_amp < best_amplitude:
            best_amplitude = cand_amp

    if best_amplitude is None:
        return False
    return best_amplitude <= cfg.amplitude_micro_base_max_pct


def _evaluate_c4_regle_1_1(
    daily: pd.DataFrame, breakout_date: pd.Timestamp, pivot_value: float,
    *, lookback_days: int, tolerance_pct: float,
) -> bool:
    """LSL Sizer_le_R p.4 — Regle 1/1.

    amplitude_micro_base = pivot - lowest_5d_pre_breakout
    niveau_entry_max = pivot + amplitude_micro_base
    close_breakout <= niveau_entry_max (with optional tolerance)
    """
    sub = daily.loc[daily.index <= breakout_date]
    if len(sub) < lookback_days + 1 or pivot_value <= 0:
        return False
    pre_breakout = sub.iloc[-(lookback_days + 1):-1]
    low_n = float(pre_breakout["low"].min())
    amplitude = pivot_value - low_n
    if amplitude <= 0:
        return False
    niveau_entry_max = pivot_value + amplitude * (1 + tolerance_pct)
    breakout_close = float(sub["close"].iloc[-1])
    return breakout_close <= niveau_entry_max


def _avg_volume_20d_v2(
    daily: pd.DataFrame, breakout_date: pd.Timestamp,
) -> float | None:
    sub = daily.loc[daily.index <= breakout_date]
    if len(sub) < 21:
        return None
    return float(sub["volume"].iloc[-21:-1].mean())


@dataclass(frozen=True, slots=True)
class LslTradeLevels:
    """v2.0 LSL trade levels — regle 1/1 + regle -1.5.

    source: Sizer_le_R p.4 (regle 1/1) + p.11-12 (regle -1.5).
    """

    close: float
    entry_ref: float
    entry_max: float
    stop_loss: float
    target_1r: float
    target_2r: float
    amplitude: float


def compute_lsl_trade_levels(
    daily: pd.DataFrame,
    pivot_value: float,
    breakout_date: pd.Timestamp,
    *,
    micro_base_lookback_days: int = 30,
    distance_pivot_max_pct: float = 0.03,
) -> LslTradeLevels | None:
    """v2.0 LSL levels via regles 1/1 (entry) and -1.5 (stop).

    source:
        Sizer_le_R p.4 — entry_max = pivot + amplitude_micro_base
        Sizer_le_R p.11-12 — stop = entry - 1.5 * amplitude_micro_base

    Scans the last ``micro_base_lookback_days`` for a 5-day window
    where every daily high stays below ``pivot * (1 + distance_pivot_max_pct)``.
    Selects the tightest amplitude (smallest pivot - low) found
    among such windows. Returns ``None`` if no valid micro base is
    found in the lookback (parabolic run-up patterns may yield None).
    """
    sub = daily.loc[daily.index <= breakout_date]
    if len(sub) < 6 or pivot_value <= 0:
        return None
    breakout_close = float(sub["close"].iloc[-1])
    scan_window = sub.iloc[-(micro_base_lookback_days + 1):-1]
    if len(scan_window) < 5:
        return None
    pivot_cap = pivot_value * (1 + distance_pivot_max_pct)

    best_low = None
    for end_idx in range(len(scan_window) - 1, 3, -1):
        cand = scan_window.iloc[end_idx - 4: end_idx + 1]
        if len(cand) < 5:
            continue
        if (cand["high"] <= pivot_cap).all():
            cand_low = float(cand["low"].min())
            if best_low is None or cand_low > best_low:
                # tightest = highest low (smallest amplitude).
                best_low = cand_low
    if best_low is None:
        return None

    amplitude = pivot_value - best_low
    if amplitude <= 0:
        return None

    entry_max = pivot_value + amplitude  # regle 1/1
    entry_ref = pivot_value + amplitude * 0.5  # mid-point reference
    stop_loss = entry_ref - 1.5 * amplitude  # regle -1.5
    target_1r = entry_ref + amplitude  # 1R target
    target_2r = entry_ref + 2 * amplitude

    return LslTradeLevels(
        close=breakout_close,
        entry_ref=entry_ref,
        entry_max=entry_max,
        stop_loss=stop_loss,
        target_1r=target_1r,
        target_2r=target_2r,
        amplitude=amplitude,
    )


__all__ = [
    "LslTradeLevels",
    "compute_lsl_trade_levels",
    "evaluate_filter_a_v2",
    "evaluate_filter_b_v2",
    "evaluate_filter_c_v2",
    "evaluate_filter_d_v2",
]
