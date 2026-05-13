"""Unit tests for trader_bot.safety.kill_switches.

Per ``brief_kill_switches_v1_0.md`` §6-§7 + 10 KS-Q AGREE strict
+ 2 écarts mineurs §6 acquittés (no lock).

Covers :
* KS1 BACKTEST mode bypass.
* KS2 all switches disabled.
* KS3-KS4 macro STALE/MISSING PAPER WARN + PILOT CRITICAL.
* KS5 daily loss limit.
* KS6 consecutive losses.
* KS7 IB disconnected.
* KS8 multiple triggers.
* §6.2 anti-régression : caller Literal[2] assignable to evaluator
  Literal[4] superset.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal

from tests.safety._factories import (
    deterministic_trigger_id_factory,
    fixed_now,
    make_evaluator,
    make_expiring_soon_macro,
    make_fresh_macro,
    make_missing_macro,
    make_stale_macro,
)
from trader_bot.safety.kill_switches import (
    KillSwitchConfig,
    KillSwitchEvaluator,
    _eval_daily_loss_limit,
    _eval_earnings_fail_closed,
    _eval_ib_disconnected,
    _eval_macro_expiring_soon,
    _eval_macro_stale,
    _eval_max_consecutive_losses,
    _severity_for_mode,
    evaluate_kill_switches,
)


# ---------------------------------------------------------------------------
# Helper — full evaluator call with sensible defaults.
# ---------------------------------------------------------------------------
def _call(
    *,
    operating_mode: str = "PAPER_TRADING",
    config: KillSwitchConfig | None = None,
    macro=None,
    daily_pnl_eur: float = 0.0,
    consecutive_losses: int = 0,
    ib_client_connected: bool = True,
    ib_disconnected_since: datetime | None = None,
    earnings_missing_count: int = 0,
    now: datetime | None = None,
):
    evaluator = make_evaluator(
        operating_mode=operating_mode,  # type: ignore[arg-type]
        config=config,
    )
    return evaluate_kill_switches(
        evaluator,
        macro_report=macro or make_fresh_macro(),
        active_trades=(),
        daily_pnl_eur=daily_pnl_eur,
        consecutive_losses=consecutive_losses,
        ib_client_connected=ib_client_connected,
        ib_disconnected_since=ib_disconnected_since,
        earnings_missing_count=earnings_missing_count,
        now=now or fixed_now(),
        trigger_id_factory=deterministic_trigger_id_factory(),
    )


# ===========================================================================
# KillSwitchConfig.
# ===========================================================================
class TestKillSwitchConfig:
    def test_defaults_match_brief(self) -> None:
        cfg = KillSwitchConfig()
        assert cfg.enabled_macro_stale is True
        assert cfg.enabled_macro_expiring_soon is True
        assert cfg.enabled_daily_loss_limit is True
        assert cfg.daily_loss_limit_eur == 500.0
        assert cfg.enabled_max_consecutive_losses is True
        assert cfg.max_consecutive_losses == 5
        assert cfg.enabled_ib_disconnected is True
        assert cfg.ib_disconnected_threshold_s == 300.0
        assert cfg.enabled_earnings_fail_closed is True
        assert cfg.earnings_missing_tickers_threshold == 3

    def test_from_yaml_full_override(self, tmp_path: Path) -> None:
        yaml_path = tmp_path / "ks.yaml"
        yaml_path.write_text(
            "macro:\n"
            "  enabled_macro_stale: false\n"
            "  enabled_macro_expiring_soon: true\n"
            "financial:\n"
            "  enabled_daily_loss_limit: true\n"
            "  daily_loss_limit_eur: 1000.0\n"
            "  enabled_max_consecutive_losses: true\n"
            "  max_consecutive_losses: 10\n"
            "operational:\n"
            "  enabled_ib_disconnected: true\n"
            "  ib_disconnected_threshold_s: 60.0\n"
            "  enabled_earnings_fail_closed: true\n"
            "  earnings_missing_tickers_threshold: 5\n",
            encoding="utf-8",
        )
        cfg = KillSwitchConfig.from_yaml(yaml_path)
        assert cfg.enabled_macro_stale is False
        assert cfg.daily_loss_limit_eur == 1000.0
        assert cfg.max_consecutive_losses == 10
        assert cfg.ib_disconnected_threshold_s == 60.0
        assert cfg.earnings_missing_tickers_threshold == 5

    def test_from_yaml_empty_uses_defaults(self, tmp_path: Path) -> None:
        yaml_path = tmp_path / "empty.yaml"
        yaml_path.write_text("", encoding="utf-8")
        cfg = KillSwitchConfig.from_yaml(yaml_path)
        assert cfg.daily_loss_limit_eur == 500.0

    def test_shipped_yaml_loadable(self) -> None:
        cfg = KillSwitchConfig.from_yaml("configs/kill_switches.yaml")
        assert cfg.daily_loss_limit_eur == 500.0
        assert cfg.max_consecutive_losses == 5


# ===========================================================================
# §6.2 lock — OperatingMode Literal subset compatibility.
# ===========================================================================
class TestOperatingModeSubsetCompat:
    def test_caller_with_existing_operating_mode_literal_2_assignable(
        self,
    ) -> None:
        """**Lock §6.2 anti-régression** : caller passe Literal[2]
        value to evaluator Literal[4 superset] via Python subset
        compatibility — type-safe at instantiation."""
        # Caller mode = Literal[2] (matches modules 15/17/18/19/20).
        caller_mode: Literal["PAPER_TRADING", "BACKTEST"] = "PAPER_TRADING"
        evaluator = KillSwitchEvaluator(
            config=KillSwitchConfig(),
            operating_mode=caller_mode,  # type: ignore[arg-type]
        )
        assert evaluator.operating_mode == "PAPER_TRADING"

    def test_pilot_mode_accepted(self) -> None:
        evaluator = KillSwitchEvaluator(
            config=KillSwitchConfig(), operating_mode="PILOT",
        )
        assert evaluator.operating_mode == "PILOT"

    def test_autonomous_mode_accepted(self) -> None:
        evaluator = KillSwitchEvaluator(
            config=KillSwitchConfig(), operating_mode="AUTONOMOUS",
        )
        assert evaluator.operating_mode == "AUTONOMOUS"


# ===========================================================================
# Severity mapping mode-aware (KS-Q5 lock).
# ===========================================================================
class TestSeverityForMode:
    def test_paper_trading_always_warn(self) -> None:
        assert _severity_for_mode("PAPER_TRADING", "CRITICAL") == "WARN"
        assert _severity_for_mode("PAPER_TRADING", "HIGH") == "WARN"
        assert _severity_for_mode("PAPER_TRADING", "WARN") == "WARN"

    def test_pilot_keeps_base(self) -> None:
        assert _severity_for_mode("PILOT", "CRITICAL") == "CRITICAL"
        assert _severity_for_mode("PILOT", "HIGH") == "HIGH"

    def test_autonomous_keeps_base(self) -> None:
        assert _severity_for_mode("AUTONOMOUS", "CRITICAL") == "CRITICAL"


# ===========================================================================
# KS1 — BACKTEST mode bypass.
# ===========================================================================
class TestKS1BacktestBypass:
    def test_ks1_backtest_mode_returns_empty_no_evaluation(self) -> None:
        """KS1 — BACKTEST mode → kill switches désactivés, retourne ()."""
        result = _call(
            operating_mode="BACKTEST",
            macro=make_stale_macro(),  # would trigger normally
            daily_pnl_eur=-10000.0,    # would trigger
            consecutive_losses=100,    # would trigger
            ib_client_connected=False,
            ib_disconnected_since=fixed_now() - timedelta(seconds=600),
            earnings_missing_count=100,
        )
        assert result == ()


# ===========================================================================
# KS2 — All switches disabled.
# ===========================================================================
class TestKS2AllDisabled:
    def test_ks2_all_disabled_returns_empty(self) -> None:
        cfg = KillSwitchConfig(
            enabled_macro_stale=False,
            enabled_macro_expiring_soon=False,
            enabled_daily_loss_limit=False,
            enabled_max_consecutive_losses=False,
            enabled_ib_disconnected=False,
            enabled_earnings_fail_closed=False,
        )
        result = _call(
            operating_mode="PAPER_TRADING",
            config=cfg,
            macro=make_stale_macro(),
            daily_pnl_eur=-1000.0,
            consecutive_losses=10,
            ib_client_connected=False,
            ib_disconnected_since=fixed_now() - timedelta(seconds=600),
            earnings_missing_count=10,
        )
        assert result == ()


# ===========================================================================
# KS3 + KS4 — MACRO_STALE PAPER vs PILOT.
# ===========================================================================
class TestKS3KS4MacroStale:
    def test_ks3_macro_stale_paper_returns_warn_trigger(self) -> None:
        """KS3 — MACRO_STALE in PAPER_TRADING → WARN severity."""
        result = _call(
            operating_mode="PAPER_TRADING",
            macro=make_stale_macro(),
        )
        assert len(result) == 1
        assert result[0].switch_name == "MACRO_STALE"
        assert result[0].severity == "WARN"
        assert result[0].resolved_at is None
        assert result[0].trigger_id == "trigger-1"

    def test_ks4_macro_stale_pilot_returns_critical_trigger(self) -> None:
        """KS4 — MACRO_STALE in PILOT → CRITICAL severity."""
        result = _call(
            operating_mode="PILOT",
            macro=make_stale_macro(),
        )
        assert len(result) == 1
        assert result[0].switch_name == "MACRO_STALE"
        assert result[0].severity == "CRITICAL"

    def test_macro_missing_also_triggers(self) -> None:
        result = _call(macro=make_missing_macro())
        assert any(t.switch_name == "MACRO_STALE" for t in result)

    def test_macro_fresh_no_trigger(self) -> None:
        result = _call(macro=make_fresh_macro())
        assert result == ()


# ===========================================================================
# MACRO_EXPIRING_SOON.
# ===========================================================================
class TestMacroExpiringSoon:
    def test_expiring_soon_triggers_in_paper_warn(self) -> None:
        result = _call(
            operating_mode="PAPER_TRADING",
            macro=make_expiring_soon_macro(),
        )
        names = [t.switch_name for t in result]
        assert "MACRO_EXPIRING_SOON" in names
        match = next(
            t for t in result if t.switch_name == "MACRO_EXPIRING_SOON"
        )
        assert match.severity == "WARN"

    def test_expiring_soon_triggers_in_pilot_high(self) -> None:
        result = _call(
            operating_mode="PILOT",
            macro=make_expiring_soon_macro(),
        )
        match = next(
            t for t in result if t.switch_name == "MACRO_EXPIRING_SOON"
        )
        assert match.severity == "HIGH"

    def test_macro_stale_suppresses_expiring_soon(self) -> None:
        """When MACRO_STALE fires, MACRO_EXPIRING_SOON is skipped
        (same root cause)."""
        result = _call(macro=make_stale_macro())
        names = [t.switch_name for t in result]
        assert "MACRO_STALE" in names
        assert "MACRO_EXPIRING_SOON" not in names


# ===========================================================================
# KS5 — DAILY_LOSS_LIMIT.
# ===========================================================================
class TestKS5DailyLossLimit:
    def test_ks5_daily_loss_exceeds_limit_triggers(self) -> None:
        result = _call(
            operating_mode="PAPER_TRADING",
            daily_pnl_eur=-501.0,  # > -500 EUR threshold
        )
        assert len(result) == 1
        assert result[0].switch_name == "DAILY_LOSS_LIMIT"
        assert result[0].severity == "WARN"

    def test_at_exact_cap_no_trigger(self) -> None:
        """pnl == -limit doesn't trigger (strict <)."""
        result = _call(daily_pnl_eur=-500.0)
        assert result == ()

    def test_positive_pnl_no_trigger(self) -> None:
        result = _call(daily_pnl_eur=100.0)
        assert result == ()

    def test_pilot_loss_critical_severity(self) -> None:
        result = _call(
            operating_mode="PILOT", daily_pnl_eur=-1000.0,
        )
        match = next(t for t in result if t.switch_name == "DAILY_LOSS_LIMIT")
        assert match.severity == "CRITICAL"


