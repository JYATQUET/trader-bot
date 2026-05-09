# Q5 Weekly Stairs — Design Document v1.2

**Auteurs** : Claude Strategist + Jean-Yves
**Date** : mai 2026
**Statut** : Locked — ready for implementation
**Phase** : 3
**Localisation cible** : `docs/q5_weekly_stairs_design.md`
**Modules impactés** :
- `strategy/state_machine.py` (nouveau)
- `strategy/swing_lows.py` (nouveau)
- `strategy/regimes.py` (nouveau)
- `strategy/exit_engine.py` (nouveau, orchestrateur)

---

## Changelog

| Version | Date | Changement |
|---|---|---|
| **v1.2** | 3 mai 2026 | **Rectification §6.2 finale (REG-Q6 v2 / Q5.14 v2)** : la branche HYPER_CLIMAX compound utilise désormais `gain_R(2, ending=T-1)` (gain directionnel close-close sur 2 semaines précédant T) au lieu de `amp_R(2)` (v1.1) ou `amp_R(1)` (v1.0). Raison : `amp_R(N)` est non-décroissant en N par construction, donc `amp_R(2) > 4.5` implique `amp_R(3) > 4.5`, rendant la branche 2 dead code masqué par la branche 1. La métrique correcte est un **gain directionnel** (close-close), pas une amplitude (max-min). Cohérent avec le mot "gains" employé dans la formation source [Sortir_de_position]. Param YAML renommé `hyper_climax_gain_2w`. Nouveau helper `gain_R` documenté §6.1. Aucun seuil chiffré modifié. Découverte par l'agent Trader pendant Phase 3b. |
| v1.1 | 3 mai 2026 | Patch incomplet : `amp_R(1)` → `amp_R(2)`. Levait l'identité triviale `amp_R(1) ≡ bar_range_R(T)` mais pas la monotonicité globale d'`amp_R(N)`. Superseded par v1.2. |
| v1.0 | mai 2026 | Version initiale, 13 décisions verrouillées Q5.1 → Q5.13 |

---

## 1. Contexte et périmètre

Ce document spécifie de façon déterministe la **gestion d'une position après son entrée** dans la stratégie SHL-US v1.1. Il couvre les phases pré-trailing (P0 → P3) et la phase trailing (P4) avec ses trois régimes (escalier, climax, hyper climax), ainsi que le mécanisme de sortie "belle au bois dormant".

**En périmètre** :
- Boucle d'évaluation daily + weekly d'une position ouverte
- Calculs de niveaux R-targets et stop levels
- Détection des creux validés en hebdo
- Détection et transitions de régimes P4
- Sortie finale par stop physique ou par mécanisme dormant

**Hors périmètre** (traités ailleurs) :
- Détection du signal d'entrée (filtres A/B/C/D, Phase 2)
- Calcul `entry_price` / `stop_initial` / sizing initial (`levels.py`, Phase 2)
- Pyramidage entrée et tendance (locked Q5.1, Q5.2 : non implémenté Phase 3)
- Stratégie de coupe transformant trade perdant en trade de range (locked Q5.3 : non implémenté Phase 3, IDEA Phase 5+)
- Portfolio engine et gestion exposition (Bloc 3 Phase 3)
- Modèle de slippage (Bloc 4 Phase 3)

---

## 2. Données d'entrée et invariants

### 2.1 Inputs figés à l'entrée

À l'exécution de l'ordre d'entrée, l'`exit_engine` reçoit et **fige** :

```python
class TradeContext:
    ticker: str
    entry_date: date
    entry_price: float          # prix d'exécution effectif
    stop_initial: float          # niveau stop loss initial (de levels.py)
    R_initial: float             # = entry_price - stop_initial
    qty_initial: int             # nombre d'actions initial
    R1: float                    # = entry_price + 1 * R_initial
    R2: float                    # = entry_price + 2 * R_initial
```

### 2.2 Invariants

**INV-1** : `R_initial`, `R1`, `R2`, `entry_price`, `qty_initial` sont **figés à vie**. Ne sont jamais recalculés.

**INV-2** : Tous les "0.25 × R" mentionnés dans le doc utilisent `R_initial` (locked Q5.8).

**INV-3** : Un stop physique ne **descend jamais**. Toute proposition de nouveau stop physique est filtrée par `max(proposed, current_physical_stop)`. Cette règle écrase tout le reste.

