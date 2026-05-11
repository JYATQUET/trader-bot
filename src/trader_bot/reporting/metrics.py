"""Performance metrics + phase reach rates + report sections — module 13.

Per ``brief_reporting_metrics_v1_0.md`` §3.1 + §4.1. Pure compute, no
I/O. Inputs immutable, outputs deterministic.

Public API:

* :func:`compute_performance_metrics` — ``PerformanceMetrics`` from
  a tuple of records + capital reference.
* :func:`compute_phase_reach_rates` — ``PhaseReachRates`` from records'
  ``max_phase_reached`` + ``final_regime``.
* :func:`build_global_section` — Single ``ReportSection`` "Global"
  covering all executed trades.
* :func:`build_yearly_sections` — One section per distinct
  ``entry_date.year`` (or ``signal_date.year`` for CANCELLED).
* :func:`build_regime_sections` — One section per market regime
  (BULL/BEAR/UNKNOWN), bucketing via :func:`bucket_trades_by_regime`.
"""

from __future__ import annotations

import math
from datetime import date

import numpy as np
import pandas as pd

from trader_bot.reporting.equity_curve import (
    build_equity_curve,
    compute_max_drawdown,
    compute_monthly_returns,
)
from trader_bot.reporting.regimes import bucket_trades_by_regime
from trader_bot.reporting.types import (
    PerformanceMetrics,
    PhaseReachRates,
    RegimeLabel,
    ReportSection,
)
from trader_bot.strategy.types import Phase, Regime, TradeRecord

# Phase rank consistent with `trade_log._PHASE_RANK` (audit N+3 DEC-002).
_PHASE_RANK: dict[Phase, int] = {
    Phase.OPEN_RISK: 0,
    Phase.OPEN_HALF_BE: 1,
    Phase.OPEN_HALF_BE_PHYSICAL: 2,
    Phase.OPEN_FREE: 3,
    Phase.TRAILING: 4,
}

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


def compute_performance_metrics(
    records: tuple[TradeRecord, ...],
    capital_eur: float,
    *,
    rf_annual: float = 0.0,
) -> PerformanceMetrics:
    """Compute standard performance metrics.

    Per design §2.1-2.5 + REP-Q4 + REP-Q5 + REP-Q7 locks. Safe on
    degenerate inputs (DR1: 0 executed → safe NaN-free metrics).
    """
    executed = tuple(
        r for r in records if r.exit_reason not in _CANCELLED_REASONS
    )
    n_cancelled = sum(1 for r in records if r.exit_reason in _CANCELLED_REASONS)
    n_executed = len(executed)

    if n_executed == 0:
        # DR1: 0 executed trades → safe NaN-free zero metrics.
        return PerformanceMetrics(
            n_trades_executed=0,
            n_trades_cancelled=n_cancelled,
            n_wins=0, n_losses=0, n_breakeven=0,
            winrate=0.0,
            expectancy_r=0.0, expectancy_eur=0.0,
            profit_factor=float("nan"),
            avg_win_r=float("nan"),
            avg_loss_r=float("nan"),
            largest_win_r=0.0,
            largest_loss_r=0.0,
            sharpe_annualized=float("nan"),
            max_drawdown_eur=0.0,
            max_drawdown_pct=0.0,
            max_drawdown_duration_days=0,
            avg_duration_days=0.0,
            median_duration_days=0.0,
        )

    pnl_r_arr = np.array([r.pnl_r for r in executed])
    pnl_eur_arr = np.array([r.pnl_eur for r in executed])

    n_wins = int((pnl_r_arr > 0).sum())
    n_losses = int((pnl_r_arr < 0).sum())
    n_breakeven = int((pnl_r_arr == 0).sum())

    winrate = n_wins / n_executed
    expectancy_r = float(pnl_r_arr.mean())
    expectancy_eur = float(pnl_eur_arr.mean())

    positive_sum = float(pnl_r_arr[pnl_r_arr > 0].sum())
    negative_sum = float(pnl_r_arr[pnl_r_arr < 0].sum())
    profit_factor = _profit_factor(positive_sum, negative_sum)

    wins = pnl_r_arr[pnl_r_arr > 0]
    losses = pnl_r_arr[pnl_r_arr < 0]
    avg_win_r = float(wins.mean()) if wins.size else float("nan")
    avg_loss_r = float(losses.mean()) if losses.size else float("nan")
    largest_win_r = float(pnl_r_arr.max())
    largest_loss_r = float(pnl_r_arr.min())

    # Duration stats (ignore None).
    durations = [r.duration_days for r in executed if r.duration_days is not None]
    if durations:
        avg_duration_days = float(np.mean(durations))
        median_duration_days = float(np.median(durations))
    else:
        avg_duration_days = 0.0
        median_duration_days = 0.0

    # Equity curve → max DD + Sharpe (via monthly returns).
    equity_curve = build_equity_curve(records, capital_eur)
    max_dd_eur, max_dd_pct, max_dd_days = compute_max_drawdown(equity_curve)

    monthly = compute_monthly_returns(equity_curve, capital_reference_eur=capital_eur)
    sharpe = _sharpe_annualized(monthly, rf_annual)

    return PerformanceMetrics(
        n_trades_executed=n_executed,
        n_trades_cancelled=n_cancelled,
        n_wins=n_wins, n_losses=n_losses, n_breakeven=n_breakeven,
        winrate=winrate,
        expectancy_r=expectancy_r,
        expectancy_eur=expectancy_eur,
        profit_factor=profit_factor,
        avg_win_r=avg_win_r, avg_loss_r=avg_loss_r,
        largest_win_r=largest_win_r,
        largest_loss_r=largest_loss_r,
        sharpe_annualized=sharpe,
        max_drawdown_eur=max_dd_eur,
        max_drawdown_pct=max_dd_pct,
        max_drawdown_duration_days=max_dd_days,
        avg_duration_days=avg_duration_days,
        median_duration_days=median_duration_days,
    )


