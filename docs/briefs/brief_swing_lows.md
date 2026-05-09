# Brief implémentation — `swing_lows.py` (nouveau module)

**Module** : `strategy/swing_lows.py` (nouveau)
**Phase** : 3b — module 2/14
**Source spec** : `docs/q5_weekly_stairs_design.md` §5 + ce brief
**Source formation** : [Source: Sortir_de_position__Fond_Blanc_.pdf] (sortie escalier hebdo)
**Tests cibles** : `tests/strategy/test_swing_lows.py` (nouveau)
**Coverage** : ≥ 90 %
**Locked decisions** : Q5.6 (module séparé de `pivot.py`), Q5.10 (définition creux), SWING-Q1 à SWING-Q5 (ci-dessous)
**Auteurs spec** : Claude Strategist + Jean-Yves
**Date lock** : 3 mai 2026

---

## 0. Discipline pré-implémentation

### 0.1 Vérification anti-overlap (préempte LEV-style dérive)

Avant d'écrire la moindre ligne, lance :

```bash
grep -rn -i "swing\|trough\|low_validated\|validated_low" dev/trader-bot/src/
```

Attendu : zéro match runtime hors `docs/`. `swing_lows.py` est un module **nouveau** (Q5.6 lock). Si surprise (par exemple `pivot.py` contient un helper privé `_find_swing_low`) → stop, rapporte avant code.

### 0.2 Discipline pytest worktree (IDEA-008)

Avant chaque `pytest` depuis le worktree :

```bash
python -c "import trader_bot.strategy.<module> as M; print(M.__file__)"
```

Si le path retourné ne pointe pas vers le worktree courant : utiliser `PYTHONPATH=$PWD/src pytest ...`. Cf `docs/phase_3b_tooling_dette.md`.

---

## 1. Objectif

Implémenter la détection des **creux validés en hebdo** (validated swing lows). Ces creux serviront ultérieurement de référence pour le `mental_stop` en P4 STAIRS et P4 CLIMAX (cf `q5_weekly_stairs_design.md` §6.4).

**Ce module est appelé par** : `exit_engine.py` (à venir, module 5/14), à chaque vendredi close pendant un trade en P4. Pas de call site immédiat dans cette PR.

**Pas dans cette PR** : la consommation du résultat dans `exit_engine` (vient avec module 5).

---

## 2. Définition formelle (locked Q5.10)

Un creux est **validé en hebdo au vendredi `T`** si les trois conditions suivantes sont satisfaites :

### 2.1 Identification du creux candidat (`t_star`)

`t_star` = la date de la barre dans la fenêtre `[T - k_max, T - 1]` qui a le low minimal. **k_max barres exactement** (SWING-Q1).

```
t_star = argmin{ low(t) : t ∈ [T - k_max, T - 1] }
```

**Tie-break (locked spec §5.1)** : si plusieurs barres partagent le low minimal, retenir la **plus ancienne** (convention left-strict, cohérente avec `pivot.py` v5).

### 2.2 Conditions de validation au vendredi `T`

1. `t_star <= T - 1` — le creux n'est pas la barre courante (garanti par construction de la fenêtre, redondant mais explicite)
2. `close(T) > max(high[t_star + 1 : T])` — la barre `T` casse à la hausse les highs des barres **strictement entre** le creux et `T` (SWING-Q2 : T exclusif)
3. `close(T) > close(t_star)` — la barre `T` clôture plus haut que la barre du creux

**Edge case condition 2** (SWING-Q2) : si `t_star = T - 1` (creux directement la barre précédente), la fenêtre `[t_star + 1, T - 1]` est vide. Condition 2 considérée comme **vraie par défaut** (vacuous truth). Seule la condition 3 discrimine.

Si toutes les conditions sont vraies → creux validé. Sinon → pas de creux validé.

---

## 3. API

### 3.1 Dataclass `SwingLow`

```python
@dataclass(frozen=True)
class SwingLow:
    bar_date: pd.Timestamp        # date du creux (t_star, vendredi)
    low: float                    # niveau du creux (low ajusté)
    validated_at: pd.Timestamp    # vendredi de validation (= as_of)
```

À placer dans `strategy/types.py` (extension Phase 3 du module Phase 2).

### 3.2 Fonction publique

```python
def find_validated_swing_low(
    weekly_bars: pd.DataFrame,    # OHLCV indexé par vendredi (W-FRI)
    as_of: pd.Timestamp,           # vendredi de référence
    k_max: int,                    # SWING-Q3 : paramètre obligatoire
) -> SwingLow | None:
    """
    Retourne le creux validé au vendredi `as_of`, ou None si aucun.
    
    Contrat (SWING-Q5) : as_of doit être égal à weekly_bars.index[-1].
    Lève ValueError sinon.
    
    Si historique insuffisant (< k_max barres avant as_of) : retourne None
    silencieusement (cas attendu en début de trade, cf SWING-Q4).
    """
    ...
```

