# State Machine & Trade Lifecycle — Design Document v1.0

**Auteurs** : Claude Strategist + Jean-Yves
**Date** : mai 2026
**Statut** : Locked — ready for implementation
**Phase** : 3
**Localisation cible** : `docs/state_machine_design.md`
**Modules impactés** :
- `strategy/order_engine.py` (nouveau)
- `strategy/corporate_actions.py` (nouveau)
- `strategy/trade_log.py` (nouveau)
- `strategy/types.py` (extension)
- `strategy/levels.py` (extension : `entry_max`)

**Documents liés** : `docs/q5_weekly_stairs_design.md` (la state machine d'exit en aval de OPEN_RISK)

---

## 1. Contexte et périmètre

Ce document complète le doc Q5 sur les **bords amont et transverses** de la state machine :

- États avant `OPEN_RISK` (`PENDING`, `CANCELLED`)
- Modèle d'exécution `PENDING → OPEN_RISK` (B2.1)
- Gestion des corporate actions pendant un trade ouvert (earnings, splits, dividendes — B2.2 à B2.4)
- Système de logging des événements (B2.5)
- Format des `TradeRecord` produits par chaque trade pour le reporting (B2.6, B2.7)

**Hors périmètre** :
- Détection signal (filtres A/B/C/D, Phase 2)
- Sizing initial (`levels.py`, Phase 2)
- Phases d'exit P0-P4 et logique de trailing (cf. `q5_weekly_stairs_design.md`)
- Gestion erreurs broker, persistance, réconciliation paper/réel (Phase 4, hors scope Phase 3)

---

## 2. State machine étendue

### 2.1 Diagramme global

```
                                signal vendredi close
                                          │
                                          ▼
                                      PENDING
                                          │
                          ┌───────────────┼───────────────┐
                          │               │               │
              open lundi  │  open lundi   │  jour férié   │
              <= entry_max│  > entry_max  │  ou rejet     │
                          │               │               │
                          ▼               ▼               ▼
                      OPEN_RISK       CANCELLED      (re-eval next bar)
                          │
                          ▼
                    [phases P0-P4 cf doc Q5]
                          │
                          ▼
                       CLOSED
```

### 2.2 Définition des nouveaux états

#### `PENDING`

**Sémantique** : signal validé par les filtres au close vendredi, ordre théoriquement placé pour exécution au prochain jour ouvré. La position n'existe pas encore.

**Inputs gelés à la création** :
```python
@dataclass(frozen=True)
class PendingOrder:
    ticker: str
    signal_date: date          # vendredi du signal
    pivot: float               # niveau de cassure
    stop_initial_candidate: float  # candidat stop, peut shifter à l'exécution
    entry_max: float           # règle 1/1, niveau au-dessus duquel CANCELLED
    score: float               # score composite, pour départage portfolio
```

**Surveillance** : pas d'évaluation de stops (rien n'est ouvert). Le seul événement attendu est l'évaluation à l'open du prochain jour ouvré.

#### `CANCELLED`

**Sémantique** : état terminal. Le signal n'a pas pu être exécuté dans les conditions prévues (gap excessif, conditions invalidées). Aucun trade ouvert, aucun PnL.

**Persistance** : un `CANCELLED` produit quand même un `TradeRecord` (cf §6) avec `pnl_R = 0`, `exit_reason = "CANCELLED_GAP"` ou `"CANCELLED_FILTER"`. Permet de tracker le taux de "miss" des signaux dans le rapport.

### 2.3 Phase d'exécution `PENDING → OPEN_RISK` (B2.1)

**Règle** : application de la règle 1/1 [Source: Sizer_le_R_le_Stop_loss_et_la_zone_entree_max__Fond_Blanc_].

**Workflow** :

