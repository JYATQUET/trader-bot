# Brief implémentation — `state/persistence.py` (v1.0)

**Module** : 18 — SQLite state persistence + audit append-only
**Phase** : 4 — IBKR paper trader + pipeline live (second module Phase 4)
**Source spec** : `docs/phase_4_plan.md` §3 + §6 (conventions Phase 4) + CLAUDE.md stack (sqlite3 stdlib)
**Tests cibles** : `tests/state/test_persistence.py`
**Coverage cible** : ≥ 95 % (pattern façade I/O frontière confirmé module 15 — DEC-016)
**Dépendances code** :
- stdlib : `sqlite3`, `dataclasses`, `pathlib`, `typing`, `contextlib`, `datetime`
- `strategy/types.py` (verrouillé Phase 3a) — `TradeRecord`, `Phase`, `Regime`, `TradeEvent`
- `backtest/types.py` (DEC-012/013) — `BacktestMetadata`
- `broker/ib_paper.py` (DEC-016) — `IBPlacementResult`, `OrderStatus`, `OperatingMode`
- `utils/logging.py` (DEC-006) — `logger`

**Pas de dépendance sur** : `strategy/runner.py`, `strategy/exit_engine.py`, `reporting/*`, `scheduler/*` (module 17 viendra ensuite), `pipeline/*` (module 19 final).
**Auteurs spec** : Claude Strategist + Jean-Yves
**Date Round 1** : 2026-05-12 (post-DEC-016 module 15)
**HEAD agent attendu** : `<commit ce brief>` ou plus récent

---

## 1. Objectif

Implémenter la couche **persistence SQLite** pour Phase 4 paper trading.
Garantit :

1. **Audit append-only** de tous les events (ordres placés, fills,
   stop hit, exits, kill switches déclenchés).
2. **State recovery au redémarrage** : reconstruction des trades
   in-flight depuis SQLite après crash / reboot machine.
3. **Idempotency** : `client_order_id` UNIQUE constraint évite
   double-placement même si pipeline re-tente.
4. **Single source of truth** : tous les modules Phase 4 (broker
   wiring, scheduler, pipeline live) lisent/écrivent via cette façade.

**Contrats fondamentaux** :

1. **Pas de business logic** : module 18 = couche persistence pure.
2. **Append-only audit** : `events_ledger` accepte UNIQUEMENT des
   INSERT. Pas d'UPDATE, pas de DELETE. Historique complet.
3. **State tables mutables limitées** : `runs`, `trades_state`,
   `orders_ledger` acceptent UPDATE sur fields explicites (status,
   exit_date, etc.) mais pas DELETE.
4. **Schema migrations versionnées** : `schema_version` row dans table
   `meta` pour évolutions futures. v1.0 = baseline.
5. **Atomicité** : tous les writes via `with conn:` (transaction).
6. **Idempotency** : `client_order_id` UNIQUE NOT NULL sur
   `orders_ledger`.
7. **Path configurable** : default `data/state.db`, override via
   `PersistenceStore(db_path=...)`.
8. **Mode-safety** : refuse instantiation si `operating_mode != "PAPER_TRADING"`
   (cohérent GF-2 module 15) — pas de SQLite pour live tant que pas mode
   PILOT validé.

---

## 2. Décisions verrouillées (rappel design Phase 4)

| ID | Décision | Source |
|---|---|---|
| **PH4-D1** | Stack stdlib `sqlite3` (pas SQLAlchemy ORM) | CLAUDE.md stack + plan Phase 4 §2 |
| **PH4-D2** | Mode `PAPER_TRADING` uniquement, refus dur (héritage GF-2) | Lock v1.1 module 15 |
| **PH4-D3** | Audit append-only `events_ledger` immuable | Plan Phase 4 §6 |
| **PH4-D4** | Idempotency `client_order_id` UNIQUE NOT NULL | Plan Phase 4 §6 |
| **PH4-D5** | Schema versionné via table `meta` | Plan Phase 4 §6 |
| **PH4-D6** | Atomicité transactions `with conn:` partout | Stdlib sqlite3 best practice |
| **PH4-D7** | Logger.bind() structured extras (Phase 5 JSON sink) | DEC-016 §6.5 |

---

