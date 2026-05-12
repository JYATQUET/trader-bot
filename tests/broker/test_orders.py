"""Unit tests for trader_bot.broker.orders.

Per ``brief_broker_orders_v1_0.md`` §6 + §7. Covers :

* `TestComputeQuantity` — happy + lot_size + zero + invalid fx/r.
* `TestAdjustedToRaw` — OB4 split 4-for-1 + OB5 no splits + multiple
  splits cumulative + invalid ratio.
* `TestBuildIBBracket` — happy bracket (4 legs), OB1-OB8 + Contract
  shape + entry/stop/R1/R2 action+price+OCA wiring.
* `TestOrderLegConstruction` — helpers exercised individually.

Mocks : none — ib_insync.Contract/Order are instanciable without
connection (Strategist ORD-Q9 lock).
"""

from __future__ import annotations

import math
from datetime import date

import pytest
from ib_insync import LimitOrder, Stock, StopOrder

from tests.broker._factories import (
    make_pending_order,
    make_split_event,
)
from trader_bot.broker import (
    ENTRY_PIVOT_OFFSET_EPS,
    OCA_TYPE_CANCEL_WITH_BLOCK,
    IBBracketRequest,
    OrderBuildError,
    adjusted_to_raw_price,
    build_ib_bracket,
    compute_quantity_for_budget,
)
from trader_bot.broker.orders import (
    _build_entry_order,
    _build_oca_group_id,
    _build_stop_order,
    _build_target_order,
    _make_client_order_id,
    _resolve_entry_limit,
)


# ===========================================================================
# compute_quantity_for_budget (5 tests).
# ===========================================================================
class TestComputeQuantity:
    def test_happy_path_returns_floor(self) -> None:
        # budget=100 EUR * fx=1.1 = 110 USD ; r=5 USD ; floor(22) = 22.
        qty = compute_quantity_for_budget(
            risk_budget_eur=100.0, fx_rate_usd_per_eur=1.1,
            r_per_share_usd=5.0,
        )
        assert qty == 22

    def test_lot_size_rounds_down(self) -> None:
        # raw 22, lot_size=10 → 20.
        qty = compute_quantity_for_budget(
            risk_budget_eur=100.0, fx_rate_usd_per_eur=1.1,
            r_per_share_usd=5.0, lot_size=10,
        )
        assert qty == 20

    def test_ob3_qty_zero_when_budget_too_small(self) -> None:
        # 1 EUR / 100 USD R = 0 floor.
        qty = compute_quantity_for_budget(
            risk_budget_eur=1.0, fx_rate_usd_per_eur=1.1,
            r_per_share_usd=100.0,
        )
        assert qty == 0

    def test_ob6_zero_fx_raises_order_build_error(self) -> None:
        with pytest.raises(OrderBuildError, match="invalid fx_rate"):
            compute_quantity_for_budget(
                risk_budget_eur=100.0, fx_rate_usd_per_eur=0.0,
                r_per_share_usd=5.0,
            )

    def test_invalid_r_raises_order_build_error(self) -> None:
        with pytest.raises(OrderBuildError, match="invalid r_per_share"):
            compute_quantity_for_budget(
                risk_budget_eur=100.0, fx_rate_usd_per_eur=1.1,
                r_per_share_usd=0.0,
            )

    def test_invalid_lot_size_raises(self) -> None:
        with pytest.raises(OrderBuildError, match="lot_size"):
            compute_quantity_for_budget(
                risk_budget_eur=100.0, fx_rate_usd_per_eur=1.1,
                r_per_share_usd=5.0, lot_size=0,
            )


# ===========================================================================
# adjusted_to_raw_price (OB4 + OB5 + cumulative + defensive).
# ===========================================================================
class TestAdjustedToRaw:
    def test_ob5_no_splits_returns_adjusted_unchanged(self) -> None:
        assert adjusted_to_raw_price(125.0, ()) == 125.0

    def test_ob4_split_4_for_1_multiplies(self) -> None:
        split = make_split_event(ratio=4.0, qty_old=1, qty_new=4)
        assert adjusted_to_raw_price(125.0, (split,)) == pytest.approx(500.0)

    def test_multiple_splits_cumulative(self) -> None:
        # 2-for-1 then 3-for-1 cumulative → factor 6.
        s1 = make_split_event(ratio=2.0)
        s2 = make_split_event(ratio=3.0, qty_old=1, qty_new=3)
        assert adjusted_to_raw_price(10.0, (s1, s2)) == pytest.approx(60.0)

    def test_invalid_split_ratio_raises(self) -> None:
        bad = make_split_event(ratio=0.0)
        with pytest.raises(OrderBuildError, match="invalid split ratio"):
            adjusted_to_raw_price(100.0, (bad,))

    def test_negative_split_ratio_raises(self) -> None:
        bad = make_split_event(ratio=-2.0)
        with pytest.raises(OrderBuildError):
            adjusted_to_raw_price(100.0, (bad,))


