# Brief implémentation — refactor `state/persistence.py` thread-safety (v1.0)

**Module** : 27 — Persistence thread-safety refactor (premier module Phase 6+ pré-PILOT)
**Phase** : 6+ — Pré-PILOT thread-safety + alignment
**Source spec** : `docs/phase_6_plan.md` §2 module 27 + IDEA-028 (finding architectural DEC-024)
**Tests cibles** : `tests/state/test_persistence.py` (existant) + `tests/state/test_persistence_threading.py` (NEW)
**Coverage cible** : 100 % maintenu (pattern « pure compute + I/O = 100 % » 16ème confirmation attendue) + nouveau code thread-safety bien testé
**Dépendances code** :
- `state/persistence.py` (DEC-017 + lock v1.1 Path A DEC-025) — refactor cible (lock v2.0)
- `dashboard/app.py` (DEC-024) — workaround `close + lazy reopen` à retirer (lock v2.0 acceptée)
- `sqlite3` stdlib + `threading.local` + `threading.Lock` (selon arbitrage PT-Q1)
- Tests : `pytest`, `concurrent.futures.ThreadPoolExecutor`

**Auteurs spec** : Claude Strategist + Jean-Yves
**Date Round 1** : 2026-05-13 (post-Phase 5 close, ouverture Phase 6+)
**HEAD agent attendu** : `4aea1c7` (Phase 5 close DEC-027) ou plus récent

---

## 1. Objectif

Résoudre **IDEA-028 (P2 → P0)** : `PersistenceStore` doit supporter
N threads concurrents (dashboard + pipeline live + scheduler
simultanés) sans race conditions ni `sqlite3.ProgrammingError`.

Cela permettra :
- **Paper trading effectif multi-thread** sans risque race conditions
- **PILOT-compatibilité** (la condition principale étant levée)

**Contrats fondamentaux** :

1. **Connection-per-thread** (reco PT-Q1) via `threading.local` — chaque
   thread accédant au store ouvre sa propre connection SQLite.
2. **0 changement API publique** — toutes les méthodes DEC-017 + lock
   v1.1 Path A (PR1-PR8 + L1-L4) préservées avec **signatures
   identiques**. Tests existants doivent passer **sans modification**.
3. **SQLite WAL mode** (déjà DEC-017 PR2) supporte les multi-readers
   + 1 writer naturellement. À confirmer Round 2.
4. **`close()` semantics** : ferme **toutes** les connections de tous
   les threads + clear `threading.local` dict. Idempotent (PR7 DEC-017
   préservé).
5. **`__init__(db_path, operating_mode)`** : signature inchangée. PR1
   raise PILOT/AUTONOMOUS préservé.
6. **Levée workaround DEC-024 lifespan** : `dashboard/app.py` `_build_lifespan`
   appelait `persistence.close()` AVANT yield pour forcer reopen côté
   serveur thread. Cette logique devient **inutile** post-refactor et
   doit être **retirée** (modif `dashboard/app.py` DEC-024 acceptée
   lock v2.0).
7. **Audit follow-up obligatoire** (pattern Trilogy Bucket A) — sweep
   4 axes : transaction scope, close() multi-thread, multi-reader+writer
   integration, FastAPI lifespan interaction.

---

## 2. Décisions verrouillées (rappel + nouvelles)

| ID | Décision | Source |
|---|---|---|
| **PH6-D1** | Connection-per-thread via `threading.local` (reco) | Lock v1.0 ici, arbitrage PT-Q1 Round 2 |
| **PH6-D2** | SQLite WAL mode confirmé (PR2 DEC-017 héritage) | DEC-017 |
| **PH6-D3** | API publique DEC-017 + lock v1.1 préservée signature à signature | Lock v1.0 ici |
| **PH6-D4** | Retrait workaround DEC-024 lifespan post-refactor | Lock v2.0 acceptée Phase 6+ |
| **PH6-D5** | Tests multi-thread via `concurrent.futures.ThreadPoolExecutor` | Lock v1.0 ici, arbitrage PT-Q2 Round 2 |

