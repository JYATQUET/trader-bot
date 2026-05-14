"""Tradable universe: load / scrape / save the SP500 + Nasdaq 100 list,
and (Phase 7) optionally Russell 2000 mid-caps + IBD 50 growth picks.

* :func:`load_universe_yaml` — read a single-source universe YAML.
* :func:`load_universe_multi` — Phase 7 (PH7-D4) — merge several
  universe YAMLs declared in ``configs/universe_combined.yaml``.
* :func:`save_universe_yaml` — write a YAML file (used by the refresh
  script).
* :func:`fetch_sp500_constituents` / :func:`fetch_nasdaq100_constituents` —
  scrape Wikipedia (network).
* :func:`fetch_russell2000_from_ishares` — Phase 7 (PH7-D3) — download
  the iShares IWM holdings CSV and parse equity tickers (with
  hardcoded fallback list on network failure).
* :func:`refresh_universe_yaml` — combine: scrape both Wikipedia
  indices, write the legacy SP500 + Nasdaq 100 YAML.

Survivorship bias warning: see CLAUDE.md and IDEAS.md (IDEA-001).
"""

from __future__ import annotations

import csv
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
#: iShares IWM (Russell 2000 ETF) holdings CSV — verified live
#: 2026-05-14 (1946 lignes / ~1936 equity tickers). 9-line header
#: metadata then column header line then data rows ; UTF-8 BOM.
ISHARES_IWM_HOLDINGS_URL = (
    "https://www.ishares.com/us/products/239710/ishares-russell-2000-etf/"
    "1467271812596.ajax?fileType=csv&fileName=IWM_holdings&dataType=fund"
)

#: PH7-D5 sanity bounds — Russell 2000 has ~2000 constituents.
#: Reject downloads outside this window as likely corrupted.
_RUSSELL_MIN_COUNT: int = 1500
_RUSSELL_MAX_COUNT: int = 2200

#: PH7-D3 fallback if the iShares download fails — ~60 mid-cap growth
#: names commonly cited by IBD/MarketSmith methodology (manually
#: curated 2026-05-14, refresh periodically). Not authoritative ; only
#: used as a degraded backstop so the bot doesn't lose all Russell
#: exposure on a single bad fetch.
_RUSSELL_2000_FALLBACK_TICKERS: tuple[str, ...] = (
    "ANET", "DKNG", "RH", "OLLI", "SMAR", "AXON", "FIVE", "FN", "CRDO",
    "BE", "CDE", "STRL", "ELF", "IDXX", "ZIM", "TPL", "GFS", "ONON",
    "AFRM", "CROX", "DASH", "RBLX", "RIVN", "U", "PATH", "TWLO", "DT",
    "CFLT", "BILL", "GTLB", "S", "ZS", "PANW", "DDOG", "MDB", "OKTA",
    "NET", "FROG", "ESTC", "AYX", "TEAM", "WDAY", "ZM", "DOCU", "HUBS",
    "VEEV", "TYL", "NOW", "INTU", "ADBE", "ANSS", "CDNS", "SNPS",
    "CRM", "ORCL", "MSFT", "AAPL", "AMZN", "NVDA", "META",
)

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
    """Tradable universe loaded from YAML.

    Phase 7 extension (DEC-030) adds two optional source tuples for
    Russell 2000 mid-caps and IBD 50 growth picks. They default to
    empty tuples so legacy single-source callers (DEC-013 backtest
    runner + Phase 1 CLI) stay compatible without changes.
    """

    sp500: tuple[str, ...]
    nasdaq100: tuple[str, ...]
    russell2000: tuple[str, ...] = ()
    ibd50: tuple[str, ...] = ()
    snapshot: dict[str, Any] = field(default_factory=dict)

    @property
    def all_tickers(self) -> tuple[str, ...]:
        """Priority-ordered, de-duplicated union of the four sources.

        Per Strategist R3-D1 Phase 7 — iteration order is
        ``sp500 → nasdaq100 → russell2000 → ibd50``. Each ticker is
        upper-cased and the first source to mention it wins. This
        keeps mega-caps first in caller iterations (filter ordering
        / debugging readability) and dedups across overlapping
        sources (a ticker promoted from Russell 2000 into the S&P
        500 only appears once, in its mega-cap slot).
        """
        seen: set[str] = set()
        result: list[str] = []
        for source in (
            self.sp500, self.nasdaq100, self.russell2000, self.ibd50,
        ):
            for ticker in source:
                upper = ticker.upper()
                if upper not in seen:
                    seen.add(upper)
                    result.append(upper)
        return tuple(result)


