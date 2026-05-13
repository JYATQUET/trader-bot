"""Test factories for module 23 dashboard tests.

Per engagement #1 (symbolique) — :class:`PersistenceStore` builder
backed by ``tmp_path`` (DEC-017 pattern reused from modules 18/21)
plus a minimal :class:`DashboardConfig` builder for anti-monotonicity.
"""

from __future__ import annotations

from pathlib import Path

from trader_bot.dashboard.app import DashboardConfig, DashboardOperatingMode
from trader_bot.state.persistence import OperatingMode, PersistenceStore


def make_persistence(
    tmp_path: Path,
    *,
    operating_mode: OperatingMode = "PAPER_TRADING",
    db_name: str = "dashboard_test.db",
) -> PersistenceStore:
    """Return a :class:`PersistenceStore` over a fresh SQLite file.

    Args:
        tmp_path: pytest ``tmp_path`` fixture.
        operating_mode: ``PAPER_TRADING`` or ``BACKTEST`` (DEC-017
            accepts both).
        db_name: File name under ``tmp_path``.
    """
    return PersistenceStore(
        db_path=tmp_path / db_name,
        operating_mode=operating_mode,
    )


def make_dashboard_config(
    *,
    operating_mode: DashboardOperatingMode = "PAPER_TRADING",
    cors_origins: tuple[str, ...] = ("*",),
    health_endpoint: str = "/healthz",
) -> DashboardConfig:
    """Return a frozen :class:`DashboardConfig` with overridable defaults."""
    return DashboardConfig(
        operating_mode=operating_mode,
        cors_origins=cors_origins,
        health_endpoint=health_endpoint,
    )


__all__ = [
    "make_dashboard_config",
    "make_persistence",
]
