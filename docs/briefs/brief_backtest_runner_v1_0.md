# Brief implémentation — `backtest/runner.py` (v1.0)

**Module** : `backtest/runner.py`
**Phase** : 3b — module 11 (orchestrateur temporel : consomme modules 1-10 et produit `BacktestResult` sur 5 ans)
**Source spec** : `docs/backtest_engine_design.md` v1.0 (locked 3 mai 2026)
**Tests cibles** : `tests/backtest/test_runner.py`
**Coverage cible** : ≥ 90 %
**Dépendances code** (toutes existantes, livrées modules 1-10 N+1/N+2 + audits N+3) :
- `backtest/clock.py` — `Clock` (module 10)
- `backtest/data_feeder.py` — `DataFeeder` (module 10)
- `strategy/filters.py` — `evaluate_filter_a/b/c/d` (Phase 2, audit N+3 DEC-001)
- `strategy/pivot.py` — `detect_pivot_horizontal` (Phase 2, audit N+3 DEC-003)
- `strategy/levels.py` — `compute_trade_levels` (module 1)
- `strategy/score.py` — `compute_score` (Phase 2, audit N+3 DEC-005)
- `strategy/swing_lows.py` — `detect_swing_lows` (module 2)
- `strategy/regimes.py` — `compute_indicators_at_close`, `detect_regime` (module 3)
- `strategy/state_machine.py` — `Phase`, `TradeContext`, `TradeState` (module 4)
- `strategy/exit_engine.py` — `update_position_daily`, `update_position_weekly` (module 5)
- `strategy/order_engine.py` — `evaluate_pending_order` (module 6)
- `strategy/corporate_actions.py` — `evaluate_corporate_actions` (module 7)
- `strategy/trade_log.py` — `build_trade_record` (module 8, audit N+3 DEC-002)
- `strategy/portfolio_engine.py` — `build_portfolio_state`, `select_orders` (module 9)
- `data/providers.py` — via DataFeeder (audit N+3 DEC-004)
- `strategy/types.py` — `PendingOrder`, `TradeRecord`, `TradeEvent`, etc. (existant)
- `strategy/config.py` — `StrategyConfig` (extension : `BacktestConfig` à ajouter, voir RUN-Q12)
**Pas de dépendance sur** : `backtest/output.py` (module 12 futur — voir RUN-Q15), aucun module Phase 4-5.
**Auteurs spec** : Claude Strategist + Jean-Yves
**Date Round 1** : 10 mai 2026 (post-clôture session N+3 audits, début N+4)
**HEAD agent attendu** : `<HEAD post-DEC-006 + handoff + charte>` (probable `372118d` + commit ce brief)

---

## 1. Objectif

Implémenter le **backtest engine** : `run_backtest(config) → BacktestResult` qui exécute la stratégie SHL-US v1.1 sur 5 ans d'historique S&P 500 + Nasdaq 100, en orchestrant les modules 1-10 dans le bon ordre temporel.

**Contrats** :
1. Boucle event-driven jour par jour (B4.1, B4.2 du design).
2. Warm-up 1 an strict ; signaux effectifs à compter du **2021-01-01** (B4.3).
3. Ordre intra-journée **non-négociable** : (1) OPEN exécution PendingOrders, (2) DAILY CLOSE update positions, (3) WEEKLY CLOSE si vendredi (trailing + portfolio engine).
4. Univers **figé en début de run** (snapshot Wikipedia daté à `start_date`, biais de survie accepté Phase 3 — IDEA-001).
5. Calendrier **inferred from data** (B4.5 ; pandas_market_calendars en réserve IDEA-021 Phase 4).
6. **Déterminisme strict** : 2 runs avec mêmes inputs → mêmes records (DB11). Tie-break aléatoire seedé via `portfolio_engine`.
7. **Tickers manquants / delisted** : skip avec log warning, exit `EXIT_DELISTING` après 5 jours sans data (DB3).
8. **End-of-backtest cleanup** : positions encore ouvertes → records `END_OF_BACKTEST` au close du dernier jour (DB10).
9. Performance cible < 30 minutes pour 5 ans × ~600 tickers (B4.6).
10. Tous les outputs en mémoire (B4.7), sérialisation = module 12 futur (voir RUN-Q15).

