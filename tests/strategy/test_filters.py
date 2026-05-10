"""Unit tests for trader_bot.strategy.filters."""

from __future__ import annotations

from datetime import date
from functools import partial
from pathlib import Path

import pandas as pd
import pytest

from trader_bot.data.calendars import (
    MacroFreshnessReport,
)
from trader_bot.strategy.config import StrategyConfig
from trader_bot.strategy.filters import (
    evaluate_filter_a,
    evaluate_filter_b,
    evaluate_filter_c,
    evaluate_filter_d,
)
from trader_bot.strategy.pivot import detect_pivot_horizontal
from trader_bot.strategy.types import Pivot


def _config_with_d2_fail_open(config: StrategyConfig) -> StrategyConfig:
    """Return a copy of ``config`` with D2 ``fail_closed_if_unknown=False``.

    Used to exercise the FAIL-OPEN override branch of ``_earnings_clear``
    without mutating the locked YAML (cf. interdits §13 brief audit N+3).
    """
    new_d2 = config.filter_d_exclusions.d2_no_earnings_imminent.model_copy(
        update={"fail_closed_if_unknown": False}
    )
    new_filter_d = config.filter_d_exclusions.model_copy(
        update={"d2_no_earnings_imminent": new_d2}
    )
    return config.model_copy(update={"filter_d_exclusions": new_filter_d})


# ---------------------------------------------------------------------------
# Pivot mocks
# ---------------------------------------------------------------------------
def _make_pivot(value: float, *, side: str = "bullish") -> Pivot:
    """Construct a deterministic Pivot stub for tests."""
    return Pivot(
        value=value,
        touches=(
            (date(2025, 2, 14), value * 0.998),
            (date(2025, 4, 18), value * 1.001),
        ),
        spread_pct=0.005,
        weeks_since_last_touch=2,
        swing_order_k_used=2,
        cluster_size_pre_collapse=2,
        side=side,  # type: ignore[arg-type]
    )


def _detector_returning(pivot: Pivot | None):
    def _f(_weekly: pd.DataFrame) -> Pivot | None:
        return pivot

    return _f


# ===========================================================================
# FILTER A
# ===========================================================================
class TestFilterA:
    def test_passes_with_bullish_indices_calm_vix_and_no_break(
        self,
        strategy_config: StrategyConfig,
        bullish_macro_weekly: pd.DataFrame,
        vix_calm: pd.DataFrame,
        fresh_macro_report: MacroFreshnessReport,
    ) -> None:
        # Pivot detector returns None → "no break detected"
        detector = _detector_returning(None)
        ref = bullish_macro_weekly.index[-1]
        result = evaluate_filter_a(
            sp500_weekly=bullish_macro_weekly,
            nasdaq_weekly=bullish_macro_weekly,
            vix_daily=vix_calm,
            macro_report=fresh_macro_report,
            config=strategy_config,
            ref_date=ref,
            a3_pivot_detector=detector,
        )
        assert result.passed is True
        assert result.sub_results == {"a1": True, "a2": True, "a3": True, "a4": True}

    def test_fails_when_no_pivot_detector_injected(
        self,
        strategy_config: StrategyConfig,
        bullish_macro_weekly: pd.DataFrame,
        vix_calm: pd.DataFrame,
        fresh_macro_report: MacroFreshnessReport,
    ) -> None:
        """A3 fail-closed when detector is missing (pivot.py not yet implemented)."""
        ref = bullish_macro_weekly.index[-1]
        result = evaluate_filter_a(
            sp500_weekly=bullish_macro_weekly,
            nasdaq_weekly=bullish_macro_weekly,
            vix_daily=vix_calm,
            macro_report=fresh_macro_report,
            config=strategy_config,
            ref_date=ref,
            a3_pivot_detector=None,
        )
        assert result.passed is False
        assert result.sub_results["a3"] is False
        assert "FAIL-CLOSED" in result.details["a3"]["reason"]

    def test_fails_on_panic_vix(
        self,
        strategy_config: StrategyConfig,
        bullish_macro_weekly: pd.DataFrame,
        vix_panic: pd.DataFrame,
        fresh_macro_report: MacroFreshnessReport,
    ) -> None:
        ref = bullish_macro_weekly.index[-1]
        result = evaluate_filter_a(
            sp500_weekly=bullish_macro_weekly,
            nasdaq_weekly=bullish_macro_weekly,
            vix_daily=vix_panic,
            macro_report=fresh_macro_report,
            config=strategy_config,
            ref_date=ref,
            a3_pivot_detector=_detector_returning(None),
        )
        assert result.passed is False
        assert result.sub_results["a4"] is False

    def test_fails_on_bearish_indices(
        self,
        strategy_config: StrategyConfig,
        bearish_macro_weekly: pd.DataFrame,
        vix_calm: pd.DataFrame,
        fresh_macro_report: MacroFreshnessReport,
    ) -> None:
        ref = bearish_macro_weekly.index[-1]
        result = evaluate_filter_a(
            sp500_weekly=bearish_macro_weekly,
            nasdaq_weekly=bearish_macro_weekly,
            vix_daily=vix_calm,
            macro_report=fresh_macro_report,
            config=strategy_config,
            ref_date=ref,
            a3_pivot_detector=_detector_returning(None),
        )
        assert result.passed is False
        assert result.sub_results["a1"] is False

    def test_a3_blocks_on_pivot_break_down(
        self,
        strategy_config: StrategyConfig,
        bullish_macro_weekly: pd.DataFrame,
        vix_calm: pd.DataFrame,
        fresh_macro_report: MacroFreshnessReport,
    ) -> None:
        # Inject a bearish pivot at a value HIGHER than recent closes →
        # all bars below ⇒ trivially 2 consecutive closes below.
        last_close = bullish_macro_weekly["close"].iloc[-1]
        bearish_pivot = _make_pivot(last_close + 1000.0, side="bearish")
        result = evaluate_filter_a(
            sp500_weekly=bullish_macro_weekly,
            nasdaq_weekly=bullish_macro_weekly,
            vix_daily=vix_calm,
            macro_report=fresh_macro_report,
            config=strategy_config,
            ref_date=bullish_macro_weekly.index[-1],
            a3_pivot_detector=_detector_returning(bearish_pivot),
        )
        assert result.sub_results["a3"] is False
        assert result.passed is False

    def test_a3_does_not_trigger_on_single_wick_below_pivot(
        self,
        strategy_config: StrategyConfig,
        vix_calm: pd.DataFrame,
        fresh_macro_report: MacroFreshnessReport,
    ) -> None:
        """Locked Option B: a single isolated close below pivot is noise."""
        # 8-week series; closes mostly above pivot 99.5 except one wick.
        idx = pd.date_range("2025-04-04", periods=8, freq="W-FRI")
        closes = [100.0, 101.0, 99.0, 102.0, 103.0, 104.0, 105.0, 106.0]
        weekly = pd.DataFrame(
            {
                "open": closes,
                "high": [c + 1 for c in closes],
                "low": [c - 1 for c in closes],
                "close": closes,
                "volume": [1_000_000] * len(closes),
            },
            index=idx,
        )
        bearish_pivot = _make_pivot(99.5, side="bearish")
        result = evaluate_filter_a(
            sp500_weekly=weekly,
            nasdaq_weekly=weekly,
            vix_daily=vix_calm,
            macro_report=fresh_macro_report,
            config=strategy_config,
            ref_date=weekly.index[-1],
            a3_pivot_detector=_detector_returning(bearish_pivot),
        )
        assert result.sub_results["a3"] is True

    def test_a3_triggers_on_two_consecutive_closes_below_pivot(
        self,
        strategy_config: StrategyConfig,
        vix_calm: pd.DataFrame,
        fresh_macro_report: MacroFreshnessReport,
    ) -> None:
        """Locked Option B: 2 consecutive closes below pivot = real break."""
        # Two adjacent closes at 95 and 94 sit below pivot 96.
        idx = pd.date_range("2025-04-04", periods=8, freq="W-FRI")
        closes = [100.0, 101.0, 95.0, 94.0, 102.0, 103.0, 104.0, 105.0]
        weekly = pd.DataFrame(
            {
                "open": closes,
                "high": [c + 1 for c in closes],
                "low": [c - 1 for c in closes],
                "close": closes,
                "volume": [1_000_000] * len(closes),
            },
            index=idx,
        )
        bearish_pivot = _make_pivot(96.0, side="bearish")
        result = evaluate_filter_a(
            sp500_weekly=weekly,
            nasdaq_weekly=weekly,
            vix_daily=vix_calm,
            macro_report=fresh_macro_report,
            config=strategy_config,
            ref_date=weekly.index[-1],
            a3_pivot_detector=_detector_returning(bearish_pivot),
        )
        assert result.sub_results["a3"] is False


