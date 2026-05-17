"""SQLite state persistence + audit append-only — Phase 4 module 18.

Per ``docs/briefs/brief_state_persistence_v1_0.md`` v1.0 + Strategist
lock v1.1 §6.1 (4 sous-locks L1-L4) :

* **L1** — ``trades_state.phase`` CHECK = 6 valeurs strict align ``Phase``
  enum (``OPEN_RISK / OPEN_HALF_BE / OPEN_HALF_BE_PHYSICAL / OPEN_FREE /
  TRAILING / CLOSED``). Pas de ``PENDING_ENTRY`` / ``EXITED`` /
  ``CANCELLED`` pseudo-phase.
* **L2** — Lifecycle clarifié : row ``trades_state`` créée au fill,
  cancellation pre-fill vit dans ``orders_ledger``, cancellation
  post-fill via ``phase='CLOSED'`` + ``exit_reason``.
* **L3** — Nouveau champ ``trades_state.exit_reason`` (NULLABLE) avec
  CHECK 13 valeurs strict ``TradeRecordExitReason``
  (``strategy/types.py:625-643``).
* **L4** — Helper ``get_pending_orders`` (renommé de ``get_open_orders``)
  pour éviter confusion avec ``IBPaperClient.get_open_orders`` DEC-016.

Contracts (cf. brief §1) :

* Module 18 = couche persistence pure ; aucune business logic.
* Append-only audit ``events_ledger`` (INSERT only, jamais UPDATE /
  DELETE).
* State tables (``runs`` / ``trades_state`` / ``orders_ledger``)
  acceptent UPDATE sur fields explicites mais jamais DELETE.
* Schema versionné via table ``meta`` (v1.0 baseline).
* Atomicité via ``with conn:`` (transaction implicit).
* Idempotency : ``client_order_id`` UNIQUE NOT NULL sur ``orders_ledger``.
* Mode safety GF-2 héritage : refuse instantiation si
  ``operating_mode != "PAPER_TRADING"`` (BACKTEST aussi accepté
  défensivement — broker layer ne doit pas y aller en pratique).
"""

from __future__ import annotations

import collections
import json
import sqlite3
import threading
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from trader_bot.state.types import (
    OPERATING_MODES,
    OPERATING_MODES_REFUSED_BY_PERSISTENCE,
    OperatingMode,
)
from trader_bot.utils.logging import logger

# ---------------------------------------------------------------------------
# Public type aliases (mirror strategy + broker locks for SQLite portability).
# ---------------------------------------------------------------------------
LifecycleCycleType = Literal["WEEKLY", "DAILY", "BOOTSTRAP"]
RunStatus = Literal["IN_PROGRESS", "COMPLETED", "FAILED", "KILLED"]
OrderLedgerType = Literal["LMT_ENTRY", "STP_LOSS", "LMT_R1", "LMT_R2", "MKT_EXIT"]
OrderSide = Literal["BUY", "SELL"]
KillSeverity = Literal["WARN", "HIGH", "CRITICAL"]
# ``OperatingMode`` is re-exported below for backward compatibility but
# now lives in :mod:`trader_bot.state.types` (Phase 6+ DEC-029).

#: Modes accepted by :class:`PersistenceStore` (PR1) — the four valid
#: ``OperatingMode`` values minus those refused by the persistence
#: charter (CLAUDE.md immuable). Computed once at import time so the
#: PR1 guard stays a constant-time set lookup.
_ALLOWED_BY_PERSISTENCE: frozenset[OperatingMode] = (
    OPERATING_MODES - OPERATING_MODES_REFUSED_BY_PERSISTENCE
)

# ---------------------------------------------------------------------------
# CHECK constraint vocabularies (mirrored as Python frozensets for tests).
# ---------------------------------------------------------------------------
# L1 — Phase enum strict align (6 valeurs Phase strategy/types.py).
PHASE_VALUES: frozenset[str] = frozenset({
    "OPEN_RISK", "OPEN_HALF_BE", "OPEN_HALF_BE_PHYSICAL",
    "OPEN_FREE", "TRAILING", "CLOSED",
})

# L3 — TradeRecordExitReason strict align (13 valeurs strategy/types.py).
EXIT_REASON_VALUES: frozenset[str] = frozenset({
    "CANCELLED_GAP", "CANCELLED_INVALID_ENTRY_MAX", "CANCELLED_NO_DATA",
    "CANCELLED_INVALID_R", "CANCELLED_QTY_ZERO",
    "STOP_PHYSICAL", "GAP_DOWN", "GAP_UP", "TARGET", "DORMANT",
    "FORCED_EARNINGS", "FORCED_DELISTED",
    "END_OF_BACKTEST",
})

# OrderStatus mirrored from broker/ib_paper.py DEC-016 (6 valeurs).
ORDER_STATUS_VALUES: frozenset[str] = frozenset({
    "SUBMITTED", "PENDING_SUBMIT", "PRE_SUBMITTED",
    "FILLED", "CANCELLED", "REJECTED",
})

# Order statuses considered pre-terminal (used by get_pending_orders L4).
_PENDING_STATUSES: frozenset[str] = frozenset({
    "SUBMITTED", "PENDING_SUBMIT", "PRE_SUBMITTED",
})

# Regime enum mirrored (3 valeurs strategy/types.py).
REGIME_VALUES: frozenset[str] = frozenset({"STAIRS", "CLIMAX", "HYPER_CLIMAX"})

# 16 event_types per brief §3.5.
EVENT_TYPES: frozenset[str] = frozenset({
    "SIGNAL_DETECTED", "ORDER_PLACED", "ORDER_FILLED", "ORDER_CANCELLED",
    "ORDER_REJECTED", "STOP_HIT", "TARGET_R1_HIT", "TARGET_R2_HIT",
    "PHASE_TRANSITION", "REGIME_TRANSITION", "BACKEND_DISCONNECT",
    "BACKEND_RECONNECT", "KILL_SWITCH_TRIGGERED", "RUN_STARTED",
    "RUN_COMPLETED", "RUN_FAILED",
})


# ---------------------------------------------------------------------------
# Errors.
# ---------------------------------------------------------------------------
class PersistenceError(RuntimeError):
    """Raised on persistence-layer failures (schema mismatch, constraint
    violation surfaced as user-friendly error, etc.)."""


# ---------------------------------------------------------------------------
# Dataclasses (mirror SQLite rows, immutable).
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class RunRecord:
    """One row from the ``runs`` table — historique pipeline cycle."""

    run_id: str
    started_at: datetime
    completed_at: datetime | None
    cycle_type: LifecycleCycleType
    config_hash: str
    universe_size: int
    n_signals_eval: int
    n_orders_placed: int
    status: RunStatus
    error_msg: str | None


@dataclass(frozen=True, slots=True)
class TradeStateSnapshot:
    """One row from ``trades_state`` — created at fill (L2 lifecycle).

    Per lock v1.1 §L1 ``phase`` ∈ 6 valeurs Phase enum exact.
    Per lock v1.1 §L3 ``exit_reason`` NULLABLE, 13 valeurs strict
    ``TradeRecordExitReason``.
    """

    trade_id: str
    ticker: str
    signal_date: str  # ISO date stored as str for SQLite portability
    breakout_date: str | None
    entry_date: str | None
    exit_date: str | None
    phase: str
    current_regime: str | None
    entry_price: float | None
    stop_current: float | None
    target_r1: float | None
    target_r2: float | None
    qty_initial: int | None
    qty_remaining: int | None
    pnl_r: float
    pnl_eur: float
    risk_budget_eur: float
    fx_rate_used: float
    last_update_at: datetime
    exit_reason: str | None  # L3 new field — 13 valeurs strict


@dataclass(frozen=True, slots=True)
class OrderLedgerEntry:
    """One row from ``orders_ledger`` — idempotency via ``client_order_id``."""

    client_order_id: str
    trade_id: str
    ib_order_id: int | None
    ticker: str
    order_type: OrderLedgerType
    side: OrderSide
    quantity: int
    limit_price: float | None
    stop_price: float | None
    status: str  # 6 valeurs OrderStatus DEC-016
    avg_fill_price: float | None
    filled_quantity: int
    submitted_at: datetime
    last_update_at: datetime
    reject_reason: str | None


