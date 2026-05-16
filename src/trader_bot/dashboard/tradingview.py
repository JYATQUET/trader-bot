"""TradingView widget helper — module 39 v2.0 / DEC-044 RFC-4.

source: brief module 39 v2.0 §4 Item 4 + RFC-4 fallback resilience.
The ``tv.js`` widget loads charts from ``s3.tradingview.com``. A
``symbol`` of the form ``<EXCHANGE>:<TICKER_BASE>`` is required.

Public API :
    ticker_yf_to_tv(yf_ticker) -> str
        Convert yfinance ticker → TradingView symbol via
        ``configs/tradingview_ticker_mapping.yaml``.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

DEFAULT_MAPPING_PATH = Path("configs/tradingview_ticker_mapping.yaml")


@lru_cache(maxsize=1)
def _load_mapping(path_str: str = str(DEFAULT_MAPPING_PATH)) -> dict[str, dict]:
    """Load + cache the TradingView mapping YAML.

    Cached on the string path to keep ``lru_cache`` keys hashable. Tests
    that need to swap the YAML must call :func:`_load_mapping.cache_clear`.
    """
    path = Path(path_str)
    if not path.is_file():
        return {
            "mappings": {},
            "suffix_fallback": {},
            "us_default_exchange": "NASDAQ",
        }
    payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return {
        "mappings": payload.get("mappings", {}) or {},
        "suffix_fallback": payload.get("suffix_fallback", {}) or {},
        "us_default_exchange": payload.get("us_default_exchange", "NASDAQ"),
    }


def ticker_yf_to_tv(
    yf_ticker: str,
    *,
    mapping_path: str | Path = DEFAULT_MAPPING_PATH,
) -> str:
    """Convert a yfinance ticker to a TradingView symbol.

    Resolution order :
        1. Explicit ``mappings`` table (e.g. ``ADOC.PA → EURONEXT:ADOC``)
        2. ``suffix_fallback`` per-market default
           (``.PA → EURONEXT:<base>``)
        3. US default exchange (``"NASDAQ:<base>"``) for tickers without
           any ``.<suffix>``.

    Args:
        yf_ticker: yfinance ticker symbol (e.g. ``"ADOC.PA"``,
            ``"COR.LS"``, ``"AXON"``).
        mapping_path: Optional override for tests.

    Returns:
        A TradingView symbol string. Never empty — always falls back to
        ``"<us_default_exchange>:<base>"`` for unknown tickers.
    """
    mapping = _load_mapping(str(mapping_path))
    explicit: dict[str, str] = mapping["mappings"]
    if yf_ticker in explicit:
        return str(explicit[yf_ticker])

    suffix_table: dict[str, str] = mapping["suffix_fallback"]
    if "." in yf_ticker:
        base, suffix_part = yf_ticker.rsplit(".", 1)
        suffix_key = "." + suffix_part
        exchange = suffix_table.get(suffix_key)
        if exchange is not None:
            return f"{exchange}:{base}"
        # Unknown suffix — pass through (TV may still resolve).
        return f"{suffix_part}:{base}"

    # No suffix: US ticker (or unknown). Default to NASDAQ.
    us_default = mapping.get("us_default_exchange", "NASDAQ")
    return f"{us_default}:{yf_ticker}"


__all__ = ["DEFAULT_MAPPING_PATH", "ticker_yf_to_tv"]
