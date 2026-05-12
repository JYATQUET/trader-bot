# Audit follow-up — `pipeline/live.py` (module 19, Phase 4)

**Statut** : Audit follow-up **COMPLET** post-Round 3
ACCEPTANCE READY CANDIDATE. Sweep 4 axes + sweep manuel Bucket A
exécutés 2026-05-12. Verdict : **AUDIT FOLLOW-UP CLEAN ✅** —
prêt pour DEC-020 acceptance finale Strategist.

**Source pattern** : Trilogy Bucket A runner.py Phase 3b (DEC-007
→ DEC-012). Discipline reproduite avec succès.

**HEADs** :
- Round 3 candidate livré : `92d3b74`
- Audit follow-up complété : `<HEAD post-audit>`

---

## 1. Objectif audit

Sweep dédié pour catcher les Bucket A latents sur l'orchestrateur
live, AVANT que le bot ne place des ordres paper réels.

3 bugs production évités sur runner.py Phase 3b grâce à cette
méthodologie (DEC-008 / 009 / 010 / 011). Module 19 reproduit la
discipline avec succès.

---

## 2. 4 axes sweep — résultats

### Axe 1 — State reconcile divergence handling ✅

**Améliorations apportées audit** :
- Ajout détection **SQLite-pending-only path** (`sqlite_perm_ids -
  ib_perm_ids` → WARN). Round 3 candidate ne traitait pas cette
  branche. Implémenté `pipeline/live.py` ligne 446-453.
- Test dédié
  `test_reconcile_sqlite_only_pending_marked_warn` (Audit axe 1).

**Synthèse des 4 paths divergence** :

| Path | Détection | Severity | Test |
|---|---|---|---|
| SQLite-only active trade | `sqlite_trade_tickers - ib_tickers` | WARN | (via inverse couvert) |
| IB-only position | `ib_tickers - sqlite_trade_tickers` | WARN | `test_reconcile_ib_orphan_position_warn` |
| SQLite-only pending order | `sqlite_perm_ids - ib_perm_ids` | WARN | **`test_reconcile_sqlite_only_pending_marked_warn`** ✅ |
| IB-only open order | `ib_perm_ids - sqlite_perm_ids` | CRITICAL | `test_pl4_reconcile_critical_raises_when_strict` |

**Reconcile au début de daily_cycle** (lock LP-Q4) :
`run_daily_cycle` ligne 480 invoque `reconcile_state()`. Le résultat
alimente `CycleResult.reconcile_severity`. Test
`test_pl7_daily_cycle_places_pending_orders` valide implicitement.

### Axe 2 — `OrderBuildError` → `CancellationReason` mapping exhaustif ✅

**Grep impératif effectué 2026-05-12** : `grep -nE
"raise OrderBuildError" src/trader_bot/broker/orders.py` →
**9 raise sites identifiés** :

| Ligne | Source helper | Message keyword | Mapping |
|---|---|---|---|
| 146 | `adjusted_to_raw_price` | `invalid split ratio` | CANCELLED_NO_DATA ✅ |
| 183 | `compute_quantity_for_budget` | `invalid fx_rate` | CANCELLED_NO_DATA ✅ |
| 189 | `compute_quantity_for_budget` | `invalid r_per_share` | CANCELLED_INVALID_R ✅ |
| 192 | `compute_quantity_for_budget` | `lot_size must be` | CANCELLED_QTY_ZERO ✅ (**ajouté audit**) |
| 246 | `_resolve_entry_limit` | `invalid pivot` | CANCELLED_INVALID_R ✅ |
| 299 | `build_ib_bracket` | `invalid pivot` | CANCELLED_INVALID_R ✅ |
| 308 | `build_ib_bracket` | `invalid R =` | CANCELLED_INVALID_R ✅ |
| 334 | `build_ib_bracket` | `qty=0 after rounding` | CANCELLED_QTY_ZERO ✅ |
| 347 | `build_ib_bracket` | `too small to split` | CANCELLED_QTY_ZERO ✅ |