# ===========================================================================
# FILTER B
# ===========================================================================
class TestFilterB:
    def test_b3_fails_without_pivot_detector(
        self,
        strategy_config: StrategyConfig,
        bullish_then_flat_weekly: pd.DataFrame,
        breakout_daily: pd.DataFrame,
    ) -> None:
        ref = bullish_then_flat_weekly.index[-1]
        result = evaluate_filter_b(
            weekly=bullish_then_flat_weekly,
            daily=breakout_daily,
            config=strategy_config,
            ref_date=ref,
            pivot_detector=None,
        )
        assert result.sub_results["b3"] is False
        assert result.passed is False
        assert result.details["pivot"] is None

    def test_b3_passes_with_pivot_detected(
        self,
        strategy_config: StrategyConfig,
        bullish_then_flat_weekly: pd.DataFrame,
        breakout_daily: pd.DataFrame,
    ) -> None:
        # Pivot value chosen so that B4b (pivot - max(high_d[-5..0])) / pivot ≤ 3 %
        pivot = _make_pivot(102.0)  # daily highs around 99-102
        result = evaluate_filter_b(
            weekly=bullish_then_flat_weekly,
            daily=breakout_daily,
            config=strategy_config,
            ref_date=bullish_then_flat_weekly.index[-1],
            pivot_detector=_detector_returning(pivot),
        )
        assert result.sub_results["b3"] is True
        assert result.details["pivot"]["value"] == pivot.value

    def test_b1_requires_strong_uptrend(
        self,
        strategy_config: StrategyConfig,
        flat_weekly: pd.DataFrame,
        breakout_daily: pd.DataFrame,
    ) -> None:
        # Flat 80-week series fails B1c (+30 % gain) and likely B1b.
        result = evaluate_filter_b(
            weekly=flat_weekly,
            daily=breakout_daily,
            config=strategy_config,
            ref_date=flat_weekly.index[-1],
            pivot_detector=_detector_returning(_make_pivot(202.0)),
        )
        assert result.sub_results["b1"] is False

    def test_b4_fails_when_pivot_far_from_recent_highs(
        self,
        strategy_config: StrategyConfig,
        bullish_then_flat_weekly: pd.DataFrame,
        breakout_daily: pd.DataFrame,
    ) -> None:
        # Pivot value 30 % above recent daily highs ⇒ B4b fails
        far_pivot = _make_pivot(140.0)
        result = evaluate_filter_b(
            weekly=bullish_then_flat_weekly,
            daily=breakout_daily,
            config=strategy_config,
            ref_date=bullish_then_flat_weekly.index[-1],
            pivot_detector=_detector_returning(far_pivot),
        )
        assert result.sub_results["b4"] is False

    def test_pivot_detector_exception_treated_as_no_pivot(
        self,
        strategy_config: StrategyConfig,
        bullish_then_flat_weekly: pd.DataFrame,
        breakout_daily: pd.DataFrame,
    ) -> None:
        def boom(_w: pd.DataFrame) -> Pivot | None:
            msg = "pivot detector blew up"
            raise RuntimeError(msg)

        result = evaluate_filter_b(
            weekly=bullish_then_flat_weekly,
            daily=breakout_daily,
            config=strategy_config,
            ref_date=bullish_then_flat_weekly.index[-1],
            pivot_detector=boom,
        )
        assert result.sub_results["b3"] is False
        assert result.details["pivot"] is None


