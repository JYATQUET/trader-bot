"""Unit tests for trader_bot.strategy.regimes (v1.2 — gain_r-based HYPER).

22 tests per ``docs/brief_regimes_v1.2.md`` §7:
- 5 tests on ``amplitude_r`` helper
- 5 tests on ``gain_r`` helper (new in v1.2)
- 12 tests on the public ``detect_regime`` function

Synthetic fixtures only — Q5 §10 anchors (NVDA / ENPH / AAPL) are
reserved for manual TV validation by the owner, not for unit tests.

Brief setup adjustments (documented per test): three of the brief's
detect_regime cases (#15, #16, #19) had numerical setups that collide
with algebraic invariants of the metrics (``gain_r ≤ amp_R(4)`` and
``amp_R(N1) ≤ amp_R(N2)`` for ``N1 < N2``). The brief grants the
implementer leeway: "L'agent ajustera les valeurs précises". Each
adjusted test preserves the *intent* (which branch is exercised);
adjusted values are explained in the test docstrings.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from trader_bot.strategy.regimes import amplitude_r, detect_regime, gain_r
from trader_bot.strategy.types import Regime, RegimeThresholds


# ---------------------------------------------------------------------------
# Fixture factory + threshold helper
# ---------------------------------------------------------------------------
def _make_weekly(
    rows: list[tuple[float, float, float, float]],
    *,
    start: str = "2025-01-03",
) -> pd.DataFrame:
    """Build a weekly OHLCV DataFrame from explicit ``(open, high, low, close)``
    tuples, indexed by Friday timestamps. ``rows[0]`` is the oldest week.
    """
    n = len(rows)
    idx = pd.date_range(start=start, periods=n, freq="W-FRI")
    return pd.DataFrame(
        {
            "open": [r[0] for r in rows],
            "high": [r[1] for r in rows],
            "low": [r[2] for r in rows],
            "close": [r[3] for r in rows],
            "volume": np.full(n, 1_000_000, dtype="int64"),
        },
        index=idx,
    )


def _default_thresholds() -> RegimeThresholds:
    """The locked default thresholds (matches YAML/Pydantic defaults)."""
    return RegimeThresholds(
        hyper_climax_amp_3w=4.5,
        hyper_climax_bar_threshold_r=3.0,
        hyper_climax_gain_2w=4.5,
        climax_amp_4w=3.5,
    )


# ===========================================================================
# 7.1 — amplitude_r (5 tests)
# ===========================================================================
class TestAmplitudeR:
    def test_nominal(self) -> None:
        # 5 bars, n=3 last bars: highs=[101, 100, 99], lows=[97, 96, 95]
        # max=101, min=95, R=2 → (101-95)/2 = 3.0
        bars = _make_weekly(
            [
                (100.0, 102.0, 97.0, 100.0),  # T-4
                (100.0, 102.0, 97.0, 99.0),   # T-3
                (98.0, 101.0, 97.0, 99.0),    # T-2
                (99.0, 100.0, 96.0, 98.0),    # T-1
                (98.0, 99.0, 95.0, 96.0),     # T
            ]
        )
        assert amplitude_r(bars, n=3, r_initial=2.0) == pytest.approx(3.0)

    def test_n_equals_one(self) -> None:
        # Single bar: high=110, low=100, R=2 → 5.0
        bars = _make_weekly([(105.0, 110.0, 100.0, 108.0)])
        assert amplitude_r(bars, n=1, r_initial=2.0) == pytest.approx(5.0)

    def test_invalid_r_initial(self) -> None:
        bars = _make_weekly([(100.0, 105.0, 95.0, 100.0)])
        with pytest.raises(ValueError, match=r"r_initial must be > 0"):
            amplitude_r(bars, n=1, r_initial=0.0)
        with pytest.raises(ValueError, match=r"r_initial must be > 0"):
            amplitude_r(bars, n=1, r_initial=-1.0)

    def test_invalid_n(self) -> None:
        bars = _make_weekly([(100.0, 105.0, 95.0, 100.0)])
        with pytest.raises(ValueError, match=r"N must be >= 1"):
            amplitude_r(bars, n=0, r_initial=1.0)

    def test_insufficient_history(self) -> None:
        bars = _make_weekly(
            [
                (100.0, 105.0, 95.0, 100.0),
                (100.0, 105.0, 95.0, 100.0),
                (100.0, 105.0, 95.0, 100.0),
            ]
        )
        with pytest.raises(ValueError, match=r"need >= 4"):
            amplitude_r(bars, n=4, r_initial=1.0)


# ===========================================================================
# 7.2 — gain_r (5 tests, new in v1.2)
# ===========================================================================
class TestGainR:
    def test_positive_gain(self) -> None:
        # close[T-3]=100, close[T-1]=110, R=2, n=2, offset=-1 → 5.0
        bars = _make_weekly(
            [
                (100.0, 101.0, 99.0, 100.0),   # T-3
                (100.0, 105.0, 99.0, 105.0),   # T-2
                (105.0, 111.0, 104.0, 110.0),  # T-1
                (110.0, 112.0, 108.0, 109.0),  # T
            ]
        )
        assert gain_r(bars, n=2, r_initial=2.0, ending_offset=-1) == pytest.approx(5.0)

    def test_negative_gain(self) -> None:
        # close[T-3]=110, close[T-1]=100, R=2 → -5.0
        bars = _make_weekly(
            [
                (110.0, 112.0, 108.0, 110.0),  # T-3
                (110.0, 110.0, 100.0, 105.0),  # T-2
                (105.0, 105.0, 95.0, 100.0),   # T-1
                (100.0, 102.0, 95.0, 96.0),    # T
            ]
        )
        assert gain_r(bars, n=2, r_initial=2.0, ending_offset=-1) == pytest.approx(-5.0)

    def test_zero_gain(self) -> None:
        bars = _make_weekly(
            [
                (100.0, 102.0, 99.0, 100.0),   # T-3
                (100.0, 105.0, 99.0, 102.0),   # T-2
                (102.0, 104.0, 99.0, 100.0),   # T-1
                (100.0, 101.0, 98.0, 99.0),    # T
            ]
        )
        assert gain_r(bars, n=2, r_initial=1.0, ending_offset=-1) == pytest.approx(0.0)

    def test_offset_zero_default(self) -> None:
        # close[T-N]=close[T-2]=100, close[T]=110, R=2, n=2 → 5.0
        bars = _make_weekly(
            [
                (95.0, 96.0, 94.0, 95.0),       # T-3 (irrelevant for offset=0)
                (100.0, 102.0, 99.0, 100.0),    # T-2
                (100.0, 108.0, 99.0, 105.0),    # T-1
                (105.0, 112.0, 104.0, 110.0),   # T
            ]
        )
        assert gain_r(bars, n=2, r_initial=2.0) == pytest.approx(5.0)
        # Explicit offset=0 must match the default.
        assert gain_r(bars, n=2, r_initial=2.0, ending_offset=0) == pytest.approx(5.0)

    def test_insufficient_history(self) -> None:
        # Need N + 1 + |offset| = 2 + 1 + 1 = 4 bars; have 3.
        bars = _make_weekly(
            [
                (100.0, 102.0, 99.0, 100.0),
                (100.0, 105.0, 99.0, 102.0),
                (102.0, 104.0, 99.0, 100.0),
            ]
        )
        with pytest.raises(ValueError, match=r"need >= 4"):
            gain_r(bars, n=2, r_initial=1.0, ending_offset=-1)

    def test_invalid_r_initial(self) -> None:
        bars = _make_weekly([(100.0, 105.0, 95.0, 100.0)] * 4)
        with pytest.raises(ValueError, match=r"r_initial must be > 0"):
            gain_r(bars, n=2, r_initial=0.0)

    def test_invalid_n(self) -> None:
        bars = _make_weekly([(100.0, 105.0, 95.0, 100.0)] * 4)
        with pytest.raises(ValueError, match=r"N must be >= 1"):
            gain_r(bars, n=0, r_initial=1.0)

    def test_invalid_ending_offset(self) -> None:
        bars = _make_weekly([(100.0, 105.0, 95.0, 100.0)] * 4)
        with pytest.raises(ValueError, match=r"ending_offset must be <= 0"):
            gain_r(bars, n=2, r_initial=1.0, ending_offset=1)


# ===========================================================================
# 7.3 — detect_regime (12 tests)
# ===========================================================================
class TestDetectRegime:
    """Brief §7.3 — twelve cases covering all branches and edges."""

    # -----------------------------------------------------------------
    # 11 — STAIRS nominal: amp_3≈2R, amp_4≈2.5R, bar_range≈1R
    # -----------------------------------------------------------------
    def test_stairs_nominal(self) -> None:
        bars = _make_weekly(
            [
                (99.0, 101.5, 99.0, 100.0),   # T-3 (extends amp_R(4) slightly)
                (100.0, 101.0, 99.5, 100.0),  # T-2
                (100.0, 101.0, 99.5, 100.0),  # T-1
                (100.0, 101.0, 100.0, 100.5), # T (range 1.0)
            ]
        )
        # amp_R(3) = 1.5, amp_R(4) = 2.5, bar_range = 1.0
        # gain_r(2, -1) = close(T-1) - close(T-3) = 100.0 - 100.0 = 0.0
        regime = detect_regime(
            weekly_history=bars, r_initial=1.0, thresholds=_default_thresholds()
        )
        assert regime == Regime.STAIRS

    # -----------------------------------------------------------------
    # 12 — CLIMAX nominal: amp_3≤4.5, amp_4 > 3.5
    # -----------------------------------------------------------------
    def test_climax_nominal(self) -> None:
        bars = _make_weekly(
            [
                (99.0, 101.0, 97.0, 99.0),     # T-3 (deeper low)
                (98.0, 99.0, 97.0, 98.0),      # T-2
                (98.0, 99.0, 97.0, 98.5),      # T-1
                (98.5, 100.0, 97.0, 99.0),     # T (range 3.0, NOT > 3.0)
            ]
        )
        # amp_R(3) = max(99, 99, 100) - min(97, 97, 97) = 3 ≤ 4.5
        # bar_range = 100 - 97 = 3.0 (not > 3.0 strict)
        # amp_R(4) = max(101, ...) - min(...) = 101 - 97 = 4 > 3.5
        regime = detect_regime(
            weekly_history=bars, r_initial=1.0, thresholds=_default_thresholds()
        )
        assert regime == Regime.CLIMAX

    # -----------------------------------------------------------------
    # 13 — HYPER branch 1 (amp_R(3) > 4.5)
    # -----------------------------------------------------------------
    def test_hyper_branch_1(self) -> None:
        bars = _make_weekly(
            [
                (100.0, 100.5, 99.5, 100.0),  # T-3
                (100.0, 104.0, 100.0, 103.0), # T-2
                (103.0, 105.0, 100.0, 104.0), # T-1
                (104.0, 105.0, 100.0, 104.0), # T
            ]
        )
        # amp_R(3) = max(104, 105, 105) - min(100, 100, 100) = 5 > 4.5 → HYPER
        regime = detect_regime(
            weekly_history=bars, r_initial=1.0, thresholds=_default_thresholds()
        )
        assert regime == Regime.HYPER_CLIMAX

    # -----------------------------------------------------------------
    # 14 — HYPER branch 2 ISOLATED (the proof-of-concept)
    # -----------------------------------------------------------------
    def test_hyper_branch_2_isolated(self) -> None:
        """Branch 2 fires while branch 1 stays inactive.

        Per brief v1.2 §7.3 lines 408-421, this is the load-bearing
        test: it proves that the gain_r rectification (vs amp_R) makes
        the compound branch genuinely discriminative, not subsumed by
        branch 1. Construction: T-3 close is far below the
        {T-2, T-1, T} window so gain_r(2, T-1) is large, but the
        {T-2, T-1, T} bars stay tight enough that amp_R(3) ≤ 4.5.
        """
        bars = _make_weekly(
            [
                (94.0, 96.0, 94.0, 95.0),       # T-3 (close below)
                (100.0, 101.0, 100.0, 100.5),   # T-2
                (100.5, 101.5, 100.0, 101.0),   # T-1
                (101.0, 104.0, 100.5, 103.5),   # T (range 3.5)
            ]
        )
        # amp_R(3) = max(101, 101.5, 104) - min(100, 100, 100.5) = 4.0 ≤ 4.5 ✓
        # bar_range_R(T) = 104 - 100.5 = 3.5 > 3 ✓
        # gain_r(2, -1) = close(T-1) - close(T-3) = 101 - 95 = 6.0 > 4.5 ✓
        # → HYPER via branch 2 ALONE (branch 1 does not fire)
        regime = detect_regime(
            weekly_history=bars, r_initial=1.0, thresholds=_default_thresholds()
        )
        assert regime == Regime.HYPER_CLIMAX
        # Sanity: confirm branch 1 truly didn't fire by recomputing amp_R(3).
        assert amplitude_r(bars, n=3, r_initial=1.0) <= 4.5

    # -----------------------------------------------------------------
    # 15 — bar_range OK but gain insufficient → STAIRS
    # -----------------------------------------------------------------
    def test_branch_2_partial_gain_insufficient(self) -> None:
        """bar_range > 3 (yes), gain ≤ 4.5 (yes — second conjunct fails) → not HYPER.

        Brief setup said ``gain=4`` with ``amp_R(4) ≤ 3.5``, but
        ``gain_r ≤ amp_R(4)`` algebraically (close-T-1 ≤ window-max-high,
        close-T-3 ≥ window-min-low) so ``gain ≤ 3.5`` here. We use
        ``gain = 3`` (clearly insufficient ≤ 4.5) with ``amp_R(4) = 3.5``
        exact; CLIMAX skipped via REG-Q1 strict ``>`` → STAIRS.
        """
        bars = _make_weekly(
            [
                (100.5, 101.0, 100.5, 100.5),  # T-3
                (100.5, 101.0, 100.5, 101.0),  # T-2
                (101.0, 104.0, 100.5, 103.5),  # T-1
                (103.5, 104.0, 100.5, 104.0),  # T (range 3.5)
            ]
        )
        # amp_R(3) = max(101, 104, 104) - min(100.5, 100.5, 100.5) = 3.5 ≤ 4.5
        # bar_range_R(T) = 104 - 100.5 = 3.5 > 3 ✓ (first conjunct vrai)
        # gain_r(2, -1) = close(T-1) - close(T-3) = 103.5 - 100.5 = 3.0 ≤ 4.5 ✗
        # amp_R(4) = max(101, 101, 104, 104) - min(100.5, 100.5, 100.5, 100.5) = 3.5
        #   → strict > 3.5 fails → not CLIMAX
        regime = detect_regime(
            weekly_history=bars, r_initial=1.0, thresholds=_default_thresholds()
        )
        assert regime == Regime.STAIRS

    # -----------------------------------------------------------------
    # 16 — gain OK but bar_range insufficient → CLIMAX (not STAIRS)
    # -----------------------------------------------------------------
    def test_branch_2_partial_bar_range_insufficient(self) -> None:
        """bar_range ≤ 3 (yes — first conjunct fails), gain > 4.5 (yes) → not HYPER.

        Brief setup said outcome STAIRS with ``amp_R(4) ≤ 3.5``, but
        ``gain > 4.5`` forces ``amp_R(4) ≥ gain > 4.5 > 3.5`` so
        CLIMAX fires by force. Outcome is CLIMAX, not STAIRS — the
        intent of the test (HYPER's branch 2 first conjunct fails) is
        preserved: HYPER does NOT fire.
        """
        bars = _make_weekly(
            [
                (95.0, 96.0, 94.0, 95.0),      # T-3 (close low)
                (100.0, 101.0, 99.0, 100.0),   # T-2
                (100.0, 101.0, 99.0, 100.5),   # T-1 (gain = 100.5 - 95 = 5.5)
                (100.5, 102.0, 100.0, 101.5),  # T (range 2.0 ≤ 3)
            ]
        )
        # bar_range_R(T) = 102 - 100 = 2.0 (not > 3) ✗ first conjunct
        # gain_r(2, -1) = close(T-1) - close(T-3) = 100.5 - 95 = 5.5 > 4.5 ✓
        # amp_R(3) = max(101, 101, 102) - min(99, 99, 100) = 3 ≤ 4.5 (no branch 1)
        # amp_R(4) = max(96, 101, 101, 102) - min(94, 99, 99, 100) = 8 > 3.5
        # → CLIMAX (branch 2 first conjunct false; branch 1 false; CLIMAX fires)
        regime = detect_regime(
            weekly_history=bars, r_initial=1.0, thresholds=_default_thresholds()
        )
        assert regime == Regime.CLIMAX
        assert regime != Regime.HYPER_CLIMAX  # the actual intent

    # -----------------------------------------------------------------
    # 17 — Negative gain (bearish) → not HYPER
    # -----------------------------------------------------------------
    def test_negative_gain_blocks_hyper(self) -> None:
        """A bearish gain (negative) cannot trigger HYPER's branch 2."""
        bars = _make_weekly(
            [
                (102.0, 102.5, 101.5, 102.0),  # T-3 (close above)
                (101.0, 101.5, 100.5, 101.0),  # T-2
                (100.0, 101.0, 100.0, 100.0),  # T-1 (gain = 100 - 102 = -2)
                (100.0, 103.5, 100.0, 103.0),  # T (range 3.5)
            ]
        )
        # bar_range_R(T) = 3.5 > 3 ✓
        # gain_r(2, -1) = 100 - 102 = -2 ≤ 4.5 (negative — second conjunct fails)
        # amp_R(3) = max(101.5, 101, 103.5) - min(100.5, 100, 100) = 3.5 ≤ 4.5
        # amp_R(4) = max(102.5, 101.5, 101, 103.5) - min(101.5, 100.5, 100, 100)
        #          = 103.5 - 100 = 3.5 ≤ 3.5 → not > 3.5 → not CLIMAX
        regime = detect_regime(
            weekly_history=bars, r_initial=1.0, thresholds=_default_thresholds()
        )
        assert regime == Regime.STAIRS

    # -----------------------------------------------------------------
    # 18 — Exact CLIMAX threshold (REG-Q1 strict): amp_R(4) = 3.5 → STAIRS
    # -----------------------------------------------------------------
    def test_exact_climax_threshold_yields_stairs(self) -> None:
        bars = _make_weekly(
            [
                (100.0, 101.5, 100.0, 101.0),  # T-3
                (101.0, 101.5, 100.0, 101.0),  # T-2
                (101.0, 101.5, 100.0, 101.0),  # T-1
                (101.0, 103.5, 100.0, 103.0),  # T
            ]
        )
        # amp_R(4) = 103.5 - 100 = 3.5 (exact). REG-Q1 strict > → not CLIMAX.
        # amp_R(3) = 103.5 - 100 = 3.5 ≤ 4.5
        # bar_range = 3.5 > 3, but gain_r = 101 - 101 = 0 ≤ 4.5 → not HYPER
        regime = detect_regime(
            weekly_history=bars, r_initial=1.0, thresholds=_default_thresholds()
        )
        assert regime == Regime.STAIRS

    # -----------------------------------------------------------------
    # 19 — Exact HYPER amp_3 threshold (REG-Q1 strict): amp_R(3) = 4.5 → CLIMAX
    # -----------------------------------------------------------------
    def test_exact_hyper_amp3_threshold_yields_climax(self) -> None:
        """amp_R(3) = 4.5 exactly → branch 1 strict ``>`` fails.

        Brief setup said ``amp_R(4) = 4`` but ``amp_R(4) ≥ amp_R(3) =
        4.5`` by monotonicity, so we use ``amp_R(4) = 4.5`` (T-3
        contained inside the {T-2, T-1, T} envelope). CLIMAX fires
        since 4.5 > 3.5.
        """
        bars = _make_weekly(
            [
                (98.0, 99.0, 98.0, 98.5),     # T-3 (high/low inside envelope)
                (98.0, 99.0, 96.0, 97.0),     # T-2 (low = 96 anchors min)
                (97.0, 100.0, 97.0, 99.0),    # T-1
                (99.0, 100.5, 98.5, 100.0),   # T
            ]
        )
        # amp_R(3) = max(99, 100, 100.5) - min(96, 97, 98.5) = 100.5 - 96 = 4.5 (exact)
        # REG-Q1 strict > 4.5 → branch 1 NO
        # bar_range = 100.5 - 98.5 = 2 ≤ 3 → branch 2 NO
        # amp_R(4) = max(99, 100, 100, 100.5) - min(98, 96, 97, 98.5) = 100.5 - 96 = 4.5
        #   → > 3.5 → CLIMAX
        regime = detect_regime(
            weekly_history=bars, r_initial=1.0, thresholds=_default_thresholds()
        )
        assert regime == Regime.CLIMAX

    # -----------------------------------------------------------------
    # 20 — HYPER takes priority over CLIMAX
    # -----------------------------------------------------------------
    def test_hyper_priority_over_climax(self) -> None:
        bars = _make_weekly(
            [
                (100.0, 100.5, 99.5, 100.0),  # T-3
                (100.0, 104.0, 100.0, 103.0), # T-2
                (103.0, 105.0, 100.0, 104.0), # T-1
                (104.0, 105.0, 100.0, 104.0), # T
            ]
        )
        # amp_R(3) = 5, amp_R(4) = 5 → both HYPER & CLIMAX would fire, HYPER wins.
        regime = detect_regime(
            weekly_history=bars, r_initial=1.0, thresholds=_default_thresholds()
        )
        assert regime == Regime.HYPER_CLIMAX

    # -----------------------------------------------------------------
    # 21a — detect_regime r_initial guard
    # -----------------------------------------------------------------
    def test_invalid_r_initial_raises(self) -> None:
        bars = _make_weekly(
            [(100.0, 102.0, 98.0, 100.0)] * 4
        )
        with pytest.raises(ValueError, match=r"r_initial must be > 0"):
            detect_regime(
                weekly_history=bars,
                r_initial=0.0,
                thresholds=_default_thresholds(),
            )

    # -----------------------------------------------------------------
    # 21 — Insufficient history → ValueError (REG-Q2)
    # -----------------------------------------------------------------
    def test_insufficient_history_raises(self) -> None:
        bars = _make_weekly(
            [
                (100.0, 102.0, 98.0, 100.0),
                (100.0, 102.0, 98.0, 100.0),
                (100.0, 102.0, 98.0, 100.0),
            ]
        )
        with pytest.raises(ValueError, match=r"need >= 4"):
            detect_regime(
                weekly_history=bars,
                r_initial=1.0,
                thresholds=_default_thresholds(),
            )

    # -----------------------------------------------------------------
    # 22 — Determinism: identical inputs → identical outputs
    # -----------------------------------------------------------------
    def test_determinism(self) -> None:
        bars = _make_weekly(
            [
                (94.0, 96.0, 94.0, 95.0),
                (100.0, 101.0, 100.0, 100.5),
                (100.5, 101.5, 100.0, 101.0),
                (101.0, 104.0, 100.5, 103.5),
            ]
        )
        thresholds = _default_thresholds()
        a = detect_regime(weekly_history=bars, r_initial=1.0, thresholds=thresholds)
        b = detect_regime(weekly_history=bars, r_initial=1.0, thresholds=thresholds)
        assert a == b == Regime.HYPER_CLIMAX
