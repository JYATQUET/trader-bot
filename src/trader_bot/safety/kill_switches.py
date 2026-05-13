"""Kill switches automated — Phase 5 module 21.

Per ``docs/briefs/brief_kill_switches_v1_0.md`` v1.0 + 10 KS-Q AGREE
strict + 2 écarts mineurs §6 acquittés sans lock formel :

* **§6.1** : ``KillSwitchTrigger`` réutilisé DEC-017 (7 fields, brief
  disait 6 — cosmétique).
* **§6.2** : ``OperatingMode`` Literal 4 valeurs **local** au module 21
  (superset des 2 valeurs broker/scheduler/state/pipeline). IDEA-027
  P3 Phase 6+ refactorisera dans ``utils/types.py`` partagé. Caller
  passe Literal[2] value via Python subset compatibility.

**Contrats** :

1. **Mode-aware behavior** (PH5-D1 + CLAUDE.md macro_calendar table) :
   * ``PAPER_TRADING`` → WARN log only + ``KillSwitchTrigger``
     persisted (caller responsibility — pas de stop pipeline
     déclenché côté module 21).
   * ``PILOT`` / ``AUTONOMOUS`` → HIGH/CRITICAL alert (severity
     escalée) + caller route to alerts/stop.
   * ``BACKTEST`` → kill switches **désactivés** (retourne ``()``
     sans évaluation).
2. **Single source of truth** : ``MacroFreshnessReport`` consommé tel
   quel (CLAUDE.md invariant), **PAS recalculé**.
3. **Stateless functions** (cohérent modules 16/18/Phase 4-bis).
4. **Pas de side effects** : retourne ``tuple[KillSwitchTrigger, ...]``.
   Caller persiste via ``PersistenceStore.record_kill_trigger`` +
   route vers module 22 alerts.
5. **Idempotence** : ``trigger_id`` injecté via ``trigger_id_factory``
   (default ``uuid.uuid4()``). Tests injectent factory déterministe.
6. **Multiple triggers évalués en séquence** ordre déterministe (KS-Q8)
   — pas de short-circuit. Tous retournés si plusieurs déclenchent.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

import yaml

from trader_bot.data.calendars import MacroFreshnessReport
from trader_bot.state.persistence import (
    KillSeverity,
    KillSwitchTrigger,
    TradeStateSnapshot,
)
from trader_bot.utils.logging import logger

# ---------------------------------------------------------------------------
# Public type aliases.
# ---------------------------------------------------------------------------
# §6.2 — OperatingMode local Literal 4 valeurs (superset des 2 valeurs
# définies dans broker/ib_paper.py + scheduler/jobs.py + state/persistence.py
# + pipeline/live.py). IDEA-027 P3 Phase 6+ centralisera dans
# utils/types.py partagé. Caller passe Literal[2] value via subset
# compatibility Python type-check.
OperatingMode = Literal["PAPER_TRADING", "BACKTEST", "PILOT", "AUTONOMOUS"]

SwitchName = Literal[
    "MACRO_STALE",
    "MACRO_EXPIRING_SOON",
    "DAILY_LOSS_LIMIT",
    "MAX_CONSECUTIVE_LOSSES",
    "IB_DISCONNECTED",
    "EARNINGS_FAIL_CLOSED",
]


# ---------------------------------------------------------------------------
# Severity helpers (mode-aware mapping KS-Q5 lock).
# ---------------------------------------------------------------------------
# Per CLAUDE.md macro_calendar table :
# - PAPER_TRADING → WARN (no actual stop)
# - PILOT / AUTONOMOUS → HIGH/CRITICAL (caller stops pipeline)
# - BACKTEST → bypassed (caller short-circuits before reaching here)
_BASE_SEVERITY: dict[SwitchName, KillSeverity] = {
    "MACRO_STALE": "CRITICAL",
    "MACRO_EXPIRING_SOON": "HIGH",
    "DAILY_LOSS_LIMIT": "CRITICAL",
    "MAX_CONSECUTIVE_LOSSES": "HIGH",
    "IB_DISCONNECTED": "HIGH",
    "EARNINGS_FAIL_CLOSED": "HIGH",
}


def _severity_for_mode(
    mode: OperatingMode, base: KillSeverity,
) -> KillSeverity:
    """Map base severity to mode-adjusted (KS-Q5 lock).

    * PAPER_TRADING → WARN (tone-down — no actual stop).
    * PILOT / AUTONOMOUS → keep base (HIGH or CRITICAL).
    * BACKTEST → should never reach here (caller bypasses). Defensive
      return WARN.
    """
    if mode == "PAPER_TRADING":
        return "WARN"
    if mode in ("PILOT", "AUTONOMOUS"):
        return base
    # BACKTEST — defensive fallback (should not happen, caller bypasses).
    return "WARN"  # pragma: no cover — caller short-circuits


# ---------------------------------------------------------------------------
# KillSwitchConfig.
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class KillSwitchConfig:
    """Thresholds + enabled flags per switch. Loaded from YAML."""

    # MACRO switches — binary on/off per MacroFreshnessReport status.
    enabled_macro_stale: bool = True
    enabled_macro_expiring_soon: bool = True

    # DAILY_LOSS_LIMIT.
    enabled_daily_loss_limit: bool = True
    daily_loss_limit_eur: float = 500.0       # KS-Q1 — 5% of 10k EUR

    # MAX_CONSECUTIVE_LOSSES.
    enabled_max_consecutive_losses: bool = True
    max_consecutive_losses: int = 5            # KS-Q2

    # IB_DISCONNECTED.
    enabled_ib_disconnected: bool = True
    ib_disconnected_threshold_s: float = 300.0  # KS-Q3 — 5 min

    # EARNINGS_FAIL_CLOSED.
    enabled_earnings_fail_closed: bool = True
    earnings_missing_tickers_threshold: int = 3  # KS-Q4

    @classmethod
    def from_yaml(cls, path: str | Path) -> KillSwitchConfig:
        """Load from ``configs/kill_switches.yaml``. Missing keys →
        dataclass defaults."""
        payload = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        macro = payload.get("macro", {})
        fin = payload.get("financial", {})
        op = payload.get("operational", {})
        defaults = cls()
        return cls(
            enabled_macro_stale=bool(
                macro.get("enabled_macro_stale", defaults.enabled_macro_stale),
            ),
            enabled_macro_expiring_soon=bool(
                macro.get(
                    "enabled_macro_expiring_soon",
                    defaults.enabled_macro_expiring_soon,
                ),
            ),
            enabled_daily_loss_limit=bool(
                fin.get(
                    "enabled_daily_loss_limit",
                    defaults.enabled_daily_loss_limit,
                ),
            ),
            daily_loss_limit_eur=float(
                fin.get(
                    "daily_loss_limit_eur", defaults.daily_loss_limit_eur,
                ),
            ),
            enabled_max_consecutive_losses=bool(
                fin.get(
                    "enabled_max_consecutive_losses",
                    defaults.enabled_max_consecutive_losses,
                ),
            ),
            max_consecutive_losses=int(
                fin.get(
                    "max_consecutive_losses", defaults.max_consecutive_losses,
                ),
            ),
            enabled_ib_disconnected=bool(
                op.get(
                    "enabled_ib_disconnected",
                    defaults.enabled_ib_disconnected,
                ),
            ),
            ib_disconnected_threshold_s=float(
                op.get(
                    "ib_disconnected_threshold_s",
                    defaults.ib_disconnected_threshold_s,
                ),
            ),
            enabled_earnings_fail_closed=bool(
                op.get(
                    "enabled_earnings_fail_closed",
                    defaults.enabled_earnings_fail_closed,
                ),
            ),
            earnings_missing_tickers_threshold=int(
                op.get(
                    "earnings_missing_tickers_threshold",
                    defaults.earnings_missing_tickers_threshold,
                ),
            ),
        )


@dataclass(frozen=True, slots=True)
class KillSwitchEvaluator:
    """Stateless evaluator. Bundles config + operating_mode for
    convenience — no mutable state.

    Per §6.2 lock : ``operating_mode`` Literal 4 valeurs (local
    superset). Caller LivePipeline DEC-020 passe ``"PAPER_TRADING"``
    via Python subset compatibility.
    """

    config: KillSwitchConfig
    operating_mode: OperatingMode


# ---------------------------------------------------------------------------
# Helpers privés — 6 evaluators (un par switch).
# ---------------------------------------------------------------------------
def _make_trigger(
    *,
    trigger_id_factory: Callable[[], str],
    triggered_at: datetime,
    switch_name: SwitchName,
    severity: KillSeverity,
    reason: str,
) -> KillSwitchTrigger:
    """Build a KillSwitchTrigger (7 fields per §6.1, DEC-017)."""
    return KillSwitchTrigger(
        trigger_id=trigger_id_factory(),
        triggered_at=triggered_at,
        switch_name=switch_name,
        severity=severity,
        reason=reason,
        resolved_at=None,           # KS-Q7 lock — None at creation
        resolution_note=None,
    )


def _eval_macro_stale(
    cfg: KillSwitchConfig,
    mode: OperatingMode,
    macro: MacroFreshnessReport,
    now: datetime,
    trigger_id_factory: Callable[[], str],
) -> KillSwitchTrigger | None:
    """MACRO_STALE — fires when MacroFreshnessReport status ∈
    {STALE, MISSING} (cohérent must_block_in_pilot property)."""
    if not cfg.enabled_macro_stale:
        return None
    if not macro.must_block_in_pilot:
        return None
    return _make_trigger(
        trigger_id_factory=trigger_id_factory,
        triggered_at=now,
        switch_name="MACRO_STALE",
        severity=_severity_for_mode(mode, _BASE_SEVERITY["MACRO_STALE"]),
        reason=f"Macro calendar {macro.status}: {macro.message}",
    )


def _eval_macro_expiring_soon(
    cfg: KillSwitchConfig,
    mode: OperatingMode,
    macro: MacroFreshnessReport,
    now: datetime,
    trigger_id_factory: Callable[[], str],
) -> KillSwitchTrigger | None:
    """MACRO_EXPIRING_SOON — fires when expires_at_imminent True AND
    status != STALE/MISSING (else MACRO_STALE handles it)."""
    if not cfg.enabled_macro_expiring_soon:
        return None
    if not macro.expires_at_imminent or macro.must_block_in_pilot:
        return None
    return _make_trigger(
        trigger_id_factory=trigger_id_factory,
        triggered_at=now,
        switch_name="MACRO_EXPIRING_SOON",
        severity=_severity_for_mode(
            mode, _BASE_SEVERITY["MACRO_EXPIRING_SOON"],
        ),
        reason=(
            f"Macro calendar EXPIRING_SOON (days remaining: "
            f"{macro.days_until_empty}, expires_at: {macro.expires_at})"
        ),
    )


def _eval_daily_loss_limit(
    cfg: KillSwitchConfig,
    mode: OperatingMode,
    daily_pnl_eur: float,
    now: datetime,
    trigger_id_factory: Callable[[], str],
) -> KillSwitchTrigger | None:
    """DAILY_LOSS_LIMIT — fires when cumul pnl_eur < -daily_loss_limit_eur."""
    if not cfg.enabled_daily_loss_limit:
        return None
    if daily_pnl_eur >= -cfg.daily_loss_limit_eur:
        return None
    return _make_trigger(
        trigger_id_factory=trigger_id_factory,
        triggered_at=now,
        switch_name="DAILY_LOSS_LIMIT",
        severity=_severity_for_mode(
            mode, _BASE_SEVERITY["DAILY_LOSS_LIMIT"],
        ),
        reason=(
            f"Daily pnl_eur={daily_pnl_eur:.2f} EUR below limit "
            f"-{cfg.daily_loss_limit_eur:.2f} EUR"
        ),
    )


def _eval_max_consecutive_losses(
    cfg: KillSwitchConfig,
    mode: OperatingMode,
    consecutive_losses: int,
    now: datetime,
    trigger_id_factory: Callable[[], str],
) -> KillSwitchTrigger | None:
    """MAX_CONSECUTIVE_LOSSES — fires when consecutive_losses >
    max_consecutive_losses."""
    if not cfg.enabled_max_consecutive_losses:
        return None
    if consecutive_losses <= cfg.max_consecutive_losses:
        return None
    return _make_trigger(
        trigger_id_factory=trigger_id_factory,
        triggered_at=now,
        switch_name="MAX_CONSECUTIVE_LOSSES",
        severity=_severity_for_mode(
            mode, _BASE_SEVERITY["MAX_CONSECUTIVE_LOSSES"],
        ),
        reason=(
            f"Consecutive losses count {consecutive_losses} exceeds "
            f"threshold {cfg.max_consecutive_losses}"
        ),
    )


def _eval_ib_disconnected(
    cfg: KillSwitchConfig,
    mode: OperatingMode,
    ib_client_connected: bool,
    ib_disconnected_since: datetime | None,
    now: datetime,
    trigger_id_factory: Callable[[], str],
) -> KillSwitchTrigger | None:
    """IB_DISCONNECTED — fires when client disconnected for more than
    ib_disconnected_threshold_s seconds."""
    if not cfg.enabled_ib_disconnected:
        return None
    if ib_client_connected:
        return None
    if ib_disconnected_since is None:
        # Disconnected but no timestamp — defensive, can't compute
        # duration. Skip.
        return None
    delta_s = (now - ib_disconnected_since).total_seconds()
    if delta_s < cfg.ib_disconnected_threshold_s:
        return None
    return _make_trigger(
        trigger_id_factory=trigger_id_factory,
        triggered_at=now,
        switch_name="IB_DISCONNECTED",
        severity=_severity_for_mode(
            mode, _BASE_SEVERITY["IB_DISCONNECTED"],
        ),
        reason=(
            f"IB client disconnected since {ib_disconnected_since.isoformat()} "
            f"({delta_s:.0f}s > threshold {cfg.ib_disconnected_threshold_s:.0f}s)"
        ),
    )


def _eval_earnings_fail_closed(
    cfg: KillSwitchConfig,
    mode: OperatingMode,
    earnings_missing_count: int,
    now: datetime,
    trigger_id_factory: Callable[[], str],
) -> KillSwitchTrigger | None:
    """EARNINGS_FAIL_CLOSED — fires when more than threshold active
    tickers lack earnings data (FAIL-CLOSED Q3 surfacing)."""
    if not cfg.enabled_earnings_fail_closed:
        return None
    if earnings_missing_count <= cfg.earnings_missing_tickers_threshold:
        return None
    return _make_trigger(
        trigger_id_factory=trigger_id_factory,
        triggered_at=now,
        switch_name="EARNINGS_FAIL_CLOSED",
        severity=_severity_for_mode(
            mode, _BASE_SEVERITY["EARNINGS_FAIL_CLOSED"],
        ),
        reason=(
            f"Earnings missing for {earnings_missing_count} active tickers "
            f"(threshold {cfg.earnings_missing_tickers_threshold})"
        ),
    )


# ---------------------------------------------------------------------------
# Orchestrator.
# ---------------------------------------------------------------------------
def evaluate_kill_switches(
    evaluator: KillSwitchEvaluator,
    *,
    macro_report: MacroFreshnessReport,
    active_trades: tuple[TradeStateSnapshot, ...],  # noqa: ARG001 — reserved future detailed checks
    daily_pnl_eur: float,
    consecutive_losses: int,
    ib_client_connected: bool,
    ib_disconnected_since: datetime | None,
    earnings_missing_count: int,
    now: datetime,
    run_id: str | None = None,  # noqa: ARG001 — kept for caller payload context
    trigger_id_factory: Callable[[], str] | None = None,
) -> tuple[KillSwitchTrigger, ...]:
    """Evaluate all enabled kill switches against current state.

    Per Phase 5 module 21 contract — mode-aware behavior :

    * ``BACKTEST`` → returns ``()`` (bypass entirely, KS1 lock).
    * ``PAPER_TRADING`` → returns triggers with severity tone-down to
      WARN.
    * ``PILOT`` / ``AUTONOMOUS`` → returns triggers with base severity
      (HIGH/CRITICAL).

    Ordre déterministe hardcoded (KS-Q8 lock) :
    1. MACRO_STALE
    2. MACRO_EXPIRING_SOON
    3. DAILY_LOSS_LIMIT
    4. MAX_CONSECUTIVE_LOSSES
    5. IB_DISCONNECTED
    6. EARNINGS_FAIL_CLOSED

    Multiple triggers tous retournés, caller route priorité alerts.

    Args:
        evaluator: Config + operating_mode (Literal 4 valeurs).
        macro_report: Single source of truth (CLAUDE.md invariant).
            **NOT recalculated** — caller-provided.
        active_trades: From ``persistence.get_active_trades()``
            (caller pre-fetched). Reserved for future detailed
            checks (Phase 5+).
        daily_pnl_eur: Sum of today's exit pnl_eur (caller computed).
        consecutive_losses: Caller-tracked count of recent losses
            (sorted by ``last_update_at`` from TradeStateSnapshot).
        ib_client_connected: Current connection state from
            ``IBPaperClient.is_connected()``.
        ib_disconnected_since: Timestamp of last disconnect (None
            if currently connected).
        earnings_missing_count: Tickers actifs sans earnings.
        now: Current datetime (injectable for tests — KS-Q6 lock).
        run_id: Current pipeline run_id (optional payload context).
        trigger_id_factory: Optional UUID factory (KS-Q6 lock).
            Default ``lambda: str(uuid.uuid4())``.

    Returns:
        Tuple of ``KillSwitchTrigger`` (frozen DEC-017 dataclass, 7
        fields). Empty if no switch fires.
    """
    # KS1 lock — BACKTEST bypass.
    if evaluator.operating_mode == "BACKTEST":
        return ()

    factory: Callable[[], str] = (
        trigger_id_factory if trigger_id_factory is not None
        else (lambda: str(uuid.uuid4()))
    )

    triggers: list[KillSwitchTrigger] = []

    # 1. MACRO_STALE.
    t = _eval_macro_stale(
        evaluator.config, evaluator.operating_mode, macro_report, now, factory,
    )
    if t is not None:
        triggers.append(t)

    # 2. MACRO_EXPIRING_SOON (skipped if MACRO_STALE already triggered
    #    — same root cause, no double-routing).
    t = _eval_macro_expiring_soon(
        evaluator.config, evaluator.operating_mode, macro_report, now, factory,
    )
    if t is not None:
        triggers.append(t)

    # 3. DAILY_LOSS_LIMIT.
    t = _eval_daily_loss_limit(
        evaluator.config, evaluator.operating_mode,
        daily_pnl_eur, now, factory,
    )
    if t is not None:
        triggers.append(t)

    # 4. MAX_CONSECUTIVE_LOSSES.
    t = _eval_max_consecutive_losses(
        evaluator.config, evaluator.operating_mode,
        consecutive_losses, now, factory,
    )
    if t is not None:
        triggers.append(t)

    # 5. IB_DISCONNECTED.
    t = _eval_ib_disconnected(
        evaluator.config, evaluator.operating_mode,
        ib_client_connected, ib_disconnected_since, now, factory,
    )
    if t is not None:
        triggers.append(t)

    # 6. EARNINGS_FAIL_CLOSED.
    t = _eval_earnings_fail_closed(
        evaluator.config, evaluator.operating_mode,
        earnings_missing_count, now, factory,
    )
    if t is not None:
        triggers.append(t)

    if triggers:
        logger.bind(
            event="kill_switches_fired",
            mode=evaluator.operating_mode,
            n_triggers=len(triggers),
            switch_names=tuple(t.switch_name for t in triggers),
        ).warning(
            "evaluate_kill_switches: {} trigger(s) fired (mode={}) — "
            "switches={}",
            len(triggers), evaluator.operating_mode,
            tuple(t.switch_name for t in triggers),
        )

    return tuple(triggers)


__all__ = [
    "KillSwitchConfig",
    "KillSwitchEvaluator",
    "OperatingMode",
    "SwitchName",
    "evaluate_kill_switches",
]
