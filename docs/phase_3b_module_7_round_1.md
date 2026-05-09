# Phase 3b — Module 7 (`corporate_actions.py`) — Round 1 lock

**Date** : 4 mai 2026
**Statut** : Round 1 architecturales lockées. Round 2 (détails) et Round 3 (pseudo-code + tests + brief v1.0) à venir dans nouvelle conversation.
**Prérequis Round 2** : ce document + `types.py` + `state_machine.py` + `brief_order_engine.md` (pour template) + `state_machine_design.md` §6.2/§6.3
**Engagement #4-bis** : appliqué au Round 1 — types existants inspectés avant rédaction (lecture intégrale `types.py` 573 lignes + `state_machine.py` 624 lignes post-`157185a`).

---

## Périmètre verrouillé

**Le module fait** :

- Détection earnings J-1 → sortie forcée P0/P1 (cas D5, D6 ref `state_machine_design.md` §6.2)
- Détection split → ajustement `entry_price` / `stop` / `r_initial` / `qty` / `targets`, R-units préservés (D11, D12)
- Détection dividende → traçabilité events seule, pas de mutation (D13)
- Détection delisting → sortie forcée at last close
- Séquence multi-events même date (D14 split puis earnings)
- FAIL-CLOSED généralisé sur calendrier stale

**Le module ne fait PAS** :

- Merger/Acquisition (IDEA-010, P3)
- Spinoff (IDEA-011, P3)
- PEAD trading (stratégie en soi, hors SHL-US v1.1)
- Source de calendrier (data layer Phase 1)
- Décision d'orchestration (runner module 11)

---

## Décisions lockées CA-Q1 à CA-Q15

### Architecture

- **CA-Q1 Orchestration** : runner appelle `evaluate_corporate_actions(ctx, state, J)` AVANT `update_position_daily(ctx_new, state_new, J)`. State_machine reste agnostique.

- **CA-Q2 Type retour** : nouveau `CorporateActionResult` (frozen+slots), distinct de `UpdateResult` :

```python
@dataclass(frozen=True, slots=True)
class CorporateActionResult:
    new_context: TradeContext       # potentially replace()-d post-split
    new_state: TradeState           # qty adjusted or CLOSED for forced exit
    events: tuple[StateMachineEvent, ...]
    exit_action: ExitAction | None  # populated for forced exits
```

- **CA-Q3 Naming events** : SCREAMING_SNAKE_CASE pour module 7 (cohérent modules 4-5). IDEA-012 ouverte pour relooker module 6 plus tard.

- **CA-Q4 Mutation TradeContext + INV-1** : `dataclasses.replace()` autorisé pour splits. INV-1 reformulé dans le brief :

> "Every field is fixed for the trade's economic lifetime. Corporate-actions adjustments (splits) MAY produce a new TradeContext via `dataclasses.replace()`, preserving economic equivalence (R, P&L, share-count-adjusted). Outside corporate actions, INV-1 is strict."

- **CA-Q15 Calendar snapshot** : freeze au début du backtest, immutable durant le run. Reproductibilité = critère d'acceptation.

### Earnings

- **CA-Q6 Quand checker** : évaluation au close J-1, sortie immédiate at close J-1 si earnings J détecté.

- **CA-Q7 BMO/AMC** : V1 traite `earnings_date` tel que livré (yfinance), sans distinction. IDEA-013 V2.

- **CA-Q8 Freshness** : 7 jours pour earnings, 60 jours pour macro (différenciation des seuils).

- **CA-Q9 Earnings P3/P4** : strict respect du design §6.2 — aucune action automatique. IDEA-014 si edge backtest.

### Splits / Dividendes

- **CA-Q5 Qty truncation** : `floor(qty / ratio)` + `fractional_residual` traqué dans `event.payload["cash_in_lieu_shares"]`.

- **CA-Q10 Ratio** : API publique `float`, arithmétique interne `fractions.Fraction`, conversion finale après tous calculs.

- **CA-Q11 Dividendes** : event `DIVIDEND_RECEIVED` traqué pour module 8, pas de mutation state/ctx (Q7 handoff prix ajustés gère la baisse comptable).

### Cas extrêmes

- **CA-Q12 Delisting** : sortie forcée at last close, reason `FORCED_DELISTED`. Seuil détection N jours (à locker Round 2).

- **CA-Q13 Merger** : OUT_OF_SCOPE V1, IDEA-010 P3.

