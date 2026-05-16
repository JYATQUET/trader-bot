"""Dashboard OHLCV API — module 40 v2.0 / DEC-045 Item 2.

source: brief module 40 v2.0 §4 Item 2 + Trader RFCs 5/6 acquittés.

Serves OHLCV history from the parquet cache to the Lightweight Charts
frontend (push-data model, no UDF datafeed). Format aligned with LWC
``setData()`` expectations :

    {
      "candles": [{"time": "YYYY-MM-DD", "open": ..., "high": ...,
                   "low": ..., "close": ...}, ...],
      "volumes": [{"time": "YYYY-MM-DD", "value": ..., "color": ...}, ...]
    }

RFC-5 : ISO ``YYYY-MM-DD`` strict server+client (cohérent
:func:`trader_bot.strategy.scoring.compute_annotation_dates`).

RFC-6 : Pydantic response models + ``pattern=`` (pas ``regex=``,
déprécié FastAPI 0.110+) + 422 automatique sur validation invalide.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from fastapi import APIRouter, FastAPI, HTTPException, Query
from pydantic import BaseModel

from trader_bot.data.cache import OHLCVCache
from trader_bot.utils.logging import logger

# Cache root — canonical OHLCVCache convention :
# OHLCVCache(root) expects ``<root>/ohlcv/<frequency>/<ticker>.parquet``
# (cache.py docstring §Layout). Env var override possible Phase 5+ if needed.
DEFAULT_CACHE_ROOT = Path("cache")

# ISO date regex (Query pattern, FastAPI 0.110+ syntax).
_ISO_DATE_PATTERN = r"^\d{4}-\d{2}-\d{2}$"

ohlcv_router = APIRouter(tags=["ohlcv"])


# ---------------------------------------------------------------------------
# Pydantic response models (RFC-6 typed schema).
# ---------------------------------------------------------------------------
class OHLCVCandle(BaseModel):
    """One candle bar — LWC format expected by ``addCandlestickSeries``."""

    time: str  # ISO YYYY-MM-DD
    open: float
    high: float
    low: float
    close: float


class OHLCVVolume(BaseModel):
    """One volume bar — LWC format expected by ``addHistogramSeries``."""

    time: str  # ISO YYYY-MM-DD
    value: float
    color: str  # CSS color str — green-up / red-down per candle direction


class OHLCVResponse(BaseModel):
    """Full OHLCV payload sliced from cache for the requested window."""

    ticker: str
    resolution: str  # "D" | "W"
    from_date: str
    to_date: str
    candles: list[OHLCVCandle]
    volumes: list[OHLCVVolume]


# ---------------------------------------------------------------------------
# Endpoint.
# ---------------------------------------------------------------------------
@ohlcv_router.get("/api/ohlcv/{ticker}", response_model=OHLCVResponse)
def get_ohlcv(
    ticker: str,
    from_date: str = Query(..., pattern=_ISO_DATE_PATTERN, alias="from_date"),
    to_date: str = Query(..., pattern=_ISO_DATE_PATTERN, alias="to_date"),
    resolution: Literal["D", "W"] = Query("W"),
) -> OHLCVResponse:
    """Return OHLCV from parquet cache in Lightweight Charts format.

    Raises:
        HTTPException 404: when the ticker is not in cache.
        HTTPException 422: automatic on invalid date format / resolution
            (FastAPI built-in validation per Pydantic).
    """
    cache = OHLCVCache(DEFAULT_CACHE_ROOT)
    frequency = "daily" if resolution == "D" else "weekly"
    cached = cache.get(ticker, frequency)

    # Fallback : if weekly cache is missing (typical for European tickers
    # backfilled pre-DEC-045 — daily-only), read daily + resample W-FRI
    # on-the-fly. Matches ``scripts/backfill_signals_historical.py._to_weekly``.
    if cached is None and frequency == "weekly":
        cached_daily = cache.get(ticker, "daily")
        if cached_daily is not None:
            daily_df, actions, meta = cached_daily
            if not daily_df.empty:
                weekly_df = daily_df.resample("W-FRI").agg({
                    "open": "first", "high": "max", "low": "min",
                    "close": "last", "volume": "sum",
                }).dropna()
                cached = (weekly_df, actions, meta)
                logger.bind(
                    event="ohlcv_weekly_fallback_resample", ticker=ticker,
                ).debug(
                    "Weekly cache miss for {} — resampled from daily ({} bars)",
                    ticker, len(weekly_df),
                )

    if cached is None:
        logger.bind(event="ohlcv_404", ticker=ticker).debug(
            "OHLCV cache miss for {} ({})", ticker, frequency,
        )
        raise HTTPException(
            status_code=404,
            detail=f"No OHLCV cache for ticker={ticker!r} ({frequency})",
        )
    ohlcv, _actions, _meta = cached
    if ohlcv.empty:
        return OHLCVResponse(
            ticker=ticker, resolution=resolution,
            from_date=from_date, to_date=to_date,
            candles=[], volumes=[],
        )

    # Slice the window. pandas DataFrame.loc with str ISO date is
    # inclusive on both bounds when the index is DatetimeIndex.
    sliced = ohlcv.loc[from_date:to_date]

    candles: list[OHLCVCandle] = []
    volumes: list[OHLCVVolume] = []
    for idx, row in sliced.iterrows():
        time_iso = idx.date().isoformat() if hasattr(
            idx, "date",
        ) else str(idx)
        open_v = float(row["open"])
        high_v = float(row["high"])
        low_v = float(row["low"])
        close_v = float(row["close"])
        volume_v = float(row["volume"])
        candles.append(OHLCVCandle(
            time=time_iso, open=open_v, high=high_v,
            low=low_v, close=close_v,
        ))
        # Green when close >= open (RFC-7 module 39 c3 grading parity).
        color = "#26a69a" if close_v >= open_v else "#ef5350"
        volumes.append(OHLCVVolume(time=time_iso, value=volume_v, color=color))

    return OHLCVResponse(
        ticker=ticker, resolution=resolution,
        from_date=from_date, to_date=to_date,
        candles=candles, volumes=volumes,
    )


def extend_app_with_ohlcv_router(app: FastAPI) -> None:
    """Mount :data:`ohlcv_router` (PH5-D22 pattern, cohérent module 39)."""
    app.include_router(ohlcv_router)
    logger.bind(
        event="ohlcv_router_mounted",
        n_routes=len(ohlcv_router.routes),
    ).info("OHLCV router mounted ({} routes)", len(ohlcv_router.routes))


__all__ = [
    "OHLCVCandle",
    "OHLCVResponse",
    "OHLCVVolume",
    "extend_app_with_ohlcv_router",
    "ohlcv_router",
]