---

## 3. Open questions Round 1 (PT-Q1..10)

### PT-Q1 — Approche thread-safety (la plus importante)

**Question** : connection-per-thread (`threading.local`) OU pool OU queue OU `check_same_thread=False + Lock` ?

**Reco Strategist** : **connection-per-thread via `threading.local`**.

Justification :
- **Pattern Python stdlib recommandé** pour sqlite3 multi-thread.
- SQLite WAL mode (DEC-017 PR2 déjà actif) gère **N readers + 1 writer
  concurrent** naturellement — pas besoin de serialize côté Python.
- `check_same_thread=False + Lock` serialize TOUS les accès → contention
  forte → tue le bénéfice WAL.
- Pool de connections = overkill pour SQLite (vs PostgreSQL/MySQL).
- Queue + worker thread DB = latence ajoutée + complexité.

**Trade-off** : N connections file descriptors (1 par thread actif).
SQLite supporte 100+ connections same-file via WAL. Acceptable.

### PT-Q2 — Tests multi-thread pattern

**Question** : `pytest-xdist` workers OU `threading.Thread` explicite OU `concurrent.futures.ThreadPoolExecutor` ?

**Reco Strategist** : **`concurrent.futures.ThreadPoolExecutor`** dans
tests dédiés. Pattern stdlib clair, déterministe, futures permettent
assertions sur résultats par thread.

### PT-Q3 — `close()` semantics multi-thread

**Question** : ferme connection thread courant SEUL, ou ferme TOUTES
les connections de tous les threads ?

**Reco Strategist** : **ferme TOUTES + clear `threading.local`**. Sinon
les connections fuitent à shutdown. Idempotent maintenu (PR7).

Implémentation suggérée : maintenir un `_all_connections: list` thread-safe
qui collecte chaque connection créée. `close()` itère et ferme toutes.
Lock interne `_close_lock` pour protéger l'itération vs création
simultanée.

### PT-Q4 — Levée workaround DEC-024 lifespan

**Question** : retirer le `persistence.close()` AVANT yield dans
`_build_lifespan` (dashboard/app.py) post-refactor ?

**Reco Strategist** : **OUI** — devient inutile et anti-pattern post-refactor.
Modif `dashboard/app.py` DEC-024 verrouillé acceptée explicitement
ici (lock v2.0 brief module 27).

Test DA6 dashboard/test_app.py doit être mis à jour pour ne plus
vérifier le close pre-yield.

### PT-Q5 — SQLite WAL confirmation

**Question** : DEC-017 PR2 `journal_mode=WAL` toujours actif ?

**Reco Strategist** : à **vérifier Round 2 par grep** dans
`state/persistence.py` constructor + tests. Si oui, no-op. Si non,
ajouter au constructor (modif Phase 6+ acceptée).

### PT-Q6 — Lock contention writes

**Question** : SQLite serialize les writes (1 writer concurrent
maximum). Acceptable OU optimiser `synchronous=NORMAL` ?

**Reco Strategist** : **acceptable v1.0 Phase 6+**. Pour paper trading,
volume writes faible (1-5 events/min max). Optimisation `synchronous=NORMAL`
peut introduire data loss subtle si crash — pas acceptable production.
Garder `synchronous=FULL` default WAL.

### PT-Q7 — Migration call-sites tests existants

**Question** : tests existants `tests/state/test_persistence.py`
(68 tests) + `tests/pipeline/test_live.py` (~50 tests) doivent-ils
être modifiés ?

**Reco Strategist** : **NON**. API publique préservée signature à
signature (PH6-D3). Single-thread tests fonctionnent comme avant via
le main thread `threading.local`. Si Round 2 grep révèle un cas
incompatible, lock v1.1 ciblé.

### PT-Q8 — Tests multi-thread couverture cible

**Question** : combien de tests dédiés concurrence ?

