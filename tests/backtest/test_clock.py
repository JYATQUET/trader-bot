"""Tests for ``backtest.clock`` (Phase 3b module 10 part 1/2).

Plan covers the 22 cases from ``docs/briefs/brief_clock_v1_1.md`` §5.2
in 6 sections + 2 bonus structural tests.
"""

from __future__ import annotations

from datetime import date

import pytest

from trader_bot.backtest.clock import Clock
from trader_bot.strategy.types import Clock as ClockProtocol

from .conftest import make_workdays

# ---------------------------------------------------------------------------
# Local fixtures
# ---------------------------------------------------------------------------
WEEK1_MON = date(2026, 5, 4)


def make_clock_n(n: int = 5, start: date = WEEK1_MON) -> Clock:
    """Build a Clock with N consecutive weekdays from start."""
    return Clock(make_workdays(start, n))


# ===========================================================================
# Section 1 — Ctor validation (6 tests)
# ===========================================================================
def test_section1_1_ctor_nominal_5_weekdays() -> None:
    days = make_workdays(WEEK1_MON, 5)
    clock = Clock(days)
    assert len(clock.trading_dates) == 5
    assert list(clock.trading_dates) == days  # already sorted asc


def test_section1_2_ctor_dedupes_input() -> None:
    days = make_workdays(WEEK1_MON, 3)
    clock = Clock([*days, *days])  # duplicated input
    assert len(clock.trading_dates) == 3


def test_section1_3_ctor_sorts_unsorted_input() -> None:
    fri = date(2026, 5, 8)
    mon = date(2026, 5, 4)
    tue = date(2026, 5, 5)
    clock = Clock([fri, mon, tue])
    assert clock.trading_dates == (mon, tue, fri)


def test_section1_4_ctor_rejects_saturday() -> None:
    sat = date(2026, 5, 9)  # Saturday
    with pytest.raises(ValueError, match=r"Saturday|weekday"):
        Clock([WEEK1_MON, sat])


def test_section1_5_ctor_rejects_sunday() -> None:
    sun = date(2026, 5, 10)
    with pytest.raises(ValueError, match=r"Sunday|weekday"):
        Clock([WEEK1_MON, sun])


def test_section1_6_ctor_rejects_empty() -> None:
    with pytest.raises(ValueError, match=r"non-empty"):
        Clock([])
    with pytest.raises(ValueError, match=r"non-empty"):
        Clock(set())


# ===========================================================================
# Section 2 — is_friday (4 tests)
# ===========================================================================
def test_section2_7_is_friday_real_friday_true() -> None:
    clock = make_clock_n(5)  # Mon-Fri
    assert clock.is_friday(date(2026, 5, 8)) is True  # Friday


def test_section2_8_is_friday_other_weekdays_false() -> None:
    clock = make_clock_n(5)
    assert clock.is_friday(date(2026, 5, 4)) is False  # Mon
    assert clock.is_friday(date(2026, 5, 5)) is False  # Tue
    assert clock.is_friday(date(2026, 5, 6)) is False  # Wed
    assert clock.is_friday(date(2026, 5, 7)) is False  # Thu


def test_section2_9_is_friday_holiday_friday_false() -> None:
    """A Friday absent from trading_dates (holiday) is NOT a trading Friday."""
    # Mon-Thu only ; the Friday weekday is absent from trading_dates.
    days = make_workdays(WEEK1_MON, 4)
    clock = Clock(days)
    holiday_friday = date(2026, 5, 8)
    assert clock.is_friday(holiday_friday) is False


def test_section2_10_is_friday_weekend_false() -> None:
    clock = make_clock_n(5)
    sat = date(2026, 5, 9)
    sun = date(2026, 5, 10)
    assert clock.is_friday(sat) is False
    assert clock.is_friday(sun) is False


# ===========================================================================
# Section 3 — is_trading_day (2 tests)
# ===========================================================================
def test_section3_11_is_trading_day_positive() -> None:
    clock = make_clock_n(5)
    assert clock.is_trading_day(date(2026, 5, 6)) is True  # Wed in set


