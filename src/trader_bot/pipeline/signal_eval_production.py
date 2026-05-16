"""Production Friday signal_eval — Phase 4-bis wire faithful.

Per ``docs/briefs/brief_signal_eval_production_v1_0.md`` v1.0 +
Strategist lock v1.1 §6.1+§6.2+§6.3 (3 sous-locks L1-L3 ancrant le
pipeline Friday réel).

**Caller-side wire** : ce module est **distinct** de
``pipeline/live.py`` (verrouillé DEC-020). Il est injectable
via ``LivePipeline._signal_eval_callable`` comme closure :

.. code-block:: python

    pipeline._signal_eval_callable = lambda **_: production_signal_eval(
        ohlcv_bundles=feeder.snapshot(),
        spy_history=feeder.spy_history(),
        indices_weekly=feeder.indices_weekly(),
        vix_daily=feeder.vix_daily(),
        config=config,
        universe=universe,
        macro_report=macro_report,
        earnings_lookup=earnings_lookup,
        fx_rate_usd_per_eur=fx_rate,
        risk_budget_per_trade_eur=100.0,
        active_trades=persistence.get_active_trades(),
        ref_date=last_friday,
    )

**Pipeline Friday correct** (lock v1.1 §6.3 L3 — pattern runner
``_evaluate_ticker_friday``) :

1. FILTER A (macro bullish gate, shared) — exit if reject.
2. Loop universe per-ticker :
   a. FILTER B (weekly base + pivot detector)
   b. ``detect_pivot_horizontal`` (skip if None)
   c. FILTER C (daily breakout candle ; ValueError → skip)
   d. ``compute_trade_levels`` (entry_max + stop_initial — lock §L1)
   e. FILTER D (exclusions + earnings FAIL-CLOSED Q3)
   f. ``compute_score`` (composite quality)
   g. Construct :class:`Signal` (7 fields) — **intermediate**
   h. Append to ``signals_list``
3. Portfolio engine 3-step (lock v1.1 §L3) :
   - ``build_portfolio_state`` from active_trades
   - ``build_pending_orders`` from signals_list → PendingOrder candidates
   - ``select_orders`` applies portfolio caps
4. Return ``tuple[PendingOrder, ...]`` (selection.accepted).

**Lock v1.1 §6.2 L2** : ``evaluate_pending_order`` is **Monday-only**
(``run_daily_cycle`` DEC-020 module 19). **Jamais appelé ici**.
Anti-régression test in ``test_signal_eval_production.py``.

FAIL-CLOSED Q3 (earnings) + NO FALLBACK Q4 (FX) propagés via
``earnings_lookup`` (caller-provided) + ``fx_rate_usd_per_eur``
(caller raises if missing).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Any

import pandas as pd

from trader_bot.backtest.types import BacktestConfig
from trader_bot.data.calendars import MacroFreshnessReport
from trader_bot.data.providers import OHLCVBundle
from trader_bot.data.universe import Universe
from trader_bot.state.persistence import TradeStateSnapshot
from trader_bot.strategy.config import StrategyConfig
from trader_bot.strategy.filters import (
    evaluate_filter_a,
    evaluate_filter_b,
    evaluate_filter_c,
    evaluate_filter_d,
)
from trader_bot.strategy.levels import compute_trade_levels
from trader_bot.strategy.pivot import detect_pivot_horizontal
from trader_bot.strategy.portfolio_engine import (
    build_pending_orders,
    build_portfolio_state,
    select_orders,
)
from trader_bot.strategy.score import compute_score
from trader_bot.strategy.types import (
    PendingOrder,
    Pivot,
    Signal,
)
from trader_bot.utils.logging import logger


# ---------------------------------------------------------------------------
# Errors.
# ---------------------------------------------------------------------------
class SignalEvalError(RuntimeError):
    """Raised on definitive signal eval failures (empty universe, etc.).

    Distinct from individual ticker rejection which simply skips that
    ticker silent (logged DEBUG)."""


# ---------------------------------------------------------------------------
# Pivot detector helpers (partial-applied per side).
# ---------------------------------------------------------------------------
# DEC-037 / module 34 v1.1 — pivot params are now sourced from
# ``StrategyConfig`` (YAML single source of truth, cf. CLAUDE.md
# « Pas de magic numbers »). The previous hardcoded constants
# duplicated runner.py and diverged from the YAML B3 lock — empirical
# ADOCIA module 33 surfaced the issue.
def _build_pivot_detector(
    side: str,
    strategy: StrategyConfig,
) -> Callable[[pd.DataFrame], Pivot | None]:
    """Build a pivot detector with YAML-sourced FILTER A3 / B3 params."""
    if side == "bullish":
        params = strategy.filter_b_pattern.b3_clean_pivot.params
    else:
        params = strategy.filter_a_macro.a3_no_major_pivot_break_down.pivot_definition

    def _detector(weekly: pd.DataFrame) -> Pivot | None:
        try:
            return detect_pivot_horizontal(
                weekly,
                lookback_weeks=params.lookback_weeks,
                min_touches=params.min_touches,
                max_spread_pct=params.max_spread_pct,
                min_separation_weeks=params.min_separation_weeks,
                side=side,  # type: ignore[arg-type]
            )
        except (ValueError, KeyError):
            return None
    return _detector


def _build_bullish_detector(
    strategy: StrategyConfig,
) -> Callable[[pd.DataFrame], Pivot | None]:
    """Bullish pivot detector (FILTER B3)."""
    return _build_pivot_detector("bullish", strategy)


def _build_filter_a_pivot_detector(
    strategy: StrategyConfig,
) -> Callable[[pd.DataFrame], Pivot | None]:
    """Bearish pivot detector for FILTER A3 (regime safety check)."""
    return _build_pivot_detector("bearish", strategy)


# ---------------------------------------------------------------------------
# Per-ticker eval (lock v1.1 §6.3 L3 — returns Signal | None,
# PAS PendingOrder ; portfolio_engine produces PendingOrder downstream).
# ---------------------------------------------------------------------------
def _evaluate_one_ticker(
    ticker: str,
    ts_friday: pd.Timestamp,
    ohlcv_bundle: OHLCVBundle,
    config: BacktestConfig,
    detector_bullish: Callable[[pd.DataFrame], Pivot | None],
    macro_report: MacroFreshnessReport,
    earnings_lookup: Callable[[str], date | None],
) -> Signal | None:
    """Single-ticker Friday eval — mirror ``runner._evaluate_ticker_friday``.

    Returns a :class:`Signal` (7 fields) on full qualification, or
    ``None`` on any reject (filter / pivot None / ValueError / earnings
    missing). **Never returns PendingOrder** (that's portfolio_engine
    downstream — lock v1.1 §L3).

    **Anti-régression** : `evaluate_pending_order` is **NEVER called**
    here (lock v1.1 §L2 — that function is Monday next-day open).
    """
    # The bundle exposes adjusted OHLCV (weekly + daily).
    # The bundle.frequency tells us which resolution it carries — we
    # expect callers to provide a *daily* bundle and re-resample.
    daily = ohlcv_bundle.adjusted
    # For weekly we expect caller to fetch a separate weekly bundle
    # OR resample here. Per PSE-Q2 lock, caller pre-fetches both.
    # In production wiring, daily is the bundle ; weekly is in the
    # parallel `ohlcv_bundle_weekly` dict (passed via the outer
    # function). For simplicity here we resample on-the-fly when the
    # bundle is daily-frequency.
    # AUDIT NOTE Phase 4-bis : full weekly bundle wiring may be
    # refined Phase 5 once dual-bundle dict pattern stabilises.
    if ohlcv_bundle.frequency == "weekly":
        weekly = ohlcv_bundle.adjusted
        # Without daily, we cannot run FILTER C / compute_trade_levels.
        return None
    # daily-frequency bundle : resample to weekly.
    from trader_bot.data.indicators import resample_to_weekly  # noqa: PLC0415

    try:
        weekly = resample_to_weekly(daily)
    except (ValueError, KeyError) as err:
        logger.bind(
            event="signal_eval_weekly_resample_fail",
            ticker=ticker, error=str(err),
        ).debug(
            "_evaluate_one_ticker skip {} : weekly resample failed",
            ticker,
        )
        return None

    # FILTER B (weekly base + pivot).
    filter_b = evaluate_filter_b(
        weekly=weekly, daily=daily,
        config=config.strategy, ref_date=ts_friday,
        pivot_detector=detector_bullish,
    )
    if not filter_b.passed:
        return None

    pivot = detector_bullish(weekly)
    if pivot is None:
        return None

    # FILTER C (daily breakout candle).
    try:
        filter_c = evaluate_filter_c(
            daily=daily, pivot=pivot,
            config=config.strategy, breakout_date=ts_friday,
        )
    except ValueError as err:
        logger.bind(
            event="signal_eval_filter_c_value_error",
            ticker=ticker, error=str(err),
        ).debug(
            "_evaluate_one_ticker skip {} : FILTER C ValueError",
            ticker,
        )
        return None
    if not filter_c.passed:
        return None

    # compute_trade_levels (entry_max + stop_initial — lock v1.1 §L1).
    try:
        levels = compute_trade_levels(
            daily=daily, pivot=pivot,
            config=config.strategy, breakout_date=ts_friday,
        )
    except ValueError as err:
        logger.bind(
            event="signal_eval_levels_value_error",
            ticker=ticker, error=str(err),
        ).debug(
            "_evaluate_one_ticker skip {} : compute_trade_levels ValueError",
            ticker,
        )
        return None

    # FILTER D (exclusions + earnings FAIL-CLOSED Q3).
    if levels.close > 0:
        entry_pct = (levels.entry_ref - levels.close) / levels.close
        stop_pct = (levels.close - levels.stop_loss) / levels.close
    else:
        entry_pct = None
        stop_pct = None
    filter_d = evaluate_filter_d(
        daily=daily, weekly=weekly,
        ticker=ticker,
        config=config.strategy, breakout_date=ts_friday,
        macro_calendar=None,
        macro_report=macro_report,
        earnings_lookup=earnings_lookup,
        entry_pct_above_close=entry_pct,
        stop_pct_below_close=stop_pct,
    )
    if not filter_d.passed:
        return None

    # SCORE.
    score = compute_score(
        weekly=weekly, daily=daily, pivot=pivot, levels=levels,
        config=config.strategy, breakout_date=ts_friday,
    )

    # Construct Signal intermediate (lock v1.1 §L3 — 7 fields).
    # PendingOrder is built downstream by portfolio_engine.
    return Signal(
        ticker=ticker,
        signal_date=ts_friday.date(),
        breakout_date=ts_friday.date(),
        pivot=pivot.value,
        stop_initial=levels.stop_loss,
        entry_max=levels.entry_max,
        score=score.composite,
    )


# ---------------------------------------------------------------------------
# Production signal eval (top-level orchestrator).
# ---------------------------------------------------------------------------
def production_signal_eval(
    ohlcv_bundles: dict[str, OHLCVBundle],
    spy_history: pd.DataFrame,  # noqa: ARG001 — reserved for caller Phase 5 regimes
    indices_weekly: dict[str, pd.DataFrame],
    vix_daily: pd.DataFrame,
    config: BacktestConfig,
    universe: Universe,
    macro_report: MacroFreshnessReport,
    earnings_lookup: Callable[[str], date | None],
    fx_rate_usd_per_eur: float,
    risk_budget_per_trade_eur: float,  # noqa: ARG001 — reserved : portfolio_config uses it
    active_trades: tuple[TradeStateSnapshot, ...],
    ref_date: date,
) -> tuple[PendingOrder, ...]:
    """Friday signal eval — wire faithful pattern runner.

    Per Phase 4-bis brief v1.0 + lock v1.1 §6.1+§6.2+§6.3 (3 sous-
    locks). Cohérent ``LivePipeline.signal_eval_callable`` contract
    (DEC-020).

    Raises:
        SignalEvalError: On definitive failures (empty universe etc.).
            Individual ticker rejection skipped silent (DEBUG log).
    """
    tickers = universe.all_tickers
    if not tickers:
        msg = "production_signal_eval: empty universe (Universe.all_tickers)"
        raise SignalEvalError(msg)

    ts_friday = pd.Timestamp(ref_date)
    detector_bullish = _build_bullish_detector(config.strategy)
    detector_filter_a = _build_filter_a_pivot_detector(config.strategy)

    # 1. FILTER A — macro bullish gate (shared across tickers).
    sp500_weekly = indices_weekly.get("^GSPC")
    nasdaq_weekly = indices_weekly.get("^IXIC")
    if sp500_weekly is None or nasdaq_weekly is None:
        logger.bind(
            event="signal_eval_filter_a_missing_indices",
            keys=tuple(indices_weekly.keys()),
        ).warning(
            "production_signal_eval: missing ^GSPC or ^IXIC weekly — "
            "treating FILTER A as failed (regime gate closed).",
        )
        return ()

    try:
        filter_a = evaluate_filter_a(
            sp500_weekly=sp500_weekly,
            nasdaq_weekly=nasdaq_weekly,
            vix_daily=vix_daily,
            macro_report=macro_report,
            config=config.strategy,
            ref_date=ts_friday,
            a3_pivot_detector=detector_filter_a,
        )
    except Exception as err:
        logger.bind(
            event="signal_eval_filter_a_failed", error=str(err),
        ).warning(
            "production_signal_eval: FILTER A raised — treating as "
            "rejected: {}", err,
        )
        return ()

    if not filter_a.passed:
        logger.bind(
            event="signal_eval_filter_a_rejected",
            sub=dict(filter_a.sub_results),
            ts_friday=ts_friday.isoformat(),
        ).info(
            "production_signal_eval: FILTER A rejected (macro non bullish) — "
            "0 signals this cycle.",
        )
        return ()

    # 2. Per-ticker loop — collect Signal intermediates.
    signals_list: list[Signal] = []
    for ticker in tickers:
        bundle = ohlcv_bundles.get(ticker)
        if bundle is None:
            logger.bind(
                event="signal_eval_skip_no_bundle", ticker=ticker,
            ).debug(
                "production_signal_eval skip {} : no bundle provided",
                ticker,
            )
            continue
        try:
            signal = _evaluate_one_ticker(
                ticker=ticker, ts_friday=ts_friday,
                ohlcv_bundle=bundle, config=config,
                detector_bullish=detector_bullish,
                macro_report=macro_report,
                earnings_lookup=earnings_lookup,
            )
        except Exception as err:
            logger.bind(
                event="signal_eval_ticker_exception",
                ticker=ticker, error=str(err),
            ).warning(
                "_evaluate_one_ticker raised on {} — skipping: {}",
                ticker, err,
            )
            continue
        if signal is not None:
            signals_list.append(signal)

    if not signals_list:
        logger.bind(
            event="signal_eval_no_qualified_tickers",
        ).info(
            "production_signal_eval: 0 qualified signals after per-"
            "ticker loop (FILTER A passed, but B/C/D/score did not).",
        )
        return ()

    # 3. portfolio_engine 3-step pipeline (lock v1.1 §L3).
    return _run_portfolio_pipeline(
        signals=tuple(signals_list),
        active_trades=active_trades,
        ohlcv_bundles=ohlcv_bundles,
        fx_rate_usd_per_eur=fx_rate_usd_per_eur,
        ref_date=ref_date,
        config=config,
    )


def _run_portfolio_pipeline(
    *,
    signals: tuple[Signal, ...],
    active_trades: tuple[TradeStateSnapshot, ...],
    ohlcv_bundles: dict[str, OHLCVBundle],
    fx_rate_usd_per_eur: float,
    ref_date: date,
    config: BacktestConfig,
) -> tuple[PendingOrder, ...]:
    """Portfolio 3-step pipeline (build_portfolio_state →
    build_pending_orders → select_orders).

    Active trades are loaded by the caller from
    ``PersistenceStore.get_active_trades`` (lock v1.1 §L3).
    """
    # Build the open_trades tuple expected by build_portfolio_state.
    # Active trades from SQLite are TradeStateSnapshot — we need to
    # reconstruct (TradeContext, TradeState) for each. Pour Phase
    # 4-bis Round 3 scope : if active_trades is empty (typical paper
    # start), passe tuple vide ; sinon AUDIT FOLLOW-UP note —
    # reconstruction TradeContext from TradeStateSnapshot deferred
    # Phase 5 (requires state machine context re-hydration).
    open_trades: tuple[tuple[Any, Any], ...] = ()
    if active_trades:
        logger.bind(
            event="portfolio_pipeline_active_trades_skipped",
            n_active=len(active_trades),
        ).warning(
            "_run_portfolio_pipeline: {} active trades present — "
            "reconstruction deferred Phase 5. Passing empty open_trades.",
            len(active_trades),
        )

    last_close_provider: dict[str, float] = {}
    for ticker, bundle in ohlcv_bundles.items():
        adj = bundle.adjusted
        if not adj.empty and "close" in adj.columns:
            last_close_provider[ticker] = float(adj["close"].iloc[-1])

    portfolio_state = build_portfolio_state(
        open_trades=open_trades,
        last_close_provider=last_close_provider,
        fx_rate_usd_per_eur=fx_rate_usd_per_eur,
        valuation_date=ref_date,
        capital_reference_eur=config.portfolio.initial_capital_eur,
    )

    pending_candidates = build_pending_orders(
        signals=signals,
        portfolio_state=portfolio_state,
        config=config.portfolio,
    )

    selection = select_orders(
        pending=pending_candidates,
        portfolio_state=portfolio_state,
        config=config.portfolio,
    )

    accepted = tuple(acc.pending_order for acc in selection.accepted)
    logger.bind(
        event="portfolio_pipeline_done",
        n_signals=len(signals),
        n_pending=len(pending_candidates),
        n_accepted=len(accepted),
        n_rejected=len(selection.rejected),
    ).info(
        "_run_portfolio_pipeline: {} signals → {} pending → {} accepted "
        "/ {} rejected",
        len(signals), len(pending_candidates), len(accepted),
        len(selection.rejected),
    )
    return accepted


__all__ = [
    "SignalEvalError",
    "production_signal_eval",
]