```python
def execute_pending(order: PendingOrder, bar_open_today: float,
                     today: date) -> ExecutionResult:
    """
    Évaluation à l'open du jour ouvré suivant le signal.
    """
    if bar_open_today <= order.entry_max:
        # Exécution
        entry_price = bar_open_today
        stop_initial = order.stop_initial_candidate
        R_initial = entry_price - stop_initial

        if R_initial <= 0:
            return ExecutionResult.CANCELLED("invalid R: stop above entry")

        qty = compute_qty(R_initial, ...)  # via levels.py
        if qty == 0:
            return ExecutionResult.CANCELLED("qty=0: too low capital or too high price")

        return ExecutionResult.EXECUTED(
            entry_price=entry_price,
            stop_initial=stop_initial,
            R_initial=R_initial,
            qty_initial=qty,
        )
    else:
        return ExecutionResult.CANCELLED("open above entry_max")
```

**Définition `entry_max`** :
La règle 1/1 dit : `entry_max = pivot + amplitude_micro_base`, où `amplitude_micro_base = pivot - low_micro_base`. La micro-base est la consolidation directement antérieure au breakout, lue sur graph daily.

**Conséquence pour `levels.py`** : ce module doit être étendu pour exposer `entry_max` calculé sur les barres daily précédant le pivot. Si `levels.py` actuel ne le calcule pas, c'est un work item Phase 3 amont à l'implémentation du Bloc 2.

**Cas particuliers** :
- **Lundi férié** : on évalue au prochain jour ouvré (mardi). Si toujours `> entry_max`, CANCELLED. Pas de fenêtre étendue : un seul jour ouvré pour exécuter.
- **Halt à l'open** : pas pertinent en backtest yfinance daily (les halts sont infra-day, invisibles en daily). En paper/réel Phase 4, à instruire.
- **Gap énorme défavorable mais open <= entry_max** : exécution normale. Le filtre 1/1 contient déjà la logique anti-gap.

---

## 3. Corporate actions

### 3.1 Earnings (B2.2)

**Règle** : sortie forcée la veille de l'earnings **si et seulement si** la phase courante est P0 ou P1 (position encore en risque, stop initial ou BE mental).

```python
def check_earnings_avoidance(state: TradeState, ctx: TradeContext,
                               today: date, calendar: EarningsCalendar) -> bool:
    """
    Évalué à chaque close daily.
    Returns True if exit is required.
    """
    if state.phase not in {"OPEN_RISK", "OPEN_HALF_BE"}:
        return False  # P2/P3/P4: stop physique BE protège, on subit

    next_earnings = calendar.next_earnings(ctx.ticker, after=today)
    if next_earnings is None:
        return False  # pas d'earnings prévue

    # Définition "la veille" : dernier jour ouvré strictement antérieur
    eve_of_earnings = previous_business_day(next_earnings)

    return today == eve_of_earnings
```

Si `True` → exit at close, `exit_reason = "EARNINGS_AVOIDANCE"`.

**Note sur Q3 (FAIL-CLOSED)** : à l'entrée, si la calendar earnings est inconnue ou stale, on refuse le signal (locked Phase 2). Le même principe s'applique ici : si la calendar est stale (>60 jours), `check_earnings_avoidance` retourne `True` par défaut sur tout trade en P0/P1, **sortie forcée préventive**. Conservatisme cohérent avec la philosophie projet.

**Conséquences attendues** :
- Réduction du nombre de trades qui atteignent R1/R2 (les earnings tombent souvent en P0/P1)
- Réduction symétrique des pertes par gap-down post-earnings sur trades non sécurisés
- Net effect sur PnL : à mesurer empiriquement Phase 3, ne pas pré-juger

### 3.2 Splits (B2.3)

**Règle** : ajustement de tous les niveaux et de la quantité au moment du split.

