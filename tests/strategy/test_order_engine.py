"""Tests for ``strategy.order_engine`` (Phase 3b module 6).

Plan covers:

* D1-D10 from ``docs/brief_order_engine.md`` §5 (nominal, boundary,
  gap, NaN, R recompute, R≤0, qty=0, score transport).
* Structural invariants of :class:`OrderEvaluationResult` (§3.2 — tests
  13-14).
* Payload contracts for ``order_executed`` and ``order_cancelled``
  events (§3.3 — tests 11-12).
* Reuse of ``create_initial_state`` (§4 step 7 — test 16).
* Module purity (no logging import, no I/O — test 19).

Naming arbitrage applied (vs brief §3.3 / §4 step 6):

* Brief ``r1`` / ``r2`` → ``target_r1`` / ``target_r2`` (TradeContext
  fields shipped in modules 1-5).
* Brief ``StateMachineEvent(date=today)`` → ``payload["ohlcv_date"] = today``
  (modules 1-5 convention).
"""

from __future__ import annotations

import math
from datetime import date

import pytest

from trader_bot.strategy import order_engine, types
from trader_bot.strategy.order_engine import evaluate_pending_order
from trader_bot.strategy.state_machine import create_initial_state
from trader_bot.strategy.types import (
    DailyBar,
    OrderEvaluationResult,
    PendingOrder,
    Phase,
)


# ---------------------------------------------------------------------------
# Factories — keep tests symbolic per brief engagement #1 (no imposed numbers)
# ---------------------------------------------------------------------------
def make_pending_order(
    *,
    ticker: str = "AAPL",
    signal_date: date = date(2026, 5, 1),  # Friday
    breakout_date: date | None = None,
    pivot: float = 100.0,
    stop_initial: float = 95.0,
    entry_max: float = 102.0,
    score: float = 75.0,
    risk_budget_eur: float = 1_000.0,
    fx_rate_usd_per_eur: float = 1.0,
) -> PendingOrder:
    """Build a sane-default PendingOrder; override per test as needed."""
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


def make_daily_bar(
    *,
    open_value: float,
    bar_date: date = date(2026, 5, 4),  # Monday after signal_date
    high: float | None = None,
    low: float | None = None,
    close: float | None = None,
    volume: float = 1_000_000.0,
) -> DailyBar:
    """Build a DailyBar; only ``open`` is meaningful for order_engine."""
    if open_value is None or (isinstance(open_value, float) and math.isnan(open_value)):
        # Avoid arithmetic on NaN/None to keep the bar buildable.
        high = high if high is not None else 0.0
        low = low if low is not None else 0.0
        close = close if close is not None else 0.0
    else:
        high = high if high is not None else open_value + 1.0
        low = low if low is not None else open_value - 1.0
        close = close if close is not None else open_value
    return DailyBar(
        date=bar_date,
        open=open_value,
        high=high,
        low=low,
        close=close,
        volume=volume,
    )


TODAY = date(2026, 5, 4)  # Monday, the natural "next open" for the default order


# ---------------------------------------------------------------------------
# D1 — nominal execution
# ---------------------------------------------------------------------------
def test_d1_nominal_executes_at_open() -> None:
    """Open well under entry_max ⇒ EXECUTED at bar.open."""
    order = make_pending_order(stop_initial=95.0, entry_max=102.0)
    bar = make_daily_bar(open_value=100.5)

    result = evaluate_pending_order(order, bar, TODAY)

    assert result.outcome == "EXECUTED"
    assert result.trade_context is not None
    assert result.trade_context.entry_price == pytest.approx(100.5)
    assert result.trade_context.r_initial == pytest.approx(5.5)
    assert result.trade_context.qty_initial > 0


# ---------------------------------------------------------------------------
# D2 — boundary inclusive (ORD-Q9)
# ---------------------------------------------------------------------------
def test_d2_boundary_open_equals_entry_max_executes() -> None:
    """``bar.open == entry_max`` is inclusive ⇒ EXECUTED (ORD-Q9)."""
    entry_max = 101.25
    order = make_pending_order(stop_initial=95.0, entry_max=entry_max)
    bar = make_daily_bar(open_value=entry_max)

    result = evaluate_pending_order(order, bar, TODAY)

    assert result.outcome == "EXECUTED"
    assert result.trade_context is not None
    assert result.trade_context.entry_price == pytest.approx(entry_max)


