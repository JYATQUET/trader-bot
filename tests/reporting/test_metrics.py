"""Unit tests for trader_bot.reporting.metrics.

Per brief §7.2 + DR1 / DR2 / DR4.
"""

from __future__ import annotations

import math
from datetime import date

import numpy as np
import pandas as pd
import pytest

from trader_bot.reporting.metrics import (
    _profit_factor,
    _sharpe_annualized,
    build_global_section,
    build_regime_sections,
    build_yearly_sections,
    compute_performance_metrics,
    compute_phase_reach_rates,
)
from trader_bot.strategy.types import ExitLeg, Phase, Regime, TradeRecord


def _make_executed(
    *,
    pnl_r: float = 0.0,
    pnl_eur: float = 0.0,
    max_phase: Phase = Phase.OPEN_RISK,
    final_regime: Regime | None = None,
    entry_date: date = date(2024, 1, 5),
    exit_date: date = date(2024, 1, 10),
    duration_days: int | None = 5,
    trade_id: str = "t",
) -> TradeRecord:
    return TradeRecord(
        trade_id=trade_id, ticker="AAPL",
        signal_date=date(2024, 1, 2),
        breakout_date=date(2024, 1, 2),
        entry_date=entry_date,
        exit_date=exit_date,
        duration_days=duration_days,
        duration_weeks=duration_days // 5 if duration_days else None,
        entry_price=100.0, stop_initial=95.0,
        r_initial=5.0, qty_initial=10,
        target_r1=105.0, target_r2=110.0,
        entry_max=102.0, pivot=100.0,
        exit_price_avg=100.0,
        exits=(ExitLeg(leg_date=exit_date, price=100.0, qty=10, reason="TARGET"),),
        pnl_r=pnl_r, pnl_dollars=pnl_eur, pnl_eur=pnl_eur, pnl_pct=pnl_eur/1000,
        max_phase_reached=max_phase,
        final_regime=final_regime, n_regime_changes=0,
        exit_reason="TARGET",
        splits_applied=(), event_ids=(),
        score_at_signal=80.0,
        risk_budget_eur=100.0, fx_rate_usd_per_eur=1.1,
    )


def _make_cancelled(
    *, signal_date: date = date(2024, 1, 2), trade_id: str = "c",
) -> TradeRecord:
    return TradeRecord(
        trade_id=trade_id, ticker="AAPL",
        signal_date=signal_date, breakout_date=signal_date,
        entry_date=None, exit_date=None,
        duration_days=None, duration_weeks=None,
        entry_price=None, stop_initial=None,
        r_initial=None, qty_initial=None,
        target_r1=None, target_r2=None,
        entry_max=102.0, pivot=100.0,
        exit_price_avg=None, exits=(),
        pnl_r=0.0, pnl_dollars=0.0, pnl_eur=0.0, pnl_pct=0.0,
        max_phase_reached=None,
        final_regime=None, n_regime_changes=0,
        exit_reason="CANCELLED_GAP",  # type: ignore[arg-type]
        splits_applied=(), event_ids=(),
        score_at_signal=80.0,
        risk_budget_eur=100.0, fx_rate_usd_per_eur=1.1,
    )


# ===========================================================================
# DR1 / DR2 edge cases
# ===========================================================================
class TestEdgeCases:
    def test_dr1_zero_executed_trades_returns_safe_metrics(self) -> None:
        """DR1: 0 executed (all cancelled) → safe NaN-free metrics."""
        records = (
            _make_cancelled(trade_id="c1"),
            _make_cancelled(trade_id="c2"),
        )
        m = compute_performance_metrics(records, capital_eur=10000.0)
        assert m.n_trades_executed == 0
        assert m.n_trades_cancelled == 2
        assert m.winrate == 0.0
        assert math.isnan(m.profit_factor)
        assert math.isnan(m.sharpe_annualized)
        assert m.max_drawdown_eur == 0.0
        assert m.max_drawdown_pct == 0.0
        assert m.max_drawdown_duration_days == 0

    def test_dr2_single_trade_sharpe_is_nan(self) -> None:
        """DR2: 1 trade → < 2 monthly samples → Sharpe NaN."""
        rec = _make_executed(pnl_r=1.0, pnl_eur=50.0)
        m = compute_performance_metrics((rec,), capital_eur=10000.0)
        assert m.n_trades_executed == 1
        assert math.isnan(m.sharpe_annualized)


