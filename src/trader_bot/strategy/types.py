"""Shared strategy dataclasses.

The :class:`Pivot` defined here is the **stub interface** documented in
``docs/pivot_detection_design.md`` v2. The real detection logic
(``strategy/pivot.py``) is intentionally NOT created yet — locked
decision Q2: no code on that file until the owner validates design v2.

Tests inject a mock ``PivotDetector`` callable in place of the real
``detect_pivot_horizontal`` function for now.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum
from typing import Any, Literal

import pandas as pd

PivotSide = Literal["bullish", "bearish"]
PivotTouchStatus = Literal["confirmed", "tentative_right_edge"]


@dataclass(frozen=True, slots=True)
class Pivot:
    """A horizontal pivot detected on weekly OHLCV.

    Per ``docs/pivot_detection_design.md`` v5.

    Attributes:
        value: Median of the post-collapse member highs (the level).
        touches: Tuple of ``(date, high)`` pairs — the post-collapse
            touches that define the level. Aligned with
            ``touch_statuses`` (same order, same length).
        spread_pct: ``(max_high - min_high) / value`` over the
            post-collapse touches; bounded above by
            ``max_spread_pct`` from the strategy config.
        weeks_since_last_touch: Difference (in weeks) between the
            window's last index and the most recent touch date.
        swing_order_k_used: ``k`` parameter passed to the swing
            detector that produced this pivot. Default ``2`` per v2.
        cluster_size_pre_collapse: Number of swing highs that landed
            in the cluster before ``collapse_close_in_time`` deduped
            time-clustered touches. Useful for backtest segmentation.
        side: ``"bullish"`` (resistance / pivot_high) or ``"bearish"``
            (support / pivot_low).
        touch_statuses: Tuple aligned with ``touches`` (same length /
            same order). Each entry is one of:

            * ``"confirmed"`` — swing detected with ``k`` full right
              neighbours strictly lower (bullish) / higher (bearish).
            * ``"tentative_right_edge"`` — swing at the right edge of
              the lookback window, where fewer than ``k`` right
              neighbours are observable; the left side is still
              strictly required. Locked design v5 §1.

            Per the v5 contract, **at least one ``"confirmed"`` status
            must be present** per pivot (no 100 %-prospective
            pivots). When omitted (default ``()``) callers must treat
            all touches as ``"confirmed"`` — this is the safe default
            for tests that mock a Pivot manually.
    """

    value: float
    touches: tuple[tuple[date, float], ...]
    spread_pct: float
    weeks_since_last_touch: int
    swing_order_k_used: int
    cluster_size_pre_collapse: int
    side: PivotSide = "bullish"
    touch_statuses: tuple[PivotTouchStatus, ...] = ()


# Type alias for the (yet to be implemented) detector function.
# Phase 2 callers depend ONLY on this signature, not on the
# implementation in ``strategy/pivot.py``.
PivotDetector = Callable[[pd.DataFrame], "Pivot | None"]


# ---------------------------------------------------------------------------
# Filter results
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class FilterResult:
    """Generic filter outcome.

    Attributes:
        name: The filter's identifier (``"FILTER_A"`` etc.).
        passed: True if every sub-criterion passed (AND combine).
        sub_results: Per-criterion outcome (``"a1": True, "a2": False``).
        details: Free-form diagnostics for the backtest report and
            audit logs. Should NOT be used for control flow — only
            ``passed`` and ``sub_results`` are part of the contract.
    """

    name: str
    passed: bool
    sub_results: dict[str, bool] = field(default_factory=dict)
    details: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class FilterAResult(FilterResult):
    """FILTER A — macro regime — outcome.

    On failure, the agent must transition to STANDBY (no new entries,
    manage existing positions).
    """


@dataclass(frozen=True, slots=True)
class FilterBResult(FilterResult):
    """FILTER B — Miss Monde pattern — outcome.

    Includes the detected :class:`Pivot` (if any) under
    ``details["pivot"]`` for downstream FILTER C / level computation.
    """


@dataclass(frozen=True, slots=True)
class FilterCResult(FilterResult):
    """FILTER C — daily breakout candle validation."""


@dataclass(frozen=True, slots=True)
class FilterDResult(FilterResult):
    """FILTER D — exclusions / hard rejects."""


# ---------------------------------------------------------------------------
# Breakout candle
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class BreakoutCandle:
    """Snapshot of the daily bar evaluated by FILTER C.

    Phase 2 callers pass the ticker's daily DataFrame and an index;
    the filter constructs a :class:`BreakoutCandle` internally to keep
    the breakout-bar arithmetic readable. Exposed as a dataclass so
    tests and the future ``strategy.levels`` module can consume it.
    """

    date: date
    open: float
    high: float
    low: float
    close: float
    volume: float
    body: float
    total_range: float
    mean_body_20d: float
    vol_ma_20d: float


# ---------------------------------------------------------------------------
# Validated swing low (Phase 3b — consumed by exit_engine in P4 STAIRS/CLIMAX)
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class SwingLow:
    """A swing low validated at a given Friday close.

    Per ``docs/q5_weekly_stairs_design.md`` §5 + ``docs/brief_swing_lows.md``
    (locked Q5.10). Used by ``exit_engine`` (module 5/14) as the
    reference for the mental stop in P4 STAIRS and P4 CLIMAX. Validation
    is a pure function of the weekly OHLCV up to and including the
    validating Friday — see :func:`trader_bot.strategy.swing_lows.find_validated_swing_low`.

    Attributes:
        bar_date: Timestamp of the candidate trough bar (``t_star``,
            a Friday by construction).
        low: Adjusted low at ``bar_date`` (Q7 lock — adjusted prices).
        validated_at: Friday on which the trough was validated. Always
            equal to the ``as_of`` argument used to compute it.
    """

    bar_date: pd.Timestamp
    low: float
    validated_at: pd.Timestamp


# ---------------------------------------------------------------------------
# P4 regimes (Phase 3b — consumed by exit_engine)
# ---------------------------------------------------------------------------
class Regime(StrEnum):
    """The three P4 regimes recognised by the exit engine.

    Per ``docs/q5_weekly_stairs_design.md`` v1.2 §6.1 / §6.2 +
    ``docs/brief_regimes_v1.2.md``. Detected at every Friday close
    during a P4 trade by :func:`trader_bot.strategy.regimes.detect_regime`
    and consumed by ``exit_engine`` (module 5/14) to drive the trailing
    stop logic. Detection at point-in-time only — transition handling
    (sticky / non-sticky per Q5.13) is the call site's responsibility.

    Members:
        STAIRS: The default trailing regime — ladder-of-validated-lows
            mental stop.
        CLIMAX: Multi-week amplitude is large but no single week is
            climatic — stop on last validated low.
        HYPER_CLIMAX: Either a 3-week amplitude > 4.5 R, or a single
            climax bar (range > 3 R) preceded by a 2-week directional
            gain > 4.5 R (Q5.14 v2 lock). Tightest stop placement.
    """

    STAIRS = "STAIRS"
    CLIMAX = "CLIMAX"
    HYPER_CLIMAX = "HYPER_CLIMAX"


@dataclass(frozen=True, slots=True)
class RegimeThresholds:
    """Numeric thresholds consumed by :func:`detect_regime`.

    Per ``docs/brief_regimes_v1.2.md`` §3.2 (REG-Q3 lock). Mandatory
    parameter — no defaults on the dataclass itself; the YAML-backed
    Pydantic ``ExitEngineConfig`` carries the locked default values
    (``hyper_climax_amp_3w=4.5``, ``hyper_climax_bar_threshold_r=3.0``,
    ``hyper_climax_gain_2w=4.5``, ``climax_amp_4w=3.5``). The exit
    engine constructs a :class:`RegimeThresholds` from the loaded
    config at call time (out of scope of the regimes module — see
    brief §9).

    Attributes:
        hyper_climax_amp_3w: HYPER branch 1 — max-min amplitude over
            the last 3 weekly bars (in R-units). Strict ``>`` per
            REG-Q1.
        hyper_climax_bar_threshold_r: HYPER branch 2 first conjunct —
            range of the last bar T (in R-units).
        hyper_climax_gain_2w: HYPER branch 2 second conjunct —
            directional close-to-close gain over the 2 weeks
            preceding T (closes T-3 → T-1, **not** including T).
            Q5.14 v2 lock — earlier specs erroneously used an
            amp_R-based metric, which is monotone in N and therefore
            subsumed by branch 1.
        climax_amp_4w: CLIMAX threshold — max-min amplitude over the
            last 4 weekly bars (in R-units).
    """

    hyper_climax_amp_3w: float
    hyper_climax_bar_threshold_r: float
    hyper_climax_gain_2w: float
    climax_amp_4w: float


__all__ = [
    "BreakoutCandle",
    "FilterAResult",
    "FilterBResult",
    "FilterCResult",
    "FilterDResult",
    "FilterResult",
    "Pivot",
    "PivotDetector",
    "PivotSide",
    "PivotTouchStatus",
    "Regime",
    "RegimeThresholds",
    "SwingLow",
]
