"""apscheduler façade — Phase 4 module 17.

Per ``docs/briefs/brief_scheduler_jobs_v1_0.md`` v1.0 + 2 implementation
notes Strategist acquittées sans lock (§6.1 namespace discipline,
§6.2 MISSED mapping côté caller module 19).

This module wraps :mod:`apscheduler.schedulers.background.
BackgroundScheduler` behind a thin, testable façade. It registers
**two callbacks** (weekly signal eval + daily exec) provided by the
caller (module 19 ``pipeline/live.py``) and triggers them on cron
schedules. No business logic lives here.

**Namespace discipline — JobEvent** : our :class:`JobEvent` dataclass
is **distinct from** :class:`apscheduler.events.JobEvent`
(apscheduler's native event-flag class hierarchy). Our JobEvent
represents the higher-level callback lifecycle seen by the caller
(``TRIGGERED / COMPLETED / FAILED / MISSED``). **Never import**
``from apscheduler.events import JobEvent`` in this module nor in
its tests (Strategist lock §6.1).

**Caller mapping (module 19 reference, NOT implemented here)** : the
caller transforms our :class:`JobEvent` into a
:class:`trader_bot.state.persistence.EventRecord` for
``events_ledger`` write via this skeleton :

.. code-block:: python

    def record_scheduler_event(event: JobEvent, store: PersistenceStore):
        if event.kind == "TRIGGERED":
            ev_type = "RUN_STARTED"
        elif event.kind == "COMPLETED":
            ev_type = "RUN_COMPLETED"
        elif event.kind in ("FAILED", "MISSED"):
            ev_type = "RUN_FAILED"
        payload = {
            "job_name": event.job_name,
            "duration_s": event.duration_s,
            "error_msg": event.error_msg,
        }
        if event.kind == "MISSED":
            payload["reason"] = "missed_trigger_window"
        store.append_event(EventRecord(
            event_id=str(uuid.uuid4()),
            timestamp=event.timestamp,
            run_id=None, trade_id=None,
            event_type=ev_type, payload=payload,
        ))
"""

from __future__ import annotations

import time
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import yaml

from trader_bot.state.types import OperatingMode
from trader_bot.utils.logging import logger

# ---------------------------------------------------------------------------
# Public type aliases.
# ---------------------------------------------------------------------------
JobName = Literal["WEEKLY_SIGNAL_EVAL", "DAILY_EXEC"]

JobEventKind = Literal["TRIGGERED", "COMPLETED", "FAILED", "MISSED"]
"""4 lifecycle states emitted by :class:`JobScheduler` to its caller.

* ``TRIGGERED`` — wrapper entered, callback about to run.
* ``COMPLETED`` — callback returned without raising.
* ``FAILED`` — callback raised an ``Exception`` (caught + logged, scheduler
  keeps running).
* ``MISSED`` — apscheduler reported a missed trigger window (e.g. previous
  run took too long). Surfaced via listener (Phase 5 dashboard input).
"""

# ``OperatingMode`` is now imported from
# :mod:`trader_bot.state.types` (Phase 6+ DEC-029 — single source of
# truth, IDEA-027 P2 resolved). Local declaration removed.


# ---------------------------------------------------------------------------
# Errors.
# ---------------------------------------------------------------------------
class SchedulerError(RuntimeError):
    """Raised on definitive scheduler failures (already-running,
    apscheduler crash on start, BACKTEST mode start refused, etc.)."""


