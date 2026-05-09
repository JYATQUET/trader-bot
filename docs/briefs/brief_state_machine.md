# Brief implémentation — `state_machine.py` (nouveau module)

**Module** : `strategy/state_machine.py` (nouveau)
**Phase** : 3b — module 4/14
**Source spec** : `docs/q5_weekly_stairs_design.md` v1.2 §3, §4, §8, §9 + ce brief
**Source formation** : [Source: Sortir_de_position__Fond_Blanc_.pdf], [Source: Plan_Trade__Fond_Blanc_.pdf]
**Tests cibles** : `tests/strategy/test_state_machine.py` (nouveau)
**Coverage** : ≥ 90 %, branches incluses
**Locked decisions** : Q5.1 à Q5.13, Q5.14 v2 (regimes), §8.3 same-day pessimiste, SM-Q1 à SM-Q8
**Auteurs spec** : Claude Strategist + Jean-Yves
**Date lock** : 3 mai 2026

---

## 0. Discipline pré-implémentation

### 0.1 Vérification anti-overlap

```bash
grep -rn -i "state_machine\|TradeState\|Phase\b\|update_position\|UpdateResult" dev/trader-bot/src/
```

Module **nouveau**. Attendu zéro match runtime hors `docs/`. Si match dans `pivot.py`, `swing_lows.py`, `regimes.py` ou ailleurs → stop, rapporte avant code.

### 0.2 Discipline pytest worktree (IDEA-008)

```bash
python -c "import trader_bot.strategy.state_machine as M; print(M.__file__)"
```

Vérifier path worktree. Sinon : `PYTHONPATH=$PWD/src pytest ...`.

---

## 1. Objectif

Implémenter la **machine à états des phases P0-P3** pour la gestion d'un trade ouvert, plus les **helpers réutilisables** consommés par `exit_engine.py` (module 5/14) pour la gestion P4.

**Périmètre strict (SM-Q1 lock — option α)** :
- ✅ Phases P0 (`OPEN_RISK`), P1 (`OPEN_HALF_BE`), P2 (`OPEN_HALF_BE_PHYSICAL`), P3 (`OPEN_FREE`)
- ✅ Surveillance daily de ces 4 phases
- ✅ Helpers utilitaires exposés publiquement : monotonicité INV-3, gap check, physical_stop exit
- ✅ Factory de l'état initial (SM-Q4)
- ❌ Phase P4 (`TRAILING`) — délégué à `exit_engine.py` qui réutilisera les helpers
- ❌ Logique régime (STAIRS/CLIMAX/HYPER) — déjà dans `regimes.py`
- ❌ Détection swing low — déjà dans `swing_lows.py`
- ❌ Sortie dormant — `exit_engine.py`
- ❌ Sérialisation TradeEvent finale — `trade_log.py` (module 8/14)

`update_position_daily(state, ohlcv)` lève `NotImplementedError` si `state.phase == Phase.TRAILING`.

---

## 2. Types à définir

À placer dans `strategy/types.py` (extension Phase 3).

### 2.1 Phase enum (SM-Q2)

```python
class Phase(StrEnum):
    OPEN_RISK = "OPEN_RISK"                      # P0
    OPEN_HALF_BE = "OPEN_HALF_BE"                # P1
    OPEN_HALF_BE_PHYSICAL = "OPEN_HALF_BE_PHYSICAL"  # P2
    OPEN_FREE = "OPEN_FREE"                      # P3
    TRAILING = "TRAILING"                        # P4 (délégué exit_engine)
    CLOSED = "CLOSED"                            # terminal
```

### 2.2 TradeState (SM-Q2)

```python
@dataclass(frozen=True, slots=True)
class TradeState:
    phase: Phase
    qty: int
    mental_stop: float | None
    physical_stop: float | None
```

Mutations via `dataclasses.replace(state, ...)` exclusivement.

### 2.3 StateMachineEvent (SM-Q8)

```python
StateMachineEventType = Literal[
    "R1_HIT",
    "BE_TRAVERSED",
    "R2_HIT",
    "STOP_PHYSICAL_PLACED",
    "STOP_PHYSICAL_UPDATED",
    "EXIT_STOP_PHYSICAL",
]

@dataclass(frozen=True, slots=True)
class StateMachineEvent:
    event_type: StateMachineEventType
    payload: dict[str, Any]   # détails contextuels
```

Module reste pur Python types — la sérialisation TradeEvent finale (uuid, timestamp, etc.) est dans `trade_log.py`.

