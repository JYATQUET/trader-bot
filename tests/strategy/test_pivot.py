"""Tests for trader_bot.strategy.pivot — design v5 (8 cases).

The 8 fixtures committed under ``tests/fixtures/pivot/`` are produced
by ``scripts/build_pivot_fixtures.py`` (yfinance, weekly OHLCV,
adjusted prices). Each test asserts:

* The pivot value (or `None`) per design v5 §7, with ±1.5 % tolerance.
* The diagnostic fields (``weeks_since_last_touch``,
  ``cluster_size_pre_collapse``, ``swing_order_k_used``,
  ``touch_statuses``) are populated and sane.

Cases 1, 2, 6 and 7 expect ``None`` (pedagogical anchors); cases 1bis,
3, 4, 5 expect a numerical pivot value validated by the owner on
TradingView (or revised in round 5/5bis).

Case 7 also runs ``evaluate_filter_c`` to anchor the design's
"Already-broken pivot policy / Detection scope" — but because the
detector now correctly returns ``None`` (no actionable pivot at MSFT
2024-01-26 once Nov 2023+ bars are inside the window), the test
verifies that absence-of-signal is the design-correct outcome.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from trader_bot.strategy.pivot import detect_pivot_horizontal
from trader_bot.strategy.types import Pivot

FIXTURE_DIR = Path("tests/fixtures/pivot")
TOLERANCE_PCT = 0.015  # ±1.5 % per design v5 §7 (Option G)


def _load(slug: str) -> pd.DataFrame:
    return pd.read_parquet(FIXTURE_DIR / f"{slug}.parquet")


def _detect(
    slug: str,
    *,
    side: str,
    lookback_weeks: int = 26,
    min_touches: int = 2,
    max_spread_pct: float | None = None,
    min_separation_weeks: int | None = None,
) -> tuple[Pivot | None, pd.DataFrame, float]:
    """Run the detector with the strategy's locked B3 / A3 defaults."""
    df = _load(slug)
    if max_spread_pct is None:
        max_spread_pct = 0.020 if side == "bearish" else 0.015
    if min_separation_weeks is None:
        min_separation_weeks = 3 if side == "bearish" else 5
    current_close = float(df["close"].iloc[-1])
    pivot = detect_pivot_horizontal(
        df,
        lookback_weeks=lookback_weeks,
        min_touches=min_touches,
        max_spread_pct=max_spread_pct,
        min_separation_weeks=min_separation_weeks,
        side=side,  # type: ignore[arg-type]
        current_close=current_close,
    )
    return pivot, df, current_close


def _assert_within_tolerance(
    pivot: Pivot | None, expected: float, *, tolerance: float = TOLERANCE_PCT
) -> None:
    assert pivot is not None, "expected a pivot, got None"
    err = abs(pivot.value - expected) / expected
    assert err <= tolerance, (
        f"pivot value {pivot.value:.4f} drifted {err:.4%} from expected "
        f"{expected:.4f} (tolerance {tolerance:.2%})"
    )


def _assert_diagnostics_populated(pivot: Pivot) -> None:
    """Sanity-check the v5 diagnostic surface."""
    assert pivot.spread_pct >= 0.0
    assert pivot.weeks_since_last_touch >= 0
    assert pivot.swing_order_k_used >= 1
    assert pivot.cluster_size_pre_collapse >= len(pivot.touches)
    assert len(pivot.touch_statuses) == len(pivot.touches), (
        "touch_statuses must be aligned with touches"
    )
    assert all(s in {"confirmed", "tentative_right_edge"} for s in pivot.touch_statuses)
    # Locked v5 §1: at least one confirmed touch per pivot.
    assert "confirmed" in pivot.touch_statuses, (
        "pivot must contain at least one confirmed touch"
    )


# ===========================================================================
# Case 1 — AAPL 2020-07-31 → None (pedagogical, left-edge buffer + V-recovery)
# ===========================================================================
class TestCase1AaplPedagogicalNone:
    def test_returns_none_due_to_window_edge_effects(self) -> None:
        pivot, _, _ = _detect("case_1_aapl_2020_07_31", side="bullish")
        assert pivot is None, (
            "AAPL 2020-07-31 must return None — the pre-COVID Feb peak is at "
            "idx 1 (left-edge buffer) and the post-COVID recovery to the "
            "as-of date is monotonic. Pedagogical anchor for design v5 §7."
        )