```python
def apply_split(state: TradeState, ctx: TradeContext,
                 split_ratio: float) -> tuple[TradeState, TradeContext]:
    """
    Ratio = nouvelles_actions / anciennes_actions.
    Split 4-for-1 → ratio = 4. Reverse split 1-for-10 → ratio = 0.1.
    """
    new_ctx = TradeContext(
        ticker=ctx.ticker,
        entry_date=ctx.entry_date,
        entry_price=ctx.entry_price / split_ratio,
        stop_initial=ctx.stop_initial / split_ratio,
        R_initial=ctx.R_initial / split_ratio,
        qty_initial=int(ctx.qty_initial * split_ratio),
        R1=ctx.R1 / split_ratio,
        R2=ctx.R2 / split_ratio,
    )

    new_state = state.copy(
        qty=int(state.qty * split_ratio),
        mental_stop=(state.mental_stop / split_ratio) if state.mental_stop else None,
        physical_stop=(state.physical_stop / split_ratio) if state.physical_stop else None,
    )

    return new_state, new_ctx
```

**Détection** : `data_layer` (Phase 1) doit exposer un événement split à la date ex-split. yfinance fournit `Ticker.actions` qui contient un DataFrame des splits ; le module `corporate_actions.py` consomme ces données.

**Quantité non-entière** : sur un reverse split 1-for-10 avec qty=53 actions, `int(53 * 0.1) = 5`. On perd 0.3 action en arrondi. Acceptable Phase 3 (impact PnL marginal). Phase 4 réelle : à instruire avec le broker.

**Invariant préservé** : `entry_price - stop_initial = R_initial` après ajustement. Vérifié par test.

### 3.3 Dividendes (B2.4)

**Règle** : aucune action spéciale. Tout calcul se fait sur prix ajustés (Q7 verrouillée). Si la baisse comptable du jour ex-dividende fait traverser un stop, le trade exit normalement.

**Justification** :
- Cohérence avec philosophie "tout en ajusté"
- Le PnL ajusté inclut implicitement le dividende reçu (la baisse de prix est compensée)
- Pas d'exception traîtresse à coder

**Caveat reporting** : le `pnl_R` calculé sur prix ajustés capture la performance totale (capital + dividendes). Pour la fiscalité belge (cf garde-fous Phase 5), il faudra peut-être désagréger plus tard. Hors scope Phase 3.

### 3.4 Halts et suspensions

**Hors scope Phase 3** (backtest yfinance daily). Les halts sont des événements intra-day non visibles en données daily.

**Note pour Phase 4** : à instruire avec API IBKR (codes d'erreur d'exécution, événements asynchrones).

---

## 4. Logging et événements

### 4.1 Niveaux de logging (B2.5)

Deux niveaux :

| Niveau | Activé par | Volume typique par trade |
|---|---|---|
| `MEDIUM` (default) | Toujours | 5-15 événements |
| `DEBUG` (optionnel) | Flag CLI ou config | 50-200 événements |

### 4.2 Catalogue des événements MEDIUM

```python
class EventType(StrEnum):
    # Lifecycle
    SIGNAL_GENERATED = "SIGNAL_GENERATED"      # vendredi close
    ORDER_EXECUTED = "ORDER_EXECUTED"          # PENDING → OPEN_RISK
    ORDER_CANCELLED = "ORDER_CANCELLED"        # PENDING → CANCELLED

    # Phase transitions
    R1_HIT = "R1_HIT"                          # P0 → P1
    BE_TRAVERSED = "BE_TRAVERSED"              # P1 → P2
    R2_HIT = "R2_HIT"                          # P0/P1/P2 → P3

    # Trailing
    REGIME_ENTERED = "REGIME_ENTERED"          # première entrée P4 ou bascule
    REGIME_CHANGED = "REGIME_CHANGED"          # bascule entre régimes

    # Stops
    STOP_PHYSICAL_PLACED = "STOP_PHYSICAL_PLACED"  # nouvelle valeur
    STOP_PHYSICAL_UPDATED = "STOP_PHYSICAL_UPDATED" # remontée

    # Corporate
    EARNINGS_AVOIDANCE_TRIGGERED = "EARNINGS_AVOIDANCE_TRIGGERED"
    SPLIT_APPLIED = "SPLIT_APPLIED"

    # Exit
    EXIT_STOP_PHYSICAL = "EXIT_STOP_PHYSICAL"
    EXIT_DORMANT = "EXIT_DORMANT"
    EXIT_EARNINGS = "EXIT_EARNINGS"
    EXIT_END_OF_BACKTEST = "EXIT_END_OF_BACKTEST"
```