### 2.4 ExitAction et UpdateResult (SM-Q3)

```python
@dataclass(frozen=True, slots=True)
class ExitAction:
    qty: int                         # nombre d'actions à sortir
    execution_price: float           # prix d'exécution simulé
    reason: Literal["STOP_PHYSICAL", "GAP_DOWN", "GAP_UP", "TARGET"]


@dataclass(frozen=True, slots=True)
class UpdateResult:
    new_state: TradeState
    events: list[StateMachineEvent]
    exit_action: ExitAction | None   # None si pas d'exit cette barre
```

---

## 3. API publique du module

### 3.1 Factory état initial (SM-Q4)

```python
def create_initial_state(ctx: TradeContext) -> TradeState:
    """
    Construit le TradeState canonique à l'exécution PENDING → OPEN_RISK.
    
    Returns: TradeState(
        phase=OPEN_RISK,
        qty=ctx.qty_initial,
        mental_stop=ctx.stop_initial,
        physical_stop=None,
    )
    """
```

### 3.2 Surveillance daily P0-P3

```python
def update_position_daily(
    state: TradeState,
    ctx: TradeContext,
    ohlcv: DailyBar,
) -> UpdateResult:
    """
    Évalue une barre daily pour un trade en P0, P1, P2 ou P3.
    
    Précondition : state.phase ∈ {OPEN_RISK, OPEN_HALF_BE, 
                                  OPEN_HALF_BE_PHYSICAL, OPEN_FREE}.
    
    Si state.phase == TRAILING : raise NotImplementedError
    Si state.phase == CLOSED : raise ValueError
    
    Ordre interne d'évaluation (cf §4.3 design Q5) :
    1. Si state.physical_stop défini ET ohlcv.low ≤ state.physical_stop
       → exit immédiat, transition CLOSED
    2. Sinon, dispatch selon phase courante
    """
```

### 3.3 Helper gap à l'open (SM-Q6)

```python
def apply_gap_at_open(
    state: TradeState,
    ctx: TradeContext,
    ohlcv: DailyBar,
    gap_threshold_R: float,            # default 0.5 (Q5.4-bis), lu YAML
) -> UpdateResult | None:
    """
    Vérifie si l'open de la barre déclenche une exécution gap-driven (Q5.4-bis).
    
    Retourne UpdateResult si gap matériel détecté (la logique daily standard 
    NE doit PAS être appliquée ensuite).
    Retourne None si pas de gap matériel — appeler update_position_daily() ensuite.
    
    Trois cas évalués :
    - Gap up favorable : open ≥ R-target + 0.5 R_initial (R1 ou R2 selon phase)
    - Gap down défavorable : open ≤ stop − 0.5 R_initial (mental_stop ou 
      physical_stop selon phase)
    - Gap normal : retourne None
    """
```

Le call site (boucle daily de exit_engine ou backtest runner) appelle dans cet ordre :
```python
result = apply_gap_at_open(state, ctx, ohlcv, gap_threshold)
if result is None:
    result = update_position_daily(state, ctx, ohlcv)
```

### 3.4 Helper monotonicité INV-3 (SM-Q5)

```python
def update_physical_stop_with_monotonicity(
    state: TradeState,
    proposed_stop: float,
) -> tuple[TradeState, StateMachineEvent | None]:
    """
    Applique INV-3 : new_physical_stop = max(proposed, current).
    
    Si state.physical_stop est None : place à proposed (event STOP_PHYSICAL_PLACED).
    Si proposed > state.physical_stop : remonte (event STOP_PHYSICAL_UPDATED).
    Si proposed ≤ state.physical_stop : no-op, retourne event=None.
    
    Retourne (nouveau_state, event_émis_ou_None).
    """
```

**Exposé publiquement** car réutilisé par `exit_engine.py` pour la mise à jour des stops en P4 (STAIRS, CLIMAX, HYPER_CLIMAX).

### 3.5 Helper exit via physical_stop

```python
def check_exit_via_physical_stop(
    state: TradeState,
    ohlcv: DailyBar,
) -> ExitAction | None:
    """
    Évalue priorité 1 : si physical_stop défini ET low ≤ physical_stop,
    retourne ExitAction de sortie. Sinon None.
    
    Exposé pour réutilisation P4 par exit_engine.
    """
```

---

## 4. Algorithme — Surveillance daily P0-P3

### 4.1 Phase P0 (`OPEN_RISK`) — surveillance

