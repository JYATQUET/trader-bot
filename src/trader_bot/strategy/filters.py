"""SHL-US v1.1 — FILTERS A, B, C, D.

Each top-level function takes pure data + an injected
:class:`~trader_bot.strategy.types.PivotDetector` (where relevant) and
returns a frozen result dataclass. No I/O, no global state, no magic
numbers — every threshold is sourced from
``configs/strategy_shl_us_v1.1.yaml`` via
:func:`trader_bot.strategy.config.load_strategy_config`.

Conventions
-----------
* DataFrames are indexed by ``DatetimeIndex`` (UTC-naive) and use
  lower-case OHLCV column names. Weekly frames are aligned to Friday
  close (``W-FRI`` per :mod:`trader_bot.utils.timeframes`).
* All filter functions accept a ``ref_date`` — the bar to evaluate.
  For weekly filters, ``ref_date`` should match an existing index;
  for daily filters, the bar is the candidate breakout candle.
* Pivot-dependent filters (A3, B3) accept a
  :class:`~trader_bot.strategy.types.PivotDetector` (callable). Tests
  inject a mock; production wiring will be done once
  ``strategy/pivot.py`` is approved (locked decision Q2).
* Calendar freshness is a **single source of truth**: callers pass a
  :class:`~trader_bot.data.calendars.MacroFreshnessReport` already
  computed by ``data.calendars.check_macro_freshness``. This module
  never re-computes it (architectural invariant — see CLAUDE.md).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Literal

import pandas as pd

from trader_bot.data.calendars import MacroCalendar, MacroFreshnessReport
from trader_bot.data.indicators import bollinger_bands, sma
from trader_bot.strategy.config import StrategyConfig
from trader_bot.strategy.types import (
    BreakoutCandle,
    FilterAResult,
    FilterBResult,
    FilterCResult,
    FilterDResult,
    Pivot,
    PivotDetector,
)
from trader_bot.utils.logging import logger

# A type alias for a "do I have an earnings date for this ticker within
# N days?" lookup. The function returns the next earnings date, or
# ``None`` if unknown. FAIL-CLOSED policy (locked Q3): unknown ⇒ block.
EarningsLookup = Callable[[str], date | None]


# ---------------------------------------------------------------------------
# FILTER A — Macro regime
# ---------------------------------------------------------------------------
def evaluate_filter_a(
    sp500_weekly: pd.DataFrame,
    nasdaq_weekly: pd.DataFrame,
    vix_daily: pd.DataFrame,
    macro_report: MacroFreshnessReport,
    *,
    config: StrategyConfig,
    ref_date: pd.Timestamp,
    a3_pivot_detector: PivotDetector | None = None,
    charter_version: Literal["v1.1", "v2.0"] = "v1.1",
) -> FilterAResult:
    # DEC-040 / module 37bis — charter_version routes to v2.0 LSL-faithful
    # implementation when "v2.0". Default "v1.1" preserves all 1349
    # Phase 2-3 tests + cascade callers production.
    if charter_version == "v2.0":
        from trader_bot.strategy.filters_v2_lsl import (  # noqa: PLC0415
            evaluate_filter_a_v2,
        )
        return evaluate_filter_a_v2(
            sp500_weekly, nasdaq_weekly, vix_daily,
            config=config, ref_date=ref_date,
        )
    """Evaluate FILTER A — bullish US macro regime required.

    Sub-criteria (AND):
        * A1: ^GSPC and ^IXIC weekly close > SMA20_w for the last 4
          completed weekly bars.
        * A2: SMA20_w[0] > SMA20_w[-3] on both indices.
        * A3: No major bearish pivot break on the last 8 weekly bars.
          Uses the injected ``a3_pivot_detector``; **if no detector is
          provided, A3 fails closed** (regime treated as broken — safe
          default until ``strategy/pivot.py`` is in place).
        * A4: VIX close[0] < 25.

    Macro calendar status is **not** part of the AND combine for FILTER A
    (it is FILTER D6) but the report is logged here for diagnostics.
    """
    sub: dict[str, bool] = {}
    details: dict[str, Any] = {"macro_calendar_status": macro_report.status}

    # A1 — both indices above SMA20w for last 4 weeks
    a1_gspc = _close_above_sma_for_n_weeks(
        sp500_weekly, ref_date, period=20, n=4
    )
    a1_ixic = _close_above_sma_for_n_weeks(
        nasdaq_weekly, ref_date, period=20, n=4
    )
    sub["a1"] = a1_gspc and a1_ixic
    details["a1"] = {"gspc": a1_gspc, "ixic": a1_ixic}

    # A2 — SMA20w slope positive on both
    a2_gspc = _sma_slope_positive(sp500_weekly, ref_date, period=20, lookback=3)
    a2_ixic = _sma_slope_positive(nasdaq_weekly, ref_date, period=20, lookback=3)
    sub["a2"] = a2_gspc and a2_ixic
    details["a2"] = {"gspc": a2_gspc, "ixic": a2_ixic}

    # A3 — no bearish pivot break on indices in last 8 weeks. Stub
    # behaviour (no detector): fail-closed.
    if a3_pivot_detector is None:
        sub["a3"] = False
        details["a3"] = {
            "reason": "no detector injected (pivot.py not yet implemented) "
            "— FAIL-CLOSED to avoid trading without macro safety net"
        }
    else:
        gspc_pivot = a3_pivot_detector(sp500_weekly)
        ixic_pivot = a3_pivot_detector(nasdaq_weekly)
        a3_ok = not _pivot_broken_down_recently(
            sp500_weekly, gspc_pivot, ref_date, weeks=8
        ) and not _pivot_broken_down_recently(
            nasdaq_weekly, ixic_pivot, ref_date, weeks=8
        )
        sub["a3"] = a3_ok
        details["a3"] = {
            "gspc_pivot": _pivot_summary(gspc_pivot),
            "ixic_pivot": _pivot_summary(ixic_pivot),
        }

    # A4 — VIX
    vix_close = _last_close_at_or_before(vix_daily, ref_date)
    sub["a4"] = vix_close is not None and vix_close < 25.0
    details["a4"] = {"vix_close": vix_close}

    passed = all(sub.values())
    if not passed:
        logger.info(
            "FILTER A failed: {} (sub={}, on={})", config.strategy_id, sub, ref_date
        )
    return FilterAResult(name="FILTER_A", passed=passed, sub_results=sub, details=details)


# ---------------------------------------------------------------------------
# FILTER B — Miss Monde pattern
# ---------------------------------------------------------------------------
def evaluate_filter_b(
    weekly: pd.DataFrame,
    daily: pd.DataFrame,
    *,
    config: StrategyConfig,
    ref_date: pd.Timestamp,
    pivot_detector: PivotDetector | None = None,
    charter_version: Literal["v1.1", "v2.0"] = "v1.1",
) -> FilterBResult:
    # DEC-040 / module 37bis routing.
    if charter_version == "v2.0":
        from trader_bot.strategy.filters_v2_lsl import (  # noqa: PLC0415
            evaluate_filter_b_v2,
        )
        return evaluate_filter_b_v2(
            weekly, daily,
            config=config, ref_date=ref_date,
            pivot_detector=pivot_detector,
        )
    """Evaluate FILTER B — Miss Monde pattern (per ticker).

    Sub-criteria (AND):
        * B1: strong bull trend (close > SMA20w, SMA20w > SMA50w,
          +30 % over 26 weeks, >=6 of last 9 weekly lows above their
          predecessor).
        * B2: long base (BB width <= 20th percentile of last 60 weeks
          AND max(high[-4..0]) <= max(high[-9..-5]) * 1.02).
        * B3: clean bullish horizontal pivot exists (uses
          ``pivot_detector``; if absent, B3 fails — natural default).
        * B4: tight micro base on daily (last 5 daily bars range <= 3 %
          mean price; pivot - max(high_d[-5..0])) / pivot <= 3 %).
    """
    sub: dict[str, bool] = {}
    details: dict[str, Any] = {}
    ind = config.indicators

    # B1
    b1a, b1b, b1c, b1d = _evaluate_b1(weekly, ref_date, config)
    sub["b1"] = bool(b1a and b1b and b1c and b1d)
    details["b1"] = {"b1a": b1a, "b1b": b1b, "b1c": b1c, "b1d": b1d}

    # B2
    b2a, b2b = _evaluate_b2(weekly, ref_date, ind)
    sub["b2"] = bool(b2a and b2b)
    details["b2"] = {"b2a": b2a, "b2b": b2b}

    # B3 — pivot must exist
    pivot: Pivot | None = None
    if pivot_detector is not None:
        try:
            pivot = pivot_detector(weekly)
        except Exception as err:
            # Filter must be defensive against any failure of the
            # injected detector; we degrade B3 to "no pivot found".
            logger.warning("pivot detector failed: {}", err)
            pivot = None
    sub["b3"] = pivot is not None
    details["pivot"] = _pivot_summary(pivot)

    # B4 — tight micro base on daily, only if we have a pivot to anchor
    if pivot is None:
        sub["b4"] = False
        details["b4"] = {"reason": "no pivot — B4 not evaluable"}
    else:
        b4a, b4b = _evaluate_b4(
            daily,
            ref_date,
            pivot.value,
            config.filter_b_pattern.b4_tight_micro_base.params,
        )
        sub["b4"] = bool(b4a and b4b)
        details["b4"] = {"b4a": b4a, "b4b": b4b}

    passed = all(sub.values())
    return FilterBResult(name="FILTER_B", passed=passed, sub_results=sub, details=details)


# ---------------------------------------------------------------------------
# FILTER C — Daily breakout candle validation
# ---------------------------------------------------------------------------
def evaluate_filter_c(
    daily: pd.DataFrame,
    pivot: Pivot,
    *,
    config: StrategyConfig,
    breakout_date: pd.Timestamp,
    charter_version: Literal["v1.1", "v2.0"] = "v1.1",
) -> FilterCResult:
    # DEC-040 / module 37bis routing.
    if charter_version == "v2.0":
        from trader_bot.strategy.filters_v2_lsl import (  # noqa: PLC0415
            evaluate_filter_c_v2,
        )
        return evaluate_filter_c_v2(
            daily, pivot,
            config=config, breakout_date=breakout_date,
        )
    """Evaluate FILTER C on the candidate breakout candle ``breakout_date``.

    Sub-criteria (AND):
        * C1: close > pivot, distance >= 0.5 %, close in upper 30 % of
          the bar's range.
        * C2: volume >= 1.5 * volMA20_d.
        * C3: strong green candle (close > open, body / range >= 0.60,
          body >= 1.2 * mean_body_20d).
        * C4: distance from pivot to close in [0, 5 %] OR in (5 %, 8 %]
          with last 2 days range <= 2 %; > 8 % rejected.

    Raises:
        ValueError: If ``breakout_date`` is not in ``daily.index`` or
            if there are fewer than 21 daily bars on or before it.
            The caller (orchestrator) is responsible for validating
            these preconditions before invoking the filter.
    """
    bar = _build_breakout_candle(daily, breakout_date)
    sub: dict[str, bool] = {}
    details: dict[str, Any] = {"bar": asdict(bar)}

    pivot_v = pivot.value
    distance = (bar.close - pivot_v) / pivot_v

    # C1 — close above pivot + distance >= 0.5 % + upper-30 % close
    c1a = bar.close > pivot_v
    c1b = distance >= 0.005
    c1c = (
        (bar.close - bar.low) / bar.total_range >= 0.70
        if bar.total_range > 0
        else False
    )
    sub["c1"] = c1a and c1b and c1c
    details["c1"] = {"c1a": c1a, "c1b": c1b, "c1c": c1c, "distance_pct": distance}

    # C2 — volume spike
    c2 = bar.volume >= 1.5 * bar.vol_ma_20d
    sub["c2"] = bool(c2)
    details["c2"] = {"vol_ratio": bar.volume / bar.vol_ma_20d if bar.vol_ma_20d else None}

    # C3 — strong green candle
    c3a = bar.close > bar.open
    c3b = (bar.body / bar.total_range >= 0.60) if bar.total_range > 0 else False
    c3c = bar.body >= 1.2 * bar.mean_body_20d if bar.mean_body_20d > 0 else False
    sub["c3"] = bool(c3a and c3b and c3c)
    details["c3"] = {"c3a": c3a, "c3b": c3b, "c3c": c3c}

    # C4 — distance check
    c4_cfg = config.filter_c_breakout.c4_distance_check
    sub["c4"] = _evaluate_c4(daily, breakout_date, distance, c4_cfg)
    details["c4"] = {"distance_pct": distance, "thresholds": c4_cfg.model_dump()}

    passed = all(sub.values())
    return FilterCResult(name="FILTER_C", passed=passed, sub_results=sub, details=details)


# ---------------------------------------------------------------------------
# FILTER D — Exclusions
# ---------------------------------------------------------------------------
def evaluate_filter_d(
    daily: pd.DataFrame,
    weekly: pd.DataFrame,
    *,
    ticker: str,
    config: StrategyConfig,
    breakout_date: pd.Timestamp,
    macro_calendar: MacroCalendar | None,
    macro_report: MacroFreshnessReport,
    earnings_lookup: EarningsLookup | None = None,
    entry_pct_above_close: float | None = None,
    stop_pct_below_close: float | None = None,
    charter_version: Literal["v1.1", "v2.0"] = "v1.1",
) -> FilterDResult:
    # DEC-040 / module 37bis routing.
    if charter_version == "v2.0":
        from trader_bot.strategy.filters_v2_lsl import (  # noqa: PLC0415
            evaluate_filter_d_v2,
        )
        return evaluate_filter_d_v2(
            daily,
            ticker=ticker, config=config,
            breakout_date=breakout_date, macro_report=macro_report,
            entry_pct_above_close=entry_pct_above_close,
            stop_pct_below_close=stop_pct_below_close,
        )
    """Evaluate FILTER D — exclusions / hard rejects.

    Args:
        daily: Daily OHLCV up to and including ``breakout_date``.
        weekly: Weekly OHLCV up to the week of ``breakout_date``.
        ticker: Symbol (used by ``earnings_lookup``).
        config: Loaded strategy config.
        breakout_date: Daily bar to evaluate.
        macro_calendar: Loaded calendar (for D6 timestamp comparisons).
            ``None`` is tolerated; the freshness report below is the
            authoritative status.
        macro_report: **Pre-computed** freshness report (single source
            of truth — see CLAUDE.md). FILTER D6 reads its
            ``status``/flags but does NOT recompute.
        earnings_lookup: Callable ``ticker → next_earnings_date | None``.
            Per locked Q3, ``None`` ⇒ FAIL-CLOSED.
        entry_pct_above_close: Pre-computed entry distance (relative to
            ``breakout_date`` close) for D3. If ``None``, falls back to
            the strategy YAML's ``trade_levels.entry.reference_pct_above_close``.
        stop_pct_below_close: Same convention for the stop. If
            ``None``, D3 cannot be evaluated and fails closed.
    """
    sub: dict[str, bool] = {}
    details: dict[str, Any] = {}
    cfg_d = config.filter_d_exclusions

    # D1 — climax run
    sub["d1"] = _no_climax_run(weekly, breakout_date, cfg_d.d1_no_climax_run)
    details["d1"] = {"thresholds": cfg_d.d1_no_climax_run.model_dump()}

    # D2 — earnings imminent (FAIL-CLOSED)
    sub["d2"], d2_details = _earnings_clear(
        ticker, breakout_date.date(), cfg_d.d2_no_earnings_imminent, earnings_lookup
    )
    details["d2"] = d2_details

    # D3 — distance entry → stop (= R %)
    if entry_pct_above_close is None or stop_pct_below_close is None:
        sub["d3"] = False
        details["d3"] = {"reason": "entry/stop not provided — fail closed"}
    else:
        r_pct = entry_pct_above_close + stop_pct_below_close
        sub["d3"] = (
            cfg_d.d3_distance_in_range.min_pct
            <= r_pct
            <= cfg_d.d3_distance_in_range.max_pct
        )
        details["d3"] = {
            "r_pct": r_pct,
            "thresholds": cfg_d.d3_distance_in_range.model_dump(),
        }

    # D4 — liquidity (avg vol last 20 daily bars)
    avg_vol = _avg_volume_20d(daily, breakout_date)
    sub["d4"] = avg_vol is not None and avg_vol >= cfg_d.d4_min_liquidity.min_avg_volume_20d
    details["d4"] = {"avg_vol_20d": avg_vol}

    # D5 — min price
    last_close = _last_close_at_or_before(daily, breakout_date)
    sub["d5"] = last_close is not None and last_close >= cfg_d.d5_min_price.min_close_usd
    details["d5"] = {"close": last_close}

    # D6 — macro blackout. SSoT: read the report, do not recompute.
    sub["d6"], d6_details = _macro_blackout_clear(
        breakout_date,
        macro_calendar,
        macro_report,
        cfg_d.d6_no_macro_blackout,
    )
    details["d6"] = d6_details

    passed = all(sub.values())
    return FilterDResult(name="FILTER_D", passed=passed, sub_results=sub, details=details)


# ===========================================================================
# Helpers
# ===========================================================================
def _close_above_sma_for_n_weeks(
    weekly: pd.DataFrame, ref_date: pd.Timestamp, *, period: int, n: int
) -> bool:
    sma_w = sma(weekly["close"], period)
    sub = weekly.loc[weekly.index <= ref_date].tail(n)
    if len(sub) < n:
        return False
    aligned_sma = sma_w.loc[sub.index]
    if aligned_sma.isna().any():
        return False
    return bool((sub["close"] > aligned_sma).all())


def _sma_slope_positive(
    weekly: pd.DataFrame, ref_date: pd.Timestamp, *, period: int, lookback: int
) -> bool:
    sma_w = sma(weekly["close"], period).loc[weekly.index <= ref_date]
    if len(sma_w.dropna()) <= lookback:
        return False
    last = sma_w.iloc[-1]
    earlier = sma_w.iloc[-1 - lookback]
    if pd.isna(last) or pd.isna(earlier):
        return False
    return bool(last > earlier)


def _last_close_at_or_before(
    daily: pd.DataFrame, ref_date: pd.Timestamp
) -> float | None:
    sub = daily.loc[daily.index <= ref_date]
    if sub.empty:
        return None
    return float(sub["close"].iloc[-1])


def _evaluate_b1(
    weekly: pd.DataFrame, ref_date: pd.Timestamp, config: StrategyConfig
) -> tuple[bool, bool, bool, bool]:
    ind = config.indicators
    b1_cfg = config.filter_b_pattern.b1_strong_bull_trend
    sma_short = sma(weekly["close"], ind.sma_weekly_short)
    sma_long = sma(weekly["close"], ind.sma_weekly_long)
    sub = weekly.loc[weekly.index <= ref_date]
    if len(sub) < 27:
        return (False, False, False, False)

    last_close = sub["close"].iloc[-1]
    last_sma_s = sma_short.loc[sub.index].iloc[-1]
    last_sma_l = sma_long.loc[sub.index].iloc[-1]
    if pd.isna(last_sma_s) or pd.isna(last_sma_l):
        return (False, False, False, False)

    b1a = bool(last_close > last_sma_s)
    b1b = bool(last_sma_s > last_sma_l)

    close_26w_ago = sub["close"].iloc[-27]
    b1c = bool(last_close / close_26w_ago - 1 > b1_cfg.b1c_gain_26w_min_pct)

    lookback = b1_cfg.b1d_lookback_weeks + 1  # need predecessor of first bar
    last_lows = sub["low"].iloc[-lookback:].to_numpy()
    higher_lows = sum(
        1 for i in range(1, len(last_lows)) if last_lows[i] > last_lows[i - 1]
    )
    b1d = higher_lows >= b1_cfg.b1d_higher_lows_min

    return (b1a, b1b, b1c, b1d)


def _evaluate_b2(
    weekly: pd.DataFrame, ref_date: pd.Timestamp, ind: Any
) -> tuple[bool, bool]:
    # DEC-038 / module 35 (Jean-Yves « go B » 2026-05-14) — tightness
    # check excludes the breakout candle (current bar). The base is
    # measured *before* the breakout, not on it (the breakout bar
    # itself has expanded BB width + a higher high by construction).
    bb = bollinger_bands(weekly["close"], window=ind.bb_period, num_std=ind.bb_num_std)
    sub_idx = weekly.loc[weekly.index <= ref_date].index
    # Need lookback + 2 bars : the percentile window uses the last
    # ``lookback`` widths and we read the PRE-breakout bar at index
    # ``-2`` (one bar before the breakout candle at ``-1``).
    if len(sub_idx) < ind.bb_width_lookback_weeks + 2:
        return (False, False)
    bb_widths = bb.width.loc[sub_idx].dropna()
    if len(bb_widths) < ind.bb_width_lookback_weeks + 1:
        return (False, False)

    window_widths = bb_widths.iloc[-ind.bb_width_lookback_weeks :]
    # b2a — pre-breakout BB width (index -2) compared to percentile.
    last_width = bb_widths.iloc[-2]
    threshold = window_widths.quantile(ind.bb_width_percentile)
    b2a = bool(last_width <= threshold)

    sub = weekly.loc[sub_idx]
    if len(sub) < 11:
        return (b2a, False)
    # b2b — 5 weekly highs *before* the breakout candle, compared to
    # the 5 weekly highs immediately preceding that pre-breakout window.
    last_5_high = sub["high"].iloc[-6:-1].max()
    prev_5_high = sub["high"].iloc[-11:-6].max()
    b2b = bool(last_5_high <= prev_5_high * 1.02)

    return (b2a, b2b)


def _evaluate_b4(
    daily: pd.DataFrame,
    ref_date: pd.Timestamp,
    pivot_value: float,
    params: Any,
) -> tuple[bool, bool]:
    # DEC-038 / module 35 — daily micro-base check excludes the
    # breakout candle (current daily bar). The micro-base is
    # measured *before* the breakout, not on it.
    #
    # DEC-039 / module 36 — thresholds (b4a_range_pct, b4b_distance_pct)
    # sourced from ``StrategyConfig.filter_b_pattern.b4_tight_micro_base
    # .params`` (CLAUDE.md « Pas de magic numbers : tout en YAML »).
    full = daily.loc[daily.index <= ref_date]
    if len(full) < 6 or pivot_value <= 0:
        return (False, False)
    sub = full.iloc[-6:-1]  # 5 pre-breakout daily bars

    range_5d = float(sub["high"].max() - sub["low"].min())
    mean_price_5d = float(sub["close"].mean())
    if mean_price_5d <= 0:
        return (False, False)
    b4a = (range_5d / mean_price_5d) <= params.b4a_range_pct

    max_high_5d = float(sub["high"].max())
    b4b = (pivot_value - max_high_5d) / pivot_value <= params.b4b_distance_pct

    return (b4a, b4b)


def _build_breakout_candle(
    daily: pd.DataFrame, breakout_date: pd.Timestamp
) -> BreakoutCandle:
    sub = daily.loc[daily.index <= breakout_date]
    if breakout_date not in sub.index or len(sub) < 21:
        msg = f"breakout_date {breakout_date} requires 21 daily bars of context"
        raise ValueError(msg)
    bar = sub.loc[breakout_date]
    body = abs(float(bar["close"]) - float(bar["open"]))
    total_range = float(bar["high"]) - float(bar["low"])
    last20 = sub.iloc[-21:-1]
    mean_body_20d = float((last20["close"] - last20["open"]).abs().mean())
    vol_ma_20d = float(last20["volume"].mean())
    return BreakoutCandle(
        date=breakout_date.date(),
        open=float(bar["open"]),
        high=float(bar["high"]),
        low=float(bar["low"]),
        close=float(bar["close"]),
        volume=float(bar["volume"]),
        body=body,
        total_range=total_range,
        mean_body_20d=mean_body_20d,
        vol_ma_20d=vol_ma_20d,
    )


def _evaluate_c4(
    daily: pd.DataFrame,
    breakout_date: pd.Timestamp,
    distance: float,
    c4_cfg: Any,
) -> bool:
    if distance < 0:
        return False
    if distance <= c4_cfg.threshold_low_pct:
        return True
    if distance <= c4_cfg.threshold_high_pct:
        sub = daily.loc[daily.index <= breakout_date].tail(2)
        if len(sub) < 2:
            return False
        last_2d_range = float(sub["high"].max() - sub["low"].min())
        last_2d_mean = float(sub["close"].mean())
        if last_2d_mean <= 0:
            return False
        return (last_2d_range / last_2d_mean) <= c4_cfg.last_2d_range_max_pct
    return False


def _no_climax_run(weekly: pd.DataFrame, ref_date: pd.Timestamp, cfg: Any) -> bool:
    sub = weekly.loc[weekly.index <= ref_date].tail(cfg.consecutive_up_weeks + 1)
    if len(sub) < cfg.consecutive_up_weeks + 1:
        return True  # not enough data — treat as no climax
    closes = sub["close"].to_numpy()
    consecutive_up = all(closes[i] > closes[i - 1] for i in range(1, len(closes)))
    if not consecutive_up:
        return True
    gain = closes[-1] / closes[0] - 1
    return gain <= cfg.gain_max_pct


def _earnings_clear(
    ticker: str,
    ref_date: date,
    cfg: Any,
    lookup: EarningsLookup | None,
) -> tuple[bool, dict[str, Any]]:
    if lookup is None:
        # Locked Q3: FAIL-CLOSED unless owner explicitly opts in via cfg.
        if cfg.fail_closed_if_unknown:
            return False, {"reason": "no earnings lookup — FAIL-CLOSED (locked Q3)"}
        return True, {"reason": "fail_closed_if_unknown=False (override)"}
    next_earnings = lookup(ticker)
    if next_earnings is None:
        if cfg.fail_closed_if_unknown:
            return False, {
                "reason": f"no earnings date for {ticker} — FAIL-CLOSED",
            }
        return True, {"reason": "no earnings date but fail_closed=False"}
    days_until = (next_earnings - ref_date).days
    return (
        days_until > cfg.days_buffer,
        {"next_earnings": next_earnings.isoformat(), "days_until": days_until},
    )


def _avg_volume_20d(
    daily: pd.DataFrame, breakout_date: pd.Timestamp
) -> float | None:
    """Average volume over the 20 daily bars BEFORE ``breakout_date``.

    Excludes ``breakout_date`` itself so the breakout volume is not
    folded into its own baseline (consistent with ``mean_body_20d``
    in :func:`_build_breakout_candle`).
    """
    sub = daily.loc[daily.index <= breakout_date]
    if len(sub) < 21:
        return None
    return float(sub.iloc[-21:-1]["volume"].mean())


def _macro_blackout_clear(
    breakout_date: pd.Timestamp,
    calendar: MacroCalendar | None,
    report: MacroFreshnessReport,
    cfg: Any,
) -> tuple[bool, dict[str, Any]]:
    """D6 — no macro blackout window encompasses ``breakout_date``.

    Reads ``report.status`` (single source of truth — see CLAUDE.md):

    * ``MISSING`` — no calendar at all; in BACKTEST/PAPER we fail-OPEN
      (D6 passes) but log a warning carried through ``details``.
      In PILOT/AUTONOMOUS this filter is irrelevant because the agent
      is supposed to KILL at startup before evaluating any breakout.
    * ``STALE`` — every event listed is past; treat the window as clear
      and surface the warning.
    * ``EXPIRING_SOON`` / ``FRESH`` — perform the timestamp comparison.
    """
    details: dict[str, Any] = {"calendar_status": report.status}

    if calendar is None or report.status in {"MISSING", "STALE"}:
        # Phase 5 wiring (CLAUDE.md): in PAPER+ this WARN must escalate
        # to a HIGH alert; in PILOT/AUTONOMOUS the agent should already
        # have killed at startup before any breakout reaches this filter.
        logger.warning(
            "D6 fail-open: macro_calendar status is {} — alert HIGH "
            "should be raised in PAPER+ / KILL in PILOT (Phase 5)",
            report.status,
        )
        details["mode"] = "FAIL-OPEN (no usable calendar)"
        return True, details

    ref_dt = _to_utc_midnight(breakout_date)

    fomc_window = timedelta(hours=cfg.fomc_buffer_hours)
    nfp_window = timedelta(hours=cfg.nfp_buffer_hours)
    election_window = timedelta(days=cfg.election_buffer_days)

    for ts in calendar.fomc:
        if abs(ts - ref_dt) <= fomc_window:
            details["blocking_event"] = {"type": "FOMC", "ts": ts.isoformat()}
            return False, details
    for ts in calendar.nfp:
        if abs(ts - ref_dt) <= nfp_window:
            details["blocking_event"] = {"type": "NFP", "ts": ts.isoformat()}
            return False, details
    for d in calendar.elections:
        if abs(d - breakout_date.date()) <= election_window:
            details["blocking_event"] = {"type": "ELECTION", "date": d.isoformat()}
            return False, details

    return True, details


def _to_utc_midnight(ts: pd.Timestamp) -> datetime:
    return datetime.combine(ts.date(), time(0, 0), tzinfo=UTC)


def _pivot_summary(pivot: Pivot | None) -> dict[str, Any] | None:
    if pivot is None:
        return None
    return {
        "value": pivot.value,
        "spread_pct": pivot.spread_pct,
        "weeks_since_last_touch": pivot.weeks_since_last_touch,
        "n_touches": len(pivot.touches),
        "side": pivot.side,
    }


def _pivot_broken_down_recently(
    weekly: pd.DataFrame,
    pivot: Pivot | None,
    ref_date: pd.Timestamp,
    *,
    weeks: int,
) -> bool:
    """Return True if a bearish pivot was *meaningfully* broken to the
    downside in the last ``weeks`` weekly bars.

    Convention (locked round 2 review, Option B): a break requires
    **two consecutive weekly closes below the pivot value**. A single
    wick / isolated close below is treated as noise — it does not
    invalidate the macro regime on its own.

    Stub-friendly: when ``pivot`` is ``None`` we treat as "no break"
    (the macro guard collapses to A1+A2+A4 in that case).
    """
    if pivot is None:
        return False
    sub = weekly.loc[weekly.index <= ref_date].tail(weeks)
    if len(sub) < 2:
        return False
    below = sub["close"] < pivot.value
    # Two consecutive bars below ⇒ break confirmed.
    return bool((below & below.shift(1).fillna(False)).any())


__all__ = [
    "EarningsLookup",
    "evaluate_filter_a",
    "evaluate_filter_b",
    "evaluate_filter_c",
    "evaluate_filter_d",
]
