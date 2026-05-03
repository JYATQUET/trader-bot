"""Frequency primitives shared across the data layer.

A ``Frequency`` is one of ``"daily"`` or ``"weekly"``. Weekly bars are
aligned to Friday close (``W-FRI`` in pandas).
"""

from __future__ import annotations

from typing import Final, Literal, get_args

Frequency = Literal["daily", "weekly"]

#: Pandas resample rule for the weekly timeframe (Friday close).
WEEKLY_RULE: Final[str] = "W-FRI"

#: All allowed frequency values (typed tuple).
ALL_FREQUENCIES: Final[tuple[Frequency, ...]] = get_args(Frequency)


def validate_frequency(value: str) -> Frequency:
    """Validate that ``value`` is a supported frequency.

    Args:
        value: Frequency string to check.

    Returns:
        The normalised frequency (lower-case).

    Raises:
        ValueError: If ``value`` is not a supported frequency.
    """
    normalised = value.lower()
    if normalised not in ALL_FREQUENCIES:
        msg = (
            f"Unsupported frequency: {value!r}. "
            f"Expected one of {ALL_FREQUENCIES}."
        )
        raise ValueError(msg)
    return normalised  # type: ignore[return-value]


__all__ = ["ALL_FREQUENCIES", "WEEKLY_RULE", "Frequency", "validate_frequency"]
