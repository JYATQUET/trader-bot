"""Refresh the S&P 500 + Nasdaq 100 universe YAML from Wikipedia.

Scrapes the current constituent tables from Wikipedia and rewrites
``configs/universe_sp500_nasdaq100.yaml`` in place. Versioned via Git so
each refresh produces an auditable diff (which documents survivorship bias
over time).

Usage:
    python scripts/refresh_universe.py
"""

from __future__ import annotations

import sys
from pathlib import Path

# Allow running as a script without installing the package
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from trader_bot.data.universe import refresh_universe_yaml  # noqa: E402
from trader_bot.utils.logging import configure_logging  # noqa: E402


def main() -> int:
    configure_logging()
    target = ROOT / "configs" / "universe_sp500_nasdaq100.yaml"
    summary = refresh_universe_yaml(target)
    print(
        f"Wrote {target}\n"
        f"  S&P 500     : {summary['sp500_count']}\n"
        f"  Nasdaq 100  : {summary['nasdaq100_count']}\n"
        f"  Unique total: {summary['total_unique']}\n"
        f"  Fetched at  : {summary['fetched_at']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
