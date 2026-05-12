# Brief implémentation — `scheduler/jobs.py` (v1.0)

**Module** : 17 — apscheduler façade + jobs orchestration (Phase 4)
**Phase** : 4 — IBKR paper trader + pipeline live (quatrième module Phase 4)
**Source spec** : `docs/phase_4_plan.md` §3 + CLAUDE.md stack (`apscheduler`)
**Tests cibles** : `tests/scheduler/test_jobs.py`
**Coverage cible** : ≥ 95 % (pattern Phase 4 façade I/O — DEC-016/017/018 confirment)
**Dépendances code** :
- `apscheduler>=3.10` (**NOUVELLE dep** — première occurrence Phase 4)
- `utils/logging.py` (DEC-006) — `logger`
- `state/persistence.py` (DEC-017) — `PersistenceStore` (pour `record_kill_trigger` si job crash)
- Pas de dépendance directe `broker/*` ni `strategy/*` (le scheduler appelle des callbacks fournis par le caller module 19)

**Pas de dépendance sur** : `pipeline/*` (module 19 viendra ensuite — sera le caller du scheduler).
**Auteurs spec** : Claude Strategist + Jean-Yves
**Date Round 1** : 2026-05-12 (post-DEC-018 module 16)
**HEAD agent attendu** : `<commit ce brief>` ou plus récent

---

## 1. Objectif

Implémenter la **façade apscheduler** Phase 4 : encapsuler le triggering
temporel des jobs Phase 4 (weekly signal eval vendredi clôture US,
daily exec matin US open) derrière une API simple et testable. Le module
17 NE contient PAS de business logic — il enregistre des callbacks
fournis par module 19 (`pipeline/live.py` à venir) et gère le lifecycle
scheduler.

**Contrats fondamentaux** :

1. **Façade thin apscheduler** : encapsule `BackgroundScheduler` sync,
   pas d'exposition directe d'apscheduler côté caller.
2. **Callbacks injectés** : module 19 fournit `weekly_callback` +
   `daily_callback` au moment du `Scheduler.__init__`. Module 17 les
   triggers sur cron schedule, ne les écrit pas lui-même.
3. **Mode safety GF-2 héritage** : refus dur à l'instantiation si
   `operating_mode != "PAPER_TRADING"`.
4. **Audit jobs** : chaque trigger / fail / success → log structured
   loguru via `logger.bind()` cohérent DEC-006 + écriture optionnelle
   dans `events_ledger` via `PersistenceStore` (callback `on_job_event`
   exposé par le caller pour découplage).
5. **Timezone-aware** : tous les cron schedules en `Europe/Brussels`
   (timezone Jean-Yves local), avec conversion implicite vers US/Eastern
   pour les bornes marché documentées en docstring.
6. **Robustesse** : si un callback raise, le scheduler **continue à
   tourner** (le job suivant doit pouvoir trigger). Le crash est loggé +
   propagé au caller via callback `on_job_event(error)`.
7. **Pas de persistence des jobs apscheduler** : `MemoryJobStore` (in-memory).
   Au redémarrage du process, le scheduler re-enregistre les jobs.
   Cohérent ST-Q9 (pas de tests concurrency v1.0) + simplicité v1.0.
8. **Lifecycle explicite** : `start()` / `shutdown()` + context manager.

---

## 2. Décisions verrouillées (rappel design Phase 4)

| ID | Décision | Source |
|---|---|---|
| **PH4-D1** | Stack `apscheduler>=3.10` (BackgroundScheduler sync) | CLAUDE.md stack |
| **PH4-D2** | Mode `PAPER_TRADING` héritage GF-2 | Lock v1.1 module 15/18 |
| **PH4-D5** | Loguru `logger.bind()` structured extras | DEC-006/016/017 |
| **PH4-D6** | Timeout réseau + retry policy (héritage broker) | CLAUDE.md conventions |
| **PH4-D12** | Timezone Europe/Brussels pour cron (US/Eastern documenté en commentaire) | PH4-Q6 plan |
| **PH4-D13** | MemoryJobStore (in-memory, pas de persistence apscheduler v1.0) | Cohérent ST-Q9 module 18 |

---

## 3. API publique

### 3.1 `scheduler/__init__.py`