- **CA-Q14 Spinoff** : OUT_OF_SCOPE V1, IDEA-011 P3.

---

## Surface types à étendre (préfiguration Round 2)

### Nouveaux types `strategy/types.py`

- `CorporateActionResult` (CA-Q2)
- Possibles : `EarningsCalendar`, `SplitEvent`, `DividendEvent` (à définir Round 2 selon API data layer)

### Extensions

- `StateMachineEventType` (Literal) : ajouter `FORCED_EXIT_EARNINGS`, `SPLIT_APPLIED`, `DIVIDEND_RECEIVED`, `FORCED_DELISTED` (4 valeurs minimum, finalisation Round 2).
- `ExitActionReason` (Literal) : ajouter `FORCED_EARNINGS`, `FORCED_DELISTED` (2 valeurs minimum).

### Réutilisations

- `TradeContext` : muté via `replace()` post-split (CA-Q4)
- `TradeState` : muté via `replace()` post-split, `phase=CLOSED` post-exit
- `Phase.CLOSED` : terminal pour sorties forcées
- `ExitAction` : réutilisé tel quel
- `create_initial_state` (state_machine module 4) : pas appelé par module 7 (pas de création de trade)

---

## Open questions Round 2

1. Seuil N pour détection delisting (1, 3, 5, 10 jours ?)
2. Schéma exact `EarningsCalendar` / `SplitsHistory` / `DividendsHistory` — dépend de l'API data layer Phase 1 (à grep)
3. Gestion séquence D14 (split + earnings même J) — algo de séquencement précis : split arithmetic d'abord, puis earnings check ; mais sur quel ctx ? (`ctx_new` post-split, c'est l'évidence — à confirmer)
4. Test integration mod7 ↔ mod4 ↔ mod11 : périmètre (test 16 mod6 a couvert frontière mod6↔mod4 ; pour mod7, frontière est triple)
5. Earnings J = vendredi férié → décalage à lundi ?
6. Plan de tests (estimation 30-40 tests vs 29 module 6, plus de cas)

---

## IDEAs ouvertes par Round 1

- **IDEA-010** : Merger/Acquisition support (P3, post-V1)
- **IDEA-011** : Spinoff support (P3, post-V1)
- **IDEA-012** : Relooking events module 6 en SCREAMING_SNAKE (cohérence)
- **IDEA-013** : Earnings BMO/AMC distinction (P2, V2)
- **IDEA-014** : Earnings P3/P4 paranoid exit configurable (P3, post-backtest 5 ans)

À ajouter dans `IDEAS.md` une fois Round 2 lancé (ou maintenant si tu préfères les batcher avec IDEA-009).

---

## Prochaine étape

Round 2 dans nouvelle conversation claude.ai. Périmètre Round 2 :

- Schémas exacts `EarningsCalendar` / `SplitsHistory` / `DividendsHistory` (post-grep data layer)
- 6 open questions ci-dessus
- Réponses détaillées aux types `Earnings*Event`, payload structures, séquençage D14

Une fois Round 2 lockée, Round 3 = pseudo-code §4 complet + plan de tests §6 + brief consolidé v1.0 prêt pour publication agent.

Estimation cycle restant : Round 2 (~15 échanges) + Round 3 (~15 échanges) + brief v1.0 + Round implémentation agent (15-20 échanges) = ~50 échanges au total avant module 7 livré.

---

## Message d'ouverture suggéré pour nouvelle conversation Round 2

```
Phase 3b — Module 7 corporate_actions.py — Round 2 design.

Round 1 lockée et documentée dans phase_3b_module_7_round_1.md
(uploaded au project knowledge). Consulte ce document en début
de session, ainsi que phase_3b_handoff_intermediate_modules_1_5.md
pour les conventions.

Périmètre Round 2 :
- Open questions 1-6 du Round 1 §"Open questions Round 2"
- Schémas exacts EarningsCalendar / SplitsHistory / DividendsHistory
  (engagement #4-bis : grep data layer Phase 1 avant de proposer)
- Détails CA-Q12 seuil N delisting
- Algo séquençage D14 (split + earnings même date)

Pas de code agent attendu pendant les Rounds 2-3. L'agent reste
en stand-by sur 3456d0e jusqu'au brief consolidé v1.0.

Engagement #4-bis (acquis Round 1) reste actif : tout type ou
signature proposée doit être vérifiée contre src/trader_bot/strategy/*
post-157185a avant publication.
```
