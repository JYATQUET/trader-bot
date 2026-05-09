# Brief implémentation — `strategy/trade_log.py` (v1.0)

**Module** : `strategy/trade_log.py`
**Phase** : 3b — module 8 (sérialisation `TradeEvent` finale + construction `TradeRecord`)
**Source spec** : `docs/state_machine_design.md` §4 (logging) + §5 (TradeRecord) + `docs/reporting_design.md` §5 (JSON raw format) + ce brief
**Source formation** : N/A (module purement technique de sérialisation)
**Tests cibles** : `tests/strategy/test_trade_log.py`
**Coverage cible** : ≥ 90 %
**Dépendances code** :
- `strategy/types.py` (extension : `TradeRecord`, `TradeEvent`, `ExitLeg`, `SplitEvent`, `BuildResult`, extensions `StateMachineEventType` +1 valeur, `ExitActionReason` +1 valeur, nouveau `TradeRecordExitReason` Literal)
- `strategy/state_machine.py` (lecture `Phase` enum)
- `strategy/regimes.py` (lecture `Regime` type)
- `uuid` (stdlib, génération `event_id`)
- `json` (stdlib, sérialisation JSONL)
- `datetime.date` (stdlib)
- `dataclasses` (stdlib, `dataclass`, `asdict` éventuel)

