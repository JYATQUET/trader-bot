# Plan Phase 5 — Safety + Dashboard FastAPI (mai-juin 2026)

> Décomposition haut niveau Phase 5. **Source de vérité projet** pour
> l'ordre des modules + leurs dépendances + l'effort estimé. Maintenu
> par Claude Strategist, append-only sur révisions.
>
> **Date ouverture** : 2026-05-13 (post-tag `v1.1.1-phase-4bis-paper-
> trading-ready` + décision Jean-Yves Option E « Phase 5 dashboard
> d'abord avant paper trading effectif »).
> **Cible Phase 5 close** : juin-juillet 2026 (avant paper trading 6-8
> semaines août-septembre).

## 1. Périmètre Phase 5

Implémenter la **couche safety + observability** avant le démarrage
paper trading effectif :

1. **Safety** : kill switches automated + alertes HIGH/CRITICAL
   email/Slack/Telegram (préalable critique au paper trading).
2. **Observability** : dashboard FastAPI live (signaux du jour,
   positions actives, history 30j, audit endpoints).
3. **Reporting quotidien optionnel** : module 20 deferred Phase 4
   (`reporting/daily_summary.py`).

**Contraintes immuables (rappel CLAUDE.md)** :

- Mode `PAPER_TRADING` uniquement Phase 5 (idem Phase 4). Aucune
  bascule PILOT sans validation Jean-Yves explicite documentée.
- Macro `must_block_in_pilot` → **WARN log + HIGH alert en PAPER**
  (pas de kill switch déclenché — cohérent table CLAUDE.md macro
  calendar). Le routage automatique vers KILL en mode PILOT viendra
  via une option config Phase 5+.
- Earnings FAIL-CLOSED Q3 et EUR/USD NO FALLBACK Q4 héritage.
- Single source of truth `MacroFreshnessReport` (CLAUDE.md invariant)
  consumed par kill_switches module 21.

## 2. Stack technique (déjà imposée CLAUDE.md)

- `fastapi` + `jinja2` (déjà installé Phase 3b reporting templates).
- `uvicorn` (à ajouter — ASGI server).
- `sqlite3` stdlib (DEC-017 read-only via PersistenceStore).
- `apscheduler` (DEC-019 héritage — daily summary scheduler).
- `smtplib` stdlib (email) + `requests` (Slack/Telegram webhooks
  HTTP — déjà installé via yfinance transitive).
- `loguru` JSON logging (DEC-006).
- Tests : `pytest` + `httpx` (FastAPI TestClient — à ajouter).

## 3. Décomposition modules Phase 5

| # | Module | Rôle | Effort | Deps |
|---|---|---|---|---|
| **21** | `safety/kill_switches.py` | Kill switches automated : consume `MacroFreshnessReport.must_block_in_pilot` + thresholds (`daily_loss_limit`, `max_consecutive_losses`, `ib_disconnected_seconds`). Produit `KillSwitchTrigger` events (DEC-017 type existant). Mode-aware (PAPER = WARN, PILOT = HIGH/CRITICAL + actual stop). | M (8-12h) | DEC-017 state + DEC-020 pipeline + data/calendars |
| **22** | `safety/alerts.py` | Routage `KillSwitchTrigger` HIGH/CRITICAL vers Email/Slack/Telegram via plugin backend. Templates message + severity → channel mapping. | M (6-10h) | DEC-017 + module 21 + 1-2 new deps (slack-sdk/telebot OU webhook plain) |
| **23** | `dashboard/__init__.py` + `dashboard/app.py` | FastAPI app setup + lifespan + dependencies injection (PersistenceStore read-only). Health check `/healthz`. CORS + middleware. | S-M (5-8h) | fastapi (déjà) + uvicorn (NEW dep) + DEC-017 |
| **24** | `dashboard/endpoints/audit.py` | Read-only API endpoints : `/api/events`, `/api/trades`, `/api/runs`, `/api/kill_switches`. Pagination + filters. JSON output. | M (8-12h) | module 23 + DEC-017 query helpers |
| **25** | `dashboard/endpoints/web.py` + `dashboard/templates/*` | Jinja2 templates web : `/` (overview), `/signals/today`, `/positions/active`, `/history/30d`, `/kill-switches/log`. Réutilise pattern reporting templates DEC-015 (Plotly CDN + DataTables). | L (12-18h) | module 23 + 24 + jinja2/plotly (déjà installés Phase 3b) |
| **26** | `dashboard/main.py` (CLI entry) | Typer CLI `trader-bot dashboard run --host --port` qui lance uvicorn. Cohérent pattern `trader-bot data fetch` Phase 1. | S (3-5h) | cli.py extension + module 23 |
| **20** (optionnel, deferred Phase 4) | `reporting/daily_summary.py` | Reporting léger quotidien post-clôture US (text email/file). Réutilise `reporting.generate_report` Phase 3b. Peut être livré en Phase 5 ou reporté. | S (4-6h) | reporting Phase 3b + scheduler DEC-019 |

**Total Phase 5 core (modules 21-26) : ~42-65h** sur 5-8 semaines à
~1h/jour. Module 20 optionnel ajoute 4-6h.

## 4. Ordre de livraison recommandé

```
21 (kill_switches)       ← fondation safety : préalable critique avant paper trading
   ↓
22 (alerts)              ← consume kill switches output, routage notif
   ↓
23 (dashboard app setup) ← FastAPI app skeleton + DI
   ↓
24 (audit endpoints)     ← read-only API consumed par dashboard web + alertes
   ↓
25 (web endpoints + templates) ← pages Jinja2 (intègre tout)
   ↓
26 (CLI dashboard run)   ← entry point
   ↓
20 (optionnel) (daily summary)
```

**Justification ordre** :

- **Module 21 d'abord** car c'est le plus critique (sans kill switches
  automated, paper trading effectif risqué).
- **Module 22 après 21** car alerts consume kill switches output.
- **Module 23 indépendant de 21+22** mais bien placé en parallèle après
  21+22 pour servir les data.
- **Module 24 après 23** car audit endpoints utilisent FastAPI app.
- **Module 25 en dernier** (le plus gros) car intègre 23+24 + Jinja2.
- **Module 26 trivial** après 25 (CLI wrapper).

Discipline : **1 brief Round 1 / 1 pre-code review Round 2 / 1
implémentation Round 3 / 1 DEC-XXX acceptance** par module — pattern
Phase 3b/4/4bis reproduit (35 cycles validés).

**Modules orchestrateurs** (audit follow-up obligatoire pattern
Trilogy Bucket A) :
- Module 25 `dashboard/endpoints/web.py` est un wrapper templates →
  pas vraiment orchestrateur, audit follow-up **PAS obligatoire** par
  défaut (template Jinja2 + Plotly CDN + DataTables = pattern reporting
  Phase 3b DEC-015 ACCEPTED 93.6 % sans audit).
- Module 23 `dashboard/app.py` orchestre FastAPI lifespan + DI mais
  reste simple — audit follow-up **PAS obligatoire** par défaut.
- **Aucun orchestrateur core Phase 5** comme runner.py / pipeline/live.py.

## 5. Questions stratégiques ouvertes (à arbitrer par Jean-Yves au fil des briefs)

| ID | Question | Brief où arbitrer |
|---|---|---|
| **PH5-Q1** | Threshold `daily_loss_limit` USD ou EUR ? Valeur par défaut ? | Module 21 |
| **PH5-Q2** | Threshold `max_consecutive_losses` count par défaut (e.g. 5) ? | Module 21 |
| **PH5-Q3** | Threshold `ib_disconnected_seconds` avant kill (e.g. 300s = 5 min) ? | Module 21 |
| **PH5-Q4** | Alerts backend(s) : Email seulement v1.0, ou Slack/Telegram ajoutés ? | Module 22 |
| **PH5-Q5** | Credentials alerts : ENV vars ? `.env` file ? Vault ? | Module 22 |
| **PH5-Q6** | Auth dashboard : aucune (localhost only) ? Basic auth ? OAuth ? | Module 23 |
| **PH5-Q7** | Port FastAPI par défaut : 8000 standard ou custom ? | Module 23 |
| **PH5-Q8** | Audit endpoints pagination : limit/offset ou cursor ? | Module 24 |
| **PH5-Q9** | Dashboard refresh : auto-refresh JS polling ou WebSocket live ? | Module 25 |
| **PH5-Q10** | Localization dashboard : EN (cohérent code) ou FR (Jean-Yves) ? | Module 25 |

## 6. Conventions Phase 5 (héritées Phase 3b/4/4bis + spécifiques)

**Héritées (35 cycles bidirectionnels validés)** :
- Engagement #1 symbolique (factories, pas de fixtures inventées).
- Engagement #2 anti-monotonicité.
- Engagement #3 types exhaustifs.
- Engagement #4-bis bidirectionnel grep authoritative.
- Engagement #6 coverage report par fichier au handoff.
- GF-1 → GF-8 actifs (push humain only, refus dur non-PAPER, etc.).
- `--cov=src --cov-branch` + `pytest --collect-only -q`.
- ` * ` ASCII, import order I001, ruff clean.
- Pattern « pure compute = 100 % », « pure compute + I/O = ≥98 % »,
  « orchestrateur = ≥90 % + audit follow-up », « wire production =
  plateau Bucket D justifié » (DEC-021).

**Spécifiques Phase 5** :
- **Mode-aware kill switches** (PAPER = WARN log, PILOT = HIGH alert
  + actual stop) — cohérent CLAUDE.md macro calendar table.
- **Read-only PersistenceStore** côté dashboard (pas d'écriture state
  depuis l'UI v1.0). Phase 5+ verra peut-être un endpoint manuel
  «  cancel pending order » via dashboard si besoin.
- **Aucune nouvelle business logic stratégique** dans Phase 5 — c'est
  surveillance + safety pure. Toute la stratégie reste verrouillée
  Phase 3a + 3b + 4 + 4bis.
- **Tests FastAPI via TestClient** (httpx) — pas de uvicorn réel dans
  CI.
- **Tests alerts via mock SMTP/HTTP** — pas d'envoi réel dans CI.

## 7. Path critique Phase 5

```
Module 21 brief Round 1 (Strategist, 2026-05-13)   ← cette session
  ↓
Module 21 Round 2 pre-code review (Trader)
  ↓
Lock v1.1 si besoin (Strategist)
  ↓
Module 21 Round 3 implémentation + tests (Trader)
  ↓
DEC-022 acceptance module 21 (Strategist)
  ↓
Module 22 brief + cycles ...
  ↓ [...]
  ↓
Module 25 dashboard web (le plus gros)
  ↓
DEC-027 acceptance module 25
  ↓
Module 26 CLI dashboard run
  ↓
DEC-028 acceptance module 26
  ↓
(Optionnel) Module 20 daily_summary
  ↓
Mini-handoff Phase 5 close
  ↓
Tag candidat `v1.2.0-phase-5-safety-dashboard`
  ↓
GO paper trading effectif 6-8 semaines (août-septembre 2026)
  ↓
Possible bascule PILOT Go/No-Go (oct-nov 2026 tentatif)
```

## 8. Vigilances stratégiques Phase 5

- **Mode-awareness kill switches critique** : module 21 doit
  rigoureusement distinguer PAPER (WARN log) vs PILOT (HIGH alert +
  stop). Bug latent ici = vrai problème si on bascule PILOT plus tard.
- **Credentials alerts** : NE JAMAIS commiter de secrets (`.env` →
  `.gitignore` déjà). Module 22 doit consommer via ENV vars
  exclusivement.
- **Dashboard auth** : v1.0 = localhost only (pas de auth). Si Jean-Yves
  expose le dashboard hors localhost un jour, Phase 5+ ajoutera auth.
- **State persistence read-only** côté dashboard : v1.0 strict
  read-only. Pas d'endpoint d'écriture (e.g. « cancel order ») v1.0
  pour éviter race conditions avec pipeline live.
- **Architecture v1.1 charte maintenue** : 2 sessions Code Desktop +
  bridge files + bascule humaine Jean-Yves + non-overlap.

## 9. Critères de clôture Phase 5

Avant tag `v1.2.0-phase-5-safety-dashboard` :

- Modules 21-26 livrés + DEC-XXX acceptance individuelle (DEC-022 →
  DEC-028, ou DEC-027 si module 26 trivial regroupé avec 25).
- Suite cumul ≥ 1050-1100 tests (994 + 60-100 Phase 5).
- Coverage cumul ≥ 90 %.
- Module 20 (daily summary) : livré OU explicitement reporté Phase 5+.
- Smoke test manuel réussi : démarrer dashboard local + visualiser
  trades_state SQLite + déclencher kill switch manuel + recevoir alerte
  test.
- Pas de Bucket A latent connu.
- Mini-handoff Phase 5 close rédigé.

## 10. Note méta — Phase 5 ouverte le 2026-05-13

Post-tag `v1.1.1-phase-4bis-paper-trading-ready` sur GitHub. Décision
Jean-Yves Option E (dashboard d'abord). Brief module 21
`safety/kill_switches.py` Round 1 v1.0 posé dans `docs/briefs/
brief_kill_switches_v1_0.md`. GO Round 2 pre-code review Trader
attendu.

Phase 5 = phase **safety + observability**. Pas de nouvelle business
logic stratégique. Toutes les conventions Phase 3b/4/4bis héritées.