**Pas de default sur `k_max`** (SWING-Q3) : la valeur est lue par le call site depuis `config.exit_engine.swing_low_k_max`.

---

## 4. Algorithme (pseudo-code)

```python
def find_validated_swing_low(
    weekly_bars: pd.DataFrame,
    as_of: pd.Timestamp,
    k_max: int,
) -> SwingLow | None:
    # 1. Validation contrat as_of (SWING-Q5)
    if weekly_bars.index[-1] != as_of:
        raise ValueError(
            f"as_of ({as_of}) must equal weekly_bars.index[-1] "
            f"({weekly_bars.index[-1]})"
        )
    
    # 2. Vérifier disponibilité (SWING-Q4)
    # Besoin d'au moins k_max barres avant as_of (donc len >= k_max + 1)
    if len(weekly_bars) < k_max + 1:
        return None
    
    # 3. Fenêtre lookback (SWING-Q1) : k_max barres avant as_of
    # Indices positionnels : [-(k_max+1) : -1] = k_max dernières avant as_of
    window = weekly_bars.iloc[-(k_max + 1):-1]
    
    # 4. Identifier t_star : argmin du low avec tie-break left-strict
    # idxmin retourne le premier (= plus ancien) en cas d'égalité
    t_star = window["low"].idxmin()
    low_t_star = window.loc[t_star, "low"]
    close_t_star = window.loc[t_star, "close"]
    
    # 5. Conditions de validation
    close_T = weekly_bars.loc[as_of, "close"]
    
    # Condition 3 : close(T) > close(t_star)
    if close_T <= close_t_star:
        return None
    
    # Condition 2 : close(T) > max(high entre t_star et T, exclusifs)
    # Edge case SWING-Q2 : si t_star = T-1, fenêtre vide → vacuous truth
    bars_between = weekly_bars.loc[
        (weekly_bars.index > t_star) & (weekly_bars.index < as_of)
    ]
    if len(bars_between) > 0:
        max_high_between = bars_between["high"].max()
        if close_T <= max_high_between:
            return None
    # else : fenêtre vide → condition 2 vraie par défaut
    
    # 6. Toutes conditions OK
    return SwingLow(
        bar_date=t_star,
        low=low_t_star,
        validated_at=as_of,
    )
```

**Notes implémentation** :
- Fonction **pure** : pas de side effect, pas de logging (le call site loggera si besoin)
- Utilise `iloc` pour le slicing positionnel (robuste face aux indices irréguliers, semaines fériées, etc.)
- `idxmin()` de pandas garantit le premier index en cas d'égalité — équivalent à la convention left-strict spec §5.1
- Prix ajustés : on assume que `weekly_bars` contient déjà des prix ajustés (cohérent Q7 lock Phase 2)

---

## 5. Décisions verrouillées (récap)

| ID | Décision |
|---|---|
| **Q5.6** | Module `swing_lows.py` séparé de `pivot.py` (locked Phase 3a) |
| **Q5.10** | Définition creux validé : k_max barres + close > high post-creux + close > close creux |
| **SWING-Q1** | Fenêtre = `[T - k_max, T - 1]` = k_max barres exactement |
| **SWING-Q2** | T exclusif dans `max(high post-creux)` ; si fenêtre vide (t_star = T-1) → vacuous truth |
| **SWING-Q3** | `k_max` paramètre obligatoire de la fonction, valeur lue depuis YAML par call site |
| **SWING-Q4** | < k_max barres avant `as_of` → return None silencieux (cas attendu) |
| **SWING-Q5** | Contrat strict : `as_of == weekly_bars.index[-1]`, sinon `ValueError` |

---

## 6. YAML schema

Vérifier que la section existe déjà dans `configs/strategy_shl_us_v1.1.yaml` (cf `q5_weekly_stairs_design.md` §12.2 qui anticipe la structure complète `exit_engine`). Si pas encore : créer la section minimale.

```yaml
exit_engine:
  swing_low_k_max: 5
```

Pydantic dans `strategy/config.py` :

```python
class ExitEngineConfig(BaseModel):
    swing_low_k_max: int = Field(default=5, ge=2, le=20)
```

À rattacher à `StrategyConfig`. Si `ExitEngineConfig` existe déjà partiellement (créée par un module précédent) : étendre avec ce champ. Si elle existe avec d'autres champs : ne PAS supprimer les autres champs.

**Justification des bornes** :
- `ge=2` : k_max=1 rendrait toute fenêtre triviale (un seul candidat)
- `le=20` : ~5 mois de hebdo, au-delà devient de la résistance structurelle gérée par `pivot.py`

---

## 7. Tests requis (`tests/strategy/test_swing_lows.py`)

Coverage cible ≥ 90 %. Tous les tests sur **fixtures synthétiques** (pas de fetch yfinance — cohérent avec discipline Phase 2). Une fixture factory `make_weekly_bars(...)` est encouragée.