**Pas de dépendance sur** :
- `strategy/order_engine.py` (consomme uniquement `PendingOrder` typage, pas la fonction)
- `strategy/exit_engine.py`, `strategy/corporate_actions.py` (consomme uniquement les events qu'ils émettent, pas leurs fonctions)
- `data/*` (pas de calendrier, pas de bundle, le runner injecte tout en argument)
- `backtest/*` (module 8 livré avant module 11 ; le runner appellera `build_trade_record`)

**Auteurs spec** : Claude Strategist + Jean-Yves
**Date lock v1.0** : 4 mai 2026
**HEAD attendu agent** : `aeb5213` (374 tests verts, modules 1-7 + earnings + work-item)
**Engagement #4-bis** : 4 open questions structurelles flaggées Appendix A — l'agent **DOIT** les arbitrer en pre-code review AVANT toute écriture de code.

---

## 1. Objectif

Implémenter la **couche de sérialisation finale** consommée par le runner backtest (module 11) à la fermeture de chaque trade (`state.phase == Phase.CLOSED` ou trade encore ouvert au dernier jour du backtest).

**Contrats fonctionnels** :

1. Module **pur** : pas d'I/O fichier, pas de logging, pas de mémoire entre appels. La sérialisation produit des **strings** (la persistance disque est responsabilité de module 12 `backtest/output.py` à venir).
2. Module **single-call** : `build_trade_record(...)` reçoit toutes les informations d'un trade en une fois, retourne un `BuildResult` (record + events enrichis).
3. **Lossless serialization** : le `TradeEvent` enrichi conserve intégralement le `payload` original du `StateMachineEvent` source (pas de perte d'information lors de l'enrichissement).
4. **CANCELLED & EXECUTED unifiés** : une seule fonction publique gère les deux cas via le paramètre optionnel `cancellation_reason`.
5. **Indépendance event ↔ trade** : module 8 ne sait rien de la corrélation events ↔ trade. Le runner agrège côté lui (cf TL-Q5).

**Out-of-scope V1** :
- Filtrage MEDIUM/DEBUG (V1 sérialise tout ce que le runner lui passe ; le filtrage relève du runner ou de la config Phase 4).
- Streaming temps réel (Phase 4 paper/réel).
- Schema versioning (Phase 4+ si évolution payloads).
- File I/O (module 12).

---

## 2. Décisions verrouillées (TL-Q1 → TL-Q10 + TL-S1 → TL-S7)

### Récap rapide

- **Architecture** : TL-Q1 (functional pur, pas de classe `TradeLogger`), TL-Q2 (no I/O, sérialisation string), TL-Q3 (signature single-call avec runner agrégateur).
- **Identité** : TL-Q4 (runner génère `trade_id` uuid4, module 8 consomme), TL-Q5 (runner agrège events par trade, pas de `trade_id` injecté côté StateMachineEvent).
- **Schema** : TL-Q6 (lowercase strict pour TradeRecord), TL-Q7 (TradeEvent enrichi à la sérialisation, StateMachineEvent inchangé), TL-Q8 (ExitLeg reconstruit depuis paires `(ExitAction, date)` fournies par runner), TL-Q9 (events séparés du record via `event_ids` référentiels + tuple events séparé dans BuildResult).
- **Sémantique** : TL-Q10 (1-pour-1 brut au record, agrégation reportée à reporting modules 13-14).

### Détail TL-Q1 → TL-Q10

| ID | Décision | Justification |
|---|---|---|
| **TL-Q1** | API functional pure : `build_trade_record(...)`, `serialize_record_jsonl(...)`, `serialize_event_jsonl(...)`. Pas de classe `TradeLogger`. | Cohérent convention Phase 3b (modules 1-7 tous functional purs). Spec §7.3 obsolète. |
| **TL-Q2** | Pas d'I/O fichier dans module 8. Sérialisation = strings JSONL. | Garde-fou Round 3 handoff module 7 ; persistance dans module 12 `backtest/output.py`. |
| **TL-Q3** | Signature single-call : runner accumule events par trade, passe le tout en une fois à `build_trade_record`. | Pureté maximale, pas de mémoire, pas d'agrégation côté module 8. Frontière propre avec runner. |
| **TL-Q4** | `trade_id: str` (uuid4) généré par runner module 11, passé en argument à module 8. | Pas de modification rétroactive modules 6/7. Cycle de vie trade géré par runner. Reproductibilité : possible alternative déterministe (hash) à instruire Phase 4. |
| **TL-Q5** | Corrélation event ↔ trade gérée par runner (`events_by_trade: dict[trade_id, list[event]]`). Module 8 reçoit liste pré-filtrée. | Pas d'extension StateMachineEvent rétroactive. Pas de mémoire dans module 8. |
| **TL-Q6** | Naming lowercase strict pour `TradeRecord` : `r_initial`, `target_r1`, `target_r2`. Pas `R_initial`/`R1`/`R2`. | Politique Phase 3b (cf brief module 6 v1.1, brief module 7 v1.1). Fidélité au code livré. |
| **TL-Q7** | `TradeEvent` est un type **distinct** de `StateMachineEvent`, construit par enrichissement à la sérialisation. Champs : `event_id`, `trade_id`, `ticker`, `timestamp`, `event_type`, `payload`. | Pas de refonte rétroactive `StateMachineEvent`. Enrichissement au bord du système. |
| **TL-Q8** | `ExitLeg` reconstruit par paires `(ExitAction, date)` fournies par runner. La date n'est plus dans `ExitAction` (C-1 module 7 v1.1). | Cohérent runner-agrégateur. Pas d'extension `ExitAction` rétroactive. |
| **TL-Q9** | `events` séparés du `TradeRecord` : `TradeRecord.event_ids: tuple[str, ...]` (référentiels) + `BuildResult.events: tuple[TradeEvent, ...]` (stream séparé). | Aligne avec reporting design §5.2 (`records.jsonl` ≠ `events.jsonl`). Pas de duplication. |
| **TL-Q10** | `TradeRecord.exit_reason` = code brut 1-pour-1 (13 valeurs : 5 CANCELLED + 7 EXIT + 1 END_OF_BACKTEST). Agrégation Spec §5.3 déférée à reporting. | Granularité utile pour analyses Phase 3 (cf justification ORD-Q7 module 6). |

### Détail TL-S1 → TL-S7

| ID | Décision | Justification |
|---|---|---|
| **TL-S1** | Surface : 4 nouveaux types (`ExitLeg`, `SplitEvent`, `TradeEvent`, `TradeRecord`) + 1 wrapper (`BuildResult`) + 2 Literal (`TradeRecordExitReason` nouveau, `ExitActionReason` étendu de 1) + 1 valeur `StateMachineEventType` (`END_OF_BACKTEST`). | Cf §3.1-3.2. Tous frozen+slots. |
| **TL-S2.a** | Formules pnl : `pnl_dollars = sum((leg.price - entry_price) * leg.qty)`, `pnl_eur = pnl_dollars / fx_rate_usd_per_eur` (taux figé entrée), `pnl_r = pnl_dollars / (r_initial * qty_initial)`, `pnl_pct = pnl_dollars / (entry_price * qty_initial)`. | Cf §3.5 + §4. Reproductibilité parfaite Phase 3, biais FX assumé (B3.6). |
| **TL-S2.b** | `qty_initial` reste référence pour pnl_r même post-split. Cohérence économique R-units garantie par bundle ajusté (P5 brief module 7). | Pas de cas spécial split dans formules pnl. |
| **TL-S3.a** | `max_phase_reached` dérivé via dict de rang explicite `_PHASE_RANK`. `Phase | None`, `None` si CANCELLED. | StrEnum n'ordonne pas, dict explicite garantit déterminisme. |
| **TL-S3.b** | `final_regime` et `n_regime_changes` dérivés depuis events `REGIME_ENTERED`/`REGIME_CHANGED`. Clés payload exactes à confirmer pre-code review (Appendix A.2). | `final_regime = None` si aucun event régime trouvé. `n_regime_changes` compte uniquement les `REGIME_CHANGED` (pas le `REGIME_ENTERED` initial). |
| **TL-S3.c** | `exit_reason` priorité : CANCELLED > END_OF_BACKTEST > dernière `ExitAction.reason`. | Spec §5.3 décrit la sortie finale, pas le parcours. |
| **TL-S3.d** | `splits_applied` = extraction directe des events `SPLIT_APPLIED` via mapping payload trivial. | Pas d'agrégation, juste lift. |
| **TL-S4** | Event `END_OF_BACKTEST` émis par runner module 11. Extension `StateMachineEventType` +1 valeur. Extension `ExitActionReason` +1 valeur (`"END_OF_BACKTEST"`) pour symétrie avec FORCED_EARNINGS / FORCED_DELISTED. | Symétrie API. Module 8 ne génère rien lui-même. |
| **TL-S5** | Pseudo-code `build_trade_record` : Step 1 enrichissement events, Step 2 dispatch CANCELLED/EXECUTED, Step 3 build record. Helpers privés `_build_cancelled_record`, `_compute_pnl`, `_compute_duration_days`, `_compute_duration_weeks`, `_compute_weighted_avg`. | Cf §4.1. Tout pur. |
| **TL-S6** | Plan tests : ~30 tests symboliques. CANCELLED ×5 + EXECUTED nominaux + cas extrêmes + invariants structurels + sérialisation roundtrip + non-régression 374. | Cf §6. |
| **TL-S7** | 4 open questions flaggées Appendix A pour pre-code review obligatoire. | Engagement #4-bis renforcé. |

---

## 3. Types et API

### 3.1 Nouveaux types `strategy/types.py`

```python
@dataclass(frozen=True, slots=True)
class ExitLeg:
    """Une sortie partielle ou totale de position. Dérivée de la paire (ExitAction, date) fournie par le runner."""
    leg_date: date              # lifted depuis event.payload["ohlcv_date"] correspondant
    price: float                # = ExitAction.execution_price
    qty: int                    # = ExitAction.qty
    reason: ExitActionReason    # = ExitAction.reason


@dataclass(frozen=True, slots=True)
class SplitEvent:
    """Trace d'un split appliqué pendant la vie du trade. Dérivé d'un event SPLIT_APPLIED."""
    split_date: date            # = event.payload["ohlcv_date"]
    ratio: float                # = event.payload["ratio"]
    qty_old: int                # = event.payload["qty_old"]
    qty_new: int                # = event.payload["qty_new"]


@dataclass(frozen=True, slots=True)
class TradeEvent:
    """Enriched StateMachineEvent for serialization. Built by trade_log.

    Convention: timestamp et ticker sont liftés depuis payload pour faciliter
    la sérialisation/parsing. Le payload original est conservé intact pour
    lossless roundtrip.
    """
    event_id: str               # uuid4 string, généré au build
    trade_id: str               # parent trade, injecté par caller
    ticker: str                 # lifted depuis StateMachineEvent.payload["ticker"]
    timestamp: date             # lifted depuis StateMachineEvent.payload["ohlcv_date"]
    event_type: StateMachineEventType
    payload: dict[str, Any]     # = StateMachineEvent.payload (intégralement conservé)


@dataclass(frozen=True, slots=True)
class TradeRecord:
    """Enregistrement final d'un trade. Un seul par trade (EXECUTED ou CANCELLED).

    Champs Optional sont None pour CANCELLED. exits est tuple() vide pour CANCELLED.
    """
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

    # Niveaux figés à l'entrée (None si CANCELLED)
    entry_price: float | None
    stop_initial: float | None
    r_initial: float | None
    qty_initial: int | None
    target_r1: float | None
    target_r2: float | None

    # Niveaux pré-execution (toujours connus)
    entry_max: float            # peut être NaN (LEV.5/LEV.6)
    pivot: float

    # Sortie
    exit_price_avg: float | None    # weighted average pondéré qty si multi-legs
    exits: tuple[ExitLeg, ...]      # tuple immutable, () si CANCELLED

    # Performance
    pnl_r: float                # 0.0 si CANCELLED
    pnl_dollars: float          # 0.0 si CANCELLED
    pnl_eur: float              # 0.0 si CANCELLED
    pnl_pct: float              # 0.0 si CANCELLED

    # Trajectoire
    max_phase_reached: Phase | None # None si CANCELLED
    final_regime: Regime | None     # None si pas P4 atteint ou si CANCELLED
    n_regime_changes: int           # 0 si pas P4 ou pas de bascule

    # Reason
    exit_reason: TradeRecordExitReason  # cf §3.2

    # Corporate actions
    splits_applied: tuple[SplitEvent, ...]  # () si pas de split

    # Référence events (pas embarqués — TL-Q9)
    event_ids: tuple[str, ...]

    # Score & meta (toujours connus depuis PendingOrder)
    score_at_signal: float
    risk_budget_eur: float
    fx_rate_usd_per_eur: float


@dataclass(frozen=True, slots=True)
class BuildResult:
    """Output unique de build_trade_record. Le record et les events enrichis."""
    record: TradeRecord
    events: tuple[TradeEvent, ...]
```

### 3.2 Extensions `strategy/types.py`

```python
StateMachineEventType = Literal[
    # ... 16 valeurs existantes cumulées modules 4-5-6-7 (à confirmer pre-code, Appendix A.1) ...

    # NEW module 8 (1 valeur)
    "END_OF_BACKTEST",          # émis par runner module 11 au dernier jour
]


ExitActionReason = Literal[
    # ... 7 valeurs existantes (5 modules 5 + 2 module 7) ...

    # NEW module 8 (1 valeur, symétrie FORCED_*)
    "END_OF_BACKTEST",
]


# NOUVEAU Literal pour TradeRecord
TradeRecordExitReason = Literal[
    # CANCELLED (5, alias direct CancellationReason module 6)
    "CANCELLED_GAP",
    "CANCELLED_INVALID_ENTRY_MAX",
    "CANCELLED_NO_DATA",
    "CANCELLED_INVALID_R",
    "CANCELLED_QTY_ZERO",
    # EXIT (7, alias direct ExitActionReason modules 5+7)
    "STOP_PHYSICAL",
    "GAP_DOWN",
    "GAP_UP",
    "TARGET",
    "DORMANT",
    "FORCED_EARNINGS",
    "FORCED_DELISTED",
    # END (1, synthétique)
    "END_OF_BACKTEST",
]
```

**Total** : `TradeRecordExitReason` = 13 valeurs.

### 3.3 Payload event `END_OF_BACKTEST` (émis par runner, lu par module 8)

```python
{
    "ohlcv_date": date,             # = last_backtest_date
    "ticker": str,                  # = ctx.ticker
    "exit_price": float,            # = bar.close du dernier jour
    "qty_exited": int,              # = state.qty au moment de la clôture artificielle
    "phase_at_exit": str,           # = state.phase.name
    "reason": "END_OF_BACKTEST",    # constant
}
```

**Note** : ce payload est documenté ici pour cohérence inter-modules, mais module 8 **ne le construit pas** (responsabilité runner module 11). Module 8 le **consomme** via `derive_exit_reason` pour reconnaître le cas EOB.

### 3.4 Signature publique

```python
def build_trade_record(
    order: PendingOrder,
    ctx: TradeContext | None,
    final_state: TradeState | None,
    events: tuple[StateMachineEvent, ...],
    exit_actions: tuple[tuple[ExitAction, date], ...],
    trade_id: str,
    cancellation_reason: CancellationReason | None = None,
) -> BuildResult:
    """Build a TradeRecord and enriched events from a closed trade's lifecycle.

    Arguments:
        order: PendingOrder original (toujours présent, traçabilité signal).
        ctx: TradeContext figé à l'entrée. None si CANCELLED.
        final_state: TradeState au moment de la clôture. None si CANCELLED.
        events: tous les StateMachineEvents accumulés par le runner pour ce trade,
            ordre chronologique. Inclut events module 6 (order_executed/cancelled),
            modules 4-5 (transitions, stops, regime), module 7 (corporate actions),
            et l'event END_OF_BACKTEST si applicable.
        exit_actions: paires (ExitAction, date d'exécution). Le runner pair chaque
            ExitAction émise (par exit_engine ou corporate_actions) avec le ohlcv_date
            de l'event correspondant. Tuple vide si CANCELLED ou trade ouvert sans
            sortie partielle préalable (cas EOB pure : 1 paire synthétique END_OF_BACKTEST).
        trade_id: uuid4 string généré par runner. Identifiant unique.
        cancellation_reason: motif si trade CANCELLED. None si EXECUTED.

    Returns:
        BuildResult avec record (TradeRecord) et events (tuple[TradeEvent, ...]).

    Pre:
        - trade_id is uuid4 string (caller responsibility).
        - events ordered chronologically.
        - cancellation_reason is not None iff (ctx is None and final_state is None).
        - if EXECUTED: at least one ExitAction in exit_actions OR last event is END_OF_BACKTEST.

    Post:
        - len(result.events) == len(events) (1-pour-1 enrichi).
        - result.record.event_ids has same length and same order.
        - result.record is fully frozen, no None fields outside contracted Optional.
    """
    ...


def serialize_record_jsonl(record: TradeRecord) -> str:
    """Serialize a TradeRecord to a single JSONL line (no trailing newline).

    Date fields are ISO-formatted (date.isoformat()).
    Phase/Regime enums are serialized to .name (string).
    Tuples become JSON arrays.
    NaN floats are serialized as null (consistent with reporting design §5.2).
    """
    ...


def serialize_event_jsonl(event: TradeEvent) -> str:
    """Serialize a TradeEvent to a single JSONL line (no trailing newline).

    Same conventions as serialize_record_jsonl.
    Payload dict is serialized recursively (date, Phase, Regime handled).
    """
    ...
```

### 3.5 Helpers privés (signatures)

```python
def _build_cancelled_record(
    order: PendingOrder,
    trade_id: str,
    cancellation_reason: CancellationReason,
    enriched_events: tuple[TradeEvent, ...],
) -> TradeRecord:
    """Build a TradeRecord for a CANCELLED order. All trade-life fields are None."""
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
    """Build a TradeRecord for an EXECUTED trade (CLOSED or EOB)."""
    ...


def _enrich_event(evt: StateMachineEvent, trade_id: str) -> TradeEvent:
    """Lift StateMachineEvent to TradeEvent with event_id (uuid4),
    trade_id (injected), ticker (from payload), timestamp (from payload[ohlcv_date]).
    """
    ...


def _compute_pnl(
    ctx: TradeContext,
    exits: tuple[ExitLeg, ...],
    fx_rate: float,
) -> tuple[float, float, float, float]:
    """Return (pnl_dollars, pnl_eur, pnl_r, pnl_pct).

    Empty exits: returns (0.0, 0.0, 0.0, 0.0) — guard for safety, mais
    EXECUTED avec exits vide est invariant violé (caller doit fournir
    au moins 1 ExitLeg pour EXECUTED).
    """
    ...


def _compute_duration_days(entry_date: date, exits: tuple[ExitLeg, ...]) -> int | None:
    """Return (last_exit_date - entry_date).days. None if exits empty (CANCELLED)."""
    ...


def _compute_duration_weeks(entry_date: date, exits: tuple[ExitLeg, ...]) -> int | None:
    """Return duration_days // 5 (jours ouvrés). None si exits empty."""
    ...


def _compute_weighted_avg(exits: tuple[ExitLeg, ...]) -> float | None:
    """Weighted average price pondéré par qty. None si exits empty."""
    ...


def _derive_max_phase(events: tuple[StateMachineEvent, ...]) -> Phase | None:
    """Scan events for phase transitions, return max phase reached (rang explicite).
    None si CANCELLED (caller doit gérer ce cas en amont, helper retourne None défaut).
    """
    ...


def _derive_regime_info(events: tuple[StateMachineEvent, ...]) -> tuple[Regime | None, int]:
    """Return (final_regime, n_regime_changes). final_regime None si pas P4 atteint."""
    ...


def _derive_exit_reason(
    cancellation_reason: CancellationReason | None,
    exit_actions: tuple[tuple[ExitAction, date], ...],
    events: tuple[StateMachineEvent, ...],
) -> TradeRecordExitReason:
    """Priority: CANCELLED > END_OF_BACKTEST > last ExitAction.reason."""
    ...


def _derive_splits(events: tuple[StateMachineEvent, ...]) -> tuple[SplitEvent, ...]:
    """Extract SplitEvents from SPLIT_APPLIED events. Empty tuple if none."""
    ...


# Constante de rang pour _derive_max_phase
_PHASE_RANK: dict[Phase, int] = {
    Phase.OPEN_RISK: 0,
    Phase.OPEN_HALF_BE: 1,
    Phase.OPEN_HALF_BE_PHYSICAL: 2,
    Phase.OPEN_FREE: 3,
    Phase.TRAILING: 4,
    # Phase.CLOSED n'apparaît pas — la phase finale CLOSED ne compte pas
    # dans max_phase_reached (cf spec §5.1 "max_phase_reached" = max sur trajectoire OPEN_*).
}
```

---

## 4. Pseudo-code

### 4.1 `build_trade_record` (algo principal)

```python
def build_trade_record(
    order: PendingOrder,
    ctx: TradeContext | None,
    final_state: TradeState | None,
    events: tuple[StateMachineEvent, ...],
    exit_actions: tuple[tuple[ExitAction, date], ...],
    trade_id: str,
    cancellation_reason: CancellationReason | None = None,
) -> BuildResult:
    # ── Step 1: Enrichissement events (toujours, qu'il soit CANCELLED ou EXECUTED) ──
    enriched_events = tuple(
        _enrich_event(evt, trade_id) for evt in events
    )

    # ── Step 2: Dispatch CANCELLED ──
    if cancellation_reason is not None:
        # Garde-fou cohérence (preconditions)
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

### 4.2 `_enrich_event`

```python
def _enrich_event(evt: StateMachineEvent, trade_id: str) -> TradeEvent:
    # Lossless : payload conservé intégralement, ticker et ohlcv_date juste liftés
    return TradeEvent(
        event_id=str(uuid.uuid4()),
        trade_id=trade_id,
        ticker=evt.payload["ticker"],
        timestamp=evt.payload["ohlcv_date"],
        event_type=evt.event_type,
        payload=evt.payload,  # référence partagée, OK car payload est dict immutable de fait dans le flux Phase 3b (frozen+slots conventions)
    )
```

**Note conformité #4** : si l'agent constate que `StateMachineEvent.payload` peut être muté ailleurs (peu probable étant donné conventions Phase 3b mais à vérifier), il doit faire `payload=dict(evt.payload)` (shallow copy). À surface, on assume immutabilité de fait.

### 4.3 `_build_cancelled_record`

```python
def _build_cancelled_record(
    order: PendingOrder,
    trade_id: str,
    cancellation_reason: CancellationReason,
    enriched_events: tuple[TradeEvent, ...],
) -> TradeRecord:
    return TradeRecord(
        # Identité
        trade_id=trade_id,
        ticker=order.ticker,
        # Timing
        signal_date=order.signal_date,
        breakout_date=order.breakout_date,
        entry_date=None,
        exit_date=None,
        duration_days=None,
        duration_weeks=None,
        # Niveaux figés (None car pas exécuté)
        entry_price=None,
        stop_initial=None,
        r_initial=None,
        qty_initial=None,
        target_r1=None,
        target_r2=None,
        # Niveaux pré-execution (connus)
        entry_max=order.entry_max,  # peut être NaN
        pivot=order.pivot,
        # Sortie (pas de sorties)
        exit_price_avg=None,
        exits=(),
        # Performance (zero pour CANCELLED)
        pnl_r=0.0,
        pnl_dollars=0.0,
        pnl_eur=0.0,
        pnl_pct=0.0,
        # Trajectoire (None car pas exécuté)
        max_phase_reached=None,
        final_regime=None,
        n_regime_changes=0,
        # Reason (cancellation_reason déjà compatible TradeRecordExitReason)
        exit_reason=cancellation_reason,
        # Corporate (pas de splits car pas de vie de trade)
        splits_applied=(),
        # Events (typiquement 1 event order_cancelled)
        event_ids=tuple(e.event_id for e in enriched_events),
        # Meta (figés depuis PendingOrder)
        score_at_signal=order.score,
        risk_budget_eur=order.risk_budget_eur,
        fx_rate_usd_per_eur=order.fx_rate_usd_per_eur,
    )
```

### 4.4 `_build_executed_record`

```python
def _build_executed_record(
    order: PendingOrder,
    ctx: TradeContext,
    final_state: TradeState,
    events: tuple[StateMachineEvent, ...],
    exit_actions: tuple[tuple[ExitAction, date], ...],
    trade_id: str,
    enriched_events: tuple[TradeEvent, ...],
) -> TradeRecord:
    # Construction ExitLegs depuis paires (ExitAction, date) — TL-Q8
    exits = tuple(
        ExitLeg(
            leg_date=d,
            price=action.execution_price,
            qty=action.qty,
            reason=action.reason,
        )
        for action, d in exit_actions
    )

    # Garde-fou : EXECUTED doit avoir au moins 1 sortie (sinon état incohérent runner)
    if not exits:
        raise ValueError(
            f"Trade {trade_id} EXECUTED but exit_actions empty. "
            f"Runner must provide at least 1 ExitAction or END_OF_BACKTEST."
        )

    # Calculs pnl
    pnl_dollars, pnl_eur, pnl_r, pnl_pct = _compute_pnl(
        ctx, exits, order.fx_rate_usd_per_eur
    )

    # Dérivations depuis events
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

### 4.5 `_compute_pnl`

```python
def _compute_pnl(
    ctx: TradeContext,
    exits: tuple[ExitLeg, ...],
    fx_rate: float,
) -> tuple[float, float, float, float]:
    if not exits:
        return (0.0, 0.0, 0.0, 0.0)

    pnl_dollars = sum(
        (leg.price - ctx.entry_price) * leg.qty
        for leg in exits
    )
    pnl_eur = pnl_dollars / fx_rate
    pnl_r = pnl_dollars / (ctx.r_initial * ctx.qty_initial)
    pnl_pct = pnl_dollars / (ctx.entry_price * ctx.qty_initial)
    return (pnl_dollars, pnl_eur, pnl_r, pnl_pct)
```

### 4.6 `_compute_weighted_avg`

```python
def _compute_weighted_avg(exits: tuple[ExitLeg, ...]) -> float | None:
    if not exits:
        return None
    total_qty = sum(leg.qty for leg in exits)
    if total_qty == 0:
        return None  # garde-fou improbable
    weighted = sum(leg.price * leg.qty for leg in exits)
    return weighted / total_qty
```

### 4.7 `_compute_duration_days` et `_compute_duration_weeks`

```python
def _compute_duration_days(entry_date: date, exits: tuple[ExitLeg, ...]) -> int | None:
    if not exits:
        return None
    return (exits[-1].leg_date - entry_date).days


def _compute_duration_weeks(entry_date: date, exits: tuple[ExitLeg, ...]) -> int | None:
    days = _compute_duration_days(entry_date, exits)
    if days is None:
        return None
    return days // 5  # jours ouvrés convention spec §5.1
```

### 4.8 `_derive_max_phase`

```python
def _derive_max_phase(events: tuple[StateMachineEvent, ...]) -> Phase | None:
    """Scan events for phase transitions. Return max phase reached.

    Phase de défaut OPEN_RISK si l'event order_executed est présent
    (trade exécuté, par définition au moins en P0).
    Retour None si aucun event order_executed (cas dégénéré ou CANCELLED).

    NOTE engagement #4-bis : la liste des event_type qui déclenchent une transition
    de phase doit être confirmée par grep des modules 4-5-6 (Appendix A.1, A.3).
    """
    # Mapping event_type → phase atteinte (à confirmer pre-code)
    transitions: dict[str, Phase] = {
        "order_executed": Phase.OPEN_RISK,           # P0 (module 6, lower_snake)
        # Modules 4-5 events (SCREAMING — à confirmer noms exacts) :
        "R1_HIT": Phase.OPEN_HALF_BE,                # P1
        "BE_TRAVERSED": Phase.OPEN_HALF_BE_PHYSICAL, # P2
        "R2_HIT": Phase.OPEN_FREE,                   # P3
        "REGIME_ENTERED": Phase.TRAILING,            # P4 (premier entrée)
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

### 4.9 `_derive_regime_info`

```python
def _derive_regime_info(events: tuple[StateMachineEvent, ...]) -> tuple[Regime | None, int]:
    """Return (final_regime, n_regime_changes).

    NOTE engagement #4-bis : clé exacte du payload (`to_regime` vs `regime` vs autre)
    à confirmer pre-code (Appendix A.2).
    """
    REGIME_EVENT_TYPES = {"REGIME_ENTERED", "REGIME_CHANGED"}
    regime_events = [evt for evt in events if evt.event_type in REGIME_EVENT_TYPES]
    if not regime_events:
        return (None, 0)

    last_payload = regime_events[-1].payload
    # Clé "to_regime" assumée — à confirmer pre-code
    final_regime_str = last_payload.get("to_regime") or last_payload.get("regime")
    if final_regime_str is None:
        # Garde-fou défensif : si la clé n'est pas trouvée, on raise pour surfaces le bug
        raise KeyError(
            f"Regime event payload missing expected key. Payload: {last_payload}"
        )
    final_regime = Regime[final_regime_str]  # ou Regime(final_regime_str) selon enum

    n_changes = sum(1 for evt in regime_events if evt.event_type == "REGIME_CHANGED")
    return (final_regime, n_changes)
```

### 4.10 `_derive_exit_reason`

```python
def _derive_exit_reason(
    cancellation_reason: CancellationReason | None,
    exit_actions: tuple[tuple[ExitAction, date], ...],
    events: tuple[StateMachineEvent, ...],
) -> TradeRecordExitReason:
    # Priorité 1 : CANCELLED
    if cancellation_reason is not None:
        return cancellation_reason  # déjà compatible Literal (5 valeurs partagées)

    # Priorité 2 : END_OF_BACKTEST détecté via dernier event
    if events and events[-1].event_type == "END_OF_BACKTEST":
        return "END_OF_BACKTEST"

    # Priorité 3 : dernière ExitAction (sortie qui a fermé la position)
    if exit_actions:
        last_action, _ = exit_actions[-1]
        return last_action.reason  # ExitActionReason ⊆ TradeRecordExitReason

    # Cas dégénéré (preconditions violées)
    raise ValueError(
        "EXECUTED trade has no exit_action and no END_OF_BACKTEST event. "
        "Caller (runner) must provide at least one closure mechanism."
    )
```

### 4.11 `_derive_splits`

```python
def _derive_splits(events: tuple[StateMachineEvent, ...]) -> tuple[SplitEvent, ...]:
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

### 4.12 `serialize_record_jsonl` et `serialize_event_jsonl`

```python
def serialize_record_jsonl(record: TradeRecord) -> str:
    """Serialize TradeRecord to JSONL line.

    Conventions:
    - date → ISO 8601 string (date.isoformat())
    - Phase, Regime → .name (StrEnum value)
    - tuple[X, ...] → JSON array
    - NaN float → null (cohérent reporting design §5.2)
    - dict (payload) → JSON object récursif
    - None → null
    """
    # Implémentation : convertir record en dict via asdict + custom encoder pour types non-natifs
    # OR construire dict manuellement (préférable pour contrôle exact des conversions)
    ...


def serialize_event_jsonl(event: TradeEvent) -> str:
    """Serialize TradeEvent to JSONL line. Same conventions as record."""
    ...
```

**Note implémentation** : utiliser `json.dumps(obj, default=_default_encoder)` avec `_default_encoder` qui gère `date`, `Phase`, `Regime`, `float` NaN. Les tuples sont nativement convertis en arrays par `json`. Les `dataclass` doivent être convertis via `asdict()` ou helper manuel.

---

## 5. Cas extrêmes documentés (D1-D14)

### Cas CANCELLED (5 motifs × 1 cas chacun = 5 cas)

| ID | Description symbolique | Outcome attendu |
|---|---|---|
| **D1** | CANCELLED_GAP : open lundi > entry_max | record.exit_reason = "CANCELLED_GAP", exits = (), pnl_* = 0.0, ctx-fields = None |
| **D2** | CANCELLED_INVALID_ENTRY_MAX : entry_max NaN amont | identique D1 avec reason adaptée |
| **D3** | CANCELLED_NO_DATA : bar.open NaN | identique |
| **D4** | CANCELLED_INVALID_R : R ≤ 0 | identique |
| **D5** | CANCELLED_QTY_ZERO : qty calc = 0 | identique |

### Cas EXECUTED nominaux (6 cas)

| ID | Description symbolique | Outcome attendu |
|---|---|---|
| **D6** | Trade simple P0 → STOP_INITIAL en P0 | 1 ExitLeg, max_phase = OPEN_RISK, pnl_r ≈ -1.0, exit_reason = "STOP_PHYSICAL" |
| **D7** | Trade R1 puis stop physique BE en P2 | 2 ExitLegs (TARGET puis STOP_PHYSICAL), max_phase = OPEN_HALF_BE_PHYSICAL, pnl_r > 0 cohérent |
| **D8** | Trade complet P0 → R1 → BE → R2 → P4 STAIRS → STOP_PHYSICAL trailing | 2 ExitLegs (TARGET + STOP_PHYSICAL), max_phase = TRAILING, final_regime = STAIRS, n_regime_changes = 0 |
| **D9** | Gap-down P1 → exit at open | 1 ExitLeg, exit_reason = "GAP_DOWN", duration courte |
| **D10** | Gap-up P3 → exit at open | exit_reason = "GAP_UP" |
| **D11** | DORMANT exit en P3 (12 sem progression < 0.5R) | exit_reason = "DORMANT", duration ~ 12 semaines |

### Cas EXECUTED forced (2 cas)

| ID | Description symbolique | Outcome attendu |
|---|---|---|
| **D12** | Forced earnings en P0 | exit_reason = "FORCED_EARNINGS", events contient FORCED_EXIT_EARNINGS |
| **D13** | Forced delisted | exit_reason = "FORCED_DELISTED", exit_price = last_known_close |

### Cas EOB (1 cas)

| ID | Description symbolique | Outcome attendu |
|---|---|---|
| **D14** | END_OF_BACKTEST : trade ouvert P4 au dernier jour | 1 ExitLeg synthétique, exit_reason = "END_OF_BACKTEST", max_phase = TRAILING |

### Cas régime multiple (2 cas)

| ID | Description symbolique | Outcome attendu |
|---|---|---|
| **D15** | Trade P4 traverse STAIRS → CLIMAX → HYPER puis stop | n_regime_changes = 2, final_regime = HYPER |
| **D16** | Trade P4 unique régime STAIRS jamais bascule | n_regime_changes = 0, final_regime = STAIRS |

### Cas splits (2 cas)

| ID | Description symbolique | Outcome attendu |
|---|---|---|
| **D17** | Trade avec 1 split mid-vie (4-for-1) | splits_applied len = 1, ratio = 4.0, qty_new = qty_old × 4. ExitLegs reflètent qty post-split. |
| **D18** | Trade avec 2 splits | splits_applied len = 2, ordre chronologique |

### Cas pnl spécifiques (3 cas)

| ID | Description symbolique | Outcome attendu |
|---|---|---|
| **D19** | Calcul pnl_r exact sur fixture | pnl_r = pnl_dollars / (r_initial × qty_initial), précision 1e-9 |
| **D20** | Conversion EUR via fx figé | pnl_eur = pnl_dollars / fx_rate, précision 1e-9 |
| **D21** | exit_price_avg multi-legs pondéré | avg = sum(price × qty) / sum(qty) |

---

## 6. Tests requis

### 6.1 Fichier `tests/strategy/test_trade_log.py`

Coverage cible ≥ 90 %.

**Fixtures factory recommandées** :
- `make_pending_order(...)` : PendingOrder avec defaults sains (réutilisation possible des fixtures module 6)
- `make_trade_context(...)` : TradeContext figé (réutilisation modules 4-5)
- `make_trade_state(phase, qty)` : TradeState
- `make_state_machine_event(event_type, **payload_kwargs)` : event avec payload incluant `ohlcv_date` et `ticker` par défaut
- `make_exit_action(qty, price, reason)` : ExitAction
- `make_exit_action_pair(qty, price, reason, day)` : tuple `(ExitAction, date)` direct

### 6.2 Plan de tests (~30 tests symboliques)

| # | Cas couvert | Référence |
|---|---|---|
| 1 | D1 — CANCELLED_GAP record | §5 |
| 2 | D2 — CANCELLED_INVALID_ENTRY_MAX | §5 |
| 3 | D3 — CANCELLED_NO_DATA | §5 |
| 4 | D4 — CANCELLED_INVALID_R | §5 |
| 5 | D5 — CANCELLED_QTY_ZERO | §5 |
| 6 | D6 — STOP_INITIAL en P0 | §5 |
| 7 | D7 — R1 puis stop BE | §5 |
| 8 | D8 — Trade complet jusqu'à TRAILING | §5 |
| 9 | D9 — Gap-down P1 | §5 |
| 10 | D10 — Gap-up P3 | §5 |
| 11 | D11 — DORMANT P3 | §5 |
| 12 | D12 — Forced earnings | §5 |
| 13 | D13 — Forced delisted | §5 |
| 14 | D14 — END_OF_BACKTEST | §5 |
| 15 | D15 — 3 régimes traversés | §5 |
| 16 | D16 — 1 régime unique | §5 |
| 17 | D17 — Split mid-vie ratio 4 | §5 |
| 18 | D18 — 2 splits | §5 |
| 19 | D19 — pnl_r exact | §5 |
| 20 | D20 — pnl_eur conversion fx | §5 |
| 21 | D21 — exit_price_avg pondéré | §5 |
| 22 | duration_weeks = duration_days // 5 | §4.7 |
| 23 | event_ids unique (pas de doublons uuid4) | §4.2 |
| 24 | TradeEvent enrichi : ticker, timestamp, trade_id liftés correctement | §4.2 |
| 25 | TradeRecord, TradeEvent, ExitLeg, SplitEvent, BuildResult sont frozen=True, slots=True | régression structurelle |
| 26 | Module pur : `import` ne contient pas `logging`, pas de `open(...)`, pas de `Path.write_*`, pas de `print` | grep test |
| 27 | `serialize_record_jsonl` produit JSONL parseable par `json.loads` (roundtrip) | §4.12 |
| 28 | `serialize_event_jsonl` idem (roundtrip) | §4.12 |
| 29 | Sérialisation gère `date` ISO, `Phase.name`, `Regime.name`, NaN → null, `tuple` → array | §4.12 |
| 30 | EXECUTED avec exits = () raise ValueError | §4.4 garde-fou |
| 31 | Régime event payload sans clé attendue raise KeyError | §4.9 garde-fou |
| 32 | Régression : 374 tests Phase 3b modules 1-7 + earnings toujours verts | non-régression |

### 6.3 Test integration léger (recommandé, optionnel module 8)

Un test unique qui chaîne :
```
PendingOrder
  → evaluate_pending_order (module 6) [EXECUTED]
  → simuler 5 events (R1_HIT, BE_TRAVERSED, R2_HIT, REGIME_ENTERED stairs, EXIT_STOP_PHYSICAL)
  → simuler 2 exit_actions
  → build_trade_record(...)
  → vérifier record cohérent
```

But : valider l'interface module 8 ↔ types modules 4-7. **Statut** : optionnel, intégration complète relève du test_runner module 11.

---

## 7. YAML / Config Pydantic

**Aucun.**

Tous les paramètres sont passés en arguments à `build_trade_record`. Pas de seuils variables, pas de I/O. Pas de modification de `configs/strategy_shl_us_v1.1.yaml`.

→ **Pas de modification de la config.**

---

## 8. Critères d'acceptation revue stratège

- [ ] TL-Q1 à TL-Q10 implémentés conformément
- [ ] TL-S1 à TL-S6 implémentés conformément
- [ ] **Appendix A : 4 open questions arbitrées en pre-code review (procédure `workflow_phase_3b.md`) AVANT toute écriture de code**
- [ ] `TradeRecord`, `TradeEvent`, `ExitLeg`, `SplitEvent`, `BuildResult` ajoutés à `strategy/types.py` avec `frozen=True, slots=True`
- [ ] `TradeRecordExitReason` Literal ajouté à `strategy/types.py` (13 valeurs)
- [ ] `StateMachineEventType` étendu avec `"END_OF_BACKTEST"` (1 valeur)
- [ ] `ExitActionReason` étendu avec `"END_OF_BACKTEST"` (1 valeur, symétrie FORCED_*)
- [ ] Signature `build_trade_record(...)` strictement conforme §3.4 (7 paramètres)
- [ ] Signature `serialize_record_jsonl(record) → str` et `serialize_event_jsonl(event) → str` conformes §3.4
- [ ] Module pur : aucun import de `logging`, aucun I/O fichier, aucun `print`, aucune side effect
- [ ] Helpers privés `_build_cancelled_record`, `_build_executed_record`, `_enrich_event`, `_compute_pnl`, `_compute_duration_days`, `_compute_duration_weeks`, `_compute_weighted_avg`, `_derive_max_phase`, `_derive_regime_info`, `_derive_exit_reason`, `_derive_splits` implémentés conformément
- [ ] `_PHASE_RANK` dict explicite documenté (pas de comparaison ordinale StrEnum)
- [ ] `_enrich_event` lossless (payload identique en sortie, pas de copie superflue mais pas de mutation)
- [ ] Convention naming Python lowercase strict (`r_initial`, `target_r1`, `target_r2`, `pnl_r`, `pnl_dollars`, `pnl_eur`)
- [ ] CANCELLED record : tous les champs trade-life à `None`, `exits = ()`, `pnl_* = 0.0`, `n_regime_changes = 0`, `splits_applied = ()`
- [ ] EXECUTED record : `exits` non-vide, raise `ValueError` si vide
- [ ] `event_ids` tuple a même longueur et même ordre que `BuildResult.events`
- [ ] Sérialisation JSONL : `date` → ISO 8601, `Phase`/`Regime` → `.name`, NaN → null, tuples → arrays
- [ ] Roundtrip JSON parseable : `json.loads(serialize_record_jsonl(record))` succeeds
- [ ] ~30 tests présents et verts (cible §6.2)
- [ ] 374 tests Phase 3b modules 1-7 + earnings toujours verts (zéro régression)
- [ ] Coverage `trade_log.py` ≥ 90 %
- [ ] `ruff check` propre

---

## 9. Glossaire types (engagement #3 — exhaustif)

| Type | Origine | Rôle dans trade_log |
|---|---|---|
| `PendingOrder` | Existant (module 6, post-`157185a`) | Input toujours présent. Source de signal_date, breakout_date, entry_max, pivot, score, risk_budget_eur, fx_rate_usd_per_eur, ticker. |
| `TradeContext` | Existant (modules 1-5) | Input EXECUTED uniquement. `None` si CANCELLED. Source de entry_date, entry_price, stop_initial, r_initial, qty_initial, target_r1, target_r2, ticker. |
| `TradeState` | Existant (modules 1-5) | Input EXECUTED uniquement. `None` si CANCELLED. Lecture seule (state final, non muté). |
| `Phase` | Existant (modules 1-5) StrEnum | Lu pour `max_phase_reached`. `_PHASE_RANK` interne pour comparaison ordinale. |
| `Regime` | Existant (modules 3 + 5) | Lu pour `final_regime` (depuis payload events régime). |
| `StateMachineEvent` | Existant (modules 1-5) | Input liste agrégée par runner. Source d'enrichissement vers `TradeEvent`. |
| `StateMachineEventType` | Existant (Literal, étendu §3.2) | +1 valeur : `"END_OF_BACKTEST"`. |
| `ExitAction` | Existant (modules 5+7) | Input via paires `(ExitAction, date)`. Source de `ExitLeg.price`, `.qty`, `.reason`. |
| `ExitActionReason` | Existant (Literal, étendu §3.2) | +1 valeur : `"END_OF_BACKTEST"`. |
| `CancellationReason` | Existant (module 6, post-`157185a`) Literal | Input optionnel. Source directe de `TradeRecord.exit_reason` si CANCELLED. |
| `ExitLeg` | NOUVEAU (§3.1) | Sortie partielle/totale enrichie. Reconstruit depuis `(ExitAction, date)`. |
| `SplitEvent` | NOUVEAU (§3.1) | Trace d'un split. Dérivé d'un event `SPLIT_APPLIED`. |
| `TradeEvent` | NOUVEAU (§3.1) | StateMachineEvent enrichi (event_id, trade_id, ticker, timestamp liftés). |
| `TradeRecord` | NOUVEAU (§3.1) | Output principal — un par trade (EXECUTED ou CANCELLED). |
| `BuildResult` | NOUVEAU (§3.1) | Wrapper output : record + events. |
| `TradeRecordExitReason` | NOUVEAU (§3.2) Literal | 13 valeurs. Union de CancellationReason + ExitActionReason + END_OF_BACKTEST. |
| `date` | stdlib | Timing fields, payload events, ExitLeg.leg_date. |
| `uuid` | stdlib | `uuid.uuid4()` pour event_id. |
| `json` | stdlib | Sérialisation JSONL via `json.dumps`. |

---

## 10. Notes de relecture (engagements #4, #4-bis)

### Engagement #4 — Cohérence interne brief v1.0

**Vérification signatures ↔ pseudo-code §4** :
- `build_trade_record(order, ctx, final_state, events, exit_actions, trade_id, cancellation_reason)` : 7 args, retourne `BuildResult`. Cohérent §3.4 et §4.1.
- `_enrich_event(evt, trade_id)` : 2 args, retourne `TradeEvent`. Cohérent §4.2.
- `_build_cancelled_record(order, trade_id, cancellation_reason, enriched_events)` : 4 args, retourne `TradeRecord`. Cohérent §4.3.
- `_build_executed_record(order, ctx, final_state, events, exit_actions, trade_id, enriched_events)` : 7 args, retourne `TradeRecord`. Cohérent §4.4.
- `_compute_pnl(ctx, exits, fx_rate)` : 3 args, retourne 4-tuple float. Cohérent §4.5.
- `_compute_weighted_avg(exits)` : 1 arg, retourne `float | None`. Cohérent §4.6.
- `_compute_duration_days(entry_date, exits)` / `_compute_duration_weeks(...)` : 2 args, retournent `int | None`. Cohérent §4.7.
- `_derive_max_phase(events)` : 1 arg, retourne `Phase | None`. Cohérent §4.8.
- `_derive_regime_info(events)` : 1 arg, retourne `(Regime | None, int)`. Cohérent §4.9.
- `_derive_exit_reason(cancellation_reason, exit_actions, events)` : 3 args, retourne `TradeRecordExitReason`. Cohérent §4.10.
- `_derive_splits(events)` : 1 arg, retourne `tuple[SplitEvent, ...]`. Cohérent §4.11.
- `serialize_record_jsonl(record)` / `serialize_event_jsonl(event)` : 1 arg, retournent `str`. Cohérent §3.4 et §4.12.

**Vérification cohérence types §3 ↔ pseudo-code §4** :
- Tous les `TradeRecord` construits (CANCELLED §4.3 et EXECUTED §4.4) couvrent **exhaustivement** les 31 champs du §3.1. Vérifié.
- Tous les `ExitLeg` construits utilisent `leg_date`, `price`, `qty`, `reason` (4 champs). Vérifié.
- Tous les `SplitEvent` construits utilisent `split_date`, `ratio`, `qty_old`, `qty_new` (4 champs). Vérifié.
- Tous les `TradeEvent` construits utilisent `event_id`, `trade_id`, `ticker`, `timestamp`, `event_type`, `payload` (6 champs). Vérifié.

**Vérification cohérence avec convention Phase 3b** :
- Naming lowercase : `r_initial`, `target_r1`, `target_r2`, `pnl_r`, `pnl_dollars`, `pnl_eur`, `pnl_pct`, `qty_initial`, `risk_budget_eur`, `fx_rate_usd_per_eur` ✓
- Frozen+slots : tous les nouveaux types ✓
- Pas de mutation : tout passe par construction nouvelle instance ✓
- Pas de side effect : no logging, no I/O ✓
- Module pur : aucun import `logging`, `pathlib.Path.write*`, etc. ✓
- Convention `ohlcv_date` dans payload events : préservée (lift depuis payload, pas de réécriture) ✓

**Vérification anti-monotonicité (engagement #2)** :
- Module 8 = pur builder, pas de conditions composées AND/OR sur fonctions partageant arguments.
- Le seul scan séquentiel (`_derive_max_phase`) utilise un dict de rang explicite, pas de monotonie cachée.
- **N/A pour ce module**.

### Engagement #4-bis — Vérification brief ↔ code livré post-`aeb5213`

**Pré-vérifications appliquées Round 1+2 stratège** :
- ✓ Lowercase naming lockée (TL-Q6) AVANT rédaction §3.1.
- ✓ `ExitAction(qty, execution_price, reason)` sans `date` confirmé (TL-Q8) AVANT rédaction §4.4.
- ✓ Convention `ohlcv_date` dans payload event confirmée (TL-Q5, TL-Q7) AVANT rédaction §4.2.
- ✓ Module 6 events lower_snake (`order_executed`/`order_cancelled`) vs modules 4-5-7 SCREAMING explicit (asymétrie IDEA-012) AVANT rédaction §4.8.
- ✓ `TradeContext` jamais muté en cours de vie de trade hors corporate_actions (DEC-B module 7) — propagé au `entry_date`, `entry_price`, etc.

**Open questions résiduelles flaggées Appendix A** : 4 questions structurelles non-bloquantes pour le brief mais **bloquantes avant code**. L'agent **DOIT** les surfacer en pre-code review et arbitrer avec le stratège AVANT toute écriture de code source.

---

## 11. Estimation et ressources

**Estimation v1.0** : 5-10 échanges agent (module simple, builder pur, pas de logique métier complexe). Fourchette basse de l'estimation handoff (10-15).

**Modules consommés (lecture seule)** :
- `strategy/types.py` : `PendingOrder`, `TradeContext`, `TradeState`, `Phase`, `Regime`, `StateMachineEvent`, `StateMachineEventType`, `ExitAction`, `ExitActionReason`, `CancellationReason`
- Aucune fonction des modules 1-7 appelée

**Modules à étendre** :
- `strategy/types.py` : ajout de `ExitLeg`, `SplitEvent`, `TradeEvent`, `TradeRecord`, `BuildResult`, `TradeRecordExitReason`, extension `StateMachineEventType` (+1), extension `ExitActionReason` (+1)

**Module à créer** :
- `strategy/trade_log.py` : `build_trade_record` (public), `serialize_record_jsonl` (public), `serialize_event_jsonl` (public), 11 helpers privés (`_enrich_event`, `_build_cancelled_record`, `_build_executed_record`, `_compute_pnl`, `_compute_duration_days`, `_compute_duration_weeks`, `_compute_weighted_avg`, `_derive_max_phase`, `_derive_regime_info`, `_derive_exit_reason`, `_derive_splits`), 1 constante (`_PHASE_RANK`)
- `tests/strategy/test_trade_log.py` : ~30 tests

**Tests régression** : 374 tests Phase 3b modules 1-7 + earnings doivent rester verts.

---

## Appendix A — Open questions à arbitrer en pre-code review (engagement #4-bis renforcé)

**Procédure obligatoire** : avant toute écriture de code source, l'agent doit :
1. Lire intégralement `src/trader_bot/strategy/types.py` post-`aeb5213` (ou commit HEAD)
2. Lire `src/trader_bot/strategy/exit_engine.py` (notamment payloads emit `REGIME_ENTERED` et `REGIME_CHANGED`)
3. Lire `src/trader_bot/strategy/state_machine.py` (notamment payloads emit `R1_HIT`, `BE_TRAVERSED`, `R2_HIT`)
4. Surfacer les divergences ci-dessous au stratège AVANT toute écriture (`workflow_phase_3b.md` procédure)

### A.1 Liste exhaustive `StateMachineEventType` post-`aeb5213`

**Question** : la spec `state_machine_design.md` §4.2 énumère 16 valeurs `EventType`, mais le brief module 7 v1.1 mentionne « 12 valeurs cumulées modules 4-5-6 » + 4 ajoutées module 7. Discrepancy 16 vs 12+4.

**Action agent** :
- Grep `Literal` dans `src/trader_bot/strategy/types.py`, extraire les valeurs exactes de `StateMachineEventType`.
- Confirmer le compte total (16 attendu : 3 lifecycle + 3 phase + 2 trailing + 2 stops + 2 corporate + 4 exit, mais module 6 a `order_executed`/`order_cancelled` lower_snake et la suite SCREAMING — réconciliation casing à confirmer).
- Confirmer présence de **chaque** event_type listé en §4.8 (`order_executed`, `R1_HIT`, `BE_TRAVERSED`, `R2_HIT`, `REGIME_ENTERED`).
- Si discrepancy : surfacer au stratège, ne pas coder.

### A.2 Clé exacte payload `REGIME_ENTERED` / `REGIME_CHANGED`

**Question** : le brief §4.9 assume clé `to_regime` (avec fallback `regime`). La clé exacte vit dans `exit_engine.py` au moment de l'émission.

**Action agent** :
- Grep `REGIME_ENTERED` et `REGIME_CHANGED` dans `src/trader_bot/strategy/exit_engine.py`.
- Lister les clés du payload pour ces deux event_types.
- Si la clé n'est PAS `to_regime`, surfacer et adapter `_derive_regime_info` au lieu de raise.

### A.3 Naming `R1_HIT` / `BE_TRAVERSED` / `R2_HIT`

**Question** : le brief §4.8 assume ces noms exacts pour les transitions de phase. À confirmer.

**Action agent** :
- Grep les transitions de phase dans `src/trader_bot/strategy/state_machine.py` et `exit_engine.py`.
- Confirmer les valeurs exactes dans `StateMachineEventType` Literal (peut-être `TARGET_R1_HIT` ? `BE_CROSSED` ? autres ?).
- Adapter `_derive_max_phase` mapping en conséquence.

### A.4 `Phase.PENDING` enum value

**Question** : `Phase` enum a-t-il une valeur `PENDING` ? Le brief §3.1 ne l'utilise pas (CANCELLED → `max_phase_reached = None`). Mais pour cohérence avec spec §5.1 ("max_phase_reached: PENDING si CANCELLED"), à confirmer.

**Action agent** :
- Grep `class Phase` dans `src/trader_bot/strategy/types.py`.
- Lister les valeurs : OPEN_RISK, OPEN_HALF_BE, OPEN_HALF_BE_PHYSICAL, OPEN_FREE, TRAILING, CLOSED — y a-t-il PENDING ?
- Si PENDING absent : confirmer décision brief (`None` pour CANCELLED). Si PENDING présent : optionnellement utiliser `Phase.PENDING` au lieu de `None` pour cohérence spec, mais ce serait un changement éditorial nécessitant validation stratège.

---

*Brief généré conjointement par Claude Strategist et Jean-Yves le 4 mai 2026. v1.0 Round 3 consolidé après validation Round 1 (TL-Q1 à TL-Q10) et Round 2 (TL-S1 à TL-S7) le même jour. Pre-code review obligatoire (Appendix A : 4 open questions structurelles) avant toute écriture de code source.*
