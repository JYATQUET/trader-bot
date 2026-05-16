"""Backtest engine — Phase 3b module 11 (orchestrator).

Implements ``run_backtest(config) -> BacktestResult`` per
``docs/backtest_engine_design.md`` v1.0 + ``brief_backtest_runner_v1_0/v1_1``.

Locked decisions (cf. brief v1.1 §L1-L4):

* L1: ``log_level`` Literal["DEBUG", "INFO", "WARNING"] (loguru standard).
* L2: corrections documentaires (swing_lows / regimes — 0 impact runner).
* L3: portfolio_engine pipeline en 3 fonctions séquentielles
  (``build_portfolio_state`` → ``build_pending_orders`` → ``select_orders``).
  Runner produit des :class:`Signal`, délègue la matérialisation
  :class:`PendingOrder`.
* L4: ``update_position_daily/weekly`` = ``exit_engine`` API publique
  exclusivement (state_machine reste interne).

Algorithme principal (design §3.1) — ordre intra-journée non-négociable :

1. **OPEN** : exécution des ``pending_orders`` produits le vendredi
   précédent (lundi typiquement). Cancel sur GAP / NO_DATA / NO_BAR.
2. **DAILY CLOSE** : pour chaque trade ouvert :
   a. ``corporate_actions.evaluate_corporate_actions`` (split / earnings
      / delisting forced).
   b. ``exit_engine.update_position_daily`` (transitions P0 → CLOSED).
3. **WEEKLY CLOSE** (vendredi seulement) :
   a. Trailing weekly via ``exit_engine.update_position_weekly``.
   b. Génération de signaux : pour chaque ticker ``filters A/B/C/D`` +
      ``compute_score`` → :class:`Signal`.
   c. Pipeline ``portfolio_engine`` (3 fonctions) → ``pending_orders``.
   d. Si ``fx_rate is None`` (Q4 FAIL-CLOSED) → tous les pending CANCELLED
      avec reason ``CANCELLED_NO_FX``.

End-of-backtest (DB10) : tout trade encore ouvert au dernier jour produit
un :class:`TradeRecord` avec event ``END_OF_BACKTEST`` au close.
"""

from __future__ import annotations

import hashlib
import json
import time
import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any

import pandas as pd

from trader_bot.backtest.clock import Clock
from trader_bot.backtest.data_feeder import DataFeeder
from trader_bot.backtest.types import (
    BacktestConfig,
    BacktestMetadata,
    BacktestResult,
    Trade,
)
from trader_bot.data.cache import OHLCVCache
from trader_bot.data.calendars import MacroCalendar, MacroFreshnessReport
from trader_bot.data.earnings import EarningsCalendar
from trader_bot.data.universe import Universe, load_universe_yaml
from trader_bot.strategy.config import ExitEngineConfig, StrategyConfig
from trader_bot.strategy.corporate_actions import evaluate_corporate_actions
from trader_bot.strategy.exit_engine import (
    update_position_daily,
    update_position_weekly,
)
from trader_bot.strategy.filters import (
    EarningsLookup,
    evaluate_filter_a,
    evaluate_filter_b,
    evaluate_filter_c,
    evaluate_filter_d,
)
from trader_bot.strategy.levels import compute_trade_levels
from trader_bot.strategy.order_engine import evaluate_pending_order
from trader_bot.strategy.pivot import detect_pivot_horizontal
from trader_bot.strategy.portfolio_engine import (
    build_pending_orders,
    build_portfolio_state,
    select_orders,
)
from trader_bot.strategy.score import compute_score
from trader_bot.strategy.trade_log import build_trade_record
from trader_bot.strategy.types import (
    ExitAction,
    PendingOrder,
    Phase,
    Pivot,
    Regime,
    Signal,
    StateMachineEvent,
    TradeEvent,
    TradeRecord,
)
from trader_bot.utils.logging import configure_logging, logger

# Index tickers used by FILTER A (macro regime). Loaded alongside the
# universe via the DataFeeder. If absent from cache, FILTER A fails-closed
# at evaluation time.
_INDEX_GSPC = "^GSPC"
_INDEX_IXIC = "^IXIC"
_INDEX_VIX = "^VIX"