**Reco Strategist** : **15-25 tests** dans `tests/state/test_persistence_threading.py` (NEW) couvrant :
- 2 threads append_event concurrent (writes)
- N readers + 1 writer (lecture pendant écriture)
- Connection cleanup at thread exit
- close() called from thread A while thread B holds connection
- Transaction scope per-thread (rollback isole thread A vs B)
- Race condition record_kill_trigger + resolve_kill_trigger
- Multi-thread FastAPI TestClient integration (Dashboard endpoints
  concurrent calls)

### PT-Q9 — Audit follow-up sweep 4 axes

**Question** : pattern Trilogy Bucket A obligatoire pour refactor
structurant low-level ?

**Reco Strategist** : **OUI obligatoire**. 4 axes :
- Axe 1 : transaction scope per-thread (rollback isolé ?)
- Axe 2 : close() semantics edge cases
- Axe 3 : multi-reader + writer integration (no `database is locked`)
- Axe 4 : FastAPI lifespan + DI interaction post-retrait workaround

Mandate strategist post-Round 3 candidate.

### PT-Q10 — Tag candidat post-DEC-028 + DEC-029

**Question** : `v1.3.0-phase-6-thread-safe-aligned` (semver minor)
OU `v1.2.1-phase-6-patch` (semver patch) ?

**Reco Strategist** : **`v1.3.0-phase-6-thread-safe-aligned`** semver
minor. Refactor structurant + alignment cross-modules ≠ patch trivial.

---

## 4. Localisation fichiers

### 4.1 Fichiers modifiés

```
src/trader_bot/state/persistence.py       (REFACTOR ~100-150 lignes ajoutées/modifiées sur ~1000 existantes)
src/trader_bot/dashboard/app.py           (RETRAIT workaround close+lazy reopen ~10-20 lignes diff)
tests/dashboard/test_app.py               (UPDATE DA6 lifespan test ~10-20 lignes diff)
```

### 4.2 Fichiers créés

```
tests/state/test_persistence_threading.py     (NEW ~300-400 lignes, ~15-25 tests)
```

### 4.3 Modifications scope strict

Modifications **autorisées explicitement** lock v2.0 Phase 6+ :
- `state/persistence.py` : refactor thread-safety. Signatures publiques
  PRÉSERVÉES. Schema SQL inchangé.
- `dashboard/app.py` : retrait `persistence.close()` avant yield dans
  `_build_lifespan` (lignes spécifiques à identifier Round 2 via grep).
- `tests/dashboard/test_app.py` : test DA6 mis à jour pour refléter
  retrait workaround.

Modifications **interdites strictes** :
- ❌ Modifier `dashboard/endpoints/audit.py` ni `web.py` (DEC-025/026).
- ❌ Modifier `safety/*` (DEC-022/023).
- ❌ Modifier `dashboard/main.py` (DEC-027).
- ❌ Modifier autres modules verrouillés DEC-001..027.
- ❌ Modifier schema SQL.
- ❌ Modifier signature API publique PersistenceStore.
- ❌ `git push` (GF-1).

---

## 5. API publique (préservée intégralement)

Toutes les méthodes DEC-017 + lock v1.1 Path A DEC-025 préservées
**signature à signature** :

```python
class PersistenceStore:
    def __init__(self, db_path: Path, operating_mode: str) -> None: ...
    def close(self) -> None: ...
    def get_schema_version(self) -> int: ...
    def start_run(...) -> RunRecord: ...
    def complete_run(...) -> None: ...
    def fail_run(...) -> None: ...
    def get_run(run_id: str) -> RunRecord | None: ...
    def list_runs(*, cycle_type, status, since, until, limit, offset) -> tuple[tuple[RunRecord, ...], int]: ...
    def upsert_trade_state(...) -> None: ...
    def get_active_trades() -> tuple[TradeStateSnapshot, ...]: ...
    def get_trade(trade_id: str) -> TradeStateSnapshot | None: ...
    def list_trades(*, ticker, phase, only_active, since, until, limit, offset) -> tuple[tuple[TradeStateSnapshot, ...], int]: ...
    def upsert_order(...) -> None: ...
    def get_pending_orders() -> tuple[OrderLedgerEntry, ...]: ...
    def get_orders_for_trade(...) -> tuple[OrderLedgerEntry, ...]: ...
    def append_event(...) -> None: ...
    def query_events(*, run_id, trade_id, event_type, since, until, limit, offset) -> tuple[tuple[EventRecord, ...], int]: ...
    def record_kill_trigger(...) -> None: ...
    def resolve_kill_trigger(...) -> None: ...
    def list_kill_triggers(*, switch_name, severity, unresolved_only, since, until, limit, offset) -> tuple[tuple[KillSwitchTrigger, ...], int]: ...
```

