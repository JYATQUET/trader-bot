"""Unit tests for trader_bot.broker.ib_paper.

Per ``brief_broker_ib_paper_v1_0.md`` §7 + Strategist lock v1.1
(L1 cancel_order int signature, L2 status 6-value Literal + 9 native
translation table).

Conventions :

* Mocks only — no real IB connection (IB-Q10 lock).
* :class:`MockIB` stateful stand-in implements :class:`IBLike`
  (IB-Q7 lock).
* CE1..CE8 cases all covered.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.broker._factories import (
    FakeAccountValue,
    FakeOrder,
    FakeOrderStatus,
    FakePortfolioItem,
    FakeTrade,
    MockIB,
    build_account_values,
    build_contract,
    build_limit_order,
    build_portfolio_item,
    make_factory,
)
from trader_bot.broker.ib_paper import (
    IBConnectionError,
    IBPaperClient,
    IBPaperConfig,
    _translate_ib_status,
)


# ---------------------------------------------------------------------------
# Helpers.
# ---------------------------------------------------------------------------
def _fast_config() -> IBPaperConfig:
    """Test-friendly config with short timeouts and no real backoff."""
    return IBPaperConfig(
        host="127.0.0.1", port=7497, client_id=42,
        connect_timeout_s=1.0, request_timeout_s=1.0,
        max_reconnect_attempts=3, reconnect_backoff_s=0.0,
    )


def _client(mock: MockIB, mode: str = "PAPER_TRADING") -> IBPaperClient:
    return IBPaperClient(
        config=_fast_config(),
        operating_mode=mode,  # type: ignore[arg-type]
        ib_factory=make_factory(mock),
    )


# ===========================================================================
# Status translation (Strategist lock L2 — 9 native -> 6 public).
# ===========================================================================
class TestTranslateIBStatus:
    def test_pending_submit_maps_to_pending_submit(self) -> None:
        assert _translate_ib_status("PendingSubmit") == "PENDING_SUBMIT"

    def test_api_pending_maps_to_pending_submit(self) -> None:
        assert _translate_ib_status("ApiPending") == "PENDING_SUBMIT"

    def test_presubmitted_maps_to_pre_submitted(self) -> None:
        assert _translate_ib_status("PreSubmitted") == "PRE_SUBMITTED"

    def test_submitted_maps_to_submitted(self) -> None:
        assert _translate_ib_status("Submitted") == "SUBMITTED"

    def test_filled_maps_to_filled(self) -> None:
        assert _translate_ib_status("Filled") == "FILLED"

    def test_cancelled_maps_to_cancelled(self) -> None:
        assert _translate_ib_status("Cancelled") == "CANCELLED"

    def test_api_cancelled_maps_to_cancelled(self) -> None:
        assert _translate_ib_status("ApiCancelled") == "CANCELLED"

    def test_pending_cancel_maps_to_cancelled(self) -> None:
        assert _translate_ib_status("PendingCancel") == "CANCELLED"

    def test_inactive_maps_to_rejected(self) -> None:
        assert _translate_ib_status("Inactive") == "REJECTED"

    def test_unknown_status_defaults_to_rejected(self) -> None:
        """Defensive fallback for any non-canonical string."""
        assert _translate_ib_status("ImpossibleStatus") == "REJECTED"
        assert _translate_ib_status("") == "REJECTED"


# ===========================================================================
# IBPaperConfig.
# ===========================================================================
class TestIBPaperConfig:
    def test_defaults(self) -> None:
        cfg = IBPaperConfig()
        assert cfg.host == "127.0.0.1"
        assert cfg.port == 7497  # TWS paper default (IB-Q1)
        assert cfg.client_id == 42  # IB-Q2
        assert cfg.max_reconnect_attempts == 3

    def test_from_yaml(self, tmp_path: Path) -> None:
        yaml_path = tmp_path / "broker_test.yaml"
        yaml_path.write_text(
            "connection:\n"
            "  host: 192.168.1.10\n"
            "  port: 4002\n"
            "  client_id: 99\n"
            "  connect_timeout_s: 20.0\n"
            "  request_timeout_s: 10.0\n"
            "retry:\n"
            "  max_reconnect_attempts: 5\n"
            "  reconnect_backoff_s: 1.5\n",
            encoding="utf-8",
        )
        cfg = IBPaperConfig.from_yaml(yaml_path)
        assert cfg.host == "192.168.1.10"
        assert cfg.port == 4002
        assert cfg.client_id == 99
        assert cfg.max_reconnect_attempts == 5
        assert cfg.reconnect_backoff_s == 1.5

    def test_from_yaml_empty_uses_defaults(self, tmp_path: Path) -> None:
        yaml_path = tmp_path / "broker_empty.yaml"
        yaml_path.write_text("", encoding="utf-8")
        cfg = IBPaperConfig.from_yaml(yaml_path)
        assert cfg.port == 7497  # falls back to default

    def test_repository_yaml_loadable(self) -> None:
        """The shipped ``configs/broker_ib_paper.yaml`` parses cleanly."""
        cfg = IBPaperConfig.from_yaml("configs/broker_ib_paper.yaml")
        assert cfg.port == 7497
        assert cfg.client_id == 42


# ===========================================================================
# IBPaperClient init (CE1 + CE2 — GF-2 trigger).
# ===========================================================================
class TestIBPaperClientInit:
    def test_init_paper_mode_accepted(self) -> None:
        mock = MockIB()
        client = _client(mock, mode="PAPER_TRADING")
        assert client is not None

    def test_init_backtest_mode_accepted_but_connect_refuses(self) -> None:
        """BACKTEST mode is tolerated at init (defensive) but connect()
        refuses (second line of defence)."""
        mock = MockIB()
        client = _client(mock, mode="BACKTEST")
        with pytest.raises(IBConnectionError, match="BACKTEST"):
            client.connect()

    def test_ce1_refuses_live_mode_at_init(self) -> None:
        """CE1 — GF-2 trigger: refuses LIVE mode."""
        with pytest.raises(ValueError, match="paper trading only"):
            IBPaperClient(
                config=_fast_config(),
                operating_mode="LIVE",  # type: ignore[arg-type]
            )

    def test_ce2_refuses_pilot_mode_at_init(self) -> None:
        """CE2 — GF-2 trigger: refuses PILOT mode."""
        with pytest.raises(ValueError, match="paper trading only"):
            IBPaperClient(
                config=_fast_config(),
                operating_mode="PILOT",  # type: ignore[arg-type]
            )

    def test_init_with_custom_ib_factory(self) -> None:
        mock = MockIB()
        client = _client(mock)
        # Factory not yet invoked (lazy until connect).
        assert client._ib is None  # type: ignore[attr-defined]


# ===========================================================================
# Connect / disconnect.
# ===========================================================================
class TestConnect:
    def test_connect_success_first_attempt(self) -> None:
        mock = MockIB()
        client = _client(mock)
        client.connect()
        assert mock.isConnected()
        assert client.is_connected()

    def test_ce3_connect_refused_after_retries_raises(self) -> None:
        """CE3 — connect fails 3/3 → IBConnectionError."""
        mock = MockIB()
        mock.connect_fail_count = 3
        client = _client(mock)
        with pytest.raises(IBConnectionError, match="after 3 attempts"):
            client.connect()

    def test_ce4_reconnect_succeeds_after_one_retry(self) -> None:
        """CE4 — first call fails, second succeeds."""
        mock = MockIB()
        mock.connect_fail_count = 1
        client = _client(mock)
        client.connect()  # should not raise
        assert client.is_connected()

    def test_connect_idempotent_if_already_connected(self) -> None:
        """IB-Q8 — connect() no-op when already connected."""
        mock = MockIB()
        client = _client(mock)
        client.connect()
        before = mock._connect_calls  # type: ignore[attr-defined]
        client.connect()  # no-op
        assert mock._connect_calls == before  # type: ignore[attr-defined]


class TestDisconnect:
    def test_disconnect_idempotent(self) -> None:
        mock = MockIB()
        client = _client(mock)
        client.connect()
        client.disconnect()
        client.disconnect()  # idempotent — no exception
        assert not client.is_connected()

    def test_disconnect_when_never_connected_no_raise(self) -> None:
        mock = MockIB()
        client = _client(mock)
        # Never connected.
        client.disconnect()  # no-op, no exception


# ===========================================================================
# place_order.
# ===========================================================================
class TestPlaceOrder:
    def test_place_order_submitted_returns_result(self) -> None:
        mock = MockIB()
        client = _client(mock)
        client.connect()
        result = client.place_order(
            build_contract("AAPL"), build_limit_order(),
            client_order_id="t-1",
        )
        assert result.client_order_id == "t-1"
        assert result.status == "SUBMITTED"
        assert result.ib_order_id > 0

    def test_place_order_filled_carries_avg_fill_price(self) -> None:
        mock = MockIB()
        mock.next_order_status = "Filled"
        client = _client(mock)
        client.connect()
        result = client.place_order(
            build_contract(), build_limit_order(quantity=10, price=200.0),
            client_order_id="t-fill",
        )
        assert result.status == "FILLED"
        assert result.filled_quantity == 10
        assert result.avg_fill_price == 200.0

    def test_ce5_place_order_rejected_returns_result_with_reason(self) -> None:
        """CE5 — REJECTED status mapped, reject_reason populated."""
        mock = MockIB()
        mock.next_order_status = "Inactive"
        mock.next_order_log_msg = "Margin check failed: insufficient funds"
        client = _client(mock)
        client.connect()
        result = client.place_order(
            build_contract(), build_limit_order(),
            client_order_id="t-rej",
        )
        assert result.status == "REJECTED"
        assert result.reject_reason is not None
        assert "Margin check failed" in result.reject_reason

    def test_ce6_place_order_replays_on_drop(self) -> None:
        """CE6 — mid-call drop triggers one replay then succeeds."""
        mock = MockIB()
        mock.placeOrder_drops_first = True
        client = _client(mock)
        client.connect()
        result = client.place_order(
            build_contract(), build_limit_order(),
            client_order_id="t-replay",
        )
        # First placeOrder dropped, second replay succeeded.
        assert mock._placeOrder_calls == 2  # type: ignore[attr-defined]
        assert result.status == "SUBMITTED"

    def test_place_order_stamps_order_ref_with_client_order_id(self) -> None:
        mock = MockIB()
        client = _client(mock)
        client.connect()
        order = build_limit_order()
        client.place_order(
            build_contract(), order, client_order_id="t-ref-check",
        )
        assert order.orderRef == "t-ref-check"

    def test_place_order_requires_connection(self) -> None:
        mock = MockIB()
        client = _client(mock)
        # Never connected.
        with pytest.raises(IBConnectionError, match="active IB connection"):
            client.place_order(
                build_contract(), build_limit_order(),
                client_order_id="t-no-conn",
            )


# ===========================================================================
# cancel_order (Strategist lock L1 — int signature).
# ===========================================================================
class TestCancelOrder:
    def test_cancel_pending_returns_true(self) -> None:
        mock = MockIB()
        client = _client(mock)
        client.connect()
        result = client.place_order(
            build_contract(), build_limit_order(),
            client_order_id="t-pending",
        )
        ok = client.cancel_order(result.ib_order_id)
        assert ok is True

    def test_ce7_cancel_already_filled_returns_false(self) -> None:
        """CE7 — cancel a non-open order returns False (lookup miss)."""
        mock = MockIB()
        mock.next_order_status = "Filled"
        client = _client(mock)
        client.connect()
        result = client.place_order(
            build_contract(), build_limit_order(),
            client_order_id="t-fill",
        )
        # FILLED → not in openTrades → lookup returns None → False.
        ok = client.cancel_order(result.ib_order_id)
        assert ok is False

    def test_cancel_unknown_id_returns_false(self) -> None:
        mock = MockIB()
        client = _client(mock)
        client.connect()
        ok = client.cancel_order(999_999)
        assert ok is False

    def test_cancel_requires_connection(self) -> None:
        mock = MockIB()
        client = _client(mock)
        with pytest.raises(IBConnectionError):
            client.cancel_order(123)


class TestReconnectOnce:
    def test_place_order_replay_failure_raises_after_reconnect_fails(self) -> None:
        """If reconnect itself fails during replay, raise IBConnectionError."""
        mock = MockIB()
        # First connect OK; placeOrder drops first call; reconnect_once
        # then fails -> reconnect connect() raises -> IBConnectionError.
        client = _client(mock)
        client.connect()
        mock.placeOrder_drops_first = True
        # Make subsequent connect attempt fail.
        mock.connect_fail_count = 99  # any future connect() will fail
        with pytest.raises(IBConnectionError, match="reconnect_once failed"):
            client.place_order(
                build_contract(), build_limit_order(),
                client_order_id="t-reconnect-fail",
            )


# ===========================================================================
# Getters.
# ===========================================================================
class TestGetters:
    def test_get_positions_returns_snapshots(self) -> None:
        mock = MockIB()
        mock.set_portfolio([
            build_portfolio_item("AAPL", 100.0, 190.0, 198.0, 0.0, 800.0),
            build_portfolio_item("MSFT", 50.0, 400.0, 410.0, 100.0, 500.0),
        ])
        client = _client(mock)
        client.connect()
        snapshots = client.get_positions()
        assert len(snapshots) == 2
        aapl = snapshots[0]
        assert aapl.ticker == "AAPL"
        assert aapl.quantity == 100
        assert aapl.market_value == pytest.approx(100.0 * 198.0)
        assert aapl.unrealized_pnl == 800.0

    def test_ce8_no_positions_returns_empty_tuple(self) -> None:
        """CE8 — no portfolio items → empty tuple."""
        mock = MockIB()
        client = _client(mock)
        client.connect()
        assert client.get_positions() == ()

    def test_get_open_orders_returns_placement_results(self) -> None:
        mock = MockIB()
        client = _client(mock)
        client.connect()
        client.place_order(
            build_contract("AAPL"), build_limit_order(),
            client_order_id="t-1",
        )
        client.place_order(
            build_contract("MSFT"), build_limit_order(quantity=25, price=400.0),
            client_order_id="t-2",
        )
        opens = client.get_open_orders()
        assert len(opens) == 2
        ids = {r.client_order_id for r in opens}
        assert ids == {"t-1", "t-2"}

    def test_get_open_orders_excludes_terminal(self) -> None:
        mock = MockIB()
        mock.next_order_status = "Filled"
        client = _client(mock)
        client.connect()
        client.place_order(
            build_contract(), build_limit_order(),
            client_order_id="t-fill",
        )
        # FILLED is terminal → openTrades excludes it.
        assert client.get_open_orders() == ()

    def test_get_account_summary_returns_filled_dataclass(self) -> None:
        mock = MockIB()
        mock.set_account_values(build_account_values(
            nlv=12_345.67, available=5_000.0, buying_power=20_000.0,
            cash=1_500.0, account="DU000999",
        ))
        client = _client(mock)
        client.connect()
        summary = client.get_account_summary()
        assert summary.account_id == "DU000999"
        assert summary.net_liquidation_usd == pytest.approx(12_345.67)
        assert summary.buying_power_usd == pytest.approx(20_000.0)
        assert summary.cash_balance_usd == pytest.approx(1_500.0)

    def test_account_summary_safe_float_on_garbage(self) -> None:
        """Defensive: non-numeric value strings collapse to 0.0."""
        mock = MockIB()
        mock.set_account_values([
            FakeAccountValue("DU0", "NetLiquidation", "not_a_number"),
            FakeAccountValue("DU0", "BuyingPower", ""),
        ])
        client = _client(mock)
        client.connect()
        summary = client.get_account_summary()
        assert summary.net_liquidation_usd == 0.0
        assert summary.buying_power_usd == 0.0


# ===========================================================================
# Context manager.
# ===========================================================================
class TestContextManager:
    def test_with_block_connects_and_disconnects(self) -> None:
        mock = MockIB()
        with _client(mock) as client:
            assert client.is_connected()
        assert not mock.isConnected()


# ===========================================================================
# Trade -> IBPlacementResult mapping edge cases.
# ===========================================================================
class TestTradeMappingEdgeCases:
    def test_rejected_without_log_has_no_reject_reason(self) -> None:
        """REJECTED status with empty log → reject_reason=None."""
        mock = MockIB()
        mock.next_order_status = "Inactive"
        mock.next_order_log_msg = ""  # explicitly empty
        client = _client(mock)
        client.connect()
        result = client.place_order(
            build_contract(), build_limit_order(),
            client_order_id="t-rej-no-log",
        )
        assert result.status == "REJECTED"
        assert result.reject_reason is None

    def test_open_orders_order_ref_missing_uses_empty_str(self) -> None:
        """If a Trade's order has no orderRef, fall back to empty client_order_id."""
        mock = MockIB()
        # Manually inject a Trade with empty orderRef.
        trade = FakeTrade(
            contract=build_contract("FOO"),
            order=FakeOrder(orderId=1, permId=1, orderRef=""),
            orderStatus=FakeOrderStatus(status="Submitted", permId=1),
        )
        mock._trades.append(trade)  # type: ignore[attr-defined]
        client = _client(mock)
        client.connect()
        opens = client.get_open_orders()
        assert len(opens) == 1
        assert opens[0].client_order_id == ""

    def test_portfolio_item_missing_symbol_falls_back_to_empty(self) -> None:
        """Defensive: a PortfolioItem with no symbol → ticker=""."""
        mock = MockIB()
        item = FakePortfolioItem(contract=build_contract(""))
        mock.set_portfolio([item])
        client = _client(mock)
        client.connect()
        snaps = client.get_positions()
        assert snaps[0].ticker == ""
