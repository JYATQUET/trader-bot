# Brief implémentation — `strategy/order_engine.py` (v1.1)

**Module** : `strategy/order_engine.py`
**Phase** : 3b — module 6 (transition `PENDING → OPEN_RISK | CANCELLED`)
**Source spec** : `docs/state_machine_design.md` §2.2-2.3 + §7.1 + ce brief
**Source formation** : [Source: Sizer_le_R_le_Stop_loss_et_la_zone_entree_max__Fond_Blanc_.pdf] (règle 1/1)
**Tests cibles** : `tests/strategy/test_order_engine.py`
**Coverage cible** : ≥ 90 %
**Dépendances code** : `strategy/types.py` (extension), `strategy/state_machine.py` (`create_initial_state`)
**Pas de dépendance sur** : `corporate_actions`, `trade_log`, `portfolio_engine`, `exit_engine`
**Auteurs spec** : Claude Strategist + Jean-Yves
**Date lock v1.0** : 4 mai 2026
**Date amendement v1.1** : 4 mai 2026 (corrections post-pre-code review)

---

## Changelog v1.0 → v1.1

Corrections appliquées suite à conflits brief ↔ code modules 1-5 surfacés par l'agent en pré-code (procédure `workflow_phase_3b.md` — dérive bloquée n°9 Phase 3b) :

1. **TradeContext field naming** : `r1`, `r2` → `target_r1`, `target_r2`
   (conformité avec types figés modules 1-5 ; cf handoff Phase 3b §6)
2. **StateMachineEvent — pas de champ `date` dédié** : la date du bar évalué va dans le payload sous la clé `ohlcv_date` (convention modules 1-5)
3. **Payloads events** corrigés en conséquence (clés `target_r1`, `target_r2`, ajout `ohlcv_date`)

Ces corrections sont **éditoriales uniquement** : aucune décision ORD-Q1..Q10 modifiée, aucun changement sémantique. Le code livré (commit 157185a) suit la v1.1.

**Note méta** : v1.0 avait été rédigé sans vérifier les types `TradeContext` et `StateMachineEvent` actuellement vivants dans `src/strategy/types.py`. Failure de l'engagement #4 (qui vérifie cohérence interne du brief, pas cohérence avec code livré). Amélioration future : engagement #4-bis "relecture brief ↔ types existants" à intégrer aux engagements stratège du prochain handoff.

---

## 1. Objectif

Implémenter la transition `PENDING → OPEN_RISK | CANCELLED` à l'open du premier jour ouvré suivant le signal vendredi.

**Contrats** :
1. Décide EXÉCUTE ou CANCEL via la règle 1/1 (`bar.open ≤ entry_max`).
2. Si EXÉCUTE : construit `TradeContext` figé + `TradeState` initial (P0) via `create_initial_state` (module 4).
3. Si CANCEL : produit motif explicite + événement.
4. Module **pur** (no I/O, no logging, events dans le résultat).
5. Évaluation **single-shot** par PendingOrder. Pas de retry.

---

## 2. Décisions verrouillées (ORD-Q1 → ORD-Q10)

