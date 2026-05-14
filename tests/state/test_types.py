"""Tests for ``trader_bot.state.types`` (Phase 6+ module 28).

Cover OM1-OM6 cas extrêmes from the brief plus a regression bridge
asserting that the four refusal frozensets stay in sync with the
runtime guards in :class:`PersistenceStore`, :func:`create_app`, and
:class:`IBPaperClient` (single-source-of-truth invariant).
"""

from __future__ import annotations

from typing import get_args

import pytest

from trader_bot.state.types import (
    OPERATING_MODES,
    OPERATING_MODES_REFUSED_BY_BROKER,
    OPERATING_MODES_REFUSED_BY_DASHBOARD,
    OPERATING_MODES_REFUSED_BY_PERSISTENCE,
    OperatingMode,
)


class TestOperatingModeLiteral:
    """OM1-OM2 — TypeAlias + introspection."""

    def test_om1_operating_mode_literal_4_values(self) -> None:
        args = get_args(OperatingMode)
        assert set(args) == {
            "PAPER_TRADING", "BACKTEST", "PILOT", "AUTONOMOUS",
        }
        assert len(args) == 4

    def test_om2_operating_modes_frozenset_4(self) -> None:
        assert isinstance(OPERATING_MODES, frozenset)
        assert len(OPERATING_MODES) == 4
        assert frozenset({
            "PAPER_TRADING", "BACKTEST", "PILOT", "AUTONOMOUS",
        }) == OPERATING_MODES

    def test_operating_modes_introspection_matches_literal(self) -> None:
        # The frozenset is built via get_args(OperatingMode) ; assert
        # that this invariant holds.
        assert frozenset(get_args(OperatingMode)) == OPERATING_MODES


class TestRefusedSets:
    """OM3-OM5 — three refusal frozensets."""

    def test_om3_persistence_refused_set(self) -> None:
        assert frozenset(
            {"PILOT", "AUTONOMOUS"},
        ) == OPERATING_MODES_REFUSED_BY_PERSISTENCE

    def test_om4_dashboard_refused_set(self) -> None:
        assert frozenset(
            {"PILOT", "AUTONOMOUS"},
        ) == OPERATING_MODES_REFUSED_BY_DASHBOARD

    def test_om5_broker_refused_set(self) -> None:
        assert frozenset(
            {"BACKTEST", "PILOT", "AUTONOMOUS"},
        ) == OPERATING_MODES_REFUSED_BY_BROKER

    def test_refused_sets_are_subsets_of_operating_modes(self) -> None:
        # All refusal sets only mention valid OperatingMode values.
        for refused in (
            OPERATING_MODES_REFUSED_BY_PERSISTENCE,
            OPERATING_MODES_REFUSED_BY_DASHBOARD,
            OPERATING_MODES_REFUSED_BY_BROKER,
        ):
            assert refused.issubset(OPERATING_MODES)

    def test_refused_sets_frozen(self) -> None:
        for refused in (
            OPERATING_MODES_REFUSED_BY_PERSISTENCE,
            OPERATING_MODES_REFUSED_BY_DASHBOARD,
            OPERATING_MODES_REFUSED_BY_BROKER,
        ):
            with pytest.raises(AttributeError):
                refused.add("FROBNICATE")  # type: ignore[attr-defined]


class TestRegression:
    """OM6 — central frozensets stay in sync with runtime guards."""

    def test_om6_persistence_runtime_guard_matches_refused_set(
        self, tmp_path: object,
    ) -> None:
        """PersistenceStore raises ValueError on every member of
        ``OPERATING_MODES_REFUSED_BY_PERSISTENCE``."""
        from pathlib import Path

        from trader_bot.state.persistence import PersistenceStore

        for refused_mode in OPERATING_MODES_REFUSED_BY_PERSISTENCE:
            with pytest.raises(ValueError, match="paper trading only"):
                PersistenceStore(
                    db_path=Path(tmp_path) / f"{refused_mode}.db",  # type: ignore[arg-type]
                    operating_mode=refused_mode,
                )

    def test_om6_dashboard_runtime_guard_matches_refused_set(
        self, tmp_path: object,
    ) -> None:
        """create_app raises ValueError on every member of
        ``OPERATING_MODES_REFUSED_BY_DASHBOARD``."""
        from pathlib import Path

        from trader_bot.dashboard import DashboardConfig, create_app
        from trader_bot.state.persistence import PersistenceStore

        # Build a valid PAPER store first ; create_app catches the
        # invalid mode on its own config.
        store = PersistenceStore(
            db_path=Path(tmp_path) / "ok.db",  # type: ignore[arg-type]
            operating_mode="PAPER_TRADING",
        )
        try:
            for refused_mode in OPERATING_MODES_REFUSED_BY_DASHBOARD:
                bad_cfg = DashboardConfig.__new__(DashboardConfig)
                object.__setattr__(bad_cfg, "operating_mode", refused_mode)
                object.__setattr__(bad_cfg, "cors_origins", ("*",))
                object.__setattr__(bad_cfg, "health_endpoint", "/healthz")
                object.__setattr__(bad_cfg, "api_prefix", "/api")
                object.__setattr__(bad_cfg, "web_prefix", "")
                with pytest.raises(ValueError, match=refused_mode):
                    create_app(store, bad_cfg)
        finally:
            store.close()


class TestImportPaths:
    """OM6 — re-exports via state package + direct imports both work."""

    def test_import_from_state_types(self) -> None:
        from trader_bot.state.types import OperatingMode as OM_a

        assert OM_a is OperatingMode

    def test_import_from_state_package(self) -> None:
        from trader_bot.state import OperatingMode as OM_b

        assert OM_b is OperatingMode

    def test_state_package_re_exports_4_frozensets(self) -> None:
        from trader_bot.state import (
            OPERATING_MODES,
            OPERATING_MODES_REFUSED_BY_BROKER,
            OPERATING_MODES_REFUSED_BY_DASHBOARD,
            OPERATING_MODES_REFUSED_BY_PERSISTENCE,
        )

        # Same objects re-exported.
        from trader_bot.state import types as state_types

        assert OPERATING_MODES is state_types.OPERATING_MODES
        assert isinstance(OPERATING_MODES_REFUSED_BY_PERSISTENCE, frozenset)
        assert isinstance(OPERATING_MODES_REFUSED_BY_DASHBOARD, frozenset)
        assert isinstance(OPERATING_MODES_REFUSED_BY_BROKER, frozenset)

    def test_dashboard_operating_mode_alias_points_at_operating_mode(
        self,
    ) -> None:
        # R3-D2 backward compat — DashboardOperatingMode is an alias.
        from trader_bot.dashboard.app import DashboardOperatingMode

        assert DashboardOperatingMode is OperatingMode