@dataclass(frozen=True, slots=True)
class EventRecord:
    """One row from ``events_ledger`` — append-only audit."""

    event_id: str
    timestamp: datetime
    run_id: str | None
    trade_id: str | None
    event_type: str  # 16 valeurs CHECK
    payload: dict[str, Any]


@dataclass(frozen=True, slots=True)
class KillSwitchTrigger:
    """One row from ``kill_switches_log`` — Phase 5 prep."""

    trigger_id: str
    triggered_at: datetime
    switch_name: str
    severity: KillSeverity
    reason: str
    resolved_at: datetime | None
    resolution_note: str | None


@dataclass(frozen=True, slots=True)
class SignalRecord:
    """One row from ``signals`` — DEC-044 module 39 v2.0 scoring.

    See ``state/persistence.py`` ``_SCHEMA_DDL`` for column units. The
    ``score_breakdown_json`` field is the canonical RFC-7 schema
    serialised by :meth:`trader_bot.strategy.scoring.SignalScore.to_json`.

    DEC-045 module 40 v2.0 — 6 additional annotation/pivot fields
    (RFC-1 acquittement, additif strict via PRAGMA table_info migration).
    """

    signal_id: int | None  # None pre-insert ; AUTOINCREMENT populates
    ticker: str
    market: str | None
    date_bo_weekly: str
    date_bo_daily: str | None
    pattern_type: str | None
    pivot_eur: float | None
    entry_eur: float | None
    stop_loss_eur: float | None
    r_amplitude_pct: float | None
    r1_target_eur: float | None
    r2_target_eur: float | None
    r3_target_eur: float | None
    r_initial_pct: float | None
    score_total: int
    score_filter_b: int
    score_filter_c: int
    score_filter_d: int
    score_bonus: int
    score_malus: int
    score_breakdown_json: str
    level: str
    charter_version: str
    detected_at: datetime
    created_at: datetime
    # DEC-045 module 40 v2.0 — annotation dates for LWC chart.
    annotation_1_start_date: str | None = None  # ISO YYYY-MM-DD
    annotation_1_end_date: str | None = None
    annotation_2a_date: str | None = None
    annotation_2b_date: str | None = None
    pivot_first_touch_date: str | None = None  # RFC-1 pivot.touches[0]
    pivot_last_touch_date: str | None = None  # RFC-1 pivot.touches[-1]
    # DEC-047 module 42 / RFC-8 — algo chartiste backend complet.
    peak_date: str | None = None  # ISO YYYY-MM-DD — sommet "1 Fin hausse"
    bo_chartiste_date: str | None = None  # ISO YYYY-MM-DD — BO validé chartiste
    pattern_high: float | None = None  # max(high) du pattern (cassure target)
    # DEC-049 module 43 / RFC-2 — déduplication clusters temporels.
    # NULL = racine (premier signal de cluster), int = signal_id du root.
    # Permet "Roots only" filter dashboard (Convention LSL : 1 trade par BO
    # confirmé, N-1 signaux follow-throughs = bruit algorithmique).
    cluster_root_signal_id: int | None = None


@dataclass(frozen=True, slots=True)
class SignalValidationRecord:
    """One row from ``signal_validations``.

    Status enum : ``'pending'`` (default), ``'validated'`` (Jean-Yves OK),
    ``'rejected'`` (Jean-Yves not interested), ``'traded'`` (positioned).
    """

    validation_id: int | None
    signal_id: int
    status: str
    notes: str | None
    validated_at: datetime | None
    validated_by: str  # RFC-9 default 'jean-yves'