# ===========================================================================
# FILTER C
# ===========================================================================
class TestFilterC:
    def test_passes_on_clean_breakout_candle(
        self,
        strategy_config: StrategyConfig,
        breakout_daily: pd.DataFrame,
    ) -> None:
        pivot = _make_pivot(100.0)  # close 102 ⇒ ~2 % above pivot
        result = evaluate_filter_c(
            daily=breakout_daily,
            pivot=pivot,
            config=strategy_config,
            breakout_date=breakout_daily.index[-1],
        )
        assert result.passed is True
        assert result.sub_results == {"c1": True, "c2": True, "c3": True, "c4": True}

    def test_c1_fails_when_close_below_pivot(
        self,
        strategy_config: StrategyConfig,
        breakout_daily: pd.DataFrame,
    ) -> None:
        # Pivot above close
        pivot = _make_pivot(110.0)
        result = evaluate_filter_c(
            daily=breakout_daily,
            pivot=pivot,
            config=strategy_config,
            breakout_date=breakout_daily.index[-1],
        )
        assert result.sub_results["c1"] is False
        assert result.passed is False

    def test_c4_rejects_too_extended_breakout(
        self,
        strategy_config: StrategyConfig,
        breakout_daily: pd.DataFrame,
    ) -> None:
        # Pivot at 92 ⇒ close 102 = ~10 % above pivot ⇒ C4 = False
        pivot = _make_pivot(92.0)
        result = evaluate_filter_c(
            daily=breakout_daily,
            pivot=pivot,
            config=strategy_config,
            breakout_date=breakout_daily.index[-1],
        )
        assert result.sub_results["c4"] is False

    def test_c2_fails_on_low_volume(
        self,
        strategy_config: StrategyConfig,
        breakout_daily: pd.DataFrame,
    ) -> None:
        # Cut last bar volume to ~equal average
        df = breakout_daily.copy()
        df.loc[df.index[-1], "volume"] = 1_000_000
        pivot = _make_pivot(100.0)
        result = evaluate_filter_c(
            daily=df,
            pivot=pivot,
            config=strategy_config,
            breakout_date=df.index[-1],
        )
        assert result.sub_results["c2"] is False


