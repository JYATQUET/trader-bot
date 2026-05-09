# Brief implémentation — `strategy/portfolio_engine.py` (v1.0)

**Module** : `strategy/portfolio_engine.py`
**Phase** : 3b — module 9 (chef d'orchestre vendredi soir : matérialisation `PendingOrder` + sélection multi-signaux + check exposition globale)
**Source spec** : `docs/portfolio_engine_design.md` (Phase 3 v1.0 lock) + Round 1 + Round 2 module 9 + ce brief
**Source formation** : [Source: Money_management___journal_de_trading__Fond_Blanc_.pdf] (sizing 1R / 1 % capital), [Source: Sizer_le_R_le_Stop_loss_et_la_zone_entree_max__Fond_Blanc_.pdf] (cohérence avec module 6 ORD-Q5)
**Tests cibles** : `tests/strategy/test_portfolio_engine.py`
**Coverage cible** : ≥ 90 %
**Dépendances code** :
- `strategy/types.py` (extension : `Signal`, `PortfolioState`, `OpenPositionView`, `AcceptedOrder`, `RejectionRecord`, `SelectionResult`, `RejectionReason` Literal, +2 `StateMachineEventType`)
- `strategy/config.py` (extension : `PortfolioConfig`, ajout dans `StrategyConfig`)
- `strategy/order_engine.py` (refactor IDEA-012 : `order_executed`/`order_cancelled` → `ORDER_EXECUTED`/`ORDER_CANCELLED`)
- `pandas` (consommation `last_close_provider` mappable, optionnel)
- `random` (stdlib, tie-break déterministe seedé)
**Pas de dépendance sur** : `state_machine.py`, `exit_engine.py`, `corporate_actions.py`, `trade_log.py`, `backtest/runner.py`, `data/*`
**Auteurs spec** : Claude Strategist + Jean-Yves
**Date lock v1.0** : 4 mai 2026
**HEAD agent attendu** : `3c8f387` (modules 1-8 + earnings livrés, 412 tests verts, branche `claude/`)

---

## 1. Objectif

Implémenter la **couche portefeuille hebdomadaire** : à chaque évaluation vendredi close, matérialiser les `PendingOrder` à partir des signaux validés par les filtres Phase 2, puis sélectionner ceux qui seront effectivement transmis à l'`order_engine` lundi matin, en respectant les hard limits portfolio (max_positions, max_exposure).

**Contrats** :
1. Module **pur** (no I/O, no logging, events tuple dans le résultat). Convention Phase 3b stricte.
2. Décisions **déterministes** sous `selection_seed` (INV-P4). Tie-break aléatoire reproductible.
3. **3 fonctions publiques** : `build_portfolio_state`, `build_pending_orders`, `select_orders`. Aucun état interne, pas de classe.
4. Capital de référence **figé** (B3.5 : 10k€ pendant tout le backtest). Pas de compounding Phase 3b.
5. Pas d'éviction de positions ouvertes (B3.3). Pas de cooldown ticker (B3.4). Pas de FX hedge (B3.6).
6. Co-livré : **refactor IDEA-012** (renommage 2 events module 6 en SCREAMING_SNAKE_CASE), cf §10.

---

## 2. Décisions verrouillées

### 2.1 Décisions Phase 3 (rappel B3.1-B3.7 + INV-P1-P5)

| ID | Décision | Conséquence module 9 |
|---|---|---|
| **B3.1** | Sélection par score décroissant + tie-break aléatoire seed-fixé | `selection_seed` config, `random.Random` consommé séquentiellement après sort by ticker |
| **B3.2** | Hard rejet `EXPOSURE_LIMIT`, no partial sizing | qty figée, jamais réduite pour faire passer un signal |
| **B3.3** | Pas d'éviction Phase 3 | Open positions sacro-saintes, jamais évaluées pour kick-out |
| **B3.4** | Pas de cooldown ticker Phase 3 | Pas de blacklist post-exit (filtres A/B/C/D suffisent) |
| **B3.5** | Capital fixe 10k€ | Sizing toujours sur `initial_capital_eur`, jamais réajusté du PnL |
| **B3.6** | Pas de FX hedge | qty figée à l'exécution, FX subi |
| **B3.7** | Exécutions lundi indépendantes par ticker | Pas de re-allocation post-rejet (cohérent INV-P5) |
| **INV-P1** | risk_per_trade × max_positions ≤ 6 % | Validator Pydantic `@model_validator(mode='after')` |
| **INV-P2** | Capital de référence figé | Lié B3.5, jamais recalculé |
| **INV-P3** | Exposition courante = positions OPEN seulement | PendingOrder ≠ exposition (réservation théorique) |
| **INV-P4** | Décisions déterministes seedées | Test reproductibilité 2 runs identiques |
| **INV-P5** | Pas de re-allocation post-rejet | Single-pass séquentiel, pas de boucle |

### 2.2 Décisions Round 1 (POR-Q1 à POR-Q16)

| ID | Décision | Justification |
|---|---|---|
| **POR-Q1** | Surface API single-call : `select_orders(pending, portfolio_state, config)` | Sélection multi-signaux intrinsèquement globale (priorisation par score, accumulation exposition). Per-signal serait anti-pattern SoC. |
| **POR-Q2** | `PendingOrder` consommé tel quel (9 champs livrés module 6) | Vérifié grep #4-bis HEAD `3c8f387`. Pas d'extension. |
| **POR-Q3** | Helper privé `_compute_proposed_qty` dans `portfolio_engine.py` | Logique sémantiquement distincte de `order_engine` : R candidat (`pivot - stop_initial`) vs R réel (`bar.open - stop_initial`). Dédoublement intentionnel documenté. |
| **POR-Q4** | Open positions input = `tuple[tuple[TradeContext, TradeState], ...]` + `last_close_provider: Mapping[str, float]` | Réutilise types vivants modules 1-7. Pas de duplication (cohérent #4-bis). `TradeState.qty` = qty courante post-réductions P1/P2. |
| **POR-Q5** | `PortfolioConfig` Pydantic héritant `_BaseModel` | Cohérent `ExitEngineConfig`, validators Field + `@model_validator(mode='after')` pour INV-P1. |
| **POR-Q6** | FX courant intégré dans `PortfolioState.fx_rate_usd_per_eur` | Pas de paramètre séparé. Le PortfolioState représente l'état complet à l'instant t. |
| **POR-Q7** | Outputs : `AcceptedOrder` + `RejectionRecord` + `SelectionResult` + events tuple | Granularité diagnostic vs simple tuple-of-tuples (R2-2 confirmé). `RejectionRecord` interne portfolio, pas un TradeRecord. |
| **POR-Q8** | Events SCREAMING_SNAKE_CASE : `ORDER_ACCEPTED`, `ORDER_REJECTED` | Refactor IDEA-012 dans même cycle (C-2 option C, cf §10). Convention unique sur tout le projet. |
| **POR-Q9** | Attributs lowercase strict | Convention Phase 3b §6 (ruff N802/N803/N815). `r_candidate`, `r_eur`, `risk_budget_eur`, `fx_rate_usd_per_eur`, `selection_seed`, `max_positions`, `max_exposure_pct`, etc. |
| **POR-Q10** | Events tuple uniquement, `TradeRecord` produit par `trade_log` | SoC strict. `TradeRecord` schema livré (types.py:684) supporte champs `None`-able pour rejets. Pas de duplication. |
| **POR-Q11** | Sort by ticker en interne avant tie-break aléatoire | Garantit déterminisme indépendant de l'ordre d'entrée. Le biais lexicographique mentionné design §4.2 ne s'applique pas car le sort fixe juste un état initial reproductible avant l'aléatoire seedé. |
| **POR-Q12** | Iteration séquentielle `continue` (pas de break early) | Granularité diagnostic supérieure : chaque signal post-saturation a son `RejectionRecord` propre avec contexte. |
| **POR-Q13** | Comparaison `>` strict + `exposure_buffer_pct` config (default 0.0) | Plus prévisible que `math.isclose`. Aligné conventions Phase 3b "comparaisons strictes inclusives". |
| **POR-Q14** | `CANCELLED_NO_FX` upstream (runner) | Le runner module 11 fait le check au build de `PortfolioState` ; si FX NaN, il ne convoque pas portfolio_engine ce vendredi-là. Module 9 assume `fx_rate_usd_per_eur > 0` valide. 3 motifs natifs : `POSITIONS_LIMIT, EXPOSURE_LIMIT, INSUFFICIENT_CAPITAL`. |
| **POR-Q15** | `build_portfolio_state(...)` helper public dans portfolio_engine | Orchestration day-by-day reste dans le runner module 11. Le helper fournit juste la construction, le runner appelle. |
| **POR-Q16** | Module fonctionnel pur (pas de classe `PortfolioEngine`) | Cohérent modules 4-7 livrés (tous fonctionnels). |

### 2.3 Décisions Round 2 (R2-1 à R2-8 + DEC-A + IDEA-012)

| ID | Décision | Justification |
|---|---|---|
| **R2-1** | Casing : refactor IDEA-012 maintenant (option C) | Convention unique `ORDER_*` SCREAMING sur tout le projet. Coût : ~30-50 lignes dans module 6, IDEA-012 close. |
| **R2-2** | `RejectionRecord` typé (frozen+slots) | Granularité diagnostic. Types : `pending_order: PendingOrder`, `reason: RejectionReason`, `cumulative_exposure_pct_at_eval: float`, `proposed_qty: int`. |
| **R2-3** | `Signal` type défini module 9 + `build_pending_orders` dans `portfolio_engine.py` | DEC-A confirmée. Le portfolio_engine est responsable de figer `risk_budget_eur` et `fx_rate_usd_per_eur` selon docstring `PendingOrder`. |
| **R2-4** | `trade_id` non dans `PendingOrder`, généré par `trade_log` (cohérent module 8 livré) | Zéro touch sur types vivants. Corrélation ticker+signal_date suffit. |
| **R2-5** | Validator Pydantic INV-P1 via `@model_validator(mode='after')` | Pattern Pydantic v2. Erreur claire si violation (`risk_per_trade_pct × max_positions > 6.0`). |
| **R2-6** | `exposure_buffer_pct` conservé v1.0 (default 0.0, bornes [0, 10]) | Ré-instructible Phase 3b si dépassements > 35 % observés. Pas de modification signature post-livraison. |
| **R2-7** | 2 events portfolio_engine : `ORDER_ACCEPTED`, `ORDER_REJECTED` | Pattern module 6 (1 event lifecycle + reason payload). |
| **R2-8** | `RejectionReason` Literal préfixé `REJECTED_` | Distinguer sémantiquement : `REJECTED_*` (sélection vendredi) vs `CANCELLED_*` (exécution lundi module 6). |
| **DEC-A** | `Signal` type + `build_pending_orders` location | Le portfolio_engine matérialise les PendingOrder à partir des signaux bruts filtres Phase 2. Justifié par docstring `PendingOrder` (types.py:474). |
| **IDEA-012** | Fermée dans le commit module 9 | Renommage `order_executed`/`order_cancelled` → `ORDER_EXECUTED`/`ORDER_CANCELLED` partout (types.py + order_engine.py + tests). |

---

## 3. Types et API

### 3.1 Nouveau type `Signal` (input filtres → portfolio_engine)

```python
@dataclass(frozen=True, slots=True)
class Signal:
    """Raw signal emitted by Phase 2 filters at Friday close.

    Per ``docs/briefs/brief_portfolio_engine_v1_0.md`` §3.1 (DEC-A).
    The portfolio engine consumes ``Signal`` from upstream filters and
    materialises ``PendingOrder`` by freezing ``risk_budget_eur`` and
    ``fx_rate_usd_per_eur`` (cf ``build_pending_orders``).

    The 7 fields here are the **complement** of the 9 fields in
    ``PendingOrder`` minus the 2 portfolio-frozen fields. No state, no
    risk budget, no fx rate.

    Attributes:
        ticker: Symbol (e.g. ``"AAPL"``).
        signal_date: Friday on which the signal was emitted.
        breakout_date: Date of the FILTER C breakout candle.
        pivot: The cassure level (USD).
        stop_initial: Stop level frozen at Friday close (USD).
        entry_max: Rule-1/1 ceiling (USD). May be NaN.
        score: Strategy score at signal time.
    """

    ticker: str
    signal_date: date
    breakout_date: date
    pivot: float
    stop_initial: float
    entry_max: float
    score: float
```

### 3.2 `PendingOrder` (existant module 6, rappel — pas de modification)

Schema livré HEAD `3c8f387`, types.py:468-512. **Module 9 le consomme tel quel et le construit via `build_pending_orders`.**

```python
@dataclass(frozen=True, slots=True)
class PendingOrder:
    ticker: str
    signal_date: date
    breakout_date: date
    pivot: float
    stop_initial: float
    entry_max: float
    score: float
    risk_budget_eur: float           # frozen by portfolio_engine
    fx_rate_usd_per_eur: float       # frozen by portfolio_engine
```

### 3.3 Nouveau type `PortfolioState`

```python
@dataclass(frozen=True, slots=True)
class PortfolioState:
    """Portfolio state at a given evaluation moment (typically Friday close).

    Built by ``build_portfolio_state``. Consumed by ``select_orders`` and
    ``build_pending_orders``. INV-P2: ``capital_reference_eur`` is the
    backtest-fixed capital, never updated.

    Attributes:
        capital_reference_eur: Fixed reference capital (B3.5, INV-P2).
        open_positions: Tuple of minimal views of open trades.
        fx_rate_usd_per_eur: Current FX rate (Friday close at evaluation).
            Asserted > 0 by upstream (POR-Q14, runner FAIL-CLOSED).
        valuation_date: Date of the snapshot (typically Friday).
    """

    capital_reference_eur: float
    open_positions: tuple[OpenPositionView, ...]
    fx_rate_usd_per_eur: float
    valuation_date: date

    @property
    def n_open_positions(self) -> int:
        return len(self.open_positions)

    @property
    def total_exposure_eur(self) -> float:
        return sum(pos.market_value_eur for pos in self.open_positions)

    @property
    def total_exposure_pct(self) -> float:
        return 100.0 * self.total_exposure_eur / self.capital_reference_eur
```

### 3.4 Nouveau type `OpenPositionView`

```python
@dataclass(frozen=True, slots=True)
class OpenPositionView:
    """Minimal view of an open trade for portfolio-level computations.

    Built from ``(TradeContext, TradeState, last_close_usd)`` by
    ``build_portfolio_state``. ``qty`` is the **current** share count
    (post P1/P2 reductions if applicable), read from ``TradeState.qty``.

    Attributes:
        ticker: Symbol (denormalised from TradeContext for filtering).
        qty: Current share count (≥ 0). Reflects P1/P2 reductions.
        last_close_usd: Most recent daily close in USD (caller-provided).
        market_value_eur: ``qty * last_close_usd * fx_rate_usd_per_eur``.
    """

    ticker: str
    qty: int
    last_close_usd: float
    market_value_eur: float
```

### 3.5 Nouveau type `AcceptedOrder`

```python
@dataclass(frozen=True, slots=True)
class AcceptedOrder:
    """A PendingOrder selected by ``select_orders`` for Monday execution.

    The ``rank`` is informational (0 = best score). The actual qty
    executed Monday may differ (ORD-Q5: order_engine recomputes qty
    from real fill price). ``estimated_exposure_eur`` is theoretical
    (qty_proposed × pivot × fx).

    Attributes:
        pending_order: Original PendingOrder.
        qty_proposed: Theoretical share count from ``_compute_proposed_qty``.
        estimated_exposure_eur: ``qty_proposed * pivot * fx_rate``.
        rank: Selection order (0 = first selected = highest score).
    """

    pending_order: PendingOrder
    qty_proposed: int
    estimated_exposure_eur: float
    rank: int
```

### 3.6 Nouveau type `RejectionRecord`

```python
@dataclass(frozen=True, slots=True)
class RejectionRecord:
    """A PendingOrder rejected by ``select_orders``.

    Internal portfolio_engine type. **Not** a TradeRecord — module 8
    builds TradeRecord from events, not from RejectionRecord. This
    type carries diagnostic context for tests and reporting.

    Attributes:
        pending_order: The rejected PendingOrder.
        reason: One of the 3 RejectionReason values.
        cumulative_exposure_pct_at_eval: Exposure cumul at evaluation
            time (informational; may be == initial total_exposure_pct
            if rejected before any acceptance).
        proposed_qty: 0 if rejection is INSUFFICIENT_CAPITAL;
            otherwise the theoretical qty_proposed.
    """

    pending_order: PendingOrder
    reason: RejectionReason
    cumulative_exposure_pct_at_eval: float
    proposed_qty: int
```

### 3.7 Nouveau type `SelectionResult`

```python
@dataclass(frozen=True, slots=True)
class SelectionResult:
    """Output of ``select_orders``. Frozen + slots. Tuples (immutable).

    Attributes:
        accepted: Tuple of AcceptedOrder, ordered by rank ascending.
        rejected: Tuple of RejectionRecord, in the order of evaluation
            (= sorted-by-score-with-tie-break order).
        events: Tuple of StateMachineEvent emitted during selection.
            One ORDER_ACCEPTED per accepted, one ORDER_REJECTED per
            rejected. Consumed by trade_log (module 8) to build
            TradeRecord.
    """

    accepted: tuple[AcceptedOrder, ...]
    rejected: tuple[RejectionRecord, ...]
    events: tuple[StateMachineEvent, ...]
```

### 3.8 Nouveau Literal `RejectionReason`

```python
RejectionReason = Literal[
    "REJECTED_POSITIONS_LIMIT",        # n_open + n_accepted == max_positions
    "REJECTED_EXPOSURE_LIMIT",         # cumul + signal would exceed max_exposure_pct
    "REJECTED_INSUFFICIENT_CAPITAL",   # qty_proposed == 0 (R_eur > risk_budget_eur)
]
```

### 3.9 Extension `StateMachineEventType` Literal

**Post refactor IDEA-012 + ajout module 9, total 19 valeurs SCREAMING_SNAKE_CASE** :

```python
StateMachineEventType = Literal[
    # Module 4 (state_machine)
    "R1_HIT", "BE_TRAVERSED", "R2_HIT",
    "STOP_PHYSICAL_PLACED", "STOP_PHYSICAL_UPDATED", "EXIT_STOP_PHYSICAL",
    # Module 5 (exit_engine)
    "REGIME_ENTERED", "REGIME_CHANGED",
    "MENTAL_STOP_UPDATED", "EXIT_DORMANT",
    # Module 6 (order_engine) — refactor IDEA-012
    "ORDER_EXECUTED",       # WAS "order_executed"
    "ORDER_CANCELLED",      # WAS "order_cancelled"
    # Module 7 (corporate_actions)
    "SPLIT_APPLIED", "FORCED_EXIT_EARNINGS",
    "FORCED_EXIT_DELISTED", "DIVIDEND_RECORDED",
    # Module 8 (trade_log)
    "END_OF_BACKTEST",
    # Module 9 (portfolio_engine) — NEW
    "ORDER_ACCEPTED",
    "ORDER_REJECTED",
]
```

### 3.10 Payloads des 2 nouveaux events

**Payload `ORDER_ACCEPTED`** :
```python
{
    "ohlcv_date": date,                         # = portfolio_state.valuation_date
    "ticker": str,
    "signal_date": date,
    "score": float,
    "qty_proposed": int,
    "estimated_exposure_eur": float,
    "rank": int,                                # 0 = best
    "cumulative_exposure_pct_after": float,    # cumul post-acceptance
}
```

**Payload `ORDER_REJECTED`** :
```python
{
    "ohlcv_date": date,                         # = portfolio_state.valuation_date
    "ticker": str,
    "signal_date": date,
    "score": float,
    "reason": str,                              # str(RejectionReason)
    "cumulative_exposure_pct_at_eval": float,
    "proposed_qty": int,                        # 0 si INSUFFICIENT_CAPITAL
}
```

**Convention** : pas de champ `date` dédié dans `StateMachineEvent` (livré modules 4-5-7). La date est **toujours** dans `payload["ohlcv_date"]`.

### 3.11 Nouvelle config Pydantic `PortfolioConfig`

```python
class PortfolioConfig(_BaseModel):
    """Portfolio engine parameters (B3.5 + INV-P1).

    Inherits from _BaseModel (extra="ignore", frozen=True), like all
    other strategy configs. Add to StrategyConfig top-level.

    Attributes:
        initial_capital_eur: Fixed reference capital (B3.5).
        max_positions: Max concurrent open positions (INV-P1 factor).
        max_exposure_pct: Hard exposure ceiling, % of capital.
        risk_per_trade_pct: 1R budget, % of capital (INV-P1 factor).
        selection_seed: Seed for deterministic tie-break (INV-P4).
        exposure_buffer_pct: Safety buffer below max_exposure_pct.
            Default 0.0 (no buffer Phase 3b). Re-instruct if backtest
            shows frequent overshoots > 35 %.
    """

    initial_capital_eur: float = Field(default=10000.0, gt=0)
    max_positions: int = Field(default=6, ge=1, le=20)
    max_exposure_pct: float = Field(default=30.0, gt=0, le=100)
    risk_per_trade_pct: float = Field(default=1.0, gt=0, le=10)
    selection_seed: int = Field(default=42, ge=0)
    exposure_buffer_pct: float = Field(default=0.0, ge=0.0, le=10.0)

    @model_validator(mode='after')
    def _check_inv_p1(self) -> 'PortfolioConfig':
        total_risk_pct = self.risk_per_trade_pct * self.max_positions
        if total_risk_pct > 6.0:
            raise ValueError(
                f"INV-P1 violated: risk_per_trade_pct × max_positions "
                f"= {total_risk_pct:.2f}% > 6.0% "
                f"(theoretical max drawdown for moderate profile)"
            )
        return self
```

**Extension `StrategyConfig`** (`config.py`) :
```python
class StrategyConfig(_BaseModel):
    # ... existing fields ...
    portfolio: PortfolioConfig = PortfolioConfig()
```

**Imports nécessaires** dans `config.py` : ajouter `model_validator` à l'import existant `from pydantic import BaseModel, ConfigDict, Field, model_validator`.

### 3.12 Signatures publiques des 3 fonctions

```python
def build_portfolio_state(
    open_trades: tuple[tuple[TradeContext, TradeState], ...],
    last_close_provider: Mapping[str, float],
    fx_rate_usd_per_eur: float,
    valuation_date: date,
    capital_reference_eur: float,
) -> PortfolioState:
    """Construct the portfolio state at a given evaluation moment.

    Args:
        open_trades: Tuple of (ctx, state) for each currently open
            trade. Trades with state.phase == Phase.CLOSED MUST be
            filtered upstream (caller responsibility).
        last_close_provider: Mapping ticker → most recent daily close
            in USD. Must contain an entry for every ticker in
            open_trades (else KeyError).
        fx_rate_usd_per_eur: Current FX rate at valuation_date.
            Asserted > 0 (POR-Q14 upstream guarantee).
        valuation_date: Date of the snapshot (typically Friday).
        capital_reference_eur: Backtest-fixed capital (B3.5, INV-P2).

    Returns:
        PortfolioState with computed market_value_eur for each open position.

    Raises:
        ValueError: If fx_rate_usd_per_eur <= 0.
        KeyError: If a ticker in open_trades is missing from last_close_provider.
    """
```

```python
def build_pending_orders(
    signals: tuple[Signal, ...],
    portfolio_state: PortfolioState,
    config: PortfolioConfig,
) -> tuple[PendingOrder, ...]:
    """Materialise PendingOrder from raw Signal by freezing portfolio params.

    Per DEC-A: portfolio_engine is responsible for setting the 2 fields
    that distinguish PendingOrder from Signal:
    - risk_budget_eur = capital_reference_eur × risk_per_trade_pct / 100
    - fx_rate_usd_per_eur = portfolio_state.fx_rate_usd_per_eur

    Both are **identical for all signals at a given Friday** (B3.5 capital fixe,
    POR-Q6 single FX rate per evaluation moment).

    Args:
        signals: Raw signals from Phase 2 filters (7 fields each).
        portfolio_state: Current state. Provides fx_rate_usd_per_eur.
        config: PortfolioConfig. Provides initial_capital_eur and risk_per_trade_pct.

    Returns:
        Tuple of PendingOrder, same length and order as ``signals``
        (no filtering or reordering at this stage).
    """
```

```python
def select_orders(
    pending: tuple[PendingOrder, ...],
    portfolio_state: PortfolioState,
    config: PortfolioConfig,
) -> SelectionResult:
    """Select PendingOrder for Monday execution under hard limits.

    Algorithm (cf §4):
    1. Sort pending by ticker (deterministic input ordering, POR-Q11).
    2. Decorate with rng.random() seeded by config.selection_seed.
    3. Sort by (-score, rng_value) ascending → highest-score-first.
    4. Iterate sequentially, applying hard limits:
       - POSITIONS_LIMIT (max_positions vs n_open + n_accepted)
       - INSUFFICIENT_CAPITAL (qty_proposed == 0)
       - EXPOSURE_LIMIT (cumul + signal > max_exposure_pct - buffer)
    5. Emit ORDER_ACCEPTED / ORDER_REJECTED events with payloads.

    Args:
        pending: Materialised PendingOrder from ``build_pending_orders``.
        portfolio_state: Current state. Provides n_open_positions and
            total_exposure_pct.
        config: PortfolioConfig. Provides max_positions, max_exposure_pct,
            exposure_buffer_pct, selection_seed.

    Returns:
        SelectionResult with accepted, rejected, and events tuples.

    Pure function. Deterministic given (pending, portfolio_state, config).
    No I/O, no logging, no side effects.
    """
```

---

## 4. Pseudo-code des 3 fonctions publiques

### 4.1 `build_portfolio_state`

```python
def build_portfolio_state(
    open_trades: tuple[tuple[TradeContext, TradeState], ...],
    last_close_provider: Mapping[str, float],
    fx_rate_usd_per_eur: float,
    valuation_date: date,
    capital_reference_eur: float,
) -> PortfolioState:

    # Garde-fou amont (POR-Q14)
    if fx_rate_usd_per_eur <= 0:
        raise ValueError(
            f"fx_rate_usd_per_eur must be > 0, got {fx_rate_usd_per_eur}"
        )
    if capital_reference_eur <= 0:
        raise ValueError(
            f"capital_reference_eur must be > 0, got {capital_reference_eur}"
        )

    open_positions: list[OpenPositionView] = []
    for ctx, state in open_trades:
        last_close = last_close_provider[ctx.ticker]   # KeyError si absent
        market_value_eur = state.qty * last_close * fx_rate_usd_per_eur
        open_positions.append(
            OpenPositionView(
                ticker=ctx.ticker,
                qty=state.qty,
                last_close_usd=last_close,
                market_value_eur=market_value_eur,
            )
        )

    return PortfolioState(
        capital_reference_eur=capital_reference_eur,
        open_positions=tuple(open_positions),
        fx_rate_usd_per_eur=fx_rate_usd_per_eur,
        valuation_date=valuation_date,
    )
```

### 4.2 `build_pending_orders`

```python
def build_pending_orders(
    signals: tuple[Signal, ...],
    portfolio_state: PortfolioState,
    config: PortfolioConfig,
) -> tuple[PendingOrder, ...]:

    # 1R budget identique pour tous les signaux du jour (B3.5 capital fixe)
    risk_budget_eur = (
        config.initial_capital_eur * config.risk_per_trade_pct / 100.0
    )
    fx_rate = portfolio_state.fx_rate_usd_per_eur

    return tuple(
        PendingOrder(
            ticker=s.ticker,
            signal_date=s.signal_date,
            breakout_date=s.breakout_date,
            pivot=s.pivot,
            stop_initial=s.stop_initial,
            entry_max=s.entry_max,
            score=s.score,
            risk_budget_eur=risk_budget_eur,
            fx_rate_usd_per_eur=fx_rate,
        )
        for s in signals
    )
```

### 4.3 `select_orders`

```python
def select_orders(
    pending: tuple[PendingOrder, ...],
    portfolio_state: PortfolioState,
    config: PortfolioConfig,
) -> SelectionResult:

    # ----- 1. Cas trivial : pas de signaux
    if not pending:
        return SelectionResult(accepted=(), rejected=(), events=())

    # ----- 2. Sort by ticker (POR-Q11 : déterminisme indépendant entrée)
    sorted_by_ticker = sorted(pending, key=lambda o: o.ticker)

    # ----- 3. Tie-break aléatoire seedé (B3.1)
    rng = random.Random(config.selection_seed)
    decorated = [
        (o.score, rng.random(), idx, o)
        for idx, o in enumerate(sorted_by_ticker)
    ]
    # Sort par score desc, puis aléa asc (tie-break déterministe seedé)
    decorated.sort(key=lambda x: (-x[0], x[1]))
    sorted_signals = [d[3] for d in decorated]

    # ----- 4. Setup
    slots_remaining = config.max_positions - portfolio_state.n_open_positions
    effective_max_exposure = (
        config.max_exposure_pct - config.exposure_buffer_pct
    )
    cumulative_exposure_pct = portfolio_state.total_exposure_pct
    fx_rate = portfolio_state.fx_rate_usd_per_eur
    risk_budget_eur = (
        config.initial_capital_eur * config.risk_per_trade_pct / 100.0
    )

    accepted: list[AcceptedOrder] = []
    rejected: list[RejectionRecord] = []
    events: list[StateMachineEvent] = []

    # ----- 5. Iteration séquentielle (POR-Q12)
    for rank, order in enumerate(sorted_signals):

        # 5a. POSITIONS_LIMIT
        if len(accepted) >= slots_remaining:
            rec = RejectionRecord(
                pending_order=order,
                reason="REJECTED_POSITIONS_LIMIT",
                cumulative_exposure_pct_at_eval=cumulative_exposure_pct,
                proposed_qty=0,
            )
            rejected.append(rec)
            events.append(_make_rejected_event(order, rec, portfolio_state))
            continue

        # 5b. Compute qty_proposed (POR-Q3 helper privé)
        qty_proposed = _compute_proposed_qty(
            risk_budget_eur=risk_budget_eur,
            r_candidate_usd=order.pivot - order.stop_initial,
            fx_rate=fx_rate,
        )
        if qty_proposed == 0:
            rec = RejectionRecord(
                pending_order=order,
                reason="REJECTED_INSUFFICIENT_CAPITAL",
                cumulative_exposure_pct_at_eval=cumulative_exposure_pct,
                proposed_qty=0,
            )
            rejected.append(rec)
            events.append(_make_rejected_event(order, rec, portfolio_state))
            continue

        # 5c. Compute exposition prévisionnelle (qty × pivot × fx)
        signal_exposure_eur = qty_proposed * order.pivot * fx_rate
        signal_exposure_pct = (
            100.0 * signal_exposure_eur / config.initial_capital_eur
        )

        # 5d. EXPOSURE_LIMIT (POR-Q13 strict + buffer)
        if cumulative_exposure_pct + signal_exposure_pct > effective_max_exposure:
            rec = RejectionRecord(
                pending_order=order,
                reason="REJECTED_EXPOSURE_LIMIT",
                cumulative_exposure_pct_at_eval=cumulative_exposure_pct,
                proposed_qty=qty_proposed,
            )
            rejected.append(rec)
            events.append(_make_rejected_event(order, rec, portfolio_state))
            continue

        # 5e. Tous checks passés → accept
        cumulative_exposure_pct += signal_exposure_pct
        acc = AcceptedOrder(
            pending_order=order,
            qty_proposed=qty_proposed,
            estimated_exposure_eur=signal_exposure_eur,
            rank=rank,
        )
        accepted.append(acc)
        events.append(
            _make_accepted_event(acc, cumulative_exposure_pct, portfolio_state)
        )

    return SelectionResult(
        accepted=tuple(accepted),
        rejected=tuple(rejected),
        events=tuple(events),
    )
```

### 4.4 Helpers privés

```python
def _compute_proposed_qty(
    risk_budget_eur: float,
    r_candidate_usd: float,
    fx_rate: float,
) -> int:
    """Compute theoretical qty for portfolio sizing (NOT executed qty).

    Note: order_engine recomputes qty at execution Monday with the real
    fill price (ORD-Q5). The two computations are sementically distinct
    by construction (R candidat vs R réel). Documented duplication.

    Returns 0 if r_candidate_usd <= 0 (defensive — should not happen
    for filtered signals, but guards against pathological PendingOrder).
    """
    if r_candidate_usd <= 0:
        return 0
    r_eur = r_candidate_usd * fx_rate
    return int(risk_budget_eur / r_eur)   # truncate toward 0 (= floor for r_eur > 0)


def _make_accepted_event(
    accepted: AcceptedOrder,
    cumulative_exposure_pct_after: float,
    state: PortfolioState,
) -> StateMachineEvent:
    return StateMachineEvent(
        event_type="ORDER_ACCEPTED",
        payload={
            "ohlcv_date": state.valuation_date,
            "ticker": accepted.pending_order.ticker,
            "signal_date": accepted.pending_order.signal_date,
            "score": accepted.pending_order.score,
            "qty_proposed": accepted.qty_proposed,
            "estimated_exposure_eur": accepted.estimated_exposure_eur,
            "rank": accepted.rank,
            "cumulative_exposure_pct_after": cumulative_exposure_pct_after,
        },
    )


def _make_rejected_event(
    order: PendingOrder,
    rec: RejectionRecord,
    state: PortfolioState,
) -> StateMachineEvent:
    return StateMachineEvent(
        event_type="ORDER_REJECTED",
        payload={
            "ohlcv_date": state.valuation_date,
            "ticker": order.ticker,
            "signal_date": order.signal_date,
            "score": order.score,
            "reason": rec.reason,
            "cumulative_exposure_pct_at_eval": rec.cumulative_exposure_pct_at_eval,
            "proposed_qty": rec.proposed_qty,
        },
    )
```

---

## 5. Algorithme tie-break + sizing — détails

### 5.1 Pourquoi sort by ticker AVANT tie-break aléatoire (POR-Q11)

Sans sort by ticker, le résultat dépend de l'**ordre d'entrée** de `pending`. Si le runner module 11 ou les filtres Phase 2 produisent des listes dans des ordres différents (collections, set iteration), l'aléatoire seedé n'est pas suffisant pour garantir la reproductibilité — chaque iteration `enumerate(signals)` consomme un nombre aléatoire dans l'ordre où les signaux apparaissent.

**Solution** : sort by ticker (ordre lexicographique, déterministe), PUIS décoration aléatoire seedée. L'aléatoire intervient APRÈS sur un état initial reproductible. Le biais lexicographique mentionné design §4.2 ne s'applique pas car le sort initial sert juste à fixer un **état de départ déterministe** ; le tie-break réel est l'aléatoire seedé qui suit.

**Vérification empirique attendue (test reproductibilité)** : 2 runs identiques (mêmes inputs, même seed) → résultats `accepted` strictement identiques (mêmes tickers, même rank, même qty_proposed).

### 5.2 R candidat vs R réel — pourquoi sémantiquement distincts

| Lieu | Calcul | Quand |
|---|---|---|
| `portfolio_engine._compute_proposed_qty` | `int(risk_budget_eur / ((pivot - stop_initial) × fx))` | Vendredi close (sizing théorique pour exposure check) |
| `order_engine` (déjà livré, ORD-Q5) | `int(risk_budget_eur / ((bar.open - stop_initial) × fx))` | Lundi open (sizing réel à l'exécution) |

Les deux peuvent diverger (typiquement gap up lundi → R réel > R candidat → qty réel < qty théorique). C'est attendu et documenté. **L'exposition réelle lundi peut donc être inférieure à l'estimation portfolio vendredi**, ce qui est cohérent INV-P5 (pas de re-allocation post-rejet : on n'essaie pas de remettre un signal dans le slot ainsi libéré).

### 5.3 Cas exposition prévisionnelle DP3 (R énorme)

Stock à $5, stop à $3, R=$2. `risk_budget_eur = 100€`, fx=1.06.
- `r_eur = 2 × 1.06 = 2.12€`
- `qty_proposed = int(100 / 2.12) = 47 actions`
- `signal_exposure_eur = 47 × 5 × 1.06 = 249.10€`
- `signal_exposure_pct = 100 × 249.10 / 10000 = 2.49 %`

Acceptable, signal accepté si slots et exposure cumul OK.

### 5.4 Cas exposition prévisionnelle DP4 (R minuscule)

Penny stock à $0.50, stop $0.49, R=$0.01.
- `r_eur = 0.01 × 1.06 = 0.0106€`
- `qty_proposed = int(100 / 0.0106) = 9 433 actions`
- `signal_exposure_eur = 9 433 × 0.5 × 1.06 = 4 999.49€`
- `signal_exposure_pct = ~50 %`

→ **REJECTED_EXPOSURE_LIMIT** (50 % > 30 %). Ce cas devrait être rare en pratique car les filtres A/B/C/D rejettent en amont les penny stocks (filtre prix minimum). En backtest historique, garde-fou de robustesse.

### 5.5 Float comparison strict + buffer

```python
if cumulative_exposure_pct + signal_exposure_pct > effective_max_exposure:
```

avec `effective_max_exposure = max_exposure_pct - exposure_buffer_pct`. Default buffer = 0 → comparaison stricte sur 30 %. Si le backtest révèle des dépassements bordure fréquents (cumul = 30.0000001 %), bumper `exposure_buffer_pct` à 0.1 dans YAML sans toucher au code.

---

## 6. Configuration YAML

À ajouter dans `configs/strategy_shl_us_v1.1.yaml` sous la clé `portfolio:` (top-level `StrategyConfig`) :

```yaml
portfolio:
  initial_capital_eur: 10000.0
  max_positions: 6
  max_exposure_pct: 30.0
  risk_per_trade_pct: 1.0
  selection_seed: 42
  exposure_buffer_pct: 0.0
```

Tous les défauts Pydantic correspondent aux valeurs ci-dessus → la section `portfolio:` peut être omise dans le YAML par défaut (validation Pydantic substituera les defaults).

**Validation INV-P1** : 1.0 × 6 = 6.0 ≤ 6.0 ✓.

---

## 7. Plan tests détaillé

Coverage cible : ≥ 90 %. Fichier : `tests/strategy/test_portfolio_engine.py`. Engagement #1 (briefs symboliques) : descriptions qualitatives, agent construit fixtures numériques.

### Section 1 — `build_portfolio_state` (6-8 tests)

| # | Description symbolique |
|---|---|
| 1 | 0 open positions → état vide cohérent (n=0, exposure=0%) |
| 2 | 1 position en P0 (qty initial), close trivial → market_value_eur correct |
| 3 | 1 position post-P1 (qty réduit de moitié) → market_value reflète qty courante |
| 4 | 3 positions hétérogènes → tuple ordonné, exposition cumul cohérente |
| 5 | `fx_rate_usd_per_eur = 0.0` → `ValueError` |
| 6 | `fx_rate_usd_per_eur < 0` → `ValueError` |
| 7 | `capital_reference_eur = 0` → `ValueError` |
| 8 | Ticker absent du `last_close_provider` → `KeyError` (caller responsibility) |

### Section 2 — `build_pending_orders` (5-7 tests)

| # | Description symbolique |
|---|---|
| 1 | 0 signaux → tuple vide |
| 2 | 1 signal → 1 PendingOrder, risk_budget_eur et fx propagés correctement |
| 3 | N signaux → tous reçoivent le **même** risk_budget_eur (B3.5 capital fixe) |
| 4 | N signaux → tous reçoivent le **même** fx (POR-Q6 single FX per evaluation) |
| 5 | Ordre des signaux préservé (pas de tri, pas de filtrage à ce stade) |
| 6 | Tous les 7 champs Signal → 7 champs identiques dans PendingOrder + 2 ajoutés |
| 7 | NaN entry_max dans Signal → NaN propagé dans PendingOrder (LEV.5/LEV.6) |

### Section 3 — `select_orders` cas DP1-DP14 design (14 tests)

Couverture exhaustive du tableau §7 du `portfolio_engine_design.md` v1.0.

| # | Description symbolique (DP-X du design) |
|---|---|
| DP1 | 8 signaux, 6 slots libres, exposure=0% → top 6 acceptés, 2 derniers REJECTED_POSITIONS_LIMIT |
| DP2 | 4 signaux, exposure 25 %, chaque ~5 % → 1er accepté (cumul 30 %), 2-3-4 REJECTED_EXPOSURE_LIMIT |
| DP3 | 1 signal R énorme (R=$2, qty=47, exposure ~2.5 %) → accepted |
| DP4 | 1 signal R minuscule (penny, exposure ~50 %) → REJECTED_EXPOSURE_LIMIT |
| DP5 | 2 signaux score exactement égal, 1 slot libre → tie-break aléatoire seedé reproductible |
| DP6 | (Hors scope module 9 — concerne order_engine lundi gap, déjà testé module 6) |
| DP7 | (Hors scope module 9 — concerne timing exit pendant la semaine) |
| DP8 | Compte vide, 8 signaux semaine 1 → top 6 acceptés selon score |
| DP9 | Capital fixe 10k€, perdants cumulés -3k€ (irrelevant pour module 9 : sizing toujours sur 10k€) |
| DP10 | FX vendredi 1.10 → portfolio_state contient ce taux courant |
| DP11 | (POR-Q14 upstream : si fx NaN, runner ne convoque pas portfolio_engine) |
| DP12 | Split sur position en P3 → qty quadruplée dans TradeState, market_value reflète |
| DP13 | Position avec qty=0 → assert garde-fou, KeyError ou similar (defensive) |
| DP14 | Tous signaux du jour sur le même secteur → pas de filtre sectoriel, top 6 acceptés |

DP6, DP7, DP9, DP11 sont marqués hors scope direct mais font l'objet de tests de comportement attendu (ne crashent pas, propagent l'état correctement).

### Section 4 — `select_orders` cas nominaux supplémentaires (5-7 tests)

| # | Description symbolique |
|---|---|
| 1 | 0 signaux → SelectionResult vide (accepted=(), rejected=(), events=()) |
| 2 | 1 signal trivial, slots libres, exposure 0 → accepted, 1 event ORDER_ACCEPTED |
| 3 | 1 signal R=0 pathologique → REJECTED_INSUFFICIENT_CAPITAL (qty_proposed=0) |
| 4 | Cumul exposition croissant : 5 signaux 5 % chacun → 5 acceptés (cumul 25 %) |
| 5 | Cumul exposition juste au plafond : 1 signal 30.0 % exact → accepted (strict `>`, pas `>=`) |
| 6 | Cumul + signal = 30.000000001 % (float bordure) → REJECTED_EXPOSURE_LIMIT (strict >) |
| 7 | exposure_buffer_pct=0.5 → plafond effectif 29.5 %, signaux à la bordure refusés |

### Section 5 — Tie-break aléatoire (4-6 tests)

| # | Description symbolique |
|---|---|
| 1 | 2 runs identiques (mêmes inputs, même seed) → résultats strictement identiques |
| 2 | 2 runs identiques mais `pending` shuffle aléatoirement → résultats identiques (sort by ticker upstream) |
| 3 | 3 signaux scores égaux, slots=2 → 2 acceptés sur 3, ordre déterminé par seed |
| 4 | Changement de seed → ordre tie-break différent (vérification que le seed a un effet) |
| 5 | 1 signal seul → rank=0, pas de tie-break consommé |
| 6 | Ordre lexicographique pur (sans seed effect) NON observé : signaux AAPL, MSFT, GOOGL avec scores égaux → ordre acceptance dépend de seed, pas alphabétique |

### Section 6 — `PortfolioConfig` validators (5-7 tests)

| # | Description symbolique |
|---|---|
| 1 | Defaults valides → PortfolioConfig() sans erreur |
| 2 | INV-P1 violation : risk=2.0, max_positions=6 → ValueError "INV-P1 violated" |
| 3 | INV-P1 limite : risk=1.0, max_positions=6 → OK (≤ 6.0 strict) |
| 4 | initial_capital_eur=0 → ValidationError (gt=0) |
| 5 | max_positions=0 → ValidationError (ge=1) |
| 6 | max_exposure_pct=101 → ValidationError (le=100) |
| 7 | exposure_buffer_pct=11 → ValidationError (le=10) |

### Section 7 — Refactor IDEA-012 non-régression (3-5 tests)

À ajouter dans `tests/strategy/test_order_engine.py` (ou nouveau fichier dédié). Vérifie que le rename `order_executed`/`order_cancelled` → `ORDER_EXECUTED`/`ORDER_CANCELLED` n'a pas cassé module 6.

| # | Description symbolique |
|---|---|
| 1 | Test existant module 6 D1 EXECUTED → event_type est désormais "ORDER_EXECUTED" (pas "order_executed") |
| 2 | Test existant module 6 cancellation → event_type est "ORDER_CANCELLED" |
| 3 | StateMachineEventType Literal contient les 19 valeurs SCREAMING_SNAKE attendues |
| 4 | Aucune valeur lower_snake_case dans StateMachineEventType |
| 5 | Module 6 tests complets (29 tests pré-existants) → tous verts post-rename |

### Section 8 — Bonus structuraux (4-6 tests)

| # | Description symbolique |
|---|---|
| 1 | Tous les nouveaux types frozen+slots (Signal, PortfolioState, OpenPositionView, AcceptedOrder, RejectionRecord, SelectionResult) |
| 2 | Pas de mutation directe possible sur les tuples résultats (dataclass.replace seul autorisé) |
| 3 | `__all__` export module portfolio_engine cohérent (3 fonctions publiques + helpers privés exclus) |
| 4 | StateMachineEventType Literal exhaustif (vérification typing) |
| 5 | RejectionReason Literal exhaustif (3 valeurs exactement) |
| 6 | PortfolioConfig hérite bien de _BaseModel (frozen=True, extra="ignore") |

**Total estimation : 46-60 tests selon granularité.**

---

## 8. Notes de relecture (engagement #4)

### Vérification cohérence interne brief v1.0

- Signatures publiques (§3.12) cohérentes avec pseudo-code §4 (3 fonctions, params identiques).
- `_compute_proposed_qty` privé : signature documentée §4.4, utilisée 1 fois en §4.3.
- `_make_accepted_event` / `_make_rejected_event` : payloads §3.10 = payload §4.4, mêmes clés exactes.
- `RejectionReason` : 3 valeurs §3.8 = 3 motifs utilisés §4.3 (POSITIONS_LIMIT, INSUFFICIENT_CAPITAL, EXPOSURE_LIMIT).
- `StateMachineEventType` : 19 valeurs §3.9 = 17 existantes (post grep) + 2 nouvelles (`ORDER_ACCEPTED`, `ORDER_REJECTED`) - 0 (refactor IDEA-012 = rename in-place, pas d'ajout net).
- `Signal` 7 champs = `PendingOrder` 9 champs - 2 (risk_budget_eur, fx_rate_usd_per_eur) ✓.
- Validators Pydantic : `Field(gt=, ge=, le=)` cohérents avec sémantique (capital > 0, max_positions ≥ 1, etc.).
- `@model_validator(mode='after')` retourne `self` ✓ (Pydantic v2 convention).

### Vérification engagement #4-bis (cohérence brief ↔ code livré HEAD `3c8f387`)

- `PendingOrder` schema (types.py:468-512) ✓ consommé tel quel
- `TradeContext` (types.py:279) + `TradeState` (types.py:330) ✓ consommés tels quels
- `qty_initial` calc dans `order_engine.py:115-138` ✓ formule réutilisée dans `_compute_proposed_qty` (avec R candidat au lieu de R réel)
- Pattern Pydantic `_BaseModel` (config.py:9-25) ✓ hérité par `PortfolioConfig`
- `StateMachineEventType` Literal actuel (types.py:363-385) : 17 valeurs ✓, refactor IDEA-012 = 2 renames in-place
- `TradeRecord` schema (types.py:684-738) ✓ supporte champs `None`-able pour rejets, déjà géré par `trade_log._build_cancelled_record`

**Familles de conflits surfacés Round 2 (avant code, conformément à l'intent #4-bis)** :
- C-1 `RejectedOrder` redondant avec `TradeRecord` cancelled → résolu R2-2 (`RejectionRecord` interne portfolio_engine, pas un TradeRecord)
- C-2 Casing events module 6 vs convention majoritaire → résolu R2-1 (refactor IDEA-012 dans même cycle)
- DEC-A émergente : qui construit `PendingOrder` → résolu R2-3 (`build_pending_orders` dans portfolio_engine.py)

### Vérification anti-monotonicité (engagement #2)

Aucune condition composée AND/OR sur fonctions partageant des arguments dans module 9. Les 3 garde-fous séquentiels (POSITIONS_LIMIT, INSUFFICIENT_CAPITAL, EXPOSURE_LIMIT) sont indépendants par construction `continue`. **N/A pour ce module**.

### Vérification cohérence avec convention Phase 3b

- Naming lowercase : `r_candidate_usd, risk_budget_eur, fx_rate_usd_per_eur, qty_proposed, max_positions, max_exposure_pct, risk_per_trade_pct, selection_seed, exposure_buffer_pct, capital_reference_eur, valuation_date` ✓
- Frozen+slots : tous les nouveaux types `@dataclass(frozen=True, slots=True)` ✓
- Pas de mutation : `dataclasses.replace` exclusif si nécessaire (pas utilisé dans module 9 — types tous neufs et purs) ✓
- Pas de side effect : no logging, no I/O, events tuple dans result ✓
- Comparaison stricte : `>` strict pour exposure check (POR-Q13) ✓
- Date dans payload (clé `ohlcv_date`) ✓ — convention modules 4-5-7
- Module fonctionnel (3 fonctions publiques, 0 classe) ✓ — convention modules 4-7

---

## 9. Estimation et ressources

**Estimation v1.0** : 25-35 échanges agent (incluant refactor IDEA-012 module 6).
- Cycle 1 (refactor IDEA-012) : ~5-8 échanges (rename mécanique + tests existants)
- Cycle 2 (types + helpers + signatures) : ~8-12 échanges
- Cycle 3 (algo `select_orders` + tests Section 3-5) : ~10-15 échanges
- Cycle 4 (validators + tests bonus + ruff) : ~5-8 échanges

**Modules consommés (lecture seule)** :
- `strategy/types.py` : `PendingOrder`, `TradeContext`, `TradeState`, `StateMachineEvent`, `StateMachineEventType` (étendu)
- `strategy/config.py` : `_BaseModel`, `StrategyConfig` (étendu)
- `strategy/order_engine.py` : pattern de calcul qty (référence pour cohérence inter-module)

**Modules étendus** :
- `strategy/types.py` : ajout `Signal`, `PortfolioState`, `OpenPositionView`, `AcceptedOrder`, `RejectionRecord`, `SelectionResult`, `RejectionReason`, +2 valeurs `StateMachineEventType` (ORDER_ACCEPTED, ORDER_REJECTED)
- `strategy/config.py` : ajout `PortfolioConfig`, ajout `portfolio` dans `StrategyConfig`, import `model_validator`
- `strategy/order_engine.py` : refactor IDEA-012 (rename 2 strings dans payloads events)

**Modules créés** :
- `strategy/portfolio_engine.py` : 3 fonctions publiques + 3 helpers privés
- `tests/strategy/test_portfolio_engine.py` : 46-60 tests (cf §7)

**Régression à maintenir** :
- 412 tests baseline modules 1-8 + earnings → tous verts post-livraison module 9
- Coverage Phase 3b ≥ 90 % par module (tracking IDEA-009 toujours active)
- ruff propre (projet entier)

**Procédure agent obligatoire** : `workflow_phase_3b.md` avec pre-code review (#4-bis) sur les types vivants à HEAD `3c8f387`. Si conflits brief↔code surfacés, stand-by jusqu'aux arbitrages stratège, puis amendement v1.0 → v1.1 post-livraison.

---

## 10. Refactor IDEA-012 — work-item dans le même cycle

**Contexte** : modules 4-5-7 ont émis leurs events en SCREAMING_SNAKE_CASE. Module 6 livré avec `order_executed` / `order_cancelled` lower_snake_case (asymétrie). IDEA-012 ouverte pour résolution post-Phase 3b. Décision Round 2 R2-1 : **résoudre maintenant** dans le cycle module 9.

### Périmètre du refactor

1. **`strategy/types.py:363-385`** : renommer 2 valeurs dans `StateMachineEventType` Literal :
   - `"order_executed"` → `"ORDER_EXECUTED"`
   - `"order_cancelled"` → `"ORDER_CANCELLED"`

2. **`strategy/order_engine.py`** : renommer les 2 strings produits dans `evaluate_pending_order` (création de `StateMachineEvent`) :
   - `event_type="order_executed"` → `event_type="ORDER_EXECUTED"`
   - `event_type="order_cancelled"` → `event_type="ORDER_CANCELLED"`

3. **`tests/strategy/test_order_engine.py`** : remplacer toutes les occurrences des 2 strings dans assertions :
   - Recherche : `"order_executed"` et `"order_cancelled"`
   - Substitution : version SCREAMING

4. **Vérification non-régression** : 29 tests module 6 + 412 tests baseline → tous verts.

### Estimation refactor

- Lignes touchées : ~30-50 (rename mécanique)
- Risque : très faible (rename pur, pas de changement sémantique)
- Tests à ajouter (§7 Section 7) : 3-5 tests structuraux pour vérifier que les nouvelles valeurs sont bien présentes et qu'aucune lower_snake ne reste

### Conséquences downstream

- **Module 7 corporate_actions** : aucune (consomme déjà SCREAMING_SNAKE)
- **Module 8 trade_log** : possible adaptation si du code matche par chaîne literal exacte sur `"order_executed"` ou `"order_cancelled"`. À vérifier en pre-code review (#4-bis).
- **Module 9 portfolio_engine** : aucune (utilise `ORDER_ACCEPTED` / `ORDER_REJECTED`, distincts).

### Statut IDEA-012

À fermer dans le commit module 9 :
- `IDEAS.md` : marquer IDEA-012 CLOSED avec référence au commit module 9
- `phase_3b_handoff_module_9.md` (à co-rédiger fin de phase 3b module 9) : documenter la résolution

---

*Brief généré conjointement par Claude Strategist et Jean-Yves le 4 mai 2026. v1.0 lock après validation des 16 questions Round 1 (POR-Q1..Q16) + 8 questions Round 2 (R2-1..R2-8) + DEC-A `Signal/build_pending_orders` + refactor IDEA-012. Cohérence brief ↔ code livré HEAD `3c8f387` vérifiée via grep #4-bis snapshot Round 2. Procédure `workflow_phase_3b.md` obligatoire en pre-code agent. Amendement v1.1 post-livraison si conflits surfacés.*