**Note importante** : les 3 stocks réels (NVDA 2023-24, ENPH 2020, AAPL 2019) mentionnés dans `q5_weekly_stairs_design.md` §10 servent à la **validation TV manuelle** par Jean-Yves, **pas** aux tests unitaires.

| # | Cas | Setup | Expected |
|---|---|---|---|
| 1 | **Nominal — creux 3 barres en arrière** | k_max=5, lows=[100, 95, 98, 99, 102], closes=[101, 96, 99, 100, 103], close_T=104, highs post-creux ≤ 103 | Creux validé : `bar_date = T-3`, `low = 95` |
| 2 | **Pas de creux validé — close(T) ≤ close(t_star)** | Creux candidat à T-2 avec close=98, close_T=97 | None |
| 3 | **Pas de creux validé — high cassé non franchi** | Creux à T-3 avec low=95, mais barre T-1 a high=110, close_T=108 | None (close_T ≤ max_high_between) |
| 4 | **Edge SWING-Q2 — t_star = T-1** | k_max=3, low minimal sur la barre précédente uniquement, close_T > close_T-1 | Creux validé (condition 2 vacuously true) |
| 5 | **Edge SWING-Q2 — t_star = T-1 mais close trop bas** | Mêmes lows mais close_T ≤ close_T-1 | None |
| 6 | **Tie-break left-strict** | Deux barres dans la fenêtre ont le même low minimal | Creux à la barre la **plus ancienne** des deux |
| 7 | **Edge SWING-Q4 — historique insuffisant** | weekly_bars contient 4 barres, k_max=5 | None silencieux, pas de log, pas d'exception |
| 8 | **Edge SWING-Q5 — as_of != index[-1]** | as_of est une date antérieure au dernier index | `ValueError` levée |
| 9 | **Edge SWING-Q5 — as_of pas dans l'index** | as_of est une date qui n'existe pas dans weekly_bars | `ValueError` levée (par la comparaison index[-1]) |
| 10 | **k_max paramétré — comportement avec k_max=2** | Même fixture nominale mais k_max=2 (fenêtre réduite) | Résultat différent du test #1, démontre que k_max influe |
| 11 | **Détermisme** | Appeler 2× sur même input | Résultats identiques (immutabilité) |

**Bonus optionnel** : un test de cohérence avec un trade synthétique sur 20 semaines simulant une tendance escalier propre, vérifiant qu'un creux validé est détecté ~tous les 4-6 vendredis.

---

## 8. Critères d'acceptation revue stratège

- [ ] Q5.6, Q5.10, SWING-Q1 à SWING-Q5 implémentés conformément
- [ ] `SwingLow` ajoutée à `strategy/types.py` comme `@dataclass(frozen=True)`
- [ ] `find_validated_swing_low` est une fonction pure (pas de side effect, pas de logging)
- [ ] Signature avec `k_max` paramètre obligatoire (pas de default)
- [ ] Validation contrat `as_of` lève `ValueError` explicite
- [ ] 11 tests présents et verts (12 si bonus inclus)
- [ ] 156 tests existants (148 Phase 2 + 8 entry_max) toujours verts
- [ ] Coverage `swing_lows.py` ≥ 90 %
- [ ] YAML schema validé Pydantic, default k_max=5
- [ ] `ruff check` propre
- [ ] Discipline pré-pytest §0.2 respectée (vérif PYTHONPATH worktree)

---

## 9. Hors scope (à NE PAS faire dans cette PR)

- ❌ Consommation de `find_validated_swing_low` dans `exit_engine` → module 5/14
- ❌ Logique de mise à jour `mental_stop` en STAIRS / CLIMAX → module 5/14 (Q5 §6.4)
- ❌ Détection des régimes P4 (HYPER/CLIMAX/STAIRS) → module 3/14 (`regimes.py`)
- ❌ Tests sur stocks réels (NVDA/ENPH/AAPL) → validation TV manuelle par Jean-Yves, pas dans test unitaire

---

## 10. Livrable attendu

1. Code nouveau : `strategy/swing_lows.py`
2. Code modifié : `strategy/types.py` (ajout `SwingLow`), `strategy/config.py` (ajout `swing_low_k_max`)
3. YAML mis à jour : `configs/strategy_shl_us_v1.1.yaml`
4. Tests nouveaux : `tests/strategy/test_swing_lows.py`
5. Commit dédié, message suggéré :
   `Phase 3b: swing_lows.py — validated swing low detection (Q5.6, Q5.10, SWING-Q1-5)`

À la livraison : ouvrir une nouvelle conversation claude.ai (revue stratège) avec ce brief + diff Git + sortie pytest + coverage. Cycle de revue habituel.

---

*Brief généré conjointement par Claude Strategist et Jean-Yves le 3 mai 2026. Version 1.0.*
