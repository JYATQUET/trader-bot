# Brief implémentation — `dashboard/main.py` CLI entry (v1.0)

**Module** : 26 — Dashboard CLI entry (6ème et dernier module core Phase 5)
**Phase** : 5 — Safety + Dashboard FastAPI
**Source spec** : `docs/phase_5_plan.md` §3 module 26 + DEC-024 app + DEC-025 audit + DEC-026 web
**Tests cibles** : `tests/dashboard/test_main.py`
**Coverage cible** : ≥ 90 % combined (uvicorn.run réel non-coverable, mock pattern attendu)
**Dépendances code** :
- `cli.py` (Phase 1) — pattern `typer.Typer` sub-app
- `dashboard/app.py` (DEC-024) — `create_app`, `DashboardConfig`
- `dashboard/endpoints/audit.py` (DEC-025) — `extend_app_with_audit_router`
- `dashboard/endpoints/web.py` (DEC-026) — `extend_app_with_web_router`
- `state/persistence.py` (DEC-017 + lock v1.1) — `PersistenceStore` open
- `utils/logging.py` (DEC-006) — `configure_logging`, `logger`
- `typer` (Phase 1) + `uvicorn` (DEC-024)

**Auteurs spec** : Claude Strategist + Jean-Yves
**Date Round 1** : 2026-05-13 (post-DEC-026 module 25)
**HEAD agent attendu** : `<commit DEC-026>` ou plus récent

---

## 1. Objectif

Implémenter le **CLI entry point dashboard** :

```
trader-bot dashboard run [--host 127.0.0.1] [--port 8000] [--reload]
                          [--persistence-path ./data/state.db]
```

Lance uvicorn programmatiquement sur l'app FastAPI assemblée
(create_app + audit_router + web_router).

**Contrats fondamentaux** :

1. **Sub-typer pattern** : `dashboard_app = typer.Typer(...)` enregistré
   via `cli.app.add_typer(dashboard_app, name="dashboard")` (cohérent
   pattern `data_app` / `universe_app` Phase 1).
2. **PAS de uvicorn.run direct dans CLI tests** — pattern mock pour
   capturer la config sans lancer le serveur réel.
3. **PersistenceStore open via path CLI arg** (default `./data/state.db`).
   FileNotFoundError → typer Exit(1) clean avec message lisible.
4. **OperatingMode via ENV var** `TRADER_BOT_OPERATING_MODE` (default
   `PAPER_TRADING`). DashboardConfig DEC-024 valide (refus dur PILOT/
   AUTONOMOUS reste côté `create_app` raise ValueError) → CLI catch
   → Exit(1) avec message.
5. **Réutilise extension helpers** `extend_app_with_audit_router` +
   `extend_app_with_web_router` (PH5-D22). PAS de modif `app.py` /
   `audit.py` / `web.py` verrouillés.
6. **Logging configuré début commande** (`configure_logging()`).
7. **PAS de modif `cli.py` autre que +3 lignes registration**
   (import + `app.add_typer(dashboard_app, name="dashboard")`).

---

## 2. Décisions verrouillées (rappel + nouvelles)

| ID | Décision | Source |
|---|---|---|
| **PH5-D26** | Sub-typer pattern (cohérent Phase 1 data_app / universe_app) | Lock v1.0 ici |
| **PH5-D27** | uvicorn.run mock pattern dans tests (PAS launch réel) | Lock v1.0 ici |
| **PH5-D28** | OperatingMode via ENV var `TRADER_BOT_OPERATING_MODE` | Lock v1.0 ici |
| **PH5-D29** | persistence-path CLI arg avec default `./data/state.db` | Lock v1.0 ici |

---

## 3. Open questions Round 1 (DM-Q1..7)

### DM-Q1 — Host default

**Question** : `127.0.0.1` (localhost only) ou `0.0.0.0` (network) ?

**Reco Strategist** : **`127.0.0.1` default** (PH5-Q6 lock auth=none →
localhost only). Override `--host 0.0.0.0` autorisé si Jean-Yves
veut accès LAN (à ses risques v1.0 sans auth).

### DM-Q2 — Port default

**Question** : 8000 FastAPI standard ou custom ?

**Reco Strategist** : **8000** (PH5-Q7 standard). `Query(ge=1, le=65535)`
validation via `typer.Option(min=1, max=65535)`.

