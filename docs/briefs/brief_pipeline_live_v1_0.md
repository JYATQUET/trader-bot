# Brief implémentation — `pipeline/live.py` (v1.0)

**Module** : 19 — Orchestrateur live Phase 4 (cinquième et **dernier** module core Phase 4)
**Phase** : 4 — IBKR paper trader + pipeline live
**Source spec** : `docs/phase_4_plan.md` §3 + §6 + modules 15+16+17+18 contrats
**Tests cibles** : `tests/pipeline/test_live.py` + `tests/pipeline/test_live_integration.py`
**Coverage cible** : ≥ **90 %** (pattern orchestrateur Phase 3b runner.py DEC-007/012, **PAS 95 %** — modules orchestrateurs ont des branches d'intégration difficile à mocker exhaustivement, et **audit follow-up obligatoire post-livraison** comme runner.py trilogy Bucket A)
**Dépendances code** :
- `broker/ib_paper.py` (DEC-016) — `IBPaperClient`, `IBPlacementResult`, `IBPositionSnapshot`, `IBAccountSummary`, `OrderStatus`
- `broker/orders.py` (DEC-018) — `build_ib_bracket`, `IBBracketRequest`, `OrderBuildError`, `OrderLeg`
- `state/persistence.py` (DEC-017) — `PersistenceStore`, `RunRecord`, `TradeStateSnapshot`, `OrderLedgerEntry`, `EventRecord`, `KillSwitchTrigger`
- `scheduler/jobs.py` (DEC-019) — `JobScheduler`, `JobSchedulerConfig`, `JobEvent`, `JobEventKind`
- `backtest/runner.py` (DEC-012) — `run_backtest` réutilisable pour la logique stratégie SHL-US v1.1
- `data/calendars.py` (Phase 1) — `load_macro_calendar`, `check_macro_freshness`, `MacroFreshnessReport` (single source of truth — CLAUDE.md)
- `data/providers.py` (Phase 1) — `YFinanceProvider`
- `data/earnings.py` (Phase 1) — `fetch_earnings_calendar` (FAIL-CLOSED Q3)
- `data/universe.py` (Phase 1) — `Universe`, `load_universe_yaml`
- `strategy/*` (Phase 3a verrouillé) — filters/score/pivot/levels/state_machine/exits/order_engine/portfolio (consommés via `backtest.runner`)
- `utils/logging.py` (DEC-006) — `logger`

**Pas de dépendance sur** : `reporting/daily_summary.py` (module 20 optionnel — viendra après Phase 4 close ou Phase 5).

**Auteurs spec** : Claude Strategist + Jean-Yves
**Date Round 1** : 2026-05-12 (post-DEC-019 module 17)
**HEAD agent attendu** : `<commit ce brief>` ou plus récent

---

## ⚠️ Avertissement majeur — Module orchestrateur Phase 4

**Module 19 est le module le plus critique de Phase 4** :
- C'est l'**intégration finale** des 4 modules précédents (15+16+17+18) + Phase 3b (data + strategy + backtest).
- **Pattern modules orchestrateurs** acquis Phase 3b (runner.py DEC-007 → DEC-012, Trilogy Bucket A) :
  - Coverage cible **≥ 90 %** (pas ≥ 95 %) — modules à branches d'intégration acceptent plateau Bucket D plus large.
  - **Audit follow-up obligatoire post-livraison Round 3** — même après acceptance, sweep dédié pour catcher les Bucket A latents (3 bugs production fixés sur runner.py grâce à cette méthodologie).
- Le module 19 wire l'IBKR paper trading **réel** (même paper, le bot peut placer des ordres qui consomment du budget paper et affecter la confiance Jean-Yves au moment de basculer en PILOT). Vigilance maximale.

---

## 1. Objectif

Implémenter l'**orchestrateur pipeline live** Phase 4 : la fonction
`run_daily_cycle()` (matin US open) + `run_weekly_signal_eval()`
(vendredi US close) qui consomment tous les modules Phase 4 +
Phase 3b en mode PAPER_TRADING uniquement.

**Contrats fondamentaux** :

1. **Single source of truth pour `MacroFreshnessReport`** (CLAUDE.md
   invariant architectural) : produit une seule fois en haut du cycle
   (`run_daily_cycle` / `run_weekly_signal_eval`), puis injecté en
   aval vers `FILTER D6` (via `backtest.runner.run_backtest` qui
   accepte un report en kwarg) ET `safety/kill_switches` (Phase 5 —
   pas wired Phase 4 mais contrat préparé).
2. **Mode `PAPER_TRADING` uniquement** : refus dur à l'init si
   `mode != "PAPER_TRADING"` (héritage GF-2 modules 15/17/18). En
   BACKTEST mode, le pipeline live ne doit même pas être instancié —
   c'est `backtest/runner.py` qui prend le relais.
3. **Idempotency end-to-end** :
   - `client_order_id = "{trade_id}-{leg_kind}"` (DEC-016/018) → un
     ordre re-placé est rejeté par IB (DuplicateOrderId).
   - `orders_ledger.client_order_id` UNIQUE (DEC-017) → audit
     idempotent côté SQLite.
   - Tous les events `events_ledger` sont APPEND-ONLY → reprise
     post-crash sans perte d'audit.
4. **State recovery au démarrage** :
   - Au boot du process : `persistence.get_active_trades()` +
     `persistence.get_pending_orders()` + `ib_client.get_positions()`
     + `ib_client.get_open_orders()` → reconciliation.
   - Si divergence détectée (e.g. trade marqué OPEN_FREE dans SQLite
     mais position absente IB), log WARN + créer un event
     `BACKEND_DISCONNECT` ou `BACKEND_RECONNECT`.
5. **Earnings FAIL-CLOSED** (CLAUDE.md Q3) : si fetch earnings
   échoue sur un ticker → pas de signal sur ce ticker ce cycle (le
   `runner.run_backtest` propage déjà ce contrat).
6. **EUR/USD no fallback** (CLAUDE.md Q4) : si fetch FX échoue → pas
   de trade ce cycle. Log ERROR + skip placement.
7. **Macro must_block_in_pilot mais BACKTEST/PAPER = WARN seulement**
   (CLAUDE.md macro_calendar table) : Phase 4 mode PAPER → log WARN
   + HIGH alert (Phase 5 routage), pas de kill switch déclenché.
   Module 19 expose `MacroFreshnessReport.must_block_in_pilot` au
   callable pour décision aval (mais Phase 4 n'applique pas).
8. **Wiring scheduler** : `JobScheduler` (DEC-019) registers
   `run_weekly_signal_eval` (vendredi 22h Brussels) + `run_daily_cycle`
   (mon-fri 15h30 Brussels) avec `on_job_event` callback qui appelle
   `_record_scheduler_event` (mapping JobEvent → EventRecord cohérent
   DEC-019 §6.2).
9. **No business logic copy-paste** : la stratégie SHL-US v1.1 vit
   dans `backtest/runner.py + strategy/*` (verrouillé Phase 3a). Le
   pipeline live est un **adapter** entre IBKR (broker) + state
   (SQLite) + cron (scheduler) + stratégie (backtest engine réutilisé
   en mode "1 jour à la fois").
10. **Audit follow-up obligatoire post-Round 3** : avant DEC-020
    acceptance, Strategist commande un audit follow-up dédié (cohérent
    pattern runner.py DEC-007 → DEC-012) avec sweep Bucket A explicite
    sur :
    - State reconcile divergence handling.
    - OrderBuildError → CancellationReason mapping côté caller (lock
      Round 2 module 16 ORD-Q10 §6).
    - Kill switch routing (préparation Phase 5).
    - Scheduler callback failures impact pipeline state.

---

## 2. Décisions verrouillées (rappel design Phase 4)

| ID | Décision | Source |
|---|---|---|
| **PH4-D1** | Stack `ib_insync` + `apscheduler` + sqlite3 stdlib | CLAUDE.md + DEC-016/017/019 |
| **PH4-D2** | Mode `PAPER_TRADING` uniquement refus dur (GF-2 héritage) | DEC-016/017/019 |
| **PH4-D3** | Audit append-only events_ledger | DEC-017 |
| **PH4-D4** | Idempotency client_order_id UNIQUE NOT NULL | DEC-017 |
| **PH4-D7** | Adjusted → raw prices conversion module 16 | DEC-018 |
| **PH4-D8** | Bracket OCA Cancel With Block (mode 1) | DEC-018 |
| **PH4-D14** | Single source of truth `MacroFreshnessReport` injecté top-level | CLAUDE.md invariant architectural |
| **PH4-D15** | State recovery au boot via reconcile IB + SQLite | Plan Phase 4 §6 |
| **PH4-D16** | Audit follow-up obligatoire post-Round 3 (pattern Trilogy Bucket A) | DEC-007 → 012 héritage |

---

## 3. API publique

### 3.1 `pipeline/__init__.py`

```python
"""Pipeline live layer — Phase 4 module 19.

Orchestrateur final qui wire broker (15+16) + state (18) + scheduler (17)
+ strategy (Phase 3a/3b) en mode PAPER_TRADING uniquement.
"""

from trader_bot.pipeline.live import (
    LivePipeline,
    LivePipelineConfig,
    LivePipelineError,
    CycleResult,
    ReconcileReport,
)

__all__ = [
    "LivePipeline",
    "LivePipelineConfig",
    "LivePipelineError",
    "CycleResult",
    "ReconcileReport",
]
```

### 3.2 `pipeline/live.py`

```python
class LivePipelineError(RuntimeError):
    """Raised on definitive pipeline failures (missing macro calendar
    in production, IB connection lost beyond retry, etc.)."""


@dataclass(frozen=True, slots=True)
class LivePipelineConfig:
    """Live pipeline orchestration config."""

    # Paths
    strategy_config_path: Path
    universe_yaml_path: Path
    macro_calendar_path: Path
    db_path: Path                    # SQLite state.db (DEC-017 ST-Q1)

    # Capital / portfolio (paper account starting capital)
    initial_capital_eur: float = 10000.0

    # Tickers — override default universe (None = full SP500 + Nasdaq 100)
    universe_override: tuple[str, ...] | None = None

    # Risk management
    max_concurrent_trades: int = 10  # cohérent portfolio_engine Phase 3a
    max_daily_orders: int = 50       # safety cap, paper trading

    # Reconcile
    reconcile_strict: bool = True    # False = WARN only, True = raise on divergence

    # Earnings + FX
    earnings_fail_closed: bool = True  # CLAUDE.md Q3 immuable
    fx_no_fallback: bool = True        # CLAUDE.md Q4 immuable


@dataclass(frozen=True, slots=True)
class ReconcileReport:
    """Outcome of state reconcile at boot or daily start.

    Bidirectional check : SQLite trades_state vs IB positions/open orders.
    """

    sqlite_active_trades: tuple[str, ...]      # trade_ids in trades_state non-CLOSED
    sqlite_pending_orders: tuple[str, ...]     # client_order_ids non-terminal
    ib_positions: tuple[str, ...]              # tickers IB
    ib_open_orders: tuple[int, ...]            # ib_order_ids (permId)
    divergences: tuple[str, ...]               # text descriptions
    severity: Literal["NONE", "WARN", "CRITICAL"]


@dataclass(frozen=True, slots=True)
class CycleResult:
    """Outcome of one run_daily_cycle / run_weekly_signal_eval."""

    cycle_type: Literal["WEEKLY_SIGNAL_EVAL", "DAILY_EXEC", "BOOTSTRAP"]
    run_id: str
    started_at: datetime
    completed_at: datetime
    duration_s: float
    n_signals_evaluated: int          # weekly only, 0 for daily
    n_orders_placed: int
    n_orders_cancelled: int
    n_fills_processed: int            # daily only, 0 for weekly
    n_trades_closed: int
    reconcile_severity: Literal["NONE", "WARN", "CRITICAL"]
    status: Literal["COMPLETED", "FAILED", "PARTIAL"]
    error_msg: str | None


class LivePipeline:
    """Phase 4 live pipeline orchestrator.

    Mode safety: refuses instantiation if mode != PAPER_TRADING.
    All cycles produce CycleResult + persist RunRecord + EventRecord
    in SQLite via PersistenceStore (DEC-017).

    Lifecycle:
        pipeline = LivePipeline(
            config=LivePipelineConfig(...),
            operating_mode="PAPER_TRADING",
            ib_client=IBPaperClient(...),            # DEC-016 instance
            persistence=PersistenceStore(...),       # DEC-017 instance
            data_provider=YFinanceProvider(...),     # Phase 1
        )
        pipeline.bootstrap()                          # boot reconcile + init macro check

        # Scheduler wires:
        scheduler = JobScheduler(
            config=JobSchedulerConfig(...),
            operating_mode="PAPER_TRADING",
            weekly_callback=pipeline.run_weekly_signal_eval,
            daily_callback=pipeline.run_daily_cycle,
            on_job_event=pipeline.record_scheduler_event,
        )
        scheduler.start()                             # ... bot runs ...
        scheduler.shutdown()
        pipeline.shutdown()                           # close IB + SQLite

    Or context manager.
    """

    def __init__(
        self,
        config: LivePipelineConfig,
        operating_mode: Literal["PAPER_TRADING", "BACKTEST"],
        *,
        ib_client: IBPaperClient,
        persistence: PersistenceStore,
        data_provider: YFinanceProvider,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),  # injectable for tests
    ) -> None: ...

    # ---- Lifecycle ----
    def bootstrap(self) -> ReconcileReport:
        """Initial boot: load macro, reconcile state, fetch initial data.

        Steps:
        1. Load MacroFreshnessReport via load_macro_calendar +
           check_macro_freshness. Refuse start if STALE/MISSING in PILOT
           (Phase 4 = PAPER → log WARN, continue).
        2. ib_client.connect() (raises IBConnectionError on failure
           → propagate as LivePipelineError).
        3. State reconcile: read SQLite trades_state + orders_ledger,
           read IB portfolio + openTrades, compare, produce ReconcileReport.
        4. Append RUN_STARTED event (cycle_type="BOOTSTRAP").
        5. Return ReconcileReport for caller awareness.

        Raises:
            LivePipelineError: on missing macro calendar (PILOT) or
                IB connect failure or reconcile severity=CRITICAL with
                reconcile_strict=True.
        """

    def shutdown(self) -> None:
        """Disconnect IB, close PersistenceStore, append RUN_COMPLETED
        bootstrap event."""

    # ---- Cycles ----
    def run_weekly_signal_eval(self) -> CycleResult:
        """Run Friday-close signal evaluation (called by scheduler).

        Steps:
        1. Append RUN_STARTED event (cycle_type="WEEKLY_SIGNAL_EVAL").
        2. Refresh macro freshness (re-check, may have expired since boot).
        3. Refresh earnings calendars for active universe (FAIL-CLOSED Q3).
        4. Fetch fresh OHLCV for universe (weekly + daily bars).
        5. Fetch SPY history for regime detection.
        6. Run strategy pipeline via backtest.runner.run_backtest in
           1-week-window mode (start = last Friday close, end = this
           Friday close) — returns BacktestResult with PendingOrder list
           (the "frozen Friday-close signals").
        7. For each PendingOrder: build IBBracketRequest via
           broker.orders.build_ib_bracket, persist OrderLedgerEntry rows
           (status=SUBMITTED with ib_order_id=None placeholder), append
           SIGNAL_DETECTED event.
        8. **Do NOT place orders yet** — Friday evening just freezes.
           Monday morning daily_cycle places them at US open.
        9. Append RUN_COMPLETED event with stats.
        10. Return CycleResult.

        Mapping OrderBuildError → CancellationReason (lock module 16 ORD-Q10):
        - "qty_zero" → "CANCELLED_QTY_ZERO"
        - "invalid_pivot" → "CANCELLED_INVALID_R"
        - "missing_split" → "CANCELLED_NO_DATA"
        - other → "CANCELLED_NO_DATA" (defensive default)

        Persisted as orders_ledger.status='CANCELLED' + reject_reason +
        events_ledger.event_type='ORDER_CANCELLED'.
        """

    def run_daily_cycle(self) -> CycleResult:
        """Run morning US-open daily cycle (called by scheduler).

        Steps:
        1. Append RUN_STARTED event (cycle_type="DAILY_EXEC").
        2. Refresh macro freshness.
        3. State reconcile (light, no IB call yet).
        4. For each PENDING_SUBMIT order from Friday eval:
           a. ib_client.place_order(contract, order, client_order_id).
           b. Update orders_ledger with ib_order_id + new status.
           c. Append ORDER_PLACED event.
        5. Fetch open orders from IB → update orders_ledger statuses
           (FILLED / REJECTED / etc.).
        6. For each FILLED order:
           a. Create trades_state row (phase='OPEN_RISK', entry_date,
              entry_price, qty_initial, etc.).
           b. Append ORDER_FILLED + PHASE_TRANSITION (None→OPEN_RISK)
              events.
        7. For each active trade (trades_state.phase != 'CLOSED'):
           a. Run state machine step via strategy.state_machine (Phase 3a)
              with today's bar → may emit phase transitions / exit signals.
           b. Persist phase transitions + emit PHASE_TRANSITION events.
           c. If exit_signal: cancel pending orders for that trade +
              update trades_state.phase='CLOSED' + exit_reason +
              exit_date + append ORDER_CANCELLED + appropriate exit events.
        8. Run reconcile_state final check.
        9. Append RUN_COMPLETED event.
        10. Return CycleResult.
        """

    # ---- Scheduler integration ----
    def record_scheduler_event(self, event: JobEvent) -> None:
        """Map JobEvent (DEC-019) → EventRecord and persist via
        PersistenceStore.append_event. Implements the lock §6.2 mapping
        from DEC-019:
        - TRIGGERED → RUN_STARTED
        - COMPLETED → RUN_COMPLETED
        - FAILED → RUN_FAILED
        - MISSED → RUN_FAILED + payload['reason']='missed_trigger_window'
        """

    # ---- Reconcile ----
    def reconcile_state(self) -> ReconcileReport:
        """Bidirectional reconcile SQLite ↔ IB.

        Detect divergences:
        - SQLite active trade with no IB position → WARN ("lost position?")
        - IB position with no SQLite active trade → WARN ("orphan position")
        - SQLite SUBMITTED order with no IB open_orders → WARN
          ("order filled or cancelled out-of-band")
        - IB open_order with no SQLite row → CRITICAL ("orphan IB order")

        Severity NONE = perfect match, WARN = recoverable, CRITICAL =
        requires manual intervention.
        """

    # ---- Context manager ----
    def __enter__(self) -> LivePipeline: ...
    def __exit__(self, *exc) -> None: ...
```

### 3.3 Helpers privés

```python
def _map_order_build_error_to_cancellation_reason(err: OrderBuildError) -> str: ...
def _build_run_record(...) -> RunRecord: ...
def _append_event_safely(...) -> None: ...  # catches PersistenceError to not crash pipeline
def _fetch_earnings_or_skip(...) -> dict[str, date]: ...  # FAIL-CLOSED Q3
def _fetch_fx_or_raise(...) -> float: ...   # NO FALLBACK Q4
```

---

## 4. Localisation fichiers

### 4.1 Fichiers créés

```
src/trader_bot/pipeline/__init__.py         (NEW, ~30 lignes)
src/trader_bot/pipeline/live.py             (NEW, ~700-900 lignes — module orchestrateur, plus gros que ses précédents Phase 4)
configs/pipeline_live.yaml                  (NEW, ~30 lignes — paths + risk caps)
tests/pipeline/__init__.py                  (NEW, 0 lignes)
tests/pipeline/_factories.py                (NEW, ~100-150 lignes — fixtures pipeline)
tests/pipeline/test_live.py                 (NEW, ~500-700 lignes, ~35-45 tests unit)
tests/pipeline/test_live_integration.py     (NEW, ~300-400 lignes, ~10-15 tests integration end-to-end avec MockIB + tmp SQLite)
```

### 4.2 Fichiers modifiés

```
pyproject.toml                              (aucune nouvelle dep — tout déjà installé)
```

---

## 5. Open questions Round 1 (LP-Q1..15)

### LP-Q1 — `bootstrap()` reconcile_strict default

**Question** : `reconcile_strict=True` (raise on CRITICAL) ou `False`
(WARN only) par défaut ?

**Reco Strategist** : **`True`** — paper trading c'est mieux d'avoir
un pipeline qui refuse de démarrer plutôt que de placer des ordres
sur un état dégradé. Override via YAML config si Jean-Yves veut un
override ad-hoc.

### LP-Q2 — Friday eval → Monday execute decoupling

**Question** : Vendredi soir on calcule + persiste les `PendingOrder`
en `orders_ledger` avec `status=SUBMITTED ib_order_id=None`, et lundi
matin on les `place_order` réellement. Cohérent ? Ou Vendredi soir
on doit déjà placer sur IB (qui fillera lundi à l'open) ?

**Reco Strategist** : **Vendredi = freeze + persist SQLite, Lundi =
placement IB**. Raisons :
1. IB peut rejeter pendant le weekend (account check fail, etc.).
2. Lundi matin on a une fresh fetch FX + earnings + macro qui peut
   invalider un signal du vendredi.
3. Découplage propre signal/exec cohérent CLAUDE.md décision 6
   ("belle au bois dormant" vendredi clôture uniquement) — vendredi
   c'est la décision théorique, lundi c'est l'exécution.

### LP-Q3 — Réutilisation `backtest.runner.run_backtest` mode "live 1-week-window"

**Question** : appeler `run_backtest` avec start=last Friday, end=this
Friday est-il propre ? Ou écrire un autre helper `evaluate_friday_signals()`
dédié ?

**Reco Strategist** : **réutiliser `run_backtest`** — c'est le contrat
INV-1 de Phase 3a (state machine déterministe). Si on écrit un autre
chemin, on risque la divergence stratégie. Le runner peut être appelé
avec une window minimal (1 semaine) — coût acceptable, simplicité.

### LP-Q4 — State recovery au boot vs each daily cycle

**Question** : `reconcile_state()` UNIQUEMENT au boot, ou aussi en début
de chaque daily_cycle ?

**Reco Strategist** : **boot + chaque daily_cycle** (en début de cycle,
avant placement nouvelles orders). Cohérent défensif — la console IB
peut avoir été manipulée manuellement par Jean-Yves entre les cycles.

### LP-Q5 — Kill switch wiring Phase 4

**Question** : `MacroFreshnessReport.must_block_in_pilot=True` doit-il
trigger un kill switch en Phase 4 PAPER ?

**Reco Strategist** : **NON** — Phase 4 PAPER = WARN seulement
(CLAUDE.md macro_calendar table). Le pipeline log WARN + crée un
`KillSwitchTrigger` dans `kill_switches_log` (DEC-017) avec
`severity="WARN"` MAIS ne raise pas / ne stop pas le cycle. Phase 5
ajoutera le routage automatique vers vrai stop.

### LP-Q6 — Order placement parallel ou séquentiel

**Question** : si 10 orders à placer lundi matin, parallèle (threading)
ou séquentiel ?

**Reco Strategist** : **séquentiel** v1.0. Plus simple à debug, plus
simple à tester, et IB sync ib_insync (DEC-016 IB-Q3) impose pas de
gain à paralléliser. Si latence devient un problème (>5 min total
placement), on revisitera Phase 5.

### LP-Q7 — Comportement si `IBPaperClient.place_order` raise mid-batch

**Question** : sur 10 orders à placer, si la 5ème raise `IBConnectionError`,
abort le batch ou continue les 5 restantes ?

**Reco Strategist** : **abort + persist partial state**. Cycle status =
"PARTIAL". Le cycle suivant retentera (idempotency via client_order_id
UNIQUE). Cohérent CLAUDE.md "Tout appel réseau a un timeout explicite et
une retry policy" + déjà cohérent IBPaperClient replay-on-drop interne.

### LP-Q8 — `data_provider` injection vs implicit

**Question** : `YFinanceProvider` injecté au `__init__` ou construit
en interne ?

**Reco Strategist** : **injecté** — pattern Phase 4 cohérent (MockIB
injection module 15 IB-Q7). Permet aux tests de mocker la layer data.
Production : passe une vraie instance.

### LP-Q9 — Clock injection pour tests

**Question** : injecter `clock: Callable[[], datetime]` pour tests
déterministes ?

**Reco Strategist** : **OUI** — kwarg `clock=lambda: datetime.now(UTC)`
default, tests injectent une lambda figée. Cohérent pattern Phase 3b
backtest fixtures.

### LP-Q10 — Persistence `PersistenceStore` ownership

**Question** : pipeline construit son `PersistenceStore` ou reçoit
en injection ?

**Reco Strategist** : **injecté** — cohérent ib_client + data_provider.
Permet aux tests de fournir un store sur `:memory:` SQLite.

### LP-Q11 — `n_signals_evaluated` semantic

**Question** : `CycleResult.n_signals_evaluated` = nb PendingOrder
créés OU nb tickers évalués (passant FILTER A) ?

**Reco Strategist** : **nb PendingOrder créés** (signals "qualified",
post-tous filtres). nb tickers évalués est trop volumineux (univers
500-600 tickers). Si Jean-Yves veut nb tickers, on ajoute un field
séparé `n_tickers_screened`.

### LP-Q12 — Audit follow-up obligatoire — qui le déclenche ?

**Question** : Round 3 livraison Trader OK → DEC-020 acceptance OU
audit follow-up obligatoire AVANT DEC-020 ?

**Reco Strategist** : **audit follow-up AVANT DEC-020** (cohérent
pattern Trilogy Bucket A runner DEC-007 → 012). Le brief module 19
est explicite : Round 3 livraison = `ACCEPTANCE READY CANDIDATE`,
puis Strategist commande sweep dédié, puis acceptance finale.

### LP-Q13 — Cron timezone alignment

**Question** : `JobScheduler` cron vendredi 22h Brussels coïncide-t-il
avec US Friday close ? Daylight saving issues ?

**Reco Strategist** : **vérifier in-vivo Round 3** via test de la
conversion timezone. Selon DST :
- US/Eastern UTC-5 (EST) ou UTC-4 (EDT)
- Europe/Brussels UTC+1 (CET) ou UTC+2 (CEST)
- US Friday close = 16h00 ET = 22h00 Brussels en hiver / 22h00 Brussels
  en été (alignement parfait dans les 2 cas — décalage 6h stable).
- Daily exec mon-fri 15h30 Brussels = 9h30 ET (US open) — pareil
  alignement 6h stable.

Pas d'écart attendu. Test de sanity dans `tests/scheduler/test_jobs.py`
déjà (DEC-019).

### LP-Q14 — Tests integration : `:memory:` SQLite ou tmp file ?

**Question** : `tests/pipeline/test_live_integration.py` utilise
`:memory:` ou `tmp_path / "state.db"` ?

**Reco Strategist** : **`tmp_path / "state.db"`** — permet de tester
le close/reopen cycle (PR7 DEC-017) + simuler crashes via subprocess.
`:memory:` plus rapide mais ne couvre pas le persistence layer
réaliste.

### LP-Q15 — Audit follow-up scope précis

**Question** : quel scope pour l'audit follow-up post-Round 3 ?

**Reco Strategist** : 4 axes (cohérent §1 contrats fondamentaux #10) :
1. **State reconcile divergence handling** : tous les paths
   (SQLite-only / IB-only / both / neither) avec assertions explicites.
2. **OrderBuildError → CancellationReason mapping** : tous les
   `OrderBuildError` messages module 16 mappés sans cas oublié.
3. **Kill switch routing préparation Phase 5** : `KillSwitchTrigger`
   créé correctement, sans déclencher kill réel Phase 4.
4. **Scheduler callback failures impact** : si `run_weekly_signal_eval`
   raise (catché par scheduler wrapper DEC-019), pipeline state
   reste cohérent (pas de transaction SQLite partial commit).

L'audit follow-up sera matérialisé par un document
`docs/audits/audit_pipeline_live.md` (cohérent `audit_runner.md`
Phase 3b). Trader le complète post-Round 3, Strategist le review,
DEC-020 acceptance émise post-audit clean.

---

## 6. Cas extrêmes (PL1-PL12) → mapping tests

| ID | Cas | Test attendu |
|---|---|---|
| **PL1** | `LivePipeline(operating_mode="LIVE")` | `test_pl1_refuses_live_mode_at_init` |
| **PL2** | `bootstrap()` quand macro STALE en PAPER | `test_pl2_bootstrap_warns_but_continues_paper` |
| **PL3** | `bootstrap()` quand IB connect fail | `test_pl3_bootstrap_raises_live_pipeline_error_on_ib_fail` |
| **PL4** | `reconcile_state` divergence CRITICAL strict=True | `test_pl4_reconcile_critical_raises_when_strict` |
| **PL5** | `run_weekly_signal_eval` produces N PendingOrder + persists ledger | `test_pl5_weekly_eval_persists_orders` |
| **PL6** | `OrderBuildError` → `CancellationReason` mapping all 5 reasons | `test_pl6_order_build_error_mapped_to_cancellation` |
| **PL7** | `run_daily_cycle` places 5 orders | `test_pl7_daily_cycle_places_orders` |
| **PL8** | `IBConnectionError` mid-batch daily → PARTIAL status | `test_pl8_partial_status_on_ib_drop` |
| **PL9** | State machine transition emits PHASE_TRANSITION events | `test_pl9_phase_transitions_persisted` |
| **PL10** | TRAILING → CLOSED stop hit | `test_pl10_trailing_stop_hit_closes_trade` |
| **PL11** | `record_scheduler_event` MISSED → RUN_FAILED + payload reason | `test_pl11_missed_event_mapped_to_run_failed` |
| **PL12** | FX fetch fail → no trade this cycle | `test_pl12_fx_fail_skips_placement` |

---

## 7. Tests attendus

### 7.1 Fichiers + structure

```
tests/pipeline/_factories.py            (~100-150 lignes)
tests/pipeline/test_live.py             (~500-700 lignes, ~35-45 tests unit)
tests/pipeline/test_live_integration.py (~300-400 lignes, ~10-15 tests integration)
```

### 7.2 Catégories

- **TestLivePipelineConfig** (3-4 tests) : defaults, from_yaml, validation.
- **TestLivePipelineInit** (PL1 + 3 autres) : mode safety, dep injection.
- **TestBootstrap** (PL2, PL3 + 3 autres) : macro freshness, IB connect, reconcile severity.
- **TestReconcileState** (PL4 + 5 autres) : 4 paths divergence, severity computation.
- **TestRunWeeklySignalEval** (PL5, PL6 + 6-8 autres) : signal production, OrderBuildError mapping, edge cases (0 signals, macro STALE warning, earnings fail).
- **TestRunDailyCycle** (PL7, PL8, PL9, PL10, PL12 + 8-10 autres) : order placement, fills, state machine integration, exit signals.
- **TestRecordSchedulerEvent** (PL11 + 3 autres) : 4 mappings JobEventKind → EventRecord.
- **TestContextManager** (1 test).
- **Integration** (10-15 tests end-to-end avec MockIB + tmp SQLite) : bootstrap → weekly → daily simulé, state recovery après simulated crash, etc.

### 7.3 Coverage cible

≥ **90 %** combiné `pipeline/*` (orchestrateur, pas 95 % strict comme
modules 15-18). Plateau Bucket D acceptable sur :
- `except Exception` génériques wrapping ib_insync / state machine.
- Cas extrêmes integration scheduler thread (mockable mais complexe).
- Reconcile branches WARN/CRITICAL avec strict=False (couvertes mais
  certaines combinaisons rares).

**Justification 90 % vs 95 %** : pattern Phase 3b runner.py DEC-007/012
ACCEPTED à 92.5 % avec plateau Bucket D documenté + Trilogy Bucket A
clôturée via audit follow-up. Module 19 suit ce pattern.

---

## 8. Conventions Phase 4 (héritage)

- **#1 symbolique** : factories `tests/pipeline/_factories.py` réutilisent
  factories existantes (MockIB DEC-016, make_pending_order DEC-018,
  PersistenceStore tmp_path).
- **#2 anti-monotonicité** : 3 `cycle_type` (WEEKLY/DAILY/BOOTSTRAP),
  3 `severity` (NONE/WARN/CRITICAL), 3 `status` (COMPLETED/FAILED/PARTIAL).
- **#3 types exhaustifs** : Literals partout + dataclasses frozen+slots.
- **#4-bis cohérence brief↔code** :
  - GREP impératif Round 2 : `MacroFreshnessReport` fields exacts
    (`data/calendars.py`).
  - `run_backtest` signature exact (`backtest/runner.py`).
  - `IBPaperClient` methods + `PersistenceStore` methods + `JobScheduler`
    methods cohérence stricte.
- **#6 coverage report par fichier au handoff** : 2 fichiers code +
  2 coverage % rapportés.
- **GF-2 héritage** : refus dur init + bootstrap (PL1+PL2+PL3 tests).
- **GF-7 + GF-8** : architecture + git status clean.

---

## 9. Interdits stricts

- ❌ Modifier `src/trader_bot/strategy/*` / `backtest/*` / `reporting/*` /
  `data/*` / `utils/*` / `broker/*` / `state/*` / `scheduler/*` (tous
  verrouillés DEC-001 → DEC-019).
- ❌ Modifier `configs/strategy_*.yaml` / `configs/broker_ib_paper.yaml` /
  `configs/state_persistence.yaml` / `configs/scheduler.yaml`.
- ❌ Re-implémenter la stratégie SHL-US v1.1 dans le pipeline (réutiliser
  `backtest.runner.run_backtest`).
- ❌ Bypass `MacroFreshnessReport` single source of truth.
- ❌ Bypass `earnings_fail_closed=True` ou `fx_no_fallback=True`.
- ❌ Stocker des credentials.
- ❌ Connexion IB réelle dans tests (MockIB suffit).
- ❌ `git push` sans validation Jean-Yves (GF-1).

---

## 10. Pre-flight Round 2 (avant écriture code)

Trader doit en Round 2 :

1. Confirmer HEAD = `<commit ce brief>`.
2. **Grep #4-bis impératif** sur :
   - `MacroFreshnessReport` fields (`data/calendars.py`).
   - `run_backtest` signature (`backtest/runner.py` DEC-007/012).
   - `IBPaperClient` 8 méthodes publiques cohérence DEC-016.
   - `build_ib_bracket` signature DEC-018.
   - `PersistenceStore` 15 méthodes publiques cohérence DEC-017.
   - `JobScheduler` API cohérence DEC-019 + mapping `record_scheduler_event`
     (lock §6.2 DEC-019).
   - `BacktestResult` / `PendingOrder` / `TradeRecord` fields cohérence
     Phase 3a/b.
3. Répondre aux 15 LP-Q1..15 avec accept / contre-proposition / RFC.
4. Estimer effort (S/M/L + heures).
5. Signaler tout écart design v1.0 ↔ réalité.

### Format Round 2 attendu

```
=== Round 2 — Pre-code review brief_pipeline_live_v1_0.md ===

§1 HEAD pré-code : <hash>
§2 Pre-flight grep #4-bis :
   - MacroFreshnessReport fields : <vérifié>
   - run_backtest signature : <vérifié>
   - IBPaperClient methods : <vérifié>
   - build_ib_bracket signature : <vérifié>
   - PersistenceStore methods : <vérifié>
   - JobScheduler API + record_scheduler_event lock §6.2 : <vérifié>
   - BacktestResult / PendingOrder / TradeRecord fields : <vérifié>
§3 Réponses LP-Q1..15 : <agree / contre-prop / RFC>
§4 API à étendre : <liste>
§5 Effort estimé : <S/M/L + heures>
§6 Écarts design↔réalité : <0 ou liste>
§7 Verdict : READY / BLOQUÉ / RFC
```

---

## 11. Livrable Round 3

### Code

- `src/trader_bot/pipeline/__init__.py` (~30 lignes).
- `src/trader_bot/pipeline/live.py` (~700-900 lignes).
- `configs/pipeline_live.yaml` (~30 lignes).

### Tests

- `tests/pipeline/__init__.py` (0 lignes).
- `tests/pipeline/_factories.py` (~100-150 lignes).
- `tests/pipeline/test_live.py` (~500-700 lignes, ~35-45 tests unit).
- `tests/pipeline/test_live_integration.py` (~300-400 lignes, ~10-15 tests).
- Coverage ≥ 90 % (pattern orchestrateur — pas 95 %).

### `pyproject.toml`

Aucune nouvelle dep.

### Bridge

Append `bridge/inbox-strategist.md` avec verdict + coverage par fichier.

### Commits (5-7 séparés)

```
config: add pipeline_live.yaml template
feat(pipeline): add LivePipelineConfig + CycleResult + ReconcileReport dataclasses
feat(pipeline): implement LivePipeline.__init__ + bootstrap + reconcile_state
feat(pipeline): implement run_weekly_signal_eval (OrderBuildError mapping)
feat(pipeline): implement run_daily_cycle (place orders + fills + state machine)
feat(pipeline): implement record_scheduler_event (JobEvent mapping)
test(pipeline): cover PL1-PL12 + 35-45 unit tests + 10-15 integration
trader: report module 19 pipeline/live ACCEPTANCE READY CANDIDATE (audit follow-up pending)
```

---

## 12. Effort estimé

**L (large, 16-24h)** :

- Dataclasses + Config + LivePipelineError : 1-2h
- `bootstrap` + `shutdown` + `reconcile_state` : 3-4h
- `run_weekly_signal_eval` (orchestration runner + persistence) : 4-5h
- `run_daily_cycle` (place + fills + state machine + exits) : 5-7h
- `record_scheduler_event` + helpers : 1-2h
- Tests PL1-PL12 + 35-45 unit + 10-15 integration : 6-8h
- YAML + ruff/typecheck + handoff : 1h

Cohérent runner.py Phase 3b qui était également L (~25h cumul Round 3+
follow-up audits). Module 19 est légèrement plus simple grâce aux
fondations DEC-016/017/018/019 mais reste l'orchestrateur final.

**Plus le coût audit follow-up post-Round 3** : ~4-8h Trader audit
+ document `docs/audits/audit_pipeline_live.md`.

---

## 13. Note méta — Audit follow-up obligatoire post-Round 3 (DEC-020 différée)

**⚠️ Différence majeure vs modules 15/16/17/18** :

- Modules 15/16/17/18 : Round 3 livraison → DEC-XXX acceptance directe.
- Module 19 : Round 3 livraison = **`ACCEPTANCE READY CANDIDATE`** seulement.
  Strategist commande ensuite un **audit follow-up dédié** (cohérent
  pattern runner.py Phase 3b DEC-007 → DEC-012 Trilogy Bucket A).
- L'audit follow-up sweep 4 axes (LP-Q15 reco) + produit document
  `docs/audits/audit_pipeline_live.md` (cohérent `audit_runner.md`).
- **DEC-020 acceptance finale** émise **post-audit clean** (Bucket A=0
  ou Bucket A fixés explicites).

Cette discipline a fixé **3 bugs production évités Phase 3b** sur le
runner.py (Trilogy Bucket A DEC-008 / 009 / 010 / 011). Le module 19
mérite la même rigueur — c'est l'orchestrateur live IBKR paper, point
d'entrée du paper trading 6-8 semaines pré-PILOT.

---

## 14. Path critique Phase 4 — fin proche

Module 19 livraison + audit follow-up + DEC-020 acceptance → **path
critique Phase 4 quasi terminé**. Reste :

1. ✅ Module 15 broker/ib_paper.py (DEC-016)
2. ✅ Module 18 state/persistence.py (DEC-017)
3. ✅ Module 16 broker/orders.py (DEC-018)
4. ✅ Module 17 scheduler/jobs.py (DEC-019)
5. ⏳ **Module 19 pipeline/live.py (CE BRIEF)** — **5ÈME et dernier module core Phase 4**
6. (optionnel) Module 20 reporting/daily_summary.py
7. Mini-handoff Phase 4 close
8. Tag `v1.1.0-phase-4-paper-trader` (cible juillet 2026)
9. **GO Phase 5** (dashboard FastAPI + kill switches automated + alertes + audit endpoints)

---

*Brief implémentation module 19 (`pipeline/live.py`) v1.0 rédigé par
Claude Strategist le 12 mai 2026. **Cinquième et dernier brief core
Phase 4** — orchestrateur live IBKR paper trading. **Discipline
Trilogy Bucket A appliquée** : Round 3 livraison = `ACCEPTANCE READY
CANDIDATE`, audit follow-up obligatoire AVANT DEC-020 acceptance.
Pattern Phase 3b runner.py DEC-007 → DEC-012 reproduit pour ce module
critique.*
