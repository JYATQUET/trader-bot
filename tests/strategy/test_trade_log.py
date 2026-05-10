# ruff: noqa: E501
"""Tests for ``strategy.trade_log`` (Phase 3b module 8).

Plan covers the 32 cases from ``docs/briefs/brief_trade_log.md`` v1.0
§6.2 + 5 extra cases per the v1.1 amendments (Round 4 arbitrages):

* Test 33 — ``len(events) != len(event_dates)`` raises ``ValueError``.
* Test 34 — modules 4-5 events (sans ``ticker`` / ``ohlcv_date`` dans
  payload) sont enrichis correctement via ``event_dates`` injecté.
* Test 35 — ``REGIME_ENTERED.payload["regime"]`` lu correctement.
* Test 36 — ``REGIME_CHANGED.payload["to"]`` lu correctement +
  ``n_regime_changes``.
* Test 37 — ``_enrich_event`` ne lit jamais ``payload["ticker"]`` ni
  ``payload["ohlcv_date"]`` (vérifié via grep source + payload dépouillé
  qui réussit).

Note: file-level ``E501`` ignore — the readable horizontal layout of
factory invocations (``make_exit_pair(qty=..., price=..., reason=...,
leg_date=date(...))`` etc.) reads more cleanly on one line than wrapped.
"""

from __future__ import annotations

import inspect
import json
import math
from dataclasses import FrozenInstanceError
from datetime import date
from typing import Any

import pytest

from trader_bot.strategy import trade_log
from trader_bot.strategy.trade_log import (
    _PHASE_RANK,
    _enrich_event,
    _scalar_to_json,
    build_trade_record,
    serialize_event_jsonl,
    serialize_record_jsonl,
)
from trader_bot.strategy.types import (
    BuildResult,
    ExitAction,
    ExitLeg,
    PendingOrder,
    Phase,
    Regime,
    SplitEvent,
    StateMachineEvent,
    TradeContext,
    TradeState,
)


# ---------------------------------------------------------------------------
# Factories
# ---------------------------------------------------------------------------
def make_pending_order(
    *,
    ticker: str = "AAPL",
    signal_date: date = date(2026, 5, 1),
    breakout_date: date | None = None,
    pivot: float = 100.0,
    stop_initial: float = 95.0,
    entry_max: float = 102.0,
    score: float = 75.0,
    risk_budget_eur: float = 1_000.0,
    fx_rate_usd_per_eur: float = 1.0,
) -> PendingOrder:
    return PendingOrder(
        ticker=ticker,
        signal_date=signal_date,
        breakout_date=breakout_date or signal_date,
        pivot=pivot,
        stop_initial=stop_initial,
        entry_max=entry_max,
        score=score,
        risk_budget_eur=risk_budget_eur,
        fx_rate_usd_per_eur=fx_rate_usd_per_eur,
    )


def make_trade_context(
    *,
    ticker: str = "AAPL",
    entry_date: date = date(2026, 5, 4),
    entry_price: float = 100.0,
    stop_initial: float = 90.0,
    qty_initial: int = 10,
) -> TradeContext:
    r_initial = entry_price - stop_initial
    return TradeContext(
        ticker=ticker,
        entry_date=entry_date,
        entry_price=entry_price,
        stop_initial=stop_initial,
        r_initial=r_initial,
        qty_initial=qty_initial,
        target_r1=entry_price + r_initial,
        target_r2=entry_price + 2.0 * r_initial,
    )


def make_trade_state(
    *,
    phase: Phase = Phase.CLOSED,
    qty: int = 0,
    mental_stop: float | None = None,
    physical_stop: float | None = None,
) -> TradeState:
    return TradeState(
        phase=phase,
        qty=qty,
        mental_stop=mental_stop,
        physical_stop=physical_stop,
    )


def make_event(event_type: str, payload: dict[str, Any] | None = None) -> StateMachineEvent:
    return StateMachineEvent(event_type=event_type, payload=payload or {})


def make_exit_pair(
    *,
    qty: int,
    price: float,
    reason: str,
    leg_date: date,
) -> tuple[ExitAction, date]:
    return (ExitAction(qty=qty, execution_price=price, reason=reason), leg_date)


TRADE_ID = "00000000-0000-4000-8000-000000000001"  # uuid4-shaped


# ---------------------------------------------------------------------------
# D1-D5 — CANCELLED records (5 motifs)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "reason",
    [
        "CANCELLED_GAP",
        "CANCELLED_INVALID_ENTRY_MAX",
        "CANCELLED_NO_DATA",
        "CANCELLED_INVALID_R",
        "CANCELLED_QTY_ZERO",
    ],
)
def test_d1_to_d5_cancelled_records(reason: str) -> None:
    """Tests 1-5: CANCELLED for each of the 5 motifs."""
    order = make_pending_order(entry_max=float("nan") if reason == "CANCELLED_INVALID_ENTRY_MAX" else 102.0)
    evt = make_event(
        "ORDER_CANCELLED",
        payload={"ohlcv_date": date(2026, 5, 4), "ticker": "AAPL", "reason": reason},
    )

    result = build_trade_record(
        order=order,
        ctx=None,
        final_state=None,
        events=(evt,),
        event_dates=(date(2026, 5, 4),),
        exit_actions=(),
        trade_id=TRADE_ID,
        cancellation_reason=reason,  # type: ignore[arg-type]
    )

    rec = result.record
    assert rec.exit_reason == reason
    assert rec.exits == ()
    assert rec.pnl_r == 0.0 and rec.pnl_dollars == 0.0
    assert rec.pnl_eur == 0.0 and rec.pnl_pct == 0.0
    assert rec.entry_date is None and rec.exit_date is None
    assert rec.entry_price is None and rec.r_initial is None
    assert rec.qty_initial is None
    assert rec.max_phase_reached is None
    assert rec.final_regime is None and rec.n_regime_changes == 0
    assert rec.splits_applied == ()
    # Pre-execution levels still known.
    assert rec.pivot == 100.0
    if reason == "CANCELLED_INVALID_ENTRY_MAX":
        assert math.isnan(rec.entry_max)
    else:
        assert rec.entry_max == 102.0
    # Identity & 1-for-1 events.
    assert len(rec.event_ids) == 1
    assert len(result.events) == 1
    assert result.events[0].event_id == rec.event_ids[0]