```python
"""Scheduler layer — Phase 4 module 17.

Façade apscheduler pour orchestrer le triggering temporel des jobs
Phase 4 (weekly signal eval + daily exec + freshness checks).
"""

from trader_bot.scheduler.jobs import (
    JobScheduler,
    JobSchedulerConfig,
    JobEvent,
    JobEventKind,
    SchedulerError,
)

__all__ = [
    "JobScheduler",
    "JobSchedulerConfig",
    "JobEvent",
    "JobEventKind",
    "SchedulerError",
]
```

### 3.2 `scheduler/jobs.py`

```python
JobEventKind = Literal[
    "TRIGGERED",      # Job started by scheduler
    "COMPLETED",      # Job callback returned successfully
    "FAILED",         # Job callback raised exception
    "MISSED",         # Job missed its trigger window (e.g. previous run took too long)
]


class SchedulerError(RuntimeError):
    """Raised on definitive scheduler failures (already-running,
    apscheduler crash on start, etc.)."""


@dataclass(frozen=True, slots=True)
class JobSchedulerConfig:
    """Cron schedules + timezone config for the Phase 4 scheduler."""

    timezone: str = "Europe/Brussels"

    # Weekly job : Friday 22h00 Brussels = US market close ~16h00 EST/EDT.
    # Triggered after weekly bar close to evaluate "belle au bois dormant"
    # signals frozen at Friday close.
    weekly_cron_day_of_week: str = "fri"
    weekly_cron_hour: int = 22
    weekly_cron_minute: int = 0

    # Daily exec job : trading days 15h30 Brussels = US market open 9h30 EST/EDT.
    # Place orders, monitor fills, evaluate trailing.
    daily_cron_day_of_week: str = "mon-fri"
    daily_cron_hour: int = 15
    daily_cron_minute: int = 30

    # Job timeout : kill the job if its callback runs longer than this.
    job_max_runtime_s: float = 600.0  # 10 min hard cap


@dataclass(frozen=True, slots=True)
class JobEvent:
    """One scheduler event (trigger / completion / failure / miss)."""

    timestamp: datetime
    job_name: Literal["WEEKLY_SIGNAL_EVAL", "DAILY_EXEC"]
    kind: JobEventKind
    duration_s: float | None        # None for TRIGGERED, set for COMPLETED/FAILED
    error_msg: str | None           # set on FAILED only


class JobScheduler:
    """apscheduler façade — registers + triggers Phase 4 jobs.

    Per brief §3.2 + GF-2 héritage modules 15/18.

    Mode safety: refuses instantiation if operating_mode != PAPER_TRADING.

    Lifecycle:
        sched = JobScheduler(
            config=JobSchedulerConfig(),
            operating_mode="PAPER_TRADING",
            weekly_callback=pipeline.run_weekly_signal_eval,
            daily_callback=pipeline.run_daily_cycle,
            on_job_event=pipeline.record_scheduler_event,
        )
        sched.start()         # spawns BackgroundScheduler thread
        # ... bot runs ...
        sched.shutdown()      # blocking, waits for in-flight jobs

    Or context manager:
        with sched:
            time.sleep(...)   # caller blocks on its own loop
    """

    def __init__(
        self,
        config: JobSchedulerConfig,
        operating_mode: Literal["PAPER_TRADING", "BACKTEST"],
        *,
        weekly_callback: Callable[[], None],
        daily_callback: Callable[[], None],
        on_job_event: Callable[[JobEvent], None] | None = None,
        scheduler_factory: Callable[[], Any] | None = None,
    ) -> None:
        """Build a scheduler.

        Args:
            config: Cron schedules + timezone.
            operating_mode: GF-2 — must be "PAPER_TRADING" (or "BACKTEST"
                for unit tests, but start() refuses BACKTEST).
            weekly_callback: Called Friday 22h Brussels. Should not raise
                (catch internally — if it raises, scheduler still tries
                the next trigger).
            daily_callback: Called mon-fri 15h30 Brussels.
            on_job_event: Optional callback for each scheduler event.
                Caller (module 19) uses this to record events in
                PersistenceStore.events_ledger.
            scheduler_factory: Optional injection for tests (defaults to
                ``BackgroundScheduler``).
        """

    # ---- Lifecycle ----
    def start(self) -> None:
        """Start the BackgroundScheduler. Refuses if operating_mode !=
        PAPER_TRADING (defensive double-check)."""

    def shutdown(self, *, wait: bool = True) -> None:
        """Stop the scheduler. If wait=True (default), blocks until
        in-flight jobs finish."""

    def is_running(self) -> bool: ...

    def __enter__(self) -> JobScheduler: ...
    def __exit__(self, *exc) -> None: ...

    # ---- Manual triggering (for tests + ad-hoc operator use) ----
    def trigger_weekly_now(self) -> None:
        """Manually trigger the weekly callback NOW (out-of-cron).

        Useful for tests and operator-driven backfills. Logs JobEvent
        with kind="TRIGGERED" then "COMPLETED" or "FAILED"."""

    def trigger_daily_now(self) -> None:
        """Manually trigger the daily callback NOW."""

    # ---- Introspection ----
    def get_next_run_time(
        self, job_name: Literal["WEEKLY_SIGNAL_EVAL", "DAILY_EXEC"],
    ) -> datetime | None:
        """Return the next scheduled run timestamp (UTC) for the named
        job, or None if scheduler not started."""
```

