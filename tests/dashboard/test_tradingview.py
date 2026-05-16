"""Tests TradingView ticker mapping — module 39 v2.0 / DEC-044 Item 4."""

from __future__ import annotations

import pytest

from trader_bot.dashboard.tradingview import _load_mapping, ticker_yf_to_tv


@pytest.fixture(autouse=True)
def _clear_cache() -> None:
    _load_mapping.cache_clear()


def test_explicit_mapping_euronext_paris() -> None:
    assert ticker_yf_to_tv("ADOC.PA") == "EURONEXT:ADOC"


def test_explicit_mapping_euronext_lisbon() -> None:
    assert ticker_yf_to_tv("COR.LS") == "EURONEXT:COR"


def test_explicit_mapping_us_nasdaq() -> None:
    assert ticker_yf_to_tv("AXON") == "NASDAQ:AXON"


def test_explicit_mapping_us_nyse() -> None:
    assert ticker_yf_to_tv("SKX") == "NYSE:SKX"


def test_suffix_fallback_pa() -> None:
    """Unknown ticker on Euronext Paris → suffix fallback."""
    assert ticker_yf_to_tv("UNKNOWN.PA") == "EURONEXT:UNKNOWN"


def test_suffix_fallback_de() -> None:
    assert ticker_yf_to_tv("UNKNOWN.DE") == "XETR:UNKNOWN"


def test_suffix_fallback_mi() -> None:
    assert ticker_yf_to_tv("UNKNOWN.MI") == "MIL:UNKNOWN"


def test_us_default_no_suffix() -> None:
    """US ticker without explicit mapping → NASDAQ default."""
    assert ticker_yf_to_tv("UNKNOWN") == "NASDAQ:UNKNOWN"


def test_unknown_suffix_passthrough() -> None:
    """Suffix not in fallback table → pass through (TV may still resolve)."""
    result = ticker_yf_to_tv("XYZ.XX")
    assert ":" in result
    assert "XYZ" in result
