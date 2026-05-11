"""Reporting-layer types — Phase 3b module 13.

Per ``brief_reporting_metrics_v1_0.md`` REP-Q2 lock: 4 dataclasses
groupées ici (cohérent pattern ``backtest/types.py`` 5 dataclasses).

All dataclasses are ``@dataclass(frozen=True, slots=True)`` standard
(REP-Q4 confirmation, pas de Pydantic — cohérent ``BacktestMetadata`` /
``BacktestResult`` / ``SerializeReport``).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Literal

# ``RegimeLabel`` désigne les **régimes de marché** (BULL/BEAR/UNKNOWN
# via SPY ≷ SMA200). À NE PAS confondre avec ``strategy.types.Regime``
# (STAIRS/CLIMAX/HYPER_CLIMAX) qui désigne les **régimes de trade**
# Phase P4 (state machine module 4). Les deux concepts sont sémantiquement
# distincts mais peuvent coexister dans un même rapport.
RegimeLabel = Literal["BULL", "BEAR", "UNKNOWN"]


@dataclass(frozen=True, slots=True)
class PerformanceMetrics:
    """Standard performance metrics computed from a tuple of TradeRecord.

    Per design v1.0 §2 (locked mai 2026).

    Attributes:
        n_trades_executed: Count of records with ``exit_reason`` other
            than ``CANCELLED_*``.
        n_trades_cancelled: Count of CANCELLED records.
        n_wins: Count of executed trades with ``pnl_r > 0``.
        n_losses: Count with ``pnl_r < 0``.
        n_breakeven: Count with ``pnl_r == 0`` exactly.
        winrate: ``n_wins / n_trades_executed`` (0.0 if no executed).
        expectancy_r: Mean ``pnl_r`` across executed trades.
        expectancy_eur: Mean ``pnl_eur`` across executed trades.
        profit_factor: ``sum(positive_pnl_r) / |sum(negative_pnl_r)|``,
            ``inf`` if no losses with positive sum, ``nan`` if both 0.
        avg_win_r: Mean ``pnl_r`` of winning trades (``nan`` if none).
        avg_loss_r: Mean ``pnl_r`` of losing trades (``nan`` if none).
        largest_win_r: Max ``pnl_r`` across executed trades.
        largest_loss_r: Min ``pnl_r`` across executed trades.
        sharpe_annualized: Sharpe ratio from monthly returns x sqrt(12).
            ``nan`` if insufficient samples (< 2 distinct months) or
            ``std == 0``.
        max_drawdown_eur: Min of (equity - running_max) in EUR.
        max_drawdown_pct: Same ratio in percent.
        max_drawdown_duration_days: Days between last high pre-DD and
            next high that exceeds it; or ``(end - dernier_high).days``
            if never recovered by end of series (REP-Q8 lock).
        avg_duration_days: Mean of executed trades' ``duration_days``
            (excluding ``None``).
        median_duration_days: Median of the same.
    """

    n_trades_executed: int
    n_trades_cancelled: int
    n_wins: int
    n_losses: int
    n_breakeven: int
    winrate: float
    expectancy_r: float
    expectancy_eur: float
    profit_factor: float
    avg_win_r: float
    avg_loss_r: float
    largest_win_r: float
    largest_loss_r: float
    sharpe_annualized: float
    max_drawdown_eur: float
    max_drawdown_pct: float
    max_drawdown_duration_days: int
    avg_duration_days: float
    median_duration_days: float


@dataclass(frozen=True, slots=True)
class PhaseReachRates:
    """Percentages of executed trades that reached each phase.

    Per design v1.0 §2.6. Mapping ``Phase`` ↔ event (cohérent
    ``trade_log._PHASE_TRANSITIONS`` audit N+3 DEC-002):

    * ``pct_reached_r1``: max_phase >= ``Phase.OPEN_HALF_BE`` (P1, R1_HIT).
    * ``pct_reached_be_traversed``: max_phase >= ``Phase.OPEN_HALF_BE_PHYSICAL``
      (P2, BE_TRAVERSED).
    * ``pct_reached_r2``: max_phase >= ``Phase.OPEN_FREE`` (P3, R2_HIT).
    * ``pct_reached_p4``: max_phase >= ``Phase.TRAILING`` (P4, REGIME_ENTERED).
    * ``pct_p4_stairs/climax/hyper``: among reached_p4, final_regime breakdown.

    All values in [0.0, 1.0] (fractions, not percentages). Multiply by
    100 at display time.
    """

    pct_reached_r1: float
    pct_reached_be_traversed: float
    pct_reached_r2: float
    pct_reached_p4: float
    pct_p4_stairs: float
    pct_p4_climax: float
    pct_p4_hyper: float


@dataclass(frozen=True, slots=True)
class ReportSection:
    """One section of a report (Global / Year / Regime).

    Per design v1.0 §3.1. ``period_start`` / ``period_end`` are ``None``
    for the "Global" section (no annual bounds — covers the entire
    backtest window).
    """

    name: str
    metrics: PerformanceMetrics
    phase_reaches: PhaseReachRates
    n_trades: int
    period_start: date | None
    period_end: date | None


@dataclass(frozen=True, slots=True)
class EquityCurve:
    """Time series of cumulative realized equity in EUR.

    Per design v1.0 §2.5 — realized equity only (on exits, MTM not
    included Phase 3). Daily resample with forward-fill (REP-Q6 lock).
    """

    dates: tuple[date, ...]
    capital_eur: tuple[float, ...]
    drawdown_pct: tuple[float, ...]


__all__ = [
    "EquityCurve",
    "PerformanceMetrics",
    "PhaseReachRates",
    "RegimeLabel",
    "ReportSection",
]