### 3.3 Helpers privés

```python
def _wrap_callback(
    callback: Callable[[], None],
    job_name: Literal["WEEKLY_SIGNAL_EVAL", "DAILY_EXEC"],
    on_event: Callable[[JobEvent], None] | None,
) -> Callable[[], None]:
    """Wrap a user callback with timing + JobEvent emission + exception
    swallowing (logs + emits FAILED event, does NOT propagate to
    apscheduler — keeps scheduler alive)."""

def _default_scheduler_factory() -> Any:  # pragma: no cover — production only
    from apscheduler.schedulers.background import BackgroundScheduler
    return BackgroundScheduler()
```

---

## 4. Localisation fichiers

### 4.1 Fichiers créés

```
src/trader_bot/scheduler/__init__.py            (NEW, ~25 lignes re-exports)
src/trader_bot/scheduler/jobs.py                (NEW, ~300-400 lignes)
configs/scheduler.yaml                          (NEW, ~25 lignes — cron + timezone)
tests/scheduler/__init__.py                     (NEW, 0 lignes)
tests/scheduler/_factories.py                   (NEW, ~50-80 lignes — MockScheduler)
tests/scheduler/test_jobs.py                    (NEW, ~250-350 lignes, ~20-25 tests)
```

### 4.2 Fichiers modifiés

```
pyproject.toml                                  (+1 dep apscheduler>=3.10)
```

### 4.3 `configs/scheduler.yaml` (template)

```yaml
# Phase 4 scheduler config.
# Module 17 scheduler/jobs.py reads this.

timezone: "Europe/Brussels"

weekly_signal_eval:
  day_of_week: "fri"
  hour: 22
  minute: 0
  # = vendredi 22h00 Brussels = ~16h00 EST/EDT (US market close)
  # Évalue "belle au bois dormant" signals (CLAUDE.md décision 6).

daily_exec:
  day_of_week: "mon-fri"
  hour: 15
  minute: 30
  # = mon-fri 15h30 Brussels = 9h30 EST/EDT (US market open)
  # Place orders, monitor fills, evaluate trailing.

job_max_runtime_s: 600.0  # 10 min hard cap per job
```

---

## 5. Open questions Round 1 (SCH-Q1..10)

### SCH-Q1 — apscheduler version

**Question** : `apscheduler>=3.10` ou pin une minor exacte ?

**Reco Strategist** : **`>=3.10`** (cohérent pattern ib_insync, jinja2,
plotly, weasyprint déjà déclarés). apscheduler 3.x est stable depuis
des années. Si 4.x sort avec breaking changes, on bump explicitement.

### SCH-Q2 — BackgroundScheduler vs AsyncIOScheduler

**Question** : sync vs async ?

**Reco Strategist** : **`BackgroundScheduler` (sync)**. Cohérent IB-Q3
DEC-016 sync choice. Plus simple à tester (pas d'event loop dans les
tests), plus simple à orchestrer dans `pipeline/live.py` (module 19
séquentiel par cycle).

### SCH-Q3 — Timezone

**Question** : Europe/Brussels (local Jean-Yves) ou US/Eastern (marché) ?

**Reco Strategist** : **Europe/Brussels**. Jean-Yves opère depuis la
Belgique, et la fenêtre 22h locale = clôture US est lisible directement
sans conversion mentale. Docstring commente la correspondance US/Eastern
pour la traçabilité marché.

### SCH-Q4 — Persistence des jobs apscheduler

**Question** : `MemoryJobStore` (in-memory) ou `SQLAlchemyJobStore`
(persistent) ?