# ===========================================================================
# compute_performance_metrics
# ===========================================================================
class TestComputePerformanceMetrics:
    def test_winrate_calculation_on_known_fixture(self) -> None:
        records = (
            _make_executed(pnl_r=1.0, pnl_eur=50.0, trade_id="w1"),
            _make_executed(pnl_r=2.0, pnl_eur=100.0, trade_id="w2"),
            _make_executed(pnl_r=-0.5, pnl_eur=-25.0, trade_id="l1"),
            _make_executed(pnl_r=-1.0, pnl_eur=-50.0, trade_id="l2"),
        )
        m = compute_performance_metrics(records, capital_eur=10000.0)
        assert m.n_wins == 2
        assert m.n_losses == 2
        assert m.winrate == 0.5

    def test_expectancy_r_and_eur_consistency(self) -> None:
        records = (
            _make_executed(pnl_r=2.0, pnl_eur=100.0, trade_id="t1"),
            _make_executed(pnl_r=-1.0, pnl_eur=-50.0, trade_id="t2"),
        )
        m = compute_performance_metrics(records, capital_eur=10000.0)
        assert m.expectancy_r == pytest.approx(0.5)
        assert m.expectancy_eur == pytest.approx(25.0)

    def test_profit_factor_mixed(self) -> None:
        records = (
            _make_executed(pnl_r=2.0, pnl_eur=100.0, trade_id="w1"),
            _make_executed(pnl_r=1.0, pnl_eur=50.0, trade_id="w2"),
            _make_executed(pnl_r=-1.0, pnl_eur=-50.0, trade_id="l1"),
        )
        m = compute_performance_metrics(records, capital_eur=10000.0)
        # positive_sum=3, negative_sum=-1, profit_factor=3.
        assert m.profit_factor == pytest.approx(3.0)

    def test_profit_factor_no_losses_returns_inf(self) -> None:
        records = (
            _make_executed(pnl_r=1.0, pnl_eur=50.0, trade_id="w1"),
            _make_executed(pnl_r=2.0, pnl_eur=100.0, trade_id="w2"),
        )
        m = compute_performance_metrics(records, capital_eur=10000.0)
        assert m.profit_factor == float("inf")

    def test_avg_largest_win_loss_r(self) -> None:
        records = (
            _make_executed(pnl_r=3.0, pnl_eur=150.0, trade_id="w1"),
            _make_executed(pnl_r=1.0, pnl_eur=50.0, trade_id="w2"),
            _make_executed(pnl_r=-2.0, pnl_eur=-100.0, trade_id="l1"),
        )
        m = compute_performance_metrics(records, capital_eur=10000.0)
        assert m.avg_win_r == pytest.approx(2.0)
        assert m.avg_loss_r == pytest.approx(-2.0)
        assert m.largest_win_r == 3.0
        assert m.largest_loss_r == -2.0

    def test_sharpe_with_rf_override(self) -> None:
        """REP-Q5: rf_annual kwarg override."""
        # Build a curve with multiple monthly closes via multiple records.
        records = tuple(
            _make_executed(
                pnl_r=0.5, pnl_eur=100.0,
                entry_date=date(2024, m, 5),
                exit_date=date(2024, m, 25),
                trade_id=f"t{m}",
            )
            for m in range(1, 13)
        )
        m1 = compute_performance_metrics(records, capital_eur=10000.0, rf_annual=0.0)
        m2 = compute_performance_metrics(records, capital_eur=10000.0, rf_annual=0.05)
        # Different Sharpe with different rf (assuming non-zero std).
        if not math.isnan(m1.sharpe_annualized) and not math.isnan(m2.sharpe_annualized):
            assert m1.sharpe_annualized != m2.sharpe_annualized

    def test_max_drawdown_propagates(self) -> None:
        records = (
            _make_executed(pnl_r=1.0, pnl_eur=200.0, trade_id="w1"),
            _make_executed(pnl_r=-2.0, pnl_eur=-400.0, trade_id="l1",
                            exit_date=date(2024, 2, 10)),
        )
        m = compute_performance_metrics(records, capital_eur=10000.0)
        assert m.max_drawdown_eur < 0  # drawdown present