# ===========================================================================
# KS6 — MAX_CONSECUTIVE_LOSSES.
# ===========================================================================
class TestKS6MaxConsecutiveLosses:
    def test_ks6_consecutive_losses_threshold_triggers(self) -> None:
        result = _call(consecutive_losses=6)  # > 5
        names = [t.switch_name for t in result]
        assert "MAX_CONSECUTIVE_LOSSES" in names

    def test_at_threshold_no_trigger(self) -> None:
        result = _call(consecutive_losses=5)
        assert result == ()

    def test_pilot_high_severity(self) -> None:
        result = _call(
            operating_mode="PILOT", consecutive_losses=7,
        )
        match = next(
            t for t in result if t.switch_name == "MAX_CONSECUTIVE_LOSSES"
        )
        assert match.severity == "HIGH"


# ===========================================================================
# KS7 — IB_DISCONNECTED.
# ===========================================================================
class TestKS7IBDisconnected:
    def test_ks7_ib_disconnected_long_triggers(self) -> None:
        """IB disconnected for > 5 min → trigger."""
        now = fixed_now()
        result = _call(
            ib_client_connected=False,
            ib_disconnected_since=now - timedelta(seconds=400),  # > 300s
            now=now,
        )
        names = [t.switch_name for t in result]
        assert "IB_DISCONNECTED" in names

    def test_short_disconnect_no_trigger(self) -> None:
        now = fixed_now()
        result = _call(
            ib_client_connected=False,
            ib_disconnected_since=now - timedelta(seconds=60),  # < 300s
            now=now,
        )
        assert result == ()

    def test_connected_no_trigger(self) -> None:
        result = _call(
            ib_client_connected=True,
            ib_disconnected_since=None,
        )
        assert result == ()

    def test_disconnected_no_timestamp_no_trigger(self) -> None:
        """Defensive : disconnected but no timestamp → skip."""
        result = _call(
            ib_client_connected=False,
            ib_disconnected_since=None,
        )
        assert result == ()


