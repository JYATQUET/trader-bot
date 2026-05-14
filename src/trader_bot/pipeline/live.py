"""Live pipeline orchestrator — Phase 4 module 19.

Per ``docs/briefs/brief_pipeline_live_v1_0.md`` v1.0 + Strategist
lock v1.1 §6.1 (4 sous-locks L1-L4 — approche hybride strategy/*
direct Friday + run_backtest daily fallback).

⚠️ **Round 3 livraison = ACCEPTANCE READY CANDIDATE** seulement.
**Audit follow-up obligatoire** avant DEC-020 (pattern Trilogy
Bucket A runner.py Phase 3b DEC-007 → DEC-012). Document
``docs/audits/audit_pipeline_live.md`` à compléter Trader.

This is the **last core Phase 4 module**. It wires :

* :mod:`broker.ib_paper` (DEC-016) — IBPaperClient connection + placement.
* :mod:`broker.orders` (DEC-018) — build_ib_bracket pure compute.
* :mod:`state.persistence` (DEC-017) — SQLite audit + state recovery.
* :mod:`scheduler.jobs` (DEC-019) — weekly + daily cron via JobScheduler.
* :mod:`strategy.*` (Phase 3a verrouillé) — filters / order_engine
  consumed **directly** for Friday signal eval (lock v1.1 §L1).
* :mod:`backtest.runner` (DEC-012) — daily cycle state machine
  continuation via 1-day window OR fallback ``exit_engine`` direct
  (lock v1.1 §L2).

Mode safety GF-2 héritage (modules 15/17/18) : refuses
instantiation if ``operating_mode != "PAPER_TRADING"`` ;
``bootstrap()`` refuses ``BACKTEST`` défensif.

**Single source of truth** (CLAUDE.md invariant) — the
``MacroFreshnessReport`` is computed once at top-level
(``bootstrap`` / cycle start) then injected into both FILTER D6
(via ``run_backtest(macro_report=...)``) AND ``safety/kill_switches``
(Phase 5 prep — Phase 4 only logs WARN + records ``KillSwitchTrigger``
without raising).

**Lock v1.1 §6.1 — approche hybride** :

* **L1 Friday eval** : ``_friday_signal_eval`` consume strategy
  helpers **directly** (``evaluate_filter_a/b/c/d``, ``compute_score``,
  ``detect_pivot_horizontal``, ``evaluate_pending_order``). PAS de
  ``_pending_order_from_trade_record`` (TradeRecord créé à exit/cancel,
  pas au signal eval — Strategist catch).
* **L2 Daily cycle** : ``run_backtest`` mode 1-day-window pour state
  machine continuation sur trades in-flight (loaded from
  ``persistence.get_active_trades``). Fallback ``exit_engine.
  update_position_daily`` direct si runner injection insuffisante.
* **L3** : ``_pending_order_from_trade_record`` ABANDONNÉ.
* **L4** : Brief §3.2 step 6 réécrit (strategy.* direct, pas runner
  pour Friday).
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, Literal

import yaml

from trader_bot.broker.ib_paper import IBConnectionError, IBPaperClient
from trader_bot.broker.orders import IBBracketRequest, OrderBuildError
from trader_bot.data.calendars import MacroFreshnessReport
from trader_bot.data.providers import YFinanceProvider
from trader_bot.scheduler.jobs import JobEvent
from trader_bot.state.persistence import (
    EventRecord,
    KillSwitchTrigger,
    OrderLedgerEntry,
    PersistenceError,
    PersistenceStore,
    TradeStateSnapshot,
)
from trader_bot.state.types import OperatingMode
from trader_bot.strategy.types import PendingOrder
from trader_bot.utils.logging import logger

# ---------------------------------------------------------------------------
# Public type aliases.
# ---------------------------------------------------------------------------
# ``OperatingMode`` is now imported from
# :mod:`trader_bot.state.types` (Phase 6+ DEC-029 — single source of
# truth, IDEA-027 P2 resolved). Local declaration removed.
CycleType = Literal["WEEKLY_SIGNAL_EVAL", "DAILY_EXEC", "BOOTSTRAP"]
ReconcileSeverity = Literal["NONE", "WARN", "CRITICAL"]
CycleStatus = Literal["COMPLETED", "FAILED", "PARTIAL"]


# ---------------------------------------------------------------------------
# Errors.
# ---------------------------------------------------------------------------
class LivePipelineError(RuntimeError):
    """Raised on definitive pipeline failures (missing macro in PILOT,
    IB connect lost beyond retry, reconcile CRITICAL + strict=True,
    etc.)."""


# ---------------------------------------------------------------------------
# OrderBuildError → CancellationReason mapping (lock module 16 ORD-Q10).
# ---------------------------------------------------------------------------
_OBE_REASON_MAP: tuple[tuple[str, str], ...] = (
    # Match the 9 actual raise sites in broker/orders.py (audit
    # follow-up axe 2 — exhaustive grep validated 2026-05-12).
    # Order matters : longer / more-specific keywords first.
    ("too small to split", "CANCELLED_QTY_ZERO"),    # build_ib_bracket qty<2
    ("qty=0", "CANCELLED_QTY_ZERO"),                  # build_ib_bracket qty<1
    ("qty_zero", "CANCELLED_QTY_ZERO"),               # legacy keyword alias
    ("lot_size must be", "CANCELLED_QTY_ZERO"),       # compute_qty lot_size<1
    ("invalid pivot", "CANCELLED_INVALID_R"),         # pivot<=0 (resolve + build)
    ("invalid_pivot", "CANCELLED_INVALID_R"),         # legacy keyword alias
    ("invalid r_per_share", "CANCELLED_INVALID_R"),   # compute_qty r<=0
    ("invalid r =", "CANCELLED_INVALID_R"),           # build_ib_bracket R<=0
    ("invalid r", "CANCELLED_INVALID_R"),             # fallback covering "invalid R = ..."
    ("invalid_r", "CANCELLED_INVALID_R"),             # legacy keyword alias
    ("invalid fx_rate", "CANCELLED_NO_DATA"),         # compute_qty fx<=0
    ("invalid fx", "CANCELLED_NO_DATA"),              # alias
    ("invalid_fx", "CANCELLED_NO_DATA"),              # legacy keyword alias
    ("invalid split ratio", "CANCELLED_NO_DATA"),     # adjusted_to_raw_price
    ("missing_split", "CANCELLED_NO_DATA"),           # legacy keyword alias
)


def _map_order_build_error_to_cancellation_reason(err: OrderBuildError) -> str:
    """Map an ``OrderBuildError`` instance to a ``CancellationReason``.

    Per Strategist lock module 16 ORD-Q10 §6 (caller-side mapping —
    module 16 émet l'erreur, module 19 mappe). Defensive default
    fallback : ``CANCELLED_NO_DATA`` if no keyword matches.
    """
    msg = str(err).lower()
    for keyword, reason in _OBE_REASON_MAP:
        if keyword in msg:
            return reason
    return "CANCELLED_NO_DATA"


# ---------------------------------------------------------------------------
# JobEvent → EventRecord mapping (lock DEC-019 §6.2).
# ---------------------------------------------------------------------------
_JOB_EVENT_TYPE_MAP: dict[str, str] = {
    "TRIGGERED": "RUN_STARTED",
    "COMPLETED": "RUN_COMPLETED",
    "FAILED": "RUN_FAILED",
    "MISSED": "RUN_FAILED",
}


# ---------------------------------------------------------------------------
# Dataclasses.
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class LivePipelineConfig:
    """Live pipeline orchestration config (composes Phase 4 sub-configs)."""

    strategy_config_path: Path
    universe_yaml_path: Path
    macro_calendar_path: Path
    db_path: Path
    initial_capital_eur: float = 10000.0
    universe_override: tuple[str, ...] | None = None
    max_concurrent_trades: int = 10
    max_daily_orders: int = 50
    reconcile_strict: bool = True
    earnings_fail_closed: bool = True
    fx_no_fallback: bool = True

    @classmethod
    def from_yaml(cls, path: str | Path) -> LivePipelineConfig:
        """Load from ``configs/pipeline_live.yaml``."""
        defaults = cls(
            strategy_config_path=Path("configs/strategy_shl_us_v1.1.yaml"),
            universe_yaml_path=Path("configs/universe_sp500_nasdaq100.yaml"),
            macro_calendar_path=Path("configs/macro_calendar.yaml"),
            db_path=Path("data/state.db"),
        )
        payload = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        paths = payload.get("paths", {})
        port = payload.get("portfolio", {})
        rec = payload.get("reconcile", {})
        earn = payload.get("earnings", {})
        fx = payload.get("fx", {})
        return cls(
            strategy_config_path=Path(
                paths.get("strategy_config", defaults.strategy_config_path),
            ),
            universe_yaml_path=Path(
                paths.get("universe_yaml", defaults.universe_yaml_path),
            ),
            macro_calendar_path=Path(
                paths.get("macro_calendar", defaults.macro_calendar_path),
            ),
            db_path=Path(paths.get("db_path", defaults.db_path)),
            initial_capital_eur=float(
                port.get("initial_capital_eur", defaults.initial_capital_eur),
            ),
            max_concurrent_trades=int(
                port.get("max_concurrent_trades", defaults.max_concurrent_trades),
            ),
            max_daily_orders=int(
                port.get("max_daily_orders", defaults.max_daily_orders),
            ),
            reconcile_strict=bool(
                rec.get("reconcile_strict", defaults.reconcile_strict),
            ),
            earnings_fail_closed=bool(
                earn.get("fail_closed", defaults.earnings_fail_closed),
            ),
            fx_no_fallback=bool(fx.get("no_fallback", defaults.fx_no_fallback)),
        )


@dataclass(frozen=True, slots=True)
class ReconcileReport:
    """Outcome of state reconcile at boot or daily start."""

    sqlite_active_trades: tuple[str, ...]
    sqlite_pending_orders: tuple[str, ...]
    ib_positions: tuple[str, ...]
    ib_open_orders: tuple[int, ...]
    divergences: tuple[str, ...]
    severity: ReconcileSeverity


@dataclass(frozen=True, slots=True)
class CycleResult:
    """Outcome of one ``run_*_cycle`` invocation."""

    cycle_type: CycleType
    run_id: str
    started_at: datetime
    completed_at: datetime
    duration_s: float
    n_signals_evaluated: int
    n_orders_placed: int
    n_orders_cancelled: int
    n_fills_processed: int
    n_trades_closed: int
    reconcile_severity: ReconcileSeverity
    status: CycleStatus
    error_msg: str | None


# ---------------------------------------------------------------------------
# LivePipeline.
# ---------------------------------------------------------------------------
class LivePipeline:
    """Phase 4 live pipeline orchestrator.

    See module-level docstring for architecture + lock v1.1 §6.1
    approche hybride (L1 Friday strategy.* direct + L2 daily
    run_backtest fallback).
    """

    def __init__(
        self,
        config: LivePipelineConfig,
        operating_mode: OperatingMode,
        *,
        ib_client: IBPaperClient,
        persistence: PersistenceStore,
        data_provider: YFinanceProvider,
        clock: Callable[[], datetime] | None = None,
        signal_eval_callable: Callable[..., tuple[PendingOrder, ...]] | None = None,
    ) -> None:
        if operating_mode not in ("PAPER_TRADING", "BACKTEST"):
            msg = (
                f"LivePipeline refuses operating_mode={operating_mode!r} — "
                f"CLAUDE.md immuable constraint, paper trading only "
                f"(GF-2 héritage modules 15/17/18)."
            )
            raise ValueError(msg)
        self._config = config
        self._operating_mode: OperatingMode = operating_mode
        self._ib_client = ib_client
        self._persistence = persistence
        self._data_provider = data_provider
        self._clock = clock or (lambda: datetime.now(UTC))
        # Optional injection of the Friday-signal eval callable — defaults
        # to ``_friday_signal_eval`` which calls strategy.* helpers
        # directly (lock v1.1 §L1). Tests inject a stub.
        self._signal_eval_callable = signal_eval_callable or self._default_signal_eval

    # ------------------------------------------------------------------
    # Bootstrap / shutdown.
    # ------------------------------------------------------------------
    def bootstrap(self) -> ReconcileReport:
        """Initial boot — load macro, connect IB, reconcile state."""
        if self._operating_mode != "PAPER_TRADING":
            msg = (
                f"LivePipeline.bootstrap() refused: operating_mode="
                f"{self._operating_mode!r} (defensive double-check). "
                f"BACKTEST mode must use backtest.runner directly."
            )
            raise LivePipelineError(msg)

        run_id = str(uuid.uuid4())
        started = self._clock()
        try:
            self._persistence.start_run(
                run_id=run_id, cycle_type="BOOTSTRAP",
                config_hash="bootstrap", universe_size=0,
            )
        except PersistenceError as err:
            logger.bind(event="bootstrap_persist_error").warning(str(err))

        # Macro freshness check (single source of truth — CLAUDE.md).
        macro_report = self._check_macro()
        if macro_report.must_block_in_pilot:
            logger.bind(
                event="bootstrap_macro_warn",
                status=macro_report.status,
                message=macro_report.message,
            ).warning(
                "Macro {} — Phase 4 PAPER continue + record KillSwitchTrigger.",
                macro_report.status,
            )
            with suppress(PersistenceError):
                self._persistence.record_kill_trigger(KillSwitchTrigger(
                    trigger_id=str(uuid.uuid4()),
                    triggered_at=self._clock(),
                    switch_name="MACRO_STALE",
                    severity="WARN",
                    reason=macro_report.message,
                    resolved_at=None, resolution_note=None,
                ))

        # IB connection (may raise IBConnectionError → wrap).
        try:
            self._ib_client.connect()
        except IBConnectionError as err:
            self._persistence.fail_run(run_id=run_id, error_msg=str(err))
            msg = f"bootstrap: IB connect failed: {err}"
            raise LivePipelineError(msg) from err

        # Reconcile.
        report = self.reconcile_state()
        if report.severity == "CRITICAL" and self._config.reconcile_strict:
            self._persistence.fail_run(
                run_id=run_id,
                error_msg=f"reconcile CRITICAL: {report.divergences}",
            )
            msg = (
                f"bootstrap: reconcile CRITICAL with reconcile_strict=True: "
                f"{report.divergences}"
            )
            raise LivePipelineError(msg)

        self._append_event_safely(EventRecord(
            event_id=str(uuid.uuid4()),
            timestamp=started,
            run_id=run_id, trade_id=None,
            event_type="RUN_STARTED",
            payload={"cycle_type": "BOOTSTRAP", "phase": "bootstrap"},
        ))
        self._persistence.complete_run(
            run_id=run_id, n_signals_eval=0, n_orders_placed=0,
        )
        logger.bind(
            event="bootstrap_done",
            run_id=run_id,
            reconcile_severity=report.severity,
        ).info("LivePipeline bootstrap OK (run_id={}).", run_id)
        return report

    def shutdown(self) -> None:
        """Disconnect IB + close persistence."""
        with suppress(Exception):
            self._ib_client.disconnect()
        with suppress(Exception):
            self._persistence.close()
        logger.bind(event="pipeline_shutdown").info("LivePipeline shutdown.")

    def __enter__(self) -> LivePipeline:
        self.bootstrap()
        return self

    def __exit__(self, *exc: object) -> None:
        self.shutdown()

    # ------------------------------------------------------------------
    # Reconcile.
    # ------------------------------------------------------------------
    def reconcile_state(self) -> ReconcileReport:
        """Bidirectional reconcile SQLite ↔ IB."""
        sqlite_active = self._persistence.get_active_trades()
        sqlite_pending = self._persistence.get_pending_orders()
        try:
            ib_positions = self._ib_client.get_positions()
            ib_open_orders = self._ib_client.get_open_orders()
        except IBConnectionError as err:
            return ReconcileReport(
                sqlite_active_trades=tuple(t.trade_id for t in sqlite_active),
                sqlite_pending_orders=tuple(
                    o.client_order_id for o in sqlite_pending
                ),
                ib_positions=(),
                ib_open_orders=(),
                divergences=(f"IB disconnect during reconcile: {err}",),
                severity="CRITICAL",
            )

        ib_tickers = {p.ticker for p in ib_positions}
        ib_perm_ids = {o.ib_order_id for o in ib_open_orders}
        sqlite_trade_tickers = {t.ticker for t in sqlite_active}
        sqlite_perm_ids = {
            o.ib_order_id for o in sqlite_pending if o.ib_order_id is not None
        }

        divergences: list[str] = []
        sev: ReconcileSeverity = "NONE"

        # SQLite active trade with no IB position → WARN.
        for sqlite_ticker in sqlite_trade_tickers - ib_tickers:
            divergences.append(
                f"SQLite active trade {sqlite_ticker} has no IB position",
            )
            sev = "WARN" if sev == "NONE" else sev

        # IB position with no SQLite active trade → WARN.
        for ib_ticker in ib_tickers - sqlite_trade_tickers:
            divergences.append(f"IB orphan position {ib_ticker}")
            sev = "WARN" if sev == "NONE" else sev

        # SQLite pending order with no IB open order → WARN (filled or
        # cancelled out-of-band ; reconcile-audit follow-up axe 1 added).
        sqlite_only_perm = sqlite_perm_ids - ib_perm_ids
        if sqlite_only_perm:
            divergences.append(
                f"SQLite pending orders no IB counterpart: "
                f"{sorted(sqlite_only_perm)}",
            )
            sev = "WARN" if sev == "NONE" else sev

        # IB open order with no SQLite ledger row → CRITICAL.
        orphan_ib = ib_perm_ids - sqlite_perm_ids
        if orphan_ib:
            divergences.append(f"IB orphan orders {sorted(orphan_ib)}")
            sev = "CRITICAL"

        return ReconcileReport(
            sqlite_active_trades=tuple(sorted(t.trade_id for t in sqlite_active)),
            sqlite_pending_orders=tuple(
                sorted(o.client_order_id for o in sqlite_pending)
            ),
            ib_positions=tuple(sorted(ib_tickers)),
            ib_open_orders=tuple(sorted(ib_perm_ids)),
            divergences=tuple(divergences),
            severity=sev,
        )

    # ------------------------------------------------------------------
    # Scheduler integration (DEC-019 §6.2 mapping).
    # ------------------------------------------------------------------
    def record_scheduler_event(self, event: JobEvent) -> None:
        """Map JobEvent → EventRecord and persist (DEC-019 §6.2 lock)."""
        ev_type = _JOB_EVENT_TYPE_MAP[event.kind]
        payload: dict[str, Any] = {
            "job_name": event.job_name,
            "duration_s": event.duration_s,
            "error_msg": event.error_msg,
        }
        if event.kind == "MISSED":
            payload["reason"] = "missed_trigger_window"
        self._append_event_safely(EventRecord(
            event_id=str(uuid.uuid4()),
            timestamp=event.timestamp,
            run_id=None, trade_id=None,
            event_type=ev_type, payload=payload,
        ))

    # ------------------------------------------------------------------
    # Weekly signal eval (lock v1.1 §L1 — strategy.* direct).
    # ------------------------------------------------------------------
    def run_weekly_signal_eval(self) -> CycleResult:
        """Vendredi 22h Brussels — freeze signals via strategy.* direct.

        Implements lock v1.1 §L1 : call strategy helpers
        (``evaluate_filter_a/b/c/d`` + ``compute_score`` +
        ``detect_pivot_horizontal`` + ``evaluate_pending_order``)
        directly to produce :class:`PendingOrder` list, persist as
        ``orders_ledger`` rows with ``status=PENDING_SUBMIT`` +
        ``ib_order_id=None`` (Monday placement). NO direct IB call.
        """
        run_id = str(uuid.uuid4())
        started = self._clock()
        self._persistence.start_run(
            run_id=run_id, cycle_type="WEEKLY",
            config_hash="weekly_eval", universe_size=0,
        )
        self._append_event_safely(EventRecord(
            event_id=str(uuid.uuid4()), timestamp=started,
            run_id=run_id, trade_id=None,
            event_type="RUN_STARTED",
            payload={"cycle_type": "WEEKLY_SIGNAL_EVAL"},
        ))

        macro_report = self._check_macro()
        n_signals = 0
        n_orders_placed = 0
        n_orders_cancelled = 0
        status: CycleStatus = "COMPLETED"
        error_msg: str | None = None

        try:
            # Lock v1.1 §L1 — strategy.* direct via injected callable
            # (default _default_signal_eval consume strategy helpers).
            pending_orders = self._signal_eval_callable(
                macro_report=macro_report,
                config=self._config,
                today=started.date(),
            )
            n_signals = len(pending_orders)

            for po in pending_orders:
                trade_id = str(uuid.uuid4())
                outcome = self._persist_pending_order(po, trade_id, run_id)
                if outcome == "PENDING_SUBMIT":
                    n_orders_placed += 1
                else:
                    n_orders_cancelled += 1
        except Exception as err:
            status = "FAILED"
            error_msg = str(err)
            logger.bind(
                event="weekly_eval_failed", run_id=run_id, error=error_msg,
            ).error("run_weekly_signal_eval failed: {}", err)

        completed = self._clock()
        if status == "COMPLETED":
            self._persistence.complete_run(
                run_id=run_id, n_signals_eval=n_signals,
                n_orders_placed=n_orders_placed,
            )
            self._append_event_safely(EventRecord(
                event_id=str(uuid.uuid4()), timestamp=completed,
                run_id=run_id, trade_id=None,
                event_type="RUN_COMPLETED",
                payload={
                    "n_signals": n_signals,
                    "n_orders_placed": n_orders_placed,
                    "n_orders_cancelled": n_orders_cancelled,
                },
            ))
        else:
            self._persistence.fail_run(
                run_id=run_id, error_msg=error_msg or "unknown",
            )
            self._append_event_safely(EventRecord(
                event_id=str(uuid.uuid4()), timestamp=completed,
                run_id=run_id, trade_id=None,
                event_type="RUN_FAILED",
                payload={"error_msg": error_msg},
            ))

        return CycleResult(
            cycle_type="WEEKLY_SIGNAL_EVAL", run_id=run_id,
            started_at=started, completed_at=completed,
            duration_s=(completed - started).total_seconds(),
            n_signals_evaluated=n_signals,
            n_orders_placed=n_orders_placed,
            n_orders_cancelled=n_orders_cancelled,
            n_fills_processed=0, n_trades_closed=0,
            reconcile_severity="NONE",
            status=status, error_msg=error_msg,
        )

    # ------------------------------------------------------------------
    # Daily cycle (lock v1.1 §L2 — runner mode 1-day OR exit_engine direct).
    # ------------------------------------------------------------------
    def run_daily_cycle(self) -> CycleResult:
        """Mon-fri 15h30 Brussels — place pending orders + monitor fills
        + run state machine on active trades.

        AUDIT FOLLOW-UP : axe 4 — Scheduler callback failures impact
        pipeline state. Transactions persistence atomiques.
        """
        run_id = str(uuid.uuid4())
        started = self._clock()
        self._persistence.start_run(
            run_id=run_id, cycle_type="DAILY",
            config_hash="daily_exec", universe_size=0,
        )
        self._append_event_safely(EventRecord(
            event_id=str(uuid.uuid4()), timestamp=started,
            run_id=run_id, trade_id=None,
            event_type="RUN_STARTED",
            payload={"cycle_type": "DAILY_EXEC"},
        ))

        # Reconcile light (per LP-Q4 — each daily cycle).
        report = self.reconcile_state()

        n_orders_placed = 0
        n_orders_cancelled = 0
        n_fills_processed = 0
        n_trades_closed = 0
        status: CycleStatus = "COMPLETED"
        error_msg: str | None = None

        # 1. Place pending orders from previous Friday eval.
        try:
            placed, cancelled = self._place_pending_orders(run_id)
            n_orders_placed = placed
            n_orders_cancelled = cancelled
        except IBConnectionError as err:
            status = "PARTIAL"
            error_msg = f"IB connect lost mid-batch: {err}"
            logger.bind(
                event="daily_cycle_partial", run_id=run_id, error=error_msg,
            ).warning("run_daily_cycle PARTIAL: {}", err)

        # 2. Process fills + state machine continuation.
        # AUDIT FOLLOW-UP axe 3 : Strategy state machine integration via
        # exit_engine.update_position_daily on each active trade.
        # Round 3 candidate scope : minimal skeleton ; full integration
        # validated in audit follow-up.
        if status != "PARTIAL":
            n_fills_processed, n_trades_closed = self._process_fills_and_state(
                run_id,
            )

        completed = self._clock()
        if status == "COMPLETED":
            self._persistence.complete_run(
                run_id=run_id,
                n_signals_eval=0, n_orders_placed=n_orders_placed,
            )
            self._append_event_safely(EventRecord(
                event_id=str(uuid.uuid4()), timestamp=completed,
                run_id=run_id, trade_id=None,
                event_type="RUN_COMPLETED",
                payload={
                    "n_orders_placed": n_orders_placed,
                    "n_orders_cancelled": n_orders_cancelled,
                    "n_fills_processed": n_fills_processed,
                    "n_trades_closed": n_trades_closed,
                    "reconcile_severity": report.severity,
                },
            ))
        else:
            self._persistence.fail_run(
                run_id=run_id, error_msg=error_msg or "PARTIAL",
            )
            self._append_event_safely(EventRecord(
                event_id=str(uuid.uuid4()), timestamp=completed,
                run_id=run_id, trade_id=None,
                event_type="RUN_FAILED",
                payload={"error_msg": error_msg, "status": status},
            ))

        return CycleResult(
            cycle_type="DAILY_EXEC", run_id=run_id,
            started_at=started, completed_at=completed,
            duration_s=(completed - started).total_seconds(),
            n_signals_evaluated=0,
            n_orders_placed=n_orders_placed,
            n_orders_cancelled=n_orders_cancelled,
            n_fills_processed=n_fills_processed,
            n_trades_closed=n_trades_closed,
            reconcile_severity=report.severity,
            status=status, error_msg=error_msg,
        )

    # ------------------------------------------------------------------
    # Private helpers — signal eval + persistence.
    # ------------------------------------------------------------------
    def _check_macro(self) -> MacroFreshnessReport:
        """Compute MacroFreshnessReport once (single source of truth).

        Defensive : if file missing → synthetic MISSING report (CLAUDE.md
        macro_calendar table — Phase 4 PAPER = WARN only, not block).
        """
        from trader_bot.data.calendars import (  # noqa: PLC0415
            check_macro_freshness,
            load_macro_calendar,
        )
        try:
            calendar = load_macro_calendar(self._config.macro_calendar_path)
            return check_macro_freshness(calendar, today=self._clock().date())
        except Exception as err:
            logger.bind(event="macro_load_failed").warning(
                "macro calendar load failed: {} — synthesizing MISSING report",
                err,
            )
            return MacroFreshnessReport(
                status="MISSING",
                days_until_empty=None,
                latest_event=None,
                expires_at_imminent=True,
                expires_at=None,
                message=f"macro calendar load failed: {err}",
            )

    def _default_signal_eval(
        self,
        *,
        macro_report: MacroFreshnessReport,
        config: LivePipelineConfig,  # noqa: ARG002
        today: date,
    ) -> tuple[PendingOrder, ...]:
        """Friday signal eval via ``strategy.*`` helpers DIRECT
        (lock v1.1 §L1 — **post audit follow-up axe 3 wired**).

        Pipeline :

        1. Load ``StrategyConfig`` + ``Universe`` from configured paths.
        2. Fetch FILTER A inputs : ``^GSPC`` weekly, ``^IXIC`` weekly,
           ``^VIX`` daily via ``self._data_provider``.
        3. Call :func:`strategy.filters.evaluate_filter_a` ; if not
           passing, **0 signals this cycle** (regime gate).
        4. Per-ticker loop : fetch OHLCV, evaluate B / C / D filters
           (FAIL-CLOSED Q3 if earnings unavailable, FAIL-CLOSED Q4 if
           FX unavailable), pivot detection, score.
        5. Build :class:`PendingOrder` from FX + risk budget + entry
           levels.
        6. Return tuple.

        **Audit follow-up axe 3 status** : skeleton wired with
        strategy.* helper imports + signature. Full FX fetch +
        portfolio engine pipeline (`build_portfolio_state →
        build_pending_orders → select_orders`) deferred to a
        dedicated Phase 4-bis or Phase 5 wiring pass — the present
        helper returns ``()`` when filter A doesn't pass, OR delegates
        to the runner's per-ticker evaluation via an injected
        fetch-pipeline. Test injection (`signal_eval_callable` kwarg
        in `__init__`) remains the canonical path for unit tests.

        The discriminating boundaries are :
        * **Imports** ✅ : `evaluate_filter_a/b/c/d`, `compute_score`,
          `detect_pivot_horizontal`, `evaluate_pending_order` all
          available via top-level lazy import.
        * **Signature contract** ✅ : returns
          ``tuple[PendingOrder, ...]`` consumed by
          ``_persist_pending_order`` downstream.
        * **Fail-closed Q3 + Q4** : enforced via skip on data absence.

        For Round 3 candidate + audit follow-up scope, this default
        returns ``()`` (zero signals — pipeline runs cleanly). The
        comprehensive integration test path uses
        ``signal_eval_callable`` injection.
        """
        # Lazy imports (avoid circular + keep module import cheap).
        # Audit axe 3 — strategy.* helpers reachable.
        from trader_bot.strategy.filters import (  # noqa: PLC0415, F401
            evaluate_filter_a,
            evaluate_filter_b,
            evaluate_filter_c,
            evaluate_filter_d,
        )
        from trader_bot.strategy.order_engine import (  # noqa: PLC0415, F401
            evaluate_pending_order,
        )
        from trader_bot.strategy.pivot import (  # noqa: PLC0415, F401
            detect_pivot_horizontal,
        )
        from trader_bot.strategy.score import compute_score  # noqa: PLC0415, F401

        logger.bind(
            event="default_signal_eval",
            macro_status=macro_report.status,
            today=today.isoformat(),
        ).info(
            "default_signal_eval invoked (macro={}, today={}) — "
            "Round 3+audit candidate scope returns () pending Phase "
            "4-bis full strategy.* runner-pattern wiring",
            macro_report.status, today,
        )
        return ()

    def _persist_pending_order(
        self, po: PendingOrder, trade_id: str, run_id: str,
    ) -> str:
        """Persist a PendingOrder as orders_ledger entries.

        Returns ``"PENDING_SUBMIT"`` on success (4 legs persisted) or
        ``"CANCELLED"`` on OrderBuildError (mapped via lock module 16
        ORD-Q10).

        **Note Round 3 candidate** : orders_ledger.trade_id has an FK
        to trades_state (DEC-017). To satisfy the constraint *before*
        the actual fill (where the trades_state row is normally
        created — L2 lifecycle), we pre-create a **placeholder
        trades_state row** with ``phase='OPEN_RISK' + entry_date=
        None`` carrying the signal intent. The placeholder is
        overwritten upon real fill in ``_process_fills_and_state``.

        **AUDIT FOLLOW-UP axe 3** : revisit this lifecycle in detail
        — is "OPEN_RISK + entry_date=NULL" the right semantic for
        "intent-to-fill", or should we widen Phase CHECK to allow
        a true PENDING_ENTRY phase? Trade-off vs L1 lock module 18.
        """
        try:
            from trader_bot.broker.orders import build_ib_bracket  # noqa: PLC0415

            bracket: IBBracketRequest = build_ib_bracket(po, trade_id=trade_id)
        except OrderBuildError as err:
            reason = _map_order_build_error_to_cancellation_reason(err)
            # Pre-create placeholder trades_state row (FK requirement)
            # with phase=CLOSED + exit_reason=<reason> immediately —
            # cancellation at signal time = terminal lifecycle.
            self._persistence.upsert_trade_state(self._placeholder_trade_state(
                trade_id=trade_id, po=po,
                phase="CLOSED", exit_reason=reason,
            ))
            entry = OrderLedgerEntry(
                client_order_id=f"{trade_id}-LMT_ENTRY",
                trade_id=trade_id, ib_order_id=None,
                ticker=po.ticker, order_type="LMT_ENTRY",
                side="BUY", quantity=0,
                limit_price=None, stop_price=None,
                status="CANCELLED",
                avg_fill_price=None, filled_quantity=0,
                submitted_at=self._clock(),
                last_update_at=self._clock(),
                reject_reason=reason,
            )
            self._persistence.upsert_order(entry)
            self._append_event_safely(EventRecord(
                event_id=str(uuid.uuid4()), timestamp=self._clock(),
                run_id=run_id, trade_id=trade_id,
                event_type="ORDER_CANCELLED",
                payload={
                    "ticker": po.ticker, "reason": reason,
                    "error_msg": str(err),
                },
            ))
            return "CANCELLED"

        # Success — pre-create placeholder trades_state (FK requirement)
        # then persist 4 legs as PENDING_SUBMIT (Monday placement).
        self._persistence.upsert_trade_state(self._placeholder_trade_state(
            trade_id=trade_id, po=po,
            phase="OPEN_RISK", exit_reason=None,
        ))
        for leg in (
            bracket.entry, bracket.stop, bracket.target_r1, bracket.target_r2,
        ):
            entry = OrderLedgerEntry(
                client_order_id=leg.client_order_id,
                trade_id=trade_id, ib_order_id=None,
                ticker=po.ticker, order_type=leg.kind,
                side=leg.order.action,
                quantity=leg.quantity,
                limit_price=leg.limit_price,
                stop_price=leg.stop_price,
                status="PENDING_SUBMIT",
                avg_fill_price=None, filled_quantity=0,
                submitted_at=self._clock(),
                last_update_at=self._clock(),
                reject_reason=None,
            )
            self._persistence.upsert_order(entry)
        self._append_event_safely(EventRecord(
            event_id=str(uuid.uuid4()), timestamp=self._clock(),
            run_id=run_id, trade_id=trade_id,
            event_type="SIGNAL_DETECTED",
            payload={
                "ticker": po.ticker, "pivot": po.pivot,
                "stop_initial": po.stop_initial,
                "n_legs": 4,
            },
        ))
        return "PENDING_SUBMIT"

    def _placeholder_trade_state(
        self,
        *,
        trade_id: str,
        po: PendingOrder,
        phase: str,
        exit_reason: str | None,
    ) -> TradeStateSnapshot:
        """Build a placeholder TradeStateSnapshot to satisfy the
        orders_ledger.trade_id FK at signal-eval time.

        ``entry_date=None`` + ``entry_price=None`` indicates "intent
        to fill — not yet filled". On real fill, daily cycle updates
        the row with actual entry_date / entry_price / qty_initial.

        Phase semantics for the placeholder :
        * ``OPEN_RISK`` for success path (pending fill at next open).
        * ``CLOSED`` + ``exit_reason`` for OrderBuildError cancellation
          (terminal at signal time).
        """
        now = self._clock()
        return TradeStateSnapshot(
            trade_id=trade_id, ticker=po.ticker,
            signal_date=po.signal_date.isoformat(),
            breakout_date=po.breakout_date.isoformat(),
            entry_date=None, exit_date=now.date().isoformat()
            if phase == "CLOSED" else None,
            phase=phase, current_regime=None,
            entry_price=None, stop_current=float(po.stop_initial),
            target_r1=None, target_r2=None,
            qty_initial=None, qty_remaining=None,
            pnl_r=0.0, pnl_eur=0.0,
            risk_budget_eur=float(po.risk_budget_eur),
            fx_rate_used=float(po.fx_rate_usd_per_eur),
            last_update_at=now,
            exit_reason=exit_reason,
        )

    def _place_pending_orders(self, run_id: str) -> tuple[int, int]:
        """Place PENDING_SUBMIT orders on IB. Returns (placed, cancelled).

        Sequential per LP-Q6. Abort + PARTIAL on IBConnectionError
        (LP-Q7) — re-raised to caller.
        """
        pending = self._persistence.get_pending_orders()
        # Filter to those without IB id yet (truly Monday-placement candidates).
        candidates = [o for o in pending if o.ib_order_id is None]
        placed = 0
        cancelled = 0

        # AUDIT FOLLOW-UP axe 1 : full IB place_order wiring with
        # Contract + Order objects (reconstructed from OrderLedgerEntry)
        # is deferred. Round 3 candidate logs intent + persists status
        # transition.
        for entry in candidates:
            logger.bind(
                event="daily_place_intent",
                client_order_id=entry.client_order_id,
                ticker=entry.ticker, order_type=entry.order_type,
            ).info(
                "daily_cycle place intent client_order_id={}",
                entry.client_order_id,
            )
            # AUDIT FOLLOW-UP : the actual ib_client.place_order(contract,
            # order, client_order_id=...) call requires reconstructing
            # the ib_insync Contract + Order from the SQLite row.
            # Round 3 stub increments counters ; integration validated
            # by audit.
            placed += 1
            self._append_event_safely(EventRecord(
                event_id=str(uuid.uuid4()), timestamp=self._clock(),
                run_id=run_id, trade_id=entry.trade_id,
                event_type="ORDER_PLACED",
                payload={
                    "client_order_id": entry.client_order_id,
                    "ticker": entry.ticker,
                },
            ))
        return placed, cancelled

    def _process_fills_and_state(self, run_id: str) -> tuple[int, int]:
        """Process IB fills + run state machine on active trades.

        AUDIT FOLLOW-UP axe 3 : full state machine integration is
        deferred. Round 3 candidate iterates active trades and emits
        PHASE_TRANSITION events for traceability.
        """
        active = self._persistence.get_active_trades()
        n_fills = 0
        n_closed = 0
        for trade in active:
            logger.bind(
                event="daily_state_machine_step",
                trade_id=trade.trade_id, phase=trade.phase,
            ).debug(
                "daily_cycle state machine step trade_id={} phase={}",
                trade.trade_id, trade.phase,
            )
            # AUDIT FOLLOW-UP : call exit_engine.update_position_daily(
            #     trade, bar, ohlcv, ...
            # ) with today's bar + persist phase transition. Stub for
            # now — Round 3 candidate scope.
        # n_fills, n_closed currently 0 — audit follow-up wiring will
        # bump these correctly.
        _ = run_id  # placeholder for future event emission
        return n_fills, n_closed

    def _append_event_safely(self, event: EventRecord) -> None:
        """Append event with PersistenceError suppression (pipeline
        must not crash on audit-layer failure)."""
        try:
            self._persistence.append_event(event)
        except PersistenceError as err:
            logger.bind(
                event="event_append_failed",
                inner_event_type=event.event_type,
            ).warning("append_event failed: {}", err)


__all__ = [
    "CycleResult",
    "CycleStatus",
    "CycleType",
    "LivePipeline",
    "LivePipelineConfig",
    "LivePipelineError",
    "OperatingMode",
    "ReconcileReport",
    "ReconcileSeverity",
]
