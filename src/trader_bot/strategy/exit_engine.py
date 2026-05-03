"""Exit engine — orchestrates P0-P4 daily and weekly position management.

Per ``docs/q5_weekly_stairs_design.md`` v1.2 §3.5, §3.6, §4, §6, §7
and ``docs/brief_exit_engine.md`` (locked Q5.1..Q5.14 v2 +
EXE-Q1..EXE-Q13).

Pure orchestration (EXE-Q1): this module composes the helpers
delivered by previous Phase 3b modules — :mod:`state_machine`,
:mod:`regimes`, :mod:`swing_lows` — to handle the full lifetime of a
trade. It owns no domain logic of its own beyond:

* the dispatch wrapper that routes daily bars to either
  :func:`state_machine.update_position_daily` (phases P0-P3) or to
  this module's local P4 logic (TRAILING with one of three regimes);
* the weekly evaluator that handles P3 → P4 transition, intra-P4
  regime evolution, mental-stop recomputation, and dormant Q5.12.

All functions are pure (no I/O, no logging). The call site
(``backtest.runner`` in module 11) maintains the ambient
``current_regime`` between weekly closes and threads it back in.

Notes on the brief vs the implementation:

* The brief §3.2 signature for :func:`update_position_weekly` omits
  ``current_regime`` but the §5.1 pseudo-code uses it to detect
  ``REGIME_CHANGED``. The signature here adds it as a keyword-only
  parameter defaulting to ``None`` (= "first transition P3 → P4");
  callers in P4 must pass the prior regime.
* The brief §3.1 says the wrapper "delegates" to
  :func:`state_machine.update_position_daily` for P0-P3, but the
  module-4 brief explicitly puts the gap check on the call site.
  This module is that call site, so the wrapper invokes
  :func:`state_machine.apply_gap_at_open` first and short-circuits
  on a material gap, then falls through to the daily helper.
* Phase TRAILING gap handling: post-delivery hotfix per EXE-Q14.
  Brief §4 omitted gap_down handling in P4, which would have
  settled below-stop opens at the stop level — over-stating the
  realised PnL on unfavourable gaps. The hotfix adds a priority-0
  gap-down check at the start of :func:`_update_p4_daily`,
  symmetric to the P2/P3 branch in
  :func:`state_machine.apply_gap_at_open`: if the open is at or
  below ``physical_stop - gap_open_threshold_r * r_initial``,
  exit at the bar's open with reason ``GAP_DOWN``.
"""

from __future__ import annotations

import dataclasses

import pandas as pd

from trader_bot.strategy import regimes, state_machine, swing_lows
from trader_bot.strategy.config import ExitEngineConfig
from trader_bot.strategy.types import (
    DailyBar,
    ExitAction,
    Phase,
    Regime,
    RegimeThresholds,
    StateMachineEvent,
    TradeContext,
    TradeState,
    UpdateResult,
)

__all__ = ["update_position_daily", "update_position_weekly"]


# ---------------------------------------------------------------------------
# Public — daily wrapper (EXE-Q2)
# ---------------------------------------------------------------------------
def update_position_daily(
    state: TradeState,
    ctx: TradeContext,
    ohlcv: DailyBar,
    config: ExitEngineConfig,
    *,
    current_regime: Regime | None = None,
) -> UpdateResult:
    """Evaluate a daily bar for a trade in any active phase.

    Dispatch:

    * **P0-P3** (``OPEN_RISK``, ``OPEN_HALF_BE``,
      ``OPEN_HALF_BE_PHYSICAL``, ``OPEN_FREE``) — first delegate to
      :func:`state_machine.apply_gap_at_open` (Q5.4-bis material-gap
      handling); if it returns a non-``None`` ``UpdateResult``, return
      that. Otherwise delegate to
      :func:`state_machine.update_position_daily` for normal intra-bar
      logic.
    * **P4** (``TRAILING``) — apply this module's regime-aware logic.
      ``current_regime`` is required (``ValueError`` if ``None``).
    * ``CLOSED`` — terminal; raises ``ValueError``.

    Args:
        state: Current trade state.
        ctx: Frozen trade context.
        ohlcv: Today's bar.
        config: Exit-engine config (thresholds threaded into the
            helpers and the regime detector).
        current_regime: Required when ``state.phase`` is
            ``Phase.TRAILING``. Maintained by the call site between
            Friday closes. ``None`` for phases P0-P3.

    Returns:
        :class:`UpdateResult` with the new state, emitted events, and
        any ``exit_action``.
    """
    if state.phase is Phase.CLOSED:
        msg = "update_position_daily called on CLOSED state"
        raise ValueError(msg)

    if state.phase is Phase.TRAILING:
        if current_regime is None:
            msg = (
                "update_position_daily requires current_regime when "
                "state.phase == TRAILING"
            )
            raise ValueError(msg)
        return _update_p4_daily(state, ctx, ohlcv, current_regime, config)

    # P0-P3 — gap handling first, then normal daily logic.
    gap_result = state_machine.apply_gap_at_open(
        state,
        ctx,
        ohlcv,
        gap_threshold_r=config.gap_open_threshold_r,
    )
    if gap_result is not None:
        return gap_result
    return state_machine.update_position_daily(
        state,
        ctx,
        ohlcv,
        stop_physical_r_offset=config.stop_physical_r_offset,
    )