# ===========================================================================
# compute_phase_reach_rates
# ===========================================================================
class TestPhaseReachRates:
    def test_with_mixed_phases(self) -> None:
        records = (
            _make_executed(max_phase=Phase.OPEN_RISK, trade_id="p0"),
            _make_executed(max_phase=Phase.OPEN_HALF_BE, trade_id="p1"),
            _make_executed(max_phase=Phase.OPEN_HALF_BE_PHYSICAL, trade_id="p2"),
            _make_executed(max_phase=Phase.OPEN_FREE, trade_id="p3"),
            _make_executed(
                max_phase=Phase.TRAILING, final_regime=Regime.STAIRS, trade_id="p4s",
            ),
            _make_executed(
                max_phase=Phase.TRAILING, final_regime=Regime.CLIMAX, trade_id="p4c",
            ),
        )
        rates = compute_phase_reach_rates(records)
        # 6 trades: 5 reached r1 (≥P1), 4 reached be_traversed (≥P2),
        # 3 reached r2 (≥P3), 2 reached p4 (≥P4).
        assert rates.pct_reached_r1 == pytest.approx(5/6)
        assert rates.pct_reached_be_traversed == pytest.approx(4/6)
        assert rates.pct_reached_r2 == pytest.approx(3/6)
        assert rates.pct_reached_p4 == pytest.approx(2/6)
        # Among 2 p4: 1 STAIRS, 1 CLIMAX, 0 HYPER.
        assert rates.pct_p4_stairs == 0.5
        assert rates.pct_p4_climax == 0.5
        assert rates.pct_p4_hyper == 0.0

    def test_no_executed_returns_zero_rates(self) -> None:
        records = (_make_cancelled(),)
        rates = compute_phase_reach_rates(records)
        assert rates.pct_reached_r1 == 0.0
        assert rates.pct_p4_stairs == 0.0

    def test_no_p4_trades_zero_regime_breakdown(self) -> None:
        records = (_make_executed(max_phase=Phase.OPEN_RISK),)
        rates = compute_phase_reach_rates(records)
        assert rates.pct_p4_stairs == 0.0
        assert rates.pct_p4_climax == 0.0
        assert rates.pct_p4_hyper == 0.0