| ID | Décision | Justification |
|---|---|---|
| **ORD-Q1** | API single-evaluation : `evaluate_pending_order(order, bar, today)` | Cohérent modules 1-5 (per-position). Runner orchestre la boucle. |
| **ORD-Q2** | Pas de check slots/exposure. Seul motif natif : `CANCELLED_GAP`. | Frontière propre avec portfolio_engine (module 9). Module 6 testable seul. |
| **ORD-Q3** | `PendingOrder` : 9 champs figés vendredi close (cf §3.1) | Tout ce qu'order_engine consomme est immutable, INV-1 cohérent. |
| **ORD-Q4** | Renommage `stop_initial_candidate` → `stop_initial`. Pas de shift. | Aucune barre daily entre vendredi close et lundi open (B2-LEV.7). |
| **ORD-Q5** | **`qty_initial` recalculé à l'exécution** avec R réel. | Préserve le budget 1R. Empêche dérive de risk en cas de gap up. Décision la plus impactante du module. |
| **ORD-Q6** | Sortie : `OrderEvaluationResult` (sum-type unifié EXECUTED/CANCELLED) | Plus simple que Union ; compatible avec downstream (trade_log). |
| **ORD-Q7** | 5 motifs de cancellation : GAP, INVALID_ENTRY_MAX, NO_DATA, INVALID_R, QTY_ZERO | Granularité utile pour analyses Phase 3. |
| **ORD-Q8** | 2 nouveaux types d'event : `order_executed`, `order_cancelled` | Pas de `signal_generated` (filtres Phase 2, hors scope). |
| **ORD-Q9** | Boundary `bar.open ≤ entry_max` inclusive | Cohérent Q5.4-bis, EXE-Q14, B2.1. |
| **ORD-Q10** | Single-shot. order_engine ne gère pas les jours fériés. | Caller (runner) fournit `today` correct. Pas de retry next bar. |

---

## 3. Types et API

### 3.1 `PendingOrder` (extension `strategy/types.py`)

```python
@dataclass(frozen=True, slots=True)
class PendingOrder:
    ticker: str
    signal_date: date              # vendredi du signal
    breakout_date: date            # date du breakout candle (peut ≠ signal_date)
    pivot: float                   # niveau de cassure (informationnel post-execution)
    stop_initial: float            # frozen vendredi close
    entry_max: float               # règle 1/1 (peut être NaN — voir ORD-Q7)
    score: float                   # transporté pour TradeRecord.score_at_signal
    risk_budget_eur: float         # frozen vendredi close (B3.5 portfolio)
    fx_rate_usd_per_eur: float     # frozen vendredi close (Q4)
```