# ---------------------------------------------------------------------------
# D3 — modest gap → CANCELLED_GAP
# ---------------------------------------------------------------------------
def test_d3_modest_gap_cancels() -> None:
    """``bar.open`` just above ``entry_max`` ⇒ CANCELLED_GAP."""
    order = make_pending_order(entry_max=102.0)
    bar = make_daily_bar(open_value=102.01)

    result = evaluate_pending_order(order, bar, TODAY)

    assert result.outcome == "CANCELLED"
    assert result.cancellation_reason == "CANCELLED_GAP"
    assert result.cancellation_date == TODAY
    # attempted_open recorded in event payload.
    payload = result.events[0].payload
    assert payload["attempted_open"] == pytest.approx(102.01)


# ---------------------------------------------------------------------------
# D4 — extreme gap → CANCELLED_GAP (sanity overflow)
# ---------------------------------------------------------------------------
def test_d4_extreme_gap_cancels_without_overflow() -> None:
    """Astronomically large open ⇒ CANCELLED_GAP, no arithmetic done."""
    order = make_pending_order(entry_max=102.0)
    bar = make_daily_bar(open_value=1e10)

    result = evaluate_pending_order(order, bar, TODAY)

    assert result.outcome == "CANCELLED"
    assert result.cancellation_reason == "CANCELLED_GAP"
    assert result.events[0].payload["attempted_open"] == pytest.approx(1e10)


# ---------------------------------------------------------------------------
# D5 — entry_max NaN
# ---------------------------------------------------------------------------
def test_d5_entry_max_nan_cancels_invalid_entry_max() -> None:
    """LEV.5 / LEV.6 propagation: NaN ⇒ CANCELLED_INVALID_ENTRY_MAX."""
    order = make_pending_order(entry_max=float("nan"))
    bar = make_daily_bar(open_value=100.0)

    result = evaluate_pending_order(order, bar, TODAY)

    assert result.outcome == "CANCELLED"
    assert result.cancellation_reason == "CANCELLED_INVALID_ENTRY_MAX"
    payload = result.events[0].payload
    assert payload["attempted_open"] is None  # not evaluated.
    assert math.isnan(payload["entry_max"])


# ---------------------------------------------------------------------------
# D6 — bar.open NaN
# ---------------------------------------------------------------------------
def test_d6_bar_open_nan_cancels_no_data() -> None:
    """Missing data: NaN open ⇒ CANCELLED_NO_DATA."""
    order = make_pending_order(entry_max=102.0)
    bar = make_daily_bar(open_value=float("nan"))

    result = evaluate_pending_order(order, bar, TODAY)

    assert result.outcome == "CANCELLED"
    assert result.cancellation_reason == "CANCELLED_NO_DATA"
    assert result.events[0].payload["attempted_open"] is None


def test_d6b_bar_open_none_cancels_no_data() -> None:
    """Defensive: None open also routes to CANCELLED_NO_DATA."""
    order = make_pending_order(entry_max=102.0)
    bar = make_daily_bar(open_value=None)  # type: ignore[arg-type]

    result = evaluate_pending_order(order, bar, TODAY)

    assert result.outcome == "CANCELLED"
    assert result.cancellation_reason == "CANCELLED_NO_DATA"


# ---------------------------------------------------------------------------
# D7 — gap up modéré : qty recompute < qty théorique (ORD-Q5)
# ---------------------------------------------------------------------------
def test_d7_modest_gap_up_recomputes_qty_below_theoretical() -> None:
    """ORD-Q5 cornerstone: a gap up between pivot and entry_max ⇒
    EXECUTED at the higher price with a smaller qty than the
    pivot-anchored theoretical sizing.
    """
    pivot = 100.0
    stop_initial = 95.0
    risk_budget_eur = 1_000.0
    fx = 1.0  # 1 USD = 1 EUR for clean arithmetic.

    order = make_pending_order(
        pivot=pivot,
        stop_initial=stop_initial,
        entry_max=110.0,  # generous ceiling so 105 still fills
        risk_budget_eur=risk_budget_eur,
        fx_rate_usd_per_eur=fx,
    )
    bar = make_daily_bar(open_value=105.0)  # gap up above pivot but ≤ entry_max

    # Theoretical sizing if we naively stuck to pivot-anchored R:
    r_theoretical = pivot - stop_initial          # = 5
    qty_theoretical = int(risk_budget_eur / (r_theoretical * fx))  # = 200

    result = evaluate_pending_order(order, bar, TODAY)

    assert result.outcome == "EXECUTED"
    ctx = result.trade_context
    assert ctx is not None
    assert ctx.entry_price == pytest.approx(105.0)
    assert ctx.r_initial == pytest.approx(10.0)  # entry - stop = 105 - 95
    assert ctx.qty_initial == 100
    assert ctx.qty_initial < qty_theoretical


