"""Trade levels — entry, stop, R, take-profits, sizing.

Pure-data, no I/O. Every numeric threshold is sourced from the strategy
YAML via :class:`~trader_bot.strategy.config.StrategyConfig`. The
function :func:`compute_trade_levels` is the public entry point; it
takes the breakout candle's daily OHLCV (last 5+ bars), the detected
:class:`~trader_bot.strategy.types.Pivot`, and produces a frozen
:class:`TradeLevels` instance.

Sizing (locked decision Q4)
---------------------------
The natural EUR/USD quote (yfinance ``EURUSD=X``) is **USD per EUR**:
e.g. 1.08 means 1 EUR buys 1.08 USD. :func:`compute_share_count`
takes the rate in this convention directly — no inversion is required
on the caller side. The implementation maps the EUR risk budget to
USD with a single multiplication::

    risk_usd  = capital_eur * risk_per_trade_pct * usd_per_eur
    n_shares  = floor(risk_usd / R_usd)

If ``usd_per_eur`` is ``None``, ``compute_share_count`` returns ``0``
shares (no trade) — locked decision Q4: "Pas de fallback en cas
d'échec → no trade".
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd

from trader_bot.strategy.config import (
    StrategyConfig,
    TradeLevelsStopLoss,
)
from trader_bot.strategy.types import Pivot
from trader_bot.utils.logging import logger


@dataclass(frozen=True, slots=True)
class TradeLevels:
    """Computed trade levels for one breakout candidate.

    Attributes:
        close: The breakout-candle close (USD).
        pivot_value: The pivot we anchored against.
        entry_trigger: Stop-limit trigger price (close * 1.003).
        entry_max: Upper bound for the entry order (close * 1.008).
        entry_ref: Reference entry price used for R math (close * 1.005).
        stop_loss: Hard stop in USD.
        r_usd: ``entry_ref - stop_loss`` (always > 0).
        r_pct: ``r_usd / entry_ref`` (the per-trade risk percentage).
        target_r1: ``entry_ref + 1 * r_usd`` (sell 50 %, mental BE).
        target_r2: ``entry_ref + 2 * r_usd`` (switch to TRAILING).
        stop_method: Which formula was applied (``"close_to_pivot"``
            or ``"far_from_pivot"``). Useful for diagnostics.
        details: Extras for the audit log (5-day low, distance %, ...).
    """

    close: float
    pivot_value: float
    entry_trigger: float
    entry_max: float
    entry_ref: float
    stop_loss: float
    r_usd: float
    r_pct: float
    target_r1: float
    target_r2: float
    stop_method: str
    details: dict[str, Any]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def compute_trade_levels(
    daily: pd.DataFrame,
    pivot: Pivot,
    *,
    config: StrategyConfig,
    breakout_date: pd.Timestamp,
) -> TradeLevels:
    """Compute entry / stop / R / take-profit levels for a breakout.

    Args:
        daily: Daily OHLCV up to and including ``breakout_date``. Must
            contain at least 5 bars ending at ``breakout_date``.
        pivot: The detected horizontal pivot (FILTER B3).
        config: Loaded strategy config.
        breakout_date: The bar to anchor entry on (FILTER C just
            passed).

    Returns:
        A frozen :class:`TradeLevels`.

    Raises:
        ValueError: If ``daily`` does not contain ``breakout_date`` or
            has fewer than 5 bars on or before it, if the pivot value
            is non-positive, or if the resulting ``r_usd`` is
            non-positive (a strategy / data anomaly — the agent must
            reject this trade).
    """
    sub = daily.loc[daily.index <= breakout_date].tail(5)
    if len(sub) < 5 or breakout_date not in sub.index:
        msg = (
            f"compute_trade_levels needs 5 daily bars ending on "
            f"{breakout_date}; got {len(sub)} rows."
        )
        raise ValueError(msg)
    if pivot.value <= 0:
        msg = f"pivot.value must be > 0, got {pivot.value}"
        raise ValueError(msg)

    close = float(sub.iloc[-1]["close"])
    entry_cfg = config.trade_levels.entry
    sl_cfg = config.trade_levels.stop_loss
    tp_cfg = config.trade_levels.take_profit
    c4_cfg = config.filter_c_breakout.c4_distance_check

    # Entry levels (close-relative)
    entry_trigger = close * (1 + entry_cfg.trigger_pct_above_close)
    entry_max = close * (1 + entry_cfg.max_pct_above_close)
    entry_ref = close * (1 + entry_cfg.reference_pct_above_close)

    # Stop loss — branch on distance to pivot using the C4 low threshold.
    distance_pct = (close - pivot.value) / pivot.value
    if distance_pct <= c4_cfg.threshold_low_pct:
        stop_method = "close_to_pivot"
        stop_loss, low_5d, r_buffer_factor = _stop_close_to_pivot(
            sub, entry_ref, sl_cfg
        )
        details: dict[str, Any] = {
            "low_5d": low_5d,
            "r_buffer_factor": r_buffer_factor,
            "distance_to_pivot_pct": distance_pct,
        }
    else:
        stop_method = "far_from_pivot"
        pivot_factor = sl_cfg.if_far_from_pivot.pivot_factor
        stop_loss = pivot.value * pivot_factor
        details = {
            "pivot_factor": pivot_factor,
            "distance_to_pivot_pct": distance_pct,
        }

    r_usd = entry_ref - stop_loss
    if r_usd <= 0:
        msg = (
            f"Computed R is non-positive ({r_usd:.4f}) — entry_ref="
            f"{entry_ref:.4f}, stop={stop_loss:.4f}. Reject this trade."
        )
        raise ValueError(msg)
    r_pct = r_usd / entry_ref

    target_r1 = entry_ref + tp_cfg.r1.r_multiple * r_usd
    target_r2 = entry_ref + tp_cfg.r2.r_multiple * r_usd

    return TradeLevels(
        close=close,
        pivot_value=pivot.value,
        entry_trigger=entry_trigger,
        entry_max=entry_max,
        entry_ref=entry_ref,
        stop_loss=stop_loss,
        r_usd=r_usd,
        r_pct=r_pct,
        target_r1=target_r1,
        target_r2=target_r2,
        stop_method=stop_method,
        details=details,
    )


# ---------------------------------------------------------------------------
# Sizing
# ---------------------------------------------------------------------------
def compute_share_count(
    capital_eur: float,
    r_usd: float,
    usd_per_eur: float | None,
    *,
    config: StrategyConfig,
) -> int:
    """Compute the trade's share count from the EUR risk budget.

    Implements the locked YAML formula::

        risk_usd  = capital_eur * risk_per_trade_pct * usd_per_eur
        n_shares  = floor(risk_usd / R_usd)

    where ``usd_per_eur`` is the natural quote returned by yfinance's
    ``EURUSD=X`` (e.g. 1.08 means 1 EUR buys 1.08 USD). No inversion
    is required on the caller side.

    Args:
        capital_eur: Available capital, EUR. Must be ≥ 0.
        r_usd: Per-trade risk in USD (= ``entry_ref - stop_loss``).
            Must be > 0.
        usd_per_eur: USD-per-EUR conversion factor. ``None`` means
            "no live rate available"; per locked Q4 we then return 0
            (no trade).
        config: Loaded strategy config (for ``risk_per_trade_pct``
            and ``no_fallback_eurusd``).

    Returns:
        Integer share count, ≥ 0. The four documented return cases are:

        * ``r_usd <= 0`` → returns ``0`` (logs a WARNING).
        * ``usd_per_eur is None`` and ``no_fallback_eurusd=True``
          (default per locked Q4) → returns ``0`` (logs a WARNING).
        * ``usd_per_eur <= 0`` → returns ``0`` (logs a WARNING).
        * Otherwise → returns ``floor(risk_usd / r_usd)``, ≥ 0.

    Raises:
        ValueError: If ``usd_per_eur is None`` and the strategy config
            has ``no_fallback_eurusd=False`` (the explicit override
            path — the caller must provide a rate).
    """
    risk_pct = config.sizing.risk_per_trade_pct
    if r_usd <= 0:
        logger.warning(
            "compute_share_count called with non-positive R_usd={}", r_usd
        )
        return 0
    if usd_per_eur is None:
        if config.sizing.no_fallback_eurusd:
            logger.warning(
                "EUR/USD rate missing — locked Q4 policy: returning 0 shares"
            )
            return 0
        msg = "usd_per_eur is None and no_fallback_eurusd=False"
        raise ValueError(msg)
    if usd_per_eur <= 0:
        logger.warning("invalid usd_per_eur={} — returning 0 shares", usd_per_eur)
        return 0

    risk_eur = capital_eur * risk_pct
    risk_usd = risk_eur * usd_per_eur
    n_shares = int(risk_usd // r_usd)
    logger.debug(
        "sizing: capital_eur={:.2f}, risk_pct={}, usd_per_eur={:.4f}, "
        "risk_usd={:.2f}, R_usd={:.4f}, n_shares={}",
        capital_eur,
        risk_pct,
        usd_per_eur,
        risk_usd,
        r_usd,
        n_shares,
    )
    return max(0, n_shares)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _stop_close_to_pivot(
    last_5_daily: pd.DataFrame,
    entry_ref: float,
    sl_cfg: TradeLevelsStopLoss,
) -> tuple[float, float, float]:
    """Compute the "close to pivot" stop in closed form.

    The YAML formula ``stop = min_low_5d - r_buffer * R`` and
    ``R = entry_ref - stop`` together yield::

        R    = (entry_ref - min_low_5d) / (1 - r_buffer)
        stop = entry_ref - R

    Returns (stop, min_low_5d, r_buffer).
    """
    r_buffer_factor = sl_cfg.if_close_to_pivot.r_buffer_factor
    if not 0 <= r_buffer_factor < 1:
        msg = f"r_buffer_factor must be in [0, 1), got {r_buffer_factor}"
        raise ValueError(msg)
    min_low_5d = float(last_5_daily["low"].min())
    if entry_ref <= min_low_5d:
        msg = (
            f"entry_ref {entry_ref:.4f} <= 5-day low {min_low_5d:.4f}; "
            "cannot place a stop below entry."
        )
        raise ValueError(msg)
    r_estimated = (entry_ref - min_low_5d) / (1 - r_buffer_factor)
    stop = entry_ref - r_estimated
    return stop, min_low_5d, r_buffer_factor


__all__ = ["TradeLevels", "compute_share_count", "compute_trade_levels"]