# ===========================================================================
# FILTER D
# ===========================================================================
class TestFilterD:
    def test_passes_with_clean_data_and_earnings_lookup(
        self,
        strategy_config: StrategyConfig,
        breakout_daily: pd.DataFrame,
        bullish_then_flat_weekly: pd.DataFrame,
        loaded_macro_calendar,
        fresh_macro_report: MacroFreshnessReport,
    ) -> None:
        # Earnings 30 days away ⇒ D2 OK
        far_earnings = lambda _: date(2026, 12, 31)  # noqa: E731
        # Make daily volume comfortably above 500k average
        daily = breakout_daily.copy()
        daily["volume"] = daily["volume"].astype("int64") + 600_000  # ~1.6M avg
        result = evaluate_filter_d(
            daily=daily,
            weekly=bullish_then_flat_weekly,
            ticker="AAPL",
            config=strategy_config,
            breakout_date=daily.index[-1],
            macro_calendar=loaded_macro_calendar,
            macro_report=fresh_macro_report,
            earnings_lookup=far_earnings,
            entry_pct_above_close=0.005,
            stop_pct_below_close=0.025,  # R = 3 %
        )
        assert result.passed is True

    def test_d2_fail_closed_when_lookup_is_none(
        self,
        strategy_config: StrategyConfig,
        breakout_daily: pd.DataFrame,
        bullish_then_flat_weekly: pd.DataFrame,
        loaded_macro_calendar,
        fresh_macro_report: MacroFreshnessReport,
    ) -> None:
        result = evaluate_filter_d(
            daily=breakout_daily,
            weekly=bullish_then_flat_weekly,
            ticker="AAPL",
            config=strategy_config,
            breakout_date=breakout_daily.index[-1],
            macro_calendar=loaded_macro_calendar,
            macro_report=fresh_macro_report,
            earnings_lookup=None,
            entry_pct_above_close=0.005,
            stop_pct_below_close=0.025,
        )
        assert result.sub_results["d2"] is False
        assert "FAIL-CLOSED" in result.details["d2"]["reason"]
        assert result.passed is False

    def test_d3_fails_when_distance_out_of_range(
        self,
        strategy_config: StrategyConfig,
        breakout_daily: pd.DataFrame,
        bullish_then_flat_weekly: pd.DataFrame,
        loaded_macro_calendar,
        fresh_macro_report: MacroFreshnessReport,
    ) -> None:
        result = evaluate_filter_d(
            daily=breakout_daily,
            weekly=bullish_then_flat_weekly,
            ticker="AAPL",
            config=strategy_config,
            breakout_date=breakout_daily.index[-1],
            macro_calendar=loaded_macro_calendar,
            macro_report=fresh_macro_report,
            earnings_lookup=lambda _: date(2026, 12, 31),
            entry_pct_above_close=0.005,
            stop_pct_below_close=0.10,  # R = 10.5 % > 8 %
        )
        assert result.sub_results["d3"] is False

    def test_d4_d5_fail_on_thin_low_priced_stock(
        self,
        strategy_config: StrategyConfig,
        thin_daily: pd.DataFrame,
        bullish_then_flat_weekly: pd.DataFrame,
        loaded_macro_calendar,
        fresh_macro_report: MacroFreshnessReport,
    ) -> None:
        result = evaluate_filter_d(
            daily=thin_daily,
            weekly=bullish_then_flat_weekly,
            ticker="PENNY",
            config=strategy_config,
            breakout_date=thin_daily.index[-1],
            macro_calendar=loaded_macro_calendar,
            macro_report=fresh_macro_report,
            earnings_lookup=lambda _: date(2026, 12, 31),
            entry_pct_above_close=0.005,
            stop_pct_below_close=0.025,
        )
        assert result.sub_results["d4"] is False
        assert result.sub_results["d5"] is False

    def test_d6_blocks_when_breakout_within_fomc_buffer(
        self,
        strategy_config: StrategyConfig,
        breakout_daily: pd.DataFrame,
        bullish_then_flat_weekly: pd.DataFrame,
        loaded_macro_calendar,
        fresh_macro_report: MacroFreshnessReport,
    ) -> None:
        # The seed YAML contains FOMC dates; pick a daily index that
        # collides with one of them by patching the daily frame's last
        # index to a known FOMC date (2026-01-28).
        df = breakout_daily.copy()
        df.index = pd.bdate_range("2025-12-15", periods=len(df), freq="B")
        # Force last bar onto 2026-01-28 (FOMC)
        df.index = df.index[:-1].append(pd.DatetimeIndex([pd.Timestamp("2026-01-28")]))
        df = df.sort_index()
        df["volume"] = df["volume"].astype("int64") + 600_000

        result = evaluate_filter_d(
            daily=df,
            weekly=bullish_then_flat_weekly,
            ticker="AAPL",
            config=strategy_config,
            breakout_date=pd.Timestamp("2026-01-28"),
            macro_calendar=loaded_macro_calendar,
            macro_report=fresh_macro_report,
            earnings_lookup=lambda _: date(2026, 12, 31),
            entry_pct_above_close=0.005,
            stop_pct_below_close=0.025,
        )
        assert result.sub_results["d6"] is False
        assert result.details["d6"]["blocking_event"]["type"] == "FOMC"

    def test_real_detector_b3_passes_on_aapl_2020_12_18_fixture(
        self,
        strategy_config: StrategyConfig,
        breakout_daily: pd.DataFrame,
    ) -> None:
        """Integration: real detect_pivot_horizontal called from
        evaluate_filter_b on the AAPL 2020-12-18 cup-and-handle
        fixture. The detector returns a valid pivot ⇒ B3 passes."""
        weekly = pd.read_parquet(
            Path("tests/fixtures/pivot/case_1bis_aapl_2020_12_18.parquet")
        )
        real_detector = partial(
            detect_pivot_horizontal,
            lookback_weeks=26,
            min_touches=2,
            max_spread_pct=0.015,
            min_separation_weeks=5,
            side="bullish",
        )
        result = evaluate_filter_b(
            weekly=weekly,
            daily=breakout_daily,
            config=strategy_config,
            ref_date=weekly.index[-1],
            pivot_detector=real_detector,
        )
        assert result.sub_results["b3"] is True
        assert result.details["pivot"] is not None
        # Pivot value ~$122 — within the cup-and-handle band
        assert 120.0 <= result.details["pivot"]["value"] <= 124.0

    def test_real_detector_b3_fails_on_nvda_2024_02_09_fixture(
        self,
        strategy_config: StrategyConfig,
        breakout_daily: pd.DataFrame,
    ) -> None:
        """Integration: real detector on NVDA 2024-02-09 (Q-pivot-tf
        anchor — daily-only pivot, weekly returns None). B3 must fail."""
        weekly = pd.read_parquet(
            Path("tests/fixtures/pivot/case_2_nvda_2024_02_09.parquet")
        )
        real_detector = partial(
            detect_pivot_horizontal,
            lookback_weeks=26,
            min_touches=2,
            max_spread_pct=0.015,
            min_separation_weeks=5,
            side="bullish",
        )
        result = evaluate_filter_b(
            weekly=weekly,
            daily=breakout_daily,
            config=strategy_config,
            ref_date=weekly.index[-1],
            pivot_detector=real_detector,
        )
        assert result.sub_results["b3"] is False
        assert result.details["pivot"] is None

    def test_d6_does_not_recompute_freshness_with_real_detector_optional(
        self, strategy_config: StrategyConfig
    ) -> None:
        """Sanity that the real ``detect_pivot_horizontal`` callable is
        type-compatible with the filter's ``pivot_detector`` parameter
        (PivotDetector). Doesn't run the filter — just constructs the
        adapter to ensure the signature wires up."""
        from functools import partial

        adapter = partial(
            detect_pivot_horizontal,
            lookback_weeks=26,
            min_touches=2,
            max_spread_pct=0.015,
            min_separation_weeks=5,
            side="bullish",
        )
        # Type-compatible — PivotDetector is Callable[[pd.DataFrame], Pivot | None].
        assert callable(adapter)

    def test_d6_does_not_recompute_freshness(
        self,
        strategy_config: StrategyConfig,
        breakout_daily: pd.DataFrame,
        bullish_then_flat_weekly: pd.DataFrame,
        loaded_macro_calendar,
    ) -> None:
        """SSoT contract — the filter must accept and use the report
        verbatim, not compute its own status."""
        # Inject a STALE report by hand and verify D6 fails-OPEN.
        stale_report = MacroFreshnessReport(
            status="STALE",
            days_until_empty=-30,
            latest_event=date(2025, 1, 1),
            expires_at_imminent=False,
            expires_at=None,
            message="injected for SSoT test",
        )
        df = breakout_daily.copy()
        df["volume"] = df["volume"].astype("int64") + 600_000
        result = evaluate_filter_d(
            daily=df,
            weekly=bullish_then_flat_weekly,
            ticker="AAPL",
            config=strategy_config,
            breakout_date=df.index[-1],
            macro_calendar=loaded_macro_calendar,
            macro_report=stale_report,
            earnings_lookup=lambda _: date(2026, 12, 31),
            entry_pct_above_close=0.005,
            stop_pct_below_close=0.025,
        )
        # D6 fails-OPEN under STALE per the policy
        assert result.sub_results["d6"] is True
        assert result.details["d6"]["calendar_status"] == "STALE"


