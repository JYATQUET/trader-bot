"""Dashboard static assets mount — module 40 v2.0 / DEC-045 Item 1.

source: brief module 40 v2.0 §4 Item 1 + Trader RFC-1 PH5-D24-bis
exception acquitté Round 2.

PH5-D24 lock ("NO static/ dir") relaxed by **PH5-D24-bis exception**
for the TradingView Lightweight Charts bundle (Apache 2.0 license,
self-host fallback for CDN). The mount is **scope-restricted** to
``/static/lightweight_charts`` — other static assets remain CDN-only.
"""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from trader_bot.utils.logging import logger

_STATIC_DIR = Path(str(files("trader_bot.dashboard").joinpath("static")))
_LWC_SUBDIR = _STATIC_DIR / "lightweight_charts"


def extend_app_with_static_assets(app: FastAPI) -> None:
    """Mount the LWC bundle directory at ``/static/lightweight_charts``.

    The directory ships with the wheel (importlib.resources keeps the
    bundle alongside the package). Silently skips the mount when the
    directory is missing — the template falls back to CDN-only.
    """
    if not _LWC_SUBDIR.is_dir():
        logger.bind(event="static_lwc_missing",
                    path=str(_LWC_SUBDIR)).warning(
            "Lightweight Charts self-host fallback missing ({}). "
            "Template will rely on CDN only.", _LWC_SUBDIR,
        )
        return
    app.mount(
        "/static/lightweight_charts",
        StaticFiles(directory=str(_LWC_SUBDIR)),
        name="lightweight_charts",
    )
    logger.bind(
        event="static_lwc_mounted",
        path=str(_LWC_SUBDIR),
    ).info(
        "Lightweight Charts static fallback mounted at "
        "/static/lightweight_charts ({} files)",
        sum(1 for _ in _LWC_SUBDIR.iterdir()),
    )


__all__ = ["extend_app_with_static_assets"]