# ---------------------------------------------------------------------------
# D8 — R ≤ 0 → CANCELLED_INVALID_R
# ---------------------------------------------------------------------------
def test_d8_r_below_zero_cancels_invalid_r() -> None:
    """Pathological case: bar.open <= stop_initial ⇒ CANCELLED_INVALID_R.

    Theoretically unreachable when filters upstream are correct, but
    the guard-rail must fire deterministically when triggered.
    """
    # entry_max above stop_initial so we pass guard-rail #3, but bar.open
    # comes in below stop_initial (extreme overnight collapse scenario).
    order = make_pending_order(stop_initial=95.0, entry_max=102.0)
    bar = make_daily_bar(open_value=94.0)

    result = evaluate_pending_order(order, bar, TODAY)

    assert result.outcome == "CANCELLED"
    assert result.cancellation_reason == "CANCELLED_INVALID_R"
    assert result.events[0].payload["attempted_open"] == pytest.approx(94.0)


def test_d8b_open_equals_stop_initial_cancels_invalid_r() -> None:
    """Boundary R == 0 is also rejected (strict ``> 0`` required)."""
    order = make_pending_order(stop_initial=95.0, entry_max=102.0)
    bar = make_daily_bar(open_value=95.0)

    result = evaluate_pending_order(order, bar, TODAY)

    assert result.outcome == "CANCELLED"
    assert result.cancellation_reason == "CANCELLED_INVALID_R"


# ---------------------------------------------------------------------------
# D9 — qty = 0 → CANCELLED_QTY_ZERO
# ---------------------------------------------------------------------------
def test_d9_qty_zero_cancels() -> None:
    """Tiny risk budget vs large R ⇒ floor to 0 ⇒ CANCELLED_QTY_ZERO."""
    # R_eur = 50 EUR (50 USD * 1.0 fx); budget 10 EUR ⇒ floor(10/50) = 0.
    order = make_pending_order(
        stop_initial=50.0,
        entry_max=110.0,
        risk_budget_eur=10.0,
        fx_rate_usd_per_eur=1.0,
    )
    bar = make_daily_bar(open_value=100.0)  # R = 50

    result = evaluate_pending_order(order, bar, TODAY)

    assert result.outcome == "CANCELLED"
    assert result.cancellation_reason == "CANCELLED_QTY_ZERO"


# ---------------------------------------------------------------------------
# D10 — score transported (immutability echo)
# ---------------------------------------------------------------------------
def test_d10_score_transported_unchanged() -> None:
    """``result.order.score`` is the input score, byte-for-byte."""
    score_in = 87.5
    order = make_pending_order(score=score_in)
    bar = make_daily_bar(open_value=100.0)

    result = evaluate_pending_order(order, bar, TODAY)

    assert result.outcome == "EXECUTED"
    assert result.order.score == score_in


# ---------------------------------------------------------------------------
# 11 — order_executed payload contract
# ---------------------------------------------------------------------------
def test_order_executed_payload_contract() -> None:
    """``order_executed`` payload carries the 10 contracted keys w/ correct types."""
    order = make_pending_order(
        ticker="MSFT",
        stop_initial=380.0,
        entry_max=420.0,
        risk_budget_eur=2_000.0,
        fx_rate_usd_per_eur=0.92,
    )
    bar = make_daily_bar(open_value=400.0)

    result = evaluate_pending_order(order, bar, TODAY)

    assert result.outcome == "EXECUTED"
    assert len(result.events) == 1
    event = result.events[0]
    assert event.event_type == "order_executed"

    expected_keys = {
        "ohlcv_date",
        "ticker",
        "entry_price",
        "stop_initial",
        "r_initial",
        "qty_initial",
        "target_r1",
        "target_r2",
        "fx_rate_usd_per_eur",
        "risk_budget_eur",
    }
    assert set(event.payload.keys()) == expected_keys
    assert event.payload["ohlcv_date"] == TODAY
    assert event.payload["ticker"] == "MSFT"
    assert event.payload["entry_price"] == pytest.approx(400.0)
    assert event.payload["stop_initial"] == pytest.approx(380.0)
    assert event.payload["r_initial"] == pytest.approx(20.0)
    assert isinstance(event.payload["qty_initial"], int)
    assert event.payload["qty_initial"] > 0
    assert event.payload["target_r1"] == pytest.approx(420.0)
    assert event.payload["target_r2"] == pytest.approx(440.0)
    assert event.payload["fx_rate_usd_per_eur"] == pytest.approx(0.92)
    assert event.payload["risk_budget_eur"] == pytest.approx(2_000.0)