# ===========================================================================
# EARNINGS_FAIL_CLOSED.
# ===========================================================================
class TestEarningsFailClosed:
    def test_threshold_reached_triggers(self) -> None:
        result = _call(earnings_missing_count=4)  # > 3
        names = [t.switch_name for t in result]
        assert "EARNINGS_FAIL_CLOSED" in names

    def test_at_threshold_no_trigger(self) -> None:
        result = _call(earnings_missing_count=3)
        assert result == ()


# ===========================================================================
# KS8 — Multiple triggers + ordre déterministe.
# ===========================================================================
class TestKS8MultipleTriggers:
    def test_ks8_multiple_triggers_returns_all_deterministic_order(
        self,
    ) -> None:
        """KS8 — plusieurs switches déclenchent simultanément → tous
        retournés dans l'ordre fixe (KS-Q8 lock)."""
        now = fixed_now()
        result = _call(
            operating_mode="PILOT",
            macro=make_stale_macro(),
            daily_pnl_eur=-1000.0,
            consecutive_losses=10,
            ib_client_connected=False,
            ib_disconnected_since=now - timedelta(seconds=600),
            earnings_missing_count=10,
            now=now,
        )
        names = [t.switch_name for t in result]
        # MACRO_STALE suppresses MACRO_EXPIRING_SOON, so 5 switches.
        assert names == [
            "MACRO_STALE",
            "DAILY_LOSS_LIMIT",
            "MAX_CONSECUTIVE_LOSSES",
            "IB_DISCONNECTED",
            "EARNINGS_FAIL_CLOSED",
        ]
        # Severity all CRITICAL or HIGH per PILOT mode.
        for t in result:
            assert t.severity in ("CRITICAL", "HIGH")


