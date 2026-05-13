# Brief implémentation — `dashboard/app.py` (v1.0)

**Module** : 23 — FastAPI app setup (3ème module Phase 5)
**Phase** : 5 — Safety + Dashboard FastAPI
**Source spec** : `docs/phase_5_plan.md` §3 module 23 + CLAUDE.md stack `fastapi + jinja2`
**Tests cibles** : `tests/dashboard/test_app.py`
**Coverage cible** : ≥ 95 % (pattern Phase 5 façade — DEC-022 100 %, DEC-023 99.7 %)
**Dépendances code** :
- `state/persistence.py` (DEC-017) — `PersistenceStore` read-only injecté via DI
- `utils/logging.py` (DEC-006) — `logger`
- `fastapi` (déjà installé via reporting Phase 3b — vérifier version) + nouvelle dep `uvicorn` (à ajouter Round 3) + `httpx` (test dep)

**Auteurs spec** : Claude Strategist + Jean-Yves
**Date Round 1** : 2026-05-13 (post-DEC-023 module 22)
**HEAD agent attendu** : `<commit ce brief>` ou plus récent

---

## 1. Objectif

Implémenter le **squelette FastAPI** Phase 5 : factory `create_app(...)`,
lifespan, dependencies injection `PersistenceStore` read-only,
middleware CORS, health check `/healthz`. **PAS d'endpoints métier**
v1.0 — réservés modules 24 (audit) + 25 (web).

**Contrats fondamentaux** :

1. **Factory pattern** `create_app(persistence)` qui retourne `FastAPI`
   instance. Permet à tests + module 26 (CLI) d'instancier sans
   side-effects au import.
2. **PersistenceStore read-only** côté dashboard (PH5 contrat Plan §6).
   Pas d'endpoint d'écriture v1.0 (pas de cancel order, pas de
   modification trades_state).
3. **Lifespan async context manager** :
   - **Startup** : log « dashboard starting », instance ready.
   - **Shutdown** : log « dashboard stopping », close persistence si
     pas géré par caller.
4. **Dependency injection** via `fastapi.Depends` :
   - `get_persistence() -> PersistenceStore` (renvoie l'instance
     injectée au create_app).
5. **Health check `/healthz`** : retourne `{"status": "ok",
   "schema_version": int, "operating_mode": str}` après lecture
   `PersistenceStore.get_schema_version()`.
6. **CORS middleware** : default `allow_origins=["*"]` pour
   localhost dev (PH5-Q6 — auth = aucune v1.0, localhost only).
   Configurable via env `TRADER_BOT_DASHBOARD_CORS_ORIGINS` (comma-
   separated).
7. **Mode-aware safety** : `create_app(persistence)` accepte
   `operating_mode: Literal["PAPER_TRADING", "BACKTEST"]` (héritage
   GF-2) et **expose** via `/healthz`. PAS de refus instantiation
   v1.0 (le dashboard peut tourner en mode BACKTEST pour visualiser
   un backtest historique). Refus dur PILOT/AUTONOMOUS sans confir-
   mation explicite.
8. **Aucun endpoint métier** v1.0 — réservés modules 24 + 25.
9. **Tests via `httpx.AsyncClient` + `TestClient`** (FastAPI test
   tooling). Pas de uvicorn réel dans pytest.

---

## 2. Décisions verrouillées (rappel)

| ID | Décision | Source |
|---|---|---|
| **PH5-D12** | Factory pattern `create_app(persistence)` | FastAPI best practice |
| **PH5-D13** | PersistenceStore read-only côté dashboard v1.0 | Plan Phase 5 §6 |
| **PH5-D14** | Lifespan async context manager | FastAPI 0.95+ pattern |
| **PH5-D15** | CORS default `["*"]` localhost only | PH5-Q6 |
| **PH5-D16** | Mode-aware `/healthz` expose operating_mode | GF-2 héritage |
| **PH5-D17** | Aucun endpoint métier v1.0 (réservés modules 24 + 25) | Plan Phase 5 §4 |