# ---------------------------------------------------------------------------
# D6 — STOP_PHYSICAL en P0
# ---------------------------------------------------------------------------
def test_d6_stop_physical_in_p0() -> None:
    order = make_pending_order()
    ctx = make_trade_context(entry_price=100.0, stop_initial=90.0, qty_initial=10)
    state = make_trade_state(phase=Phase.CLOSED)
    events = (
        make_event("ORDER_EXECUTED", payload={"ohlcv_date": ctx.entry_date, "ticker": "AAPL"}),
        make_event("STOP_PHYSICAL_PLACED", payload={"placed_at": 88.5}),
        make_event("EXIT_STOP_PHYSICAL", payload={"stop_level": 88.5, "low": 88.0}),
    )
    event_dates = (ctx.entry_date, date(2026, 5, 6), date(2026, 5, 6))
    exits = (make_exit_pair(qty=10, price=88.5, reason="STOP_PHYSICAL", leg_date=date(2026, 5, 6)),)

    result = build_trade_record(
        order=order, ctx=ctx, final_state=state,
        events=events, event_dates=event_dates,
        exit_actions=exits, trade_id=TRADE_ID,
    )
    rec = result.record
    assert rec.exit_reason == "STOP_PHYSICAL"
    assert len(rec.exits) == 1
    assert rec.exits[0].price == 88.5 and rec.exits[0].qty == 10
    assert rec.max_phase_reached == Phase.OPEN_RISK
    assert rec.pnl_r == pytest.approx(-1.15)  # (88.5 - 100) * 10 / (10 * 10) = -1.15


# ---------------------------------------------------------------------------
# D7 — R1 puis stop physique BE en P2
# ---------------------------------------------------------------------------
def test_d7_r1_then_be_stop_in_p2() -> None:
    order = make_pending_order()
    ctx = make_trade_context(entry_price=100.0, stop_initial=90.0, qty_initial=10)
    events = (
        make_event("ORDER_EXECUTED", payload={"ohlcv_date": ctx.entry_date, "ticker": "AAPL"}),
        make_event("R1_HIT", payload={"price": 110.0, "reason": "TARGET"}),
        make_event("BE_TRAVERSED", payload={"low": 99.0, "be_level": 100.0}),
        make_event("STOP_PHYSICAL_PLACED", payload={"placed_at": 96.5}),
        make_event("EXIT_STOP_PHYSICAL", payload={"stop_level": 96.5, "low": 96.0}),
    )
    event_dates = (ctx.entry_date, date(2026, 5, 6), date(2026, 5, 8),
                   date(2026, 5, 8), date(2026, 5, 12))
    exits = (
        make_exit_pair(qty=5, price=110.0, reason="TARGET", leg_date=date(2026, 5, 6)),
        make_exit_pair(qty=5, price=96.5, reason="STOP_PHYSICAL", leg_date=date(2026, 5, 12)),
    )

    rec = build_trade_record(
        order=order, ctx=ctx, final_state=make_trade_state(phase=Phase.CLOSED),
        events=events, event_dates=event_dates,
        exit_actions=exits, trade_id=TRADE_ID,
    ).record
    assert rec.max_phase_reached == Phase.OPEN_HALF_BE_PHYSICAL
    assert len(rec.exits) == 2
    assert rec.exit_reason == "STOP_PHYSICAL"
    # pnl_dollars = (110-100)*5 + (96.5-100)*5 = 50 - 17.5 = 32.5
    assert rec.pnl_dollars == pytest.approx(32.5)
    assert rec.pnl_r == pytest.approx(0.325)


# ---------------------------------------------------------------------------
# D8 — Trade complet jusqu'à TRAILING (STAIRS)
# ---------------------------------------------------------------------------
def test_d8_complete_trade_to_trailing() -> None:
    order = make_pending_order()
    ctx = make_trade_context()
    events = (
        make_event("ORDER_EXECUTED", payload={"ohlcv_date": ctx.entry_date, "ticker": "AAPL"}),
        make_event("R1_HIT", payload={"price": 110.0, "reason": "TARGET"}),
        make_event("R2_HIT", payload={"price": 120.0, "reason": "TARGET"}),
        make_event("REGIME_ENTERED", payload={"regime": "STAIRS", "mental_stop": 95.0}),
        make_event("EXIT_STOP_PHYSICAL", payload={"stop_level": 105.0, "low": 104.0}),
    )
    event_dates = (ctx.entry_date, date(2026, 5, 6), date(2026, 5, 8),
                   date(2026, 5, 15), date(2026, 6, 5))
    exits = (
        make_exit_pair(qty=5, price=110.0, reason="TARGET", leg_date=date(2026, 5, 6)),
        make_exit_pair(qty=5, price=105.0, reason="STOP_PHYSICAL", leg_date=date(2026, 6, 5)),
    )
    rec = build_trade_record(
        order=order, ctx=ctx, final_state=make_trade_state(phase=Phase.CLOSED),
        events=events, event_dates=event_dates,
        exit_actions=exits, trade_id=TRADE_ID,
    ).record
    assert rec.max_phase_reached == Phase.TRAILING
    assert rec.final_regime == Regime.STAIRS
    assert rec.n_regime_changes == 0
    assert rec.exit_reason == "STOP_PHYSICAL"


