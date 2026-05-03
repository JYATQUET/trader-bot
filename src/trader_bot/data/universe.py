"""Tradable universe: load / scrape / save the SP500 + Nasdaq 100 list.

* :func:`load_universe_yaml` — read the versioned YAML file.
* :func:`save_universe_yaml` — write a YAML file (used by the refresh script).
* :func:`fetch_sp500_constituents` / :func:`fetch_nasdaq100_constituents` —
  scrape Wikipedia (network).
* :func:`refresh_universe_yaml` — combine: scrape both indices, write YAML,
  return summary dict.

Survivorship bias warning: see CLAUDE.md and IDEAS.md (IDEA-001).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from io import StringIO
from pathlib import Path
from typing import Any

import pandas as pd
import requests
import yaml

from trader_bot.utils.logging import logger

WIKI_SP500_URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
WIKI_NASDAQ100_URL = "https://en.wikipedia.org/wiki/Nasdaq-100"

# Wikipedia blocks generic urllib User-Agents; we identify the bot honestly.
_USER_AGENT = (
    "trader-bot/0.1.0 (https://github.com/; refresh_universe; "
    "contact: tanvide@gmail.com)"
)
_HTTP_TIMEOUT_S = 30.0


def _fetch_wikipedia_html(url: str) -> str:
    """Fetch a Wikipedia page with a polite User-Agent."""
    response = requests.get(
        url,
        headers={"User-Agent": _USER_AGENT, "Accept": "text/html"},
        timeout=_HTTP_TIMEOUT_S,
    )
    response.raise_for_status()
    return response.text


@dataclass(frozen=True, slots=True)
class Universe:
    """Tradable universe loaded from YAML."""

    sp500: tuple[str, ...]
    nasdaq100: tuple[str, ...]
    snapshot: dict[str, Any] = field(default_factory=dict)

    @property
    def all_tickers(self) -> tuple[str, ...]:
        """Sorted, de-duplicated union of S&P 500 + Nasdaq 100."""
        return tuple(sorted({*self.sp500, *self.nasdaq100}))


# ---------------------------------------------------------------------------
# YAML I/O
# ---------------------------------------------------------------------------
def load_universe_yaml(path: str | Path) -> Universe:
    """Load a universe YAML file into a :class:`Universe`.

    Args:
        path: Path to ``universe_*.yaml``.

    Returns:
        :class:`Universe`. Tickers are upper-cased and de-duplicated
        within each list, preserving order.
    """
    p = Path(path)
    payload: dict[str, Any] = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    sp500 = _normalise_ticker_list(payload.get("sp500") or [])
    nasdaq100 = _normalise_ticker_list(payload.get("nasdaq100") or [])
    snapshot = dict(payload.get("snapshot") or {})
    return Universe(sp500=sp500, nasdaq100=nasdaq100, snapshot=snapshot)


def save_universe_yaml(
    path: str | Path,
    sp500: list[str],
    nasdaq100: list[str],
    snapshot: dict[str, Any] | None = None,
) -> None:
    """Write a universe YAML file with deterministic ordering."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    sp500_norm = _normalise_ticker_list(sp500)
    nasdaq_norm = _normalise_ticker_list(nasdaq100)
    snap = dict(snapshot or {})
    snap.setdefault(
        "fetched_at",
        datetime.now(UTC).isoformat(timespec="seconds"),
    )
    snap["sp500_count"] = len(sp500_norm)
    snap["nasdaq100_count"] = len(nasdaq_norm)
    snap["total_unique"] = len({*sp500_norm, *nasdaq_norm})

    payload = {
        "source": {
            "sp500_url": WIKI_SP500_URL,
            "nasdaq100_url": WIKI_NASDAQ100_URL,
        },
        "snapshot": snap,
        "sp500": list(sp500_norm),
        "nasdaq100": list(nasdaq_norm),
    }
    p.write_text(
        yaml.safe_dump(payload, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )


# ---------------------------------------------------------------------------
# Wikipedia scrapers (network)
# ---------------------------------------------------------------------------
def fetch_sp500_constituents() -> list[str]:
    """Scrape the current S&P 500 constituents from Wikipedia.

    Returns:
        Upper-cased ticker symbols, in the order Wikipedia returns them.
    """
    html = _fetch_wikipedia_html(WIKI_SP500_URL)
    tables = pd.read_html(StringIO(html))
    if not tables:
        msg = "No tables found on the S&P 500 Wikipedia page"
        raise RuntimeError(msg)
    df = tables[0]
    # Wikipedia uses "Symbol" (sometimes "Ticker symbol")
    col = _pick_symbol_column(df)
    return _normalise_ticker_list(df[col].tolist())


def fetch_nasdaq100_constituents() -> list[str]:
    """Scrape the current Nasdaq 100 constituents from Wikipedia.

    Returns:
        Upper-cased ticker symbols, in the order Wikipedia returns them.
    """
    html = _fetch_wikipedia_html(WIKI_NASDAQ100_URL)
    tables = pd.read_html(StringIO(html))
    if not tables:
        msg = "No tables found on the Nasdaq 100 Wikipedia page"
        raise RuntimeError(msg)
    # The constituents table title varies by revision; pick the first
    # table that has a Symbol/Ticker column with at least 90 rows.
    for tbl in tables:
        try:
            col = _pick_symbol_column(tbl)
        except KeyError:
            continue
        symbols = _normalise_ticker_list(tbl[col].tolist())
        if len(symbols) >= 90:
            return symbols
    msg = "Could not locate Nasdaq 100 constituent table on Wikipedia"
    raise RuntimeError(msg)


# ---------------------------------------------------------------------------
# Refresh (scrape + write)
# ---------------------------------------------------------------------------
def refresh_universe_yaml(target: str | Path) -> dict[str, Any]:
    """Scrape both indices and write the YAML file.

    Returns:
        Summary dict with counts and ``fetched_at``.
    """
    logger.info("Scraping S&P 500 constituents from Wikipedia...")
    sp500 = fetch_sp500_constituents()
    logger.info("Got {} S&P 500 tickers", len(sp500))

    logger.info("Scraping Nasdaq 100 constituents from Wikipedia...")
    nasdaq100 = fetch_nasdaq100_constituents()
    logger.info("Got {} Nasdaq 100 tickers", len(nasdaq100))

    snapshot = {
        "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    save_universe_yaml(target, sp500, nasdaq100, snapshot)
    snapshot["sp500_count"] = len(sp500)
    snapshot["nasdaq100_count"] = len(nasdaq100)
    snapshot["total_unique"] = len({*sp500, *nasdaq100})
    return snapshot


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _pick_symbol_column(df: pd.DataFrame) -> str:
    """Find the 'Symbol' / 'Ticker' column in a Wikipedia table."""
    candidates = ("Symbol", "Ticker", "Ticker symbol")
    for col in df.columns:
        if str(col).strip() in candidates:
            return str(col)
    msg = f"No symbol column among {list(df.columns)}"
    raise KeyError(msg)


def _normalise_ticker_list(values: list[Any]) -> tuple[str, ...]:
    """Upper-case, strip, drop blanks, de-duplicate (preserving order)."""
    seen: set[str] = set()
    out: list[str] = []
    for v in values:
        s = str(v).strip().upper()
        if not s or s in seen:
            continue
        seen.add(s)
        out.append(s)
    return tuple(out)


__all__ = [
    "Universe",
    "fetch_nasdaq100_constituents",
    "fetch_sp500_constituents",
    "load_universe_yaml",
    "refresh_universe_yaml",
    "save_universe_yaml",
]