# ---------------------------------------------------------------------------
# Public — weekly evaluator (EXE-Q3)
# ---------------------------------------------------------------------------
def update_position_weekly(
    state: TradeState,
    ctx: TradeContext,
    weekly_history: pd.DataFrame,
    config: ExitEngineConfig,
    *,
    current_regime: Regime | None = None,
) -> UpdateResult:
    """Evaluate the Friday-close weekly logic AFTER the daily Friday update.

    Dispatch:

    * ``OPEN_FREE`` (P3) — transition to P4 (EXE-Q10): detect regime,
      compute mental_stop per regime, replace state with
      ``phase=TRAILING``. Emits ``REGIME_ENTERED``.
    * ``TRAILING`` — re-detect regime, recompute mental_stop, evaluate
      dormant Q5.12 (EXE-Q7 ordering: regime+mental first, dormant
      last). May emit ``REGIME_CHANGED``, ``MENTAL_STOP_UPDATED``,
      ``EXIT_DORMANT``. ``current_regime`` is required to detect a
      regime change against the prior P4 regime.
    * Other phases — no-op (returns the state unchanged).

    Pre-condition: ``weekly_history.index[-1]`` is the Friday "now"
    (i.e. the latest weekly close). Mental-stop is recomputed from
    scratch each call (EXE-Q6); physical_stop is sticky and never
    descends (Q5.13 + INV-3).

    Args:
        state: Current trade state (post the Friday daily update).
        ctx: Frozen trade context.
        weekly_history: Weekly OHLCV indexed by Friday timestamps,
            ending at the validating Friday.
        config: Exit-engine config.
        current_regime: Prior P4 regime; ``None`` when state.phase is
            ``OPEN_FREE`` (first transition) or any non-P4 phase.
            Ignored unless state.phase is ``TRAILING``.
    """
    if state.phase is Phase.OPEN_FREE:
        return _enter_trailing(state, ctx, weekly_history, config)

    if state.phase is Phase.TRAILING:
        if current_regime is None:
            msg = (
                "update_position_weekly requires current_regime when "
                "state.phase == TRAILING"
            )
            raise ValueError(msg)
        return _evaluate_p4_weekly(
            state, ctx, weekly_history, config, current_regime
        )

    # No-op for all other phases (including CLOSED — terminal).
    return UpdateResult(new_state=state, events=[], exit_action=None)


# ---------------------------------------------------------------------------
# P4 daily helpers
# ---------------------------------------------------------------------------
def _apply_gap_down_p4(
    state: TradeState,
    ctx: TradeContext,
    ohlcv: DailyBar,
    current_regime: Regime,
    config: ExitEngineConfig,
) -> UpdateResult | None:
    """EXE-Q14 — material gap-down past the physical stop in P4.

    Returns an :class:`UpdateResult` when the bar opens at or below
    ``physical_stop - gap_open_threshold_r * r_initial`` (≤ inclusive,
    Q5.4-bis convention). The exit fires at the bar's open with
    ``reason="GAP_DOWN"`` and emits an ``EXIT_STOP_PHYSICAL`` event
    with ``payload['gap_down'] = True`` so downstream serialisation
    in ``trade_log`` can distinguish the gap-driven case from a
    stop-level fill. Returns ``None`` when the check does not fire,
    letting :func:`_update_p4_daily` proceed to priority 1.

    Symmetry note: this mirrors the gap_down branch in
    :func:`state_machine.apply_gap_at_open` for P2/P3 (which raises
    ``NotImplementedError`` on TRAILING by design — P4 gap handling
    lives here in the exit_engine).
    """
    if state.physical_stop is None:
        return None

    gap_threshold = config.gap_open_threshold_r * ctx.r_initial
    if ohlcv.open > state.physical_stop - gap_threshold:
        return None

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
                "open": ohlcv.open,
                "regime": current_regime.value,
                "gap_down": True,
            },
        ),
    ]
    action = ExitAction(
        qty=state.qty,
        execution_price=ohlcv.open,
        reason="GAP_DOWN",
    )
    return UpdateResult(new_state=new_state, events=events, exit_action=action)