# ===========================================================================
# Audit N+3 — coverage gap fixes (Bucket B + C, see docs/audits/audit_filters.md)
# ===========================================================================
class TestFilterAAuditN3:
    """Bucket C tests covering helpers reached only with sub-history weekly."""

    def test_a_returns_false_with_one_bar_weekly_history(
        self,
        strategy_config: StrategyConfig,
        vix_calm: pd.DataFrame,
        fresh_macro_report: MacroFreshnessReport,
    ) -> None:
        """1-bar weekly triggers `_close_above_sma_for_n_weeks` len<n
        defensive AND `_pivot_broken_down_recently` len<2 defensive."""
        idx = pd.date_range("2025-04-04", periods=1, freq="W-FRI")
        weekly = pd.DataFrame(
            {
                "open": [100.0],
                "high": [101.0],
                "low": [99.0],
                "close": [100.0],
                "volume": [1_000_000],
            },
            index=idx,
        )
        bearish_pivot = _make_pivot(50.0, side="bearish")
        result = evaluate_filter_a(
            sp500_weekly=weekly,
            nasdaq_weekly=weekly,
            vix_daily=vix_calm,
            macro_report=fresh_macro_report,
            config=strategy_config,
            ref_date=weekly.index[-1],
            a3_pivot_detector=_detector_returning(bearish_pivot),
        )
        assert result.passed is False
        assert result.sub_results["a1"] is False
        # A3: `_pivot_broken_down_recently` returns False for len<2 ⇒
        # `not False = True` (no bearish break detected on insufficient
        # history, deliberately permissive — fail-open of the helper).
        assert result.sub_results["a3"] is True

    def test_a4_fails_when_vix_predates_ref_date(
        self,
        strategy_config: StrategyConfig,
        bullish_macro_weekly: pd.DataFrame,
        fresh_macro_report: MacroFreshnessReport,
    ) -> None:
        """VIX whose index starts AFTER ref_date triggers
        `_last_close_at_or_before` empty → return None → A4 False."""
        n = 30
        idx = pd.bdate_range("2030-01-01", periods=n, freq="B")
        closes = [16.0] * n
        vix = pd.DataFrame(
            {
                "open": closes,
                "high": [c + 1 for c in closes],
                "low": [c - 1 for c in closes],
                "close": closes,
                "volume": [0] * n,
            },
            index=idx,
        )
        ref = bullish_macro_weekly.index[-1]  # ~2025
        result = evaluate_filter_a(
            sp500_weekly=bullish_macro_weekly,
            nasdaq_weekly=bullish_macro_weekly,
            vix_daily=vix,
            macro_report=fresh_macro_report,
            config=strategy_config,
            ref_date=ref,
            a3_pivot_detector=_detector_returning(None),
        )
        assert result.sub_results["a4"] is False
        assert result.details["a4"]["vix_close"] is None


class TestFilterBAuditN3:
    """Bucket C tests covering B1/B2 sub-history defensives."""

    def test_b1_returns_false_with_under_27_weeks(
        self,
        strategy_config: StrategyConfig,
        breakout_daily: pd.DataFrame,
    ) -> None:
        """25-week weekly triggers `_evaluate_b1` len<27 defensive."""
        n = 25
        idx = pd.date_range("2024-10-04", periods=n, freq="W-FRI")
        closes = [100.0 + i * 1.5 for i in range(n)]
        weekly = pd.DataFrame(
            {
                "open": closes,
                "high": [c + 1 for c in closes],
                "low": [c - 1 for c in closes],
                "close": closes,
                "volume": [1_000_000] * n,
            },
            index=idx,
        )
        pivot = _make_pivot(closes[-1] * 1.005)
        result = evaluate_filter_b(
            weekly=weekly,
            daily=breakout_daily,
            config=strategy_config,
            ref_date=weekly.index[-1],
            pivot_detector=_detector_returning(pivot),
        )
        assert result.sub_results["b1"] is False

    def test_b_returns_false_when_50w_sma_undefined(
        self,
        strategy_config: StrategyConfig,
        breakout_daily: pd.DataFrame,
    ) -> None:
        """30-week weekly: len ≥ 27 (B1 first guard skipped) but SMA50
        is NaN at iloc[-1] (only 30 bars vs. period 50) ⇒ B1 isna
        defensive triggers. 30 < 61 ⇒ B2 lookback defensive triggers."""
        n = 30
        idx = pd.date_range("2024-09-06", periods=n, freq="W-FRI")
        closes = [100.0 + i * 1.0 for i in range(n)]
        weekly = pd.DataFrame(
            {
                "open": closes,
                "high": [c + 1 for c in closes],
                "low": [c - 1 for c in closes],
                "close": closes,
                "volume": [1_000_000] * n,
            },
            index=idx,
        )
        pivot = _make_pivot(closes[-1] * 1.005)
        result = evaluate_filter_b(
            weekly=weekly,
            daily=breakout_daily,
            config=strategy_config,
            ref_date=weekly.index[-1],
            pivot_detector=_detector_returning(pivot),
        )
        assert result.sub_results["b1"] is False
        assert result.sub_results["b2"] is False


