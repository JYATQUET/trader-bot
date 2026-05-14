"""End-to-end yfinance backtest demo — Phase 3b production-readiness sanity.

Runs the SHL-US v1.1 backtest pipeline on **real yfinance data** for a
hand-picked subset of S&P 500 mega-caps and produces the HTML / JSON
report via the Phase 3b reporting layer (DEC-014 / DEC-015).

Per ``docs/briefs/brief_backtest_demo_script_v1_0.md`` v1.0. **Script
utilitaire** — pas de tests automatisés, validation par run manuel.

Usage::

    .venv/Scripts/python.exe scripts/run_backtest_demo.py
    .venv/Scripts/python.exe scripts/run_backtest_demo.py \\
        --start 2022-01-01 --end 2024-12-31 \\
        --tickers AAPL,MSFT,NVDA --open

Output directory: ``out/backtest_<UTC_TIMESTAMP>/`` containing
``report.html`` + 4 core (records.jsonl / events.jsonl / metadata.json /
config.yaml) + 3 additional (metrics.json / equity_curve.csv /
regimes.csv).

Demo-only note: this script provides a **permissive earnings_lookup**
returning ``date(2099, 1, 1)`` so FILTER D2 (FAIL-CLOSED Q3) doesn't
veto every signal. In production (PAPER / PILOT) the earnings calendar
must be fetched from ``data.earnings.fetch_earnings_calendar`` —
that's Phase 4 wiring, not this demo.
"""

from __future__ import annotations

import argparse
import sys
import webbrowser
from datetime import UTC, date, datetime
from pathlib import Path

# Allow running as a script without installing the package.
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd  # noqa: E402

from trader_bot.backtest.runner import run_backtest  # noqa: E402
from trader_bot.backtest.types import BacktestConfig  # noqa: E402
from trader_bot.data.cache import OHLCVCache  # noqa: E402
from trader_bot.data.providers import YFinanceProvider  # noqa: E402
from trader_bot.data.universe import Universe  # noqa: E402
from trader_bot.reporting import generate_report  # noqa: E402
from trader_bot.strategy.config import (  # noqa: E402
    PortfolioConfig,
    load_strategy_config,
)
from trader_bot.utils.logging import configure_logging, logger  # noqa: E402

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
DEFAULT_TICKERS: tuple[str, ...] = (
    "AAPL", "MSFT", "NVDA", "GOOGL", "AMZN",
    "META", "TSLA", "AVGO", "ADBE", "COST",
    "LLY", "V", "JPM", "XOM", "WMT",
    "MA", "PG", "JNJ", "HD", "NFLX",
)
DEFAULT_START = "2022-01-01"
DEFAULT_END = "2024-12-31"
DEFAULT_STRATEGY_YAML = ROOT / "configs" / "strategy_shl_us_v1.1.yaml"
DEFAULT_OUTPUT_ROOT = ROOT / "out"
DEFAULT_CACHE_ROOT = ROOT / "cache"

# Yahoo indices the runner consumes via DataFeeder (BacktestConfig adds
# them to feeder_input internally; we pre-fetch so the DataFeeder hits
# the cache on init).
INDICES: tuple[str, ...] = ("^GSPC", "^IXIC", "^VIX")

# FX ticker consumed by DataFeeder for EUR/USD conversion (Phase 1 lock).
FX_TICKER = "EURUSD=X"

