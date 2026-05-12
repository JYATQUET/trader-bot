# Audit follow-up — `pipeline/live.py` (module 19, Phase 4)

**Statut** : Round 3 livré `ACCEPTANCE READY CANDIDATE` — audit
follow-up obligatoire **avant DEC-020 acceptance finale**.

**Source pattern** : Trilogy Bucket A runner.py Phase 3b (DEC-007 →
DEC-012). Discipline reproduite pour module orchestrateur final
Phase 4.

**HEAD livraison Round 3** : `<TBD>` (post-commits Round 3).

---

## 1. Objectif audit

Sweep dédié pour catcher les Bucket A latents sur l'orchestrateur
live, AVANT que le bot ne place des ordres paper réels qui pourraient
miner la confiance Jean-Yves au moment de basculer en PILOT.

3 bugs production évités sur runner.py Phase 3b grâce à cette
méthodologie (DEC-008 / 009 / 010 / 011). Module 19 mérite la même
rigueur.

---

## 2. 4 axes sweep (lock v1.1 §6.1 + LP-Q15)

### Axe 1 — State reconcile divergence handling

Vérifier que les 4 paths de divergence sont gérés exhaustivement :

| Path | Détection | Severity | Test |
|---|---|---|---|
| SQLite-only active trade | `sqlite_trade_tickers - ib_tickers` | WARN | `test_reconcile_ib_orphan_position_warn` (inverse) + tests dédiés |
| IB-only position | `ib_tickers - sqlite_trade_tickers` | WARN | `test_reconcile_ib_orphan_position_warn` |
| SQLite-only pending order | `sqlite_perm_ids - ib_perm_ids` | (todo) | À ajouter |
| IB-only open order | `ib_perm_ids - sqlite_perm_ids` | CRITICAL | `test_pl4_reconcile_critical_raises_when_strict` |

**Lacunes Round 3 candidate à valider audit** :
- SQLite-pending-only path semantic (l'ordre a-t-il été cancelled
  côté IB out-of-band ?) — code actuel ne traite pas cette branche.
- Reconcile au début de daily_cycle (lock LP-Q4) — invoqué dans
  `run_daily_cycle` ligne ~470 mais comportement sur divergence
  non testé dans cycle context.

### Axe 2 — `OrderBuildError` → `CancellationReason` mapping exhaustif

Vérifier que **tous** les `OrderBuildError` messages module 16 (lock
ORD-Q10) sont mappés. Liste actuelle dans `_OBE_REASON_MAP` :

| Keyword | Reason | Source `broker/orders.py` |
|---|---|---|
| `qty=0` / `qty_zero` / `too small to split` | `CANCELLED_QTY_ZERO` | qty rounding + R1/R2 split |
| `invalid pivot` / `invalid_pivot` | `CANCELLED_INVALID_R` | `_resolve_entry_limit` pivot<=0 |
| `invalid R` / `invalid_r` | `CANCELLED_INVALID_R` | `build_ib_bracket` R<=0 |
| `invalid fx_rate` / `invalid fx` / `invalid_fx` | `CANCELLED_NO_DATA` | `compute_quantity_for_budget` |
| `invalid split ratio` | `CANCELLED_NO_DATA` | `adjusted_to_raw_price` |

**Lacunes Round 3 candidate à valider audit** :
- `OrderBuildError("...missing_split...")` keyword — existe-t-il
  réellement dans broker/orders.py ? Grep impératif.
- Test `test_unknown_error_defaults_to_cancelled_no_data` couvre le
  fallback défensif — bon.

### Axe 3 — Strategy helpers direct usage (lock v1.1 §L1)

**Axe spécialement adapté lock v1.1 §L1**. Vérifier que
`_friday_signal_eval` (helper privé Round 3 candidate :
`_default_signal_eval` stub) consume effectivement les helpers
`strategy.filters / score / pivot / order_engine` correctement.

**État Round 3 candidate** : `_default_signal_eval` retourne `()`
(tuple vide). L'intégration réelle est testée via injection
`signal_eval_callable` (tests fournissent canned PendingOrder
tuples).

**Punch-list audit follow-up** :
1. Wire `evaluate_filter_a(sp500_weekly, nasdaq_weekly, vix_daily,
   macro_report, *, config, ref_date, a3_pivot_detector)` —
   fetch ^GSPC/^IXIC/^VIX via DataProvider + pre-resample weekly.
2. Per-ticker loop : `evaluate_filter_b/c/d` avec daily + weekly
   bars + earnings_lookup (FAIL-CLOSED Q3 wire).
3. Si FILTER A∧B∧C∧D passent : `detect_pivot_horizontal` →
   `compute_score` → portfolio_engine pipeline (3 fonctions
   séquentielles per RUN-Q L3 lock).
4. Construct `PendingOrder` from PortfolioOrder + risk_budget_eur
   + FX (with `fx_no_fallback` Q4 lock).