# ===========================================================================
# Case 1bis — AAPL 2020-12-18 → ~$122.11 (TV-validated $122.27, cup-and-handle)
# ===========================================================================
class TestCase1bisAapl:
    EXPECTED = 122.27  # TV trace by owner

    def test_pivot_value(self) -> None:
        pivot, _, _ = _detect("case_1bis_aapl_2020_12_18", side="bullish")
        _assert_within_tolerance(pivot, self.EXPECTED)

    def test_diagnostics(self) -> None:
        pivot, _, _ = _detect("case_1bis_aapl_2020_12_18", side="bullish")
        assert pivot is not None
        _assert_diagnostics_populated(pivot)
        # Cup-and-handle: 2 touches, one confirmed (Oct), one right-edge tentative (Dec).
        assert len(pivot.touches) == 2
        assert "tentative_right_edge" in pivot.touch_statuses


# ===========================================================================
# Case 2 — NVDA 2024-02-09 → None (Q-pivot-tf pedagogical anchor)
# ===========================================================================
class TestCase2NvdaWeeklyOnly:
    def test_returns_none_daily_only_pivot(self) -> None:
        pivot, _, _ = _detect("case_2_nvda_2024_02_09", side="bullish")
        assert pivot is None, (
            "NVDA 2024-02-09 must return None: a daily-visible ~$72 pivot "
            "does NOT qualify in weekly (touches < min_separation_weeks=5). "
            "Anchor for the locked Q-pivot-tf decision (CLAUDE.md)."
        )


# ===========================================================================
# Case 3 — MSFT 2023-10-31 → ~$341.87 (round-5 revised)
# ===========================================================================
class TestCase3Msft:
    EXPECTED = 341.87  # round-5 revision (TV approx $331 was visual range)

    def test_pivot_value(self) -> None:
        pivot, _, _ = _detect("case_3_msft_2023_10_31", side="bullish")
        _assert_within_tolerance(pivot, self.EXPECTED)

    def test_diagnostics_include_right_edge_tentative(self) -> None:
        pivot, _, _ = _detect("case_3_msft_2023_10_31", side="bullish")
        assert pivot is not None
        _assert_diagnostics_populated(pivot)
        # Cluster Jun 16 (confirmed) + Oct 27 (tentative right-edge).
        assert "tentative_right_edge" in pivot.touch_statuses
        assert "confirmed" in pivot.touch_statuses


# ===========================================================================
# Case 4 — TSLA 2022-12-15 → ~$314.23 (Detection scope, Option F)
# ===========================================================================
class TestCase4Tsla:
    EXPECTED = 314.23

    def test_pivot_value_in_bear_market(self) -> None:
        """Detection is purely geometrical (design v5 §5 — Option F).
        The bear-market context is filtered downstream by B1c."""
        pivot, _, _ = _detect("case_4_tsla_2022_12_15", side="bullish")
        _assert_within_tolerance(pivot, self.EXPECTED)

    def test_two_confirmed_touches(self) -> None:
        pivot, _, _ = _detect("case_4_tsla_2022_12_15", side="bullish")
        assert pivot is not None
        _assert_diagnostics_populated(pivot)
        assert len(pivot.touches) == 2
        # Both touches confirmed (Aug 19 + Sept 23 2022, exactly 5 weeks apart).
        assert pivot.touch_statuses == ("confirmed", "confirmed")


# ===========================================================================
# Case 5 — ^GSPC 2022-04-29 → ~$4 119 (A3 bearish, round 5bis revision)
# ===========================================================================
class TestCase5GspcBearish:
    EXPECTED = 4119.46  # round 5bis: most-recently-broken support

    def test_pivot_value_a3_bearish(self) -> None:
        """A3 returns the most-recently-broken support (the actionable
        signal for "support broken in the last 8 weeks"), not the older
        Dec 2021 pivot at $4 513 which is at the edge of the 8-week
        window."""
        pivot, _, _ = _detect(
            "case_5_gspc_2022_04_29", side="bearish", min_separation_weeks=3
        )
        _assert_within_tolerance(pivot, self.EXPECTED)

    def test_diagnostics(self) -> None:
        pivot, _, _ = _detect(
            "case_5_gspc_2022_04_29", side="bearish", min_separation_weeks=3
        )
        assert pivot is not None
        _assert_diagnostics_populated(pivot)
        assert pivot.side == "bearish"


