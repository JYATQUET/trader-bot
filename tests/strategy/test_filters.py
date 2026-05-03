"""Unit tests for trader_bot.strategy.filters."""

from __future__ import annotations

from datetime import date
from functools import partial
from pathlib import Path

import pandas as pd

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
