"""P4 regime detection — STAIRS / CLIMAX / HYPER_CLIMAX.

Per ``docs/q5_weekly_stairs_design.md`` v1.2 §6.1-§6.2 and
``docs/brief_regimes_v1.2.md`` (locked Q5.14 v2, REG-Q1..Q6 v2).

This module is **point-in-time detection only**. Given a weekly
history and an r_initial figure, it returns the regime at the date
``T = weekly_history.index[-1]``. Transition handling
(sticky / non-sticky per Q5.13) is the call site's responsibility —
``exit_engine`` (module 5/14) re-computes ``detect_regime`` from
scratch every Friday close during a P4 trade.

The two helpers exposed here — :func:`amplitude_r` (max-min) and
:func:`gain_r` (signed close-to-close) — are deliberately distinct
metrics. ``amplitude_r`` is non-decreasing in N (window size) by
construction; ``gain_r`` is signed and not monotone, so a window
ending strictly before T can carry information that the same-window
``amplitude_r`` cannot. This independence is what makes the HYPER
compound branch genuinely discriminative — see Q5.14 v2 in the brief
for the falsification trail.

All three functions are pure: no I/O, no logging, no side effects.
The call site decides what to log when the regime changes
(``REGIME_ENTERED`` / ``REGIME_CHANGED`` events per state-machine §4.2).
"""

from __future__ import annotations

import pandas as pd

from trader_bot.strategy.types import Regime, RegimeThresholds

__all__ = ["amplitude_r", "detect_regime", "gain_r"]


def amplitude_r(
    weekly_bars: pd.DataFrame,
    n: int,
    r_initial: float,
) -> float:
    """Max-min amplitude over the last N weekly bars, in R-units.

    Includes the most recent bar (``T = weekly_bars.iloc[-1]``).

    Args:
        weekly_bars: Weekly OHLCV indexed by Friday timestamps. Must
            contain at least ``N`` rows. Adjusted prices (Q7).
        n: Window size in bars. Must be ``>= 1``.
        r_initial: The trade's initial R, in USD. Must be ``> 0``.

    Returns:
        ``(max(high over last N bars) - min(low over last N bars)) / r_initial``.
        Always non-negative; non-decreasing in N by construction.

    Raises:
        ValueError: If ``r_initial <= 0``, ``n < 1``, or
            ``len(weekly_bars) < n``.
    """
    if r_initial <= 0:
        msg = f"r_initial must be > 0, got {r_initial}"
        raise ValueError(msg)
    if n < 1:
        msg = f"N must be >= 1, got {n}"
        raise ValueError(msg)
    if len(weekly_bars) < n:
        msg = f"weekly_bars has {len(weekly_bars)} rows, need >= {n}"
        raise ValueError(msg)

    window = weekly_bars.iloc[-n:]
    return float(window["high"].max() - window["low"].min()) / r_initial


def gain_r(
    weekly_bars: pd.DataFrame,
    n: int,
    r_initial: float,
    ending_offset: int = 0,
) -> float:
    """Directional close-to-close gain over an N-week window, in R-units.

    The window ends at position ``-1 + ending_offset`` in
    ``weekly_bars`` and starts ``N`` bars earlier:

    * ``ending_offset = 0`` (default) → window ends at T (last bar).
      Computes ``(close(T) - close(T-N)) / r_initial``.
    * ``ending_offset = -1`` → window ends at T-1. Computes
      ``(close(T-1) - close(T-1-N)) / r_initial``. This is the
      variant consumed by :func:`detect_regime`'s HYPER branch 2 to
      guarantee disjoint observation windows from ``bar_range_r(T)``.

    Args:
        weekly_bars: Weekly OHLCV indexed by Friday timestamps.
        n: Window size in bars (close-to-close span). Must be ``>= 1``.
        r_initial: Trade's initial R in USD. Must be ``> 0``.
        ending_offset: Negative or zero offset of the window's right
            edge from the last bar. Must be ``<= 0``.

    Returns:
        The signed gain in R-units. Can be negative (downward move),
        zero, or positive. Not monotone in N — a 2-week +5R run can
        become a 4-week +3R figure once a pullback enters the window.

    Raises:
        ValueError: If ``r_initial <= 0``, ``n < 1``,
            ``ending_offset > 0``, or ``len(weekly_bars)`` is too
            small for the requested ``N + ending_offset`` reach.
    """
    if r_initial <= 0:
        msg = f"r_initial must be > 0, got {r_initial}"
        raise ValueError(msg)
    if n < 1:
        msg = f"N must be >= 1, got {n}"
        raise ValueError(msg)
    if ending_offset > 0:
        msg = f"ending_offset must be <= 0, got {ending_offset}"
        raise ValueError(msg)

    end_pos = -1 + ending_offset
    start_pos = end_pos - n

    if abs(start_pos) > len(weekly_bars):
        msg = (
            f"weekly_bars has {len(weekly_bars)} rows, need >= "
            f"{abs(start_pos)} for gain_r(n={n}, "
            f"ending_offset={ending_offset})"
        )
        raise ValueError(msg)

    close_end = float(weekly_bars.iloc[end_pos]["close"])
    close_start = float(weekly_bars.iloc[start_pos]["close"])
    return (close_end - close_start) / r_initial


