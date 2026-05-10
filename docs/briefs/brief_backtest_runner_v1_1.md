# Brief implémentation — `backtest/runner.py` (v1.1 — lock)

**Module** : `backtest/runner.py`
**Phase** : 3b — module 11
**Source spec** : `docs/backtest_engine_design.md` v1.0 + ce brief v1.1
**Brief précédent** : `brief_backtest_runner_v1_0.md` (Round 1)
**Round 2 (Trader)** : `bridge/inbox-strategist.md` entrée 2026-05-10 N+4 Round 2 (commit `8fc151b`, verdict READY)
**Date lock v1.1** : 10 mai 2026
**HEAD lock attendu** : `<commit ce v1.1>` post-Round 2 Trader

---

## 1. Objet du v1.1

Round 2 Trader (commit `8fc151b`) a livré un verdict **READY** avec :
- 14/15 RUN-Q1..15 AGREE strict.
- 1 contre-proposition (RUN-Q3 log_level).
- 3 écarts documentaires §dépendances (mineurs, 0 bloquant).
- 4 demandes Strategist pour lock.
- Effort estimé L (8-12 h, ~1300-1800 lignes tests inclus).
- `data/universe.py` confirmé présent (Universe dataclass + `load_universe_yaml` + `configs/universe_sp500_nasdaq100.yaml`) — **pas de STOP escalation RUN-Q11**.

Le présent v1.1 est un **lock** : il ne réécrit pas v1.0, il liste uniquement les **décisions arbitrées** par Strategist + corrections documentaires. v1.0 reste la spécification opérationnelle complète, modifiée par les locks ci-dessous.

---

## 2. Lock decisions L1–L4

### L1 — RUN-Q3 log_level Literal aligné loguru standard

**v1.0** : `Literal["DEBUG", "MEDIUM", "WARNING"]`.
**v1.1 lock** : **`Literal["DEBUG", "INFO", "WARNING"]`**.

**Justification** : `MEDIUM` était un artefact du design doc Phase 3a où `TradeLogger(level=...)` était envisagé comme classe-objet. Module 8 audit N+3 (DEC-002) a livré `trade_log.py` comme module **pur fonctionnel** sans `TradeLogger` class. Le concept "MEDIUM" trade-event-verbosity n'a pas été matérialisé dans le code production.

`BacktestConfig.log_level` contrôle uniquement les **émissions loguru du runner lui-même** (MISSING_BAR_HOLD warnings, cache hits debug, etc.). `BacktestResult.events` reste **lossless** indépendamment du level — le filtrage par verbosity est laissé au consumer (module 14 reports futur).

**Impact code v1.0 → v1.1** :
- `backtest/types.py::BacktestConfig.log_level` typé `Literal["DEBUG", "INFO", "WARNING"]`.
- Validator Pydantic accepte uniquement ces 3 valeurs (rejette `MEDIUM`).

### L2 — Corrections documentaires §dépendances v1.0

**v1.0** §dépendances mentionne :
- `strategy/swing_lows.py` — `detect_swing_lows` ❌
- `strategy/regimes.py` — `compute_indicators_at_close, detect_regime` ❌

**v1.1 lock — vérifié par Trader Round 2** :
- `strategy/swing_lows.py` — `find_validated_swing_low` ✓
- `strategy/regimes.py` — `amplitude_r, gain_r, detect_regime` ✓

**Impact code** : **aucun** sur `runner.py`. Ces 2 modules ne sont **pas appelés directement** par le runner. Ils sont consommés en interne par `exit_engine.py` / `state_machine.py`. Correction documentaire pure.

### L3 — `portfolio_engine` : runner appelle les 3 fonctions publiques

**v1.0** §dépendances mentionne 2 fonctions : `build_portfolio_state, select_orders`.
**Round 2 Trader** observe que `portfolio_engine.py` expose **3 fonctions publiques** (cf. POR-Q1, POR-Q15) :
- `build_portfolio_state(...)`
- `build_pending_orders(...)`
- `select_orders(...)`

