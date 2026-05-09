# Brief implémentation — `levels.py` extension `entry_max`

**Module** : `strategy/levels.py`
**Phase** : 3b — premier item à implémenter
**Source spec** : `docs/state_machine_design.md` §2.3 + §7.4 + ce brief
**Source formation** : [Source: Sizer_le_R_le_Stop_loss_et_la_zone_entree_max__Fond_Blanc_.pdf]
**Tests cibles** : `tests/strategy/test_levels.py` (extension)
**Coverage** : ≥ 90 % sur les modifications
**Auteurs spec** : Claude Strategist + Jean-Yves
**Date lock** : 3 mai 2026

---

## 1. Objectif

Ajouter le calcul de `entry_max` (règle 1/1) à `compute_levels()`. L'attribut sera consommé par `order_engine` (implémenté plus tard dans Phase 3b) pour rejeter à l'open lundi les exécutions trop hautes.

**Formule** :

```
entry_max = pivot + (pivot − low_micro_base)
```

où `low_micro_base = min(low_adjusted_daily)` sur K barres ouvrées strictement antérieures à la date du `BreakoutCandle`.

---

## 2. Décisions verrouillées (B2-LEV.1 à B2-LEV.7)

| ID | Décision | Justification |
|---|---|---|
| **B2-LEV.1** | Ancrage fenêtre = `breakout_candle.date` (pas `signal_date`) | Fidélité formation : "la micro-base qui précède le breakout". Le breakout daily peut tomber n'importe quel jour de la semaine. |
| **B2-LEV.2** | Fenêtre **exclusive** du breakout candle : `[breakout_date − K, breakout_date − 1]` (K barres ouvrées) | "qui précède" → strict. Le breakout candle n'est plus de la consolidation. |
| **B2-LEV.3** | `low` = prix ajustés | Cohérence Q7 (locked Phase 2). |
| **B2-LEV.4** | `pivot` dans la formule = `entry_price_target` (variable locale dans levels.py) | Source unique de vérité pour le niveau de cassure. |
| **B2-LEV.5** | Si `low_micro_base >= pivot` (pathologique) : `entry_max = NaN` | Mathématiquement entry_max ≤ pivot rendrait la règle 1/1 incohérente. Rejet en aval. |
| **B2-LEV.6** | Si < K barres daily disponibles : `entry_max = NaN` | Cohérent B4.4 (skip si données incomplètes). Pas de fallback K réduit (déterminisme). |
| **B2-LEV.7** | `entry_max` figé au signal_date, transporté immutable dans `PendingOrder` | INV-1 cohérence : aucun recalcul lundi (aucune nouvelle barre daily entre vendredi close et lundi open). |

---

## 3. API étendue

### 3.1 Dataclass `ComputedLevels`

```python
@dataclass(frozen=True)
class ComputedLevels:
    entry_price_target: float    # existant
    entry_max: float             # NOUVEAU — peut être NaN
    stop_initial: float          # existant
    R: float                     # existant
    qty: int                     # existant
    R1: float                    # existant
    R2: float                    # existant
```

### 3.2 Signature `compute_levels()`

```python
def compute_levels(
    weekly_history: pd.DataFrame,
    daily_history: pd.DataFrame,         # NOUVEAU
    pivot: Pivot,
    breakout_candle: BreakoutCandle,     # NOUVEAU
    config: StrategyConfig,
    capital_eur: float,
    fx_rate_usd_per_eur: float,
) -> ComputedLevels:
    ...
```

**Note call sites** : aucun call site Phase 2 réel en orchestrateur (order_engine pas implémenté). Les call sites en tests existants doivent être mis à jour avec les deux nouveaux paramètres. À vérifier dans la base si Phase 2 a un point d'appel orchestrant filters→levels.

---

## 4. Algorithme (pseudo-code)

```python
def _compute_entry_max(
    daily_history: pd.DataFrame,
    breakout_date: date,
    pivot_level: float,
    K: int,
) -> float:
    # 1. Barres strictement avant breakout_date (B2-LEV.2)
    bars_before = daily_history.loc[daily_history.index < breakout_date]

    # 2. B2-LEV.6 : vérifier disponibilité
    if len(bars_before) < K:
        logger.warning(
            "entry_max: insufficient daily history "
            "(have=%d, need=%d, breakout_date=%s)",
            len(bars_before), K, breakout_date,
        )
        return float("nan")

    # 3. K dernières barres avant breakout
    window = bars_before.tail(K)

    # 4. low_micro_base sur prix ajustés (B2-LEV.3)
    low_micro_base = window["low"].min()

    # 5. B2-LEV.5 : sanity check
    if low_micro_base >= pivot_level:
        logger.warning(
            "entry_max: low_micro_base (%.4f) >= pivot (%.4f), "
            "signal will be rejected",
            low_micro_base, pivot_level,
        )
        return float("nan")

    # 6. Règle 1/1
    return pivot_level + (pivot_level - low_micro_base)
```