---

## 2. Décisions verrouillées (rappel design v1.0)

| ID | Décision | Source |
|---|---|---|
| **B4.1** | Mode hybride event-driven + vectorisation interne | design §3 |
| **B4.2** | Step = 1 jour de bourse | design §3 |
| **B4.3** | Warm-up 1 an strict (signal effectif 2021-01-01) | design §4 |
| **B4.4** | Tickers incomplets : skip avec log warning | design §10 |
| **B4.5** | Calendrier inferred from yfinance data | design §10 (cf. IDEA-021 Phase 4) |
| **B4.6** | Cible perf < 30 min pour 5 ans × 600 tickers | design §10 |
| **B4.7** | Outputs en mémoire + sérialisation finale (module 12) | design §10 |
| **DB1-DB11** | Cas extrêmes documentés | design §7 |

---

## 3. API publique

### 3.1 Fonction principale

```python
def run_backtest(config: BacktestConfig) -> BacktestResult: ...
```

**Pré-conditions** :
- `config.start_date <= config.end_date`.
- `config.warm_up_years >= 1` (B4.3 minimum).
- `config.universe` non vide.
- `config.strategy: StrategyConfig` valide (validators Pydantic ont passé).

**Post-conditions** :
- `result.records` : liste complète de `TradeRecord` (executed + cancelled + END_OF_BACKTEST).
- `result.events` : liste complète de `TradeEvent` enrichis (lossless 1-for-1 par trade).
- `result.metadata.run_id` : uuid4 string unique.
- Aucune position ouverte non clôturée (END_OF_BACKTEST garantit cleanup).
- 2 runs avec même `config` (incluant `selection_seed`) → mêmes records (DB11).

**Raises** :
- `ValueError` si pré-condition violée (catch précoce pour ne pas démarrer une simulation de 30 minutes qui crashera à mi-chemin).
- `RuntimeError` si tooling externe échoue de façon non-récupérable (yfinance API down après retries exhausted, FX rate fetch failed, etc.).

### 3.2 Types nouveaux à ajouter dans `strategy/types.py` (ou nouveau `backtest/types.py` — voir RUN-Q5)

```python
@dataclass(frozen=True, slots=True)
class BacktestConfig:
    start_date: date
    end_date: date
    warm_up_years: int               # default 1 (B4.3)
    universe_source: str              # path ou ticker list literal
    strategy: StrategyConfig
    portfolio: PortfolioConfig
    log_level: Literal["DEBUG", "MEDIUM", "WARNING"]
    selection_seed: int                # cohérent portfolio_engine INV-P4
    output_dir: Path | None            # None = pas de sérialisation, juste in-memory

@dataclass(frozen=True, slots=True)
class BacktestMetadata:
    run_id: str                        # uuid4 string
    config_hash: str                   # SHA256 de la config sérialisée
    universe_snapshot_date: date
    universe_size: int
    start_date: date
    end_date: date
    started_at: datetime               # UTC
    completed_at: datetime             # UTC
    duration_seconds: float
    n_trades_total: int
    n_trades_executed: int
    n_trades_cancelled: int
    n_trades_end_of_backtest: int

@dataclass(frozen=True, slots=True)
class BacktestResult:
    records: tuple[TradeRecord, ...]   # tuple frozen
    events: tuple[TradeEvent, ...]     # tuple frozen
    metadata: BacktestMetadata
```

### 3.3 Type interne `Trade` (vivant pendant la boucle)