**Invariants à la création** :
- `stop_initial < pivot` (sinon le signal n'aurait pas dû exister — non vérifié ici, garde-fou aval)
- `risk_budget_eur > 0`
- `fx_rate_usd_per_eur > 0`
- `entry_max` peut être `float('nan')` (cas LEV.5/LEV.6) — order_engine le gère

### 3.2 `OrderEvaluationResult` (extension `strategy/types.py`)

```python
OrderOutcome = Literal["EXECUTED", "CANCELLED"]

CancellationReason = Literal[
    "CANCELLED_GAP",
    "CANCELLED_INVALID_ENTRY_MAX",
    "CANCELLED_NO_DATA",
    "CANCELLED_INVALID_R",
    "CANCELLED_QTY_ZERO",
]

@dataclass(frozen=True, slots=True)
class OrderEvaluationResult:
    outcome: OrderOutcome
    order: PendingOrder                        # toujours présent (traçabilité aval)
    events: tuple[StateMachineEvent, ...]      # tuple, immutable

    # Si EXECUTED (None si CANCELLED) :
    trade_context: TradeContext | None
    initial_state: TradeState | None

    # Si CANCELLED (None si EXECUTED) :
    cancellation_reason: CancellationReason | None
    cancellation_date: date | None
```

**Invariant structurel** :
- `outcome == "EXECUTED"` ⇒ `trade_context is not None and initial_state is not None and cancellation_reason is None`
- `outcome == "CANCELLED"` ⇒ `cancellation_reason is not None and cancellation_date is not None and trade_context is None and initial_state is None`

### 3.3 Extension `StateMachineEventType` (Literal)

Ajouter aux types existants :
- `"order_executed"`
- `"order_cancelled"`

**Convention v1.1** : `StateMachineEvent` n'a **pas** de champ `date` dédié. Construction = `StateMachineEvent(event_type=..., payload={...})` uniquement. La date du bar évalué va dans le payload sous la clé `ohlcv_date` (cohérent avec convention modules 4-5).

**Payload `order_executed`** :
```python
{
    "ohlcv_date": date,                 # date du bar évalué (= today)
    "ticker": str,
    "entry_price": float,
    "stop_initial": float,
    "r_initial": float,
    "qty_initial": int,
    "target_r1": float,
    "target_r2": float,
    "fx_rate_usd_per_eur": float,
    "risk_budget_eur": float,
}
```

**Payload `order_cancelled`** :
```python
{
    "ohlcv_date": date,                 # date du bar évalué (= today)
    "ticker": str,
    "reason": str,                      # str(CancellationReason)
    "attempted_open": float | None,     # bar.open observé (None si NO_DATA ou INVALID_ENTRY_MAX)
    "entry_max": float,                 # peut être NaN
}
```

### 3.4 Signature publique

```python
def evaluate_pending_order(
    order: PendingOrder,
    bar: DailyBar,
    today: date,
) -> OrderEvaluationResult:
    """
    Évalue l'exécution d'un ordre PENDING au prochain jour ouvré.

    Applique la règle 1/1 ([Source: Sizer_le_R_..._Fond_Blanc_]) :
    - Si bar.open <= order.entry_max : exécution, construction TradeContext + initial state
    - Sinon : CANCELLED_GAP

    Garde-fous : entry_max NaN, bar.open NaN, R <= 0, qty == 0.

    Le module est pur (no I/O, no logging). Les événements sont retournés
    dans `result.events` pour sérialisation par trade_log (module 8).
    """
    ...
```

**Aucun paramètre `config`** : tous les paramètres relevants sont figés dans `PendingOrder`.

---

## 4. Pseudo-code

```python
def evaluate_pending_order(
    order: PendingOrder,
    bar: DailyBar,
    today: date,
) -> OrderEvaluationResult:

    # ----- 1. Garde-fou : entry_max valide ?
    if math.isnan(order.entry_max):
        return _cancel(
            order, today, "CANCELLED_INVALID_ENTRY_MAX",
            attempted_open=None,  # pas d'évaluation possible
        )

    # ----- 2. Garde-fou : bar.open exploitable ?
    if bar.open is None or math.isnan(bar.open):
        return _cancel(
            order, today, "CANCELLED_NO_DATA",
            attempted_open=None,
        )

    # ----- 3. Règle 1/1 (B2.1, ORD-Q9 inclusive)
    if bar.open > order.entry_max:
        return _cancel(
            order, today, "CANCELLED_GAP",
            attempted_open=bar.open,
        )

    # ----- 4. Calcul R_initial (ORD-Q5 : avec entry_price réel)
    entry_price = bar.open
    r_initial = entry_price - order.stop_initial

    if r_initial <= 0:
        # Garde-fou théoriquement impossible si filtres OK
        return _cancel(
            order, today, "CANCELLED_INVALID_R",
            attempted_open=bar.open,
        )

    # ----- 5. Calcul qty_initial (ORD-Q5 recalcul)
    r_eur = r_initial * order.fx_rate_usd_per_eur
    qty_initial = int(order.risk_budget_eur / r_eur)   # floor implicite (r_eur > 0)

    if qty_initial <= 0:
        return _cancel(
            order, today, "CANCELLED_QTY_ZERO",
            attempted_open=bar.open,
        )

    # ----- 6. Construction TradeContext figé (INV-1)
    target_r1 = entry_price + r_initial
    target_r2 = entry_price + 2.0 * r_initial

    ctx = TradeContext(
        ticker=order.ticker,
        entry_date=today,
        entry_price=entry_price,
        stop_initial=order.stop_initial,
        r_initial=r_initial,
        qty_initial=qty_initial,
        target_r1=target_r1,
        target_r2=target_r2,
    )

    # ----- 7. Initial state via factory existante (module 4)
    initial_state = create_initial_state(ctx)

    # ----- 8. Événement order_executed
    event = StateMachineEvent(
        event_type="order_executed",
        payload={
            "ohlcv_date": today,
            "ticker": order.ticker,
            "entry_price": entry_price,
            "stop_initial": order.stop_initial,
            "r_initial": r_initial,
            "qty_initial": qty_initial,
            "target_r1": target_r1,
            "target_r2": target_r2,
            "fx_rate_usd_per_eur": order.fx_rate_usd_per_eur,
            "risk_budget_eur": order.risk_budget_eur,
        },
    )

    return OrderEvaluationResult(
        outcome="EXECUTED",
        order=order,
        events=(event,),
        trade_context=ctx,
        initial_state=initial_state,
        cancellation_reason=None,
        cancellation_date=None,
    )


def _cancel(
    order: PendingOrder,
    today: date,
    reason: CancellationReason,
    attempted_open: float | None,
) -> OrderEvaluationResult:
    """Helper privé : construit un OrderEvaluationResult CANCELLED."""
    event = StateMachineEvent(
        event_type="order_cancelled",
        payload={
            "ohlcv_date": today,
            "ticker": order.ticker,
            "reason": reason,
            "attempted_open": attempted_open,
            "entry_max": order.entry_max,  # peut être NaN
        },
    )
    return OrderEvaluationResult(
        outcome="CANCELLED",
        order=order,
        events=(event,),
        trade_context=None,
        initial_state=None,
        cancellation_reason=reason,
        cancellation_date=today,
    )
```

**Notes implémentation** :
- Ordre des garde-fous strict, court-circuit au premier hit : 1 (entry_max NaN) → 2 (bar.open NaN) → 3 (gap) → 4 (R≤0) → 5 (qty=0).
- `int(x)` en Python tronque vers 0, équivalent à `floor` pour positifs ; OK ici car `r_eur > 0` garanti par §4.
- `events: tuple` (frozen) plutôt que `list` pour cohérence avec `frozen=True, slots=True` du dataclass.

---

## 5. Cas extrêmes documentés (D1-D10)

| ID | Description symbolique | Outcome attendu | Détail vérifications |
|---|---|---|---|
| **D1** | Nominal : open bien sous entry_max, pas de gap up | EXECUTED | `entry_price = bar.open`, `r_initial = entry_price - stop_initial`, `qty_initial > 0` |
| **D2** | Boundary inclusive : `bar.open == entry_max` | EXECUTED | ORD-Q9 inclusive ; un cas de test exact à cette valeur |
| **D3** | Gap modeste : `entry_max < bar.open` (juste au-dessus) | CANCELLED_GAP | `attempted_open` enregistré dans event payload |
| **D4** | Gap énorme : `bar.open >> entry_max` | CANCELLED_GAP | Identique D3 ; tester valeur extrême pour s'assurer pas d'overflow |
| **D5** | `entry_max = NaN` (LEV.5 ou LEV.6 amont) | CANCELLED_INVALID_ENTRY_MAX | `attempted_open = None` (pas évalué) ; entry_max NaN dans event payload |
| **D6** | `bar.open = NaN` (donnée manquante) | CANCELLED_NO_DATA | `attempted_open = None` |
| **D7** | Gap up modéré entre pivot et entry_max | EXECUTED + qty < qty_théorique | Cas-clé de validation ORD-Q5 : entry_price > pivot, R_actuel > R_théorique, qty recalculé < qty initial-portfolio |
| **D8** | `bar.open <= stop_initial` (cas pathologique : R≤0) | CANCELLED_INVALID_R | Garde-fou théoriquement impossible si entry_max > stop_initial — mais on doit l'exiger en test |
| **D9** | Risk budget tout petit, R énorme → `qty_initial = 0` | CANCELLED_QTY_ZERO | Tester avec risk_budget_eur très bas ou R extrême |
| **D10** | Score transporté correctement | EXECUTED + score préservé | `result.order.score == input_score` (immutabilité PendingOrder) |

**Note engagement #1 — briefs symboliques** : pour chaque cas D, l'agent construit la fixture qui satisfait les contraintes nommées (pas de valeurs numériques imposées). Exemple D2 : "Une PendingOrder avec entry_max strictement positif et un DailyBar dont open = entry_max exact (cohérent avec la précision flottante)". L'agent choisit les nombres.

---

## 6. Tests requis

### 6.1 Fichier `tests/strategy/test_order_engine.py`

Coverage cible ≥ 90 %.

**Fixtures factory recommandées** :
- `make_pending_order(...)` : construit un PendingOrder avec defaults sains
- `make_daily_bar(open_value, ...)` : construit un DailyBar avec open contrôlé

### 6.2 Plan de tests

| # | Cas couvert | Référence |
|---|---|---|
| 1 | D1 nominal — exécution standard | §5 |
| 2 | D2 boundary inclusive `open == entry_max` | §5, ORD-Q9 |
| 3 | D3 gap modeste → CANCELLED_GAP | §5 |
| 4 | D4 gap extrême → CANCELLED_GAP (sanity overflow) | §5 |
| 5 | D5 entry_max NaN → CANCELLED_INVALID_ENTRY_MAX | §5 |
| 6 | D6 bar.open NaN → CANCELLED_NO_DATA | §5 |
| 7 | D7 gap up modéré : qty recompute < qty théorique | §5, ORD-Q5 |
| 8 | D8 R ≤ 0 → CANCELLED_INVALID_R | §5 |
| 9 | D9 qty = 0 → CANCELLED_QTY_ZERO | §5 |
| 10 | D10 score transporté correctement | §5 |
| 11 | Event `order_executed` payload complet et types corrects (incl. `ohlcv_date`, `target_r1`, `target_r2`) | §3.3 |
| 12 | Event `order_cancelled` payload complet pour chaque reason (incl. `ohlcv_date`) | §3.3 |
| 13 | Invariant structurel EXECUTED : ctx + initial_state non-None, reason None | §3.2 |
| 14 | Invariant structurel CANCELLED : ctx + initial_state None, reason non-None | §3.2 |
| 15 | TradeContext correctement figé : target_r1 = entry+R, target_r2 = entry+2R, entry_date = today | §4 step 6 |
| 16 | initial_state = celui produit par `create_initial_state(ctx)` | §4 step 7, intégration module 4 |
| 17 | qty calculation : floor(risk_budget_eur / (R_initial * fx_rate)) | §4 step 5 |
| 18 | Aucune mutation de l'ordre input (PendingOrder est frozen, garde-fou : `result.order is order`) | §3.1 |
| 19 | Module pur : aucun side effect (pas de log, pas de fichier créé) | Conv. projet |
| 20 | Régression : 285 tests Phase 3b modules 1-5 toujours verts | Non-régression |

### 6.3 Test integration léger (recommandé, optionnel pour module 6)

Un test unique qui chaîne :

```
PendingOrder → evaluate_pending_order → state.phase == "OPEN_RISK"
            → create_initial_state-equivalent → premiers updates daily
```

But : valider l'interface entre module 6 (résultat EXECUTED) et module 4 (state machine consomme). N'est pas obligatoire pour la coverage du module 6 lui-même. **Statut post-livraison** : test omis par l'agent, omission validée par stratège (test 16 couvre déjà la frontière mod6↔mod4 ; intégration complète relève du runner module 11).

---

## 7. YAML / Config Pydantic

**Aucun.**

Tous les paramètres sont figés dans `PendingOrder` (`risk_budget_eur`, `fx_rate_usd_per_eur`) ou hardcodés dans la logique (`<=` inclusive, taxonomie cancellation). Pas de seuils variables.

→ **Pas de modification de `configs/strategy_shl_us_v1.1.yaml`**.
→ **Pas de modification de `strategy/config.py`**.

C'est volontaire : module 6 = règle déterministe, pas de tuning.

---

## 8. Critères d'acceptation revue stratège

- [ ] ORD-Q1 à ORD-Q10 implémentés conformément
- [ ] `PendingOrder`, `OrderEvaluationResult`, `CancellationReason`, `OrderOutcome` ajoutés à `strategy/types.py` avec `frozen=True, slots=True`
- [ ] `StateMachineEventType` étendu avec `"order_executed"` et `"order_cancelled"`
- [ ] Signature `evaluate_pending_order(order, bar, today) → OrderEvaluationResult` (pas de paramètre `config`)
- [ ] Module pur : aucun import de `logging`, aucun I/O, aucune side effect
- [ ] Réutilisation effective de `create_initial_state` (module 4) — pas de duplication de logique P0
- [ ] 20 tests présents et verts (minimum)
- [ ] 285 tests Phase 3b modules 1-5 toujours verts (zéro régression)
- [ ] Coverage `order_engine.py` ≥ 90 %
- [ ] `ruff check` propre
- [ ] Naming Python : `r_initial`, `qty_initial`, `target_r1`, `target_r2`, `fx_rate_usd_per_eur` (lowercase strict)
- [ ] Garde-fous dans l'ordre §4 (entry_max NaN → bar.open NaN → gap → R≤0 → qty=0)
- [ ] Invariants structurels OrderEvaluationResult vérifiés par tests 13-14
- [ ] Aucun raise d'exception dans le happy path ; les "erreurs" passent par CANCELLED
- [ ] Payloads events incluent `ohlcv_date` (convention modules 1-5)

---

## 9. Glossaire types (engagement #3 — exhaustif)

Types **manipulés** par order_engine, exhaustivement :

| Type | Origine | Rôle dans order_engine |
|---|---|---|
| `PendingOrder` | NOUVEAU (§3.1) | Input principal : signal figé vendredi |
| `DailyBar` | Existant (modules 1-5) | Bar du jour d'évaluation |
| `date` | stdlib | `today` |
| `OrderEvaluationResult` | NOUVEAU (§3.2) | Output principal |
| `OrderOutcome` | NOUVEAU (Literal) | Discriminant EXECUTED/CANCELLED |
| `CancellationReason` | NOUVEAU (Literal) | Taxonomie 5 motifs |
| `TradeContext` | Existant (Q5 §2.1) | Construit si EXECUTED. Champs : `ticker`, `entry_date`, `entry_price`, `stop_initial`, `r_initial`, `qty_initial`, `target_r1`, `target_r2` |
| `TradeState` | Existant (modules 1-5) | Construit via `create_initial_state` |
| `StateMachineEvent` | Existant (modules 1-5) | Émis (1 event par appel). Construction : `StateMachineEvent(event_type=..., payload={...})` — pas de champ `date` dédié |
| `StateMachineEventType` | Existant (Literal, étendu §3.3) | Étendu avec 2 nouvelles valeurs |

Aucun type créé en plus.

---

## 10. Notes de relecture (engagement #4)

**Incohérence détectée et corrigée pendant la rédaction v1.0** :
- Round 1 §A1 mentionnait `config: OrderEngineConfig` dans la signature.
- Round 1 §A3 (PendingOrder) figeait tous les paramètres relevant (risk_budget_eur, fx_rate_usd_per_eur) au signal.
- Conséquence : aucun paramètre runtime configurable ne reste pour module 6.
- **Action** : retrait de `config` de la signature §3.4. Confirmé §7 (pas de YAML).

**Incohérences brief ↔ code modules 1-5 détectées en pré-code par l'agent (corrigées v1.1)** :
- `r1`/`r2` (brief) ↔ `target_r1`/`target_r2` (code modules 1-5 figés)
- `StateMachineEvent(date=...)` (brief) ↔ pas de champ `date` (code modules 1-5)
- **Origine** : engagement #4 vérifie cohérence interne du brief, pas cohérence avec code livré.
- **Amélioration future** : engagement #4-bis "relecture brief ↔ types existants" à intégrer au prochain handoff.

**Vérification cohérence signature ↔ pseudo-code §4** :
- `evaluate_pending_order(order, bar, today)` → utilise les 3 args et seulement les 3.
- `_cancel(order, today, reason, attempted_open)` helper privé → utilisé 5 fois (un par reason).
- `create_initial_state(ctx)` → 1 appel, signature module 4 respectée.
- Tous les types retournés et payload events sont déclarés en §3.

**Vérification cohérence avec convention Phase 3b** :
- Naming lowercase : `r_initial`, `qty_initial`, `target_r1`, `target_r2`, `fx_rate_usd_per_eur` ✓
- Frozen+slots : `PendingOrder`, `OrderEvaluationResult` ✓
- Pas de mutation : tout passe par dataclass replace ou nouvelle instance ✓
- Pas de side effect : no logging, events tuple dans result ✓
- Comparaison stricte/inclusive : `>` strict pour gap (`bar.open > entry_max` → CANCEL), inclusive `<=` implicite par négation ✓
- Date dans payload (clé `ohlcv_date`) ✓ — convention modules 4-5

**Vérification anti-monotonicité (engagement #2)** :
- Aucune condition composée AND/OR sur fonctions partageant des arguments dans module 6.
- Les 5 garde-fous sont séquentiels indépendants. Pas de risque de dérive monotone.
- N/A pour ce module.

---

## 11. Estimation et ressources

**Estimation v1.0** : 10-13 échanges (fourchette basse de l'estimation handoff 12-18).
**Réel livraison** : 1 cycle propre (brief → code → tests → 314 verts), conflits surfacés en pré-code.

**Modules consommés (lecture seule)** :
- `strategy/types.py` : `DailyBar`, `TradeContext`, `TradeState`, `StateMachineEvent`, `StateMachineEventType`
- `strategy/state_machine.py` : `create_initial_state(ctx) → TradeState`

**Modules à étendre** :
- `strategy/types.py` : ajout de `PendingOrder`, `OrderEvaluationResult`, `OrderOutcome` (Literal), `CancellationReason` (Literal), extension `StateMachineEventType` (2 valeurs)

**Module à créer** :
- `strategy/order_engine.py` : `evaluate_pending_order` (public), `_cancel` (helper privé)
- `tests/strategy/test_order_engine.py` : 20 tests minimum (29 livrés en réalité, dont 9 bonus défensifs)

---

## 12. Statut post-livraison

- **Commit livrable** : `157185a` sur `claude/stoic-hawking-2b36ed`
- **Commit doc-only associé** : `3456d0e` (ouverture IDEA-009 coverage tooling)
- **Tests** : 314/314 verts (= 285 baseline modules 1-5 + 29 nouveaux), zéro régression
- **Coverage** : 100 % statement & branch par inspection manuelle (table de mapping fournie par l'agent ; report automatisé bloqué par IDEA-009)
- **ruff** : propre
- **Décisions autonomes agent (toutes documentées)** :
  1. Tests bonus D6b (`bar.open is None` en plus de NaN) et D8b (boundary R == 0)
  2. Test bonus `test_trade_context_uses_entry_price_not_pivot` (blindage défensif ORD-Q5)
  3. Tests bonus structuraux (`__all__`, frozen dataclass, types)
- **IDEA ouverte associée** : IDEA-009 (coverage tooling — numpy import broken Py3.12/Win, fix avant module 11)

---

*Brief généré conjointement par Claude Strategist et Jean-Yves le 4 mai 2026. v1.0 Round 2 consolidé après validation Round 1 le même jour. v1.1 amendé le 4 mai 2026 après surfaçage de conflits brief ↔ types modules 1-5 par l'agent en pré-code (procédure workflow_phase_3b.md).*
