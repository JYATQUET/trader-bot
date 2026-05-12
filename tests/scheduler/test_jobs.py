"""Unit tests for trader_bot.scheduler.jobs.

Per ``brief_scheduler_jobs_v1_0.md`` §6-§7 + 2 implementation notes
Strategist acquittées (§6.1 namespace discipline JobEvent, §6.2 MISSED
mapping côté caller).

Covers :
* PR1-PR4 GF-2 mode safety (SC1, SC2)
* SC3 start idempotent
* SC4 callback raise → FAILED event + scheduler alive
* SC5 manual triggers without start
* SC6 event sequence TRIGGERED → COMPLETED
* SC7 shutdown wait
* MISSED emission via emit_missed
* on_job_event swallowing buggy listener
* YAML roundtrip + defaults
* Introspection get_next_run_time

Mocks : ``MockScheduler`` only (SCH-Q9 lock — no BackgroundScheduler
real in CI).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.scheduler._factories import (
    MockScheduler,
    make_scheduler_factory,
)
from trader_bot.scheduler.jobs import (
    JobEvent,
    JobScheduler,
    JobSchedulerConfig,
    SchedulerError,
)

# ---------------------------------------------------------------------------
# Discipline check — namespace JobEvent NOT imported from apscheduler.
# ---------------------------------------------------------------------------
# Per Strategist §6.1 lock : never ``from apscheduler.events import JobEvent``.
# This test file imports only from trader_bot.scheduler.jobs.


# ---------------------------------------------------------------------------
# Helpers.
# ---------------------------------------------------------------------------
def _build_scheduler(
    *,
    mock: MockScheduler | None = None,
    mode: str = "PAPER_TRADING",
    weekly_cb=None,
    daily_cb=None,
    on_event=None,
) -> tuple[JobScheduler, MockScheduler, list[str], list[str], list[JobEvent]]:
    """Return (sched, mock, weekly_calls, daily_calls, events) for tests."""
    weekly_calls: list[str] = []
    daily_calls: list[str] = []
    events: list[JobEvent] = []

    def _weekly() -> None:
        weekly_calls.append("weekly")
        if weekly_cb is not None:
            weekly_cb()

    def _daily() -> None:
        daily_calls.append("daily")
        if daily_cb is not None:
            daily_cb()

    def _capture(event: JobEvent) -> None:
        events.append(event)
        if on_event is not None:
            on_event(event)

    if mock is None:
        mock = MockScheduler()
    sched = JobScheduler(
        config=JobSchedulerConfig(),
        operating_mode=mode,  # type: ignore[arg-type]
        weekly_callback=_weekly,
        daily_callback=_daily,
        on_job_event=_capture,
        scheduler_factory=make_scheduler_factory(mock),
    )
    return sched, mock, weekly_calls, daily_calls, events


# ===========================================================================
# JobSchedulerConfig.
# ===========================================================================
class TestJobSchedulerConfig:
    def test_defaults_match_brief(self) -> None:
        cfg = JobSchedulerConfig()
        assert cfg.timezone == "Europe/Brussels"
        assert cfg.weekly_cron_day_of_week == "fri"
        assert cfg.weekly_cron_hour == 22
        assert cfg.weekly_cron_minute == 0
        assert cfg.daily_cron_day_of_week == "mon-fri"
        assert cfg.daily_cron_hour == 15
        assert cfg.daily_cron_minute == 30
        assert cfg.job_max_runtime_s == 600.0

    def test_from_yaml(self, tmp_path: Path) -> None:
        path = tmp_path / "scheduler.yaml"
        path.write_text(
            "timezone: UTC\n"
            "weekly_signal_eval:\n"
            "  day_of_week: sat\n"
            "  hour: 23\n"
            "  minute: 15\n"
            "daily_exec:\n"
            "  day_of_week: tue\n"
            "  hour: 9\n"
            "  minute: 45\n"
            "job_max_runtime_s: 120.0\n",
            encoding="utf-8",
        )
        cfg = JobSchedulerConfig.from_yaml(path)
        assert cfg.timezone == "UTC"
        assert cfg.weekly_cron_day_of_week == "sat"
        assert cfg.weekly_cron_hour == 23
        assert cfg.daily_cron_hour == 9
        assert cfg.job_max_runtime_s == 120.0

    def test_from_yaml_empty_uses_defaults(self, tmp_path: Path) -> None:
        path = tmp_path / "scheduler-empty.yaml"
        path.write_text("", encoding="utf-8")
        cfg = JobSchedulerConfig.from_yaml(path)
        assert cfg.timezone == "Europe/Brussels"

    def test_shipped_yaml_loadable(self) -> None:
        """The shipped ``configs/scheduler.yaml`` parses cleanly."""
        cfg = JobSchedulerConfig.from_yaml("configs/scheduler.yaml")
        assert cfg.timezone == "Europe/Brussels"
        assert cfg.weekly_cron_hour == 22
        assert cfg.daily_cron_hour == 15


# ===========================================================================
# JobScheduler init (SC1 / SC2 GF-2 trigger).
# ===========================================================================
class TestJobSchedulerInit:
    def test_init_paper_mode_accepted(self) -> None:
        sched, _, _, _, _ = _build_scheduler()
        assert sched is not None

    def test_init_backtest_mode_accepted_but_start_refuses(self) -> None:
        sched, _, _, _, _ = _build_scheduler(mode="BACKTEST")
        # init OK ; start raises.
        with pytest.raises(SchedulerError, match="BACKTEST"):
            sched.start()

    def test_sc1_refuses_live_mode_at_init(self) -> None:
        with pytest.raises(ValueError, match="paper trading only"):
            JobScheduler(
                config=JobSchedulerConfig(),
                operating_mode="LIVE",  # type: ignore[arg-type]
                weekly_callback=lambda: None,
                daily_callback=lambda: None,
            )

    def test_refuses_pilot_mode(self) -> None:
        with pytest.raises(ValueError, match="paper trading only"):
            JobScheduler(
                config=JobSchedulerConfig(),
                operating_mode="PILOT",  # type: ignore[arg-type]
                weekly_callback=lambda: None,
                daily_callback=lambda: None,
            )


# ===========================================================================
# Lifecycle (SC2 + SC3 + SC7).
# ===========================================================================
class TestLifecycle:
    def test_start_invokes_underlying_scheduler(self) -> None:
        sched, mock, *_ = _build_scheduler()
        sched.start()
        assert sched.is_running()
        assert mock.start_calls == 1

    def test_sc2_start_refuses_backtest_mode(self) -> None:
        sched, _, *_ = _build_scheduler(mode="BACKTEST")
        with pytest.raises(SchedulerError, match="BACKTEST"):
            sched.start()

    def test_sc3_start_idempotent_no_double_invocation(self) -> None:
        sched, mock, *_ = _build_scheduler()
        sched.start()
        before = mock.start_calls
        sched.start()  # no-op
        assert mock.start_calls == before

    def test_start_raises_on_underlying_failure(self) -> None:
        mock = MockScheduler()
        mock.start_raises = True
        sched, _, _, _, _ = _build_scheduler(mock=mock)
        with pytest.raises(SchedulerError, match="failed"):
            sched.start()

    def test_sc7_shutdown_wait_true(self) -> None:
        sched, mock, *_ = _build_scheduler()
        sched.start()
        sched.shutdown(wait=True)
        assert mock.shutdown_calls == [True]
        assert not sched.is_running()

    def test_shutdown_wait_false(self) -> None:
        sched, mock, *_ = _build_scheduler()
        sched.start()
        sched.shutdown(wait=False)
        assert mock.shutdown_calls == [False]

    def test_shutdown_idempotent_when_never_started(self) -> None:
        sched, _, *_ = _build_scheduler()
        sched.shutdown()  # no-op, no exception

    def test_shutdown_idempotent_double_call(self) -> None:
        sched, _, *_ = _build_scheduler()
        sched.start()
        sched.shutdown()
        sched.shutdown()  # second call no-op

    def test_is_running_false_before_start(self) -> None:
        sched, _, *_ = _build_scheduler()
        assert sched.is_running() is False

    def test_restart_reuses_existing_scheduler_instance(self) -> None:
        """After shutdown, calling start() again must not re-instantiate
        the underlying scheduler (factory call only happens once)."""
        sched, mock, *_ = _build_scheduler()
        sched.start()
        first_calls = mock.start_calls
        sched.shutdown()
        sched.start()
        assert mock.start_calls == first_calls + 1
        # Same MockScheduler instance reused (factory not called twice).
        # Hard to assert directly without instrumenting factory, but
        # mock state confirms : start_calls progresses on same instance.


# ===========================================================================
# Callback wrapping (SC4 + SC6).
# ===========================================================================
class TestCallbackWrapping:
    def test_sc6_event_sequence_triggered_then_completed(self) -> None:
        """SC6 — happy path emits TRIGGERED → COMPLETED in order."""
        sched, mock, _, _, events = _build_scheduler()
        sched.start()
        mock.invoke_job("weekly_signal_eval")
        kinds = [e.kind for e in events]
        assert "TRIGGERED" in kinds
        assert "COMPLETED" in kinds
        # Order : TRIGGERED before COMPLETED.
        i_triggered = kinds.index("TRIGGERED")
        i_completed = kinds.index("COMPLETED")
        assert i_triggered < i_completed

    def test_sc4_callback_raise_logs_and_emits_failed_event(self) -> None:
        """SC4 — callback raises → FAILED event + scheduler alive."""
        def _boom() -> None:
            msg = "broker disconnected mid-cycle"
            raise RuntimeError(msg)

        sched, mock, _, _, events = _build_scheduler(weekly_cb=_boom)
        sched.start()
        # Calling the job should NOT propagate.
        mock.invoke_job("weekly_signal_eval")
        # Scheduler still running.
        assert sched.is_running()
        # FAILED event surfaced.
        kinds = [e.kind for e in events]
        assert "TRIGGERED" in kinds
        assert "FAILED" in kinds
        failed = next(e for e in events if e.kind == "FAILED")
        assert failed.error_msg == "broker disconnected mid-cycle"
        assert failed.duration_s is not None
        assert failed.duration_s >= 0

    def test_completed_event_carries_duration(self) -> None:
        sched, mock, *_, events = _build_scheduler()
        sched.start()
        mock.invoke_job("daily_exec")
        completed = next(e for e in events if e.kind == "COMPLETED")
        assert completed.duration_s is not None
        assert completed.duration_s >= 0

    def test_on_job_event_listener_swallowed_on_raise(self) -> None:
        """A buggy listener never kills the scheduler."""
        def _bad_listener(event: JobEvent) -> None:
            raise RuntimeError("listener broken")

        weekly_calls: list[str] = []
        sched = JobScheduler(
            config=JobSchedulerConfig(),
            operating_mode="PAPER_TRADING",
            weekly_callback=lambda: weekly_calls.append("w"),
            daily_callback=lambda: None,
            on_job_event=_bad_listener,
            scheduler_factory=make_scheduler_factory(MockScheduler()),
        )
        sched.start()
        # Trigger manually — listener raises, but trigger doesn't.
        sched.trigger_weekly_now()
        assert weekly_calls == ["w"]

    def test_on_job_event_none_no_crash(self) -> None:
        """When on_job_event is None, internal _emit is a no-op."""
        weekly_calls: list[str] = []
        sched = JobScheduler(
            config=JobSchedulerConfig(),
            operating_mode="PAPER_TRADING",
            weekly_callback=lambda: weekly_calls.append("w"),
            daily_callback=lambda: None,
            on_job_event=None,
            scheduler_factory=make_scheduler_factory(MockScheduler()),
        )
        sched.trigger_weekly_now()  # no listener, no exception
        assert weekly_calls == ["w"]


# ===========================================================================
# Manual triggers (SC5).
# ===========================================================================
class TestManualTrigger:
    def test_sc5_trigger_weekly_now_without_start(self) -> None:
        sched, _, weekly_calls, _, events = _build_scheduler()
        sched.trigger_weekly_now()
        assert weekly_calls == ["weekly"]
        kinds = [e.kind for e in events]
        assert kinds == ["TRIGGERED", "COMPLETED"]

    def test_trigger_daily_now_emits_events(self) -> None:
        sched, _, _, daily_calls, events = _build_scheduler()
        sched.trigger_daily_now()
        assert daily_calls == ["daily"]
        assert {e.kind for e in events} == {"TRIGGERED", "COMPLETED"}
        # job_name = DAILY_EXEC.
        assert all(e.job_name == "DAILY_EXEC" for e in events)

    def test_trigger_weekly_now_failure_still_emits_failed(self) -> None:
        def _boom() -> None:
            raise ValueError("synthetic")

        sched, _, _, _, events = _build_scheduler(weekly_cb=_boom)
        sched.trigger_weekly_now()
        kinds = [e.kind for e in events]
        assert "FAILED" in kinds


# ===========================================================================
# emit_missed (caller integration).
# ===========================================================================
class TestEmitMissed:
    def test_emit_missed_weekly_surfaces_event(self) -> None:
        sched, _, _, _, events = _build_scheduler()
        sched.emit_missed("WEEKLY_SIGNAL_EVAL")
        assert len(events) == 1
        assert events[0].kind == "MISSED"
        assert events[0].job_name == "WEEKLY_SIGNAL_EVAL"
        assert events[0].duration_s is None
        assert events[0].error_msg is None

    def test_emit_missed_daily_surfaces_event(self) -> None:
        sched, _, _, _, events = _build_scheduler()
        sched.emit_missed("DAILY_EXEC")
        assert events[0].kind == "MISSED"
        assert events[0].job_name == "DAILY_EXEC"


# ===========================================================================
# Introspection.
# ===========================================================================
class TestIntrospection:
    def test_get_next_run_time_when_running(self) -> None:
        sched, _, *_ = _build_scheduler()
        sched.start()
        ts = sched.get_next_run_time("WEEKLY_SIGNAL_EVAL")
        assert ts is not None  # MockScheduler returns now+1d

    def test_get_next_run_time_when_not_started_returns_none(self) -> None:
        sched, _, *_ = _build_scheduler()
        assert sched.get_next_run_time("WEEKLY_SIGNAL_EVAL") is None

    def test_get_next_run_time_both_jobs_registered(self) -> None:
        sched, _, *_ = _build_scheduler()
        sched.start()
        assert sched.get_next_run_time("WEEKLY_SIGNAL_EVAL") is not None
        assert sched.get_next_run_time("DAILY_EXEC") is not None

    def test_get_next_run_time_returns_none_if_job_missing(self) -> None:
        """Defensive : if apscheduler reports the job as missing (e.g.
        removed at runtime), get_next_run_time returns None."""
        sched, mock, *_ = _build_scheduler()
        sched.start()
        # Simulate apscheduler losing the job (rare but defensive).
        mock._jobs.clear()  # test seam — direct field access
        assert sched.get_next_run_time("WEEKLY_SIGNAL_EVAL") is None


# ===========================================================================
# Context manager + add_job kwargs probe.
# ===========================================================================
class TestContextManager:
    def test_with_block_starts_and_shuts_down(self) -> None:
        mock = MockScheduler()
        sched, _, *_ = _build_scheduler(mock=mock)
        with sched:
            assert sched.is_running()
        assert mock.shutdown_calls == [True]
        assert not sched.is_running()


class TestRegisterJobs:
    def test_add_job_called_with_cron_kwargs(self) -> None:
        """Verify _register_jobs passes correct kwargs to add_job."""
        sched, mock, *_ = _build_scheduler()
        sched.start()
        weekly = mock.get_job("weekly_signal_eval")
        daily = mock.get_job("daily_exec")
        assert weekly is not None
        assert daily is not None
        assert weekly.trigger_args["day_of_week"] == "fri"
        assert weekly.trigger_args["hour"] == 22
        assert weekly.trigger_args["minute"] == 0
        assert weekly.trigger_args["timezone"] == "Europe/Brussels"
        assert daily.trigger_args["day_of_week"] == "mon-fri"
        assert daily.trigger_args["hour"] == 15
        assert daily.trigger_args["minute"] == 30