# ===========================================================================
# Case 6 — NVDA 2024-03-08 → None (hyper-trend, no horizontal base)
# ===========================================================================
class TestCase6NvdaHyperTrend:
    def test_returns_none_in_pure_trend(self) -> None:
        pivot, _, _ = _detect("case_6_nvda_2024_03_08", side="bullish")
        assert pivot is None, (
            "NVDA 2024-03-08 must return None — hyper-trend mode without "
            "horizontal consolidation in the 26-w window."
        )


# ===========================================================================
# Case 7 — MSFT 2024-01-26 → None (already-broken pivot vanished)
# ===========================================================================
class TestCase7MsftAlreadyBroken:
    def test_returns_none_after_breakout_invalidates_swings(self) -> None:
        """Round-5 redefinition: once price ran from $339 (late-Oct 2023)
        through $400 (Jan 2024), the late-October highs are no longer
        swings — Nov 2023 bars are strictly higher, breaking the right-
        side strict comparison even with Option B (because Nov bars are
        inside the window, not at the right edge). Absence-of-signal IS
        the test for the "Already-broken pivot policy" (§5).
        """
        pivot, _, _ = _detect("case_7_msft_2024_01_26", side="bullish")
        assert pivot is None, (
            "MSFT 2024-01-26 must return None — the post-breakout window "
            "doesn't contain a swing cluster matching the previous pivot."
        )


# ===========================================================================
# Cross-cutting tests
# ===========================================================================
class TestSortKeyAndConfirmedRequirement:
    def test_at_least_one_confirmed_touch_invariant_holds_on_all_pivots(
        self,
    ) -> None:
        """Locked v5 §1: every returned pivot must have ≥ 1 confirmed touch."""
        for slug, side, sep in [
            ("case_1bis_aapl_2020_12_18", "bullish", 5),
            ("case_3_msft_2023_10_31", "bullish", 5),
            ("case_4_tsla_2022_12_15", "bullish", 5),
            ("case_5_gspc_2022_04_29", "bearish", 3),
        ]:
            pivot, _, _ = _detect(slug, side=side, min_separation_weeks=sep)
            assert pivot is not None, f"{slug} should return a pivot"
            assert "confirmed" in pivot.touch_statuses, (
                f"{slug} returned a pivot whose touches are all tentative — "
                "violates the locked v5 §1 invariant."
            )


class TestInputValidation:
    @pytest.mark.parametrize(
        ("kwargs", "msg"),
        [
            ({"min_touches": 0}, "min_touches must be >= 1"),
            ({"max_spread_pct": 0.0}, "max_spread_pct must be in"),
            ({"max_spread_pct": 1.0}, "max_spread_pct must be in"),
            ({"swing_order_k": 0}, "swing_order_k must be >= 1"),
            ({"side": "sideways"}, "side must be"),
        ],
    )
    def test_invalid_args_raise(self, kwargs: dict, msg: str) -> None:
        df = _load("case_4_tsla_2022_12_15")
        defaults = {
            "lookback_weeks": 26,
            "min_touches": 2,
            "max_spread_pct": 0.015,
            "min_separation_weeks": 5,
            "side": "bullish",
        }
        defaults.update(kwargs)
        with pytest.raises(ValueError, match=msg):
            detect_pivot_horizontal(df, **defaults)

    def test_insufficient_history_returns_none(self) -> None:
        df = _load("case_4_tsla_2022_12_15").head(10)
        out = detect_pivot_horizontal(
            df,
            lookback_weeks=26,
            min_touches=2,
            max_spread_pct=0.015,
            min_separation_weeks=5,
            side="bullish",
        )
        assert out is None

    def test_missing_price_column_raises(self) -> None:
        df = _load("case_4_tsla_2022_12_15").drop(columns=["high"])
        with pytest.raises(ValueError, match="missing required column"):
            detect_pivot_horizontal(
                df,
                lookback_weeks=26,
                min_touches=2,
                max_spread_pct=0.015,
                min_separation_weeks=5,
                side="bullish",
            )


