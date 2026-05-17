"""One-off : backfill annotation dates for pre-DEC-045 signals.

source: brief module 40 v2.0 + Trader RFC-Pos-1 acquittement.

Pre-DEC-045 signals (persisted via the original DEC-044
``backfill_signals_historical.py``) lack the 6 annotation/pivot_touch
ISO date columns. Rather than re-running the full yfinance backfill
(hours), this script re-detects the pivot from the cached OHLCV and
populates the 6 new columns in place via
``PersistenceStore.update_signal_annotations``.

Usage :

    python scripts/backfill_signal_annotations.py \
        --db state/signals_backfill.db \
        --cache-dir cache

The script iterates ``signals`` rows where
``pivot_first_touch_date IS NULL`` AND ``pivot_eur IS NOT NULL``, runs
``detect_pivot_horizontal`` + ``compute_annotation_dates`` against the
weekly resampled cache, and writes the 6 ISO dates.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from trader_bot.data.cache import OHLCVCache  # noqa: E402
from trader_bot.state.persistence import PersistenceStore  # noqa: E402
from trader_bot.strategy.config import load_strategy_config  # noqa: E402
from trader_bot.strategy.pivot import detect_pivot_horizontal  # noqa: E402
from trader_bot.strategy.scoring import (  # noqa: E402
    AnnotationDates,
    compute_annotation_dates,
)
from trader_bot.utils.logging import configure_logging, logger  # noqa: E402


def _fallback_annotations_from_pivot_eur(
    weekly_sliced: pd.DataFrame,
    pivot_eur: float,
    *,
    lookback_weeks: int,
    max_spread_pct: float,
    b1_trend_duration_weeks: int,
) -> AnnotationDates | None:
    """Build annotations from SQLite ``pivot_eur`` when re-detection fails.

    Scan the last ``lookback_weeks`` of weekly bars and pick those whose
    ``high`` falls within ``pivot_eur ± (max_spread_pct/2)``. First and
    last matching bars become annotation_2a/2b + pivot_first/last_touch.

    Returns ``None`` if no bar matches (genuine no-pivot case).
    """
    if pivot_eur is None or pivot_eur <= 0:
        return None
    window = weekly_sliced.iloc[-lookback_weeks:] if (
        len(weekly_sliced) > lookback_weeks
    ) else weekly_sliced
    tolerance = pivot_eur * max_spread_pct / 2.0
    matches: list[pd.Timestamp] = [
        idx for idx, row in window.iterrows()
        if abs(float(row["high"]) - pivot_eur) <= tolerance
    ]
    if not matches:
        return None
    first_iso = matches[0].date().isoformat()
    last_iso = matches[-1].date().isoformat()
    anno_1_start_iso = (
        matches[0] - pd.Timedelta(weeks=b1_trend_duration_weeks)
    ).date().isoformat()
    return AnnotationDates(
        annotation_1_start_date=anno_1_start_iso,
        annotation_1_end_date=first_iso,
        annotation_2a_date=first_iso,
        annotation_2b_date=last_iso,
        pivot_first_touch_date=first_iso,
        pivot_last_touch_date=last_iso,
    )

V2_YAML = ROOT / "configs" / "strategy_shl_us_v2.0.yaml"


def _to_weekly(daily: pd.DataFrame) -> pd.DataFrame:
    if daily.empty:
        return daily
    rules = {
        "open": "first", "high": "max", "low": "min",
        "close": "last", "volume": "sum",
    }
    return daily.resample("W-FRI").agg(rules).dropna()


def main() -> int:  # noqa: PLR0912, PLR0915
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--db", default="state/signals_backfill.db",
        help="SQLite DB path with the signals table",
    )
    parser.add_argument(
        "--cache-dir", default="cache",
        help=(
            "OHLCV parquet cache root — canonical convention "
            "``<root>/ohlcv/<frequency>/<ticker>.parquet`` "
            "(see ``src/trader_bot/data/cache.py`` docstring §Layout)."
        ),
    )
    parser.add_argument(
        "--config", default=str(V2_YAML),
        help="Strategy YAML (default v2.0)",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Print what would be updated but do not write.",
    )
    args = parser.parse_args()

    configure_logging(level="INFO")
    config = load_strategy_config(args.config)
    v2 = config.charter_v2_lsl
    if v2 is None:
        logger.error("v2.0 charter missing — load v2.0 YAML")
        return 1

    cfg_b4 = v2.filter_b_pattern.b4_pivot
    b1_trend_weeks = v2.filter_b_pattern.b1_trend.trend_duration_min_weeks

    db_path = Path(args.db)
    if not db_path.is_file():
        logger.error("DB not found: {}", db_path)
        return 1

    cache = OHLCVCache(Path(args.cache_dir))
    store = PersistenceStore(db_path, operating_mode="BACKTEST")

    # Direct SELECT to identify candidates (avoid pulling unused fields).
    conn = store._ensure_open()
    rows = conn.execute(
        "SELECT id, ticker, date_bo_weekly, pivot_eur FROM signals "
        "WHERE pivot_first_touch_date IS NULL AND pivot_eur IS NOT NULL",
    ).fetchall()
    logger.info("Found {} signals missing annotations", len(rows))

    updated = 0
    skipped_no_cache = 0
    skipped_no_pivot = 0

    for signal_id, ticker, bo_date_iso, pivot_eur in rows:
        cached = cache.get(ticker, "daily")
        if cached is None:
            logger.debug("[{}] {} cache miss — skip", ticker, signal_id)
            skipped_no_cache += 1
            continue
        daily, _actions, _meta = cached
        if daily.empty:
            skipped_no_cache += 1
            continue

        weekly = _to_weekly(daily)
        bo_ts = pd.Timestamp(bo_date_iso)
        weekly_sliced = weekly.loc[:bo_ts]
        if len(weekly_sliced) < cfg_b4.lookback_weeks // 2:
            skipped_no_cache += 1
            continue

        try:
            pivot = detect_pivot_horizontal(
                weekly_sliced,
                lookback_weeks=cfg_b4.lookback_weeks,
                min_touches=cfg_b4.min_touches,
                max_spread_pct=cfg_b4.max_spread_pct,
                min_separation_weeks=cfg_b4.min_separation_weeks,
                side="bullish",
                min_pattern_weeks=cfg_b4.min_pattern_weeks,
            )
        except Exception as err:
            logger.debug("[{}] pivot detect raised: {}", ticker, err)
            pivot = None

        if pivot is not None:
            anno = compute_annotation_dates(
                pivot, bo_ts, b1_trend_duration_weeks=b1_trend_weeks,
            )
        else:
            # Fallback : use SQLite pivot_eur + scan weekly highs for touches.
            # Handles signals where detect_pivot_horizontal re-detection
            # diverges from the original scoring run (cache/scoring drift).
            anno = _fallback_annotations_from_pivot_eur(
                weekly_sliced, float(pivot_eur),
                lookback_weeks=cfg_b4.lookback_weeks,
                max_spread_pct=cfg_b4.max_spread_pct,
                b1_trend_duration_weeks=b1_trend_weeks,
            )
            if anno is None:
                logger.debug(
                    "[{}] {} no pivot redetected + fallback empty"
                    " (pivot_eur={}) — skip",
                    ticker, signal_id, pivot_eur,
                )
                skipped_no_pivot += 1
                continue
            logger.debug(
                "[{}] {} pivot fallback from SQLite pivot_eur={}",
                ticker, signal_id, pivot_eur,
            )

        if args.dry_run:
            logger.info(
                "[DRY] {} ({}): 2a={} 2b={} first={} last={}",
                ticker, signal_id, anno.annotation_2a_date,
                anno.annotation_2b_date, anno.pivot_first_touch_date,
                anno.pivot_last_touch_date,
            )
        else:
            ok = store.update_signal_annotations(
                signal_id,
                annotation_1_start_date=anno.annotation_1_start_date,
                annotation_1_end_date=anno.annotation_1_end_date,
                annotation_2a_date=anno.annotation_2a_date,
                annotation_2b_date=anno.annotation_2b_date,
                pivot_first_touch_date=anno.pivot_first_touch_date,
                pivot_last_touch_date=anno.pivot_last_touch_date,
            )
            if ok:
                updated += 1

    logger.info(
        "Done: updated={}, skipped_no_cache={}, skipped_no_pivot={}",
        updated, skipped_no_cache, skipped_no_pivot,
    )
    store.close()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
