# Brief implémentation — `regimes.py` (nouveau module)

**Module** : `strategy/regimes.py` (nouveau)
**Phase** : 3b — module 3/14
**Source spec** : `docs/q5_weekly_stairs_design.md` §6 + ce brief
**Source formation** : [Source: Sortir_de_position__Fond_Blanc_.pdf] (reconnaissance climax / hyper climax)
**Tests cibles** : `tests/strategy/test_regimes.py` (nouveau)
**Coverage** : ≥ 90 %, branches incluses
**Locked decisions** : Q5.13 (transitions traitées en aval, pas ici), spec §6.2 littérale, REG-Q1 à REG-Q5 (ci-dessous)
**Auteurs spec** : Claude Strategist + Jean-Yves
**Date lock** : 3 mai 2026

---

## 0. Discipline pré-implémentation

### 0.1 Vérification anti-overlap

Avant tout code :

```bash
grep -rn -i "regime\|amplitude_R\|hyper_climax\|stairs" dev/trader-bot/src/
```

Module **nouveau**. Attendu zéro match runtime hors `docs/`. Si match dans `pivot.py`, `swing_lows.py` ou ailleurs → stop, rapporte avant code.

### 0.2 Discipline pytest worktree (IDEA-008)

Avant chaque `pytest` depuis le worktree :

```bash
python -c "import trader_bot.strategy.regimes as M; print(M.__file__)"
```

Vérifier que le path pointe vers le worktree courant. Sinon : `PYTHONPATH=$PWD/src pytest ...`. Cf `docs/phase_3b_tooling_dette.md`.

---

## 1. Objectif

Implémenter la **détection du régime P4** (STAIRS / CLIMAX / HYPER_CLIMAX) sur la base de l'amplitude weekly mesurée en R-units.

**Périmètre strict** : `regimes.py` est un module de **detection at point in time**. Étant donné un historique weekly et un R_initial, retourne le régime à la date implicite `T = weekly_history.index[-1]`.

**Hors scope explicite** :
- ❌ Logique sticky / non-sticky (Q5.13 transitions) → `exit_engine.py` (module 5/14)
- ❌ Mental stop / physical stop logic (§6.4) → `exit_engine.py`
- ❌ Effet d'une bascule sur un trade en cours → `exit_engine.py`
- ❌ Tests sur stocks réels (NVDA/ENPH/AAPL) → validation TV manuelle Jean-Yves, pas dans CI

`regimes.py` est appelé par `exit_engine` à chaque vendredi close pendant un trade en P4. À cette occasion seule.

---

## 2. Définition formelle (locked §6.1 + §6.2)

### 2.1 Amplitude en R-units sur fenêtre de N barres

Pour une fenêtre de N barres hebdo se terminant au vendredi T :

```
window = weekly_bars couvrant les N derniers vendredis (inclusivement T)
amplitude_R(N) = (max(window['high']) - min(window['low'])) / R_initial
```

### 2.2 Détection (priorité descendante)

```
si amp_R(3) > 4.5
   OU (bar_range_R(T) > 3.0 ET amp_R(1) > 4.5)
       → HYPER_CLIMAX

sinon si amp_R(4) > 3.5
       → CLIMAX

sinon
       → STAIRS
```

où `bar_range_R(T) = (high(T) - low(T)) / R_initial` (range de la barre T uniquement).

### 2.3 Comparaisons strictes (REG-Q1)

Tous les seuils utilisent `>` strict (pas `>=`). Conséquences :
- `amp_R(4) == 3.5` exactement → STAIRS (pas CLIMAX)
- `amp_R(3) == 4.5` exactement → CLIMAX si amp_R(4) > 3.5, sinon STAIRS
- `bar_range_R == 3.0` exactement → branche HYPER non déclenchée par cette voie

---

## 3. API

### 3.1 Enum `Regime`

```python
class Regime(StrEnum):
    STAIRS = "STAIRS"
    CLIMAX = "CLIMAX"
    HYPER_CLIMAX = "HYPER_CLIMAX"
```

À placer dans `strategy/types.py` (extension Phase 3).

### 3.2 Dataclass `RegimeThresholds` (REG-Q3)

```python
@dataclass(frozen=True)
class RegimeThresholds:
    hyper_climax_amp_3w: float       # default 4.5
    hyper_climax_bar_threshold_R: float  # default 3.0
    hyper_climax_amp_1w: float       # default 4.5
    climax_amp_4w: float             # default 3.5
```