def compute_phase_reach_rates(
    records: tuple[TradeRecord, ...],
) -> PhaseReachRates:
    """Compute the % of executed trades that reached each phase.

    Per design §2.6. Mapping via ``_PHASE_RANK`` (cohérent
    ``trade_log._PHASE_RANK`` audit N+3 DEC-002).
    """
    executed = tuple(
        r for r in records
        if r.exit_reason not in _CANCELLED_REASONS
        and r.max_phase_reached is not None
    )
    n = len(executed)

    if n == 0:
        return PhaseReachRates(
            pct_reached_r1=0.0,
            pct_reached_be_traversed=0.0,
            pct_reached_r2=0.0,
            pct_reached_p4=0.0,
            pct_p4_stairs=0.0,
            pct_p4_climax=0.0,
            pct_p4_hyper=0.0,
        )

    ranks = [_PHASE_RANK[r.max_phase_reached] for r in executed]  # type: ignore[index]
    pct_r1 = sum(1 for r in ranks if r >= 1) / n
    pct_be = sum(1 for r in ranks if r >= 2) / n
    pct_r2 = sum(1 for r in ranks if r >= 3) / n
    pct_p4 = sum(1 for r in ranks if r >= 4) / n

    # Among reached_p4, breakdown by final_regime.
    p4_records = [r for r in executed if _PHASE_RANK[r.max_phase_reached] >= 4]  # type: ignore[index]
    n_p4 = len(p4_records)
    if n_p4 == 0:
        pct_p4_stairs = pct_p4_climax = pct_p4_hyper = 0.0
    else:
        pct_p4_stairs = sum(1 for r in p4_records if r.final_regime == Regime.STAIRS) / n_p4
        pct_p4_climax = sum(1 for r in p4_records if r.final_regime == Regime.CLIMAX) / n_p4
        pct_p4_hyper = sum(1 for r in p4_records if r.final_regime == Regime.HYPER_CLIMAX) / n_p4

    return PhaseReachRates(
        pct_reached_r1=pct_r1,
        pct_reached_be_traversed=pct_be,
        pct_reached_r2=pct_r2,
        pct_reached_p4=pct_p4,
        pct_p4_stairs=pct_p4_stairs,
        pct_p4_climax=pct_p4_climax,
        pct_p4_hyper=pct_p4_hyper,
    )


