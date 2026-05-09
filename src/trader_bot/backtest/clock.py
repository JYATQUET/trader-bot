"""Trading-day calendar for backtest runs — Phase 3b module 10 part 1/2.

Concrete implementation of the :class:`trader_bot.strategy.types.Clock`
Protocol (post-extension R2-1: 4 methods, ``@runtime_checkable``). Built
once at backtest setup from ``data_feeder.trading_dates()``, immutable
thereafter.

Per ``docs/briefs/brief_clock_v1_1.md`` v1.1 (locked 2026-05-04,
CLK-1..CLK-8 + B-1 ``@runtime_checkable`` arbitrage):

* Module **pure** — stdlib only, no I/O, no logging, no pandas.
* Performance: O(1) for ``is_friday`` / ``is_trading_day`` (frozenset
  lookup), O(log N) for ``previous_trading_day`` / ``next_trading_day``
  (``bisect`` on sorted tuple).
* Strict ctor validation: non-empty, all weekdays
  (Monday-Friday), de-duplicated, sorted ascending. Saturday/Sunday →
  ``ValueError``.
* Bound semantics: ``previous_trading_day(d)`` raises ``KeyError`` when
  ``d <= trading_dates[0]``; ``next_trading_day(d)`` raises
  ``KeyError`` when ``d >= trading_dates[-1]``. Cohérent with Protocol
  ``-> date`` (no Optional).
* Reproducibility: same input → same Clock (deterministic, B6.1).
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections.abc import Iterable
from datetime import date


class Clock:
    """Trading-day calendar — concrete implementation of the Protocol.

    Construction::

        clock = Clock(data_feeder.trading_dates())

    Usage::

        if clock.is_friday(today):           # weekly close logic
            ...
        prev = clock.previous_trading_day(today)   # raises KeyError on bound

    Invariants (post-ctor):

    * ``trading_dates`` is non-empty.
    * ``trading_dates`` contains only weekdays (Monday-Friday).
    * ``trading_dates`` is sorted ascending and de-duplicated.
    * ``trading_dates`` is exposed as an immutable :class:`tuple`.
    * ``_fridays`` and ``_trading_set`` are :class:`frozenset` for
      O(1) lookup.
    """

    __slots__ = ("_fridays", "_trading_set", "trading_dates")

    trading_dates: tuple[date, ...]
    _fridays: frozenset[date]
    _trading_set: frozenset[date]

    def __init__(self, trading_dates: Iterable[date]) -> None:
        """Build a ``Clock`` from a set of trading dates.

        Args:
            trading_dates: Iterable of trading dates. Any input order
                is accepted (sorted internally), and duplicates are
                de-duplicated. Every date must be a weekday
                (Monday-Friday).

        Raises:
            ValueError: If the input is empty after de-duplication, or
                if any date is a weekend (Saturday/Sunday).
        """
        unique_sorted = tuple(sorted(set(trading_dates)))

        if not unique_sorted:
            msg = "trading_dates must be non-empty"
            raise ValueError(msg)

        for d in unique_sorted:
            if d.weekday() >= 5:  # 5 = Saturday, 6 = Sunday
                msg = (
                    f"trading_dates must contain only weekdays (Mon-Fri); "
                    f"got {d} ({d.strftime('%A')})"
                )
                raise ValueError(msg)

        # __slots__ + manual setattr → effective immutability post-init.
        # No __setattr__ override — callers attempting to reassign will
        # hit AttributeError naturally (slots forbid new attributes).
        object.__setattr__(self, "trading_dates", unique_sorted)
        object.__setattr__(
            self,
            "_fridays",
            frozenset(d for d in unique_sorted if d.weekday() == 4),
        )
        object.__setattr__(self, "_trading_set", frozenset(unique_sorted))

    # ------------------------------------------------------------------
    # Public API — 4 methods (CLK-2)
    # ------------------------------------------------------------------
    def is_friday(self, day: date) -> bool:
        """O(1). Return ``True`` iff ``day`` is a Friday trading day.

        Convention per spec design §5.1: a true Friday of trading,
        not a Friday holiday. Returns ``False`` for any non-trading
        day, even if its weekday is 4 (Friday).
        """
        return day in self._fridays

    def is_trading_day(self, day: date) -> bool:
        """O(1). Return ``True`` iff ``day`` is in ``trading_dates``."""
        return day in self._trading_set

    def previous_trading_day(self, day: date) -> date:
        """O(log N). Most recent trading day strictly before ``day``.

        Raises:
            KeyError: If ``day <= trading_dates[0]`` (no previous day
                exists in the calendar).
        """
        idx = bisect_left(self.trading_dates, day)
        if idx == 0:
            msg = (
                f"No trading day strictly before {day} "
                f"(earliest known: {self.trading_dates[0]})"
            )
            raise KeyError(msg)
        return self.trading_dates[idx - 1]

    def next_trading_day(self, day: date) -> date:
        """O(log N). Earliest trading day strictly after ``day``.

        Raises:
            KeyError: If ``day >= trading_dates[-1]`` (no next day
                exists in the calendar).
        """
        idx = bisect_right(self.trading_dates, day)
        if idx == len(self.trading_dates):
            msg = (
                f"No trading day strictly after {day} "
                f"(latest known: {self.trading_dates[-1]})"
            )
            raise KeyError(msg)
        return self.trading_dates[idx]


__all__ = ["Clock"]