### DM-Q3 — Reload mode

**Question** : `--reload` False default ?

**Reco Strategist** : **False default**. `--reload True` = dev mode
auto-reload sur fichier change (uvicorn feature). Non recommandé
production paper trading.

### DM-Q4 — Persistence path

**Question** : CLI arg ou ENV var ?

**Reco Strategist** : **CLI arg** `--persistence-path` avec default
`Path("./data/state.db")`. Plus visible côté ops. ENV var Phase 6+ si
nécessaire.

### DM-Q5 — OperatingMode source

**Question** : ENV var OU CLI arg `--mode` ?

**Reco Strategist** : **ENV var `TRADER_BOT_OPERATING_MODE`** (cohérent
pattern Phase 5 PH5-D8 credentials ENV-driven). CLI arg ajoute surface
mutation pas-souhaitable.

### DM-Q6 — Refus PILOT/AUTONOMOUS

**Question** : CLI validation OU délégué `create_app` DEC-024 ?

**Reco Strategist** : **Délégué `create_app`** (GF-2 héritage). CLI
catch `ValueError` raise par `DashboardConfig` validator → typer.Exit(1)
avec message clair "Dashboard refused in PILOT mode (PAPER_TRADING/
BACKTEST only)". Pas de duplication de la validation.

### DM-Q7 — Tests uvicorn mock

**Question** : `monkeypatch.setattr("uvicorn.run", mock)` ?

**Reco Strategist** : **OUI**. Capturer `app` instance + kwargs via mock.
Vérifier que `audit_router` + `web_router` routes mounted (`app.routes`
inspect). 8-12 tests dédiés.

---

## 4. Localisation fichiers

### 4.1 Fichiers créés

```
src/trader_bot/dashboard/main.py           (NEW, ~120-150 lignes)
tests/dashboard/test_main.py                (NEW, ~150-200 lignes, ~10-12 tests)
```

### 4.2 Fichiers modifiés

```
src/trader_bot/cli.py                       (+3-5 lignes — import + add_typer registration)
```

---

## 5. API publique

### 5.1 `dashboard/main.py`

```python
"""Trader-Bot CLI entry — Phase 5 module 26.

Sub-typer ``trader-bot dashboard run`` launches uvicorn programmatically
on the FastAPI app assembled by ``create_app`` + audit + web routers.
"""

from __future__ import annotations

import os
from pathlib import Path

import typer
import uvicorn

from trader_bot.dashboard.app import DashboardConfig, create_app
from trader_bot.dashboard.endpoints.audit import (
    extend_app_with_audit_router,
)
from trader_bot.dashboard.endpoints.web import (
    extend_app_with_web_router,
)
from trader_bot.state.persistence import PersistenceStore
from trader_bot.utils.logging import configure_logging, logger

dashboard_app = typer.Typer(help="Dashboard server commands")

_DEFAULT_HOST = "127.0.0.1"
_DEFAULT_PORT = 8000
_DEFAULT_PERSISTENCE_PATH = Path("./data/state.db")
_ENV_OPERATING_MODE = "TRADER_BOT_OPERATING_MODE"
_DEFAULT_OPERATING_MODE = "PAPER_TRADING"


@dashboard_app.command("run")
def dashboard_run(
    host: str = typer.Option(_DEFAULT_HOST, help="Host to bind"),
    port: int = typer.Option(_DEFAULT_PORT, min=1, max=65535),
    reload: bool = typer.Option(False, help="Enable auto-reload"),
    persistence_path: Path = typer.Option(
        _DEFAULT_PERSISTENCE_PATH,
        help="Path to SQLite state.db",
    ),
) -> None:
    """Run the dashboard FastAPI server (uvicorn)."""
    configure_logging()
    if not persistence_path.exists():
        logger.error("Persistence path not found: {}", persistence_path)
        raise typer.Exit(1)
    operating_mode = os.environ.get(
        _ENV_OPERATING_MODE, _DEFAULT_OPERATING_MODE,
    )
    try:
        store = PersistenceStore(persistence_path)
        config = DashboardConfig(operating_mode=operating_mode)
        app = create_app(store, config=config)
        extend_app_with_audit_router(app)
        extend_app_with_web_router(app)
    except ValueError as exc:
        logger.error("Dashboard refused to start: {}", exc)
        raise typer.Exit(1) from exc
    logger.info(
        "Dashboard starting on {}:{} mode={}",
        host, port, operating_mode,
    )
    uvicorn.run(app, host=host, port=port, reload=reload)
```