# ===========================================================================
# ReportSection builders
# ===========================================================================
class TestBuildSections:
    def test_global_section_basic(self) -> None:
        records = (
            _make_executed(pnl_r=1.0, pnl_eur=50.0, trade_id="t1"),
            _make_cancelled(trade_id="c1"),
        )
        section = build_global_section(records, capital_eur=10000.0)
        assert section.name == "Global"
        assert section.n_trades == 2
        assert section.period_start is None
        assert section.period_end is None
        assert section.metrics.n_trades_executed == 1
        assert section.metrics.n_trades_cancelled == 1

    def test_yearly_sections_one_per_year(self) -> None:
        records = (
            _make_executed(
                entry_date=date(2023, 5, 1),
                exit_date=date(2023, 5, 10),
                trade_id="t2023",
            ),
            _make_executed(
                entry_date=date(2024, 5, 1),
                exit_date=date(2024, 5, 10),
                trade_id="t2024",
            ),
            _make_cancelled(signal_date=date(2024, 6, 1), trade_id="c2024"),
        )
        sections = build_yearly_sections(records, capital_eur=10000.0)
        assert len(sections) == 2
        assert sections[0].name == "2023"
        assert sections[1].name == "2024"
        # 2024 has 2 trades (1 executed + 1 cancelled).
        assert sections[1].n_trades == 2
        assert sections[0].period_start == date(2023, 1, 1)
        assert sections[0].period_end == date(2023, 12, 31)

    def test_regime_sections_three_buckets(self) -> None:
        records = (
            _make_executed(entry_date=date(2024, 1, 3), trade_id="bull1"),
            _make_executed(entry_date=date(2024, 1, 8), trade_id="bear1"),
        )
        idx = pd.date_range("2024-01-01", periods=10, freq="D")
        regimes = pd.Series(
            ["BULL"] * 5 + ["BEAR"] * 5, index=idx, dtype=object,
        )
        sections = build_regime_sections(records, regimes, capital_eur=10000.0)
        # Always 3 sections: BULL/BEAR/UNKNOWN.
        names = [s.name for s in sections]
        assert names == ["BULL", "BEAR", "UNKNOWN"]
        # BULL has 1 trade, BEAR has 1, UNKNOWN has 0.
        assert sections[0].n_trades == 1  # BULL
        assert sections[1].n_trades == 1  # BEAR
        assert sections[2].n_trades == 0  # UNKNOWN

    def test_dr4_bear_section_empty(self) -> None:
        """DR4: all trades in BULL → BEAR section has 0 trades."""
        records = (
            _make_executed(entry_date=date(2024, 1, 3), trade_id="b1"),
            _make_executed(entry_date=date(2024, 1, 4), trade_id="b2"),
        )
        idx = pd.date_range("2024-01-01", periods=10, freq="D")
        regimes = pd.Series(["BULL"] * 10, index=idx, dtype=object)
        sections = build_regime_sections(records, regimes, capital_eur=10000.0)
        bear_section = next(s for s in sections if s.name == "BEAR")
        assert bear_section.n_trades == 0


# ===========================================================================
# Helpers _profit_factor + _sharpe_annualized
# ===========================================================================
class TestProfitFactorHelper:
    def test_both_zero_returns_nan(self) -> None:
        assert math.isnan(_profit_factor(0.0, 0.0))

    def test_no_losses_returns_inf(self) -> None:
        assert _profit_factor(5.0, 0.0) == float("inf")

    def test_all_losses_returns_zero(self) -> None:
        assert _profit_factor(0.0, -5.0) == 0.0

    def test_mixed_returns_ratio(self) -> None:
        assert _profit_factor(6.0, -3.0) == pytest.approx(2.0)


class TestSharpeHelper:
    def test_insufficient_samples_returns_nan(self) -> None:
        s = pd.Series([0.01])
        assert math.isnan(_sharpe_annualized(s, rf_annual=0.0))

    def test_zero_std_returns_nan(self) -> None:
        s = pd.Series([0.01, 0.01, 0.01])
        assert math.isnan(_sharpe_annualized(s, rf_annual=0.0))

    def test_nan_std_returns_nan(self) -> None:
        s = pd.Series([np.nan, np.nan, np.nan])
        assert math.isnan(_sharpe_annualized(s, rf_annual=0.0))

    def test_known_fixture_value(self) -> None:
        # 12 months of returns = 0.01, 0.02, ..., 0.12 (mean ~0.065, std ~0.036).
        s = pd.Series([0.01 * i for i in range(1, 13)])
        sharpe = _sharpe_annualized(s, rf_annual=0.0)
        # sharpe = (0.065 / std) * sqrt(12); approximate positive.
        assert sharpe > 0