**INV-4** : Une position est dans **exactement une phase** à un instant donné. Les transitions de phase sont atomiques (effectuées en une étape de la boucle d'évaluation).

---

## 3. State machine

### 3.1 Vue d'ensemble

Cinq phases plus l'état terminal :

```
                 R1 touched
   OPEN_RISK ────────────────► OPEN_HALF_BE
       │                            │
       │ stop_initial               │ BE traversed
       │ traversed                  │
       │                            ▼
       │                     OPEN_HALF_BE_PHYSICAL
       │                            │      │
       │                            │      │ R2 touched
       │                            │      ▼
       │                            │  OPEN_FREE
       │                            │      │
       │                            │      │ enter P4
       │                            │      ▼
       │                            │   TRAILING (stairs|climax|hyper)
       │                            │      │
       └────────────┬───────────────┴──────┘
                    ▼
                 CLOSED
```

### 3.2 Phase P0 — `OPEN_RISK`

**État** :
- `qty = qty_initial`
- `mental_stop = stop_initial`
- `physical_stop = None`

**Surveillance daily (par ordre de priorité)** :
1. **Stop traversé** (`low_today <= mental_stop`) → placer `physical_stop = low_today - 0.25 * R_initial`. **Reste en P0** jusqu'à exécution physique. La position n'est pas encore réduite.
2. **R1 touché** (`high_today >= R1`) → exécuter sortie 50 % au close (sauf gap, cf §8.2). Mettre à jour : `qty = qty_initial / 2`, `mental_stop = entry_price`, `physical_stop = None`. Transition → **P1**.
3. Sinon : hold.

**Conflits same-day (stop traversé ET R1 touché même barre)** : convention pessimiste, le stop l'emporte (locked §4 Round 1bis).

### 3.3 Phase P1 — `OPEN_HALF_BE` (mental)

**État** :
- `qty = qty_initial / 2`
- `mental_stop = entry_price`
- `physical_stop = None`

**Surveillance daily** :
1. **BE traversé** (`low_today <= entry_price`) → placer `physical_stop = low_today - 0.25 * R_initial`. Transition → **P2**.
2. **R2 touché** (`high_today >= R2`) → placer `physical_stop = entry_price` (BE physique). Transition → **P3**.
3. Sinon : hold.

**Conflits same-day (BE traversé ET R2 touché)** : convention pessimiste, BE l'emporte → P2.

### 3.4 Phase P2 — `OPEN_HALF_BE_PHYSICAL`

**État** :
- `qty = qty_initial / 2`
- `mental_stop` ignoré
- `physical_stop` défini, situé sous BE

**Surveillance daily** :
1. **Stop physique touché** (`low_today <= physical_stop`) → exit at `physical_stop` (sauf gap down sous le stop, cf §8.2). Transition → **CLOSED**. Gain net du trade ≈ `+0.5R × qty_initial / 2 - 0.25R × qty_initial / 2 ≈ +0.125R × qty_initial`. (En pratique : sortie 50 % à R1 = +0.5R × qty_initial × 0.5 = +0.25R × qty_initial ; sortie 50 % restant à `BE - 0.25R` = -0.25R × qty_initial × 0.5 = -0.125R × qty_initial. Net = +0.125R × qty_initial.)
2. **R2 touché** (`high_today >= R2`) → annuler `physical_stop` courant, replacer `physical_stop = entry_price` (BE physique). Transition → **P3**.
3. Sinon : hold.

### 3.5 Phase P3 — `OPEN_FREE`

**État** :
- `qty = qty_initial / 2`
- `physical_stop = entry_price` (BE)
- Régime trailing pas encore évalué (différent de P4)

**Surveillance daily** :
1. **Stop physique touché** (`low_today <= BE`) → exit at BE (sauf gap down, cf §8.2). Transition → **CLOSED**. Gain net du trade = `+0.5R × qty_initial / 2 = +0.25R × qty_initial`.
2. **Sinon** : à la prochaine clôture vendredi (weekly close), évaluer le régime (cf §6) et transitionner → **P4**(régime).

**Note** : il existe une asymétrie temporelle ici. Le stop physique BE est actif tous les jours dès l'entrée en P3, mais l'évaluation du régime trailing n'a lieu qu'au prochain vendredi close. Si un trade entre en P3 un mardi, il vit en P3 jusqu'au vendredi suivant, puis bascule en P4.

### 3.6 Phase P4 — `TRAILING`

Trois sub-régimes (cf. §6) :
- `P4_STAIRS` (escalier classique)
- `P4_CLIMAX`
- `P4_HYPER_CLIMAX`

Détaillés en §6.

---

## 4. Boucle de mise à jour

### 4.1 Trois horloges

Le moteur orchestre trois horloges, dans cet ordre par cycle complet :

1. **Daily close** (chaque jour de bourse) : surveillance des stops physiques, conversions mental → physique, mise à jour stops physiques en HYPER_CLIMAX
2. **Weekly close** (vendredi, après daily close du vendredi) : évaluation régime P4, mise à jour mental_stop en STAIRS / CLIMAX, évaluation dormant
3. **Pre-open lendemain** (lundi-vendredi à l'ouverture) : exécution des stops physiques placés la veille au soir si déclenchés

### 4.2 Pseudo-code orchestrateur

```python
def update_position(ctx: TradeContext, state: TradeState, ohlcv_today: Bar) -> TradeState:
    """
    Évaluation à la clôture daily.
    """
    # 1. Vérifier exécution stops physiques (priorité absolue)
    if state.physical_stop is not None:
        if ohlcv_today.low <= state.physical_stop:
            exit_price = compute_exit_price(state.physical_stop, ohlcv_today)
            return close_position(state, exit_price, reason="STOP_PHYSICAL")

    # 2. Action selon phase
    match state.phase:
        case "OPEN_RISK":
            return _update_p0(ctx, state, ohlcv_today)
        case "OPEN_HALF_BE":
            return _update_p1(ctx, state, ohlcv_today)
        case "OPEN_HALF_BE_PHYSICAL":
            return _update_p2(ctx, state, ohlcv_today)
        case "OPEN_FREE":
            return _update_p3(ctx, state, ohlcv_today)
        case "TRAILING":
            return _update_p4(ctx, state, ohlcv_today)


def update_position_weekly(ctx: TradeContext, state: TradeState,
                            weekly_history: pd.DataFrame) -> TradeState:
    """
    Évaluation à la clôture vendredi (après update_position daily).
    """
    if state.phase == "OPEN_FREE":
        # P3 → P4 : première évaluation régime
        regime = detect_regime(ctx, weekly_history)
        return enter_trailing(state, regime)

    if state.phase == "TRAILING":
        # Réévaluer régime
        new_regime = detect_regime(ctx, weekly_history)
        state = update_regime(state, new_regime)

        # Mettre à jour mental_stop selon régime
        state = update_mental_stop(ctx, state, weekly_history)

        # Évaluer dormant
        if check_dormant(ctx, state, weekly_history):
            exit_price = ctx.last_close  # close vendredi
            return close_position(state, exit_price, reason="DORMANT")

    return state
```

### 4.3 Ordre d'évaluation impératif

Pour chaque barre daily, dans cet ordre :

```
1. Si physical_stop défini ET low <= physical_stop  →  exit
2. Sinon :
   a. Si stop_initial / mental_stop traversé  →  placer physical_stop
   b. Si R-target atteint  →  transition de phase
   c. Sinon  →  hold
```

Cet ordre garantit la convention pessimiste sur les conflits same-day.

---

## 5. Détection des creux validés (`swing_lows.py`)

### 5.1 Définition

Un creux validé en hebdo au vendredi `T` est défini par :

**Étape 1 — Identifier le low candidat** :
Soit `t_star ∈ [T - k_max, T - 1]` tel que :
- `low(t_star) = min(low[T - k_max : T])`
- `k_max = 5` par défaut (le creux peut être jusqu'à 5 barres en arrière)

Le low du creux est `low(t_star)`. Si plusieurs barres ont le même low minimal, on retient la **plus ancienne** (convention left-strict, cohérente avec `pivot.py` v5).

**Étape 2 — Conditions de validation au vendredi T** :
1. `t_star <= T - 1` (le creux n'est pas la barre courante T)
2. `close(T) > max(high[t_star + 1 : T])` (la barre T casse à la hausse les highs des barres post-creux)
3. `close(T) > close(t_star)` (la barre T clôture plus haut que la barre du creux)

Si toutes les conditions sont vraies, le creux à `t_star` est **validé** au vendredi `T`.

**Note v1.1** : la formulation v1.0 `[T - k_max - 1, T - 1]` contenait une coquille typographique (`k_max + 1` barres au lieu de `k_max`). Rectifié par SWING-Q1 lors de l'implémentation Phase 3b. La version ci-dessus est la version corrigée.

### 5.2 API proposée

```python
def find_validated_swing_low(
    weekly_bars: pd.DataFrame,  # OHLCV indexed par vendredi
    as_of: pd.Timestamp,         # vendredi de référence
    k_max: int = 5,
) -> SwingLow | None:
    """
    Retourne le creux validé le plus récent au vendredi `as_of`,
    ou None si aucun.
    """
    ...

@dataclass(frozen=True)
class SwingLow:
    bar_date: pd.Timestamp   # date du creux (t_star)
    low: float                # niveau du creux
    validated_at: pd.Timestamp  # vendredi de validation
```

### 5.3 Paramètres à valider TV

| Param | Default | Justification | TV ? |
|---|---|---|---|
| `k_max` | 5 | Couvre les creux 1-5 barres ; au-delà, le swing low devient un support structurel détecté par `pivot.py` | ✅ Oui |

### 5.4 Différence avec `pivot.py` v5

| Aspect | `pivot.py` (Phase 2) | `swing_lows.py` (Phase 3) |
|---|---|---|
| Périmètre temporel | Toute l'histoire pour A3 filter | Fenêtre courte (depuis entrée du trade) |
| Output | Pivots horizontaux clusterisés (résistances) | Creux séquentiels en tendance (supports tactiques) |
| Géométrie | Pivots multi-touches confirmés | Creux mono-cassure |
| Usage | Filtrage candidats à l'entrée | Trailing stop pendant le trade |

Les deux modules sont complémentaires, pas redondants.

---

## 6. Détection et transitions des régimes P4

### 6.1 Métriques utilisées

#### 6.1.1 Amplitude en R-units

Pour une fenêtre de N barres hebdo se terminant au vendredi T :

```python
def amplitude_R(weekly_bars: pd.DataFrame, T: pd.Timestamp,
                N: int, R_initial: float) -> float:
    window = weekly_bars.loc[T - N + 1 : T]  # N barres incluant T
    return (window['high'].max() - window['low'].min()) / R_initial
```

**Propriété mathématique notable** : `amplitude_R(N)` est **non-décroissant en N**. Pour `N1 < N2`, la fenêtre N2 contient strictement la fenêtre N1, donc `max(N2) ≥ max(N1)` et `min(N2) ≤ min(N1)`, donc `amplitude_R(N2) ≥ amplitude_R(N1)`. Cette monotonicité interdit toute condition compound de la forme `amp_R(N1) > X AND amp_R(N2) ≤ X` avec `N1 < N2` (mathématiquement impossible).

**Identité notable** : `amplitude_R(1) ≡ bar_range_R(T) = (high(T) - low(T)) / R_initial`.

#### 6.1.2 Gain directionnel en R-units (v1.2)

Pour mesurer un mouvement directionnel sur N semaines se terminant à une barre `ending_at` :

```python
def gain_R(weekly_bars: pd.DataFrame, ending_at: pd.Timestamp,
           N: int, R_initial: float) -> float:
    """
    Gain directionnel close-close sur N semaines se terminant à `ending_at`.
    Différence avec amplitude_R : mesure le DÉPLACEMENT NET (signé), pas l'étendue.
    Peut être négatif (mouvement baissier) ou nul.
    """
    return (weekly_bars.loc[ending_at, 'close'] -
            weekly_bars.loc[ending_at - N, 'close']) / R_initial
```

**Différences clés vs `amplitude_R`** :
- `gain_R` est **signé** (peut être négatif), `amplitude_R` toujours ≥ 0
- `gain_R` est **non monotone** en N (un gain de 5R sur 2 semaines peut devenir 3R sur 4 semaines si la barre N=3 ou N=4 fait pullback)
- `gain_R` mesure un **mouvement directionnel**, `amplitude_R` mesure l'**étendue de fluctuation**

C'est précisément cette indépendance de monotonicité entre `gain_R` et `amplitude_R` qui rend la branche compound HYPER §6.2 réellement discriminante (cf v1.2 changelog).

### 6.2 Détection (priorité descendante) — version v1.2

```python
def detect_regime(ctx: TradeContext, weekly_history: pd.DataFrame) -> Regime:
    T = weekly_history.index[-1]
    R = ctx.R_initial

    # HYPER_CLIMAX prioritaire
    amp_3 = amplitude_R(weekly_history, T, N=3, R_initial=R)
    bar_range_R = (weekly_history.iloc[-1]['high'] - weekly_history.iloc[-1]['low']) / R
    
    # gain_R sur les 2 semaines PRÉCÉDANT T (i.e. se terminant à T-1, n'incluant PAS T)
    # Cela garantit l'indépendance vs bar_range_R(T) et amp_R(N)
    gain_2w_pre = gain_R(weekly_history, ending_at=T_minus_1, N=2, R_initial=R)

    # Branche 1 : amplitude récente sur 3 semaines exceptionnelle
    # Branche 2 : barre T exceptionnelle ET mouvement directionnel pré-T étendu
    if amp_3 > 4.5 or (bar_range_R > 3.0 and gain_2w_pre > 4.5):
        return Regime.HYPER_CLIMAX

    # CLIMAX ensuite
    amp_4 = amplitude_R(weekly_history, T, N=4, R_initial=R)
    if amp_4 > 3.5:
        return Regime.CLIMAX

    # STAIRS par défaut
    return Regime.STAIRS
```

**Sémantique de la branche 2 (v1.2)** : "la barre courante T a un range exceptionnel (> 3R) **et** un mouvement directionnel haussier de plus de 4.5R s'était déjà déployé sur les 2 semaines précédentes (close T-3 → close T-1)". Cohérent avec la formation source [Source: Sortir_de_position__Fond_Blanc_] qui décrit l'hyper-climax comme "1 barre > 3R avec >4.5R **de gains**". Le mot "gains" pointe explicitement vers une mesure directionnelle (close-close), pas vers une amplitude.

**Indépendance des deux branches** : `gain_R(2, ending=T-1)` ne dépend pas du tout de `amp_R(3)` (qui inclut T) ni de `bar_range_R(T)`. Il existe des configurations où branche 2 fire sans que branche 1 fire — par construction (cf tests #9 et #11 du brief Phase 3b).

### 6.3 Transitions

À chaque vendredi close, le régime est **recalculé from scratch**. Pas de régime sticky.

**Conséquence sur les stops (locked Q5.13)** : si le régime baisse en intensité (HYPER → CLIMAX → STAIRS), on **garde le `physical_stop` courant** et on adopte la nouvelle politique de mise à jour pour les futures barres. Aucun stop ne descend (INV-3).

**Inversement**, si le régime monte (STAIRS → CLIMAX → HYPER), la nouvelle politique s'applique immédiatement, ce qui peut **resserrer** le stop physique.

### 6.4 Tactique par régime

#### 6.4.1 STAIRS

**Mental stop** : `low` du creux validé le plus récent (cf. §5). Si aucun creux validé depuis l'entrée en P3, `mental_stop = entry_price` (BE).

**Mise à jour mental_stop** : à chaque vendredi close, recalculer via `find_validated_swing_low()`. Si nouveau creux validé > mental_stop courant → mettre à jour.

**Surveillance daily** : si `low_daily <= mental_stop` → placer `physical_stop = low_daily - 0.25 * R_initial`, sous monotonicité INV-3.

**Définition opérationnelle "incursion"** : `low_daily < mental_stop` (strict, pas `<=`). Une touche exacte du mental_stop ne déclenche pas la conversion ; il faut une pénétration.

#### 6.4.2 CLIMAX

**Mental stop** (locked Q5.11) : `max(low du creux validé le plus récent, low de la dernière barre hebdo close)`.

Justification : en climax, on serre la marge. Si la dernière barre hebdo close a un low plus haut que le dernier creux validé, c'est ce low qui devient le seuil de protection.

**Mise à jour mental_stop** : à chaque vendredi close.

**Surveillance daily** : identique à STAIRS (conversion mental → physique sur incursion).

#### 6.4.3 HYPER_CLIMAX

**Pas de mental stop** [Source: Sortir_de_position__Fond_Blanc_].

**Stop physique daily** : à chaque clôture daily, si la barre est haussière (`close_daily > open_daily`) :
```
physical_stop_proposed = low_daily - 0.25 * R_initial
physical_stop = max(physical_stop_proposed, current_physical_stop)  # INV-3
```

Si la barre est baissière, on ne propose pas de nouveau stop ; le physical_stop existant reste actif.

**Sortie HYPER → autre régime** : on garde le `physical_stop` courant. À partir du vendredi suivant, on n'applique plus la règle daily HYPER ; on applique la règle du nouveau régime (mental_stop STAIRS/CLIMAX évalué hebdo).

---

## 7. Sortie dormant (locked Q5.12)

### 7.1 Mécanisme

À chaque vendredi close, si la position est en **P3 ou P4** :

```python
def check_dormant(ctx: TradeContext, state: TradeState,
                   weekly_history: pd.DataFrame) -> bool:
    T = weekly_history.index[-1]

    # Fenêtres de comparaison
    recent_window = weekly_history.loc[T - 11 : T]      # 12 dernières semaines
    previous_window = weekly_history.loc[T - 23 : T - 12]  # 12 semaines précédentes

    if len(recent_window) < 12 or len(previous_window) < 12:
        return False  # pas assez d'historique depuis l'entrée

    progression_R = (recent_window['high'].max() - previous_window['high'].max()) / ctx.R_initial

    return progression_R < 0.5
```

Si `True` → exit au close du vendredi, raison `DORMANT`.

### 7.2 Paramètres à valider TV / backtest

| Param | Default | Sensibilité attendue |
|---|---|---|
| Fenêtre récente / précédente | 12 / 12 semaines | Forte. À tester 8/8, 16/16. |
| Seuil progression | +0.5 R | Forte. À tester 0.25R, 1R. |

Ces deux paramètres sont **hyperparamètres exposés dans `strategy_shl_us_v1.1.yaml`** pour permettre tuning Phase 3.

### 7.3 Activation

**Active uniquement à partir de P3** (24 semaines après l'entrée minimum, donc ~6 mois). En P0/P1/P2, le trade est encore en risque ou très récent ; pas de sortie dormant.

---

## 8. Conventions critiques

### 8.1 Monotonicité (INV-3)

Reformulation : `physical_stop_new = max(physical_stop_proposed, physical_stop_current)`.

S'applique à **toutes** les phases qui maintiennent un physical_stop (P0 à P4).

### 8.2 Gaps à l'open (locked Q5.4-bis)

À l'open de chaque jour, vérifier les gaps avant d'évaluer la barre normalement :

- **Gap up favorable** : `open >= R-target + 0.5 × R_initial` → exécution at open (50 % à R1, ou 50 % à R2). Sinon attendre close.
- **Gap down défavorable** : `open <= mental_stop − 0.5 × R_initial` (ou `physical_stop − 0.5 × R_initial`) → exécution at open. Sinon attendre close.
- **Gap normal** (entre les seuils) : continuer la barre normalement, exécution éventuelle au close.

### 8.3 Convention pessimiste same-day (locked Round 1bis §4)

Quand une barre touche stop ET target le même jour : **stop l'emporte**. L'ordre d'évaluation §4.3 garantit ce comportement.

### 8.4 Précédence stops

À tout instant : `physical_stop > mental_stop` est possible (HYPER_CLIMAX, STAIRS quand mental_stop = creux précédent et physical_stop déjà placé sur incursion antérieure). Dans ce cas, le `physical_stop` reste la source de vérité pour exit. Le `mental_stop` ne sert qu'à déclencher de **nouveaux** physical_stop.

### 8.5 Calcul du gain net en exit

Pour le reporting trades :

```python
def compute_pnl_R(ctx: TradeContext, exits: list[ExitEvent]) -> float:
    """
    Retourne le PnL en multiples de R_initial sur la position totale.
    """
    total_pnl = 0
    for exit in exits:
        qty_share = exit.qty / ctx.qty_initial
        gain_R = (exit.price - ctx.entry_price) / ctx.R_initial
        total_pnl += qty_share * gain_R
    return total_pnl
```

Référence pour validation tests :
- Trade qui touche stop_initial en P0 (full position) : pnl_R = -1.0
- Trade qui touche R1 puis BE physique (50 % à R1, 50 % à BE) : pnl_R = +0.25 + 0.0 = +0.5
- Trade qui touche R1 puis dormant à entry+0.3R (50 % à R1, 50 % à +0.3R) : pnl_R = +0.5 + 0.15 = +0.65

---

## 9. Cas extrêmes documentés

Cas-tests à implémenter en fixtures synthétiques pour validation.

| ID | Description | Résultat attendu |
|---|---|---|
| **C1** | Gap up à open >= R1 + 0.5R | Sortie 50 % at open, transition P0 → P1, gain réalisé > +0.5R sur la moitié |
| **C2** | Gap down à open <= stop_initial − 0.5R | Exit complet at open, perte > -1R sur position complète |
| **C3** | Same-day stop_initial + R1 (P0) | Convention pessimiste : exit complet, perte = -1R |
| **C4** | Gap up massif à open >= R2 + 0.5R en P0 | Sortie 50 % at open + placement physical_stop BE immédiat → P3 |
| **C5** | P1 → traversée BE puis fall sous physical_stop dans la même barre | Placement physical_stop puis exécution same-day, exit en P2 |
| **C6** | P4 STAIRS depuis 6 mois sans nouveau creux validé ET sans dormant | mental_stop reste à BE, physical_stop reste à BE, position vivante |
| **C7** | Trade STAIRS qui passe en CLIMAX en 2 semaines | Bascule régime au vendredi, mental_stop recalculé selon CLIMAX, physical_stop ne descend pas |
| **C8** | Trade CLIMAX → HYPER_CLIMAX | Activation stop physique daily, possible resserrement |
| **C9** | HYPER_CLIMAX avec gap up massif puis reversal | physical_stop placé sous low de la séance haussière précédente, exécuté le lendemain |
| **C10** | P4 STAIRS, 12 semaines sans progression > 0.5R → DORMANT | Sortie close vendredi, raison DORMANT, gain = (close_friday - entry_price) / R sur la moitié |
| **C11** | Trade qui passe HYPER → STAIRS au vendredi T+3 semaines | physical_stop hérité de HYPER conservé, plus de mise à jour daily, mental_stop évalué hebdo selon STAIRS |
| **C12** | P3 dans une semaine où la barre hebdo a low > BE (escalier propre) | Pas d'incursion BE en daily, position reste en P3 jusqu'au vendredi → entrée P4 |

---

## 10. Validation TV à effectuer avant code

Comme pour pivot v5, validation visuelle avant figer la spec.

**Stocks de référence proposés** :
- **NVDA 2023-2024** : tendance prolongée avec multiples climax runs, idéal pour tester les transitions
- **ENPH 2020** : hyper climax run en mai 2020 puis retour escalier, idéal pour HYPER ↔ STAIRS
- **AAPL 2019** : escalier classique régulier, idéal pour creux validés et STAIRS pur

**Livrable de validation** : pour chaque stock, l'agent (ou Claude Strategist en simulation manuelle) trace :
1. Les creux validés détectés par `find_validated_swing_low()` (visualisation hebdo)
2. La trajectoire du `mental_stop` au cours du trade
3. Les bascules de régime aux dates effectives
4. La trajectoire du `physical_stop`
5. Le point de sortie effectif

Le propriétaire (Jean-Yves) compare ces tracés à la lecture chartiste de la formation. Si divergence majeure → IDEAS.md, ajustement spec.

---

## 11. Décisions verrouillées (récap)

| ID | Décision | Justification |
|---|---|---|
| Q5.1 | Pas de pyramidage entrée Phase 3 | Simplification, IDEA Phase 5+ |
| Q5.2 | Pas de pyramidage tendance Phase 3 | Géré naturellement par portfolio engine si nouvelle entrée passe filtres |
| Q5.3 | Pas de stratégie de coupe Phase 3 | Trop discrétionnaire, IDEA Phase 5+ |
| Q5.4 | Exécution sortie market au close suivant le touch | Cohérent paper trading discrétionnaire |
| Q5.4-bis | Gap > 0.5R défavorable/favorable → exécution at open ; sinon close | Réalisme exécution sur gaps massifs |
| Q5.5 | Stop physique uniformément à 1/4 R sur l'univers SHL-US | Univers liquide (S&P 500 + Nasdaq 100) |
| Q5.6 | Nouveau module `swing_lows.py` séparé de `pivot.py` | Détection plus simple, périmètre différent (cf §5.4) |
| Q5.7 | Belle au bois dormant : implémentée Phase 3 | Mécanisme d'opportunité, libère capital |
| Q5.8 | Stop physique 0.25R utilise R_initial figé à l'entrée | Déterminisme, simplicité |
| Q5.9 | Slippage Phase 3 : décision Bloc 4 | Hors scope Q5 |
| Q5.10 | Définition creux validé : §5.1 (k_max=5, close > high post-creux, close > close creux) | Sera validée TV (§10) |
| Q5.11 | Stop mental CLIMAX = max(low dernier creux validé, low dernière barre hebdo close) | Serrage en climax cohérent avec esprit formation |
| Q5.12 | Belle au bois dormant active à partir de P3, fenêtres 12/12, seuil 0.5R, paramètres YAML | Active après ~6 mois mini, paramètres tunables |
| Q5.13 | Sortie HYPER → autre régime : conservation physical_stop courant | Monotonicité INV-3 |
| **Q5.14 v2** (v1.2) | **HYPER_CLIMAX branche compound : `bar_range_R(T) > 3 AND gain_R(2, ending=T-1) > 4.5`. Métrique = gain directionnel close-close (signé) sur 2 semaines précédant T, pas amplitude.** | **`amp_R(N)` est non-décroissant en N par construction (preuve §6.1.1), donc toute condition `amp_R(N1) > X AND amp_R(N2) ≤ X` avec N1<N2 est mathématiquement impossible. La v1.0 (`amp_R(1)`) et la v1.1 (`amp_R(2)`) ont chacune produit du dead code. La métrique correcte est un gain directionnel, sémantiquement cohérent avec le mot "gains" employé par la formation source. Détecté par l'agent Trader. Référence Phase 3b : REG-Q6 v2. Cf IDEA-009.** |

---

## 12. Architecture proposée

### 12.1 Modules

```
strategy/
├── state_machine.py     # phases P0-P4, transitions, surveillance daily
├── swing_lows.py        # détection creux validés
├── regimes.py           # détection HYPER / CLIMAX / STAIRS, helpers amplitude_R + gain_R
├── exit_engine.py       # orchestrateur (boucle daily + weekly)
└── types.py             # extension : TradeContext, TradeState, Regime, SwingLow, ExitEvent
```

### 12.2 Configuration YAML (v1.2)

À ajouter dans `strategy_shl_us_v1.1.yaml` :

```yaml
exit_engine:
  stop_physical_R_offset: 0.25       # Q5.5
  gap_open_threshold_R: 0.5          # Q5.4-bis
  swing_low_k_max: 5                 # Q5.10
  hyper_climax_amp_3w: 4.5            # §6.2 branche 1
  hyper_climax_bar_threshold_R: 3.0   # §6.2 branche 2 (range barre T)
  hyper_climax_gain_2w: 4.5           # §6.2 v1.2 branche 2 (gain pré-T)
                                      #   (renommé : était amp_2w en v1.1, amp_1w en v1.0)
  climax_amp_4w: 3.5                  # §6.2
  dormant_window_recent_weeks: 12    # Q5.12
  dormant_window_previous_weeks: 12  # Q5.12
  dormant_progression_R: 0.5         # Q5.12
  dormant_min_phase: P3              # Q5.12
```

### 12.3 Tests

Coverage cible : ≥ 90 % par module.

Test files attendus :
- `tests/strategy/test_state_machine.py` (cas C1-C12 + transitions de phase)
- `tests/strategy/test_swing_lows.py` (détection creux sur fixtures synthétiques + 3 stocks réels)
- `tests/strategy/test_regimes.py` (détection HYPER/CLIMAX/STAIRS + transitions)
- `tests/strategy/test_exit_engine.py` (intégration end-to-end sur fixtures de trades complets)

---

## 13. Glossaire

| Terme | Définition |
|---|---|
| **R** | Unité de risque = `entry_price - stop_initial`. Toujours positive en LONG. |
| **R1, R2** | Niveaux à `entry + N × R`, targets de prise de profit |
| **BE** (breakeven) | `entry_price`, niveau "trade gratuit" |
| **mental stop** | Niveau de surveillance interne, déclenche placement physical_stop si traversé |
| **physical stop** | Ordre stop placé chez le broker, exécution automatique si touché |
| **creux validé** | Swing low confirmé par cassure haussière en hebdo (cf §5) |
| **régime** | État de la tendance en P4 : STAIRS / CLIMAX / HYPER_CLIMAX |
| **incursion** | Pénétration stricte sous un niveau (`low < niveau`) |
| **dormant** | Position qui ne progresse pas significativement sur 6 mois → exit forcé |
| **monotonicité** | Règle "le stop physique ne descend jamais" (INV-3) |
| **amp_R(N)** | Amplitude (high max - low min) sur les N dernières barres weekly incluant T, divisée par R_initial. **Non-décroissant en N.** Toujours ≥ 0. |
| **bar_range_R(T)** | Range (high - low) de la barre weekly courante T, divisé par R_initial. Identique à `amp_R(1)`. |
| **gain_R(N, ending_at)** | Gain directionnel close-close sur N semaines se terminant à `ending_at`. **Signé** (peut être négatif). **Non monotone en N**. Distinct d'`amp_R`. |

---

## 14. Mot final

Ce design est **prêt pour implémentation** sous réserve de la validation TV §10. L'agent Trader peut commencer par `swing_lows.py` (le plus isolé), puis `regimes.py`, puis `state_machine.py`, et enfin `exit_engine.py` qui les orchestre.

**Ordre de revue** : l'implémentation de chaque module sera revue par Claude Strategist avant `commit`, comme en Phase 2. La validation TV des creux et bascules de régime sera demandée par Jean-Yves sur les 3 stocks de référence avant figer.

**Anchor pour Round 3** : si le backtest révèle des comportements inattendus (régimes qui flippent trop souvent, dormant qui sort trop tôt, etc.), les paramètres YAML §12.2 sont les leviers d'ajustement Phase 3. Toute modification structurelle nécessite IDEAS.md.

---

*Document généré conjointement par Claude Strategist et Jean-Yves le 3 mai 2026. Version 1.2, locked. Rectification §6.2 / §12.2 par REG-Q6 v2 (Phase 3b regimes.py). Voir Q5.14 v2 et IDEA-009.*
