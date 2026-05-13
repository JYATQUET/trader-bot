# Brief implémentation — `dashboard/endpoints/web.py` + templates (v1.0)

**Module** : 25 — Dashboard web pages (5ème module Phase 5, le plus gros L)
**Phase** : 5 — Safety + Dashboard FastAPI
**Source spec** : `docs/phase_5_plan.md` §3 module 25 + DEC-024 FastAPI app + DEC-025 audit endpoints + DEC-015 reporting templates Phase 3b
**Tests cibles** : `tests/dashboard/test_endpoints_web.py` + `tests/dashboard/templates/test_render.py`
**Coverage cible** : ≥ 90 % combined (template rendering = pattern reporting Phase 3b DEC-015 `html_report` 95.4 %)
**Dépendances code** :
- `dashboard/app.py` (DEC-024) — `create_app`, `get_persistence`
- `dashboard/endpoints/audit.py` (DEC-025) — `PaginatedResponse`, response models, query helpers indirect
- `state/persistence.py` (DEC-017 + lock v1.1) — `list_runs`, `list_trades`, `query_events`, `list_kill_triggers`
- `reporting/html_report.py` (DEC-015) — pattern Jinja2 + Plotly CDN (existant, à NE PAS modifier, réutiliser conventions seulement)
- `jinja2` (déjà installé Phase 3b)
- `fastapi` (DEC-024) — `Request`, `HTMLResponse`, `Jinja2Templates`
- `utils/logging.py` (DEC-006) — `logger`

**Auteurs spec** : Claude Strategist + Jean-Yves
**Date Round 1** : 2026-05-13 (post-DEC-025 module 24)
**HEAD agent attendu** : `<commit DEC-025>` ou plus récent

---

## 1. Objectif

Implémenter les **5 pages web HTML** read-only Phase 5 servies par
Jinja2 templates :

1. `GET /` — overview dashboard (status + KPIs + last runs + active
   positions + unresolved kill switches summary).
2. `GET /signals/today` — signaux du jour (table trades phase
   `SIGNAL` / `BREAKOUT_PENDING`).
3. `GET /positions/active` — positions actives (table trades phase
   `OPEN` / `R1_HIT` / `TRAILING`).
4. `GET /history/30d` — historique 30 jours fenêtre glissante (table
   trades fermés sur 30 j + Plotly equity curve).
5. `GET /kill-switches/log` — log kill switches (table avec filter
   `unresolved_only`).

**Contrats fondamentaux** :

1. **Read-only strict** v1.0 (PH5-D18 héritage DEC-025). Pas
   d'endpoint POST/PUT/DELETE.
2. **HTMLResponse** via Jinja2Templates (FastAPI native).
3. **Réutilise** les query helpers `PersistenceStore` étendus
   (DEC-017 + lock v1.1) — pas de SQL ad-hoc.
4. **Consume `audit.py` Pydantic response models indirectement** —
   les helpers `_to_response` du module 24 peuvent être réutilisés OU
   conversion directe dataclass → contexte template. **Reco** :
   conversion directe dataclass → dict pour template (évite
   round-trip Pydantic inutile).
5. **DI via `Depends(get_persistence)`** (DEC-024).
6. **Templates dans `src/trader_bot/dashboard/templates/`** —
   layout base + 5 pages + 2-3 partials (header/footer/kpi_card).
7. **Static assets via CDN** uniquement (Plotly CDN + Bootstrap CDN +
   DataTables CDN — pattern DEC-015). **Pas de** `static/` directory
   (réduit complexity v1.0).
8. **Mount via `APIRouter`** + helper public `extend_app_with_web_router(app)`
   PAS de modif `app.py` verrouillé DEC-024.
9. **Mode-agnostic** : pages fonctionnent PAPER ou BACKTEST.
10. **Auth = AUCUNE v1.0** (PH5-Q6 lock — localhost only).

---

## 2. Décisions verrouillées (rappel + nouvelles)

| ID | Décision | Source |
|---|---|---|
| **PH5-D18** | Read-only HTML strict v1.0 | DEC-025 héritage |
| **PH5-D22** | APIRouter mount via helper extension | DEC-025 héritage |
| **PH5-D23** | Templates Jinja2 dans `dashboard/templates/` package | Lock v1.0 ici |
| **PH5-D24** | Static assets CDN uniquement (pas de `static/` dir) | Lock v1.0 ici |
| **PH5-D25** | Réutiliser `PersistenceStore` query helpers (PAS audit Pydantic round-trip) | Lock v1.0 ici |