### 5.2 `cli.py` extension (+3 lignes)

```python
from trader_bot.dashboard.main import dashboard_app  # NEW import

# ... existing code ...
app.add_typer(dashboard_app, name="dashboard")  # NEW registration
```

---

## 6. Cas extrêmes (DM1-DM6) → mapping tests

| ID | Cas | Test attendu |
|---|---|---|
| **DM1** | Default args (host/port/persistence) → uvicorn.run called with PAPER mode | `test_dm1_default_args_starts_paper` |
| **DM2** | Custom `--host 0.0.0.0 --port 9000` → uvicorn.run kwargs match | `test_dm2_custom_host_port` |
| **DM3** | Invalid port `--port 70000` → typer.Exit(1) (typer auto via min/max) | `test_dm3_invalid_port_exit` |
| **DM4** | `--persistence-path` non-existant → Exit(1) avec log | `test_dm4_missing_persistence_exit` |
| **DM5** | `TRADER_BOT_OPERATING_MODE=PILOT` → DashboardConfig raise → Exit(1) | `test_dm5_pilot_mode_refused` |
| **DM6** | App assembled has audit + web routes mounted | `test_dm6_routes_mounted_after_assembly` |

---

## 7. Tests attendus

### 7.1 Fichiers

```
tests/dashboard/test_main.py     (~150-200 lignes, ~10-12 tests)
```

### 7.2 Catégories

- **TestDashboardRun** (DM1-DM3 + 1-2) : default args, custom args,
  port validation.
- **TestPersistenceHandling** (DM4 + 1) : missing path → Exit(1).
- **TestOperatingModeRouting** (DM5 + 1) : PILOT refused, BACKTEST OK.
- **TestRouterAssembly** (DM6 + 1) : audit + web routes mounted post
  uvicorn.run kwargs capture.

### 7.3 Patterns

- `monkeypatch.setattr("trader_bot.dashboard.main.uvicorn.run", mock)`
  pour capturer call.
- `tmp_path` pour persistence-path bidon SQLite vide initialisé via
  `PersistenceStore(...)` setup.
- `monkeypatch.setenv("TRADER_BOT_OPERATING_MODE", "PILOT")` pour
  DM5.
- `runner = typer.testing.CliRunner()` + `runner.invoke(dashboard_app,
  ["run", "--port", "9000"])`.

### 7.4 Coverage cible

≥ **90 %** combined `dashboard/*`. Plateau Bucket D acceptable sur
`uvicorn.run` actual launch path (non-coverable sans tests intégration).

---

## 8. Conventions Phase 5 (héritées)

- **#1 symbolique** : factories réutilisent DEC-024 + DEC-025 + DEC-026
  + `tmp_path` Path SQLite.
- **#2 anti-monotonicité** : default/custom × valid/invalid × PAPER/PILOT.
- **#3 types exhaustifs** : OperatingMode Literal (DEC-024).
- **#4-bis cohérence brief↔code** :
  - GREP impératif Round 2 : `typer.Typer` + `typer.Option(min=, max=)`
    API + `typer.Exit` + `typer.testing.CliRunner`.
  - `uvicorn.run` signature (host/port/reload kwargs).
  - `os.environ.get` pattern + `Path.exists()`.
  - `cli.py` existant pattern `data_app` / `universe_app` registration.
- **#6 coverage report par fichier**.
- **GF-2 délégué** (refus PILOT via DashboardConfig DEC-024) + **GF-7 + GF-8**.

---

## 9. Interdits stricts

- ❌ Modifier `src/trader_bot/dashboard/{app,endpoints/audit,endpoints/web}.py`
  (DEC-024 / DEC-025 / DEC-026 verrouillés).
- ❌ Modifier `src/trader_bot/{strategy,backtest,reporting,data,utils,
  broker,state,scheduler,pipeline,safety}/*` (verrouillés).
- ❌ Validation refus PILOT/AUTONOMOUS dupliquée côté CLI (délégué
  DashboardConfig DEC-024, DM-Q6).
- ❌ Tests qui lancent `uvicorn.run` réellement (PH5-D27 mock pattern).
- ❌ Nouvelle dépendance Python (typer + uvicorn déjà installés).
- ❌ Modif `cli.py` autre que +3-5 lignes registration.
- ❌ `git push` (GF-1).