class TestFilterCAuditN3:
    """Bucket B tests covering ValueError raise + C4 high-pct branch."""

    def test_raises_when_breakout_date_not_in_index(
        self,
        strategy_config: StrategyConfig,
        breakout_daily: pd.DataFrame,
    ) -> None:
        """First clause of the `_build_breakout_candle` OR guard."""
        pivot = _make_pivot(100.0)
        missing_date = breakout_daily.index[-1] + pd.Timedelta(days=1)
        with pytest.raises(ValueError, match="requires 21 daily bars"):
            evaluate_filter_c(
                daily=breakout_daily,
                pivot=pivot,
                config=strategy_config,
                breakout_date=missing_date,
            )

    def test_raises_when_fewer_than_21_bars(
        self,
        strategy_config: StrategyConfig,
        breakout_daily: pd.DataFrame,
    ) -> None:
        """Second clause of the `_build_breakout_candle` OR guard."""
        short_daily = breakout_daily.iloc[:10]
        pivot = _make_pivot(100.0)
        with pytest.raises(ValueError, match="requires 21 daily bars"):
            evaluate_filter_c(
                daily=short_daily,
                pivot=pivot,
                config=strategy_config,
                breakout_date=short_daily.index[-1],
            )

    def test_c4_passes_when_distance_in_high_band_with_compact_range(
        self,
        strategy_config: StrategyConfig,
        breakout_daily: pd.DataFrame,
    ) -> None:
        """C4 zone (5 %, 8 %] entered AND last 2 days range tight ⇒ True.

        Tightens bars [-2] and [-1] of the breakout daily so the 2-day
        range / mean ratio sits below 2 %, while keeping the breakout
        candle compatible with C1/C2/C3.
        """
        df = breakout_daily.copy()
        df.loc[df.index[-2], ["open", "high", "low", "close"]] = [
            101.7,
            101.8,
            101.6,
            101.7,
        ]
        df.loc[df.index[-1], ["open", "high", "low", "close"]] = [
            101.5,
            102.2,
            101.4,
            102.0,
        ]
        # pivot 96 ⇒ distance ≈ 6.25 % ∈ (5 %, 8 %]
        pivot = _make_pivot(96.0)
        result = evaluate_filter_c(
            daily=df,
            pivot=pivot,
            config=strategy_config,
            breakout_date=df.index[-1],
        )
        assert result.sub_results["c4"] is True

    def test_c4_fails_when_distance_in_high_band_with_wide_range(
        self,
        strategy_config: StrategyConfig,
        breakout_daily: pd.DataFrame,
    ) -> None:
        """C4 zone (5 %, 8 %] entered BUT last 2 days range too wide ⇒
        False at the final ``<=`` comparison."""
        # Standard breakout_daily has a wide breakout bar (range ~3 %)
        # and bar [-2] near 99 ⇒ 2-day range / mean > 2 %.
        pivot = _make_pivot(96.0)  # distance ≈ 6.25 % ∈ (5 %, 8 %]
        result = evaluate_filter_c(
            daily=breakout_daily,
            pivot=pivot,
            config=strategy_config,
            breakout_date=breakout_daily.index[-1],
        )
        assert result.sub_results["c4"] is False


