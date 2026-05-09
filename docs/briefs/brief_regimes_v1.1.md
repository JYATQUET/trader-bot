# Brief implémentation — `regimes.py` (nouveau module) — v1.1

**Module** : `strategy/regimes.py` (nouveau)
**Phase** : 3b — module 3/14
**Source spec** : `docs/q5_weekly_stairs_design.md` v1.1 §6 + ce brief
**Source formation** : [Source: Sortir_de_position__Fond_Blanc_.pdf] (reconnaissance climax / hyper climax)
**Tests cibles** : `tests/strategy/test_regimes.py` (nouveau)
**Coverage** : ≥ 90 %, branches incluses
**Locked decisions** : Q5.13, Q5.14 (rectification spec §6.2), REG-Q1 à REG-Q6
**Auteurs spec** : Claude Strategist + Jean-Yves
**Date lock** : 3 mai 2026

---

## ⚠️ Changement v1.0 → v1.1

Le brief précédent (v1.0) référençait `amp_R(1)` dans la branche compound HYPER. Sous la définition §6.1, `amp_R(1) ≡ bar_range_R(T)` par identité mathématique, ce qui rendait le AND `bar_range_R > 3 AND amp_R(1) > 4.5` redondant.

**v1.1 lock REG-Q6** : la branche compound utilise `amp_R(2)` (cumul 2 semaines incluant T). Les deux conditions du AND deviennent indépendantes par construction.

Spec source rectifiée : `q5_weekly_stairs_design.md` v1.1, §6.2 + §12.2 + Q5.14. Voir IDEA-009 pour traçabilité.

---

## 0. Discipline pré-implémentation

### 0.1 Vérification anti-overlap

```bash
grep -rn -i "regime\|amplitude_R\|hyper_climax\|stairs" dev/trader-bot/src/
```

Module **nouveau**. Attendu zéro match runtime hors `docs/`. Si match dans `pivot.py`, `swing_lows.py` ou ailleurs → stop, rapporte avant code.

### 0.2 Discipline pytest worktree (IDEA-008)

```bash
python -c "import trader_bot.strategy.regimes as M; print(M.__file__)"
```

Vérifier path worktree. Sinon : `PYTHONPATH=$PWD/src pytest ...`. Cf `docs/phase_3b_tooling_dette.md`.

---

## 1. Objectif

Implémenter la **détection du régime P4** (STAIRS / CLIMAX / HYPER_CLIMAX) sur la base de l'amplitude weekly mesurée en R-units.

**Périmètre strict** : `regimes.py` est un module de **detection at point in time**. Étant donné un historique weekly et un R_initial, retourne le régime à la date implicite `T = weekly_history.index[-1]`.

**Hors scope explicite** :
- ❌ Logique sticky / non-sticky (Q5.13 transitions) → `exit_engine.py` (module 5/14)
- ❌ Mental stop / physical stop logic (§6.4) → `exit_engine.py`
- ❌ Effet d'une bascule sur un trade en cours → `exit_engine.py`
- ❌ Tests sur stocks réels (NVDA/ENPH/AAPL) → validation TV manuelle Jean-Yves, pas dans CI

---

## 2. Définition formelle (locked §6.1 + §6.2 v1.1)

### 2.1 Amplitude en R-units sur fenêtre de N barres

Pour une fenêtre de N barres hebdo se terminant au vendredi T :

```
window = weekly_bars couvrant les N derniers vendredis (inclusivement T)
amplitude_R(N) = (max(window['high']) - min(window['low'])) / R_initial
```

**Identité notable** : `amplitude_R(1) ≡ bar_range_R(T)` par construction. Cette identité est documentée dans la spec source v1.1 et est la raison de la rectification REG-Q6.

### 2.2 Détection (priorité descendante) — v1.1

```
si amp_R(3) > 4.5
   OU (bar_range_R(T) > 3.0 ET amp_R(2) > 4.5)       ← v1.1 : amp_R(2), pas amp_R(1)
       → HYPER_CLIMAX

sinon si amp_R(4) > 3.5
       → CLIMAX

sinon
       → STAIRS
```

où `bar_range_R(T) = (high(T) - low(T)) / R_initial` (range de la barre T uniquement).

