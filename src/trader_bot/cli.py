"""Trader-Bot CLI (typer).

Phase 1 surface:

* ``trader-bot data fetch TICKER --start --end [--frequency daily|weekly]``
* ``trader-bot universe show``
* ``trader-bot universe refresh``
"""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

import typer

from trader_bot.dashboard.main import dashboard_app
from trader_bot.data.cache import OHLCVCache
from trader_bot.data.providers import YFinanceProvider
from trader_bot.data.universe import (
    load_universe_yaml,
    refresh_universe_yaml,
)
from trader_bot.utils.logging import configure_logging, logger

app = typer.Typer(help="Trader-Bot v1 — SHL-US v1.1 swing long agent")
data_app = typer.Typer(help="Data layer commands")
universe_app = typer.Typer(help="Universe commands")
app.add_typer(data_app, name="data")
app.add_typer(universe_app, name="universe")
app.add_typer(dashboard_app, name="dashboard")

DEFAULT_CACHE_DIR = Path("./cache")
DEFAULT_UNIVERSE_YAML = Path("configs/universe_sp500_nasdaq100.yaml")


def _parse_date(value: str) -> date:
    return datetime.strptime(value, "%Y-%m-%d").date()


@data_app.command("fetch")
def data_fetch(
    ticker: str = typer.Argument(..., help="Symbol (e.g. AAPL)"),
    start: str = typer.Option(..., help="ISO date YYYY-MM-DD"),
    end: str = typer.Option(..., help="ISO date YYYY-MM-DD"),
    frequency: str = typer.Option("daily", help="daily | weekly"),
    cache_dir: Path = typer.Option(DEFAULT_CACHE_DIR, help="Cache root"),
    refresh: bool = typer.Option(False, help="Force network refresh"),
) -> None:
    """Fetch OHLCV for a single ticker and print a summary."""
    configure_logging()
    cache = OHLCVCache(root=cache_dir)
    provider = YFinanceProvider(cache=cache)
    bundle = provider.fetch_ohlcv(
        ticker,
        start=_parse_date(start),
        end=_parse_date(end),
        frequency=frequency,
        refresh=refresh,
    )
    typer.echo(
        f"{bundle.ticker} {bundle.frequency}: {len(bundle.raw)} rows "
        f"({bundle.raw.index.min().date()} → {bundle.raw.index.max().date()})"
    )
    if not bundle.actions.empty:
        typer.echo(f"  actions: {len(bundle.actions)} events")


@universe_app.command("show")
def universe_show(
    path: Path = typer.Option(DEFAULT_UNIVERSE_YAML, help="Universe YAML"),
) -> None:
    """Print a one-line summary of the configured universe."""
    universe = load_universe_yaml(path)
    typer.echo(
        f"S&P 500: {len(universe.sp500)}, "
        f"Nasdaq 100: {len(universe.nasdaq100)}, "
        f"unique total: {len(universe.all_tickers)}"
    )
    fetched = universe.snapshot.get("fetched_at", "—")
    typer.echo(f"snapshot fetched_at: {fetched}")


@universe_app.command("refresh")
def universe_refresh(
    path: Path = typer.Option(DEFAULT_UNIVERSE_YAML, help="Universe YAML"),
) -> None:
    """Scrape Wikipedia and overwrite the universe YAML file."""
    configure_logging()
    summary = refresh_universe_yaml(path)
    logger.info("Universe refreshed: {}", summary)
    typer.echo(f"OK — {summary}")


if __name__ == "__main__":
    app()
