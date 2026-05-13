# Brief implémentation — `dashboard/endpoints/audit.py` (v1.0)

**Module** : 24 — Dashboard audit endpoints (4ème module Phase 5)
**Phase** : 5 — Safety + Dashboard FastAPI
**Source spec** : `docs/phase_5_plan.md` §3 module 24 + DEC-024 FastAPI app + DEC-017 PersistenceStore query methods
**Tests cibles** : `tests/dashboard/test_endpoints_audit.py`
**Coverage cible** : ≥ 95 % (pattern Phase 5 façade FastAPI — DEC-024 100 %)
**Dépendances code** :
- `dashboard/app.py` (DEC-024) — `create_app`, `get_persistence`
- `state/persistence.py` (DEC-017) — `PersistenceStore` query methods + dataclasses
- `safety/kill_switches.py` (DEC-022) — `KillSwitchTrigger` consumed via persistence
- `utils/logging.py` (DEC-006) — `logger`
- `fastapi` + `pydantic` (DEC-024)

**Auteurs spec** : Claude Strategist + Jean-Yves
**Date Round 1** : 2026-05-13 (post-DEC-024 module 23)
**HEAD agent attendu** : `<commit ce brief>` ou plus récent

---

## 1. Objectif

Implémenter les **endpoints API read-only audit** Phase 5 : `/api/events`,
`/api/trades`, `/api/runs`, `/api/kill_switches`. Pagination + filters.
JSON output Pydantic models. Consume `PersistenceStore` query methods
DEC-017.

**Contrats fondamentaux** :

1. **Read-only strict** v1.0 (PH5 contrat Plan §6) — pas d'endpoint
   POST/PUT/DELETE. Tous GET avec query params filters.
2. **Pagination uniforme** : `limit` + `offset` query params (PH5-Q8
   lock — pas de cursor pagination v1.0, simple offset). Default
   `limit=50`, max `limit=500`.
3. **Filters communs** : `since` (datetime ISO) + `until` (datetime
   ISO) + filtres spécifiques par endpoint.
4. **Pydantic response models** stricts (frozen+slots interdit
   Pydantic v2 — utiliser `model_config = ConfigDict(frozen=True)`).
5. **DI via `Depends(get_persistence)`** (DEC-024) — pas d'instance
   globale.
6. **Mount via `APIRouter`** dans `dashboard/app.py` (extension
   `create_app` pour wirer le router — petite modif à DEC-024 acceptée
   ici via `extend_app_with_audit_router(app)` helper public **dans
   le module 24** — pas de modif `app.py` verrouillé).
