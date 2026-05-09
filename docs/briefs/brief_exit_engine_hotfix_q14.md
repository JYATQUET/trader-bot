# Brief hotfix — `exit_engine.py` EXE-Q14 (gap-down P4)

**Module** : `strategy/exit_engine.py` (modification ciblée)
**Phase** : 3b — hotfix module 5
**Source spec** : `q5_weekly_stairs_design.md` v1.2 §8.2 (Q5.4-bis) + §8.3 + ce brief
**Tests cibles** : `tests/strategy/test_exit_engine.py` (3-4 tests additionnels)
**Coverage** : maintien ≥ 95 %, branches incluses
**Locked decisions** : EXE-Q14
**Auteurs spec** : Claude Strategist + Jean-Yves
**Date lock** : 3 mai 2026

---

## 0. Contexte

Lors de la livraison module 5 (`exit_engine.py`), F&R #3 a documenté que le brief n'incluait pas de gap handling pour P4. L'implémentation littérale a été fidèle au brief : en cas de gap_down sous physical_stop, priorité 1 (`check_exit_via_physical_stop`) déclenche un exit at `physical_stop`, pas at `open`.

**Conséquence** : un trade en P4 STAIRS avec `physical_stop = 95` qui subit un gap_down à `open = 92` (R = 6, donc gap massif > 0.5R sous stop) serait enregistré comme exit at 95, alors que le **prix réel d'exécution est 92**. PnL backtest faussement optimiste sur les gaps en P4.

**Lock EXE-Q14** : en P4, si gap_down massif (open ≤ physical_stop − 0.5R) détecté à l'ouverture, exit at open via Q5.4-bis. Symétrie avec le comportement P0-P3 implémenté dans `state_machine.apply_gap_at_open`.

---

## 1. Modification à apporter

### 1.1 Nouveau helper privé dans `exit_engine.py`

```python
def _apply_gap_down_p4(
    state: TradeState,
    ctx: TradeContext,
    ohlcv: DailyBar,
    config: ExitEngineConfig,
) -> UpdateResult | None:
    """
    EXE-Q14 : en P4, vérifie si l'open de la barre est en gap down massif
    sous physical_stop (≤ physical_stop − gap_open_threshold_r × r_initial).
    
    Si oui, exit immédiat at open avec reason="GAP_DOWN".
    Si non (ou physical_stop None), retourne None — la logique daily P4 normale
    suit (priorité 1 puis priorité 2 régime).
    
    Symétrie avec state_machine.apply_gap_at_open pour P0-P3.
    """
    if state.physical_stop is None:
        return None
    
    threshold = config.gap_open_threshold_r * ctx.r_initial
    gap_trigger = state.physical_stop - threshold
    
    if ohlcv.open <= gap_trigger:
        new_state = dataclasses.replace(state, phase=Phase.CLOSED)
        event = StateMachineEvent(
            event_type="EXIT_STOP_PHYSICAL",
            payload={
                "execution_price": float(ohlcv.open),
                "physical_stop": state.physical_stop,
                "gap_down": True,  # discriminant vs exit normal
                "trigger": gap_trigger,
            },
        )
        action = ExitAction(
            qty=state.qty,
            execution_price=float(ohlcv.open),
            reason="GAP_DOWN",
        )
        return UpdateResult(new_state=new_state, events=[event], exit_action=action)
    
    return None
```

### 1.2 Intégration dans `_update_p4_daily`

```python
def _update_p4_daily(state, ctx, ohlcv, current_regime, config):
    # EXE-Q14 : gap_down massif AVANT priorité 1 normale
    gap_result = _apply_gap_down_p4(state, ctx, ohlcv, config)
    if gap_result is not None:
        return gap_result
    
    # Priorité 1 : exit physical_stop normal (low ≤ physical_stop)
    exit_action = check_exit_via_physical_stop(state, ohlcv)
    if exit_action is not None:
        # ... logique existante inchangée ...
    
    # Priorité 2 : logique régime
    # ... logique existante inchangée ...
```

**Important** : EXE-Q14 s'applique **avant** la priorité 1 normale. Si l'open est gap_down massif, on retourne immédiatement sans passer par `check_exit_via_physical_stop`. Si l'open n'est pas gap_down (mais le low de la barre touche quand même physical_stop), priorité 1 normale s'applique avec `execution_price = physical_stop`.