# Pivot detection defaults — DEC-037 / module 34 v1.1 (Jean-Yves
# explicit charter approval 2026-05-14): pivot parameters are now
# sourced from ``StrategyConfig`` (YAML single source of truth, cf.
# CLAUDE.md « Pas de magic numbers »). The previous hardcoded
# constants (lookback=26 / spread=0.015) were too strict for
# Minervini-style multi-month bases — empirical ADOCIA.PA module 33
# revealed the divergence between in-code defaults and the chartist
# textbook intent. See ``_make_pivot_detector`` below.


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def run_backtest(
    config: BacktestConfig,
    *,
    cache: OHLCVCache | None = None,
    universe: Universe | None = None,
    macro_calendar: MacroCalendar | None = None,
    macro_report: MacroFreshnessReport | None = None,
    earnings_calendar: EarningsCalendar | None = None,
    earnings_lookup: EarningsLookup | None = None,
) -> BacktestResult:
    """Run a full backtest of SHL-US v1.1.

    Pre-conditions (validated by Pydantic on :class:`BacktestConfig`):

    * ``config.start_date <= config.end_date``.
    * ``config.warm_up_years >= 0``.
    * ``config.universe_source`` is a readable YAML.

    Args:
        config: Top-level :class:`BacktestConfig`.
        cache: Optional :class:`OHLCVCache`. If ``None``, defaults to a
            cache rooted at ``./data/cache``.
        universe: Optional pre-loaded :class:`Universe`. If ``None``,
            loaded from ``config.universe_source``.
        macro_calendar / macro_report: Optional pre-built macro objects
            consumed by FILTER D6. ``None`` is tolerated — FILTER D
            fails-OPEN per locked CLAUDE.md policy.
        earnings_calendar: Optional :class:`EarningsCalendar`. Required
            for ``corporate_actions`` earnings forced-exit. If ``None``,
            built empty (no earnings → no forced exit).
        earnings_lookup: Optional callable consumed by FILTER D2.
            ``None`` triggers FAIL-CLOSED (locked Q3).

    Returns:
        Immutable :class:`BacktestResult`.
    """
    started_at = datetime.now(UTC)
    t0 = time.perf_counter()

    configure_logging(level=config.log_level)
    logger.info(
        "run_backtest start: {} → {} (warm_up={} years)",
        config.start_date,
        config.end_date,
        config.warm_up_years,
    )

    # ── 1. Load universe + DataFeeder + Clock ───────────────────────
    if universe is None:
        universe = load_universe_yaml(config.universe_source)
    universe_tickers = tuple(universe.all_tickers)
    feeder_input = (*universe_tickers, _INDEX_GSPC, _INDEX_IXIC, _INDEX_VIX)
    cache = cache or OHLCVCache()
    feeder = DataFeeder(
        universe=feeder_input,
        start_date=config.start_date,
        end_date=config.end_date,
        cache=cache,
    )
    clock = Clock(feeder.trading_dates())

    # ── 2. Prepare effective dates (warm-up cutoff) ─────────────────
    warm_up_cutoff = date(
        config.start_date.year + config.warm_up_years,
        config.start_date.month,
        config.start_date.day,
    )
    effective_dates = tuple(d for d in clock.trading_dates if d >= warm_up_cutoff)
    if not effective_dates:
        msg = (
            f"No trading days after warm-up cutoff {warm_up_cutoff}; "
            f"trading_dates last={clock.trading_dates[-1]}"
        )
        raise RuntimeError(msg)

    # ── 3. Strategy / portfolio config plumbing ─────────────────────
    portfolio_cfg = config.portfolio.model_copy(
        update={"selection_seed": config.selection_seed}
    )
    exit_cfg = config.strategy.exit_engine

    # ── 4. Earnings lookup default (FAIL-CLOSED if None per Q3) ─────
    if earnings_calendar is None:
        earnings_calendar = EarningsCalendar(entries={}, fetched_at=started_at)
    if earnings_lookup is None:
        earnings_lookup = lambda _ticker: None  # noqa: E731

    # ── 5. Main event-driven loop ───────────────────────────────────
    open_trades: list[Trade] = []
    pending_orders: list[PendingOrder] = []
    closed_records: list[TradeRecord] = []
    closed_events: list[TradeEvent] = []

    for current_date in effective_dates:
        # ── Step 1 — OPEN: execute pending orders ───────────────────
        if pending_orders:
            _execute_pending_orders(
                pending_orders,
                current_date,
                feeder,
                open_trades,
                closed_records,
                closed_events,
            )
            pending_orders = []  # reset post-execution (RUN-Q2)

        # ── Step 2 — DAILY CLOSE: update each open trade ────────────
        _evaluate_daily_close(
            current_date,
            open_trades,
            closed_records,
            closed_events,
            feeder,
            earnings_calendar,
            exit_cfg,
            clock,
        )

        # ── Step 3 — WEEKLY CLOSE: trailing + signals (if Friday) ───
        if clock.is_friday(current_date):
            _evaluate_weekly_close(
                current_date,
                open_trades,
                pending_orders,
                feeder,
                config,
                portfolio_cfg,
                exit_cfg,
                macro_calendar,
                macro_report,
                earnings_lookup,
                closed_events,
            )

    # ── 6. End-of-backtest cleanup (DB10) ───────────────────────────
    last_date = effective_dates[-1]
    _finalize_remaining_trades(
        last_date,
        open_trades,
        feeder,
        closed_records,
        closed_events,
    )

    # ── 7. Build metadata + result ──────────────────────────────────
    completed_at = datetime.now(UTC)
    duration_s = time.perf_counter() - t0

    n_executed = sum(
        1 for r in closed_records if r.exit_reason not in _CANCELLED_REASONS
        and r.exit_reason != "END_OF_BACKTEST"
    )
    n_cancelled = sum(1 for r in closed_records if r.exit_reason in _CANCELLED_REASONS)
    n_eob = sum(1 for r in closed_records if r.exit_reason == "END_OF_BACKTEST")

    metadata = BacktestMetadata(
        run_id=str(uuid.uuid4()),
        config_hash=_compute_config_hash(config),
        universe_snapshot_date=config.start_date,
        universe_size=len(universe_tickers),
        start_date=config.start_date,
        end_date=config.end_date,
        started_at=started_at,
        completed_at=completed_at,
        duration_seconds=duration_s,
        n_trades_total=len(closed_records),
        n_trades_executed=n_executed,
        n_trades_cancelled=n_cancelled,
        n_trades_end_of_backtest=n_eob,
    )

    logger.info(
        "run_backtest done: {} records ({} executed, {} cancelled, {} EOB) "
        "in {:.1f}s",
        len(closed_records),
        n_executed,
        n_cancelled,
        n_eob,
        duration_s,
    )

    return BacktestResult(
        records=tuple(closed_records),
        events=tuple(closed_events),
        metadata=metadata,
    )


