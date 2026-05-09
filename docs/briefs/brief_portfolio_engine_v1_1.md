# Brief implémentation — `strategy/portfolio_engine.py` (v1.1)

**Module** : `strategy/portfolio_engine.py`
**Phase** : 3b — module 9 (chef d'orchestre vendredi soir : matérialisation `PendingOrder` + sélection multi-signaux + check exposition globale)
**Source spec** : `docs/portfolio_engine_design.md` (Phase 3 v1.0 lock) + Round 1 + Round 2 module 9 + ce brief
**Source formation** : [Source: Money_management___journal_de_trading__Fond_Blanc_.pdf] (sizing 1R / 1 % capital), [Source: Sizer_le_R_le_Stop_loss_et_la_zone_entree_max__Fond_Blanc_.pdf] (cohérence avec module 6 ORD-Q5)
**Tests cibles** : `tests/strategy/test_portfolio_engine.py`
**Coverage cible** : ≥ 90 %
**Auteurs spec** : Claude Strategist + Jean-Yves
**Date lock v1.0** : 4 mai 2026
**Date amendement v1.1** : 4 mai 2026 (corrections post-livraison)
**Statut implémentation** : ✅ Livré commits `4fde0e2` (refactor IDEA-012) + `8509e5f` (module 9), 476 tests verts (= 412 baseline + 64 portfolio_engine), zéro régression, ruff propre

---

## Changelog v1.0 → v1.1

Corrections éditoriales appliquées suite à pre-code review #4-bis et livraison du code (procédure `workflow_phase_3b.md`). Aucune décision POR-Q ou R2-Q modifiée. Le code livré (commits `4fde0e2` + `8509e5f`) suit la v1.1.

1. **P-1 (CRITIQUE) — §10 périmètre refactor IDEA-012 étendu 3 → 5 fichiers** : le brief v1.0 listait 3 fichiers à modifier (`types.py`, `order_engine.py`, `tests/test_order_engine.py`). Le pre-code review #4-bis a surfacé 2 fichiers manquants où `"order_executed"` / `"order_cancelled"` apparaissaient en string literal :
   - `src/trader_bot/strategy/trade_log.py` : clé du dict `_PHASE_TRANSITIONS["order_executed"]` + docstring (l. 83 + 449)
   - `tests/strategy/test_trade_log.py` : ~26 occurrences (factory `make_event` + assertions sur `event_type`)
   
   Sans ces 2 fichiers, le rename aurait cassé 38 tests `test_trade_log.py` en cascade et produit `max_phase_reached` incorrect dans tous les `TradeRecord` EXECUTED. **Volume total Cycle 1** : ~40 lignes rename mécanique sur 5 fichiers.

2. **P-2 (MINEURE) — §3.11 coexistence avec `StrategyConfig.portfolio_rules` legacy** : le brief v1.0 ne mentionnait pas que `StrategyConfig` contient déjà un champ `portfolio_rules: dict[str, Any]` (legacy catch-all pour les clés YAML non encore typées : `max_per_sector`, `drawdown_alerts` Phase 5). Décision Round 2 (Option α-1, additif) : **garder `portfolio_rules` legacy** + **ajouter `portfolio: PortfolioConfig`** en parallèle. Segments YAML disjoints, duplication innocue de `max_positions=6`, `max_total_exposure_pct: 0.85` legacy non consommé par module 9.

3. **P-3 (MINEURE) — §3.12 docstring `build_portfolio_state` : `Raises ValueError` étendu** : décision autonome agent ajoutée à la livraison. `build_portfolio_state` détecte explicitement `math.isnan(fx_rate_usd_per_eur)` et lève `ValueError`. Raison technique : `NaN <= 0` retourne `False` silencieusement (Python float NaN comparison), donc le check trivial `<= 0` ne capture pas NaN. Defense-in-depth cohérent POR-Q14 même si le brief v1.0 assumait que le runner module 11 garantit la validité.

4. **P-4 (MINEURE) — §7 Section 1 test 5 reformulé** : test "fx_rate=0.0 → ValueError" élargi à "fx_rate ∈ {0.0, NaN, négatif} → ValueError". Cohérent avec P-3.

**Note méta** : 3ème fois consécutive (modules 6, 7, 9) qu'un brief stratège est amendé v1.0 → v1.1 post-livraison sur des corrections éditoriales pures. Pattern stable, procédure `workflow_phase_3b.md` validée 4× (modules 6, 7, 8, 9).

---

## 1. Objectif

Implémenter la **couche portefeuille hebdomadaire** : à chaque évaluation vendredi close, matérialiser les `PendingOrder` à partir des signaux validés par les filtres Phase 2, puis sélectionner ceux qui seront effectivement transmis à l'`order_engine` lundi matin, en respectant les hard limits portfolio (max_positions, max_exposure).

**Contrats** :
1. Module **pur** (no I/O, no logging, events tuple dans le résultat). Convention Phase 3b stricte.
2. Décisions **déterministes** sous `selection_seed` (INV-P4). Tie-break aléatoire reproductible.
3. **3 fonctions publiques** : `build_portfolio_state`, `build_pending_orders`, `select_orders`. Aucun état interne, pas de classe.
4. Capital de référence **figé** (B3.5 : 10k€ pendant tout le backtest). Pas de compounding Phase 3b.
5. Pas d'éviction de positions ouvertes (B3.3). Pas de cooldown ticker (B3.4). Pas de FX hedge (B3.6).
6. Co-livré : **refactor IDEA-012** (renommage 2 events module 6 en SCREAMING_SNAKE_CASE), périmètre étendu cf §10 v1.1.

---

## 2. Décisions verrouillées

### 2.1 Décisions Phase 3 (rappel B3.1-B3.7 + INV-P1-P5)

(Inchangé v1.0)

| ID | Décision | Conséquence module 9 |
|---|---|---|
| **B3.1** | Sélection par score décroissant + tie-break aléatoire seed-fixé | `selection_seed` config, `random.Random` consommé séquentiellement après sort by ticker |
| **B3.2** | Hard rejet `EXPOSURE_LIMIT`, no partial sizing | qty figée, jamais réduite pour faire passer un signal |
| **B3.3** | Pas d'éviction Phase 3 | Open positions sacro-saintes |
| **B3.4** | Pas de cooldown ticker Phase 3 | Pas de blacklist post-exit |
| **B3.5** | Capital fixe 10k€ | Sizing toujours sur `initial_capital_eur` |
| **B3.6** | Pas de FX hedge | qty figée à l'exécution, FX subi |
| **B3.7** | Exécutions lundi indépendantes par ticker | Pas de re-allocation post-rejet |
| **INV-P1** | risk_per_trade × max_positions ≤ 6 % | Validator Pydantic `@model_validator(mode='after')` strict `>` |
| **INV-P2** | Capital de référence figé | Lié B3.5 |
| **INV-P3** | Exposition courante = positions OPEN seulement | PendingOrder ≠ exposition |
| **INV-P4** | Décisions déterministes seedées | Test reproductibilité |
| **INV-P5** | Pas de re-allocation post-rejet | Single-pass séquentiel |

### 2.2 Décisions Round 1 (POR-Q1 à POR-Q16)

(Inchangé v1.0 — toutes les 16 décisions appliquées au code livré)

| ID | Décision lockée |
|---|---|
| **POR-Q1** | Surface API single-call : `select_orders(pending, portfolio_state, config)` |
| **POR-Q2** | `PendingOrder` consommé tel quel (9 champs livrés module 6) |
| **POR-Q3** | Helper privé `_compute_proposed_qty` (R candidat vs R réel order_engine) |
| **POR-Q4** | Open positions input = `tuple[tuple[TradeContext, TradeState], ...]` + `last_close_provider: Mapping[str, float]` |
| **POR-Q5** | `PortfolioConfig` Pydantic héritant `_BaseModel` |
| **POR-Q6** | FX courant intégré dans `PortfolioState.fx_rate_usd_per_eur` |
| **POR-Q7** | Outputs : `AcceptedOrder` + `RejectionRecord` + `SelectionResult` + events tuple |
| **POR-Q8** | Events SCREAMING_SNAKE_CASE : `ORDER_ACCEPTED`, `ORDER_REJECTED` |
| **POR-Q9** | Attributs lowercase strict (convention Phase 3b §6) |
| **POR-Q10** | Events tuple uniquement, `TradeRecord` produit par `trade_log` |
| **POR-Q11** | Sort by ticker en interne avant tie-break aléatoire |
| **POR-Q12** | Iteration séquentielle `continue` (pas de break early) |
| **POR-Q13** | Comparaison `>` strict + `exposure_buffer_pct` config (default 0.0) |
| **POR-Q14** | `CANCELLED_NO_FX` upstream (runner). 3 motifs natifs : `POSITIONS_LIMIT, EXPOSURE_LIMIT, INSUFFICIENT_CAPITAL` |
| **POR-Q15** | `build_portfolio_state(...)` helper public dans portfolio_engine, orchestration runner |
| **POR-Q16** | Module fonctionnel pur (pas de classe `PortfolioEngine`) |

### 2.3 Décisions Round 2 (R2-1 à R2-8 + DEC-A + IDEA-012)

(Inchangé v1.0)

| ID | Décision lockée |
|---|---|
| **R2-1** | Casing : refactor IDEA-012 maintenant (option C) |
| **R2-2** | `RejectionRecord` typé (frozen+slots) |
| **R2-3** | `Signal` type défini module 9 + `build_pending_orders` dans `portfolio_engine.py` |
| **R2-4** | `trade_id` non dans `PendingOrder`, généré par `trade_log` |
| **R2-5** | Validator Pydantic INV-P1 via `@model_validator(mode='after')` |
| **R2-6** | `exposure_buffer_pct` conservé v1.0 (default 0.0) |
| **R2-7** | 2 events portfolio_engine : `ORDER_ACCEPTED`, `ORDER_REJECTED` |
| **R2-8** | `RejectionReason` Literal préfixé `REJECTED_` |
| **DEC-A** | `Signal` type + `build_pending_orders` location |
| **IDEA-012** | Fermée dans le commit module 9 (cf §10 v1.1) |

### 2.4 Surfaces #4-bis Round 3 (3 arbitrées avant code)

Nouveau dans v1.1 — documente les arbitrages pre-code livraison.

| ID | Surface | Sévérité | Résolution |
|---|---|---|---|
| **Surface #1** | Refactor IDEA-012 §10 sous-estime périmètre (3→5 fichiers) | CRITIQUE | Option A — étendu à `trade_log.py` + `test_trade_log.py` |
| **Surface #2** | `StrategyConfig.portfolio_rules` legacy coexiste | MINEURE | Option α-1 — additif, légacy préservé |
| **Surface #3** | Imports `model_validator` + `Mapping` | TACITE | Confirmé, ajoutés |

---

## 3. Types et API

(Inchangé v1.0 hormis amendement P-3 §3.12 ci-après)

Référence v1.0 §3 pour les 12 sous-sections détaillées :
- §3.1 `Signal` (NEW)
- §3.2 `PendingOrder` (existant module 6, rappel)
- §3.3 `PortfolioState` (NEW)
- §3.4 `OpenPositionView` (NEW)
- §3.5 `AcceptedOrder` (NEW)
- §3.6 `RejectionRecord` (NEW)
- §3.7 `SelectionResult` (NEW)
- §3.8 `RejectionReason` Literal (NEW)
- §3.9 `StateMachineEventType` extension (post IDEA-012 + module 9, 19 valeurs SCREAMING)
- §3.10 Payloads `ORDER_ACCEPTED` / `ORDER_REJECTED`
- §3.11 `PortfolioConfig` Pydantic — **AMENDEMENT P-2** : coexistence avec `portfolio_rules` legacy
- §3.12 Signatures publiques — **AMENDEMENT P-3** : `Raises ValueError` étendu

### 3.11 — AMENDEMENT P-2 : coexistence `portfolio_rules` legacy

`StrategyConfig` (`config.py:284-302`) contient déjà un champ `portfolio_rules: dict[str, Any]` legacy catch-all. La livraison module 9 ajoute un nouveau champ typé `portfolio: PortfolioConfig` **sans toucher au legacy** (Option α-1, additif).

```python
class StrategyConfig(_BaseModel):
    # ... existing fields ...
    exit_engine: ExitEngineConfig = ExitEngineConfig()
    portfolio: PortfolioConfig = PortfolioConfig()    # NEW (module 9)
    portfolio_rules: dict[str, Any] = Field(default_factory=dict)   # LEGACY (préservé)
    exit_logic: dict[str, Any] = Field(default_factory=dict)
    raw: dict[str, Any] = Field(default_factory=dict)
```

**Conséquence YAML** : 2 sections séparées coexistent dans `strategy_shl_us_v1.1.yaml` :

```yaml
portfolio:                           # NOUVEAU — typed Pydantic, lu par module 9
  initial_capital_eur: 10000.0
  max_positions: 6
  max_exposure_pct: 30.0
  risk_per_trade_pct: 1.0
  selection_seed: 42
  exposure_buffer_pct: 0.0

portfolio_rules:                     # LEGACY — non consommé par module 9
  max_positions_at_risk: 6           # duplication innocue (même valeur)
  max_total_exposure_pct: 0.85       # legacy 85%, non utilisé
  max_per_sector: 3                  # Phase 5 kill switches préfigurés
  drawdown_alerts: {...}             # Phase 5
```

**Action stratégique post-Phase 3b** : ouvrir une IDEA "cleanup `portfolio_rules` legacy" pour redécoupage propre quand toutes les sous-clés seront typées (Phase 5 kill switches livrés). Pas un blocker module 9.

### 3.12 — AMENDEMENT P-3 : `Raises ValueError` étendu pour `build_portfolio_state`

Décision autonome agent à la livraison. Le check `fx_rate_usd_per_eur <= 0` ne capture pas NaN silencieusement (`NaN <= 0` retourne `False`). Defense-in-depth ajouté : `math.isnan(fx_rate_usd_per_eur)` détecté explicitement, `ValueError` levée.

```python
def build_portfolio_state(
    open_trades: tuple[tuple[TradeContext, TradeState], ...],
    last_close_provider: Mapping[str, float],
    fx_rate_usd_per_eur: float,
    valuation_date: date,
    capital_reference_eur: float,
) -> PortfolioState:
    """Construct the portfolio state at a given evaluation moment.

    [...]

    Raises:
        ValueError: If fx_rate_usd_per_eur <= 0 OR math.isnan(fx_rate_usd_per_eur).
            The NaN check is required because NaN comparison returns False
            silently in Python — without it, a corrupted FX rate would
            propagate as 0.0 market_value_eur for all positions, masking
            the failure. Defense-in-depth even though POR-Q14 assumes the
            runner (module 11) FAILS-CLOSED upstream on NaN FX.
        ValueError: If capital_reference_eur <= 0.
        KeyError: If a ticker in open_trades is missing from last_close_provider.
    """
```

---

## 4. Pseudo-code des 3 fonctions publiques

(Inchangé v1.0 — code livré conforme au pseudo-code §4.1, §4.2, §4.3, §4.4. Référence v1.0 pour le détail.)

Une seule modification éditoriale par rapport au pseudo-code v1.0 §4.1 : le garde-fou `fx_rate_usd_per_eur` étendu :

```python
# Garde-fou amont (POR-Q14) — AMENDEMENT P-3
if fx_rate_usd_per_eur <= 0 or math.isnan(fx_rate_usd_per_eur):
    raise ValueError(
        f"fx_rate_usd_per_eur must be > 0 and not NaN, "
        f"got {fx_rate_usd_per_eur}"
    )
```

---

## 5. Algorithme tie-break + sizing — détails

(Inchangé v1.0)

---

## 6. Configuration YAML

(Inchangé v1.0, amendé par P-2 cf §3.11 v1.1 : coexistence `portfolio:` + `portfolio_rules:`)

---

## 7. Plan tests détaillé

(Inchangé v1.0 hormis amendement P-4)

**Total livré : 64 tests** (vs 46-60 cible v1.0). Marge confortable, 8 sections couvertes :
- Section 1 : `build_portfolio_state` — 8 tests (cf P-4 amendement test 5)
- Section 2 : `build_pending_orders` — 7 tests
- Section 3 : `select_orders` DP1-DP14 design — 14 tests
- Section 4 : `select_orders` cas nominaux — 7 tests
- Section 5 : Tie-break aléatoire — 6 tests
- Section 6 : `PortfolioConfig` validators — 7 tests
- Section 7 : Refactor IDEA-012 non-régression — 5 tests
- Section 8 : Bonus structuraux — 6 tests + 4 bonus livraison

### §7 Section 1 test 5 — AMENDEMENT P-4

| # | Description symbolique v1.1 |
|---|---|
| 5 | `fx_rate_usd_per_eur ∈ {0.0, NaN, négatif}` → `ValueError` (3 sous-cas en un test, ou 3 tests parameterized) |

Élargissement cohérent P-3 (defense-in-depth NaN). Le code livré couvre les 3 sous-cas.

---

## 8. Notes de relecture (engagement #4)

(Inchangé v1.0)

---

## 9. Estimation et ressources

**Estimation v1.0** : 25-35 échanges agent.
**Réel livraison** : 4 cycles propres en 1-2 jours (non documenté en échanges précis), pre-code review #4-bis exécuté avec 3 surfaces surfacées et arbitrées AVANT code, livraison conforme v1.1.

**Modules consommés (lecture seule)** :
- `strategy/types.py` : `PendingOrder`, `TradeContext`, `TradeState`, `StateMachineEvent`, `StateMachineEventType` (étendu)
- `strategy/config.py` : `_BaseModel`, `StrategyConfig` (étendu)
- `strategy/order_engine.py` : pattern de calcul qty (référence cohérence inter-module)

**Modules étendus** :
- `strategy/types.py` : ajout 6 nouveaux types frozen+slots, `RejectionReason` Literal, +2 valeurs `StateMachineEventType` (`ORDER_ACCEPTED`, `ORDER_REJECTED`), refactor IDEA-012 in-place (`order_executed`/`order_cancelled` → `ORDER_EXECUTED`/`ORDER_CANCELLED`)
- `strategy/config.py` : ajout `PortfolioConfig`, `portfolio` field sur `StrategyConfig`, import `model_validator`
- `strategy/order_engine.py` : refactor IDEA-012 (rename 2 strings)
- `strategy/trade_log.py` : refactor IDEA-012 (clé dict `_PHASE_TRANSITIONS` + docstring) — **AMENDEMENT P-1**
- `tests/strategy/test_order_engine.py` : refactor IDEA-012 (~7 occurrences)
- `tests/strategy/test_trade_log.py` : refactor IDEA-012 (~26 occurrences) — **AMENDEMENT P-1**
- `configs/strategy_shl_us_v1.1.yaml` : ajout section `portfolio:` (legacy `portfolio_rules:` préservé)
- `IDEAS.md` : IDEA-012 marquée CLOSED avec référence commits

**Modules créés** :
- `strategy/portfolio_engine.py` : 3 fonctions publiques + 3 helpers privés
- `tests/strategy/test_portfolio_engine.py` : 64 tests

**Régression maintenue** :
- 412 tests baseline modules 1-8 + earnings → tous verts
- 64 nouveaux tests module 9 → tous verts
- **Suite totale : 476 / 476 verts** (zéro régression)
- Coverage `portfolio_engine.py` ≥ 95 % par inspection manuelle (IDEA-009 toujours active)
- ruff propre (projet entier)

---

## 10. Refactor IDEA-012 — work-item LIVRÉ — AMENDEMENT P-1 (périmètre 3 → 5 fichiers)

**Contexte** : modules 4-5-7 ont émis leurs events en SCREAMING_SNAKE_CASE. Module 6 livré avec `order_executed` / `order_cancelled` lower_snake_case (asymétrie). IDEA-012 ouverte pour résolution post-Phase 3b. Décision Round 2 R2-1 : **résoudre maintenant** dans le cycle module 9.

### Périmètre v1.0 (3 fichiers — sous-estimé)

Le brief v1.0 §10 listait :
1. `src/trader_bot/strategy/types.py`
2. `src/trader_bot/strategy/order_engine.py`
3. `tests/strategy/test_order_engine.py`

### Périmètre v1.1 réel (5 fichiers — surfacé en pre-code review)

Le pre-code review #4-bis a surfacé que `"order_executed"` / `"order_cancelled"` apparaissaient également dans 2 autres fichiers (Surface #1 CRITIQUE arbitrée par le stratège — Option A "fidélité au code livré, étendre §10") :

| # | Fichier | Action | Volume |
|---|---|---|---|
| 1 | `src/trader_bot/strategy/types.py` | Rename Literal + docstring | ~4 lignes |
| 2 | `src/trader_bot/strategy/order_engine.py` | Rename event_type + commentaire | ~3 lignes |
| 3 | `tests/strategy/test_order_engine.py` | ~7 occurrences | ~7 lignes |
| 4 | **`src/trader_bot/strategy/trade_log.py`** | **Rename clé dict `_PHASE_TRANSITIONS` + docstring** | **~2 lignes** |
| 5 | **`tests/strategy/test_trade_log.py`** | **~26 occurrences (factory + asserts)** | **~26 lignes** |

**Volume total** : ~40 lignes de rename mécanique sur 5 fichiers.

**Justification critique** : sans les fichiers 4-5, le rename aurait :
- Cassé `_PHASE_TRANSITIONS["order_executed"]` → ne match plus → `_derive_max_phase` ne reconnaît plus la transition P0 → `max_phase_reached` deviendrait incorrect dans tous les `TradeRecord` EXECUTED
- Cassé 38 tests `test_trade_log.py` en cascade (toutes les fixtures construisent des events avec le vieux nom)
- Régression garantie sur ~30+ tests sur 412 baseline

### Statut IDEA-012 — FERMÉE dans `IDEAS.md`

Référence commit `4fde0e2` (Cycle 1 refactor) + `8509e5f` (Cycle 2-4 module 9). IDEA-012 documentée historiquement avec contexte + résolution.

### Conséquences downstream

- **Module 7 corporate_actions** : aucune (consomme déjà SCREAMING_SNAKE)
- **Module 8 trade_log** : adaptée (Surface #1 P-1)
- **Module 9 portfolio_engine** : utilise `ORDER_ACCEPTED` / `ORDER_REJECTED`, distincts du refactor

---

*Brief v1.0 généré conjointement par Claude Strategist et Jean-Yves le 4 mai 2026 après validation 16 questions Round 1 (POR-Q1..Q16) + 8 questions Round 2 (R2-1..R2-8) + DEC-A `Signal/build_pending_orders` + refactor IDEA-012. v1.1 amendée le 4 mai 2026 après surfaçage de 3 surfaces brief↔code par l'agent en pre-code review (procédure `workflow_phase_3b.md`) : Surface #1 critique étendant §10 à 5 fichiers (P-1), Surface #2 mineure additif `portfolio_rules` legacy (P-2), Surface #3 tacit imports. Décisions autonomes agent intégrées : NaN defense-in-depth (P-3), test 5 reformulé (P-4), default `make_pending_order` R=20, test 6.3 INV-P1 at limit OK, IDEA-012 entry CLOSED dans IDEAS.md. Aucune décision POR-Q ou R2-Q modifiée. Code livré commits `4fde0e2` + `8509e5f`, 476 tests verts, ruff propre, coverage ≥ 95 %.*