### 1.3 Comparaison stricte ou inclusive ?

**Lock** : `≤` inclusif (cohérent Q5.4-bis du design Q5 v1.2 §8.2 : "Gap down défavorable : open ≤ stop − 0.5 × R_initial → exécution at open"). Cohérent aussi avec `state_machine.apply_gap_at_open` qui utilise probablement la même convention.

À vérifier dans le code module 4 que `apply_gap_at_open` utilise bien `≤` pour gap_down, sinon harmoniser.

---

## 2. Tests à ajouter (3-4 minimum)

| # | Cas symbolique | Outcome attendu |
|---|---|---|
| 1 | **EXE-Q14 nominal** : P4 STAIRS, physical_stop=95, r_initial=6, gap_threshold=0.5, ohlcv.open=92 (≤ 95 − 3 = 92) | ExitAction(execution_price=92, reason="GAP_DOWN"), phase=CLOSED, event EXIT_STOP_PHYSICAL avec payload.gap_down=True |
| 2 | **Limite stricte** : P4 STAIRS, gap_trigger atteint exactement (open == physical_stop − threshold) | ExitAction at open via gap (≤ inclusif) |
| 3 | **Pas de gap** : P4 STAIRS, open > physical_stop − threshold mais low ≤ physical_stop | Priorité 1 normale, ExitAction(execution_price=physical_stop, reason="STOP_PHYSICAL"). EXE-Q14 ne fire pas. |
| 4 | **physical_stop=None** : P4 STAIRS, gap_down massif mais physical_stop=None | EXE-Q14 retourne None, logique régime normale s'applique (mental_stop incursion etc.) |

Tests symboliques ; construis les fixtures qui satisfont les contraintes. Test #3 est crucial pour vérifier que EXE-Q14 ne dégrade pas le comportement existant en l'absence de gap.

---

## 3. Critères d'acceptation revue stratège

- [ ] Helper `_apply_gap_down_p4` ajouté à `exit_engine.py`
- [ ] Appel en première étape de `_update_p4_daily`, avant priorité 1
- [ ] EXE-Q14 utilise `≤` inclusif sur le seuil gap (cohérent Q5.4-bis et module 4)
- [ ] Event `EXIT_STOP_PHYSICAL` avec payload.gap_down=True (réutilise event existant, discriminant via flag)
- [ ] ExitAction.reason="GAP_DOWN" (existant module 4)
- [ ] 3-4 tests présents et verts
- [ ] 279 tests existants toujours verts
- [ ] Coverage exit_engine.py reste ≥ 95 %
- [ ] `ruff check` propre
- [ ] Discipline pré-pytest worktree appliquée

---

## 4. Hors scope

- ❌ Modification de `state_machine.apply_gap_at_open` — déjà correct pour P0-P3
- ❌ Nouveau StateMachineEventType — réutilisation d'EXIT_STOP_PHYSICAL avec flag payload
- ❌ Modification de la logique régime P4 — uniquement ajout du gap check en amont

---

## 5. Livrable attendu

1. Code modifié : `strategy/exit_engine.py` (+ helper `_apply_gap_down_p4`, intégration `_update_p4_daily`)
2. Tests nouveaux : 3-4 tests dans `tests/strategy/test_exit_engine.py`
3. Commit dédié, message suggéré :
   `Phase 3b: exit_engine hotfix — EXE-Q14 gap-down P4 exit at open`

À la livraison : nouvelle conversation claude.ai (revue stratège) avec ce brief + diff + sortie pytest + ruff + coverage.

---

## 6. Notes méta

### 6.1 Cause racine

Le brief module 5 §4 (algorithme daily P4) ne mentionnait que priorité 1 (physical_stop check) + priorité 2 (régime). J'ai oublié d'inclure la symétrie avec P0-P3 où `apply_gap_at_open` est appelé en amont. C'est précisément le type de sous-spécification que mon engagement "relire signature ↔ pseudo-code" doit éliminer pour les briefs futurs.

### 6.2 Estimation cycle

5-7 échanges total pour ce hotfix. Implémentation directe, tests ciblés.

---

*Brief hotfix généré par Claude Strategist + Jean-Yves le 3 mai 2026. EXE-Q14 lock.*