# ---------------------------------------------------------------------------
# Dataclasses.
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class JobSchedulerConfig:
    """Cron schedules + timezone config for the Phase 4 scheduler."""

    timezone: str = "Europe/Brussels"
    # Weekly job (Friday US close — "belle au bois dormant" eval).
    weekly_cron_day_of_week: str = "fri"
    weekly_cron_hour: int = 22
    weekly_cron_minute: int = 0
    # Daily exec job (mon-fri US open — place orders + monitor fills).
    daily_cron_day_of_week: str = "mon-fri"
    daily_cron_hour: int = 15
    daily_cron_minute: int = 30
    # Documentary hard cap (not enforced v1.0 — see SCH-Q6 lock).
    job_max_runtime_s: float = 600.0

    @classmethod
    def from_yaml(cls, path: str | Path) -> JobSchedulerConfig:
        """Load config from ``configs/scheduler.yaml`` (or override).

        Missing keys fall back to dataclass defaults (cf.
        ``IBPaperConfig.from_yaml`` pattern — ``slots=True`` requires
        instantiation to access defaults).
        """
        defaults = cls()
        payload = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        weekly = payload.get("weekly_signal_eval", {})
        daily = payload.get("daily_exec", {})
        return cls(
            timezone=payload.get("timezone", defaults.timezone),
            weekly_cron_day_of_week=weekly.get(
                "day_of_week", defaults.weekly_cron_day_of_week,
            ),
            weekly_cron_hour=int(weekly.get(
                "hour", defaults.weekly_cron_hour,
            )),
            weekly_cron_minute=int(weekly.get(
                "minute", defaults.weekly_cron_minute,
            )),
            daily_cron_day_of_week=daily.get(
                "day_of_week", defaults.daily_cron_day_of_week,
            ),
            daily_cron_hour=int(daily.get(
                "hour", defaults.daily_cron_hour,
            )),
            daily_cron_minute=int(daily.get(
                "minute", defaults.daily_cron_minute,
            )),
            job_max_runtime_s=float(payload.get(
                "job_max_runtime_s", defaults.job_max_runtime_s,
            )),
        )


@dataclass(frozen=True, slots=True)
class JobEvent:
    """One scheduler event surfaced to the caller.

    **Distinct from** ``apscheduler.events.JobEvent`` (the upstream
    library's native event-flag class). Our :class:`JobEvent`
    represents the higher-level callback lifecycle (``TRIGGERED /
    COMPLETED / FAILED / MISSED``). The two share a name but
    different namespaces — discipline ``__init__`` re-exports +
    docstring per Strategist §6.1.
    """

    timestamp: datetime
    job_name: JobName
    kind: JobEventKind
    duration_s: float | None
    error_msg: str | None


# ---------------------------------------------------------------------------
# Constants (job ids in apscheduler).
# ---------------------------------------------------------------------------
_WEEKLY_JOB_ID: str = "weekly_signal_eval"
_DAILY_JOB_ID: str = "daily_exec"
_JOB_NAMES: dict[str, JobName] = {
    _WEEKLY_JOB_ID: "WEEKLY_SIGNAL_EVAL",
    _DAILY_JOB_ID: "DAILY_EXEC",
}