---

## 3. API publique

### 3.1 `dashboard/__init__.py`

```python
"""Dashboard layer — Phase 5 modules 23-26.

Module 23: FastAPI app setup + lifespan + DI.
Module 24 (next): audit endpoints.
Module 25 (next): web endpoints + jinja2 templates.
Module 26 (next): CLI entry uvicorn.
"""

from trader_bot.dashboard.app import (
    DashboardConfig,
    create_app,
    get_persistence,
)

__all__ = ["DashboardConfig", "create_app", "get_persistence"]
```

### 3.2 `dashboard/app.py`

```python
@dataclass(frozen=True, slots=True)
class DashboardConfig:
    """Dashboard runtime config."""

    operating_mode: Literal["PAPER_TRADING", "BACKTEST"] = "PAPER_TRADING"
    cors_origins: tuple[str, ...] = ("*",)
    health_endpoint: str = "/healthz"
    api_prefix: str = "/api"
    web_prefix: str = ""           # root path for web pages

    @classmethod
    def from_env(cls, ...) -> DashboardConfig: ...


def create_app(
    persistence: PersistenceStore,
    config: DashboardConfig | None = None,
) -> FastAPI:
    """Build a FastAPI app instance.

    Per PH5-D12 factory pattern. Tests instantiate without side-effects.

    Args:
        persistence: PersistenceStore read-only (PH5-D13).
        config: Optional config (defaults via DashboardConfig()).

    Returns:
        FastAPI instance ready to be served by uvicorn (module 26 CLI).

    Raises:
        ValueError: If persistence.operating_mode != ('PAPER_TRADING',
            'BACKTEST') (refus dur PILOT/AUTONOMOUS sans confirmation
            explicite — GF-2 héritage prudent v1.0).
    """


# Dependency injection.
def get_persistence(request: Request) -> PersistenceStore:
    """FastAPI dependency to access the injected PersistenceStore.

    Available as ``Depends(get_persistence)`` in route handlers.
    Lives in app.state.persistence (set by create_app).
    """
```

### 3.3 Helpers privés / endpoints internes

```python
def _build_lifespan(persistence: PersistenceStore) -> AsyncContextManager:
    """Build lifespan context manager. Logs startup + shutdown,
    optionally closes persistence on shutdown (if caller didn't)."""

def _register_health_endpoint(app: FastAPI, config: DashboardConfig) -> None:
    """Register GET /healthz route returning HealthResponse."""

def _register_cors_middleware(app: FastAPI, config: DashboardConfig) -> None: ...


class HealthResponse(BaseModel):
    """Pydantic response model for /healthz."""
    status: Literal["ok", "degraded"] = "ok"
    schema_version: int
    operating_mode: Literal["PAPER_TRADING", "BACKTEST"]
```

---

## 4. Localisation fichiers

### 4.1 Fichiers créés

```
src/trader_bot/dashboard/__init__.py        (NEW, ~25 lignes re-exports)
src/trader_bot/dashboard/app.py             (NEW, ~250-350 lignes)
tests/dashboard/__init__.py                 (NEW, 0 lignes)
tests/dashboard/_factories.py               (NEW, ~50-80 lignes — PersistenceStore in-memory builder, MockConfig)
tests/dashboard/test_app.py                 (NEW, ~250-350 lignes, ~20-25 tests)
```

### 4.2 Fichiers modifiés

```
pyproject.toml                              (+2 deps : uvicorn>=0.27, httpx>=0.27 dev)
```

### 4.3 Aucune nouvelle config YAML

DashboardConfig consume directement (pas de `configs/dashboard.yaml`
v1.0). Si Jean-Yves veut tunes en YAML, future Phase 5+.

---

## 5. Open questions Round 1 (DA-Q1..10)

### DA-Q1 — FastAPI version