# ---------------------------------------------------------------------------
# YAML I/O
# ---------------------------------------------------------------------------
def load_universe_yaml(path: str | Path) -> Universe:
    """Load a universe YAML file into a :class:`Universe`.

    Phase 7 (PH7-D4) — also recognises ``russell2000`` and ``ibd50``
    top-level keys when present (legacy YAMLs lacking these keys load
    fine with empty tuples).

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
    russell2000 = _normalise_ticker_list(payload.get("russell2000") or [])
    ibd50 = _normalise_ticker_list(payload.get("ibd50") or [])
    snapshot = dict(payload.get("snapshot") or {})
    return Universe(
        sp500=sp500, nasdaq100=nasdaq100,
        russell2000=russell2000, ibd50=ibd50,
        snapshot=snapshot,
    )


def load_universe_multi(combined_path: str | Path) -> Universe:
    """Load and merge multiple universe YAMLs via a combined config.

    Per Phase 7 PH7-D4 + UE-Q6 — ``configs/universe_combined.yaml``
    declares an ordered list of source YAML files (relative to its
    own parent dir) ; each source contributes its ticker lists to
    the corresponding :class:`Universe` field. Sources flagged
    ``optional: true`` are silently skipped when their file is
    missing ; non-optional missing files raise
    :class:`FileNotFoundError`.

    Sources may declare a ``role`` (``sp500_nasdaq100`` /
    ``russell2000`` / ``ibd50``) to route their content into the
    right :class:`Universe` field. When ``role`` is absent, the
    function falls back to the source's own top-level YAML keys.

    Args:
        combined_path: Path to ``universe_combined.yaml``.

    Returns:
        Merged :class:`Universe` (sp500/nasdaq100/russell2000/ibd50
        de-duped per-field uppercase preserving insertion order).

    Raises:
        FileNotFoundError: If a non-optional source file is missing.
    """
    cp = Path(combined_path)
    payload: dict[str, Any] = (
        yaml.safe_load(cp.read_text(encoding="utf-8")) or {}
    )
    sources = payload.get("sources") or []
    base_dir = cp.parent

    aggregated_sp500: list[str] = []
    aggregated_nasdaq100: list[str] = []
    aggregated_russell2000: list[str] = []
    aggregated_ibd50: list[str] = []
    snapshots: list[dict[str, Any]] = []

    for source in sources:
        file_name = source.get("file")
        if not file_name:
            continue
        source_path = base_dir / file_name
        optional = bool(source.get("optional", False))
        if not source_path.exists():
            if optional:
                logger.bind(
                    event="universe_source_skipped",
                    name=source.get("name"),
                    path=str(source_path),
                ).info(
                    "Universe source {} skipped (optional, file missing).",
                    source.get("name"),
                )
                continue
            msg = (
                f"Universe source {source.get('name')!r} required but file "
                f"{source_path} not found."
            )
            raise FileNotFoundError(msg)
        loaded = load_universe_yaml(source_path)
        snapshots.append({
            "name": source.get("name"),
            "file": file_name,
            "role": source.get("role"),
            **(loaded.snapshot or {}),
        })
        role = source.get("role")
        if role == "russell2000":
            aggregated_russell2000.extend(loaded.russell2000 or loaded.sp500)
        elif role == "ibd50":
            aggregated_ibd50.extend(loaded.ibd50 or loaded.sp500)
        else:
            # Default routing : sp500 + nasdaq100 fields propagate
            # verbatim ; an explicit ``role: sp500_nasdaq100`` reads
            # the same.
            aggregated_sp500.extend(loaded.sp500)
            aggregated_nasdaq100.extend(loaded.nasdaq100)
            aggregated_russell2000.extend(loaded.russell2000)
            aggregated_ibd50.extend(loaded.ibd50)

    merged = Universe(
        sp500=_normalise_ticker_list(aggregated_sp500),
        nasdaq100=_normalise_ticker_list(aggregated_nasdaq100),
        russell2000=_normalise_ticker_list(aggregated_russell2000),
        ibd50=_normalise_ticker_list(aggregated_ibd50),
        snapshot={
            "combined_from": str(cp),
            "sources": snapshots,
            "loaded_at": datetime.now(UTC).isoformat(timespec="seconds"),
        },
    )
    logger.bind(
        event="universe_multi_loaded",
        path=str(cp),
        n_sources=len(snapshots),
        n_total=len(merged.all_tickers),
    ).info(
        "Multi-source universe loaded ({} sources, {} unique tickers).",
        len(snapshots), len(merged.all_tickers),
    )
    return merged


def save_russell2000_yaml(
    path: str | Path,
    russell2000: list[str],
    snapshot: dict[str, Any] | None = None,
) -> None:
    """Write a single-source Russell 2000 universe YAML (Phase 7)."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    russell_norm = _normalise_ticker_list(russell2000)
    snap = dict(snapshot or {})
    snap.setdefault(
        "fetched_at", datetime.now(UTC).isoformat(timespec="seconds"),
    )
    snap["russell2000_count"] = len(russell_norm)
    payload = {
        "source": {"russell2000_url": ISHARES_IWM_HOLDINGS_URL},
        "snapshot": snap,
        "russell2000": list(russell_norm),
    }
    p.write_text(
        yaml.safe_dump(payload, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )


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
# Russell 2000 — iShares IWM holdings CSV (Phase 7 PH7-D3).
# ---------------------------------------------------------------------------
def _parse_ishares_iwm_csv(csv_text: str) -> list[str]:
    """Parse iShares IWM holdings CSV text → equity ticker list.

    Format (verified 2026-05-14) :

    * UTF-8 BOM at start (caller must decode with ``utf-8-sig``).
    * 9 metadata lines (fund name, holdings date, inception, etc.).
    * Empty line.
    * Header line ``Ticker,Name,Sector,Asset Class,...``.
    * Data rows with quoted strings ; rows where ``Asset Class !=
      "Equity"`` (cash, derivatives) are excluded ; placeholder rows
      where ticker is empty or ``"-"`` are also excluded.

    Args:
        csv_text: Full CSV body (already decoded, BOM stripped or not).

    Returns:
        Upper-cased ticker list in the order iShares returns them.
    """
    text = csv_text.lstrip("﻿")
    reader = csv.reader(StringIO(text))
    rows = list(reader)
    # Find the header row (column line) — first row containing
    # both "Ticker" and "Asset Class".
    header_idx = -1
    for idx, row in enumerate(rows):
        if len(row) >= 4 and row[0].strip() == "Ticker" and any(
            "Asset Class" in c for c in row
        ):
            header_idx = idx
            break
    if header_idx < 0:
        msg = "iShares CSV: header row 'Ticker,...,Asset Class' not found"
        raise ValueError(msg)
    header = [c.strip() for c in rows[header_idx]]
    try:
        ticker_col = header.index("Ticker")
        asset_class_col = header.index("Asset Class")
    except ValueError as exc:
        msg = f"iShares CSV: missing column ({exc})"
        raise ValueError(msg) from exc

    tickers: list[str] = []
    for row in rows[header_idx + 1 :]:
        if len(row) <= max(ticker_col, asset_class_col):
            continue
        raw_ticker = row[ticker_col].strip().strip('"')
        asset_class = row[asset_class_col].strip().strip('"')
        if not raw_ticker or raw_ticker == "-":
            continue
        if asset_class != "Equity":
            continue
        tickers.append(raw_ticker.upper())
    return tickers


def fetch_russell2000_from_ishares(
    *,
    url: str = ISHARES_IWM_HOLDINGS_URL,
    timeout: float = _HTTP_TIMEOUT_S,
    user_agent: str = _USER_AGENT,
    use_fallback_on_failure: bool = True,
) -> tuple[list[str], dict[str, Any]]:
    """Download iShares IWM holdings CSV and return parsed tickers.

    Per Phase 7 PH7-D3 + PH7-D5 sanity bounds ``[1500, 2200]`` :

    * Successful download → parse, validate count, return ``(tickers,
      meta)`` with ``meta["source"] = "ishares"``.
    * Network failure OR parse error OR count out-of-bounds (if
      ``use_fallback_on_failure``) → fall back to
      :data:`_RUSSELL_2000_FALLBACK_TICKERS` with ``meta["source"]
      = "fallback"`` and a logger ``WARN``.
    * Network failure AND ``use_fallback_on_failure=False`` →
      re-raise the underlying exception.

    Args:
        url: Override the iShares CSV endpoint (tests).
        timeout: HTTP timeout in seconds.
        user_agent: HTTP User-Agent header.
        use_fallback_on_failure: When ``True`` (default), degrade
            gracefully to the hardcoded fallback list on any error.

    Returns:
        ``(tickers, meta)`` — ``tickers`` is an upper-cased list ;
        ``meta`` carries ``source``, ``count``, ``url`` and any
        ``error`` string when the fallback was used.
    """
    try:
        response = requests.get(
            url,
            headers={"User-Agent": user_agent, "Accept": "text/csv"},
            timeout=timeout,
        )
        response.raise_for_status()
        tickers = _parse_ishares_iwm_csv(response.text)
        if not (_RUSSELL_MIN_COUNT <= len(tickers) <= _RUSSELL_MAX_COUNT):
            msg = (
                f"iShares download tickers count={len(tickers)} outside "
                f"sanity bounds [{_RUSSELL_MIN_COUNT}, {_RUSSELL_MAX_COUNT}]"
            )
            raise ValueError(msg)
    except Exception as exc:  # noqa: BLE001 — fallback path covers all
        if not use_fallback_on_failure:
            raise
        logger.bind(
            event="russell2000_download_failed",
            url=url,
            error=str(exc),
        ).warning(
            "iShares download failed ({}). Falling back to {} hardcoded "
            "tickers.", exc, len(_RUSSELL_2000_FALLBACK_TICKERS),
        )
        return (
            list(_RUSSELL_2000_FALLBACK_TICKERS),
            {
                "source": "fallback",
                "count": len(_RUSSELL_2000_FALLBACK_TICKERS),
                "url": url,
                "error": str(exc),
            },
        )
    logger.bind(
        event="russell2000_downloaded",
        url=url, count=len(tickers),
    ).info("iShares download success: {} Russell 2000 tickers.", len(tickers))
    return tickers, {"source": "ishares", "count": len(tickers), "url": url}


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
    "ISHARES_IWM_HOLDINGS_URL",
    "Universe",
    "fetch_nasdaq100_constituents",
    "fetch_russell2000_from_ishares",
    "fetch_sp500_constituents",
    "load_universe_multi",
    "load_universe_yaml",
    "refresh_universe_yaml",
    "save_russell2000_yaml",
    "save_universe_yaml",
]