7. **Logging structured** : `logger.bind(event="audit_*", endpoint=..., n_results=...)`.
8. **Mode-agnostic** : endpoints fonctionnent en PAPER ou BACKTEST
   (read-only n'a pas de risque mode).
9. **Error handling** : 404 si row non trouvée (e.g. `/api/runs/{run_id}` inexistant), 422 si query param invalide (FastAPI auto), 500 si PersistenceError (logué).

---

## 2. Décisions verrouillées (rappel)

| ID | Décision | Source |
|---|---|---|
| **PH5-D18** | Read-only API strict v1.0 | Plan Phase 5 §6 |
| **PH5-D19** | Pagination offset/limit (PAS cursor v1.0) | PH5-Q8 |
| **PH5-D20** | Pydantic v2 response models | DEC-024 héritage |
| **PH5-D21** | DI via Depends(get_persistence) | DEC-024 |
| **PH5-D22** | APIRouter mount via extension helper (PAS modif app.py verrouillé) | Architecture découplée |

---

## 3. API publique

### 3.1 `dashboard/endpoints/__init__.py`

```python
"""Dashboard endpoints — Phase 5 modules 24 + 25.

Module 24: audit (read-only API)
Module 25 (next): web (jinja2 templates)
"""

from trader_bot.dashboard.endpoints.audit import (
    audit_router,
    extend_app_with_audit_router,
)

__all__ = ["audit_router", "extend_app_with_audit_router"]
```

### 3.2 `dashboard/endpoints/audit.py` — router + endpoints

```python
audit_router = APIRouter(prefix="/api", tags=["audit"])


# Pydantic response models

class PaginatedResponse(BaseModel):
    """Generic paginated response envelope."""

    model_config = ConfigDict(frozen=True)

    items: list[Any]
    total: int                    # total count (full table OR filtered)
    limit: int
    offset: int


class EventResponse(BaseModel):
    """Events_ledger row (DEC-017 EventRecord)."""

    model_config = ConfigDict(frozen=True)

    event_id: str
    timestamp: datetime
    run_id: str | None
    trade_id: str | None
    event_type: str
    payload: dict[str, Any]


class TradeStateResponse(BaseModel):
    """trades_state row (DEC-017 TradeStateSnapshot)."""

    model_config = ConfigDict(frozen=True)

    trade_id: str
    ticker: str
    signal_date: date
    breakout_date: date | None
    entry_date: date | None
    exit_date: date | None
    phase: str
    current_regime: str | None
    entry_price: float | None
    stop_current: float | None
    target_r1: float | None
    target_r2: float | None
    qty_initial: int | None
    qty_remaining: int | None
    pnl_r: float
    pnl_eur: float
    risk_budget_eur: float
    fx_rate_used: float
    last_update_at: datetime
    exit_reason: str | None


class RunResponse(BaseModel):
    """runs row (DEC-017 RunRecord)."""

    model_config = ConfigDict(frozen=True)

    run_id: str
    started_at: datetime
    completed_at: datetime | None
    cycle_type: str
    config_hash: str
    universe_size: int
    n_signals_eval: int
    n_orders_placed: int
    status: str
    error_msg: str | None


class KillSwitchTriggerResponse(BaseModel):
    """kill_switches_log row (DEC-017 KillSwitchTrigger)."""

    model_config = ConfigDict(frozen=True)

    trigger_id: str
    triggered_at: datetime
    switch_name: str
    severity: str
    reason: str
    resolved_at: datetime | None
    resolution_note: str | None


# Endpoints

@audit_router.get("/events", response_model=PaginatedResponse)
def get_events(
    persistence: PersistenceStore = Depends(get_persistence),
    *,
    run_id: str | None = None,
    trade_id: str | None = None,
    event_type: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int = 50,
    offset: int = 0,
) -> PaginatedResponse:
    """GET /api/events — query events_ledger with filters.

    Filters: run_id, trade_id, event_type, since, until.
    Pagination: limit (default 50, max 500), offset (default 0).
    """


@audit_router.get("/trades", response_model=PaginatedResponse)
def get_trades(
    persistence: PersistenceStore = Depends(get_persistence),
    *,
    ticker: str | None = None,
    phase: str | None = None,
    only_active: bool = False,    # phase != 'CLOSED'
    since: date | None = None,
    until: date | None = None,
    limit: int = 50,
    offset: int = 0,
) -> PaginatedResponse:
    """GET /api/trades — query trades_state with filters."""


@audit_router.get("/trades/{trade_id}", response_model=TradeStateResponse)
def get_trade_by_id(
    trade_id: str,
    persistence: PersistenceStore = Depends(get_persistence),
) -> TradeStateResponse:
    """GET /api/trades/{trade_id} — fetch single trade row.

    Raises HTTPException(404) if trade_id not found.
    """


@audit_router.get("/runs", response_model=PaginatedResponse)
def get_runs(
    persistence: PersistenceStore = Depends(get_persistence),
    *,
    cycle_type: str | None = None,
    status: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int = 50,
    offset: int = 0,
) -> PaginatedResponse:
    """GET /api/runs — query runs with filters."""


@audit_router.get("/runs/{run_id}", response_model=RunResponse)
def get_run_by_id(
    run_id: str,
    persistence: PersistenceStore = Depends(get_persistence),
) -> RunResponse:
    """GET /api/runs/{run_id} — fetch single run row."""


@audit_router.get("/kill_switches", response_model=PaginatedResponse)
def get_kill_switches(
    persistence: PersistenceStore = Depends(get_persistence),
    *,
    switch_name: str | None = None,
    severity: str | None = None,
    only_unresolved: bool = False,  # resolved_at IS NULL
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int = 50,
    offset: int = 0,
) -> PaginatedResponse:
    """GET /api/kill_switches — query kill_switches_log with filters."""


# Public helper to extend the FastAPI app from module 23

def extend_app_with_audit_router(app: FastAPI) -> None:
    """Mount audit_router on the given FastAPI app.

    Called by caller (module 26 CLI or tests) to add audit endpoints.
    Pattern PH5-D22: extension via helper, PAS de modif app.py verrouillé
    DEC-024.

    Usage::

        app = create_app(persistence)
        extend_app_with_audit_router(app)
    """
    app.include_router(audit_router)
```

---

## 4. Localisation fichiers

### 4.1 Fichiers créés

```
src/trader_bot/dashboard/endpoints/__init__.py          (NEW, ~15 lignes)
src/trader_bot/dashboard/endpoints/audit.py             (NEW, ~400-500 lignes)
tests/dashboard/test_endpoints_audit.py                 (NEW, ~400-500 lignes, ~30-35 tests)
```

### 4.2 Fichiers modifiés

```
tests/dashboard/_factories.py                           (+30-50 lignes — seed data builders : make_seeded_persistence)
```

### 4.3 PersistenceStore methods consommés (DEC-017)

Trader Round 2 doit vérifier que les méthodes suivantes existent ou
peuvent être appelées avec query params :

- `persistence.query_events(...)` — DEC-017 existe.
- `persistence.get_active_trades()` + `persistence.get_trade(trade_id)` — DEC-017 existe.
- `persistence.get_run(run_id)` — DEC-017 existe.
- **Pour `/api/trades` avec filtres** : `query_events` ne couvre que events. Si pas de `query_trades(ticker=..., phase=...)` dans DEC-017, **construire SQL ad-hoc dans audit.py** via `persistence._conn` ? ❌ **INTERDIT** (private). Mieux : **proposer extension PersistenceStore via lock v1.1 module 18** ou utiliser `get_active_trades()` + filtrer Python-side avec pagination après.
- Trader Round 2 confronte le brief à la réalité DEC-017 et propose solution Round 3 (filtre côté Python OK pour v1.0 — volumétrie SQLite paper trading reste modeste).

---

## 5. Open questions Round 1 (AU-Q1..10)

### AU-Q1 — Préfixe API

**Question** : `/api/...` ou `/api/v1/...` ?

**Reco Strategist** : **`/api/`** v1.0 (simple). Versioning `/api/v1/`
Phase 6+ si breaking changes nécessaires.

### AU-Q2 — Pagination max limit

**Question** : 500 default max ou plus ?

**Reco Strategist** : **500 max** par défaut. Bloque si caller demande
`limit > 500` (FastAPI Query `le=500`). Protège backend SQLite.

### AU-Q3 — Filtre date ISO format

**Question** : `since=2026-05-13T10:00:00` ou `since=2026-05-13` ?

**Reco Strategist** : **datetime ISO 8601** pour `/api/events` et
`/api/runs` et `/api/kill_switches` (timestamp précis). **date** pour
`/api/trades` (signal_date/entry_date sont des dates). FastAPI valide
automatiquement les types.

### AU-Q4 — Total count cost SQLite

**Question** : `PaginatedResponse.total` requiert `COUNT(*)` query
supplémentaire — coût acceptable ?

**Reco Strategist** : **OUI** v1.0. SQLite SELECT COUNT sur tables
indexées (DEC-017 indexes idx_*) reste rapide pour volumes paper
trading. Si Phase 6 PILOT révèle latence, optimiser ad-hoc.

### AU-Q5 — Trade by id endpoint

**Question** : `/api/trades/{trade_id}` séparé ou inline via filter ?

**Reco Strategist** : **séparé** (`/api/trades/{trade_id}`) — RESTful
+ retourne 404 propre si non trouvé.

### AU-Q6 — Filter `only_active` trades

**Question** : booléen qui filtre `phase != 'CLOSED'` ?

**Reco Strategist** : **OUI** + filtre phase explicite override.

### AU-Q7 — `only_unresolved` kill switches

**Question** : booléen filtre `resolved_at IS NULL` ?

**Reco Strategist** : **OUI** — utile pour dashboard live (kill
switches actifs).

### AU-Q8 — Error 500 PersistenceError

**Question** : catch ou propager ?

**Reco Strategist** : **catch + log + raise HTTPException(500)** avec
detail générique « persistence error » (ne pas leak SQL details).
Détails dans logs serveur.

### AU-Q9 — Pydantic v2 frozen via ConfigDict

**Question** : `model_config = ConfigDict(frozen=True)` cohérent
HealthResponse DEC-024 ?

**Reco Strategist** : **OUI** — pattern uniforme dashboard.

### AU-Q10 — Helpers conversion DEC-017 dataclass → Pydantic

**Question** : helpers `_event_to_response`, `_trade_to_response`, etc. ?

**Reco Strategist** : **OUI**, helpers privés `_to_response` pour
chaque type. Conversion dataclass → Pydantic via `.model_validate`
ou champ-par-champ. Si DEC-017 dataclasses sont déjà Pydantic-
compatible (frozen+slots dict-like), `.model_validate` direct OK.

---

## 6. Cas extrêmes (AU1-AU10) → mapping tests

| ID | Cas | Test attendu |
|---|---|---|
| **AU1** | GET /api/events vide | `test_au1_events_empty_returns_empty_list` |
| **AU2** | GET /api/events avec filtres | `test_au2_events_with_filters` |
| **AU3** | GET /api/events limit + offset | `test_au3_events_pagination` |
| **AU4** | GET /api/trades only_active | `test_au4_trades_active_filter` |
| **AU5** | GET /api/trades/{id} not found 404 | `test_au5_trade_not_found_404` |
| **AU6** | GET /api/runs filter status | `test_au6_runs_filter_status` |
| **AU7** | GET /api/kill_switches only_unresolved | `test_au7_kill_switches_unresolved` |
| **AU8** | limit > 500 → 422 validation | `test_au8_limit_too_high_422` |
| **AU9** | PersistenceError → 500 | `test_au9_persistence_error_500` |
| **AU10** | `extend_app_with_audit_router` mount OK | `test_au10_extension_mounts_routes` |

---

## 7. Tests attendus

### 7.1 Fichiers

```
tests/dashboard/test_endpoints_audit.py     (~400-500 lignes, ~30-35 tests)
tests/dashboard/_factories.py               (+30-50 lignes — make_seeded_persistence avec sample data)
```

### 7.2 Catégories

- **TestExtension** (AU10 + 1) : helper mounts routes correctly.
- **TestEvents** (AU1-AU3 + 4-5) : empty, filters combinatorics,
  pagination.
- **TestTrades** (AU4-AU5 + 4-5) : active filter, by_id 200/404,
  pagination.
- **TestRuns** (AU6 + 3-4) : filters status/cycle_type, by_id, pagination.
- **TestKillSwitches** (AU7 + 3-4) : unresolved filter, severity filter, pagination.
- **TestValidation** (AU8 + 2-3) : limit/offset edge cases, FastAPI
  422 responses.
- **TestErrorHandling** (AU9 + 2) : PersistenceError → 500.
- **TestPydanticConversion** (3 tests) : dataclass → response model
  fidélité.

### 7.3 Coverage cible

≥ **95 %** combined `dashboard/*` (cumul avec DEC-024 100 %). Plateau
Bucket D acceptable sur error handlers FastAPI internes.

---

## 8. Conventions Phase 5 (héritées)

- **#1 symbolique** : factories réutilisent PersistenceStore tmp_path
  DEC-024 + extension `make_seeded_persistence`.
- **#2 anti-monotonicité** : 5 endpoints × paginate × filters × success/404/500.
- **#3 types exhaustifs** : 5 Pydantic response models + Optional
  query params + Literal valeurs (status/severity/cycle_type/phase).
- **#4-bis cohérence brief↔code** :
  - GREP impératif Round 2 : `PersistenceStore` methods réelles
    (DEC-017) — confirmer `query_events`, `get_active_trades`,
    `get_trade`, `get_run`, `get_kill_switches_log` existent OU
    proposer alternative.
  - `fastapi.APIRouter` + `fastapi.Depends` + `fastapi.HTTPException`
    + `fastapi.Query` API.
  - Pydantic v2 `ConfigDict` import path.
- **#6 coverage report par fichier**.
- **GF-2 délégué** + **GF-7 + GF-8**.

---

## 9. Interdits stricts

- ❌ Modifier `src/trader_bot/dashboard/app.py` (DEC-024 verrouillé).
- ❌ Modifier `src/trader_bot/{strategy,backtest,reporting,data,utils,
  broker,state,scheduler,pipeline,safety}/*` (verrouillés DEC-001 → DEC-024).
- ❌ Endpoint POST/PUT/DELETE (read-only strict v1.0).
- ❌ Auth v1.0 (PH5-Q6 lock).
- ❌ Accès `persistence._conn` ou `_private` (cohérent R3-D1 DEC-014).
- ❌ Modif `state/persistence.py` (DEC-017 verrouillé — si besoin
  méthode supplémentaire, lock v1.1 module 18 séparé).
- ❌ `git push` (GF-1).

---

## 10. Pre-flight Round 2 (avant écriture code)

Trader doit en Round 2 :

1. Confirmer HEAD = `<commit ce brief>`.
2. **Grep #4-bis impératif** sur :
   - `PersistenceStore` méthodes publiques disponibles (DEC-017) :
     `query_events`, `get_active_trades`, `get_trade`, `get_run`,
     `get_kill_switches_log` (?). Si manquant : RFC + proposer
     extension lock v1.1 module 18.
   - `fastapi.APIRouter` + `Depends` + `HTTPException` + `Query`.
   - Pydantic v2 `ConfigDict` import.
   - DEC-017 dataclasses fields exhaustifs (cohérence response
     models).
3. Répondre aux 10 AU-Q1..10.
4. Estimer effort.
5. Signaler tout écart.

### Format Round 2 attendu

```
=== Round 2 — Pre-code review brief_dashboard_audit_v1_0.md ===

§1 HEAD pré-code : <hash>
§2 Pre-flight grep #4-bis :
   - PersistenceStore methods réelles : <vérifié liste exhaustive>
   - fastapi.APIRouter / Depends / HTTPException / Query : <vérifié>
   - Pydantic v2 ConfigDict : <vérifié>
   - DEC-017 dataclasses fields : <vérifié cohérence response models>
§3 Réponses AU-Q1..10 : <agree / contre-prop / RFC>
§4 API à étendre : <liste>
§5 Effort estimé : <S/M/L + heures>
§6 Écarts design↔réalité : <0 ou liste — incl. PersistenceStore methods manquantes>
§7 Verdict : READY / BLOQUÉ / RFC
```

---

## 11. Livrable Round 3

### Code

- `src/trader_bot/dashboard/endpoints/__init__.py` (~15 lignes).
- `src/trader_bot/dashboard/endpoints/audit.py` (~400-500 lignes).

### Tests

- `tests/dashboard/_factories.py` extension (+30-50 lignes).
- `tests/dashboard/test_endpoints_audit.py` (~400-500 lignes, ~30-35 tests).
- Coverage ≥ 95 % combined.

### Bridge

Append `bridge/inbox-strategist.md` avec verdict + coverage.

### Commits (3-5 séparés)

```
feat(dashboard): add audit Pydantic response models
feat(dashboard): implement audit router + 5 endpoints
feat(dashboard): add extend_app_with_audit_router helper
test(dashboard): cover AU1-AU10 + 30-35 tests + seeded persistence factory
trader: report module 24 dashboard/endpoints/audit ACCEPTANCE READY
```

---

## 12. Effort estimé

**M (medium, 8-12h)** :
- Pydantic response models (5 types) : 1h
- 5 endpoints + helpers : 3-4h
- `extend_app_with_audit_router` : 0.5h
- Factories extension : 0.5h
- Tests AU1-AU10 + 30-35 tests : 3-4h
- Lint + handoff : 0.5h

Plan Phase 5 §3 estime M (8-12h). Cohérent.

---

## 13. Note méta — Module 24 = 4ème module Phase 5

Module 24 livraison + DEC-025 acceptance → GO module 25 `dashboard/
endpoints/web.py + templates` brief Round 1 (le plus gros L).

Path critique Phase 5 :
1. ✅ Module 21 safety/kill_switches.py (DEC-022)
2. ✅ Module 22 safety/alerts.py (DEC-023)
3. ✅ Module 23 dashboard/app.py (DEC-024)
4. ⏳ Module 24 dashboard/endpoints/audit.py (**ce brief**)
5. Module 25 dashboard/endpoints/web.py + templates (gros L, 12-18h)
6. Module 26 dashboard/main.py CLI
7. (Optionnel) Module 20 reporting/daily_summary.py
8. Mini-handoff Phase 5 close + tag `v1.2.0-phase-5-safety-dashboard`
9. GO paper trading effectif 6-8 sem (août-septembre 2026)

---

*Brief implémentation module 24 (`dashboard/endpoints/audit.py`) v1.0
rédigé par Claude Strategist le 13 mai 2026. **4ème brief implémentation
Phase 5.** Discipline non-overlap : Trader Round 2 pre-code review puis
Strategist lock v1.1 si besoin puis Round 3 implémentation. Pattern
Phase 3b/4/4bis/5 reproduit (41 cycles bidirectionnels cumulés).*

---

## ADDENDUM v1.1 — 2026-05-13 (post-Round 2 RFC ⚠️) — Lock Path A

Le Round 2 Trader (`4390591`) a remonté un écart §6.1 BLOQUANT
légitime : DEC-017 `PersistenceStore` méthodes publiques insuffisantes
pour `/api/runs` list (absent), `/api/trades` query filtré (pas de
`list_trades` générique), et filtres limités pour `/api/events` /
`/api/kill_switches`. Strategist GF-8 #4-bis confirme 4/4 claims par
grep direct + 0 call-site src/ pour breaking signature.

**Décision retenue : Path A** — extension module 18 minimale, 4
méthodes read-only paginated. Spec complète et signatures détaillées
dans `bridge/inbox-trader.md` section "Lock v1.1 module 24 (post-Round
2 RFC ⚠️) — GO Path A direct" (2026-05-13).