### 4.3 Catalogue des événements DEBUG (en plus des MEDIUM)

```python
class DebugEventType(StrEnum):
    DAILY_EVAL = "DAILY_EVAL"                      # 1 par jour de bourse
    WEEKLY_EVAL = "WEEKLY_EVAL"                    # 1 par vendredi
    SWING_LOW_DETECTED = "SWING_LOW_DETECTED"      # à chaque détection
    AMPLITUDE_COMPUTED = "AMPLITUDE_COMPUTED"      # détail régimes
    DORMANT_CHECK = "DORMANT_CHECK"                # progression mesurée
```

### 4.4 Structure d'un `TradeEvent`

```python
@dataclass(frozen=True)
class TradeEvent:
    event_id: str               # uuid4
    trade_id: str               # ID du trade parent
    ticker: str
    timestamp: date             # date Phase 3 (cf B2.7)
    event_type: EventType | DebugEventType
    payload: dict[str, Any]     # champs spécifiques au type
```

**Exemple payload `R1_HIT`** :
```python
{
    "price": 152.34,
    "high_today": 152.50,
    "qty_sold": 50,
    "execution_price": 152.41,  # close ou open selon B2.4-bis (Q5 §8.2)
}
```

**Exemple payload `REGIME_CHANGED`** :
```python
{
    "from_regime": "STAIRS",
    "to_regime": "CLIMAX",
    "amplitude_3w_R": 3.8,
    "amplitude_4w_R": 4.2,
}
```

### 4.5 Persistance

Phase 3 backtest : événements écrits en mémoire dans une `list[TradeEvent]` par trade, sérialisés en fin de backtest dans :
- `output/backtest_<run_id>/events.jsonl` (un événement par ligne)
- Archivé pour analyses post-mortem

Phase 4 paper/réel : streaming temps réel vers DB ou fichier rotatif. À instruire Phase 4.

---

## 5. `TradeRecord` (B2.6, B2.7)

### 5.1 Définition

```python
@dataclass(frozen=True)
class TradeRecord:
    # Identité
    trade_id: str                  # uuid4
    ticker: str

    # Timing (B2.7 : date, pas datetime, Phase 3)
    signal_date: date              # vendredi close du signal
    entry_date: date | None        # None si CANCELLED
    exit_date: date | None         # None si CANCELLED
    duration_days: int | None      # exit_date - entry_date
    duration_weeks: int | None     # duration_days // 5 (jours ouvrés)

    # Niveaux d'origine (figés à l'entrée)
    entry_price: float | None      # None si CANCELLED
    stop_initial: float | None
    R_initial: float | None
    qty_initial: int | None
    R1: float | None
    R2: float | None
    entry_max: float               # toujours connu (calculé pre-execution)

    # Sortie
    exit_price: float | None       # weighted average si sortie partielle multiple
    exits: list[ExitLeg]           # détail leg par leg

    # Performance
    pnl_R: float                   # 0.0 si CANCELLED
    pnl_dollars: float             # idem
    pnl_pct: float                 # PnL / coût initial

    # Trajectoire
    max_phase_reached: str         # "PENDING", "OPEN_RISK", ..., "P4_HYPER"
    final_regime: str | None       # si P4 atteint
    n_regime_changes: int          # 0 si pas P4

    # Sortie
    exit_reason: str               # cf §5.3

    # Corporate actions
    splits_applied: list[SplitEvent]  # vide en général

    # Logging
    events: list[TradeEvent]       # niveau medium, plus si debug

    # Score à l'entrée (pour analyses Phase 3)
    score_at_signal: float | None
```

