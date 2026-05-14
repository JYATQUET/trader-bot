"""IBKR paper account broker façade — Phase 4 module 15.

Per ``docs/briefs/brief_broker_ib_paper_v1_0.md`` v1.0 + Strategist
lock v1.1 (L1 ``cancel_order(ib_order_id: int)`` internal lookup,
L2 ``OrderStatus`` 6-value Literal + ``_translate_ib_status`` helper).

This is a **thin façade** around :mod:`ib_insync`. No business logic
lives here — see module 16 (``broker/orders.py``) for
``StrategyOrder → IB Order`` conversion. The module 15 surface :

* :class:`IBPaperConfig` — connection params (loadable from YAML).
* :class:`IBPlacementResult` — structured outcome of ``place_order``.
* :class:`IBPositionSnapshot` — one open position (from
  ``ib.portfolio()`` — full P&L view, per Round 2 §6.2 note).
* :class:`IBAccountSummary` — NLV / buying power / cash.
* :class:`IBConnectionError` — raised on definitive connect failure.
* :class:`IBPaperClient` — primitives client.
* :class:`IBLike` — ``Protocol`` for mocking in tests.

Mode safety (GF-2 trigger Phase 4) : ``IBPaperClient.__init__``
**refuses to instantiate** when ``operating_mode != "PAPER_TRADING"``
— locked CLAUDE.md "Pas de connexion à un compte IBKR live".
``connect()`` performs a second defensive check.

All public methods raise :class:`IBConnectionError` on definitive
connection failure ; other IB errors (REJECTED orders, etc.) are
returned in the response dataclass.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Protocol

import yaml

from trader_bot.state.types import OperatingMode
from trader_bot.utils.logging import logger

# ---------------------------------------------------------------------------
# Public type aliases (Strategist lock L2 — 6-value Literal).
# ---------------------------------------------------------------------------
OrderStatus = Literal[
    "SUBMITTED",
    "PENDING_SUBMIT",
    "PRE_SUBMITTED",
    "FILLED",
    "CANCELLED",
    "REJECTED",
]

# ``OperatingMode`` is now imported below from
# :mod:`trader_bot.state.types` (Phase 6+ DEC-029). The four-value
# Literal alias is the single source of truth ; this module's
# constructor accepts ``PAPER_TRADING`` and ``BACKTEST`` and refuses
# the other two via runtime check below.


# ---------------------------------------------------------------------------
# Errors.
# ---------------------------------------------------------------------------
class IBConnectionError(RuntimeError):
    """Raised when the IB connection cannot be established after the
    configured number of retries."""


# ---------------------------------------------------------------------------
# Dataclasses.
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class IBPaperConfig:
    """Connection parameters for IBKR paper trading."""

    host: str = "127.0.0.1"
    port: int = 7497
    client_id: int = 42
    connect_timeout_s: float = 10.0
    request_timeout_s: float = 5.0
    max_reconnect_attempts: int = 3
    reconnect_backoff_s: float = 2.0

    @classmethod
    def from_yaml(cls, path: str | Path) -> IBPaperConfig:
        """Load config from ``configs/broker_ib_paper.yaml`` (or override).

        Missing keys fall back to the dataclass defaults (instantiated
        once via ``cls()`` so that ``slots=True`` doesn't expose the
        member descriptors at class level).
        """
        defaults = cls()
        payload = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        conn = payload.get("connection", {})
        retry = payload.get("retry", {})
        return cls(
            host=conn.get("host", defaults.host),
            port=int(conn.get("port", defaults.port)),
            client_id=int(conn.get("client_id", defaults.client_id)),
            connect_timeout_s=float(
                conn.get("connect_timeout_s", defaults.connect_timeout_s),
            ),
            request_timeout_s=float(
                conn.get("request_timeout_s", defaults.request_timeout_s),
            ),
            max_reconnect_attempts=int(
                retry.get("max_reconnect_attempts", defaults.max_reconnect_attempts),
            ),
            reconnect_backoff_s=float(
                retry.get("reconnect_backoff_s", defaults.reconnect_backoff_s),
            ),
        )


@dataclass(frozen=True, slots=True)
class IBPlacementResult:
    """Outcome of a ``place_order`` / ``get_open_orders`` call.

    Per Strategist lock L2, ``status`` is one of 6 values normalised
    from ib_insync's 9 native states.
    """

    client_order_id: str
    ib_order_id: int
    status: OrderStatus
    avg_fill_price: float | None
    filled_quantity: int
    remaining_quantity: int
    reject_reason: str | None


@dataclass(frozen=True, slots=True)
class IBPositionSnapshot:
    """One open position as seen by IB at fetch time.

    Per Round 2 §6.2 : derived from ``ib.portfolio() -> List[PortfolioItem]``
    (not ``ib.positions()`` which only has account/contract/position/avgCost).
    """

    ticker: str
    quantity: int
    avg_cost: float
    market_value: float
    realized_pnl: float
    unrealized_pnl: float


@dataclass(frozen=True, slots=True)
class IBAccountSummary:
    """Account-level metrics fetched on demand."""

    account_id: str
    net_liquidation_usd: float
    available_funds_usd: float
    buying_power_usd: float
    cash_balance_usd: float
    timestamp: datetime


# ---------------------------------------------------------------------------
# Adapter Protocol (for dependency injection in tests).
# ---------------------------------------------------------------------------
class IBLike(Protocol):  # pragma: no cover — Protocol stubs only
    """Minimal subset of ``ib_insync.IB`` consumed by :class:`IBPaperClient`."""

    def connect(
        self, host: str, port: int, clientId: int, timeout: float,  # noqa: N803
    ) -> None: ...

    def disconnect(self) -> None: ...

    def isConnected(self) -> bool: ...  # noqa: N802

    def placeOrder(self, contract: Any, order: Any) -> Any: ...  # noqa: N802

    def cancelOrder(self, order: Any) -> Any: ...  # noqa: N802

    def portfolio(self) -> list[Any]: ...

    def openTrades(self) -> list[Any]: ...  # noqa: N802

    def accountSummary(self, account: str = "") -> list[Any]: ...  # noqa: N802


# ---------------------------------------------------------------------------
# Status translation table (Strategist lock L2).
# ---------------------------------------------------------------------------
_IB_STATUS_MAP: dict[str, OrderStatus] = {
    # PENDING_SUBMIT bucket (order not yet acknowledged by IB).
    "PendingSubmit": "PENDING_SUBMIT",
    "ApiPending": "PENDING_SUBMIT",
    # PRE_SUBMITTED bucket (order accepted, waiting validation).
    "PreSubmitted": "PRE_SUBMITTED",
    # SUBMITTED (live order resting at IB).
    "Submitted": "SUBMITTED",
    # FILLED terminal state.
    "Filled": "FILLED",
    # CANCELLED bucket (user-cancelled or pending cancel).
    "Cancelled": "CANCELLED",
    "ApiCancelled": "CANCELLED",
    "PendingCancel": "CANCELLED",
    # REJECTED (IB risk-check or contract validation failure).
    "Inactive": "REJECTED",
}


def _translate_ib_status(ib_status: str) -> OrderStatus:
    """Map an ib_insync ``OrderStatus.status`` string to our 6-value Literal.

    Per Strategist lock L2 v1.1. Unknown strings (defensive) collapse
    to ``"REJECTED"`` so callers never see undefined enums.
    """
    return _IB_STATUS_MAP.get(ib_status, "REJECTED")


# ---------------------------------------------------------------------------
# IBPaperClient.
# ---------------------------------------------------------------------------
class IBPaperClient:
    """Thin façade around ``ib_insync.IB`` for paper trading.

    Per brief §3.2 + Strategist lock v1.1 :

    * Mode-safety hard check at ``__init__`` (GF-2 trigger). Refuses
      anything but ``"PAPER_TRADING"`` (``"BACKTEST"`` accepted but
      ``connect()`` refuses defensively).
    * Connect retry policy : ``max_reconnect_attempts`` x exponential
      backoff ``reconnect_backoff_s x attempt``.
    * ``place_order`` returns :class:`IBPlacementResult` on REJECTED ;
      raises :class:`IBConnectionError` on definitive drop.
    * ``cancel_order(ib_order_id: int) -> bool`` (lock L1) looks up
      the live Order via ``openTrades()`` internally — caller never
      manipulates ib_insync objects.
    """

    def __init__(
        self,
        config: IBPaperConfig,
        operating_mode: OperatingMode,
        ib_factory: Callable[[], IBLike] | None = None,
    ) -> None:
        if operating_mode not in ("PAPER_TRADING", "BACKTEST"):
            msg = (
                f"IBPaperClient refuses operating_mode={operating_mode!r} — "
                f"CLAUDE.md immuable constraint, paper trading only "
                f"(GF-2 kill switch trigger)."
            )
            raise ValueError(msg)
        self._config = config
        self._operating_mode: OperatingMode = operating_mode
        self._ib_factory = ib_factory or _default_ib_factory
        self._ib: IBLike | None = None

    # ------------------------------------------------------------------
    # Lifecycle.
    # ------------------------------------------------------------------
    def connect(self) -> None:
        """Open connection to TWS / IB Gateway.

        Refuses to connect if ``operating_mode == "BACKTEST"`` (second
        line of defence). Retries up to ``max_reconnect_attempts`` with
        exponential backoff. Raises :class:`IBConnectionError` on
        definitive failure.
        """
        if self._operating_mode != "PAPER_TRADING":
            msg = (
                f"connect() refused: operating_mode="
                f"{self._operating_mode!r} (defensive double-check). "
                f"BACKTEST mode must not call the broker layer."
            )
            raise IBConnectionError(msg)

        if self.is_connected():
            logger.debug(
                "connect() no-op: already connected to {}:{}",
                self._config.host, self._config.port,
            )
            return

        if self._ib is None:
            self._ib = self._ib_factory()

        last_err: Exception | None = None
        for attempt in range(1, self._config.max_reconnect_attempts + 1):
            try:
                self._ib.connect(
                    host=self._config.host,
                    port=self._config.port,
                    clientId=self._config.client_id,
                    timeout=self._config.connect_timeout_s,
                )
                logger.bind(
                    event="ib_connect",
                    mode=self._operating_mode,
                    host=self._config.host,
                    port=self._config.port,
                    client_id=self._config.client_id,
                    attempt=attempt,
                ).info(
                    "IBPaperClient connected (mode=PAPER_TRADING, "
                    "host={}, port={}, client_id={}, attempt={}/{})",
                    self._config.host, self._config.port,
                    self._config.client_id, attempt,
                    self._config.max_reconnect_attempts,
                )
                return
            except Exception as err:
                last_err = err
                logger.bind(
                    event="ib_connect_retry",
                    attempt=attempt,
                    max_attempts=self._config.max_reconnect_attempts,
                    error=str(err),
                ).warning(
                    "IB connect attempt {}/{} failed: {}",
                    attempt, self._config.max_reconnect_attempts, err,
                )
                if attempt < self._config.max_reconnect_attempts:
                    time.sleep(self._config.reconnect_backoff_s * attempt)

        msg = (
            f"IB connect failed after {self._config.max_reconnect_attempts} "
            f"attempts (last error: {last_err})"
        )
        logger.bind(event="ib_connect_failed", error=str(last_err)).error(msg)
        raise IBConnectionError(msg) from last_err

    def disconnect(self) -> None:
        """Close the connection cleanly. Idempotent."""
        if self._ib is None:
            return
        with suppress(Exception):
            self._ib.disconnect()
        logger.bind(event="ib_disconnect").info("IBPaperClient disconnected.")

    def is_connected(self) -> bool:
        """True if the underlying IB instance reports an active connection."""
        if self._ib is None:
            return False
        try:
            return bool(self._ib.isConnected())
        except Exception:  # pragma: no cover - defensive
            return False

    # ------------------------------------------------------------------
    # Orders.
    # ------------------------------------------------------------------
    def place_order(
        self,
        contract: Any,
        order: Any,
        *,
        client_order_id: str,
    ) -> IBPlacementResult:
        """Submit one order to IB. Returns structured outcome.

        On connection drop mid-call: try reconnect once, replay.
        If still fails, raise :class:`IBConnectionError`.
        """
        ib = self._require_connected("place_order")
        # Stamp client_order_id onto the order's orderRef so it shows in
        # IB audit trail (idempotency support — caller-managed perm).
        with suppress(AttributeError):
            order.orderRef = client_order_id

        try:
            trade = ib.placeOrder(contract, order)
        except Exception as err:
            logger.bind(
                event="ib_place_order_drop",
                client_order_id=client_order_id,
                error=str(err),
            ).warning("place_order drop, attempting one replay: {}", err)
            self._reconnect_once()
            ib = self._require_connected("place_order_replay")
            trade = ib.placeOrder(contract, order)

        result = _trade_to_placement_result(trade, client_order_id)
        logger.bind(
            event="ib_place_order",
            client_order_id=client_order_id,
            ib_order_id=result.ib_order_id,
            status=result.status,
        ).info(
            "place_order client_order_id={} ib_order_id={} status={}",
            client_order_id, result.ib_order_id, result.status,
        )
        return result

    def cancel_order(self, ib_order_id: int) -> bool:
        """Cancel an open order by IB ``permId``. Returns True if IB
        acknowledged the cancel, False if the order is already terminal
        or not found (Strategist lock L1).

        Raises :class:`IBConnectionError` on connection drop.
        """
        ib = self._require_connected("cancel_order")
        target_order = None
        for trade in ib.openTrades():
            order_obj = getattr(trade, "order", None)
            if order_obj is None:
                continue
            if getattr(order_obj, "permId", None) == ib_order_id:
                target_order = order_obj
                break
        if target_order is None:
            logger.bind(
                event="ib_cancel_order_not_found",
                ib_order_id=ib_order_id,
            ).info(
                "cancel_order: ib_order_id={} not found among open trades "
                "(already terminal?)", ib_order_id,
            )
            return False
        try:
            ib.cancelOrder(target_order)
        except Exception as err:  # pragma: no cover - defensive
            logger.bind(
                event="ib_cancel_order_drop", error=str(err),
            ).warning("cancel_order drop: {}", err)
            self._reconnect_once()
            ib = self._require_connected("cancel_order_replay")
            ib.cancelOrder(target_order)
        logger.bind(
            event="ib_cancel_order", ib_order_id=ib_order_id,
        ).info("cancel_order: ib_order_id={} acknowledged.", ib_order_id)
        return True

    # ------------------------------------------------------------------
    # Getters.
    # ------------------------------------------------------------------
    def get_positions(self) -> tuple[IBPositionSnapshot, ...]:
        """Fetch all open positions (via ``ib.portfolio()``).

        Round 2 §6.2 : ``portfolio()`` carries market_value /
        unrealizedPNL / realizedPNL which ``positions()`` lacks.
        """
        ib = self._require_connected("get_positions")
        items = ib.portfolio()
        snapshots = tuple(_portfolio_item_to_snapshot(item) for item in items)
        logger.bind(
            event="ib_get_positions", count=len(snapshots),
        ).info(
            "get_positions: {} open position(s): {}",
            len(snapshots), [s.ticker for s in snapshots],
        )
        return snapshots

    def get_open_orders(self) -> tuple[IBPlacementResult, ...]:
        """Fetch all open (non-terminal) orders via ``ib.openTrades()``.

        Round 2 §6.3 : ``openTrades()`` carries OrderStatus + fills,
        which ``openOrders()`` (List[Order]) doesn't.
        """
        ib = self._require_connected("get_open_orders")
        trades = ib.openTrades()
        results = tuple(
            _trade_to_placement_result(
                trade,
                getattr(trade.order, "orderRef", "") or "",
            )
            for trade in trades
        )
        logger.bind(
            event="ib_get_open_orders", count=len(results),
        ).info("get_open_orders: {} open order(s).", len(results))
        return results

    def get_account_summary(self) -> IBAccountSummary:
        """Fetch account-level metrics (NLV / buying power / cash)."""
        ib = self._require_connected("get_account_summary")
        rows = ib.accountSummary()
        # Unroll the (tag, value) list — see ib_insync.AccountValue.
        by_tag: dict[str, str] = {}
        account_id = ""
        for row in rows:
            tag = getattr(row, "tag", "")
            by_tag[tag] = getattr(row, "value", "")
            if not account_id:
                account_id = getattr(row, "account", "")
        summary = IBAccountSummary(
            account_id=account_id,
            net_liquidation_usd=_safe_float(by_tag.get("NetLiquidation", "0")),
            available_funds_usd=_safe_float(by_tag.get("AvailableFunds", "0")),
            buying_power_usd=_safe_float(by_tag.get("BuyingPower", "0")),
            cash_balance_usd=_safe_float(by_tag.get("TotalCashValue", "0")),
            timestamp=datetime.now(UTC),
        )
        logger.bind(
            event="ib_get_account_summary",
            account_id=summary.account_id,
            nlv=summary.net_liquidation_usd,
            buying_power=summary.buying_power_usd,
        ).info(
            "get_account_summary: account={} nlv={:.2f} buying_power={:.2f}",
            summary.account_id, summary.net_liquidation_usd,
            summary.buying_power_usd,
        )
        return summary

    # ------------------------------------------------------------------
    # Context manager.
    # ------------------------------------------------------------------
    def __enter__(self) -> IBPaperClient:
        self.connect()
        return self

    def __exit__(self, *exc: object) -> None:
        self.disconnect()

    # ------------------------------------------------------------------
    # Private helpers.
    # ------------------------------------------------------------------
    def _require_connected(self, action: str) -> IBLike:
        if self._ib is None or not self.is_connected():
            msg = f"{action} requires an active IB connection (call connect() first)"
            raise IBConnectionError(msg)
        return self._ib

    def _reconnect_once(self) -> None:
        with suppress(Exception):
            self.disconnect()
        if self._ib is None:
            self._ib = self._ib_factory()
        try:
            self._ib.connect(
                host=self._config.host,
                port=self._config.port,
                clientId=self._config.client_id,
                timeout=self._config.connect_timeout_s,
            )
        except Exception as err:
            msg = f"reconnect_once failed: {err}"
            raise IBConnectionError(msg) from err


# ---------------------------------------------------------------------------
# Helpers.
# ---------------------------------------------------------------------------
def _default_ib_factory() -> IBLike:  # pragma: no cover — exercised in production only
    """Default factory yielding ``ib_insync.IB()``.

    Lazy-imported so the package remains importable even on hosts
    where ib_insync native deps are missing (cohérent pattern
    weasyprint Phase 3b R3-D2). Coverage skip: instantiating a real
    ``IB()`` requires a live TWS / IB Gateway, out of unit-test scope
    (IB-Q10 lock).
    """
    from ib_insync import IB  # noqa: PLC0415

    return IB()  # type: ignore[return-value]


def _trade_to_placement_result(trade: Any, client_order_id: str) -> IBPlacementResult:
    """Map an ``ib_insync.Trade`` to :class:`IBPlacementResult`."""
    order = getattr(trade, "order", None)
    status_obj = getattr(trade, "orderStatus", None)
    ib_order_id = int(getattr(order, "permId", 0) or 0)
    ib_status = getattr(status_obj, "status", "") or ""
    mapped_status = _translate_ib_status(ib_status)
    filled = int(float(getattr(status_obj, "filled", 0) or 0))
    remaining = int(float(getattr(status_obj, "remaining", 0) or 0))
    avg_price_raw = getattr(status_obj, "avgFillPrice", 0.0) or 0.0
    avg_fill_price = float(avg_price_raw) if filled > 0 else None
    reject_reason = None
    if mapped_status == "REJECTED":
        log = getattr(trade, "log", None) or ()
        # ib_insync TradeLogEntry has .message free-text.
        for entry in reversed(list(log)):
            msg = getattr(entry, "message", "") or ""
            if msg:
                reject_reason = msg
                break
    return IBPlacementResult(
        client_order_id=client_order_id,
        ib_order_id=ib_order_id,
        status=mapped_status,
        avg_fill_price=avg_fill_price,
        filled_quantity=filled,
        remaining_quantity=remaining,
        reject_reason=reject_reason,
    )


def _portfolio_item_to_snapshot(item: Any) -> IBPositionSnapshot:
    """Map an ``ib_insync.PortfolioItem`` to :class:`IBPositionSnapshot`."""
    contract = getattr(item, "contract", None)
    ticker = getattr(contract, "symbol", "") or ""
    return IBPositionSnapshot(
        ticker=ticker,
        quantity=int(float(getattr(item, "position", 0) or 0)),
        avg_cost=float(getattr(item, "averageCost", 0.0) or 0.0),
        market_value=float(getattr(item, "marketValue", 0.0) or 0.0),
        realized_pnl=float(getattr(item, "realizedPNL", 0.0) or 0.0),
        unrealized_pnl=float(getattr(item, "unrealizedPNL", 0.0) or 0.0),
    )


def _safe_float(value: str) -> float:
    """Coerce a string to float ; return ``0.0`` on failure (defensive)."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


__all__ = [
    "IBAccountSummary",
    "IBConnectionError",
    "IBLike",
    "IBPaperClient",
    "IBPaperConfig",
    "IBPlacementResult",
    "IBPositionSnapshot",
    "OperatingMode",
    "OrderStatus",
]