## 3. Schéma SQLite (v1.0)

### 3.1 Table `meta` (single-row config)

```sql
CREATE TABLE IF NOT EXISTS meta (
    schema_version  INTEGER PRIMARY KEY NOT NULL,
    created_at      TEXT NOT NULL,      -- ISO 8601 UTC
    operating_mode  TEXT NOT NULL CHECK (operating_mode IN ('PAPER_TRADING','BACKTEST'))
);
-- Seeded once at PersistenceStore.__init__ if empty.
```

### 3.2 Table `runs` (historique des cycles pipeline)

```sql
CREATE TABLE IF NOT EXISTS runs (
    run_id           TEXT PRIMARY KEY NOT NULL,    -- UUIDv4
    started_at       TEXT NOT NULL,                -- ISO 8601 UTC
    completed_at     TEXT,                         -- NULL si en cours / crashed
    cycle_type       TEXT NOT NULL CHECK (cycle_type IN ('WEEKLY','DAILY','BOOTSTRAP')),
    config_hash      TEXT NOT NULL,                -- SHA256 du BacktestConfig effectif
    universe_size    INTEGER NOT NULL,
    n_signals_eval   INTEGER NOT NULL DEFAULT 0,
    n_orders_placed  INTEGER NOT NULL DEFAULT 0,
    status           TEXT NOT NULL CHECK (status IN ('IN_PROGRESS','COMPLETED','FAILED','KILLED')),
    error_msg        TEXT
);
```

### 3.3 Table `trades_state` (snapshot trades in-flight)

```sql
CREATE TABLE IF NOT EXISTS trades_state (
    trade_id         TEXT PRIMARY KEY NOT NULL,
    ticker           TEXT NOT NULL,
    signal_date      TEXT NOT NULL,                -- ISO date
    breakout_date    TEXT,
    entry_date       TEXT,
    exit_date        TEXT,                         -- NULL = still open
    phase            TEXT NOT NULL CHECK (phase IN (
        'PENDING_ENTRY','OPEN_HALF_BE','OPEN_HALF_BE_PHYSICAL',
        'OPEN_FREE','TRAILING','EXITED','CANCELLED'
    )),
    current_regime   TEXT CHECK (current_regime IN ('STAIRS','CLIMAX','HYPER_CLIMAX')),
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
    last_update_at   TEXT NOT NULL                 -- ISO 8601 UTC
);
CREATE INDEX IF NOT EXISTS idx_trades_state_ticker ON trades_state(ticker);
CREATE INDEX IF NOT EXISTS idx_trades_state_phase ON trades_state(phase);
```

### 3.4 Table `orders_ledger` (suivi des ordres IB)

```sql
CREATE TABLE IF NOT EXISTS orders_ledger (
    client_order_id  TEXT PRIMARY KEY NOT NULL,
    trade_id         TEXT NOT NULL,
    ib_order_id      INTEGER,                      -- IB permId, NULL avant placement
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
    submitted_at     TEXT NOT NULL,                -- ISO 8601 UTC
    last_update_at   TEXT NOT NULL,
    reject_reason    TEXT,
    FOREIGN KEY (trade_id) REFERENCES trades_state(trade_id) ON DELETE RESTRICT
);
CREATE INDEX IF NOT EXISTS idx_orders_trade_id ON orders_ledger(trade_id);
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders_ledger(status);
```

### 3.5 Table `events_ledger` (audit append-only)

```sql
CREATE TABLE IF NOT EXISTS events_ledger (
    event_id         TEXT PRIMARY KEY NOT NULL,    -- UUIDv4
    timestamp        TEXT NOT NULL,                -- ISO 8601 UTC
    run_id           TEXT,                         -- FK runs (NULL pour events système)
    trade_id         TEXT,                         -- FK trades_state (NULL pour kill switch global)
    event_type       TEXT NOT NULL CHECK (event_type IN (
        'SIGNAL_DETECTED','ORDER_PLACED','ORDER_FILLED','ORDER_CANCELLED',
        'ORDER_REJECTED','STOP_HIT','TARGET_R1_HIT','TARGET_R2_HIT',
        'PHASE_TRANSITION','REGIME_TRANSITION','BACKEND_DISCONNECT',
        'BACKEND_RECONNECT','KILL_SWITCH_TRIGGERED','RUN_STARTED',
        'RUN_COMPLETED','RUN_FAILED'
    )),
    payload_json     TEXT NOT NULL                 -- JSON serialised free-form payload
);
CREATE INDEX IF NOT EXISTS idx_events_timestamp ON events_ledger(timestamp);
CREATE INDEX IF NOT EXISTS idx_events_run_id ON events_ledger(run_id);
CREATE INDEX IF NOT EXISTS idx_events_trade_id ON events_ledger(trade_id);
CREATE INDEX IF NOT EXISTS idx_events_event_type ON events_ledger(event_type);
```

