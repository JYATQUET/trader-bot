"""Shared strategy dataclasses.

The :class:`Pivot` defined here is the **stub interface** documented in
``docs/pivot_detection_design.md`` v2. The real detection logic
(``strategy/pivot.py``) is intentionally NOT created yet — locked
decision Q2: no code on that file until the owner validates design v2.

Tests inject a mock ``PivotDetector`` callable in place of the real
``detect_pivot_horizontal`` function for now.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum
from typing import Any, Literal, Protocol, runtime_checkable

import pandas as pd

# Forward reference notes:
# * ``StateMachineEventType`` / ``ExitActionReason`` literals are kept
#   close to their dataclasses below so the surface stays grouped.

PivotSide = Literal["bullish", "bearish"]
PivotTouchStatus = Literal["confirmed", "tentative_right_edge"]


@dataclass(frozen=True, slots=True)
class Pivot:
    """A horizontal pivot detected on weekly OHLCV.

    Per ``docs/pivot_detection_design.md`` v5.

    Attributes:
        value: Median of the post-collapse member highs (the level).
        touches: Tuple of ``(date, high)`` pairs — the post-collapse
            touches that define the level. Aligned with
            ``touch_statuses`` (same order, same length).
        spread_pct: ``(max_high - min_high) / value`` over the
            post-collapse touches; bounded above by
            ``max_spread_pct`` from the strategy config.
        weeks_since_last_touch: Difference (in weeks) between the
            window's last index and the most recent touch date.
        swing_order_k_used: ``k`` parameter passed to the swing
            detector that produced this pivot. Default ``2`` per v2.
        cluster_size_pre_collapse: Number of swing highs that landed
            in the cluster before ``collapse_close_in_time`` deduped
            time-clustered touches. Useful for backtest segmentation.
        side: ``"bullish"`` (resistance / pivot_high) or ``"bearish"``
            (support / pivot_low).
        touch_statuses: Tuple aligned with ``touches`` (same length /
            same order). Each entry is one of:

            * ``"confirmed"`` — swing detected with ``k`` full right
              neighbours strictly lower (bullish) / higher (bearish).
            * ``"tentative_right_edge"`` — swing at the right edge of
              the lookback window, where fewer than ``k`` right
              neighbours are observable; the left side is still
              strictly required. Locked design v5 §1.

            Per the v5 contract, **at least one ``"confirmed"`` status
            must be present** per pivot (no 100 %-prospective
            pivots). When omitted (default ``()``) callers must treat
            all touches as ``"confirmed"`` — this is the safe default
            for tests that mock a Pivot manually.
    """

    value: float
    touches: tuple[tuple[date, float], ...]
    spread_pct: float
    weeks_since_last_touch: int
    swing_order_k_used: int
    cluster_size_pre_collapse: int
    side: PivotSide = "bullish"
    touch_statuses: tuple[PivotTouchStatus, ...] = ()


# Type alias for the (yet to be implemented) detector function.
# Phase 2 callers depend ONLY on this signature, not on the
# implementation in ``strategy/pivot.py``.
PivotDetector = Callable[[pd.DataFrame], "Pivot | None"]


# ---------------------------------------------------------------------------
# Filter results
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class FilterResult:
    """Generic filter outcome.

    Attributes:
        name: The filter's identifier (``"FILTER_A"`` etc.).
        passed: True if every sub-criterion passed (AND combine).
        sub_results: Per-criterion outcome (``"a1": True, "a2": False``).
        details: Free-form diagnostics for the backtest report and
            audit logs. Should NOT be used for control flow — only
            ``passed`` and ``sub_results`` are part of the contract.
    """

    name: str
    passed: bool
    sub_results: dict[str, bool] = field(default_factory=dict)
    details: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class FilterAResult(FilterResult):
    """FILTER A — macro regime — outcome.

    On failure, the agent must transition to STANDBY (no new entries,
    manage existing positions).
    """


@dataclass(frozen=True, slots=True)
class FilterBResult(FilterResult):
    """FILTER B — Miss Monde pattern — outcome.

    Includes the detected :class:`Pivot` (if any) under
    ``details["pivot"]`` for downstream FILTER C / level computation.
    """


@dataclass(frozen=True, slots=True)
class FilterCResult(FilterResult):
    """FILTER C — daily breakout candle validation."""


@dataclass(frozen=True, slots=True)
class FilterDResult(FilterResult):
    """FILTER D — exclusions / hard rejects."""


# ---------------------------------------------------------------------------
# Breakout candle
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class BreakoutCandle:
    """Snapshot of the daily bar evaluated by FILTER C.

    Phase 2 callers pass the ticker's daily DataFrame and an index;
    the filter constructs a :class:`BreakoutCandle` internally to keep
    the breakout-bar arithmetic readable. Exposed as a dataclass so
    tests and the future ``strategy.levels`` module can consume it.
    """

    date: date
    open: float
    high: float
    low: float
    close: float
    volume: float
    body: float
    total_range: float
    mean_body_20d: float
    vol_ma_20d: float


# ---------------------------------------------------------------------------
# Validated swing low (Phase 3b — consumed by exit_engine in P4 STAIRS/CLIMAX)
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class SwingLow:
    """A swing low validated at a given Friday close.

    Per ``docs/q5_weekly_stairs_design.md`` §5 + ``docs/brief_swing_lows.md``
    (locked Q5.10). Used by ``exit_engine`` (module 5/14) as the
    reference for the mental stop in P4 STAIRS and P4 CLIMAX. Validation
    is a pure function of the weekly OHLCV up to and including the
    validating Friday — see :func:`trader_bot.strategy.swing_lows.find_validated_swing_low`.

    Attributes:
        bar_date: Timestamp of the candidate trough bar (``t_star``,
            a Friday by construction).
        low: Adjusted low at ``bar_date`` (Q7 lock — adjusted prices).
        validated_at: Friday on which the trough was validated. Always
            equal to the ``as_of`` argument used to compute it.
    """

    bar_date: pd.Timestamp
    low: float
    validated_at: pd.Timestamp


# ---------------------------------------------------------------------------
# P4 regimes (Phase 3b — consumed by exit_engine)
# ---------------------------------------------------------------------------
class Regime(StrEnum):
    """The three P4 regimes recognised by the exit engine.

    Per ``docs/q5_weekly_stairs_design.md`` v1.2 §6.1 / §6.2 +
    ``docs/brief_regimes_v1.2.md``. Detected at every Friday close
    during a P4 trade by :func:`trader_bot.strategy.regimes.detect_regime`
    and consumed by ``exit_engine`` (module 5/14) to drive the trailing
    stop logic. Detection at point-in-time only — transition handling
    (sticky / non-sticky per Q5.13) is the call site's responsibility.

    Members:
        STAIRS: The default trailing regime — ladder-of-validated-lows
            mental stop.
        CLIMAX: Multi-week amplitude is large but no single week is
            climatic — stop on last validated low.
        HYPER_CLIMAX: Either a 3-week amplitude > 4.5 R, or a single
            climax bar (range > 3 R) preceded by a 2-week directional
            gain > 4.5 R (Q5.14 v2 lock). Tightest stop placement.
    """

    STAIRS = "STAIRS"
    CLIMAX = "CLIMAX"
    HYPER_CLIMAX = "HYPER_CLIMAX"


@dataclass(frozen=True, slots=True)
class RegimeThresholds:
    """Numeric thresholds consumed by :func:`detect_regime`.

    Per ``docs/brief_regimes_v1.2.md`` §3.2 (REG-Q3 lock). Mandatory
    parameter — no defaults on the dataclass itself; the YAML-backed
    Pydantic ``ExitEngineConfig`` carries the locked default values
    (``hyper_climax_amp_3w=4.5``, ``hyper_climax_bar_threshold_r=3.0``,
    ``hyper_climax_gain_2w=4.5``, ``climax_amp_4w=3.5``). The exit
    engine constructs a :class:`RegimeThresholds` from the loaded
    config at call time (out of scope of the regimes module — see
    brief §9).

    Attributes:
        hyper_climax_amp_3w: HYPER branch 1 — max-min amplitude over
            the last 3 weekly bars (in R-units). Strict ``>`` per
            REG-Q1.
        hyper_climax_bar_threshold_r: HYPER branch 2 first conjunct —
            range of the last bar T (in R-units).
        hyper_climax_gain_2w: HYPER branch 2 second conjunct —
            directional close-to-close gain over the 2 weeks
            preceding T (closes T-3 → T-1, **not** including T).
            Q5.14 v2 lock — earlier specs erroneously used an
            amp_R-based metric, which is monotone in N and therefore
            subsumed by branch 1.
        climax_amp_4w: CLIMAX threshold — max-min amplitude over the
            last 4 weekly bars (in R-units).
    """

    hyper_climax_amp_3w: float
    hyper_climax_bar_threshold_r: float
    hyper_climax_gain_2w: float
    climax_amp_4w: float


# ---------------------------------------------------------------------------
# State machine — Phase 3b module 4 (P0-P3 + reusable helpers for exit_engine)
# ---------------------------------------------------------------------------
class Phase(StrEnum):
    """Trade lifecycle phases per ``q5_weekly_stairs_design.md`` §3.

    Phase boundaries:

    * ``OPEN_RISK`` (P0): full position, mental stop at ``stop_initial``,
      no physical stop. Exit risk = 1 R.
    * ``OPEN_HALF_BE`` (P1): half position, mental BE stop, no physical.
      Worst-case = breakeven on the runner.
    * ``OPEN_HALF_BE_PHYSICAL`` (P2): half position, physical stop set
      below BE (after BE traversal placed it from ``low - 0.25R``).
    * ``OPEN_FREE`` (P3): half position, physical stop at BE
      (``entry_price``). Locked profit ≥ 0.
    * ``TRAILING`` (P4): handled by ``exit_engine`` (module 5/14) —
      ``state_machine.update_position_daily`` raises NotImplementedError.
    * ``CLOSED``: terminal.
    """

    OPEN_RISK = "OPEN_RISK"
    OPEN_HALF_BE = "OPEN_HALF_BE"
    OPEN_HALF_BE_PHYSICAL = "OPEN_HALF_BE_PHYSICAL"
    OPEN_FREE = "OPEN_FREE"
    TRAILING = "TRAILING"
    CLOSED = "CLOSED"


@dataclass(frozen=True, slots=True)
class TradeContext:
    """Inputs frozen at trade entry (PENDING → OPEN_RISK execution).

    Per ``q5_weekly_stairs_design.md`` v1.2 §2.1. INV-1: every field is
    fixed for the trade's lifetime — never recomputed by any state
    machine or exit engine function. The dataclass is frozen so the
    invariant is enforced at runtime.

    Naming note: the design source uses uppercase mathematical notation
    (``R_initial``, ``R1``, ``R2``); this dataclass uses lowercase
    Python convention (``r_initial``, ``target_r1``, ``target_r2``)
    consistent with Phase 2 ``TradeLevels`` and project ruff config.

    Attributes:
        ticker: Symbol (e.g. ``"AAPL"``).
        entry_date: Date of execution at PENDING → OPEN_RISK.
        entry_price: Actual execution price (post-gap if any).
        stop_initial: Initial stop loss level, USD. Comes from
            ``levels.compute_trade_levels``.
        r_initial: ``entry_price - stop_initial``, USD. The trade's
            risk unit; every subsequent ``* R`` reference uses this.
        qty_initial: Initial share count from ``compute_share_count``.
        target_r1: ``entry_price + 1 * r_initial`` (sell 50 %, mental BE).
        target_r2: ``entry_price + 2 * r_initial`` (move stop to BE).
    """

    ticker: str
    entry_date: date
    entry_price: float
    stop_initial: float
    r_initial: float
    qty_initial: int
    target_r1: float
    target_r2: float


@dataclass(frozen=True, slots=True)
class DailyBar:
    """Generic single-day OHLCV bar consumed by the state machine.

    Distinct from :class:`BreakoutCandle` (Phase 2) which carries
    additional FILTER C diagnostics. Kept frozen so callers can
    confidently pass the same bar to multiple helpers.
    """

    date: date
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass(frozen=True, slots=True)
class TradeState:
    """Mutable-by-replacement state of a single trade.

    Per SM-Q2 lock: frozen + slots; mutations happen via
    :func:`dataclasses.replace`. Each ``update_position_daily`` call
    returns a *new* ``TradeState``; the caller decides whether to
    persist it.

    Attributes:
        phase: Current :class:`Phase`.
        qty: Currently held share count (≥ 0). 0 only in ``CLOSED``.
        mental_stop: Mental stop level (USD), or ``None`` if not used
            in the current phase. ``stop_initial`` in P0,
            ``entry_price`` in P1, ``None`` in P2/P3 (physical stop
            takes over).
        physical_stop: Physical stop level (USD), or ``None`` if not
            placed. ``None`` in P0 (until traversal) and P1, set in
            P2 (below BE) and P3 (= BE).
    """

    phase: Phase
    qty: int
    mental_stop: float | None
    physical_stop: float | None


# Event taxonomy (SM-Q8 + EXE Q5 module 5 extension). Strings only —
# module stays pure-Python types. The TradeEvent serialisation (uuid,
# timestamp, ticker, payload) lives in trade_log.py (module 8/14).
StateMachineEventType = Literal[
    # Module 4 (state_machine) — P0-P3 transitions
    "R1_HIT",
    "BE_TRAVERSED",
    "R2_HIT",
    "STOP_PHYSICAL_PLACED",
    "STOP_PHYSICAL_UPDATED",
    "EXIT_STOP_PHYSICAL",
    # Module 5 (exit_engine) — P4 regime + dormant
    "REGIME_ENTERED",       # First P3 → P4 transition.
    "REGIME_CHANGED",       # P4 regime switch (e.g. STAIRS → CLIMAX).
    "MENTAL_STOP_UPDATED",  # Friday-close mental_stop change in STAIRS / CLIMAX.
    "EXIT_DORMANT",         # Dormant Q5.12 exit triggered.
    # Module 6 (order_engine) — PENDING → OPEN_RISK | CANCELLED
    "ORDER_EXECUTED",        # PendingOrder filled at next-day open (rule 1/1).
    "ORDER_CANCELLED",       # PendingOrder cancelled (5 reasons — see CancellationReason).
    # Module 7 (corporate_actions) — splits, earnings, delisting, dividends
    "SPLIT_APPLIED",         # state.qty mutated post-split (DEC-B, ctx untouched).
    "FORCED_EXIT_EARNINGS",  # Eve-of-earnings forced exit (P0/P1, CA-Q9).
    "FORCED_EXIT_DELISTED",  # 5+ consecutive trading days no data (CA-Q12).
    "DIVIDEND_RECORDED",     # Dividend ex-date trace (no mutation).
    # Module 8 (trade_log) — synthetic end-of-backtest closure (TL-S4)
    "END_OF_BACKTEST",       # Runner emits at the last day for trades still open.
    # Module 9 (portfolio_engine) — Friday selection lifecycle (POR-Q8 / R2-7)
    "ORDER_ACCEPTED",        # PendingOrder selected for Monday execution.
    "ORDER_REJECTED",        # PendingOrder rejected by hard limits (3 reasons).
]


@dataclass(frozen=True, slots=True)
class StateMachineEvent:
    """A typed event emitted by the state machine.

    The ``payload`` dict carries free-form context (``ohlcv_date``,
    ``proposed``, ``previous_stop``, etc.) — schema is loose because
    each event type has its own natural fields. The event consumer
    (``trade_log``) is responsible for richer serialisation.
    """

    event_type: StateMachineEventType
    payload: dict[str, Any]


ExitActionReason = Literal[
    "STOP_PHYSICAL",
    "GAP_DOWN",
    "GAP_UP",
    "TARGET",
    "DORMANT",  # Module 5 (exit_engine) — Q5.12 dormant exit.
    # Module 7 (corporate_actions)
    "FORCED_EARNINGS",  # Eve-of-earnings exit (P0/P1, CA-Q6, CA-Q9).
    "FORCED_DELISTED",  # No-data ≥ 5 trading days (CA-Q12, all phases).
    # Module 8 (trade_log) — synthetic end-of-backtest closure (TL-S4 symmetry)
    "END_OF_BACKTEST",
]


@dataclass(frozen=True, slots=True)
class ExitAction:
    """A reduction or full exit of the position triggered by the state
    machine. The execution arithmetic is left to the call site
    (``backtest.runner`` or ``exit_engine``); ``state_machine`` only
    declares *what* happened.

    Attributes:
        qty: Share count being exited (always > 0 when present).
        execution_price: Simulated fill price (close, open, or
            stop level depending on ``reason``).
        reason: Categorical cause.
    """

    qty: int
    execution_price: float
    reason: ExitActionReason


@dataclass(frozen=True, slots=True)
class UpdateResult:
    """Return type for the daily-update API (SM-Q3).

    Bundles the (possibly transitioned) new state, the events emitted,
    and any exit action triggered. ``exit_action`` is ``None`` when
    the bar produced no exit (most cases — phase logic without R-target
    or stop touch).
    """

    new_state: TradeState
    events: list[StateMachineEvent]
    exit_action: ExitAction | None


# ---------------------------------------------------------------------------
# Order engine — Phase 3b module 6 (PENDING → OPEN_RISK | CANCELLED)
# ---------------------------------------------------------------------------
OrderOutcome = Literal["EXECUTED", "CANCELLED"]
"""Discriminant for :class:`OrderEvaluationResult` (ORD-Q6)."""


CancellationReason = Literal[
    "CANCELLED_GAP",
    "CANCELLED_INVALID_ENTRY_MAX",
    "CANCELLED_NO_DATA",
    "CANCELLED_INVALID_R",
    "CANCELLED_QTY_ZERO",
]
"""Five-reason taxonomy for PENDING → CANCELLED transitions (ORD-Q7)."""


@dataclass(frozen=True, slots=True)
class PendingOrder:
    """A Friday-close-frozen signal awaiting execution at the next open.

    Per ``docs/brief_order_engine.md`` §3.1 (ORD-Q3 lock). All fields
    are immutable inputs to ``order_engine.evaluate_pending_order``;
    nothing here is recomputed downstream (INV-1 echo). The portfolio
    layer (Phase 4 module 9) is responsible for setting ``risk_budget_eur``
    and freezing ``fx_rate_usd_per_eur`` at the Friday close.

    Invariants enforced upstream (not re-checked here):

    * ``stop_initial < pivot`` (else the signal would not have existed).
    * ``risk_budget_eur > 0``.
    * ``fx_rate_usd_per_eur > 0``.
    * ``entry_max`` MAY be ``float('nan')`` (cases LEV.5 / LEV.6) —
      ``order_engine`` handles that path explicitly.

    Attributes:
        ticker: Symbol (e.g. ``"AAPL"``).
        signal_date: Friday on which the signal was emitted.
        breakout_date: Date of the FILTER C breakout candle. May differ
            from ``signal_date`` (kept for downstream attribution).
        pivot: The cassure level (informational post-execution; not
            consumed by order_engine arithmetic).
        stop_initial: Stop level frozen at Friday close (no shift —
            ORD-Q4 lock).
        entry_max: Rule-1/1 ceiling. May be NaN (LEV.5 / LEV.6).
        score: Strategy score at signal time (transported for
            ``TradeRecord.score_at_signal`` later — INV-1 echo).
        risk_budget_eur: Euro budget allocated to the trade by the
            portfolio engine (B3.5).
        fx_rate_usd_per_eur: USD-per-EUR rate frozen at Friday close
            (Q4 lock — no fallback in execution).
    """

    ticker: str
    signal_date: date
    breakout_date: date
    pivot: float
    stop_initial: float
    entry_max: float
    score: float
    risk_budget_eur: float
    fx_rate_usd_per_eur: float


@dataclass(frozen=True, slots=True)
class OrderEvaluationResult:
    """Sum-type result of a single ``evaluate_pending_order`` call.

    Per ``docs/brief_order_engine.md`` §3.2 (ORD-Q6 lock). Single
    dataclass instead of a Union for ergonomic downstream consumption
    (``trade_log`` module 8 serialises both outcomes uniformly).

    Structural invariants:

    * ``outcome == "EXECUTED"`` ⇒ ``trade_context is not None`` and
      ``initial_state is not None`` and ``cancellation_reason is None``
      and ``cancellation_date is None``.
    * ``outcome == "CANCELLED"`` ⇒ ``cancellation_reason is not None``
      and ``cancellation_date is not None`` and ``trade_context is None``
      and ``initial_state is None``.

    The ``order`` field is always populated (immutability echo for
    traceability — ``result.order is order_input``).

    Attributes:
        outcome: ``"EXECUTED"`` or ``"CANCELLED"``.
        order: The input ``PendingOrder`` (always present).
        events: Tuple of one ``StateMachineEvent`` (``ORDER_EXECUTED``
            or ``ORDER_CANCELLED``). Tuple, not list — frozen-with-slots
            dataclass discipline.
        trade_context: Frozen :class:`TradeContext` (EXECUTED only).
        initial_state: Output of ``create_initial_state(ctx)`` (EXECUTED
            only).
        cancellation_reason: One of :data:`CancellationReason` (CANCELLED
            only).
        cancellation_date: ``today`` of the evaluation (CANCELLED only).
    """

    outcome: OrderOutcome
    order: PendingOrder
    events: tuple[StateMachineEvent, ...]
    trade_context: TradeContext | None
    initial_state: TradeState | None
    cancellation_reason: CancellationReason | None
    cancellation_date: date | None


# ---------------------------------------------------------------------------
# Corporate actions — Phase 3b module 7
# ---------------------------------------------------------------------------
@runtime_checkable
class Clock(Protocol):
    """Trading-day calendar interface.

    Concrete implementation lives in ``backtest/clock.py`` (Phase 3b
    module 10). Tests provide an extended stub
    (``make_clock(holidays)`` fixture in
    ``tests/strategy/test_corporate_actions.py``).

    Locked decisions:
    * CA-Q17 (module 7 brief Round 3): minimal interface for
      ``corporate_actions``.
    * R2-1 (module 10 brief Round 2): additive extension with
      ``is_friday`` and ``is_trading_day`` for the runner module 11.
    * B-1 (module 10 brief v1.1): ``@runtime_checkable`` decorator
      added so callers can ``isinstance(obj, Clock)``-test concrete
      implementations.
    """

    def previous_trading_day(self, day: date) -> date: ...
    def next_trading_day(self, day: date) -> date: ...
    def is_friday(self, day: date) -> bool: ...
    def is_trading_day(self, day: date) -> bool: ...


@dataclass(frozen=True, slots=True)
class CorporateActionResult:
    """Result of one ``evaluate_corporate_actions`` call (module 7).

    Per ``docs/briefs/brief_corporate_actions.md`` §3.1 (CA-Q2 lock).

    Invariants:
    * ``new_context is ctx_input`` always — INV-1 strict, no mutation
      of :class:`TradeContext` (DEC-B).
    * ``new_state`` is either the input ``state`` (no event), or
      ``replace(state, qty=...)`` (split applied), or
      ``replace(state, phase=Phase.CLOSED, qty=0)`` (forced exit).
    * ``exit_action is not None`` iff a forced exit occurred.
    * At most one forced exit per call (module 7 early-returns on
      Step 3 delisting or Step 4 earnings).
    * ``events`` length ≤ 4 in practice (split + dividend + 1 forced
      exit MAX, given the early-return discipline).

    Attributes:
        new_context: Always == input ``ctx`` (DEC-B identity).
        new_state: Possibly mutated state (qty post-split or CLOSED
            post-forced-exit).
        events: Tuple of :class:`StateMachineEvent` emitted this call.
        exit_action: :class:`ExitAction` for forced exits, else
            ``None``.
    """

    new_context: TradeContext
    new_state: TradeState
    events: tuple[StateMachineEvent, ...]
    exit_action: ExitAction | None


# ---------------------------------------------------------------------------
# Trade log — Phase 3b module 8
# ---------------------------------------------------------------------------
TradeRecordExitReason = Literal[
    # CANCELLED — 5 motifs (alias direct CancellationReason module 6).
    "CANCELLED_GAP",
    "CANCELLED_INVALID_ENTRY_MAX",
    "CANCELLED_NO_DATA",
    "CANCELLED_INVALID_R",
    "CANCELLED_QTY_ZERO",
    # EXIT — 7 motifs (alias direct ExitActionReason modules 5+7, hors EOB).
    "STOP_PHYSICAL",
    "GAP_DOWN",
    "GAP_UP",
    "TARGET",
    "DORMANT",
    "FORCED_EARNINGS",
    "FORCED_DELISTED",
    # END — 1 motif synthétique runner module 11.
    "END_OF_BACKTEST",
]
"""13 raisons exhaustives pour ``TradeRecord.exit_reason`` (TL-Q10)."""


@dataclass(frozen=True, slots=True)
class ExitLeg:
    """A partial or full position exit, lifted from one ``(ExitAction, date)`` pair.

    Per ``docs/briefs/brief_trade_log.md`` v1.0 §3.1 (TL-Q8). The runner
    aggregates each :class:`ExitAction` emitted by ``exit_engine`` /
    ``corporate_actions`` together with the ``ohlcv_date`` of the bar
    that produced it (the date is no longer carried by ``ExitAction``
    itself — module 7 v1.1 lock).
    """

    leg_date: date
    price: float
    qty: int
    reason: ExitActionReason


@dataclass(frozen=True, slots=True)
class SplitEvent:
    """Trace of a stock split applied during the trade's lifetime.

    Lifted from a ``SPLIT_APPLIED`` :class:`StateMachineEvent` (module 7).
    """

    split_date: date
    ratio: float
    qty_old: int
    qty_new: int


@dataclass(frozen=True, slots=True)
class TradeEvent:
    """Enriched :class:`StateMachineEvent` for backtest serialisation.

    Built at the boundary by :func:`trade_log._enrich_event`. The
    original ``payload`` is conserved verbatim (lossless — TL-Q7); the
    extra fields are injected by the caller (runner module 11).

    Per A.5 lock v1.1 (Option A1-bis): ``ticker`` and ``timestamp`` are
    NEVER lifted from the payload (modules 4-5 events have neither
    key). They are passed by the caller.
    """

    event_id: str
    trade_id: str
    ticker: str
    timestamp: date
    event_type: StateMachineEventType
    payload: dict[str, Any]


@dataclass(frozen=True, slots=True)
class TradeRecord:
    """Final per-trade record produced by ``build_trade_record`` (one per trade).

    Per ``docs/briefs/brief_trade_log.md`` v1.0 §3.1 (TL-Q6 lowercase
    naming, TL-Q9 events separate from record).

    Optional fields are ``None`` for ``CANCELLED`` trades; ``exits`` is
    an empty tuple. ``pnl_*`` are ``0.0``. ``splits_applied`` is empty.
    See :func:`trade_log._build_cancelled_record` for the full
    contract.
    """

    # Identité
    trade_id: str
    ticker: str
    # Timing
    signal_date: date
    breakout_date: date
    entry_date: date | None
    exit_date: date | None
    duration_days: int | None
    duration_weeks: int | None
    # Niveaux figés à l'entrée (None si CANCELLED)
    entry_price: float | None
    stop_initial: float | None
    r_initial: float | None
    qty_initial: int | None
    target_r1: float | None
    target_r2: float | None
    # Niveaux pré-execution (toujours connus depuis PendingOrder)
    entry_max: float
    pivot: float
    # Sortie
    exit_price_avg: float | None
    exits: tuple[ExitLeg, ...]
    # Performance
    pnl_r: float
    pnl_dollars: float
    pnl_eur: float
    pnl_pct: float
    # Trajectoire
    max_phase_reached: Phase | None
    final_regime: Regime | None
    n_regime_changes: int
    # Reason (13 motifs Literal)
    exit_reason: TradeRecordExitReason
    # Corporate actions
    splits_applied: tuple[SplitEvent, ...]
    # Référence events (TL-Q9 — events séparés)
    event_ids: tuple[str, ...]
    # Score & meta (toujours connus depuis PendingOrder)
    score_at_signal: float
    risk_budget_eur: float
    fx_rate_usd_per_eur: float


@dataclass(frozen=True, slots=True)
class BuildResult:
    """Output of :func:`trade_log.build_trade_record`.

    Per TL-Q9: the record references events by ``event_ids`` ; the
    enriched event stream lives separately so the persistence layer
    (module 12, future) can serialise to two distinct JSONL files
    (``records.jsonl`` and ``events.jsonl`` per reporting design §5.2).
    """

    record: TradeRecord
    events: tuple[TradeEvent, ...]


# ---------------------------------------------------------------------------
# Portfolio engine — Phase 3b module 9 (Friday selection + sizing)
# ---------------------------------------------------------------------------
RejectionReason = Literal[
    "REJECTED_POSITIONS_LIMIT",        # n_open + n_accepted == max_positions
    "REJECTED_EXPOSURE_LIMIT",         # cumul + signal would exceed max_exposure_pct
    "REJECTED_INSUFFICIENT_CAPITAL",   # qty_proposed == 0 (R_eur > risk_budget_eur)
]
"""Three-reason taxonomy for ``select_orders`` rejections (POR-Q14 / R2-8).