### 5.2 `ExitLeg`

```python
@dataclass(frozen=True)
class ExitLeg:
    date: date
    price: float
    qty: int
    reason: str                    # "R1_HALF", "STOP_PHYSICAL", "DORMANT", ...
```

Permet de tracker une sortie en plusieurs morceaux (typiquement : 50 % à R1, puis 50 % au stop final).

### 5.3 Catalogue `exit_reason`

| Code | Signification | Phase max atteinte |
|---|---|---|
| `CANCELLED_GAP` | Open lundi > entry_max | PENDING |
| `CANCELLED_FILTER` | Conditions invalidées entre signal et exécution | PENDING |
| `STOP_INITIAL` | Stop loss initial touché en P0 | OPEN_RISK |
| `STOP_PHYSICAL_BE` | Stop physique BE touché en P2/P3 | OPEN_HALF_BE_PHYSICAL ou OPEN_FREE |
| `STOP_PHYSICAL_TRAILING` | Stop physique trailing touché en P4 | TRAILING |
| `EARNINGS_AVOIDANCE` | Sortie forcée veille earnings (P0/P1 only) | OPEN_RISK ou OPEN_HALF_BE |
| `DORMANT` | Sortie forcée 12 sem sans progression > 0.5R | OPEN_FREE ou TRAILING |
| `END_OF_BACKTEST` | Trade encore ouvert à la fin de la période backtest | n'importe quelle phase OPEN |

**Exit `END_OF_BACKTEST`** : pour produire des stats correctes, les trades ouverts à la fin de la période sont **clos artificiellement** au close du dernier jour. Le `pnl_R` reflète le mark-to-market à cette date. Le rapport agrège séparément ces "trades non clôturés" pour ne pas biaiser les stats.

### 5.4 Calcul `pnl_R`

```python
def compute_pnl_R(record: TradeRecord) -> float:
    if record.entry_price is None:  # CANCELLED
        return 0.0

    R = record.R_initial
    qty_init = record.qty_initial
    total = 0.0

    for leg in record.exits:
        leg_qty_share = leg.qty / qty_init
        leg_pnl_R = (leg.price - record.entry_price) / R
        total += leg_qty_share * leg_pnl_R

    return total
```

Référence pour validation tests (les chiffres viennent du doc Q5 §8.5) :

| Scénario | pnl_R attendu |
|---|---|
| Trade qui touche stop_initial en P0 (full position) | -1.0 |
| Trade R1 → BE physique (50 % à +1R, 50 % à 0R) | +0.5 |
| Trade R1 → stop trailing à +0.3R (50 % à +1R, 50 % à +0.3R) | +0.65 |
| Trade R1 → BE traversé → stop physique à -0.25R sous BE (50 % à +1R, 50 % à -0.25R) | +0.375 |
| CANCELLED | 0.0 |

---

## 6. Cas extrêmes

### 6.1 Cas PENDING / Exécution

| ID | Description | Résultat attendu |
|---|---|---|
| **D1** | Signal vendredi, lundi férié | Évaluation mardi à l'open |
| **D2** | Signal vendredi, gap énorme lundi (open > entry_max) | CANCELLED, `exit_reason = CANCELLED_GAP`, pnl_R = 0 |
| **D3** | Signal vendredi, lundi open exactement = entry_max | Exécution (≤, pas <) |
| **D4** | Signal vendredi, lundi open <= stop_initial_candidate | Exécution avec R négatif → CANCELLED `invalid R` |

### 6.2 Cas Earnings