5. Tests `test_friday_eval_uses_strategy_helpers_direct`,
   `test_friday_eval_skips_ticker_when_filter_a_fails`,
   `test_friday_eval_skips_ticker_when_no_ohlcv_data`.

**État Round 3 candidate** : stub path testé via injection. Réelle
wiring déferré audit follow-up (avec tests dédiés ci-dessus).

**Lifecycle placeholder `trades_state` à signal time** :
Round 3 candidate pré-crée une row `trades_state` avec
`phase='OPEN_RISK' + entry_date=None` au moment du signal Friday pour
satisfaire la FK `orders_ledger.trade_id → trades_state.trade_id`.
**Audit à valider** : est-ce le bon semantic, ou faut-il revoir le
lock v1.1 §L2 module 18 pour permettre une phase PENDING_ENTRY
distincte ? Trade-off : largeur Phase enum vs cohérence FK SQLite.

### Axe 4 — Scheduler callback failures impact pipeline state

Vérifier qu'un `run_weekly_signal_eval` ou `run_daily_cycle` qui
crash (catché par `JobScheduler._wrap_callback` SCH-Q5) laisse le
state SQLite cohérent — pas de transaction `with conn:` partial-
commit.

**Tests Round 3 candidate** :
- `test_weekly_eval_signal_callable_raises_marks_failed` — vérifie
  que `RUN_FAILED` event est persisté + `fail_run` invoqué.

**Lacunes audit follow-up** :
- Vérifier qu'aucune `orders_ledger.upsert_order` partielle (e.g.
  3 legs sur 4) n'est laissée si la 4ème lève. Test :
  `test_weekly_eval_partial_persist_rolled_back`.
- Vérifier que `_append_event_safely` swallow `PersistenceError`
  n'aboutit pas à un audit gap critique (perte d'event TRIGGERED
  sans contrepartie COMPLETED/FAILED).

---

## 3. Tests audit-follow-up dédiés (à compléter Round 3+)

```
tests/pipeline/test_live_integration.py — 10-15 tests end-to-end :
- test_bootstrap_weekly_daily_full_cycle_end_to_end
- test_state_recovery_after_simulated_crash_resumes_cycle
- test_friday_eval_uses_strategy_helpers_direct (audit axe 3)
- test_friday_eval_skips_ticker_when_filter_a_fails (axe 3)
- test_friday_eval_skips_ticker_when_no_ohlcv_data (axe 3)
- test_daily_cycle_loads_active_trades_from_persistence (axe 3)
- test_daily_cycle_runs_state_machine_per_active_trade (axe 3)
- test_daily_cycle_persists_phase_transitions (axe 3)
- test_reconcile_sqlite_only_pending_marked_correctly (axe 1)
- test_weekly_eval_partial_persist_rolled_back (axe 4)
- test_event_append_failure_logged_not_crashes (axe 4)
```

---

## 4. Vigilance Bucket A — sweep manuel

Lecture ligne par ligne de `src/trader_bot/pipeline/live.py` (~700
lignes) avec questions :

1. **Y a-t-il un `raise` non protégé** par try/except dans un path
   asynchrone (callback scheduler) qui pourrait tuer le scheduler ?
   → SCH-Q5 promise.
2. **Y a-t-il un `try` qui swallow Exception** masquant un bug
   silencieux ? → `_append_event_safely` justifié, autres ?
3. **Y a-t-il une race condition** entre `reconcile_state` et
   `place_order` (e.g. position fillée entre les deux appels) ?
4. **Y a-t-il un path** qui modifie `trades_state` sans append
   correspondant event_ledger ? → contrat audit append-only.

---

## 5. Coverage cible audit follow-up

Coverage actuelle Round 3 candidate : **94.9 %** (cohérent ≥90 %
orchestrateur).

Cible post-audit follow-up : **≥ 92 %** stable avec audit follow-up
tests inclus (i.e. pas de régression coverage en ajoutant les tests
manquants axes 1+3+4).

---

## 6. Sign-off

- [ ] Axe 1 (state reconcile) — sweep + tests dédiés.
- [ ] Axe 2 (OrderBuildError mapping) — grep broker/orders.py
      keywords exhaustif.
- [ ] Axe 3 (strategy helpers direct) — wire `_friday_signal_eval`
      + 6 tests dédiés.
- [ ] Axe 4 (scheduler callback failures) — wire `_append_event_
      safely` audit + transactions atomicity.
- [ ] Vigilance Bucket A — sweep manuel ligne par ligne.
- [ ] Coverage ≥ 92 % maintenue.
- [ ] DEC-020 acceptance finale Strategist.

---

*Audit follow-up obligatoire pour module 19 `pipeline/live.py` —
pattern Trilogy Bucket A runner.py Phase 3b (DEC-007 → DEC-012).
Trader complète Round 3+ ; Strategist review + émet DEC-020
acceptance finale post-audit clean (Bucket A=0 ou Bucket A fixés
explicites).*
