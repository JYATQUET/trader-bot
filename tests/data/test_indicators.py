"""Unit tests for trader_bot.data.indicators."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from trader_bot.data.indicators import (
    bollinger_bands,
    resample_to_weekly,
    sma,
    to_adjusted_ohlcv,
)


# ---------------------------------------------------------------------------
# sma
# ---------------------------------------------------------------------------
class TestSMA:
    def test_returns_nan_until_window_filled(self) -> None:
        s = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0])
        out = sma(s, window=3)
        assert out.iloc[0:2].isna().all()
        assert out.iloc[2] == pytest.approx(2.0)
        assert out.iloc[3] == pytest.approx(3.0)
        assert out.iloc[4] == pytest.approx(4.0)

    def test_window_one_is_identity(self) -> None:
        s = pd.Series([10.0, 20.0, 30.0])
        pd.testing.assert_series_equal(sma(s, window=1), s)

    @pytest.mark.parametrize("bad", [0, -1, -100])
    def test_invalid_window_raises(self, bad: int) -> None:
        with pytest.raises(ValueError, match="window must be >= 1"):
            sma(pd.Series([1.0, 2.0]), window=bad)


# ---------------------------------------------------------------------------
# bollinger_bands
# ---------------------------------------------------------------------------
class TestBollingerBands:
    def test_constant_series_has_zero_width(self) -> None:
        s = pd.Series([100.0] * 30)
        bb = bollinger_bands(s, window=20, num_std=2.0)
        assert (bb.width.dropna() == 0).all()
        assert (bb.upper.dropna() == bb.lower.dropna()).all()

    def test_middle_equals_sma(self) -> None:
        s = pd.Series(np.linspace(100, 200, 50))
        bb = bollinger_bands(s, window=20)
        pd.testing.assert_series_equal(bb.middle, sma(s, 20), check_names=False)

    def test_width_strictly_positive_for_varying_series(self) -> None:
        s = pd.Series(np.random.RandomState(42).rand(50) * 10 + 100)
        bb = bollinger_bands(s, window=20, num_std=2.0)
        assert (bb.width.dropna() > 0).all()
        assert (bb.upper.dropna() > bb.middle.dropna()).all()
        assert (bb.lower.dropna() < bb.middle.dropna()).all()

    def test_window_too_small_raises(self) -> None:
        with pytest.raises(ValueError):
            bollinger_bands(pd.Series([1.0, 2.0, 3.0]), window=1)


# ---------------------------------------------------------------------------
# resample_to_weekly
# ---------------------------------------------------------------------------
class TestResampleToWeekly:
    def test_aggregates_ohlcv_correctly(self, synthetic_daily: pd.DataFrame) -> None:
        weekly = resample_to_weekly(synthetic_daily)
        assert not weekly.empty
        # Weekly index aligned to Friday
        assert (weekly.index.dayofweek == 4).all()
        # Volume sums per week
        for friday in weekly.index:
            week_start = friday - pd.Timedelta(days=4)
            mask = (synthetic_daily.index >= week_start) & (
                synthetic_daily.index <= friday
            )
            sub = synthetic_daily.loc[mask]
            assert weekly.loc[friday, "volume"] == sub["volume"].sum()
            assert weekly.loc[friday, "open"] == pytest.approx(sub["open"].iloc[0])
            assert weekly.loc[friday, "close"] == pytest.approx(sub["close"].iloc[-1])
            assert weekly.loc[friday, "high"] == pytest.approx(sub["high"].max())
            assert weekly.loc[friday, "low"] == pytest.approx(sub["low"].min())

    def test_empty_input_returns_empty_with_schema(self) -> None:
        empty = pd.DataFrame(
            columns=["open", "high", "low", "close", "volume"],
            index=pd.DatetimeIndex([]),
        )
        out = resample_to_weekly(empty)
        assert out.empty
        assert list(out.columns) == ["open", "high", "low", "close", "volume"]

    def test_missing_columns_raises(self) -> None:
        df = pd.DataFrame(
            {"open": [1.0], "close": [2.0]},
            index=pd.DatetimeIndex(["2024-01-02"]),
        )
        with pytest.raises(ValueError, match="missing OHLCV"):
            resample_to_weekly(df)


# ---------------------------------------------------------------------------
# to_adjusted_ohlcv
# ---------------------------------------------------------------------------
class TestToAdjustedOHLCV:
    def test_no_actions_returns_copy(self, synthetic_daily: pd.DataFrame) -> None:
        out = to_adjusted_ohlcv(synthetic_daily, actions=None)
        pd.testing.assert_frame_equal(out, synthetic_daily)
        assert out is not synthetic_daily  # must be a copy

    def test_split_back_adjusts_pre_split_bars(
        self,
        synthetic_split_event: tuple[pd.DataFrame, pd.DataFrame],
    ) -> None:
        raw, actions = synthetic_split_event
        adjusted = to_adjusted_ohlcv(raw, actions)
        split_date = actions.index[0]

        pre = adjusted.loc[adjusted.index < split_date]
        pre_raw = raw.loc[raw.index < split_date]
        post = adjusted.loc[adjusted.index >= split_date]
        post_raw = raw.loc[raw.index >= split_date]

        # 2-for-1 split → pre prices halved, volume doubled
        np.testing.assert_allclose(
            pre[["open", "high", "low", "close"]].values,
            pre_raw[["open", "high", "low", "close"]].values / 2.0,
        )
        np.testing.assert_allclose(
            pre["volume"].values, pre_raw["volume"].values * 2
        )
        # Post-split unchanged
        pd.testing.assert_frame_equal(post, post_raw)

    def test_dividend_back_adjusts_pre_div_bars(
        self,
        synthetic_dividend_event: tuple[pd.DataFrame, pd.DataFrame],
    ) -> None:
        raw, actions = synthetic_dividend_event
        adjusted = to_adjusted_ohlcv(raw, actions)
        div_date = actions.index[0]
        div_amount = float(actions.iloc[0]["dividends"])

        # Reference close = close of bar immediately before div_date in `raw`
        prior_idx = raw.index[raw.index < div_date][-1]
        close_before = float(raw.loc[prior_idx, "close"])
        factor = (close_before - div_amount) / close_before

        pre_adj = adjusted.loc[adjusted.index < div_date, "close"].values
        pre_raw = raw.loc[raw.index < div_date, "close"].values
        np.testing.assert_allclose(pre_adj, pre_raw * factor)

        # Post-div unchanged
        post_adj = adjusted.loc[adjusted.index >= div_date]
        post_raw = raw.loc[raw.index >= div_date]
        pd.testing.assert_frame_equal(post_adj, post_raw)

    def test_empty_input_returns_empty(self) -> None:
        empty = pd.DataFrame(
            columns=["open", "high", "low", "close", "volume"],
            index=pd.DatetimeIndex([]),
        )
        out = to_adjusted_ohlcv(empty, actions=None)
        assert out.empty

    def test_split_factor_one_is_noop(self, synthetic_daily: pd.DataFrame) -> None:
        # split = 1.0 should leave prices unchanged
        actions = pd.DataFrame(
            {"dividends": [0.0], "splits": [1.0]},
            index=pd.DatetimeIndex([synthetic_daily.index[5]], name="date"),
        )
        out = to_adjusted_ohlcv(synthetic_daily, actions)
        pd.testing.assert_frame_equal(out, synthetic_daily, check_freq=False)

    def test_dividend_on_first_bar_is_skipped(
        self, synthetic_daily: pd.DataFrame
    ) -> None:
        # No bar before the event ⇒ adjustment cannot be computed; skipped silently.
        actions = pd.DataFrame(
            {"dividends": [1.0], "splits": [0.0]},
            index=pd.DatetimeIndex([synthetic_daily.index[0]], name="date"),
        )
        out = to_adjusted_ohlcv(synthetic_daily, actions)
        pd.testing.assert_frame_equal(out, synthetic_daily, check_freq=False)

    def test_dividend_larger_than_close_is_skipped(
        self, synthetic_daily: pd.DataFrame
    ) -> None:
        # If dividend >= prior close, factor would be <= 0 ⇒ skipped silently.
        big_div = float(synthetic_daily.iloc[4]["close"]) * 2
        actions = pd.DataFrame(
            {"dividends": [big_div], "splits": [0.0]},
            index=pd.DatetimeIndex([synthetic_daily.index[5]], name="date"),
        )
        out = to_adjusted_ohlcv(synthetic_daily, actions)
        pd.testing.assert_frame_equal(out, synthetic_daily, check_freq=False)

    def test_split_convention_4_for_1_divides_pre_bars_by_4(
        self, synthetic_daily: pd.DataFrame
    ) -> None:
        """Asserts the yfinance convention: ``splits = 4.0`` ⇒ pre-bars / 4.

        The reciprocal (``0.25``) is **NOT** the convention and would
        give the wrong adjustment (pre-bars * 4, i.e. inflated). This
        test fences against accidental inversion of the formula.
        """
        split_idx = synthetic_daily.index[10]
        actions = pd.DataFrame(
            {"dividends": [0.0], "splits": [4.0]},
            index=pd.DatetimeIndex([split_idx], name="date"),
        )
        out = to_adjusted_ohlcv(synthetic_daily, actions)

        pre_raw = synthetic_daily.loc[synthetic_daily.index < split_idx]
        pre_adj = out.loc[out.index < split_idx]
        np.testing.assert_allclose(
            pre_adj[["open", "high", "low", "close"]].to_numpy(),
            pre_raw[["open", "high", "low", "close"]].to_numpy() / 4.0,
        )
        np.testing.assert_allclose(
            pre_adj["volume"].to_numpy(),
            pre_raw["volume"].to_numpy() * 4,
        )
        # Sanity: had we used the inverse (0.25 = "wrong" convention),
        # pre-prices would be inflated by 4x. Make sure that path is NOT
        # what we produce.
        assert not np.allclose(
            pre_adj["close"].to_numpy(),
            pre_raw["close"].to_numpy() * 4,
        )

    def test_split_convention_reverse_1_for_2_multiplies_pre_bars_by_2(
        self, synthetic_daily: pd.DataFrame
    ) -> None:
        """1-for-2 reverse split ⇒ ``splits = 0.5`` ⇒ pre-bars * 2."""
        split_idx = synthetic_daily.index[10]
        actions = pd.DataFrame(
            {"dividends": [0.0], "splits": [0.5]},
            index=pd.DatetimeIndex([split_idx], name="date"),
        )
        out = to_adjusted_ohlcv(synthetic_daily, actions)
        pre_raw = synthetic_daily.loc[synthetic_daily.index < split_idx]
        pre_adj = out.loc[out.index < split_idx]
        np.testing.assert_allclose(
            pre_adj["close"].to_numpy(),
            pre_raw["close"].to_numpy() * 2.0,
        )
        np.testing.assert_allclose(
            pre_adj["volume"].to_numpy(),
            pre_raw["volume"].to_numpy() * 0.5,
        )

    def test_dividend_reference_close_invariant_to_event_order(
        self, synthetic_daily: pd.DataFrame
    ) -> None:
        """The dividend factor reference must come from the bar prior to
        each event in the **input** frame, not chained from later events.

        Two dividends in sequence: D1 on day 5, D2 on day 12. The factor
        for D2 must use the UNADJUSTED close on day 11 (untouched by
        D1's adjustment, which only scales bars < day 5). This test
        guards the docstring's invariant.
        """
        d1_date = synthetic_daily.index[5]
        d2_date = synthetic_daily.index[12]
        d1_amount = 1.0
        d2_amount = 2.0
        actions = pd.DataFrame(
            {"dividends": [d1_amount, d2_amount], "splits": [0.0, 0.0]},
            index=pd.DatetimeIndex([d1_date, d2_date], name="date"),
        )
        out = to_adjusted_ohlcv(synthetic_daily, actions)

        # Reference closes (from raw / input)
        c_before_d1 = float(synthetic_daily.iloc[4]["close"])
        c_before_d2 = float(synthetic_daily.iloc[11]["close"])
        f1 = (c_before_d1 - d1_amount) / c_before_d1
        f2 = (c_before_d2 - d2_amount) / c_before_d2

        # Bars before D1 receive both adjustments (compounded)
        pre_d1_raw = synthetic_daily.loc[synthetic_daily.index < d1_date, "close"]
        pre_d1_adj = out.loc[out.index < d1_date, "close"]
        np.testing.assert_allclose(
            pre_d1_adj.to_numpy(), pre_d1_raw.to_numpy() * f1 * f2
        )
        # Bars between D1 and D2 receive only D2's adjustment
        between_mask = (out.index >= d1_date) & (out.index < d2_date)
        between_raw = synthetic_daily.loc[between_mask, "close"]
        between_adj = out.loc[between_mask, "close"]
        np.testing.assert_allclose(
            between_adj.to_numpy(), between_raw.to_numpy() * f2
        )

    def test_split_and_dividend_on_same_day(
        self, synthetic_daily: pd.DataFrame
    ) -> None:
        """Same-day split + dividend.

        Convention (documented in ``to_adjusted_ohlcv`` docstring):
        split is applied first, then the dividend, with the dividend's
        reference close read **after** the split has scaled the prior
        bar.

        Concretely, with ``s = 2.0`` and ``D = 1.0`` on the same date d:
            * Pre-bars are first divided by 2 (split).
            * Then the dividend factor uses the post-split close on
              ``d-1``: ``c_post_split = raw_close[d-1] / 2``.
            * Pre-bars are then multiplied by ``(c_post_split - D) / c_post_split``.

        This test pins that exact algorithm; it does NOT compare to
        yfinance auto_adjust=True because (a) the live pipeline uses
        ``Adj Close`` ratio scaling and not this utility, and (b) Yahoo
        rarely puts both events on the same day in practice. Marked
        best-effort in the docstring.
        """
        event_idx = synthetic_daily.index[10]
        s = 2.0
        D = 1.0
        actions = pd.DataFrame(
            {"dividends": [D], "splits": [s]},
            index=pd.DatetimeIndex([event_idx], name="date"),
        )
        out = to_adjusted_ohlcv(synthetic_daily, actions)

        # Reference close = raw close on bar d-1, then divided by s
        c_post_split = float(synthetic_daily.iloc[9]["close"]) / s
        div_factor = (c_post_split - D) / c_post_split
        # Pre-bars receive: /s * div_factor
        pre_raw = synthetic_daily.loc[synthetic_daily.index < event_idx, "close"]
        pre_adj = out.loc[out.index < event_idx, "close"]
        np.testing.assert_allclose(
            pre_adj.to_numpy(),
            pre_raw.to_numpy() / s * div_factor,
        )
        # Volume on pre-bars: * s (split only; dividend doesn't touch volume)
        np.testing.assert_allclose(
            out.loc[out.index < event_idx, "volume"].to_numpy(),
            synthetic_daily.loc[synthetic_daily.index < event_idx, "volume"].to_numpy() * s,
        )
        # Bars on/after the event unchanged
        post_mask = out.index >= event_idx
        pd.testing.assert_frame_equal(
            out.loc[post_mask],
            synthetic_daily.loc[post_mask],
            check_freq=False,
        )

    def test_multiple_events_chronological_robustness(
        self, synthetic_daily: pd.DataFrame
    ) -> None:
        """4 interleaved events over the synthetic window: 2 splits + 2
        dividends, applied chronologically. Verifies that the cumulative
        adjustment factor on the very first bar matches the product of
        each individual event's factor — i.e. that compounding works.
        """
        # 30 daily bars total; pick 4 distinct dates
        d_div1 = synthetic_daily.index[5]
        d_split1 = synthetic_daily.index[10]
        d_div2 = synthetic_daily.index[18]
        d_split2 = synthetic_daily.index[25]
        D1 = 0.5
        s1 = 2.0
        D2 = 1.0
        s2 = 3.0
        actions = pd.DataFrame(
            {
                "dividends": [D1, 0.0, D2, 0.0],
                "splits": [0.0, s1, 0.0, s2],
            },
            index=pd.DatetimeIndex(
                [d_div1, d_split1, d_div2, d_split2], name="date"
            ),
        )
        out = to_adjusted_ohlcv(synthetic_daily, actions)

        # Walk events in chronological order. Each event scales only
        # bars STRICTLY BEFORE itself; the bar immediately preceding a
        # future event is therefore untouched until that event is
        # processed (proven in test_dividend_reference_close_invariant).
        # So D2's reference close at index 17 is raw, not chained.
        #
        #   - D1 on d_div1 (idx 5): c1 = raw_close[idx 4]
        #     f1 = (c1 - D1) / c1  →  applied to bars 0-4
        #   - s1 on d_split1 (idx 10): factor 1/s1 applied to bars 0-9
        #   - D2 on d_div2 (idx 18): c3 = raw_close[idx 17] (untouched)
        #     f3 = (c3 - D2) / c3  →  applied to bars 0-17
        #   - s2 on d_split2 (idx 25): factor 1/s2 applied to bars 0-24
        # Bar 0 receives all four: f1 * (1/s1) * f3 * (1/s2).
        c1 = float(synthetic_daily.iloc[4]["close"])
        f1 = (c1 - D1) / c1
        c3 = float(synthetic_daily.iloc[17]["close"])
        f3 = (c3 - D2) / c3
        cumulative_price = f1 * (1 / s1) * f3 * (1 / s2)
        cumulative_volume = s1 * s2

        first_raw_close = float(synthetic_daily.iloc[0]["close"])
        first_adj_close = float(out.iloc[0]["close"])
        np.testing.assert_allclose(
            first_adj_close, first_raw_close * cumulative_price
        )
        first_raw_vol = float(synthetic_daily.iloc[0]["volume"])
        first_adj_vol = float(out.iloc[0]["volume"])
        np.testing.assert_allclose(first_adj_vol, first_raw_vol * cumulative_volume)

    def test_actions_not_in_chronological_order_still_works(
        self, synthetic_daily: pd.DataFrame
    ) -> None:
        # Actions in reverse order — the function must sort internally.
        idx_late, idx_early = synthetic_daily.index[10], synthetic_daily.index[3]
        actions = pd.DataFrame(
            {"dividends": [0.0, 0.0], "splits": [2.0, 2.0]},
            index=pd.DatetimeIndex([idx_late, idx_early], name="date"),
        )
        out = to_adjusted_ohlcv(synthetic_daily, actions)
        # Chronologically: bars before idx_early get /4 (two splits applied),
        # bars between idx_early and idx_late get /2, bars on/after idx_late
        # unchanged.
        very_old = out.loc[out.index < idx_early, "close"]
        very_old_raw = synthetic_daily.loc[synthetic_daily.index < idx_early, "close"]
        np.testing.assert_allclose(very_old.values, very_old_raw.values / 4.0)
