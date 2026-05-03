"""Strategy layer: filters, levels, score, pivot.

Phase 2 step 1 ships:

* :mod:`trader_bot.strategy.types` — shared dataclasses (`Pivot` stub,
  `FilterResult`, `BreakoutCandle`, `StrategyContext`).
* :mod:`trader_bot.strategy.config` — typed loader for
  ``configs/strategy_shl_us_v1.1.yaml``.
* :mod:`trader_bot.strategy.filters` — `evaluate_filter_a`, `_b`,
  `_c`, `_d`. The pivot-dependent filters (A3, B3) accept an injected
  ``pivot_detector`` callable; tests pass a mock. The real
  ``strategy.pivot`` module is intentionally NOT created yet — locked
  decision, awaiting design v2 validation.
"""

from trader_bot.strategy.config import StrategyConfig, load_strategy_config
from trader_bot.strategy.filters import (
    FilterAResult,
    FilterBResult,
    FilterCResult,
    FilterDResult,
    evaluate_filter_a,
    evaluate_filter_b,
    evaluate_filter_c,
    evaluate_filter_d,
)
from trader_bot.strategy.levels import (
    TradeLevels,
    compute_share_count,
    compute_trade_levels,
)
from trader_bot.strategy.pivot import detect_pivot_horizontal
from trader_bot.strategy.score import DEFAULT_WEIGHTS, StrategyScore, compute_score
from trader_bot.strategy.types import (
    BreakoutCandle,
    FilterResult,
    Pivot,
    PivotDetector,
)

__all__ = [
    "DEFAULT_WEIGHTS",
    "BreakoutCandle",
    "FilterAResult",
    "FilterBResult",
    "FilterCResult",
    "FilterDResult",
    "FilterResult",
    "Pivot",
    "PivotDetector",
    "StrategyConfig",
    "StrategyScore",
    "TradeLevels",
    "compute_score",
    "compute_share_count",
    "compute_trade_levels",
    "detect_pivot_horizontal",
    "evaluate_filter_a",
    "evaluate_filter_b",
    "evaluate_filter_c",
    "evaluate_filter_d",
    "load_strategy_config",
]