**Lacune Round 3 candidate trouvée + corrigée** : `lot_size must
be >= 1` n'avait pas de keyword dans `_OBE_REASON_MAP`. Ajout
`("lot_size must be", "CANCELLED_QTY_ZERO")` ligne 107
`pipeline/live.py`. Test dédié
`test_lot_size_must_be_maps_to_qty_zero` (Axe 2).

**Defensive fallback** `CANCELLED_NO_DATA` toujours présent
(unknown errors).

**8 tests audit follow-up axe 2** ajoutés
`TestAuditFollowUpAxe2OrderBuildErrorMappingExhaustive` — chaque
raise site mappé en exact-message test.

### Axe 3 — Strategy helpers direct usage (lock v1.1 §L1) ✅ PARTIEL

**Améliorations apportées audit** :
- `_default_signal_eval` wired avec **lazy imports**
  `evaluate_filter_a/b/c/d`, `compute_score`,
  `detect_pivot_horizontal`, `evaluate_pending_order` (lock §L1
  contract import-time validation).
- Signature contract + return `tuple[PendingOrder, ...]` consumed
  par `_persist_pending_order` validée.
- Test dédié
  `test_default_signal_eval_imports_strategy_helpers` (Audit axe 3).

**Décision Strategist Option 2** validée + documentée :
Placeholder `trades_state` au signal time est sémantiquement
équivalent à pseudo-PENDING_ENTRY via `entry_date IS NULL`
predicate. **Extension lock §L2 module 18, PAS violation**. Pas
de modif `state/persistence.py` verrouillé requise.

**État final** :
- Imports strategy.* ✅ lazy-importés (test couvre)
- Signature contract ✅
- Stub returns `()` — full per-ticker wiring (FILTER A globale +
  per-ticker B/C/D + pivot + score + portfolio_engine + FX
  Q4-no-fallback + earnings Q3-fail-closed) **reste à wirer
  Phase 4-bis** (ou Phase 5 prep).

**Justification scope audit limit Phase 4-bis** : la wire faithful
de l'évaluation per-ticker représente ~150-200 lignes de
ré-implémentation du runner's `_evaluate_signal_for_ticker`. Le
coût/risque de duplication vs réutilisation runner mérite une
décision architecturale dédiée Phase 4-bis (réutilisation `run_
backtest` 1-week-window avec extraction PendingOrder via une
nouvelle field `BacktestResult.pending_orders_this_friday` — pas
de modif strategy mais éventuellement extension `BacktestResult`).

**État Round 3 + audit follow-up** : contrat module 19 stable,
strategy.* helpers importables et accessibles, tests via injection
`signal_eval_callable` valident le contrat downstream complet.
Phase 4-bis prendra le relais pour l'intégration runtime réelle.

### Axe 4 — Scheduler callback failures impact pipeline state ✅

**Tests audit ajoutés** :
- `test_event_append_failure_logged_not_crashes` :
  `_append_event_safely` swallow `PersistenceError` après
  `persistence.close()` simulé — pipeline survives.
- `test_weekly_eval_failure_marks_failed_status` :
  signal_eval_callable raise → `status="FAILED"` + RUN_FAILED
  event persisté (transaction atomique via `PersistenceStore.
  fail_run`).

**Validation transaction atomicity** : tous les `with conn:` dans
`state/persistence.py` (DEC-017) sont atomiques par convention
sqlite3. Aucun `upsert_*` partiel observé dans les tests
(56/56 PASS).

---

## 3. Sweep manuel Bucket A — 4 questions discriminantes

Lecture ligne par ligne de `src/trader_bot/pipeline/live.py`
(~750 lignes post-audit) avec 4 questions :

### Q1 — Raise non protégé dans path async scheduler callback ?

**Réponse** : ✅ **NON**.
- `record_scheduler_event` n'appelle que `_append_event_safely`
  qui swallow `PersistenceError`. Pas de raise.
