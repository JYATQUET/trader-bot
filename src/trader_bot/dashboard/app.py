"""Dashboard FastAPI app setup — Phase 5 module 23.

Per ``docs/briefs/brief_dashboard_app_v1_0.md`` v1.0 + 10 DA-Q AGREE
strict (Round 2 pre-code review). Implements the **FastAPI skeleton**
on top of which modules 24 (audit endpoints) and 25 (web endpoints)
will attach business routes.

**Contrats** (PH5-D12..D17) :

* **PH5-D12** — Factory pattern :func:`create_app` returns a
  :class:`fastapi.FastAPI` instance. No module-level side-effects.
* **PH5-D13** — :class:`PersistenceStore` read-only côté dashboard.
  No write endpoints v1.0.
* **PH5-D14** — Lifespan async context manager logs ``dashboard
  starting`` / ``stopping`` ; idempotent persistence ``close()`` on
  shutdown (DEC-017 contract).
* **PH5-D15** — CORS middleware default ``allow_origins=["*"]`` for
  localhost dev. Override via :class:`DashboardConfig.cors_origins`.
* **PH5-D16** — Mode-aware safety : ``create_app`` accepts
  ``operating_mode ∈ {"PAPER_TRADING", "BACKTEST"}`` (héritage GF-2) ;
  PILOT / AUTONOMOUS raise :class:`ValueError`.
* **PH5-D17** — ``GET /healthz`` returns :class:`HealthResponse` with
  ``status``, ``schema_version``, ``operating_mode``. ``status=
  "degraded"`` if persistence ``get_schema_version()`` raises.

Tests: ``tests/dashboard/test_app.py`` (DA1-DA7 + 20+ tests).
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass
from typing import Literal

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from trader_bot.state.persistence import PersistenceStore
from trader_bot.state.types import (
    OPERATING_MODES,
    OPERATING_MODES_REFUSED_BY_DASHBOARD,
    OperatingMode,
)
from trader_bot.utils.logging import logger

# ---------------------------------------------------------------------------
# Public type aliases.
# ---------------------------------------------------------------------------
#: Backward-compat alias — Phase 6+ R3-D2 — keep the legacy public name
#: ``DashboardOperatingMode`` pointing at the central :data:`OperatingMode`
#: so pre-DEC-029 callers ``from trader_bot.dashboard import
#: DashboardOperatingMode`` keep working without breaking change.
DashboardOperatingMode = OperatingMode
#: Modes accepted by :func:`create_app` — derived once from
#: :data:`OPERATING_MODES` minus the dashboard-refused subset.
_ALLOWED_MODES: frozenset[OperatingMode] = (
    OPERATING_MODES - OPERATING_MODES_REFUSED_BY_DASHBOARD
)

# ENV var for CORS override (PH5-D15).
_ENV_CORS_ORIGINS = "TRADER_BOT_DASHBOARD_CORS_ORIGINS"


# ---------------------------------------------------------------------------
# Configuration dataclass.
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class DashboardConfig:
    """Dashboard runtime config (PH5-D12 / PH5-D15 / PH5-D16).

    All fields immutable (``frozen=True``, ``slots=True``). The factory
    :func:`create_app` consumes one instance and reads its values
    statically (no env re-reads at request time).

    Attributes:
        operating_mode: Active mode reported by ``/healthz``. Only
            ``"PAPER_TRADING"`` or ``"BACKTEST"`` accepted (PH5-D16 +
            DA-Q7).
        cors_origins: Tuple of CORS ``allow_origins``. Default
            ``("*",)`` for localhost dev (PH5-D15 + DA-Q4).
        health_endpoint: Path of the health route. Default
            ``"/healthz"``. Configurable in case Jean-Yves wants
            ``"/api/health"`` later.
        api_prefix: Reserved for modules 24 (audit) ; not consumed
            by module 23.
        web_prefix: Reserved for module 25 (web) ; not consumed by
            module 23.
    """

    operating_mode: DashboardOperatingMode = "PAPER_TRADING"
    cors_origins: tuple[str, ...] = ("*",)
    health_endpoint: str = "/healthz"
    api_prefix: str = "/api"
    web_prefix: str = ""

    @classmethod
    def from_env(
        cls,
        *,
        operating_mode: DashboardOperatingMode = "PAPER_TRADING",
        defaults: DashboardConfig | None = None,
    ) -> DashboardConfig:
        """Build a :class:`DashboardConfig` overlaying ENV var overrides.

        Currently only ``TRADER_BOT_DASHBOARD_CORS_ORIGINS`` (comma-
        separated) overrides :attr:`cors_origins`. Other fields keep
        their defaults (or values from ``defaults`` if provided).

        Args:
            operating_mode: Mode to embed in the config.
            defaults: Optional baseline. When ``None``, plain defaults
                (``cls()``) are used.

        Returns:
            A fresh, frozen :class:`DashboardConfig` instance.
        """
        base = defaults if defaults is not None else cls()
        cors_env = os.getenv(_ENV_CORS_ORIGINS)
        if cors_env is None or cors_env.strip() == "":
            cors_origins = base.cors_origins
        else:
            cors_origins = tuple(
                origin.strip()
                for origin in cors_env.split(",")
                if origin.strip()
            ) or base.cors_origins
        return cls(
            operating_mode=operating_mode,
            cors_origins=cors_origins,
            health_endpoint=base.health_endpoint,
            api_prefix=base.api_prefix,
            web_prefix=base.web_prefix,
        )


# ---------------------------------------------------------------------------
# Pydantic response models.
# ---------------------------------------------------------------------------
class HealthResponse(BaseModel):
    """Pydantic 2.x response model for ``GET /healthz`` (PH5-D17).

    ``status="degraded"`` is returned when ``persistence.
    get_schema_version()`` raises (DEC-017 contract — wrapped in
    try/except so the dashboard never 500s on a transient SQLite
    error).
    """

    status: Literal["ok", "degraded"] = Field(default="ok")
    schema_version: int = Field(default=0)
    operating_mode: DashboardOperatingMode = Field(default="PAPER_TRADING")


# ---------------------------------------------------------------------------
# Dependency injection.
# ---------------------------------------------------------------------------
def get_persistence(request: Request) -> PersistenceStore:
    """FastAPI dependency returning the app-bound :class:`PersistenceStore`.

    Per DA-Q9 lock : the store lives in ``app.state.persistence``,
    injected by :func:`create_app`. Tests can override the instance
    via ``app.state.persistence = mock_store`` before issuing the
    request.

    Args:
        request: FastAPI request (auto-injected via ``Depends``).

    Returns:
        The :class:`PersistenceStore` bound to the running app.
    """
    persistence: PersistenceStore = request.app.state.persistence
    return persistence


# ---------------------------------------------------------------------------
# Internal helpers (lifespan + endpoints + middleware).
# ---------------------------------------------------------------------------
def _build_lifespan(
    persistence: PersistenceStore,
) -> Callable[[FastAPI], AbstractAsyncContextManager[None]]:
    """Build an async lifespan context manager (PH5-D14).

    Logs ``dashboard_starting`` on enter and ``dashboard_stopping`` on
    exit. Always calls ``persistence.close()`` on shutdown — the call
    is idempotent (DEC-017 contract via ``contextlib.suppress``) so
    callers managing lifecycle externally (e.g. module 26 CLI) are
    not penalised.
    """

    @asynccontextmanager
    async def _lifespan(app: FastAPI) -> AsyncIterator[None]:  # noqa: ARG001
        logger.bind(event="dashboard_starting").info(
            "Dashboard FastAPI lifespan: starting",
        )
        # Phase 6+ DEC-028 — :class:`PersistenceStore` is now
        # thread-safe (connection-per-thread via ``threading.local``),
        # so the DEC-024 workaround that closed the connection before
        # ``yield`` to force a lazy reopen on the serving thread has
        # been removed. The final ``close()`` on shutdown (below)
        # still sweeps every thread-local connection.
        try:
            yield
        finally:
            logger.bind(event="dashboard_stopping").info(
                "Dashboard FastAPI lifespan: stopping (close persistence)",
            )
            persistence.close()

    return _lifespan


def _register_cors_middleware(app: FastAPI, config: DashboardConfig) -> None:
    """Attach :class:`CORSMiddleware` per PH5-D15.

    With ``allow_origins=["*"]`` (default), credentials are disallowed
    by Starlette per spec. Methods + headers wide open since v1.0 only
    serves localhost dev (DA-Q4 lock).
    """
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(config.cors_origins),
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )


def _register_health_endpoint(app: FastAPI, config: DashboardConfig) -> None:
    """Register ``GET <health_endpoint>`` returning :class:`HealthResponse`.

    Calls ``persistence.get_schema_version()`` (DEC-017). Any raise is
    caught and surfaced as ``status="degraded"`` + ``schema_version=0``.
    """

    async def _healthz(
        persistence: PersistenceStore = Depends(get_persistence),  # noqa: B008
    ) -> HealthResponse:
        try:
            schema_version = persistence.get_schema_version()
            return HealthResponse(
                status="ok",
                schema_version=int(schema_version),
                operating_mode=config.operating_mode,
            )
        except Exception as exc:
            logger.bind(
                event="dashboard_health_degraded",
                error=str(exc),
            ).warning(
                "/healthz degraded: persistence.get_schema_version raised {}",
                exc,
            )
            return HealthResponse(
                status="degraded",
                schema_version=0,
                operating_mode=config.operating_mode,
            )

    app.add_api_route(
        config.health_endpoint,
        _healthz,
        methods=["GET"],
        response_model=HealthResponse,
        name="healthz",
        summary="Liveness + schema_version probe",
    )


# ---------------------------------------------------------------------------
# Factory.
# ---------------------------------------------------------------------------
def create_app(
    persistence: PersistenceStore,
    config: DashboardConfig | None = None,
) -> FastAPI:
    """Build a :class:`FastAPI` app instance (PH5-D12).

    Wires :func:`_build_lifespan`, :func:`_register_cors_middleware`
    and :func:`_register_health_endpoint`. The persistence store is
    stashed on ``app.state.persistence`` (DA-Q9 lock) so
    :func:`get_persistence` dependency can retrieve it from any handler.

    Args:
        persistence: Read-only :class:`PersistenceStore` (PH5-D13).
        config: Optional :class:`DashboardConfig`. Defaults to
            ``DashboardConfig()`` (PAPER_TRADING, CORS ``["*"]``).

    Returns:
        Configured :class:`FastAPI` instance ready for uvicorn
        (module 26 CLI).

    Raises:
        ValueError: If ``config.operating_mode`` is not in
            ``{"PAPER_TRADING", "BACKTEST"}`` (DA-Q7 + PH5-D16 héritage
            GF-2). Phase 6+ will lift this when kill switches + PILOT
            tests are wired.
    """
    effective_config = config if config is not None else DashboardConfig()
    if effective_config.operating_mode not in _ALLOWED_MODES:
        msg = (
            f"DashboardConfig refuses operating_mode="
            f"{effective_config.operating_mode!r} — dashboard v1.0 only "
            f"supports PAPER_TRADING and BACKTEST (GF-2 héritage, DA-Q7 "
            f"lock). Phase 6+ will add PILOT once kill switches are wired."
        )
        raise ValueError(msg)

    app = FastAPI(
        title="Trader-Bot Dashboard",
        version="1.0.0",
        description=(
            "Read-only dashboard for SHL-US v1.1 paper trading state. "
            "Phase 5 module 23 skeleton — endpoints attached by modules "
            "24 (audit) and 25 (web)."
        ),
        lifespan=_build_lifespan(persistence),
    )
    app.state.persistence = persistence
    app.state.config = effective_config
    _register_cors_middleware(app, effective_config)
    _register_health_endpoint(app, effective_config)
    logger.bind(
        event="dashboard_create_app",
        operating_mode=effective_config.operating_mode,
        cors_origins=list(effective_config.cors_origins),
        health_endpoint=effective_config.health_endpoint,
    ).info(
        "FastAPI app created (mode={}, cors={}, health={})",
        effective_config.operating_mode,
        effective_config.cors_origins,
        effective_config.health_endpoint,
    )
    return app


__all__ = [
    "DashboardConfig",
    "DashboardOperatingMode",
    "HealthResponse",
    "create_app",
    "get_persistence",
]