# ---------------------------------------------------------------------------
# D9, D10 — Gap-down P1 / Gap-up P3
# ---------------------------------------------------------------------------
def test_d9_gap_down_p1() -> None:
    order = make_pending_order()
    ctx = make_trade_context()
    events = (
        make_event("ORDER_EXECUTED", payload={"ohlcv_date": ctx.entry_date, "ticker": "AAPL"}),
        make_event("R1_HIT", payload={"price": 110.0, "reason": "TARGET"}),
    )
    event_dates = (ctx.entry_date, date(2026, 5, 6))
    exits = (
        make_exit_pair(qty=5, price=110.0, reason="TARGET", leg_date=date(2026, 5, 6)),
        make_exit_pair(qty=5, price=85.0, reason="GAP_DOWN", leg_date=date(2026, 5, 7)),
    )
    rec = build_trade_record(
        order=order, ctx=ctx, final_state=make_trade_state(phase=Phase.CLOSED),
        events=events, event_dates=event_dates,
        exit_actions=exits, trade_id=TRADE_ID,
    ).record
    assert rec.exit_reason == "GAP_DOWN"
    assert rec.duration_days == 3  # 5/4 → 5/7


def test_d10_gap_up_p3() -> None:
    order = make_pending_order()
    ctx = make_trade_context()
    events = (
        make_event("ORDER_EXECUTED", payload={"ohlcv_date": ctx.entry_date, "ticker": "AAPL"}),
        make_event("R1_HIT", payload={"price": 110.0, "reason": "TARGET"}),
        make_event("R2_HIT", payload={"price": 120.0, "reason": "TARGET"}),
    )
    event_dates = (ctx.entry_date, date(2026, 5, 6), date(2026, 5, 8))
    exits = (
        make_exit_pair(qty=5, price=110.0, reason="TARGET", leg_date=date(2026, 5, 6)),
        make_exit_pair(qty=5, price=130.0, reason="GAP_UP", leg_date=date(2026, 5, 12)),
    )
    rec = build_trade_record(
        order=order, ctx=ctx, final_state=make_trade_state(phase=Phase.CLOSED),
        events=events, event_dates=event_dates,
        exit_actions=exits, trade_id=TRADE_ID,
    ).record
    assert rec.exit_reason == "GAP_UP"
    assert rec.max_phase_reached == Phase.OPEN_FREE


# ---------------------------------------------------------------------------
# D11 — DORMANT exit en P3
# ---------------------------------------------------------------------------
def test_d11_dormant_p3() -> None:
    order = make_pending_order()
    ctx = make_trade_context(entry_date=date(2026, 1, 5))
    events = (
        make_event("ORDER_EXECUTED", payload={"ohlcv_date": ctx.entry_date, "ticker": "AAPL"}),
        make_event("R1_HIT", payload={"price": 110.0, "reason": "TARGET"}),
        make_event("R2_HIT", payload={"price": 120.0, "reason": "TARGET"}),
        make_event("REGIME_ENTERED", payload={"regime": "STAIRS", "mental_stop": 100.0}),
        make_event("EXIT_DORMANT", payload={"close": 115.0, "regime": "STAIRS"}),
    )
    event_dates = (ctx.entry_date, date(2026, 1, 7), date(2026, 1, 9),
                   date(2026, 1, 30), date(2026, 4, 3))
    exits = (
        make_exit_pair(qty=5, price=110.0, reason="TARGET", leg_date=date(2026, 1, 7)),
        make_exit_pair(qty=5, price=115.0, reason="DORMANT", leg_date=date(2026, 4, 3)),
    )
    rec = build_trade_record(
        order=order, ctx=ctx, final_state=make_trade_state(phase=Phase.CLOSED),
        events=events, event_dates=event_dates,
        exit_actions=exits, trade_id=TRADE_ID,
    ).record
    assert rec.exit_reason == "DORMANT"
    assert rec.duration_weeks is not None and rec.duration_weeks >= 12


# ---------------------------------------------------------------------------
# D12, D13 — Forced earnings / delisted
# ---------------------------------------------------------------------------
def test_d12_forced_earnings() -> None:
    order = make_pending_order()
    ctx = make_trade_context()
    events = (
        make_event("ORDER_EXECUTED", payload={"ohlcv_date": ctx.entry_date, "ticker": "AAPL"}),
        make_event(
            "FORCED_EXIT_EARNINGS",
            payload={
                "ohlcv_date": date(2026, 5, 6), "ticker": "AAPL",
                "exit_price": 105.0, "qty_exited": 10,
                "phase_at_exit": "OPEN_RISK", "eve_reason": "detected",
                "earnings_date": date(2026, 5, 7), "stale_status": None,
            },
        ),
    )
    event_dates = (ctx.entry_date, date(2026, 5, 6))
    exits = (make_exit_pair(qty=10, price=105.0, reason="FORCED_EARNINGS", leg_date=date(2026, 5, 6)),)

    rec = build_trade_record(
        order=order, ctx=ctx, final_state=make_trade_state(phase=Phase.CLOSED),
        events=events, event_dates=event_dates,
        exit_actions=exits, trade_id=TRADE_ID,
    ).record
    assert rec.exit_reason == "FORCED_EARNINGS"


def test_d13_forced_delisted() -> None:
    order = make_pending_order()
    ctx = make_trade_context()
    events = (
        make_event("ORDER_EXECUTED", payload={"ohlcv_date": ctx.entry_date, "ticker": "AAPL"}),
        make_event(
            "FORCED_EXIT_DELISTED",
            payload={"ohlcv_date": date(2026, 5, 15), "ticker": "AAPL",
                     "exit_price": 87.0, "qty_exited": 10},
        ),
    )
    event_dates = (ctx.entry_date, date(2026, 5, 15))
    exits = (make_exit_pair(qty=10, price=87.0, reason="FORCED_DELISTED", leg_date=date(2026, 5, 15)),)

    rec = build_trade_record(
        order=order, ctx=ctx, final_state=make_trade_state(phase=Phase.CLOSED),
        events=events, event_dates=event_dates,
        exit_actions=exits, trade_id=TRADE_ID,
    ).record
    assert rec.exit_reason == "FORCED_DELISTED"
    assert rec.exits[0].price == 87.0