Synthèse :
- **L1 (NEW)** `list_runs(*, cycle_type, status, since, until, limit=50, offset=0) -> (rows, total)`.
- **L2 (NEW)** `list_trades(*, ticker, phase, only_active=False, since, until, limit=50, offset=0) -> (rows, total)` — phase explicite gagne sur only_active.
- **L3 (EXTEND BREAKING)** `query_events(*, ..., until, offset, limit=100) -> (rows, total)` — return type tuple → (tuple, int).
- **L4 (EXTEND BREAKING)** `list_kill_triggers(*, switch_name, severity, unresolved_only, since, until, limit=100, offset=0) -> (rows, total)`.

Levée partielle DEC-017 : modif `src/trader_bot/state/persistence.py`
autorisée pour **ces 4 méthodes uniquement**. Schema SQL inchangé,
dataclasses inchangées, writes inchangés. Migration 24 call-sites
tests existants (`tests/state/test_persistence.py` + `tests/pipeline/
test_live.py`) sous mandate Round 3.

§6.2 mineur acquitté : `signal_date / breakout_date / entry_date /
exit_date` stockés str ISO côté DEC-017, Pydantic v2 `model_validate`
coerce auto → `date`. 1 test dédié `TestPydanticConversion`.

10/10 AU-Q1..10 confirmés Strategist (AGREE strict).

Effort Round 3 révisé : **11-15.5h cumulé** (~2-3h extension module
18 + ~1-1.5h tests pagination + ~0.5-1h migration tests existants +
~4-5h module 24 endpoints + ~3-4h tests AU1-AU10 + ~0.5-1h lint/
handoff).

Coverage cibles : module 18 ≥ **100 %** maintenu, module 24 ≥ **95 %**.

Pas de Round 2-bis. **GO Round 3 Path A direct.**

*Addendum v1.1 brief module 24 émis par Claude Strategist le
2026-05-13 post-Round 2 RFC ⚠️ Trader.*