---

## 3. Open questions Round 1 (WE-Q1..10)

### WE-Q1 — Localization (PH5-Q10)

**Question** : EN (cohérent code) ou FR (Jean-Yves) ?

**Reco Strategist** : **EN** v1.0 (cohérent CLAUDE.md « Anglais pour
les identifiants »). Tous labels HTML en EN. Phase 6+ envisageable
i18n si Jean-Yves le souhaite.

### WE-Q2 — Auto-refresh (PH5-Q9)

**Question** : Auto-refresh JS polling OU WebSocket live ?

**Reco Strategist** : **Pas de refresh auto v1.0**. L'utilisateur F5
manuellement. Phase 6+ envisageable JS polling 60s (pas WebSocket —
overkill pour paper trading 1 cycle/jour).

### WE-Q3 — Page `/` overview KPIs

**Question** : Quels KPIs sur overview ?

**Reco Strategist** v1.0 :
- Capital initial (config) + capital actuel estimé (sum pnl_eur active + closed)
- Nb positions actives
- Nb signaux aujourd'hui
- Nb trades closed last 30d
- Nb kill switches unresolved
- Date last run + status
- Mode actuel (PAPER / BACKTEST)

Pas de Plotly sur overview v1.0 (équity curve sur `/history/30d` seulement).

### WE-Q4 — Page `/signals/today` filter

**Question** : « today » = today en UTC ? Local TZ Jean-Yves Bruxelles ?

**Reco Strategist** : **Filter `signal_date == today_us_market`**
(via fonction `today_us_market()` à implémenter — clock NY 09:30 +
fallback datetime.now().date() si pas de pipeline live actif).
Cohérent stratégie SHL-US v1.1.

### WE-Q5 — Page `/positions/active` content

**Question** : Quel filter exact ?

**Reco Strategist** : `list_trades(only_active=True)` pagination
default 50, sort `last_update_at DESC`.

### WE-Q6 — Page `/history/30d` Plotly chart

**Question** : Plotly equity curve cumulée OU bar chart pnl per trade ?

**Reco Strategist** : **Plotly line equity curve cumulative pnl_eur
par trade exit date** + table trades closed 30j en-dessous. Pattern
DEC-015 `reporting/html_report.py`.

### WE-Q7 — Page `/kill-switches/log` filters UI

**Question** : Form filters (switch_name dropdown, severity, since)
OU links pre-configured ?

**Reco Strategist** : **Links pre-configured v1.0** (`?unresolved_only=true`,
`?severity=CRITICAL`, `?since=7d`). Form HTML reporté Phase 6+.

### WE-Q8 — Pagination web pages

**Question** : Pagination links « prev/next » ou tout afficher ?

**Reco Strategist** : **Pagination links** uniformes (`?limit=50&offset=N`)
avec « prev/next » + indicateur `offset+1..offset+limit / total`.

### WE-Q9 — Partials Jinja2

**Question** : `_header.html` + `_footer.html` + `_kpi_card.html` ?

**Reco Strategist** : **OUI** + 1 partial `_pagination.html` réutilisable.
Pattern reporting Phase 3b DEC-015.

### WE-Q10 — Tests rendering

**Question** : Tests via FastAPI TestClient HTML response.text ?
Snapshot HTML ?

**Reco Strategist** : **TestClient + assertions content** (« contains
KPI label », « 5 rows visible », « contains ticker AAPL »).
**PAS de snapshot HTML brittle** (frou-frou CSS class changes
casseraient les tests).

---

## 4. Localisation fichiers

### 4.1 Fichiers créés

```
src/trader_bot/dashboard/endpoints/web.py              (NEW, ~400-500 lignes)
src/trader_bot/dashboard/templates/__init__.py         (NEW marker)
src/trader_bot/dashboard/templates/base.html           (NEW ~80 lignes layout)
src/trader_bot/dashboard/templates/overview.html       (NEW ~120 lignes)
src/trader_bot/dashboard/templates/signals_today.html  (NEW ~70 lignes)
src/trader_bot/dashboard/templates/positions_active.html (NEW ~80 lignes)
src/trader_bot/dashboard/templates/history_30d.html    (NEW ~120 lignes + Plotly)
src/trader_bot/dashboard/templates/kill_switches.html  (NEW ~80 lignes)
src/trader_bot/dashboard/templates/_header.html        (NEW partial)
src/trader_bot/dashboard/templates/_footer.html        (NEW partial)
src/trader_bot/dashboard/templates/_kpi_card.html      (NEW partial)
src/trader_bot/dashboard/templates/_pagination.html    (NEW partial)
tests/dashboard/test_endpoints_web.py                  (NEW ~400-500 lignes, ~30-40 tests)
```

