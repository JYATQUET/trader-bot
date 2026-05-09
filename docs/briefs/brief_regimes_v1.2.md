# Brief implémentation — `regimes.py` (nouveau module) — v1.2

**Module** : `strategy/regimes.py` (nouveau)
**Phase** : 3b — module 3/14
**Source spec** : `docs/q5_weekly_stairs_design.md` v1.2 §6 + ce brief
**Source formation** : [Source: Sortir_de_position__Fond_Blanc_.pdf]
**Tests cibles** : `tests/strategy/test_regimes.py` (nouveau)
**Coverage** : ≥ 90 %, branches incluses
**Locked decisions** : Q5.13, Q5.14 v2 (rectification finale §6.2), REG-Q1 à REG-Q6 v2
**Auteurs spec** : Claude Strategist + Jean-Yves
**Date lock** : 3 mai 2026

---

## ⚠️ Changement v1.1 → v1.2 (lecture obligatoire)

Le brief v1.1 référençait `amp_R(2)` dans la branche compound HYPER. C'était **toujours mathématiquement défectueux** :

**Théorème de monotonicité** : `amplitude_R(N)` est non-décroissant en N par construction (la fenêtre N2 contient strictement la fenêtre N1 quand N1 < N2). Donc `amp_R(2) > 4.5 ⟹ amp_R(3) > 4.5`, et la branche 1 (amp_R(3) > 4.5) firait toujours en premier. La branche 2 restait du dead code masqué.