**Changement interne uniquement** :
- `__init__` : ouvre une connection initiale dans `_local: threading.local`
  + initialise schema (idempotent).
- `_ensure_open(self) -> sqlite3.Connection` (helper privé) : retourne
  `self._local.conn` si exists, sinon ouvre nouvelle connection sqlite3
  pour ce thread (avec WAL pragma + foreign_keys ON + même
  setup constructor) et la stocke dans `self._local.conn`.
- Toutes les méthodes publiques appellent `conn = self._ensure_open()`
  au début (déjà le pattern actuel, juste re-implémenté thread-local).
- `close()` : itère `self._all_connections` (collected lors
  `_ensure_open`), ferme chacune, clear `self._local.__dict__`.
- `__init__` accepte param optionnel `_thread_local_cls=threading.local`
  pour injectabilité tests.

---

## 6. Cas extrêmes (PT1-PT10) → mapping tests

| ID | Cas | Test attendu |
|---|---|---|
| **PT1** | 2 threads append_event concurrent (writes) | `test_pt1_concurrent_append_event` |
| **PT2** | N readers (query_events) + 1 writer (append_event) concurrent | `test_pt2_concurrent_reader_writer` |
| **PT3** | Connection cleanup at thread exit (no leak) | `test_pt3_connection_cleanup_thread_exit` |
| **PT4** | close() from thread A while thread B holds connection | `test_pt4_close_during_other_thread_access` |
| **PT5** | Transaction rollback isolated thread A vs thread B | `test_pt5_transaction_scope_per_thread` |
| **PT6** | record_kill_trigger + resolve_kill_trigger race condition | `test_pt6_kill_trigger_race` |
| **PT7** | Multi-thread FastAPI TestClient (audit + web endpoints) | `test_pt7_fastapi_multithread_integration` |
| **PT8** | `database is locked` recovery (BUSY timeout) | `test_pt8_sqlite_busy_retry` |
| **PT9** | DEC-024 lifespan post-refactor (PAS de close + lazy reopen) | `test_pt9_lifespan_without_workaround` |
| **PT10** | Single-thread backward compat (1211 tests existants) | suite cumulée verte |

---

## 7. Tests attendus

### 7.1 Fichiers

```
tests/state/test_persistence_threading.py     (NEW ~300-400 lignes, ~15-25 tests)
tests/dashboard/test_app.py                    (UPDATE DA6 ~10-20 lignes diff)
```

### 7.2 Catégories

- **TestConcurrentWrites** (PT1 + 2-3) : N threads append_event /
  record_kill_trigger / upsert_trade_state concurrent → résultats
  cohérents.
- **TestConcurrentReaderWriter** (PT2 + 2-3) : query_events durant
  append_event concurrent, no exception.
- **TestThreadLocalCleanup** (PT3 + 1-2) : thread exit ne fuite pas
  connection (garbage collection vérifiable).
- **TestCloseSemantics** (PT4 + 2-3) : close() multi-thread, idempotent,
  pas d'exception sur connection fermée d'un autre thread.
- **TestTransactionIsolation** (PT5 + 2-3) : transaction A rollback
  n'affecte pas transaction B in-flight thread différent.
- **TestKillTriggerRace** (PT6 + 1-2) : record + resolve concurrent
  même trigger_id → cohérent (last write wins ou raise selon design).
- **TestFastAPIIntegration** (PT7 + 1-2) : TestClient multi-thread
  pool, audit + web endpoints concurrent, no `database is locked`.