# ---------------------------------------------------------------------------
# Constants — cancellation taxonomy
# ---------------------------------------------------------------------------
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


# ---------------------------------------------------------------------------
# Step 1 — OPEN: execute pending orders
# ---------------------------------------------------------------------------
def _execute_pending_orders(
    pending: list[PendingOrder],
    today: date,
    feeder: DataFeeder,
    open_trades: list[Trade],
    closed_records: list[TradeRecord],
    closed_events: list[TradeEvent],
) -> None:
    """Try to execute every pending order at today's open."""
    for order in pending:
        bar = feeder.bar_at(order.ticker, today)
        if bar is None:
            # No bar at all → CANCELLED_NO_BAR record (DB-NO-BAR).
            event = StateMachineEvent(
                event_type="ORDER_CANCELLED",
                payload={
                    "ohlcv_date": today,
                    "ticker": order.ticker,
                    "reason": "CANCELLED_NO_BAR",
                },
            )
            result = build_trade_record(
                order=order,
                ctx=None,
                final_state=None,
                events=(event,),
                event_dates=(today,),
                exit_actions=(),
                trade_id=str(uuid.uuid4()),
                cancellation_reason="CANCELLED_NO_BAR",
            )
            closed_records.append(result.record)
            closed_events.extend(result.events)
            continue

        eval_result = evaluate_pending_order(order, bar, today)
        if eval_result.outcome == "CANCELLED":
            record_result = build_trade_record(
                order=order,
                ctx=None,
                final_state=None,
                events=eval_result.events,
                event_dates=(today,) * len(eval_result.events),
                exit_actions=(),
                trade_id=str(uuid.uuid4()),
                cancellation_reason=eval_result.cancellation_reason,
            )
            closed_records.append(record_result.record)
            closed_events.extend(record_result.events)
        else:
            # EXECUTED — open the trade.
            assert eval_result.trade_context is not None
            assert eval_result.initial_state is not None
            trade = Trade(
                ticker=order.ticker,
                ctx=eval_result.trade_context,
                state=eval_result.initial_state,
                events=list(eval_result.events),
                event_dates=[today] * len(eval_result.events),
                last_known_close=bar.close,
            )
            open_trades.append(trade)


