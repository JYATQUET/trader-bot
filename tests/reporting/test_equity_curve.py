"""Unit tests for trader_bot.reporting.equity_curve.

Per brief §7.2 + DR5 / DR8.
"""

from __future__ import annotations

from datetime import date

import pytest

from trader_bot.reporting.equity_curve import (
    build_equity_curve,
    compute_max_drawdown,
    compute_monthly_returns,
)
from trader_bot.reporting.types import EquityCurve
from trader_bot.strategy.types import ExitLeg, Phase, TradeRecord


def _make_executed_record(
    *,
    exit_date: date,
    pnl_eur: float,
    pnl_r: float = 0.0,
    trade_id: str = "t",
) -> TradeRecord:
    return TradeRecord(
        trade_id=trade_id, ticker="AAPL",
        signal_date=date(2024, 1, 1),
        breakout_date=date(2024, 1, 1),
        entry_date=date(2024, 1, 2),
        exit_date=exit_date,
        duration_days=1, duration_weeks=0,
        entry_price=100.0, stop_initial=95.0,
        r_initial=5.0, qty_initial=10,
        target_r1=105.0, target_r2=110.0,
        entry_max=102.0, pivot=100.0,
        exit_price_avg=100.0,
        exits=(ExitLeg(leg_date=exit_date, price=100.0, qty=10, reason="TARGET"),),
        pnl_r=pnl_r, pnl_dollars=pnl_eur, pnl_eur=pnl_eur, pnl_pct=pnl_eur/1000,
        max_phase_reached=Phase.OPEN_FREE,
        final_regime=None, n_regime_changes=0,
        exit_reason="TARGET",
        splits_applied=(),
        event_ids=(), score_at_signal=80.0,
        risk_budget_eur=100.0, fx_rate_usd_per_eur=1.1,
    )


def _make_cancelled_record(
    *, signal_date: date, reason: str = "CANCELLED_GAP",
) -> TradeRecord:
    return TradeRecord(
        trade_id="c", ticker="AAPL",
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
        exit_reason=reason,  # type: ignore[arg-type]
        splits_applied=(),
        event_ids=(), score_at_signal=80.0,
        risk_budget_eur=100.0, fx_rate_usd_per_eur=1.1,
    )


class TestBuildEquityCurve:
    def test_starts_at_initial_capital(self) -> None:
        rec = _make_executed_record(exit_date=date(2024, 1, 5), pnl_eur=50.0)
        ec = build_equity_curve((rec,), initial_capital_eur=10000.0)
        assert ec.capital_eur[0] == 10000.0 + 50.0  # 1-day curve at exit
        assert isinstance(ec, EquityCurve)

    def test_cumulates_pnl_eur_chronologically(self) -> None:
        recs = (
            _make_executed_record(exit_date=date(2024, 1, 5), pnl_eur=100.0, trade_id="t1"),
            _make_executed_record(exit_date=date(2024, 1, 10), pnl_eur=-30.0, trade_id="t2"),
            _make_executed_record(exit_date=date(2024, 1, 15), pnl_eur=50.0, trade_id="t3"),
        )
        ec = build_equity_curve(recs, initial_capital_eur=10000.0)
        # Final capital after all exits = 10000 + 100 - 30 + 50 = 10120.
        assert ec.capital_eur[-1] == pytest.approx(10120.0)
        # Capital at t1 exit (first day) = 10100.
        assert ec.capital_eur[0] == pytest.approx(10100.0)

    def test_excludes_cancelled_trades(self) -> None:
        recs = (
            _make_executed_record(exit_date=date(2024, 1, 5), pnl_eur=100.0),
            _make_cancelled_record(signal_date=date(2024, 1, 8)),  # ignored
        )
        ec = build_equity_curve(recs, initial_capital_eur=10000.0)
        assert ec.capital_eur[-1] == pytest.approx(10100.0)

    def test_empty_records_returns_anchor_curve(self) -> None:
        ec = build_equity_curve(
            (), initial_capital_eur=10000.0, start_date=date(2024, 1, 1),
        )
        assert len(ec.dates) == 1
        assert ec.capital_eur == (10000.0,)
        assert ec.drawdown_pct == (0.0,)

    def test_all_cancelled_returns_anchor_curve(self) -> None:
        recs = (
            _make_cancelled_record(signal_date=date(2024, 1, 5)),
            _make_cancelled_record(signal_date=date(2024, 1, 8)),
        )
        ec = build_equity_curve(
            recs, initial_capital_eur=10000.0, start_date=date(2024, 1, 1),
        )
        assert ec.capital_eur == (10000.0,)

    def test_daily_resample_fills_between_exits(self) -> None:
        """REP-Q6 lock: daily resample with forward-fill between exits."""
        recs = (
            _make_executed_record(exit_date=date(2024, 1, 5), pnl_eur=100.0, trade_id="t1"),
            _make_executed_record(exit_date=date(2024, 1, 15), pnl_eur=50.0, trade_id="t2"),
        )
        ec = build_equity_curve(recs, initial_capital_eur=10000.0)
        # Days between t1 and t2 should all be at 10100.
        ts_jan_10 = ec.dates.index(date(2024, 1, 10))
        assert ec.capital_eur[ts_jan_10] == pytest.approx(10100.0)


