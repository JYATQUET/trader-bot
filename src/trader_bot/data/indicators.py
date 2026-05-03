"""Technical indicators and OHLCV transformations.

This module is **pure**: no I/O, no network. Everything operates on
in-memory pandas objects and is fully deterministic, which makes it easy
to unit-test.

Implemented in Phase 1:
    * :func:`sma` — simple moving average
    * :func:`bollinger_bands` — middle/upper/lower bands + width
    * :func:`resample_to_weekly` — daily → weekly OHLCV (Friday close)
    * :func:`to_adjusted_ohlcv` — back-adjustment from raw OHLCV + actions
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from trader_bot.utils.timeframes import WEEKLY_RULE

OHLCV_COLUMNS: tuple[str, ...] = ("open", "high", "low", "close", "volume")
ACTION_COLUMNS: tuple[str, ...] = ("dividends", "splits")


# ---------------------------------------------------------------------------
# Simple moving average
# ---------------------------------------------------------------------------
def sma(series: pd.Series, window: int) -> pd.Series:
    """Compute the simple moving average over ``window`` periods.

    Args:
        series: Numeric input series (e.g. close prices).
        window: Window size in number of periods. Must be ``>= 1``.

    Returns:
        A series of the same length as ``series``. Values before
        ``window`` observations are ``NaN`` (we require a full window).

    Raises:
        ValueError: If ``window`` < 1.
    """
    if window < 1:
        msg = f"sma window must be >= 1, got {window}"
        raise ValueError(msg)
    return series.rolling(window=window, min_periods=window).mean()


# ---------------------------------------------------------------------------
# Bollinger Bands
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class BollingerBands:
    """Container for Bollinger Band computations.

    Attributes:
        middle: SMA over ``window`` periods.
        upper: ``middle + num_std * stdev``.
        lower: ``middle - num_std * stdev``.
        width: ``(upper - lower) / middle`` — used by FILTER B (B2a).
    """

    middle: pd.Series
    upper: pd.Series
    lower: pd.Series
    width: pd.Series


def bollinger_bands(
    series: pd.Series,
    window: int = 20,
    num_std: float = 2.0,
) -> BollingerBands:
    """Compute Bollinger Bands over ``series``.

    Args:
        series: Numeric input series (typically close prices).
        window: Look-back window. Default 20 (matches SHL-US v1.1 spec).
        num_std: Standard-deviation multiplier. Default 2.0.

    Returns:
        :class:`BollingerBands` with middle/upper/lower/width series.
    """
    if window < 2:
        msg = f"bollinger_bands window must be >= 2, got {window}"
        raise ValueError(msg)
    middle = sma(series, window)
    # ``ddof=0`` matches the population std used by most charting tools.
    stdev = series.rolling(window=window, min_periods=window).std(ddof=0)
    upper = middle + num_std * stdev
    lower = middle - num_std * stdev
    width = (upper - lower) / middle
    return BollingerBands(middle=middle, upper=upper, lower=lower, width=width)


# ---------------------------------------------------------------------------
# Daily → weekly resampling
# ---------------------------------------------------------------------------
def resample_to_weekly(
    daily: pd.DataFrame,
    rule: str = WEEKLY_RULE,
) -> pd.DataFrame:
    """Aggregate daily OHLCV into weekly bars (Friday close by default).

    Args:
        daily: DataFrame with a ``DatetimeIndex`` and at least the
            columns ``open, high, low, close, volume``.
        rule: pandas resample rule. Default ``"W-FRI"``.

    Returns:
        Weekly OHLCV DataFrame with the same schema. Empty input yields
        an empty DataFrame (preserving the column schema).
    """
    _ensure_ohlcv_columns(daily)
    if daily.empty:
        return daily.iloc[0:0].copy()
    if not isinstance(daily.index, pd.DatetimeIndex):
        msg = "resample_to_weekly requires a DatetimeIndex"
        raise TypeError(msg)

    weekly = daily.resample(rule, label="right", closed="right").agg(
        {
            "open": "first",
            "high": "max",
            "low": "min",
            "close": "last",
            "volume": "sum",
        }
    )
    # Drop weeks with no observations (resample creates empty rows for gaps).
    return weekly.dropna(subset=["open", "high", "low", "close"])


# ---------------------------------------------------------------------------
# Raw → adjusted OHLCV
# ---------------------------------------------------------------------------
def to_adjusted_ohlcv(
    raw: pd.DataFrame,
    actions: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Back-adjust truly-raw OHLCV bars for splits and cash dividends.

    Status (Phase 1)
    ----------------
    This function is a **pure utility** retained for cases where the
    caller has truly-raw OHLCV (no upstream pre-adjustment) and a
    complete actions list spanning the desired window. It is **not** on
    the live yfinance path: ``YFinanceProvider`` derives the adjusted
    series via ``adj_close / close`` ratio scaling because yfinance's
    ``Close`` column is already split-adjusted upstream and ``Adj
    Close`` reflects post-window events we cannot see locally. See
    :mod:`trader_bot.data.providers` for that pipeline.

    Conventions
    -----------
    Split factor (yfinance / Yahoo convention)
        ``splits[d] = (number of new shares per 1 old share)``. Examples:

        * 4-for-1 split ⇒ ``splits = 4.0`` ⇒ pre-split prices divided by
          4 (post-split price = pre-split price / 4).
        * 1-for-2 reverse split ⇒ ``splits = 0.5`` ⇒ pre-split prices
          multiplied by 2.

        ``splits = 0`` means "no split on this bar"; ``splits = 1.0`` is
        treated as a no-op.

    Dividend factor reference
        For an ex-dividend event ``D`` on date ``d``, the back-adjustment
        factor applied to bars strictly before ``d`` is ``(c - D) / c``
        where ``c`` is the **unadjusted close on the bar immediately
        preceding ``d`` in the input frame** (NOT the close of any later
        chained event).

        Implementation note: we walk events chronologically and re-read
        ``c`` from the in-progress frame. This is correct because each
        event scales only bars **strictly before itself** — the bar
        immediately before ``d`` is therefore unaffected by any earlier
        event's adjustment, and reading it from the in-progress frame is
        equivalent to reading it from the original ``raw`` input.

    Algorithm (chronological walk)
    ------------------------------
    * For each split with factor ``s`` on date ``d`` (``s != 0`` and
      ``s != 1.0``):

      - All bars **before** ``d``: ``prices /= s``, ``volume *= s``.

    * For each cash dividend ``D`` on ex-date ``d``:

      - Let ``c`` be the close on the trading day **before** ``d`` in
        the in-progress frame.
      - All bars **before** ``d``: ``prices *= (c - D) / c``. Volume
        unchanged.
      - Skipped silently if ``c`` is missing, ``c <= 0``, or ``c <= D``.

    Same-day events (split + dividend on the same date)
    ---------------------------------------------------
    When a single row of ``actions`` carries both a non-trivial split
    and a non-zero dividend, **the split is applied first**, then the
    dividend, both relative to the same set of "bars before ``d``". The
    dividend's reference close ``c`` is read after the split has scaled
    the prior bar; this matches Yahoo's convention. This is rare in
    practice (Yahoo typically separates events by at least one trading
    day) and the algorithm is best-effort for this corner case — see
    ``test_split_and_dividend_on_same_day`` for the concrete behaviour.

    Args:
        raw: DataFrame with columns ``open, high, low, close, volume``,
            indexed by date (ascending). Must be truly raw — i.e. no
            upstream split or dividend adjustment.
        actions: Optional DataFrame indexed by date with columns
            ``splits`` (yfinance convention; see above) and
            ``dividends`` (USD per share; ``0`` if none). If ``None`` or
            empty, ``raw`` is returned unchanged (just copied).

    Returns:
        Adjusted OHLCV DataFrame with the same schema as ``raw``.

    Raises:
        ValueError: If ``raw`` is missing required columns.
    """
    _ensure_ohlcv_columns(raw)
    if raw.empty:
        return raw.copy()

    df = raw.sort_index().copy()
    if actions is None or actions.empty:
        return df

    acts = actions.sort_index()
    # Iterate events in chronological order; apply each event to all
    # PRIOR bars. We use the raw close for the dividend factor reference
    # so the adjustment is independent of event ordering.
    for event_date, row in acts.iterrows():
        split = float(row.get("splits", 0.0) or 0.0)
        dividend = float(row.get("dividends", 0.0) or 0.0)

        if split and split != 1.0:
            mask = df.index < event_date
            df.loc[mask, ["open", "high", "low", "close"]] = (
                df.loc[mask, ["open", "high", "low", "close"]].to_numpy() / split
            )
            df.loc[mask, "volume"] = df.loc[mask, "volume"].to_numpy() * split

        if dividend and dividend > 0:
            close_before = _close_before(df, event_date)
            if close_before is None or close_before <= 0:
                continue  # cannot adjust; skip silently
            factor = (close_before - dividend) / close_before
            if factor <= 0:
                continue
            mask = df.index < event_date
            df.loc[mask, ["open", "high", "low", "close"]] = (
                df.loc[mask, ["open", "high", "low", "close"]].to_numpy() * factor
            )

    return df


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _ensure_ohlcv_columns(df: pd.DataFrame) -> None:
    missing = [c for c in OHLCV_COLUMNS if c not in df.columns]
    if missing:
        msg = f"DataFrame missing OHLCV columns: {missing}"
        raise ValueError(msg)


def _close_before(df: pd.DataFrame, event_date: pd.Timestamp) -> float | None:
    """Return the close on the bar strictly before ``event_date``."""
    prior = df.index[df.index < event_date]
    if len(prior) == 0:
        return None
    value = df.loc[prior[-1], "close"]
    if pd.isna(value):
        return None
    return float(np.asarray(value).item())


__all__ = [
    "ACTION_COLUMNS",
    "OHLCV_COLUMNS",
    "BollingerBands",
    "bollinger_bands",
    "resample_to_weekly",
    "sma",
    "to_adjusted_ohlcv",
]