### 3.6 Table `kill_switches_log` (Phase 5 prep)

```sql
CREATE TABLE IF NOT EXISTS kill_switches_log (
    trigger_id       TEXT PRIMARY KEY NOT NULL,    -- UUIDv4
    triggered_at     TEXT NOT NULL,                -- ISO 8601 UTC
    switch_name      TEXT NOT NULL,                -- e.g. 'MACRO_STALE', 'DAILY_LOSS_LIMIT'
    severity         TEXT NOT NULL CHECK (severity IN ('WARN','HIGH','CRITICAL')),
    reason           TEXT NOT NULL,
    resolved_at      TEXT,
    resolution_note  TEXT
);
```

---

## 4. API publique

### 4.1 `state/__init__.py`

```python
from trader_bot.state.persistence import (
    PersistenceStore,
    PersistenceError,
    RunRecord,
    TradeStateSnapshot,
    OrderLedgerEntry,
    EventRecord,
    KillSwitchTrigger,
)

__all__ = [
    "PersistenceStore",
    "PersistenceError",
    "RunRecord",
    "TradeStateSnapshot",
    "OrderLedgerEntry",
    "EventRecord",
    "KillSwitchTrigger",
]
```

### 4.2 `state/persistence.py` — classes principales

```python
class PersistenceError(RuntimeError):
    """Raised on persistence-layer failures (constraint violation,
    schema mismatch, etc.)."""


@dataclass(frozen=True, slots=True)
class RunRecord:
    run_id: str
    started_at: datetime
    completed_at: datetime | None
    cycle_type: Literal["WEEKLY", "DAILY", "BOOTSTRAP"]
    config_hash: str
    universe_size: int
    n_signals_eval: int
    n_orders_placed: int
    status: Literal["IN_PROGRESS", "COMPLETED", "FAILED", "KILLED"]
    error_msg: str | None


@dataclass(frozen=True, slots=True)
class TradeStateSnapshot:
    trade_id: str
    ticker: str
    signal_date: date
    breakout_date: date | None
    entry_date: date | None
    exit_date: date | None
    phase: str                       # See Phase enum, str for SQLite portability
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


@dataclass(frozen=True, slots=True)
class OrderLedgerEntry:
    client_order_id: str
    trade_id: str
    ib_order_id: int | None
    ticker: str
    order_type: Literal["LMT_ENTRY","STP_LOSS","LMT_R1","LMT_R2","MKT_EXIT"]
    side: Literal["BUY", "SELL"]
    quantity: int
    limit_price: float | None
    stop_price: float | None
    status: Literal["SUBMITTED","PENDING_SUBMIT","PRE_SUBMITTED","FILLED","CANCELLED","REJECTED"]
    avg_fill_price: float | None
    filled_quantity: int
    submitted_at: datetime
    last_update_at: datetime
    reject_reason: str | None


@dataclass(frozen=True, slots=True)
class EventRecord:
    event_id: str
    timestamp: datetime
    run_id: str | None
    trade_id: str | None
    event_type: str                  # See CHECK constraint enum
    payload: dict[str, Any]          # Will be JSON-serialised


@dataclass(frozen=True, slots=True)
class KillSwitchTrigger:
    trigger_id: str
    triggered_at: datetime
    switch_name: str
    severity: Literal["WARN", "HIGH", "CRITICAL"]
    reason: str
    resolved_at: datetime | None
    resolution_note: str | None


class PersistenceStore:
    """SQLite persistence façade for Phase 4 paper trading.

    Mode safety (GF-2 héritage module 15): refuses instantiation if
    operating_mode != "PAPER_TRADING". Schema seeded on first open.
    """

    SCHEMA_VERSION: int = 1

    def __init__(
        self,
        db_path: Path,
        operating_mode: Literal["PAPER_TRADING", "BACKTEST"],
    ) -> None: ...

    # ---- Schema lifecycle ----
    def ensure_schema(self) -> None: ...
    def get_schema_version(self) -> int: ...

    # ---- Runs ----
    def start_run(
        self,
        run_id: str,
        cycle_type: Literal["WEEKLY", "DAILY", "BOOTSTRAP"],
        config_hash: str,
        universe_size: int,
    ) -> None: ...
    def complete_run(
        self,
        run_id: str,
        n_signals_eval: int,
        n_orders_placed: int,
    ) -> None: ...
    def fail_run(self, run_id: str, error_msg: str) -> None: ...
    def get_run(self, run_id: str) -> RunRecord | None: ...

    # ---- Trades state ----
    def upsert_trade_state(self, snapshot: TradeStateSnapshot) -> None: ...
    def get_active_trades(self) -> tuple[TradeStateSnapshot, ...]: ...
    def get_trade(self, trade_id: str) -> TradeStateSnapshot | None: ...

    # ---- Orders ledger ----
    def upsert_order(self, entry: OrderLedgerEntry) -> None: ...
    def get_open_orders(self) -> tuple[OrderLedgerEntry, ...]: ...
    def get_orders_for_trade(self, trade_id: str) -> tuple[OrderLedgerEntry, ...]: ...

    # ---- Events ledger (append-only) ----
    def append_event(self, event: EventRecord) -> None: ...
    def query_events(
        self,
        *,
        run_id: str | None = None,
        trade_id: str | None = None,
        event_type: str | None = None,
        since: datetime | None = None,
        limit: int = 100,
    ) -> tuple[EventRecord, ...]: ...

    # ---- Kill switches ----
    def record_kill_trigger(self, trigger: KillSwitchTrigger) -> None: ...
    def resolve_kill_trigger(
        self, trigger_id: str, resolution_note: str,
    ) -> None: ...

    # ---- Lifecycle ----
    def close(self) -> None: ...
    def __enter__(self) -> PersistenceStore: ...
    def __exit__(self, *exc) -> None: ...
```

