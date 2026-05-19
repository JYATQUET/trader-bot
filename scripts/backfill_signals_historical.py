"""Backfill historical signals -> SQLite — module 39 v2.0 / DEC-044 Item 3.

source: brief module 39 v2.0 §4 Item 3 + Trader RFC-5 (acceptance = script
ops, not full run). Iterates the historical OHLCV cache for a tickers
universe, runs the v2.0_scoring pipeline at each weekly Friday, and
persists every signal whose ``score_total >= --min-score`` to the SQLite
``signals`` table.

Run on a small subset for acceptance :

    python scripts/backfill_signals_historical.py \
        --tickers COR.LS,ADOC.PA,AOF.DE \
        --start 2012-01-01 --end 2014-12-31 \
        --min-score 60 \
        --db state/dev.db

Full European + US backfill is asynchronous and may run hours
(yfinance rate limits). Jean-Yves launches it overnight.
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from trader_bot.data.cache import OHLCVCache  # noqa: E402
from trader_bot.data.providers import YFinanceProvider  # noqa: E402
from trader_bot.state.cluster_dedup import (  # noqa: E402
    compute_cluster_root_id,
)
from trader_bot.state.persistence import (  # noqa: E402
    PersistenceStore,
    SignalRecord,
)
from trader_bot.strategy.config import (  # noqa: E402
    StrategyConfig,
    load_strategy_config,
)
from trader_bot.strategy.filters_v2_lsl import (  # noqa: E402
    compute_lsl_trade_levels,
)
from trader_bot.strategy.pivot import (  # noqa: E402
    detect_pivot_chartiste,
    detect_pivot_horizontal,
)
from trader_bot.strategy.scoring import (  # noqa: E402
    compute_signal_score,
)
from trader_bot.utils.logging import configure_logging, logger  # noqa: E402

V2_YAML = ROOT / "configs" / "strategy_shl_us_v2.0.yaml"


def _to_weekly(daily: pd.DataFrame) -> pd.DataFrame:
    """Resample daily OHLCV -> weekly W-FRI bars (right-closed)."""
    if daily.empty:
        return daily
    rules = {
        "open": "first", "high": "max", "low": "min",
        "close": "last", "volume": "sum",
    }
    return daily.resample("W-FRI").agg(rules).dropna()


def _make_bullish_pivot_detector(
    config: StrategyConfig,
) -> Any:
    """Closure invoking pivot detector with v2.0 b4 params.

    DEC-051 module 45 / Round 3.4 Item 1 — kill-switch
    ``pivot_algorithm`` YAML dispatch :
    - ``"chartiste"`` → detect_pivot_chartiste (H1-H6 LSL Miss Monde p.7)
    - ``"legacy"``    → detect_pivot_horizontal (Phase 2-3 compat)
    """
    cfg_b4 = config.charter_v2_lsl.filter_b_pattern.b4_pivot  # type: ignore[union-attr]
    algorithm = getattr(cfg_b4, "pivot_algorithm", "legacy")

    def _detect(weekly: pd.DataFrame):
        if weekly.empty:
            return None
        try:
            if algorithm == "chartiste":
                if len(weekly) < cfg_b4.chartiste_lookback_max_weeks:
                    return None
                return detect_pivot_chartiste(
                    weekly,
                    ref_date=weekly.index[-1],
                    lookback_max_weeks=cfg_b4.chartiste_lookback_max_weeks,
                    pre_pattern_weeks=cfg_b4.chartiste_pre_pattern_weeks,
                    pivot_to_sommet_tol_pct=(
                        cfg_b4.chartiste_pivot_to_sommet_tol_pct
                    ),
                    c1_max_distance_pct=cfg_b4.chartiste_c1_max_distance_pct,
                    min_touches=cfg_b4.chartiste_min_touches,
                    touches_tolerance_pct=cfg_b4.chartiste_touches_tolerance_pct,
                )
            # Legacy fallback (preserved Phase 2-3 + escape hatch).
            if len(weekly) < cfg_b4.lookback_weeks // 2:
                return None
            return detect_pivot_horizontal(
                weekly,
                lookback_weeks=cfg_b4.lookback_weeks,
                min_touches=cfg_b4.min_touches,
                max_spread_pct=cfg_b4.max_spread_pct,
                min_separation_weeks=cfg_b4.min_separation_weeks,
                side="bullish",
                min_pattern_weeks=cfg_b4.min_pattern_weeks,
            )
        except Exception as err:
            logger.debug("pivot detector raised: {}", err)
            return None
    return _detect


def _market_from_ticker(ticker: str) -> str | None:
    """Derive market label from yfinance suffix (best-effort)."""
    if "." not in ticker:
        return "US"
    suffix_map = {
        "PA": "EURONEXT_PAR", "BR": "EURONEXT_BRU",
        "AS": "EURONEXT_AMS", "LS": "EURONEXT_LIS",
        "DE": "XETRA", "MI": "BORSA_ITALIANA",
        "L": "LSE", "MC": "BME_MADRID", "SW": "SIX_SWISS",
    }
    suffix = ticker.rsplit(".", 1)[1]
    return suffix_map.get(suffix, suffix)


def backfill_ticker(
    ticker: str,
    daily: pd.DataFrame,
    config: StrategyConfig,
    store: PersistenceStore,
    *,
    start: pd.Timestamp,
    end: pd.Timestamp,
    min_score: int,
) -> int:
    """Run scoring on every Friday in ``[start, end]`` and persist signals.

    Returns the count of signals inserted for ``ticker``.
    """
    if daily.empty:
        logger.warning("[{}] empty daily — skip", ticker)
        return 0

    weekly = _to_weekly(daily)
    if weekly.empty:
        logger.warning("[{}] empty weekly — skip", ticker)
        return 0

    pivot_detector = _make_bullish_pivot_detector(config)

    # DEC-049 module 43 — cluster dedup config (RFC-1 Option C hybride,
    # online path). Resolve YAML window adaptive once per ticker.
    cluster_cfg = config.charter_v2_lsl.cluster_dedup  # type: ignore[union-attr]
    cluster_enabled = bool(cluster_cfg.enabled)
    cluster_window = dict(cluster_cfg.window_weeks_by_pattern_type)

    inserted = 0
    fridays = weekly.loc[start:end].index
    market = _market_from_ticker(ticker)

    for friday in fridays:
        # Run scoring at this Friday (potential breakout week).
        try:
            score = compute_signal_score(
                weekly, daily, pivot=None,
                config=config,
                ref_date=friday,
                breakout_date=friday,
                pivot_detector=pivot_detector,
            )
        except Exception as err:
            logger.debug("[{}] {} scoring error: {}", ticker, friday, err)
            continue

        if score.score_total < min_score:
            continue

        # Compute LSL trade levels (regle 1/1 + -1.5) on the daily side.
        pivot_value = None
        pattern_type = None
        for crit in score.breakdown:
            if crit.name == "b4" and isinstance(crit.value, dict):
                pivot_value = crit.value.get("pivot_value")
            if crit.name == "b3" and isinstance(crit.value, dict):
                pattern_type = crit.value.get("pattern_type")

        entry_eur = stop_eur = r_amp = r1 = r2 = None
        r_initial_pct = None
        if pivot_value is not None:
            levels = compute_lsl_trade_levels(
                daily, pivot_value, friday,
            )
            if levels is not None:
                entry_eur = levels.entry_ref
                stop_eur = levels.stop_loss
                r_amp = levels.amplitude
                r1 = levels.target_1r
                r2 = levels.target_2r
                if entry_eur > 0:
                    r_initial_pct = (
                        (entry_eur - stop_eur) / entry_eur * 100
                    )

        now = datetime.now(tz=UTC)
        anno = score.annotation_dates

        # DEC-049 module 43 / RFC-1 Option C online path — resolve cluster
        # root BEFORE insert_signal to write the pointer atomically.
        # The helper uses ticker + bo_date + pattern_type and queries
        # existing roots in the adaptive window ; returns None if this
        # signal is itself a new root.
        cluster_root_id = compute_cluster_root_id(
            store, ticker=ticker, bo_date=friday,
            pattern_type=pattern_type,
            window_weeks_by_pattern=cluster_window,
            enabled=cluster_enabled,
        )

        rec = SignalRecord(
            signal_id=None,
            ticker=ticker,
            market=market,
            date_bo_weekly=friday.date().isoformat(),
            date_bo_daily=None,
            pattern_type=pattern_type,
            pivot_eur=pivot_value,
            entry_eur=entry_eur,
            stop_loss_eur=stop_eur,
            r_amplitude_pct=(
                r_amp / pivot_value * 100 if r_amp and pivot_value else None
            ),
            r1_target_eur=r1,
            r2_target_eur=r2,
            r3_target_eur=None,
            r_initial_pct=r_initial_pct,
            score_total=score.score_total,
            score_filter_b=score.score_filter_b,
            score_filter_c=score.score_filter_c,
            score_filter_d=score.score_filter_d,
            score_bonus=score.score_bonus,
            score_malus=score.score_malus,
            score_breakdown_json=score.to_json(),
            level=score.level,
            charter_version="v2.0_scoring",
            detected_at=now,
            created_at=now,
            annotation_1_start_date=anno.annotation_1_start_date,
            annotation_1_end_date=anno.annotation_1_end_date,
            annotation_2a_date=anno.annotation_2a_date,
            annotation_2b_date=anno.annotation_2b_date,
            pivot_first_touch_date=anno.pivot_first_touch_date,
            pivot_last_touch_date=anno.pivot_last_touch_date,
            # DEC-047bis module 42-bis — wire 3 fields population
            # (fix issue #1 DEC-047 CONDITIONAL post-backfill #4 :
            # 0 % peuplement schema OK Item 8a module 42 mais wire
            # upstream incomplet).
            peak_date=anno.peak_date,
            bo_chartiste_date=anno.bo_chartiste_date,
            pattern_high=anno.pattern_high,
            # DEC-049 module 43 / RFC-1 Option C — cluster pointer
            # populated inline (None = this signal is a new root,
            # int = signal_id of the parent root in adaptive window).
            cluster_root_signal_id=cluster_root_id,
        )
        store.insert_signal(rec)
        inserted += 1
        logger.info(
            "[{}] {} score={} level={} pivot={}",
            ticker, friday.date(), score.score_total, score.level,
            pivot_value,
        )

    return inserted


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--tickers", required=True,
        help="Comma-separated yfinance tickers (e.g. COR.LS,ADOC.PA)",
    )
    parser.add_argument("--start", required=True, help="ISO date YYYY-MM-DD")
    parser.add_argument("--end", required=True, help="ISO date YYYY-MM-DD")
    parser.add_argument("--min-score", type=int, default=0)
    parser.add_argument(
        "--db", default="state/signals_backfill.db",
        help="SQLite DB path (created if missing)",
    )
    parser.add_argument(
        "--cache-dir", default="cache",
        help=(
            "OHLCV parquet cache root — canonical convention "
            "``<root>/ohlcv/<frequency>/<ticker>.parquet`` "
            "(see ``src/trader_bot/data/cache.py`` docstring §Layout). "
            "Earlier default ``cache/ohlcv`` created a buggy double "
            "``cache/ohlcv/ohlcv/`` sub-tree (post-DEC-045 fix)."
        ),
    )
    parser.add_argument(
        "--config", default=str(V2_YAML),
        help="Strategy YAML (default v2.0)",
    )
    parser.add_argument(
        "--no-fetch", action="store_true",
        help="Skip yfinance fetch — cache must already contain the tickers.",
    )
    args = parser.parse_args()

    configure_logging(level="INFO")
    config = load_strategy_config(args.config)
    if config.charter_v2_lsl is None:
        logger.error("config has no charter_v2_lsl — load v2.0 YAML")
        return 1
    if config.charter_v2_lsl.scoring is None:
        logger.error("config has no scoring section — extend v2.0 YAML")
        return 1

    tickers = [t.strip() for t in args.tickers.split(",") if t.strip()]
    start = pd.Timestamp(args.start)
    end = pd.Timestamp(args.end)

    cache = OHLCVCache(Path(args.cache_dir))
    # Attach cache to provider so fetch_ohlcv handles cache get/put automatically.
    provider = YFinanceProvider(cache=cache) if not args.no_fetch else None

    db_path = Path(args.db)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    store = PersistenceStore(db_path, operating_mode="BACKTEST")

    total_inserted = 0
    for ticker in tickers:
        try:
            # Extend window for SMA warmup (2 extra years).
            fetch_start = start - pd.Timedelta(days=2 * 365)
            daily: pd.DataFrame | None = None
            if provider is not None:
                # Provider transparently handles cache (use_cache=True default).
                bundle = provider.fetch_ohlcv(
                    ticker, fetch_start.date(), end.date(),
                    frequency="daily",
                )
                daily = bundle.adjusted if bundle is not None else None
            else:
                # --no-fetch mode: read from cache directly.
                cached = cache.get(ticker, "daily")
                if cached is not None:
                    ohlcv, _actions, _meta = cached
                    daily = ohlcv
        except Exception as err:
            logger.exception("[{}] data fetch failed: {}", ticker, err)
            continue

        if daily is None or daily.empty:
            logger.warning("[{}] no daily data available — skip", ticker)
            continue

        count = backfill_ticker(
            ticker, daily, config, store,
            start=start, end=end, min_score=args.min_score,
        )
        logger.info("[{}] {} signals inserted", ticker, count)
        total_inserted += count

    logger.info("Total signals inserted: {}", total_inserted)
    store.close()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