**Question** : pin minimum ?

**Reco Strategist** : **`fastapi>=0.110`** (lifespan API stable depuis
0.95 mais 0.110+ inclut Starlette 0.36 stable). Si déjà installé via
reporting Phase 3b, vérifier en Round 2.

### DA-Q2 — uvicorn ajout pyproject.toml

**Question** : dep production ou dev only ?

**Reco Strategist** : **production dep** (`uvicorn>=0.27` dans
`[project.dependencies]`). Module 26 CLI utilise uvicorn pour lancer.
Cohérent pattern `ib_insync` DEC-016 + `apscheduler` DEC-019.

### DA-Q3 — httpx test dep

**Question** : dans `[project.optional-dependencies] dev` ?

**Reco Strategist** : **OUI** `httpx>=0.27` dans `dev` group (FastAPI
TestClient utilise httpx). Cohérent pattern `pytest>=8.0` + `ruff>=0.3`.

### DA-Q4 — CORS allow_origins default

**Question** : `["*"]` permissif ou explicite localhost ?

**Reco Strategist** : **`["*"]`** v1.0 (localhost dev, pas exposé
internet). Plus simple. Phase 5+ resserrer si Jean-Yves expose hors
localhost.

### DA-Q5 — Auth dashboard v1.0

**Question** : Basic auth ? OAuth ? Aucune ?

**Reco Strategist** : **AUCUNE** v1.0 (PH5-Q6 lock). Localhost only.
Phase 6+ ajoutera Basic auth si Jean-Yves expose le dashboard sur
un VPN ou tunnel.

### DA-Q6 — `/healthz` schema_version source

**Question** : `PersistenceStore.get_schema_version()` (DEC-017) ?

**Reco Strategist** : **OUI** — appel à `persistence.get_schema_version()`
au moment du GET. Si raise → `HealthResponse.status="degraded"` au
lieu de "ok". Test dédié.

### DA-Q7 — Refus modes non-PAPER/BACKTEST

**Question** : `create_app` raise sur PILOT/AUTONOMOUS ?

**Reco Strategist** : **OUI** `ValueError` au create_app. Dashboard
v1.0 ne supporte que PAPER_TRADING/BACKTEST. Phase 6+ ajoutera PILOT
quand kill switches sont wired et que tests sont prêts.

### DA-Q8 — Lifespan close persistence ?

**Question** : `lifespan.shutdown` close persistence ?

**Reco Strategist** : **OUI mais idempotent**. Si caller a déjà
close (e.g. module 26 CLI manages lifecycle externe), `close()`
est idempotent (DEC-017 contract). Pattern défensif.

### DA-Q9 — `app.state.persistence` ou class-level singleton

**Question** : où stocker PersistenceStore pour DI ?

**Reco Strategist** : **`app.state.persistence`** (FastAPI app state
mechanism). `get_persistence(request: Request)` lit
`request.app.state.persistence`. Permet tests d'override facilement
via `app.state.persistence = mock_store`.

### DA-Q10 — Tests : TestClient sync ou AsyncClient async ?

**Question** : FastAPI offre les 2.

**Reco Strategist** : **TestClient sync** v1.0 (simpler, cohérent
pattern Phase 4 modules sync). AsyncClient `httpx.AsyncClient` reste
disponible si tests integration WebSocket Phase 6+.

---

## 6. Cas extrêmes (DA1-DA7) → mapping tests

| ID | Cas | Test attendu |
|---|---|---|
| **DA1** | `create_app(persistence_PAPER_TRADING)` succès | `test_da1_create_app_paper_mode_success` |
| **DA2** | `create_app(persistence_BACKTEST)` succès | `test_da2_create_app_backtest_mode_success` |
| **DA3** | `create_app(persistence_PILOT)` raise ValueError | `test_da3_create_app_pilot_mode_raises` |
| **DA4** | GET `/healthz` ok | `test_da4_health_endpoint_returns_ok` |
| **DA5** | GET `/healthz` degraded (schema mismatch) | `test_da5_health_endpoint_degraded_on_schema_error` |
| **DA6** | Lifespan startup + shutdown logs | `test_da6_lifespan_logs_startup_and_shutdown` |
| **DA7** | CORS middleware accepts cross-origin | `test_da7_cors_allows_cross_origin_request` |

