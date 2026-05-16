"""Tests dashboard OHLCV API — module 40 v2.0 / DEC-045 Item 2.

Covers acceptance #2 + RFC-5 ISO format + RFC-6 Pydantic validation.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from trader_bot.dashboard.app import DashboardConfig, create_app
from trader_bot.dashboard.endpoints import (
    extend_app_with_audit_router,
    extend_app_with_ohlcv_router,
    extend_app_with_signals_router,
    extend_app_with_web_router,
)
from trader_bot.data.cache import OHLCVCache
from trader_bot.state.persistence import PersistenceStore


@pytest.fixture
def cache_dir(tmp_path: Path) -> Path:
    """OHLCV cache root populated with one synthetic ticker."""
    cache = OHLCVCache(tmp_path)
    idx = pd.date_range("2013-01-01", periods=200, freq="W-FRI")
    rng = np.random.default_rng(42)
    closes = 100.0 + np.cumsum(rng.normal(0, 1, 200))
    ohlcv = pd.DataFrame(
        {
            "open": closes * 0.99,
            "high": closes * 1.02,
            "low": closes * 0.98,
            "close": closes,
            "volume": rng.integers(50_000, 200_000, 200),
        },
        index=idx,
    )
    cache.put("COR.LS", "weekly", ohlcv)
    return tmp_path


@pytest.fixture
def client(cache_dir: Path, tmp_path: Path) -> TestClient:
    """FastAPI TestClient with the OHLCV router mounted + cache patched."""
    store = PersistenceStore(tmp_path / "test.db", operating_mode="BACKTEST")
    cfg = DashboardConfig(operating_mode="BACKTEST")
    app = create_app(store, config=cfg)
    extend_app_with_audit_router(app)
    extend_app_with_web_router(app)
    extend_app_with_signals_router(app)
    extend_app_with_ohlcv_router(app)
    # Patch DEFAULT_CACHE_ROOT so the endpoint reads from tmp_path.
    with patch(
        "trader_bot.dashboard.endpoints.ohlcv.DEFAULT_CACHE_ROOT",
        cache_dir,
    ):
        yield TestClient(app)


class TestOHLCVAPI:
    def test_200_returns_candles_and_volumes(
        self, client: TestClient,
    ) -> None:
        resp = client.get(
            "/api/ohlcv/COR.LS"
            "?from_date=2013-01-01&to_date=2013-12-31&resolution=W",
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["ticker"] == "COR.LS"
        assert data["resolution"] == "W"
        assert isinstance(data["candles"], list)
        assert isinstance(data["volumes"], list)
        assert len(data["candles"]) > 0
        # RFC-5 — ISO YYYY-MM-DD strict in time field.
        first = data["candles"][0]
        assert len(first["time"]) == 10
        assert first["time"][4] == "-" and first["time"][7] == "-"
        # Pydantic typed fields.
        for k in ("open", "high", "low", "close"):
            assert isinstance(first[k], int | float)

    def test_volumes_color_matches_candle_direction(
        self, client: TestClient,
    ) -> None:
        resp = client.get(
            "/api/ohlcv/COR.LS"
            "?from_date=2013-01-01&to_date=2013-12-31&resolution=W",
        )
        data = resp.json()
        # Per-bar : if close >= open then green (#26a69a) else red (#ef5350).
        for candle, vol in zip(
            data["candles"], data["volumes"], strict=True,
        ):
            expected = "#26a69a" if candle["close"] >= candle["open"] else (
                "#ef5350"
            )
            assert vol["color"] == expected

    def test_404_when_ticker_missing(self, client: TestClient) -> None:
        resp = client.get(
            "/api/ohlcv/UNKNOWN.PA"
            "?from_date=2013-01-01&to_date=2013-12-31&resolution=W",
        )
        assert resp.status_code == 404

    def test_422_when_date_format_invalid(self, client: TestClient) -> None:
        resp = client.get(
            "/api/ohlcv/COR.LS"
            "?from_date=2013/01/01&to_date=2013-12-31&resolution=W",
        )
        assert resp.status_code == 422

    def test_422_when_resolution_invalid(self, client: TestClient) -> None:
        resp = client.get(
            "/api/ohlcv/COR.LS"
            "?from_date=2013-01-01&to_date=2013-12-31&resolution=X",
        )
        assert resp.status_code == 422

    def test_empty_window_returns_empty_lists(
        self, client: TestClient,
    ) -> None:
        """Future-only window returns empty lists (not 404 / not 422)."""
        resp = client.get(
            "/api/ohlcv/COR.LS"
            "?from_date=2099-01-01&to_date=2099-12-31&resolution=W",
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["candles"] == []
        assert data["volumes"] == []