class TestTiebreakWithCurrentClose:
    """Cover the tie-break #4 logic explicitly (preferred-side wins)."""

    def test_current_close_none_does_not_alter_ranking(self) -> None:
        # Same fixture, with and without current_close — equal-priority
        # candidates should still pick the same top one (recency dominates).
        with_cc, _, _cur = _detect("case_4_tsla_2022_12_15", side="bullish")
        df = _load("case_4_tsla_2022_12_15")
        without_cc = detect_pivot_horizontal(
            df,
            lookback_weeks=26,
            min_touches=2,
            max_spread_pct=0.015,
            min_separation_weeks=5,
            side="bullish",
            current_close=None,
        )
        assert with_cc == without_cc


class TestDeterminism:
    @pytest.mark.parametrize(
        "slug,side,sep",
        [
            ("case_1bis_aapl_2020_12_18", "bullish", 5),
            ("case_3_msft_2023_10_31", "bullish", 5),
            ("case_4_tsla_2022_12_15", "bullish", 5),
            ("case_5_gspc_2022_04_29", "bearish", 3),
        ],
    )
    def test_repeated_calls_yield_identical_pivot(
        self, slug: str, side: str, sep: int
    ) -> None:
        first, _, _ = _detect(slug, side=side, min_separation_weeks=sep)
        second, _, _ = _detect(slug, side=side, min_separation_weeks=sep)
        assert first == second


# ===========================================================================
# Audit N+3 — coverage gap fixes (Bucket B + C, see docs/audits/audit_pivot.md)
# ===========================================================================
# Synthetic in-memory weekly fixtures only — no new parquets per §13.
# ---------------------------------------------------------------------------
def _build_weekly_synthetic(
    highs: list[float],
    *,
    lows: list[float] | None = None,
    closes: list[float] | None = None,
    start: str = "2025-01-03",
) -> pd.DataFrame:
    """Build a synthetic weekly OHLCV DataFrame for audit-N3 tests.

    Defaults: ``low = high - 2``, ``close = (high+low)/2``, ``open = close``.
    Index is a strict ``W-FRI`` range starting at ``start``.
    """
    n = len(highs)
    idx = pd.date_range(start, periods=n, freq="W-FRI")
    if lows is None:
        lows = [h - 2.0 for h in highs]
    if closes is None:
        closes = [(h + lo) / 2 for h, lo in zip(highs, lows, strict=True)]
    opens = list(closes)
    return pd.DataFrame(
        {
            "open": opens,
            "high": highs,
            "low": lows,
            "close": closes,
            "volume": [1_000_000] * n,
        },
        index=idx,
    )


class TestNaNGuardsAuditN3:
    """Bucket C — `_detect_swings` NaN guards (lines 203, 206, 221)."""

    def test_left_window_nan_skips_swing(self) -> None:
        """l. 202-203: NaN in the left window of a candidate swing position
        triggers ``continue`` — the swing is not detected."""
        n = 30
        highs = [98.0] * n
        highs[3] = float("nan")  # in left window of position 5
        highs[5] = 100.0  # would-be swing if left were valid
        weekly = _build_weekly_synthetic(highs)
        result = detect_pivot_horizontal(
            weekly,
            lookback_weeks=30,
            min_touches=1,
            max_spread_pct=0.05,
            min_separation_weeks=1,
            side="bullish",
            swing_order_k=2,
        )
        # No swing detected anywhere ⇒ no pivot.
        assert result is None

    def test_center_value_nan_skips_swing(self) -> None:
        """l. 205-206: NaN at the candidate center triggers ``continue``."""
        n = 30
        highs = [98.0] * n
        highs[5] = float("nan")
        weekly = _build_weekly_synthetic(highs)
        result = detect_pivot_horizontal(
            weekly,
            lookback_weeks=30,
            min_touches=1,
            max_spread_pct=0.05,
            min_separation_weeks=1,
            side="bullish",
            swing_order_k=2,
        )
        assert result is None

    def test_right_window_nan_skips_swing(self) -> None:
        """l. 220-221: NaN in the (full) right window of a swing position
        triggers ``continue`` — note position must NOT be at the right edge
        (``has_full_right`` True), otherwise the right constraint is
        relaxed entirely (status ``tentative_right_edge``)."""
        n = 30
        highs = [98.0] * n
        highs[5] = 100.0  # would-be swing
        highs[6] = float("nan")  # in right window of position 5
        weekly = _build_weekly_synthetic(highs)
        result = detect_pivot_horizontal(
            weekly,
            lookback_weeks=30,
            min_touches=1,
            max_spread_pct=0.05,
            min_separation_weeks=1,
            side="bullish",
            swing_order_k=2,
        )
        assert result is None