# SPY ticker for market-regime detection (separate code path from the
# runner; consumed by ``reporting.generate_report`` via
# ``compute_market_regimes`` REP-Q3 lock).
SPY_TICKER = "SPY"


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments per brief §2."""
    parser = argparse.ArgumentParser(
        description="End-to-end yfinance backtest demo for SHL-US v1.1.",
    )
    parser.add_argument("--start", default=DEFAULT_START,
                        help=f"Inclusive start date ISO (default {DEFAULT_START}).")
    parser.add_argument("--end", default=DEFAULT_END,
                        help=f"Inclusive end date ISO (default {DEFAULT_END}).")
    parser.add_argument(
        "--tickers", default=",".join(DEFAULT_TICKERS),
        help="Comma-separated tickers (default: 20 mega-caps).",
    )
    parser.add_argument(
        "--universe-yaml", default=None,
        help=(
            "Load tickers from a universe YAML file (Phase 7 module 31). "
            "Accepts either a single-source YAML "
            "(configs/universe_sp500_nasdaq100.yaml) or a combined YAML "
            "(configs/universe_combined.yaml). Overrides --tickers when set."
        ),
    )
    parser.add_argument(
        "--max-tickers", type=int, default=None,
        help=(
            "Optional ceiling on the number of tickers actually backtested "
            "(applied after --universe-yaml loading, deterministic by "
            "all_tickers priority order). Useful when the cached corpus "
            "is much smaller than the full universe (avoids long live "
            "fetches)."
        ),
    )
    parser.add_argument(
        "--strategy-config", default=str(DEFAULT_STRATEGY_YAML),
        help="Path to strategy YAML (default: configs/strategy_shl_us_v1.1.yaml).",
    )
    parser.add_argument(
        "--output-root", default=str(DEFAULT_OUTPUT_ROOT),
        help="Root directory for run output (default: ./out).",
    )
    parser.add_argument(
        "--cache-root", default=str(DEFAULT_CACHE_ROOT),
        help="Parquet cache root (default: ./cache).",
    )
    parser.add_argument(
        "--refresh", action="store_true",
        help="Bypass cache; force yfinance refresh.",
    )
    parser.add_argument(
        "--open", dest="open_browser", action="store_true",
        help="Auto-open report.html in default browser when done.",
    )
    parser.add_argument(
        "--warm-up-years", type=int, default=1,
        help="Years of warm-up data before signals (BTD-Q5, default 1).",
    )
    return parser.parse_args()


def _parse_iso(s: str, name: str) -> date:
    try:
        return date.fromisoformat(s)
    except ValueError as exc:
        raise SystemExit(f"Invalid {name} (ISO expected): {s}") from exc


def _prefetch_tickers(
    provider: YFinanceProvider,
    tickers: tuple[str, ...],
    *,
    start: date,
    end: date,
    refresh: bool,
    label: str,
) -> list[str]:
    """Fetch daily OHLCV for each ticker; return list of successes."""
    fetched: list[str] = []
    for ticker in tickers:
        try:
            provider.fetch_ohlcv(
                ticker, start, end, "daily",
                use_cache=not refresh, refresh=refresh,
            )
            fetched.append(ticker)
        except Exception as err:
            logger.warning(
                "{} fetch failed for {} — skipped: {}",
                label, ticker, err,
            )
    return fetched


def _format_size(path: Path) -> str:
    if not path.exists():
        return "—"
    size = path.stat().st_size
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / (1024 * 1024):.2f} MB"


def main() -> int:
    # Windows console defaults to cp1252 which cannot encode non-ASCII
    # arrows / em-dashes the logging stack may emit. Reconfigure to
    # utf-8 if the underlying stream supports it.
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        sys.stderr.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except (AttributeError, OSError):
        pass
    args = parse_args()
    configure_logging("INFO")

    start_d = _parse_iso(args.start, "--start")
    end_d = _parse_iso(args.end, "--end")
    if start_d > end_d:
        logger.error("start ({}) must be <= end ({})", start_d, end_d)
        return 1

    if args.universe_yaml:
        # Phase 7 module 31 — single-source OR combined multi-source YAML.
        from trader_bot.data.universe import (  # noqa: PLC0415
            load_universe_multi,
            load_universe_yaml,
        )
        yaml_path = Path(args.universe_yaml)
        loader = (
            load_universe_multi
            if "combined" in yaml_path.name
            else load_universe_yaml
        )
        universe_loaded = loader(yaml_path)
        tickers = universe_loaded.all_tickers
        logger.info(
            "Loaded {} tickers from {}", len(tickers), yaml_path,
        )
    else:
        tickers = tuple(
            t.strip().upper() for t in args.tickers.split(",") if t.strip()
        )
    if args.max_tickers is not None and args.max_tickers > 0:
        original = len(tickers)
        tickers = tickers[: args.max_tickers]
        if len(tickers) < original:
            logger.info(
                "Capped tickers at --max-tickers={} (was {})",
                args.max_tickers, original,
            )
    if not tickers:
        logger.error("no tickers provided after parsing --tickers/--universe-yaml")
        return 1

    output_root = Path(args.output_root)
    cache_root = Path(args.cache_root)
    timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    output_dir = output_root / f"backtest_{timestamp}"

    logger.info(
        "Backtest demo: {} tickers × {} → {} (warm_up={}y, refresh={})",
        len(tickers), start_d, end_d, args.warm_up_years, args.refresh,
    )

    # ── 1. Pre-fetch OHLCV + indices + SPY + FX ────────────────────
    cache = OHLCVCache(root=cache_root)
    provider = YFinanceProvider(cache=cache)

    fetched = _prefetch_tickers(
        provider, tickers, start=start_d, end=end_d,
        refresh=args.refresh, label="ticker",
    )
    if not fetched:
        logger.error("0 tickers fetched successfully — aborting.")
        return 1
    logger.info("Fetched {}/{} tickers OK.", len(fetched), len(tickers))

    _prefetch_tickers(
        provider, INDICES, start=start_d, end=end_d,
        refresh=args.refresh, label="index",
    )
    _prefetch_tickers(
        provider, (FX_TICKER,), start=start_d, end=end_d,
        refresh=args.refresh, label="FX",
    )
    # SPY is a separate fetch for market-regime detection in
    # generate_report (REP-Q3 lock — caller responsibility).
    _prefetch_tickers(
        provider, (SPY_TICKER,), start=start_d, end=end_d,
        refresh=args.refresh, label="SPY",
    )

    # ── 2. Build BacktestConfig + Universe inline ──────────────────
    strategy_cfg = load_strategy_config(Path(args.strategy_config))
    config = BacktestConfig(
        start_date=start_d,
        end_date=end_d,
        warm_up_years=args.warm_up_years,
        # Universe passed inline below — placeholder path (not loaded).
        universe_source="<inline>",
        strategy=strategy_cfg,
        portfolio=PortfolioConfig(),
        log_level="INFO",
        selection_seed=42,
        output_dir=None,
    )
    universe = Universe(sp500=tuple(fetched), nasdaq100=())

    # ── 3. Permissive earnings_lookup for demo ────────────────────
    # CLAUDE.md Q3 production-policy is FAIL-CLOSED: no earnings data →
    # no trade. For this demo we provide a stub returning a far-future
    # date so FILTER D2 doesn't veto every signal. Phase 4 PAPER /
    # PILOT will wire ``data.earnings.fetch_earnings_calendar``.
    far_future = date(2099, 1, 1)

    def demo_earnings_lookup(_ticker: str) -> date | None:
        return far_future

    # ── 4. Run the backtest ───────────────────────────────────────
    logger.info("Calling run_backtest(...) — this is where Phase 3b modules 1-11 converge.")
    result = run_backtest(
        config,
        cache=cache,
        universe=universe,
        earnings_lookup=demo_earnings_lookup,
    )
    logger.info(
        "Backtest done: {} records ({} executed / {} cancelled), {} events.",
        result.metadata.n_trades_total,
        result.metadata.n_trades_executed,
        result.metadata.n_trades_cancelled,
        len(result.events),
    )

    # ── 5. Build SPY history DataFrame for regimes ────────────────
    spy_cached = cache.get(SPY_TICKER, "daily")
    if spy_cached is None:
        logger.warning(
            "SPY not in cache — regimes section will be empty in report.",
        )
        spy_history = pd.DataFrame()
    else:
        ohlcv_df, _actions, _meta = spy_cached
        spy_history = ohlcv_df[["close"]].copy()

    # ── 6. Generate the report ────────────────────────────────────
    logger.info("Generating report under {}", output_dir)
    artifacts = generate_report(
        result=result,
        config=config,
        spy_history=spy_history,
        output_dir=output_dir,
        formats=["html", "json"],
        rf_annual=0.04,
        top_n_trades=10,
        initial_capital_eur=10000.0,
    )

    # ── 7. Stdout summary ─────────────────────────────────────────
    _print_summary(result, artifacts, tickers, fetched, start_d, end_d, output_dir)

    # ── 8. Optional browser auto-open (BTD-Q3) ────────────────────
    if args.open_browser and artifacts.html_path is not None:
        url = artifacts.html_path.resolve().as_uri()
        logger.info("Opening report in browser: {}", url)
        webbrowser.open(url)

    return 0


def _print_summary(
    result, artifacts, tickers, fetched, start_d, end_d, output_dir,
) -> None:
    """Print the human-friendly stdout summary block."""
    from trader_bot.reporting.equity_curve import compute_max_drawdown
    from trader_bot.reporting.metrics import compute_performance_metrics

    metrics = compute_performance_metrics(
        result.records, capital_eur=10000.0, rf_annual=0.04,
    )
    from trader_bot.reporting.equity_curve import build_equity_curve

    ec = build_equity_curve(
        result.records, initial_capital_eur=10000.0,
        start_date=start_d, end_date=end_d,
    )
    _, _, dd_days = compute_max_drawdown(ec)

    bar = "=" * 60
    print()
    print(bar)
    print(f"BACKTEST DEMO — {output_dir}")
    print(bar)
    print(f"Period      : {start_d} -> {end_d}")
    print(
        f"Tickers     : {len(fetched)}/{len(tickers)} fetched "
        f"({', '.join(fetched[:5])}{'...' if len(fetched) > 5 else ''})",
    )
    print(
        f"Trades      : {metrics.n_trades_executed} executed / "
        f"{metrics.n_trades_cancelled} cancelled",
    )
    if metrics.n_trades_executed > 0:
        print(f"Win rate    : {metrics.winrate * 100:.1f}%")
        print(f"Expectancy  : {metrics.expectancy_r:.2f} R")
        print(f"Sharpe      : {_fmt_metric(metrics.sharpe_annualized)}")
        print(f"Max DD      : {metrics.max_drawdown_pct:.2f}% ({dd_days} days)")
    else:
        print("Win rate    : N/A (no executed trades)")

    print()
    print("Files :")
    for label, p in [
        ("report.html", artifacts.html_path),
        ("records.jsonl", artifacts.records_path),
        ("events.jsonl", artifacts.events_path),
        ("metrics.json", artifacts.metrics_path),
        ("equity_curve.csv", artifacts.equity_curve_path),
        ("regimes.csv", artifacts.regimes_path),
        ("metadata.json", artifacts.metadata_path),
        ("config.yaml", artifacts.config_path),
    ]:
        if p is not None:
            print(f"  {label:<18} {_format_size(p)}")

    if artifacts.html_path is not None:
        print()
        print("Open in browser :")
        # Windows-friendly hint.
        print(f"  start {artifacts.html_path}")
    print(bar)


def _fmt_metric(value: float) -> str:
    import math
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "N/A"
    return f"{value:.2f}"


if __name__ == "__main__":
    raise SystemExit(main())