| ID | Description | Résultat attendu |
|---|---|---|
| **D5** | Trade en P0 (jour J-1) avec earnings prévu jour J | Sortie forcée at close J-1, `exit_reason = EARNINGS_AVOIDANCE` |
| **D6** | Trade en P1 (jour J-1) avec earnings prévu jour J | Idem D5 |
| **D7** | Trade en P3 (jour J-1) avec earnings prévu jour J | Pas d'action ; subit le gap-down éventuel ; protection par stop physique BE |
| **D8** | Trade en P4 STAIRS (jour J-1) avec earnings prévu | Idem D7 |
| **D9** | Trade qui sort par stop normal le jour J-1 (avant evaluation earnings) | Sortie normale, pas de double exit |
| **D10** | Calendar earnings stale (>60j) au moment de l'évaluation | Exit forcé préventif sur P0/P1 (Q3 FAIL-CLOSED généralisé) |

### 6.3 Cas Corporate Actions

| ID | Description | Résultat attendu |
|---|---|---|
| **D11** | Split 4-for-1 pendant trade en P2 | Niveaux divisés par 4, qty multipliée par 4, R préservé |
| **D12** | Reverse split 1-for-10 pendant trade en P3 | Niveaux multipliés par 10, qty divisée par 10 (arrondi int), R préservé |
| **D13** | Dividende ordinaire jour ex-div pendant trade en P4 STAIRS | Aucune action ; stop physique éventuellement touché par baisse comptable → exit normal |
| **D14** | Split à la même date que earnings prévu | Évaluation séquentielle : split d'abord (ajustement niveaux), puis earnings_avoidance check |

---

## 7. Architecture des modules

### 7.1 `strategy/order_engine.py`

**Responsabilités** :
- Prendre les `PendingOrder` produits par les filtres au close vendredi
- À l'open lundi (ou prochain jour ouvré), appliquer la règle 1/1
- Produire `OPEN_RISK` ou `CANCELLED`
- Émettre les événements `SIGNAL_GENERATED`, `ORDER_EXECUTED`, `ORDER_CANCELLED`

**API publique** :
```python
def evaluate_pending_orders(
    pending: list[PendingOrder],
    bar: DailyBar,
    today: date,
    levels_calculator: LevelsCalculator,
) -> tuple[list[TradeContext], list[TradeRecord]]:
    """
    Returns (executed_trades, cancelled_records).
    """
    ...
```

### 7.2 `strategy/corporate_actions.py`

**Responsabilités** :
- Lire les événements split du `data_layer`
- Appliquer les ajustements aux trades ouverts
- Évaluer la condition `EARNINGS_AVOIDANCE` à chaque close

**API publique** :
```python
def check_corporate_actions(
    state: TradeState,
    ctx: TradeContext,
    today: date,
    splits_calendar: SplitsCalendar,
    earnings_calendar: EarningsCalendar,
) -> CorporateActionResult:
    """
    Returns either (state, ctx) updated or an exit signal.
    """
    ...
```

### 7.3 `strategy/trade_log.py`

**Responsabilités** :
- Émettre, stocker, sérialiser les `TradeEvent`
- Construire le `TradeRecord` final à partir des événements
- Sérialiser en JSONL pour le rapport

**API publique** :
```python
class TradeLogger:
    def __init__(self, level: Literal["MEDIUM", "DEBUG"]): ...
    def emit(self, event: TradeEvent) -> None: ...
    def build_record(self, trade_id: str) -> TradeRecord: ...
    def flush_to_disk(self, path: Path) -> None: ...
```

### 7.4 Extension `strategy/levels.py`

Ajout d'un attribut `entry_max` à la sortie de `compute_levels()` :

```python
@dataclass(frozen=True)
class ComputedLevels:
    entry_price_target: float    # = pivot_breakout
    entry_max: float             # NOUVEAU : règle 1/1
    stop_initial: float
    R: float
    qty: int
    R1: float
    R2: float
```

