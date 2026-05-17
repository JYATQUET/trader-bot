"""Horizontal pivot detection on weekly OHLCV.

Implements ``docs/pivot_detection_design.md`` v5. Pure-data, no I/O,
no global state. Locked architectural decision **Q-pivot-tf**: this
detector operates **weekly-only** — see CLAUDE.md.

The public entry point is :func:`detect_pivot_horizontal`, called by
``FILTER B3`` (bullish, resistance) and ``FILTER A3`` (bearish,
support). Both share the same algorithm parameterised by ``side``.

Algorithm summary (see design doc for full text):

1. Tail the last ``lookback_weeks`` bars from ``weekly_ohlcv``.
2. Detect closed swings of order ``swing_order_k`` on the relevant
   price column (``high`` for bullish, ``low`` for bearish), with NaN
   guard and outlier WARN log (≥ ``OUTLIER_RATIO`` * median).
   **Right-edge handling (locked v5 §1)**: at indices where fewer than
   ``k`` right neighbours are observable, the right constraint is
   relaxed entirely; only the left side (always strict, always ``k``
   bars) gates detection. Such swings are tagged
   ``"tentative_right_edge"``; full-window swings are tagged
   ``"confirmed"``.
3. Greedy cluster the swings by price (Pass 1 ascending, Pass 2
   descending — WARN log if memberships diverge; continue with Pass 1
   for reproducibility).
4. For each cluster: collapse touches that fall within
   ``min_separation_weeks`` of each other into a single bucket,
   keeping the most-extreme value per bucket (max for bullish, min
   for bearish). The bucket inherits ``"confirmed"`` if any of its
   members were confirmed. Drop clusters with fewer than
   ``min_touches`` merged touches, OR whose post-collapse spread
   exceeds ``max_spread_pct``, OR that have **zero** confirmed
   touches (locked v5 §1: at least one confirmed touch is required
   so we never return a 100 %-prospective pivot).
5. Tie-break the surviving candidates: more touches > more recent >
   smaller spread > closer to ``current_close`` from the relevant
   side (with a fallback for "all candidates already broken").
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from trader_bot.strategy.types import Pivot, PivotSide, PivotTouchStatus
from trader_bot.utils.logging import logger

#: Bar with abs(price) > OUTLIER_RATIO * abs(median(window)) ⇒ WARN log.
#: Locked round 4 (design v4 §5).
OUTLIER_RATIO: float = 3.0


@dataclass(frozen=True, slots=True)
class _Swing:
    """Internal swing record. ``status`` carries the v5 right-edge flag."""

    ts: pd.Timestamp
    value: float
    status: PivotTouchStatus


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def detect_pivot_horizontal(
    weekly_ohlcv: pd.DataFrame,
    *,
    lookback_weeks: int,
    min_touches: int,
    max_spread_pct: float,
    min_separation_weeks: int,
    side: PivotSide = "bullish",
    swing_order_k: int = 2,
    current_close: float | None = None,
    min_pattern_weeks: int | None = None,
) -> Pivot | None:
    """Detect a horizontal pivot on the weekly timeframe.

    Args:
        weekly_ohlcv: Weekly OHLCV DataFrame, ``DatetimeIndex``
            (UTC-naive), at least ``lookback_weeks`` rows.
        lookback_weeks: Window size in weeks.
        min_touches: Minimum number of post-collapse touches required.
            **Locked v5 §1**: at least one of those touches must have
            status ``"confirmed"``.
        max_spread_pct: Maximum cluster spread (``(max-min)/median``).
        min_separation_weeks: Touches closer than this in time
            collapse into a single bucket (the most-extreme value
            of the bucket is kept; the bucket inherits
            ``"confirmed"`` if any of its members were).
        side: ``"bullish"`` (resistance / pivot_high) or ``"bearish"``
            (support / pivot_low).
        swing_order_k: Order of the swing (5-bar swing for k=2,
            7-bar for k=3, …). Default 2 per design v4 §1.
        current_close: Reference close used for tie-break #4 (closest
            from the relevant side wins). ``None`` disables that
            tie-break.
        min_pattern_weeks: DEC-046 module 41 / RFC-3 — when provided,
            reject pivots whose touch span
            (``last_touch_date - first_touch_date``) is strictly
            less than ``min_pattern_weeks`` weeks. Filters out
            isolated touches + noise that don't form a proper LSL
            TA/TB pattern (typical 16-32 weeks). ``None`` (default)
            disables the check (cohérent legacy v1.1 callers).

    Returns:
        :class:`Pivot` describing the dominant horizontal level, or
        ``None`` if no cluster meets the structural criteria.
    """
    if min_touches < 1:
        msg = f"min_touches must be >= 1, got {min_touches}"
        raise ValueError(msg)
    if not 0 < max_spread_pct < 1:
        msg = f"max_spread_pct must be in (0, 1), got {max_spread_pct}"
        raise ValueError(msg)
    if swing_order_k < 1:
        msg = f"swing_order_k must be >= 1, got {swing_order_k}"
        raise ValueError(msg)
    if side not in ("bullish", "bearish"):
        msg = f"side must be 'bullish' or 'bearish', got {side!r}"
        raise ValueError(msg)

    if len(weekly_ohlcv) < lookback_weeks:
        logger.info(
            "not enough history for pivot detection: have {} weeks, need {}",
            len(weekly_ohlcv),
            lookback_weeks,
        )
        return None

    window = weekly_ohlcv.tail(lookback_weeks)
    price_col = "high" if side == "bullish" else "low"
    if price_col not in window.columns:
        msg = f"weekly_ohlcv missing required column {price_col!r}"
        raise ValueError(msg)

    # 1. Detect swings of order k on the relevant price column,
    #    including right-edge tentative swings (v5 §1).
    swings = _detect_swings(window, price_col, swing_order_k, side)
    if len(swings) < min_touches:
        return None

    # 2. Greedy cluster Pass 1 (ascending) + Pass 2 (descending).
    clusters_asc = _greedy_cluster(swings, max_spread_pct, ascending=True)
    clusters_desc = _greedy_cluster(swings, max_spread_pct, ascending=False)
    if _cluster_membership(clusters_asc) != _cluster_membership(clusters_desc):
        logger.warning(
            "pivot clustering is order-dependent on {} ({} side) — "
            "see IDEAS.md IDEA-002",
            window.index[-1],
            side,
        )

    # 3. Collapse + structural filters → candidates.
    last_window_ts = pd.Timestamp(window.index[-1])
    candidates = _build_candidates(
        clusters_asc,
        last_window_ts=last_window_ts,
        min_touches=min_touches,
        max_spread_pct=max_spread_pct,
        min_separation_weeks=min_separation_weeks,
        side=side,
        swing_order_k=swing_order_k,
    )
    if not candidates:
        return None

    # 4. Tie-break sort.
    candidates.sort(
        key=lambda p: (
            -len(p.touches),
            -max(d for d, _ in p.touches).toordinal(),
            p.spread_pct,
            _tiebreak_distance(p, current_close, side),
        )
    )
    winner = candidates[0]

    # 5. DEC-046 / RFC-3 — pattern duration gate. Reject pivots whose
    #    touch span is too short to constitute a proper LSL TA/TB
    #    pattern. ``min_pattern_weeks=None`` keeps the legacy
    #    behaviour (no gate, callers opting-out explicitly).
    if min_pattern_weeks is not None and winner.touches:
        touch_dates = sorted(d for d, _ in winner.touches)
        span_days = (touch_dates[-1] - touch_dates[0]).days
        span_weeks = span_days / 7.0
        if span_weeks < min_pattern_weeks:
            logger.info(
                "pivot rejected — pattern span {:.1f} weeks < min "
                "{} weeks (first_touch={}, last_touch={})",
                span_weeks, min_pattern_weeks,
                touch_dates[0], touch_dates[-1],
            )
            return None
    return winner


# ---------------------------------------------------------------------------
# Step 1 — swing detection (with v5 right-edge tentative handling)
# ---------------------------------------------------------------------------
def _detect_swings(
    window: pd.DataFrame,
    price_col: str,
    k: int,
    side: PivotSide,
) -> list[_Swing]:
    """Return swings of order ``k`` in the window.

    Convention v4 §1: on equal adjacent highs, the **earlier** bar is
    kept as the swing (asymmetric comparison: strict on left,
    ``>=``/``<=`` on right).

    Convention v5 §1: at the right edge, where fewer than ``k`` right
    neighbours are observable, the right constraint is **relaxed
    entirely**. Such swings are tagged ``"tentative_right_edge"``.
    """
    series = window[price_col]
    valid = series.dropna()
    median_price = float(valid.median()) if len(valid) else 0.0
    swings: list[_Swing] = []
    n = len(window)

    for i in range(k, n):
        # Left side (always strict, always k full bars).
        left = series.iloc[i - k : i]
        if left.isna().any():
            continue
        center_val = series.iloc[i]
        if pd.isna(center_val):
            continue
        center = float(center_val)
        left_ok = (
            bool((center > left).all())
            if side == "bullish"
            else bool((center < left).all())
        )
        if not left_ok:
            continue

        # Right side: full k bars only when i + k < n.
        has_full_right = (i + k) < n
        if has_full_right:
            right = series.iloc[i + 1 : i + k + 1]
            if right.isna().any():
                continue
            right_ok = (
                bool((center >= right).all())
                if side == "bullish"
                else bool((center <= right).all())
            )
            if not right_ok:
                continue
            status: PivotTouchStatus = "confirmed"
        else:
            # Right edge: design v5 §1 — drop the right constraint.
            status = "tentative_right_edge"

        # Outlier guard (design v4 §5): symmetric ratio.
        if median_price > 0 and center > 0:
            ratio = max(center / median_price, median_price / center)
            if ratio > OUTLIER_RATIO:
                logger.warning(
                    "outlier swing at {}: {:.4f} (window median ~{:.4f}, ratio {:.1f}*)",
                    window.index[i],
                    center,
                    median_price,
                    ratio,
                )

        swings.append(
            _Swing(ts=pd.Timestamp(window.index[i]), value=center, status=status)
        )

    return swings


# ---------------------------------------------------------------------------
# Step 2 — greedy clustering
# ---------------------------------------------------------------------------
def _greedy_cluster(
    swings: list[_Swing],
    max_spread_pct: float,
    *,
    ascending: bool,
) -> list[list[_Swing]]:
    """Greedy single-pass clustering by price.

    DEC-047 module 42 / RFC-4 Option A — **anchored at first**
    (non-transitif). The reference for inclusion is the FIRST swing
    of the current cluster (``clusters[-1][0]``), not the running
    max/min of all cluster members. This breaks the **chain effect**
    that absorbed spread-violating swings into a single cluster
    rejected downstream by ``_build_candidates`` (cf. DEC-046 finding
    bonus + COR.LS swings 2015-02 case
    ``[2.90, 3.04, 3.14, 3.20, 3.25, 3.40, 3.75, 3.84]`` which
    formed 1 cluster spread 30 % > 20 % → no pivot pre-fix).

    Post-fix Option A : ``clusters[-1][0].value`` anchored reference
    → cluster spread bounded by ``max_spread_pct x base_value``.
    Same example post-fix : 2 clusters
    ``[2.90, 3.04..3.40]`` (17.2 % spread) +
    ``[3.75, 3.84]`` (2.4 % spread) — both valid pivot candidates.

    Other options considered Round 2 RFC-4 and rejected :
    Option B (DBSCAN absolute) — complex calibration ;
    Option C (multi-pivot detect list[Pivot]) — API change effort ;
    Option D (median anchored dynamic) — partial chain effect persists.
    """
    if not swings:
        return []
    sorted_swings = sorted(swings, key=lambda s: s.value, reverse=not ascending)
    clusters: list[list[_Swing]] = [[sorted_swings[0]]]
    for s in sorted_swings[1:]:
        # DEC-047 RFC-4 Option A — anchored at first swing of cluster
        # (vs ``max(cluster_values)`` pre-fix chain effect).
        base = clusters[-1][0].value
        if base == 0:
            clusters[-1].append(s)
            continue
        gap = abs(s.value - base) / abs(base)
        if gap > max_spread_pct:
            clusters.append([s])
        else:
            clusters[-1].append(s)
    return clusters


def _cluster_membership(
    clusters: list[list[_Swing]],
) -> frozenset[frozenset[pd.Timestamp]]:
    """Order-independent representation of a clustering for comparison."""
    return frozenset(frozenset(s.ts for s in c) for c in clusters)


# ---------------------------------------------------------------------------
# Step 3 — collapse + structural filters → candidates
# ---------------------------------------------------------------------------
def _build_candidates(
    clusters: list[list[_Swing]],
    *,
    last_window_ts: pd.Timestamp,
    min_touches: int,
    max_spread_pct: float,
    min_separation_weeks: int,
    side: PivotSide,
    swing_order_k: int,
) -> list[Pivot]:
    candidates: list[Pivot] = []
    for cluster in clusters:
        size_pre_collapse = len(cluster)
        merged = _collapse_close_in_time(cluster, min_separation_weeks, side)
        if len(merged) < min_touches:
            continue
        # Locked v5 §1: at least one confirmed touch required.
        if not any(s.status == "confirmed" for s in merged):
            continue
        values = [s.value for s in merged]
        median_value = float(np.median(values))
        if median_value == 0:
            continue
        spread = (max(values) - min(values)) / abs(median_value)
        if spread > max_spread_pct:
            continue
        last_touch_ts = max(s.ts for s in merged)
        weeks_since_last_touch = (last_window_ts - last_touch_ts).days // 7
        if weeks_since_last_touch > 20:
            logger.info(
                "stale pivot: last touch {} weeks ago ({})",
                weeks_since_last_touch,
                last_touch_ts.date(),
            )
        sorted_merged = sorted(merged, key=lambda s: s.ts)
        candidates.append(
            Pivot(
                value=median_value,
                touches=tuple((s.ts.date(), s.value) for s in sorted_merged),
                spread_pct=float(spread),
                weeks_since_last_touch=int(weeks_since_last_touch),
                swing_order_k_used=swing_order_k,
                cluster_size_pre_collapse=size_pre_collapse,
                side=side,
                touch_statuses=tuple(s.status for s in sorted_merged),
            )
        )
    return candidates


def _collapse_close_in_time(
    cluster: list[_Swing],
    min_separation_weeks: int,
    side: PivotSide,
) -> list[_Swing]:
    """Group temporally-close touches and keep the most-extreme one per
    bucket. Bucket inherits ``"confirmed"`` if any member was
    confirmed (locked v5 §1)."""
    if not cluster:
        return []
    sorted_swings = sorted(cluster, key=lambda s: s.ts)
    buckets: list[list[_Swing]] = [[sorted_swings[0]]]
    for s in sorted_swings[1:]:
        last_in_bucket = buckets[-1][-1]
        if (s.ts - last_in_bucket.ts).days < 7 * min_separation_weeks:
            buckets[-1].append(s)
        else:
            buckets.append([s])
    out: list[_Swing] = []
    for bucket in buckets:
        if side == "bullish":
            kept = max(bucket, key=lambda s: s.value)
        else:
            kept = min(bucket, key=lambda s: s.value)
        # Inherit "confirmed" if any swing in the bucket was confirmed.
        bucket_status: PivotTouchStatus = (
            "confirmed"
            if any(m.status == "confirmed" for m in bucket)
            else "tentative_right_edge"
        )
        if bucket_status != kept.status:
            kept = _Swing(ts=kept.ts, value=kept.value, status=bucket_status)
        out.append(kept)
    return out


# ---------------------------------------------------------------------------
# Step 4 — tie-break key
# ---------------------------------------------------------------------------
def _tiebreak_distance(
    pivot: Pivot, current_close: float | None, side: PivotSide
) -> tuple[int, float]:
    """Tie-break #4 — pivot positioned on the *relevant* side wins.

    Locked v5 §4 (round 5, Section C): in BOTH bullish and bearish
    cases we **prefer pivots whose value sits at or above
    ``current_close``**, but the chartist meaning is different:

    * **BULLISH (B3)** — a pivot ``>= current_close`` is a still-intact
      resistance: the next level the price has to break to confirm an
      entry signal.
    * **BEARISH (A3)** — a pivot ``>= current_close`` is a previously-
      respected support that has **already been broken** (price has
      fallen through it). This is exactly the macro-regime change the
      detector exists to surface for FILTER A3.

    Note: the previous v4 rule biased bearish toward pivots BELOW
    ``current_close`` (still-intact support). That bias matched the
    B3 reading but inverted A3's intent — see IDEAS.md IDEA-006 for
    the deep-dive and the Phase 3 backtest validation plan.

    Returned tuple sorts ascending (smaller wins).
    """
    if current_close is None:
        return (0, 0.0)
    if pivot.value >= current_close:
        # Preferred — closer to current_close wins.
        return (0, pivot.value - current_close)
    # Pivot below current_close: deprecated in both modes.
    if side == "bullish":
        # Already-broken resistance — prefer the highest (most-recently
        # broken, useful for retest setups).
        return (1, -pivot.value)
    # Bearish, intact support — prefer the lowest (deepest "floor",
    # useful as a diagnostic but not the primary signal).
    return (1, pivot.value)


__all__ = ["OUTLIER_RATIO", "detect_pivot_horizontal"]