# ---------------------------------------------------------------------------
# D14 — END_OF_BACKTEST
# ---------------------------------------------------------------------------
def test_d14_end_of_backtest() -> None:
    order = make_pending_order()
    ctx = make_trade_context(entry_date=date(2026, 5, 4))
    events = (
        make_event("ORDER_EXECUTED", payload={"ohlcv_date": ctx.entry_date, "ticker": "AAPL"}),
        make_event("R1_HIT", payload={"price": 110.0, "reason": "TARGET"}),
        make_event("R2_HIT", payload={"price": 120.0, "reason": "TARGET"}),
        make_event("REGIME_ENTERED", payload={"regime": "STAIRS", "mental_stop": 100.0}),
        make_event("END_OF_BACKTEST", payload={"ohlcv_date": date(2026, 12, 31), "ticker": "AAPL",
                                               "exit_price": 130.0, "qty_exited": 5}),
    )
    event_dates = (ctx.entry_date, date(2026, 5, 6), date(2026, 5, 8),
                   date(2026, 5, 15), date(2026, 12, 31))
    exits = (
        make_exit_pair(qty=5, price=110.0, reason="TARGET", leg_date=date(2026, 5, 6)),
        make_exit_pair(qty=5, price=130.0, reason="END_OF_BACKTEST", leg_date=date(2026, 12, 31)),
    )
    rec = build_trade_record(
        order=order, ctx=ctx, final_state=make_trade_state(phase=Phase.TRAILING, qty=5),
        events=events, event_dates=event_dates,
        exit_actions=exits, trade_id=TRADE_ID,
    ).record
    assert rec.exit_reason == "END_OF_BACKTEST"
    assert rec.max_phase_reached == Phase.TRAILING


# ---------------------------------------------------------------------------
# D15, D16 — régimes multiples / unique
# ---------------------------------------------------------------------------
def test_d15_three_regimes_traversed() -> None:
    order = make_pending_order()
    ctx = make_trade_context()
    events = (
        make_event("ORDER_EXECUTED", payload={"ohlcv_date": ctx.entry_date, "ticker": "AAPL"}),
        make_event("R1_HIT", payload={"price": 110.0, "reason": "TARGET"}),
        make_event("R2_HIT", payload={"price": 120.0, "reason": "TARGET"}),
        make_event("REGIME_ENTERED", payload={"regime": "STAIRS", "mental_stop": 100.0}),
        make_event("REGIME_CHANGED", payload={"from": "STAIRS", "to": "CLIMAX"}),
        make_event("REGIME_CHANGED", payload={"from": "CLIMAX", "to": "HYPER_CLIMAX"}),
        make_event("EXIT_STOP_PHYSICAL", payload={"stop_level": 118.0, "low": 117.0}),
    )
    event_dates = (ctx.entry_date, date(2026, 5, 6), date(2026, 5, 8),
                   date(2026, 5, 15), date(2026, 6, 12), date(2026, 7, 10),
                   date(2026, 7, 25))
    exits = (
        make_exit_pair(qty=5, price=110.0, reason="TARGET", leg_date=date(2026, 5, 6)),
        make_exit_pair(qty=5, price=118.0, reason="STOP_PHYSICAL", leg_date=date(2026, 7, 25)),
    )
    rec = build_trade_record(
        order=order, ctx=ctx, final_state=make_trade_state(phase=Phase.CLOSED),
        events=events, event_dates=event_dates,
        exit_actions=exits, trade_id=TRADE_ID,
    ).record
    assert rec.final_regime == Regime.HYPER_CLIMAX
    assert rec.n_regime_changes == 2


def test_d16_single_regime_no_change() -> None:
    order = make_pending_order()
    ctx = make_trade_context()
    events = (
        make_event("ORDER_EXECUTED", payload={"ohlcv_date": ctx.entry_date, "ticker": "AAPL"}),
        make_event("R1_HIT", payload={"price": 110.0, "reason": "TARGET"}),
        make_event("R2_HIT", payload={"price": 120.0, "reason": "TARGET"}),
        make_event("REGIME_ENTERED", payload={"regime": "STAIRS", "mental_stop": 100.0}),
        make_event("EXIT_STOP_PHYSICAL", payload={"stop_level": 105.0, "low": 104.0}),
    )
    event_dates = (ctx.entry_date, date(2026, 5, 6), date(2026, 5, 8),
                   date(2026, 5, 15), date(2026, 6, 12))
    exits = (
        make_exit_pair(qty=5, price=110.0, reason="TARGET", leg_date=date(2026, 5, 6)),
        make_exit_pair(qty=5, price=105.0, reason="STOP_PHYSICAL", leg_date=date(2026, 6, 12)),
    )
    rec = build_trade_record(
        order=order, ctx=ctx, final_state=make_trade_state(phase=Phase.CLOSED),
        events=events, event_dates=event_dates,
        exit_actions=exits, trade_id=TRADE_ID,
    ).record
    assert rec.final_regime == Regime.STAIRS
    assert rec.n_regime_changes == 0


# ---------------------------------------------------------------------------
# D17, D18 — splits
# ---------------------------------------------------------------------------
def test_d17_one_split_mid_life() -> None:
    order = make_pending_order()
    ctx = make_trade_context(qty_initial=10)
    events = (
        make_event("ORDER_EXECUTED", payload={"ohlcv_date": ctx.entry_date, "ticker": "AAPL"}),
        make_event("SPLIT_APPLIED",
                   payload={"ohlcv_date": date(2026, 5, 20), "ticker": "AAPL",
                            "ratio": 4.0, "qty_old": 10, "qty_new": 40,
                            "cash_in_lieu_shares": 0.0}),
        make_event("EXIT_STOP_PHYSICAL", payload={"stop_level": 22.0, "low": 21.5}),
    )
    event_dates = (ctx.entry_date, date(2026, 5, 20), date(2026, 6, 1))
    exits = (make_exit_pair(qty=40, price=22.0, reason="STOP_PHYSICAL", leg_date=date(2026, 6, 1)),)
    rec = build_trade_record(
        order=order, ctx=ctx, final_state=make_trade_state(phase=Phase.CLOSED),
        events=events, event_dates=event_dates,
        exit_actions=exits, trade_id=TRADE_ID,
    ).record
    assert len(rec.splits_applied) == 1
    assert rec.splits_applied[0].ratio == 4.0
    assert rec.splits_applied[0].qty_old == 10 and rec.splits_applied[0].qty_new == 40