**Reco Strategist** : **`MemoryJobStore`** v1.0. Au redémarrage du
process, le scheduler re-enregistre les jobs (mêmes cron schedules).
Pas de "missed runs" à rejouer historiquement — si on redémarre lundi
matin après crash dimanche, on ne rejoue PAS le vendredi missed (state
recovery vit dans `state/persistence.py` côté trades).
`SQLAlchemyJobStore` ajouterait `sqlalchemy` dep externe — pas pour v1.0.

### SCH-Q5 — Comportement si callback raise

**Question** : propager à apscheduler (qui logge et continue) ou
catcher + log + emit JobEvent(FAILED) ?

**Reco Strategist** : **catcher + log + emit FAILED event**. Le wrapper
`_wrap_callback` catche `Exception` (pas `BaseException` — laissons
KeyboardInterrupt / SystemExit remonter), log via `logger.bind(event=
"job_failed", error=str(err)).error(...)`, émet `JobEvent(kind="FAILED",
error_msg=...)`. **Le scheduler continue à tourner** — c'est crucial pour
ne pas perdre les jobs suivants.

### SCH-Q6 — Job timeout / kill long-running jobs

**Question** : si callback prend >10 min, kill ?

**Reco Strategist** : **WARN log + JobEvent(kind="MISSED")** si
détectée par apscheduler `coalesce=True` + `max_instances=1`. Pas de
kill forcé v1.0 (compliquerait massivement — multi-threading
interrupt). Si en pratique un cycle dépasse 10 min, Jean-Yves ré-évalue.
`job_max_runtime_s=600` reste documentaire v1.0 (pas appliqué hard).

### SCH-Q7 — Trigger manuel pour tests + ad-hoc

**Question** : exposer `trigger_weekly_now()` et `trigger_daily_now()` ?

**Reco Strategist** : **OUI**. Indispensable pour :
- Tests unitaires (déclencher le callback sans attendre vendredi 22h).
- Ad-hoc backfill (Jean-Yves veut relancer un cycle manquant).
- Smoke-tests live.

Ces méthodes appellent directement le wrapper (sans passer par
apscheduler), émettent JobEvent normaux.

### SCH-Q8 — Concurrent triggers (weekly + daily simultanés)

**Question** : si weekly et daily tombent ensemble (rare mais possible
si on bouge timezone), parallèle ou séquentiel ?

**Reco Strategist** : **séquentiel via `max_instances=1` global**
sur le scheduler. Vendredi 22h Brussels = pas de chevauchement avec
mon-fri 15h30 normalement. Si un jour on ajoute des jobs additionnels
(Phase 5), on revisite.

### SCH-Q9 — Tests mocking apscheduler

**Question** : tests utilisent vraiment `BackgroundScheduler` ou mock ?

**Reco Strategist** : **Mock via `scheduler_factory` injection**.
Tests construisent `MockScheduler` (Protocol stub) qui implémente le
sous-ensemble apscheduler consommé (`add_job`, `start`, `shutdown`,
`running` property, `get_job` for next_run_time). **Pas de
BackgroundScheduler réel dans les tests** — trop fragile, démarrage
de threads peut hanger CI. `trigger_weekly_now()` / `trigger_daily_now()`
manual paths testés sans démarrer le scheduler du tout.

### SCH-Q10 — events_ledger wiring

**Question** : module 17 écrit directement dans `events_ledger` ou
délègue au caller ?

**Reco Strategist** : **délègue au caller** via `on_job_event` callback
optionnel. Cohérent contrat « façade thin sans business logic ».
Module 19 (pipeline/live.py) fournira un wrapper qui appelle
`PersistenceStore.append_event(EventRecord(event_type="RUN_STARTED" |
"RUN_COMPLETED" | "RUN_FAILED", ...))`.

---

## 6. Cas extrêmes (SC1-SC7) → mapping tests

| ID | Cas | Test attendu |
|---|---|---|
| **SC1** | `JobScheduler(operating_mode="LIVE")` | `test_sc1_refuses_live_mode_at_init` |
| **SC2** | `start()` quand `operating_mode="BACKTEST"` | `test_sc2_start_refuses_backtest_mode` |
| **SC3** | `start()` double appel | `test_sc3_start_idempotent_or_raises` |
| **SC4** | `weekly_callback` raise une exception | `test_sc4_callback_raise_logs_and_emits_failed_event` |
| **SC5** | `trigger_weekly_now()` sans scheduler started | `test_sc5_manual_trigger_works_without_start` |
| **SC6** | `JobEvent` emission ordering (TRIGGERED then COMPLETED) | `test_sc6_event_sequence_triggered_then_completed` |
| **SC7** | `shutdown()` avec jobs en cours | `test_sc7_shutdown_waits_for_inflight_jobs` |

