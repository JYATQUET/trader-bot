# Audit follow-up — `state/persistence.py` thread-safety (Phase 6+ module 27)

**Date** : 2026-05-14
**Scope** : Refactor connection-per-thread via `threading.local`
(commits `c0e8ad8` + `36694b7` + `edd666d`).
**Mandate** : Brief module 27 §11 + PT-Q9 — pattern Trilogy Bucket A
obligatoire pour refactor structurant low-level concurrency.
**Verdict** : **CLEAN — Bucket A = 0**.

---

## Sweep 4 axes (PT-Q9 brief lock)

### Axe 1 — Transaction scope per-thread isolé

**Question** : un rollback déclenché sur le thread A peut-il polluer
une transaction in-flight sur le thread B ?

**Constat** : chaque thread possède **sa propre** `sqlite3.Connection`
via `threading.local`. Les writes utilisent
`conn.execute("BEGIN..."); ...; with conn:` (implicit transaction) ;
SQLite voit deux connections distinctes au niveau C, donc deux
transactions indépendantes au sens ACID. Un rollback côté A ferme la
transaction A uniquement.

**Test couvrant** :
`TestTransactionIsolation::test_pt5_transaction_scope_per_thread`
— thread A append `event_type="FROBNICATE"` qui déclenche
`sqlite3.IntegrityError` (CHECK constraint event_types), rollback
implicit ; thread B append un événement valide qui commit. Après
`_gather`, `query_events(limit=10)` renvoie **1 row** (`"good"`),
pas de trace de `"bad"`. ✅

**Conclusion Axe 1** : **CLEAN**. Le contrat ACID per-connection
SQLite + WAL + `threadsafety=3` (C-level SERIALIZED) garantit
l'isolation transactionnelle.

---

### Axe 2 — `close()` semantics edge cases

**Question** : `close()` est-il idempotent + thread-safe + résilient
aux races (R3-D1 deque pattern + R3-D2 main-thread schema) ?

**Constat** :

* `_all_connections` est un `collections.deque[sqlite3.Connection]`.
  CPython garantit l'atomicité de `deque.append`, `deque.clear`,
  `list(deque)` sous le GIL → pas besoin de lock hot-path
  (`_ensure_open` est appelé une seule fois par thread).
