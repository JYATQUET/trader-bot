"""Test factories for module 15 broker tests.

Stateful :class:`MockIB` implementing :class:`IBLike` Protocol + minimal
Contract / Order / Trade / OrderStatus / PortfolioItem stand-ins. Per
engagement #1 (symbolique) + IB-Q7 lock (MockIB dédié, pas MagicMock).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


# ---------------------------------------------------------------------------
# Stand-in dataclasses mimicking ib_insync surface.
# ---------------------------------------------------------------------------
@dataclass
class FakeContract:
    """Minimal Contract stand-in (symbol + secType + exchange + currency)."""

    symbol: str
    secType: str = "STK"  # noqa: N815 — ib_insync naming convention
    exchange: str = "SMART"
    currency: str = "USD"


@dataclass
class FakeOrder:
    """Minimal Order stand-in."""

    action: str = "BUY"
    totalQuantity: int = 0  # noqa: N815
    lmtPrice: float = 0.0  # noqa: N815
    orderId: int = 0  # noqa: N815
    permId: int = 0  # noqa: N815
    orderRef: str = ""  # noqa: N815


@dataclass
class FakeOrderStatus:
    """Stand-in for ``ib_insync.OrderStatus``."""

    status: str = "PendingSubmit"
    filled: float = 0.0
    remaining: float = 0.0
    avgFillPrice: float = 0.0  # noqa: N815
    permId: int = 0  # noqa: N815


@dataclass
class FakeTradeLogEntry:
    """Minimal TradeLogEntry stand-in (message field only)."""

    message: str = ""


@dataclass
class FakeTrade:
    """Stand-in for ``ib_insync.Trade``."""

    contract: FakeContract
    order: FakeOrder
    orderStatus: FakeOrderStatus  # noqa: N815
    log: list[FakeTradeLogEntry] = field(default_factory=list)


@dataclass
class FakePortfolioItem:
    """Stand-in for ``ib_insync.PortfolioItem``."""

    contract: FakeContract
    position: float = 0.0
    averageCost: float = 0.0  # noqa: N815
    marketPrice: float = 0.0  # noqa: N815
    marketValue: float = 0.0  # noqa: N815
    unrealizedPNL: float = 0.0  # noqa: N815
    realizedPNL: float = 0.0  # noqa: N815
    account: str = "DU000001"


@dataclass
class FakeAccountValue:
    """Stand-in for ``ib_insync.AccountValue``."""

    account: str
    tag: str
    value: str
    currency: str = "USD"
    modelCode: str = ""  # noqa: N815


# ---------------------------------------------------------------------------
# MockIB — stateful in-memory IB stand-in.
# ---------------------------------------------------------------------------
class MockIB:
    """Stateful IB stand-in implementing :class:`IBLike`.

    Tracks placed trades, portfolio items, and account values. Provides
    knobs to simulate connection failures (``connect_fail_count``),
    rejections (``next_order_status``), and disconnects mid-call
    (``placeOrder_drops_first``).
    """

    def __init__(self) -> None:
        self._connected = False
        self._trades: list[FakeTrade] = []
        self._portfolio: list[FakePortfolioItem] = []
        self._account_values: list[FakeAccountValue] = []
        self._next_perm_id = 1000
        # Knobs.
        self.connect_fail_count = 0  # int — how many connect() should fail
        self._connect_calls = 0
        self.next_order_status = "Submitted"  # IB native status string
        self.next_order_log_msg = ""  # populated on REJECTED to test reject_reason
        self.placeOrder_drops_first = False
        self._placeOrder_calls = 0
        self.cancelOrder_drops_first = False  # for cover replay path
        self._cancelOrder_calls = 0

    # ----- IBLike protocol ----------------------------------------
    def connect(
        self, host: str, port: int, clientId: int, timeout: float,  # noqa: N803
    ) -> None:
        self._connect_calls += 1
        if self._connect_calls <= self.connect_fail_count:
            msg = f"MockIB.connect: simulated failure (call #{self._connect_calls})"
            raise ConnectionRefusedError(msg)
        self._connected = True

    def disconnect(self) -> None:
        self._connected = False

    def isConnected(self) -> bool:  # noqa: N802
        return self._connected

    def placeOrder(self, contract: FakeContract, order: FakeOrder) -> FakeTrade:  # noqa: N802
        self._placeOrder_calls += 1
        if self.placeOrder_drops_first and self._placeOrder_calls == 1:
            self._connected = False
            msg = "MockIB.placeOrder: simulated mid-call drop"
            raise ConnectionResetError(msg)
        self._next_perm_id += 1
        perm_id = self._next_perm_id
        order.permId = perm_id
        order.orderId = perm_id
        status = self.next_order_status
        filled = float(order.totalQuantity) if status == "Filled" else 0.0
        remaining = (
            0.0 if status == "Filled" else float(order.totalQuantity)
        )
        avg_fill = float(order.lmtPrice) if filled > 0 else 0.0
        order_status = FakeOrderStatus(
            status=status, filled=filled, remaining=remaining,
            avgFillPrice=avg_fill, permId=perm_id,
        )
        log: list[FakeTradeLogEntry] = []
        if status == "Inactive" and self.next_order_log_msg:
            log.append(FakeTradeLogEntry(message=self.next_order_log_msg))
        trade = FakeTrade(
            contract=contract, order=order, orderStatus=order_status, log=log,
        )
        self._trades.append(trade)
        return trade

    def cancelOrder(self, order: FakeOrder) -> FakeTrade | None:  # noqa: N802
        self._cancelOrder_calls += 1
        if self.cancelOrder_drops_first and self._cancelOrder_calls == 1:
            self._connected = False
            msg = "MockIB.cancelOrder: simulated mid-call drop"
            raise ConnectionResetError(msg)
        for trade in self._trades:
            if trade.order.permId == order.permId:
                trade.orderStatus = FakeOrderStatus(
                    status="Cancelled",
                    filled=trade.orderStatus.filled,
                    remaining=trade.orderStatus.remaining,
                    avgFillPrice=trade.orderStatus.avgFillPrice,
                    permId=order.permId,
                )
                return trade
        return None  # pragma: no cover — defensive

    def portfolio(self) -> list[FakePortfolioItem]:
        return list(self._portfolio)

    def openTrades(self) -> list[FakeTrade]:  # noqa: N802
        return [
            t for t in self._trades
            if t.orderStatus.status not in {"Filled", "Cancelled", "ApiCancelled"}
        ]

    def accountSummary(self, account: str = "") -> list[FakeAccountValue]:  # noqa: N802
        return list(self._account_values)

    # ----- Test helpers -------------------------------------------
    def set_portfolio(self, items: list[FakePortfolioItem]) -> None:
        self._portfolio = list(items)

    def set_account_values(self, vals: list[FakeAccountValue]) -> None:
        self._account_values = list(vals)


# ---------------------------------------------------------------------------
# Builders.
# ---------------------------------------------------------------------------
def build_contract(symbol: str = "AAPL") -> FakeContract:
    return FakeContract(symbol=symbol)


def build_limit_order(
    action: str = "BUY", quantity: int = 100, price: float = 195.50,
) -> FakeOrder:
    return FakeOrder(action=action, totalQuantity=quantity, lmtPrice=price)


def build_portfolio_item(
    symbol: str = "AAPL",
    quantity: float = 100.0,
    avg_cost: float = 190.0,
    market_price: float = 198.0,
    realized_pnl: float = 0.0,
    unrealized_pnl: float = 800.0,
) -> FakePortfolioItem:
    return FakePortfolioItem(
        contract=build_contract(symbol),
        position=quantity, averageCost=avg_cost,
        marketPrice=market_price,
        marketValue=quantity * market_price,
        unrealizedPNL=unrealized_pnl,
        realizedPNL=realized_pnl,
    )


def build_account_values(
    *,
    nlv: float = 100_000.0,
    available: float = 50_000.0,
    buying_power: float = 200_000.0,
    cash: float = 30_000.0,
    account: str = "DU000001",
) -> list[FakeAccountValue]:
    return [
        FakeAccountValue(account, "NetLiquidation", f"{nlv:.2f}"),
        FakeAccountValue(account, "AvailableFunds", f"{available:.2f}"),
        FakeAccountValue(account, "BuyingPower", f"{buying_power:.2f}"),
        FakeAccountValue(account, "TotalCashValue", f"{cash:.2f}"),
    ]


def make_factory(mock: MockIB) -> Any:
    """Return a factory closure suitable for ``IBPaperClient(ib_factory=...)``."""
    def _factory() -> Any:
        return mock
    return _factory


# ---------------------------------------------------------------------------
# Module 16 builders — PendingOrder + SplitEvent.
# ---------------------------------------------------------------------------
from datetime import date as _date  # noqa: E402

from trader_bot.strategy.types import PendingOrder, SplitEvent  # noqa: E402


def make_pending_order(
    *,
    ticker: str = "AAPL",
    signal_date: _date = _date(2026, 5, 8),
    breakout_date: _date | None = None,
    pivot: float = 200.0,
    stop_initial: float = 195.0,
    entry_max: float = 202.0,
    score: float = 80.0,
    risk_budget_eur: float = 100.0,
    fx_rate_usd_per_eur: float = 1.1,
) -> PendingOrder:
    """Build a realistic PendingOrder for module 16 tests.

    Defaults give R = pivot - stop_initial = 5.0 USD, budget 100 EUR
    x 1.1 fx = 110 USD, qty = floor(110 / 5) = 22 shares.
    """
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


def make_split_event(
    *,
    split_date: _date = _date(2026, 5, 10),
    ratio: float = 2.0,
    qty_old: int = 1,
    qty_new: int = 2,
) -> SplitEvent:
    """Build a SplitEvent for adjusted_to_raw_price tests.

    Default = 2-for-1 split (ratio=2).
    """
    return SplitEvent(
        split_date=split_date, ratio=ratio,
        qty_old=qty_old, qty_new=qty_new,
    )
