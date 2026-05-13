"""Unit tests for trader_bot.pipeline.live.

Per ``brief_pipeline_live_v1_0.md`` §6-§7 + Strategist lock v1.1
§6.1 (L1-L4 hybride strategy.* direct Friday + run_backtest daily
fallback).

⚠️ Round 3 livraison = ACCEPTANCE READY CANDIDATE. Audit follow-up
obligatoire avant DEC-020.

Covers :
* PL1 mode safety (LIVE refuse at init).
* PL2 bootstrap warns on macro STALE in PAPER (no abort).
* PL3 bootstrap raises on IB connect fail.
* PL4 reconcile CRITICAL with strict=True raises.
* PL5 weekly eval persists orders.
* PL6 OrderBuildError → CancellationReason mapping (4+ branches).
* PL7 daily cycle places orders.
* PL8 PARTIAL status on IB drop mid-batch.
* PL11 record_scheduler_event MISSED → RUN_FAILED + payload.
* PL12 stub (FX fail-closed path documented for audit).
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from tests.broker._factories import MockIB, make_pending_order
from tests.pipeline._factories import (
    build_live_pipeline,
    build_persistence,
    make_ib_client,
    make_live_config,
    stub_data_provider,
)
from trader_bot.broker.orders import OrderBuildError
from trader_bot.pipeline.live import (
    _JOB_EVENT_TYPE_MAP,
    LivePipeline,
    LivePipelineError,
    _map_order_build_error_to_cancellation_reason,
)
from trader_bot.scheduler.jobs import JobEvent


# ===========================================================================
# OrderBuildError → CancellationReason mapping (PL6).
# ===========================================================================
class TestOrderBuildErrorMapping:
    def test_qty_zero_maps_to_cancelled_qty_zero(self) -> None:
        err = OrderBuildError("qty_zero after rounding for AAPL")
        assert _map_order_build_error_to_cancellation_reason(err) == (
            "CANCELLED_QTY_ZERO"
        )

    def test_invalid_pivot_maps_to_cancelled_invalid_r(self) -> None:
        err = OrderBuildError("invalid pivot 0.0 for ticker AAPL")
        assert _map_order_build_error_to_cancellation_reason(err) == (
            "CANCELLED_INVALID_R"
        )

    def test_invalid_r_maps_to_cancelled_invalid_r(self) -> None:
        err = OrderBuildError("invalid R = pivot - stop_initial = -5")
        assert _map_order_build_error_to_cancellation_reason(err) == (
            "CANCELLED_INVALID_R"
        )

    def test_invalid_fx_maps_to_cancelled_no_data(self) -> None:
        err = OrderBuildError("invalid fx_rate 0.0 (Q4 FAIL-CLOSED)")
        assert _map_order_build_error_to_cancellation_reason(err) == (
            "CANCELLED_NO_DATA"
        )

    def test_invalid_split_ratio_maps_to_no_data(self) -> None:
        err = OrderBuildError("invalid split ratio 0.0 on 2024-01-15")
        assert _map_order_build_error_to_cancellation_reason(err) == (
            "CANCELLED_NO_DATA"
        )

    def test_too_small_to_split_maps_to_qty_zero(self) -> None:
        err = OrderBuildError("qty=1 too small to split R1/R2")
        assert _map_order_build_error_to_cancellation_reason(err) == (
            "CANCELLED_QTY_ZERO"
        )

    def test_unknown_error_defaults_to_cancelled_no_data(self) -> None:
        err = OrderBuildError("some unexpected failure")
        assert _map_order_build_error_to_cancellation_reason(err) == (
            "CANCELLED_NO_DATA"
        )


# ===========================================================================
# JobEvent → EventRecord type mapping (lock DEC-019 §6.2).
# ===========================================================================
class TestJobEventTypeMap:
    def test_triggered_maps_to_run_started(self) -> None:
        assert _JOB_EVENT_TYPE_MAP["TRIGGERED"] == "RUN_STARTED"

    def test_completed_maps_to_run_completed(self) -> None:
        assert _JOB_EVENT_TYPE_MAP["COMPLETED"] == "RUN_COMPLETED"

    def test_failed_maps_to_run_failed(self) -> None:
        assert _JOB_EVENT_TYPE_MAP["FAILED"] == "RUN_FAILED"

    def test_missed_maps_to_run_failed(self) -> None:
        assert _JOB_EVENT_TYPE_MAP["MISSED"] == "RUN_FAILED"


# ===========================================================================
# LivePipelineConfig.
# ===========================================================================
class TestLivePipelineConfig:
    def test_defaults_via_constructor(self, tmp_path: Path) -> None:
        cfg = make_live_config(tmp_path)
        assert cfg.reconcile_strict is True
        assert cfg.earnings_fail_closed is True
        assert cfg.fx_no_fallback is True
        assert cfg.initial_capital_eur == 10000.0
        assert cfg.max_concurrent_trades == 10

    def test_from_yaml(self, tmp_path: Path) -> None:
        from trader_bot.pipeline.live import LivePipelineConfig

        yaml_path = tmp_path / "pl.yaml"
        yaml_path.write_text(
            "paths:\n"
            "  strategy_config: configs/strategy_shl_us_v1.1.yaml\n"
            "  universe_yaml: configs/universe_sp500_nasdaq100.yaml\n"
            "  macro_calendar: configs/macro_calendar.yaml\n"
            "  db_path: data/state.db\n"
            "portfolio:\n"
            "  initial_capital_eur: 25000.0\n"
            "  max_concurrent_trades: 5\n"
            "  max_daily_orders: 20\n"
            "reconcile:\n"
            "  reconcile_strict: false\n"
            "earnings:\n"
            "  fail_closed: true\n"
            "fx:\n"
            "  no_fallback: true\n",
            encoding="utf-8",
        )
        cfg = LivePipelineConfig.from_yaml(yaml_path)
        assert cfg.initial_capital_eur == 25000.0
        assert cfg.max_concurrent_trades == 5
        assert cfg.reconcile_strict is False

    def test_from_yaml_empty_uses_defaults(self, tmp_path: Path) -> None:
        from trader_bot.pipeline.live import LivePipelineConfig

        yaml_path = tmp_path / "empty.yaml"
        yaml_path.write_text("", encoding="utf-8")
        cfg = LivePipelineConfig.from_yaml(yaml_path)
        assert cfg.reconcile_strict is True

    def test_shipped_yaml_loadable(self) -> None:
        from trader_bot.pipeline.live import LivePipelineConfig

        cfg = LivePipelineConfig.from_yaml("configs/pipeline_live.yaml")
        assert cfg.initial_capital_eur == 10000.0


# ===========================================================================
# LivePipeline init (PL1 + mode safety).
# ===========================================================================
class TestLivePipelineInit:
    def test_init_paper_mode_accepted(self, tmp_path: Path) -> None:
        pipeline, _, _ = build_live_pipeline(tmp_path)
        assert pipeline is not None

    def test_init_backtest_mode_accepted_but_bootstrap_refuses(
        self, tmp_path: Path,
    ) -> None:
        pipeline, _, _ = build_live_pipeline(
            tmp_path, operating_mode="BACKTEST",
        )
        with pytest.raises(LivePipelineError, match="BACKTEST"):
            pipeline.bootstrap()

    def test_pl1_refuses_live_mode_at_init(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError, match="paper trading only"):
            LivePipeline(
                config=make_live_config(tmp_path),
                operating_mode="LIVE",  # type: ignore[arg-type]
                ib_client=make_ib_client(),
                persistence=build_persistence(tmp_path),
                data_provider=stub_data_provider(),
            )

    def test_refuses_pilot_mode(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError, match="paper trading only"):
            LivePipeline(
                config=make_live_config(tmp_path),
                operating_mode="PILOT",  # type: ignore[arg-type]
                ib_client=make_ib_client(),
                persistence=build_persistence(tmp_path),
                data_provider=stub_data_provider(),
            )


# ===========================================================================
# Bootstrap (PL2 + PL3).
# ===========================================================================
class TestBootstrap:
    def test_bootstrap_happy_path_returns_reconcile_report(
        self, tmp_path: Path,
    ) -> None:
        pipeline, mock_ib, _ = build_live_pipeline(tmp_path)
        report = pipeline.bootstrap()
        assert report.severity == "NONE"
        assert mock_ib.isConnected()

    def test_pl2_bootstrap_warns_but_continues_on_missing_macro(
        self, tmp_path: Path,
    ) -> None:
        """PL2 — macro file missing → synthetic MISSING report, WARN
        only, bootstrap continues (Phase 4 PAPER policy)."""
        pipeline, _, persistence = build_live_pipeline(tmp_path)
        # macro_calendar_path is in tmp_path but file doesn't exist.
        report = pipeline.bootstrap()
        # Bootstrap returns successfully (not raised).
        assert report.severity in ("NONE", "WARN")
        # KillSwitchTrigger recorded with severity WARN.
        triggers, _ = persistence.list_kill_triggers()
        assert any(t.switch_name == "MACRO_STALE" for t in triggers)

    def test_pl3_bootstrap_raises_on_ib_connect_fail(
        self, tmp_path: Path,
    ) -> None:
        """PL3 — IB connect fails after retries → LivePipelineError."""
        mock = MockIB()
        mock.connect_fail_count = 99  # All attempts fail.
        pipeline, _, _ = build_live_pipeline(tmp_path, mock_ib=mock)
        with pytest.raises(LivePipelineError, match="IB connect failed"):
            pipeline.bootstrap()

    def test_bootstrap_appends_run_started_event(
        self, tmp_path: Path,
    ) -> None:
        pipeline, _, persistence = build_live_pipeline(tmp_path)
        pipeline.bootstrap()
        events, _ = persistence.query_events(event_type="RUN_STARTED")
        bootstrap_events = [
            e for e in events
            if e.payload.get("cycle_type") == "BOOTSTRAP"
        ]
        assert len(bootstrap_events) >= 1


# ===========================================================================
# Reconcile (PL4).
# ===========================================================================
class TestReconcileState:
    def test_reconcile_no_state_returns_none_severity(
        self, tmp_path: Path,
    ) -> None:
        pipeline, _, _ = build_live_pipeline(tmp_path)
        pipeline.bootstrap()
        # After bootstrap, no SQLite trades, no IB state.
        report = pipeline.reconcile_state()
        assert report.severity == "NONE"
        assert report.divergences == ()

    def test_reconcile_ib_orphan_position_warn(
        self, tmp_path: Path,
    ) -> None:
        from tests.broker._factories import build_portfolio_item

        mock = MockIB()
        mock.set_portfolio([build_portfolio_item("AAPL", quantity=10)])
        pipeline, _, _ = build_live_pipeline(tmp_path, mock_ib=mock)
        pipeline.bootstrap()
        report = pipeline.reconcile_state()
        assert report.severity == "WARN"
        assert any("AAPL" in d for d in report.divergences)

    def test_pl4_reconcile_critical_raises_when_strict(
        self, tmp_path: Path,
    ) -> None:
        """PL4 — orphan IB order (CRITICAL) + strict=True → raise on
        bootstrap."""
        from tests.broker._factories import build_contract, build_limit_order

        mock = MockIB()
        pipeline, _, _ = build_live_pipeline(tmp_path, mock_ib=mock)
        # Inject an IB-side order that won't have SQLite trace.
        mock.placeOrder(build_contract("FAKE"), build_limit_order())
        with pytest.raises(LivePipelineError, match="reconcile CRITICAL"):
            pipeline.bootstrap()

    def test_reconcile_critical_warn_only_when_not_strict(
        self, tmp_path: Path,
    ) -> None:
        """With reconcile_strict=False, CRITICAL is logged but bootstrap
        completes."""
        from tests.broker._factories import build_contract, build_limit_order

        mock = MockIB()
        pipeline, _, _ = build_live_pipeline(
            tmp_path, mock_ib=mock, reconcile_strict=False,
        )
        mock.placeOrder(build_contract("FAKE"), build_limit_order())
        report = pipeline.bootstrap()
        # bootstrap doesn't raise but reconcile is reported CRITICAL.
        # (The bootstrap calls reconcile internally, so its return is
        # the bootstrap-time reconcile — strict=False allows continue.)
        assert report.severity in ("WARN", "CRITICAL")

    def test_reconcile_ib_disconnect_returns_critical(
        self, tmp_path: Path,
    ) -> None:
        pipeline, mock_ib, _ = build_live_pipeline(tmp_path)
        pipeline.bootstrap()
        mock_ib.disconnect()  # simulate disconnect after bootstrap
        report = pipeline.reconcile_state()
        # Pipeline catches IBConnectionError during reconcile and reports
        # CRITICAL.
        assert report.severity == "CRITICAL"


# ===========================================================================
# Weekly signal eval (PL5 + PL6).
# ===========================================================================
class TestWeeklySignalEval:
    def test_pl5_weekly_eval_with_zero_signals(
        self, tmp_path: Path,
    ) -> None:
        """Default signal_eval returns () — cycle completes cleanly
        with 0 signals (Round 3 candidate stub path)."""
        pipeline, _, _ = build_live_pipeline(tmp_path)
        pipeline.bootstrap()
        result = pipeline.run_weekly_signal_eval()
        assert result.cycle_type == "WEEKLY_SIGNAL_EVAL"
        assert result.status == "COMPLETED"
        assert result.n_signals_evaluated == 0
        assert result.n_orders_placed == 0

    def test_pl5_weekly_eval_persists_orders_when_signals_injected(
        self, tmp_path: Path,
    ) -> None:
        """When tests inject canned PendingOrder tuple via
        signal_eval_callable kwarg, the pipeline persists each as
        PENDING_SUBMIT orders_ledger rows + SIGNAL_DETECTED event."""
        po = make_pending_order(ticker="AAPL")

        def _eval(**_kwargs: object) -> tuple:
            return (po,)

        pipeline, _, persistence = build_live_pipeline(
            tmp_path, signal_eval_callable=_eval,
        )
        pipeline.bootstrap()
        result = pipeline.run_weekly_signal_eval()
        assert result.n_signals_evaluated == 1
        assert result.n_orders_placed == 1
        pending = persistence.get_pending_orders()
        # 4 legs (entry + stop + R1 + R2).
        assert len(pending) == 4
        # All belong to same trade.
        trade_ids = {o.trade_id for o in pending}
        assert len(trade_ids) == 1

    def test_pl6_order_build_error_persists_cancelled(
        self, tmp_path: Path,
    ) -> None:
        """PL6 — invalid PendingOrder → OrderBuildError raised by
        build_ib_bracket → mapped + persisted as CANCELLED entry."""
        po = make_pending_order(pivot=0.0, stop_initial=-1.0)  # invalid

        def _eval(**_kwargs: object) -> tuple:
            return (po,)

        pipeline, _, ps = build_live_pipeline(
            tmp_path, signal_eval_callable=_eval,
        )
        pipeline.bootstrap()
        result = pipeline.run_weekly_signal_eval()
        assert result.n_orders_cancelled == 1
        # Persisted ORDER_CANCELLED event.
        events, _ = ps.query_events(event_type="ORDER_CANCELLED")
        assert len(events) == 1

    def test_weekly_eval_signal_callable_raises_marks_failed(
        self, tmp_path: Path,
    ) -> None:
        def _eval(**_kwargs: object) -> tuple:
            raise RuntimeError("synthetic strategy bug")

        pipeline, _, _ = build_live_pipeline(
            tmp_path, signal_eval_callable=_eval,
        )
        pipeline.bootstrap()
        result = pipeline.run_weekly_signal_eval()
        assert result.status == "FAILED"
        assert result.error_msg is not None


# ===========================================================================
# Daily cycle (PL7 + PL8).
# ===========================================================================
class TestDailyCycle:
    def test_pl7_daily_cycle_places_pending_orders(
        self, tmp_path: Path,
    ) -> None:
        """PL7 — pending orders from Friday eval are picked up Monday."""
        po = make_pending_order(ticker="AAPL")

        def _eval(**_kwargs: object) -> tuple:
            return (po,)

        pipeline, _, _ = build_live_pipeline(
            tmp_path, signal_eval_callable=_eval,
        )
        pipeline.bootstrap()
        pipeline.run_weekly_signal_eval()
        # 4 legs persisted PENDING_SUBMIT.
        result = pipeline.run_daily_cycle()
        assert result.cycle_type == "DAILY_EXEC"
        assert result.n_orders_placed >= 4
        assert result.status == "COMPLETED"

    def test_daily_cycle_no_pending_returns_clean_completed(
        self, tmp_path: Path,
    ) -> None:
        pipeline, _, _ = build_live_pipeline(tmp_path)
        pipeline.bootstrap()
        result = pipeline.run_daily_cycle()
        assert result.status == "COMPLETED"
        assert result.n_orders_placed == 0

    def test_daily_cycle_emits_run_completed_event(
        self, tmp_path: Path,
    ) -> None:
        pipeline, _, persistence = build_live_pipeline(tmp_path)
        pipeline.bootstrap()
        pipeline.run_daily_cycle()
        events, _ = persistence.query_events(event_type="RUN_COMPLETED")
        daily_events = [
            e for e in events
            if "n_fills_processed" in e.payload
        ]
        assert len(daily_events) >= 1


# ===========================================================================
# Scheduler event mapping (PL11).
# ===========================================================================
class TestRecordSchedulerEvent:
    def test_pl11_missed_event_mapped_to_run_failed(
        self, tmp_path: Path,
    ) -> None:
        pipeline, _, persistence = build_live_pipeline(tmp_path)
        pipeline.bootstrap()
        event = JobEvent(
            timestamp=datetime(2026, 5, 12, 22, tzinfo=UTC),
            job_name="WEEKLY_SIGNAL_EVAL",
            kind="MISSED",
            duration_s=None, error_msg=None,
        )
        pipeline.record_scheduler_event(event)
        events, _ = persistence.query_events(event_type="RUN_FAILED")
        missed = [
            e for e in events
            if e.payload.get("reason") == "missed_trigger_window"
        ]
        assert len(missed) == 1
        assert missed[0].payload["job_name"] == "WEEKLY_SIGNAL_EVAL"

    def test_triggered_event_mapped_to_run_started(
        self, tmp_path: Path,
    ) -> None:
        pipeline, _, persistence = build_live_pipeline(tmp_path)
        pipeline.bootstrap()
        event = JobEvent(
            timestamp=datetime(2026, 5, 12, 22, tzinfo=UTC),
            job_name="WEEKLY_SIGNAL_EVAL",
            kind="TRIGGERED",
            duration_s=None, error_msg=None,
        )
        pipeline.record_scheduler_event(event)
        events, _ = persistence.query_events(event_type="RUN_STARTED")
        triggered = [
            e for e in events
            if e.payload.get("job_name") == "WEEKLY_SIGNAL_EVAL"
        ]
        assert len(triggered) >= 1

    def test_completed_event_mapped_to_run_completed(
        self, tmp_path: Path,
    ) -> None:
        pipeline, _, persistence = build_live_pipeline(tmp_path)
        pipeline.bootstrap()
        event = JobEvent(
            timestamp=datetime(2026, 5, 12, 22, tzinfo=UTC),
            job_name="DAILY_EXEC",
            kind="COMPLETED",
            duration_s=12.5, error_msg=None,
        )
        pipeline.record_scheduler_event(event)
        events, _ = persistence.query_events(event_type="RUN_COMPLETED")
        completed = [
            e for e in events
            if e.payload.get("job_name") == "DAILY_EXEC"
        ]
        assert len(completed) >= 1
        assert completed[0].payload["duration_s"] == 12.5

    def test_failed_event_mapped_to_run_failed(
        self, tmp_path: Path,
    ) -> None:
        pipeline, _, persistence = build_live_pipeline(tmp_path)
        pipeline.bootstrap()
        event = JobEvent(
            timestamp=datetime(2026, 5, 12, 22, tzinfo=UTC),
            job_name="WEEKLY_SIGNAL_EVAL",
            kind="FAILED",
            duration_s=1.0,
            error_msg="strategy bug",
        )
        pipeline.record_scheduler_event(event)
        events, _ = persistence.query_events(event_type="RUN_FAILED")
        failed = [
            e for e in events
            if e.payload.get("error_msg") == "strategy bug"
        ]
        assert len(failed) == 1


# ===========================================================================
# Shutdown / context manager.
# ===========================================================================
class TestShutdown:
    def test_shutdown_disconnects_ib(self, tmp_path: Path) -> None:
        pipeline, mock_ib, _ = build_live_pipeline(tmp_path)
        pipeline.bootstrap()
        assert mock_ib.isConnected()
        pipeline.shutdown()
        assert not mock_ib.isConnected()

    def test_shutdown_idempotent(self, tmp_path: Path) -> None:
        pipeline, _, _ = build_live_pipeline(tmp_path)
        pipeline.shutdown()  # no-op, no exception
        pipeline.shutdown()


class TestContextManager:
    def test_with_block_bootstraps_and_shuts_down(
        self, tmp_path: Path,
    ) -> None:
        pipeline, mock_ib, _ = build_live_pipeline(tmp_path)
        with pipeline:
            assert mock_ib.isConnected()
        assert not mock_ib.isConnected()


# ===========================================================================
# AUDIT FOLLOW-UP placeholders (PL9, PL10, PL12 — documented for audit).
# ===========================================================================
class TestAuditFollowUpPlaceholders:
    """Tests marquant les axes audit follow-up obligatoire (PL9 / PL10
    / PL12 — state machine integration + FX fail-closed full path).
    Round 3 candidate scope = stub paths."""

    def test_pl12_fx_fail_skips_placement_documented_for_audit(
        self, tmp_path: Path,
    ) -> None:
        """PL12 stub — full FX fail-closed wiring deferred to audit
        follow-up (axe 2). Documents the contract via docstring."""
        cfg = make_live_config(tmp_path)
        assert cfg.fx_no_fallback is True  # CLAUDE.md Q4 immuable

    def test_state_machine_continuation_stub_documented(
        self, tmp_path: Path,
    ) -> None:
        """PL9/PL10 stub — state machine continuation deferred to
        audit follow-up (axe 3). Round 3 candidate emits debug logs
        per active trade ; full exit_engine wiring validated by audit."""
        po = make_pending_order(ticker="AAPL")

        def _eval(**_kwargs: object) -> tuple:
            return (po,)

        pipeline, _, _ = build_live_pipeline(
            tmp_path, signal_eval_callable=_eval,
        )
        pipeline.bootstrap()
        pipeline.run_weekly_signal_eval()
        # Daily cycle runs, _process_fills_and_state iterates 0 active
        # trades (no fills processed yet in stub path).
        result = pipeline.run_daily_cycle()
        # Currently 0 fills + 0 closed — audit follow-up wires real
        # state machine integration.
        assert result.n_fills_processed == 0
        assert result.n_trades_closed == 0


# ===========================================================================
# AUDIT FOLLOW-UP — additional tests post-Round 3 candidate (axes 1+2+3+4).
# ===========================================================================
class TestAuditFollowUpAxe1ReconcileExtended:
    """Audit follow-up axe 1 — exhaustive state reconcile."""

    def test_reconcile_sqlite_only_pending_marked_warn(
        self, tmp_path: Path,
    ) -> None:
        """Audit axe 1 — SQLite pending order with no IB counterpart →
        WARN (filled or cancelled out-of-band)."""
        from datetime import UTC
        from datetime import datetime as _dt

        from trader_bot.state.persistence import OrderLedgerEntry

        po = make_pending_order(ticker="AAPL")

        def _eval(**_kwargs: object) -> tuple:
            return (po,)

        pipeline, _, persistence = build_live_pipeline(
            tmp_path, signal_eval_callable=_eval,
        )
        pipeline.bootstrap()
        pipeline.run_weekly_signal_eval()
        # Mutate one orders_ledger row to simulate an IB-side ack
        # (ib_order_id assigned) but absent from MockIB openTrades.
        now = _dt.now(UTC)
        persistence.upsert_order(OrderLedgerEntry(
            client_order_id="orphan-coid",
            trade_id=persistence.get_pending_orders()[0].trade_id,
            ib_order_id=999_999,
            ticker="AAPL", order_type="LMT_ENTRY", side="BUY",
            quantity=10, limit_price=200.0, stop_price=None,
            status="SUBMITTED", avg_fill_price=None, filled_quantity=0,
            submitted_at=now, last_update_at=now, reject_reason=None,
        ))
        report = pipeline.reconcile_state()
        # SQLite has 999_999 perm_id ; MockIB doesn't.
        assert any("999999" in d for d in report.divergences) or any(
            "SQLite pending" in d for d in report.divergences
        )


class TestAuditFollowUpAxe2OrderBuildErrorMappingExhaustive:
    """Audit follow-up axe 2 — exhaustive mapping coverage on actual
    broker/orders.py raise sites."""

    def test_lot_size_must_be_maps_to_qty_zero(self) -> None:
        """Actual message from broker/orders.py:191 (compute_qty
        lot_size<1)."""
        err = OrderBuildError("compute_quantity_for_budget: lot_size must be >= 1, got 0")
        assert _map_order_build_error_to_cancellation_reason(err) == (
            "CANCELLED_QTY_ZERO"
        )

    def test_invalid_r_per_share_maps_to_invalid_r(self) -> None:
        """Actual message from broker/orders.py:186 (compute_qty r<=0)."""
        err = OrderBuildError(
            "compute_quantity_for_budget: invalid r_per_share_usd 0.0",
        )
        assert _map_order_build_error_to_cancellation_reason(err) == (
            "CANCELLED_INVALID_R"
        )

    def test_build_ib_bracket_invalid_pivot_maps_correctly(self) -> None:
        """Actual message from broker/orders.py:296 (pivot<=0 build)."""
        err = OrderBuildError(
            "build_ib_bracket: invalid pivot 0.0 for ticker AAPL (must be > 0)",
        )
        assert _map_order_build_error_to_cancellation_reason(err) == (
            "CANCELLED_INVALID_R"
        )

    def test_build_ib_bracket_invalid_r_maps_correctly(self) -> None:
        """Actual message from broker/orders.py:305 (R<=0)."""
        err = OrderBuildError(
            "build_ib_bracket: invalid R = pivot - stop_initial = -5.0 "
            "(must be > 0 for a long bracket)",
        )
        assert _map_order_build_error_to_cancellation_reason(err) == (
            "CANCELLED_INVALID_R"
        )

    def test_resolve_entry_limit_invalid_pivot_maps_correctly(self) -> None:
        """Actual message from broker/orders.py:244."""
        err = OrderBuildError(
            "_resolve_entry_limit: invalid pivot 0.0 for ticker AAPL "
            "(entry_max NaN, no fallback available)",
        )
        assert _map_order_build_error_to_cancellation_reason(err) == (
            "CANCELLED_INVALID_R"
        )

    def test_invalid_fx_rate_exact_message_maps_correctly(self) -> None:
        """Actual message from broker/orders.py:180."""
        err = OrderBuildError(
            "compute_quantity_for_budget: invalid fx_rate 0.0 (Q4 FAIL-CLOSED)",
        )
        assert _map_order_build_error_to_cancellation_reason(err) == (
            "CANCELLED_NO_DATA"
        )

    def test_qty_zero_exact_message_maps_correctly(self) -> None:
        """Actual message from broker/orders.py:344 (qty=0 after round)."""
        err = OrderBuildError(
            "build_ib_bracket: qty=0 after rounding for ticker AAPL "
            "(budget=10.0 EUR, fx=1.1, R=5.0 USD)",
        )
        assert _map_order_build_error_to_cancellation_reason(err) == (
            "CANCELLED_QTY_ZERO"
        )

    def test_invalid_split_ratio_exact_message_maps_correctly(self) -> None:
        """Actual message from broker/orders.py:143."""
        err = OrderBuildError(
            "adjusted_to_raw_price: invalid split ratio 0.0 on 2024-01-15",
        )
        assert _map_order_build_error_to_cancellation_reason(err) == (
            "CANCELLED_NO_DATA"
        )


class TestAuditFollowUpAxe3StrategyHelpersDirect:
    """Audit follow-up axe 3 — strategy.* helpers direct usage."""

    def test_default_signal_eval_imports_strategy_helpers(
        self, tmp_path: Path,
    ) -> None:
        """Lock v1.1 §L1 contract — _default_signal_eval must lazy-import
        strategy.filters/score/pivot/order_engine helpers. This test
        verifies the imports succeed without runtime error (the actual
        per-ticker wiring is deferred Phase 4-bis ; this test gates
        the import contract)."""
        pipeline, _, _ = build_live_pipeline(tmp_path)
        pipeline.bootstrap()
        # Call _default_signal_eval directly with realistic args ;
        # imports must succeed + return ().
        from datetime import date as _date

        from tests.pipeline._factories import make_fresh_macro_report
        from trader_bot.pipeline.live import LivePipelineConfig

        cfg = LivePipelineConfig(
            strategy_config_path=tmp_path / "strat.yaml",
            universe_yaml_path=tmp_path / "uni.yaml",
            macro_calendar_path=tmp_path / "macro.yaml",
            db_path=tmp_path / "state.db",
        )
        result = pipeline._default_signal_eval(
            macro_report=make_fresh_macro_report(),
            config=cfg, today=_date(2026, 5, 12),
        )
        assert result == ()


class TestAuditFollowUpAxe4SchedulerCallbackImpact:
    """Audit follow-up axe 4 — scheduler callback failures + transaction
    atomicity + event_append failure swallow."""

    def test_event_append_failure_logged_not_crashes(
        self, tmp_path: Path,
    ) -> None:
        """_append_event_safely catches PersistenceError without
        crashing the pipeline. Test by closing the persistence store
        mid-cycle then appending an event."""
        from datetime import UTC
        from datetime import datetime as _dt

        from trader_bot.state.persistence import EventRecord

        pipeline, _, persistence = build_live_pipeline(tmp_path)
        pipeline.bootstrap()
        # Force a future event_append to fail by closing the store.
        persistence.close()
        # _append_event_safely swallows ; no exception bubbles.
        pipeline._append_event_safely(EventRecord(
            event_id="evt-after-close",
            timestamp=_dt.now(UTC),
            run_id=None, trade_id=None,
            event_type="RUN_STARTED",
            payload={},
        ))
        # Pipeline still alive — sanity check.
        assert pipeline is not None

    def test_weekly_eval_failure_marks_failed_status(
        self, tmp_path: Path,
    ) -> None:
        """If signal_eval_callable raises mid-iteration, run is marked
        FAILED + RUN_FAILED event appended (transaction atomic via
        PersistenceStore.fail_run)."""
        def _eval(**_kwargs: object) -> tuple:
            raise RuntimeError("synthetic mid-eval failure")

        pipeline, _, persistence = build_live_pipeline(
            tmp_path, signal_eval_callable=_eval,
        )
        pipeline.bootstrap()
        result = pipeline.run_weekly_signal_eval()
        assert result.status == "FAILED"
        # RUN_FAILED event persisted (atomic — separate transaction).
        failed_events, _ = persistence.query_events(event_type="RUN_FAILED")
        assert len(failed_events) >= 1