def test_d18_two_splits_chronological() -> None:
    order = make_pending_order()
    ctx = make_trade_context()
    events = (
        make_event("ORDER_EXECUTED", payload={"ohlcv_date": ctx.entry_date, "ticker": "AAPL"}),
        make_event("SPLIT_APPLIED",
                   payload={"ohlcv_date": date(2026, 5, 20), "ticker": "AAPL",
                            "ratio": 2.0, "qty_old": 10, "qty_new": 20,
                            "cash_in_lieu_shares": 0.0}),
        make_event("SPLIT_APPLIED",
                   payload={"ohlcv_date": date(2026, 6, 15), "ticker": "AAPL",
                            "ratio": 3.0, "qty_old": 20, "qty_new": 60,
                            "cash_in_lieu_shares": 0.0}),
        make_event("EXIT_STOP_PHYSICAL", payload={"stop_level": 14.0, "low": 13.5}),
    )
    event_dates = (ctx.entry_date, date(2026, 5, 20), date(2026, 6, 15), date(2026, 7, 1))
    exits = (make_exit_pair(qty=60, price=14.0, reason="STOP_PHYSICAL", leg_date=date(2026, 7, 1)),)
    rec = build_trade_record(
        order=order, ctx=ctx, final_state=make_trade_state(phase=Phase.CLOSED),
        events=events, event_dates=event_dates,
        exit_actions=exits, trade_id=TRADE_ID,
    ).record
    assert len(rec.splits_applied) == 2
    assert rec.splits_applied[0].split_date == date(2026, 5, 20)
    assert rec.splits_applied[1].split_date == date(2026, 6, 15)


# ---------------------------------------------------------------------------
# D19, D20, D21 — pnl arithmetic
# ---------------------------------------------------------------------------
def test_d19_pnl_r_exact() -> None:
    order = make_pending_order(fx_rate_usd_per_eur=1.0)
    ctx = make_trade_context(entry_price=100.0, stop_initial=90.0, qty_initial=10)
    # 1 leg of 10 shares at 105 → pnl_dollars = 50, r_initial=10, qty_initial=10
    # → pnl_r = 50 / (10 * 10) = 0.5
    exits = (make_exit_pair(qty=10, price=105.0, reason="TARGET", leg_date=date(2026, 5, 10)),)
    events = (make_event("ORDER_EXECUTED", payload={"ohlcv_date": ctx.entry_date, "ticker": "AAPL"}),)
    event_dates = (ctx.entry_date,)
    rec = build_trade_record(
        order=order, ctx=ctx, final_state=make_trade_state(phase=Phase.CLOSED),
        events=events, event_dates=event_dates,
        exit_actions=exits, trade_id=TRADE_ID,
    ).record
    assert rec.pnl_dollars == pytest.approx(50.0)
    assert rec.pnl_r == pytest.approx(0.5, abs=1e-9)
    assert rec.pnl_pct == pytest.approx(0.05, abs=1e-9)


def test_d20_pnl_eur_via_fx() -> None:
    order = make_pending_order(fx_rate_usd_per_eur=0.92)
    ctx = make_trade_context(entry_price=100.0, stop_initial=90.0, qty_initial=10)
    exits = (make_exit_pair(qty=10, price=105.0, reason="TARGET", leg_date=date(2026, 5, 10)),)
    events = (make_event("ORDER_EXECUTED", payload={"ohlcv_date": ctx.entry_date, "ticker": "AAPL"}),)
    rec = build_trade_record(
        order=order, ctx=ctx, final_state=make_trade_state(phase=Phase.CLOSED),
        events=events, event_dates=(ctx.entry_date,),
        exit_actions=exits, trade_id=TRADE_ID,
    ).record
    assert rec.pnl_eur == pytest.approx(50.0 / 0.92, abs=1e-9)


def test_d21_exit_price_avg_weighted() -> None:
    order = make_pending_order()
    ctx = make_trade_context(qty_initial=10)
    exits = (
        make_exit_pair(qty=5, price=110.0, reason="TARGET", leg_date=date(2026, 5, 6)),
        make_exit_pair(qty=5, price=120.0, reason="TARGET", leg_date=date(2026, 5, 8)),
    )
    events = (make_event("ORDER_EXECUTED", payload={"ohlcv_date": ctx.entry_date, "ticker": "AAPL"}),
              make_event("R1_HIT", payload={"price": 110.0}),
              make_event("R2_HIT", payload={"price": 120.0}))
    rec = build_trade_record(
        order=order, ctx=ctx, final_state=make_trade_state(phase=Phase.CLOSED),
        events=events, event_dates=(ctx.entry_date, date(2026, 5, 6), date(2026, 5, 8)),
        exit_actions=exits, trade_id=TRADE_ID,
    ).record
    # Weighted average = (110*5 + 120*5) / 10 = 115
    assert rec.exit_price_avg == pytest.approx(115.0)


# ---------------------------------------------------------------------------
# 22 — duration_weeks = duration_days // 5
# ---------------------------------------------------------------------------
def test_22_duration_weeks_floor_division() -> None:
    order = make_pending_order()
    ctx = make_trade_context(entry_date=date(2026, 5, 4))
    exits = (make_exit_pair(qty=10, price=110.0, reason="TARGET", leg_date=date(2026, 5, 4) + __import__("datetime").timedelta(days=14)),)
    events = (make_event("ORDER_EXECUTED", payload={"ohlcv_date": ctx.entry_date, "ticker": "AAPL"}),)
    rec = build_trade_record(
        order=order, ctx=ctx, final_state=make_trade_state(phase=Phase.CLOSED),
        events=events, event_dates=(ctx.entry_date,),
        exit_actions=exits, trade_id=TRADE_ID,
    ).record
    assert rec.duration_days == 14
    assert rec.duration_weeks == 2  # 14 // 5


