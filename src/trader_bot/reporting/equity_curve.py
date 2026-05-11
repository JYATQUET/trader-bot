"""Equity curve + max drawdown + monthly returns — Phase 3b module 13.

Per ``brief_reporting_metrics_v1_0.md`` §3.3 + §4.2 + §4.4. Pure
compute, no I/O. Inputs immutable, outputs deterministic.

Public API:

* :func:`build_equity_curve` — chronological cumulative equity from
  executed trades (CANCELLED ignored).
* :func:`compute_max_drawdown` — ``(max_dd_eur, max_dd_pct,
  max_dd_duration_days)`` over an :class:`EquityCurve`.
* :func:`compute_monthly_returns` — pandas Series of monthly returns,
  used by :mod:`metrics` to compute Sharpe annualised (REP-Q7 lock:
  ``/ capital_reference`` fixe, pas mark-to-market).
"""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from trader_bot.reporting.types import EquityCurve
from trader_bot.strategy.types import TradeRecord

# Set of exit_reason values that mark a trade as CANCELLED (excluded
# from equity curve construction). Mirrors the taxonomy used by
# ``trade_log._build_cancelled_record``.
_CANCELLED_REASONS: frozenset[str] = frozenset(
    {
        "CANCELLED_GAP",
        "CANCELLED_INVALID_ENTRY_MAX",
        "CANCELLED_NO_DATA",
        "CANCELLED_INVALID_R",
        "CANCELLED_QTY_ZERO",
        "CANCELLED_NO_BAR",
        "CANCELLED_NO_FX",
    }
)


def build_equity_curve(
    records: tuple[TradeRecord, ...],
    initial_capital_eur: float,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
) -> EquityCurve:
    """Build chronological equity curve from executed trades.

    Algorithm (design §4.4):

    1. Filter executed trades (CANCELLED excluded — ``pnl_eur=0`` by
       definition anyway).
    2. Sort by ``exit_date`` ascending.
    3. Compute cumulative equity: ``capital_t = initial + Σ pnl_eur``.
    4. Daily resample with forward-fill on ``[start_date, end_date]``
       (REP-Q6 lock).
    5. Compute ``drawdown_pct = (capital - running_max) / running_max * 100``.

    Args:
        records: All :class:`TradeRecord` from the backtest (executed +
            cancelled — cancelled are filtered internally).
        initial_capital_eur: Starting capital (typically
            ``BacktestConfig.portfolio.initial_capital_eur``).
        start_date: Inclusive start of the daily curve. Defaults to the
            earliest exit date in ``records`` (or today if no executed
            trades — degenerate but supported).
        end_date: Inclusive end. Defaults to the latest exit date.

    Returns:
        :class:`EquityCurve` with daily-resampled ``dates``,
        ``capital_eur``, and ``drawdown_pct`` tuples.
    """
    executed = tuple(
        r for r in records
        if r.exit_reason not in _CANCELLED_REASONS
        and r.exit_date is not None
    )

    if not executed:
        # Degenerate case: no executed trades. Return a 1-point curve at
        # ``initial_capital_eur`` on ``start_date`` (or today as fallback).
        anchor = start_date or date.today()
        return EquityCurve(
            dates=(anchor,),
            capital_eur=(initial_capital_eur,),
            drawdown_pct=(0.0,),
        )

    sorted_records = sorted(executed, key=lambda r: r.exit_date)  # type: ignore[arg-type,return-value]

    if start_date is None:
        start_date = sorted_records[0].exit_date  # type: ignore[assignment]
    if end_date is None:
        end_date = sorted_records[-1].exit_date  # type: ignore[assignment]

    # Build events series (one point per exit, cumulative).
    cumulative = initial_capital_eur
    event_dates: list[date] = []
    event_capital: list[float] = []
    for rec in sorted_records:
        cumulative += rec.pnl_eur
        event_dates.append(rec.exit_date)  # type: ignore[arg-type]
        event_capital.append(cumulative)

    # Daily resample with forward-fill across [start_date, end_date].
    full_index = pd.date_range(
        start=pd.Timestamp(start_date),
        end=pd.Timestamp(end_date),
        freq="D",
    )
    events_index = pd.DatetimeIndex([pd.Timestamp(d) for d in event_dates])
    series = pd.Series(event_capital, index=events_index)
    # Aggregate duplicates (multiple exits same day): keep last.
    series = series.groupby(series.index).last()
    daily = series.reindex(full_index).ffill()
    # Fill leading NaN (before first exit) with initial capital.
    daily = daily.fillna(initial_capital_eur)

    capital_arr = daily.to_numpy()
    running_max = np.maximum.accumulate(capital_arr)
    # Avoid division by zero (running_max could be 0 in degenerate cases).
    safe_max = np.where(running_max == 0, 1.0, running_max)
    drawdown_pct_arr = (capital_arr - running_max) / safe_max * 100.0

    return EquityCurve(
        dates=tuple(ts.date() for ts in daily.index),
        capital_eur=tuple(float(v) for v in capital_arr),
        drawdown_pct=tuple(float(v) for v in drawdown_pct_arr),
    )