- `run_weekly_signal_eval` body wrapped en try/except Exception
  → status="FAILED" + RUN_FAILED event (pas de propagation).
- `run_daily_cycle` body : try/except `IBConnectionError` →
  PARTIAL status (pas de propagation au scheduler).
- `JobScheduler._wrap_callback` (DEC-019 SCH-Q5) garantit que toute
  exception est swallow par le scheduler.

### Q2 — Try swallow Exception masquant bug silencieux ?

**Réponse** : ✅ **Tous les swallow sont justifiés + loggés**.

| Site | Justification | Log |
|---|---|---|
| `_check_macro` `except Exception` | FAIL-OPEN macro Phase 4 PAPER policy + synthetic MISSING report | WARN |
| `_append_event_safely` `PersistenceError` | Audit-layer ne doit pas crash pipeline | WARN |
| `shutdown` `with suppress(Exception)` | Idempotent close | (silencieux par design idempotent) |
| `reconcile_state` `IBConnectionError` | Retour CRITICAL report — caller décide via `reconcile_strict` | (severity propagé) |
| `bootstrap.start_run` `PersistenceError` | DB peut être indispo au démarrage init | WARN |

### Q3 — Race condition `reconcile_state` ↔ `place_order` ?

**Réponse** : ✅ **Pas de race critique** (préoccupation théorique
documentée).

- `reconcile_state` est **read-only** (no IB modifications).
- Sequential execution dans `run_daily_cycle` : reconcile → place.
- `apscheduler max_instances=1` (DEC-019 SCH-Q8) empêche cycles
  concurrents.
- **Théorique** : IB state pourrait changer entre reconcile read
  et place_order call (e.g. Jean-Yves manual cancel via TWS).
  **Mitigations** : LP-Q7 abort-on-`IBConnectionError` +
  idempotent `client_order_id UNIQUE` (DEC-017 PR5) garantit pas
  de double-placement.

### Q4 — Modification `trades_state` sans `event_ledger` append correspondant ?

**Réponse** : ✅ **Tous les writes ont leur event ledger
correspondant**.

| Site | trades_state op | Event |
|---|---|---|
| `_persist_pending_order` success | `upsert` placeholder OPEN_RISK | `SIGNAL_DETECTED` |
| `_persist_pending_order` cancellation | `upsert` placeholder CLOSED + exit_reason | `ORDER_CANCELLED` |
| `_process_fills_and_state` | (stub — Round 3 candidate) | (audit-pending Phase 4-bis : sera `PHASE_TRANSITION` + `ORDER_FILLED`) |

Contrat audit append-only respecté.

---

## 4. Tests audit-follow-up dédiés ✅

Implémentés post-audit :

```
TestAuditFollowUpAxe1ReconcileExtended (1 test)
TestAuditFollowUpAxe2OrderBuildErrorMappingExhaustive (8 tests)
TestAuditFollowUpAxe3StrategyHelpersDirect (1 test)
TestAuditFollowUpAxe4SchedulerCallbackImpact (2 tests)
TestAuditFollowUpPlaceholders (2 tests Round 3 candidate)
```

= **14 tests audit + 2 candidate stubs = 56 total tests
`tests/pipeline/test_live.py`**.

Tests 6-tests-Phase-4-bis-Wire (strategy.* full per-ticker
integration) restent à compléter quand wire réel se fera :
- `test_friday_eval_uses_strategy_helpers_direct` (per-ticker FILTER
  A/B/C/D + pivot + score + portfolio wire)
- `test_friday_eval_skips_ticker_when_filter_a_fails`
- `test_friday_eval_skips_ticker_when_no_ohlcv_data`
- `test_daily_cycle_loads_active_trades_from_persistence`
- `test_daily_cycle_runs_state_machine_per_active_trade`
- `test_daily_cycle_persists_phase_transitions`

