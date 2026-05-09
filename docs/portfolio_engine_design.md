# Portfolio Engine — Design Document v1.0

**Auteurs** : Claude Strategist + Jean-Yves
**Date** : mai 2026
**Statut** : Locked — ready for implementation
**Phase** : 3
**Localisation cible** : `docs/portfolio_engine_design.md`
**Modules impactés** :
- `strategy/portfolio_engine.py` (nouveau)
- `strategy/types.py` (extension : `PortfolioState`, `PortfolioConfig`)

**Documents liés** :
- `docs/q5_weekly_stairs_design.md` (exit lifecycle d'un trade individuel)
- `docs/state_machine_design.md` (PendingOrder, TradeRecord, exécution lundi)

---

## 1. Contexte et périmètre

Le portfolio engine est le **chef d'orchestre vendredi soir**. Il reçoit les `PendingOrder` validés par les filtres et le score, applique les contraintes globales du portefeuille, et décide quels ordres seront effectivement transmis au moteur d'exécution lundi matin.

### En périmètre

- Sélection des signaux quand le nombre validé dépasse les slots disponibles
- Application des hard limits (max positions, max exposition)
- Calcul d'exposition incluant la conversion FX EUR→USD
- Production des `TradeRecord` rejetés avec raisons explicites
- Politique de capital fixe Phase 3

### Hors périmètre

- Détection signal et calcul niveaux (Phase 2 + extension `entry_max` du Bloc 2)
- Exécution lundi matin (Bloc 2, `order_engine.py`)
- Gestion exit pendant la vie du trade (Q5)
- Compounding et sizing dynamique (Phase 4+)
- Couverture FX active (out-of-scope projet)
- Éviction de positions ouvertes (locked B3.3 = pas d'éviction)
- Cooldown ticker post-exit (locked B3.4 = pas de cooldown)

---

## 2. Hard limits et invariants

### 2.1 Hard limits (configurables YAML)

```yaml
portfolio:
  initial_capital_eur: 10000.0
  max_positions: 6
  max_exposure_pct: 30.0     # market value des positions / capital
  risk_per_trade_pct: 1.0    # part du capital risquée par trade
  selection_seed: 42         # tie-break déterministe
```

### 2.2 Invariants

**INV-P1** : `risk_per_trade × max_positions ≤ 6 %` du capital. À 1 % × 6 = 6 %, le drawdown théorique max si toutes les positions touchent simultanément leur stop initial = -6 %. Acceptable pour profil "modéré".

**INV-P2** : Le **capital de référence** pour les calculs de sizing et d'exposition est **fixe** à `initial_capital_eur` pendant tout le backtest (locked B3.5). Il n'est jamais réajusté en fonction du PnL réalisé.

**INV-P3** : L'exposition courante = somme des `market_value` des positions **OPEN** (n'inclut pas les `PENDING`). Les `PendingOrder` acceptés font l'objet d'une **réservation théorique** au moment de la sélection vendredi, mais ne deviennent exposition réelle qu'à l'exécution lundi.

**INV-P4** : Toute décision portfolio (acceptance / rejet) est **déterministe** étant donné les inputs. Le seed `selection_seed` rend les tie-breaks aléatoires reproductibles.

**INV-P5** : Un signal accepté à l'étape `t` n'est **jamais réévalué** plus tard. Si sa qty n'est plus finançable lundi (capital libre insuffisant à cause de slippage ou autre), il devient `CANCELLED_INSUFFICIENT_CAPITAL` à l'étape `order_engine`. Pas de boucle de re-allocation.

---

## 3. Inputs et outputs

### 3.1 `PortfolioState`

```python
@dataclass(frozen=True)
class PortfolioState:
    capital_reference_eur: float        # = initial_capital_eur (figé)
    open_positions: list[OpenPosition]  # positions actives au vendredi close
    fx_rate_usd_per_eur: float          # taux du vendredi close (yfinance)
    valuation_date: date                # vendredi du calcul

    @property
    def n_open_positions(self) -> int:
        return len(self.open_positions)

    @property
    def total_exposure_eur(self) -> float:
        return sum(pos.market_value_eur for pos in self.open_positions)

    @property
    def total_exposure_pct(self) -> float:
        return 100.0 * self.total_exposure_eur / self.capital_reference_eur


@dataclass(frozen=True)
class OpenPosition:
    trade_id: str
    ticker: str
    qty: int
    last_close_usd: float
    market_value_eur: float       # = qty × last_close × usd_per_eur
    R_initial_usd: float          # pour reporting
```

### 3.2 `PortfolioConfig`

```python
@dataclass(frozen=True)
class PortfolioConfig:
    initial_capital_eur: float = 10000.0
    max_positions: int = 6
    max_exposure_pct: float = 30.0
    risk_per_trade_pct: float = 1.0
    selection_seed: int = 42
```

### 3.3 Inputs de la fonction de sélection

```python
def select_orders(
    pending_signals: list[PendingOrder],
    portfolio_state: PortfolioState,
    config: PortfolioConfig,
    fx_rate_usd_per_eur: float,
) -> SelectionResult:
    ...
```

### 3.4 Outputs

```python
@dataclass(frozen=True)
class SelectionResult:
    accepted: list[AcceptedOrder]              # transmis à order_engine
    rejected_records: list[TradeRecord]        # CANCELLED records
    snapshot_pre: PortfolioSnapshot            # avant sélection
    snapshot_post: PortfolioSnapshot           # après sélection (théorique)


@dataclass(frozen=True)
class AcceptedOrder:
    pending_order: PendingOrder
    qty_proposed: int                          # calculé via levels.py
    estimated_exposure_eur: float              # = qty × pivot × usd_per_eur
    rank: int                                  # ordre de sélection (0 = meilleur)
```

---

## 4. Algorithme de sélection

### 4.1 Pseudo-code

```python
def select_orders(pending_signals, portfolio_state, config, fx_rate):
    # 1. Calcul des slots disponibles
    slots_remaining = config.max_positions - portfolio_state.n_open_positions
    exposure_remaining_pct = config.max_exposure_pct - portfolio_state.total_exposure_pct
    risk_budget_eur = config.risk_per_trade_pct / 100 * config.initial_capital_eur

    accepted = []
    rejected = []

    # 2. Tri des signaux par score décroissant avec tie-break déterministe
    sorted_signals = sort_signals(pending_signals, seed=config.selection_seed)

    cumulative_exposure_pct = portfolio_state.total_exposure_pct

    # 3. Itération séquentielle
    for rank, signal in enumerate(sorted_signals):
        # 3a. Slots positions
        if len(accepted) >= slots_remaining:
            rejected.append(make_rejected(signal, "POSITIONS_LIMIT"))
            continue

        # 3b. Compute prospective qty via levels.py logic
        qty_proposed = compute_qty(
            risk_budget_eur=risk_budget_eur,
            R_usd=signal.R_candidate,
            fx_rate=fx_rate,
        )
        if qty_proposed == 0:
            rejected.append(make_rejected(signal, "INSUFFICIENT_CAPITAL"))
            continue

        # 3c. Compute prospective exposure
        signal_exposure_eur = qty_proposed * signal.pivot * fx_rate
        signal_exposure_pct = 100.0 * signal_exposure_eur / config.initial_capital_eur

        if cumulative_exposure_pct + signal_exposure_pct > config.max_exposure_pct:
            rejected.append(make_rejected(signal, "EXPOSURE_LIMIT"))
            continue

        # 3d. Tous checks passés
        accepted.append(AcceptedOrder(
            pending_order=signal,
            qty_proposed=qty_proposed,
            estimated_exposure_eur=signal_exposure_eur,
            rank=rank,
        ))
        cumulative_exposure_pct += signal_exposure_pct

    return SelectionResult(accepted=accepted, rejected_records=rejected, ...)
```

### 4.2 Tri avec tie-break déterministe (B3.1)

```python
def sort_signals(signals: list[PendingOrder], seed: int) -> list[PendingOrder]:
    """
    Tri primary par score décroissant.
    Tie-break par hash déterministe (ticker + signal_date) seedé.
    """
    rng = random.Random(seed)
    decorated = [
        (s.score, rng.random(), idx, s)  # tie-break aléatoire reproductible
        for idx, s in enumerate(signals)
    ]
    decorated.sort(key=lambda x: (-x[0], x[1]))  # score desc, alea asc
    return [d[3] for d in decorated]
```

**Pourquoi ce design** : le tie-break par hash déterministe sur `(ticker, signal_date)` aurait été tentant, mais il introduit une dépendance lexicographique (les tickers commençant par A favorisés). L'aléatoire seedé est neutre par construction. Le seed est fixé par config pour reproductibilité.

### 4.3 Calcul `qty_proposed`

```python
def compute_qty(risk_budget_eur: float, R_usd: float, fx_rate: float) -> int:
    """
    risk_budget_eur = capital × risk_per_trade_pct / 100
    R_eur = R_usd × fx_rate (USD per EUR)
    qty = floor(risk_budget_eur / R_eur)
    """
    R_eur = R_usd * fx_rate
    if R_eur <= 0:
        return 0
    return int(risk_budget_eur / R_eur)
```

**Note** : `levels.py` Phase 2 calcule déjà `qty` via la même logique. Le portfolio engine **réutilise** ce calcul plutôt que dupliquer. Le doc parle de `compute_qty` pour la clarté, mais le module final appellera `levels.compute_qty(...)`.

---

## 5. Calcul exposition et FX

### 5.1 Sources des taux FX

- **Sizing initial** (vendredi soir) : taux yfinance du vendredi close
- **Mark-to-market** (chaque vendredi pour reporting) : taux yfinance du vendredi courant
- **PnL final d'un trade** : taux yfinance du jour d'exit

Trois taux différents pour un même trade. C'est intentionnel : reflète le risque FX subi.

### 5.2 Cas no-FX-data

Locked Q4 (handoff Phase 2 l. 56) : "yfinance OK, no fallback = no trade". Si yfinance ne retourne pas de taux pour une date donnée :
- Au moment de la sélection : tous les `PendingOrder` du vendredi sont **CANCELLED** avec `CANCELLED_NO_FX`
- Au moment du mark-to-market : on utilise le **dernier taux connu** (avec staleness loggée). Pas de blocage des positions ouvertes.
- Au moment de l'exit : si pas de taux, on attend le prochain jour de bourse. PnL "pending" jusqu'à résolution.

### 5.3 Convention de market value

```python
def market_value_eur(position: OpenPosition, fx_rate: float, last_close_usd: float) -> float:
    return position.qty * last_close_usd * fx_rate
```

**Convention `last_close`** : le close daily le plus récent disponible. Pas le close vendredi spécifiquement — si on évalue un mardi pour un cas particulier, c'est le close lundi.

### 5.4 Exposition prévisionnelle

L'exposition prévisionnelle d'un signal accepté = `qty × pivot × fx_rate_friday_close`. C'est une **approximation** :
- L'exécution réelle aura lieu lundi à un prix possiblement supérieur (gap up)
- Le taux FX peut bouger le weekend

**Conséquence** : l'exposition réelle lundi peut dépasser légèrement les 30 % théoriques. C'est accepté Phase 3. En Phase 4 réel, IBKR rejettera les ordres dépassant la marge disponible.

**Marge de sécurité optionnelle** : on peut introduire un buffer (ex : `max_exposure_pct = 28 %` au lieu de 30) pour anticiper. Pas de buffer Phase 3 par défaut. À ré-instruire si le backtest révèle des dépassements fréquents > 35 %.

---

## 6. Catalogue `exit_reason` étendu (portfolio)

Trois nouveaux codes de rejet portfolio à ajouter à la liste du Bloc 2 (§5.3) :

| Code | Signification |
|---|---|
| `CANCELLED_POSITIONS_LIMIT` | Slots positions saturés au moment de la sélection |
| `CANCELLED_EXPOSURE_LIMIT` | Acceptation aurait fait dépasser max_exposure_pct |
| `CANCELLED_INSUFFICIENT_CAPITAL` | Risk budget / R = 0 actions calculées |
| `CANCELLED_NO_FX` | Taux FX indisponible vendredi close |

Ces codes alimentent les `TradeRecord` produits avec `pnl_R = 0` et `entry_date = None`.

---

## 7. Cas extrêmes documentés

| ID | Description | Résultat attendu |
|---|---|---|
| **DP1** | 8 signaux, 6 slots libres, exposition courante 0 % | Top 6 acceptés, 2 derniers `CANCELLED_POSITIONS_LIMIT` |
| **DP2** | 4 signaux, exposition 25 %, chaque signal pèserait 5 % | Signal 1 → 30 % accepté ; signal 2 → 35 % → `CANCELLED_EXPOSURE_LIMIT` ; signaux 3-4 ne sont même pas évalués → idem |
| **DP3** | 1 signal avec R énorme (e.g. stock à $5 avec stop à $3, R=$2 alors que risk_budget=100€ → qty = 50/2*1.06 = 23 actions, mais total exposure = 23 × 5 × 1.06 = 122€ = 1.22 % capital) | Acceptable, qty calculée |
| **DP4** | 1 signal avec R minuscule (penny stock à $0.50, stop $0.49, R=$0.01) | qty énorme calculée, mais signal très probablement rejeté en amont par filtres ; si passe, exposure check dépasse rapidement |
| **DP5** | 2 signaux avec score exactement égal, 1 slot libre | Tie-break aléatoire seed-fixé, reproductible |
| **DP6** | Lundi, 4 PendingOrder acceptés vendredi, gap énorme sur 2 d'entre eux | 2 exécutés, 2 `CANCELLED_GAP` ; le slot libéré n'est pas réalloué (INV-P5) |
| **DP7** | Position en P4 STAIRS sort par stop trailing un mardi → slot libre | Slot inutilisable jusqu'au prochain vendredi (cycle de signal weekly) |
| **DP8** | Backtest démarre avec compte vide, 8 signaux semaine 1 | 6 acceptés (POSITIONS_LIMIT) si capital tient, sinon limité par exposure |
| **DP9** | Capital fixe 10k€, perdants cumulés -3k€ après 1 an | Sizing toujours sur 10k€ (locked B3.5), risk_budget 100€/trade inchangé |
| **DP10** | FX EUR/USD passe de 1.10 à 0.90 pendant détention | qty inchangée à l'exécution (figée), market value EUR recalculée chaque vendredi pour reporting |
| **DP11** | yfinance pas de taux FX vendredi (rare mais possible : congé US) | Tous les signaux du vendredi `CANCELLED_NO_FX` |
| **DP12** | Split 4-for-1 sur position en P3 | qty quadruplée, prix divisé par 4, market value inchangée → exposition_pct inchangée |
| **DP13** | Position 1 a `market_value_eur` négatif (impossible en LONG) | Non-applicable, garde-fou : assert qty > 0 et close > 0 |
| **DP14** | Tous les signaux du vendredi en concurrence sur le même secteur | Pas de filtre sectoriel (locked B3.1 = score + tie-break random), top 6 par score acceptés même si tous tech |

---

## 8. Architecture du module

### 8.1 `strategy/portfolio_engine.py`

**Responsabilités** :
- Implémenter `select_orders()` selon §4.1
- Implémenter `sort_signals()` selon §4.2
- Construire les `PortfolioSnapshot` pre/post
- Émettre les événements `SIGNAL_GENERATED` (acceptés) et `ORDER_REJECTED` (rejetés)

**API publique** :
```python
class PortfolioEngine:
    def __init__(self, config: PortfolioConfig): ...

    def select_orders(
        self,
        pending_signals: list[PendingOrder],
        portfolio_state: PortfolioState,
        fx_rate_usd_per_eur: float,
    ) -> SelectionResult: ...

    def update_state(
        self,
        previous_state: PortfolioState,
        executed: list[OpenPosition],
        closed: list[ClosedPosition],
        fx_rate_today: float,
        valuation_date: date,
    ) -> PortfolioState: ...
```

### 8.2 Extension `strategy/types.py`

Ajout des types :
- `PortfolioState`
- `PortfolioConfig`
- `OpenPosition`
- `AcceptedOrder`
- `SelectionResult`
- `PortfolioSnapshot`

### 8.3 Configuration YAML

À ajouter dans `strategy_shl_us_v1.1.yaml` :

```yaml
portfolio:
  initial_capital_eur: 10000.0
  max_positions: 6
  max_exposure_pct: 30.0
  risk_per_trade_pct: 1.0
  selection_seed: 42
  exposure_buffer_pct: 0.0    # marge de sécurité, default 0 Phase 3
```

---

## 9. Tests

Coverage cible : ≥ 90 %.

Test files attendus :
- `tests/strategy/test_portfolio_engine.py` (DP1-DP14 + cas nominaux)
- `tests/strategy/test_portfolio_state.py` (calcul exposition, mark-to-market)

**Tests integration** :
- Backtest mini sur 1 mois avec 3 tickers, vérifier la cohérence des `TradeRecord` produits
- Backtest avec contrainte exposition active (créer artificiellement 5 trades à 7 % chacun pour saturer)

**Test reproducibilité** :
- Faire 2 runs avec mêmes inputs et même seed, vérifier outputs identiques

---

## 10. Décisions verrouillées (récap)

| ID | Décision | Justification |
|---|---|---|
| B3.1 | Sélection par score décroissant + tie-break aléatoire seed-fixé | Reproductibilité, neutralité, simplicité |
| B3.2 | Hard rejet `EXPOSURE_LIMIT`, no partial sizing | Déterminisme, qty figée à l'entrée |
| B3.3 | Pas d'éviction de positions ouvertes Phase 3 | Cohérent philosophie formation, simplifie analyses |
| B3.4 | Pas de cooldown ticker post-exit Phase 3 | Filtres A/B/C/D suffisent en première instance |
| B3.5 | Capital fixe 10k€ pendant tout le backtest | Stats d'edge plus lisibles, évite biais "early luck" |
| B3.6 | Pas de couverture FX, on subit | Reflète conditions réelles IBKR sans hedge |
| B3.7 | Exécutions lundi indépendantes par ticker, pas de re-allocation | Simule fidèlement comportement broker |
| INV-P1 | risk × max_positions ≤ 6 % | Drawdown théorique max acceptable profil modéré |
| INV-P2 | Capital de référence figé | Lié à B3.5 |
| INV-P3 | Exposition courante = positions OPEN seulement | PendingOrder sont réservations théoriques |
| INV-P4 | Décisions déterministes sous seed | Reproductibilité backtest |
| INV-P5 | Pas de boucle de re-allocation après rejet exécution | Simplicité, déterminisme |

---

## 11. Glossaire

| Terme | Définition |
|---|---|
| **Slot** | Place disponible dans le portfolio pour une nouvelle position (parmi `max_positions`) |
| **Risk budget** | Montant en EUR qu'un trade peut perdre au maximum si stop_initial touché = `capital × risk_per_trade_pct / 100` |
| **Exposition courante** | Somme des market values des positions OPEN en EUR, exprimée en % du capital de référence |
| **Exposition prévisionnelle** | Estimation basée sur pivot × qty × fx pour les `PendingOrder` acceptés |
| **Market value** | qty × last_close × fx_rate, en EUR |
| **Capital de référence** | Capital initial figé pour calculs de sizing et exposition (B3.5) |
| **Tie-break** | Mécanisme de départage déterministe quand 2+ signaux ont le même score |
| **Réservation théorique** | Engagement implicite d'un slot par un PendingOrder accepté, ne se matérialise qu'à l'exécution lundi |
| **Slippage** | Écart entre prix attendu et prix d'exécution (typiquement gap up lundi). Marge implicite vs entry_max |

---

## 12. Mot final

Avec Q5, le Bloc 2 et ce document, la couche **stratégie + portefeuille** est entièrement spécifiée pour Phase 3. Reste à designer :

- **Bloc 4** : Backtest engine (orchestrateur des 3 horloges, replay sur historique 5 ans, mécanique des fixtures, gestion mémoire)
- **Bloc 5** : Format rapport (HTML interactif + PDF synthèse + JSON raw, avec découpages par régime de marché)
- **Bloc 6** : Critères Go/No-Go Phase 4 (seuils chiffrés sur métriques)
- **Bloc 7** : Validation IDEA-007 (sensibilité du sort key sur dataset 5 ans)

Ces 4 blocs sont prévus pour une conversation suivante (Phase 3-bis), comme convenu en Q-cadrage-1.

**Anchor pour Bloc 4** : le backtest engine consomme les outputs des Blocs 1-3 (TradeContext, TradeState, TradeRecord, SelectionResult, PortfolioState) et orchestre leur évolution dans le temps. Le design du Bloc 4 portera sur la mécanique d'orchestration, pas sur la stratégie elle-même.

---

*Document généré conjointement par Claude Strategist et Jean-Yves le 3 mai 2026. Version 1.0, locked.*