def test_section3_12_is_trading_day_negative() -> None:
    clock = make_clock_n(5)
    assert clock.is_trading_day(date(2026, 5, 11)) is False  # next Mon, out


# ===========================================================================
# Section 4 — previous_trading_day (4 tests)
# ===========================================================================
def test_section4_13_previous_middle_strict() -> None:
    clock = make_clock_n(5)  # Mon, Tue, Wed, Thu, Fri
    assert clock.previous_trading_day(date(2026, 5, 6)) == date(2026, 5, 5)  # Wed→Tue


def test_section4_14_previous_strict_when_in_set() -> None:
    clock = make_clock_n(5)
    # Strict: querying Wed returns Tue, NOT Wed itself.
    assert clock.previous_trading_day(date(2026, 5, 6)) == date(2026, 5, 5)


def test_section4_15_previous_at_first_raises() -> None:
    clock = make_clock_n(5)
    with pytest.raises(KeyError, match=r"strictly before"):
        clock.previous_trading_day(date(2026, 5, 4))  # = trading_dates[0]


def test_section4_16_previous_below_first_raises() -> None:
    clock = make_clock_n(5)
    with pytest.raises(KeyError, match=r"strictly before"):
        clock.previous_trading_day(date(2026, 5, 1))  # before earliest


# ===========================================================================
# Section 5 — next_trading_day (4 tests)
# ===========================================================================
def test_section5_17_next_middle_strict() -> None:
    clock = make_clock_n(5)
    assert clock.next_trading_day(date(2026, 5, 6)) == date(2026, 5, 7)  # Wed→Thu


def test_section5_18_next_strict_when_in_set() -> None:
    clock = make_clock_n(5)
    # Strict: querying Wed returns Thu, NOT Wed itself.
    assert clock.next_trading_day(date(2026, 5, 6)) == date(2026, 5, 7)


def test_section5_19_next_at_last_raises() -> None:
    clock = make_clock_n(5)
    with pytest.raises(KeyError, match=r"strictly after"):
        clock.next_trading_day(date(2026, 5, 8))  # = trading_dates[-1]


def test_section5_20_next_above_last_raises() -> None:
    clock = make_clock_n(5)
    with pytest.raises(KeyError, match=r"strictly after"):
        clock.next_trading_day(date(2026, 5, 15))  # well after latest


# ===========================================================================
# Section 6 — Protocol satisfaction & immutability (2 tests)
# ===========================================================================
def test_section6_21_clock_satisfies_protocol() -> None:
    """The concrete Clock implements the @runtime_checkable Protocol."""
    clock = make_clock_n(5)
    assert isinstance(clock, ClockProtocol)


def test_section6_22_immutability_via_slots() -> None:
    clock = make_clock_n(5)
    # __slots__ → no new attributes ; existing attrs not re-assignable
    # via plain ``=`` (not strictly enforced for slots — Python allows
    # re-assignment unless __setattr__ is overridden — but new
    # attributes WILL raise).
    with pytest.raises(AttributeError):
        clock.new_field = 99  # type: ignore[attr-defined]
    # Tuple itself is immutable.
    with pytest.raises(TypeError):
        clock.trading_dates[0] = date(2026, 1, 1)  # type: ignore[index]


# ===========================================================================
# Bonus — additional structural & edge cases
# ===========================================================================
def test_bonus_clock_two_weeks_spans_intervening_weekend() -> None:
    """previous/next correctly skip the intervening weekend."""
    days = make_workdays(WEEK1_MON, 10)  # 2 weeks of weekdays
    clock = Clock(days)
    fri_w1 = date(2026, 5, 8)
    mon_w2 = date(2026, 5, 11)
    assert clock.next_trading_day(fri_w1) == mon_w2
    assert clock.previous_trading_day(mon_w2) == fri_w1


def test_bonus_iterable_input_accepted() -> None:
    """Ctor accepts any Iterable[date], not just list/tuple."""
    days_iter = iter(make_workdays(WEEK1_MON, 3))
    clock = Clock(days_iter)
    assert len(clock.trading_dates) == 3