---

## 7. Tests attendus

### 7.1 Fichiers

```
tests/dashboard/_factories.py        (~50-80 lignes — PersistenceStore in-memory builder)
tests/dashboard/test_app.py          (~250-350 lignes, ~20-25 tests)
```

### 7.2 Catégories

- **TestDashboardConfig** (3 tests) : defaults, from_env, validation.
- **TestCreateApp** (DA1-DA3 + 3-4 tests) : modes acceptés/refusés,
  config injection, custom CORS.
- **TestHealthEndpoint** (DA4+DA5 + 2 tests) : OK, degraded, fields
  cohérents.
- **TestLifespan** (DA6 + 2 tests) : startup log, shutdown log,
  idempotent close.
- **TestCORS** (DA7 + 2 tests) : permissive default, restricted from
  env.
- **TestDependencyInjection** (2-3 tests) : get_persistence returns
  injected instance, override via state.

### 7.3 Coverage cible

≥ **95 %** combined. Plateau Bucket D acceptable sur :
- `lifespan.shutdown` exceptions defensive (mockable OK).
- CORS middleware integration branches.

---

## 8. Conventions Phase 5 (héritées)

- **#1 symbolique** : `tests/dashboard/_factories.py` réutilise
  `PersistenceStore` tmp_path (cohérent module 18/21).
- **#2 anti-monotonicité** : 2 operating_mode (PAPER/BACKTEST) ×
  health ok/degraded × CORS default/custom.
- **#3 types exhaustifs** : `Literal["PAPER_TRADING", "BACKTEST"]` +
  Pydantic `HealthResponse` model + frozen+slots `DashboardConfig`.
- **#4-bis cohérence brief↔code** :
  - GREP impératif Round 2 : `fastapi.FastAPI` constructor signature,
    `fastapi.Depends`, `fastapi.Request`, `pydantic.BaseModel` API.
    `PersistenceStore.get_schema_version` DEC-017 signature.
- **#6 coverage report par fichier**.
- **GF-2 héritage** : refus dur PILOT/AUTONOMOUS (PH5-Q7 reco DA-Q7).
- **GF-7 + GF-8**.

---

## 9. Interdits stricts

- ❌ Modifier `src/trader_bot/{strategy,backtest,reporting,data,utils,
  broker,state,scheduler,pipeline,safety}/*` (TOUS verrouillés
  DEC-001 → DEC-023).
- ❌ Modifier autres configs verrouillés.
- ❌ Endpoint métier v1.0 (réservés modules 24+25).
- ❌ Endpoint d'écriture (read-only dashboard v1.0).
- ❌ Auth v1.0 (PH5-Q6 lock).
- ❌ Uvicorn réel dans pytest (TestClient suffit).
- ❌ `git push` sans validation Jean-Yves (GF-1).

---

## 10. Pre-flight Round 2 (avant écriture code)

Trader doit en Round 2 :

1. Confirmer HEAD = `<commit ce brief>`.
2. **Grep #4-bis impératif** sur :
   - `fastapi` version PyPI latest stable (>=0.110 attendu).
   - `fastapi.FastAPI` constructor + `lifespan` kwarg signature.
   - `fastapi.Depends` + `fastapi.Request` API.
   - `pydantic.BaseModel` API (2.x).
   - `PersistenceStore.get_schema_version` DEC-017 signature.
   - `uvicorn` PyPI version latest stable (>=0.27 attendu).
3. Répondre aux 10 DA-Q1..10.
4. Estimer effort.
5. Signaler tout écart design v1.0 ↔ réalité.