# ---------------------------------------------------------------------------
# Step 2 — DAILY CLOSE: update each open trade
# ---------------------------------------------------------------------------
def _evaluate_daily_close(
    today: date,
    open_trades: list[Trade],
    closed_records: list[TradeRecord],
    closed_events: list[TradeEvent],
    feeder: DataFeeder,
    earnings_calendar: EarningsCalendar,
    exit_cfg: ExitEngineConfig,
    clock: Clock,
) -> None:
    """Evaluate each open trade for the day's close.

    Order of operations (D14 sequence):
    1. corporate_actions.evaluate_corporate_actions (split / earnings /
       delisting forced).
    2. exit_engine.update_position_daily (state machine update).
    """
    still_open: list[Trade] = []
    for trade in open_trades:
        bar = feeder.bar_at(trade.ticker, today)
        if bar is None:
            trade.consecutive_no_data_days += 1
        else:
            trade.consecutive_no_data_days = 0
            trade.last_known_close = bar.close

        # 2a. Corporate actions (split / earnings / delisting).
        actions_window = feeder.actions_window(
            trade.ticker, today, today
        )
        ca_result = evaluate_corporate_actions(
            ctx=trade.ctx,
            state=trade.state,
            today=today,
            bar=bar,
            earnings_calendar=earnings_calendar,
            actions_window=actions_window,
            consecutive_no_data_days=trade.consecutive_no_data_days,
            last_known_close=trade.last_known_close or trade.ctx.entry_price,
            last_known_close_date=today,
            clock=clock,
        )
        for ev in ca_result.events:
            trade.events.append(ev)
            trade.event_dates.append(today)

        if ca_result.exit_action is not None:
            # Forced exit (delisted / earnings).
            trade.exit_actions.append((ca_result.exit_action, today))
            trade.state = ca_result.new_state
            _close_trade(trade, today, closed_records, closed_events)
            continue

        # State could have been mutated by CA (split → qty change).
        trade.state = ca_result.new_state

        # 2b. Daily exit engine (only if we have a bar AND not CLOSED).
        #
        # DEC-010 Bucket A #3 fix Round 6 (symétrique DEC-008 Round 4) —
        # `exit_engine.update_position_daily` requires `current_regime`
        # when `state.phase is TRAILING` (cf. exit_engine.py:113-119
        # raise ValueError otherwise). The kwarg is read from the Trade
        # dataclass's `current_regime` field, already populated by the
        # weekly close event scanner (Round 4 chain) — no daily event
        # scanning needed because state_machine.update_position_daily's
        # P4 path consumes regime read-only (no REGIME_CHANGED emission
        # at daily granularity per design EXE-Q7 ordering).
        if bar is None or trade.state.phase is Phase.CLOSED:
            still_open.append(trade)
            continue

        update = update_position_daily(
            trade.state,
            trade.ctx,
            bar,
            exit_cfg,
            current_regime=trade.current_regime,
        )
        for ev in update.events:
            trade.events.append(ev)
            trade.event_dates.append(today)
        trade.state = update.new_state
        if update.exit_action is not None:
            trade.exit_actions.append((update.exit_action, today))

        if trade.state.phase is Phase.CLOSED:
            _close_trade(trade, today, closed_records, closed_events)
        else:
            still_open.append(trade)

    open_trades[:] = still_open