- **TestSQLiteBusy** (PT8 + 1-2) : BUSY timeout retry pattern.
- **TestLifespanPostRefactor** (PT9 + 1) : `_build_lifespan` ne
  contient plus `persistence.close()` pre-yield. DA6 test mis à jour.

### 7.3 Coverage cible

- **`state/persistence.py`** : **100 %** maintenu (pattern DEC-017
  + DEC-025 lock v1.1 Path A) + nouveau code thread-safety bien testé
  → 16ème confirmation pattern « pure compute + I/O = 100 % » attendue.
- **`dashboard/app.py`** : 100 % maintenu DEC-024 post-retrait
  workaround (DA1-DA7 mapping mis à jour DA6).
- **Régression suite globale** : 1211 → 1230+ PASS attendu (+15-25
  thread tests).

---

## 8. Conventions Phase 6+ (héritées + spécifiques)

**Héritées** :
- #1 symbolique, #2 anti-monotonicité, #3 types exhaustifs, #4-bis
  bidirectionnel grep authoritative, #6 coverage report par fichier.
- GF-1 → GF-8 actifs.
- Pattern « pure compute + I/O = 100 % » 16ème confirmation cible.

**Spécifiques** :
- **Refactor structurant** : lock v2.0 acceptée pour `state/persistence.py`
  + `dashboard/app.py` DEC-024 spécifique (retrait workaround).
- **Tests multi-thread** : nouveau pattern Phase 6+. Engagement #1
  étendu : `concurrent.futures.ThreadPoolExecutor` factory utilisée
  systématiquement, pas de `threading.Thread` artisanal.
- **Audit follow-up obligatoire** post-Round 3 (pattern Trilogy Bucket
  A reproduit, low-level concurrency = bug latent élevé).

---

## 9. Interdits stricts

- ❌ Modifier signature API publique `PersistenceStore` (PR1-PR8 + L1-L4
  préservés).
- ❌ Modifier schema SQL (CREATE TABLE, ALTER TABLE).
- ❌ Modifier dataclasses (RunRecord, TradeStateSnapshot, EventRecord,
  KillSwitchTrigger, OrderLedgerEntry).
- ❌ Modifier `dashboard/endpoints/{audit,web}.py` (DEC-025/026
  verrouillés).
- ❌ Modifier `safety/*` (DEC-022/023).
- ❌ Modifier `dashboard/main.py` (DEC-027).
- ❌ Modifier `cli.py` (DEC-027 registration intacte).
- ❌ Modifier autres modules verrouillés DEC-001..027.
- ❌ Tests artisanaux `threading.Thread` (utiliser
  `ThreadPoolExecutor`).
- ❌ Tests qui sleep arbitraire (utiliser `Barrier` / `Event` /
  `Future.result()` pour synchroniser).
- ❌ Nouvelle dépendance Python (stdlib only).
- ❌ `git push` (GF-1).

---

## 10. Pre-flight Round 2 (avant écriture code)

Trader doit en Round 2 :

1. Confirmer HEAD = `4aea1c7` (Phase 5 close) ou plus récent.
2. **Grep #4-bis impératif** sur :
   - `state/persistence.py` `__init__` : vérifier `check_same_thread`
     param actuel + WAL mode + foreign_keys.
   - `_ensure_open` pattern existant (méthode privée utilisée par
     toutes les méthodes publiques).
   - `dashboard/app.py` `_build_lifespan` : localiser `persistence.close()`
     pre-yield à retirer.
   - `tests/dashboard/test_app.py` DA6 : vérifier assertions sur
     lifespan workaround à retirer.
   - SQLite WAL : `PRAGMA journal_mode` dans constructor.
   - `threading.local` + `threading.Lock` API Python 3.11+.
   - `concurrent.futures.ThreadPoolExecutor` API.
3. Répondre aux 10 PT-Q1..10.
4. Estimer effort (M-L 10-15h annoncé).
5. Signaler tout écart.

### Format Round 2 attendu

