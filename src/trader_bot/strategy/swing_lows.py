"""Validated swing-low detection on weekly bars.

Per ``docs/q5_weekly_stairs_design.md`` §5 and
``docs/brief_swing_lows.md`` (locked Q5.6, Q5.10, SWING-Q1..Q5).

This module is intentionally separated from :mod:`trader_bot.strategy.pivot`
(Q5.6 lock): the two algorithms answer different questions. ``pivot.py``
detects multi-touch horizontal resistance/support clusters for FILTER B3
(entry-side); ``swing_lows.py`` detects a single sequential trough used
as the trailing reference (exit-side, P4 STAIRS / P4 CLIMAX).

The function exposed here is **pure** — no I/O, no logging. The call
site (``exit_engine`` in module 5/14) decides what to log. Returning
``None`` for "no validated trough" is the contract; raising is reserved
for caller-contract violations (e.g., ``as_of`` not aligned with the
weekly bars' last index).
"""

from __future__ import annotations

import pandas as pd

from trader_bot.strategy.types import SwingLow

__all__ = ["find_validated_swing_low"]


def find_validated_swing_low(
    weekly_bars: pd.DataFrame,
    as_of: pd.Timestamp,
    k_max: int,
) -> SwingLow | None:
    """Detect the validated swing low at a given Friday close.

    Implements the three-condition validation locked in Q5.10 and
    SWING-Q1..Q5:

    1. ``t_star`` = ``argmin{ low(t) : t ∈ [as_of - k_max, as_of - 1] }``
       — the trough candidate over the K-bar lookback. Tie-break is
       **left-strict** (oldest wins) — pandas' ``idxmin`` returns the
       first index in case of ties, which matches by construction
       since ``weekly_bars`` is sorted chronologically.
    2. ``close(as_of) > max(high[t_star + 1 : as_of])`` — the validating
       bar breaks out above every high strictly between the trough and
       ``as_of``. SWING-Q2 edge case: when ``t_star == as_of - 1`` the
       between-window is empty and the condition is vacuously true.
    3. ``close(as_of) > close(t_star)`` — the validating bar closes
       above the trough's own close.

    All three must hold; otherwise ``None``.

    Args:
        weekly_bars: Weekly OHLCV indexed by Friday timestamps
            (``W-FRI``). Must contain at least ``k_max + 1`` rows
            (k_max lookback bars + the validating bar at ``as_of``).
            Adjusted prices (Q7 lock).
        as_of: The Friday on which validation is evaluated. Per
            SWING-Q5, must equal ``weekly_bars.index[-1]``; otherwise
            a :class:`ValueError` is raised — there is no fallback
            because the only legitimate caller passes the most recent
            close.
        k_max: Lookback window length in bars (SWING-Q1: ``k_max``
            bars exactly, not ``k_max + 1``). Required parameter, no
            default — the value is owned by the YAML
            (``exit_engine.swing_low_k_max``) and threaded by the
            caller.

    Returns:
        :class:`SwingLow` if the three conditions hold, else ``None``.
        ``None`` is also returned when the history is shorter than
        ``k_max + 1`` rows (SWING-Q4 — expected at trade start).

    Raises:
        ValueError: If ``as_of`` is not strictly equal to
            ``weekly_bars.index[-1]`` (SWING-Q5 contract).
    """
    last_index = weekly_bars.index[-1]
    if last_index != as_of:
        msg = (
            f"as_of ({as_of}) must equal weekly_bars.index[-1] "
            f"({last_index}); the validating bar is always the most "
            "recent close (SWING-Q5)."
        )
        raise ValueError(msg)

    # Need k_max bars before the validating bar → k_max + 1 rows total.
    if len(weekly_bars) < k_max + 1:
        return None

    # Lookback window = k_max bars strictly before as_of (positional
    # slicing is robust to any week-index gaps the upstream feeder
    # might leave; we never trust the calendar to be perfectly dense).
    window = weekly_bars.iloc[-(k_max + 1) : -1]

    t_star = window["low"].idxmin()
    low_t_star = float(window.loc[t_star, "low"])
    close_t_star = float(window.loc[t_star, "close"])
    close_as_of = float(weekly_bars.loc[as_of, "close"])

    # Condition 3 (cheaper, evaluate first).
    if close_as_of <= close_t_star:
        return None

    # Condition 2 — close > max(high) strictly between t_star and as_of.
    # SWING-Q2: empty between-window ⇒ vacuous truth.
    bars_between = weekly_bars.loc[
        (weekly_bars.index > t_star) & (weekly_bars.index < as_of)
    ]
    if len(bars_between) > 0:
        max_high_between = float(bars_between["high"].max())
        if close_as_of <= max_high_between:
            return None

    return SwingLow(
        bar_date=t_star,
        low=low_t_star,
        validated_at=as_of,
    )