# ---------------------------------------------------------------------------
# Step 3 — WEEKLY CLOSE: trailing + signal generation
# ---------------------------------------------------------------------------
def _evaluate_weekly_close(
    friday: date,
    open_trades: list[Trade],
    pending_orders: list[PendingOrder],
    feeder: DataFeeder,
    config: BacktestConfig,
    portfolio_cfg: Any,
    exit_cfg: ExitEngineConfig,
    macro_calendar: MacroCalendar | None,
    macro_report: MacroFreshnessReport | None,
    earnings_lookup: EarningsLookup,
    closed_events: list[TradeEvent],
) -> None:
    """Trailing weekly + Friday signal generation."""
    # 3a. Trailing weekly update for trades in TRAILING (P4)
    #     + promote OPEN_FREE (P3) → TRAILING (P4) via _enter_trailing
    #     (EXE-Q10 transition). update_position_weekly dispatches the
    #     two cases internally; the runner just routes both phases to it.
    #
    # DEC-008 Bucket A #1 fix Round 4 — propagate `current_regime` to
    # `exit_engine.update_position_weekly` (it raises ValueError when
    # state.phase is TRAILING and current_regime is None,
    # cf. exit_engine.py:182-188). The kwarg is read from the Trade
    # dataclass's `current_regime` field (populated below from the
    # REGIME_ENTERED / REGIME_CHANGED events emitted by exit_engine
    # itself, cohérent trade_log._derive_regime_info convention).
    #
    # DEC-009 Bucket A #2 fix Round 5 — without OPEN_FREE in the guard
    # set, the P3 → P4 transition was dead code and the entire TRAILING
    # phase unreachable in production (cohérent pattern interne
    # exit_engine.py:537 qui utilise déjà {OPEN_FREE, TRAILING}).
    for trade in open_trades:
        if trade.state.phase not in {Phase.OPEN_FREE, Phase.TRAILING}:
            continue
        weekly = feeder.weekly_history(trade.ticker, friday)
        if weekly is None or weekly.empty:
            continue
        update = update_position_weekly(
            trade.state,
            trade.ctx,
            weekly,
            exit_cfg,
            current_regime=trade.current_regime,
        )
        for ev in update.events:
            trade.events.append(ev)
            trade.event_dates.append(friday)
            # DEC-008: propagate regime updates to the trade tracker so
            # the next Friday close has the correct `current_regime`.
            # Conventions cohérent with trade_log._derive_regime_info
            # (audit N+3 DEC-002): REGIME_ENTERED carries payload["regime"],
            # REGIME_CHANGED carries payload["to"].
            if ev.event_type == "REGIME_ENTERED":
                trade.current_regime = Regime(ev.payload["regime"])
            elif ev.event_type == "REGIME_CHANGED":
                trade.current_regime = Regime(ev.payload["to"])
        trade.state = update.new_state

    # 3b. FX rate fetch (Q4 FAIL-CLOSED).
    fx_rate = feeder.fx_rate(friday)
    if fx_rate is None:
        # FAIL-CLOSED — emit empty pending orders. Existing pending stay
        # cleared (no new ones added).
        logger.warning(
            "weekly_close {}: FX rate unavailable, no pending orders "
            "generated (Q4 FAIL-CLOSED)",
            friday,
        )
        return

    # 3c. Generate signals for every ticker in the universe.
    signals = _generate_signals(
        friday,
        feeder,
        config,
        macro_calendar,
        macro_report,
        earnings_lookup,
    )
    if not signals:
        return

    # 3d. Portfolio engine pipeline (3 functions, L3 lock).
    last_close_provider: dict[str, float] = {}
    valid_open_trades: list[tuple[Any, Any]] = []
    for trade in open_trades:
        bar = feeder.bar_at(trade.ticker, friday)
        if bar is not None:
            last_close_provider[trade.ticker] = bar.close
            valid_open_trades.append((trade.ctx, trade.state))
        elif trade.last_known_close is not None:
            last_close_provider[trade.ticker] = trade.last_known_close
            valid_open_trades.append((trade.ctx, trade.state))

    portfolio_state = build_portfolio_state(
        open_trades=tuple(valid_open_trades),
        last_close_provider=last_close_provider,
        fx_rate_usd_per_eur=fx_rate,
        valuation_date=friday,
        capital_reference_eur=portfolio_cfg.initial_capital_eur,
    )

    pending_candidates = build_pending_orders(
        signals=tuple(signals),
        portfolio_state=portfolio_state,
        config=portfolio_cfg,
    )

    selection = select_orders(
        pending=pending_candidates,
        portfolio_state=portfolio_state,
        config=portfolio_cfg,
    )

    pending_orders.extend(acc.pending_order for acc in selection.accepted)

    # Selection events flow into the global stream (each accepted /
    # rejected order generates one ORDER_ACCEPTED / ORDER_REJECTED event).
    for ev in selection.events:
        # Wrap into TradeEvent via a synthetic trade_id since these
        # events live in selection space (no trade exists yet for
        # rejected orders, accepted orders are still pending).
        trade_event = TradeEvent(
            event_id=str(uuid.uuid4()),
            trade_id="",  # not yet assigned (assigned at execution)
            ticker=ev.payload.get("ticker", ""),
            timestamp=friday,
            event_type=ev.event_type,
            payload=ev.payload,
        )
        closed_events.append(trade_event)