# ===========================================================================
# Private helpers (3 tests).
# ===========================================================================
class TestPrivateHelpers:
    def test_oca_group_id_format(self) -> None:
        assert _build_oca_group_id("uuid-abc") == "OCA-uuid-abc"

    def test_client_order_id_format(self) -> None:
        assert _make_client_order_id("t1", "LMT_ENTRY") == "t1-LMT_ENTRY"
        assert _make_client_order_id("t1", "STP_LOSS") == "t1-STP_LOSS"

    def test_resolve_entry_limit_finite_returns_entry_max(self) -> None:
        pending = make_pending_order(entry_max=205.0, pivot=200.0)
        assert _resolve_entry_limit(pending) == 205.0

    def test_resolve_entry_limit_nan_falls_back_to_pivot_offset(self) -> None:
        pending = make_pending_order(entry_max=float("nan"), pivot=200.0)
        expected = 200.0 * (1.0 + ENTRY_PIVOT_OFFSET_EPS)
        assert _resolve_entry_limit(pending) == pytest.approx(expected)

    def test_resolve_entry_limit_nan_with_invalid_pivot_raises(self) -> None:
        pending = make_pending_order(entry_max=float("nan"), pivot=0.0)
        with pytest.raises(OrderBuildError, match="invalid pivot"):
            _resolve_entry_limit(pending)

    def test_build_entry_order_returns_buy_limit(self) -> None:
        order = _build_entry_order(10, 200.0)
        assert isinstance(order, LimitOrder)
        assert order.action == "BUY"
        assert order.totalQuantity == 10
        assert order.lmtPrice == 200.0

    def test_build_stop_order_attaches_oca(self) -> None:
        order = _build_stop_order(10, 195.0, "OCA-T1")
        assert isinstance(order, StopOrder)
        assert order.action == "SELL"
        # ib_insync StopOrder stores stop price in ``auxPrice`` and
        # sets ``orderType="STP"``.
        assert order.auxPrice == 195.0
        assert order.orderType == "STP"
        assert order.ocaGroup == "OCA-T1"
        assert order.ocaType == OCA_TYPE_CANCEL_WITH_BLOCK == 1

    def test_build_target_order_attaches_oca(self) -> None:
        order = _build_target_order(5, 210.0, "OCA-T1")
        assert isinstance(order, LimitOrder)
        assert order.action == "SELL"
        assert order.lmtPrice == 210.0
        assert order.ocaGroup == "OCA-T1"
        assert order.ocaType == 1


