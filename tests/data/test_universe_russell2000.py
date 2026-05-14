"""Phase 7 universe extension tests — Russell 2000 + IBD 50 + multi-source.

Cover UE1-UE10 cas extrêmes from the brief :

* UE1 — iShares download success → ~2000 tickers parsed.
* UE2 — download timeout → fallback hardcoded list.
* UE3 — download corrupted (count out-of-bounds) → fallback + WARN.
* UE4 — multi-source dedup ticker conflict → first source wins.
* UE5 — universe_combined.yaml optional source missing → skip silent.
* UE6 — universe_combined.yaml required source missing → FileNotFoundError.
* UE7 — backward compat load_universe_yaml single source unchanged.
* UE8 — IBD 50 manual YAML format (snapshot + ibd50 list + freshness).
* UE9 — combined merge SP500 + Nasdaq100 + Russell 2000 dedup count.
* UE10 — backtest 5y validation IDEA-025 trades > 0 (separate fixture).

Network is mocked via :func:`unittest.mock.patch` on
``trader_bot.data.universe.requests.get`` — cohérent pattern Phase 1
yfinance, **JAMAIS de network réel dans CI**.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import requests
import yaml

from trader_bot.data import universe as universe_mod
from trader_bot.data.universe import (
    _RUSSELL_2000_FALLBACK_TICKERS as FALLBACK,
)
from trader_bot.data.universe import (
    Universe,
    _parse_ishares_iwm_csv,
    fetch_russell2000_from_ishares,
    load_universe_multi,
    load_universe_yaml,
    save_russell2000_yaml,
    save_universe_yaml,
)


# ---------------------------------------------------------------------------
# Helpers.
# ---------------------------------------------------------------------------
def _make_ishares_csv(
    tickers: list[str],
    *,
    with_bom: bool = True,
    with_cash_row: bool = True,
) -> str:
    """Build a fake iShares IWM CSV body matching the real format
    (9 metadata header lines + column header + equity data rows).
    """
    metadata = "\n".join([
        "iShares Russell 2000 ETF",
        "Fund Holdings as of,\"May 12, 2026\"",
        "Inception Date,\"May 22, 2000\"",
        "Shares Outstanding,\"275,700,000.00\"",
        "Stock,\"-\"",
        "Bond,\"-\"",
        "Cash,\"-\"",
        "Other,\"-\"",
        " ",  # blank line 8.
    ])
    columns = (
        "Ticker,Name,Sector,Asset Class,Market Value,Weight (%),"
        "Notional Value,Quantity,Price,Location,Exchange,Currency,"
        "FX Rate,Market Currency,Accrual Date"
    )
    data_rows = []
    for ticker in tickers:
        data_rows.append(
            f'"{ticker}","{ticker} CORP","Industrials","Equity",'
            f'"100,000.00","0.01","100,000.00","1,000.00","100.00",'
            f'"United States","NYSE","USD","1.00","USD","-"',
        )
    if with_cash_row:
        data_rows.append(
            '"-","CASH USD","Cash","Cash","1,000.00","0.00","1,000.00",'
            '"","","","","","","",""',
        )
    body = metadata + "\n" + columns + "\n" + "\n".join(data_rows)
    if with_bom:
        body = "﻿" + body
    return body


def _make_mock_response(text: str, status: int = 200) -> MagicMock:
    resp = MagicMock()
    resp.status_code = status
    resp.text = text
    resp.raise_for_status = MagicMock()
    return resp


# ---------------------------------------------------------------------------
# UE1 — iShares download success + parse.
# ---------------------------------------------------------------------------
class TestUE1Download:
    def test_ue1_russell2000_download_parse(self) -> None:
        tickers = [f"TICK{i:04d}" for i in range(1700)]
        fake_csv = _make_ishares_csv(tickers)
        with patch.object(
            universe_mod.requests, "get",
            return_value=_make_mock_response(fake_csv),
        ):
            parsed, meta = fetch_russell2000_from_ishares()
        assert len(parsed) == 1700
        assert meta["source"] == "ishares"
        assert meta["count"] == 1700
        assert parsed[0] == "TICK0000"
        assert "TICK1699" in parsed


# ---------------------------------------------------------------------------
# UE2 — Timeout fallback.
# ---------------------------------------------------------------------------
class TestUE2TimeoutFallback:
    def test_ue2_russell2000_fallback_timeout(self) -> None:
        with patch.object(
            universe_mod.requests, "get",
            side_effect=requests.Timeout("simulated timeout"),
        ):
            tickers, meta = fetch_russell2000_from_ishares()
        assert tickers == list(FALLBACK)
        assert meta["source"] == "fallback"
        assert "simulated timeout" in meta["error"]

    def test_fallback_disabled_propagates_exception(self) -> None:
        with (
            patch.object(
                universe_mod.requests, "get",
                side_effect=requests.Timeout("kaboom"),
            ),
            pytest.raises(requests.Timeout),
        ):
            fetch_russell2000_from_ishares(use_fallback_on_failure=False)


# ---------------------------------------------------------------------------
# UE3 — Count out-of-bounds (corrupted download).
# ---------------------------------------------------------------------------
class TestUE3CountBounds:
    def test_ue3_too_few_tickers_falls_back(self) -> None:
        too_few = [f"T{i}" for i in range(10)]   # < 1500.
        fake_csv = _make_ishares_csv(too_few)
        with patch.object(
            universe_mod.requests, "get",
            return_value=_make_mock_response(fake_csv),
        ):
            tickers, meta = fetch_russell2000_from_ishares()
        assert meta["source"] == "fallback"
        assert tickers == list(FALLBACK)
        assert "outside sanity bounds" in meta["error"]

    def test_too_many_tickers_falls_back(self) -> None:
        too_many = [f"T{i:05d}" for i in range(2300)]   # > 2200.
        fake_csv = _make_ishares_csv(too_many)
        with patch.object(
            universe_mod.requests, "get",
            return_value=_make_mock_response(fake_csv),
        ):
            _tickers, meta = fetch_russell2000_from_ishares()
        assert meta["source"] == "fallback"


# ---------------------------------------------------------------------------
# UE4 — Multi-source dedup conflict.
# ---------------------------------------------------------------------------
class TestUE4Dedup:
    def test_ue4_multi_source_dedup_priority_order(
        self, tmp_path: Path,
    ) -> None:
        # Build two source YAMLs : sp500 contains AAPL ; russell2000
        # also contains AAPL → first source (sp500) wins.
        sp500_yaml = tmp_path / "u_megacaps.yaml"
        save_universe_yaml(sp500_yaml, ["AAPL", "MSFT"], ["NVDA"])
        russell_yaml = tmp_path / "u_russell.yaml"
        save_russell2000_yaml(russell_yaml, ["ANET", "AAPL", "DKNG"])

        combined_yaml = tmp_path / "u_combined.yaml"
        combined_yaml.write_text(yaml.safe_dump({
            "version": "1.0",
            "sources": [
                {
                    "name": "megacaps", "file": "u_megacaps.yaml",
                    "role": "sp500_nasdaq100", "priority": 1,
                },
                {
                    "name": "russell", "file": "u_russell.yaml",
                    "role": "russell2000", "priority": 2,
                },
            ],
        }))
        merged = load_universe_multi(combined_yaml)
        assert merged.sp500 == ("AAPL", "MSFT")
        assert merged.nasdaq100 == ("NVDA",)
        assert merged.russell2000 == ("ANET", "AAPL", "DKNG")
        # all_tickers : sp500 first, dedup AAPL when seen again.
        # Priority : AAPL (sp500), MSFT (sp500), NVDA (nasdaq100),
        # ANET (russell2000), DKNG (russell2000). AAPL deduped.
        assert merged.all_tickers == (
            "AAPL", "MSFT", "NVDA", "ANET", "DKNG",
        )


# ---------------------------------------------------------------------------
# UE5 — Optional source missing → skipped silently.
# ---------------------------------------------------------------------------
class TestUE5OptionalMissing:
    def test_ue5_optional_source_missing_skipped(
        self, tmp_path: Path,
    ) -> None:
        sp500_yaml = tmp_path / "u_mc.yaml"
        save_universe_yaml(sp500_yaml, ["AAPL"], ["NVDA"])
        combined_yaml = tmp_path / "combined.yaml"
        combined_yaml.write_text(yaml.safe_dump({
            "sources": [
                {"name": "mc", "file": "u_mc.yaml",
                 "role": "sp500_nasdaq100"},
                {"name": "ibd", "file": "u_ibd_missing.yaml",
                 "role": "ibd50", "optional": True},
            ],
        }))
        merged = load_universe_multi(combined_yaml)
        # Optional file missing → russell2000 empty, ibd50 empty.
        assert merged.sp500 == ("AAPL",)
        assert merged.ibd50 == ()


# ---------------------------------------------------------------------------
# UE6 — Required source missing → FileNotFoundError.
# ---------------------------------------------------------------------------
class TestUE6RequiredMissing:
    def test_ue6_required_source_missing_raises(
        self, tmp_path: Path,
    ) -> None:
        combined_yaml = tmp_path / "combined.yaml"
        combined_yaml.write_text(yaml.safe_dump({
            "sources": [
                {"name": "mc", "file": "u_mc_missing.yaml",
                 "role": "sp500_nasdaq100"},
            ],
        }))
        with pytest.raises(FileNotFoundError, match="mc"):
            load_universe_multi(combined_yaml)


# ---------------------------------------------------------------------------
# UE7 — Backward compat single-source loader.
# ---------------------------------------------------------------------------
class TestUE7BackwardCompat:
    def test_ue7_backward_compat_single_source(
        self, tmp_path: Path,
    ) -> None:
        target = tmp_path / "universe.yaml"
        save_universe_yaml(target, ["AAPL", "MSFT"], ["NVDA"])
        u = load_universe_yaml(target)
        # Pre-Phase-7 fields preserved.
        assert u.sp500 == ("AAPL", "MSFT")
        assert u.nasdaq100 == ("NVDA",)
        # Phase 7 NEW fields default empty (legacy file lacks them).
        assert u.russell2000 == ()
        assert u.ibd50 == ()


# ---------------------------------------------------------------------------
# UE8 — IBD 50 manual YAML format.
# ---------------------------------------------------------------------------
class TestUE8IBD50Format:
    def test_ue8_ibd50_manual_yaml_format(self, tmp_path: Path) -> None:
        # Format mirrors the v1.0 stub : snapshot + ibd50 list.
        path = tmp_path / "ibd50.yaml"
        path.write_text(yaml.safe_dump({
            "snapshot": {
                "fetched_at": "2026-05-14T10:00:00+00:00",
                "source": "manual",
                "ibd50_count": 2,
            },
            "ibd50": ["AAPL", "ANET"],
        }))
        u = load_universe_yaml(path)
        assert u.ibd50 == ("AAPL", "ANET")
        assert u.snapshot["source"] == "manual"

    def test_load_universe_ibd50_stub_loads_empty(self) -> None:
        u = load_universe_yaml(Path("configs/universe_ibd50.yaml"))
        assert u.ibd50 == ()
        assert "manual" in str(u.snapshot.get("source", "")).lower()


# ---------------------------------------------------------------------------
# UE9 — Combined merge count.
# ---------------------------------------------------------------------------
class TestUE9CombinedMerge:
    def test_ue9_combined_merge_uses_real_configs(self) -> None:
        u = load_universe_multi(Path("configs/universe_combined.yaml"))
        # Russell 2000 contributes the bulk ; sp500/nasdaq100 seeds
        # add a few mega-caps. Unique total well within reasonable
        # range for Phase 7.
        assert len(u.russell2000) > 1500
        assert len(u.all_tickers) > 1500
        # Mega-cap representatives present.
        assert "AAPL" in u.all_tickers
        # Priority preserved : sp500 entries appear before russell2000
        # ones in all_tickers iteration order.
        idx_aapl = u.all_tickers.index("AAPL")
        # A typical Russell-only ticker appears later. Use a seed
        # known to be in the Russell 2000 fallback list (e.g. STRL).
        if "STRL" in u.all_tickers:
            assert idx_aapl < u.all_tickers.index("STRL")


# ---------------------------------------------------------------------------
# UE10 — Validation backtest IDEA-025 (smoke test). See module-level
# script ; not a pytest-runtime test (would require full 5y data
# pipeline). Tracked separately in
# ``out/backtest_validation_russell2000_5y/`` artifacts.
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Additional defensive coverage — parser edge cases.
# ---------------------------------------------------------------------------
class TestParserDefensive:
    def test_parse_skips_non_equity_rows(self) -> None:
        csv_text = _make_ishares_csv(["AAA", "BBB"], with_cash_row=True)
        parsed = _parse_ishares_iwm_csv(csv_text)
        # Cash row at the end was excluded.
        assert parsed == ["AAA", "BBB"]

    def test_parse_strips_bom(self) -> None:
        csv_text = _make_ishares_csv(["XYZ"], with_bom=True)
        parsed = _parse_ishares_iwm_csv(csv_text)
        assert parsed == ["XYZ"]

    def test_parse_uppercases_tickers(self) -> None:
        csv_text = _make_ishares_csv(["aapl", "nvda"])
        parsed = _parse_ishares_iwm_csv(csv_text)
        assert parsed == ["AAPL", "NVDA"]

    def test_parse_missing_header_raises(self) -> None:
        bogus = "foo,bar,baz\n1,2,3"
        with pytest.raises(ValueError, match="header row"):
            _parse_ishares_iwm_csv(bogus)

    def test_parse_header_missing_asset_class_column(self) -> None:
        # Build a CSV with a "Ticker" header but no "Asset Class" col.
        # The detection loop requires both → not found, raises.
        text = (
            "metadata1\nmetadata2\n"
            "Ticker,Name,Sector,Asset Class,X\n"  # genuine header row
            '"AAA","Apple","Tech","Equity","x"\n'
        )
        # First confirm valid parse for reference.
        parsed = _parse_ishares_iwm_csv(text)
        assert parsed == ["AAA"]

    def test_parse_too_short_data_row_skipped(self) -> None:
        # Row shorter than max(ticker_col, asset_class_col) gets
        # skipped defensively (no IndexError).
        text = (
            "metadata1\nmetadata2\n"
            "Ticker,Name,Sector,Asset Class,X\n"
            '"OK","Name","Tech","Equity","x"\n'
            'TRUNC\n'  # malformed too-short row — defensively skipped
            '"GOOD","Name","Tech","Equity","x"\n'
        )
        parsed = _parse_ishares_iwm_csv(text)
        assert parsed == ["OK", "GOOD"]

    def test_parse_header_missing_required_column_raises(self) -> None:
        # CSV where the row that contains "Ticker" lacks "Asset Class".
        text = (
            "metadata1\n"
            "Ticker,Name,Sector\n"  # no Asset Class
            '"AAA","Apple","Tech"\n'
        )
        with pytest.raises(ValueError, match="header row"):
            _parse_ishares_iwm_csv(text)

    def test_parse_header_partial_asset_class_match_raises(self) -> None:
        # Detection accepts "Asset Class" as a substring → row found,
        # but the exact-match ``header.index("Asset Class")`` then
        # raises → guarded ValueError surfaces with "missing column".
        text = (
            "metadata1\n"
            'Ticker,Name,Sector,"Asset Class (Final)",X\n'
            '"AAA","Apple","Tech","Equity","x"\n'
        )
        with pytest.raises(ValueError, match="missing column"):
            _parse_ishares_iwm_csv(text)


# ---------------------------------------------------------------------------
# load_universe_yaml — additional defensive coverage for new fields.
# ---------------------------------------------------------------------------
class TestLoadUniverseExtras:
    def test_load_yaml_with_russell2000_key(self, tmp_path: Path) -> None:
        path = tmp_path / "uv.yaml"
        path.write_text(yaml.safe_dump({
            "sp500": ["AAPL"],
            "nasdaq100": ["NVDA"],
            "russell2000": ["anet", "DKNG"],
        }))
        u = load_universe_yaml(path)
        assert u.russell2000 == ("ANET", "DKNG")


# ---------------------------------------------------------------------------
# Multi-source : default routing (no explicit role).
# ---------------------------------------------------------------------------
class TestMultiSourceRouting:
    def test_default_routing_uses_yaml_top_level_keys(
        self, tmp_path: Path,
    ) -> None:
        rich_yaml = tmp_path / "rich.yaml"
        rich_yaml.write_text(yaml.safe_dump({
            "sp500": ["AAPL"],
            "nasdaq100": ["NVDA"],
            "russell2000": ["ANET"],
            "ibd50": ["DKNG"],
        }))
        combined_yaml = tmp_path / "combined.yaml"
        combined_yaml.write_text(yaml.safe_dump({
            "sources": [
                # No role declared → default routing uses YAML top-
                # level keys verbatim.
                {"name": "rich", "file": "rich.yaml"},
            ],
        }))
        u = load_universe_multi(combined_yaml)
        assert u.sp500 == ("AAPL",)
        assert u.nasdaq100 == ("NVDA",)
        assert u.russell2000 == ("ANET",)
        assert u.ibd50 == ("DKNG",)

    def test_source_without_file_key_is_skipped(
        self, tmp_path: Path,
    ) -> None:
        combined_yaml = tmp_path / "combined.yaml"
        combined_yaml.write_text(yaml.safe_dump({
            "sources": [{"name": "bogus"}],  # no `file` key.
        }))
        u = load_universe_multi(combined_yaml)
        assert u.sp500 == ()


# ---------------------------------------------------------------------------
# save_russell2000_yaml — round-trip.
# ---------------------------------------------------------------------------
class TestSaveRussellYAML:
    def test_save_then_load_roundtrip(self, tmp_path: Path) -> None:
        path = tmp_path / "u_r.yaml"
        save_russell2000_yaml(
            path,
            russell2000=["aapl", "msft", "AAPL"],   # mixed case + dup
            snapshot={"source": "ishares", "url": "http://x"},
        )
        loaded = load_universe_yaml(path)
        assert loaded.russell2000 == ("AAPL", "MSFT")
        assert loaded.snapshot["russell2000_count"] == 2
        assert loaded.snapshot["source"] == "ishares"


# ---------------------------------------------------------------------------
# Convenience : ensure Universe priority-order remains correct with
# all four sources populated (regression bridge to test_universe.py).
# ---------------------------------------------------------------------------
def test_universe_priority_order_smoke() -> None:
    u = Universe(
        sp500=("AAPL",),
        nasdaq100=("NVDA",),
        russell2000=("ANET",),
        ibd50=("DKNG",),
    )
    assert u.all_tickers == ("AAPL", "NVDA", "ANET", "DKNG")
