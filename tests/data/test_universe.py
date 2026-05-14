"""Unit + integration tests for trader_bot.data.universe."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from trader_bot.data import universe as universe_mod
from trader_bot.data.universe import (
    Universe,
    fetch_nasdaq100_constituents,
    fetch_sp500_constituents,
    load_universe_yaml,
    refresh_universe_yaml,
    save_universe_yaml,
)


class TestUniverseDataclass:
    def test_all_tickers_priority_order_dedup(self) -> None:
        # Phase 7 R3-D1 — iteration order = sp500 → nasdaq100 →
        # russell2000 → ibd50. Each ticker upper-cased ; first source
        # wins on duplicates.
        u = Universe(
            sp500=("AAPL", "MSFT", "GOOGL"),
            nasdaq100=("AAPL", "TSLA"),
        )
        assert u.all_tickers == ("AAPL", "MSFT", "GOOGL", "TSLA")

    def test_all_tickers_with_4_sources(self) -> None:
        u = Universe(
            sp500=("AAPL",),
            nasdaq100=("AAPL", "NVDA"),
            russell2000=("ANET", "AAPL"),
            ibd50=("DKNG", "ANET"),
        )
        # Order : AAPL (sp500), NVDA (nasdaq100), ANET (russell2000),
        # DKNG (ibd50). AAPL deduped, ANET deduped.
        assert u.all_tickers == ("AAPL", "NVDA", "ANET", "DKNG")

    def test_russell2000_ibd50_default_empty_backward_compat(self) -> None:
        # Legacy 2-source instantiation continues to work.
        u = Universe(
            sp500=("AAPL",),
            nasdaq100=("NVDA",),
        )
        assert u.russell2000 == ()
        assert u.ibd50 == ()


class TestYAMLRoundtrip:
    def test_save_then_load(self, tmp_path: Path) -> None:
        target = tmp_path / "universe.yaml"
        save_universe_yaml(
            target,
            sp500=["aapl", "msft", "AAPL"],  # mixed case + dup
            nasdaq100=["TSLA ", "  ", "NVDA"],
        )
        loaded = load_universe_yaml(target)
        assert loaded.sp500 == ("AAPL", "MSFT")
        assert loaded.nasdaq100 == ("TSLA", "NVDA")
        assert loaded.snapshot["sp500_count"] == 2
        assert loaded.snapshot["nasdaq100_count"] == 2
        # union {AAPL, MSFT, TSLA, NVDA} = 4
        assert loaded.snapshot["total_unique"] == 4
        assert "fetched_at" in loaded.snapshot

    def test_load_seed_yaml(self) -> None:
        seed = Path("configs/universe_sp500_nasdaq100.yaml")
        if not seed.exists():
            pytest.skip("seed YAML not present")
        loaded = load_universe_yaml(seed)
        assert len(loaded.sp500) >= 10
        assert len(loaded.nasdaq100) >= 10


class TestRefreshUniverseYAML:
    def test_refresh_uses_scrapers_and_writes_file(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(
            universe_mod,
            "fetch_sp500_constituents",
            lambda: ["AAPL", "MSFT", "GOOGL"],
        )
        monkeypatch.setattr(
            universe_mod,
            "fetch_nasdaq100_constituents",
            lambda: ["AAPL", "TSLA", "NVDA"],
        )
        target = tmp_path / "universe.yaml"
        summary = refresh_universe_yaml(target)
        assert summary["sp500_count"] == 3
        assert summary["nasdaq100_count"] == 3
        assert summary["total_unique"] == 5
        assert target.is_file()

        loaded = load_universe_yaml(target)
        assert "AAPL" in loaded.sp500
        assert "NVDA" in loaded.nasdaq100


class TestPickSymbolColumn:
    def test_handles_symbol_column(self) -> None:
        df = pd.DataFrame({"Symbol": ["AAPL", "MSFT"], "Name": ["Apple", "MS"]})
        col = universe_mod._pick_symbol_column(df)
        assert col == "Symbol"

    def test_handles_ticker_column(self) -> None:
        df = pd.DataFrame({"Ticker": ["AAPL"], "Name": ["Apple"]})
        col = universe_mod._pick_symbol_column(df)
        assert col == "Ticker"

    def test_raises_when_no_match(self) -> None:
        df = pd.DataFrame({"Foo": [1]})
        with pytest.raises(KeyError):
            universe_mod._pick_symbol_column(df)


# ---------------------------------------------------------------------------
# Integration tests (network)
# ---------------------------------------------------------------------------
@pytest.mark.integration
def test_fetch_sp500_live() -> None:
    tickers = fetch_sp500_constituents()
    assert len(tickers) >= 450  # S&P 500 ≈ 500, allow some tolerance
    assert "AAPL" in tickers


@pytest.mark.integration
def test_fetch_nasdaq100_live() -> None:
    tickers = fetch_nasdaq100_constituents()
    assert len(tickers) >= 90
    assert "AAPL" in tickers