**Sémantique branche 2 compound** : "barre T à range exceptionnel (> 3R) **et** mouvement cumulé sur 2 dernières semaines (incluant T) > 4.5R". Les deux conditions sont indépendantes (avec `amp_R(2) ≠ bar_range_R(T)` en général).

### 2.3 Comparaisons strictes (REG-Q1)

Tous les seuils utilisent `>` strict (pas `>=`). Conséquences :
- `amp_R(4) == 3.5` exactement → STAIRS (pas CLIMAX)
- `amp_R(3) == 4.5` exactement → CLIMAX si amp_R(4) > 3.5, sinon STAIRS
- `bar_range_R == 3.0` exactement → branche compound HYPER non déclenchée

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
    hyper_climax_amp_3w: float          # default 4.5
    hyper_climax_bar_threshold_R: float # default 3.0
    hyper_climax_amp_2w: float          # default 4.5  (v1.1 : était _amp_1w)
    climax_amp_4w: float                # default 3.5
```

Pas de defaults sur le dataclass. Defaults sur le Pydantic config (cf §6).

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

---

## 4. Algorithme (pseudo-code) — v1.1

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
    amp_2 = amplitude_R(weekly_history, N=2, R_initial=R_initial)  # v1.1 : était N=1
    last_bar = weekly_history.iloc[-1]
    bar_range_R = float(last_bar["high"] - last_bar["low"]) / R_initial
    
    # HYPER_CLIMAX prioritaire (deux branches OR)
    if amp_3 > thresholds.hyper_climax_amp_3w:
        return Regime.HYPER_CLIMAX
    if (bar_range_R > thresholds.hyper_climax_bar_threshold_R
        and amp_2 > thresholds.hyper_climax_amp_2w):
        return Regime.HYPER_CLIMAX
    
    # CLIMAX
    amp_4 = amplitude_R(weekly_history, N=4, R_initial=R_initial)
    if amp_4 > thresholds.climax_amp_4w:
        return Regime.CLIMAX
    
    # STAIRS par défaut
    return Regime.STAIRS
```