---

## 5. Localisation fichiers

### 5.1 Fichiers créés

```
src/trader_bot/state/__init__.py                 (NEW, ~25 lignes re-exports)
src/trader_bot/state/persistence.py              (NEW, ~400-500 lignes)
configs/state_persistence.yaml                   (NEW, ~15 lignes — path + retention)
tests/state/__init__.py                          (NEW, 0 lignes)
tests/state/_factories.py                        (NEW, ~80-120 lignes — snapshot/event builders)
tests/state/test_persistence.py                  (NEW, ~300-400 lignes, ~25-30 tests)
```

### 5.2 Fichiers modifiés

```
pyproject.toml                                   (aucune nouvelle dep — sqlite3 stdlib)
```

---

## 6. Open questions Round 1 (ST-Q1..10)

### ST-Q1 — Path SQLite default

**Question** : `data/state.db` versionné `.gitignore` ?

**Reco Strategist** : **`data/state.db`** par défaut, ajouter `data/*.db`
à `.gitignore`. Le fichier SQLite contient des données runtime locales
(state machine, orders, audit), pas du config — ne doit pas être commité.
Override possible via `--db-path` CLI Phase 4 module 19.

### ST-Q2 — Cleanup à chaque run vs persistent

**Question** : nouveau DB à chaque démarrage ou persistent across reboots ?

**Reco Strategist** : **persistent across reboots**. Critère central :
state recovery = pipeline live doit pouvoir reprendre trades in-flight
après crash. Cleanup explicite via CLI Phase 4 `--reset-state` ou via
script utilitaire `scripts/reset_state_db.py` post-Phase 4.

### ST-Q3 — Concurrence SQLite WAL mode

**Question** : activer `PRAGMA journal_mode=WAL` ?