---

## 7. Tests attendus

### 7.1 Fichiers

```
tests/scheduler/_factories.py        (~50-80 lignes — MockScheduler stub apscheduler)
tests/scheduler/test_jobs.py         (~250-350 lignes, ~20-25 tests)
```

### 7.2 Catégories tests

- **TestJobSchedulerConfig** (3 tests) : defaults, from_yaml, validation.
- **TestJobSchedulerInit** (3-4 tests) : SC1 + SC2 + custom factory injection.
- **TestLifecycle** (4-5 tests) : start success, SC2 start refuses BACKTEST,
  SC3 start idempotent, shutdown wait/nowait.
- **TestCallbackWrapping** (4-5 tests) : SC4 callback raise → FAILED event +
  scheduler still running, SC6 event sequence ordering, on_event optional,
  on_event raised → swallowed.
- **TestManualTrigger** (3 tests) : SC5 trigger_weekly_now without start,
  trigger_daily_now, both emit JobEvents.
- **TestIntrospection** (2 tests) : get_next_run_time when running,
  when not started returns None.

### 7.3 Coverage cible

≥ 95 % combiné `scheduler/*` (pattern Phase 4 façade I/O confirmé).
Plateau Bucket D acceptable sur `_default_scheduler_factory` (`# pragma:
no cover — production only` cohérent module 15 `_default_ib_factory`).

---

## 8. Conventions Phase 4 (héritage)

- **#1 symbolique** : `tests/scheduler/_factories.py` MockScheduler stub.
- **#2 anti-monotonicité** : 4 `JobEventKind` exercés ; weekly + daily
  callbacks ; success + failure paths.
- **#3 types exhaustifs** : `JobEventKind` Literal 4, `OperatingMode`
  Literal 2, frozen+slots dataclasses.
- **#4-bis cohérence brief↔code** :
  - GREP impératif Round 2 : `apscheduler` PyPI version + signatures
    `BackgroundScheduler.add_job`, `start`, `shutdown`, `running` property,
    `get_job`, `CronTrigger`.
- **#6 coverage report par fichier au handoff** : 2 fichiers livrés +
  2 coverage % rapportés.
- **GF-2 héritage** : refus dur init si `operating_mode != PAPER_TRADING/
  BACKTEST` + `start()` refuse BACKTEST défensif. Tests SC1 + SC2.
- **GF-7 + GF-8** : architecture + git status clean.

---

## 9. Interdits stricts

- ❌ Modifier `src/trader_bot/strategy/*` / `backtest/*` / `reporting/*` /
  `data/*` / `utils/*` / `broker/*` / `state/*` (tous verrouillés
  DEC-001 → DEC-018).
- ❌ Modifier `configs/strategy_*.yaml` / `configs/broker_ib_paper.yaml` /
  `configs/state_persistence.yaml`.
- ❌ Business logic dans le scheduler (réservé module 19 callbacks).
- ❌ Connexion réelle apscheduler thread dans tests (MockScheduler).
- ❌ Stocker des credentials.
- ❌ Inventer fixtures hors factories existantes + nouvelle MockScheduler.
- ❌ `git push` sans validation Jean-Yves (GF-1).

---

## 10. Pre-flight Round 2 (avant écriture code)

Trader doit en Round 2 :

1. Confirmer HEAD = `<commit ce brief>`.
2. **Grep #4-bis impératif** sur :
   - `apscheduler` version PyPI latest stable + py.typed marker.
   - Signatures `BackgroundScheduler.__init__`, `add_job`,
     `start(paused=False)`, `shutdown(wait=True)`, `running` property,
     `get_job(job_id)` — readable depuis `apscheduler/schedulers/base.py`
     ou docs officielles.
   - `CronTrigger` constructor signature (day_of_week, hour, minute,
     timezone).
   - apscheduler `JobEvent` natif vs notre `JobEvent` — éviter collision
     namespace.
   - `state/persistence.py:EventRecord` signature (DEC-017) cohérente
     avec ce que le caller module 19 transmettra à `on_job_event`.