```
=== Round 2 — Pre-code review brief_persistence_thread_safety_v1_0.md ===

§1 HEAD pré-code : <hash>
§2 Pre-flight grep #4-bis :
   - state/persistence.py __init__ + check_same_thread + WAL : <vérifié>
   - _ensure_open pattern : <vérifié>
   - dashboard/app.py lifespan workaround : <vérifié localisation>
   - tests/dashboard/test_app.py DA6 : <vérifié assertions>
   - threading.local / Lock API : <vérifié>
   - ThreadPoolExecutor : <vérifié>
§3 Réponses PT-Q1..10 : <agree / contre-prop / RFC>
§4 API à modifier : <liste>
§5 Effort estimé : <S/M/L + heures>
§6 Écarts design↔réalité : <0 ou liste>
§7 Verdict : READY / BLOQUÉ / RFC
```

---

## 11. Livrable Round 3

### Code
- `src/trader_bot/state/persistence.py` (REFACTOR).
- `src/trader_bot/dashboard/app.py` (RETRAIT workaround).

### Tests
- `tests/state/test_persistence_threading.py` (NEW ~300-400 lignes, ~15-25 tests).
- `tests/dashboard/test_app.py` (UPDATE DA6 ~10-20 lignes diff).
- Coverage ≥ 100 % `state/persistence.py` maintenu + 100 % `dashboard/app.py`
  maintenu.

### Bridge
Append `bridge/inbox-strategist.md` avec verdict + coverage.

### Commits (4-6 séparés)

```
refactor(state): thread-safety connection-per-thread via threading.local
refactor(dashboard): remove DEC-024 lifespan close+lazy reopen workaround
test(state): cover PT1-PT9 + 15-25 multi-thread tests
test(dashboard): update DA6 lifespan post-refactor
trader: report module 27 persistence thread-safety ACCEPTANCE READY CANDIDATE
```

### Audit follow-up (mandate post-Round 3)

Sweep 4 axes — `docs/audits/audit_persistence_thread_safety.md` :
- Axe 1 : transaction scope per-thread isolé
- Axe 2 : close() semantics edge cases
- Axe 3 : multi-reader + writer no `database is locked`
- Axe 4 : FastAPI lifespan + DI interaction post-retrait

DEC-028 acceptance **uniquement post-audit clean Bucket A=0**.

---

## 12. Effort estimé

**M-L (10-15h)** :
- Refactor `state/persistence.py` thread-local : 3-4h
- Retrait workaround `dashboard/app.py` : 0.5-1h
- Tests multi-thread PT1-PT9 + 15-25 : 4-5h
- Update test_app.py DA6 : 0.5h
- Lint + mypy + handoff + commits : 0.5-1h
- Audit follow-up sweep 4 axes + fixes éventuels : 2-3h

Plan Phase 6+ §2 estime M-L (10-15h). Cohérent.

---

## 13. Note méta — Module 27 = premier module Phase 6+ pré-PILOT

Module 27 livraison + DEC-028 acceptance → GO module 28 OperatingMode
alignment (S 3-5h).

Path critique Phase 6+ :
1. ⏳ Module 27 thread-safety (**ce brief**)
2. Module 28 OperatingMode alignment (S 3-5h)
3. Mini-handoff Phase 6+ close + tag candidat `v1.3.0-phase-6-thread-safe-aligned`
4. Jean-Yves push + tag (terminal local GF-1)
5. 🚀 GO paper trading effectif août-septembre 2026

---

*Brief implémentation module 27 (`state/persistence.py` refactor
thread-safety) v1.0 rédigé par Claude Strategist le 13 mai 2026.
**Premier brief Phase 6+ pré-PILOT.** Discipline non-overlap :
Trader Round 2 pre-code review puis Strategist lock v2.0 si besoin
(ou mini-directives R3-D inline) puis Round 3 implémentation + audit
follow-up obligatoire. Pattern Phase 3b/4/4bis/5 reproduit (45 cycles
bidirectionnels cumulés post-Phase 5 close).*