# ---------------------------------------------------------------------------
# JobScheduler — façade.
# ---------------------------------------------------------------------------
class JobScheduler:
    """apscheduler façade — registers + triggers Phase 4 jobs.

    Per brief §3.2. Mode safety (GF-2 héritage modules 15/18) :
    refuses ``__init__`` if ``operating_mode not in ("PAPER_TRADING",
    "BACKTEST")`` ; ``start()`` refuses BACKTEST défensif (second
    line of defence).

    Lifecycle examples are in the module docstring.
    """

    def __init__(
        self,
        config: JobSchedulerConfig,
        operating_mode: OperatingMode,
        *,
        weekly_callback: Callable[[], None],
        daily_callback: Callable[[], None],
        on_job_event: Callable[[JobEvent], None] | None = None,
        scheduler_factory: Callable[[], Any] | None = None,
    ) -> None:
        if operating_mode not in ("PAPER_TRADING", "BACKTEST"):
            msg = (
                f"JobScheduler refuses operating_mode={operating_mode!r} — "
                f"CLAUDE.md immuable constraint, paper trading only "
                f"(GF-2 kill switch trigger, héritage modules 15/18)."
            )
            raise ValueError(msg)
        self._config = config
        self._operating_mode: OperatingMode = operating_mode
        self._weekly_callback = weekly_callback
        self._daily_callback = daily_callback
        self._on_job_event = on_job_event
        self._scheduler_factory = scheduler_factory or _default_scheduler_factory
        self._scheduler: Any | None = None
        self._started: bool = False

    # ------------------------------------------------------------------
    # Lifecycle.
    # ------------------------------------------------------------------
    def start(self) -> None:
        """Start the underlying scheduler.

        Refuses if ``operating_mode == "BACKTEST"`` (second line of
        defence). Idempotent if already started (no-op + DEBUG log,
        no exception).

        Raises:
            SchedulerError: On BACKTEST mode or underlying start failure.
        """
        if self._operating_mode != "PAPER_TRADING":
            msg = (
                f"JobScheduler.start() refused: operating_mode="
                f"{self._operating_mode!r} (defensive double-check). "
                f"BACKTEST mode must not run the live scheduler."
            )
            raise SchedulerError(msg)

        if self._started and self.is_running():
            logger.bind(event="scheduler_start_noop").debug(
                "JobScheduler.start() no-op: already running.",
            )
            return

        if self._scheduler is None:
            self._scheduler = self._scheduler_factory()
            self._register_jobs()

        try:
            self._scheduler.start()
        except Exception as err:
            msg = f"JobScheduler.start() failed: {err}"
            logger.bind(event="scheduler_start_failed", error=str(err)).error(msg)
            raise SchedulerError(msg) from err

        self._started = True
        logger.bind(
            event="scheduler_started",
            mode=self._operating_mode,
            timezone=self._config.timezone,
            weekly_cron=(
                f"{self._config.weekly_cron_day_of_week} "
                f"{self._config.weekly_cron_hour:02d}:"
                f"{self._config.weekly_cron_minute:02d}"
            ),
            daily_cron=(
                f"{self._config.daily_cron_day_of_week} "
                f"{self._config.daily_cron_hour:02d}:"
                f"{self._config.daily_cron_minute:02d}"
            ),
        ).info(
            "JobScheduler started (mode={}, tz={}, weekly={} daily={}).",
            self._operating_mode, self._config.timezone,
            self._config.weekly_cron_day_of_week,
            self._config.daily_cron_day_of_week,
        )

    def shutdown(self, *, wait: bool = True) -> None:
        """Stop the scheduler. If ``wait=True`` (default), blocks until
        in-flight jobs finish. Idempotent."""
        if self._scheduler is None or not self._started:
            return
        with suppress(Exception):
            self._scheduler.shutdown(wait=wait)
        self._started = False
        logger.bind(event="scheduler_shutdown", wait=wait).info(
            "JobScheduler shutdown (wait={}).", wait,
        )

    def is_running(self) -> bool:
        """True if the underlying scheduler reports an active state."""
        if self._scheduler is None:
            return False
        try:
            return bool(self._scheduler.running)
        except Exception:  # pragma: no cover - defensive
            return False

    # ------------------------------------------------------------------
    # Context manager.
    # ------------------------------------------------------------------
    def __enter__(self) -> JobScheduler:
        self.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.shutdown(wait=True)

    # ------------------------------------------------------------------
    # Manual triggers (SCH-Q7 — tests + ad-hoc).
    # ------------------------------------------------------------------
    def trigger_weekly_now(self) -> None:
        """Manually trigger the weekly callback NOW (out-of-cron).

        Useful for tests and operator-driven backfills. Emits
        ``JobEvent`` (TRIGGERED → COMPLETED or FAILED). Works **without**
        having called :meth:`start` first.
        """
        wrapped = self._build_wrapped(_WEEKLY_JOB_ID, self._weekly_callback)
        wrapped()

    def trigger_daily_now(self) -> None:
        """Manually trigger the daily callback NOW."""
        wrapped = self._build_wrapped(_DAILY_JOB_ID, self._daily_callback)
        wrapped()

    # ------------------------------------------------------------------
    # Introspection.
    # ------------------------------------------------------------------
    def get_next_run_time(self, job_name: JobName) -> datetime | None:
        """Return the next scheduled run timestamp for the named job,
        or ``None`` if scheduler not started or job not found."""
        if self._scheduler is None or not self._started:
            return None
        job_id = (
            _WEEKLY_JOB_ID if job_name == "WEEKLY_SIGNAL_EVAL" else _DAILY_JOB_ID
        )
        try:
            job = self._scheduler.get_job(job_id)
        except Exception:  # pragma: no cover - defensive
            return None
        if job is None:
            return None
        return getattr(job, "next_run_time", None)

    # ------------------------------------------------------------------
    # Private helpers.
    # ------------------------------------------------------------------
    def _register_jobs(self) -> None:
        """Register the 2 cron jobs on the underlying scheduler.

        Per SCH-Q8 ``max_instances=1`` (séquentiel sur scheduler), per
        ``coalesce=True`` so missed runs aren't replayed retro.
        """
        assert self._scheduler is not None
        weekly_wrapped = self._build_wrapped(
            _WEEKLY_JOB_ID, self._weekly_callback,
        )
        daily_wrapped = self._build_wrapped(
            _DAILY_JOB_ID, self._daily_callback,
        )
        self._scheduler.add_job(
            weekly_wrapped, trigger="cron",
            id=_WEEKLY_JOB_ID, name="weekly_signal_eval",
            day_of_week=self._config.weekly_cron_day_of_week,
            hour=self._config.weekly_cron_hour,
            minute=self._config.weekly_cron_minute,
            timezone=self._config.timezone,
            coalesce=True, max_instances=1, replace_existing=True,
        )
        self._scheduler.add_job(
            daily_wrapped, trigger="cron",
            id=_DAILY_JOB_ID, name="daily_exec",
            day_of_week=self._config.daily_cron_day_of_week,
            hour=self._config.daily_cron_hour,
            minute=self._config.daily_cron_minute,
            timezone=self._config.timezone,
            coalesce=True, max_instances=1, replace_existing=True,
        )

    def _build_wrapped(
        self, job_id: str, callback: Callable[[], None],
    ) -> Callable[[], None]:
        """Return a wrapper closure that emits JobEvent + timing."""
        job_name = _JOB_NAMES[job_id]

        def _runner() -> None:
            self._emit(JobEvent(
                timestamp=datetime.now(UTC),
                job_name=job_name, kind="TRIGGERED",
                duration_s=None, error_msg=None,
            ))
            t0 = time.monotonic()
            try:
                callback()
            except Exception as err:
                duration = time.monotonic() - t0
                err_msg = str(err)
                logger.bind(
                    event="job_failed", job_name=job_name,
                    duration_s=duration, error=err_msg,
                ).error(
                    "JobScheduler callback {} raised: {}", job_name, err,
                )
                self._emit(JobEvent(
                    timestamp=datetime.now(UTC),
                    job_name=job_name, kind="FAILED",
                    duration_s=duration, error_msg=err_msg,
                ))
                # NB: do NOT re-raise — keeps the scheduler alive
                # (SCH-Q5 lock).
                return
            duration = time.monotonic() - t0
            logger.bind(
                event="job_completed", job_name=job_name,
                duration_s=duration,
            ).info(
                "JobScheduler callback {} completed in {:.3f}s.",
                job_name, duration,
            )
            self._emit(JobEvent(
                timestamp=datetime.now(UTC),
                job_name=job_name, kind="COMPLETED",
                duration_s=duration, error_msg=None,
            ))

        return _runner

    def _emit(self, event: JobEvent) -> None:
        """Forward a JobEvent to the caller's listener (if any).

        The listener is best-effort : if it raises, we log + swallow
        so a buggy listener never kills the scheduler.
        """
        if self._on_job_event is None:
            return
        try:
            self._on_job_event(event)
        except Exception as err:
            logger.bind(
                event="on_job_event_failed",
                listener_error=str(err),
                inner_event_kind=event.kind,
            ).warning(
                "on_job_event listener raised on {}: {}",
                event.kind, err,
            )

    def emit_missed(self, job_name: JobName) -> None:
        """Public helper to emit a ``MISSED`` JobEvent.

        Called by the caller (module 19) when apscheduler reports a
        ``EVENT_JOB_MISSED`` via the scheduler-level listener
        (registered externally). Kept here to keep all JobEvent
        construction in one place and respect dataclass immutability.
        """
        self._emit(JobEvent(
            timestamp=datetime.now(UTC),
            job_name=job_name, kind="MISSED",
            duration_s=None, error_msg=None,
        ))


# ---------------------------------------------------------------------------
# Default factory.
# ---------------------------------------------------------------------------
def _default_scheduler_factory() -> Any:  # pragma: no cover — production only
    """Default factory yielding ``BackgroundScheduler()``.

    Lazy-imported so unit tests injecting a mock scheduler do not
    pay the apscheduler import cost. Coverage skip cohérent
    ``broker.ib_paper._default_ib_factory`` (DEC-016).
    """
    from apscheduler.schedulers.background import BackgroundScheduler  # noqa: PLC0415

    return BackgroundScheduler()


__all__ = [
    "JobEvent",
    "JobEventKind",
    "JobName",
    "JobScheduler",
    "JobSchedulerConfig",
    "OperatingMode",
    "SchedulerError",
]
