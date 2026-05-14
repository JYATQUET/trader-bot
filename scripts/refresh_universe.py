"""Refresh the configured universe YAML files (Phase 1 + Phase 7).

Phase 1 source : S&P 500 + Nasdaq 100 via Wikipedia scrape →
``configs/universe_sp500_nasdaq100.yaml``.

Phase 7 source : Russell 2000 via iShares IWM holdings CSV →
``configs/universe_russell2000.yaml`` (with hardcoded fallback if
the download fails).

Usage::

    # Refresh both (default)
    python scripts/refresh_universe.py

    # Refresh a single source
    python scripts/refresh_universe.py --source sp500_nasdaq100
    python scripts/refresh_universe.py --source russell2000

Versioned via Git so each refresh produces an auditable diff
(documents survivorship bias over time).
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

# Allow running as a script without installing the package.
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from trader_bot.data.universe import (  # noqa: E402
    fetch_russell2000_from_ishares,
    refresh_universe_yaml,
    save_russell2000_yaml,
)
from trader_bot.utils.logging import configure_logging  # noqa: E402

SourceChoice = Literal["sp500_nasdaq100", "russell2000", "all"]


def refresh_sp500_nasdaq100(target: Path) -> dict[str, object]:
    """Wrap :func:`refresh_universe_yaml` for argparse routing."""
    summary = refresh_universe_yaml(target)
    print(
        f"Wrote {target}\n"
        f"  S&P 500     : {summary['sp500_count']}\n"
        f"  Nasdaq 100  : {summary['nasdaq100_count']}\n"
        f"  Unique total: {summary['total_unique']}\n"
        f"  Fetched at  : {summary['fetched_at']}",
    )
    return dict(summary)


def refresh_russell2000(target: Path) -> dict[str, object]:
    """Download iShares IWM holdings and write the Russell 2000 YAML.

    On failure (timeout, parse error, sanity bounds violation), falls
    back to the hardcoded list bundled in
    :data:`trader_bot.data.universe._RUSSELL_2000_FALLBACK_TICKERS`.
    """
    tickers, meta = fetch_russell2000_from_ishares()
    snapshot = {
        "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "source": meta.get("source"),
        "url": meta.get("url"),
        "count": meta.get("count"),
        "error": meta.get("error"),
    }
    save_russell2000_yaml(target, tickers, snapshot=snapshot)
    print(
        f"Wrote {target}\n"
        f"  Russell 2000 : {len(tickers)} (source={meta.get('source')})\n"
        f"  Fetched at   : {snapshot['fetched_at']}",
    )
    if meta.get("source") == "fallback":
        print(f"  WARN — fallback path used, reason: {meta.get('error')}")
    return {"russell2000_count": len(tickers), **snapshot}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Refresh universe YAML(s) from upstream sources.",
    )
    parser.add_argument(
        "--source",
        choices=["sp500_nasdaq100", "russell2000", "all"],
        default="all",
        help=(
            "Which universe source to refresh (default: all). "
            "'sp500_nasdaq100' scrapes Wikipedia ; 'russell2000' "
            "downloads iShares IWM holdings CSV."
        ),
    )
    args = parser.parse_args(argv)

    configure_logging()
    configs_dir = ROOT / "configs"

    if args.source in ("sp500_nasdaq100", "all"):
        target_main = configs_dir / "universe_sp500_nasdaq100.yaml"
        refresh_sp500_nasdaq100(target_main)
    if args.source in ("russell2000", "all"):
        target_russell = configs_dir / "universe_russell2000.yaml"
        refresh_russell2000(target_russell)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