def build_global_section(
    records: tuple[TradeRecord, ...],
    capital_eur: float,
    *,
    rf_annual: float = 0.0,
) -> ReportSection:
    """Build the single "Global" section covering all records.

    ``period_start`` and ``period_end`` are ``None`` for Global
    (covers the entire backtest window, no annual bounds).
    """
    metrics = compute_performance_metrics(records, capital_eur, rf_annual=rf_annual)
    reaches = compute_phase_reach_rates(records)
    return ReportSection(
        name="Global",
        metrics=metrics,
        phase_reaches=reaches,
        n_trades=len(records),
        period_start=None,
        period_end=None,
    )


def build_yearly_sections(
    records: tuple[TradeRecord, ...],
    capital_eur: float,
    *,
    rf_annual: float = 0.0,
) -> tuple[ReportSection, ...]:
    """Build one ``ReportSection`` per distinct year (entry / signal date).

    Bucketing rule:
    * EXECUTED trades → bucket by ``entry_date.year``.
    * CANCELLED trades → bucket by ``signal_date.year``.

    Sections are returned sorted ascending by year.
    """
    yearly_buckets: dict[int, list[TradeRecord]] = {}
    for rec in records:
        if rec.exit_reason in _CANCELLED_REASONS:
            year = rec.signal_date.year
        else:
            year = (rec.entry_date or rec.signal_date).year
        yearly_buckets.setdefault(year, []).append(rec)

    sections: list[ReportSection] = []
    for year in sorted(yearly_buckets.keys()):
        bucket = tuple(yearly_buckets[year])
        metrics = compute_performance_metrics(bucket, capital_eur, rf_annual=rf_annual)
        reaches = compute_phase_reach_rates(bucket)
        sections.append(ReportSection(
            name=str(year),
            metrics=metrics,
            phase_reaches=reaches,
            n_trades=len(bucket),
            period_start=date(year, 1, 1),
            period_end=date(year, 12, 31),
        ))
    return tuple(sections)


def build_regime_sections(
    records: tuple[TradeRecord, ...],
    regimes: pd.Series,
    capital_eur: float,
    *,
    rf_annual: float = 0.0,
) -> tuple[ReportSection, ...]:
    """Build one ``ReportSection`` per market regime (BULL/BEAR/UNKNOWN).

    Uses :func:`reporting.regimes.bucket_trades_by_regime` to assign
    each trade to a regime based on its ``entry_date`` (or
    ``signal_date`` for CANCELLED, REP-Q9 lock).

    Sections returned in fixed order: BULL, BEAR, UNKNOWN.
    """
    buckets = bucket_trades_by_regime(records, regimes)
    ordered: list[RegimeLabel] = ["BULL", "BEAR", "UNKNOWN"]

    sections: list[ReportSection] = []
    for label in ordered:
        bucket = buckets[label]
        metrics = compute_performance_metrics(bucket, capital_eur, rf_annual=rf_annual)
        reaches = compute_phase_reach_rates(bucket)
        sections.append(ReportSection(
            name=label,
            metrics=metrics,
            phase_reaches=reaches,
            n_trades=len(bucket),
            period_start=None,
            period_end=None,
        ))
    return tuple(sections)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _profit_factor(positive_sum: float, negative_sum: float) -> float:
    """Compute ``profit_factor = positive_sum / |negative_sum|``.

    Edge cases (#2 anti-monotonicity §4):
    * Both zero → ``nan`` (no signal at all).
    * positive_sum > 0, negative_sum == 0 → ``inf`` (no losses).
    * positive_sum == 0, negative_sum < 0 → 0.0.
    """
    if negative_sum == 0 and positive_sum == 0:
        return float("nan")
    if negative_sum == 0:
        return float("inf")
    return positive_sum / abs(negative_sum)


def _sharpe_annualized(monthly_returns: pd.Series, rf_annual: float) -> float:
    """Sharpe ratio annualised from monthly returns x sqrt(12).

    Returns ``nan`` if insufficient samples (< 2) or std == 0.
    """
    if len(monthly_returns) < 2:
        return float("nan")
    excess = monthly_returns - rf_annual / 12.0
    std = float(excess.std())
    if std == 0 or math.isnan(std):
        return float("nan")
    return float((excess.mean() / std) * math.sqrt(12.0))


__all__ = [
    "build_global_section",
    "build_regime_sections",
    "build_yearly_sections",
    "compute_performance_metrics",
    "compute_phase_reach_rates",
]