# ===========================================================================
# Direct helper tests (defensive coverage).
# ===========================================================================
class TestPrivateHelpers:
    def test_eval_macro_stale_disabled_returns_none(self) -> None:
        cfg = KillSwitchConfig(enabled_macro_stale=False)
        factory = deterministic_trigger_id_factory()
        result = _eval_macro_stale(
            cfg, "PAPER_TRADING", make_stale_macro(),
            fixed_now(), factory,
        )
        assert result is None

    def test_eval_macro_expiring_soon_disabled_returns_none(self) -> None:
        cfg = KillSwitchConfig(enabled_macro_expiring_soon=False)
        factory = deterministic_trigger_id_factory()
        result = _eval_macro_expiring_soon(
            cfg, "PAPER_TRADING", make_expiring_soon_macro(),
            fixed_now(), factory,
        )
        assert result is None

    def test_eval_daily_loss_disabled_returns_none(self) -> None:
        cfg = KillSwitchConfig(enabled_daily_loss_limit=False)
        factory = deterministic_trigger_id_factory()
        result = _eval_daily_loss_limit(
            cfg, "PAPER_TRADING", -1000.0, fixed_now(), factory,
        )
        assert result is None

    def test_eval_max_consecutive_disabled_returns_none(self) -> None:
        cfg = KillSwitchConfig(enabled_max_consecutive_losses=False)
        factory = deterministic_trigger_id_factory()
        result = _eval_max_consecutive_losses(
            cfg, "PAPER_TRADING", 100, fixed_now(), factory,
        )
        assert result is None

    def test_eval_ib_disconnected_disabled_returns_none(self) -> None:
        cfg = KillSwitchConfig(enabled_ib_disconnected=False)
        factory = deterministic_trigger_id_factory()
        result = _eval_ib_disconnected(
            cfg, "PAPER_TRADING", False,
            fixed_now() - timedelta(seconds=600), fixed_now(), factory,
        )
        assert result is None

    def test_eval_earnings_disabled_returns_none(self) -> None:
        cfg = KillSwitchConfig(enabled_earnings_fail_closed=False)
        factory = deterministic_trigger_id_factory()
        result = _eval_earnings_fail_closed(
            cfg, "PAPER_TRADING", 100, fixed_now(), factory,
        )
        assert result is None


# ===========================================================================
# trigger_id_factory default uuid behaviour.
# ===========================================================================
class TestTriggerIdFactoryDefault:
    def test_default_factory_uses_uuid4(self) -> None:
        """Without explicit factory, default uses uuid.uuid4."""
        evaluator = make_evaluator()
        result = evaluate_kill_switches(
            evaluator,
            macro_report=make_stale_macro(),
            active_trades=(),
            daily_pnl_eur=0.0,
            consecutive_losses=0,
            ib_client_connected=True,
            ib_disconnected_since=None,
            earnings_missing_count=0,
            now=fixed_now(),
            run_id=None,
            trigger_id_factory=None,  # use default
        )
        assert len(result) == 1
        # UUID4 hex format with dashes.
        assert "-" in result[0].trigger_id
        assert len(result[0].trigger_id) == 36  # uuid4 string format
