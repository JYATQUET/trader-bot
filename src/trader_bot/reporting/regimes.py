"""Market regimes (BULL/BEAR/UNKNOWN) + trade bucketing — Phase 3b module 13.

Per ``brief_reporting_metrics_v1_0.md`` §3.2 + §4.3. Pure compute, no
network (REP-Q3 lock: spy_history is an INPUT, never fetched).

Public API:

* :func:`compute_market_regimes` — SPY close vs SMA200 → Series of
  ``BULL`` / ``BEAR`` / ``UNKNOWN`` labels indexed by date.
* :func:`bucket_trades_by_regime` — group records by regime at their
  ``entry_date`` (or ``signal_date`` for CANCELLED, REP-Q9 lock).
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date

import pandas as pd

from trader_bot.reporting.types import RegimeLabel
from trader_bot.strategy.types import TradeRecord

# Set mirrored from equity_curve to avoid cross-import.
_CANCELLED_REASONS: frozenset[str] = frozenset(
    {
        "CANCELLED_GAP",
        "CANCELLED_INVALID_ENTRY_MAX",
        "CANCELLED_NO_DATA",
        "CANCELLED_INVALID_R",
        "CANCELLED_QTY_ZERO",
        "CANCELLED_NO_BAR",
        "CANCELLED_NO_FX",
    }
)


def compute_market_regimes(
    spy_history: pd.DataFrame,
    *,
    sma_period: int = 200,
) -> pd.Series:
    """Compute BULL/BEAR/UNKNOWN regime Series from SPY history.

    Algorithm (design §4.1 + §4.2):

    * BULL  if ``close > SMA(close, sma_period)``.
    * BEAR  if ``close <= SMA(close, sma_period)``.
    * UNKNOWN during warm-up (first ``sma_period - 1`` bars where SMA
      is undefined).
    * Forward-fill UNKNOWN gaps that are NOT warm-up (i.e., mid-series
      missing SPY data → reuse last known BULL/BEAR — design §4.2).

    Args:
        spy_history: DataFrame with at least a ``close`` column,
            indexed by date (DatetimeIndex). Other columns ignored.
        sma_period: SMA window length. Defaults to 200 (design lock B5.3).

    Returns:
        :class:`pd.Series` indexed by the same DatetimeIndex as
        ``spy_history``, ``dtype=object``, values in
        ``{"BULL", "BEAR", "UNKNOWN"}``.
    """
    if spy_history.empty or "close" not in spy_history.columns:
        return pd.Series(dtype=object)

    close = spy_history["close"]
    sma = close.rolling(window=sma_period).mean()

    # 1. Initial label: BULL if close > SMA, BEAR if <=, UNKNOWN if SMA NaN.
    regime = pd.Series(index=close.index, dtype=object)
    valid_mask = sma.notna() & close.notna()
    regime.loc[valid_mask & (close > sma)] = "BULL"
    regime.loc[valid_mask & (close <= sma)] = "BEAR"
    regime.loc[~valid_mask] = "UNKNOWN"

    # 2. Forward-fill mid-series UNKNOWN that come from missing close
    #    AFTER the SMA warm-up (design §4.2). The warm-up tail (the
    #    leading bars before SMA becomes valid for the first time)
    #    keeps UNKNOWN; later UNKNOWN cells get the last known
    #    BULL/BEAR via forward-fill.
    first_valid = sma.first_valid_index()
    if first_valid is None:
        # SMA never valid (history shorter than sma_period) → all warm-up.
        return regime
    n_warmup = int(sma.index.get_loc(first_valid))
    if n_warmup > 0:
        # First n_warmup rows stay UNKNOWN; ffill from row n_warmup onward.
        tail = regime.iloc[n_warmup:].replace("UNKNOWN", pd.NA).ffill()
        tail = tail.fillna("UNKNOWN")  # safety if entire tail is missing
        regime.iloc[n_warmup:] = tail
    else:
        regime = regime.replace("UNKNOWN", pd.NA).ffill().fillna("UNKNOWN")
    return regime


def bucket_trades_by_regime(
    records: tuple[TradeRecord, ...],
    regimes: pd.Series,
) -> Mapping[RegimeLabel, tuple[TradeRecord, ...]]:
    """Group records by market regime at entry (signal for CANCELLED).

    Per design §3.2 + REP-Q9 lock:

    * EXECUTED trades → regime at ``entry_date``.
    * CANCELLED trades → regime at ``signal_date``.

    If the reference date is not present in ``regimes.index``, fall
    back on the last known regime ≤ the reference date (forward-fill
    semantics consistent with :func:`compute_market_regimes`).

    Args:
        records: Tuple of :class:`TradeRecord` from a BacktestResult.
        regimes: Series produced by :func:`compute_market_regimes`.

    Returns:
        Dict-like mapping with exactly 3 keys (``"BULL"``, ``"BEAR"``,
        ``"UNKNOWN"``). Empty tuples for absent buckets.
    """
    buckets: dict[RegimeLabel, list[TradeRecord]] = {
        "BULL": [], "BEAR": [], "UNKNOWN": [],
    }
    if regimes.empty:
        for rec in records:
            buckets["UNKNOWN"].append(rec)
        return {k: tuple(v) for k, v in buckets.items()}  # type: ignore[return-value]

    for rec in records:
        if rec.exit_reason in _CANCELLED_REASONS:
            ref_date = rec.signal_date
        else:
            ref_date = rec.entry_date or rec.signal_date

        label = _regime_at(regimes, ref_date)
        buckets[label].append(rec)

    return {k: tuple(v) for k, v in buckets.items()}  # type: ignore[return-value]


def _regime_at(regimes: pd.Series, ref_date: date) -> RegimeLabel:
    """Look up the regime at ``ref_date`` with forward-fill fallback."""
    ts = pd.Timestamp(ref_date)
    if ts in regimes.index:
        value = regimes.loc[ts]
        if isinstance(value, str) and value in ("BULL", "BEAR", "UNKNOWN"):
            return value  # type: ignore[return-value]
        return "UNKNOWN"  # pragma: no cover — defensive against malformed Series
    # Forward-fill: last known regime strictly before ts.
    earlier = regimes.loc[regimes.index <= ts]
    if earlier.empty:
        return "UNKNOWN"
    value = earlier.iloc[-1]
    if isinstance(value, str) and value in ("BULL", "BEAR", "UNKNOWN"):
        return value  # type: ignore[return-value]
    return "UNKNOWN"  # pragma: no cover — defensive against malformed Series


__all__ = [
    "bucket_trades_by_regime",
    "compute_market_regimes",
]
