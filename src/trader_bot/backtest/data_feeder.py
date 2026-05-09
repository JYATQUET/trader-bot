"""Eager-loading data layer for backtest runs — Phase 3b module 10 part 2/2.

Loads all daily OHLCV bundles + EURUSD FX series from
:class:`OHLCVCache` at init. Pre-resamples weekly bundles for O(log N)
``weekly_history`` access. Read-only thereafter.

Per ``docs/briefs/brief_data_feeder_v1_1.md`` v1.1 (locked 2026-05-04,
FEED-1..FEED-15 + DEC-A actions_window + DEC-B partial-cache tolerant
+ Round 4 owner arbitrages on the 3 critical surfaces).

Public API (5 methods, FEED-1):

* :meth:`DataFeeder.trading_dates` — union of daily indices across all
  loaded tickers (B4.5).
* :meth:`DataFeeder.bar_at` — adjusted :class:`DailyBar` lookup.
* :meth:`DataFeeder.weekly_history` — pre-resampled weekly slice.
* :meth:`DataFeeder.fx_rate` — forward-filled EURUSD close.
* :meth:`DataFeeder.actions_window` — splits / dividends slice
  (DEC-A, consumed by ``corporate_actions`` via the runner).

Brief amendments owner-approved (v1.1, Round 4):

* **C-1**: ``OHLCVCache.get`` returns ``None`` on cache miss (it does
  NOT raise ``KeyError``). Pseudo-code switched to
  ``if cached is None: skip``.
* **C-2**: :class:`DailyBar` carries 6 fields (no ``ticker``). The
  helper ``_row_to_daily_bar`` keeps ``ticker`` in its signature for
  future use (logs / tracing) but does NOT propagate it to the
  ``DailyBar(...)`` constructor.
* **C-3**: ``resample_to_weekly`` lives in ``data/indicators.py`` (not
  ``utils/timeframes.py``).
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from datetime import date

import pandas as pd

from trader_bot.data.cache import OHLCVCache
from trader_bot.data.indicators import resample_to_weekly
from trader_bot.strategy.types import DailyBar
from trader_bot.utils.logging import logger


class DataFeeder:
    """Eager-loading OHLCV access layer for backtest runs.

    Built once at the start of a backtest run. Internal state is set
    at ``__init__`` only; the public methods are read-only and return
    defensive copies where mutation could leak.

    Construction::

        cache = OHLCVCache(...)
        universe = load_universe_snapshot(...)
        feeder = DataFeeder(universe, start_date, end_date, cache)
        clock = Clock(feeder.trading_dates())

    Usage in the runner::

        bar = feeder.bar_at(ticker, current_date)
        weekly = feeder.weekly_history(ticker, friday_date)
        fx = feeder.fx_rate(current_date)
        actions = feeder.actions_window(ticker, prev_day, current_date)

    Invariants:

    * ``effective_universe`` is non-empty post-init (else
      :class:`RuntimeError`).
    * ``effective_universe ⊆ universe_input``.
    * Accessor methods return ``None`` / empty :class:`pd.DataFrame`
      for tickers not in ``effective_universe`` (no exception in the
      hot path — DEC-B).
    * ``trading_dates`` is the union of daily indices of all loaded
      tickers (B4.5).
    """

    universe_input: tuple[str, ...]
    effective_universe: tuple[str, ...]
    start_date: date
    end_date: date

    def __init__(
        self,
        universe: Iterable[str],
        start_date: date,
        end_date: date,
        cache: OHLCVCache,
        fx_ticker: str = "EURUSD=X",
    ) -> None:
        """Eager-load all bundles + FX series. See class docstring."""
        self.universe_input = tuple(universe)
        self.start_date = start_date
        self.end_date = end_date

        # ── 1. Load daily bundles per ticker (cache only) ─────────
        self._daily_bundles: dict[str, pd.DataFrame] = {}
        self._actions: dict[str, pd.DataFrame] = {}

        skipped_cache_miss: list[str] = []
        skipped_empty_window: list[str] = []

        start_ts = pd.Timestamp(start_date)
        end_ts = pd.Timestamp(end_date)

        for ticker in self.universe_input:
            cached = cache.get(ticker, "daily")  # C-1: None on miss
            if cached is None:
                skipped_cache_miss.append(ticker)
                continue

            ohlcv_df, actions_df, _metadata = cached

            ohlcv_window = ohlcv_df.loc[start_ts:end_ts]
            if ohlcv_window.empty:
                skipped_empty_window.append(ticker)
                continue

            actions_window_full = (
                actions_df.loc[start_ts:end_ts]
                if not actions_df.empty
                else actions_df
            )

            self._daily_bundles[ticker] = ohlcv_window
            self._actions[ticker] = actions_window_full

        # ── 2. DEC-B fatal check ─────────────────────────────────
        if not self._daily_bundles:
            msg = (
                f"DataFeeder init failed: no tickers loaded "
                f"(input universe size: {len(self.universe_input)}, "
                f"cache miss: {len(skipped_cache_miss)}, "
                f"empty window: {len(skipped_empty_window)})"
            )
            raise RuntimeError(msg)

        self.effective_universe = tuple(sorted(self._daily_bundles.keys()))

        if skipped_cache_miss:
            logger.warning(
                "DataFeeder: cache miss for {} tickers (first 5: {})",
                len(skipped_cache_miss),
                skipped_cache_miss[:5],
            )
        if skipped_empty_window:
            logger.warning(
                "DataFeeder: empty bars in window for {} tickers (first 5: {})",
                len(skipped_empty_window),
                skipped_empty_window[:5],
            )

        # ── 3. Compute trading_dates union (FEED-13, B4.5) ────────
        all_dates: set[date] = set()
        for df in self._daily_bundles.values():
            all_dates.update(ts.date() for ts in df.index)
        self._trading_dates: tuple[date, ...] = tuple(sorted(all_dates))

        # ── 4. Pre-resample weekly bundles (FEED-3, R2-6) ─────────
        # C-3: resample_to_weekly imported from data.indicators directly.
        self._weekly_bundles: dict[str, pd.DataFrame] = {
            ticker: resample_to_weekly(daily_df)
            for ticker, daily_df in self._daily_bundles.items()
        }

        # ── 5. Load FX series (FEED-6, FEED-7, FEED-8) ────────────
        self._fx_series: pd.Series = self._load_fx_series(fx_ticker, cache)

        # Forward-fill FX onto the trading-day index.
        daily_index = pd.DatetimeIndex(
            [pd.Timestamp(d) for d in self._trading_dates]
        )
        self._fx_series = self._fx_series.reindex(daily_index, method="ffill")

        logger.info(
            "DataFeeder init OK: {}/{} tickers loaded, {} trading_dates, "
            "{} weekly bars total, FX series len={}",
            len(self.effective_universe),
            len(self.universe_input),
            len(self._trading_dates),
            sum(len(df) for df in self._weekly_bundles.values()),
            len(self._fx_series),
        )

    # ------------------------------------------------------------------
    # Public API — 5 methods (FEED-1)
    # ------------------------------------------------------------------
    def trading_dates(self) -> tuple[date, ...]:
        """Return the union of daily index dates across all loaded tickers.

        Sorted ascending, immutable, deduplicated. Consumed by
        :class:`Clock` ctor to build the trading-day calendar
        (cf brief Clock §3.2).

        O(1) — pre-computed at init.
        """
        return self._trading_dates

    def bar_at(self, ticker: str, day: date) -> DailyBar | None:
        """Return the adjusted :class:`DailyBar` for ``ticker`` at ``day``.

        Returns ``None`` if any of:

        * ``ticker not in effective_universe``
        * ``day`` is not present in the ticker's daily bundle index
        * Bar OHLC values contain NaN (defensive guard for adjusted
          bundles that occasionally have synthetic NaN rows).

        Adjusted prices (post-splits/dividends, DEC-B module 7).

        O(1) — dict + ``DataFrame.loc`` lookup.
        """
        daily_df = self._daily_bundles.get(ticker)
        if daily_df is None:
            return None

        timestamp = pd.Timestamp(day)
        if timestamp not in daily_df.index:
            return None

        return self._row_to_daily_bar(ticker, day, daily_df.loc[timestamp])

    def weekly_history(
        self,
        ticker: str,
        as_of: date,
    ) -> pd.DataFrame | None:
        """Return adjusted weekly OHLCV up to (and including) ``as_of``.

        Schema:

        * Columns: ``open, high, low, close, volume``.
        * Index: :class:`pd.DatetimeIndex` of Fridays (W-FRI
          convention, timezone-naïve).
        * Values: adjusted post-splits/dividends.

        Bound semantics:

        * If ``as_of`` is itself a Friday, the bar at ``as_of`` is
          included.
        * If ``as_of`` is mid-week, only the most recent past Friday is
          included (defensive — production callers always pass a
          Friday).

        Returns ``None`` if:

        * ``ticker`` not in ``effective_universe``.
        * No weekly bars are available up to ``as_of`` (typical for
          recent IPOs).

        Returns a defensive copy — caller mutation does not leak into
        the internal state.
        """
        weekly_df = self._weekly_bundles.get(ticker)
        if weekly_df is None or weekly_df.empty:
            return None

        sliced = weekly_df.loc[: pd.Timestamp(as_of)]
        if sliced.empty:
            return None
        return sliced.copy()

    def fx_rate(self, day: date) -> float | None:
        """Return USD-per-EUR rate for ``day``.

        Forward-filled at init: weekend / US-holiday queries return
        the most recent FX close on or before ``day``. Convention
        cohérent with
        :class:`PortfolioState.fx_rate_usd_per_eur`.

        Returns ``None`` if:

        * ``day`` is outside the loaded FX index range (before the
          first known date or after the last).
        * The forward-filled value is ``NaN`` (e.g. ``day`` precedes
          the first FX bar in the loaded series).

        Q4 Phase 2 FAIL-CLOSED: caller (runner / ``portfolio_engine``)
        interprets ``None`` as *"no FX → cancel all PendingOrders this
        Friday with CANCELLED_NO_FX"* (POR-Q14 upstream guarantee).

        O(1) — pre-filled :class:`pd.Series` indexed lookup.
        """
        timestamp = pd.Timestamp(day)
        if timestamp not in self._fx_series.index:
            return None

        value = self._fx_series.loc[timestamp]
        if value is None or (isinstance(value, float) and math.isnan(value)):
            return None
        return float(value)

    def actions_window(
        self,
        ticker: str,
        start_date: date,
        end_date: date,
    ) -> pd.DataFrame:
        """Return splits + dividends slice for ``ticker`` in the window.

        Bounds inclusive on both sides. Schema cohérent with the
        ``OHLCVBundle.actions`` slice consumed by
        ``corporate_actions._read_split_ratio`` /
        ``_read_dividend_amount`` (CA-Q16):

        * Columns: project convention ``dividends, splits`` (lower-case
          — set by the data layer's ``_extract_actions``). The yfinance
          source columns ``Stock Splits`` / ``Dividends`` are
          normalised by ``providers._normalize_yfinance_columns`` at
          fetch time, so the cached parquet always carries the
          lower-case schema.
        * Index: :class:`pd.DatetimeIndex` of action dates.

        Returns:

        * Sliced :class:`pd.DataFrame` if actions exist in the window.
        * Empty :class:`pd.DataFrame` (with the same column schema, if
          available) when ``ticker`` is not in
          ``effective_universe`` OR no actions match the window.

        Returns a defensive copy.
        """
        actions_df = self._actions.get(ticker)
        if actions_df is None:
            return pd.DataFrame()

        sliced = actions_df.loc[
            pd.Timestamp(start_date) : pd.Timestamp(end_date)
        ]
        return sliced.copy()

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------
    def _load_fx_series(
        self, fx_ticker: str, cache: OHLCVCache
    ) -> pd.Series:
        """Load EURUSD close series. Cache-first, yfinance fallback.

        Per FEED-7 / R2-9 Option-alpha: cache miss for FX is acceptable
        (1 light fetch at init, outside the B4.6 hot path). Cache miss
        AND yfinance failure → :class:`RuntimeError` (fatal).
        """
        cached = cache.get(fx_ticker, "daily")
        if cached is not None:
            ohlcv_df, _actions, _metadata = cached
            return ohlcv_df["close"].copy()

        # Cache miss → yfinance fallback (Option-alpha).
        logger.warning(
            "DataFeeder: FX cache miss for {}, fetching from yfinance "
            "(acceptable for FX init only — not for tickers actions)",
            fx_ticker,
        )
        try:
            import yfinance as yf  # noqa: PLC0415 — lazy import (test seam)

            df = yf.Ticker(fx_ticker).history(
                start=self.start_date,
                end=self.end_date,
                auto_adjust=False,
            )
        except Exception as err:
            msg = (
                f"DataFeeder init failed: cannot fetch FX series "
                f"{fx_ticker} (cache miss + yfinance error: {err})"
            )
            raise RuntimeError(msg) from err

        if df.empty:
            msg = (
                f"DataFeeder init failed: yfinance returned empty FX "
                f"series for {fx_ticker} on "
                f"[{self.start_date}, {self.end_date}]"
            )
            raise RuntimeError(msg)

        # yfinance returns capitalised columns.
        return df["Close"].copy()

    def _row_to_daily_bar(
        self,
        ticker: str,  # noqa: ARG002 — kept for future tracing / logging
        day: date,
        row: pd.Series,
    ) -> DailyBar | None:
        """Convert an adjusted-OHLCV row into a typed :class:`DailyBar`.

        Returns ``None`` if any OHLC value is ``NaN`` (defensive — rare
        for adjusted bundles, but the cache is read from disk so we
        cannot rule it out).

        Per **C-2 v1.1**: :class:`DailyBar` has 6 fields (no
        ``ticker``). The ``ticker`` argument is accepted for symmetry
        with the future tracing surface but NOT propagated to the
        constructor.
        """
        open_v = float(row["open"])
        high_v = float(row["high"])
        low_v = float(row["low"])
        close_v = float(row["close"])
        volume_v = float(row["volume"])

        if any(math.isnan(v) for v in (open_v, high_v, low_v, close_v)):
            return None

        return DailyBar(
            date=day,
            open=open_v,
            high=high_v,
            low=low_v,
            close=close_v,
            volume=volume_v,
        )


__all__ = ["DataFeeder"]