def _generate_signals(
    friday: date,
    feeder: DataFeeder,
    config: BacktestConfig,
    macro_calendar: MacroCalendar | None,
    macro_report: MacroFreshnessReport | None,
    earnings_lookup: EarningsLookup,
) -> list[Signal]:
    """Run filters A/B/C/D + score for every universe ticker.

    Returns the list of :class:`Signal` for tickers that passed all
    four filters. Filter A is computed once (macro), filters B/C/D +
    score are computed per ticker.
    """
    signals: list[Signal] = []
    ts_friday = pd.Timestamp(friday)

    # FILTER A — macro regime (computed once).
    sp500_w = feeder.weekly_history(_INDEX_GSPC, friday)
    nasdaq_w = feeder.weekly_history(_INDEX_IXIC, friday)
    vix_d_df = _build_vix_daily_frame(feeder, friday)

    if sp500_w is None or nasdaq_w is None or vix_d_df is None:
        # FILTER A degrades to fail-closed (no macro data).
        logger.warning(
            "weekly_close {}: macro data missing (gspc={}, ixic={}, vix={})",
            friday,
            sp500_w is not None,
            nasdaq_w is not None,
            vix_d_df is not None,
        )
        return signals

    if macro_report is None:
        # Build a placeholder FRESH report (FAIL-OPEN per CLAUDE.md
        # BACKTEST mode policy).
        macro_report = MacroFreshnessReport(
            status="FRESH",
            days_until_empty=365,
            latest_event=date(2099, 12, 31),
            expires_at_imminent=False,
            expires_at=date(2099, 12, 31),
            message="placeholder fresh report (BACKTEST default)",
        )

    filter_a = evaluate_filter_a(
        sp500_weekly=sp500_w,
        nasdaq_weekly=nasdaq_w,
        vix_daily=vix_d_df,
        macro_report=macro_report,
        config=config.strategy,
        ref_date=ts_friday,
        a3_pivot_detector=_make_pivot_detector("bearish", config.strategy),
    )
    if not filter_a.passed:
        return signals

    # Per-ticker filters B / C / D + score.
    detector_bullish = _make_pivot_detector("bullish", config.strategy)
    for ticker in feeder.effective_universe:
        if ticker in (_INDEX_GSPC, _INDEX_IXIC, _INDEX_VIX):
            continue
        signal = _evaluate_ticker_friday(
            ticker,
            friday,
            ts_friday,
            feeder,
            config,
            detector_bullish,
            macro_calendar,
            macro_report,
            earnings_lookup,
        )
        if signal is not None:
            signals.append(signal)
    return signals


