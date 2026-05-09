# Brief implémentation — `exit_engine.py` (orchestrateur, nouveau module)

**Module** : `strategy/exit_engine.py` (nouveau)
**Phase** : 3b — module 5/14
**Source spec** : `docs/q5_weekly_stairs_design.md` v1.2 §3.5, §3.6, §4, §6, §7 + ce brief
**Source formation** : [Source: Sortir_de_position__Fond_Blanc_.pdf]
**Tests cibles** : `tests/strategy/test_exit_engine.py` (nouveau)
**Coverage** : ≥ 90 %, branches incluses
**Locked decisions** : Q5.1 à Q5.14 v2 + EXE-Q1 à EXE-Q13
**Auteurs spec** : Claude Strategist + Jean-Yves
**Date lock** : 3 mai 2026

---

## 0. Discipline pré-implémentation

### 0.1 Vérification anti-overlap

```bash
grep -rn -i "exit_engine\|update_position_weekly\|enter_trailing\|update_regime\|check_dormant\|update_mental_stop" dev/trader-bot/src/
```

Module **nouveau**. Attendu zéro match runtime hors `docs/`. Si match dans `state_machine.py`, `regimes.py`, `swing_lows.py` → stop, rapporte avant code.

### 0.2 Discipline pytest worktree (IDEA-008)

```bash
python -c "import trader_bot.strategy.exit_engine as M; print(M.__file__)"
```

Vérifier path worktree. Sinon : `PYTHONPATH=$PWD/src pytest ...`.

---

## 1. Objectif et périmètre

### 1.1 Objectif

Implémenter l'**orchestrateur final de la gestion de position** pour la phase P4 (TRAILING) dans ses 3 régimes (STAIRS / CLIMAX / HYPER_CLIMAX), plus le **mécanisme de sortie dormant** (Q5.12).

Le module compose les 4 modules livrés en Phase 3b :
- `state_machine.py` (5 helpers réutilisables) — module 4
- `regimes.detect_regime` — module 3
- `swing_lows.find_validated_swing_low` — module 2
- `levels` extension entry_max — module 1 (consommé indirectement via TradeContext)

### 1.2 Périmètre strict (EXE-Q1 lock — pure orchestration)

**En périmètre** :
- ✅ Surveillance daily P0-P4 (wrapper unifié EXE-Q2)
- ✅ Surveillance weekly P3 → P4 transition + P4 régime evolution + dormant
- ✅ Logique daily des 3 régimes P4 (STAIRS/CLIMAX/HYPER)
- ✅ Logique weekly de mise à jour mental_stop selon régime
- ✅ Mécanisme dormant Q5.12

**Hors scope explicite** :
- ❌ Phases P0-P3 surveillance daily → délégué à `state_machine.update_position_daily`
- ❌ Détection signal entrée + règle 1/1 → `levels.py` (livré) + `order_engine.py` (module 6)
- ❌ PENDING → OPEN_RISK transition → `order_engine.py` (module 6)
- ❌ Earnings avoidance + splits + dividendes → `corporate_actions.py` (module 7)
- ❌ Sérialisation TradeEvent finale → `trade_log.py` (module 8)
- ❌ Orchestration backtest globale → `backtest/runner.py` (module 11)
- ❌ Sélection signaux + sizing portfolio → `portfolio_engine.py` (module 9)

`exit_engine` est pur Python : prend en input des données (state, ctx, OHLCV, weekly history, config), retourne des `UpdateResult`. Pas de I/O, pas de logging.

---

## 2. Types nécessaires (liste exhaustive — engagement post-module 4)

À ajouter dans `strategy/types.py` (extension Phase 3) :

### 2.1 Type nouveau : `Regime` consommé

`Regime` enum existe déjà (livré module 3). Pas de modification.

### 2.2 Type nouveau pour exit_engine : aucun

Le module réutilise les types existants :
- `TradeContext` (livré module 4)
- `TradeState` (livré module 4)
- `Phase` (livré module 4)
- `DailyBar` (livré module 4)
- `StateMachineEvent`, `StateMachineEventType` (livré module 4) — étendu (cf §2.3)
- `ExitAction` (livré module 4) — étendu (cf §2.3)
- `UpdateResult` (livré module 4)
- `Regime` (livré module 3)
- `RegimeThresholds` (livré module 3)
- `SwingLow` (livré module 2)