Nota : pas de defaults sur le dataclass lui-même. Les defaults sont sur le Pydantic config (cf §6). Le dataclass est immutable et passé en dépendance par le call site.

À placer dans `strategy/types.py`.

### 3.3 Fonction utilitaire `amplitude_R`

```python
def amplitude_R(
    weekly_bars: pd.DataFrame,
    N: int,
    R_initial: float,
) -> float:
    """
    Amplitude des N dernières barres weekly en R-units.
    
    weekly_bars : DataFrame indexé par vendredi, colonnes high/low requises.
    N : taille de la fenêtre (>= 1)
    R_initial : > 0
    
    Retourne (max(high N-window) - min(low N-window)) / R_initial.
    
    Lève ValueError si len(weekly_bars) < N ou R_initial <= 0.
    """
    ...
```

### 3.4 Fonction publique `detect_regime`

```python
def detect_regime(
    weekly_history: pd.DataFrame,
    R_initial: float,                  # REG-Q4 : float direct, pas TradeContext
    thresholds: RegimeThresholds,      # REG-Q3 : dataclass obligatoire
) -> Regime:
    """
    Détecte le régime à T = weekly_history.index[-1] (REG-Q5 contrat implicite).
    
    weekly_history : ≥ 4 barres weekly (REG-Q2)
    R_initial : > 0
    thresholds : seuils chiffrés
    
    Retourne Regime.STAIRS | CLIMAX | HYPER_CLIMAX.
    
    Lève ValueError si len(weekly_history) < 4 ou R_initial <= 0.
    """
    ...
```

**Pas de paramètre `as_of`** (REG-Q5) : T est implicitement `weekly_history.index[-1]`. Le call site (`exit_engine`) filtre `weekly_history` à la date d'évaluation avant l'appel.

---

## 4. Algorithme (pseudo-code)

```python
def amplitude_R(weekly_bars, N, R_initial):
    if R_initial <= 0:
        raise ValueError(f"R_initial must be > 0, got {R_initial}")
    if N < 1:
        raise ValueError(f"N must be >= 1, got {N}")
    if len(weekly_bars) < N:
        raise ValueError(
            f"weekly_bars has {len(weekly_bars)} rows, need >= {N}"
        )
    
    window = weekly_bars.iloc[-N:]
    return float(window["high"].max() - window["low"].min()) / R_initial


def detect_regime(weekly_history, R_initial, thresholds):
    if R_initial <= 0:
        raise ValueError(f"R_initial must be > 0, got {R_initial}")
    if len(weekly_history) < 4:
        raise ValueError(
            f"weekly_history has {len(weekly_history)} rows, "
            f"need >= 4 for CLIMAX detection"
        )
    
    amp_3 = amplitude_R(weekly_history, N=3, R_initial=R_initial)
    amp_1 = amplitude_R(weekly_history, N=1, R_initial=R_initial)
    last_bar = weekly_history.iloc[-1]
    bar_range_R = float(last_bar["high"] - last_bar["low"]) / R_initial
    
    # HYPER_CLIMAX prioritaire (deux branches OR)
    if amp_3 > thresholds.hyper_climax_amp_3w:
        return Regime.HYPER_CLIMAX
    if (bar_range_R > thresholds.hyper_climax_bar_threshold_R
        and amp_1 > thresholds.hyper_climax_amp_1w):
        return Regime.HYPER_CLIMAX
    
    # CLIMAX
    amp_4 = amplitude_R(weekly_history, N=4, R_initial=R_initial)
    if amp_4 > thresholds.climax_amp_4w:
        return Regime.CLIMAX
    
    # STAIRS par défaut
    return Regime.STAIRS
```

**Notes implémentation** :
- Module **pur** : pas de logging, pas de side effect (le call site loggera si besoin via les events `REGIME_ENTERED` / `REGIME_CHANGED` cf state_machine §4.2)
- Slicing positionnel `iloc[-N:]` (robuste face aux indices irréguliers)
- Pas de cache : la fonction est rapide, la mémoization éventuelle sera au niveau call site
- Conversions `float()` explicites pour éviter les pandas scalars qui peuvent surprendre en aval

---

## 5. Décisions verrouillées (récap)