# ---------------------------------------------------------------------------
# 23 — event_ids unique
# ---------------------------------------------------------------------------
def test_23_event_ids_are_unique() -> None:
    order = make_pending_order()
    ctx = make_trade_context()
    events = tuple(
        make_event("ORDER_EXECUTED", payload={"ohlcv_date": ctx.entry_date, "ticker": "AAPL"})
        for _ in range(5)
    )
    event_dates = (ctx.entry_date,) * 5
    exits = (make_exit_pair(qty=10, price=105.0, reason="TARGET", leg_date=date(2026, 5, 10)),)
    rec = build_trade_record(
        order=order, ctx=ctx, final_state=make_trade_state(phase=Phase.CLOSED),
        events=events, event_dates=event_dates,
        exit_actions=exits, trade_id=TRADE_ID,
    ).record
    assert len(set(rec.event_ids)) == 5  # all distinct uuid4


# ---------------------------------------------------------------------------
# 24 — TradeEvent enrichi : ticker, timestamp, trade_id liftés correctement
# ---------------------------------------------------------------------------
def test_24_trade_event_fields_populated() -> None:
    order = make_pending_order(ticker="MSFT")
    ctx = make_trade_context(ticker="MSFT")
    events = (make_event("R1_HIT", payload={"price": 110.0, "reason": "TARGET"}),)
    event_dates = (date(2026, 6, 10),)
    exits = (make_exit_pair(qty=10, price=110.0, reason="TARGET", leg_date=date(2026, 6, 10)),)
    res = build_trade_record(
        order=order, ctx=ctx, final_state=make_trade_state(phase=Phase.CLOSED),
        events=events, event_dates=event_dates,
        exit_actions=exits, trade_id=TRADE_ID,
    )
    ev = res.events[0]
    assert ev.ticker == "MSFT"  # from order.ticker
    assert ev.timestamp == date(2026, 6, 10)  # from event_dates
    assert ev.trade_id == TRADE_ID
    # event_id is a uuid4 string.
    assert len(ev.event_id) == 36 and "-" in ev.event_id


# ---------------------------------------------------------------------------
# 25 — frozen+slots structural
# ---------------------------------------------------------------------------
def test_25_dataclasses_are_frozen_slots() -> None:
    leg = ExitLeg(leg_date=date(2026, 5, 4), price=100.0, qty=10, reason="TARGET")
    split = SplitEvent(split_date=date(2026, 5, 4), ratio=4.0, qty_old=10, qty_new=40)
    for obj in (leg, split):
        assert hasattr(obj, "__slots__")
    # Frozen: any attempt to mutate an existing field raises.
    with pytest.raises((FrozenInstanceError, AttributeError)):
        leg.qty = 999  # type: ignore[misc]
    with pytest.raises((FrozenInstanceError, AttributeError)):
        split.qty_old = 999  # type: ignore[misc]


# ---------------------------------------------------------------------------
# 26 — module pure (no logging, no I/O)
# ---------------------------------------------------------------------------
def test_26_module_is_pure() -> None:
    src = inspect.getsource(trade_log)
    assert "import logging" not in src
    assert "loguru" not in src
    forbidden = ("open(", "Path(", "print(", ".write_text", ".write_bytes", "subprocess")
    for needle in forbidden:
        assert needle not in src, f"unexpected I/O surface: {needle!r}"


# ---------------------------------------------------------------------------
# 27, 28 — JSON roundtrip
# ---------------------------------------------------------------------------
def _build_minimal_executed_result() -> BuildResult:
    order = make_pending_order(entry_max=float("nan"))  # to test NaN→null
    ctx = make_trade_context()
    events = (
        make_event("ORDER_EXECUTED", payload={"ohlcv_date": ctx.entry_date, "ticker": "AAPL"}),
    )
    exits = (make_exit_pair(qty=10, price=105.0, reason="TARGET", leg_date=date(2026, 5, 10)),)
    return build_trade_record(
        order=order, ctx=ctx, final_state=make_trade_state(phase=Phase.CLOSED),
        events=events, event_dates=(ctx.entry_date,),
        exit_actions=exits, trade_id=TRADE_ID,
    )


def test_27_serialize_record_roundtrip() -> None:
    res = _build_minimal_executed_result()
    line = serialize_record_jsonl(res.record)
    parsed = json.loads(line)
    assert parsed["trade_id"] == TRADE_ID
    assert parsed["ticker"] == "AAPL"
    assert parsed["entry_date"] == "2026-05-04"
    assert parsed["max_phase_reached"] == "OPEN_RISK"
    assert parsed["entry_max"] is None  # NaN → null
    assert isinstance(parsed["exits"], list)
    assert parsed["exits"][0]["reason"] == "TARGET"


def test_28_serialize_event_roundtrip() -> None:
    res = _build_minimal_executed_result()
    ev = res.events[0]
    line = serialize_event_jsonl(ev)
    parsed = json.loads(line)
    assert parsed["event_id"] == ev.event_id
    assert parsed["trade_id"] == TRADE_ID
    assert parsed["ticker"] == "AAPL"
    assert parsed["timestamp"] == "2026-05-04"
    assert parsed["event_type"] == "ORDER_EXECUTED"
    assert isinstance(parsed["payload"], dict)


# ---------------------------------------------------------------------------
# 29 — sérialisation handles date / Phase.name / Regime.name / NaN / tuple
# ---------------------------------------------------------------------------
def test_29_serialization_conventions() -> None:
    order = make_pending_order(entry_max=float("nan"))
    ctx = make_trade_context()
    events = (
        make_event("ORDER_EXECUTED", payload={"ohlcv_date": ctx.entry_date, "ticker": "AAPL"}),
        make_event("REGIME_ENTERED", payload={"regime": "STAIRS", "mental_stop": 95.0}),
    )
    exits = (make_exit_pair(qty=10, price=105.0, reason="TARGET", leg_date=date(2026, 5, 10)),)
    res = build_trade_record(
        order=order, ctx=ctx, final_state=make_trade_state(phase=Phase.TRAILING),
        events=events, event_dates=(ctx.entry_date, date(2026, 5, 15)),
        exit_actions=exits, trade_id=TRADE_ID,
    )
    parsed = json.loads(serialize_record_jsonl(res.record))
    assert parsed["entry_date"] == "2026-05-04"  # date ISO
    assert parsed["max_phase_reached"] == "TRAILING"  # Phase.name
    assert parsed["final_regime"] == "STAIRS"  # Regime.name
    assert parsed["entry_max"] is None  # NaN
    assert isinstance(parsed["exits"], list)  # tuple → array
    # event payload nested date round-trips too
    parsed_evt = json.loads(serialize_event_jsonl(res.events[0]))
    assert parsed_evt["payload"]["ohlcv_date"] == "2026-05-04"