# ===========================================================================
# build_ib_bracket (10-12 tests + OB1/OB2/OB7/OB8).
# ===========================================================================
class TestBuildIBBracket:
    def test_happy_path_returns_bracket_with_4_legs(self) -> None:
        pending = make_pending_order()
        req = build_ib_bracket(pending, trade_id="trade-1")
        assert isinstance(req, IBBracketRequest)
        assert req.trade_id == "trade-1"
        assert req.ticker == "AAPL"
        assert req.entry.kind == "LMT_ENTRY"
        assert req.stop.kind == "STP_LOSS"
        assert req.target_r1.kind == "LMT_R1"
        assert req.target_r2.kind == "LMT_R2"

    def test_contract_is_stock_smart_usd(self) -> None:
        pending = make_pending_order(ticker="MSFT")
        req = build_ib_bracket(pending, trade_id="t-1")
        c = req.entry.contract
        assert isinstance(c, Stock)
        assert c.symbol == "MSFT"
        assert c.exchange == "SMART"
        assert c.currency == "USD"

    def test_entry_is_buy_limit_at_entry_max(self) -> None:
        pending = make_pending_order(entry_max=205.0, pivot=200.0, stop_initial=195.0)
        req = build_ib_bracket(pending, trade_id="t-1")
        assert req.entry.order.action == "BUY"
        assert req.entry.limit_price == 205.0
        assert req.entry.stop_price is None

    def test_stop_is_sell_stp_at_stop_initial(self) -> None:
        pending = make_pending_order(stop_initial=195.0)
        req = build_ib_bracket(pending, trade_id="t-1")
        assert req.stop.order.action == "SELL"
        assert req.stop.order.orderType == "STP"
        # ib_insync StopOrder uses auxPrice internally (not stopPrice).
        assert req.stop.order.auxPrice == 195.0
        assert req.stop.stop_price == 195.0  # our OrderLeg field
        assert req.stop.limit_price is None

    def test_r1_r2_are_sell_lmt_at_pivot_plus_r_and_2r(self) -> None:
        # pivot=200, stop=195 → R=5 → R1=205, R2=210.
        pending = make_pending_order(pivot=200.0, stop_initial=195.0)
        req = build_ib_bracket(pending, trade_id="t-1")
        assert req.target_r1.order.action == "SELL"
        assert req.target_r1.limit_price == pytest.approx(205.0)
        assert req.target_r2.order.action == "SELL"
        assert req.target_r2.limit_price == pytest.approx(210.0)

    def test_r1_quantity_is_half_r2_remainder(self) -> None:
        # qty = 22 → R1=11, R2=11.
        pending = make_pending_order()
        req = build_ib_bracket(pending, trade_id="t-1")
        assert req.entry.quantity == 22
        assert req.target_r1.quantity == 11
        assert req.target_r2.quantity == 11
        assert (
            req.target_r1.quantity + req.target_r2.quantity
            == req.entry.quantity
        )

    def test_odd_quantity_r1_floor_r2_remainder(self) -> None:
        # Tweak budget to get qty=23 → R1=11, R2=12.
        # budget=104.55 EUR * 1.1 fx = 115.005 USD / R=5 = 23.001 → 23.
        pending = make_pending_order(risk_budget_eur=104.55)
        req = build_ib_bracket(pending, trade_id="t-1")
        assert req.entry.quantity == 23
        assert req.target_r1.quantity == 11
        assert req.target_r2.quantity == 12

    def test_stop_r1_r2_share_oca_group_entry_standalone(self) -> None:
        pending = make_pending_order()
        req = build_ib_bracket(pending, trade_id="abcdef")
        oca = req.oca_group
        assert oca == "OCA-abcdef"
        assert req.entry.leg_oca_group == ""
        assert req.entry.order.ocaGroup == ""
        assert req.stop.leg_oca_group == oca
        assert req.stop.order.ocaGroup == oca
        assert req.target_r1.leg_oca_group == oca
        assert req.target_r1.order.ocaGroup == oca
        assert req.target_r2.leg_oca_group == oca
        assert req.target_r2.order.ocaGroup == oca

    def test_oca_type_is_cancel_with_block_on_stop_r1_r2(self) -> None:
        """OCA semantic per ORD-Q3 lock — ocaType=1."""
        pending = make_pending_order()
        req = build_ib_bracket(pending, trade_id="t-1")
        assert req.entry.order.ocaType == 0  # standalone
        assert req.stop.order.ocaType == 1
        assert req.target_r1.order.ocaType == 1
        assert req.target_r2.order.ocaType == 1

    def test_client_order_id_format_stamped_on_orderref(self) -> None:
        """OB8 — orderRef matches `{trade_id}-{leg_kind}`."""
        pending = make_pending_order()
        req = build_ib_bracket(pending, trade_id="tid-007")
        assert req.entry.client_order_id == "tid-007-LMT_ENTRY"
        assert req.entry.order.orderRef == "tid-007-LMT_ENTRY"
        assert req.stop.client_order_id == "tid-007-STP_LOSS"
        assert req.stop.order.orderRef == "tid-007-STP_LOSS"
        assert req.target_r1.client_order_id == "tid-007-LMT_R1"
        assert req.target_r1.order.orderRef == "tid-007-LMT_R1"
        assert req.target_r2.client_order_id == "tid-007-LMT_R2"
        assert req.target_r2.order.orderRef == "tid-007-LMT_R2"

    def test_ob7_oca_group_id_deterministic(self) -> None:
        """OB7 — OCA group id stable across multiple builds for same trade_id."""
        pending = make_pending_order()
        req1 = build_ib_bracket(pending, trade_id="stable-uuid")
        req2 = build_ib_bracket(pending, trade_id="stable-uuid")
        assert req1.oca_group == req2.oca_group == "OCA-stable-uuid"

    def test_ob1_entry_max_nan_falls_back_to_pivot_offset(self) -> None:
        """OB1 — entry_max NaN → fallback to pivot*(1+EPS)."""
        pending = make_pending_order(entry_max=float("nan"), pivot=200.0)
        req = build_ib_bracket(pending, trade_id="t-1")
        expected = 200.0 * (1.0 + ENTRY_PIVOT_OFFSET_EPS)
        assert req.entry.limit_price == pytest.approx(expected)
        # Sanity : not NaN.
        assert not math.isnan(req.entry.limit_price or 0)

    def test_ob2_invalid_pivot_raises(self) -> None:
        """OB2 — pivot <= 0 → OrderBuildError("invalid pivot")."""
        pending = make_pending_order(pivot=0.0, stop_initial=-1.0)
        with pytest.raises(OrderBuildError, match="invalid pivot"):
            build_ib_bracket(pending, trade_id="t-1")

    def test_invalid_r_when_stop_above_pivot_raises(self) -> None:
        pending = make_pending_order(pivot=100.0, stop_initial=105.0)
        with pytest.raises(OrderBuildError, match="invalid R"):
            build_ib_bracket(pending, trade_id="t-1")

    def test_ob3_qty_zero_raises_order_build_error(self) -> None:
        """OB3 — qty=0 (budget too small) → OrderBuildError("qty=0")."""
        # budget=0.01 EUR → qty=0.
        pending = make_pending_order(risk_budget_eur=0.01)
        with pytest.raises(OrderBuildError, match="qty=0"):
            build_ib_bracket(pending, trade_id="t-1")

    def test_qty_too_small_to_split_raises(self) -> None:
        """qty=1 cannot split into R1/R2 — raises."""
        # budget=4.5 EUR * 1.1 fx = 4.95 USD ; R=5 → qty=0 floored.
        # Need budget around R/fx to get qty=1.
        # 5/1.1 = 4.545 EUR → qty=1.
        pending = make_pending_order(risk_budget_eur=4.55)
        with pytest.raises(OrderBuildError, match="too small to split"):
            build_ib_bracket(pending, trade_id="t-1")

    def test_ob4_split_applied_to_all_prices(self) -> None:
        """OB4 — split 4-for-1 → entry/stop/R1/R2 multiplied by 4."""
        # pivot=200, stop=195 adjusted, split 4-for-1 → raw all *4.
        pending = make_pending_order(
            pivot=200.0, stop_initial=195.0, entry_max=202.0,
        )
        split = make_split_event(ratio=4.0, qty_old=1, qty_new=4)
        req = build_ib_bracket(
            pending, trade_id="t-1", splits_since_signal=(split,),
        )
        # Raw entry = 202 * 4 = 808 ; raw stop = 195 * 4 = 780 ;
        # R adjusted = 5 → raw R = 20 ; R1 raw = (200+5)*4 = 820 ;
        # R2 raw = (200+10)*4 = 840.
        assert req.entry.limit_price == pytest.approx(808.0)
        assert req.stop.stop_price == pytest.approx(780.0)
        assert req.target_r1.limit_price == pytest.approx(820.0)
        assert req.target_r2.limit_price == pytest.approx(840.0)

    def test_lot_size_100_rounds_quantity_down(self) -> None:
        """ORD-Q6 — lot_size override exercised."""
        # budget high enough to be > 100 → qty floor 22 → lot 100 = 0.
        # Use bigger budget : 1000 EUR * 1.1 / 5 = 220 → lot 100 = 200.
        pending = make_pending_order(risk_budget_eur=1000.0)
        req = build_ib_bracket(pending, trade_id="t-1", lot_size=100)
        assert req.entry.quantity == 200
        assert req.target_r1.quantity == 100
        assert req.target_r2.quantity == 100

    def test_quantity_in_order_total_quantity_matches_leg(self) -> None:
        pending = make_pending_order()
        req = build_ib_bracket(pending, trade_id="t-1")
        assert req.entry.order.totalQuantity == req.entry.quantity
        assert req.stop.order.totalQuantity == req.stop.quantity
        assert req.target_r1.order.totalQuantity == req.target_r1.quantity
        assert req.target_r2.order.totalQuantity == req.target_r2.quantity

    def test_signal_date_breakout_date_independent(self) -> None:
        pending = make_pending_order(
            signal_date=date(2026, 5, 8),
            breakout_date=date(2026, 5, 5),
        )
        # No raise even though breakout_date != signal_date.
        req = build_ib_bracket(pending, trade_id="t-1")
        assert req is not None


# ===========================================================================
# OrderLeg dataclass surface.
# ===========================================================================
class TestOrderLegDataclass:
    def test_order_leg_is_frozen(self) -> None:
        pending = make_pending_order()
        req = build_ib_bracket(pending, trade_id="t-1")
        with pytest.raises(AttributeError):
            req.entry.kind = "STP_LOSS"  # type: ignore[misc]