---

## 10. Pre-flight Round 2 (avant écriture code)

Trader doit en Round 2 :

1. Confirmer HEAD = `<commit DEC-026>` ou plus récent.
2. **Grep #4-bis impératif** sur :
   - `typer.Typer` + `typer.Option(min=, max=)` + `typer.Exit` dispo
     dans la venv.
   - `typer.testing.CliRunner` dispo.
   - `uvicorn.run` signature actuelle (host/port/reload).
   - `cli.py` pattern `data_app` / `universe_app` à reproduire.
   - `PersistenceStore(path)` constructor signature (DEC-017).
   - `DashboardConfig(operating_mode=...)` validator raise pattern.
3. Répondre aux 7 DM-Q1..7.
4. Estimer effort (S 3-5h annoncé).
5. Signaler tout écart.

### Format Round 2 attendu

```
=== Round 2 — Pre-code review brief_dashboard_main_v1_0.md ===

§1 HEAD pré-code : <hash>
§2 Pre-flight grep #4-bis :
   - typer.Typer / Option(min/max) / Exit / CliRunner : <vérifié>
   - uvicorn.run signature : <vérifié>
   - cli.py existing pattern : <vérifié>
   - PersistenceStore + DashboardConfig API : <vérifié>
§3 Réponses DM-Q1..7 : <agree / contre-prop / RFC>
§4 API à étendre : <liste>
§5 Effort estimé : <S/M/L + heures>
§6 Écarts design↔réalité : <0 ou liste>
§7 Verdict : READY / BLOQUÉ / RFC
```

---

## 11. Livrable Round 3

### Code
- `src/trader_bot/dashboard/main.py` (~120-150 lignes).
- `src/trader_bot/cli.py` extension (+3-5 lignes).

### Tests
- `tests/dashboard/test_main.py` (~150-200 lignes, ~10-12 tests).
- Coverage ≥ 90 % combined.

### Bridge
Append `bridge/inbox-strategist.md` avec verdict + coverage.

### Commits (3-4 séparés)

```
feat(dashboard): add main.py CLI entry (typer dashboard sub-app)
feat(cli): register dashboard_app sub-typer
test(dashboard): cover DM1-DM6 + 10-12 tests + uvicorn mock
trader: report module 26 dashboard/main ACCEPTANCE READY
```

---

## 12. Effort estimé

**S (3-5h)** :
- `dashboard/main.py` 120-150 lignes : 1-1.5h
- `cli.py` registration : 0.25h
- Tests DM1-DM6 + 10-12 tests : 1.5-2h
- Lint + handoff + commits : 0.5h

Plan Phase 5 §3 estime S (3-5h). Cohérent.

---

## 13. Note méta — Module 26 = 6ème et DERNIER module core Phase 5

Module 26 livraison + DEC-027 acceptance → **PHASE 5 CORE CLOSE**.

Path critique post-DEC-027 :
1. ✅ Module 21 safety/kill_switches.py (DEC-022)
2. ✅ Module 22 safety/alerts.py (DEC-023)
3. ✅ Module 23 dashboard/app.py (DEC-024)
4. ✅ Module 24 dashboard/endpoints/audit + extension module 18 (DEC-025)
5. ✅ Module 25 dashboard/endpoints/web + templates (DEC-026)
6. ⏳ Module 26 dashboard/main.py CLI (**ce brief**)
7. (Optionnel) Module 20 reporting/daily_summary.py
8. Mini-handoff Phase 5 close (`docs/phase_5_session_handoff_*_phase_5_close.md`)
9. Jean-Yves push + tag `v1.2.0-phase-5-safety-dashboard` (terminal local GF-1)
10. 🎉 **PHASE 5 CLOSE**
11. GO paper trading effectif 6-8 sem (août-septembre 2026)

---

*Brief implémentation module 26 (`dashboard/main.py` CLI) v1.0 rédigé
par Claude Strategist le 13 mai 2026. **6ème et dernier brief
implémentation Phase 5 core**. Discipline non-overlap : Trader Round 2
pre-code review puis Strategist lock v1.1 si besoin puis Round 3
implémentation. Pattern Phase 3b/4/4bis/5 reproduit (44 cycles
bidirectionnels cumulés post-DEC-026).*