def _evaluate_ticker_friday(
    ticker: str,
    friday: date,
    ts_friday: pd.Timestamp,
    feeder: DataFeeder,
    config: BacktestConfig,
    detector_bullish: Callable[[pd.DataFrame], Pivot | None],
    macro_calendar: MacroCalendar | None,
    macro_report: MacroFreshnessReport,
    earnings_lookup: EarningsLookup,
) -> Signal | None:
    """Run filters B + C + D + score for one ticker. Returns a signal
    or ``None`` (any filter rejecting short-circuits)."""
    weekly = feeder.weekly_history(ticker, friday)
    if weekly is None or weekly.empty:
        return None

    daily_bar = feeder.bar_at(ticker, friday)
    if daily_bar is None:
        return None

    daily = _build_daily_frame_for(feeder, ticker, friday)
    if daily is None or len(daily) < 21:
        return None

    # FILTER B
    filter_b = evaluate_filter_b(
        weekly=weekly,
        daily=daily,
        config=config.strategy,
        ref_date=ts_friday,
        pivot_detector=detector_bullish,
    )
    if not filter_b.passed:
        return None

    pivot = detector_bullish(weekly)
    if pivot is None:
        return None

    # FILTER C — daily breakout candle
    try:
        filter_c = evaluate_filter_c(
            daily=daily,
            pivot=pivot,
            config=config.strategy,
            breakout_date=ts_friday,
        )
    except ValueError:
        return None
    if not filter_c.passed:
        return None

    # Compute trade levels (entry, stop, R, targets).
    try:
        levels = compute_trade_levels(
            daily=daily,
            pivot=pivot,
            config=config.strategy,
            breakout_date=ts_friday,
        )
    except ValueError:
        return None

    # FILTER D — exclusions. Compute entry/stop pct above/below close
    # from TradeLevels (which exposes entry_ref/stop_loss in price space).
    if levels.close > 0:
        entry_pct_above_close = (levels.entry_ref - levels.close) / levels.close
        stop_pct_below_close = (levels.close - levels.stop_loss) / levels.close
    else:
        entry_pct_above_close = None
        stop_pct_below_close = None
    filter_d = evaluate_filter_d(
        daily=daily,
        weekly=weekly,
        ticker=ticker,
        config=config.strategy,
        breakout_date=ts_friday,
        macro_calendar=macro_calendar,
        macro_report=macro_report,
        earnings_lookup=earnings_lookup,
        entry_pct_above_close=entry_pct_above_close,
        stop_pct_below_close=stop_pct_below_close,
    )
    if not filter_d.passed:
        return None

    # Score
    score = compute_score(
        weekly=weekly,
        daily=daily,
        pivot=pivot,
        levels=levels,
        config=config.strategy,
        breakout_date=ts_friday,
    )

    return Signal(
        ticker=ticker,
        signal_date=friday,
        breakout_date=friday,
        pivot=pivot.value,
        stop_initial=levels.stop_loss,
        entry_max=levels.entry_max,
        score=score.composite,
    )