| ID | Décision |
|---|---|
| **§6.2 spec littérale** | Formules + seuils 4.5R/4.5R/3.0R/3.5R inchangés |
| **Q5.13** | Transitions de régime (sticky/non-sticky) hors scope ce module |
| **REG-Q1** | Comparaisons `>` strictes sur tous les seuils |
| **REG-Q2** | `len(weekly_history) < 4` → `ValueError` fail-fast |
| **REG-Q3** | Seuils via dataclass `RegimeThresholds` obligatoire (pas 4 floats individuels) |
| **REG-Q4** | Premier paramètre = `R_initial: float` (pas `TradeContext`) |
| **REG-Q5** | T implicite = `weekly_history.index[-1]`, pas de paramètre `as_of` |

---

## 6. YAML schema

`ExitEngineConfig` existe déjà (créée pour `swing_lows.py`). **Étendre, pas recréer.**

### 6.1 `configs/strategy_shl_us_v1.1.yaml`

Ajouter à la section `exit_engine:` existante :

```yaml
exit_engine:
  swing_low_k_max: 5             # déjà présent (module 2)
  hyper_climax_amp_3w: 4.5        # NOUVEAU
  hyper_climax_bar_threshold_R: 3.0   # NOUVEAU
  hyper_climax_amp_1w: 4.5        # NOUVEAU
  climax_amp_4w: 3.5              # NOUVEAU
```

### 6.2 Pydantic dans `strategy/config.py`

Étendre `ExitEngineConfig` :

```python
class ExitEngineConfig(BaseModel):
    swing_low_k_max: int = Field(default=5, ge=2, le=20)        # existant
    hyper_climax_amp_3w: float = Field(default=4.5, gt=0)        # NOUVEAU
    hyper_climax_bar_threshold_R: float = Field(default=3.0, gt=0)   # NOUVEAU
    hyper_climax_amp_1w: float = Field(default=4.5, gt=0)        # NOUVEAU
    climax_amp_4w: float = Field(default=3.5, gt=0)              # NOUVEAU
```

**Validations Pydantic ajoutées** :
- `gt=0` sur les seuils (un seuil négatif ou nul casserait toute la logique)
- Pas de borne supérieure stricte (laisser la latitude pour tuning Phase 3 backtest)

**Construction du `RegimeThresholds`** : à faire au call site `exit_engine` quand il appellera `detect_regime`. Dans cette PR, ne pas créer de helper `from_config()` — ce serait du wiring exit_engine prématuré.

---

## 7. Tests requis (`tests/strategy/test_regimes.py`)

Coverage ≥ 90 % avec **branches incluses**. Fixtures synthétiques uniquement (pas de fetch yfinance).

### 7.1 Tests `amplitude_R`

| # | Cas | Setup | Expected |
|---|---|---|---|
| 1 | **Nominal** | weekly_bars de 5 barres, highs/lows contrôlés, N=3 | amplitude calculée correctement, valeur attendue calée sur fixture |
| 2 | **N=1** (barre courante uniquement) | Une barre avec high=110, low=100, R_initial=2 | (110-100)/2 = 5.0 |
| 3 | **R_initial invalide** | R_initial=0 ou négatif | ValueError |
| 4 | **N invalide** | N=0 ou négatif | ValueError |
| 5 | **Historique insuffisant** | len(weekly_bars)=3, N=4 | ValueError |

### 7.2 Tests `detect_regime`