**Notes implémentation** :
- Module **pur** : pas de logging, pas de side effect
- Slicing positionnel `iloc[-N:]` (robuste face aux indices irréguliers)
- Conversions `float()` explicites pour éviter les pandas scalars
- L'identité `amp_R(1) ≡ bar_range_R(T)` n'est pas exploitée (on calcule `amp_R(2)` qui n'est PAS identique à `bar_range_R(T)`)

---

## 5. Décisions verrouillées (récap v1.1)

| ID | Décision |
|---|---|
| **§6.2 spec littérale v1.1** | Formules + seuils 4.5R/4.5R/3.0R/3.5R inchangés ; **amp_R(2) au lieu de amp_R(1)** dans branche compound |
| **Q5.13** | Transitions de régime (sticky/non-sticky) hors scope ce module |
| **Q5.14 (v1.1)** | Branche compound HYPER : `bar_range_R > 3 AND amp_R(2) > 4.5` (au lieu de amp_R(1)) — rectification spec |
| **REG-Q1** | Comparaisons `>` strictes sur tous les seuils |
| **REG-Q2** | `len(weekly_history) < 4` → `ValueError` fail-fast |
| **REG-Q3** | Seuils via dataclass `RegimeThresholds` obligatoire |
| **REG-Q4** | Premier paramètre = `R_initial: float` (pas `TradeContext`) |
| **REG-Q5** | T implicite = `weekly_history.index[-1]`, pas de paramètre `as_of` |
| **REG-Q6 (v1.1)** | Branche compound utilise `amp_R(2)` au lieu de `amp_R(1)` ; param YAML renommé `hyper_climax_amp_2w` |

---

## 6. YAML schema — v1.1

`ExitEngineConfig` existe déjà (créée pour `swing_lows.py`). **Étendre, pas recréer.**

### 6.1 `configs/strategy_shl_us_v1.1.yaml`

Ajouter à la section `exit_engine:` existante :

```yaml
exit_engine:
  swing_low_k_max: 5                  # déjà présent (module 2)
  hyper_climax_amp_3w: 4.5            # NOUVEAU
  hyper_climax_bar_threshold_R: 3.0   # NOUVEAU
  hyper_climax_amp_2w: 4.5            # NOUVEAU (v1.1 — était amp_1w en spec v1.0)
  climax_amp_4w: 3.5                  # NOUVEAU
```

### 6.2 Pydantic dans `strategy/config.py`

Étendre `ExitEngineConfig` :

```python
class ExitEngineConfig(BaseModel):
    swing_low_k_max: int = Field(default=5, ge=2, le=20)         # existant
    hyper_climax_amp_3w: float = Field(default=4.5, gt=0)        # NOUVEAU
    hyper_climax_bar_threshold_R: float = Field(default=3.0, gt=0)   # NOUVEAU
    hyper_climax_amp_2w: float = Field(default=4.5, gt=0)        # NOUVEAU (v1.1)
    climax_amp_4w: float = Field(default=3.5, gt=0)              # NOUVEAU
```

**Construction du `RegimeThresholds`** : à faire au call site `exit_engine`. Pas de helper `from_config()` dans cette PR (wiring exit_engine prématuré).

---

## 7. Tests requis (`tests/strategy/test_regimes.py`)

Coverage ≥ 90 % avec **branches incluses**. Fixtures synthétiques uniquement.

### 7.1 Tests `amplitude_R`

| # | Cas | Setup | Expected |
|---|---|---|---|
| 1 | **Nominal** | weekly_bars de 5 barres, highs/lows contrôlés, N=3 | amplitude calculée correctement |
| 2 | **N=1** (barre courante uniquement) | Une barre avec high=110, low=100, R_initial=2 | (110-100)/2 = 5.0 |
| 3 | **R_initial invalide** | R_initial=0 ou négatif | ValueError |
| 4 | **N invalide** | N=0 ou négatif | ValueError |
| 5 | **Historique insuffisant** | len(weekly_bars)=3, N=4 | ValueError |

### 7.2 Tests `detect_regime` — v1.1 (tests #9 à #11 reformulés)

| # | Cas | Setup | Expected | Branche couverte |
|---|---|---|---|---|
| 6 | **STAIRS nominal** | amp_3 ≈ 2R, amp_4 ≈ 2.5R, bar_range ≈ 1R, amp_2 ≈ 1.5R | `Regime.STAIRS` | Default fall-through |
| 7 | **CLIMAX nominal** | amp_3 ≈ 3R (sous seuil), amp_4 = 4R (au-dessus 3.5) | `Regime.CLIMAX` | `amp_4 > 3.5` |
| 8 | **HYPER branche 1 — `amp_3 > 4.5`** | amp_3 = 5R | `Regime.HYPER_CLIMAX` | Première condition OR |
| **9 (v1.1)** | **HYPER branche 2 OK** | bar_range(T) = 3.5R, amp_R(2) = 5R, amp_R(3) ≤ 4.5R | `Regime.HYPER_CLIMAX` | Seconde condition OR — les deux conjonctions vraies |
| **10 (v1.1)** | **bar_range OK mais amp_2 insuffisant** | bar_range(T) = 3.5R, amp_R(2) = 4R, amp_R(3) ≤ 4.5R, amp_R(4) ≤ 3.5R | **Pas HYPER, pas CLIMAX** → STAIRS | Cond. 2 partielle (premier vrai, second faux) |
| **11 (v1.1)** | **amp_2 OK mais bar_range insuffisant** | bar_range(T) = 2R, amp_R(2) = 5R, amp_R(3) ≤ 4.5R, amp_R(4) ≤ 3.5R | **Pas HYPER, pas CLIMAX** → STAIRS | Cond. 2 partielle (premier faux, second vrai) |
| 12 | **Seuil exact CLIMAX** (REG-Q1 strict) | amp_4 = 3.5 exactement | `Regime.STAIRS` (strict, pas inclusif) | Limite seuil |
| 13 | **Seuil exact HYPER amp_3** (REG-Q1 strict) | amp_3 = 4.5 exactement, amp_4 = 4 | `Regime.CLIMAX` (pas HYPER) | Limite seuil |
| 14 | **Priorité HYPER sur CLIMAX** | amp_3 = 5R ET amp_4 = 5R | `Regime.HYPER_CLIMAX` (HYPER prioritaire) | Ordre d'évaluation |
| 15 | **Historique insuffisant** | len(weekly_history) = 3 | ValueError | REG-Q2 |
| 16 | **R_initial invalide** | R_initial = 0 | ValueError | Validation input |
| 17 | **Détermisme** | Appel 2× sur même input | Résultats identiques | Pureté |

**Indication construction setups #9, #10, #11** :

Avec `amp_R(2)` indépendant de `bar_range_R(T)`, les setups deviennent constructibles. Exemple #9 :
- T-1 : high=104, low=96 → range T-1 = 8 (en absolu)
- T : high=109, low=99 → range T = 10, donc avec R_initial=2.857 → bar_range_R(T) ≈ 3.5
- amp_R(2) = (max(109, 104) - min(99, 96)) / 2.857 = (109 - 96) / 2.857 ≈ 4.55 → > 4.5 ✓
- amp_R(3) avec barre T-2 plus calme → ≤ 4.5

L'agent ajustera les valeurs précises pour matcher les conditions ; ces chiffres sont indicatifs.

---

## 8. Critères d'acceptation revue stratège

- [ ] §6.2 spec v1.1 + Q5.14 + REG-Q1 à REG-Q6 implémentés conformément
- [ ] `Regime` enum dans `strategy/types.py` comme `StrEnum`
- [ ] `RegimeThresholds` dans `strategy/types.py` comme `@dataclass(frozen=True)` avec `hyper_climax_amp_2w` (pas `_amp_1w`)
- [ ] `amplitude_R` et `detect_regime` fonctions pures
- [ ] Code utilise `amp_R(2)` dans la branche compound (pas amp_R(1))
- [ ] Signature `detect_regime` avec `R_initial: float` direct
- [ ] T implicite via `weekly_history.index[-1]`
- [ ] 17 tests présents et verts (#9, #10, #11 avec setups v1.1 constructibles)
- [ ] Coverage `regimes.py` ≥ 90 % avec branches couvertes
- [ ] Branches OR HYPER_CLIMAX testées séparément (#8, #9, #10, #11)
- [ ] Tests des seuils stricts (#12, #13) verts
- [ ] 167 tests existants toujours verts
- [ ] `ExitEngineConfig` étendu avec `hyper_climax_amp_2w` (pas `_amp_1w`)
- [ ] YAML mis à jour avec les 4 nouveaux seuils (incluant `hyper_climax_amp_2w`)
- [ ] `ruff check` propre
- [ ] Discipline §0.2 vérification PYTHONPATH worktree appliquée

---

## 9. Hors scope

- ❌ Helper `RegimeThresholds.from_config(config)` → wiring `exit_engine` prématuré, à faire dans module 5/14
- ❌ Logique sticky / non-sticky → `exit_engine.py` consomme `detect_regime` from scratch chaque vendredi (§6.3)
- ❌ Update du `mental_stop` selon régime (§6.4) → `exit_engine.py`
- ❌ Tests stocks réels NVDA/ENPH/AAPL → validation TV manuelle, pas CI

---

## 10. Livrable attendu

1. Code nouveau : `strategy/regimes.py`
2. Code modifié : `strategy/types.py` (ajout `Regime`, `RegimeThresholds`), `strategy/config.py` (extension `ExitEngineConfig`)
3. YAML mis à jour : `configs/strategy_shl_us_v1.1.yaml` (extension section `exit_engine:`)
4. Tests nouveaux : `tests/strategy/test_regimes.py`
5. Commit dédié, message suggéré :
   `Phase 3b: regimes.py — P4 regime detection (STAIRS/CLIMAX/HYPER_CLIMAX, REG-Q1-6, Q5.14 v1.1)`

À la livraison : nouvelle conversation claude.ai (revue stratège) avec ce brief + diff Git + sortie pytest + ruff + coverage.

---

*Brief généré conjointement par Claude Strategist et Jean-Yves le 3 mai 2026. Version 1.1, lock REG-Q6 / Q5.14 ajouté suite à découverte agent Trader.*
