"""Pattern dates chartiste-fidèles — module 42 / DEC-047.

source : brief `docs/briefs/brief_module_42_backend_chartiste_complete_v1_0.md`
+ recadrage Jean-Yves R17 2026-05-17 (anti-workaround JS).

Algo chartiste backend complet :
* :func:`detect_post_pivot_peak` (Item 2) — sommet "1 Fin hausse"
  algorithmique (max high post-pivot, pré-retracement confirmé)
* :func:`compute_annotation_dates` (Item 3, déplacé depuis
  scoring.py + enrichi) — annotation_2a candle suivant peak
* :func:`validate_breakout_chartiste` (Item 4, RFC-2 Option B+C
  hybride) — validation BO chartiste sans gate downgrade

RFC-6 fusion : single source of truth pour dates chartistes, réduit
taille scoring.py (1115 lignes), tests isolés.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date as date_t
from typing import Any

import pandas as pd

from trader_bot.strategy.types import Pivot
from trader_bot.utils.logging import logger

# DEC-047 / RFC-1 acquit — peak detection thresholds hardcoded initial
# (configurable YAML post-empirique si justifié par audit visuel).
DEFAULT_RETRACEMENT_THRESHOLD_PCT: float = 0.05
DEFAULT_RETRACEMENT_MIN_WEEKS: int = 4


@dataclass(frozen=True, slots=True)
class AnnotationDates:
    """ISO date strings for LWC chart annotations 1/2a/2b/3 + 0/peak.

    DEC-045 module 40 v2.0 / RFC-1 schema preserved + DEC-047
    module 42 / RFC-1 enriched :
    - ``peak_date`` (NEW Item 2) : sommet "1 Fin hausse" algorithmique
    - ``annotation_2a_date`` (Item 3 corrigé) : candle suivant peak
      (vs first_touch approximation pre-fix)

    All fields are ISO ``YYYY-MM-DD`` strings (RFC-5 strict format)
    or ``None`` when the pivot/data is unavailable.
    """

    annotation_1_start_date: str | None
    annotation_1_end_date: str | None
    annotation_2a_date: str | None
    annotation_2b_date: str | None
    pivot_first_touch_date: str | None
    pivot_last_touch_date: str | None
    # DEC-047 module 42 / RFC-1 — NEW peak detection date.
    peak_date: str | None = None
    # DEC-047bis module 42-bis / RFC-1 Option A — wire population.
    # ``compute_annotation_dates`` orchestre ``validate_breakout_chartiste``
    # interne et expose ses outputs ici (single source of truth pour
    # backfill SQLite). Pre-fix module 42 : ces 2 champs étaient
    # accessibles uniquement via ``BreakoutValidation`` standalone
    # jamais appelée depuis ``compute_signal_score`` (issue #1
    # DEC-047 CONDITIONAL post-backfill #4 : 0 % peuplement).
    bo_chartiste_date: str | None = None
    pattern_high: float | None = None
    # DEC-051 module 45 / Round 3.4 Item 2 — Bug A fix annotations ordre.
    # ``True`` quand toutes les dates respectent l'ordre temporel attendu :
    #   annotation_1_start < annotation_1_end <= peak_date <=
    #   annotation_2a_date <= annotation_2b_date < bo_chartiste_date
    # ``False`` quand une inversion est détectée (e.g. peak < first_touch
    # = sommet pré-pattern survenu AVANT la première touche du pivot,
    # cas Bug A propriétaire 2026-05-18). Downstream :
    # ``compute_signal_score`` downgrade pattern → AMBIGUOUS.
    annotations_order_valid: bool = True
    annotations_order_reason: str | None = None


# ===========================================================================
# Item 2 — `detect_post_pivot_peak` (RFC-1 acquit thresholds hardcoded)
# ===========================================================================
def detect_post_pivot_peak(
    weekly: pd.DataFrame,
    pivot: Pivot,
    *,
    ref_date: pd.Timestamp,
    retracement_threshold_pct: float = DEFAULT_RETRACEMENT_THRESHOLD_PCT,
    retracement_min_weeks: int = DEFAULT_RETRACEMENT_MIN_WEEKS,
) -> pd.Timestamp | None:
    """Detect the post-pivot peak (sommet "1 Fin hausse").

    Convention chartiste LSL : sommet de la zone ascendante = max(high)
    entre ``pivot.first_touch`` et ``ref_date``, avec retracement
    confirmé (drawdown >= ``retracement_threshold_pct`` + N
    ``retracement_min_weeks`` candles consécutives lower highs).

    Returns ``None`` if no peak with confirmed retracement is found
    (e.g. pattern still building, no clear retracement yet).

    Args:
        weekly: weekly OHLCV DataFrame.
        pivot: detected pivot (touches[0] = first_touch reference).
        ref_date: weekly evaluation timestamp (BO Friday).
        retracement_threshold_pct: drawdown ratio (running_max - high) /
            running_max required to trigger retracement (default 5 %,
            RFC-1 acquit hardcoded initial).
        retracement_min_weeks: consecutive lower-high weekly bars
            required to confirm retracement (default 4 weeks).

    Returns:
        ``pd.Timestamp`` of the peak weekly bar, or ``None`` if no
        retracement confirmed.
    """
    if pivot is None or not pivot.touches:
        return None
    sorted_touches = sorted(pivot.touches, key=lambda t: t[0])
    first_touch = pd.Timestamp(sorted_touches[0][0])

    # Slice weekly window : [first_touch, ref_date] inclusive.
    window = weekly.loc[first_touch:ref_date]
    if len(window) < retracement_min_weeks + 2:
        return None

    running_max = float("-inf")
    running_max_idx: pd.Timestamp | None = None
    consecutive_lower_highs = 0
    confirmed_peak_idx: pd.Timestamp | None = None

    for ts, row in window.iterrows():
        high = float(row["high"])
        if high > running_max:
            running_max = high
            running_max_idx = ts
            consecutive_lower_highs = 0
            continue

        # Lower-high candle — track retracement.
        if running_max > 0:
            drawdown = (running_max - high) / running_max
            if drawdown >= retracement_threshold_pct:
                consecutive_lower_highs += 1
            else:
                consecutive_lower_highs = 0
        else:
            consecutive_lower_highs = 0

        if consecutive_lower_highs >= retracement_min_weeks:
            confirmed_peak_idx = running_max_idx
            break

    return confirmed_peak_idx


# ===========================================================================
# Item 3 — `compute_annotation_dates` enrichie (déplacé depuis scoring.py)
# ===========================================================================
def compute_annotation_dates(
    pivot: Pivot | None,
    weekly: pd.DataFrame,
    daily: pd.DataFrame | None,
    breakout_date: pd.Timestamp,
    *,
    b1_trend_duration_weeks: int,
    retracement_threshold_pct: float = DEFAULT_RETRACEMENT_THRESHOLD_PCT,
    retracement_min_weeks: int = DEFAULT_RETRACEMENT_MIN_WEEKS,
) -> AnnotationDates:
    """Compute LWC chart annotation dates — DEC-047bis enriched.

    DEC-045 module 40 v2.0 / RFC-1 schema preserved +
    DEC-047 module 42 / RFC-1 (peak_date) +
    DEC-047bis module 42-bis / RFC-1 Option A enriched
    (bo_chartiste_date + pattern_high orchestrated from
    :func:`validate_breakout_chartiste` — single source wire SQLite).

    Args:
        pivot: detected pivot (or ``None``).
        weekly: weekly OHLCV (required for peak detection).
        daily: daily OHLCV (DEC-047bis NEW — required for
            ``validate_breakout_chartiste`` follow-through check).
            ``None`` skips BO validation (legacy callers without
            daily, fields remain ``None``).
        breakout_date: BO weekly Friday timestamp.
        b1_trend_duration_weeks: pre-pattern trend window length.
        retracement_threshold_pct: peak detection threshold (RFC-1).
        retracement_min_weeks: peak detection consecutive weeks (RFC-1).

    Returns:
        :class:`AnnotationDates` with all chartiste dates +
        ``pattern_high`` float populated (single source wire SQLite).
    """
    if pivot is None or not pivot.touches:
        return AnnotationDates(
            None, None, None, None, None, None,
            peak_date=None,
            bo_chartiste_date=None,
            pattern_high=None,
        )

    sorted_touches = sorted(pivot.touches, key=lambda t: t[0])
    first_touch_date = sorted_touches[0][0]
    last_touch_date = sorted_touches[-1][0]
    first_touch_iso = _to_iso(first_touch_date)
    last_touch_iso = _to_iso(last_touch_date)

    # DEC-047 Item 2 — peak detection (sommet "1 Fin hausse").
    peak_ts = detect_post_pivot_peak(
        weekly, pivot, ref_date=breakout_date,
        retracement_threshold_pct=retracement_threshold_pct,
        retracement_min_weeks=retracement_min_weeks,
    )
    peak_iso = _to_iso(peak_ts) if peak_ts is not None else None

    # DEC-047 Item 3 — anno_2a = candle suivant peak (vs first_touch).
    anno_2a_iso = _compute_annotation_2a(
        weekly, peak_ts, fallback_iso=first_touch_iso,
    )

    # DEC-047 Item 3 — anno_2b = BO - 1 week (vs last_touch).
    anno_2b_ts = pd.Timestamp(breakout_date) - pd.Timedelta(weeks=1)
    anno_2b_iso = _to_iso(anno_2b_ts)

    # Annotation 1 = pre-pattern trend window: first_touch - b1 weeks.
    anno_1_start_ts = pd.Timestamp(first_touch_date) - pd.Timedelta(
        weeks=b1_trend_duration_weeks,
    )
    anno_1_start_iso = _to_iso(anno_1_start_ts)

    # DEC-047bis module 42-bis / RFC-1 Option A — orchestrate
    # validate_breakout_chartiste for bo_chartiste_date + pattern_high
    # wire population (single source of truth AnnotationDates).
    # Issue #1 DEC-047 CONDITIONAL post-backfill #4 : 0 % peuplement
    # car validate_breakout_chartiste standalone jamais appelée.
    bo_chartiste_iso: str | None = None
    pattern_high_val: float | None = None
    if daily is not None and not daily.empty:
        try:
            validation = validate_breakout_chartiste(
                daily, weekly, pivot,
                breakout_date=breakout_date,
                peak_date=peak_ts,
            )
            bo_chartiste_iso = validation.validated_bo_date
            pattern_high_val = validation.pattern_high
        except Exception as err:
            # Cohérent _score_b4_pivot post-fix (module 41-bis) +
            # compute_signal_score upstream (module 41-ter) silent
            # fail pattern.
            logger.debug(
                "compute_annotation_dates validate_breakout_chartiste "
                "raised on breakout_date={}: {}", breakout_date, err,
            )

    # DEC-051 module 45 / Round 3.4 Item 2 — Bug A fix annotations ordre.
    order_valid, order_reason = _validate_annotations_order(
        anno_1_start_iso=anno_1_start_iso,
        anno_1_end_iso=first_touch_iso,
        peak_iso=peak_iso,
        anno_2a_iso=anno_2a_iso,
        anno_2b_iso=anno_2b_iso,
        bo_iso=_to_iso(breakout_date),
    )
    if not order_valid:
        logger.warning(
            "Bug A annotations ordre invalide breakout_date={} : {}",
            breakout_date, order_reason,
        )

    return AnnotationDates(
        annotation_1_start_date=anno_1_start_iso,
        annotation_1_end_date=first_touch_iso,
        annotation_2a_date=anno_2a_iso,
        annotation_2b_date=anno_2b_iso,
        pivot_first_touch_date=first_touch_iso,
        pivot_last_touch_date=last_touch_iso,
        peak_date=peak_iso,
        bo_chartiste_date=bo_chartiste_iso,
        pattern_high=pattern_high_val,
        annotations_order_valid=order_valid,
        annotations_order_reason=order_reason,
    )


# ===========================================================================
# DEC-051 module 45 / Round 3.4 Item 2 — Bug A fix annotations ordre
# ===========================================================================
def _validate_annotations_order(
    *,
    anno_1_start_iso: str | None,
    anno_1_end_iso: str | None,
    peak_iso: str | None,
    anno_2a_iso: str | None,
    anno_2b_iso: str | None,
    bo_iso: str | None,
) -> tuple[bool, str | None]:
    """Validate temporal order of chartiste annotations.

    Convention chartiste LSL : les annotations doivent respecter l'ordre
    temporel ``annotation_1_start < annotation_1_end <= peak <=
    annotation_2a <= annotation_2b < bo_date``. Cas Bug A propriétaire
    2026-05-18 : peak_date < first_touch (= sommet pré-pattern détecté
    AVANT la première touche du pivot, = inversion temporelle).

    Args:
        anno_1_start_iso: début zone ascendante (= "0" sur PNG).
        anno_1_end_iso: fin zone ascendante = first_touch (= "1" sur PNG).
        peak_iso: sommet "1 Fin hausse" (peut être None).
        anno_2a_iso: début anse (= "2a" sur PNG).
        anno_2b_iso: fin anse (= "2b" sur PNG).
        bo_iso: breakout date (= "3" sur PNG).

    Returns:
        ``(True, None)`` quand toutes les annotations respectent l'ordre.
        ``(False, reason)`` quand une inversion est détectée. ``reason``
        est un str court auditable (ex. "peak 2014-05-15 < first_touch
        2014-06-01"). None est ignoré pour les annotations non calculées.
    """
    pairs: list[tuple[str, str | None, str | None]] = [
        ("anno_1_start < anno_1_end", anno_1_start_iso, anno_1_end_iso),
        ("anno_1_end <= peak", anno_1_end_iso, peak_iso),
        ("peak <= anno_2a", peak_iso, anno_2a_iso),
        ("anno_2a <= anno_2b", anno_2a_iso, anno_2b_iso),
        ("anno_2b < bo", anno_2b_iso, bo_iso),
    ]
    for label, left, right in pairs:
        if left is None or right is None:
            continue
        # Strict "<" pour anno_1_start vs anno_1_end et anno_2b vs bo
        # (les autres acceptent égalité car peak peut coïncider).
        is_strict = label in (
            "anno_1_start < anno_1_end", "anno_2b < bo",
        )
        if is_strict:
            if left >= right:
                return False, f"{label} FAIL ({left} vs {right})"
        else:
            if left > right:
                return False, f"{label} FAIL ({left} > {right})"
    return True, None


def _compute_annotation_2a(
    weekly: pd.DataFrame,
    peak_ts: pd.Timestamp | None,
    *,
    fallback_iso: str,
) -> str:
    """Compute annotation_2a date : candle suivant peak.

    Fallback to ``fallback_iso`` (first_touch) when peak_ts is None
    or peak is the last bar of weekly.
    """
    if peak_ts is None:
        return fallback_iso
    try:
        peak_idx = weekly.index.searchsorted(peak_ts)
    except (KeyError, TypeError):
        return fallback_iso
    next_idx = peak_idx + 1
    if next_idx >= len(weekly):
        return fallback_iso
    next_ts = weekly.index[next_idx]
    return _to_iso(next_ts)


# ===========================================================================
# Item 4 — `validate_breakout_chartiste` (RFC-2 Option B+C hybride)
# ===========================================================================
@dataclass(frozen=True, slots=True)
class BreakoutValidation:
    """RFC-2 Option B+C hybride — breakout chartiste validation result.

    ``validated_bo_date`` : ISO date of the validated BO ; ``None``
    if validation failed (BO précoce non confirmé par follow-through).
    ``pattern_high`` : max(high) du pattern (cassure target).
    ``validated`` : flag exposé dans breakdown JSON pour dashboard
    badge informationnel (RFC-2 Option C).
    ``breakdown`` : diagnostic dict pour debug audit.
    """

    validated_bo_date: str | None
    pattern_high: float | None
    validated: bool
    breakdown: dict[str, Any]


def validate_breakout_chartiste(
    daily: pd.DataFrame,
    weekly: pd.DataFrame,
    pivot: Pivot,
    *,
    breakout_date: pd.Timestamp,
    peak_date: pd.Timestamp | None = None,
    follow_through_min_weeks: int = 1,
    volume_threshold_factor: float = 1.0,
) -> BreakoutValidation:
    """Validate BO chartistement (RFC-2 Option B+C hybride).

    Chartiste convention LSL :
    - close > pattern_high (cassure du sommet du pattern)
    - close > open (bullish candle)
    - volume > MA20 x ``volume_threshold_factor``
    - follow-through : ≥ ``follow_through_min_weeks`` bullish candles
      après BO

    Returns :class:`BreakoutValidation` with ``validated_bo_date``
    (None si BO précoce), ``pattern_high``, ``validated`` flag.

    **Aucun gate downgrade scoring** (RFC-2 acquit Option B+C — additif
    SQLite + display only, évite régression scoring v2.3).

    Args:
        daily: daily OHLCV for follow-through check.
        weekly: weekly OHLCV for pattern_high computation.
        pivot: detected pivot (first_touch reference).
        breakout_date: BO date detected by scoring (vérification).
        peak_date: optional peak_date (else pivot.touches[-1] used).
        follow_through_min_weeks: weeks of bullish follow-through.
        volume_threshold_factor: vol >= MA20 x factor.

    Returns:
        :class:`BreakoutValidation`.
    """
    if pivot is None or not pivot.touches:
        return BreakoutValidation(
            validated_bo_date=None, pattern_high=None, validated=False,
            breakdown={"reason": "no pivot"},
        )

    sorted_touches = sorted(pivot.touches, key=lambda t: t[0])
    first_touch = pd.Timestamp(sorted_touches[0][0])
    last_touch = pd.Timestamp(sorted_touches[-1][0])

    # Pattern high = max(high) du pattern [first_touch, last_touch].
    # Fallback : utiliser peak_date si fourni (peak strictement >
    # last_touch dans certains cas chartiste).
    end_anchor = pd.Timestamp(peak_date) if peak_date is not None else last_touch
    pattern_window = weekly.loc[first_touch:end_anchor]
    if pattern_window.empty:
        return BreakoutValidation(
            validated_bo_date=None, pattern_high=None, validated=False,
            breakdown={"reason": "empty pattern window"},
        )
    pattern_high = float(pattern_window["high"].max())

    # Find the first daily bar AT or AFTER breakout_date that satisfies
    # all chartiste criteria.
    bo_window = daily.loc[breakout_date:]
    if bo_window.empty:
        return BreakoutValidation(
            validated_bo_date=None, pattern_high=pattern_high,
            validated=False,
            breakdown={"reason": "no daily data >= breakout_date"},
        )

    # Compute volume MA20 baseline (rolling on full daily).
    vol_ma20 = daily["volume"].rolling(window=20, min_periods=5).mean()
    validated_bo_ts: pd.Timestamp | None = None
    diag: dict[str, Any] = {"pattern_high": pattern_high}

    for ts, row in bo_window.iterrows():
        close = float(row["close"])
        open_ = float(row["open"])
        volume = float(row["volume"])
        ma20 = float(vol_ma20.loc[ts]) if ts in vol_ma20.index else 0.0

        criteria = {
            "close_above_pattern_high": close > pattern_high,
            "bullish_candle": close > open_,
            "volume_above_ma20": (
                ma20 > 0 and volume >= ma20 * volume_threshold_factor
            ),
        }
        if all(criteria.values()):
            validated_bo_ts = ts
            diag.update(criteria)
            diag["validated_at"] = _to_iso(ts)
            break

    if validated_bo_ts is None:
        return BreakoutValidation(
            validated_bo_date=None, pattern_high=pattern_high,
            validated=False,
            breakdown={**diag, "reason": "no daily bar passed criteria"},
        )

    # Follow-through check : ≥ N weeks bullish candles AFTER validation.
    follow_through_window = daily.loc[validated_bo_ts:].iloc[
        1: 1 + follow_through_min_weeks * 5  # 5 daily bars per week
    ]
    bullish_count = int(
        (follow_through_window["close"] > follow_through_window["open"]).sum(),
    )
    diag["follow_through_bullish_bars"] = bullish_count
    follow_through_ok = bullish_count >= follow_through_min_weeks

    return BreakoutValidation(
        validated_bo_date=_to_iso(validated_bo_ts),
        pattern_high=pattern_high,
        validated=follow_through_ok,
        breakdown={**diag, "follow_through_ok": follow_through_ok},
    )


# ===========================================================================
# Helpers
# ===========================================================================
def _to_iso(value: pd.Timestamp | date_t | None) -> str | None:
    """Coerce a date/Timestamp to ISO YYYY-MM-DD string (or None)."""
    if value is None:
        return None
    if isinstance(value, pd.Timestamp):
        return value.date().isoformat()
    if isinstance(value, date_t):
        return value.isoformat()
    # Defensive fallback — log + str() for unexpected types.
    logger.debug("_to_iso unexpected type {} for value {!r}", type(value), value)
    return str(value)


__all__ = [
    "DEFAULT_RETRACEMENT_MIN_WEEKS",
    "DEFAULT_RETRACEMENT_THRESHOLD_PCT",
    "AnnotationDates",
    "BreakoutValidation",
    "compute_annotation_dates",
    "detect_post_pivot_peak",
    "validate_breakout_chartiste",
]