# ---------------------------------------------------------------------------
# 30 — EXECUTED with empty exits raises
# ---------------------------------------------------------------------------
def test_30_executed_empty_exits_raises() -> None:
    order = make_pending_order()
    ctx = make_trade_context()
    with pytest.raises(ValueError, match="exit_actions is empty"):
        build_trade_record(
            order=order, ctx=ctx, final_state=make_trade_state(phase=Phase.CLOSED),
            events=(), event_dates=(),
            exit_actions=(), trade_id=TRADE_ID,
        )


# ---------------------------------------------------------------------------
# 31 — derive_exit_reason raises if EXECUTED with no exits AND no EOB event
# ---------------------------------------------------------------------------
def test_31_executed_no_exit_no_eob_raises() -> None:
    """Same path as test 30 but check the message lineage."""
    order = make_pending_order()
    ctx = make_trade_context()
    with pytest.raises(ValueError):
        build_trade_record(
            order=order, ctx=ctx, final_state=make_trade_state(phase=Phase.CLOSED),
            events=(make_event("ORDER_EXECUTED", payload={"ticker": "AAPL"}),),
            event_dates=(ctx.entry_date,),
            exit_actions=(), trade_id=TRADE_ID,
        )


# ---------------------------------------------------------------------------
# 32 — non-regression placeholder (asserted via full-suite run, not here)
# ---------------------------------------------------------------------------
def test_32_phase_rank_complete() -> None:
    """Sanity: every OPEN_* phase + TRAILING is in _PHASE_RANK (CLOSED excluded)."""
    expected = {Phase.OPEN_RISK, Phase.OPEN_HALF_BE, Phase.OPEN_HALF_BE_PHYSICAL,
                Phase.OPEN_FREE, Phase.TRAILING}
    assert set(_PHASE_RANK.keys()) == expected
    assert Phase.CLOSED not in _PHASE_RANK


# ---------------------------------------------------------------------------
# v1.1-specific tests (33-37) — A.5 + A.2 amendments
# ---------------------------------------------------------------------------
def test_33_event_dates_length_mismatch_raises() -> None:
    """A.5 v1.1: len(events) != len(event_dates) ⇒ ValueError pre-condition."""
    order = make_pending_order()
    with pytest.raises(ValueError, match="length mismatch"):
        build_trade_record(
            order=order, ctx=None, final_state=None,
            events=(make_event("ORDER_CANCELLED", payload={"reason": "CANCELLED_GAP"}),),
            event_dates=(),  # length 0 vs 1 event
            exit_actions=(), trade_id=TRADE_ID,
            cancellation_reason="CANCELLED_GAP",
        )


def test_34_modules_4_5_events_enriched_via_event_dates() -> None:
    """A.5 v1.1: events from modules 4-5 (no ticker, no ohlcv_date in payload)
    are enriched via the runner-injected event_dates and order.ticker."""
    order = make_pending_order(ticker="GOOG")
    ctx = make_trade_context(ticker="GOOG")
    # Payloads strictement modules 4-5 — pas de "ticker", pas de "ohlcv_date".
    events = (
        make_event("R1_HIT", payload={"price": 110.0, "reason": "TARGET"}),
        make_event("BE_TRAVERSED", payload={"low": 99.0, "be_level": 100.0}),
        make_event("EXIT_STOP_PHYSICAL", payload={"stop_level": 95.0, "low": 94.0}),
    )
    event_dates = (date(2026, 6, 5), date(2026, 6, 8), date(2026, 6, 12))
    exits = (make_exit_pair(qty=10, price=95.0, reason="STOP_PHYSICAL", leg_date=date(2026, 6, 12)),)
    res = build_trade_record(
        order=order, ctx=ctx, final_state=make_trade_state(phase=Phase.CLOSED),
        events=events, event_dates=event_dates,
        exit_actions=exits, trade_id=TRADE_ID,
    )
    # All enriched events carry ticker (lifted from order) and timestamp (from event_dates).
    for ev, expected_date in zip(res.events, event_dates, strict=True):
        assert ev.ticker == "GOOG"
        assert ev.timestamp == expected_date


def test_35_regime_entered_payload_key_regime() -> None:
    """A.2 v1.1: REGIME_ENTERED.payload['regime'] correctement lu."""
    order = make_pending_order()
    ctx = make_trade_context()
    events = (
        make_event("ORDER_EXECUTED", payload={"ohlcv_date": ctx.entry_date, "ticker": "AAPL"}),
        make_event("REGIME_ENTERED", payload={"regime": "CLIMAX", "mental_stop": 95.0}),
    )
    exits = (make_exit_pair(qty=10, price=105.0, reason="STOP_PHYSICAL", leg_date=date(2026, 5, 10)),)
    rec = build_trade_record(
        order=order, ctx=ctx, final_state=make_trade_state(phase=Phase.CLOSED),
        events=events, event_dates=(ctx.entry_date, date(2026, 5, 15)),
        exit_actions=exits, trade_id=TRADE_ID,
    ).record
    assert rec.final_regime == Regime.CLIMAX
    assert rec.n_regime_changes == 0


