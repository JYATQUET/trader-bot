"""Per-trade quality score (composite of 5 components).

The strategy YAML does not lock a numeric scoring formula — the brief
just lists the components. We expose a deterministic, configurable
composite so that Phase 3 backtests can segment trades by score and
evaluate whether the score correlates with hit rate / R-multiple.

All five components return values in ``[0.0, 1.0]`` (0 = worst,
1 = best). The composite is a **weighted mean**; default weights are
equal (0.20 each). Weights can be overridden by the caller for ablation
studies but the strategy parameters themselves (thresholds, period
lengths) come from :class:`StrategyConfig` only — no magic numbers.

Components
----------
* **momentum**: 26-week return strength (B1c). Linear scaling between
  the strategy's minimum threshold (30 %) and 100 %.
* **volume**: breakout volume vs 20-day average (C2). Linear scaling
  between the C2 minimum (1.5 x) and 4.0 x.
* **tightness**: BB width percentile rank within the lookback window
  (B2a). Lower percentile = tighter base = higher score.
* **r_quality**: how favourable the per-trade risk is (D3). Linear
  scaling between the D3 minimum (2 %) and maximum (8 %); 2 % = best.
* **mm_align**: tightness of the daily 5-bar micro base (B4a). Linear
  scaling between 0 % and 3 %; 0 % = best.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd

from trader_bot.data.indicators import bollinger_bands
from trader_bot.strategy.config import StrategyConfig
from trader_bot.strategy.levels import TradeLevels
from trader_bot.strategy.types import Pivot

DEFAULT_WEIGHTS: dict[str, float] = {
    "momentum": 0.20,
    "volume": 0.20,
    "tightness": 0.20,
    "r_quality": 0.20,
    "mm_align": 0.20,
}

# Per-component ceilings used to live as module-level magic numbers in
# round 2 of this module. They are now sourced from the strategy YAML
# (``score:`` section) via :class:`StrategyConfig.score` so that
# Phase 3 ablation studies can tune them without touching code.


@dataclass(frozen=True, slots=True)
class StrategyScore:
    """Composite quality score for a breakout trade candidate.

    Attributes:
        momentum: B1c-flavoured 26-week return strength, in [0, 1].
        volume: C2-flavoured volume spike, in [0, 1].
        tightness: B2a-flavoured BB-width percentile, in [0, 1].
        r_quality: D3-flavoured per-trade risk score, in [0, 1].
        mm_align: B4a-flavoured micro-base tightness, in [0, 1].
        composite: Weighted mean of the five components, in [0, 1].
        weights: Effective weights used to compute ``composite``.
        details: Raw inputs (gain pct, vol ratio, ...) for audit.
    """

    momentum: float
    volume: float
    tightness: float
    r_quality: float
    mm_align: float
    composite: float
    weights: dict[str, float]
    details: dict[str, Any]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def compute_score(
    weekly: pd.DataFrame,
    daily: pd.DataFrame,
    pivot: Pivot,
    levels: TradeLevels,
    *,
    config: StrategyConfig,
    breakout_date: pd.Timestamp,
    weights: dict[str, float] | None = None,
) -> StrategyScore:
    """Build the quality score for a breakout trade candidate.

    Args:
        weekly: Weekly OHLCV up to the breakout-week close.
        daily: Daily OHLCV up to and including ``breakout_date``.
        pivot: The detected horizontal pivot (FILTER B3).
        levels: Computed entry / stop / R for the trade
            (:func:`trader_bot.strategy.levels.compute_trade_levels`).
        config: Loaded strategy config.
        breakout_date: The daily bar evaluated by FILTER C.
        weights: Optional override for the component weights. Keys
            must match :data:`DEFAULT_WEIGHTS`. Re-normalised to sum
            to 1.0.

    Returns:
        :class:`StrategyScore`.
    """
    w = _normalise_weights(weights or DEFAULT_WEIGHTS)
    ind = config.indicators
    cfg_d = config.filter_d_exclusions
    cfg_score = config.score
    momentum_floor = config.filter_b_pattern.b1_strong_bull_trend.b1c_gain_26w_min_pct

    # --- momentum (26w gain, B1c-flavoured) ---------------------------------
    weekly_close = weekly.loc[weekly.index <= breakout_date]
    if len(weekly_close) < 27:
        gain_26w = 0.0
    else:
        last = float(weekly_close["close"].iloc[-1])
        prior = float(weekly_close["close"].iloc[-27])
        gain_26w = (last / prior) - 1 if prior > 0 else 0.0
    momentum = _linear_clamp(gain_26w, momentum_floor, cfg_score.momentum_gain_ceiling)

    # --- volume (C2-flavoured) ----------------------------------------------
    sub_daily = daily.loc[daily.index <= breakout_date]
    if len(sub_daily) < 21:
        vol_ratio = 0.0
    else:
        bar = sub_daily.iloc[-1]
        prev_20 = sub_daily.iloc[-21:-1]
        vol_avg = float(prev_20["volume"].mean())
        vol_ratio = float(bar["volume"]) / vol_avg if vol_avg > 0 else 0.0
    volume = _linear_clamp(vol_ratio, 1.5, cfg_score.volume_ratio_ceiling)

    # --- tightness (B2a-flavoured BB width percentile rank) -----------------
    bb = bollinger_bands(weekly["close"], window=ind.bb_period, num_std=ind.bb_num_std)
    bb_widths = bb.width.loc[weekly_close.index].dropna()
    if len(bb_widths) < ind.bb_width_lookback_weeks:
        tightness = 0.0
        bb_width_percentile_rank = None
    else:
        window_widths = bb_widths.iloc[-ind.bb_width_lookback_weeks :]
        last_width = float(bb_widths.iloc[-1])
        bb_width_percentile_rank = float(
            (window_widths < last_width).sum() / len(window_widths)
        )
        # Lower percentile = tighter = better. Score = 1 - rank.
        tightness = max(0.0, min(1.0, 1.0 - bb_width_percentile_rank))

    # --- r_quality (D3-flavoured) -------------------------------------------
    d3 = cfg_d.d3_distance_in_range
    # 2 % is best (1.0), 8 % is worst (0.0). Clamp outside the range.
    r_quality = _inverse_linear_clamp(levels.r_pct, d3.min_pct, d3.max_pct)

    # --- mm_align (B4a-flavoured micro-base tightness) ----------------------
    mm_ceiling = cfg_score.mm_align_range_ceiling_pct
    last_5_daily = sub_daily.tail(5)
    if len(last_5_daily) < 5:
        micro_range_pct = mm_ceiling
    else:
        range_5d = float(last_5_daily["high"].max() - last_5_daily["low"].min())
        mean_price_5d = float(last_5_daily["close"].mean())
        micro_range_pct = (
            range_5d / mean_price_5d if mean_price_5d > 0 else mm_ceiling
        )
    mm_align = _inverse_linear_clamp(micro_range_pct, 0.0, mm_ceiling)

    composite = (
        w["momentum"] * momentum
        + w["volume"] * volume
        + w["tightness"] * tightness
        + w["r_quality"] * r_quality
        + w["mm_align"] * mm_align
    )
    composite = max(0.0, min(1.0, composite))

    details = {
        "gain_26w": gain_26w,
        "vol_ratio": vol_ratio,
        "bb_width_percentile_rank": bb_width_percentile_rank,
        "r_pct": levels.r_pct,
        "micro_range_pct": micro_range_pct,
        "pivot_value": pivot.value,
    }
    return StrategyScore(
        momentum=momentum,
        volume=volume,
        tightness=tightness,
        r_quality=r_quality,
        mm_align=mm_align,
        composite=composite,
        weights=w,
        details=details,
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _linear_clamp(value: float, low: float, high: float) -> float:
    """Linearly map ``[low, high]`` → ``[0, 1]``; clamp outside."""
    if high <= low:
        return 0.0
    if value <= low:
        return 0.0
    if value >= high:
        return 1.0
    return (value - low) / (high - low)


def _inverse_linear_clamp(value: float, best: float, worst: float) -> float:
    """Linearly map ``[best, worst]`` → ``[1, 0]``; clamp outside.

    Used when *lower* values are better (R %, micro-base range).
    """
    if worst <= best:
        return 0.0
    if value <= best:
        return 1.0
    if value >= worst:
        return 0.0
    return 1.0 - (value - best) / (worst - best)


def _normalise_weights(weights: dict[str, float]) -> dict[str, float]:
    """Validate keys and normalise weights to sum to 1.0."""
    expected_keys = set(DEFAULT_WEIGHTS.keys())
    if set(weights.keys()) != expected_keys:
        msg = (
            f"weights must contain exactly the keys {sorted(expected_keys)}, "
            f"got {sorted(weights.keys())}"
        )
        raise ValueError(msg)
    if any(w < 0 for w in weights.values()):
        msg = f"weights must be non-negative; got {weights}"
        raise ValueError(msg)
    total = sum(weights.values())
    if total <= 0:
        msg = "weights must sum to a positive number"
        raise ValueError(msg)
    return {k: v / total for k, v in weights.items()}


__all__ = [
    "DEFAULT_WEIGHTS",
    "StrategyScore",
    "compute_score",
]