def _update_p4_daily(
    state: TradeState,
    ctx: TradeContext,
    ohlcv: DailyBar,
    current_regime: Regime,
    config: ExitEngineConfig,
) -> UpdateResult:
    # Priority 0 (EXE-Q14): material gap down past the physical stop.
    gap_result = _apply_gap_down_p4(state, ctx, ohlcv, current_regime, config)
    if gap_result is not None:
        return gap_result

    # Priority 1 (EXE-Q12): physical stop touch — exit at stop level.
    exit_action = state_machine.check_exit_via_physical_stop(state, ohlcv)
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
                    "regime": current_regime.value,
                },
            ),
        ]
        return UpdateResult(
            new_state=new_state, events=events, exit_action=exit_action
        )

    # Priority 2: regime-specific logic.
    if current_regime is Regime.STAIRS:
        return _update_p4_stairs_daily(state, ctx, ohlcv, config)
    if current_regime is Regime.CLIMAX:
        return _update_p4_climax_daily(state, ctx, ohlcv, config)
    return _update_p4_hyper_daily(state, ctx, ohlcv, config)


def _update_p4_stairs_daily(
    state: TradeState,
    ctx: TradeContext,
    ohlcv: DailyBar,
    config: ExitEngineConfig,
) -> UpdateResult:
    """STAIRS daily — convert mental_stop incursion into a physical stop.

    Per EXE-Q4: the incursion is strict ``<``. Equality at the
    mental_stop level is a no-op.
    """
    if state.mental_stop is None or ohlcv.low >= state.mental_stop:
        return UpdateResult(new_state=state, events=[], exit_action=None)

    proposed = ohlcv.low - config.stop_physical_r_offset * ctx.r_initial
    new_state, event = state_machine.update_physical_stop_with_monotonicity(
        state, proposed
    )
    events = [event] if event is not None else []
    return UpdateResult(new_state=new_state, events=events, exit_action=None)


def _update_p4_climax_daily(
    state: TradeState,
    ctx: TradeContext,
    ohlcv: DailyBar,
    config: ExitEngineConfig,
) -> UpdateResult:
    """CLIMAX daily — identical surveillance to STAIRS daily.

    The two regimes differ only in how their mental_stop is built at
    the Friday close (cf :func:`_compute_mental_stop_for_regime`).
    Daily incursion handling is the same.
    """
    return _update_p4_stairs_daily(state, ctx, ohlcv, config)


def _update_p4_hyper_daily(
    state: TradeState,
    ctx: TradeContext,
    ohlcv: DailyBar,
    config: ExitEngineConfig,
) -> UpdateResult:
    """HYPER_CLIMAX daily — place / raise physical stop on every bullish bar.

    Per EXE-Q5: a bullish bar is ``close > open`` strict. Doji
    (``close == open``) and bearish bars are no-ops. INV-3 monotonicity
    on the physical stop is enforced via
    :func:`state_machine.update_physical_stop_with_monotonicity`.
    """
    if ohlcv.close <= ohlcv.open:
        return UpdateResult(new_state=state, events=[], exit_action=None)

    proposed = ohlcv.low - config.stop_physical_r_offset * ctx.r_initial
    new_state, event = state_machine.update_physical_stop_with_monotonicity(
        state, proposed
    )
    events = [event] if event is not None else []
    return UpdateResult(new_state=new_state, events=events, exit_action=None)


# ---------------------------------------------------------------------------
# P4 weekly helpers
# ---------------------------------------------------------------------------
def _enter_trailing(
    state: TradeState,
    ctx: TradeContext,
    weekly_history: pd.DataFrame,
    config: ExitEngineConfig,
) -> UpdateResult:
    """P3 → P4 transition (EXE-Q10) — detect regime, set mental_stop, transition."""
    regime = _detect_regime_at_close(weekly_history, ctx, config)
    mental_stop = _compute_mental_stop_for_regime(
        regime, weekly_history, ctx, config
    )

    new_state = dataclasses.replace(
        state,
        phase=Phase.TRAILING,
        mental_stop=mental_stop,
        # physical_stop preserved (BE from P3, sticky per Q5.13).
    )
    events = [
        StateMachineEvent(
            event_type="REGIME_ENTERED",
            payload={"regime": regime.value, "mental_stop": mental_stop},
        ),
    ]
    return UpdateResult(new_state=new_state, events=events, exit_action=None)


