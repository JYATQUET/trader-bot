"""Reporting layer — Phase 3b module 13.

Pure-compute analytics on top of a ``BacktestResult``:

* :mod:`metrics` — ``PerformanceMetrics`` + ``PhaseReachRates`` +
  ``ReportSection`` builders.
* :mod:`regimes` — market regime (BULL / BEAR / UNKNOWN) detection
  from SPY history and trade bucketing.
* :mod:`equity_curve` — realized equity curve + max drawdown +
  monthly returns.

Per ``docs/briefs/brief_reporting_metrics_v1_0.md`` (Round 2 verdict
**READY**, GO Round 3 commit ``091fbab``). Modules individuels (REP-Q1
lock): la fonction wrapper ``generate_report(...)`` arrive avec
module 14.
"""

from __future__ import annotations
