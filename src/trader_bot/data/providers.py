"""Market-data providers.

Phase 1 ships a single provider, :class:`YFinanceProvider`, backed by the
``yfinance`` library.

Adjustment strategy (locked decision Q7 + Phase 2 clarification)
---------------------------------------------------------------
yfinance's ``Close`` column is **already split-adjusted** by the upstream
Yahoo API: pre-split bars are scaled to the post-split price grid. Only
**dividends** are not yet applied — that is what the ``Adj Close`` column
is for.

Re-applying our own splits on top would double-adjust (bug). Worse,
back-adjusting locally from in-window events alone misses any subsequent
splits / dividends that happened **after** the fetched window — yfinance
*does* see those when computing ``Adj Close`` and we cannot, without
re-fetching the whole history.

We therefore:

* Cache the yfinance ``Close``-OHLCV (split-adjusted but dividend-raw),
  the ``Adj Close`` series, and the ``Splits`` / ``Dividends`` events.
* Build :attr:`OHLCVBundle.adjusted` by **scaling each OHLC bar by
  ``Adj Close / Close``** — exactly what ``auto_adjust=True`` produces.
* Keep :func:`trader_bot.data.indicators.to_adjusted_ohlcv` as a pure
  utility for future Phase 2+ paths (Polygon, truly-raw inputs) and for
  unit tests.

The Q7 round-trip "adjusted → raw" needed for Phase 4 live execution can
be derived from the ``Splits`` actions stored in cache (multiply
post-split adjusted prices forward by split factors when the broker
reports prices in pre-split units — rare).
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any

import pandas as pd
import yfinance as yf

from trader_bot.data.cache import OHLCVCache
from trader_bot.data.indicators import (
    OHLCV_COLUMNS,
    resample_to_weekly,
)
from trader_bot.utils.logging import logger
from trader_bot.utils.timeframes import Frequency, validate_frequency

_DEFAULT_RETRIES: int = 3
_DEFAULT_BACKOFF_S: float = 1.5
_DEFAULT_TIMEOUT_S: float = 30.0

# Cache schema: raw OHLCV + adj_close as a 6th column. Keeps a single
# parquet per ticker * frequency.
_CACHED_COLUMNS: tuple[str, ...] = (*OHLCV_COLUMNS, "adj_close")


@dataclass(frozen=True, slots=True)
class OHLCVBundle:
    """OHLCV view returned by a provider.

    Attributes:
        ticker: Symbol (upper-case).
        frequency: ``"daily"`` or ``"weekly"``.
        raw: yfinance OHLCV (5 standard columns). Note that yfinance's
            ``Close`` column is **split-adjusted** by the upstream API
            but **not dividend-adjusted**. Volume is split-adjusted.
        adjusted: Fully back-adjusted OHLCV (splits + dividends),
            computed as ``raw OHLC * Adj Close / Close``. Matches
            ``yfinance auto_adjust=True`` within floating-point noise.
        actions: Splits / dividends events (may be empty).
        adj_close: Per-bar Adj Close series (kept for diagnostics).
        metadata: Free-form dict (provider, fetched_at, etc.).
    """

    ticker: str
    frequency: Frequency
    raw: pd.DataFrame
    adjusted: pd.DataFrame
    actions: pd.DataFrame
    adj_close: pd.Series
    metadata: dict[str, Any] = field(default_factory=dict)


class YFinanceProvider:
    """Fetch OHLCV from yfinance, with parquet cache pass-through."""

    def __init__(
        self,
        cache: OHLCVCache | None = None,
        retries: int = _DEFAULT_RETRIES,
        backoff_s: float = _DEFAULT_BACKOFF_S,
        timeout_s: float = _DEFAULT_TIMEOUT_S,
    ) -> None:
        self.cache = cache
        self.retries = retries
        self.backoff_s = backoff_s
        self.timeout_s = timeout_s

    # ------------------------------------------------------------------
    # public API
    # ------------------------------------------------------------------
    def fetch_ohlcv(
        self,
        ticker: str,
        start: date,
        end: date,
        frequency: str = "daily",
        *,
        use_cache: bool = True,
        refresh: bool = False,
    ) -> OHLCVBundle:
        """Return raw + adjusted OHLCV between ``start`` and ``end``.

        Args:
            ticker: Symbol (e.g. ``"AAPL"``).
            start: Inclusive start date.
            end: Inclusive end date.
            frequency: ``"daily"`` or ``"weekly"``.
            use_cache: If ``True``, attempt to read from cache before
                hitting the network.
            refresh: If ``True``, ignore cache and force a network call.

        Returns:
            :class:`OHLCVBundle`.
        """
        symbol = ticker.upper()
        freq = validate_frequency(frequency)

        if use_cache and not refresh and self.cache is not None:
            cached = self._from_cache(symbol, freq, start, end)
            if cached is not None:
                logger.debug("cache hit: {} {} [{}..{}]", symbol, freq, start, end)
                return cached

        # We always fetch daily from yfinance (more flexible) and resample.
        full_daily = self._fetch_daily_with_retry(symbol, start, end)
        raw_daily = full_daily[list(OHLCV_COLUMNS)].copy()
        adj_close_daily = full_daily["adj_close"].copy()
        actions_daily = _extract_actions(full_daily)

        if freq == "weekly":
            raw_out = resample_to_weekly(raw_daily)
            adj_close_out = _resample_adj_close_to_weekly(adj_close_daily, raw_out.index)
            actions_out = _resample_actions_to_weekly(actions_daily)
        else:
            raw_out = raw_daily
            adj_close_out = adj_close_daily
            actions_out = actions_daily

        adjusted = _scale_to_adjusted(raw_out, adj_close_out)

        meta = {
            "provider": "yfinance",
            "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "start": start.isoformat(),
            "end": end.isoformat(),
            "rows": len(raw_out),
        }

        if self.cache is not None:
            cached_frame = raw_out.copy()
            cached_frame["adj_close"] = adj_close_out
            self.cache.put(symbol, freq, cached_frame, actions_out, meta)
            logger.debug("cache write: {} {} ({} rows)", symbol, freq, len(raw_out))

        return OHLCVBundle(
            ticker=symbol,
            frequency=freq,
            raw=raw_out,
            adjusted=adjusted,
            actions=actions_out,
            adj_close=adj_close_out,
            metadata=meta,
        )

    # ------------------------------------------------------------------
    # internals
    # ------------------------------------------------------------------
    def _from_cache(
        self,
        ticker: str,
        frequency: Frequency,
        start: date,
        end: date,
    ) -> OHLCVBundle | None:
        if self.cache is None:
            return None
        cached = self.cache.get(ticker, frequency)
        if cached is None:
            return None
        ohlcv, actions, meta = cached
        if ohlcv.empty:
            return None
        # Cache is considered usable iff it spans the requested range.
        idx_min = pd.Timestamp(ohlcv.index.min()).normalize()
        idx_max = pd.Timestamp(ohlcv.index.max()).normalize()
        if idx_min > pd.Timestamp(start) or idx_max < pd.Timestamp(end):
            return None

        sliced = ohlcv.loc[pd.Timestamp(start) : pd.Timestamp(end)]
        sliced_actions = (
            actions.loc[pd.Timestamp(start) : pd.Timestamp(end)]
            if not actions.empty
            else actions
        )
        # adj_close may be present (modern cache) or missing (legacy /
        # synthetic data). When missing, adjusted = raw.
        if "adj_close" in sliced.columns:
            adj_close = sliced["adj_close"].copy()
            sliced_raw = sliced[list(OHLCV_COLUMNS)].copy()
            adjusted = _scale_to_adjusted(sliced_raw, adj_close)
        else:
            adj_close = sliced["close"].copy() if "close" in sliced.columns else pd.Series(
                dtype=float
            )
            sliced_raw = sliced[list(OHLCV_COLUMNS)].copy()
            adjusted = sliced_raw.copy()

        return OHLCVBundle(
            ticker=ticker,
            frequency=frequency,
            raw=sliced_raw,
            adjusted=adjusted,
            actions=sliced_actions,
            adj_close=adj_close,
            metadata=meta,
        )

    def _fetch_daily_with_retry(
        self,
        ticker: str,
        start: date,
        end: date,
    ) -> pd.DataFrame:
        last_err: Exception | None = None
        # yfinance's ``end`` is exclusive — bump by one day so the requested
        # day is included.
        end_exclusive = pd.Timestamp(end) + pd.Timedelta(days=1)
        for attempt in range(1, self.retries + 1):
            try:
                df = yf.download(
                    tickers=ticker,
                    start=pd.Timestamp(start).strftime("%Y-%m-%d"),
                    end=end_exclusive.strftime("%Y-%m-%d"),
                    interval="1d",
                    auto_adjust=False,
                    actions=True,
                    progress=False,
                    threads=False,
                    timeout=self.timeout_s,
                    group_by="column",
                )
                if df is None or df.empty:
                    msg = f"yfinance returned empty data for {ticker}"
                    raise RuntimeError(msg)
                return _normalise_yf_frame(df)
            except Exception as err:
                last_err = err
                logger.warning(
                    "yfinance fetch failed (attempt {}/{}) for {}: {}",
                    attempt,
                    self.retries,
                    ticker,
                    err,
                )
                if attempt < self.retries:
                    time.sleep(self.backoff_s * attempt)
        msg = f"yfinance fetch exhausted retries for {ticker}: {last_err}"
        raise RuntimeError(msg) from last_err


# ---------------------------------------------------------------------------
# DataFrame helpers
# ---------------------------------------------------------------------------
def _normalise_yf_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Coerce a yfinance frame to our convention.

    Keeps ``adj_close`` (renamed from ``Adj Close``) and ``splits`` /
    ``dividends`` columns. Lower-cases everything and strips the ticker
    level when yfinance returns a MultiIndex.
    """
    if isinstance(df.columns, pd.MultiIndex):
        df = df.copy()
        df.columns = df.columns.get_level_values(0)
    out = df.copy()
    out.columns = [str(c).strip().lower().replace(" ", "_") for c in out.columns]
    if "stock_splits" in out.columns and "splits" not in out.columns:
        out = out.rename(columns={"stock_splits": "splits"})
    if not isinstance(out.index, pd.DatetimeIndex):
        out.index = pd.to_datetime(out.index)
    out.index = out.index.tz_localize(None)
    out.index.name = "date"
    if "adj_close" not in out.columns and "close" in out.columns:
        out["adj_close"] = out["close"]
    return out