### 2.3 Extensions mineures aux types existants

**StateMachineEventType — ajout** : 3 nouveaux event types pour P4 :

```python
StateMachineEventType = Literal[
    # Existants module 4
    "R1_HIT", "BE_TRAVERSED", "R2_HIT",
    "STOP_PHYSICAL_PLACED", "STOP_PHYSICAL_UPDATED", "EXIT_STOP_PHYSICAL",
    # NOUVEAUX module 5
    "REGIME_ENTERED",        # première entrée P4 (P3 → P4)
    "REGIME_CHANGED",        # bascule régime en P4
    "EXIT_DORMANT",          # sortie via Q5.12
    "MENTAL_STOP_UPDATED",   # mise à jour mental_stop (STAIRS/CLIMAX) au weekly close
]
```

**ExitAction.reason — ajout** : un nouveau motif :

```python
reason: Literal[
    # Existants module 4
    "STOP_PHYSICAL", "GAP_DOWN", "GAP_UP", "TARGET",
    # NOUVEAU module 5
    "DORMANT",
]
```

Pas de nouveau dataclass à ce module — uniquement des extensions de Literal.

---

## 3. API publique

### 3.1 Fonction `update_position_daily` — wrapper unifié (EXE-Q2)

```python
def update_position_daily(
    state: TradeState,
    ctx: TradeContext,
    ohlcv: DailyBar,
    config: ExitEngineConfig,
    current_regime: Regime | None = None,
) -> UpdateResult:
    """
    Évalue une barre daily pour un trade dans n'importe quelle phase.
    
    Dispatch interne :
    - Phase ∈ {OPEN_RISK, OPEN_HALF_BE, OPEN_HALF_BE_PHYSICAL, OPEN_FREE} :
      délègue à state_machine.update_position_daily.
    - Phase == TRAILING : applique logique P4 propre à ce module
      (current_regime obligatoire dans ce cas).
    - Phase == CLOSED : raise ValueError.
    
    `current_regime` : régime courant du trade en P4. Maintenu par le call site
    (backtest runner) entre weekly closes. None pour phases P0-P3.
    """
```

**Précondition stricte** : si phase=TRAILING, `current_regime` doit être non-None. Sinon ValueError.

**Délégation P0-P3** : appel direct à `state_machine.update_position_daily(state, ctx, ohlcv)` qui gère apply_gap puis logique normale. Le wrapper exit_engine **ne fait que dispatcher**, ne rajoute rien à la logique P0-P3.

### 3.2 Fonction `update_position_weekly` (EXE-Q3)

```python
def update_position_weekly(
    state: TradeState,
    ctx: TradeContext,
    weekly_history: pd.DataFrame,
    config: ExitEngineConfig,
) -> UpdateResult:
    """
    Évaluation à la clôture vendredi APRÈS update_position_daily du vendredi.
    
    Précondition : weekly_history.index[-1] est le vendredi courant T,
                   et include la barre weekly close de cette semaine.
    
    Dispatch :
    - Phase OPEN_FREE (P3) : transition P3 → P4. Calcule régime, calcule mental_stop
      selon régime, transition phase. Émet REGIME_ENTERED.
    - Phase TRAILING : re-calcule régime (peut bascule), met à jour mental_stop selon
      régime courant, évalue dormant. Émet REGIME_CHANGED si bascule, MENTAL_STOP_UPDATED
      si stop changé, EXIT_DORMANT si sortie dormant.
    - Autres phases : no-op (retourne UpdateResult avec new_state=state, events=[],
      exit_action=None).
    """
```

### 3.3 Helpers internes (privés, préfixés `_`)

À implémenter pour structurer le code, pas exposés publiquement :