**v1.1 lock** : **runner appelle les 3 fonctions séquentiellement** au vendredi close (cf. design §3.1 ligne 167 onwards) :

```
1. signals = [Signal(ticker, score, levels) for ticker if filters_pass(ticker)]
2. portfolio_state = portfolio_engine.build_portfolio_state(open_trades, data_feeder, current_date)
3. pending_orders_candidates = portfolio_engine.build_pending_orders(signals, fx_rate, config.portfolio)
4. selection = portfolio_engine.select_orders(pending_orders_candidates, portfolio_state, config.portfolio, selection_seed)
5. pending_orders = selection.accepted ; closed_records.extend(selection.rejected_records)
```

**Justification** : SoC propre. Le runner ne calcule pas `qty / risk_eur / r_eur` (POR-Q3 dit ce calcul est dans `_compute_proposed_qty` de `portfolio_engine`). Le runner produit des **`Signal`** (intent), `portfolio_engine` matérialise en **`PendingOrder`** (sizing + check INV-P1..P5).

**Impact code** :
- Le runner ne construit **plus inline** `PendingOrder(...)` (contraire à ce que le pseudo-code design §3.1 suggère).
- Le runner produit `list[Signal]` puis délègue à `portfolio_engine`.
- `Signal` type doit être confirmé : déjà présent dans `strategy/types.py` (cohérent module 9 livré). Si manquant → escalation Round 3, sinon import direct.

### L4 — `update_position_daily/weekly` API publique = `exit_engine`