def test_36_regime_changed_payload_key_to_and_n_changes() -> None:
    """A.2 v1.1: REGIME_CHANGED.payload['to'] correctement lu + n_changes."""
    order = make_pending_order()
    ctx = make_trade_context()
    events = (
        make_event("ORDER_EXECUTED", payload={"ohlcv_date": ctx.entry_date, "ticker": "AAPL"}),
        make_event("REGIME_ENTERED", payload={"regime": "STAIRS", "mental_stop": 95.0}),
        make_event("REGIME_CHANGED", payload={"from": "STAIRS", "to": "CLIMAX"}),
        make_event("REGIME_CHANGED", payload={"from": "CLIMAX", "to": "HYPER_CLIMAX"}),
    )
    exits = (make_exit_pair(qty=10, price=105.0, reason="STOP_PHYSICAL", leg_date=date(2026, 7, 10)),)
    rec = build_trade_record(
        order=order, ctx=ctx, final_state=make_trade_state(phase=Phase.CLOSED),
        events=events,
        event_dates=(ctx.entry_date, date(2026, 5, 15), date(2026, 6, 12), date(2026, 7, 8)),
        exit_actions=exits, trade_id=TRADE_ID,
    ).record
    assert rec.final_regime == Regime.HYPER_CLIMAX
    assert rec.n_regime_changes == 2  # only REGIME_CHANGED count


def test_37_enrich_event_does_not_read_payload_ticker_or_ohlcv_date() -> None:
    """A.5 v1.1: _enrich_event NEVER touches payload['ticker'] or payload['ohlcv_date'].

    Verified with a payload that explicitly OMITS those keys (modules 4-5
    style); _enrich_event still produces a TradeEvent with ticker and
    timestamp from the injected arguments.
    """
    evt = make_event("R1_HIT", payload={"price": 110.0, "reason": "TARGET"})
    assert "ticker" not in evt.payload
    assert "ohlcv_date" not in evt.payload

    enriched = _enrich_event(evt, date(2026, 6, 5), TRADE_ID, "ZZZ")

    assert enriched.ticker == "ZZZ"
    assert enriched.timestamp == date(2026, 6, 5)
    assert enriched.trade_id == TRADE_ID
    # Payload reference is shared (lossless TL-Q7).
    assert enriched.payload is evt.payload


# ---------------------------------------------------------------------------
# Extra structural — TradeRecord, TradeEvent, BuildResult also frozen+slots
# ---------------------------------------------------------------------------
def test_extra_trade_record_event_buildresult_frozen_slots() -> None:
    res = _build_minimal_executed_result()
    rec = res.record
    ev = res.events[0]
    for obj in (rec, ev, res):
        assert hasattr(obj, "__slots__")
    with pytest.raises((FrozenInstanceError, AttributeError)):
        rec.trade_id = "MUT"  # type: ignore[misc]
    with pytest.raises((FrozenInstanceError, AttributeError)):
        ev.trade_id = "MUT"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# Audit N+3 — coverage gap fixes (Bucket B + C, see docs/audits/audit_trade_log.md)
# ---------------------------------------------------------------------------
# Bucket B — pre-conditions of `build_trade_record` (lines 162-170, 173-177)
# ---------------------------------------------------------------------------
def test_38_build_record_raises_when_cancelled_with_ctx_set() -> None:
    """l. 162-170 raise: cancellation_reason set + ctx non-None violates the
    CANCELLED ↔ ctx/state invariant. Covers the OR-half ``ctx is not None``.
    """
    order = make_pending_order()
    ctx = make_trade_context()
    with pytest.raises(ValueError, match="ctx/final_state are non-None"):
        build_trade_record(
            order=order,
            ctx=ctx,
            final_state=None,
            events=(),
            event_dates=(),
            exit_actions=(),
            trade_id=TRADE_ID,
            cancellation_reason="CANCELLED_GAP",
        )


def test_39_build_record_raises_when_cancelled_with_state_set() -> None:
    """l. 162-170 raise: cancellation_reason set + final_state non-None violates
    the same invariant. Covers the OR-half ``final_state is not None``.
    """
    order = make_pending_order()
    state = make_trade_state(phase=Phase.CLOSED)
    with pytest.raises(ValueError, match="ctx/final_state are non-None"):
        build_trade_record(
            order=order,
            ctx=None,
            final_state=state,
            events=(),
            event_dates=(),
            exit_actions=(),
            trade_id=TRADE_ID,
            cancellation_reason="CANCELLED_GAP",
        )


def test_40_build_record_raises_on_executed_without_ctx() -> None:
    """l. 173-177 raise: EXECUTED path (cancellation_reason=None) requires
    both ctx and final_state. Covers the OR-half ``ctx is None``.
    """
    order = make_pending_order()
    state = make_trade_state(phase=Phase.CLOSED)
    with pytest.raises(ValueError, match="EXECUTED path requires both"):
        build_trade_record(
            order=order,
            ctx=None,
            final_state=state,
            events=(),
            event_dates=(),
            exit_actions=(),
            trade_id=TRADE_ID,
        )


def test_41_build_record_raises_on_executed_without_final_state() -> None:
    """l. 173-177 raise: EXECUTED path requires both ctx and final_state.
    Covers the OR-half ``final_state is None``.
    """
    order = make_pending_order()
    ctx = make_trade_context()
    with pytest.raises(ValueError, match="EXECUTED path requires both"):
        build_trade_record(
            order=order,
            ctx=ctx,
            final_state=None,
            events=(),
            event_dates=(),
            exit_actions=(),
            trade_id=TRADE_ID,
        )


# ---------------------------------------------------------------------------
# Bucket C — `_scalar_to_json` dispatch tail (lines 550-551, 557-558)
# ---------------------------------------------------------------------------
def test_42_scalar_to_json_dispatches_plain_enum_to_name() -> None:
    """l. 550-551: a plain ``Enum`` (non-StrEnum) hits the dedicated dispatch
    and is serialised as ``.name``. In the current data flow ``Phase`` and
    ``Regime`` are ``StrEnum`` and are caught earlier at l. 542 — this test
    exercises the documented filet for future ``Enum``-typed payload values.
    """
    from enum import Enum

    class _PlainEnum(Enum):
        FOO = 1

    result = _scalar_to_json(_PlainEnum.FOO)
    assert result == "FOO"


def test_43_scalar_to_json_raises_on_unsupported_type() -> None:
    """l. 557-558: any value outside the dispatch matrix triggers the final
    ``TypeError`` — signal that a new serialiser case is missing.
    """
    with pytest.raises(TypeError, match="not JSON-serialisable"):
        _scalar_to_json(complex(1, 2))