**Reco Strategist** : **OUI**. WAL permet read-while-write (utile pour
le futur dashboard Phase 5 lisant l'état pendant que le pipeline écrit).
Coût : 1 ligne `cursor.execute("PRAGMA journal_mode=WAL")` après
`connect()`. Pattern stable Python sqlite3.

### ST-Q4 — Schema migrations futur

**Question** : v1.0 baseline + Alembic-like migration table, ou
re-créer from scratch si schema_version mismatch ?

**Reco Strategist** : **v1.0 baseline + table `meta(schema_version)`
seulement**. Pas d'Alembic complexity Phase 4. Migrations futures
gérées par script utilitaire dédié quand le besoin émerge (v2 schema).
Module 18 v1.0 raise `PersistenceError` si `schema_version != 1` lu
depuis un DB existant.

### ST-Q5 — `event_type` enum coverage

**Question** : la liste de 16 event_type listée §3.5 est-elle exhaustive ?

**Reco Strategist** : **AGREE liste actuelle** comme baseline. Si modules
19/Phase 5 ajoutent des events (e.g. `DAILY_PNL_REPORT`, `MACRO_REFRESH`),
on étendra le CHECK constraint via migration v2. Pour v1.0, les 16 events
couvrent le cycle de vie typique : signal → order → fill → phase → exit
+ kill switches + run lifecycle.

### ST-Q6 — `payload_json` JSON natif ou JSONB

**Question** : sqlite3 supporte JSON1 extension — utiliser `JSON1`
fonctions pour requêtes vs simple TEXT ?

**Reco Strategist** : **TEXT simple** pour v1.0. JSON1 extension dispo
mais ajoute complexité query. Pour audit append-only, `SELECT
payload_json FROM events_ledger` + parse Python suffit. JSON1
re-évalué Phase 5 dashboard si besoin filtre serveur-side.

### ST-Q7 — UUIDv4 generation server-side ou caller

**Question** : `run_id`, `event_id`, `trigger_id` générés où ?

**Reco Strategist** : **caller** (cohérent pattern Phase 3b
`BacktestMetadata.run_id` généré dans `run_backtest()`). PersistenceStore
ne génère pas d'UUID lui-même — accepté en argument. Évite le doute
sur la stabilité de l'ID en cas de retry/idempotency.

### ST-Q8 — Foreign keys ON DELETE behavior

**Question** : `orders_ledger.trade_id` FK `ON DELETE RESTRICT` (per §3.4)
ou `ON DELETE CASCADE` ?

**Reco Strategist** : **`ON DELETE RESTRICT`** (le défaut sqlite3 si on
écrit `RESTRICT` explicitement) — mais surtout : **interdire DELETE sur
trades_state**. Cohérent contrat append-only soft (mutations limitées
à UPDATE). Un trade peut être marqué `phase='EXITED'` mais jamais
supprimé. Tests inclus pour valider.

### ST-Q9 — Lock concurrency tests

**Question** : tester concurrence multi-connexion (writer + reader) ?

**Reco Strategist** : **NON pour v1.0**. SQLite WAL mode gère la
concurrence read/write naturellement. Tests concurrency = scope Phase 5
dashboard. Tests v1.0 = single-connection + WAL mode set.

### ST-Q10 — Backup / rotation strategy

**Question** : rotation `state.db` par taille ou par run ?

**Reco Strategist** : **NON pour v1.0**. Pas de rotation auto. Si Jean-Yves
constate un DB > 100 MB après 6-8 semaines paper trading, on traitera
Phase 5 avec script `scripts/archive_old_runs.py`. Pour v1.0, append-only
simple — pas de housekeeping.

---

## 7. Cas extrêmes (PR1-PR8) → mapping tests

| ID | Cas | Test attendu |
|---|---|---|
| **PR1** | `PersistenceStore(operating_mode="LIVE")` | `test_pr1_refuses_live_mode_at_init` |
| **PR2** | DB inexistant — schema créé from scratch | `test_pr2_first_open_seeds_schema` |
| **PR3** | DB existant schema_version=1 — réutilisé | `test_pr3_existing_db_reused` |
| **PR4** | DB existant schema_version=99 — refuse | `test_pr4_schema_version_mismatch_raises` |
| **PR5** | `client_order_id` UNIQUE violation | `test_pr5_duplicate_client_order_id_raises` |
| **PR6** | Append event avec FK orphan (run_id inexistant) | `test_pr6_orphan_fk_handled_gracefully` |
| **PR7** | Reconnect après close + reopen | `test_pr7_close_then_reopen_idempotent` |
| **PR8** | Active trades query après crash simulé | `test_pr8_state_recovery_returns_pending_trades` |

---

## 8. Tests attendus

### 8.1 Fichiers

```
tests/state/_factories.py              (~80-120 lignes — TradeStateSnapshot / EventRecord builders)
tests/state/test_persistence.py        (~300-400 lignes, ~25-30 tests)
```

### 8.2 Catégories tests

- **TestSchemaLifecycle** (5-6 tests) : init, version, recreate, migrations.
- **TestPersistenceStoreInit** (PR1-PR4) : mode safety + schema mismatch.
- **TestRuns** (3-4 tests) : start, complete, fail, query.
- **TestTradesState** (5-6 tests) : upsert idempotent, active query, get_by_id.
- **TestOrdersLedger** (5-6 tests) : upsert + idempotency UNIQUE (PR5), open orders, by trade.
- **TestEventsLedger** (5-6 tests) : append, query filters, FK handling (PR6).
- **TestKillSwitches** (3 tests) : record, resolve, query.
- **TestLifecycle** (PR7+PR8) : close/reopen, state recovery.
- **TestContextManager** (1 test) : with-block.

### 8.3 Coverage cible

≥ 95 % (pattern Phase 4 façade I/O — DEC-016 confirme). Plateau Bucket D
acceptable sur :
- `except sqlite3.Error` génériques wrapping bas-niveau.
- Branches `if conn is None` post-close (defensive).

---

## 9. Conventions Phase 4 (héritage + spécifiques)

- **#1 symbolique** : factories `tests/state/_factories.py` cohérent
  pattern `tests/broker/_factories.py` DEC-016.
- **#2 anti-monotonicité** : event_types 16 valeurs exercés au moins
  partiellement (au moins 1 test par groupe : signal / order / fill /
  phase / regime / disconnect / kill / run).
- **#3 types exhaustifs** : Literals partout (`cycle_type`, `phase`,
  `event_type`, `order_type`, `side`, `status`, `severity`).