```python
def _update_p4_daily(
    state: TradeState,
    ctx: TradeContext,
    ohlcv: DailyBar,
    current_regime: Regime,
    config: ExitEngineConfig,
) -> UpdateResult:
    """Dispatch P4 daily selon current_regime."""

def _update_p4_stairs_daily(state, ctx, ohlcv, config) -> UpdateResult: ...
def _update_p4_climax_daily(state, ctx, ohlcv, config) -> UpdateResult: ...
def _update_p4_hyper_daily(state, ctx, ohlcv, config) -> UpdateResult: ...

def _detect_regime_at_close(weekly_history, ctx, config) -> Regime:
    """Construit RegimeThresholds depuis config et appelle regimes.detect_regime."""

def _compute_mental_stop_for_regime(
    regime: Regime,
    weekly_history: pd.DataFrame,
    ctx: TradeContext,
    config: ExitEngineConfig,
) -> float | None:
    """
    Calcule le mental_stop selon le régime au vendredi T.
    - STAIRS : low du dernier creux validé, ou entry_price si aucun.
    - CLIMAX : max(low du dernier creux validé, low de la barre weekly close).
              Si pas de creux validé : max(entry_price, low weekly close).
    - HYPER  : None.
    """

def _check_dormant(
    state: TradeState,
    ctx: TradeContext,
    weekly_history: pd.DataFrame,
    config: ExitEngineConfig,
) -> bool:
    """
    Q5.12 : True si position en P3 ou P4 ET progression < seuil sur 12+12 semaines.
    """
```

---

## 4. Algorithme daily P4 (les 3 régimes)

### 4.1 Ordre d'évaluation commun (EXE-Q12)

Pour les 3 régimes en P4, ordre strict :

1. **Priorité 1 absolue** : `state_machine.check_exit_via_physical_stop(state, ohlcv)`. Si ExitAction → CLOSED, retourne immédiatement avec event `EXIT_STOP_PHYSICAL`.
2. **Priorité 2** : logique spécifique au régime (cf §4.2-4.4).

### 4.2 STAIRS daily (EXE-Q4)

```
Si state.mental_stop is not None:
    Si ohlcv.low < state.mental_stop  (incursion strict <, EXE-Q4):
        proposed = ohlcv.low - config.stop_physical_r_offset * ctx.r_initial
        new_state, event = state_machine.update_physical_stop_with_monotonicity(
            state, proposed
        )
        # Émet event STOP_PHYSICAL_PLACED ou STOP_PHYSICAL_UPDATED selon helper
        return UpdateResult(new_state, [event], None)
    Sinon : hold, retourne no-op
Sinon (mental_stop None — cas dégénéré) : hold
```

**Note** : si mental_stop est None en STAIRS (cas dégénéré jamais atteint en pratique sous spec), on hold. La construction du mental_stop est garantie au weekly close (cf §5).

### 4.3 CLIMAX daily

Identique à STAIRS daily. Le mental_stop diffère (cf §5.2 weekly), mais la surveillance daily est la même : conversion mental → physical sur incursion stricte.

### 4.4 HYPER_CLIMAX daily (EXE-Q5)

```
Si ohlcv.close > ohlcv.open  (bar haussière strict >, EXE-Q5):
    proposed = ohlcv.low - config.stop_physical_r_offset * ctx.r_initial
    new_state, event = state_machine.update_physical_stop_with_monotonicity(
        state, proposed
    )
    return UpdateResult(new_state, [event] if event else [], None)
Sinon (bar baissière ou doji) : hold, no-op
```

**Note importante** : en HYPER, on n'utilise PAS mental_stop (state.mental_stop=None par construction). Le placement du physical_stop se fait directement à chaque clôture haussière. INV-3 garantit qu'il ne descend jamais.

### 4.5 Synthèse de la dispatch P4 daily

```python
def _update_p4_daily(state, ctx, ohlcv, current_regime, config):
    # Priorité 1 absolue : exit physical_stop
    exit_action = state_machine.check_exit_via_physical_stop(state, ohlcv)
    if exit_action is not None:
        new_state = dataclasses.replace(state, phase=Phase.CLOSED)
        event = StateMachineEvent("EXIT_STOP_PHYSICAL", payload={...})
        return UpdateResult(new_state, [event], exit_action)
    
    # Priorité 2 : logique régime
    match current_regime:
        case Regime.STAIRS: return _update_p4_stairs_daily(...)
        case Regime.CLIMAX: return _update_p4_climax_daily(...)
        case Regime.HYPER_CLIMAX: return _update_p4_hyper_daily(...)
```