def detect_regime(
    weekly_history: pd.DataFrame,
    r_initial: float,
    thresholds: RegimeThresholds,
) -> Regime:
    """Detect the P4 regime at ``T = weekly_history.index[-1]``.

    Implements the priority-descending logic from §6.2 (v1.2):

    1. ``HYPER_CLIMAX`` if either:
       * ``amplitude_r(3) > thresholds.hyper_climax_amp_3w``, **or**
       * ``bar_range_r(T) > thresholds.hyper_climax_bar_threshold_r``
         **and** ``gain_r(n=2, ending_offset=-1) >
         thresholds.hyper_climax_gain_2w``.
    2. Otherwise ``CLIMAX`` if
       ``amplitude_r(4) > thresholds.climax_amp_4w``.
    3. Otherwise ``STAIRS``.

    All thresholds are strict ``>`` (REG-Q1).

    Args:
        weekly_history: Weekly OHLCV indexed by Friday timestamps.
            Must contain at least 4 rows (REG-Q2). T is implicitly
            ``weekly_history.index[-1]`` (REG-Q5 — no ``as_of``
            parameter).
        r_initial: Trade's initial R in USD. Must be ``> 0`` (REG-Q4).
        thresholds: Mandatory :class:`RegimeThresholds` (REG-Q3) —
            built by the call site from the loaded YAML config.

    Returns:
        :class:`Regime` member.

    Raises:
        ValueError: If ``r_initial <= 0`` or
            ``len(weekly_history) < 4``.
    """
    if r_initial <= 0:
        msg = f"r_initial must be > 0, got {r_initial}"
        raise ValueError(msg)
    if len(weekly_history) < 4:
        msg = (
            f"weekly_history has {len(weekly_history)} rows, "
            f"need >= 4 for full regime detection"
        )
        raise ValueError(msg)

    amp_3 = amplitude_r(weekly_history, n=3, r_initial=r_initial)
    last_bar = weekly_history.iloc[-1]
    bar_range_r = float(last_bar["high"] - last_bar["low"]) / r_initial
    # 2-week directional gain ending at T-1 (excludes T → independent
    # of bar_range_r(T) and not subsumed by amplitude_r(3)).
    gain_2w_pre = gain_r(
        weekly_history, n=2, r_initial=r_initial, ending_offset=-1
    )

    # HYPER_CLIMAX (priority — two OR branches).
    if amp_3 > thresholds.hyper_climax_amp_3w:
        return Regime.HYPER_CLIMAX
    if (
        bar_range_r > thresholds.hyper_climax_bar_threshold_r
        and gain_2w_pre > thresholds.hyper_climax_gain_2w
    ):
        return Regime.HYPER_CLIMAX

    # CLIMAX.
    amp_4 = amplitude_r(weekly_history, n=4, r_initial=r_initial)
    if amp_4 > thresholds.climax_amp_4w:
        return Regime.CLIMAX

    # STAIRS by default.
    return Regime.STAIRS