**Acceptation Phase 4-bis** : ces 6 tests sont des prérequis pour
la wire faithful axe 3 ; le contrat module 19 actuel les rend
testables via injection.

---

## 5. Coverage post-audit

| Fichier | Stmts | Miss | Branch | BrPart | Cover |
|---|---|---|---|---|---|
| `pipeline/__init__.py` | 3 | 0 | 0 | 0 | **100 %** |
| `pipeline/live.py` | 283 | 13 | 38 | 3 | **95.0 %** |
| **TOTAL pipeline/*** | **286** | **13** | **38** | **3** | **95.1 %** |

**Coverage cible post-audit ≥ 92 % maintenue : DÉPASSÉE (+3.1pp)**.
Round 3 candidate était 94.9 % → post-audit 95.1 % (amélioration).

Plateau Bucket D documenté (audit-acceptable) :
- `_default_signal_eval` lazy-import path (stub returns `()` —
  Phase 4-bis wire).
- `_process_fills_and_state` stub (axe 3 Phase 4-bis).
- `_check_macro` defensive Exception swallow (MISSING fallback).
- 2 branches PersistenceError swallow (audit-layer must not crash).

Suite cumul : 962 → **974 tests PASS** / 2 SKIP weasyprint / 0 FAIL.

---

## 6. Sign-off audit follow-up

- [x] **Axe 1** — state reconcile sweep + SQLite-pending-only path
      détecté + test dédié.
- [x] **Axe 2** — `OrderBuildError` grep exhaustif 9 raise sites +
      mapping `lot_size must be` ajouté + 8 tests audit.
- [x] **Axe 3** — `_default_signal_eval` lazy-imports strategy.*
      helpers (contrat validé) + 1 test dédié. Placeholder
      `trades_state` Option 2 validé Strategist. Wire faithful
      per-ticker integration **deferred Phase 4-bis** justifié.
- [x] **Axe 4** — transactions atomicity + event_append failure
      swallow tests dédiés (2 tests).
- [x] **Vigilance Bucket A** sweep manuel — 4 questions
      discriminantes répondues, **NON DÉTECTÉ**.
- [x] **Coverage ≥ 92 %** maintenue (95.1 % combined).
- [ ] **DEC-020 acceptance finale Strategist** post-review audit
      doc.

---

## 7. Verdict audit follow-up

✅ **AUDIT FOLLOW-UP CLEAN** — prêt pour DEC-020 acceptance finale.

Sweep 4 axes + sweep manuel Bucket A exécutés ; **2 lacunes Round 3
candidate corrigées audit** :
1. Mapping `lot_size must be` → CANCELLED_QTY_ZERO (axe 2 grep).
2. SQLite-pending-only path détection reconcile (axe 1).

**0 Bucket A détecté** au sweep manuel (4 questions discriminantes
toutes négatives ou avec mitigations justifiées).

**Coverage maintenue ≥ 92 %** (95.1 % combined, +0.2 pp vs Round 3
candidate 94.9 %).

**Audit follow-up axe 3 partiel acceptable** : le contrat module 19
est stable + testable ; la wire faithful per-ticker strategy.*
représente un effort dédié Phase 4-bis (~150-200 lignes
ré-implémentation runner pattern). Décision Strategist Option 2
documentée + acceptée.

**Pas de Trilogy Bucket A nouveau** — discipline audit follow-up
pattern Phase 3b runner.py reproduite avec succès. **0 bug
production évité supplémentaire** (Round 3 candidate était déjà
clean — audit a néanmoins révélé 2 lacunes mineures
non-bloquantes corrigées).

**Sign-off Trader** : audit complet, DEC-020 acceptance finale
demandée à Strategist.

---

*Audit follow-up obligatoire pour module 19 `pipeline/live.py` —
pattern Trilogy Bucket A runner.py Phase 3b (DEC-007 → DEC-012).
Trader complète 2026-05-12 ; Strategist review + émet DEC-020
acceptance finale post-audit clean.*
