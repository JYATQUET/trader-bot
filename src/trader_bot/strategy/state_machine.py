"""Trade state machine — phases P0-P3 + reusable helpers for P4.

Per ``docs/q5_weekly_stairs_design.md`` v1.2 §3, §4, §8, §9 and
``docs/brief_state_machine.md`` (locked SM-Q1..Q8).

Scope (SM-Q1 option "alpha"):

* ``state_machine`` owns the daily-surveillance logic for phases
  ``OPEN_RISK`` (P0), ``OPEN_HALF_BE`` (P1), ``OPEN_HALF_BE_PHYSICAL``
  (P2), and ``OPEN_FREE`` (P3).
* Phase ``TRAILING`` (P4) is *delegated* to
  ``trader_bot.strategy.exit_engine`` (module 5/14, future). Calls
  with ``state.phase == Phase.TRAILING`` raise ``NotImplementedError``.
* ``CLOSED`` is terminal — calls with ``state.phase == Phase.CLOSED``
  raise ``ValueError``.
* Five public helpers — ``create_initial_state``,
  ``check_exit_via_physical_stop``,
  ``update_physical_stop_with_monotonicity``, ``apply_gap_at_open``,
  ``update_position_daily`` — are exposed because ``exit_engine`` will
  consume them when it implements P4.

Conventions:

* All functions are *pure*: no I/O, no logging, no global state. The
  call site (backtest runner, exit engine) decides what to log.
* Mutations on ``TradeState`` happen via :func:`dataclasses.replace`
  exclusively (SM-Q2). The dataclass is frozen + slots.
* Same-day pessimism (§8.3): when a stop and an R-target are both
  touched in a single bar, the stop wins. The evaluation order in
  ``update_position_daily`` is structured to enforce this without an
  explicit comparator (priority 1 stop check → priority 2 R-target).
* SM-Q7 — physical stop placement during a bar does NOT cause a
  same-day exit. Mathematically, ``physical_stop = low - 0.25 * r_initial
  < low`` by construction, so the same bar's low cannot reach it.
  Documented explicitly in :func:`update_position_daily`.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from trader_bot.strategy.types import (
    DailyBar,
    ExitAction,
    Phase,
    StateMachineEvent,
    TradeContext,
    TradeState,
    UpdateResult,
)

__all__ = [
    "apply_gap_at_open",
    "check_exit_via_physical_stop",
    "create_initial_state",
    "update_physical_stop_with_monotonicity",
    "update_position_daily",
]


# ---------------------------------------------------------------------------
# Factories
# ---------------------------------------------------------------------------
def create_initial_state(ctx: TradeContext) -> TradeState:
    """Build the canonical ``TradeState`` at PENDING → OPEN_RISK execution.

    Args:
        ctx: Frozen trade context (entry price, stops, targets, qty).

    Returns:
        ``TradeState(phase=OPEN_RISK, qty=ctx.qty_initial,
        mental_stop=ctx.stop_initial, physical_stop=None)``.
    """
    return TradeState(
        phase=Phase.OPEN_RISK,
        qty=ctx.qty_initial,
        mental_stop=ctx.stop_initial,
        physical_stop=None,
    )


# ---------------------------------------------------------------------------
# Reusable helpers (also consumed by exit_engine in P4)
# ---------------------------------------------------------------------------
def check_exit_via_physical_stop(
    state: TradeState,
    ohlcv: DailyBar,
) -> ExitAction | None:
    """Priority-1 evaluation: did the bar's low reach the physical stop?

    If ``state.physical_stop is None`` → ``None`` (no physical stop set).
    If ``ohlcv.low > state.physical_stop`` → ``None`` (stop not touched).
    Else → :class:`ExitAction` for the full remaining qty at the stop level.

    The execution price equals the stop level itself (deterministic
    pessimism — no slippage applied here; backtests apply slippage at
    the call site if configured).
    """
    if state.physical_stop is None:
        return None
    if ohlcv.low > state.physical_stop:
        return None
    return ExitAction(
        qty=state.qty,
        execution_price=state.physical_stop,
        reason="STOP_PHYSICAL",
    )


def update_physical_stop_with_monotonicity(
    state: TradeState,
    proposed_stop: float,
) -> tuple[TradeState, StateMachineEvent | None]:
    """Apply INV-3 monotonicity to a proposed physical-stop update.

    Behaviour:

    * If ``state.physical_stop is None``: place at ``proposed_stop`` and
      emit ``STOP_PHYSICAL_PLACED``.
    * If ``proposed_stop > state.physical_stop``: raise the stop and
      emit ``STOP_PHYSICAL_UPDATED``.
    * Otherwise (``proposed_stop <= state.physical_stop``): no-op,
      return the state unchanged with ``event=None``. INV-3: a physical
      stop never descends.

    Returns a tuple ``(new_state, event_or_None)``. Exposed publicly
    because ``exit_engine`` reuses this helper at every Friday close
    in P4 (STAIRS / CLIMAX / HYPER_CLIMAX) when proposing new stops.
    """
    if state.physical_stop is None:
        new_state = replace(state, physical_stop=proposed_stop)
        event = StateMachineEvent(
            event_type="STOP_PHYSICAL_PLACED",
            payload={"placed_at": proposed_stop, "previous": None},
        )
        return new_state, event

    if proposed_stop > state.physical_stop:
        new_state = replace(state, physical_stop=proposed_stop)
        event = StateMachineEvent(
            event_type="STOP_PHYSICAL_UPDATED",
            payload={
                "placed_at": proposed_stop,
                "previous": state.physical_stop,
            },
        )
        return new_state, event

    # No-op: descent or equality refused (INV-3).
    return state, None


# ---------------------------------------------------------------------------
# Gap handling (Q5.4-bis)
# ---------------------------------------------------------------------------
def apply_gap_at_open(
    state: TradeState,
    ctx: TradeContext,
    ohlcv: DailyBar,
    *,
    gap_threshold_r: float = 0.5,
) -> UpdateResult | None:
    """Detect a material favourable / unfavourable gap at the bar's open.

    Per Q5.4-bis: when the open of a bar is more than
    ``gap_threshold_r * ctx.r_initial`` away from the relevant
    R-target (favourable gap up) or stop (unfavourable gap down), the
    execution happens *at the open* rather than at the close (favourable)
    or via the prior stop level (unfavourable).

    Returns:

    * ``UpdateResult`` if a material gap is detected — the call site
      MUST NOT then run :func:`update_position_daily` for the same bar.
    * ``None`` otherwise — the call site proceeds to
      :func:`update_position_daily` for normal intra-bar logic.

    Phase-specific behaviour:

    * **P0**: gap-up to ``open ≥ target_r2 + threshold * r_initial``
      collapses through both R-targets (C4 special case): exit 50 %
      at open, place physical stop at ``entry_price`` (BE), transition
      P0 → P3, skipping P1 and P2. Otherwise gap-up to
      ``open ≥ target_r1 + threshold * r_initial`` exits 50 % at open,
      transitions P0 → P1. Gap-down to
      ``open ≤ stop_initial - threshold * r_initial`` exits the full
      position at open, transitions to CLOSED.
    * **P1**: gap-up to ``open ≥ target_r2 + threshold * r_initial``
      places physical stop at BE and transitions P1 → P3 (no exit —
      the runner stays open). Gap-down to
      ``open ≤ entry_price - threshold * r_initial`` (BE-relative)
      exits the remaining 50 % at open, transitions to CLOSED — §8.3
      pessimist convention applied to a BE traversal that is so
      severe that the bar already opened past the threshold.
    * **P2 / P3**: gap-down to ``open ≤ physical_stop - threshold *
      r_initial`` exits the full remaining position at open,
      transitions to CLOSED. (Smaller gaps still beneath the physical
      stop are caught by :func:`check_exit_via_physical_stop` at the
      stop level — priority 1.) In P2, gap-up to
      ``open ≥ target_r2 + threshold * r_initial`` raises the
      physical stop to BE and transitions P2 → P3 with no exit.

    Args:
        state: Current state. Must not be ``CLOSED`` or ``TRAILING``.
        ctx: Frozen trade context.
        ohlcv: The bar to evaluate.
        gap_threshold_r: Multiplier on ``ctx.r_initial`` defining the
            "material" threshold. Default 0.5 per Q5.4-bis.
    """
    threshold = gap_threshold_r * ctx.r_initial

    if state.phase is Phase.OPEN_RISK:
        return _gap_p0(state, ctx, ohlcv, threshold)
    if state.phase is Phase.OPEN_HALF_BE:
        return _gap_p1(state, ctx, ohlcv, threshold)
    if state.phase is Phase.OPEN_HALF_BE_PHYSICAL:
        return _gap_p2(state, ctx, ohlcv, threshold)
    if state.phase is Phase.OPEN_FREE:
        return _gap_p3(state, ctx, ohlcv, threshold)
    # CLOSED / TRAILING — caller is expected to filter; we don't
    # silently no-op for these.
    if state.phase is Phase.CLOSED:
        msg = "apply_gap_at_open called on CLOSED state"
        raise ValueError(msg)
    msg = "apply_gap_at_open does not handle TRAILING (P4 delegated to exit_engine)"
    raise NotImplementedError(msg)


def _gap_p0(
    state: TradeState,
    ctx: TradeContext,
    ohlcv: DailyBar,
    threshold: float,
) -> UpdateResult | None:
    # Massive up gap past R2 — C4 special case: skip P1+P2 directly to P3.
    if ohlcv.open >= ctx.target_r2 + threshold:
        half_qty = state.qty // 2
        new_state = TradeState(
            phase=Phase.OPEN_FREE,
            qty=state.qty - half_qty,  # the runner kept
            mental_stop=None,
            physical_stop=ctx.entry_price,
        )
        events = [
            StateMachineEvent(
                event_type="R1_HIT",
                payload={"price": ohlcv.open, "reason": "GAP_UP"},
            ),
            StateMachineEvent(
                event_type="R2_HIT",
                payload={"price": ohlcv.open, "reason": "GAP_UP"},
            ),
            StateMachineEvent(
                event_type="STOP_PHYSICAL_PLACED",
                payload={"placed_at": ctx.entry_price, "previous": None},
            ),
        ]
        action = ExitAction(qty=half_qty, execution_price=ohlcv.open, reason="GAP_UP")
        return UpdateResult(new_state=new_state, events=events, exit_action=action)

    # Up gap past R1 (but not R2) — exit 50 % at open, → P1.
    if ohlcv.open >= ctx.target_r1 + threshold:
        half_qty = state.qty // 2
        new_state = TradeState(
            phase=Phase.OPEN_HALF_BE,
            qty=state.qty - half_qty,
            mental_stop=ctx.entry_price,
            physical_stop=None,
        )
        events = [
            StateMachineEvent(
                event_type="R1_HIT",
                payload={"price": ohlcv.open, "reason": "GAP_UP"},
            ),
        ]
        action = ExitAction(qty=half_qty, execution_price=ohlcv.open, reason="GAP_UP")
        return UpdateResult(new_state=new_state, events=events, exit_action=action)

    # Down gap past stop_initial — exit full at open.
    if state.mental_stop is not None and ohlcv.open <= state.mental_stop - threshold:
        new_state = TradeState(
            phase=Phase.CLOSED,
            qty=0,
            mental_stop=None,
            physical_stop=None,
        )
        action = ExitAction(qty=state.qty, execution_price=ohlcv.open, reason="GAP_DOWN")
        return UpdateResult(new_state=new_state, events=[], exit_action=action)

    return None


def _gap_p1(
    state: TradeState,
    ctx: TradeContext,
    ohlcv: DailyBar,
    threshold: float,
) -> UpdateResult | None:
    # Up gap past R2 — place physical stop at BE, → P3, no exit.
    if ohlcv.open >= ctx.target_r2 + threshold:
        new_state = TradeState(
            phase=Phase.OPEN_FREE,
            qty=state.qty,
            mental_stop=None,
            physical_stop=ctx.entry_price,
        )
        events = [
            StateMachineEvent(
                event_type="R2_HIT",
                payload={"price": ohlcv.open, "reason": "GAP_UP"},
            ),
            StateMachineEvent(
                event_type="STOP_PHYSICAL_PLACED",
                payload={"placed_at": ctx.entry_price, "previous": None},
            ),
        ]
        return UpdateResult(new_state=new_state, events=events, exit_action=None)

    # Down gap past BE - threshold — pessimist exit at open (§8.3).
    if state.mental_stop is not None and ohlcv.open <= state.mental_stop - threshold:
        new_state = TradeState(
            phase=Phase.CLOSED,
            qty=0,
            mental_stop=None,
            physical_stop=None,
        )
        action = ExitAction(qty=state.qty, execution_price=ohlcv.open, reason="GAP_DOWN")
        return UpdateResult(new_state=new_state, events=[], exit_action=action)

    return None


def _gap_p2(
    state: TradeState,
    ctx: TradeContext,
    ohlcv: DailyBar,
    threshold: float,
) -> UpdateResult | None:
    # Up gap past R2 — replace physical stop at BE, → P3, no exit.
    if ohlcv.open >= ctx.target_r2 + threshold:
        previous = state.physical_stop
        new_state = TradeState(
            phase=Phase.OPEN_FREE,
            qty=state.qty,
            mental_stop=None,
            physical_stop=ctx.entry_price,
        )
        events = [
            StateMachineEvent(
                event_type="R2_HIT",
                payload={"price": ohlcv.open, "reason": "GAP_UP"},
            ),
            StateMachineEvent(
                event_type="STOP_PHYSICAL_UPDATED",
                payload={"placed_at": ctx.entry_price, "previous": previous},
            ),
        ]
        return UpdateResult(new_state=new_state, events=events, exit_action=None)

    # Down gap past physical stop - threshold — exit at open.
    if (
        state.physical_stop is not None
        and ohlcv.open <= state.physical_stop - threshold
    ):
        return _close_via_gap_down(state, ohlcv)

    return None


def _gap_p3(
    state: TradeState,
    ctx: TradeContext,  # noqa: ARG001 — symmetric signature with peer helpers
    ohlcv: DailyBar,
    threshold: float,
) -> UpdateResult | None:
    # Down gap past physical stop - threshold (the BE) — exit at open.
    if (
        state.physical_stop is not None
        and ohlcv.open <= state.physical_stop - threshold
    ):
        return _close_via_gap_down(state, ohlcv)
    return None


def _close_via_gap_down(state: TradeState, ohlcv: DailyBar) -> UpdateResult:
    new_state = TradeState(
        phase=Phase.CLOSED,
        qty=0,
        mental_stop=None,
        physical_stop=None,
    )
    action = ExitAction(qty=state.qty, execution_price=ohlcv.open, reason="GAP_DOWN")
    return UpdateResult(new_state=new_state, events=[], exit_action=action)


# ---------------------------------------------------------------------------
# Daily surveillance (P0-P3)
# ---------------------------------------------------------------------------
def update_position_daily(
    state: TradeState,
    ctx: TradeContext,
    ohlcv: DailyBar,
    *,
    stop_physical_r_offset: float = 0.25,
) -> UpdateResult:
    """Evaluate a daily bar for a trade in P0, P1, P2 or P3.

    Pre-conditions:

    * ``state.phase`` is one of ``OPEN_RISK``, ``OPEN_HALF_BE``,
      ``OPEN_HALF_BE_PHYSICAL``, or ``OPEN_FREE``.
    * ``state.phase == Phase.TRAILING`` raises ``NotImplementedError``
      — P4 is owned by ``exit_engine`` (module 5/14).
    * ``state.phase == Phase.CLOSED`` raises ``ValueError`` — terminal
      states must be filtered upstream.
    * ``ohlcv.low <= ohlcv.high`` (basic well-formedness; raises
      ``ValueError`` otherwise).

    Internal evaluation order (priority strict):

    1. **Existing physical stop** — :func:`check_exit_via_physical_stop`.
       If touched, exit at the stop level and transition to ``CLOSED``.
    2. **Phase-specific logic** — see ``q5_weekly_stairs_design.md``
       v1.2 §3.2-§3.5.

    Same-day pessimism §8.3: priority 1 strictly precedes priority 2,
    which is what enforces "stop wins over R-target on same-bar
    conflicts" without an explicit comparator.

    SM-Q7 (rectified C5): a physical stop placed *during* this bar
    cannot be hit on the same bar, because the placement formula
    ``physical_stop = low - stop_physical_r_offset * r_initial`` puts
    the stop strictly below the bar's low. We therefore do NOT
    re-check the physical stop after placing it; the next bar's
    priority-1 evaluation handles eventual execution.

    Args:
        state: Current trade state.
        ctx: Frozen trade context.
        ohlcv: The bar to evaluate.
        stop_physical_r_offset: Q5.5 default 0.25; the offset, in
            R-units, below the triggering bar's low when placing a
            physical stop after a stop traversal.
    """
    # Input validation.
    if state.phase is Phase.CLOSED:
        msg = "update_position_daily called on CLOSED state"
        raise ValueError(msg)
    if state.phase is Phase.TRAILING:
        msg = (
            "update_position_daily does not handle TRAILING (P4) — "
            "delegated to exit_engine (module 5/14)"
        )
        raise NotImplementedError(msg)
    if ohlcv.low > ohlcv.high:
        msg = f"malformed bar: low ({ohlcv.low}) > high ({ohlcv.high})"
        raise ValueError(msg)

    # Priority 1: existing physical stop.
    exit_action = check_exit_via_physical_stop(state, ohlcv)
    if exit_action is not None:
        new_state = TradeState(
            phase=Phase.CLOSED,
            qty=0,
            mental_stop=None,
            physical_stop=None,
        )
        events = [
            StateMachineEvent(
                event_type="EXIT_STOP_PHYSICAL",
                payload={
                    "stop_level": state.physical_stop,
                    "low": ohlcv.low,
                },
            ),
        ]
        return UpdateResult(
            new_state=new_state, events=events, exit_action=exit_action
        )

    # Priority 2: phase-specific dispatch.
    if state.phase is Phase.OPEN_RISK:
        return _update_p0(state, ctx, ohlcv, stop_physical_r_offset)
    if state.phase is Phase.OPEN_HALF_BE:
        return _update_p1(state, ctx, ohlcv, stop_physical_r_offset)
    if state.phase is Phase.OPEN_HALF_BE_PHYSICAL:
        return _update_p2(state, ctx, ohlcv)
    # OPEN_FREE — already handled by priority 1; if we reach here,
    # nothing happened (no stop touch, no R-target left).
    return UpdateResult(new_state=state, events=[], exit_action=None)


def _update_p0(
    state: TradeState,
    ctx: TradeContext,
    ohlcv: DailyBar,
    stop_offset_r: float,
) -> UpdateResult:
    # Priority 1' (within phase): mental stop traversed → place physical_stop, stay P0.
    if state.mental_stop is not None and ohlcv.low <= state.mental_stop:
        proposed = ohlcv.low - stop_offset_r * ctx.r_initial
        new_state = replace(state, physical_stop=proposed)
        event = StateMachineEvent(
            event_type="STOP_PHYSICAL_PLACED",
            payload={"placed_at": proposed, "previous": None, "source": "P0_traversal"},
        )
        return UpdateResult(new_state=new_state, events=[event], exit_action=None)

    # Priority 2: R1 hit → exit 50 % at close, → P1.
    if ohlcv.high >= ctx.target_r1:
        half_qty = state.qty // 2
        new_state = TradeState(
            phase=Phase.OPEN_HALF_BE,
            qty=state.qty - half_qty,
            mental_stop=ctx.entry_price,
            physical_stop=None,
        )
        events = [
            StateMachineEvent(
                event_type="R1_HIT",
                payload={"price": ohlcv.close, "reason": "TARGET"},
            ),
        ]
        action = ExitAction(qty=half_qty, execution_price=ohlcv.close, reason="TARGET")
        return UpdateResult(new_state=new_state, events=events, exit_action=action)

    # Hold.
    return UpdateResult(new_state=state, events=[], exit_action=None)


def _update_p1(
    state: TradeState,
    ctx: TradeContext,
    ohlcv: DailyBar,
    stop_offset_r: float,
) -> UpdateResult:
    # Priority 1' (within phase): BE traversed → place physical_stop, → P2.
    # Same-day pessimism: BE wins over R2 if both touched.
    # SM-Q7: no same-day exit on the newly placed physical stop.
    if state.mental_stop is not None and ohlcv.low <= state.mental_stop:
        proposed = ohlcv.low - stop_offset_r * ctx.r_initial
        new_state = TradeState(
            phase=Phase.OPEN_HALF_BE_PHYSICAL,
            qty=state.qty,
            mental_stop=None,
            physical_stop=proposed,
        )
        events = [
            StateMachineEvent(
                event_type="BE_TRAVERSED",
                payload={"low": ohlcv.low, "be_level": state.mental_stop},
            ),
            StateMachineEvent(
                event_type="STOP_PHYSICAL_PLACED",
                payload={"placed_at": proposed, "previous": None, "source": "P1_traversal"},
            ),
        ]
        return UpdateResult(new_state=new_state, events=events, exit_action=None)

    # Priority 2: R2 hit → place physical_stop = entry_price, → P3.
    if ohlcv.high >= ctx.target_r2:
        new_state = TradeState(
            phase=Phase.OPEN_FREE,
            qty=state.qty,
            mental_stop=None,
            physical_stop=ctx.entry_price,
        )
        events = [
            StateMachineEvent(
                event_type="R2_HIT",
                payload={"price": ohlcv.high, "reason": "TARGET"},
            ),
            StateMachineEvent(
                event_type="STOP_PHYSICAL_PLACED",
                payload={"placed_at": ctx.entry_price, "previous": None},
            ),
        ]
        return UpdateResult(new_state=new_state, events=events, exit_action=None)

    return UpdateResult(new_state=state, events=[], exit_action=None)


def _update_p2(
    state: TradeState,
    ctx: TradeContext,
    ohlcv: DailyBar,
) -> UpdateResult:
    # Priority 2 (priority 1 already handled by check_exit_via_physical_stop):
    # R2 hit → replace physical_stop = entry_price (BE), → P3.
    if ohlcv.high >= ctx.target_r2:
        previous = state.physical_stop
        new_state = TradeState(
            phase=Phase.OPEN_FREE,
            qty=state.qty,
            mental_stop=None,
            physical_stop=ctx.entry_price,
        )
        events: list[StateMachineEvent] = [
            StateMachineEvent(
                event_type="R2_HIT",
                payload={"price": ohlcv.high, "reason": "TARGET"},
            ),
        ]
        # The BE replacement is monotone-up vs the prior "low - 0.25R"
        # placement (cohérent INV-3 — design §3.4 note).
        if previous is None or ctx.entry_price > previous:
            events.append(
                StateMachineEvent(
                    event_type="STOP_PHYSICAL_UPDATED",
                    payload={
                        "placed_at": ctx.entry_price,
                        "previous": previous,
                    },
                )
            )
        return UpdateResult(new_state=new_state, events=events, exit_action=None)

    return UpdateResult(new_state=state, events=[], exit_action=None)


# Re-export Any for type narrowness in payload dicts (kept implicit;
# the dataclass field already annotates this).
_ = Any