- **#4-bis cohérence brief↔code** :
  - GREP impératif Round 2 : signatures `IBPlacementResult.OrderStatus`
    (DEC-016) cohérentes avec `orders_ledger.status` CHECK constraint.
  - `Phase` enum (`strategy/types.py`) cohérent `trades_state.phase`
    CHECK constraint.
  - `Regime` enum (`strategy/types.py`) cohérent
    `trades_state.current_regime` CHECK constraint.
- **#6 coverage report par fichier au handoff** : 2 fichiers livrés
  + 2 coverage % rapportés.
- **GF-2 héritage** : refus dur si `operating_mode != "PAPER_TRADING"`.
  Tests PR1 + équivalent PILOT dédié.
- **GF-7 + GF-8** : architecture + git status clean.

---

## 10. Interdits stricts

- ❌ Modifier `src/trader_bot/strategy/*.py` / `backtest/*.py` /
  `reporting/*.py` / `data/*.py` / `utils/*.py` / `broker/*.py`
  (tous verrouillés DEC-001 → DEC-016).
- ❌ Modifier `configs/strategy_*.yaml`.
- ❌ Ajouter dépendance Python externe (sqlite3 = stdlib).
- ❌ DELETE statements anywhere — append-only sémantique.
- ❌ Stocker des credentials IBKR ou autres secrets dans SQLite.
- ❌ `git push` sans validation Jean-Yves (GF-1).
- ❌ Inventer fixtures hors `tests/state/_factories.py` + factories
  existantes `tests/reporting/_factories.py` + `tests/broker/_factories.py`.

---

## 11. Pre-flight Round 2 (avant écriture code)

Trader doit en Round 2 :

1. Confirmer HEAD = `<commit ce brief>`.
2. **Grep #4-bis impératif** sur :
   - `Phase` enum dans `strategy/types.py` — liste exacte des valeurs.
   - `Regime` enum dans `strategy/types.py` — liste exacte.
   - `IBPlacementResult.OrderStatus` Literal (DEC-016 `broker/ib_paper.py`)
     — cohérence avec CHECK constraint orders_ledger.
   - Présence sqlite3 stdlib (Python 3.11+ garanti).