---

## 5. Algorithme weekly P4 (EXE-Q7 ordre d'évaluation)

### 5.1 Pseudo-code orchestrateur weekly

```python
def update_position_weekly(state, ctx, weekly_history, config):
    # Phase OPEN_FREE (P3) : transition vers P4 (EXE-Q10)
    if state.phase == Phase.OPEN_FREE:
        regime = _detect_regime_at_close(weekly_history, ctx, config)
        mental_stop = _compute_mental_stop_for_regime(regime, weekly_history, ctx, config)
        new_state = dataclasses.replace(
            state,
            phase=Phase.TRAILING,
            mental_stop=mental_stop,
            # physical_stop conservé (BE depuis P3)
        )
        events = [StateMachineEvent("REGIME_ENTERED", payload={"regime": regime, ...})]
        return UpdateResult(new_state, events, exit_action=None)
    
    # Phase TRAILING : re-évaluation régime + mental_stop + dormant
    if state.phase == Phase.TRAILING:
        new_regime = _detect_regime_at_close(weekly_history, ctx, config)
        events = []
        
        # Détection bascule régime
        if new_regime != current_regime:  # current_regime fourni par call site
            events.append(StateMachineEvent("REGIME_CHANGED", payload={...}))
        
        # Recompute mental_stop (EXE-Q6 + EXE-Q13)
        new_mental_stop = _compute_mental_stop_for_regime(new_regime, weekly_history, ctx, config)
        if new_mental_stop != state.mental_stop:
            events.append(StateMachineEvent("MENTAL_STOP_UPDATED", payload={...}))
        
        # Note importante (EXE-Q6) : physical_stop sticky toujours, mental_stop recomputed
        new_state = dataclasses.replace(state, mental_stop=new_mental_stop)
        
        # Dormant check (EXE-Q7 ordre)
        if _check_dormant(new_state, ctx, weekly_history, config):
            close_friday = float(weekly_history.iloc[-1]["close"])
            events.append(StateMachineEvent("EXIT_DORMANT", payload={...}))
            new_state = dataclasses.replace(new_state, phase=Phase.CLOSED)
            exit_action = ExitAction(qty=new_state.qty, execution_price=close_friday, reason="DORMANT")
            return UpdateResult(new_state, events, exit_action)
        
        return UpdateResult(new_state, events, exit_action=None)
    
    # Autres phases : no-op
    return UpdateResult(state, [], exit_action=None)
```

### 5.2 Computation mental_stop selon régime (EXE-Q6 + EXE-Q13)

Cohérent design Q5 §6.4 :

| Régime | mental_stop |
|---|---|
| **STAIRS** | `low` du **creux validé le plus récent** (via `swing_lows.find_validated_swing_low(weekly_history, as_of=T, k_max=config.swing_low_k_max)`). Si `None` (aucun creux validé) → `mental_stop = ctx.entry_price` (BE). |
| **CLIMAX** | `max(low du creux validé, low de la barre weekly close T)`. Si pas de creux validé : `max(ctx.entry_price, low_weekly_close_T)` (jamais sous BE). |
| **HYPER_CLIMAX** | `None` (pas de mental_stop) |

**EXE-Q6 lock** : `physical_stop` toujours sticky (Q5.13 + INV-3). `mental_stop` recomputed à chaque vendredi close depuis zéro (pas de mémoire). En transition HYPER → STAIRS, mental_stop reset depuis swing_lows ; physical_stop conservé tel quel.

**EXE-Q13 lock** : entre deux vendredis, `mental_stop` est figé. La surveillance daily peut placer/remonter `physical_stop` (via incursion mental), mais ne touche jamais `mental_stop` lui-même.

### 5.3 Dormant — Q5.12 (EXE-Q7)