| # | Cas | Setup | Expected | Branche couverte |
|---|---|---|---|---|
| 6 | **STAIRS nominal** | amp_3 ≈ 2R, amp_4 ≈ 2.5R, bar_range ≈ 1R | `Regime.STAIRS` | Default fall-through |
| 7 | **CLIMAX nominal** | amp_3 ≈ 3R (sous seuil), amp_4 = 4R (au-dessus 3.5) | `Regime.CLIMAX` | `amp_4 > 3.5` |
| 8 | **HYPER branche 1 — `amp_3 > 4.5`** | amp_3 = 5R | `Regime.HYPER_CLIMAX` | Première condition OR |
| 9 | **HYPER branche 2 — `bar_range > 3 ET amp_1 > 4.5`** | amp_3 ≤ 4.5 mais bar_range = 3.5R, amp_1 = 5R | `Regime.HYPER_CLIMAX` | Seconde condition OR |
| 10 | **HYPER branche 2 partielle — `bar_range > 3` mais `amp_1 ≤ 4.5`** | bar_range = 3.5R, amp_1 = 4R | **Pas** HYPER (amp_4 décide entre STAIRS/CLIMAX) | Cond. 2 partielle, faux |
| 11 | **HYPER branche 2 partielle — `amp_1 > 4.5` mais `bar_range ≤ 3`** | bar_range = 2R, amp_1 = 5R, amp_3 ≤ 4.5 | **Pas** HYPER | Cond. 2 partielle, faux |
| 12 | **Seuil exact CLIMAX** (REG-Q1 strict) | amp_4 = 3.5 exactement | `Regime.STAIRS` (strict, pas inclusif) | Limite seuil |
| 13 | **Seuil exact HYPER amp_3** (REG-Q1 strict) | amp_3 = 4.5 exactement, amp_4 = 4 | `Regime.CLIMAX` (pas HYPER) | Limite seuil |
| 14 | **Priorité HYPER sur CLIMAX** | amp_3 = 5R ET amp_4 = 5R | `Regime.HYPER_CLIMAX` (HYPER prioritaire) | Ordre d'évaluation |
| 15 | **Historique insuffisant** | len(weekly_history) = 3 | ValueError | REG-Q2 |
| 16 | **R_initial invalide** | R_initial = 0 | ValueError | Validation input |
| 17 | **Détermisme** | Appel 2× sur même input | Résultats identiques | Pureté |

**17 tests minimum**. Couverture des branches OR HYPER explicite (tests 8, 9, 10, 11) — c'est le risque principal de régression.

---

## 8. Critères d'acceptation revue stratège

- [ ] §6.2 spec littérale + REG-Q1 à REG-Q5 implémentés conformément
- [ ] `Regime` enum dans `strategy/types.py` comme `StrEnum`
- [ ] `RegimeThresholds` dans `strategy/types.py` comme `@dataclass(frozen=True)`
- [ ] `amplitude_R` et `detect_regime` fonctions pures (pas de side effect, pas de logging)
- [ ] Signature `detect_regime` avec `R_initial: float` direct (pas `TradeContext`)
- [ ] `RegimeThresholds` obligatoire (pas de default sur la fonction)
- [ ] T implicite via `weekly_history.index[-1]` (pas de paramètre `as_of`)
- [ ] 17 tests présents et verts
- [ ] Coverage `regimes.py` ≥ 90 % avec branches couvertes
- [ ] Toutes les branches du OR HYPER_CLIMAX testées séparément (#8, #9, #10, #11)
- [ ] Tests des seuils stricts (#12, #13) verts
- [ ] 167 tests existants (148 Phase 2 + 8 entry_max + 11 swing_lows) toujours verts
- [ ] `ExitEngineConfig` étendu, pas recréé
- [ ] YAML mis à jour avec les 4 nouveaux seuils
- [ ] `ruff check` propre
- [ ] Discipline §0.2 vérification PYTHONPATH worktree appliquée

---

## 9. Hors scope (à NE PAS faire dans cette PR)

- ❌ Helper `RegimeThresholds.from_config(config)` → wiring `exit_engine` prématuré, à faire dans module 5/14
- ❌ Logique sticky / pas-sticky → `exit_engine.py` consomme `detect_regime` from scratch chaque vendredi (§6.3)
- ❌ Update du `mental_stop` selon régime (§6.4) → `exit_engine.py`
- ❌ Tests stocks réels NVDA/ENPH/AAPL → validation TV manuelle, pas CI

---

## 10. Livrable attendu

1. Code nouveau : `strategy/regimes.py`
2. Code modifié : `strategy/types.py` (ajout `Regime`, `RegimeThresholds`), `strategy/config.py` (extension `ExitEngineConfig`)
3. YAML mis à jour : `configs/strategy_shl_us_v1.1.yaml` (extension section `exit_engine:`)
4. Tests nouveaux : `tests/strategy/test_regimes.py`
5. Commit dédié, message suggéré :
   `Phase 3b: regimes.py — P4 regime detection (STAIRS/CLIMAX/HYPER_CLIMAX, REG-Q1-5)`

À la livraison : nouvelle conversation claude.ai (revue stratège) avec ce brief + diff Git + sortie pytest + ruff + coverage. Cycle de revue habituel.

---

*Brief généré conjointement par Claude Strategist et Jean-Yves le 3 mai 2026. Version 1.0.*
