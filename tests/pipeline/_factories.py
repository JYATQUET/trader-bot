"""Test factories for module 19 pipeline tests.

Réutilise les factories Phase 4 : MockIB (DEC-016 broker),
make_pending_order (DEC-018 broker), PersistenceStore tmp_path
(DEC-017 state). Engagement #1 symbolique strict.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from tests.broker._factories import (
    MockIB,
    make_factory,
    make_pending_order,
)
from trader_bot.broker.ib_paper import IBPaperClient, IBPaperConfig
from trader_bot.data.calendars import MacroFreshnessReport
from trader_bot.data.providers import YFinanceProvider
from trader_bot.pipeline.live import LivePipeline, LivePipelineConfig
from trader_bot.state.persistence import PersistenceStore

__all__ = [
    "MockIB",
    "build_live_pipeline",
    "build_persistence",
    "fixed_clock",
    "make_fresh_macro_report",
    "make_ib_client",
    "make_live_config",
    "make_pending_order",
    "make_stale_macro_report",
    "stub_data_provider",
]


def fixed_clock(when: datetime | None = None) -> Any:
    """Return a callable returning a fixed datetime (test determinism)."""
    fixed = when or datetime(2026, 5, 12, 14, 30, 0, tzinfo=UTC)
    return lambda: fixed


def make_fresh_macro_report() -> MacroFreshnessReport:
    return MacroFreshnessReport(
        status="FRESH",
        days_until_empty=120,
        latest_event=date(2026, 6, 15),
        expires_at_imminent=False,
        expires_at=date(2026, 9, 12),
        message="FRESH 120 days remaining",
    )


def make_stale_macro_report() -> MacroFreshnessReport:
    return MacroFreshnessReport(
        status="STALE",
        days_until_empty=-5,
        latest_event=date(2026, 5, 1),
        expires_at_imminent=True,
        expires_at=date(2026, 5, 7),
        message="STALE 5 days past expiry",
    )


def make_live_config(
    tmp_path: Path,
    *,
    reconcile_strict: bool = True,
) -> LivePipelineConfig:
    """Build a LivePipelineConfig with tmp paths (no FS access required)."""
    return LivePipelineConfig(
        strategy_config_path=Path("configs/strategy_shl_us_v1.1.yaml"),
        universe_yaml_path=Path("configs/universe_sp500_nasdaq100.yaml"),
        macro_calendar_path=tmp_path / "macro_calendar.yaml",
        db_path=tmp_path / "state.db",
        reconcile_strict=reconcile_strict,
    )


def build_persistence(tmp_path: Path) -> PersistenceStore:
    return PersistenceStore(
        db_path=tmp_path / "state.db", operating_mode="PAPER_TRADING",
    )


def make_ib_client(mock: MockIB | None = None) -> IBPaperClient:
    mock = mock or MockIB()
    return IBPaperClient(
        config=IBPaperConfig(reconnect_backoff_s=0.0),
        operating_mode="PAPER_TRADING",
        ib_factory=make_factory(mock),
    )


def stub_data_provider() -> YFinanceProvider:
    """Build a YFinanceProvider for type-compat (tests don't actually
    fetch — bootstrap doesn't invoke fetch in stub-only paths)."""
    return YFinanceProvider(cache=None)


def make_indices_frames(
    *,
    n_weeks: int = 60,
    bullish: bool = True,
) -> dict[str, pd.DataFrame]:
    """Build synthetic weekly OHLCV frames for ^GSPC + ^IXIC.

    Default bullish trend (linear up) so FILTER A1/A2 pass.
    """
    idx = pd.bdate_range("2025-01-03", periods=n_weeks, freq="W-FRI")
    base = (
        np.linspace(4500.0, 5500.0, n_weeks) if bullish
        else np.linspace(5500.0, 4500.0, n_weeks)
    )
    gspc = pd.DataFrame({
        "open": base - 5.0, "high": base + 10.0, "low": base - 10.0,
        "close": base, "volume": [int(1e9)] * n_weeks,
    }, index=idx)
    ixic = pd.DataFrame({
        "open": base * 3 - 5.0, "high": base * 3 + 10.0,
        "low": base * 3 - 10.0, "close": base * 3,
        "volume": [int(5e8)] * n_weeks,
    }, index=idx)
    return {"^GSPC": gspc, "^IXIC": ixic}


def make_vix_frame(*, n_days: int = 60, low_volatility: bool = True) -> pd.DataFrame:
    """Build synthetic VIX daily frame (FILTER A4).

    Default low volatility (~15) so A4 (VIX < 25) passes.
    """
    idx = pd.bdate_range("2025-01-02", periods=n_days, freq="B")
    base = np.full(n_days, 15.0 if low_volatility else 30.0)
    return pd.DataFrame({
        "open": base - 0.5, "high": base + 0.5, "low": base - 1.0,
        "close": base, "volume": [0] * n_days,
    }, index=idx)


def build_live_pipeline(
    tmp_path: Path,
    *,
    mock_ib: MockIB | None = None,
    operating_mode: str = "PAPER_TRADING",
    signal_eval_callable: Any = None,
    reconcile_strict: bool = True,
) -> tuple[LivePipeline, MockIB, PersistenceStore]:
    """One-stop pipeline builder for tests."""
    mock_ib = mock_ib or MockIB()
    persistence = build_persistence(tmp_path)
    pipeline = LivePipeline(
        config=make_live_config(tmp_path, reconcile_strict=reconcile_strict),
        operating_mode=operating_mode,  # type: ignore[arg-type]
        ib_client=make_ib_client(mock_ib),
        persistence=persistence,
        data_provider=stub_data_provider(),
        clock=fixed_clock(),
        signal_eval_callable=signal_eval_callable,
    )
    return pipeline, mock_ib, persistence