class TestFilterDAuditN3:
    """Bucket B + C tests covering D1/D2/D3/D4/D6 missing branches."""

    def _weekly_n_bars(self, closes: list[float]) -> pd.DataFrame:
        """Build a synthetic weekly DataFrame from a closes list.

        The series ends in early 2025 so that any breakout_date issued
        from ``breakout_daily`` (which spans 2025-04-01 .. 2025-05-12)
        sits AFTER the last weekly bar — no truncation when the filter
        slices ``weekly.loc[weekly.index <= breakout_date]``.
        """
        idx = pd.date_range("2024-12-06", periods=len(closes), freq="W-FRI")
        return pd.DataFrame(
            {
                "open": closes,
                "high": [c + 1 for c in closes],
                "low": [c - 1 for c in closes],
                "close": closes,
                "volume": [1_000_000] * len(closes),
            },
            index=idx,
        )

    # -------- Bucket B — D3 fail-closed when entry/stop missing --------
    def test_d3_fails_closed_when_entry_pct_is_none(
        self,
        strategy_config: StrategyConfig,
        breakout_daily: pd.DataFrame,
        bullish_then_flat_weekly: pd.DataFrame,
        loaded_macro_calendar,
        fresh_macro_report: MacroFreshnessReport,
    ) -> None:
        df = breakout_daily.copy()
        df["volume"] = df["volume"].astype("int64") + 600_000
        result = evaluate_filter_d(
            daily=df,
            weekly=bullish_then_flat_weekly,
            ticker="AAPL",
            config=strategy_config,
            breakout_date=df.index[-1],
            macro_calendar=loaded_macro_calendar,
            macro_report=fresh_macro_report,
            earnings_lookup=lambda _: date(2026, 12, 31),
            entry_pct_above_close=None,
            stop_pct_below_close=0.025,
        )
        assert result.sub_results["d3"] is False
        assert "entry/stop not provided" in result.details["d3"]["reason"]

    # -------- Bucket B — D1 climax-run consecutive_up=True path --------
    def test_d1_passes_with_consecutive_up_below_climax_gain(
        self,
        strategy_config: StrategyConfig,
        breakout_daily: pd.DataFrame,
        loaded_macro_calendar,
        fresh_macro_report: MacroFreshnessReport,
    ) -> None:
        """7 monotonically-up weekly bars with gain ≈ 12 % (< 50 %)
        exercises consecutive_up=True path returning True."""
        weekly = self._weekly_n_bars(
            [100.0, 102.0, 104.0, 106.0, 108.0, 110.0, 112.0]
        )
        df = breakout_daily.copy()
        df["volume"] = df["volume"].astype("int64") + 600_000
        result = evaluate_filter_d(
            daily=df,
            weekly=weekly,
            ticker="AAPL",
            config=strategy_config,
            breakout_date=df.index[-1],
            macro_calendar=loaded_macro_calendar,
            macro_report=fresh_macro_report,
            earnings_lookup=lambda _: date(2026, 12, 31),
            entry_pct_above_close=0.005,
            stop_pct_below_close=0.025,
        )
        # Truthy check rather than ``is True`` because
        # ``_no_climax_run`` returns ``np.bool_`` on the consecutive_up
        # path (result of ``gain <= cfg.gain_max_pct`` where gain is a
        # numpy float). See audit_filters.md §10 footnote.
        assert result.sub_results["d1"]

    def test_d1_blocks_on_climax_run_with_high_gain(
        self,
        strategy_config: StrategyConfig,
        breakout_daily: pd.DataFrame,
        loaded_macro_calendar,
        fresh_macro_report: MacroFreshnessReport,
    ) -> None:
        """7 monotonically-up weekly bars with gain ≈ 110 % (> 50 %)
        exercises the False side of the gain comparison."""
        weekly = self._weekly_n_bars(
            [100.0, 120.0, 140.0, 160.0, 180.0, 195.0, 210.0]
        )
        df = breakout_daily.copy()
        df["volume"] = df["volume"].astype("int64") + 600_000
        result = evaluate_filter_d(
            daily=df,
            weekly=weekly,
            ticker="AAPL",
            config=strategy_config,
            breakout_date=df.index[-1],
            macro_calendar=loaded_macro_calendar,
            macro_report=fresh_macro_report,
            earnings_lookup=lambda _: date(2026, 12, 31),
            entry_pct_above_close=0.005,
            stop_pct_below_close=0.025,
        )
        # Truthy check (see sibling low-gain test footnote).
        assert not result.sub_results["d1"]

    # -------- Bucket B — D2 earnings override matrix --------
    def test_d2_passes_when_lookup_none_and_fail_closed_disabled(
        self,
        strategy_config: StrategyConfig,
        breakout_daily: pd.DataFrame,
        bullish_then_flat_weekly: pd.DataFrame,
        loaded_macro_calendar,
        fresh_macro_report: MacroFreshnessReport,
    ) -> None:
        """`lookup is None` AND ``fail_closed_if_unknown=False`` ⇒ override."""
        config_override = _config_with_d2_fail_open(strategy_config)
        df = breakout_daily.copy()
        df["volume"] = df["volume"].astype("int64") + 600_000
        result = evaluate_filter_d(
            daily=df,
            weekly=bullish_then_flat_weekly,
            ticker="AAPL",
            config=config_override,
            breakout_date=df.index[-1],
            macro_calendar=loaded_macro_calendar,
            macro_report=fresh_macro_report,
            earnings_lookup=None,
            entry_pct_above_close=0.005,
            stop_pct_below_close=0.025,
        )
        assert result.sub_results["d2"] is True
        assert "override" in result.details["d2"]["reason"]

    def test_d2_blocks_when_lookup_returns_none_with_default_fail_closed(
        self,
        strategy_config: StrategyConfig,
        breakout_daily: pd.DataFrame,
        bullish_then_flat_weekly: pd.DataFrame,
        loaded_macro_calendar,
        fresh_macro_report: MacroFreshnessReport,
    ) -> None:
        """`lookup` callable returning None + default fail-closed ⇒ block."""
        df = breakout_daily.copy()
        df["volume"] = df["volume"].astype("int64") + 600_000
        result = evaluate_filter_d(
            daily=df,
            weekly=bullish_then_flat_weekly,
            ticker="AAPL",
            config=strategy_config,
            breakout_date=df.index[-1],
            macro_calendar=loaded_macro_calendar,
            macro_report=fresh_macro_report,
            earnings_lookup=lambda _: None,
            entry_pct_above_close=0.005,
            stop_pct_below_close=0.025,
        )
        assert result.sub_results["d2"] is False
        assert "FAIL-CLOSED" in result.details["d2"]["reason"]

    def test_d2_passes_when_lookup_returns_none_and_fail_closed_disabled(
        self,
        strategy_config: StrategyConfig,
        breakout_daily: pd.DataFrame,
        bullish_then_flat_weekly: pd.DataFrame,
        loaded_macro_calendar,
        fresh_macro_report: MacroFreshnessReport,
    ) -> None:
        """`lookup` callable returning None + override ⇒ pass."""
        config_override = _config_with_d2_fail_open(strategy_config)
        df = breakout_daily.copy()
        df["volume"] = df["volume"].astype("int64") + 600_000
        result = evaluate_filter_d(
            daily=df,
            weekly=bullish_then_flat_weekly,
            ticker="AAPL",
            config=config_override,
            breakout_date=df.index[-1],
            macro_calendar=loaded_macro_calendar,
            macro_report=fresh_macro_report,
            earnings_lookup=lambda _: None,
            entry_pct_above_close=0.005,
            stop_pct_below_close=0.025,
        )
        assert result.sub_results["d2"] is True
        assert "fail_closed=False" in result.details["d2"]["reason"]

    # -------- Bucket B — D6 NFP / ELECTION blocking branches --------
    def test_d6_blocks_when_breakout_within_nfp_buffer(
        self,
        strategy_config: StrategyConfig,
        breakout_daily: pd.DataFrame,
        bullish_then_flat_weekly: pd.DataFrame,
        loaded_macro_calendar,
        fresh_macro_report: MacroFreshnessReport,
    ) -> None:
        """Seed YAML NFP 2026-01-02T13:30Z; breakout 2026-01-02 (UTC midnight)
        ⇒ |Δ| = 13h30 < 24 h (nfp_buffer_hours) ⇒ blocking."""
        df = breakout_daily.copy()
        df.index = pd.bdate_range("2025-12-15", periods=len(df), freq="B")
        df.index = df.index[:-1].append(
            pd.DatetimeIndex([pd.Timestamp("2026-01-02")])
        )
        df = df.sort_index()
        df["volume"] = df["volume"].astype("int64") + 600_000
        result = evaluate_filter_d(
            daily=df,
            weekly=bullish_then_flat_weekly,
            ticker="AAPL",
            config=strategy_config,
            breakout_date=pd.Timestamp("2026-01-02"),
            macro_calendar=loaded_macro_calendar,
            macro_report=fresh_macro_report,
            earnings_lookup=lambda _: date(2026, 12, 31),
            entry_pct_above_close=0.005,
            stop_pct_below_close=0.025,
        )
        assert result.sub_results["d6"] is False
        assert result.details["d6"]["blocking_event"]["type"] == "NFP"

    def test_d6_blocks_when_breakout_within_election_buffer(
        self,
        strategy_config: StrategyConfig,
        breakout_daily: pd.DataFrame,
        bullish_then_flat_weekly: pd.DataFrame,
        loaded_macro_calendar,
        fresh_macro_report: MacroFreshnessReport,
    ) -> None:
        """Seed YAML election 2026-11-03; breakout same day ⇒ blocking."""
        df = breakout_daily.copy()
        df.index = pd.bdate_range("2026-09-15", periods=len(df), freq="B")
        df.index = df.index[:-1].append(
            pd.DatetimeIndex([pd.Timestamp("2026-11-03")])
        )
        df = df.sort_index()
        df["volume"] = df["volume"].astype("int64") + 600_000
        result = evaluate_filter_d(
            daily=df,
            weekly=bullish_then_flat_weekly,
            ticker="AAPL",
            config=strategy_config,
            breakout_date=pd.Timestamp("2026-11-03"),
            macro_calendar=loaded_macro_calendar,
            macro_report=fresh_macro_report,
            earnings_lookup=lambda _: date(2026, 12, 31),
            entry_pct_above_close=0.005,
            stop_pct_below_close=0.025,
        )
        assert result.sub_results["d6"] is False
        assert result.details["d6"]["blocking_event"]["type"] == "ELECTION"

    # -------- Bucket C — D1 short weekly + D4 short daily --------
    def test_d1_passes_with_short_weekly_history(
        self,
        strategy_config: StrategyConfig,
        breakout_daily: pd.DataFrame,
        loaded_macro_calendar,
        fresh_macro_report: MacroFreshnessReport,
    ) -> None:
        """5-bar weekly < 7 bars needed ⇒ FAIL-OPEN ``no climax``."""
        weekly = self._weekly_n_bars([100.0, 101.0, 102.0, 103.0, 104.0])
        df = breakout_daily.copy()
        df["volume"] = df["volume"].astype("int64") + 600_000
        result = evaluate_filter_d(
            daily=df,
            weekly=weekly,
            ticker="AAPL",
            config=strategy_config,
            breakout_date=df.index[-1],
            macro_calendar=loaded_macro_calendar,
            macro_report=fresh_macro_report,
            earnings_lookup=lambda _: date(2026, 12, 31),
            entry_pct_above_close=0.005,
            stop_pct_below_close=0.025,
        )
        assert result.sub_results["d1"] is True

    def test_d4_fails_with_short_daily_history(
        self,
        strategy_config: StrategyConfig,
        bullish_then_flat_weekly: pd.DataFrame,
        loaded_macro_calendar,
        fresh_macro_report: MacroFreshnessReport,
    ) -> None:
        """15-bar daily < 21 ⇒ ``_avg_volume_20d`` returns None ⇒ D4 False.

        Note: ``evaluate_filter_d`` does NOT call ``_build_breakout_candle``
        (which would raise ValueError below 21 bars), so the short daily
        path is exclusively a D4/D5 concern in the public API.
        """
        n = 15
        idx = pd.bdate_range("2025-04-01", periods=n, freq="B")
        closes = [100.0] * n
        daily = pd.DataFrame(
            {
                "open": closes,
                "high": [c + 0.5 for c in closes],
                "low": [c - 0.5 for c in closes],
                "close": closes,
                "volume": [1_000_000] * n,
            },
            index=idx,
        )
        result = evaluate_filter_d(
            daily=daily,
            weekly=bullish_then_flat_weekly,
            ticker="AAPL",
            config=strategy_config,
            breakout_date=daily.index[-1],
            macro_calendar=loaded_macro_calendar,
            macro_report=fresh_macro_report,
            earnings_lookup=lambda _: date(2026, 12, 31),
            entry_pct_above_close=0.005,
            stop_pct_below_close=0.025,
        )
        assert result.sub_results["d4"] is False
        assert result.details["d4"]["avg_vol_20d"] is None