# ---------------------------------------------------------------------------
# Schema DDL (v1.0).
# ---------------------------------------------------------------------------
_SCHEMA_DDL: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS meta (
        schema_version  INTEGER PRIMARY KEY NOT NULL,
        created_at      TEXT NOT NULL,
        operating_mode  TEXT NOT NULL CHECK (operating_mode IN ('PAPER_TRADING','BACKTEST'))
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS runs (
        run_id           TEXT PRIMARY KEY NOT NULL,
        started_at       TEXT NOT NULL,
        completed_at     TEXT,
        cycle_type       TEXT NOT NULL CHECK (cycle_type IN ('WEEKLY','DAILY','BOOTSTRAP')),
        config_hash      TEXT NOT NULL,
        universe_size    INTEGER NOT NULL,
        n_signals_eval   INTEGER NOT NULL DEFAULT 0,
        n_orders_placed  INTEGER NOT NULL DEFAULT 0,
        status           TEXT NOT NULL CHECK (
            status IN ('IN_PROGRESS','COMPLETED','FAILED','KILLED')
        ),
        error_msg        TEXT
    )
    """,
    # L1 + L3 — strict align Phase enum 6 + TradeRecordExitReason 13.
    """
    CREATE TABLE IF NOT EXISTS trades_state (
        trade_id         TEXT PRIMARY KEY NOT NULL,
        ticker           TEXT NOT NULL,
        signal_date      TEXT NOT NULL,
        breakout_date    TEXT,
        entry_date       TEXT,
        exit_date        TEXT,
        phase            TEXT NOT NULL CHECK (phase IN (
            'OPEN_RISK','OPEN_HALF_BE','OPEN_HALF_BE_PHYSICAL',
            'OPEN_FREE','TRAILING','CLOSED'
        )),
        current_regime   TEXT CHECK (
            current_regime IS NULL OR
            current_regime IN ('STAIRS','CLIMAX','HYPER_CLIMAX')
        ),
        entry_price      REAL,
        stop_current     REAL,
        target_r1        REAL,
        target_r2        REAL,
        qty_initial      INTEGER,
        qty_remaining    INTEGER,
        pnl_r            REAL NOT NULL DEFAULT 0.0,
        pnl_eur          REAL NOT NULL DEFAULT 0.0,
        risk_budget_eur  REAL NOT NULL,
        fx_rate_used     REAL NOT NULL,
        last_update_at   TEXT NOT NULL,
        exit_reason      TEXT CHECK (
            exit_reason IS NULL OR exit_reason IN (
                'CANCELLED_GAP','CANCELLED_INVALID_ENTRY_MAX','CANCELLED_NO_DATA',
                'CANCELLED_INVALID_R','CANCELLED_QTY_ZERO',
                'STOP_PHYSICAL','GAP_DOWN','GAP_UP','TARGET','DORMANT',
                'FORCED_EARNINGS','FORCED_DELISTED','END_OF_BACKTEST'
            )
        )
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_trades_state_ticker ON trades_state(ticker)",
    "CREATE INDEX IF NOT EXISTS idx_trades_state_phase ON trades_state(phase)",
    """
    CREATE TABLE IF NOT EXISTS orders_ledger (
        client_order_id  TEXT PRIMARY KEY NOT NULL,
        trade_id         TEXT NOT NULL,
        ib_order_id      INTEGER,
        ticker           TEXT NOT NULL,
        order_type       TEXT NOT NULL CHECK (order_type IN (
            'LMT_ENTRY','STP_LOSS','LMT_R1','LMT_R2','MKT_EXIT'
        )),
        side             TEXT NOT NULL CHECK (side IN ('BUY','SELL')),
        quantity         INTEGER NOT NULL,
        limit_price      REAL,
        stop_price       REAL,
        status           TEXT NOT NULL CHECK (status IN (
            'SUBMITTED','PENDING_SUBMIT','PRE_SUBMITTED',
            'FILLED','CANCELLED','REJECTED'
        )),
        avg_fill_price   REAL,
        filled_quantity  INTEGER NOT NULL DEFAULT 0,
        submitted_at     TEXT NOT NULL,
        last_update_at   TEXT NOT NULL,
        reject_reason    TEXT,
        FOREIGN KEY (trade_id) REFERENCES trades_state(trade_id) ON DELETE RESTRICT
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_orders_trade_id ON orders_ledger(trade_id)",
    "CREATE INDEX IF NOT EXISTS idx_orders_status ON orders_ledger(status)",
    """
    CREATE TABLE IF NOT EXISTS events_ledger (
        event_id         TEXT PRIMARY KEY NOT NULL,
        timestamp        TEXT NOT NULL,
        run_id           TEXT,
        trade_id         TEXT,
        event_type       TEXT NOT NULL CHECK (event_type IN (
            'SIGNAL_DETECTED','ORDER_PLACED','ORDER_FILLED','ORDER_CANCELLED',
            'ORDER_REJECTED','STOP_HIT','TARGET_R1_HIT','TARGET_R2_HIT',
            'PHASE_TRANSITION','REGIME_TRANSITION','BACKEND_DISCONNECT',
            'BACKEND_RECONNECT','KILL_SWITCH_TRIGGERED','RUN_STARTED',
            'RUN_COMPLETED','RUN_FAILED'
        )),
        payload_json     TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_events_timestamp ON events_ledger(timestamp)",
    "CREATE INDEX IF NOT EXISTS idx_events_run_id ON events_ledger(run_id)",
    "CREATE INDEX IF NOT EXISTS idx_events_trade_id ON events_ledger(trade_id)",
    "CREATE INDEX IF NOT EXISTS idx_events_event_type ON events_ledger(event_type)",
    """
    CREATE TABLE IF NOT EXISTS kill_switches_log (
        trigger_id       TEXT PRIMARY KEY NOT NULL,
        triggered_at     TEXT NOT NULL,
        switch_name      TEXT NOT NULL,
        severity         TEXT NOT NULL CHECK (severity IN ('WARN','HIGH','CRITICAL')),
        reason           TEXT NOT NULL,
        resolved_at      TEXT,
        resolution_note  TEXT
    )
    """,
    # ----- DEC-044 / module 39 v2.0 — additive (RFC-2 GO) ----------------
    # source: brief module 39 v2.0 §4 Item 2 + Trader RFC-2 (additive only,
    # no SCHEMA_VERSION bump). All columns nullable except score_total and
    # the timestamps so older code paths can insert minimal rows.
    """
    CREATE TABLE IF NOT EXISTS signals (
        id                       INTEGER PRIMARY KEY AUTOINCREMENT,
        ticker                   TEXT NOT NULL,
        market                   TEXT,
        date_bo_weekly           TEXT NOT NULL,
        date_bo_daily            TEXT,
        pattern_type             TEXT,
        pivot_eur                REAL,
        entry_eur                REAL,
        stop_loss_eur            REAL,
        r_amplitude_pct          REAL,
        r1_target_eur            REAL,
        r2_target_eur            REAL,
        r3_target_eur            REAL,
        r_initial_pct            REAL,
        score_total              INTEGER NOT NULL,
        score_filter_b           INTEGER NOT NULL DEFAULT 0,
        score_filter_c           INTEGER NOT NULL DEFAULT 0,
        score_filter_d           INTEGER NOT NULL DEFAULT 0,
        score_bonus              INTEGER NOT NULL DEFAULT 0,
        score_malus              INTEGER NOT NULL DEFAULT 0,
        score_breakdown_json     TEXT NOT NULL DEFAULT '{}',
        level                    TEXT NOT NULL DEFAULT 'faible',
        charter_version          TEXT NOT NULL DEFAULT 'v2.0_scoring',
        detected_at              TEXT NOT NULL,
        created_at               TEXT NOT NULL,
        annotation_1_start_date  TEXT,
        annotation_1_end_date    TEXT,
        annotation_2a_date       TEXT,
        annotation_2b_date       TEXT,
        pivot_first_touch_date   TEXT,
        pivot_last_touch_date    TEXT,
        peak_date                TEXT,
        bo_chartiste_date        TEXT,
        pattern_high             REAL,
        cluster_root_signal_id   INTEGER REFERENCES signals(id) ON DELETE SET NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_signals_score ON signals(score_total DESC)",
    "CREATE INDEX IF NOT EXISTS idx_signals_ticker ON signals(ticker)",
    "CREATE INDEX IF NOT EXISTS idx_signals_date ON signals(date_bo_weekly)",
    # NOTE DEC-049 module 43 / RFC-2 — idx_signals_cluster_root est créé
    # explicitement dans ensure_schema() APRÈS _add_columns_if_missing,
    # afin de tolérer les DB pré-DEC-049 où la colonne n'existe pas
    # encore au moment du seed _SCHEMA_DDL (CREATE INDEX échouerait sur
    # une colonne inexistante avant l'ALTER TABLE ADD COLUMN).
    """
    CREATE TABLE IF NOT EXISTS signal_validations (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        signal_id     INTEGER NOT NULL REFERENCES signals(id) ON DELETE CASCADE,
        status        TEXT NOT NULL CHECK (
            status IN ('pending','validated','rejected','traded')
        ),
        notes         TEXT,
        validated_at  TEXT,
        validated_by  TEXT NOT NULL DEFAULT 'jean-yves'
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_validations_signal ON signal_validations(signal_id)",
    "CREATE INDEX IF NOT EXISTS idx_validations_status ON signal_validations(status)",
)


# ---------------------------------------------------------------------------
# Helpers.
# ---------------------------------------------------------------------------
def _iso(value: datetime) -> str:
    """Serialise a datetime to ISO 8601 (UTC normalised to the second)."""
    return value.isoformat()


def _parse_dt(value: str | None) -> datetime | None:
    """Parse an ISO 8601 string back to datetime (None passthrough)."""
    if value is None:
        return None
    return datetime.fromisoformat(value)


def _add_columns_if_missing(
    conn: sqlite3.Connection,
    *,
    table: str,
    columns: dict[str, str],
) -> None:
    """Apply ``ALTER TABLE ADD COLUMN`` only for missing columns.

    DEC-045 module 40 v2.0 / RFC-3 — idempotent additive migration via
    ``PRAGMA table_info`` introspection. Existing tables with all
    columns present become a no-op ; freshly created tables (via
    ``CREATE TABLE IF NOT EXISTS``) already have the columns and skip.

    SCHEMA_VERSION is intentionally NOT bumped — pure additive
    change, backward-compatible.
    """
    cur = conn.execute(f"PRAGMA table_info({table})")
    existing = {row[1] for row in cur.fetchall()}  # row[1] = column name
    for col_name, col_type in columns.items():
        if col_name in existing:
            continue
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_type}")


# ---------------------------------------------------------------------------
# PersistenceStore.
# ---------------------------------------------------------------------------
class PersistenceStore:
    """SQLite persistence façade for Phase 4 paper trading.

    Per brief §4.2 + lock v1.1 :

    * Mode safety GF-2 héritage : refuses instantiation if
      ``operating_mode not in ("PAPER_TRADING", "BACKTEST")`` (broker
      layer ne doit pas être appelée en BACKTEST mais accepté
      défensivement comme module 15).
    * Schema seeded on first open via ``ensure_schema()`` (PR2). DB
      existant avec ``schema_version=1`` réutilisé (PR3) ; mismatch
      raise ``PersistenceError`` (PR4).
    * WAL mode activé (``PRAGMA journal_mode=WAL``) pour read-while-write.
    * Foreign keys ON (``PRAGMA foreign_keys=ON``) — sqlite3 stdlib OFF
      par défaut.
    """

    SCHEMA_VERSION: int = 1

    def __init__(
        self,
        db_path: Path,
        operating_mode: OperatingMode,
    ) -> None:
        """Initialize PersistenceStore.

        Per Phase 6+ R3-D2 contract — the schema is created during
        ``__init__`` on the calling thread. Subsequent threads accessing
        the store will open their own :class:`sqlite3.Connection` via
        :class:`threading.local` (lazily, in :meth:`_ensure_open`) but
        **will NOT re-initialize the schema** — it is already present
        in the DB file and seen via SQLite WAL snapshot.

        PR1 héritage DEC-017 : raises :class:`ValueError` if
        ``operating_mode`` is ``"PILOT"`` or ``"AUTONOMOUS"`` (GF-2
        kill switch trigger).
        """
        if operating_mode not in _ALLOWED_BY_PERSISTENCE:
            msg = (
                f"PersistenceStore refuses operating_mode={operating_mode!r} — "
                f"CLAUDE.md immuable constraint, paper trading only "
                f"(GF-2 kill switch trigger, héritage module 15)."
            )
            raise ValueError(msg)
        self._db_path = Path(db_path)
        self._operating_mode: OperatingMode = operating_mode
        # Phase 6+ R3-D1 — connection-per-thread via threading.local.
        # collections.deque.append() is atomic under the CPython GIL,
        # so _ensure_open() does not need a hot-path lock when
        # registering a freshly-opened connection.
        self._local: threading.local = threading.local()
        self._all_connections: collections.deque[sqlite3.Connection] = (
            collections.deque()
        )
        self.ensure_schema()  # R3-D2 — single call on the caller thread.

    # ------------------------------------------------------------------
    # Connection lifecycle (Phase 6+ thread-safe — IDEA-028 P0).
    # ------------------------------------------------------------------
    def _ensure_open(self) -> sqlite3.Connection:
        """Return the current thread's :class:`sqlite3.Connection`.

        Lazily opens a fresh connection (with WAL + foreign_keys
        pragmas matching DEC-017 PR2/PR8) the first time a given
        thread touches the store. Stored on :attr:`_local` and
        appended to :attr:`_all_connections` for :meth:`close` to
        sweep at shutdown. Per Phase 6+ R3-D1, ``deque.append`` is
        atomic in CPython so no lock is taken on the hot path.
        """
        conn = getattr(self._local, "conn", None)
        if conn is None:
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(
                str(self._db_path), isolation_level=None,
            )
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA foreign_keys=ON")
            self._local.conn = conn
            self._all_connections.append(conn)  # atomic in CPython.
        return conn

    def close(self) -> None:
        """Close all thread-local connections. Idempotent (PR7 héritage).

        Snapshots :attr:`_all_connections` via ``list(...)`` then
        iterates and closes each underlying SQLite connection, swallowing
        :class:`sqlite3.Error` so a connection already closed by another
        path doesn't break the sweep. Finally clears the deque and the
        caller-thread ``_local.conn`` slot.

        Per Phase 6+ R3-D1 — non-caller threads keep their dangling
        :class:`threading.local` reference until their own exit ; a
        subsequent ``_ensure_open()`` call from those threads re-opens
        a fresh connection (which is the expected idempotent-reopen
        behaviour of the v1.0 PR7 contract).
        """
        connections_snapshot = list(self._all_connections)
        if not connections_snapshot and not hasattr(self._local, "conn"):
            return  # already-closed idempotent path.
        for conn in connections_snapshot:
            with suppress(sqlite3.Error):
                conn.close()
        self._all_connections.clear()
        if hasattr(self._local, "conn"):
            del self._local.conn
        logger.bind(
            event="persistence_close",
            n_connections=len(connections_snapshot),
        ).debug(
            "PersistenceStore closed ({} connection{}).",
            len(connections_snapshot),
            "" if len(connections_snapshot) == 1 else "s",
        )

    def __enter__(self) -> PersistenceStore:
        self._ensure_open()
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # ------------------------------------------------------------------
    # Schema lifecycle.
    # ------------------------------------------------------------------
    def ensure_schema(self) -> None:
        """Create tables + seed meta row if empty. Raise on version mismatch."""
        conn = self._ensure_open()
        with conn:
            for stmt in _SCHEMA_DDL:
                conn.execute(stmt)
            # DEC-045 module 40 v2.0 / RFC-3 idempotent additif :
            # apply ALTER TABLE ADD COLUMN for any columns missing from
            # pre-existing signals tables (zero-impact when columns are
            # already present, no SCHEMA_VERSION bump).
            _add_columns_if_missing(
                conn, table="signals",
                columns={
                    "annotation_1_start_date": "TEXT",
                    "annotation_1_end_date": "TEXT",
                    "annotation_2a_date": "TEXT",
                    "annotation_2b_date": "TEXT",
                    "pivot_first_touch_date": "TEXT",
                    "pivot_last_touch_date": "TEXT",
                    # DEC-047 module 42 / RFC-8 additif strict.
                    "peak_date": "TEXT",
                    "bo_chartiste_date": "TEXT",
                    "pattern_high": "REAL",
                    # DEC-049 module 43 / RFC-2 — cluster root pointer.
                    "cluster_root_signal_id": (
                        "INTEGER REFERENCES signals(id) ON DELETE SET NULL"
                    ),
                },
            )
            # DEC-049 module 43 / RFC-2 — index Roots only filter performance
            # (idempotent CREATE INDEX IF NOT EXISTS, exécuté hors _SCHEMA_DDL
            # pour DB pré-DEC-049 où la colonne n'existe pas encore avant
            # _add_columns_if_missing).
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_signals_cluster_root "
                "ON signals(cluster_root_signal_id)",
            )
            existing = conn.execute(
                "SELECT schema_version, operating_mode FROM meta LIMIT 1",
            ).fetchone()
            if existing is None:
                conn.execute(
                    "INSERT INTO meta(schema_version, created_at, operating_mode) "
                    "VALUES (?, ?, ?)",
                    (
                        self.SCHEMA_VERSION,
                        _iso(datetime.now().astimezone()),
                        self._operating_mode,
                    ),
                )
                logger.bind(
                    event="persistence_init",
                    schema_version=self.SCHEMA_VERSION,
                    mode=self._operating_mode,
                    db_path=str(self._db_path),
                ).info(
                    "PersistenceStore seeded schema v{} (mode={}, db={})",
                    self.SCHEMA_VERSION, self._operating_mode, self._db_path,
                )
            else:
                schema_version, _stored_mode = existing
                if int(schema_version) != self.SCHEMA_VERSION:
                    msg = (
                        f"Schema version mismatch: DB has v{schema_version}, "
                        f"code expects v{self.SCHEMA_VERSION}. Migrate via "
                        f"scripts/migrate_state_db.py (Phase 5)."
                    )
                    raise PersistenceError(msg)

    def get_schema_version(self) -> int:
        """Return the persisted ``schema_version`` from the ``meta`` row."""
        conn = self._ensure_open()
        row = conn.execute(
            "SELECT schema_version FROM meta LIMIT 1",
        ).fetchone()
        return int(row[0]) if row is not None else 0

    # ------------------------------------------------------------------
    # Runs.
    # ------------------------------------------------------------------
    def start_run(
        self,
        run_id: str,
        cycle_type: LifecycleCycleType,
        config_hash: str,
        universe_size: int,
    ) -> None:
        """Insert a new ``runs`` row in ``IN_PROGRESS`` state."""
        conn = self._ensure_open()
        with conn:
            conn.execute(
                "INSERT INTO runs(run_id, started_at, cycle_type, config_hash, "
                "universe_size, status) VALUES (?, ?, ?, ?, ?, 'IN_PROGRESS')",
                (
                    run_id, _iso(datetime.now().astimezone()),
                    cycle_type, config_hash, universe_size,
                ),
            )
        logger.bind(
            event="run_started", run_id=run_id, cycle_type=cycle_type,
        ).info("start_run run_id={} cycle={}", run_id, cycle_type)

    def complete_run(
        self,
        run_id: str,
        n_signals_eval: int,
        n_orders_placed: int,
    ) -> None:
        """Mark a run COMPLETED with terminal counters."""
        conn = self._ensure_open()
        with conn:
            conn.execute(
                "UPDATE runs SET completed_at = ?, n_signals_eval = ?, "
                "n_orders_placed = ?, status = 'COMPLETED' WHERE run_id = ?",
                (
                    _iso(datetime.now().astimezone()),
                    n_signals_eval, n_orders_placed, run_id,
                ),
            )
        logger.bind(
            event="run_completed", run_id=run_id,
            n_signals=n_signals_eval, n_orders=n_orders_placed,
        ).info("complete_run run_id={}", run_id)

    def fail_run(self, run_id: str, error_msg: str) -> None:
        """Mark a run FAILED with error_msg."""
        conn = self._ensure_open()
        with conn:
            conn.execute(
                "UPDATE runs SET completed_at = ?, status = 'FAILED', "
                "error_msg = ? WHERE run_id = ?",
                (_iso(datetime.now().astimezone()), error_msg, run_id),
            )
        logger.bind(
            event="run_failed", run_id=run_id, error=error_msg,
        ).warning("fail_run run_id={} error={}", run_id, error_msg)

    def get_run(self, run_id: str) -> RunRecord | None:
        """Fetch a single ``RunRecord`` by id (None if missing)."""
        conn = self._ensure_open()
        row = conn.execute(
            "SELECT run_id, started_at, completed_at, cycle_type, "
            "config_hash, universe_size, n_signals_eval, n_orders_placed, "
            "status, error_msg FROM runs WHERE run_id = ?",
            (run_id,),
        ).fetchone()
        if row is None:
            return None
        return _row_to_run(row)

    def list_runs(
        self,
        *,
        cycle_type: LifecycleCycleType | None = None,
        status: RunStatus | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[tuple[RunRecord, ...], int]:
        """List runs with optional filters and pagination.

        Per Phase 5 lock v1.1 module 18 §L1 (NEW) — paginated query
        helper consumed by module 24 ``/api/runs`` endpoint.

        Args:
            cycle_type: Filter on ``cycle_type`` (``WEEKLY`` /
                ``DAILY`` / ``BOOTSTRAP``).
            status: Filter on ``status`` (``IN_PROGRESS`` /
                ``COMPLETED`` / ``FAILED`` / ``KILLED``).
            since: Inclusive lower bound on ``started_at``.
            until: Inclusive upper bound on ``started_at``.
            limit: Max rows returned (default 50).
            offset: Skip first ``offset`` rows (default 0).

        Returns:
            ``(rows, total)`` — ``rows`` is the paginated tuple in
            ``started_at DESC, run_id ASC`` order ; ``total`` is the
            full filtered COUNT(*) ignoring limit/offset.
        """
        clauses: list[str] = []
        params: list[Any] = []
        if cycle_type is not None:
            clauses.append("cycle_type = ?")
            params.append(cycle_type)
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        if since is not None:
            clauses.append("started_at >= ?")
            params.append(_iso(since))
        if until is not None:
            clauses.append("started_at <= ?")
            params.append(_iso(until))
        where_sql = " WHERE " + " AND ".join(clauses) if clauses else ""
        conn = self._ensure_open()
        total_row = conn.execute(
            f"SELECT COUNT(*) FROM runs{where_sql}", params,
        ).fetchone()
        total = int(total_row[0]) if total_row is not None else 0
        rows = conn.execute(
            "SELECT run_id, started_at, completed_at, cycle_type, "
            "config_hash, universe_size, n_signals_eval, n_orders_placed, "
            f"status, error_msg FROM runs{where_sql} "
            "ORDER BY started_at DESC, run_id ASC LIMIT ? OFFSET ?",
            [*params, int(limit), int(offset)],
        ).fetchall()
        return tuple(_row_to_run(row) for row in rows), total

    # ------------------------------------------------------------------
    # Trades state.
    # ------------------------------------------------------------------
    def upsert_trade_state(self, snapshot: TradeStateSnapshot) -> None:
        """INSERT or UPDATE a trades_state row (idempotent on trade_id)."""
        conn = self._ensure_open()
        with conn:
            conn.execute(
                "INSERT INTO trades_state(trade_id, ticker, signal_date, "
                "breakout_date, entry_date, exit_date, phase, current_regime, "
                "entry_price, stop_current, target_r1, target_r2, "
                "qty_initial, qty_remaining, pnl_r, pnl_eur, risk_budget_eur, "
                "fx_rate_used, last_update_at, exit_reason) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(trade_id) DO UPDATE SET "
                "ticker=excluded.ticker, signal_date=excluded.signal_date, "
                "breakout_date=excluded.breakout_date, "
                "entry_date=excluded.entry_date, exit_date=excluded.exit_date, "
                "phase=excluded.phase, current_regime=excluded.current_regime, "
                "entry_price=excluded.entry_price, stop_current=excluded.stop_current, "
                "target_r1=excluded.target_r1, target_r2=excluded.target_r2, "
                "qty_initial=excluded.qty_initial, qty_remaining=excluded.qty_remaining, "
                "pnl_r=excluded.pnl_r, pnl_eur=excluded.pnl_eur, "
                "risk_budget_eur=excluded.risk_budget_eur, "
                "fx_rate_used=excluded.fx_rate_used, "
                "last_update_at=excluded.last_update_at, "
                "exit_reason=excluded.exit_reason",
                (
                    snapshot.trade_id, snapshot.ticker, snapshot.signal_date,
                    snapshot.breakout_date, snapshot.entry_date,
                    snapshot.exit_date, snapshot.phase, snapshot.current_regime,
                    snapshot.entry_price, snapshot.stop_current,
                    snapshot.target_r1, snapshot.target_r2,
                    snapshot.qty_initial, snapshot.qty_remaining,
                    snapshot.pnl_r, snapshot.pnl_eur,
                    snapshot.risk_budget_eur, snapshot.fx_rate_used,
                    _iso(snapshot.last_update_at), snapshot.exit_reason,
                ),
            )

    def get_active_trades(self) -> tuple[TradeStateSnapshot, ...]:
        """Trades fillés en cours (``phase != 'CLOSED'``) — L4."""
        conn = self._ensure_open()
        rows = conn.execute(
            "SELECT * FROM trades_state WHERE phase != 'CLOSED' "
            "ORDER BY signal_date, trade_id",
        ).fetchall()
        return tuple(_row_to_trade_state(row) for row in rows)

    def get_trade(self, trade_id: str) -> TradeStateSnapshot | None:
        """Fetch a single trade by id (None if missing)."""
        conn = self._ensure_open()
        row = conn.execute(
            "SELECT * FROM trades_state WHERE trade_id = ?", (trade_id,),
        ).fetchone()
        return _row_to_trade_state(row) if row is not None else None

    def list_trades(
        self,
        *,
        ticker: str | None = None,
        phase: str | None = None,
        only_active: bool = False,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[tuple[TradeStateSnapshot, ...], int]:
        """List trades with optional filters and pagination.

        Per Phase 5 lock v1.1 module 18 §L2 (NEW) — paginated query
        helper consumed by module 24 ``/api/trades`` endpoint.

        **Precedence** : when both ``phase`` and ``only_active`` are
        provided, ``phase`` wins (explicit filter overrides the
        ``phase != 'CLOSED'`` shortcut). The ``only_active`` flag is
        silently ignored in that case.

        Args:
            ticker: Filter on ticker exact match.
            phase: Filter on exact phase value (6 valeurs PHASE_VALUES).
                Takes precedence over ``only_active``.
            only_active: When ``True`` and ``phase`` is ``None``, keep
                only rows where ``phase != 'CLOSED'``.
            since: Inclusive lower bound on ``last_update_at``.
            until: Inclusive upper bound on ``last_update_at``.
            limit: Max rows returned (default 50).
            offset: Skip first ``offset`` rows (default 0).

        Returns:
            ``(rows, total)`` — ``rows`` is the paginated tuple in
            ``last_update_at DESC, trade_id ASC`` order ; ``total`` is
            the full filtered COUNT(*) ignoring limit/offset.
        """
        clauses: list[str] = []
        params: list[Any] = []
        if ticker is not None:
            clauses.append("ticker = ?")
            params.append(ticker)
        if phase is not None:
            clauses.append("phase = ?")
            params.append(phase)
        elif only_active:
            clauses.append("phase != 'CLOSED'")
        if since is not None:
            clauses.append("last_update_at >= ?")
            params.append(_iso(since))
        if until is not None:
            clauses.append("last_update_at <= ?")
            params.append(_iso(until))
        where_sql = " WHERE " + " AND ".join(clauses) if clauses else ""
        conn = self._ensure_open()
        total_row = conn.execute(
            f"SELECT COUNT(*) FROM trades_state{where_sql}", params,
        ).fetchone()
        total = int(total_row[0]) if total_row is not None else 0
        rows = conn.execute(
            f"SELECT * FROM trades_state{where_sql} "
            "ORDER BY last_update_at DESC, trade_id ASC LIMIT ? OFFSET ?",
            [*params, int(limit), int(offset)],
        ).fetchall()
        return tuple(_row_to_trade_state(row) for row in rows), total

    # ------------------------------------------------------------------
    # Orders ledger (L4 helper rename get_pending_orders).
    # ------------------------------------------------------------------
    def upsert_order(self, entry: OrderLedgerEntry) -> None:
        """INSERT or UPDATE an orders_ledger row by client_order_id."""
        conn = self._ensure_open()
        with conn:
            conn.execute(
                "INSERT INTO orders_ledger(client_order_id, trade_id, "
                "ib_order_id, ticker, order_type, side, quantity, "
                "limit_price, stop_price, status, avg_fill_price, "
                "filled_quantity, submitted_at, last_update_at, "
                "reject_reason) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, "
                "?, ?, ?, ?) ON CONFLICT(client_order_id) DO UPDATE SET "
                "ib_order_id=excluded.ib_order_id, status=excluded.status, "
                "avg_fill_price=excluded.avg_fill_price, "
                "filled_quantity=excluded.filled_quantity, "
                "last_update_at=excluded.last_update_at, "
                "reject_reason=excluded.reject_reason",
                (
                    entry.client_order_id, entry.trade_id, entry.ib_order_id,
                    entry.ticker, entry.order_type, entry.side,
                    entry.quantity, entry.limit_price, entry.stop_price,
                    entry.status, entry.avg_fill_price, entry.filled_quantity,
                    _iso(entry.submitted_at), _iso(entry.last_update_at),
                    entry.reject_reason,
                ),
            )

    def get_pending_orders(self) -> tuple[OrderLedgerEntry, ...]:
        """Orders pré-terminaux (status ∈ {SUBMITTED, PENDING_SUBMIT,
        PRE_SUBMITTED}) — lock v1.1 §L4 (rename from get_open_orders)."""
        conn = self._ensure_open()
        rows = conn.execute(
            "SELECT * FROM orders_ledger WHERE status IN "
            "('SUBMITTED','PENDING_SUBMIT','PRE_SUBMITTED') "
            "ORDER BY submitted_at, client_order_id",
        ).fetchall()
        return tuple(_row_to_order(row) for row in rows)

    def get_orders_for_trade(
        self, trade_id: str,
    ) -> tuple[OrderLedgerEntry, ...]:
        """Fetch all orders attached to a trade."""
        conn = self._ensure_open()
        rows = conn.execute(
            "SELECT * FROM orders_ledger WHERE trade_id = ? "
            "ORDER BY submitted_at, client_order_id",
            (trade_id,),
        ).fetchall()
        return tuple(_row_to_order(row) for row in rows)

    # ------------------------------------------------------------------
    # Events ledger (append-only).
    # ------------------------------------------------------------------
    def append_event(self, event: EventRecord) -> None:
        """INSERT a new event. APPEND-ONLY — pas d'UPDATE ni DELETE."""
        conn = self._ensure_open()
        with conn:
            conn.execute(
                "INSERT INTO events_ledger(event_id, timestamp, run_id, "
                "trade_id, event_type, payload_json) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    event.event_id, _iso(event.timestamp),
                    event.run_id, event.trade_id, event.event_type,
                    json.dumps(event.payload, default=str),
                ),
            )

    def query_events(
        self,
        *,
        run_id: str | None = None,
        trade_id: str | None = None,
        event_type: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[tuple[EventRecord, ...], int]:
        """Query events with optional filters.

        Per Phase 5 lock v1.1 module 18 §L3 (BREAKING) — return type
        changed from ``tuple[EventRecord, ...]`` to ``tuple[tuple[
        EventRecord, ...], int]`` (rows + total COUNT) for paginated
        audit endpoints (module 24). New filters ``until`` and
        ``offset`` keep paginated semantics symmetric with
        :meth:`list_runs` / :meth:`list_trades` / :meth:`list_kill_triggers`.

        Args:
            run_id: Filter on a specific run.
            trade_id: Filter on a specific trade.
            event_type: Filter on a specific event_type (16 valeurs).
            since: Inclusive lower bound on ``timestamp``.
            until: Inclusive upper bound on ``timestamp``.
            limit: Max rows returned (default 100, unchanged from v1.0).
            offset: Skip first ``offset`` rows (default 0).

        Returns:
            ``(rows, total)`` — ``rows`` is the paginated tuple in
            ``timestamp ASC, event_id ASC`` order ; ``total`` is the
            full filtered COUNT(*) ignoring limit/offset.
        """
        clauses: list[str] = []
        params: list[Any] = []
        if run_id is not None:
            clauses.append("run_id = ?")
            params.append(run_id)
        if trade_id is not None:
            clauses.append("trade_id = ?")
            params.append(trade_id)
        if event_type is not None:
            clauses.append("event_type = ?")
            params.append(event_type)
        if since is not None:
            clauses.append("timestamp >= ?")
            params.append(_iso(since))
        if until is not None:
            clauses.append("timestamp <= ?")
            params.append(_iso(until))
        where_sql = " WHERE " + " AND ".join(clauses) if clauses else ""
        conn = self._ensure_open()
        total_row = conn.execute(
            f"SELECT COUNT(*) FROM events_ledger{where_sql}", params,
        ).fetchone()
        total = int(total_row[0]) if total_row is not None else 0
        sql = (
            "SELECT event_id, timestamp, run_id, trade_id, event_type, "
            f"payload_json FROM events_ledger{where_sql} "
            "ORDER BY timestamp ASC, event_id ASC LIMIT ? OFFSET ?"
        )
        rows = conn.execute(
            sql, [*params, int(limit), int(offset)],
        ).fetchall()
        records = tuple(
            EventRecord(
                event_id=row[0],
                timestamp=_parse_dt(row[1]),  # type: ignore[arg-type]
                run_id=row[2], trade_id=row[3], event_type=row[4],
                payload=json.loads(row[5]) if row[5] else {},
            )
            for row in rows
        )
        return records, total

    # ------------------------------------------------------------------
    # Kill switches.
    # ------------------------------------------------------------------
    def record_kill_trigger(self, trigger: KillSwitchTrigger) -> None:
        """INSERT a kill switch trigger event."""
        conn = self._ensure_open()
        with conn:
            conn.execute(
                "INSERT INTO kill_switches_log(trigger_id, triggered_at, "
                "switch_name, severity, reason, resolved_at, "
                "resolution_note) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    trigger.trigger_id, _iso(trigger.triggered_at),
                    trigger.switch_name, trigger.severity, trigger.reason,
                    _iso(trigger.resolved_at) if trigger.resolved_at else None,
                    trigger.resolution_note,
                ),
            )

    def resolve_kill_trigger(
        self, trigger_id: str, resolution_note: str,
    ) -> None:
        """Mark a kill trigger resolved with a free-form note."""
        conn = self._ensure_open()
        with conn:
            conn.execute(
                "UPDATE kill_switches_log SET resolved_at = ?, "
                "resolution_note = ? WHERE trigger_id = ?",
                (
                    _iso(datetime.now().astimezone()),
                    resolution_note, trigger_id,
                ),
            )

    def list_kill_triggers(
        self,
        *,
        switch_name: str | None = None,
        severity: KillSeverity | None = None,
        unresolved_only: bool = False,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[tuple[KillSwitchTrigger, ...], int]:
        """List kill triggers with optional filters and pagination.

        Per Phase 5 lock v1.1 module 18 §L4 (BREAKING) — extended
        signature accepting ``switch_name`` / ``severity`` / ``since``
        / ``until`` / ``limit`` / ``offset`` filters, returns
        ``(rows, total)`` for paginated dashboard audit endpoints
        (module 24 ``/api/kill_switches``).

        Args:
            switch_name: Filter on a specific switch name (e.g.
                ``"MACRO_STALE"``).
            severity: Filter on severity (``"WARN"`` / ``"HIGH"`` /
                ``"CRITICAL"``).
            unresolved_only: When ``True``, keep only rows where
                ``resolved_at IS NULL``.
            since: Inclusive lower bound on ``triggered_at``.
            until: Inclusive upper bound on ``triggered_at``.
            limit: Max rows returned (default 100).
            offset: Skip first ``offset`` rows (default 0).

        Returns:
            ``(rows, total)`` — ``rows`` is the paginated tuple in
            ``triggered_at ASC`` order ; ``total`` is the full
            filtered COUNT(*) ignoring limit/offset.
        """
        clauses: list[str] = []
        params: list[Any] = []
        if switch_name is not None:
            clauses.append("switch_name = ?")
            params.append(switch_name)
        if severity is not None:
            clauses.append("severity = ?")
            params.append(severity)
        if unresolved_only:
            clauses.append("resolved_at IS NULL")
        if since is not None:
            clauses.append("triggered_at >= ?")
            params.append(_iso(since))
        if until is not None:
            clauses.append("triggered_at <= ?")
            params.append(_iso(until))
        where_sql = " WHERE " + " AND ".join(clauses) if clauses else ""
        conn = self._ensure_open()
        total_row = conn.execute(
            f"SELECT COUNT(*) FROM kill_switches_log{where_sql}", params,
        ).fetchone()
        total = int(total_row[0]) if total_row is not None else 0
        rows = conn.execute(
            "SELECT trigger_id, triggered_at, switch_name, severity, reason, "
            f"resolved_at, resolution_note FROM kill_switches_log{where_sql} "
            "ORDER BY triggered_at ASC LIMIT ? OFFSET ?",
            [*params, int(limit), int(offset)],
        ).fetchall()
        records = tuple(
            KillSwitchTrigger(
                trigger_id=row[0],
                triggered_at=_parse_dt(row[1]),  # type: ignore[arg-type]
                switch_name=row[2],
                severity=row[3],
                reason=row[4],
                resolved_at=_parse_dt(row[5]),
                resolution_note=row[6],
            )
            for row in rows
        )
        return records, total

    # ------------------------------------------------------------------
    # Signals + validations (DEC-044 module 39 v2.0 — additive RFC-2).
    # ------------------------------------------------------------------
    def insert_signal(self, signal: SignalRecord) -> int:
        """Insert a new ``signals`` row + initial pending validation.

        Returns the auto-assigned ``signal_id``. A companion row is
        inserted in ``signal_validations`` with ``status='pending'``
        so downstream code can always rely on exactly one validation
        row per signal (latest write wins via subsequent INSERTs;
        :meth:`get_latest_signal_validation` returns the most recent).
        """
        conn = self._ensure_open()
        now = _iso(datetime.now().astimezone())
        with conn:
            cur = conn.execute(
                "INSERT INTO signals(ticker, market, date_bo_weekly, "
                "date_bo_daily, pattern_type, pivot_eur, entry_eur, "
                "stop_loss_eur, r_amplitude_pct, r1_target_eur, "
                "r2_target_eur, r3_target_eur, r_initial_pct, "
                "score_total, score_filter_b, score_filter_c, "
                "score_filter_d, score_bonus, score_malus, "
                "score_breakdown_json, level, charter_version, "
                "detected_at, created_at, "
                "annotation_1_start_date, annotation_1_end_date, "
                "annotation_2a_date, annotation_2b_date, "
                "pivot_first_touch_date, pivot_last_touch_date, "
                "peak_date, bo_chartiste_date, pattern_high, "
                "cluster_root_signal_id"
                ") VALUES "
                "(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    signal.ticker, signal.market, signal.date_bo_weekly,
                    signal.date_bo_daily, signal.pattern_type,
                    signal.pivot_eur, signal.entry_eur, signal.stop_loss_eur,
                    signal.r_amplitude_pct, signal.r1_target_eur,
                    signal.r2_target_eur, signal.r3_target_eur,
                    signal.r_initial_pct,
                    int(signal.score_total),
                    int(signal.score_filter_b), int(signal.score_filter_c),
                    int(signal.score_filter_d), int(signal.score_bonus),
                    int(signal.score_malus),
                    signal.score_breakdown_json,
                    signal.level, signal.charter_version,
                    _iso(signal.detected_at), now,
                    signal.annotation_1_start_date,
                    signal.annotation_1_end_date,
                    signal.annotation_2a_date,
                    signal.annotation_2b_date,
                    signal.pivot_first_touch_date,
                    signal.pivot_last_touch_date,
                    signal.peak_date,
                    signal.bo_chartiste_date,
                    signal.pattern_high,
                    signal.cluster_root_signal_id,
                ),
            )
            signal_id = int(cur.lastrowid or 0)
            conn.execute(
                "INSERT INTO signal_validations(signal_id, status, "
                "notes, validated_at, validated_by) VALUES "
                "(?, 'pending', NULL, NULL, 'jean-yves')",
                (signal_id,),
            )
        return signal_id

    def get_signal_by_id(self, signal_id: int) -> SignalRecord | None:
        """Return a single signal row (or ``None`` if absent)."""
        conn = self._ensure_open()
        row = conn.execute(
            "SELECT id, ticker, market, date_bo_weekly, date_bo_daily, "
            "pattern_type, pivot_eur, entry_eur, stop_loss_eur, "
            "r_amplitude_pct, r1_target_eur, r2_target_eur, r3_target_eur, "
            "r_initial_pct, score_total, score_filter_b, score_filter_c, "
            "score_filter_d, score_bonus, score_malus, "
            "score_breakdown_json, level, charter_version, detected_at, "
            "created_at, annotation_1_start_date, annotation_1_end_date, "
            "annotation_2a_date, annotation_2b_date, "
            "pivot_first_touch_date, pivot_last_touch_date, "
            "peak_date, bo_chartiste_date, pattern_high, "
            "cluster_root_signal_id FROM signals WHERE id = ?",
            (signal_id,),
        ).fetchone()
        return _row_to_signal(row) if row is not None else None

    def list_signals(
        self,
        *,
        min_score: int = 0,
        ticker: str | None = None,
        pattern_type: str | None = None,
        since: str | None = None,
        until: str | None = None,
        status: str | None = None,
        limit: int = 100,
        offset: int = 0,
        include_followups: bool = True,
    ) -> tuple[list[SignalRecord], int]:
        """Return ``(rows, total)`` matching the filter criteria.

        The dashboard page ``/signals`` uses ``min_score`` for the
        slider and the other args for the filter chips. ``status``
        joins ``signal_validations`` and selects the most recent
        validation row per signal (latest insert wins).

        DEC-049 module 43 / RFC-5 — ``include_followups`` controls
        cluster filtering : ``False`` adds ``cluster_root_signal_id
        IS NULL`` (Roots only mode) ; ``True`` (default to preserve
        backward compat of all 1500+ existing tests) returns every
        signal including follow-ups. The dashboard endpoint defaults
        to ``False`` (Roots only) — see ``endpoints/signals.py``.
        """
        conn = self._ensure_open()
        where: list[str] = ["score_total >= ?"]
        params: list[Any] = [int(min_score)]
        if ticker:
            where.append("ticker = ?")
            params.append(ticker)
        if pattern_type:
            where.append("pattern_type = ?")
            params.append(pattern_type)
        if since:
            where.append("date_bo_weekly >= ?")
            params.append(since)
        if until:
            where.append("date_bo_weekly <= ?")
            params.append(until)
        # DEC-049 module 43 / RFC-5 — Roots only filter (uses
        # idx_signals_cluster_root for performance on large DB).
        if not include_followups:
            where.append("cluster_root_signal_id IS NULL")

        joined = ""
        if status:
            joined = (
                " AND id IN (SELECT signal_id FROM ("
                "SELECT signal_id, status, MAX(id) AS mid "
                "FROM signal_validations GROUP BY signal_id) "
                "WHERE status = ?)"
            )
            params.append(status)

        where_clause = " WHERE " + " AND ".join(where) + joined

        total_row = conn.execute(
            "SELECT COUNT(*) FROM signals" + where_clause, params,
        ).fetchone()
        total = int(total_row[0]) if total_row else 0

        rows = conn.execute(
            "SELECT id, ticker, market, date_bo_weekly, date_bo_daily, "
            "pattern_type, pivot_eur, entry_eur, stop_loss_eur, "
            "r_amplitude_pct, r1_target_eur, r2_target_eur, r3_target_eur, "
            "r_initial_pct, score_total, score_filter_b, score_filter_c, "
            "score_filter_d, score_bonus, score_malus, "
            "score_breakdown_json, level, charter_version, detected_at, "
            "created_at, annotation_1_start_date, annotation_1_end_date, "
            "annotation_2a_date, annotation_2b_date, "
            "pivot_first_touch_date, pivot_last_touch_date, "
            "peak_date, bo_chartiste_date, pattern_high, "
            "cluster_root_signal_id FROM signals" + where_clause
            + " ORDER BY score_total DESC, date_bo_weekly DESC LIMIT ? "
            "OFFSET ?",
            [*params, int(limit), int(offset)],
        ).fetchall()
        return [_row_to_signal(r) for r in rows], total

    def count_followups(self, root_signal_id: int) -> int:
        """Return the count of follow-ups for a given root signal_id.

        DEC-049 module 43 / RFC-5 — used by the dashboard to render the
        "+N follow-ups" badge on each root row when Roots only mode is
        active. Returns 0 if ``root_signal_id`` has no follow-ups.
        """
        conn = self._ensure_open()
        row = conn.execute(
            "SELECT COUNT(*) FROM signals WHERE cluster_root_signal_id = ?",
            (int(root_signal_id),),
        ).fetchone()
        return int(row[0]) if row else 0

    def count_signals(self) -> int:
        """Total count without filters — used by /history summary."""
        conn = self._ensure_open()
        row = conn.execute("SELECT COUNT(*) FROM signals").fetchone()
        return int(row[0]) if row else 0

    def set_signal_validation(
        self,
        signal_id: int,
        status: str,
        notes: str | None = None,
        validated_by: str = "jean-yves",
    ) -> int:
        """Insert a new ``signal_validations`` row for ``signal_id``.

        Older rows are kept (history). Use
        :meth:`get_latest_signal_validation` for the current state.

        Returns the newly inserted ``validation_id``.
        """
        if status not in {"pending", "validated", "rejected", "traded"}:
            msg = f"Invalid signal validation status: {status!r}"
            raise ValueError(msg)
        conn = self._ensure_open()
        now = _iso(datetime.now().astimezone())
        with conn:
            cur = conn.execute(
                "INSERT INTO signal_validations(signal_id, status, notes, "
                "validated_at, validated_by) VALUES (?, ?, ?, ?, ?)",
                (signal_id, status, notes, now, validated_by),
            )
            return int(cur.lastrowid or 0)

    def update_signal_annotations(
        self,
        signal_id: int,
        *,
        annotation_1_start_date: str | None,
        annotation_1_end_date: str | None,
        annotation_2a_date: str | None,
        annotation_2b_date: str | None,
        pivot_first_touch_date: str | None,
        pivot_last_touch_date: str | None,
    ) -> bool:
        """Update the 6 annotation/pivot_touch ISO date columns on a signal.

        RFC-Pos-1 helper for the one-off
        ``scripts/backfill_signal_annotations.py`` that fills in dates
        for signals persisted before DEC-045. Returns ``True`` if a row
        was updated.
        """
        conn = self._ensure_open()
        with conn:
            cur = conn.execute(
                "UPDATE signals SET "
                "annotation_1_start_date = ?, annotation_1_end_date = ?, "
                "annotation_2a_date = ?, annotation_2b_date = ?, "
                "pivot_first_touch_date = ?, pivot_last_touch_date = ? "
                "WHERE id = ?",
                (
                    annotation_1_start_date, annotation_1_end_date,
                    annotation_2a_date, annotation_2b_date,
                    pivot_first_touch_date, pivot_last_touch_date,
                    signal_id,
                ),
            )
        return cur.rowcount > 0

    def get_latest_signal_validation(
        self, signal_id: int,
    ) -> SignalValidationRecord | None:
        """Return the most recent validation row for ``signal_id``."""
        conn = self._ensure_open()
        row = conn.execute(
            "SELECT id, signal_id, status, notes, validated_at, "
            "validated_by FROM signal_validations WHERE signal_id = ? "
            "ORDER BY id DESC LIMIT 1",
            (signal_id,),
        ).fetchone()
        if row is None:
            return None
        return SignalValidationRecord(
            validation_id=int(row[0]),
            signal_id=int(row[1]),
            status=row[2],
            notes=row[3],
            validated_at=_parse_dt(row[4]),
            validated_by=row[5],
        )


# ---------------------------------------------------------------------------
# Row mappers.
# ---------------------------------------------------------------------------
def _row_to_run(row: tuple[Any, ...]) -> RunRecord:
    return RunRecord(
        run_id=row[0],
        started_at=_parse_dt(row[1]),  # type: ignore[arg-type]
        completed_at=_parse_dt(row[2]),
        cycle_type=row[3],
        config_hash=row[4],
        universe_size=int(row[5]),
        n_signals_eval=int(row[6]),
        n_orders_placed=int(row[7]),
        status=row[8],
        error_msg=row[9],
    )


def _row_to_signal(row: tuple[Any, ...]) -> SignalRecord:
    """Map signals SELECT row → SignalRecord (DEC-044)."""
    return SignalRecord(
        signal_id=int(row[0]),
        ticker=row[1],
        market=row[2],
        date_bo_weekly=row[3],
        date_bo_daily=row[4],
        pattern_type=row[5],
        pivot_eur=None if row[6] is None else float(row[6]),
        entry_eur=None if row[7] is None else float(row[7]),
        stop_loss_eur=None if row[8] is None else float(row[8]),
        r_amplitude_pct=None if row[9] is None else float(row[9]),
        r1_target_eur=None if row[10] is None else float(row[10]),
        r2_target_eur=None if row[11] is None else float(row[11]),
        r3_target_eur=None if row[12] is None else float(row[12]),
        r_initial_pct=None if row[13] is None else float(row[13]),
        score_total=int(row[14]),
        score_filter_b=int(row[15]),
        score_filter_c=int(row[16]),
        score_filter_d=int(row[17]),
        score_bonus=int(row[18]),
        score_malus=int(row[19]),
        score_breakdown_json=row[20],
        level=row[21],
        charter_version=row[22],
        detected_at=_parse_dt(row[23]),  # type: ignore[arg-type]
        created_at=_parse_dt(row[24]),  # type: ignore[arg-type]
        annotation_1_start_date=row[25] if len(row) > 25 else None,
        annotation_1_end_date=row[26] if len(row) > 26 else None,
        annotation_2a_date=row[27] if len(row) > 27 else None,
        annotation_2b_date=row[28] if len(row) > 28 else None,
        pivot_first_touch_date=row[29] if len(row) > 29 else None,
        pivot_last_touch_date=row[30] if len(row) > 30 else None,
        # DEC-047 module 42 / RFC-8 additif.
        peak_date=row[31] if len(row) > 31 else None,
        bo_chartiste_date=row[32] if len(row) > 32 else None,
        pattern_high=(
            None if len(row) <= 33 or row[33] is None else float(row[33])
        ),
        # DEC-049 module 43 / RFC-2 additif — cluster root pointer.
        cluster_root_signal_id=(
            None if len(row) <= 34 or row[34] is None else int(row[34])
        ),
    )


def _row_to_trade_state(row: tuple[Any, ...]) -> TradeStateSnapshot:
    return TradeStateSnapshot(
        trade_id=row[0], ticker=row[1], signal_date=row[2],
        breakout_date=row[3], entry_date=row[4], exit_date=row[5],
        phase=row[6], current_regime=row[7],
        entry_price=row[8], stop_current=row[9],
        target_r1=row[10], target_r2=row[11],
        qty_initial=row[12], qty_remaining=row[13],
        pnl_r=float(row[14]), pnl_eur=float(row[15]),
        risk_budget_eur=float(row[16]), fx_rate_used=float(row[17]),
        last_update_at=_parse_dt(row[18]),  # type: ignore[arg-type]
        exit_reason=row[19],
    )


def _row_to_order(row: tuple[Any, ...]) -> OrderLedgerEntry:
    return OrderLedgerEntry(
        client_order_id=row[0], trade_id=row[1], ib_order_id=row[2],
        ticker=row[3], order_type=row[4], side=row[5],
        quantity=int(row[6]), limit_price=row[7], stop_price=row[8],
        status=row[9], avg_fill_price=row[10],
        filled_quantity=int(row[11]),
        submitted_at=_parse_dt(row[12]),  # type: ignore[arg-type]
        last_update_at=_parse_dt(row[13]),  # type: ignore[arg-type]
        reject_reason=row[14],
    )


__all__ = [
    "EVENT_TYPES",
    "EXIT_REASON_VALUES",
    "ORDER_STATUS_VALUES",
    "PHASE_VALUES",
    "REGIME_VALUES",
    "EventRecord",
    "KillSeverity",
    "KillSwitchTrigger",
    "LifecycleCycleType",
    "OperatingMode",
    "OrderLedgerEntry",
    "OrderLedgerType",
    "OrderSide",
    "PersistenceError",
    "PersistenceStore",
    "RunRecord",
    "RunStatus",
    "TradeStateSnapshot",
]