Le runner manipule des "trades vivants" (en cours d'exécution). Voir **RUN-Q1** : reuse `(TradeContext, TradeState)` tuple OR créer wrapper `Trade(ctx, state, events_so_far)` dataclass mutable ?

---

## 4. Algorithme principal (récap design §3.1)

Voir `docs/backtest_engine_design.md` §3.1 pseudo-code. Ordre d'évaluation **non-négociable** :

```
For each current_date in effective_dates:
  1. OPEN
     - Execute pending_orders (lundi exec des signaux vendredi)
     - On bar missing → CANCELLED_NO_BAR record
     - On reject → CANCELLED + reason record
     - On execute → ajout à open_trades + emit TradeEvent ORDER_EXECUTED
  2. DAILY CLOSE
     - For each open_trade:
       a. Corporate actions check (split → apply, exit forced → close + remove)
       b. State machine update_position_daily → si CLOSED → close + remove
  3. WEEKLY CLOSE (si current_date in clock.fridays):
     a. Trailing weekly update (positions encore ouvertes en P4)
     b. Génération signaux : for ticker in universe → filters A/B/C/D + score
     c. Portfolio engine select_orders → pending_orders pour lundi
     d. FX rate fetch (yfinance EUR/USD) ; si None → CANCELLED_NO_FX (Q4 FAIL-CLOSED)

End-of-backtest:
  - For each remaining open_trade → record END_OF_BACKTEST avec close last_date
```

---

## 5. Cas extrêmes (design §7) → mapping tests

| ID | Cas | Test attendu |
|---|---|---|
| **DB1** | Premier vendredi période effective | `test_db1_first_effective_friday_generates_pending_orders` |
| **DB2** | Ticker IPO 2022 | `test_db2_ipo_ticker_evaluable_after_local_warmup` |
| **DB3** | Ticker delisted en cours | `test_db3_delisted_position_force_exit_after_5_days` |
| **DB4** | Lundi férié US | `test_db4_holiday_monday_pending_executes_tuesday` |
| **DB5** | Vendredi férié US | `test_db5_holiday_friday_no_weekly_close` |
| **DB6** | Holiday-only week | `test_db6_holiday_only_week_natural_skip` |
| **DB7** | Crash COVID mars 2020 | `test_db7_warmup_period_no_signal_during_crash` |
| **DB8** | Univers Wikipedia changes pendant run | `test_db8_universe_snapshot_frozen` |
| **DB9** | yfinance fails 1 jour 1 ticker | `test_db9_missing_bar_logs_warning_no_crash` |
| **DB10** | 4 positions ouvertes en fin | `test_db10_end_of_backtest_closes_remaining` |
| **DB11** | 2 runs config identique | `test_db11_determinism_same_config_same_records` |

Plus tests structurels :
- `test_warm_up_no_signal_before_2021_01_01`
- `test_pending_orders_execute_in_friday_to_monday_order`
- `test_open_close_ordering_intra_day_non_negotiable`
- `test_fx_rate_none_cancels_all_pending_with_reason_no_fx`

---

## 6. Open questions Round 1 (RUN-Q1..15)

À clarifier avec Strategist + Jean-Yves AVANT implémentation. Le Trader répond Round 2 dans son rapport pre-code review.

### RUN-Q1 — Type interne `Trade` vivant

**Question** : pendant la boucle, comment représenter un trade en cours ? Options :
- **A.** Tuple `(ticker, ctx: TradeContext, state: TradeState, events: list[StateMachineEvent])` mutable — léger, reuse types existants.
- **B.** Dataclass `Trade(ticker, ctx, state, events)` mutable (`@dataclass(slots=True)`, **pas frozen** car state évolue) — plus typé, plus self-documenting.
- **C.** Class `Trade` avec méthodes (`update_daily()`, `update_weekly()`) — anti-pattern Phase 3b (modules tous fonctionnels purs).

**Reco Strategist** : **B** (dataclass mutable). Pas de méthode (cohérent #fonctionnel pur), mais auto-documenté. Le `BacktestResult` final ne contient que des `TradeRecord` immutables ; `Trade` reste interne au runner.

### RUN-Q2 — `pending_orders` lifecycle

**Question** : `pending_orders` produit le vendredi soir, exécuté le lundi matin. Comment représenter cette accumulation ?
- Liste mutable `pending_orders: list[PendingOrder]` réinitialisée à `[]` après l'exécution lundi ? Cohérent design §3.1 ligne 127.

**Reco Strategist** : OUI, exactement comme dans le design. Liste réinitialisée chaque lundi après tentative d'exécution complète.

### RUN-Q3 — Niveau log `MISSING_BAR_HOLD`

**Question** : design §5.5 dit "log warning" pour bar manquante sur position ouverte. Trade_log convention (DEC-002) supporte LEVEL `DEBUG`/`MEDIUM`/`WARNING`. Lequel ?

**Reco Strategist** : **WARNING** (niveau MEDIUM dans la convention `BacktestConfig.log_level`). Une bar manquante est anormal mais récupérable — pas DEBUG (trop bas), pas ERROR (pas bloquant).

### RUN-Q4 — Run identification

**Question** : `run_id` = uuid4 ? OR `config_hash + started_at` ? OR les deux ?

**Reco Strategist** : `run_id = uuid4()` strictement. `config_hash` séparé dans metadata pour permettre comparaison de runs ayant la même config (équivalence sémantique) sans confusion avec l'identité (uuid). Cohérent `BacktestMetadata` design §6.

### RUN-Q5 — Localisation `BacktestConfig` / `BacktestResult` / `BacktestMetadata`

**Question** : ajouter dans `strategy/types.py` (existant, gros) OU créer `backtest/types.py` ?

**Reco Strategist** : **`backtest/types.py`** nouveau. Sépare la partie backtest (orchestrateur) du reste (modules métier 1-10). Cohérent l'architecture en couches (design §2).

### RUN-Q6 — `warm_up_years` config

**Question** : hardcode 1 (B4.3) ou param config ?

**Reco Strategist** : param `BacktestConfig.warm_up_years: int = 1`. Default = 1, override possible pour tests (warm_up=0 sur fixtures synthétiques courtes). Validator `>= 0` (admet warm_up=0 pour tests, mais default reste 1).

### RUN-Q7 — End-of-backtest exit price

**Question** : last close du `last_date` OR `bar.open` du `last_date+1` (impossible) OR `state.last_known_close` ?

**Reco Strategist** : `bar.close` du `last_date` si bar disponible, sinon `trade.state.last_known_close` (fallback). Cohérent design §3.1 lignes 204-208.

### RUN-Q8 — `trading_dates` inferred

**Question** : union de toutes les dates où ≥ 1 ticker univers a une bar OU intersection (toutes les dates où TOUS les tickers ont une bar) ?

**Reco Strategist** : **union** (design §5.1 / §5.2.4). Une date où seulement 50/600 tickers ont des bars reste un trading day (les 550 autres sont en IPO future ou delisted ; le runner les skippera naturellement via `bar_at(...) → None`).

### RUN-Q9 — Performance : cache `weekly_history` par ticker

**Question** : `data_feeder.weekly_history(ticker, current_date)` est appelé en boucle (jusqu'à 600 tickers × ~250 vendredis = 150k appels). Le cache existe déjà dans `DataFeeder` (cf. module 10) ?

**Reco Strategist** : **OUI**, le cache est déjà dans `DataFeeder` module 10. Le runner ne doit pas re-implémenter de cache. Si performance < 30 min n'est pas atteinte (B4.6), profiler avant d'optimiser.

### RUN-Q10 — Logging integration

**Question** : utiliser `loguru.logger` central (cf. `utils/logging.py`, audit N+3 DEC-006) ou DI ?

**Reco Strategist** : **`loguru.logger`** central. Le runner appelle `from trader_bot.utils.logging import logger` (convention modules 1-10). DI inutile ici.

### RUN-Q11 — Univers snapshot Wikipedia

**Question** : où lire le snapshot ? Module `data/universe.py` existe-t-il ? Sinon, **STOP escalation Strategist** — c'est une dépendance manquante.

**Reco Strategist** : à VÉRIFIER en pre-code review §1 du Round 2. Si module manquant, reporter dans `bridge/inbox-strategist.md` — Strategist arbitrera (création stub ou découpage du brief).

### RUN-Q12 — Configuration YAML extension

**Question** : nouvelle section `backtest:` dans `configs/strategy_shl_us_v1.1.yaml` (interdit modification YAML existant — DEC-001 à DEC-005 verrouillent paramètres) OR nouveau fichier `configs/backtest.yaml` ?

**Reco Strategist** : **nouveau fichier `configs/backtest.yaml`**. La section `backtest:` (start/end dates, warm_up, log_level, output_dir, performance_target) n'est pas un paramètre stratégique au sens SHL-US v1.1 — c'est une config opérationnelle. Séparation propre.

⚠️ **Modification `configs/strategy_shl_us_v1.1.yaml` interdite** : aucun paramètre métier (filtres / score / portfolio / regimes) ne change avec ce module.

### RUN-Q13 — Run-time error handling

**Question** : try/except global autour de la boucle ? Catch-all et log + `BacktestResult` partiel ? OU laisser crasher pour fail-fast ?

**Reco Strategist** : **fail-fast** (laisser crasher) pour les erreurs structurelles (bug logique, type mismatch). Try/except local **uniquement** pour les erreurs externes documentées (yfinance fetch fail → retry then RuntimeError). Pas de `BacktestResult` partiel — si la boucle crashe, on relance.

### RUN-Q14 — Determinism seed

**Question** : `BacktestConfig.selection_seed` propagé tel quel à `portfolio_engine.select_orders` (qui le consomme via `random.Random(seed)`) ?

**Reco Strategist** : **OUI exactement**. Cohérent INV-P4 portfolio_engine. 2 runs avec même `selection_seed` → tie-breaks identiques → records identiques. Test `test_db11_determinism` doit valider.

### RUN-Q15 — Module 12 (`backtest/output.py`) absence

**Question** : si module 12 pas encore livré, runner doit-il livrer une API stub `serialize_result(result, output_dir)` ?

**Reco Strategist** : **NON**. Le runner produit `BacktestResult` en mémoire (B4.7). La sérialisation est le scope de **module 12** (à briefer en N+5). En attendant, `BacktestConfig.output_dir` est documenté mais ignoré par le runner v1.0 ; un test smoke en intégration validera juste la production de `result.records` non-vide.

---

## 7. Tests attendus

### 7.1 Test files

```
tests/backtest/test_runner.py            ← cibles DB1-DB11 + structurels
tests/backtest/test_runner_integration.py ← mini-backtest 3 tickers / 6 mois
tests/backtest/test_determinism.py        ← DB11 seul, 2 runs identiques
```

### 7.2 Tests unitaires structurels (≥ 90 % coverage)

- `test_warm_up_no_signal_before_<warm_up_end>` (B4.3).
- `test_open_then_daily_then_weekly_intra_day_order` (boucle §3.2 non-négociable).
- `test_pending_orders_friday_to_monday_lifecycle` (RUN-Q2).
- `test_friday_holiday_skips_weekly_close` (DB5).
- `test_fx_none_cancels_all_pending_with_reason_no_fx` (Q4 FAIL-CLOSED).
- `test_missing_bar_logs_warning_does_not_crash` (DB9).
- `test_split_applied_intra_trade_via_corporate_actions` (DB-CA).
- `test_end_of_backtest_records_remaining_open_positions` (DB10).
- `test_run_id_unique_per_run` (RUN-Q4).
- `test_config_hash_stable_for_identical_config` (RUN-Q4).

### 7.3 Test integration mini-backtest

```python
def test_mini_backtest_3_tickers_6_months_produces_records():
    """AAPL, MSFT, GOOG over 2024-01-01 → 2024-06-30 should produce
    >= 1 complete trade record with coherent fields."""
```

### 7.4 Test determinism (DB11)

```python
def test_db11_two_runs_same_config_produce_identical_records():
    """Run #1 and Run #2 with same BacktestConfig (incl. selection_seed)
    must produce identical result.records (tuple equality)."""
```

### 7.5 Coverage cible (engagement #6)

≥ 90 % combiné stmt+branch sur `src/trader_bot/backtest/runner.py`. Si plateau résiduel Bucket D :
- Probable sur les guards défensifs (`if open_trades:`, `if pending_orders:`).
- Possible sur les chemins `try/except` de retry yfinance (déjà couvert par module 4 audit).
- À justifier §7-D du rapport audit post-code livré (cf. convention N+3 audits).

---

## 8. Conventions Phase 3b (engagements)

- **#1 symbolique** : briefs sans invention de fixtures. Pour ce brief, les ticker AAPL/MSFT/GOOG mentionnés dans test integration §7.3 sont des **données réelles existantes** dans `tests/fixtures/` (audits N+3 ont confirmé).
- **#2 anti-monotonicité** : les conditions composées (`bar is None`, `is_friday and ...`) doivent être exercées des deux côtés.
- **#3 types exhaustifs** : `BacktestConfig`, `BacktestResult`, `BacktestMetadata` complètement typés. `Trade` interne aussi (RUN-Q1). Optional explicite partout.
- **#4 cohérence interne du brief** : ce brief référence le design v1.0 verrouillé. Toute incohérence apparente entre design et brief → STOP escalation.
- **#4-bis cohérence brief↔code** :
  - Vérifier en pre-code review Round 2 que tous les modules dépendants (1-10) exposent les API mentionnées §dépendances. Grep impératif sur chaque fonction citée.
  - Spécifiquement : `data/universe.py` (RUN-Q11) doit être vérifié — si absent, escalation.
- **#6 coverage report par module au handoff** : rapport coverage par fichier livré en handoff.

---

## 9. Interdits stricts

- ❌ Modifier `configs/strategy_shl_us_v1.1.yaml` (paramètres SHL-US v1.1 verrouillés). Nouveau fichier `configs/backtest.yaml` à la place (RUN-Q12).
- ❌ Modifier `src/trader_bot/strategy/{filters,pivot,levels,score,swing_lows,regimes,state_machine,exit_engine,order_engine,corporate_actions,trade_log,portfolio_engine}.py` ni `types.py` ni `config.py`. Si une extension est nécessaire (e.g. nouveau champ `BacktestContext`), STOP escalation Round 2.
- ❌ Modifier `src/trader_bot/backtest/{clock,data_feeder}.py` (modules 10 livrés, audit N+3 non fait sur eux mais hors scope ce brief).
- ❌ Modifier `src/trader_bot/data/{providers,cache,indicators}.py` (audit N+3 DEC-004 verrouille).
- ❌ Modifier `src/trader_bot/utils/logging.py` (audit N+3 DEC-006 verrouille).
- ❌ Implémenter `backtest/output.py` (module 12 futur, hors scope).
- ❌ Implémenter logique de **calcul de métriques** (Sharpe, drawdown, etc. — module 13 futur).
- ❌ Implémenter format de **rapport HTML/PDF/JSON** (module 14 futur).
- ❌ Inventer des cas-test ne reposant pas sur fixtures existantes (engagement #1).
- ❌ `git push` sans validation Jean-Yves (cf. **GF-1**, charte autonomie §4.3).
- ❌ Toute opération destructive Git (cf. **GF-1**).

---

## 10. Pre-flight Round 2 (avant écriture code)

L'agent Trader doit en Round 2 (rapport pre-code review) :

1. Confirmer HEAD = `<commit ce brief>`.
2. Grep #4-bis impératif sur chaque API citée §dépendances :
   - `evaluate_filter_a/b/c/d` dans `filters.py` ✓ existe (audit N+3 DEC-001).
   - `compute_score` dans `score.py` ✓ existe (audit N+3 DEC-005).
   - `compute_trade_levels` dans `levels.py` — vérifier signature + types retour.
   - `update_position_daily/weekly` dans `exit_engine.py` ✓ existe.
   - `evaluate_pending_order` dans `order_engine.py` ✓ existe.
   - `evaluate_corporate_actions` dans `corporate_actions.py` ✓ existe.
   - `build_trade_record` dans `trade_log.py` ✓ existe (audit N+3 DEC-002).
   - `build_portfolio_state`, `select_orders` dans `portfolio_engine.py` ✓ existe.
   - **`detect_pivot_horizontal`** dans `pivot.py` ✓ existe (audit N+3 DEC-003).
   - `Clock`, `DataFeeder` dans `backtest/` ✓ existe.
   - **`data/universe.py`** : ⚠️ existence à VÉRIFIER (RUN-Q11). Si absent → STOP escalation.
3. Répondre aux 15 RUN-Q1..15 avec acceptance/contre-proposition.
4. Lister les API qui retournent des types non encore présents dans `strategy/types.py` (e.g. si module 11 doit produire un nouveau type `BacktestEvent` distinct de `StateMachineEvent` / `TradeEvent`).
5. Estimer effort en cycles (S/M/L) et heures cible.
6. Signaler tout écart entre design v1.0 et réalité actuelle des modules livrés.

Le Round 2 est livré dans `bridge/inbox-strategist.md` AVANT toute écriture de code production. Strategist répond avec lock v1.1 si tout OK.

---

## 11. Livrable attendu

À l'issue de l'implémentation (Round 3 = exécution post-lock v1.1) :

1. **Code** :
   - `src/trader_bot/backtest/runner.py` — fonction `run_backtest`.
   - `src/trader_bot/backtest/types.py` — `BacktestConfig`, `BacktestResult`, `BacktestMetadata`, `Trade` interne (cf. RUN-Q5).
   - Extensions config si requises (à clarifier Round 2).
2. **Tests** :
   - `tests/backtest/test_runner.py`.
   - `tests/backtest/test_runner_integration.py`.
   - `tests/backtest/test_determinism.py`.
   - Coverage ≥ 90 % combiné.
3. **YAML** :
   - `configs/backtest.yaml` (nouveau, cf. RUN-Q12).
4. **Doc** :
   - Pas de doc auto-générée à ce stade (réservé module 14).
5. **Bridge** :
   - Append message court dans `bridge/inbox-strategist.md` avec verdict Round 3.
6. **Commits** (3 séparés, conformes convention modules 1-10) :
   - `feat(backtest): add types BacktestConfig/Result/Metadata`
   - `feat(backtest): implement runner v1.0 (orchestrateur 5 ans)`
   - `test(backtest): cover runner DB1-DB11 + integration + determinism`

---

## 12. Format Round 2 (rapport pre-code review attendu)

```
=== Round 2 — Pre-code review brief_backtest_runner_v1_0.md ===

§1 HEAD pré-code : <hash>
§2 Pre-flight grep #4-bis : <chacune des 13 API citées §dépendances + universe>
§3 Réponses RUN-Q1..15 : <agree / contre-proposition / question complémentaire>
§4 API à étendre : <liste>
§5 Effort estimé : <S/M/L + heures>
§6 Écarts design↔réalité : <0 ou liste>
§7 Verdict : READY / BLOQUÉ / RFC (Request For Clarification)
```

---

*Brief implémentation `backtest/runner.py` v1.0 rédigé par Claude Strategist
en Round 1 le 10 mai 2026 (post-clôture session N+3 audits, début N+4).
Discipline non-overlap : Trader répond Round 2 dans `bridge/inbox-strategist.md`,
Strategist lock v1.1 puis Trader Round 3 implémentation.*