def compute_max_drawdown(
    equity_curve: EquityCurve,
) -> tuple[float, float, int]:
    """Return ``(max_dd_eur, max_dd_pct, max_dd_duration_days)``.

    Algorithm (design §2.4 + REP-Q8 lock for unrecovered case):

    * ``max_dd_eur`` = min of ``(capital - running_max)`` across the curve.
    * ``max_dd_pct`` = min of ``drawdown_pct`` (already pre-computed in
      :class:`EquityCurve`).
    * ``max_dd_duration_days`` = number of days between the last high
      that preceded the max DD trough and the next high that exceeded it.
      If the curve ends without recovering, duration =
      ``(end_date - last_high_pre_dd).days`` (REP-Q8 lock).
    """
    if not equity_curve.capital_eur:
        return (0.0, 0.0, 0)

    capital = np.array(equity_curve.capital_eur)
    dates = equity_curve.dates
    running_max = np.maximum.accumulate(capital)

    drawdown_eur = capital - running_max
    max_dd_eur = float(drawdown_eur.min())
    max_dd_pct = float(min(equity_curve.drawdown_pct))

    if max_dd_eur >= 0:
        # No drawdown at all (curve monotonically non-decreasing).
        return (0.0, 0.0, 0)

    trough_idx = int(np.argmin(drawdown_eur))
    # Find the last high pre-DD: index where running_max first reached
    # its value at the trough.
    peak_value = running_max[trough_idx]
    # Last index before trough where capital == peak_value.
    pre_dd_idx = int(np.where(capital[: trough_idx + 1] == peak_value)[0][-1])
    pre_dd_date = dates[pre_dd_idx]

    # Find recovery: first index after trough where capital >= peak_value.
    post = capital[trough_idx:]
    recovery_offsets = np.where(post >= peak_value)[0]
    if recovery_offsets.size > 0:
        recovery_idx = trough_idx + int(recovery_offsets[0])
        recovery_date = dates[recovery_idx]
        duration = (recovery_date - pre_dd_date).days
    else:
        # Unrecovered: duration = end - pre_dd (REP-Q8 lock).
        duration = (dates[-1] - pre_dd_date).days

    return (max_dd_eur, max_dd_pct, duration)


def compute_monthly_returns(
    equity_curve: EquityCurve,
    *,
    capital_reference_eur: float,
) -> pd.Series:
    """Monthly returns expressed as ``monthly_pnl / capital_reference``.

    Per REP-Q7 lock: division by **fixed reference capital** (not
    mark-to-market courant). Cohérent INV-P2 portfolio_engine (capital
    figé 10 k€ Phase 3b).

    Args:
        equity_curve: Daily-resampled :class:`EquityCurve`.
        capital_reference_eur: Fixed reference capital
            (typically ``BacktestConfig.portfolio.initial_capital_eur``).

    Returns:
        :class:`pd.Series` indexed by month-end timestamps, values =
        monthly return as a fraction. Empty Series if equity curve has
        fewer than 2 points.
    """
    if len(equity_curve.dates) < 2 or capital_reference_eur <= 0:
        return pd.Series(dtype=float)

    daily = pd.Series(
        list(equity_curve.capital_eur),
        index=pd.DatetimeIndex([pd.Timestamp(d) for d in equity_curve.dates]),
    )
    # Month-end resample: take the last capital of each month.
    monthly_close = daily.resample("ME").last()
    # PnL mensuel = capital_fin_mois - capital_début_mois. The first
    # month uses initial capital as anchor (capital_eur[0]).
    monthly_pnl = monthly_close.diff()
    monthly_pnl.iloc[0] = monthly_close.iloc[0] - daily.iloc[0]
    return monthly_pnl / capital_reference_eur


__all__ = [
    "build_equity_curve",
    "compute_max_drawdown",
    "compute_monthly_returns",
]