3. Répondre aux 10 ST-Q1..10 avec accept / contre-proposition / RFC.
4. Estimer effort (S/M/L + heures).
5. Signaler tout écart design v1.0 ↔ réalité.

### Format Round 2 attendu

```
=== Round 2 — Pre-code review brief_state_persistence_v1_0.md ===

§1 HEAD pré-code : <hash>
§2 Pre-flight grep #4-bis :
   - Phase enum values : <liste vérifiée>
   - Regime enum values : <liste vérifiée>
   - OrderStatus Literal DEC-016 : <vérifié cohérent CHECK constraint>
   - sqlite3 stdlib : <Python version + import OK>
§3 Réponses ST-Q1..10 : <agree / contre-prop / RFC>
§4 API à étendre : <liste>
§5 Effort estimé : <S/M/L + heures>
§6 Écarts design↔réalité : <0 ou liste>
§7 Verdict : READY / BLOQUÉ / RFC
```

---

## 12. Livrable Round 3

### Code

- `src/trader_bot/state/__init__.py` (~25 lignes).
- `src/trader_bot/state/persistence.py` (~400-500 lignes).
- `configs/state_persistence.yaml` (~15 lignes).

### Tests

- `tests/state/__init__.py` (0 lignes).
- `tests/state/_factories.py` (~80-120 lignes).
- `tests/state/test_persistence.py` (~300-400 lignes, ~25-30 tests).
- Coverage ≥ 95 % (pattern DEC-016 confirmé).

### `.gitignore`

Ajouter `data/*.db` (cohérent ST-Q1 + pattern out/ DEC-015).

### Bridge

Append `bridge/inbox-strategist.md` avec verdict + coverage par fichier.

### Commits (5-6 séparés)

```
build(.gitignore): exclude data/*.db
feat(state): add persistence dataclasses (RunRecord, TradeStateSnapshot, OrderLedgerEntry, EventRecord, KillSwitchTrigger)
feat(state): implement PersistenceStore (schema + CRUD + append-only events)
config: add state_persistence.yaml template
test(state): cover PR1-PR8 + 25-30 tests state lifecycle
trader: report module 18 state persistence ACCEPTANCE READY
```

---

## 13. Effort estimé

**M (medium, 10-14h)** :
- Dataclasses (5 publiques) + Config + PersistenceError : 1-2h
- Schema DDL + `ensure_schema` + WAL mode : 1-2h
- CRUD méthodes (15 méthodes publiques) : 4-5h
- Factories MockData + builders : 2h
- Tests PR1-PR8 + 25-30 tests : 3-4h
- YAML config + .gitignore + ruff/typecheck : 0.5-1h

Cohérent module 15 (~10-14h estimé, ~5h réel — pattern Phase 3b rodé
peut converger plus vite ici aussi).

---

## 14. Note méta — module 18 = second module Phase 4

Module 18 livraison + DEC-017 acceptance → GO module 16 (`broker/orders.py`)
brief Round 1. Path critique Phase 4 :

1. ✅ Module 15 broker/ib_paper.py (DEC-016)
2. ⏳ Module 18 state/persistence.py (ce brief, **prochain**)
3. Module 16 broker/orders.py (StrategyOrder → IB Order conversion)
4. Module 17 scheduler/jobs.py (apscheduler weekly + daily cron)
5. Module 19 pipeline/live.py (**orchestrateur final + audit follow-up**)
6. Module 20 reporting/daily_summary.py (optionnel)
7. Mini-handoff Phase 4 close
8. Tag `v1.1.0-phase-4-paper-trader`
9. GO Phase 5 (kill switches + alertes + dashboard FastAPI)

---

*Brief implémentation module 18 (`state/persistence.py`) v1.0 rédigé par
Claude Strategist le 12 mai 2026. **Second brief implémentation Phase 4.**
Discipline non-overlap : Trader Round 2 pre-code review puis Strategist
lock v1.1 si besoin puis Round 3 implémentation. Pattern Phase 3b modules
12-14 + Phase 4 module 15 reproduit (4 cycles successifs sans dérive).*
