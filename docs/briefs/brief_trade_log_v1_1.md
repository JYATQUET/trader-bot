# Brief implémentation — `strategy/trade_log.py` (v1.1)

**Module** : `strategy/trade_log.py`
**Phase** : 3b — module 8 (sérialisation `TradeEvent` finale + construction `TradeRecord`)
**Source spec** : `docs/state_machine_design.md` §4 (logging) + §5 (TradeRecord) + `docs/reporting_design.md` §5 (JSON raw format) + ce brief
**Tests cibles** : `tests/strategy/test_trade_log.py`
**Coverage cible** : ≥ 90 %
**Dépendances code** :
- `strategy/types.py` (extension : `TradeRecord`, `TradeEvent`, `ExitLeg`, `SplitEvent`, `BuildResult`, extensions `StateMachineEventType` +1 valeur, `ExitActionReason` +1 valeur, nouveau `TradeRecordExitReason` Literal)
- `strategy/state_machine.py` (lecture `Phase` enum)
- `strategy/regimes.py` (lecture `Regime` type)
- `uuid` (stdlib, génération `event_id`)
- `json` (stdlib, sérialisation JSONL)
- `datetime.date` (stdlib)
- `dataclasses` (stdlib)

**Pas de dépendance sur** : `strategy/order_engine.py`, `strategy/exit_engine.py`, `strategy/corporate_actions.py` (consomme uniquement les types qu'ils produisent), `data/*`, `backtest/*`.

**Auteurs spec** : Claude Strategist + Jean-Yves
**Date lock v1.0** : 4 mai 2026
**Date amendement v1.1** : 4 mai 2026 (corrections post-pre-code review Appendix A)
**HEAD attendu agent** : `aeb5213` (374 tests verts, modules 1-7 + earnings + work-item)

---

## Changelog v1.0 → v1.1

Corrections appliquées suite à pre-code review de l'agent (procédure `workflow_phase_3b.md`, engagement #4-bis renforcé). Aucune décision TL-Q1..Q10 ou TL-S1..S7 modifiée. Le brief v1.1 est le source design de référence.

### A.2 — Clés payload `REGIME_ENTERED` / `REGIME_CHANGED` corrigées

**Constat audit `exit_engine.py:382-409`** :

```python
StateMachineEvent(event_type="REGIME_ENTERED",
                  payload={"regime": regime.value, "mental_stop": mental_stop})

StateMachineEvent(event_type="REGIME_CHANGED",
                  payload={"from": current_regime.value, "to": new_regime.value})
```

Clés réelles :
- `REGIME_ENTERED.payload["regime"]` (pas `"to_regime"`)
- `REGIME_CHANGED.payload["to"]` et `["from"]` (pas `"to_regime"`)

**Impact** : §4.9 `_derive_regime_info` réécrite. Lecture par `event_type` (pas de fallback générique). Plus de `KeyError` defensif puisque les clés sont déterministes par event_type.

### A.5 — `ticker` et `ohlcv_date` absents 10/16 payloads modules 4-5

**Constat audit exhaustif** : 6/16 event_types (modules 6-7) ont `ticker` + `ohlcv_date` dans leur payload. **10/16** (modules 4-5) ne les ont pas (`R1_HIT`, `BE_TRAVERSED`, `R2_HIT`, `STOP_PHYSICAL_PLACED`, `STOP_PHYSICAL_UPDATED`, `EXIT_STOP_PHYSICAL`, `REGIME_ENTERED`, `REGIME_CHANGED`, `MENTAL_STOP_UPDATED`, `EXIT_DORMANT`).

Le brief v1.0 §4.2 assumait implicitement la convention `ohlcv_date` posée par modules 6-7 comme universelle. Faux : la convention est née modules 6-7, jamais rétrofittée modules 4-5.

**Arbitrage Option A1-bis** (recommandation agent acceptée) :
- Ajout du paramètre `event_dates: tuple[date, ...]` à `build_trade_record(...)`, aligné avec `events` (1-pour-1, même longueur, même ordre).
- Le runner (module 11) connaît trivialement la date de chaque event puisqu'il les accumule au fil des bars.
- `ticker` est lifté depuis `order.ticker` (constant pour la vie du trade par construction PendingOrder).
- `_enrich_event(...)` reçoit en argument `evt_date` et `ticker` — **ne lit jamais** `evt.payload["ohlcv_date"]` ni `evt.payload["ticker"]` (cohérence inter-modules garantie).
- Pre-condition : `len(events) == len(event_dates)` (garde-fou en début de `build_trade_record`).

**Symétrie API** : pattern identique à `exit_actions: tuple[tuple[ExitAction, date], ...]` lockée TL-Q8. Le runner injecte les dates explicitement dans les deux cas.

**Justification Option B rejetée** : rétrofit modules 4-5 pour ajouter `ticker`+`ohlcv_date` dans tous les payloads aurait touché 18+ sites + cassé ~92 tests modules 4-5. Politique Phase 3b stricte : fidélité au code livré.

**Impact sections amendées** : §3.4 (signature `build_trade_record`), §3.5 (signatures `_enrich_event`, `_build_*_record`), §4.1, §4.2, §6.2 (test 33-bis garde-fou longueurs).

### Notes méta

- **A.1, A.3, A.4** : confirmées par audit, **aucun changement v1.0 → v1.1** sur ces points.
- Le code livré (commit à venir) suit la v1.1.
- **Failure cause-racine engagement #4-bis Round 1+2** : j'avais flaggé la nécessité de vérifier les payloads regime (A.2) sans réaliser que la même vérification s'imposait sur l'universalité de la convention `ohlcv_date` (A.5). Cette double-vérification est maintenant un point d'attention permanent à intégrer aux briefs futurs touchant la sérialisation cross-modules.

---

## 1. Objectif

Implémenter la **couche de sérialisation finale** consommée par le runner backtest (module 11) à la fermeture de chaque trade (`state.phase == Phase.CLOSED` ou trade encore ouvert au dernier jour du backtest).

**Contrats fonctionnels** :

1. Module **pur** : pas d'I/O fichier, pas de logging, pas de mémoire entre appels. La sérialisation produit des **strings**.
2. Module **single-call** : `build_trade_record(...)` reçoit toutes les informations d'un trade en une fois.
3. **Lossless serialization** : le `TradeEvent` enrichi conserve intégralement le `payload` original du `StateMachineEvent` source.
4. **CANCELLED & EXECUTED unifiés** : une seule fonction publique gère les deux cas.
5. **Indépendance event ↔ trade** : le runner agrège côté lui (TL-Q5).
6. **Cohérence v1.1** : module 8 ne lit jamais les clés `ticker` / `ohlcv_date` dans les payloads d'events (résolution A.5). Tout est injecté explicitement par le runner.

**Out-of-scope V1** : filtrage MEDIUM/DEBUG, streaming temps réel, schema versioning, file I/O (module 12).

---

## 2. Décisions verrouillées (TL-Q1 → TL-Q10 + TL-S1 → TL-S7)

(récap rapide — détail conservé v1.0 inchangé)

| ID | Décision | Statut v1.1 |
|---|---|---|
| **TL-Q1** | API functional pure | Inchangé |
| **TL-Q2** | Pas d'I/O fichier dans module 8 | Inchangé |
| **TL-Q3** | Signature single-call, runner agrège | Inchangé (signature étendue v1.1 pour event_dates, cf §3.4) |
| **TL-Q4** | `trade_id` généré par runner, passé en arg | Inchangé |
| **TL-Q5** | Corrélation event ↔ trade gérée par runner | Inchangé |
| **TL-Q6** | Naming lowercase strict | Inchangé |
| **TL-Q7** | `TradeEvent` enrichi à la sérialisation | Inchangé (mais `_enrich_event` ne lit plus payload pour ticker/date — A.5) |
| **TL-Q8** | `ExitLeg` reconstruit depuis paires `(ExitAction, date)` | Inchangé |
| **TL-Q9** | `events` séparés du record | Inchangé |
| **TL-Q10** | `exit_reason` 1-pour-1 brut | Inchangé |
| **TL-S1** | Surface 4 nouveaux types + extensions | Inchangé |
| **TL-S2** | Formules pnl | Inchangé |
| **TL-S3** | Algorithmes dérivation | `_derive_regime_info` réécrite v1.1 (A.2) |
| **TL-S4** | Event END_OF_BACKTEST | Inchangé |
| **TL-S5** | Pseudo-code build_trade_record | `_enrich_event` signature étendue v1.1 (A.5) |
| **TL-S6** | Plan tests ~30 | +1 test garde-fou longueur events/event_dates |
| **TL-S7** | 4 open questions pre-code | **RÉSOLUES** (A.1/A.3/A.4 confirmés, A.2/A.5 amendés) |

---

## 3. Types et API

### 3.1 Nouveaux types `strategy/types.py`

(inchangés v1.0 — voir brief v1.0 §3.1 ou réécrits ici intégralement pour auto-suffisance)

```python
@dataclass(frozen=True, slots=True)
class ExitLeg:
    """Une sortie partielle ou totale de position."""
    leg_date: date
    price: float
    qty: int
    reason: ExitActionReason


@dataclass(frozen=True, slots=True)
class SplitEvent:
    """Trace d'un split appliqué pendant la vie du trade."""
    split_date: date
    ratio: float
    qty_old: int
    qty_new: int


@dataclass(frozen=True, slots=True)
class TradeEvent:
    """Enriched StateMachineEvent for serialization. Built by trade_log.

    v1.1: ticker et timestamp sont injectés explicitement par le caller (A.5).
    Le payload original est conservé intact pour lossless roundtrip.
    """
    event_id: str               # uuid4 string, généré au build
    trade_id: str               # parent trade, injecté par caller
    ticker: str                 # injecté par caller (depuis order.ticker)
    timestamp: date             # injecté par caller (depuis event_dates)
    event_type: StateMachineEventType
    payload: dict[str, Any]     # = StateMachineEvent.payload (intégralement conservé)


@dataclass(frozen=True, slots=True)
class TradeRecord:
    # Identité
    trade_id: str
    ticker: str
    # Timing
    signal_date: date
    breakout_date: date
    entry_date: date | None
    exit_date: date | None
    duration_days: int | None
    duration_weeks: int | None
    # Niveaux figés
    entry_price: float | None
    stop_initial: float | None
    r_initial: float | None
    qty_initial: int | None
    target_r1: float | None
    target_r2: float | None
    # Niveaux pré-execution
    entry_max: float
    pivot: float
    # Sortie
    exit_price_avg: float | None
    exits: tuple[ExitLeg, ...]
    # Performance
    pnl_r: float
    pnl_dollars: float
    pnl_eur: float
    pnl_pct: float
    # Trajectoire
    max_phase_reached: Phase | None
    final_regime: Regime | None
    n_regime_changes: int
    # Reason
    exit_reason: TradeRecordExitReason
    # Corporate
    splits_applied: tuple[SplitEvent, ...]
    # Référence events
    event_ids: tuple[str, ...]
    # Score & meta
    score_at_signal: float
    risk_budget_eur: float
    fx_rate_usd_per_eur: float


@dataclass(frozen=True, slots=True)
class BuildResult:
    record: TradeRecord
    events: tuple[TradeEvent, ...]
```

### 3.2 Extensions `strategy/types.py`

```python
StateMachineEventType = Literal[
    # Existantes 16 valeurs (post-aeb5213, audit confirmé A.1) :
    # Module 4 (state_machine, SCREAMING_SNAKE × 6) :
    "R1_HIT", "BE_TRAVERSED", "R2_HIT",
    "STOP_PHYSICAL_PLACED", "STOP_PHYSICAL_UPDATED", "EXIT_STOP_PHYSICAL",
    # Module 5 (exit_engine, SCREAMING_SNAKE × 4) :
    "REGIME_ENTERED", "REGIME_CHANGED",
    "MENTAL_STOP_UPDATED", "EXIT_DORMANT",
    # Module 6 (order_engine, lower_snake × 2 — IDEA-012) :
    "order_executed", "order_cancelled",
    # Module 7 (corporate_actions, SCREAMING_SNAKE × 4) :
    "SPLIT_APPLIED", "FORCED_EXIT_EARNINGS",
    "FORCED_EXIT_DELISTED", "DIVIDEND_RECORDED",

    # NEW module 8 (1 valeur, SCREAMING_SNAKE cohérent majorité) :
    "END_OF_BACKTEST",
]


ExitActionReason = Literal[
    # Existantes 7 valeurs :
    "STOP_PHYSICAL", "GAP_DOWN", "GAP_UP", "TARGET", "DORMANT",
    "FORCED_EARNINGS", "FORCED_DELISTED",

    # NEW module 8 (1 valeur, symétrie FORCED_*) :
    "END_OF_BACKTEST",
]


TradeRecordExitReason = Literal[
    "CANCELLED_GAP", "CANCELLED_INVALID_ENTRY_MAX", "CANCELLED_NO_DATA",
    "CANCELLED_INVALID_R", "CANCELLED_QTY_ZERO",
    "STOP_PHYSICAL", "GAP_DOWN", "GAP_UP", "TARGET", "DORMANT",
    "FORCED_EARNINGS", "FORCED_DELISTED",
    "END_OF_BACKTEST",
]
```

**17 valeurs** `StateMachineEventType` post-module 8 (16 existantes + END_OF_BACKTEST).
**8 valeurs** `ExitActionReason` post-module 8.
**13 valeurs** `TradeRecordExitReason`.

### 3.3 Payload event `END_OF_BACKTEST` (émis par runner, lu par module 8)

⚠️ v1.1 : `ohlcv_date` et `ticker` doivent **figurer dans le payload** par cohérence avec modules 6-7 ET être injectés via `event_dates` (double présence acceptée car le payload est lossless conservé). En pratique le runner met les deux. Module 8 lit uniquement `event_dates` injecté.

```python
{
    "ohlcv_date": last_backtest_date,           # convention modules 6-7
    "ticker": ctx.ticker,
    "exit_price": last_close,
    "qty_exited": state.qty,
    "phase_at_exit": state.phase.name,
    "reason": "END_OF_BACKTEST",
}
```

### 3.4 Signature publique (AMENDÉE v1.1 — A.5)

```python
def build_trade_record(
    order: PendingOrder,
    ctx: TradeContext | None,
    final_state: TradeState | None,
    events: tuple[StateMachineEvent, ...],
    event_dates: tuple[date, ...],                          # NEW v1.1 (A.5)
    exit_actions: tuple[tuple[ExitAction, date], ...],
    trade_id: str,
    cancellation_reason: CancellationReason | None = None,
) -> BuildResult:
    """Build a TradeRecord and enriched events from a closed trade's lifecycle.

    Arguments:
        order: PendingOrder original.
        ctx: TradeContext figé à l'entrée. None si CANCELLED.
        final_state: TradeState au moment de la clôture. None si CANCELLED.
        events: tous les StateMachineEvents accumulés par le runner pour ce trade,
            ordre chronologique.
        event_dates: dates des events, alignées 1-pour-1 avec events.
            Le runner injecte la date du bar courant à chaque event accumulé.
            Cette injection est nécessaire car 10/16 event_types (modules 4-5) n'ont
            pas de clé "ohlcv_date" dans leur payload (résolution A.5 v1.1).
        exit_actions: paires (ExitAction, date d'exécution).
        trade_id: uuid4 string généré par runner.
        cancellation_reason: motif si CANCELLED. None si EXECUTED.

    Returns:
        BuildResult avec record (TradeRecord) et events (tuple[TradeEvent, ...]).

    Pre:
        - trade_id is uuid4 string.
        - events ordered chronologically.
        - len(events) == len(event_dates) (garde-fou v1.1).
        - cancellation_reason is not None iff (ctx is None and final_state is None).
        - if EXECUTED: at least one ExitAction in exit_actions OR last event is END_OF_BACKTEST.

    Post:
        - len(result.events) == len(events).
        - result.record.event_ids has same length and same order as result.events.
        - result.record is fully frozen.

    Raises:
        ValueError: if len(events) != len(event_dates).
        ValueError: if EXECUTED with empty exit_actions and no END_OF_BACKTEST.
        AssertionError: if cancellation_reason inconsistency with ctx/final_state.
    """
    ...


def serialize_record_jsonl(record: TradeRecord) -> str:
    """Serialize a TradeRecord to a single JSONL line. Date → ISO. Phase/Regime → .name. NaN → null."""
    ...


def serialize_event_jsonl(event: TradeEvent) -> str:
    """Serialize a TradeEvent to a single JSONL line. Same conventions as record."""
    ...
```

### 3.5 Helpers privés (AMENDÉS v1.1 — A.5)

```python
def _build_cancelled_record(
    order: PendingOrder,
    trade_id: str,
    cancellation_reason: CancellationReason,
    enriched_events: tuple[TradeEvent, ...],
) -> TradeRecord:
    ...


def _build_executed_record(
    order: PendingOrder,
    ctx: TradeContext,
    final_state: TradeState,
    events: tuple[StateMachineEvent, ...],
    exit_actions: tuple[tuple[ExitAction, date], ...],
    trade_id: str,
    enriched_events: tuple[TradeEvent, ...],
) -> TradeRecord:
    """Build a TradeRecord for EXECUTED. Note: events sans event_dates ici car
    déjà enrichis dans enriched_events (ticker/timestamp liftés).
    """
    ...


def _enrich_event(                              # AMENDÉE v1.1 — 4 args
    evt: StateMachineEvent,
    evt_date: date,                             # NEW v1.1 : injecté par caller
    trade_id: str,
    ticker: str,                                # NEW v1.1 : injecté par caller (= order.ticker)
) -> TradeEvent:
    """Lift StateMachineEvent to TradeEvent.

    v1.1: ticker et timestamp injectés explicitement, NE LIT JAMAIS le payload pour
    ces deux champs (résolution A.5). Le payload original est conservé intact.
    """
    ...


def _compute_pnl(
    ctx: TradeContext,
    exits: tuple[ExitLeg, ...],
    fx_rate: float,
) -> tuple[float, float, float, float]:
    ...


def _compute_duration_days(entry_date: date, exits: tuple[ExitLeg, ...]) -> int | None: ...
def _compute_duration_weeks(entry_date: date, exits: tuple[ExitLeg, ...]) -> int | None: ...
def _compute_weighted_avg(exits: tuple[ExitLeg, ...]) -> float | None: ...
def _derive_max_phase(events: tuple[StateMachineEvent, ...]) -> Phase | None: ...

def _derive_regime_info(                        # AMENDÉE v1.1 — A.2
    events: tuple[StateMachineEvent, ...],
) -> tuple[Regime | None, int]:
    """Return (final_regime, n_regime_changes).

    v1.1: lecture par event_type des clés réelles du code livré (A.2):
    - REGIME_ENTERED.payload["regime"] (StrEnum value)
    - REGIME_CHANGED.payload["to"] (StrEnum value)
    """
    ...

def _derive_exit_reason(...) -> TradeRecordExitReason: ...
def _derive_splits(events: tuple[StateMachineEvent, ...]) -> tuple[SplitEvent, ...]: ...


# Constante de rang pour _derive_max_phase
_PHASE_RANK: dict[Phase, int] = {
    Phase.OPEN_RISK: 0,
    Phase.OPEN_HALF_BE: 1,
    Phase.OPEN_HALF_BE_PHYSICAL: 2,
    Phase.OPEN_FREE: 3,
    Phase.TRAILING: 4,
}
```

---

## 4. Pseudo-code

### 4.1 `build_trade_record` (AMENDÉ v1.1)

```python
def build_trade_record(
    order: PendingOrder,
    ctx: TradeContext | None,
    final_state: TradeState | None,
    events: tuple[StateMachineEvent, ...],
    event_dates: tuple[date, ...],
    exit_actions: tuple[tuple[ExitAction, date], ...],
    trade_id: str,
    cancellation_reason: CancellationReason | None = None,
) -> BuildResult:
    # ── Garde-fou v1.1 (A.5) ───────────────────────────────────────
    if len(events) != len(event_dates):
        raise ValueError(
            f"events and event_dates must have same length. "
            f"Got len(events)={len(events)}, len(event_dates)={len(event_dates)}."
        )

    # ── Step 1: Enrichissement events ──────────────────────────────
    # v1.1: ticker depuis order.ticker (constant trade-life), timestamp depuis event_dates
    enriched_events = tuple(
        _enrich_event(evt, evt_date, trade_id, order.ticker)
        for evt, evt_date in zip(events, event_dates, strict=True)
    )

    # ── Step 2: Dispatch CANCELLED ──
    if cancellation_reason is not None:
        assert ctx is None and final_state is None, \
            "cancellation_reason set but ctx/final_state non-None"
        record = _build_cancelled_record(
            order, trade_id, cancellation_reason, enriched_events
        )
        return BuildResult(record=record, events=enriched_events)

    # ── Step 3: Dispatch EXECUTED ──
    assert ctx is not None and final_state is not None, \
        "EXECUTED path requires ctx and final_state non-None"
    record = _build_executed_record(
        order, ctx, final_state, events, exit_actions, trade_id, enriched_events
    )
    return BuildResult(record=record, events=enriched_events)
```

### 4.2 `_enrich_event` (AMENDÉE v1.1 — A.5)

```python
def _enrich_event(
    evt: StateMachineEvent,
    evt_date: date,
    trade_id: str,
    ticker: str,
) -> TradeEvent:
    """Lift StateMachineEvent to TradeEvent with explicitly injected ticker and timestamp.

    v1.1: NE LIT JAMAIS evt.payload["ticker"] ni evt.payload["ohlcv_date"] (A.5).
    Ces clés peuvent être absentes dans 10/16 event_types (modules 4-5).
    Le payload original est conservé intact (lossless roundtrip).
    """
    return TradeEvent(
        event_id=str(uuid.uuid4()),
        trade_id=trade_id,
        ticker=ticker,
        timestamp=evt_date,
        event_type=evt.event_type,
        payload=evt.payload,  # référence partagée (immutabilité de fait Phase 3b)
    )
```

### 4.3 `_build_cancelled_record` (inchangé v1.0)

(Voir brief v1.0 §4.3 pour le corps intégral. Aucun changement v1.1.)

```python
def _build_cancelled_record(order, trade_id, cancellation_reason, enriched_events):
    return TradeRecord(
        trade_id=trade_id,
        ticker=order.ticker,
        signal_date=order.signal_date,
        breakout_date=order.breakout_date,
        entry_date=None,
        exit_date=None,
        duration_days=None,
        duration_weeks=None,
        entry_price=None,
        stop_initial=None,
        r_initial=None,
        qty_initial=None,
        target_r1=None,
        target_r2=None,
        entry_max=order.entry_max,
        pivot=order.pivot,
        exit_price_avg=None,
        exits=(),
        pnl_r=0.0,
        pnl_dollars=0.0,
        pnl_eur=0.0,
        pnl_pct=0.0,
        max_phase_reached=None,
        final_regime=None,
        n_regime_changes=0,
        exit_reason=cancellation_reason,
        splits_applied=(),
        event_ids=tuple(e.event_id for e in enriched_events),
        score_at_signal=order.score,
        risk_budget_eur=order.risk_budget_eur,
        fx_rate_usd_per_eur=order.fx_rate_usd_per_eur,
    )
```

### 4.4 `_build_executed_record` (inchangé v1.0)

(Voir brief v1.0 §4.4 pour le corps intégral. Aucun changement v1.1.)

```python
def _build_executed_record(order, ctx, final_state, events, exit_actions,
                           trade_id, enriched_events):
    exits = tuple(
        ExitLeg(leg_date=d, price=action.execution_price,
                qty=action.qty, reason=action.reason)
        for action, d in exit_actions
    )

    if not exits:
        raise ValueError(
            f"Trade {trade_id} EXECUTED but exit_actions empty. "
            f"Runner must provide at least 1 ExitAction or END_OF_BACKTEST."
        )

    pnl_dollars, pnl_eur, pnl_r, pnl_pct = _compute_pnl(
        ctx, exits, order.fx_rate_usd_per_eur
    )
    final_regime, n_changes = _derive_regime_info(events)

    return TradeRecord(
        trade_id=trade_id,
        ticker=ctx.ticker,
        signal_date=order.signal_date,
        breakout_date=order.breakout_date,
        entry_date=ctx.entry_date,
        exit_date=exits[-1].leg_date,
        duration_days=_compute_duration_days(ctx.entry_date, exits),
        duration_weeks=_compute_duration_weeks(ctx.entry_date, exits),
        entry_price=ctx.entry_price,
        stop_initial=ctx.stop_initial,
        r_initial=ctx.r_initial,
        qty_initial=ctx.qty_initial,
        target_r1=ctx.target_r1,
        target_r2=ctx.target_r2,
        entry_max=order.entry_max,
        pivot=order.pivot,
        exit_price_avg=_compute_weighted_avg(exits),
        exits=exits,
        pnl_r=pnl_r,
        pnl_dollars=pnl_dollars,
        pnl_eur=pnl_eur,
        pnl_pct=pnl_pct,
        max_phase_reached=_derive_max_phase(events),
        final_regime=final_regime,
        n_regime_changes=n_changes,
        exit_reason=_derive_exit_reason(None, exit_actions, events),
        splits_applied=_derive_splits(events),
        event_ids=tuple(e.event_id for e in enriched_events),
        score_at_signal=order.score,
        risk_budget_eur=order.risk_budget_eur,
        fx_rate_usd_per_eur=order.fx_rate_usd_per_eur,
    )
```

### 4.5 `_compute_pnl` (inchangé v1.0)

```python
def _compute_pnl(ctx, exits, fx_rate):
    if not exits:
        return (0.0, 0.0, 0.0, 0.0)
    pnl_dollars = sum((leg.price - ctx.entry_price) * leg.qty for leg in exits)
    pnl_eur = pnl_dollars / fx_rate
    pnl_r = pnl_dollars / (ctx.r_initial * ctx.qty_initial)
    pnl_pct = pnl_dollars / (ctx.entry_price * ctx.qty_initial)
    return (pnl_dollars, pnl_eur, pnl_r, pnl_pct)
```

### 4.6 — 4.7 `_compute_weighted_avg`, `_compute_duration_*` (inchangés v1.0)

```python
def _compute_weighted_avg(exits):
    if not exits:
        return None
    total_qty = sum(leg.qty for leg in exits)
    if total_qty == 0:
        return None
    return sum(leg.price * leg.qty for leg in exits) / total_qty


def _compute_duration_days(entry_date, exits):
    if not exits:
        return None
    return (exits[-1].leg_date - entry_date).days


def _compute_duration_weeks(entry_date, exits):
    days = _compute_duration_days(entry_date, exits)
    return None if days is None else days // 5
```

### 4.8 `_derive_max_phase` (inchangé v1.0 — confirmé A.3)

```python
def _derive_max_phase(events):
    """Mapping confirmé verbatim post-pre-code (A.3)."""
    transitions: dict[str, Phase] = {
        "order_executed": Phase.OPEN_RISK,           # P0 (module 6, lower_snake)
        "R1_HIT": Phase.OPEN_HALF_BE,                # P1 (module 4)
        "BE_TRAVERSED": Phase.OPEN_HALF_BE_PHYSICAL, # P2 (module 4)
        "R2_HIT": Phase.OPEN_FREE,                   # P3 (module 4)
        "REGIME_ENTERED": Phase.TRAILING,            # P4 (module 5)
    }
    max_rank = -1
    max_phase: Phase | None = None
    for evt in events:
        candidate = transitions.get(evt.event_type)
        if candidate is None:
            continue
        rank = _PHASE_RANK[candidate]
        if rank > max_rank:
            max_rank = rank
            max_phase = candidate
    return max_phase
```

### 4.9 `_derive_regime_info` (RÉÉCRITE v1.1 — A.2)

```python
def _derive_regime_info(
    events: tuple[StateMachineEvent, ...],
) -> tuple[Regime | None, int]:
    """Return (final_regime, n_regime_changes).

    v1.1 — A.2: lecture par event_type des clés réelles du code livré:
    - REGIME_ENTERED.payload["regime"] (StrEnum value, e.g. "STAIRS")
    - REGIME_CHANGED.payload["to"] (StrEnum value, e.g. "CLIMAX")
    - REGIME_CHANGED.payload["from"] (non utilisé ici, info disponible si besoin)
    """
    final_regime: Regime | None = None
    n_changes = 0
    for evt in events:
        if evt.event_type == "REGIME_ENTERED":
            final_regime = Regime(evt.payload["regime"])  # constructeur StrEnum par value
        elif evt.event_type == "REGIME_CHANGED":
            final_regime = Regime(evt.payload["to"])
            n_changes += 1
    return (final_regime, n_changes)
```

**Note** : `Regime(value)` (constructeur par value) marche puisque les payloads stockent `regime.value` (vérifié audit `exit_engine.py:382-409`). Pas de fallback `KeyError` nécessaire car les clés sont déterministes par event_type.

### 4.10 `_derive_exit_reason` (inchangé v1.0)

```python
def _derive_exit_reason(cancellation_reason, exit_actions, events):
    if cancellation_reason is not None:
        return cancellation_reason
    if events and events[-1].event_type == "END_OF_BACKTEST":
        return "END_OF_BACKTEST"
    if exit_actions:
        last_action, _ = exit_actions[-1]
        return last_action.reason
    raise ValueError(
        "EXECUTED trade has no exit_action and no END_OF_BACKTEST event."
    )
```

### 4.11 `_derive_splits` (inchangé v1.0)

```python
def _derive_splits(events):
    return tuple(
        SplitEvent(
            split_date=evt.payload["ohlcv_date"],
            ratio=evt.payload["ratio"],
            qty_old=evt.payload["qty_old"],
            qty_new=evt.payload["qty_new"],
        )
        for evt in events
        if evt.event_type == "SPLIT_APPLIED"
    )
```

**Note** : ici on lit `payload["ohlcv_date"]` parce que `SPLIT_APPLIED` est émis par module 7 (CA-Q18) qui inclut bien `ohlcv_date` dans son payload. Cohérent avec audit A.5 (les 6/16 events modules 6-7 ont `ohlcv_date`).

### 4.12 `serialize_record_jsonl` et `serialize_event_jsonl` (inchangés v1.0)

(Voir brief v1.0 §4.12)

---

## 5. Cas extrêmes documentés (D1-D21)

Inchangés v1.0. **Ajout v1.1** :

| ID | Description symbolique | Outcome attendu |
|---|---|---|
| **D22 (NEW v1.1)** | Garde-fou A.5 : `len(events) != len(event_dates)` | raise `ValueError` |
| **D23 (NEW v1.1)** | Trade traverse R1_HIT, BE_TRAVERSED — events sans `ohlcv_date` ni `ticker` dans payload, mais `event_dates` injecté | TradeEvent enrichi correctement, pas de KeyError |

---

## 6. Tests requis

### 6.1 Fichier `tests/strategy/test_trade_log.py`

Coverage cible ≥ 90 %. Cible : ~32 tests (~30 v1.0 + 2 v1.1).

### 6.2 Plan de tests

Tests 1-32 : voir brief v1.0 §6.2 (inchangés mais signatures fixtures `make_state_machine_event` v1.1 ne supposent plus `ohlcv_date` / `ticker` dans payload).

**Ajouts v1.1** :

| # | Cas couvert | Référence |
|---|---|---|
| 33 | Garde-fou `len(events) != len(event_dates)` raise ValueError | §4.1, A.5 |
| 34 | Trade EXECUTED nominal avec events modules 4-5 (R1_HIT, BE_TRAVERSED, REGIME_ENTERED) — payloads SANS `ohlcv_date` ni `ticker` — TradeEvent enrichi correctement via `event_dates` injecté | §4.2, A.5 |
| 35 | Régime REGIME_ENTERED avec clé `"regime"` (pas `"to_regime"`) → Regime correct | §4.9, A.2 |
| 36 | Régime REGIME_CHANGED avec clé `"to"` (pas `"to_regime"`) → Regime correct + n_changes incrémenté | §4.9, A.2 |
| 37 | `_enrich_event` ne lit JAMAIS `evt.payload["ticker"]` ni `evt.payload["ohlcv_date"]` (test introspection / mock raise sur ces clés) | §4.2, A.5 |

**Total cible** : ~37 tests (cible révisée).

### 6.3 Test integration léger (recommandé, optionnel)

Inchangé v1.0. Le test intégration doit **explicitement** utiliser des events modules 4-5 (sans `ticker`/`ohlcv_date` dans payload) pour valider que le flow `runner → trade_log` ne dépend pas de la convention `ohlcv_date` modules 6-7.

---

## 7. YAML / Config Pydantic

**Aucun.** (inchangé v1.0)

---

## 8. Critères d'acceptation revue stratège (amendés v1.1)

- [ ] TL-Q1 à TL-Q10 implémentés conformément
- [ ] TL-S1 à TL-S6 implémentés conformément (v1.1 amendée)
- [ ] **A.1, A.3, A.4 confirmés par audit code (pas de changement)**
- [ ] **A.2 amendée v1.1 : `_derive_regime_info` lit `"regime"` (REGIME_ENTERED) et `"to"` (REGIME_CHANGED), pas `"to_regime"`**
- [ ] **A.5 amendée v1.1 : `event_dates: tuple[date, ...]` ajouté à `build_trade_record`, `_enrich_event` reçoit `evt_date` et `ticker` en arguments, NE LIT JAMAIS le payload pour ces deux champs**
- [ ] Garde-fou `len(events) == len(event_dates)` testé (test 33)
- [ ] `TradeRecord`, `TradeEvent`, `ExitLeg`, `SplitEvent`, `BuildResult` ajoutés à `strategy/types.py` avec `frozen=True, slots=True`
- [ ] `TradeRecordExitReason` Literal ajouté (13 valeurs)
- [ ] `StateMachineEventType` étendu avec `"END_OF_BACKTEST"` (17 valeurs total post-module 8)
- [ ] `ExitActionReason` étendu avec `"END_OF_BACKTEST"` (8 valeurs total)
- [ ] Signature `build_trade_record(...)` strictement conforme §3.4 v1.1 (8 paramètres : 7 positionnels + 1 keyword optionnel)
- [ ] Signature `_enrich_event(evt, evt_date, trade_id, ticker)` strictement conforme §3.5 v1.1 (4 paramètres)
- [ ] Module pur : aucun import de `logging`, aucun I/O fichier, aucun `print`, aucune side effect
- [ ] CANCELLED record : tous les champs trade-life à `None`, `exits = ()`, `pnl_* = 0.0`, `n_regime_changes = 0`, `splits_applied = ()`
- [ ] EXECUTED record : `exits` non-vide, raise `ValueError` si vide
- [ ] `event_ids` tuple a même longueur et même ordre que `BuildResult.events`
- [ ] Sérialisation JSONL : `date` → ISO 8601, `Phase`/`Regime` → `.name`, NaN → null, tuples → arrays
- [ ] Roundtrip JSON parseable
- [ ] ~37 tests présents et verts (32 v1.0 + 5 v1.1)
- [ ] 374 tests Phase 3b modules 1-7 + earnings toujours verts (zéro régression)
- [ ] Coverage `trade_log.py` ≥ 90 %
- [ ] `ruff check` propre
- [ ] Naming Python lowercase strict

---

## 9. Glossaire types (engagement #3 — exhaustif)

(inchangé v1.0 — voir brief v1.0 §9)

---

## 10. Notes de relecture (engagements #4, #4-bis)

### Engagement #4 — Cohérence interne brief v1.1

**Vérification signatures ↔ pseudo-code §4 v1.1** :
- `build_trade_record(...)` v1.1 : 8 args (ajout `event_dates`), retourne `BuildResult`. Cohérent §3.4 v1.1 et §4.1 v1.1.
- `_enrich_event(evt, evt_date, trade_id, ticker)` v1.1 : 4 args (vs 2 en v1.0), retourne `TradeEvent`. Cohérent §3.5 v1.1 et §4.2 v1.1.
- `_derive_regime_info(events)` v1.1 : 1 arg (inchangé), retourne `(Regime | None, int)`. Logique réécrite §4.9 v1.1 — lecture par `event_type` des clés `"regime"` / `"to"`.
- Toutes autres signatures et logiques inchangées v1.0.

### Engagement #4-bis renforcée v1.1

**Conflits surfacés en pre-code review et arbitrés** :

- **A.2** : clé `"regime"` (REGIME_ENTERED) et `"to"` (REGIME_CHANGED), pas `"to_regime"` comme assumé brief v1.0 §4.9. Procédure standard : agent en stand-by, surface du conflit, arbitrage stratège, brief amendé v1.1.
- **A.5** : `ticker` et `ohlcv_date` absents 10/16 payloads modules 4-5. Brief v1.0 assumait implicitement la convention `ohlcv_date` comme universelle (héritée modules 6-7). Audit exhaustif a révélé l'asymétrie. Option A1-bis adoptée : injection explicite `event_dates` côté runner + `ticker` depuis `order.ticker`.

**Politique systématique Phase 3b confirmée** : fidélité au code livré, jamais l'inverse. Identique précédents modules 6 (`r1/r2 → target_r1/target_r2`) et 7 (`ExitAction(qty, execution_price, reason)` sans `date`).

**Cause-racine failure stratège v1.0** : la convention `ohlcv_date` posée par modules 6-7 a été lue dans les briefs récents (corporate_actions, earnings) et tacitement projetée comme universelle. Pre-code review #4-bis du Round 1+2 stratège a flaggé A.2 (REGIME payload) mais pas A.5 (universalité ohlcv_date) — la même classe de vérification s'imposait pourtant.

**Amélioration Round 5+** : pour tout module futur consommant des events cross-modules, audit exhaustif des **payloads par event_type** dès Round 1 (au-delà du seul typage StateMachineEvent).

---

## 11. Estimation et ressources

**Estimation v1.1 (post-amendements)** : 5-8 échanges agent (inchangé fourchette v1.0). Module simple, builder pur. Les amendements A.2 + A.5 ne complexifient pas significativement l'implémentation.

**Modules consommés (lecture seule)** :
- `strategy/types.py` : `PendingOrder`, `TradeContext`, `TradeState`, `Phase`, `Regime`, `StateMachineEvent`, `StateMachineEventType`, `ExitAction`, `ExitActionReason`, `CancellationReason`

**Modules à étendre** :
- `strategy/types.py` : ajout de `ExitLeg`, `SplitEvent`, `TradeEvent`, `TradeRecord`, `BuildResult`, `TradeRecordExitReason`, extension `StateMachineEventType` (+1 = 17 total), extension `ExitActionReason` (+1 = 8 total)

**Module à créer** :
- `strategy/trade_log.py` : 3 publics + 11 privés + 1 constante (signatures v1.1)
- `tests/strategy/test_trade_log.py` : ~37 tests

**Tests régression** : 374 tests Phase 3b modules 1-7 + earnings doivent rester verts. Cible post-livraison : ~411 tests (374 + 37).

---

## Appendix A — Open questions arbitrées en pre-code review (engagement #4-bis renforcé)

### A.1 — Liste exhaustive `StateMachineEventType` post-`aeb5213` ✅ CONFIRMÉ

Audit code livré : 16 valeurs total. Détail :
- Module 4 : `R1_HIT`, `BE_TRAVERSED`, `R2_HIT`, `STOP_PHYSICAL_PLACED`, `STOP_PHYSICAL_UPDATED`, `EXIT_STOP_PHYSICAL` (6, SCREAMING_SNAKE)
- Module 5 : `REGIME_ENTERED`, `REGIME_CHANGED`, `MENTAL_STOP_UPDATED`, `EXIT_DORMANT` (4, SCREAMING_SNAKE)
- Module 6 : `order_executed`, `order_cancelled` (2, lower_snake — IDEA-012 ouverte)
- Module 7 : `SPLIT_APPLIED`, `FORCED_EXIT_EARNINGS`, `FORCED_EXIT_DELISTED`, `DIVIDEND_RECORDED` (4, SCREAMING_SNAKE)

**Module 8** ajoute `END_OF_BACKTEST` en SCREAMING_SNAKE (cohérent majorité 14/16). Total post-module 8 : **17 valeurs**.

Aucun arbitrage requis.

### A.2 — Clés payload `REGIME_ENTERED` / `REGIME_CHANGED` ✅ AMENDÉ v1.1

Audit `exit_engine.py:382-409` :
- `REGIME_ENTERED.payload` = `{"regime": <value>, "mental_stop": <value>}`
- `REGIME_CHANGED.payload` = `{"from": <value>, "to": <value>}`

Brief v1.0 §4.9 supposait `"to_regime"` avec fallback `"regime"`. Faux pour REGIME_CHANGED.

**Résolution** : `_derive_regime_info` réécrite §4.9 v1.1 — lecture par `event_type` des clés réelles. Pas de fallback générique.

### A.3 — Naming `R1_HIT` / `BE_TRAVERSED` / `R2_HIT` ✅ CONFIRMÉ

Audit `state_machine.py` : noms verbatim présents et utilisés. Mapping `_derive_max_phase` brief v1.0 §4.8 reste valide.

Aucun arbitrage requis.

### A.4 — `Phase.PENDING` ✅ CONFIRMÉ ABSENT

Audit `types.py:271-276` : `Phase` enum a 6 valeurs (`OPEN_RISK`, `OPEN_HALF_BE`, `OPEN_HALF_BE_PHYSICAL`, `OPEN_FREE`, `TRAILING`, `CLOSED`). Pas de PENDING.

Décision brief (`max_phase_reached = None` si CANCELLED) conforme code livré. Aucun arbitrage requis.

### A.5 — `ticker` / `ohlcv_date` absents 10/16 payloads ✅ AMENDÉ v1.1

Audit exhaustif des payloads par event_type :

| Event type | Module | ticker | ohlcv_date |
|---|---|---|---|
| R1_HIT, R2_HIT, BE_TRAVERSED, STOP_PHYSICAL_PLACED, STOP_PHYSICAL_UPDATED, EXIT_STOP_PHYSICAL | 4 | ❌ | ❌ |
| REGIME_ENTERED, REGIME_CHANGED, MENTAL_STOP_UPDATED, EXIT_DORMANT | 5 | ❌ | ❌ |
| order_executed, order_cancelled | 6 | ✓ | ✓ |
| SPLIT_APPLIED, FORCED_EXIT_EARNINGS, FORCED_EXIT_DELISTED, DIVIDEND_RECORDED | 7 | ✓ | ✓ |

Brief v1.0 §4.2 assumait implicitement `ticker` + `ohlcv_date` universels.

**Résolution Option A1-bis** :
- Ajout paramètre `event_dates: tuple[date, ...]` à `build_trade_record(...)` (aligné 1-pour-1 avec `events`).
- `_enrich_event(evt, evt_date, trade_id, ticker)` reçoit les deux fields explicitement, NE LIT JAMAIS le payload pour ces deux champs.
- `ticker` lifté depuis `order.ticker` (constant trade-life).
- Garde-fou pre-condition : `len(events) == len(event_dates)`, raise `ValueError` sinon.

**Cohérence pattern** : symétrie avec `exit_actions: tuple[tuple[ExitAction, date], ...]` (TL-Q8 v1.0).

---

*Brief généré conjointement par Claude Strategist et Jean-Yves le 4 mai 2026. v1.0 Round 3 consolidé après validation Round 1+2 ; v1.1 amendé Round 4 post-pre-code review agent (A.2 + A.5 surfacés et arbitrés). Brief v1.0 archivé pour traçabilité de la session de design (similaire procédure modules 6 v1.0→v1.1, 7 v1.0→v1.1).*