**v1.2 lock REG-Q6 v2** : la branche compound utilise `gain_R(2, ending=T-1)` (gain directionnel close-close sur les 2 semaines précédant T, n'incluant PAS T). Cette métrique est **indépendante** de `amp_R(N)` et de `bar_range_R(T)` par construction.

Param YAML : `hyper_climax_amp_2w` → `hyper_climax_gain_2w`. Naming aligné avec sémantique.

Spec source rectifiée : `q5_weekly_stairs_design.md` v1.2, §6.1 (helper `gain_R` documenté) + §6.2 + §12.2 + Q5.14 v2 + glossaire enrichi. Voir IDEA-009.

---

## 0. Discipline pré-implémentation

### 0.1 Vérification anti-overlap

```bash
grep -rn -i "regime\|amplitude_R\|hyper_climax\|stairs\|gain_R" dev/trader-bot/src/
```

Module **nouveau**. Attendu zéro match runtime hors `docs/`. Si match dans `pivot.py`, `swing_lows.py` ou ailleurs → stop, rapporte avant code.

### 0.2 Discipline pytest worktree (IDEA-008)

```bash
python -c "import trader_bot.strategy.regimes as M; print(M.__file__)"
```

Vérifier path worktree. Sinon : `PYTHONPATH=$PWD/src pytest ...`.

---

## 1. Objectif

Implémenter la **détection du régime P4** (STAIRS / CLIMAX / HYPER_CLIMAX) sur la base de l'amplitude weekly et du gain directionnel mesurés en R-units.

**Périmètre strict** : `regimes.py` est un module de **detection at point in time**. Étant donné un historique weekly et un R_initial, retourne le régime à la date implicite `T = weekly_history.index[-1]`.

**Hors scope explicite** :
- ❌ Logique sticky / non-sticky (Q5.13 transitions) → `exit_engine.py` (module 5/14)
- ❌ Mental stop / physical stop logic (§6.4) → `exit_engine.py`
- ❌ Effet d'une bascule sur un trade en cours → `exit_engine.py`
- ❌ Tests sur stocks réels (NVDA/ENPH/AAPL) → validation TV manuelle, pas dans CI

---

## 2. Définition formelle (locked §6.1 + §6.2 v1.2)

### 2.1 Amplitude en R-units

```
amplitude_R(N) = (max(window_N['high']) - min(window_N['low'])) / R_initial
```

où `window_N` = N dernières barres weekly **incluant T** (la barre courante).

**Propriété** : `amplitude_R(N)` est **non-décroissant en N**. Toujours ≥ 0.

**Identité** : `amplitude_R(1) ≡ bar_range_R(T)`.

### 2.2 Gain directionnel en R-units (nouveau v1.2)

```
gain_R(N, ending_at) = (close(ending_at) - close(ending_at - N)) / R_initial
```

**Propriétés** :
- **Signé** : peut être négatif (mouvement baissier) ou nul
- **Non monotone en N** : un gain de 5R sur 2 semaines peut devenir 3R sur 4 semaines (pullback intermédiaire)
- **Indépendant de `amp_R`** : mesure un déplacement net, pas une étendue

C'est précisément cette indépendance qui permet d'avoir une branche compound HYPER réellement discriminante.

### 2.3 Détection (priorité descendante) — v1.2

```
si amp_R(3) > 4.5
   OU (bar_range_R(T) > 3.0 ET gain_R(2, ending=T-1) > 4.5)   ← v1.2 : gain_R, pas amp_R
       → HYPER_CLIMAX

sinon si amp_R(4) > 3.5
       → CLIMAX

sinon
       → STAIRS
```

**Sémantique branche 2 compound** : "barre T à range exceptionnel (> 3R) **et** mouvement directionnel haussier de plus de 4.5R déployé sur les 2 semaines **précédentes** (close T-3 → close T-1)". Indépendance par construction : la fenêtre du gain n'inclut pas T, donc bar_range_R(T) et gain_R(2, T-1) sont calculés sur des barres disjointes.

### 2.4 Comparaisons strictes (REG-Q1)

Tous les seuils utilisent `>` strict. Conséquences :
- `amp_R(4) == 3.5` exactement → STAIRS
- `amp_R(3) == 4.5` exactement → CLIMAX si amp_R(4) > 3.5, sinon STAIRS
- `bar_range_R == 3.0` exactement → branche compound HYPER non déclenchée
- `gain_R(2, T-1) == 4.5` exactement → branche compound non déclenchée

---

## 3. API

### 3.1 Enum `Regime`

```python
class Regime(StrEnum):
    STAIRS = "STAIRS"
    CLIMAX = "CLIMAX"
    HYPER_CLIMAX = "HYPER_CLIMAX"
```

À placer dans `strategy/types.py`.

### 3.2 Dataclass `RegimeThresholds` (REG-Q3) — v1.2

```python
@dataclass(frozen=True)
class RegimeThresholds:
    hyper_climax_amp_3w: float           # default 4.5
    hyper_climax_bar_threshold_R: float  # default 3.0
    hyper_climax_gain_2w: float          # default 4.5  (v1.2 : était amp_2w / amp_1w)
    climax_amp_4w: float                 # default 3.5
```

### 3.3 Helper `amplitude_R`

```python
def amplitude_R(
    weekly_bars: pd.DataFrame,
    N: int,
    R_initial: float,
) -> float:
    """
    Amplitude des N dernières barres weekly en R-units.
    Inclut la barre courante (dernière barre de weekly_bars).
    
    Lève ValueError si len(weekly_bars) < N ou R_initial <= 0 ou N < 1.
    """
    ...
```

### 3.4 Helper `gain_R` (nouveau v1.2)

```python
def gain_R(
    weekly_bars: pd.DataFrame,
    N: int,
    R_initial: float,
    ending_offset: int = 0,
) -> float:
    """
    Gain directionnel close-close sur N semaines.
    
    ending_offset = 0 : fenêtre se terminant à la dernière barre (T)
    ending_offset = -1 : fenêtre se terminant à T-1 (utilisé pour branche HYPER)
    
    Calcul : (close[end] - close[end - N]) / R_initial
    où end est l'indice positionnel : iloc[-1 + ending_offset]
    
    Le gain peut être négatif (mouvement baissier) ou nul.
    
    Lève ValueError si R_initial <= 0, N < 1, ou historique insuffisant
    pour calculer le close de référence (besoin de N + 1 + |ending_offset| barres minimum).
    """
    ...
```

**Contrainte historique** : pour `gain_R(N=2, ending_offset=-1)`, on a besoin de `close(T-1)` et `close(T-3)`. Donc weekly_bars doit avoir au minimum 4 barres (T, T-1, T-2, T-3). Cohérent avec REG-Q2 (≥ 4 barres requis).

### 3.5 Fonction publique `detect_regime`

```python
def detect_regime(
    weekly_history: pd.DataFrame,
    R_initial: float,                  # REG-Q4 : float direct
    thresholds: RegimeThresholds,      # REG-Q3 : dataclass obligatoire
) -> Regime:
    """
    Détecte le régime à T = weekly_history.index[-1] (REG-Q5).
    
    weekly_history : ≥ 4 barres weekly (REG-Q2)
    R_initial : > 0
    
    Lève ValueError si len(weekly_history) < 4 ou R_initial <= 0.
    """
    ...
```

---

## 4. Algorithme (pseudo-code) — v1.2

```python
def amplitude_R(weekly_bars, N, R_initial):
    if R_initial <= 0:
        raise ValueError(f"R_initial must be > 0, got {R_initial}")
    if N < 1:
        raise ValueError(f"N must be >= 1, got {N}")
    if len(weekly_bars) < N:
        raise ValueError(f"weekly_bars has {len(weekly_bars)} rows, need >= {N}")
    
    window = weekly_bars.iloc[-N:]
    return float(window["high"].max() - window["low"].min()) / R_initial


def gain_R(weekly_bars, N, R_initial, ending_offset=0):
    if R_initial <= 0:
        raise ValueError(f"R_initial must be > 0, got {R_initial}")
    if N < 1:
        raise ValueError(f"N must be >= 1, got {N}")
    if ending_offset > 0:
        raise ValueError(f"ending_offset must be <= 0, got {ending_offset}")
    
    # Position de la barre de fin : iloc[-1] si offset=0, iloc[-2] si offset=-1, etc.
    end_pos = -1 + ending_offset
    start_pos = end_pos - N
    
    # Vérifier qu'on peut accéder aux deux positions
    if abs(start_pos) > len(weekly_bars):
        raise ValueError(
            f"weekly_bars has {len(weekly_bars)} rows, need >= {abs(start_pos)} "
            f"for gain_R(N={N}, ending_offset={ending_offset})"
        )
    
    close_end = float(weekly_bars.iloc[end_pos]["close"])
    close_start = float(weekly_bars.iloc[start_pos]["close"])
    return (close_end - close_start) / R_initial


def detect_regime(weekly_history, R_initial, thresholds):
    if R_initial <= 0:
        raise ValueError(f"R_initial must be > 0, got {R_initial}")
    if len(weekly_history) < 4:
        raise ValueError(
            f"weekly_history has {len(weekly_history)} rows, "
            f"need >= 4 for full regime detection"
        )
    
    amp_3 = amplitude_R(weekly_history, N=3, R_initial=R_initial)
    last_bar = weekly_history.iloc[-1]
    bar_range_R = float(last_bar["high"] - last_bar["low"]) / R_initial
    # gain pré-T : 2 semaines se terminant à T-1
    gain_2w_pre = gain_R(weekly_history, N=2, R_initial=R_initial, ending_offset=-1)
    
    # HYPER_CLIMAX prioritaire (deux branches OR)
    if amp_3 > thresholds.hyper_climax_amp_3w:
        return Regime.HYPER_CLIMAX
    if (bar_range_R > thresholds.hyper_climax_bar_threshold_R
        and gain_2w_pre > thresholds.hyper_climax_gain_2w):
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
- Slicing positionnel iloc (robuste face aux indices irréguliers)
- Conversions `float()` explicites
- Le `gain_R` peut retourner un nombre négatif — c'est normal et utile (un gain négatif fait que la branche 2 ne fire pas, ce qui est sémantiquement correct : un mouvement baissier précédent ne qualifie pas pour hyper-climax même si la barre T est exceptionnelle)

---

## 5. Décisions verrouillées (récap v1.2)

| ID | Décision |
|---|---|
| §6.2 spec littérale v1.2 | `amp_R(3) > 4.5 OR (bar_range_R(T) > 3 AND gain_R(2, ending=T-1) > 4.5)` pour HYPER ; `amp_R(4) > 3.5` pour CLIMAX |
| Q5.13 | Transitions de régime hors scope ce module |
| **Q5.14 v2 (v1.2)** | **Branche compound HYPER : gain_R directionnel ancré T-1 (rectification finale après deux tentatives v1.0/v1.1)** |
| REG-Q1 | Comparaisons `>` strictes |
| REG-Q2 | `len(weekly_history) < 4` → `ValueError` |
| REG-Q3 | Seuils via dataclass `RegimeThresholds` |
| REG-Q4 | `R_initial: float` direct (pas TradeContext) |
| REG-Q5 | T implicite = `weekly_history.index[-1]` |
| **REG-Q6 v2 (v1.2)** | **Branche compound utilise `gain_R(N=2, ending_offset=-1)` au lieu d'`amp_R(2)` (v1.1) ou `amp_R(1)` (v1.0). Param YAML : `hyper_climax_gain_2w`. Nouveau helper `gain_R` documenté §3.4.** |

---

## 6. YAML schema — v1.2

`ExitEngineConfig` existe (créé pour `swing_lows.py`). **Étendre.**

### 6.1 `configs/strategy_shl_us_v1.1.yaml`

```yaml
exit_engine:
  swing_low_k_max: 5                   # déjà présent
  hyper_climax_amp_3w: 4.5             # NOUVEAU
  hyper_climax_bar_threshold_R: 3.0    # NOUVEAU
  hyper_climax_gain_2w: 4.5            # NOUVEAU (v1.2 — sémantique gain, pas amplitude)
  climax_amp_4w: 3.5                   # NOUVEAU
```

### 6.2 Pydantic dans `strategy/config.py`

```python
class ExitEngineConfig(BaseModel):
    swing_low_k_max: int = Field(default=5, ge=2, le=20)         # existant
    hyper_climax_amp_3w: float = Field(default=4.5, gt=0)        # NOUVEAU
    hyper_climax_bar_threshold_R: float = Field(default=3.0, gt=0)
    hyper_climax_gain_2w: float = Field(default=4.5, gt=0)       # NOUVEAU (v1.2)
    climax_amp_4w: float = Field(default=3.5, gt=0)
```

---

## 7. Tests requis (`tests/strategy/test_regimes.py`)

Coverage ≥ 90 % branches incluses. Fixtures synthétiques uniquement.

### 7.1 Tests `amplitude_R` (5 tests)

| # | Cas | Setup | Expected |
|---|---|---|---|
| 1 | Nominal | weekly_bars 5 barres, N=3, valeurs contrôlées | calcul correct |
| 2 | N=1 | high=110, low=100, R=2 | 5.0 |
| 3 | R_initial invalide | R=0 ou négatif | ValueError |
| 4 | N invalide | N=0 ou négatif | ValueError |
| 5 | Historique insuffisant | len=3, N=4 | ValueError |

### 7.2 Tests `gain_R` (5 tests, nouveaux v1.2)

| # | Cas | Setup | Expected |
|---|---|---|---|
| 6 | Gain positif nominal | close[T-3]=100, close[T-1]=110, R=2, N=2, offset=-1 | (110-100)/2 = 5.0 |
| 7 | Gain négatif | close[T-3]=110, close[T-1]=100, R=2, N=2, offset=-1 | -5.0 |
| 8 | Gain nul | close[T-3]=100, close[T-1]=100 | 0.0 |
| 9 | Offset 0 (fenêtre incluant T) | close[T-N]=100, close[T]=110, R=2, N=2 | 5.0 |
| 10 | Historique insuffisant | weekly_bars trop court pour N+offset | ValueError |

### 7.3 Tests `detect_regime` (12 tests)

| # | Cas | Setup | Expected | Branche |
|---|---|---|---|---|
| 11 | STAIRS nominal | amp_3≈2R, amp_4≈2.5R, bar_range≈1R, gain pré-T≈1R | STAIRS | Default |
| 12 | CLIMAX nominal | amp_3≈3R, amp_4=4R | CLIMAX | amp_4 > 3.5 |
| 13 | **HYPER branche 1** | amp_3 = 5R | HYPER_CLIMAX | Première condition OR |
| 14 | **HYPER branche 2 OK** | bar_range(T)=3.5R, gain_R(2, T-1)=5R, amp_R(3)≤4.5R | HYPER_CLIMAX | Deuxième condition OR. **Branche 2 véritablement isolée — branche 1 ne fire pas.** |
| 15 | **bar_range OK mais gain insuffisant** | bar_range(T)=3.5R, gain=4R, amp_R(3)≤4.5R, amp_R(4)≤3.5R | STAIRS | Cond. 2 partielle (premier vrai, second faux) |
| 16 | **gain OK mais bar_range insuffisant** | bar_range(T)=2R, gain=5R, amp_R(3)≤4.5R, amp_R(4)≤3.5R | STAIRS | Cond. 2 partielle (premier faux, second vrai) |
| 17 | **gain négatif (cas baissier)** | bar_range(T)=3.5R, gain=-2R, amp_R(3)≤4.5R | STAIRS | Cond. 2 partielle (gain négatif n'atteint pas le seuil > 4.5) |
| 18 | Seuil exact CLIMAX | amp_4 = 3.5 exactement | STAIRS (strict) | Limite |
| 19 | Seuil exact HYPER amp_3 | amp_3 = 4.5 exactement, amp_4=4 | CLIMAX | Limite |
| 20 | Priorité HYPER sur CLIMAX | amp_3=5R ET amp_4=5R | HYPER_CLIMAX | Ordre |
| 21 | Historique insuffisant | len = 3 | ValueError | REG-Q2 |
| 22 | Détermisme | Appel 2× même input | Identiques | Pureté |

**Indication construction setup #14 (branche 2 isolée)** :
- T-3 close = 95, T-2 close = 98, T-1 close = 100.5, T : open=100.5, high=104, low=100.5, close=103
- R_initial = 1
- gain_R(2, T-1) = (100.5 - 95) / 1 = 5.5 → > 4.5 ✓
- bar_range_R(T) = (104 - 100.5) / 1 = 3.5 → > 3 ✓
- amp_R(3) avec window = {T-2, T-1, T} = (max(98, 100.5, 104) - min(95.x, 99.x, 100.5)) / 1. Avec T-2 low ≈ 96 : amp_R(3) ≈ (104 - 95) / 1 = wait, T-2 low. Let me recompute: window N=3 = {T-2, T-1, T}, lows = {96, 99, 100.5}, min = 96 ; highs = {98, 102, 104}, max = 104. amp_R(3) = (104 - 96)/1 = 8 > 4.5. Branche 1 fire.

**Note** : la construction d'un setup où branche 2 fire en isolation est délicate parce que `bar_range_R(T) > 3` contribue partiellement à `amp_R(3)`. Pour vraiment isoler, il faut que amp_R(3) reste sous 4.5 malgré bar_range(T) ≈ 3.5. Cela demande que (max sur T-2,T-1,T) - (min sur T-2,T-1,T) < 4.5. Avec bar_range(T) = 3.5, il faut que les highs/lows de T-2 et T-1 soient strictement contenus dans [low(T), high(T)] et n'élargissent pas trop la fenêtre. Concrètement : T low=100, high=103.5, et T-1, T-2 doivent être tels que leurs highs ≤ 103.5+epsilon et lows ≥ 99 (pour que amp_R(3) reste ≤ ~4.5 strict). Mais on a aussi besoin de gain_R(2, T-1) > 4.5, donc close(T-3) bien plus bas.

→ **Construction concrete viable** :
- T-3 : open=94, high=95, low=93, close=94 (bas plateau)
- T-2 : open=94, high=99, low=94, close=99 (move up)
- T-1 : open=99, high=99.5, low=99, close=99.5 (consolidation, close ≈ T-3 + 5.5)
- T : open=99.5, high=103, low=99.5, close=102 (range exceptionnel 3.5R)
- R_initial = 1

Vérifications :
- gain_R(2, T-1) = (close[T-1] - close[T-3]) / R = (99.5 - 94) / 1 = 5.5 → > 4.5 ✓
- bar_range_R(T) = (103 - 99.5) / 1 = 3.5 → > 3 ✓
- amp_R(3) sur {T-2, T-1, T} : highs = {99, 99.5, 103}, max = 103 ; lows = {94, 99, 99.5}, min = 94. amp_R(3) = (103 - 94) / 1 = 9. → > 4.5. **Branche 1 fire encore.**

→ Il y a une difficulté structurelle : si T-3 close >> T-2 low, alors amp_R(3) ne dépend pas de T-3 mais le gain_R(2, T-1) si. Mais la fenêtre amp_R(3) inclut T, donc bar_range(T) > 3 → amp_R(3) > 3 au minimum.

Pour vraiment isoler la branche 2 (amp_R(3) ≤ 4.5 ET bar_range(T) > 3 ET gain_R(2,T-1) > 4.5), il faut que les barres T-2, T-1, T aient des lows et highs serrés AUTOUR de la barre T, mais que la close T-1 soit déjà bien plus haut que close T-3.

→ **Construction viable v2** :
- T-3 : close=95
- T-2 : open=95, high=100.6, low=95, close=100 (move up de 5R à R=1)
- T-1 : open=100, high=100.5, low=99.5, close=100.5 (consolidation au-dessus)
- T : open=100.5, high=103.6, low=100.4, close=103 (barre exceptionnelle 3.2R)
- R_initial = 1

Vérifications :
- gain_R(2, T-1) = (100.5 - 95) / 1 = 5.5 → > 4.5 ✓
- bar_range_R(T) = (103.6 - 100.4) / 1 = 3.2 → > 3 ✓
- amp_R(3) sur {T-2, T-1, T} : highs = {100.6, 100.5, 103.6}, max=103.6 ; lows = {95, 99.5, 100.4}, min = 95. amp_R(3) = (103.6 - 95)/1 = 8.6 → still > 4.5. Branche 1 fire.

→ Il y a une **vraie tension structurelle**. Pour qu'amp_R(3) reste ≤ 4.5, il faut que MIN(low{T-2,T-1,T}) ≥ MAX(high{T-2,T-1,T}) - 4.5. Combiné à gain_R(2, T-1) = (close(T-1) - close(T-3)) > 4.5, ça impose des contraintes. Si close(T-1) - close(T-3) > 4.5 mais low(T-2) > close(T-3), alors close(T-3) joue dans gain_R mais pas dans amp_R(3). C'est la clé : **isoler les semaines T-3, T-2, T-1, T avec close(T-3) bas mais T-2 haut**.

→ **Construction viable v3 (final)** :
- T-3 : close = 95 (bas isolé, autres OHLC peu importe pour amp_R(3) car T-3 N'EST PAS dans la fenêtre amp_R(3) qui couvre {T-2, T-1, T})
- T-2 : open=100, high=101, low=100, close=100.5 (au-dessus, étroite)
- T-1 : open=100.5, high=101.5, low=100, close=101 (étroite, juste au-dessus)
- T : open=101, high=104, low=100.5, close=103.5 (range 3.5R)
- R_initial = 1

Vérifications :
- gain_R(2, T-1) = (close(T-1) - close(T-3)) / R = (101 - 95) / 1 = **6** → > 4.5 ✓
- bar_range_R(T) = (104 - 100.5) / 1 = 3.5 → > 3 ✓
- amp_R(3) sur {T-2, T-1, T} : highs={101, 101.5, 104}, max=104 ; lows={100, 100, 100.5}, min=100. amp_R(3) = (104 - 100)/1 = **4.0** → ≤ 4.5 ✓ branche 1 NE FIRE PAS.
- amp_R(4) sur {T-3, T-2, T-1, T} : ce setup nécessite T-3 high/low. Si T-3 high=96, low=94, alors amp_R(4) = (104 - 94)/1 = 10. → > 3.5 → CLIMAX firait. Pour empêcher CLIMAX et tester HYPER pure : il faudrait amp_R(4) ≤ 3.5 aussi. Mais ce n'est pas requis : HYPER est prioritaire sur CLIMAX.

→ Branche 2 isolée fire, HYPER_CLIMAX retourné, amp_R(4) calculé mais pas évalué. Test #14 fonctionne. 🎯

L'agent ajustera les valeurs précises ; ce setup est un proof-of-concept qui valide la constructibilité.

---

## 8. Critères d'acceptation revue stratège

- [ ] §6.2 spec v1.2 + Q5.14 v2 + REG-Q1 à REG-Q6 v2 implémentés
- [ ] `Regime` enum dans `strategy/types.py`
- [ ] `RegimeThresholds` avec `hyper_climax_gain_2w` (pas `_amp_2w` ni `_amp_1w`)
- [ ] Helpers `amplitude_R` et `gain_R` distincts, fonctions pures
- [ ] Code utilise `gain_R(N=2, ending_offset=-1)` dans branche compound
- [ ] Signature `detect_regime` avec `R_initial: float` direct
- [ ] T implicite via `weekly_history.index[-1]`
- [ ] 22 tests présents et verts
- [ ] Test #14 démontre **branche 2 isolée fire sans branche 1** (proof de discriminabilité)
- [ ] Coverage `regimes.py` ≥ 90 % avec branches
- [ ] 167 tests existants toujours verts
- [ ] `ExitEngineConfig` étendu avec `hyper_climax_gain_2w`
- [ ] YAML mis à jour avec naming v1.2 (`gain_2w`, pas `amp_*`)
- [ ] `ruff check` propre

---

## 9. Hors scope

- ❌ Helper `RegimeThresholds.from_config(config)` → wiring `exit_engine` prématuré
- ❌ Logique sticky / non-sticky → `exit_engine.py`
- ❌ Update mental_stop selon régime → `exit_engine.py`
- ❌ Tests stocks réels NVDA/ENPH/AAPL → validation TV manuelle

---

## 10. Livrable attendu

1. Code nouveau : `strategy/regimes.py` (avec `amplitude_R`, `gain_R`, `detect_regime`)
2. Code modifié : `strategy/types.py` (ajout `Regime`, `RegimeThresholds`), `strategy/config.py` (extension `ExitEngineConfig`)
3. YAML mis à jour avec naming v1.2
4. Tests nouveaux : `tests/strategy/test_regimes.py` (22 tests)
5. Commit dédié, message suggéré :
   `Phase 3b: regimes.py — P4 regime detection v1.2 (gain_R-based HYPER compound, REG-Q1-6 v2, Q5.14 v2)`

---

*Brief généré conjointement par Claude Strategist et Jean-Yves le 3 mai 2026. Version 1.2, REG-Q6 v2 final après détection monotonicité par agent Trader.*