* `close()` snapshot la deque via `list(self._all_connections)` AVANT
  d'itérer → si une nouvelle connection est appendée par un autre
  thread après le snapshot, elle ne sera pas fermée maintenant mais
  re-collectée à la prochaine `close()` (acceptable ; le contrat PR7
  est l'idempotence, pas la garantie strict-once).
* `suppress(sqlite3.Error)` autour de `conn.close()` absorbe les
  conditions sentinelles (connection déjà fermée par un autre chemin,
  DB lockée transitoirement, etc.) — cohérent avec PR7 DEC-017
  héritage.
* `self._all_connections.clear()` + `del self._local.conn` (si attr
  set) sont des opérations stdlib atomic.

**Tests couvrant** :

* `TestCloseSemantics::test_pt4_close_idempotent_multiple_calls` —
  3 `close()` consécutifs sur store déjà fermé : aucune exception.
* `TestCloseSemantics::test_pt4_close_from_thread_a_other_thread_can_reopen`
  — thread A close, thread B `_ensure_open()` re-ouvre fresh
  connection, query renvoie le row commit avant close.
* `TestCloseSemantics::test_close_sweeps_all_thread_connections` —
  1 main + 4 workers = 5 conn dans la deque, post-close deque empty.
* `TestDecorativeBoundaries::test_close_when_only_main_thread_used`
  + `test_close_then_close_idempotent_empty_deque` — boundary
  paths.

**Cas limite documenté** : un thread B qui pop `_local.conn` puis
SE FAIT INTERROMPRE juste avant `execute()`, pendant que thread A
appelle `close()` qui ferme la conn. Le `conn.execute(...)` de
thread B raise `sqlite3.ProgrammingError` (closed connection) →
catch utilisateur. **Non régression** : ce cas existait déjà
avant le refactor (un `close()` concurrent sur l'ancienne
implementation single-`_conn` produisait la même `ProgrammingError`).

**Conclusion Axe 2** : **CLEAN**. R3-D1 deque pattern + R3-D2
schema-once contract validés sur l'ensemble des edge cases.

---

### Axe 3 — Multi-reader + 1 writer (no `database is locked`)

**Question** : la combinaison `journal_mode=WAL` + `threadsafety=3`
+ default `busy_timeout` absorbe-t-elle la contention sur des
charges de paper trading réalistes (1-5 events/min) ?

**Constat** :

* DEC-017 PR2 active `PRAGMA journal_mode=WAL` sur chaque
  connection (ré-appliqué dans `_ensure_open` post-refactor).
* `sqlite3.threadsafety = 3` (Python 3.12 stdlib) → le module
  sqlite3 lui-même est SERIALIZED au niveau C.
* Le default `busy_timeout` de la stdlib (~5 s) absorbe les
  collisions courtes naturellement.

**Tests couvrant** :

* `TestConcurrentReaderWriter::test_pt2_concurrent_reader_writer` —
  4 readers x 20 queries pendant qu'un writer fait 50 inserts
  serrés ; aucune `OperationalError`.
* `TestSQLiteBusy::test_pt8_sqlite_default_busy_timeout_allows_concurrent_writes`
  — 2 writers x 30 inserts via `Barrier.wait` (release simultané),
  60 events committed final, `errors == []`.

**Cas limite** : sur un environnement très chargé (write storm
> 100/s), un single writer pourrait timeout. Le pattern `busy_
timeout` à 5 s est confortable pour le paper trading actuel ; un
tuning Phase 7+ vers `synchronous=NORMAL` + `busy_timeout=30000`
ferait sens si Jean-Yves observe contention en PILOT.

**Conclusion Axe 3** : **CLEAN** sur le profil paper trading.
Note opérationnelle Phase 7+ documentée.

---

### Axe 4 — FastAPI lifespan + DI interaction post-retrait workaround

**Question** : le retrait du workaround DEC-024
(`persistence.close()` AVANT `yield` dans `_build_lifespan`) ne
ré-introduit-il pas le bug `sqlite3.ProgrammingError` originel ?

**Constat** :

* Avant DEC-028 : `PersistenceStore` cachait une seule `_conn`
  ouverte sur le thread caller. FastAPI TestClient (et uvicorn
  workers) servaient requests depuis un thread portal différent →
  `check_same_thread=True` → `ProgrammingError`. Le workaround
  forçait `close()` avant le premier handler pour que `_ensure_
  open()` ré-ouvre lazily dans le thread serveur (mais cassait
  le multi-thread).
* Post-DEC-028 : `_ensure_open()` retourne la connection
  thread-local du thread courant. Le thread caller a sa propre
  conn (utilisée pour `ensure_schema` + tout appel pre-lifespan).
  Le thread serveur a la sienne. Pas de conflict. Le workaround
  devient inutile **et anti-pattern** car il fermait gratuitement
  une connection valide.

**Tests couvrant** :

* `TestLifespanPostRefactor::test_pt9_lifespan_does_not_close_pre_yield`
  — pre-warm une conn sur le test thread (via `append_event`)
  AVANT d'entrer le TestClient ; le GET `/healthz` succède, et la
  conn pre-warm n'est plus fermée par le lifespan.
* `TestFastAPIIntegration::test_pt7_fastapi_multithread_integration`
  — 12 requests concurrentes sur 6 endpoints différents
  (`/healthz` x2, web pages x4, audit endpoints x6) via
  `ThreadPoolExecutor(max_workers=6)` → tous **200 OK**.
* `tests/dashboard/test_app.py` : 28 tests existants restent verts
  (incluant DA6 lifespan startup+shutdown logs).

**Conclusion Axe 4** : **CLEAN**. Le workaround DEC-024 était
strictement compensatoire de IDEA-028 ; sa suppression est
non-régressive post-refactor.

---

## Synthèse buckets

| Bucket | Définition | Constat |
|---|---|---|
| **A** | Bug fonctionnel ou régression structurelle | **0** |
| **B** | Écart design ↔ code (non bloquant) | **0** |
| **C** | Documentation manquante | **0** (docstring `__init__` + `_ensure_open` + `close` MAJ R3-D1 + R3-D2) |
| **D** | Plateau couverture acceptable | **0** (100 % maintenu, 16ème confirmation) |

**Verdict global** : **CLEAN ✅ — Bucket A = 0**. DEC-028
acceptance gated peut être émis post-validation Strategist.

---

## Métriques

* **state/persistence.py** : 311 stmts, 58 branches, 0 miss → **100 %**.
* **dashboard/app.py** : 69 stmts (post-retrait), 4 branches, 0 miss
  → **100 %**.
* **Suite globale** : 1211 → **1230 PASS** / 2 SKIP / 0 FAIL (+19
  tests, 0 régression).
* **Lint** : `ruff check` All checks passed.
* **Types** : `mypy` Success no issues found in 7 source files.
* **Effort réel** : ~5h (anticipation lower bound M-L 8-12h —
  ~40 % plus rapide grâce API préservée + pattern factories rodés
  + sqlite3.threadsafety=3 + WAL déjà actif).

---

*Audit follow-up `state/persistence.py` thread-safety rédigé par
Claude Trader le 2026-05-14. Pattern Trilogy Bucket A sweep 4 axes
appliqué. DEC-028 acceptance candidate prêt. 2ème cycle bidirectionnel
#4-bis Phase 6+ (47ème cumulé).*