```python
def _check_dormant(state, ctx, weekly_history, config):
    # Activation : phase ∈ {P3, P4} (Q5.12)
    if state.phase not in {Phase.OPEN_FREE, Phase.TRAILING}:
        return False
    
    n_recent = config.dormant_window_recent_weeks
    n_previous = config.dormant_window_previous_weeks
    threshold = config.dormant_progression_R
    
    # Vérification historique suffisant
    if len(weekly_history) < n_recent + n_previous:
        return False
    
    recent = weekly_history.iloc[-n_recent:]
    previous = weekly_history.iloc[-(n_recent + n_previous):-n_recent]
    
    progression_r = (recent["high"].max() - previous["high"].max()) / ctx.r_initial
    return progression_r < threshold
```

Si `True` → exit at close vendredi, raison `DORMANT`, qty totale (pas de partial dormant exit).

---

## 6. Décisions verrouillées (récap)

| ID | Décision |
|---|---|
| **Q5.1 à Q5.13** | Cf design Q5 §11 v1.2 |
| **Q5.14 v2** | Branche compound HYPER avec gain_R (livré module 3) |
| **EXE-Q1** | Pure orchestration : compose state_machine + regimes + swing_lows. Pas de logique métier propre au-delà du wiring. |
| **EXE-Q2** | Wrapper unifié `update_position_daily` qui dispatch interne |
| **EXE-Q3** | Deux fonctions séparées daily / weekly |
| **EXE-Q4** | Incursion mental_stop = strict `<` (cohérent §6.4.1) |
| **EXE-Q5** | "Bar haussière" en HYPER = strict `close > open` |
| **EXE-Q6** | physical_stop sticky toujours, mental_stop recomputed chaque vendredi |
| **EXE-Q7** | Ordre weekly : daily du vendredi → si non exit, weekly logic (régime + mental_stop) → puis dormant |
| **EXE-Q8** | YAML : 4 nouveaux params dormant à ajouter |
| **EXE-Q9** | UpdateResult uniforme pour daily et weekly |
| **EXE-Q10** | Transition P3 → P4 exclusivement weekly close, jamais daily |
| **EXE-Q11** | Construction RegimeThresholds inline dans exit_engine (pas dans regimes.py) |
| **EXE-Q12** | Priorité physical_stop exit absolue, retour immédiat avant logique régime |
| **EXE-Q13** | mental_stop figé entre vendredis ; daily surveille seulement |

---

## 7. YAML schema — extension

`ExitEngineConfig` existe (modules 2-4). Ajouter les 4 params dormant.

### 7.1 `configs/strategy_shl_us_v1.1.yaml`

Ajouter à la section `exit_engine:` existante :

```yaml
exit_engine:
  # ... params existants (modules 2-4) ...
  dormant_window_recent_weeks: 12       # NOUVEAU (Q5.12)
  dormant_window_previous_weeks: 12     # NOUVEAU (Q5.12)
  dormant_progression_r: 0.5            # NOUVEAU (Q5.12)
  dormant_min_phase: "P3"               # NOUVEAU (Q5.12, informatif — phase d'activation minimale)
```

### 7.2 Pydantic `strategy/config.py`

```python
class ExitEngineConfig(BaseModel):
    # ... champs existants ...
    dormant_window_recent_weeks: int = Field(default=12, ge=4, le=52)
    dormant_window_previous_weeks: int = Field(default=12, ge=4, le=52)
    dormant_progression_r: float = Field(default=0.5, ge=0.0)
    dormant_min_phase: str = Field(default="P3", pattern=r"^P[0-4]$")
```

**Note `dormant_min_phase`** : informatif uniquement, codé en dur dans `_check_dormant` comme `phase ∈ {P3, P4}`. Le YAML est documentaire — si tu veux le relâcher à P2 plus tard, le code devra changer aussi.

---

## 8. Tests requis (`tests/strategy/test_exit_engine.py`)

Coverage ≥ 90 % branches incluses. Fixtures synthétiques. **Descriptions symboliques** — tu construis les fixtures.

### 8.1 Tests dispatch wrapper update_position_daily (5 tests)