class TestOutlierLoggingAuditN3:
    """Bucket B — outlier swing warning (lines 237-238)."""

    def test_outlier_swing_emits_warning(self, monkeypatch) -> None:
        """l. 237-238: a swing with ``ratio > OUTLIER_RATIO`` (vs window
        median) emits a warning. ``OUTLIER_RATIO`` is monkeypatched (not
        modified in source) and a single extreme high is injected.
        """
        from unittest.mock import MagicMock

        from trader_bot.strategy import pivot as pivot_mod

        # Lower OUTLIER_RATIO via monkeypatch so a moderate outlier triggers.
        monkeypatch.setattr(pivot_mod, "OUTLIER_RATIO", 1.5)
        mock_logger = MagicMock()
        monkeypatch.setattr(pivot_mod, "logger", mock_logger)

        # 30 weekly bars: 29 with high=100, 1 spike at 250 (ratio 2.5 > 1.5).
        n = 30
        highs = [100.0] * n
        highs[15] = 250.0  # mid-window so it has full neighbours ⇒ confirmed swing
        weekly = _build_weekly_synthetic(highs, lows=[h - 1.0 for h in highs])

        detect_pivot_horizontal(
            weekly,
            lookback_weeks=30,
            min_touches=1,
            max_spread_pct=0.10,
            min_separation_weeks=1,
            side="bullish",
            swing_order_k=2,
        )
        # At least one warning must include the outlier signature.
        warning_calls = [
            c.args[0]
            for c in mock_logger.warning.call_args_list
            if c.args and "outlier swing" in str(c.args[0])
        ]
        assert warning_calls, (
            f"expected an 'outlier swing' warning, got {mock_logger.warning.call_args_list}"
        )


class TestStructuralFiltersAuditN3:
    """Bucket B — `_build_candidates` post-collapse filters (lines 309, 316)."""

    def test_all_tentative_right_edge_cluster_rejected(self) -> None:
        """l. 308-309: a cluster whose all members are ``tentative_right_edge``
        (locked v5 §1: at least one ``confirmed`` touch required) is rejected.

        Construction: only the last 2 bars (positions n-2, n-1 with k=2)
        produce strict-greater-than-left swings, both at the right edge ⇒
        both ``tentative_right_edge``. They cluster together (gap ~1 %)
        and survive collapse (separation 7 days < 7 * min_separation_weeks=7
        is False at boundary, so use min_separation_weeks=1 ⇒ < 7 days
        threshold ⇒ adjacent W-FRI bars at exactly 7 days do NOT collapse).
        """
        n = 30
        highs = [100.0] * (n - 2) + [101.0, 102.0]
        weekly = _build_weekly_synthetic(highs)
        result = detect_pivot_horizontal(
            weekly,
            lookback_weeks=30,
            min_touches=2,
            max_spread_pct=0.05,
            min_separation_weeks=1,  # adjacent W-FRI bars stay distinct
            side="bullish",
            swing_order_k=2,
        )
        # All-tentative cluster filtered ⇒ no pivot.
        assert result is None

    def test_chain_cluster_broken_into_multiple_clusters_option_a(self) -> None:
        """DEC-047 module 42 / RFC-4 Option A — chain effect broken.

        Pre-fix : greedy ``ref = max(cluster_values)`` joined all 4
        swings [100, 104, 108, 113] into 1 cluster (each consecutive
        gap < 5 %, cumulative spread 12 %) which then got rejected
        downstream by ``_build_candidates`` (spread > max_spread_pct).
        Test asserted ``result is None``.

        Post-fix Option A : greedy anchors at ``clusters[-1][0]``
        (first swing). Same swings split into multiple clusters
        (e.g. [100, 104] + [108, 113]) where each cluster has spread
        within ``max_spread_pct``. ``_build_candidates`` keeps the
        valid candidate(s) → **pivot returned** (most recent cluster
        wins via tie-break sort).
        """
        n = 30
        highs = [99.0] * n
        highs[10] = 100.0
        highs[14] = 104.0
        highs[18] = 108.0
        highs[22] = 113.0
        weekly = _build_weekly_synthetic(highs)
        result = detect_pivot_horizontal(
            weekly,
            lookback_weeks=30,
            min_touches=2,
            max_spread_pct=0.05,
            min_separation_weeks=3,
            side="bullish",
            swing_order_k=2,
        )
        # Post-fix Option A : multi-cluster split → valid pivot
        # detected (vs None pre-fix chain effect rejection).
        assert result is not None
        # The winning cluster contains at most 2 touches with spread
        # ≤ 5 % around the anchor.
        touch_values = [t[1] for t in result.touches]
        spread = (max(touch_values) - min(touch_values)) / min(
            touch_values,
        )
        assert spread <= 0.05


