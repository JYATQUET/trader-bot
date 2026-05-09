# Phase 3b — Module 9 (`portfolio_engine.py`) — Mini-handoff post-livraison

**Date** : 4 mai 2026
**Statut** : Module 9 livré et validé. Suite Phase 3b prête pour module 10 (`backtest/clock.py` + `data_feeder.py`).
**Prérequis pour module 10** : ce document + `backtest_engine_design.md` + `state_machine_design.md` §3 + `phase_3b_handoff_intermediate_modules_1_5.md` + `brief_portfolio_engine_v1_1.md` (template récent).
**HEAD agent** : `8509e5f` (module 9 livré). Branche `claude/stoic-hawking-2b36ed`.
**Engagements stratège** : 5 actifs (#1, #2, #3, #4, #4-bis), validés sur **9 modules**.

---

## Périmètre session module 9

Session a couvert 3 rounds + livraison :

1. **Round 1** : 16 décisions architecturales lockées (POR-Q1..Q16)
2. **Round 2** : 8 sub-questions résolues + 1 décision structurante émergente (DEC-A `Signal/build_pending_orders`) + résolution IDEA-012
3. **Round 3** : rédaction brief v1.0 → pre-code review #4-bis (3 surfaces arbitrées) → cycle d'implémentation agent → brief v1.1 amendement post-livraison

---

## Décisions lockées Round 1 (POR-Q1 à POR-Q16)

| ID | Décision | Note |
|---|---|---|
| **POR-Q1** | Surface API single-call : `select_orders(pending, portfolio_state, config)` | Sélection multi-signaux intrinsèquement globale |
| **POR-Q2** | `PendingOrder` consommé tel quel (9 champs livrés module 6) | Vérifié grep #4-bis HEAD `3c8f387` |
| **POR-Q3** | Helper privé `_compute_proposed_qty` | R candidat (`pivot - stop_initial`) vs R réel order_engine (`bar.open - stop_initial`) |
| **POR-Q4** | Open positions input = `tuple[tuple[TradeContext, TradeState], ...]` + `last_close_provider: Mapping[str, float]` | Réutilise types vivants, zéro duplication |
| **POR-Q5** | `PortfolioConfig` Pydantic héritant `_BaseModel` | Cohérent `ExitEngineConfig` |
| **POR-Q6** | FX courant intégré dans `PortfolioState.fx_rate_usd_per_eur` | Pas de paramètre séparé |
| **POR-Q7** | Outputs typés : `AcceptedOrder` + `RejectionRecord` + `SelectionResult` + events tuple | Granularité diagnostic |
| **POR-Q8** | Events SCREAMING_SNAKE_CASE : `ORDER_ACCEPTED`, `ORDER_REJECTED` | Refactor IDEA-012 dans même cycle |
| **POR-Q9** | Attributs lowercase strict | Convention Phase 3b §6 |
| **POR-Q10** | Events tuple uniquement, `TradeRecord` produit par `trade_log` | SoC strict |
| **POR-Q11** | Sort by ticker en interne avant tie-break aléatoire | Déterminisme indépendant ordre d'entrée |
| **POR-Q12** | Iteration séquentielle `continue` (pas de break early) | Granularité diagnostic |
| **POR-Q13** | Comparaison `>` strict + `exposure_buffer_pct` config (default 0.0) | Plus prévisible que `math.isclose` |
| **POR-Q14** | `CANCELLED_NO_FX` upstream (runner). 3 motifs natifs : `POSITIONS_LIMIT, EXPOSURE_LIMIT, INSUFFICIENT_CAPITAL` | Module 9 assume validité FX upstream |
| **POR-Q15** | `build_portfolio_state(...)` helper public + orchestration runner | Module 9 fonctionnel pur |
| **POR-Q16** | Module fonctionnel pur (pas de classe `PortfolioEngine`) | Cohérent modules 4-7 |

---

## Décisions lockées Round 2 (R2-1 à R2-8 + DEC-A + IDEA-012)

| ID | Décision | Justification |
|---|---|---|
| **R2-1** | Casing : refactor IDEA-012 maintenant (option C) | Convention unique projet |
| **R2-2** | `RejectionRecord` typé (frozen+slots) | Granularité vs tuple-of-tuples |
| **R2-3 / DEC-A** | `Signal` type défini module 9 + `build_pending_orders` dans `portfolio_engine.py` | Cohérent docstring `PendingOrder` (types.py:474) |
| **R2-4** | `trade_id` non dans `PendingOrder`, généré par `trade_log` (cohérent module 8 livré) | Zéro touch sur types vivants |
| **R2-5** | Validator Pydantic INV-P1 via `@model_validator(mode='after')` | Pattern Pydantic v2 |
| **R2-6** | `exposure_buffer_pct` conservé v1.0 (default 0.0) | Ré-instructible Phase 3b si nécessaire |
| **R2-7** | 2 events portfolio_engine : `ORDER_ACCEPTED`, `ORDER_REJECTED` | Pattern module 6 (1 event lifecycle + reason payload) |
| **R2-8** | `RejectionReason` Literal préfixé `REJECTED_` | Distinguer sémantiquement `REJECTED_*` (vendredi) vs `CANCELLED_*` (lundi module 6) |
| **IDEA-012** | Fermée dans le commit module 9 | Refactor étendu 5 fichiers (cf §Pre-code review ci-dessous) |

---

## Pre-code review #4-bis Round 3 — 3 surfaces arbitrées

**Procédure `workflow_phase_3b.md` exécutée à la lettre.** L'agent a grep le code à HEAD `3c8f387` AVANT toute écriture, surfacé 3 divergences brief↔code, attendu arbitrages stratège, puis implémenté conforme aux arbitrages.

| Surface | Sévérité | Description | Arbitrage stratège |
|---|---|---|---|
| **#1** | CRITIQUE | Refactor IDEA-012 brief §10 sous-estimait périmètre 3 → 5 fichiers (`trade_log.py` + `test_trade_log.py` manquants). Sans ces 2 fichiers, casse 38 tests test_trade_log.py + `max_phase_reached` incorrect | **Option A** : étendre brief §10 (P-1 v1.1) |
| **#2** | MINEURE | `StrategyConfig.portfolio_rules` legacy existe déjà (catch-all dict pour clés YAML non-typées Phase 5 : `max_per_sector`, `drawdown_alerts`) | **Option α-1** : additif, légacy préservé (P-2 v1.1) |
| **#3** | TACITE | Imports `model_validator` (config.py) + `Mapping` (portfolio_engine.py) | Confirmé, ajoutés (P-3 v1.1) |

**Note méta** : 3ème fois consécutive (modules 6, 7, 9) qu'un brief stratège est amendé v1.0 → v1.1 post-livraison sur des corrections éditoriales pures. Pattern stable. Procédure `workflow_phase_3b.md` validée 4× (modules 6, 7, 8, 9).

---

## Décisions autonomes agent à la livraison (5)

Toutes documentées dans le rapport agent et intégrées brief v1.1 :

1. **Surfaces #4-bis arbitrées** (cf tableau ci-dessus, P-1 / P-2 / P-3 brief v1.1)
2. **`make_pending_order` default `stop_initial=80.0`** (R=20 au lieu de R=5) : R=5 + risk_budget 100€ + fx 1.06 + pivot ~$100 = qty ~19 → ~20 % exposition par signal → DP1 (8 signaux 6 slots) saturait l'exposition à 30 % avant les 6 slots. Cas POSITIONS_LIMIT non testable. Décision saine, documentée signature.
3. **`math.isnan(fx_rate_usd_per_eur)` defensive** dans `build_portfolio_state` : `NaN <= 0` retourne `False` silencieusement (Python float NaN comparison). Defense-in-depth cohérent POR-Q14 même si runner garantit upstream. **Amendement P-3 brief v1.1 §3.12**.
4. **Test Section 6.3 "INV-P1 at limit OK"** : 1.0 × 6 = 6.0 strictement OK (validator `> 6.0` strict, pas `>= 6.0`). Régression-defense pure.
5. **IDEA-012 entry rédigée directement comme CLOSED dans `IDEAS.md`** : l'idée n'avait jamais été ouverte explicitement (référencée dans briefs Round 1 module 7 et Round 1 module 9). Documentée maintenant avec contexte historique + résolution dans le même cycle.

---

## Architecture finale livrée module 9

### `strategy/types.py` (post-`8509e5f`)

```python
# NEW Phase 3b module 9 (6 dataclasses frozen+slots)
Signal                                     # 7 champs (filtres → portfolio)
PortfolioState                              # capital_ref + open_positions + fx + date
OpenPositionView                            # ticker + qty + last_close + market_value
AcceptedOrder                               # pending_order + qty_proposed + exposure + rank
RejectionRecord                             # pending_order + reason + cumul + qty
SelectionResult                             # accepted + rejected + events tuples
RejectionReason                             # Literal 3 valeurs

# StateMachineEventType cumul Phase 3b modules 4-5-6-7-8-9 (19 valeurs SCREAMING)
"R1_HIT", "BE_TRAVERSED", "R2_HIT",
"STOP_PHYSICAL_PLACED", "STOP_PHYSICAL_UPDATED", "EXIT_STOP_PHYSICAL",     # mod4
"REGIME_ENTERED", "REGIME_CHANGED",
"MENTAL_STOP_UPDATED", "EXIT_DORMANT",                                      # mod5
"ORDER_EXECUTED", "ORDER_CANCELLED",                                        # mod6 (post IDEA-012)
"SPLIT_APPLIED", "FORCED_EXIT_EARNINGS",
"FORCED_EXIT_DELISTED", "DIVIDEND_RECORDED",                                # mod7
"END_OF_BACKTEST",                                                          # mod8
"ORDER_ACCEPTED", "ORDER_REJECTED",                                         # mod9 NEW
```

### `strategy/config.py` (post-`8509e5f`)

```python
# NEW Pydantic Config
class PortfolioConfig(_BaseModel):
    initial_capital_eur: float = Field(default=10000.0, gt=0)
    max_positions: int = Field(default=6, ge=1, le=20)
    max_exposure_pct: float = Field(default=30.0, gt=0, le=100)
    risk_per_trade_pct: float = Field(default=1.0, gt=0, le=10)
    selection_seed: int = Field(default=42, ge=0)
    exposure_buffer_pct: float = Field(default=0.0, ge=0.0, le=10.0)

    @model_validator(mode='after')
    def _check_inv_p1(self) -> 'PortfolioConfig': ...   # strict `> 6.0`

# Extension StrategyConfig (additif, portfolio_rules legacy préservé)
class StrategyConfig(_BaseModel):
    # ... existing ...
    portfolio: PortfolioConfig = PortfolioConfig()           # NEW
    portfolio_rules: dict[str, Any] = Field(default_factory=dict)   # LEGACY préservé
```

### `strategy/portfolio_engine.py` (NEW commit `8509e5f`)

```python
# 3 fonctions publiques (module pur, no I/O, no logging)
build_portfolio_state(open_trades, last_close_provider, fx_rate, valuation_date, capital) -> PortfolioState
build_pending_orders(signals, portfolio_state, config) -> tuple[PendingOrder, ...]
select_orders(pending, portfolio_state, config) -> SelectionResult

# 3 helpers privés
_compute_proposed_qty(risk_budget_eur, r_candidate_usd, fx_rate) -> int
_make_accepted_event(accepted, cumul, state) -> StateMachineEvent
_make_rejected_event(order, rec, state) -> StateMachineEvent
```

### Refactor IDEA-012 livré (5 fichiers, commit `4fde0e2`)

```
src/trader_bot/strategy/types.py            # Literal + docstring
src/trader_bot/strategy/order_engine.py     # event_type + comment
src/trader_bot/strategy/trade_log.py        # _PHASE_TRANSITIONS dict key + docstring
tests/strategy/test_order_engine.py         # ~7 occurrences
tests/strategy/test_trade_log.py            # ~26 occurrences
```

---

## Bilan tests Phase 3b module 9

| Catégorie | Compte |
|---|---|
| Baseline modules 1-8 + earnings | 412 |
| Module 9 portfolio_engine NEW | 64 |
| **Total cumul Phase 3b** | **476** |
| Régressions cumulées | **0** |
| Coverage `portfolio_engine.py` | ≥ 95 % par inspection manuelle |
| ruff check | propre (projet entier) |

**Sections tests module 9** :
- Section 1 : `build_portfolio_state` (8 tests)
- Section 2 : `build_pending_orders` (7 tests)
- Section 3 : DP1-DP14 design (14 tests)
- Section 4 : cas nominaux (7 tests)
- Section 5 : tie-break aléatoire (6 tests)
- Section 6 : validators Pydantic (7 tests)
- Section 7 : refactor IDEA-012 non-régression (5 tests)
- Section 8 : bonus structuraux (6 tests + 4 bonus livraison)

---

## Engagements stratège — bilan Phase 3b modules 1-9

5 engagements actifs, validés sur 9 modules consécutifs :

| ID | Engagement | Statut module 9 | Cumul modules 1-9 |
|---|---|---|---|
| **#1** | Briefs symboliques | ✓ | 9/9 |
| **#2** | Anti-monotonicité conditions composées | N/A (pas de conditions composées) | 9/9 (4 N/A) |
| **#3** | Types exhaustifs glossaire brief | ✓ | 9/9 |
| **#4** | Cohérence interne brief | ✓ (4 incohérences corrigées en relecture) | 9/9 |
| **#4-bis** | Cohérence brief ↔ code livré (pre-code review) | ✓ (3 surfaces arbitrées) | 4/4 (modules 6-7-8-9) |

**Dérives bloquées avant code (cumul Phase 3b)** : 16 conflits surfacés et arbitrés AVANT code (13 modules 1-7 + 3 module 9), **0 régression silencieuse**.

**Procédure `workflow_phase_3b.md`** : validée 4 fois consécutives (6, 7, 8, 9). Convention robuste pour modules 10-14 restants.

---

## IDEAs ouvertes / fermées

### Fermée module 9

| ID | Titre | Référence fermeture |
|---|---|---|
| **IDEA-012** | Relooking events module 6 SCREAMING_SNAKE | Commits `4fde0e2` (Cycle 1 refactor) + `8509e5f`, IDEAS.md CLOSED |

### Restées ouvertes (à reporter / suivre)

| ID | Titre | Phase de validation |
|---|---|---|
| **IDEA-008** | Tooling debt — worktree + editable install | Permanent fix planifié post-Phase 3b |
| **IDEA-009** | Coverage tooling — numpy import broken Py3.12/Win | À résoudre avant module 11 |
| **IDEA-010** | Merger/Acquisition support | Phase 3, post-V1 |
| **IDEA-011** | Spinoff support | Phase 3, post-V1 |
| **IDEA-cleanup-portfolio-rules** | Cleanup `portfolio_rules` legacy quand sous-clés Phase 5 typées | À ouvrir, post-Phase 5 |

---

## Roadmap modules restants Phase 3b (10-14)

| Module | Périmètre | Estimation | Statut |
|---|---|---|---|
| **10 — `backtest/clock.py` + `data_feeder.py`** | **3 horloges (daily/weekly/pre-open) + feeder OHLCV par ticker. Bloc 4 design — B4.1 à B4.7** | **12-18 échanges** | **À DÉMARRER (prochaine conversation)** |
| 11 — `backtest/runner.py` | Orchestration boucle complète. Consomme tous les modules précédents | 25-35 | Attente |
| 12 — `backtest/output.py` | Persistence trades + events + state final pour reporting | 8-12 | Attente |
| 13 — `reporting/metrics.py` + `regimes_analysis.py` + `equity_curve.py` | Calculs métriques (Sharpe, PF, MaxDD, win rate by regime) | 20-30 | Attente |
| 14 — `reporting/html_report.py` + `pdf_export.py` + `json_export.py` | Outputs Plotly, weasyprint, JSONL | 20-25 | Attente |

**Cumul restant 10-14** : ~85-120 échanges.
**Calendrier indicatif** : module 10 mai 2026, modules 11-12 mai-juin, modules 13-14 fin juin, premier backtest tournant mi-juin / début juillet 2026.

**Avance vs estimation initiale** : modules 1-9 livrés en ~3-5 jours calendaires (vs estimation initiale 4-6 semaines pour modules 1-8). Avance significative, marge confortable sur le calendrier mi-juin pour le premier backtest tournant.

---

## Démarrage module 10 — nouvelle conversation

### Contexte à charger en début de conversation module 10

Documents project knowledge à consulter prioritairement :

1. **`phase_3b_module_9_handoff.md`** (ce document) — état post-livraison module 9, conventions consolidées
2. `backtest_engine_design.md` — Bloc 4 design Phase 3 origine (B4.1 à B4.7)
3. `state_machine_design.md` §3 — les 3 horloges (daily / weekly / pre-open)
4. `phase_3b_handoff_intermediate_modules_1_5.md` — conventions Phase 3b générales
5. `brief_portfolio_engine_v1_1.md` — template récent post-livraison (structure brief référence)

### Garde-fous Round 1 module 10

- Module 10 = **infrastructure orchestration temporelle** + **feeder OHLCV** (data plane). Distinct de modules 4-9 qui sont stratégie pure.
- 3 horloges = signal weekly (vendredi close), exécution lundi (open), évaluation daily (intra-week pour stops/targets).
- Module pur ou avec état minimal selon design (à instruire Round 1).
- Pas d'I/O fichier dans clock (logique pure). Feeder OHLCV peut avoir cache local.
- Niveau MEDIUM standard, DEBUG optionnel (B2.5).

### Ce que doit faire le stratège (Round 1 module 10)

1. Lire ce handoff + handoff modules 1-5 + `backtest_engine_design.md` Bloc 4
2. Identifier les ambiguïtés architecturales sur clock + feeder
3. Round 1 questions à locker (estimation 8-12 questions vu la complexité moyenne du module)
4. Brief consolidé après validation

### Ce que doit faire l'agent à la nouvelle conversation

L'agent reprend à zéro côté contexte mais :
- Repo `dev/trader-bot` à `8509e5f` (476 tests verts, modules 1-9 + earnings livrés)
- Code testable directement (`PYTHONPATH=$PWD/src pytest`)
- Types stables (`strategy/types.py` ~22 types frozen+slots après module 9)
- Helpers prêts à être consommés

### Engagements stratège à maintenir module 10

Les 5 engagements actifs (1, 2, 3, 4, 4-bis) restent obligatoires. **Pas de régression sur la discipline acquise**.

### Premier message suggéré pour Jean-Yves

```
Phase 3b. Modules 1-9 livrés (9/14, 476 tests verts, HEAD 8509e5f).
On démarre module 10 — backtest/clock.py + data_feeder.py.

C'est le module orchestration temporelle (3 horloges daily/weekly/pre-open
+ feeder OHLCV par ticker). Estim 12-18 échanges (handoff §7).
Périmètre : Bloc 4 backtest engine — B4.1 à B4.7.

Documents project knowledge à consulter en priorité :
- backtest_engine_design.md (Bloc 4 design Phase 3 origine)
- state_machine_design.md §3 (les 3 horloges)
- phase_3b_module_9_handoff.md (mini-handoff post-livraison module 9)
- phase_3b_handoff_intermediate_modules_1_5.md (conventions Phase 3b)
- brief_portfolio_engine_v1_1.md (template récent post-livraison)

HEAD attendu : 8509e5f (post module 9).

Engagements stratège à maintenir (5, validés sur 9 modules) :
  #1 Briefs symboliques
  #2 Anti-monotonicité conditions composées
  #3 Types exhaustifs glossaire brief
  #4 Cohérence interne brief
  #4-bis Cohérence brief ↔ code livré (pre-code review agent)

Démarre par le brief Round 1 — questions architecturales à locker
sur la spec backtest engine clock + feeder.
```

---

## Action latente — fiscaliste belge

Email Gilles Dumont (ddj & Partners) du 4 mai 2026 confirme que l'objet social PRIMAS permet le trading sans modification de statuts (article c néerlandais : *"het beheer en de valorisatie van alle verhandelbare waardepapieren, aandelen, obligaties, staatsfondsen"*). Économie ~1000€ (acte notarié évité).

**Suivi à programmer juin-juillet 2026** : email follow-up à Gilles sur le **traitement fiscal** spécifique (plus-values SRL, requalification accessoire vs principale, withholding tax US, frais broker IBKR déductibles, obligations comptables). Cohérent calendrier handoff. Pas un blocker module 10.

---

*Mini-handoff généré conjointement par Claude Strategist et Jean-Yves le 4 mai 2026. Round 1 → 16 décisions architecturales (POR-Q1..Q16). Round 2 → 8 sub-questions résolues + DEC-A `Signal/build_pending_orders` + IDEA-012 résolue. Round 3 → brief v1.0 livré, pre-code review #4-bis avec 3 surfaces arbitrées (1 critique, 1 mineure, 1 tacit), 2 commits livrables (`4fde0e2` refactor IDEA-012 sur 5 fichiers + `8509e5f` module 9 sur 6 fichiers, 1567 lignes), 64 nouveaux tests verts, 476 / 476 cumul, IDEA-012 fermée dans IDEAS.md, brief v1.1 amendé post-livraison (P-1 à P-4). Suite Phase 3b prête pour module 10 (`backtest/clock.py` + `data_feeder.py`, 12-18 échanges).*