| # | Phase d'entrée | Setup | Outcome attendu |
|---|---|---|---|
| 1 | OPEN_RISK (P0) | bar normale, low > stop | délégation à state_machine, no-op result |
| 2 | OPEN_HALF_BE_PHYSICAL (P2) | bar normale, low > physical_stop | délégation, no-op result |
| 3 | TRAILING avec current_regime=None | n'importe quelle bar | ValueError (current_regime requis si TRAILING) |
| 4 | CLOSED | n'importe quelle bar | ValueError |
| 5 | TRAILING avec current_regime=STAIRS, bar normale | low > mental_stop, low > physical_stop | no-op result |

### 8.2 Tests P4 daily — STAIRS (5 tests)

| # | Cas symbolique | Outcome |
|---|---|---|
| 6 | mental_stop défini, low < mental_stop strict | physical_stop placé via update_physical_stop_with_monotonicity, event STOP_PHYSICAL_PLACED ou _UPDATED |
| 7 | mental_stop défini, low == mental_stop exactement | no-op (incursion strict <, EXE-Q4) |
| 8 | mental_stop défini, low > mental_stop | no-op |
| 9 | physical_stop défini, low ≤ physical_stop (priorité 1) | exit immédiat, EXIT_STOP_PHYSICAL, CLOSED |
| 10 | physical_stop ET mental_stop définis, low ≤ physical_stop ET low < mental_stop same-day | exit physical_stop l'emporte (priorité 1, EXE-Q12) |

### 8.3 Tests P4 daily — HYPER_CLIMAX (5 tests)

| # | Cas symbolique | Outcome |
|---|---|---|
| 11 | bar haussière (close > open strict), pas de physical_stop | physical_stop placé, event |
| 12 | bar haussière, physical_stop existant, proposed > current | physical_stop remonté, event STOP_PHYSICAL_UPDATED |
| 13 | bar haussière, physical_stop existant, proposed < current | no-op (INV-3) |
| 14 | bar baissière (close < open) | no-op, physical_stop inchangé |
| 15 | bar doji exacte (close == open) | no-op (EXE-Q5 strict >) |

### 8.4 Tests P4 daily — CLIMAX (3 tests)

CLIMAX daily est identique à STAIRS daily — les 3 tests vérifient que le dispatch fonctionne et qu'il n'y a pas de divergence accidentelle :

| # | Cas symbolique | Outcome |
|---|---|---|
| 16 | mental_stop défini, low < mental_stop | physical_stop placé |
| 17 | mental_stop défini, low ≥ mental_stop | no-op |
| 18 | physical_stop défini, low ≤ physical_stop | exit |

### 8.5 Tests weekly P3 → P4 transition (4 tests)

| # | Cas symbolique | Outcome |
|---|---|---|
| 19 | P3, weekly_history déclenche STAIRS, creux validé existant | transition → TRAILING, mental_stop = low du creux, REGIME_ENTERED event avec regime=STAIRS |
| 20 | P3, weekly_history déclenche CLIMAX, creux validé existant | transition → TRAILING, mental_stop = max(low creux, low weekly close), REGIME_ENTERED |
| 21 | P3, weekly_history déclenche HYPER | transition → TRAILING, mental_stop=None, REGIME_ENTERED |
| 22 | P3, STAIRS, mais aucun creux validé | mental_stop = entry_price (BE fallback) |

### 8.6 Tests weekly P4 régime transitions (5 tests)

| # | Cas symbolique | Outcome |
|---|---|---|
| 23 | P4 STAIRS → STAIRS (régime stable) | mental_stop possiblement updated si nouveau creux validé > ancien, pas de REGIME_CHANGED |
| 24 | P4 STAIRS → CLIMAX | REGIME_CHANGED event, mental_stop recomputed selon CLIMAX |
| 25 | P4 STAIRS → HYPER | REGIME_CHANGED, mental_stop = None |
| 26 | P4 HYPER → STAIRS (Q5.13) | REGIME_CHANGED, mental_stop reset depuis swing_lows, physical_stop **inchangé** (sticky) |
| 27 | P4 CLIMAX → STAIRS | REGIME_CHANGED, mental_stop recomputed |

### 8.7 Tests dormant Q5.12 (4 tests)