**Intégration dans `compute_levels()`** : appeler `_compute_entry_max()` après le calcul de `entry_price_target`, en passant `pivot_level=entry_price_target` (B2-LEV.4). Le résultat (float ou NaN) est stocké tel quel dans `ComputedLevels.entry_max`.

**Pas de logique de rejet dans `levels.py`** : `levels.py` reste un calculateur pur. Le rejet du signal sur `isnan(entry_max)` est traité en aval par `order_engine` ou par l'orchestrateur de sélection (à instruire dans leurs briefs respectifs).

---

## 5. YAML schema

### 5.1 `configs/strategy_shl_us_v1.1.yaml`

Ajouter (ou étendre la section `levels:` si elle existe déjà) :

```yaml
levels:
  entry_max:
    lookback_daily_bars: 10
```

### 5.2 Pydantic dans `strategy/config.py`

```python
class EntryMaxConfig(BaseModel):
    lookback_daily_bars: int = Field(default=10, ge=3, le=60)


class LevelsConfig(BaseModel):
    entry_max: EntryMaxConfig = EntryMaxConfig()
```

À rattacher à la classe `StrategyConfig` existante (créer le sous-modèle `LevelsConfig` si pas encore présent).

---

## 6. Tests requis

Fichier : `tests/strategy/test_levels.py` (extension).

Une fixture factory `make_daily_bars(...)` est encouragée pour générer des historiques contrôlés.

| # | Cas | Setup | Expected |
|---|---|---|---|
| 1 | Nominal | pivot=100, lows uniformes 95, K=10 | entry_max = 105 |
| 2 | Base profonde | pivot=100, low_min=90 dans la fenêtre | entry_max = 110 |
| 3 | Base serrée | pivot=100, low_min=98 dans la fenêtre | entry_max = 102 |
| 4 | B2-LEV.2 exclusivité | low très bas placé SUR le breakout candle | ce low ignoré, calcul sur K barres précédentes |
| 5 | B2-LEV.5 invalide | low_min = 101 (au-dessus pivot 100) | entry_max = NaN + warning loggé |
| 6 | B2-LEV.6 insuffisant | 7 barres daily avant breakout, K=10 | entry_max = NaN + warning loggé |
| 7 | B2-LEV.7 immutabilité | re-call après ajout d'une barre daily post-signal | même résultat (preuve de non-régression future) |
| 8 | K extrêmes | K=3 puis K=60 sur même historique | les deux finis ; monotonie : K↑ ⇒ low potentiellement plus bas ⇒ entry_max ↑ ou égal |

**Test invariance split** (recommandé, optionnel) : split mid-window sur données ajustées, vérifier cohérence du résultat.

---

## 7. Critères d'acceptation revue stratège

- [ ] B2-LEV.1 à B2-LEV.7 implémentés conformément
- [ ] `ComputedLevels` reste `@dataclass(frozen=True)`
- [ ] Signature `compute_levels()` étendue avec `daily_history` + `breakout_candle`
- [ ] 8 tests présents et verts
- [ ] 148 tests Phase 2 existants toujours verts (zéro régression)
- [ ] Coverage `levels.py` ≥ 90 %
- [ ] Logs niveau WARNING (pas DEBUG) pour les cas NaN
- [ ] YAML schema validé Pydantic, defaults appliqués
- [ ] `ruff check` propre

---

## 8. Hors scope (à NE PAS faire dans cette PR)

- ❌ Gestion du rejet signal en aval (`CANCELLED_INVALID_LEVELS` / `CANCELLED_INSUFFICIENT_HISTORY`) → traité dans le brief `order_engine.py`
- ❌ Définition de `PendingOrder` → spec déjà dans `state_machine_design.md` §2.2, sera implémenté avec `order_engine.py`
- ❌ Pyramidage / multiples entrées → Q5.1 locked, hors Phase 3
- ❌ Refactor de `levels.py` au-delà de l'ajout strict des paramètres et de l'attribut

---

## 9. Livrable attendu

1. Code modifié : `strategy/levels.py`, `strategy/config.py`
2. YAML mis à jour : `configs/strategy_shl_us_v1.1.yaml`
3. Tests : extension `tests/strategy/test_levels.py`
4. Commit dédié, message suggéré :
   `Phase 3b: levels.py — add entry_max computation (1/1 rule, B2-LEV.1-7)`

À la livraison : ouvrir une nouvelle conversation claude.ai (revue stratège) avec ce brief + le diff Git. Cycle de revue habituel.

---

*Brief généré conjointement par Claude Strategist et Jean-Yves le 3 mai 2026. Version 1.0.*