### 4.2 Fichiers modifiés

```
src/trader_bot/dashboard/endpoints/__init__.py         (+5 lignes — export web_router + extend_app_with_web_router)
tests/dashboard/_factories.py                          (+30-50 lignes — make_full_seeded_persistence avec multi-phase)
```

### 4.3 PersistenceStore methods consommées (DEC-017 + lock v1.1)

- `list_runs(*, limit, offset)` (overview KPI last runs + history page).
- `list_trades(*, only_active=True)` (positions/active + overview KPI).
- `list_trades(*, phase, since, until)` (signals/today filter sur SIGNAL/BREAKOUT_PENDING + history 30d filter sur CLOSED).
- `list_kill_triggers(*, unresolved_only, severity, since)` (kill_switches log + overview KPI).
- `query_events(*, since, limit)` (history 30d cycle context si besoin).

Toutes méthodes publiques DEC-017 + extension lock v1.1 disponibles. **0 lock v1.1 supplémentaire attendu.**

---

## 5. API publique

### 5.1 `dashboard/endpoints/web.py` — router + 5 pages

```python
web_router = APIRouter(tags=["web"])
templates = Jinja2Templates(
    directory=str(Path(__file__).parent.parent / "templates")
)


@web_router.get("/", response_class=HTMLResponse)
def get_overview(
    request: Request,
    persistence: PersistenceStore = Depends(get_persistence),
) -> HTMLResponse: ...


@web_router.get("/signals/today", response_class=HTMLResponse)
def get_signals_today(
    request: Request,
    persistence: PersistenceStore = Depends(get_persistence),
    *, limit: int = 50, offset: int = 0,
) -> HTMLResponse: ...


@web_router.get("/positions/active", response_class=HTMLResponse)
def get_positions_active(
    request: Request,
    persistence: PersistenceStore = Depends(get_persistence),
    *, limit: int = 50, offset: int = 0,
) -> HTMLResponse: ...


@web_router.get("/history/30d", response_class=HTMLResponse)
def get_history_30d(
    request: Request,
    persistence: PersistenceStore = Depends(get_persistence),
    *, limit: int = 50, offset: int = 0,
) -> HTMLResponse: ...


@web_router.get("/kill-switches/log", response_class=HTMLResponse)
def get_kill_switches_log(
    request: Request,
    persistence: PersistenceStore = Depends(get_persistence),
    *,
    unresolved_only: bool = False,
    severity: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> HTMLResponse: ...


def extend_app_with_web_router(app: FastAPI) -> None:
    """Mount web_router on the given FastAPI app (PH5-D22)."""
    app.include_router(web_router)
```

### 5.2 Template structure (Jinja2)

`base.html` : layout HTML5 + Bootstrap 5 CDN + DataTables CDN + Plotly
CDN (loaded only on `history_30d.html` via block) + nav header
(`_header.html`) + footer (`_footer.html`) + `{% block content %}{% endblock %}`.

Chaque page extends `base.html` + remplit `{% block content %}` avec
KPI cards + table HTML + pagination partial.

---

## 6. Cas extrêmes (WE1-WE10) → mapping tests

| ID | Cas | Test attendu |
|---|---|---|
| **WE1** | `/` empty state (0 runs / 0 trades / 0 kill switches) | `test_we1_overview_empty_state` |
| **WE2** | `/` populated (3 runs + 5 trades active + 2 kill_switches unresolved) | `test_we2_overview_populated_kpis` |
| **WE3** | `/signals/today` empty (no signals today) | `test_we3_signals_today_empty` |
| **WE4** | `/signals/today` 3 trades phase SIGNAL | `test_we4_signals_today_with_data` |
| **WE5** | `/positions/active` only_active filtering applied | `test_we5_positions_active_filter` |
| **WE6** | `/history/30d` window 30d filter + Plotly chart present | `test_we6_history_30d_window_chart` |
| **WE7** | `/kill-switches/log` unresolved_only filter | `test_we7_kill_switches_unresolved` |
| **WE8** | `/kill-switches/log?severity=CRITICAL` filter | `test_we8_kill_switches_severity_filter` |
| **WE9** | Pagination `?offset=50&limit=25` correct slice | `test_we9_pagination_offset_limit` |
| **WE10** | `extend_app_with_web_router` mount OK | `test_we10_extension_mounts_routes` |