# ---------------------------------------------------------------------------
# End-of-backtest cleanup (DB10)
# ---------------------------------------------------------------------------
def _finalize_remaining_trades(
    last_date: date,
    open_trades: list[Trade],
    feeder: DataFeeder,
    closed_records: list[TradeRecord],
    closed_events: list[TradeEvent],
) -> None:
    """Close every still-open trade with an END_OF_BACKTEST exit (DB10)."""
    for trade in open_trades:
        bar = feeder.bar_at(trade.ticker, last_date)
        exit_price = bar.close if bar is not None else trade.last_known_close
        if exit_price is None:
            exit_price = trade.ctx.entry_price  # ultimate fallback
        eob_event = StateMachineEvent(
            event_type="END_OF_BACKTEST",
            payload={
                "ohlcv_date": last_date,
                "ticker": trade.ticker,
                "exit_price": exit_price,
                "qty_exited": trade.state.qty,
            },
        )
        trade.events.append(eob_event)
        trade.event_dates.append(last_date)
        trade.exit_actions.append(
            (
                ExitAction(
                    qty=trade.state.qty,
                    execution_price=exit_price,
                    reason="END_OF_BACKTEST",
                ),
                last_date,
            )
        )
        _close_trade(trade, last_date, closed_records, closed_events)
    open_trades.clear()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _close_trade(
    trade: Trade,
    today: date,  # noqa: ARG001 — kept for symmetry / future tracing
    closed_records: list[TradeRecord],
    closed_events: list[TradeEvent],
) -> None:
    """Materialise a :class:`TradeRecord` from a :class:`Trade`."""
    # Build a synthetic PendingOrder skeleton from the trade context
    # (the live ``Trade`` does not retain the original PendingOrder).
    order = PendingOrder(
        ticker=trade.ticker,
        signal_date=trade.ctx.entry_date,
        breakout_date=trade.ctx.entry_date,
        pivot=trade.ctx.entry_price,
        stop_initial=trade.ctx.stop_initial,
        entry_max=trade.ctx.entry_price,
        score=0.0,
        risk_budget_eur=0.0,
        fx_rate_usd_per_eur=1.0,
    )
    result = build_trade_record(
        order=order,
        ctx=trade.ctx,
        final_state=trade.state,
        events=tuple(trade.events),
        event_dates=tuple(trade.event_dates),
        exit_actions=tuple(trade.exit_actions),
        trade_id=str(uuid.uuid4()),
    )
    closed_records.append(result.record)
    closed_events.extend(result.events)


def _make_pivot_detector(
    side: str, strategy: StrategyConfig,
) -> Callable[[pd.DataFrame], Pivot | None]:
    """Build a pivot detector with YAML-sourced B3/A3 parameters.

    Per DEC-037 module 34 v1.1, parameters come from
    ``StrategyConfig`` — eliminates the historical hardcoded
    constants divergence between callers (runner / audit / etc.).
    """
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


def _build_daily_frame_for(
    feeder: DataFeeder, ticker: str, as_of: date
) -> pd.DataFrame | None:
    """Reconstruct a daily OHLCV frame up to ``as_of`` from DataFeeder.

    DataFeeder caches bundles internally; here we expose the slice
    needed by FILTER C / compute_trade_levels (last ~30 daily bars).
    """
    df = feeder._daily_bundles.get(ticker)
    if df is None or df.empty:
        return None
    sliced = df.loc[: pd.Timestamp(as_of)]
    return sliced if not sliced.empty else None


def _build_vix_daily_frame(
    feeder: DataFeeder, as_of: date
) -> pd.DataFrame | None:
    """Reconstruct VIX daily OHLCV up to ``as_of``."""
    return _build_daily_frame_for(feeder, _INDEX_VIX, as_of)


def _compute_config_hash(config: BacktestConfig) -> str:
    """SHA256 of a deterministic JSON representation of the config."""
    payload = {
        "start_date": config.start_date.isoformat(),
        "end_date": config.end_date.isoformat(),
        "warm_up_years": config.warm_up_years,
        "universe_source": str(config.universe_source),
        "selection_seed": config.selection_seed,
        "strategy_id": config.strategy.strategy_id,
        "portfolio_initial_capital_eur": config.portfolio.initial_capital_eur,
        "portfolio_max_positions": config.portfolio.max_positions,
        "portfolio_risk_per_trade_pct": config.portfolio.risk_per_trade_pct,
        "portfolio_max_exposure_pct": config.portfolio.max_exposure_pct,
        "log_level": config.log_level,
    }
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(blob).hexdigest()


__all__ = ["run_backtest"]