# ---------------------------------------------------------------------------
# 12 — order_cancelled payload, parametrised over the 5 reasons
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("reason", "order_kwargs", "open_value", "attempted_open_expected"),
    [
        (
            "CANCELLED_INVALID_ENTRY_MAX",
            {"entry_max": float("nan")},
            100.0,
            None,
        ),
        (
            "CANCELLED_NO_DATA",
            {},
            float("nan"),
            None,
        ),
        (
            "CANCELLED_GAP",
            {"entry_max": 100.0},
            105.0,
            105.0,
        ),
        (
            "CANCELLED_INVALID_R",
            {"stop_initial": 95.0, "entry_max": 102.0},
            94.0,
            94.0,
        ),
        (
            "CANCELLED_QTY_ZERO",
            {
                "stop_initial": 50.0,
                "entry_max": 110.0,
                "risk_budget_eur": 10.0,
                "fx_rate_usd_per_eur": 1.0,
            },
            100.0,
            100.0,
        ),
    ],
)
def test_order_cancelled_payload_contract(
    reason: str,
    order_kwargs: dict[str, float],
    open_value: float,
    attempted_open_expected: float | None,
) -> None:
    """``order_cancelled`` payload carries the 5 contracted keys for each reason."""
    order = make_pending_order(**order_kwargs)
    bar = make_daily_bar(open_value=open_value)

    result = evaluate_pending_order(order, bar, TODAY)

    assert result.outcome == "CANCELLED"
    assert result.cancellation_reason == reason
    assert len(result.events) == 1
    event = result.events[0]
    assert event.event_type == "order_cancelled"

    expected_keys = {"ohlcv_date", "ticker", "reason", "attempted_open", "entry_max"}
    assert set(event.payload.keys()) == expected_keys
    assert event.payload["ohlcv_date"] == TODAY
    assert event.payload["ticker"] == order.ticker
    assert event.payload["reason"] == reason
    if attempted_open_expected is None:
        assert event.payload["attempted_open"] is None
    else:
        assert event.payload["attempted_open"] == pytest.approx(attempted_open_expected)


# ---------------------------------------------------------------------------
# 13 — structural invariant EXECUTED
# ---------------------------------------------------------------------------
def test_invariant_executed_fields() -> None:
    """EXECUTED ⇒ ctx + state non-None, cancellation_* None."""
    order = make_pending_order()
    bar = make_daily_bar(open_value=100.0)

    result = evaluate_pending_order(order, bar, TODAY)

    assert result.outcome == "EXECUTED"
    assert result.trade_context is not None
    assert result.initial_state is not None
    assert result.cancellation_reason is None
    assert result.cancellation_date is None


# ---------------------------------------------------------------------------
# 14 — structural invariant CANCELLED
# ---------------------------------------------------------------------------
def test_invariant_cancelled_fields() -> None:
    """CANCELLED ⇒ ctx + state None, cancellation_* non-None."""
    order = make_pending_order(entry_max=100.0)
    bar = make_daily_bar(open_value=105.0)

    result = evaluate_pending_order(order, bar, TODAY)

    assert result.outcome == "CANCELLED"
    assert result.trade_context is None
    assert result.initial_state is None
    assert result.cancellation_reason is not None
    assert result.cancellation_date == TODAY


# ---------------------------------------------------------------------------
# 15 — TradeContext frozen correctly (R1 / R2 / entry_date)
# ---------------------------------------------------------------------------
def test_trade_context_targets_and_entry_date() -> None:
    """target_r1 = entry+R, target_r2 = entry+2R, entry_date = today."""
    order = make_pending_order(stop_initial=90.0, entry_max=110.0)
    bar = make_daily_bar(open_value=100.0)

    result = evaluate_pending_order(order, bar, TODAY)

    ctx = result.trade_context
    assert ctx is not None
    assert ctx.entry_date == TODAY
    assert ctx.r_initial == pytest.approx(10.0)
    assert ctx.target_r1 == pytest.approx(110.0)
    assert ctx.target_r2 == pytest.approx(120.0)