---

## 7. Tests attendus

### 7.1 Fichiers

```
tests/dashboard/test_endpoints_web.py    (~400-500 lignes, ~30-40 tests)
tests/dashboard/_factories.py            (+30-50 lignes — make_full_seeded_persistence multi-phase + multi-kill_switches)
```

### 7.2 Catégories

- **TestExtension** (WE10 + 1) : helper mounts routes correctly.
- **TestOverview** (WE1-WE2 + 3-4) : empty state, populated KPIs,
  mode label PAPER/BACKTEST, last run timestamp formatting.
- **TestSignalsToday** (WE3-WE4 + 2-3) : empty, populated, filter
  date (today_us_market mock).
- **TestPositionsActive** (WE5 + 3-4) : only_active filter applied,
  table rendering, pagination link present.
- **TestHistory30D** (WE6 + 3-4) : window filter 30d applied, Plotly
  CDN script tag present, equity curve data points correct.
- **TestKillSwitchesLog** (WE7-WE8 + 3-4) : unresolved filter,
  severity filter, both combined, table rendering.
- **TestPagination** (WE9 + 2-3) : offset/limit correct slice, prev/next
  links present/absent at boundaries, total displayed.
- **TestTemplateRendering** (3-4 tests) : base.html present, partials
  loaded, FastAPI HTMLResponse content-type, no Jinja2 leak (`{{ }}` raw).

### 7.3 Coverage cible

≥ **90 %** combined `dashboard/*` (cumul avec DEC-024+025 100 %).
Plateau Bucket D acceptable sur Jinja2 internals + Plotly serialization
non-coverable directement.

---

## 8. Conventions Phase 5 (héritées)

- **#1 symbolique** : factories étendues `make_full_seeded_persistence`
  (couvre 6 phases trades + 4 severity kill_switches + 3 cycle types
  runs).
- **#2 anti-monotonicité** : 5 pages × empty/populated × filters × pagination.
- **#3 types exhaustifs** : pas de nouveau type publique (consume DEC-017
  + DEC-025 existants).
- **#4-bis cohérence brief↔code** :
  - GREP impératif Round 2 : `Jinja2Templates` import path FastAPI +
    `HTMLResponse` + `Request` + DEC-017 query helpers ok DEC-025.
  - Vérifier `fastapi.templating.Jinja2Templates` dispo (devrait être
    bundled dans fastapi[all] ou fastapi standard).
  - Vérifier `templates/` directory path resolution depuis
    `dashboard/endpoints/web.py` (Path(__file__).parent.parent / "templates").
- **#6 coverage report par fichier** au handoff.
- **GF-2 délégué** + **GF-7 + GF-8**.

---

## 9. Interdits stricts

- ❌ Modifier `src/trader_bot/dashboard/app.py` (DEC-024 verrouillé) — extension via helper.
- ❌ Modifier `src/trader_bot/dashboard/endpoints/audit.py` (DEC-025 verrouillé).
- ❌ Modifier `src/trader_bot/{strategy,backtest,reporting,data,utils,broker,state,scheduler,pipeline,safety}/*` (verrouillés DEC-001 → DEC-025).
- ❌ Endpoint POST/PUT/DELETE (read-only strict v1.0).
- ❌ Auth v1.0 (PH5-Q6 lock).
- ❌ Accès `persistence._conn` ou `_private`.
- ❌ `static/` directory (CDN only PH5-D24).
- ❌ Nouvelle dépendance Python (jinja2 + plotly déjà bundled).
- ❌ Snapshot HTML brittle dans tests (assertions content only).
- ❌ `git push` (GF-1).

---

## 10. Pre-flight Round 2 (avant écriture code)

Trader doit en Round 2 :

1. Confirmer HEAD = `<commit DEC-025>`.
2. **Grep #4-bis impératif** sur :
   - `fastapi.templating.Jinja2Templates` import path dispo
     (vérifier `from fastapi.templating import Jinja2Templates` ou
     équivalent via `fastapi[all]`).
   - `fastapi.responses.HTMLResponse` dispo.
   - `fastapi.Request` dispo.
   - `PersistenceStore.list_trades / list_runs / list_kill_triggers`
     DEC-017 + lock v1.1 disponibles (DEC-025).
   - `audit.py` `extend_app_with_audit_router` pattern pour
     reproduire `extend_app_with_web_router`.
   - `reporting/html_report.py` (DEC-015) pour pattern Jinja2 + Plotly
     CDN — NE PAS modifier, lire seulement.