Spec source : `q5_weekly_stairs_design.md` §3.2.

**État entrée** : `qty=qty_initial, mental_stop=stop_initial, physical_stop=None`.

**Surveillance daily, ordre de priorité strict** :

1. **Stop traversé** : si `low ≤ mental_stop` → placer `physical_stop = low − 0.25 × R_initial`. **Reste en P0** (pas de transition de phase). Émet `STOP_PHYSICAL_PLACED`.
2. **R1 touché** : si `high ≥ R1` → exit 50 % au close (`exit_price = ohlcv.close`). Met à jour `qty = qty_initial / 2`, `mental_stop = entry_price` (BE), `physical_stop = None`. Transition → P1. Émet `R1_HIT` + ExitAction(qty/2, close, "TARGET").
3. **Sinon** : hold (no-op).

**Conflit same-day stop traversé ET R1 touché** : convention pessimiste, **stop l'emporte**. L'ordre d'évaluation 1→2 garantit ce comportement automatiquement (priorité 1 vérifiée avant priorité 2).

### 4.2 Phase P1 (`OPEN_HALF_BE` mental) — surveillance

Spec source : §3.3.

**État entrée** : `qty=qty_initial/2, mental_stop=entry_price (BE), physical_stop=None`.

**Surveillance daily** :

1. **BE traversé** : si `low ≤ mental_stop` (= entry_price) → placer `physical_stop = low − 0.25 × R_initial`. Transition → P2. Émet `BE_TRAVERSED` + `STOP_PHYSICAL_PLACED`.
2. **R2 touché** : si `high ≥ R2` → placer `physical_stop = entry_price` (BE physique, pas une exit). Transition → P3. Émet `R2_HIT` + `STOP_PHYSICAL_PLACED`.
3. **Sinon** : hold.

**Conflit same-day BE traversé ET R2 touché** : convention pessimiste, **BE l'emporte → P2**. Ordre 1→2 garantit cela.

### 4.3 Phase P2 (`OPEN_HALF_BE_PHYSICAL`) — surveillance

Spec source : §3.4.

**État entrée** : `qty=qty_initial/2, mental_stop=ignoré, physical_stop=défini sous BE`.

**Surveillance daily** :

1. **Stop physique touché** : déjà géré par `check_exit_via_physical_stop` au début de `update_position_daily`. Si exit déclenché → CLOSED. Émet `EXIT_STOP_PHYSICAL` + ExitAction.
2. **R2 touché** : si `high ≥ R2` → annuler physical_stop courant, **replacer** à `entry_price` (BE physique). Transition → P3. Émet `R2_HIT` + `STOP_PHYSICAL_UPDATED`.

**Note importante sur "annuler puis replacer"** : R2 hit en P2 fait passer le physical_stop de "low_traversal − 0.25R" (sous BE) à "entry_price" (au BE). Ce mouvement EST monotone vers le haut (le BE est au-dessus de "BE − 0.25R" et plus encore au-dessus de "low − 0.25R"). Cohérent INV-3.

3. **Sinon** : hold.

### 4.4 Phase P3 (`OPEN_FREE`) — surveillance

Spec source : §3.5.

**État entrée** : `qty=qty_initial/2, mental_stop=None ou non utilisé, physical_stop=entry_price (BE)`.

**Surveillance daily** :