| # | Cas symbolique | Outcome |
|---|---|---|
| 28 | P3, weekly_history < 24 semaines | _check_dormant retourne False (historique insuffisant) |
| 29 | P4 STAIRS, progression > 0.5R sur 24 semaines | _check_dormant False, pas d'exit |
| 30 | P4 STAIRS, progression < 0.5R sur 24 semaines | _check_dormant True, EXIT_DORMANT event, exit at close vendredi, CLOSED |
| 31 | P0/P1/P2 (hors scope dormant) | _check_dormant False même si progression < seuil |

### 8.8 Tests d'invariants et integration (5 tests)

| # | Invariant | Description |
|---|---|---|
| 32 | INV-3 monotonicité | sur 100 séquences daily P4 (STAIRS ou HYPER), physical_stop ne descend jamais. Seed fixé. |
| 33 | EXE-Q13 mental_stop fixe | mental_stop ne change pas entre 2 update_position_daily consécutifs en P4 STAIRS |
| 34 | EXE-Q10 transition exclusive weekly | trade en P3 sur 5 jours daily → reste P3, transition P4 uniquement au weekly suivant |
| 35 | EXE-Q12 priorité physical_stop | en P4 STAIRS avec physical_stop ET incursion mental_stop same-day, priorité 1 fire (exit), pas placement |
| 36 | Determinisme | exit_engine.update_position_daily même input 2× → même output |

### 8.9 Tests construction interne (3 tests)

| # | Cas | Outcome |
|---|---|---|
| 37 | _detect_regime_at_close construit RegimeThresholds depuis config et appelle regimes.detect_regime | retourne Regime correct selon données |
| 38 | _compute_mental_stop_for_regime STAIRS sans creux validé | retourne ctx.entry_price (BE) |
| 39 | _compute_mental_stop_for_regime CLIMAX | retourne max(low creux, low weekly close) ou max(BE, low weekly close) |

**Total : 39 tests minimum**.

---

## 9. Critères d'acceptation revue stratège

- [ ] EXE-Q1 à EXE-Q13 implémentés conformément
- [ ] StateMachineEventType étendu avec REGIME_ENTERED, REGIME_CHANGED, EXIT_DORMANT, MENTAL_STOP_UPDATED
- [ ] ExitAction.reason étendu avec "DORMANT"
- [ ] update_position_daily wrapper unifié dispatch correctement
- [ ] update_position_weekly gère P3 → P4 + P4 régime evolution + dormant
- [ ] Helpers internes (`_update_p4_daily`, `_update_p4_stairs_daily`, etc.) bien structurés
- [ ] `_compute_mental_stop_for_regime` retourne BE en fallback STAIRS sans creux validé
- [ ] `_check_dormant` activation P3+ uniquement (pas P0/P1/P2)
- [ ] EXE-Q4 incursion strict `<` (test au seuil exact = no-op)
- [ ] EXE-Q5 bar haussière strict `close > open` (test doji = no-op)
- [ ] EXE-Q12 priorité physical_stop absolue (test same-day priority)
- [ ] EXE-Q6 mental_stop recomputed each Friday, physical_stop sticky (test HYPER → STAIRS)
- [ ] EXE-Q10 transition P3 → P4 exclusivement weekly (test 5 jours en P3 sans transition)
- [ ] EXE-Q13 mental_stop fixe entre vendredis (test 2 updates daily consécutives)
- [ ] 39 tests présents et verts
- [ ] Coverage `exit_engine.py` ≥ 90 % avec branches
- [ ] 235 tests existants toujours verts
- [ ] `ExitEngineConfig` étendu avec 4 params dormant
- [ ] YAML mis à jour
- [ ] `ruff check` propre
- [ ] Discipline §0.2 PYTHONPATH worktree appliquée
- [ ] Protocole fix-and-report appliqué pour ajustements numériques de fixtures

---

## 10. Hors scope (à NE PAS faire dans cette PR)