3. Répondre aux 10 SCH-Q1..10 avec accept / contre-proposition / RFC.
4. Estimer effort (S/M/L + heures).
5. Signaler tout écart design v1.0 ↔ réalité.

### Format Round 2 attendu

```
=== Round 2 — Pre-code review brief_scheduler_jobs_v1_0.md ===

§1 HEAD pré-code : <hash>
§2 Pre-flight grep #4-bis :
   - apscheduler version PyPI : <X.Y.Z>
   - BackgroundScheduler signatures : <vérifié>
   - CronTrigger signature : <vérifié>
   - apscheduler.JobEvent collision check : <vérifié pas de collision OU rename ours>
   - EventRecord cohérence DEC-017 : <vérifié>
§3 Réponses SCH-Q1..10 : <agree / contre-prop / RFC>
§4 API à étendre : <liste>
§5 Effort estimé : <S/M/L + heures>
§6 Écarts design↔réalité : <0 ou liste>
§7 Verdict : READY / BLOQUÉ / RFC
```

---

## 11. Livrable Round 3

### Code

- `src/trader_bot/scheduler/__init__.py` (~25 lignes).
- `src/trader_bot/scheduler/jobs.py` (~300-400 lignes).
- `configs/scheduler.yaml` (~25 lignes).

### Tests

- `tests/scheduler/__init__.py` (0 lignes).
- `tests/scheduler/_factories.py` (~50-80 lignes — MockScheduler).
- `tests/scheduler/test_jobs.py` (~250-350 lignes, ~20-25 tests).
- Coverage ≥ 95 % (pattern Phase 4 confirmé DEC-016/017/018).

### `pyproject.toml`

- Ajouter `apscheduler>=3.10` dans `[project.dependencies]`.

### Bridge

Append `bridge/inbox-strategist.md` avec verdict + coverage par fichier.

### Commits (4-5 séparés)

```
build(scheduler): add apscheduler>=3.10 dep
config: add scheduler.yaml template
feat(scheduler): add JobSchedulerConfig + JobEvent + dataclasses
feat(scheduler): implement JobScheduler (start/shutdown/manual triggers/wrapping)
test(scheduler): cover SC1-SC7 + 20-25 tests + MockScheduler factory
trader: report module 17 scheduler/jobs ACCEPTANCE READY
```

---

## 12. Effort estimé

**S-M (small-medium, 5-8h)** :
- Dataclasses + Config + SchedulerError : 0.5-1h
- JobScheduler implementation (lifecycle + wrapping + manual triggers
  + introspection) : 2-3h
- MockScheduler factory : 1h
- Tests SC1-SC7 + 20-25 tests : 2-3h
- YAML config + pyproject.toml + ruff/typecheck : 0.5h

Cohérent module 15 (~5h) + module 18 (~3.5h) + module 16 (~3.5h) —
pattern Phase 4 rodé.

---

## 13. Note méta — module 17 = quatrième module Phase 4

Module 17 livraison + DEC-019 acceptance → GO module 19 (`pipeline/
live.py`) brief Round 1 — **orchestrateur final + audit follow-up
obligatoire** (pattern Trilogy Bucket A runner DEC-007 → 012).

Path critique Phase 4 restant :

1. ✅ Module 15 broker/ib_paper.py (DEC-016)
2. ✅ Module 18 state/persistence.py (DEC-017)
3. ✅ Module 16 broker/orders.py (DEC-018)
4. ⏳ Module 17 scheduler/jobs.py (**ce brief**)
5. Module 19 pipeline/live.py (orchestrateur final + audit follow-up)
6. Module 20 reporting/daily_summary.py (optionnel)
7. Mini-handoff Phase 4 close + tag `v1.1.0-phase-4-paper-trader`
   (cible juillet 2026)
8. GO Phase 5 (dashboard FastAPI + kill switches + alertes)

---

*Brief implémentation module 17 (`scheduler/jobs.py`) v1.0 rédigé par
Claude Strategist le 12 mai 2026. **Quatrième brief implémentation
Phase 4.** Discipline non-overlap : Trader Round 2 pre-code review
puis Strategist lock v1.1 si besoin puis Round 3 implémentation. Pattern
Phase 3b modules 12-14 + Phase 4 modules 15/18/16 reproduit (6 cycles
successifs).*