**Calcul `entry_max`** : `pivot + (pivot - low_micro_base)`, avec `low_micro_base` lu sur les K barres daily précédant le pivot. K à exposer en YAML (default = 10 barres ouvrées, soit 2 semaines daily).

---

## 8. Tests

Coverage cible : ≥ 90 % par module.

Test files attendus :
- `tests/strategy/test_order_engine.py` (D1-D4 + cas nominaux)
- `tests/strategy/test_corporate_actions.py` (D5-D14)
- `tests/strategy/test_trade_log.py` (sérialisation, agrégation, build_record)
- `tests/strategy/test_levels.py` extension (entry_max)

**Test integration** : un trade synthétique complet, du PendingOrder à l'exit avec splits + earnings, vérifiant l'invariance des PnL_R aux corporate actions.

---

## 9. Décisions verrouillées (récap)

| ID | Décision | Justification |
|---|---|---|
| B2.1 | Modèle exécution PENDING→OPEN_RISK : règle 1/1 à l'open lundi | Cohérent avec [Source: Sizer_le_R] et discipline anti-entrée-haute |
| B2.2 | Earnings avoidance : sortie forcée si P0/P1, rien si P2-P4 | Stop physique BE en P2-P4 protège déjà ; en P0/P1 risque > 1R sur gap-down |
| B2.3 | Splits : ajustement niveaux + qty au ratio split | Cohérence avec prix ajustés Q7 |
| B2.4 | Dividendes : aucune action, tout en ajusté | Pas d'exception, cohérence interne |
| B2.5 | Logging MEDIUM standard, DEBUG optionnel | MEDIUM suffit pour le rapport, DEBUG pour post-mortem |
| B2.6 | TradeRecord dataclass riche cf §5.1 | Permet toutes les analyses Phase 3 sans recalcul |
| B2.7 | Granularité `date` Phase 3, `datetime` à instruire Phase 4 | Cohérent avec yfinance daily |

---

## 10. Glossaire

| Terme | Définition |
|---|---|
| **PENDING** | Ordre placé, pas encore exécuté (entre signal vendredi et open jour ouvré suivant) |
| **CANCELLED** | État terminal après ordre non exécuté (gap, conditions invalidées) |
| **entry_max** | Niveau au-dessus duquel l'entrée est refusée (règle 1/1) |
| **earnings AMC** | Earnings annoncée After Market Close du jour J |
| **earnings BMO** | Earnings annoncée Before Market Open du jour J |
| **eve of earnings** | Dernier jour ouvré strictement antérieur à l'earnings |
| **micro-base** | Consolidation directement antérieure au breakout, lue en daily |
| **split ratio** | nouvelles_actions / anciennes_actions (4-for-1 → 4 ; 1-for-10 → 0.1) |
| **TradeRecord** | Objet immutable produit par chaque trade (ou CANCELLED) pour le reporting |
| **TradeEvent** | Événement loggé pendant la vie d'un trade (lifecycle, transitions, stops) |
| **MEDIUM / DEBUG** | Niveaux de logging (MEDIUM = par défaut, DEBUG = optionnel pour analyse) |

---

## 11. Mot final

Avec Q5 et ce document, la state machine complète est spécifiée du signal vendredi à la sortie finale, en passant par toutes les phases d'exit et les événements externes. L'agent Trader peut commencer l'implémentation par `levels.py` (extension `entry_max`), puis `order_engine.py`, puis `corporate_actions.py`, puis `trade_log.py`. L'`exit_engine.py` (Q5) consomme tous ces blocs.

**Anchor pour Bloc 3** : le portfolio engine consommera les `PendingOrder` produits au close vendredi (potentiellement plusieurs en concurrence), appliquera des contraintes (max positions, max exposition, ranking par score), et produira la liste finale d'ordres à transmettre au moteur d'exécution. C'est l'objet du document suivant.

---

*Document généré conjointement par Claude Strategist et Jean-Yves le 3 mai 2026. Version 1.0, locked.*