1. **Stop physique touché** : déjà géré par `check_exit_via_physical_stop`. Si exit → CLOSED. Émet `EXIT_STOP_PHYSICAL`.
2. **Sinon** : hold (la transition P3 → P4 n'est PAS faite par state_machine, c'est exit_engine qui l'évalue au prochain weekly close).

**Note sur la transition P3 → P4** : asymétrie temporelle locked spec §3.5. Le trade vit en P3 jusqu'au prochain vendredi, où exit_engine appelle `regimes.detect_regime` et bascule en P4. Pendant cet intervalle, state_machine.update_position_daily reçoit `state.phase == OPEN_FREE` et ne fait que surveiller le physical_stop BE.

---

## 5. Convention same-day — clarification mathématique (SM-Q7)

**Cas C5 du design Q5 §9** : "P1 → traversée BE puis fall sous physical_stop dans la même barre".

**Analyse mathématique** :
- À la traversée BE (priorité 1 P1) : `physical_stop_proposed = ohlcv.low − 0.25 × R_initial`
- Le `ohlcv.low` est le low de la barre quotidienne complète
- Donc `physical_stop_proposed = ohlcv.low − 0.25 × R_initial < ohlcv.low` strictement
- Donc `ohlcv.low ≤ physical_stop_proposed` est **mathématiquement impossible**
- → Le physical_stop placé pendant cette barre **ne peut PAS être exécuté same-day**

**Convention v1.2 lockée (SM-Q7)** : la convention pessimiste same-day s'applique aux **conflits stop_initial vs R-target** dans une même barre (où les deux niveaux préexistent à la barre et peuvent être traversés simultanément). Elle **ne s'applique PAS** à un physical_stop nouvellement placé pendant la barre, qui par construction est sous le low et ne peut être exécuté que dès la barre suivante.

**Conséquence pratique pour C5** : transition P1 → P2 avec physical_stop placé. **Pas d'exit same-day**. Exécution si la barre suivante a `low_next ≤ physical_stop`.

À documenter explicitement dans la docstring de `update_position_daily` et dans le test de C5.

---

## 6. Décisions verrouillées (récap)

| ID | Décision |
|---|---|
| **Q5.1 à Q5.13** | Cf récap § 11 design Q5 v1.2 |
| **Q5.14 v2** | regimes branche compound (déjà livré module 3) |
| **§8.3 same-day pessimiste** | Stop > Target en cas de conflit dans une même barre ; ordre d'évaluation 1→2 garantit ce comportement |
| **SM-Q1 (option α)** | state_machine handle P0-P3, P4 délégué à exit_engine, helpers exposés |
| **SM-Q2** | TradeState frozen + slots, Phase StrEnum, mutations via `dataclasses.replace` |
| **SM-Q3** | Return type `UpdateResult(new_state, events, exit_action)` dataclass |
| **SM-Q4** | Factory `create_initial_state(ctx)` dans state_machine.py |
| **SM-Q5** | Helper `update_physical_stop_with_monotonicity` exposé publiquement |
| **SM-Q6** | Helper `apply_gap_at_open` séparé, appelé avant `update_position_daily` |
| **SM-Q7 (rectif C5)** | Same-day n'applique pas au physical_stop nouvellement placé. Pas d'exit same-day par construction. |
| **SM-Q8** | StateMachineEvent dataclass (Literal types), événements émis dans UpdateResult.events |

---

## 7. YAML — pas de nouvel ajout

`ExitEngineConfig` existe déjà (créée pour swing_lows, étendue pour regimes). Seul `gap_open_threshold_R` (Q5.4-bis, default 0.5) doit être présent. Vérifier qu'il est dans le YAML/Pydantic. Sinon, ajouter :

```yaml
exit_engine:
  gap_open_threshold_R: 0.5    # Q5.4-bis, lu par apply_gap_at_open
```

```python
class ExitEngineConfig(BaseModel):
    # ... existant ...
    gap_open_threshold_R: float = Field(default=0.5, gt=0)  # Q5.4-bis
```

`stop_physical_R_offset: 0.25` (Q5.5) idem — vérifier présence, ajouter si absent.

---

## 8. Tests requis (`tests/strategy/test_state_machine.py`)

Coverage ≥ 90 % branches incluses. Fixtures synthétiques uniquement.

### 8.1 Tests des helpers (10 tests)

| # | Cible | Cas | Description symbolique |
|---|---|---|---|
| 1 | `create_initial_state` | Nominal | TradeContext donné, state retourné = OPEN_RISK avec qty/mental/physical conformes |
| 2 | `update_physical_stop_with_monotonicity` | Premier placement | physical_stop=None, proposed > 0 → placé, event STOP_PHYSICAL_PLACED |
| 3 | `update_physical_stop_with_monotonicity` | Remontée | proposed > current → remonté, event STOP_PHYSICAL_UPDATED |
| 4 | `update_physical_stop_with_monotonicity` | Refus de descente | proposed < current → no-op, event=None |
| 5 | `update_physical_stop_with_monotonicity` | Égalité exacte | proposed == current → no-op, event=None |
| 6 | `check_exit_via_physical_stop` | physical_stop=None | retourne None |
| 7 | `check_exit_via_physical_stop` | low > stop | retourne None |
| 8 | `check_exit_via_physical_stop` | low ≤ stop | retourne ExitAction(qty, stop, STOP_PHYSICAL) |
| 9 | `apply_gap_at_open` | Gap normal | retourne None, pas d'exécution forcée |
| 10 | `apply_gap_at_open` | Gap up >= R-target + 0.5R en P0/P1 | retourne UpdateResult avec exit at open |

### 8.2 Tests des phases P0-P3 — cas C1-C12 (12 tests)

Décrits **symboliquement**. Tu construis les fixtures qui satisfont les contraintes.

| # | ID Q5 | Description symbolique | Outcome attendu |
|---|---|---|---|
| 11 | **C1** | P0 + barre suivante avec gap up à open ≥ R1 + 0.5R | Sortie 50 % at open via apply_gap_at_open, transition P0 → P1, gain réalisé > +0.5R sur la moitié |
| 12 | **C2** | P0 + barre suivante avec gap down à open ≤ stop_initial − 0.5R | Exit complet at open, perte > -1R sur position complète, transition CLOSED |
| 13 | **C3** | P0 + barre dont low ≤ stop_initial ET high ≥ R1 (same-day) | Convention pessimiste : exit complet via stop, perte = -1R, transition CLOSED. Pas de R1_HIT |
| 14 | **C4** | P0 + barre suivante avec gap up massif à open ≥ R2 + 0.5R | Sortie 50 % at open, placement physical_stop = entry_price (BE), transition P0 → P3 (saute P1 et P2). Cas extrême du gap |
| 15 | **C5** | P1 + barre dont low ≤ entry_price (BE traversé) | Placement physical_stop = low − 0.25R, transition P1 → P2. **PAS d'exit same-day** (cf SM-Q7). Si barre suivante low ≤ physical_stop → exit at physical_stop, CLOSED |
| 16 | C-supp | P1 + barre dont high ≥ R2 (R2 touché en P1) | Placement physical_stop = entry_price (BE), transition P1 → P3 (saute P2). Pas d'exit |
| 17 | C-supp | P1 + barre simultanée BE traversé ET R2 touché | Pessimiste : BE l'emporte → P2, pas P3 |
| 18 | C-supp | P2 + barre dont low ≤ physical_stop | Exit via priority 1, perte ou gain selon prix d'entry P1 vs physical_stop, CLOSED. Net trade ≈ +0.125R sur qty_initial (cf §3.4 design) |
| 19 | C-supp | P2 + barre dont high ≥ R2 (sans toucher physical_stop) | Replace physical_stop → entry_price (BE), transition P2 → P3 |
| 20 | C-supp | P3 + barre dont low ≤ BE (physical_stop) | Exit via priority 1, gain net = +0.25R × qty_initial, CLOSED |
| 21 | C-supp | P3 + barre dont low > BE pendant 5 jours consécutifs | Position reste en P3 toutes les barres. Pas de transition (P3 → P4 viendra de exit_engine au prochain vendredi) |
| 22 | C-supp | Phase TRAILING en input | NotImplementedError levée explicitement |

C6 à C12 du design Q5 §9 sont **hors scope** ce module (ils concernent P4 STAIRS/CLIMAX/HYPER, gérés par exit_engine).

### 8.3 Tests d'invariants (4 tests)

| # | Invariant | Description |
|---|---|---|
| 23 | **INV-1** | TradeContext n'est jamais muté par les fonctions du module (frozen + assertion test) |
| 24 | **INV-3** | Sur 100 séquences aléatoires de updates, aucun physical_stop ne descend (monkey test ou property test) |
| 25 | **INV-4** | Une barre ne produit jamais de transition multi-phase (P0 → P2 directement par exemple, sauf via gap C4 P0 → P3 explicitement spec'é) |
| 26 | **Détermisme** | Same input → same output, 2× consécutifs |

### 8.4 Tests de validation d'input (3 tests)

| # | Cas | Outcome |
|---|---|---|
| 27 | `update_position_daily` avec phase=CLOSED | ValueError |
| 28 | `update_position_daily` avec phase=TRAILING | NotImplementedError |
| 29 | OHLCV avec low > high | ValueError (input mal formé) |

**Total : 29 tests minimum**.

---

## 9. Critères d'acceptation revue stratège

- [ ] SM-Q1 à SM-Q8 implémentés conformément
- [ ] `Phase` enum dans `strategy/types.py` comme StrEnum
- [ ] `TradeState`, `StateMachineEvent`, `ExitAction`, `UpdateResult` frozen + slots
- [ ] Mutations via `dataclasses.replace` exclusivement
- [ ] `update_position_daily` lève NotImplementedError si phase=TRAILING
- [ ] `update_position_daily` lève ValueError si phase=CLOSED
- [ ] `apply_gap_at_open` retourne `UpdateResult | None` proprement
- [ ] Helpers publics `update_physical_stop_with_monotonicity` et `check_exit_via_physical_stop` exposés
- [ ] SM-Q7 documentée explicitement dans la docstring de `update_position_daily` (pas d'exit same-day après placement physical_stop dans la même barre)
- [ ] 29 tests présents et verts (10 helpers + 12 cas C + 4 invariants + 3 validation input)
- [ ] Coverage `state_machine.py` ≥ 90 % branches
- [ ] 193 tests existants toujours verts
- [ ] `ExitEngineConfig` étendu si nécessaire avec `gap_open_threshold_R` et `stop_physical_R_offset`
- [ ] `ruff check` propre
- [ ] Discipline §0.2 vérification PYTHONPATH worktree appliquée
- [ ] Protocole fix-and-report appliqué pour ajustements numériques de fixtures (avec rapport explicite)

---

## 10. Hors scope (à NE PAS faire dans cette PR)

- ❌ Phase P4 (TRAILING) surveillance daily/weekly → `exit_engine.py` (module 5/14)
- ❌ Logique de bascule entre régimes STAIRS/CLIMAX/HYPER → `exit_engine.py`
- ❌ Détection swing low pour mental_stop STAIRS → déjà dans `swing_lows.py`
- ❌ Sortie dormant (Q5.12) → `exit_engine.py`
- ❌ Earnings avoidance → `corporate_actions.py` (module 7/14)
- ❌ Sérialisation TradeEvent finale (uuid, timestamp, payload riche) → `trade_log.py` (module 8/14). State_machine émet juste des `StateMachineEvent` typés.
- ❌ Cas C6-C12 du design Q5 §9 → P4-related, dans `exit_engine.py`
- ❌ Helper `compute_pnl_R` → réside dans `trade_log.py` ou `reporting/metrics.py`

---

## 11. Livrable attendu

1. Code nouveau : `strategy/state_machine.py`
2. Code modifié : `strategy/types.py` (ajout `Phase`, `TradeState`, `StateMachineEvent`, `StateMachineEventType`, `ExitAction`, `UpdateResult`)
3. Code modifié potentiellement : `strategy/config.py` (ajout `gap_open_threshold_R` et `stop_physical_R_offset` à ExitEngineConfig si absents)
4. YAML mis à jour si nécessaire : `configs/strategy_shl_us_v1.1.yaml`
5. Tests nouveaux : `tests/strategy/test_state_machine.py` (29 tests minimum)
6. Commit dédié, message suggéré :
   `Phase 3b: state_machine.py — P0-P3 phases + helpers réutilisables (SM-Q1-8, Q5.14 v2)`

À la livraison : nouvelle conversation claude.ai (revue stratège) avec ce brief + diff Git + sortie pytest + ruff + coverage. Cycle de revue habituel.

---

## 12. Notes méta pour ce module

**Complexité** : module le plus dense des autonomes Phase 3b. 5 phases × surveillance daily + gap + monotonicité + 12 cas extrêmes + helpers publics. Estimation 25-40 échanges total.

**Risque principal** : conflits same-day mal interprétés. La convention pessimiste §8.3 + SM-Q7 (rectification C5) doivent être absolument cristallines. En cas de doute, **stop & ask** plutôt que coder selon une interprétation ambiguë.

**Points de vigilance brief** : j'ai relu §3, §4, §8, §9 du design Q5 v1.2 en appliquant la discipline anti-monotonicité inter-conditions. SM-Q7 a été détectée par cette relecture côté stratège. Si pendant l'implémentation tu détectes une autre dérive du même type, **stop & ask** comme d'habitude — le score dérives stratège vs agent reste 1-7 cumulé, donc si tu vois quelque chose, c'est probablement réel.

**Réutilisation** : les 5 helpers publics (`create_initial_state`, `apply_gap_at_open`, `update_physical_stop_with_monotonicity`, `check_exit_via_physical_stop`, et la fonction principale `update_position_daily`) seront tous appelés par `exit_engine.py` (module 5/14). Soigner les signatures et docstrings — c'est la dernière fois que ces fonctions seront définies, après c'est de la consommation.

---

*Brief généré conjointement par Claude Strategist et Jean-Yves le 3 mai 2026. Version 1.0, lock SM-Q1-8 et SM-Q7 (rectification C5 stratège). Engagements stratège appliqués : descriptions symboliques, anti-monotonicité inter-conditions vérifiée.*