- ❌ Phases P0-P3 surveillance daily → délégué à `state_machine.update_position_daily` (livré)
- ❌ PENDING → OPEN_RISK transition → `order_engine.py` (module 6)
- ❌ Earnings avoidance forcée → `corporate_actions.py` (module 7)
- ❌ Splits + dividendes → `corporate_actions.py` (module 7)
- ❌ TradeEvent serialization complète (uuid, timestamp, payload riche) → `trade_log.py` (module 8). exit_engine émet juste des `StateMachineEvent` typés.
- ❌ Boucle backtest globale + intégration runner → `backtest/runner.py` (module 11)
- ❌ Sélection signaux portfolio → `portfolio_engine.py` (module 9)
- ❌ Helper `RegimeThresholds.from_config()` exposé publiquement dans regimes.py — gardé inline dans exit_engine (EXE-Q11)
- ❌ Tests sur stocks réels → validation TV manuelle Jean-Yves, pas CI

---

## 11. Livrable attendu

1. Code nouveau : `strategy/exit_engine.py`
2. Code modifié : `strategy/types.py` (extension `StateMachineEventType` Literal + `ExitAction.reason` Literal)
3. Code modifié : `strategy/config.py` (extension `ExitEngineConfig` avec 4 params dormant)
4. YAML mis à jour : `configs/strategy_shl_us_v1.1.yaml`
5. Tests nouveaux : `tests/strategy/test_exit_engine.py` (39 tests minimum)
6. Commit dédié, message suggéré :
   `Phase 3b: exit_engine.py — P4 orchestrator (STAIRS/CLIMAX/HYPER + dormant, EXE-Q1-13)`

À la livraison : nouvelle conversation claude.ai (revue stratège) avec ce brief + diff Git + sortie pytest + ruff + coverage.

---

## 12. Notes méta

### 12.1 Complexité

Module **le plus dense de Phase 3b**. Composants assemblés :
- 5 helpers state_machine.py
- regimes.detect_regime + RegimeThresholds construction
- swing_lows.find_validated_swing_low
- 3 régimes P4 avec règles distinctes
- 2 transitions critiques (P3→P4, HYPER↔autres)
- Mécanisme dormant (12+12 semaines)
- 2 horloges distinctes (daily + weekly)

Estimation 30-50 échanges. Pas de course au commit.

### 12.2 Discipline anti-monotonicité appliquée stratège

J'ai relu §3.5, §3.6, §4, §6, §7 du design Q5 v1.2 en cherchant :
- Identités latentes entre métriques (style amp_R(1) ≡ bar_range_R(T)) : **aucune trouvée** sur P4
- Conditions composées AND/OR avec dépendance cachée : **aucune nouvelle trouvée**
- Tensions sticky vs recompute : **résolues par EXE-Q6 explicite**
- Timing transitions : **vérifié EXE-Q10 (exclusivement weekly)**
- Mental_stop daily vs weekly : **EXE-Q13 explicite (fixe entre vendredis)**

Si pendant l'implémentation tu détectes une dérive, **stop & ask** comme d'habitude. La fréquence reste statistiquement basse (1 dérive tous les 4-5 modules sur les briefs récents avec discipline appliquée), mais l'orchestrateur a plus de surface combinatoire que les modules autonomes.

### 12.3 Réutilisation après cette PR

Après livraison exit_engine, les modules consommateurs sont :
- `backtest/runner.py` (module 11) qui orchestre la boucle complète
- `portfolio_engine.py` (module 9) qui appelle exit_engine pour les positions ouvertes

Soigner les signatures de `update_position_daily` et `update_position_weekly` — c'est la dernière fois qu'elles sont définies.

### 12.4 Ce module termine la "couche logique" Phase 3b

Après livraison :
- ✅ Modules 1-5 : couche logique stratégie complète (entrée + sortie + régimes + transitions)
- ⏳ Modules 6-9 : couche execution + portfolio (order_engine, corporate_actions, trade_log, portfolio_engine)
- ⏳ Modules 10-12 : couche backtest infrastructure
- ⏳ Modules 13-14 : couche reporting

C'est un jalon naturel pour une pause-recap après livraison.

---

*Brief généré conjointement par Claude Strategist et Jean-Yves le 3 mai 2026. Version 1.0, lock EXE-Q1-13. Discipline anti-monotonicité inter-régimes ET inter-phases appliquée côté stratège avant publication.*