3. Répondre aux 10 WE-Q1..10.
4. Estimer effort (L 12-18h annoncé).
5. Signaler tout écart.

### Format Round 2 attendu

```
=== Round 2 — Pre-code review brief_dashboard_web_v1_0.md ===

§1 HEAD pré-code : <hash>
§2 Pre-flight grep #4-bis :
   - Jinja2Templates import : <vérifié>
   - HTMLResponse / Request : <vérifié>
   - PersistenceStore methods (lock v1.1) : <vérifié>
   - reporting/html_report.py pattern : <lu, conventions extraites>
   - jinja2 + plotly versions installées : <vérifié>
§3 Réponses WE-Q1..10 : <agree / contre-prop / RFC>
§4 API à étendre : <liste fichiers>
§5 Effort estimé : <S/M/L + heures>
§6 Écarts design↔réalité : <0 ou liste>
§7 Verdict : READY / BLOQUÉ / RFC
```

---

## 11. Livrable Round 3

### Code
- `src/trader_bot/dashboard/endpoints/web.py` (~400-500 lignes).
- `src/trader_bot/dashboard/templates/` 11 fichiers HTML (~600-700 lignes total).
- `src/trader_bot/dashboard/endpoints/__init__.py` extension (+5 lignes).

### Tests
- `tests/dashboard/_factories.py` extension `make_full_seeded_persistence`.
- `tests/dashboard/test_endpoints_web.py` (~400-500 lignes, ~30-40 tests).
- Coverage ≥ 90 % combined.

### Bridge
Append `bridge/inbox-strategist.md` avec verdict + coverage.

### Commits (6-8 séparés)

```
feat(dashboard): add base.html + 3 partials (header/footer/kpi_card/pagination)
feat(dashboard): add 5 page templates (overview/signals_today/positions_active/history_30d/kill_switches)
feat(dashboard): implement web_router + 5 page endpoints
feat(dashboard): add extend_app_with_web_router helper + endpoints/__init__.py extension
test(dashboard): cover WE1-WE10 + 30-40 tests + make_full_seeded_persistence factory
trader: report module 25 dashboard/endpoints/web ACCEPTANCE READY
```

---

## 12. Effort estimé

**L (12-18h)** :
- 5 page templates + 4 partials (HTML + Jinja2 + Plotly intégration) : 4-6h
- 5 endpoints + context dict building per page : 3-4h
- Helper extension + endpoints/__init__.py : 0.5h
- Factories extension multi-phase + multi-severity : 1-1.5h
- Tests WE1-WE10 + 30-40 tests : 3-4h
- Lint + handoff + commits séparés : 0.5-1h

Plan Phase 5 §3 estime L (12-18h). Cohérent.

---

## 13. Note méta — Module 25 = 5ème module Phase 5 (le plus gros)

Module 25 livraison + DEC-026 acceptance → GO module 26 `dashboard/main.py`
CLI entry point (S 3-5h).

Path critique Phase 5 :
1. ✅ Module 21 safety/kill_switches.py (DEC-022)
2. ✅ Module 22 safety/alerts.py (DEC-023)
3. ✅ Module 23 dashboard/app.py (DEC-024)
4. ✅ Module 24 dashboard/endpoints/audit.py + extension module 18 (DEC-025)
5. ⏳ Module 25 dashboard/endpoints/web.py + templates (**ce brief**)
6. Module 26 dashboard/main.py CLI
7. (Optionnel) Module 20 reporting/daily_summary.py
8. Mini-handoff Phase 5 close + tag `v1.2.0-phase-5-safety-dashboard`
9. GO paper trading effectif 6-8 sem (août-septembre 2026)

---

*Brief implémentation module 25 (`dashboard/endpoints/web.py` +
templates) v1.0 rédigé par Claude Strategist le 13 mai 2026. **5ème
brief implémentation Phase 5 — le plus gros L**. Discipline non-overlap :
Trader Round 2 pre-code review puis Strategist lock v1.1 si besoin
puis Round 3 implémentation. Pattern Phase 3b/4/4bis/5 reproduit
(42 cycles bidirectionnels cumulés post-DEC-025).*