Distinct from :data:`CancellationReason` (module 6 — execution-time
cancellations on Monday) — the ``REJECTED_*`` prefix marks the
selection-time decision on Friday.
"""


@dataclass(frozen=True, slots=True)
class Signal:
    """Raw signal emitted by Phase 2 filters at Friday close.

    Per ``docs/briefs/brief_portfolio_engine_v1_0.md`` §3.1 (DEC-A).
    The portfolio engine consumes :class:`Signal` from upstream filters
    and materialises :class:`PendingOrder` by freezing
    ``risk_budget_eur`` and ``fx_rate_usd_per_eur`` (cf
    :func:`portfolio_engine.build_pending_orders`).

    The 7 fields here are the **complement** of the 9 fields in
    :class:`PendingOrder` minus the 2 portfolio-frozen fields. No
    state, no risk budget, no fx rate — those land at portfolio
    materialisation time.

    Attributes:
        ticker: Symbol (e.g. ``"AAPL"``).
        signal_date: Friday on which the signal was emitted.
        breakout_date: Date of the FILTER C breakout candle.
        pivot: The cassure level (USD).
        stop_initial: Stop level frozen at Friday close (USD).
        entry_max: Rule-1/1 ceiling (USD). May be NaN (LEV.5/LEV.6).
        score: Strategy score at signal time.
    """

    ticker: str
    signal_date: date
    breakout_date: date
    pivot: float
    stop_initial: float
    entry_max: float
    score: float


@dataclass(frozen=True, slots=True)
class OpenPositionView:
    """Minimal view of an open trade for portfolio-level computations.

    Built from ``(TradeContext, TradeState, last_close_usd)`` by
    :func:`portfolio_engine.build_portfolio_state`. ``qty`` is the
    **current** share count (post P1/P2 reductions if applicable),
    read from ``TradeState.qty``.

    Attributes:
        ticker: Symbol (denormalised from :class:`TradeContext` for
            filtering).
        qty: Current share count (≥ 0). Reflects P1/P2 reductions.
        last_close_usd: Most recent daily close in USD
            (caller-provided).
        market_value_eur: ``qty * last_close_usd * fx_rate_usd_per_eur``.
    """

    ticker: str
    qty: int
    last_close_usd: float
    market_value_eur: float


@dataclass(frozen=True, slots=True)
class PortfolioState:
    """Portfolio state at a given evaluation moment (typically Friday close).

    Built by :func:`portfolio_engine.build_portfolio_state`. Consumed by
    :func:`portfolio_engine.select_orders` and
    :func:`portfolio_engine.build_pending_orders`.

    INV-P2: ``capital_reference_eur`` is the backtest-fixed capital,
    never updated.
    INV-P3: exposure is computed from open positions only (PendingOrder
    is theoretical reservation, not exposure).

    Attributes:
        capital_reference_eur: Fixed reference capital (B3.5, INV-P2).
        open_positions: Tuple of minimal views of open trades.
        fx_rate_usd_per_eur: Current FX rate at evaluation time.
            Asserted ``> 0`` upstream (POR-Q14, runner FAIL-CLOSED).
        valuation_date: Date of the snapshot (typically Friday).
    """

    capital_reference_eur: float
    open_positions: tuple[OpenPositionView, ...]
    fx_rate_usd_per_eur: float
    valuation_date: date

    @property
    def n_open_positions(self) -> int:
        """Number of currently open positions."""
        return len(self.open_positions)

    @property
    def total_exposure_eur(self) -> float:
        """Sum of ``market_value_eur`` over open positions (INV-P3)."""
        return sum(pos.market_value_eur for pos in self.open_positions)

    @property
    def total_exposure_pct(self) -> float:
        """Total exposure as a percentage of ``capital_reference_eur``."""
        return 100.0 * self.total_exposure_eur / self.capital_reference_eur


@dataclass(frozen=True, slots=True)
class AcceptedOrder:
    """A :class:`PendingOrder` selected by ``select_orders`` for Monday execution.

    The ``rank`` is informational (``0`` = best score, post tie-break).
    The actual qty executed Monday may differ (ORD-Q5: order_engine
    recomputes ``qty_initial`` from the real fill price).
    ``estimated_exposure_eur`` is theoretical
    (``qty_proposed * pivot * fx_rate``).

    Attributes:
        pending_order: The original :class:`PendingOrder`.
        qty_proposed: Theoretical share count from
            :func:`portfolio_engine._compute_proposed_qty`.
        estimated_exposure_eur: ``qty_proposed * pivot * fx_rate``.
        rank: Selection order (``0`` = first selected = highest score
            after tie-break).
    """

    pending_order: PendingOrder
    qty_proposed: int
    estimated_exposure_eur: float
    rank: int


@dataclass(frozen=True, slots=True)
class RejectionRecord:
    """A :class:`PendingOrder` rejected by ``select_orders``.

    Internal portfolio_engine type. **Not** a :class:`TradeRecord` —
    module 8 builds the trade record from events, not from
    :class:`RejectionRecord`. This type carries diagnostic context for
    tests and reporting.

    Attributes:
        pending_order: The rejected :class:`PendingOrder`.
        reason: One of the 3 :data:`RejectionReason` values.
        cumulative_exposure_pct_at_eval: Exposure cumul at evaluation
            time (informational; may equal the initial
            ``total_exposure_pct`` if the rejection occurs before any
            acceptance).
        proposed_qty: ``0`` for ``REJECTED_INSUFFICIENT_CAPITAL`` ;
            otherwise the theoretical ``qty_proposed``.
    """

    pending_order: PendingOrder
    reason: RejectionReason
    cumulative_exposure_pct_at_eval: float
    proposed_qty: int


@dataclass(frozen=True, slots=True)
class SelectionResult:
    """Output of :func:`portfolio_engine.select_orders`.

    Frozen + slots, every collection is a tuple (immutable).

    Attributes:
        accepted: Tuple of :class:`AcceptedOrder`, ordered by ``rank``
            ascending.
        rejected: Tuple of :class:`RejectionRecord`, in the order of
            evaluation (= sorted-by-score-with-tie-break order).
        events: Tuple of :class:`StateMachineEvent` emitted during
            selection — one ``ORDER_ACCEPTED`` per accepted, one
            ``ORDER_REJECTED`` per rejected. Consumed by ``trade_log``
            (module 8) to build :class:`TradeRecord`.
    """

    accepted: tuple[AcceptedOrder, ...]
    rejected: tuple[RejectionRecord, ...]
    events: tuple[StateMachineEvent, ...]


__all__ = [
    "AcceptedOrder",
    "BreakoutCandle",
    "BuildResult",
    "CancellationReason",
    "Clock",
    "CorporateActionResult",
    "DailyBar",
    "ExitAction",
    "ExitActionReason",
    "ExitLeg",
    "FilterAResult",
    "FilterBResult",
    "FilterCResult",
    "FilterDResult",
    "FilterResult",
    "OpenPositionView",
    "OrderEvaluationResult",
    "OrderOutcome",
    "PendingOrder",
    "Phase",
    "Pivot",
    "PivotDetector",
    "PivotSide",
    "PivotTouchStatus",
    "PortfolioState",
    "Regime",
    "RegimeThresholds",
    "RejectionReason",
    "RejectionRecord",
    "SelectionResult",
    "Signal",
    "SplitEvent",
    "StateMachineEvent",
    "StateMachineEventType",
    "SwingLow",
    "TradeContext",
    "TradeEvent",
    "TradeRecord",
    "TradeRecordExitReason",
    "TradeState",
    "UpdateResult",
]