# ---------------------------------------------------------------------------
# 16 — initial_state matches create_initial_state (module 4 reuse)
# ---------------------------------------------------------------------------
def test_initial_state_matches_module4_factory() -> None:
    """``result.initial_state`` is value-equal to ``create_initial_state(ctx)``."""
    order = make_pending_order(stop_initial=95.0, entry_max=110.0)
    bar = make_daily_bar(open_value=100.0)

    result = evaluate_pending_order(order, bar, TODAY)
    assert result.trade_context is not None

    expected = create_initial_state(result.trade_context)
    assert result.initial_state == expected
    # Also confirm the canonical OPEN_RISK shape.
    assert result.initial_state is not None
    assert result.initial_state.phase == Phase.OPEN_RISK
    assert result.initial_state.qty == result.trade_context.qty_initial
    assert result.initial_state.mental_stop == pytest.approx(95.0)
    assert result.initial_state.physical_stop is None


# ---------------------------------------------------------------------------
# 17 — qty calculation = floor(risk_budget_eur / (R * fx))
# ---------------------------------------------------------------------------
def test_qty_initial_floor_arithmetic() -> None:
    """Sizing follows ``floor(risk_budget_eur / (R_initial * fx))``."""
    risk = 1_000.0
    fx = 1.2
    stop = 95.0
    open_px = 100.0
    r_initial = open_px - stop  # 5.0
    expected_qty = int(risk / (r_initial * fx))  # int(1000 / 6) = 166

    order = make_pending_order(
        stop_initial=stop,
        entry_max=110.0,
        risk_budget_eur=risk,
        fx_rate_usd_per_eur=fx,
    )
    bar = make_daily_bar(open_value=open_px)

    result = evaluate_pending_order(order, bar, TODAY)

    assert result.trade_context is not None
    assert result.trade_context.qty_initial == expected_qty == 166


# ---------------------------------------------------------------------------
# 18 — input order is preserved by reference (immutability echo)
# ---------------------------------------------------------------------------
def test_input_order_preserved_by_reference() -> None:
    """``result.order is order`` — PendingOrder is frozen and untouched."""
    order = make_pending_order()
    bar = make_daily_bar(open_value=100.0)

    result = evaluate_pending_order(order, bar, TODAY)

    assert result.order is order


# ---------------------------------------------------------------------------
# 19 — module purity (no logging import, no I/O surface)
# ---------------------------------------------------------------------------
def test_module_is_pure_no_logging_no_io() -> None:
    """Source has no ``logging``/``open``/``write`` surface (project conv.)."""
    import inspect

    src = inspect.getsource(order_engine)

    # No logging anywhere.
    assert "import logging" not in src
    assert "loguru" not in src
    # No filesystem / network surface.
    forbidden = ("open(", "Path(", "requests.", "urllib", "subprocess")
    for needle in forbidden:
        assert needle not in src, f"unexpected I/O surface: {needle!r}"


# ---------------------------------------------------------------------------
# 20 — type contract: result is OrderEvaluationResult, single event tuple
# ---------------------------------------------------------------------------
def test_result_type_and_events_tuple() -> None:
    """Returned value is an :class:`OrderEvaluationResult` with a 1-tuple of events."""
    order = make_pending_order()
    bar = make_daily_bar(open_value=100.0)

    result = evaluate_pending_order(order, bar, TODAY)

    assert isinstance(result, OrderEvaluationResult)
    assert isinstance(result.events, tuple)
    assert len(result.events) == 1


# ---------------------------------------------------------------------------
# Bonus — types module re-export sanity (catches accidental __all__ regressions)
# ---------------------------------------------------------------------------
def test_types_reexports_module6_symbols() -> None:
    """``strategy.types`` exports the 4 new module-6 names in ``__all__``."""
    for name in ("PendingOrder", "OrderEvaluationResult", "OrderOutcome", "CancellationReason"):
        assert name in types.__all__, f"missing from types.__all__: {name}"
        assert hasattr(types, name)


def test_pending_order_is_frozen() -> None:
    """Mutating a field on the input order must raise (frozen dataclass)."""
    order = make_pending_order()
    with pytest.raises((AttributeError, TypeError)):
        order.score = 99.0  # type: ignore[misc]


def test_trade_context_uses_entry_price_not_pivot() -> None:
    """ORD-Q5 echo: target_r1/r2 anchored on entry_price, not on pivot."""
    pivot = 100.0
    order = make_pending_order(
        pivot=pivot, stop_initial=95.0, entry_max=110.0
    )
    bar = make_daily_bar(open_value=104.0)  # gap up above pivot

    result = evaluate_pending_order(order, bar, TODAY)

    ctx = result.trade_context
    assert ctx is not None
    # target_r1 = entry + R = 104 + (104-95) = 113, NOT pivot + R = 105.
    assert ctx.target_r1 == pytest.approx(113.0)
    assert ctx.target_r1 != pytest.approx(pivot + ctx.r_initial - 0)
