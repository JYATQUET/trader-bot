"""Build the 7 pivot test fixtures from yfinance.

Each fixture is a weekly OHLCV parquet snapshot saved under
``tests/fixtures/pivot/`` and committed to the repo for
reproducibility. The fixtures cover the 7 design v4 cases (§7 of
``docs/pivot_detection_design.md``).

Usage::

    python scripts/build_pivot_fixtures.py [--output-dir DIR]

Notes:
    * We pull **adjusted** weekly OHLCV via ``YFinanceProvider`` —
      consistent with the rest of the data pipeline. For AAPL
      2020-07-31 this means the assertion uses the post-split price
      (~$20.27 adjusted, equivalent to $81.08 raw).
    * For each case we fetch ``≈ 60`` weeks of history before the
      as-of date (more than the 26-week lookback so the algorithm
      has full context). Some cases need a daily companion fixture
      (case 7 = MSFT 2024-01-26 already-broken test feeds
      ``evaluate_filter_c``).
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from trader_bot.data.cache import OHLCVCache  # noqa: E402
from trader_bot.data.providers import YFinanceProvider  # noqa: E402
from trader_bot.utils.logging import configure_logging, logger  # noqa: E402

DEFAULT_OUTPUT_DIR = ROOT / "tests" / "fixtures" / "pivot"


@dataclass(frozen=True)
class PivotCase:
    """One row of design v4 §7."""

    slug: str
    ticker: str
    as_of: date
    history_weeks: int = 60
    needs_daily_companion: bool = False


CASES: tuple[PivotCase, ...] = (
    PivotCase(slug="case_1_aapl_2020_07_31", ticker="AAPL", as_of=date(2020, 7, 31)),
    PivotCase(slug="case_1bis_aapl_2020_12_18", ticker="AAPL", as_of=date(2020, 12, 18)),
    PivotCase(slug="case_2_nvda_2024_02_09", ticker="NVDA", as_of=date(2024, 2, 9)),
    PivotCase(slug="case_3_msft_2023_10_31", ticker="MSFT", as_of=date(2023, 10, 31)),
    PivotCase(slug="case_4_tsla_2022_12_15", ticker="TSLA", as_of=date(2022, 12, 15)),
    PivotCase(slug="case_5_gspc_2022_04_29", ticker="^GSPC", as_of=date(2022, 4, 29)),
    PivotCase(slug="case_6_nvda_2024_03_08", ticker="NVDA", as_of=date(2024, 3, 8)),
    PivotCase(
        slug="case_7_msft_2024_01_26",
        ticker="MSFT",
        as_of=date(2024, 1, 26),
        needs_daily_companion=True,
    ),
)


def build_one(
    case: PivotCase, provider: YFinanceProvider, target_dir: Path
) -> dict[str, int]:
    """Fetch + write the parquet(s) for a single case."""
    start = case.as_of - timedelta(weeks=case.history_weeks + 4)

    weekly_bundle = provider.fetch_ohlcv(
        case.ticker,
        start=start,
        end=case.as_of,
        frequency="weekly",
        refresh=True,
    )
    weekly_path = target_dir / f"{case.slug}.parquet"
    weekly_bundle.adjusted.to_parquet(weekly_path)

    counts = {"weekly": len(weekly_bundle.adjusted)}

    if case.needs_daily_companion:
        # Daily companion: 60 trading days ending at as_of (≈ 12 weeks
        # of context — enough for FILTER C's 21-day buffer).
        daily_bundle = provider.fetch_ohlcv(
            case.ticker,
            start=case.as_of - timedelta(days=120),
            end=case.as_of,
            frequency="daily",
            refresh=True,
        )
        daily_path = target_dir / f"{case.slug}.daily.parquet"
        daily_bundle.adjusted.to_parquet(daily_path)
        counts["daily"] = len(daily_bundle.adjusted)

    return counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"Where to write the parquet fixtures (default: {DEFAULT_OUTPUT_DIR})",
    )
    parser.add_argument(
        "--cache-dir",
        type=Path,
        default=ROOT / "cache",
        help="OHLCV cache root (passed to YFinanceProvider)",
    )
    args = parser.parse_args(argv)

    configure_logging()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    cache = OHLCVCache(root=args.cache_dir)
    provider = YFinanceProvider(cache=cache)

    print(f"Writing fixtures to {args.output_dir}")
    for case in CASES:
        try:
            counts = build_one(case, provider, args.output_dir)
        except Exception as err:
            logger.error("failed to build fixture {}: {}", case.slug, err)
            return 1
        suffix = (
            f", daily={counts['daily']}" if "daily" in counts else ""
        )
        print(
            f"  {case.slug:32s} ticker={case.ticker:6s} "
            f"as_of={case.as_of} weekly={counts['weekly']}{suffix}"
        )

    # Drop a metadata file so reviewers can see when fixtures were built.
    (args.output_dir / "README.md").write_text(
        "Pivot test fixtures built by `scripts/build_pivot_fixtures.py`.\n"
        f"Last refresh: {pd.Timestamp.now(tz='UTC').isoformat(timespec='seconds')}.\n"
        "These weekly OHLCV snapshots use ADJUSTED prices (consistent with the "
        "data pipeline). Cases 1–6 are TV-validated by the owner; case 7 is the "
        "internal already-broken-pivot integration test.\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