### Format Round 2 attendu

```
=== Round 2 — Pre-code review brief_dashboard_app_v1_0.md ===

§1 HEAD pré-code : <hash>
§2 Pre-flight grep #4-bis :
   - fastapi version PyPI : <X.Y.Z>
   - FastAPI constructor + lifespan : <vérifié>
   - Depends / Request / BaseModel : <vérifié>
   - PersistenceStore.get_schema_version : <vérifié>
   - uvicorn PyPI version : <X.Y.Z>
§3 Réponses DA-Q1..10 : <agree / contre-prop / RFC>
§4 API à étendre : <liste>
§5 Effort estimé : <S/M/L + heures>
§6 Écarts design↔réalité : <0 ou liste>
§7 Verdict : READY / BLOQUÉ / RFC
```

---

## 11. Livrable Round 3

### Code

- `src/trader_bot/dashboard/__init__.py` (~25 lignes).
- `src/trader_bot/dashboard/app.py` (~250-350 lignes).

### Tests

- `tests/dashboard/__init__.py` (0 lignes).
- `tests/dashboard/_factories.py` (~50-80 lignes).
- `tests/dashboard/test_app.py` (~250-350 lignes, ~20-25 tests).
- Coverage ≥ 95 % combined.

### `pyproject.toml`

- Ajouter `uvicorn>=0.27` dans `[project.dependencies]`.
- Ajouter `httpx>=0.27` dans `[project.optional-dependencies] dev`.

### Bridge

Append `bridge/inbox-strategist.md` avec verdict + coverage.

### Commits (3-4 séparés)

```
build(dashboard): add uvicorn + httpx deps
feat(dashboard): add DashboardConfig + HealthResponse Pydantic model
feat(dashboard): implement create_app factory + lifespan + DI + CORS + /healthz
test(dashboard): cover DA1-DA7 + 20-25 tests
trader: report module 23 dashboard/app ACCEPTANCE READY
```

---

## 12. Effort estimé

**S-M (medium-low, 5-8h)** :
- DashboardConfig + HealthResponse Pydantic + helpers privés : 1-2h
- `create_app` factory + lifespan + DI + CORS + health : 2-3h
- Factories PersistenceStore in-memory + tests fixtures : 1h
- Tests DA1-DA7 + 20-25 tests : 1-2h
- pyproject.toml deps + ruff + handoff : 0.5h

Plus court que module 21+22 grâce simplicité façade FastAPI vs business
logic. Cohérent estimation plan Phase 5 §3 (S-M 5-8h).

---

## 13. Note méta — Module 23 = 3ème module Phase 5

Module 23 livraison + DEC-024 acceptance → GO module 24
`dashboard/endpoints/audit.py` brief Round 1 (read-only audit API
endpoints).

Path critique Phase 5 :
1. ✅ Module 21 safety/kill_switches.py (DEC-022)
2. ✅ Module 22 safety/alerts.py (DEC-023)
3. ⏳ Module 23 dashboard/app.py (**ce brief**)
4. Module 24 dashboard/endpoints/audit.py
5. Module 25 dashboard/endpoints/web.py + templates (le plus gros L)
6. Module 26 dashboard/main.py CLI
7. (Optionnel) Module 20 reporting/daily_summary.py
8. Mini-handoff Phase 5 close + tag `v1.2.0-phase-5-safety-dashboard`
9. GO paper trading effectif 6-8 sem (août-septembre 2026)

---

*Brief implémentation module 23 (`dashboard/app.py`) v1.0 rédigé par
Claude Strategist le 13 mai 2026. **3ème brief implémentation Phase 5.**
Discipline non-overlap : Trader Round 2 pre-code review puis Strategist
lock v1.1 si besoin puis Round 3 implémentation. Pattern Phase 3b/4/4bis/5
reproduit (39 cycles bidirectionnels cumulés).*