**Round 2 Trader** observe overlap potentiel `exit_engine` vs `state_machine` (les deux modules ont des fonctions d'update).

**v1.1 lock** : **runner appelle `exit_engine.update_position_daily/weekly` exclusivement**. `state_machine` reste **interne** (consommé par `exit_engine`).

**Justification** : design §3.1 ligne 147 cite `exit_engine.update_position(...)`. C'est l'API publique unique. `state_machine` (`Phase`, `TradeContext`, `TradeState`, transitions P0→P4) est une primitive bas-niveau réutilisée par `exit_engine` mais **pas par le runner directement**.

**Impact code** : aucun changement vs v1.0 (le brief v1.0 §dépendances liste déjà `exit_engine.update_position_daily/weekly` ; v1.1 lock confirme cette interprétation univoque).

---

## 3. Confirmations RUN-Q1–Q15 finales (post-Round 2 Trader)

Toutes les RUN-Q sont **lockées AGREE Strategist** sauf RUN-Q3 (cf. L1).

| RUN-Q | Décision lockée | Statut |
|---|---|---|
| Q1 | Trade dataclass mutable (Option B) | ✅ AGREE |
| Q2 | `pending_orders: list[PendingOrder]` réinitialisée chaque lundi | ✅ AGREE |
| Q3 | log_level `Literal["DEBUG", "INFO", "WARNING"]` (lock L1) | 🔄 contre-prop accepté |
| Q4 | `run_id = uuid4()` + `config_hash` séparé metadata | ✅ AGREE |
| Q5 | Types nouveaux dans `backtest/types.py` (NEW) | ✅ AGREE |
| Q6 | `warm_up_years: int = 1` config, validator `>= 0` | ✅ AGREE |
| Q7 | End-of-backtest exit = `bar.close` ou fallback `last_known_close` | ✅ AGREE |
| Q8 | `trading_dates` = union de toutes les dates univers | ✅ AGREE |
| Q9 | `DataFeeder` cache existant module 10 (pas de re-cache runner) | ✅ AGREE |
| Q10 | `loguru.logger` central via `from trader_bot.utils.logging import logger` | ✅ AGREE |
| Q11 | `data/universe.py` confirmé présent (Round 2) | ✅ AGREE |
| Q12 | Nouveau fichier `configs/backtest.yaml` | ✅ AGREE |
| Q13 | Fail-fast sur erreurs structurelles, try/except local pour externes | ✅ AGREE |
| Q14 | `selection_seed` propagé tel quel à `portfolio_engine` | ✅ AGREE |
| Q15 | `output_dir` documenté mais ignoré v1.0 (module 12 futur) | ✅ AGREE |

---

## 4. Round 3 — Implémentation autorisée

À ce point, le Trader peut démarrer Round 3 (implémentation production). Conformément au brief v1.0 §11 :

### Livrables Round 3

1. **Code** :
   - `src/trader_bot/backtest/types.py` — 4 dataclasses (`BacktestConfig`, `BacktestMetadata`, `BacktestResult`, `Trade`).
   - `src/trader_bot/backtest/runner.py` — fonction `run_backtest`.
2. **Tests** :
   - `tests/backtest/test_runner.py` — DB1-DB11 + structurels.
   - `tests/backtest/test_runner_integration.py` — mini-backtest 3 tickers / 6 mois.
   - `tests/backtest/test_determinism.py` — DB11.
   - **Coverage ≥ 90 % combiné** (engagement #6).
3. **YAML** :
   - `configs/backtest.yaml` (nouveau).
4. **Bridge** :
   - Append `bridge/inbox-strategist.md` avec verdict Round 3 + métriques (coverage, tests passed/failed, ruff status, hash commits).
5. **Commits** (3 séparés) :
   - `feat(backtest): add types BacktestConfig/Result/Metadata/Trade`
   - `feat(backtest): implement runner v1.0 (orchestrateur 5 ans)`
   - `test(backtest): cover runner DB1-DB11 + integration + determinism`

### Garde-fous Round 3 (rappels)

- ❌ `git push` sans validation Jean-Yves (charte autonomie §4.3).
- ❌ Modifier `src/trader_bot/strategy/*.py` ni `src/trader_bot/data/*.py` ni `src/trader_bot/utils/logging.py` ni `src/trader_bot/backtest/{clock,data_feeder}.py` (interdits §9 v1.0).
- ❌ Modifier `configs/strategy_shl_us_v1.1.yaml`.
- ❌ Implémenter `backtest/output.py` (module 12 futur).
- ❌ Inventer fixtures non documentées (engagement #1).

### Format rapport Round 3 attendu

```
=== Round 3 — Implementation runner v1.0 livré ===

Coverage:
  backtest/runner.py: __ %
  backtest/types.py: __ %
Tests: __ passed / __ failed
Suite cumul: __ → __ (était 582 post-N+3)
Ruff: All checks passed / ECHEC
Commits: <3 hashes>

DB1-DB11 mapping: <11 tests confirmés>
Mini-backtest integration: PASSED / FAILED

Engagement #6 acquitté: rapport coverage par fichier.

Verdict: ACCEPTANCE READY / WORK REQUIRED / BLOQUÉ
```

---

## 5. Note méta — Round 2 Trader excellence

Round 2 Trader a relevé **3 écarts documentaires** que je n'avais pas vus en rédigeant v1.0 (swing_lows / regimes / portfolio 3 fonctions). C'est exactement le pattern **engagement #4-bis Strategist←Trader** validé en N+3 (cf. DEC-002, DEC-003) : la grep réelle révèle des inexactitudes du brief.

Pattern consolidé sur 7 cycles maintenant (6 audits N+3 + 1 brief implémentation). Confirmé que Strategist hedge les zones, Trader fait l'analyse réelle, classifie/corrige/documente. **Engagement bidirectionnel fonctionne empiriquement.**

---

*Brief lock v1.1 rédigé par Claude Strategist en arbitrage Round 2 Trader,
le 10 mai 2026. v1.1 = deltas only ; v1.0 reste la spec opérationnelle
modifiée par L1–L4.*