class TestComputeMaxDrawdown:
    def test_no_drawdown_returns_zero(self) -> None:
        # Monotonically increasing curve.
        ec = EquityCurve(
            dates=(date(2024, 1, 1), date(2024, 1, 2), date(2024, 1, 3)),
            capital_eur=(10000.0, 10100.0, 10200.0),
            drawdown_pct=(0.0, 0.0, 0.0),
        )
        dd_eur, dd_pct, dd_days = compute_max_drawdown(ec)
        assert dd_eur == 0.0
        assert dd_pct == 0.0
        assert dd_days == 0

    def test_simple_drawdown_recovery(self) -> None:
        # Peak 10100 → trough 9900 (DD = -200, -1.98%) → recovery 10100.
        dates = (date(2024, 1, 1), date(2024, 1, 2), date(2024, 1, 3), date(2024, 1, 4))
        capital = (10000.0, 10100.0, 9900.0, 10200.0)
        running = [10000.0, 10100.0, 10100.0, 10200.0]
        dd_pct = tuple(
            (c - r) / r * 100 for c, r in zip(capital, running, strict=True)
        )
        ec = EquityCurve(dates=dates, capital_eur=capital, drawdown_pct=dd_pct)
        dd_eur, dd_pct_val, dd_days = compute_max_drawdown(ec)
        assert dd_eur == pytest.approx(-200.0)
        assert dd_pct_val < 0  # negative percentage
        # Pre-DD high was Jan 2, recovery was Jan 4 ⇒ 2 days.
        assert dd_days == 2

    def test_unrecovered_drawdown_uses_end_date_duration(self) -> None:
        """REP-Q8 lock: unrecovered DD duration = end - last_high_pre_DD."""
        dates = (date(2024, 1, 1), date(2024, 1, 2), date(2024, 1, 10))
        capital = (10000.0, 10500.0, 9800.0)  # never recovers from peak 10500
        running = (10000.0, 10500.0, 10500.0)
        dd_pct = tuple(
            (c - r) / r * 100 for c, r in zip(capital, running, strict=True)
        )
        ec = EquityCurve(dates=dates, capital_eur=capital, drawdown_pct=dd_pct)
        dd_eur, _, dd_days = compute_max_drawdown(ec)
        assert dd_eur == pytest.approx(-700.0)
        # duration = (Jan 10 - Jan 2) = 8 days
        assert dd_days == 8

    def test_empty_curve_returns_zero(self) -> None:
        ec = EquityCurve(dates=(), capital_eur=(), drawdown_pct=())
        dd_eur, dd_pct, dd_days = compute_max_drawdown(ec)
        assert (dd_eur, dd_pct, dd_days) == (0.0, 0.0, 0)


class TestDR8EquityBelowZero:
    def test_equity_below_zero_propagates_to_drawdown_pct(self) -> None:
        """DR8: equity descending to/below 0 (theoretical bankruptcy).
        drawdown_pct should reflect a large negative percentage."""
        recs = (
            _make_executed_record(exit_date=date(2024, 1, 2), pnl_eur=-5000.0, trade_id="t1"),
            _make_executed_record(exit_date=date(2024, 1, 3), pnl_eur=-4500.0, trade_id="t2"),
        )
        # Start curve on Jan 1 so initial_capital_eur=10000 is the peak,
        # not the post-first-exit 5000.
        ec = build_equity_curve(
            recs, initial_capital_eur=10000.0, start_date=date(2024, 1, 1),
        )
        dd_eur, dd_pct, _ = compute_max_drawdown(ec)
        # Max DD eur = 500 - 10000 = -9500.
        assert dd_eur == pytest.approx(-9500.0)
        assert dd_pct < -90  # ~95% drawdown


class TestComputeMonthlyReturns:
    def test_returns_empty_for_short_curve(self) -> None:
        ec = EquityCurve(
            dates=(date(2024, 1, 1),),
            capital_eur=(10000.0,),
            drawdown_pct=(0.0,),
        )
        s = compute_monthly_returns(ec, capital_reference_eur=10000.0)
        assert s.empty

    def test_returns_empty_for_zero_capital_reference(self) -> None:
        ec = EquityCurve(
            dates=(date(2024, 1, 1), date(2024, 1, 31)),
            capital_eur=(10000.0, 10100.0),
            drawdown_pct=(0.0, 0.0),
        )
        s = compute_monthly_returns(ec, capital_reference_eur=0.0)
        assert s.empty

    def test_uses_capital_reference_not_mark_to_market(self) -> None:
        """REP-Q7 lock: monthly_pnl / capital_reference fixe."""
        recs = (
            _make_executed_record(exit_date=date(2024, 1, 15), pnl_eur=200.0),
            _make_executed_record(
                exit_date=date(2024, 2, 15), pnl_eur=100.0, trade_id="t2",
            ),
        )
        # Start curve on Jan 1 so daily.iloc[0] = initial_capital = 10000
        # (anchors monthly_pnl.iloc[0] = 200 = month-end - initial).
        ec = build_equity_curve(
            recs, initial_capital_eur=10000.0, start_date=date(2024, 1, 1),
        )
        s = compute_monthly_returns(ec, capital_reference_eur=10000.0)
        # Jan return = +200/10000 = 0.02.
        jan_value = s.iloc[0]
        assert jan_value == pytest.approx(0.02, rel=1e-3)