class TestStaleAndStatusAuditN3:
    """Bucket B — stale pivot info log (l. 320) + status inheritance wrap (l. 372)."""

    def test_stale_pivot_emits_info_log(self, monkeypatch) -> None:
        """l. 319-320: a pivot whose last touch is > 20 weeks before
        ``last_window_ts`` triggers ``logger.info(...)``."""
        from unittest.mock import MagicMock

        from trader_bot.strategy import pivot as pivot_mod

        mock_logger = MagicMock()
        monkeypatch.setattr(pivot_mod, "logger", mock_logger)

        n = 30
        highs = [98.0] * n
        # Two confirmed touches early in the window, no later swings.
        highs[3] = 100.0  # bar 3
        highs[7] = 100.0  # bar 7 — separated by 4 weeks (> min_separation_weeks=3)
        weekly = _build_weekly_synthetic(highs)
        result = detect_pivot_horizontal(
            weekly,
            lookback_weeks=30,
            min_touches=2,
            max_spread_pct=0.05,
            min_separation_weeks=3,
            side="bullish",
            swing_order_k=2,
        )
        # Pivot should be detected (2 confirmed touches at value 100).
        assert result is not None
        # weeks_since_last_touch = (bar29 - bar7) // 7 = 22 weeks
        assert result.weeks_since_last_touch > 20
        info_calls = [
            c.args[0]
            for c in mock_logger.info.call_args_list
            if c.args and "stale pivot" in str(c.args[0])
        ]
        assert info_calls, (
            f"expected a 'stale pivot' info log, got {mock_logger.info.call_args_list}"
        )

    def test_status_inheritance_wraps_kept_swing_when_bucket_has_confirmed_member(
        self,
    ) -> None:
        """l. 371-372: in `_collapse_close_in_time`, if the bucket contains
        a mix of ``confirmed`` + ``tentative_right_edge`` and the kept
        (most-extreme) swing is the tentative one, ``bucket_status`` is
        ``confirmed`` (any) and the kept swing is wrapped in a new
        ``_Swing`` with the inherited status.

        Construction (bullish, k=2, n=30):
        - bar 26 confirmed @ value=100 (full neighbours, left/right ≤ 100)
        - bar 29 tentative_right_edge @ value=102 (right relaxed)
        - distance 21 days, ``min_separation_weeks=4`` ⇒ < 28 days ⇒
          same bucket
        - kept = max(bucket, key=value) = bar 29 @ 102 (tentative)
        - bucket_status = "confirmed" (any) ⇒ mismatch ⇒ wrap kept with
          status="confirmed"
        - resulting Pivot has touch_statuses == ("confirmed",) and
          touches[0][1] == 102.0
        """
        n = 30
        highs = [98.0] * n
        highs[26] = 100.0  # confirmed (right neighbours 27, 28 are 98 ≤ 100)
        highs[29] = 102.0  # tentative_right_edge (only left checked)
        # Make sure highs[27], highs[28] stay 98 to keep bar 26 confirmed
        # AND keep bar 29 left valid (highs[27,28]=98 < 102).
        weekly = _build_weekly_synthetic(highs)
        result = detect_pivot_horizontal(
            weekly,
            lookback_weeks=30,
            min_touches=1,
            max_spread_pct=0.05,
            min_separation_weeks=4,  # 28 days threshold ⇒ 21-day gap collapses
            side="bullish",
            swing_order_k=2,
        )
        assert result is not None
        # Single touch (the wrapped tentative kept) — value should be 102.0
        assert result.touches[0][1] == pytest.approx(102.0)
        # Inherited "confirmed" status proves the wrap path was taken.
        assert result.touch_statuses == ("confirmed",)