def _scale_to_adjusted(raw: pd.DataFrame, adj_close: pd.Series) -> pd.DataFrame:
    """Scale OHLC by ``adj_close / close`` per row to obtain adjusted OHLCV.

    Volume is left untouched: yfinance reports the same volume for both
    ``auto_adjust=True`` and ``False`` (it is already split-adjusted by
    the upstream API).

    Args:
        raw: 5-column OHLCV DataFrame.
        adj_close: Adj Close series aligned to ``raw.index``.

    Returns:
        Adjusted OHLCV DataFrame (same schema as ``raw``).
    """
    if raw.empty:
        return raw.copy()
    aligned = adj_close.reindex(raw.index)
    ratio = aligned / raw["close"]
    out = raw.copy()
    for col in ("open", "high", "low", "close"):
        out[col] = raw[col] * ratio
    return out


def _resample_adj_close_to_weekly(
    adj_close: pd.Series, weekly_index: pd.DatetimeIndex
) -> pd.Series:
    """Take the last Adj Close in each weekly bucket aligned to ``weekly_index``."""
    if adj_close.empty:
        return adj_close.copy()
    weekly = adj_close.resample("W-FRI", label="right", closed="right").last()
    return weekly.reindex(weekly_index)


def _extract_actions(df: pd.DataFrame) -> pd.DataFrame:
    """Pull dividends + splits into a separate frame."""
    cols = [c for c in ("dividends", "splits") if c in df.columns]
    if not cols:
        return pd.DataFrame(columns=["dividends", "splits"])
    actions = df[cols].copy()
    if "dividends" not in actions.columns:
        actions["dividends"] = 0.0
    if "splits" not in actions.columns:
        actions["splits"] = 0.0
    actions = actions[["dividends", "splits"]].fillna(0.0)
    mask = (actions["dividends"] != 0.0) | (actions["splits"] != 0.0)
    return actions.loc[mask]


def _resample_actions_to_weekly(actions: pd.DataFrame) -> pd.DataFrame:
    """Reindex action events onto Friday-end weekly buckets.

    Splits compound multiplicatively within a week; dividends are summed.
    """
    if actions.empty:
        return actions.copy()
    weekly = pd.DataFrame(
        {
            "dividends": actions["dividends"].resample("W-FRI").sum(),
            "splits": actions["splits"]
            .replace(0.0, 1.0)
            .resample("W-FRI")
            .prod()
            .replace(1.0, 0.0),
        }
    )
    mask = (weekly["dividends"] != 0.0) | (weekly["splits"] != 0.0)
    return weekly.loc[mask]


__all__ = ["OHLCVBundle", "YFinanceProvider"]