def _evaluate_p4_weekly(
    state: TradeState,
    ctx: TradeContext,
    weekly_history: pd.DataFrame,
    config: ExitEngineConfig,
    current_regime: Regime,
) -> UpdateResult:
    """P4 Friday close — detect regime, recompute mental_stop, dormant check."""
    new_regime = _detect_regime_at_close(weekly_history, ctx, config)
    events: list[StateMachineEvent] = []

    if new_regime is not current_regime:
        events.append(
            StateMachineEvent(
                event_type="REGIME_CHANGED",
                payload={
                    "from": current_regime.value,
                    "to": new_regime.value,
                },
            )
        )

    new_mental_stop = _compute_mental_stop_for_regime(
        new_regime, weekly_history, ctx, config
    )
    if new_mental_stop != state.mental_stop:
        events.append(
            StateMachineEvent(
                event_type="MENTAL_STOP_UPDATED",
                payload={
                    "from": state.mental_stop,
                    "to": new_mental_stop,
                    "regime": new_regime.value,
                },
            )
        )

    # EXE-Q6: physical_stop sticky, mental_stop recomputed each Friday.
    new_state = dataclasses.replace(state, mental_stop=new_mental_stop)

    # EXE-Q7: dormant evaluated AFTER regime+mental_stop update.
    if _check_dormant(new_state, ctx, weekly_history, config):
        close_friday = float(weekly_history.iloc[-1]["close"])
        events.append(
            StateMachineEvent(
                event_type="EXIT_DORMANT",
                payload={"close": close_friday, "regime": new_regime.value},
            )
        )
        action = ExitAction(
            qty=new_state.qty,
            execution_price=close_friday,
            reason="DORMANT",
        )
        new_state = TradeState(
            phase=Phase.CLOSED,
            qty=0,
            mental_stop=None,
            physical_stop=None,
        )
        return UpdateResult(
            new_state=new_state, events=events, exit_action=action
        )

    return UpdateResult(new_state=new_state, events=events, exit_action=None)


# ---------------------------------------------------------------------------
# Internals
# ---------------------------------------------------------------------------
def _detect_regime_at_close(
    weekly_history: pd.DataFrame,
    ctx: TradeContext,
    config: ExitEngineConfig,
) -> Regime:
    """EXE-Q11 — build :class:`RegimeThresholds` inline and detect regime.

    Kept inline rather than exposed as a helper on :mod:`regimes`
    to avoid premature wiring (the call site owns the YAML config).
    """
    thresholds = RegimeThresholds(
        hyper_climax_amp_3w=config.hyper_climax_amp_3w,
        hyper_climax_bar_threshold_r=config.hyper_climax_bar_threshold_r,
        hyper_climax_gain_2w=config.hyper_climax_gain_2w,
        climax_amp_4w=config.climax_amp_4w,
    )
    return regimes.detect_regime(
        weekly_history=weekly_history,
        r_initial=ctx.r_initial,
        thresholds=thresholds,
    )


def _compute_mental_stop_for_regime(
    regime: Regime,
    weekly_history: pd.DataFrame,
    ctx: TradeContext,
    config: ExitEngineConfig,
) -> float | None:
    """Per design Q5 §6.4 — mental_stop placement at the Friday close.

    * STAIRS — low of the most recent validated swing low; if no
      validated swing low exists, fall back to ``ctx.entry_price`` (BE).
    * CLIMAX — ``max(low_validated_swing, low_weekly_close_T)``. With
      no validated swing, ``max(ctx.entry_price, low_weekly_close_T)``
      so the mental_stop never sits below BE.
    * HYPER_CLIMAX — ``None``: there is no mental stop in HYPER, the
      physical stop is updated daily on every bullish bar.
    """
    if regime is Regime.HYPER_CLIMAX:
        return None

    last_close = weekly_history.index[-1]
    swing = swing_lows.find_validated_swing_low(
        weekly_bars=weekly_history,
        as_of=last_close,
        k_max=config.swing_low_k_max,
    )

    if regime is Regime.STAIRS:
        if swing is None:
            return ctx.entry_price
        return swing.low

    # CLIMAX
    low_weekly_close = float(weekly_history.iloc[-1]["low"])
    if swing is None:
        return max(ctx.entry_price, low_weekly_close)
    return max(swing.low, low_weekly_close)


def _check_dormant(
    state: TradeState,
    ctx: TradeContext,
    weekly_history: pd.DataFrame,
    config: ExitEngineConfig,
) -> bool:
    """Q5.12 — dormant detection.

    Active only when ``state.phase ∈ {OPEN_FREE, TRAILING}`` (P3+).
    Compares the highs of two consecutive weekly windows ending at
    the current Friday: the recent window of length
    ``dormant_window_recent_weeks`` against the previous window of
    length ``dormant_window_previous_weeks``. Trade is dormant if
    the progression in R-units is below
    ``dormant_progression_r``.
    """
    if state.phase not in {Phase.OPEN_FREE, Phase.TRAILING}:
        return False

    n_recent = config.dormant_window_recent_weeks
    n_previous = config.dormant_window_previous_weeks
    threshold = config.dormant_progression_r

    if len(weekly_history) < n_recent + n_previous:
        return False

    recent = weekly_history.iloc[-n_recent:]
    previous = weekly_history.iloc[-(n_recent + n_previous) : -n_recent]

    progression_r = (
        float(recent["high"].max()) - float(previous["high"].max())
    ) / ctx.r_initial
    return progression_r < threshold
