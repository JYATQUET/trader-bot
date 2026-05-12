"""Test factories for module 17 scheduler tests.

Stateful :class:`MockScheduler` implementing the minimal apscheduler
``BackgroundScheduler`` surface consumed by :class:`JobScheduler`
(per SCH-Q9 lock — pas de BackgroundScheduler réel dans CI).

Pattern cohérent ``tests/broker/_factories.py:MockIB`` DEC-016 +
``tests/state/_factories.py`` DEC-017.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any


@dataclass
class FakeJob:
    """Stand-in for ``apscheduler.job.Job`` — minimal surface."""

    id: str
    name: str
    next_run_time: datetime | None = None
    trigger_args: dict[str, Any] = field(default_factory=dict)
    func: Any = None


class MockScheduler:
    """Stateful apscheduler stand-in.

    Tracks registered jobs, exposes ``running`` property, ``add_job``
    accepting the kwargs JobScheduler uses (trigger=cron / id / name /
    day_of_week / hour / minute / timezone / coalesce / max_instances /
    replace_existing), and ``start`` / ``shutdown`` / ``get_job``.

    Knobs :
    * ``start_raises`` (bool) — simulate start failure.
    * ``running_override`` (bool | None) — force ``running`` property.
    """

    def __init__(self) -> None:
        self._jobs: dict[str, FakeJob] = {}
        self._running: bool = False
        self.start_calls: int = 0
        self.shutdown_calls: list[bool] = []
        self.start_raises: bool = False
        self.running_override: bool | None = None

    # ---- apscheduler surface consumed by JobScheduler ----------
    def add_job(
        self,
        func: Any,
        trigger: str | None = None,
        *,
        id: str,  # noqa: A002 — keyword-only as JobScheduler calls
        name: str | None = None,
        day_of_week: str | None = None,
        hour: int | None = None,
        minute: int | None = None,
        timezone: str | None = None,
        coalesce: bool = True,
        max_instances: int = 1,
        replace_existing: bool = False,
        **_extra: Any,
    ) -> FakeJob:
        next_run = datetime.now(UTC) + timedelta(days=1)
        job = FakeJob(
            id=id, name=name or id,
            next_run_time=next_run,
            trigger_args={
                "day_of_week": day_of_week,
                "hour": hour,
                "minute": minute,
                "timezone": timezone,
            },
            func=func,
        )
        self._jobs[id] = job
        return job

    def start(self) -> None:
        self.start_calls += 1
        if self.start_raises:
            msg = "MockScheduler.start: simulated failure"
            raise RuntimeError(msg)
        self._running = True

    def shutdown(self, wait: bool = True) -> None:
        self.shutdown_calls.append(wait)
        self._running = False

    @property
    def running(self) -> bool:
        if self.running_override is not None:
            return self.running_override
        return self._running

    def get_job(self, job_id: str, jobstore: str | None = None) -> FakeJob | None:
        return self._jobs.get(job_id)

    # ---- Test helpers ------------------------------------------
    def invoke_job(self, job_id: str) -> None:
        """Manually invoke a registered job's wrapped callable.

        Used to simulate apscheduler firing the cron — exercises the
        wrapper path the same way :meth:`JobScheduler.trigger_*_now`
        does, but going through the registered ``add_job`` callable.
        """
        job = self._jobs.get(job_id)
        if job is None:
            msg = f"MockScheduler.invoke_job: unknown job {job_id!r}"
            raise KeyError(msg)
        job.func()


def make_scheduler_factory(mock: MockScheduler) -> Any:
    """Return a factory closure suitable for
    ``JobScheduler(scheduler_factory=...)``."""
    def _factory() -> Any:
        return mock
    return _factory
