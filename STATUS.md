# Trader-Bot — STATUS

> **Tableau de bord projet — 1 coup d'œil**. Mis à jour à chaque
> jalon décisionnel (DEC-XXX milestone) par Claude Strategist.

**Dernière mise à jour** : 2026-05-15 (🚀 **GO Round 3 explicit module 39 v2.0 — 9 RFCs Trader acquittés intégralement** — Trader Round 3 #4-bis pre-code review commit `a5ba88f` worktree : verdict READY ⚠️ RFC avec 2 RFCs architecturaux + 7 tactiques (aucun BLOQUÉ). Architecture brief v2.0 saine — pondérations 60/30/10±10 fidèles LSL Miss_Monde p.7 + source-traceability OK. **RFC-1 ADOPTÉ** (counter-proposition Trader) : conserver `evaluate_filter_*_v2` boolean inchangés + ajouter `evaluate_filter_*_v2_scored` séparés retournant ScoreResult → garantit 0 régression empirique v2.0 boolean (corpus Corticeira reproductible, calibration DEC-042 préservée), architecture plus claire 2 modes isolés, routing externe `charter_version`. **RFC-2 ADOPTÉ** : schema additif strict `CREATE TABLE IF NOT EXISTS` pour signals + signal_validations, SCHEMA_VERSION inchangé (backward-compatible par construction). **7 RFCs tactiques tous AGREE** : naming fields units explicites + TradingView JS error handler fallback + backfill async (acceptance = script ops pas run complet) + JS vanilla slider (pas htmx CDN) + score_breakdown_json schema normalisé + sections 7-8 placeholders + validated_by default 'jean-yves'. **Pas d'arbitrage Jean-Yves requis** (décisions techniques pures). Effort cible révisé M-L ~16-21h. GO Round 3 EXPLICIT direct. Précédent : 🚨 PIVOT ARCHITECTURAL MAJEUR Module 39 v2.0 —  Jean-Yves 2026-05-15 2 changements fondamentaux : (1) Architecture scoring multi-critères 0-100 au lieu de AND collective stricte — cohérent LSL Miss_Monde p.7 « sans exiger forme parfaite » → 11ème mea culpa Strategist STRUCTUREL acquitté ; (2) TradingView widget tv.js gratuit embed dashboard (pas de compte requis, JS embed simple) — Plotly abandonné. Pondération : Filter B 60pts (6 critères × 10) + Filter C 30pts (10+10+5+5) + Filter D 10pts + bonus/malus ±10 (TA 1bis, TB compression, anti-parabolic). Slider score min dashboard pour filtrer signaux (default ≥ 75/100). Brief v2.0 8 items (M-L ~17-21h Trader) : refonte filters_v2_lsl.py scoring + SQLite signals avec score + script backfill + mapping ticker yfinance → TradingView + page /signals slider + page /signals/{id} TradingView widget + validate/reject + lien /history. 15 conditions DEC-044. Trader pas encore lancé → démarrage direct v2.0 (pas de perte work). Précédent : 🔄 PIVOT STRATÉGIQUE JEAN-YVES + 🚀 GO module 39 Audit/Visualisation patterns dashboard —  Post-Trader livraison 37septies (3 gaps architecturaux confirmés concordance chartiste 100% Jean-Yves), Jean-Yves change séquencement : décision module 37octies vs push tag v2.1.0 + module 38 + workflow IBKR submission **TOUS DIFFÉRÉS**. Mission immédiate : module 39 outil de **calibration informée** via visualisation patterns historiques détectés par bot v2.0 calibré (DEC-042). Plotly natif (réutilisable module 14 reporting DEC-014/015) — pas de TradingView (Jean-Yves pas accès). Pas de IBKR submission (Phase 13 future). Scope 7 composants (M ~13-14h Trader) : SQLite signals+validations tables + script backfill historique 2010-2024 univers européen + US + page `/signals` liste+filtres + page `/signals/{id}` détail + chart Plotly annoté (weekly+daily zoom avec pivot/micro base/BO/entry/stop/R1-R3) + tableau sections 1-9 + boutons Validate/Reject+Notes + lien `/history`. Workflow attendu : Jean-Yves audit visuel 50-200 signaux → décision propriétaire informée Phase 12octies (recalibration vs tag direct vs discussion fact-based). Précédent : 🔬 GO module 37septies Clarification format BLIND test COR.LS —  Trader Round 3 module 37sexies DELIVERED 6 signaux TB en 3 clusters (A nov-déc 2012 @ 1.50€ / B nov 2013 @ 2.14€ / C avr 2014 @ 3.10€, progression +107% sur 17 mois) MAIS Jean-Yves 3 questions critiques : (1) format insuffisant — besoin début/fin pattern + entry/stop/R/exit/gain ; (2) Cluster A pas de TB visible chartiste ; (3) Cluster C avril 2014 point haut donc pas TB classique. Validation chartiste suspendue. Brief module 37septies posé : réécriture markdown format chartiste sections 1-9 par cluster + investigation hypothèses divergence A + C. Aucune modif code/YAML — pure clarification format. Effort S ~30-60 min Trader. Decision tree : si A + C faux positifs confirmés → module 37octies recalibration ciblée probable / si A + C justifiés cohérents → Jean-Yves arbitre cluster B → GO tag v2.1.0 + module 38 / si seul B validé → discussion 1/3 acceptable OR recalibration. Précédent : 🔬 GO module 37sexies Test BLIND pré-push tag v2.1.0 + ⏸️ Phase 12sexies module 38 différé conditional — Jean-Yves mandat 2026-05-15 « Avant de push Github, j'aimerais être sûr que le modèle fonctionne avec un nouvel exemple. Cette fois-ci, je ne dis pas si le trade est valide. ». Test BLIND charter v2.0 calibré (DEC-042 commit Trader e36b5da worktree) sur **Corticeira Amorim SGPS SA** (Euronext Lisbon, ticker yfinance `COR.LS`) fenêtre **2011-11 à 2014-04** (~2.5 ans, fixe par Jean-Yves). Output `docs/audits/blind_test_corticeira_amorim_2011_2014.md` détail point par point tous critères calcul (Filter A OFF + B sub-conditions b1-b6 + C daily-aware loop 5 candles c1-c4 + D screening permissif). Pure validation BLIND — aucune modif code/YAML. S ~15-45 min Trader. Decision tree post-Round 3 : (a) pattern + breakout(s) identifié → Strategist transmet output à Jean-Yves blind → validation chartiste personnelle Jean-Yves → si OK GO tag push + module 38 ; (b) 0 pattern → discussion Jean-Yves + Strategist cause + décision propriétaire informée. Précédent : DEC-042 FULL ACCEPTANCE module 37quinquies — VICTOIRE pivot stratégique « screener high recall » CONFIRMÉ empiriquement (10/11 DETECTED = 100% yfinance available).  — Trader Round 3 module 37quinquies commit `e36b5da` worktree : 10/10 conditions livrées (univers européen complet 16 bourses + calibration empirique 10 seuils fact-based + Filter A/D screening permissif + souplesse TB + re-run 11 exemples + tableau récapitulatif + source-traceability stricte + 0 régression 470/470 strategy + ruff clean). Effort réel ~3h (~50% sous brief M-L 5-9h). **🎯 10/11 DETECTED = 100% des 10 tickers yfinance available** (VAL8.AS seul not_available hors contrôle). **3 concordances perfect** (ADOC.PA 2014-09-12, PPC 2014-03-07, DIB.MI shifted 3 weeks) + **7 signaux antérieurs shifted 34-96 weeks** (cohérent intention « screener high recall » — validation humaine post-signal). Per brief decision tree : 10/11 dans bracket 9-10/11 acceptable ATTEINT ✓ → **DEC-042 ACCEPTANCE FULL** (1ère application FULL Phase 12+, vs ARCHITECTURAL DEC-039/040/041/041bis). Sortie définitive cycles « bottleneck shift » Phase 7-11 + « calibration empirique » Phase 12. **Path forward proposé Jean-Yves** : (1) tag candidat `v2.1.0-charter-v2-calibrated` push GF-1 ; (2) Phase 12sexies module 38 exits LSL refonte 6 tactiques (M-L 8-12h, **pre-condition Jean-Yves explicit lock release DEC-019/020/024 obligatoire** sur 4 modules Phase 4) ; (3) plan paper trading IBKR univers européen complet + US.)

---

## Où on en est

| | |
|---|---|
| **Phase courante** | 🚀 **Phase 4** — IBKR paper trader + pipeline live (mai-juillet 2026) |
| **Module en cours** | 15 (`broker/ib_paper.py`) — brief Round 1 v1.0 posé, attente Trader Round 2 pre-code review |
| **HEAD origin/main** | `59d7ad7` ✅ (post-push Phase 3 close) |
| **Tag latest GitHub** | **`v1.0.0-phase-3-complete`** → `59d7ad7` (`b149d0d8` annoté) ✅ |
| **Suite tests** | **755 PASS / 2 SKIP / 0 FAIL** (post-Phase 3b, ruff clean) |
| **Plan Phase 4** | [`docs/phase_4_plan.md`](docs/phase_4_plan.md) — 5 modules core + 1 optionnel, ~62-90h sur 6-10 semaines |
| **Brief actif** | [`docs/briefs/brief_broker_ib_paper_v1_0.md`](docs/briefs/brief_broker_ib_paper_v1_0.md) |

---

## Coverage Phase 3b

- **Cumul** : **93.4 %** (était 97.2 % avant Round 3 runner ; -3.8 pp acceptable)
- **Modules audités N+3 (6/6 ACCEPTED, Bucket A=0)** :

| Module | Avant | Après | Statut |
|---|---|---|---|
| `filters.py` | 84.3 % | **97.8 %** | ✅ DEC-001 |
| `trade_log.py` | 85.6 % | **91.7 %** | ✅ DEC-002 |
| `pivot.py` | 87.4 % | **94.6 %** | ✅ DEC-003 |
| `data/providers.py` | 88.0 % | **99.0 %** | ✅ DEC-004 |
| `score.py` | 89.1 % | **100.0 %** | ✅ DEC-005 (premier 100 %) |
| `utils/logging.py` | 46.7 % | **100.0 %** | ✅ DEC-006 (deuxième 100 %) |

- **Modules Phase 3b livrés** :
  - `backtest/types.py` : **100 %** ✅ DEC-013
  - `backtest/runner.py` : **92.5 %** ✅ DEC-012 (trilogy Bucket A clôturée, production-ready)
  - `backtest/output.py` : **100 %** ✅ DEC-013 (addendum recovery + GF-8 établi)
  - `reporting/{types,regimes,json_export}.py` : **100 %** ✅ DEC-014/015
  - `reporting/metrics.py` : **97.7 %** ✅ DEC-014
  - `reporting/equity_curve.py` : **98.8 %** ✅ DEC-014
  - `reporting/html_report.py` : **95.4 %** ✅ DEC-015
  - `reporting/__init__.py` : **93.6 %** ✅ DEC-015 (orchestrateur)
  - `reporting/pdf_report.py` : **35.7 %** ✅ DEC-015 (Bucket D R3-D2 weasyprint Windows)

- **Modules Phase 4 livrés** :
  - `broker/__init__.py` : **100 %** ✅ DEC-016 (re-exports)
  - `broker/ib_paper.py` : **97.1 %** ✅ DEC-016 (façade thin ib_insync, lock L1+L2, GF-2 trigger, **PREMIER livrable Phase 4 ✅**)
  - `state/__init__.py` : **100 %** ✅ DEC-017 (re-exports)
  - `state/persistence.py` : **100 %** ✅ DEC-017 (SQLite persistence, lock v1.1 L1+L2+L3+L4, WAL + FK ON, **second livrable Phase 4 ✅**)
  - `broker/orders.py` : **100 %** ✅ DEC-018 (business logic broker, OCA Cancel With Block, ORD-Q7/9/10, **3ème livrable Phase 4 ✅**)
  - `scheduler/__init__.py` : **100 %** ✅ DEC-019 (re-exports)
  - `scheduler/jobs.py` : **100 %** ✅ DEC-019 (apscheduler façade, JobScheduler class, MISSED→RUN_FAILED mapping caller, **4ème livrable Phase 4 ✅**)
  - `pipeline/__init__.py` : **100 %** ✅ DEC-020 + DEC-021 extension (re-exports)
  - `pipeline/live.py` : **95.0 %** ✅ DEC-020 (orchestrateur live + audit follow-up clean, pattern Trilogy Bucket A reproduit, **5ème et dernier livrable Phase 4 ✅ — PHASE 4 CLOSE STRUCTURELLE**)
  - `pipeline/signal_eval_production.py` : **76.6 %** isolated / **89.0 %** combined ✅ DEC-021 (wire faithful Friday signal eval, plateau Bucket D justifié logique strategy.* déjà testée Phase 3a, **Phase 4-bis ✅ PAPER TRADING UNBLOCKED**)

- **Modules Phase 5 livrés** :
  - `safety/__init__.py` : **100 %** ✅ DEC-022 (re-exports)
  - `safety/kill_switches.py` : **100 %** ✅ DEC-022 (6 SwitchName + mode-aware severity + 6 helpers + 40 tests, **premier livrable Phase 5 ✅**)
  - `safety/alerts.py` : **99.4 %** isolated / **99.7 %** combined ✅ DEC-023 (3 backends Email/Slack/Telegram stdlib + AlertBackend Protocol + 33 tests AL1-AL8, **2ème livrable Phase 5 ✅**)
  - `dashboard/__init__.py` : **100 %** ✅ DEC-024 (re-exports)
  - `dashboard/app.py` : **100 %** ✅ DEC-024 (FastAPI factory + lifespan + DI + CORS + /healthz + 28 tests DA1-DA7, **3ème livrable Phase 5 ✅**, finding architectural IDEA-028 thread-safety)

- **Module 14 (ACCEPTED, N+8 — DEC-015)** :
  - Round 1 brief : posé v1.0 (`docs/briefs/brief_reporting_reports_v1_0.md`)
  - Round 2 pre-code review : ✅ READY (`f56527a`) — 10/10 REPRT-Q AGREE strict, 0 écart bloquant
  - Round 3 implémentation : ✅ ACCEPTED (`bbcab85`) — coverage 96.4 % combiné
  - `reporting/json_export.py` : **100 %** ✅ DEC-015 (pure compute 5ème confirmation)
  - `reporting/html_report.py` : **95.4 %** ✅ DEC-015 (jinja2 + Plotly, Bucket D acceptable)
  - `reporting/pdf_report.py` : **35.7 %** ✅ DEC-015 (Bucket D R3-D2 — weasyprint GTK+ Windows skip)
  - `reporting/__init__.py` (orchestrator `generate_report`) : **93.6 %** ✅ DEC-015 (pattern orchestrateur Bucket D acceptable)

---

## Décisions actives (DEC-001 → DEC-024)

Détail complet : `bridge/decisions.md`.

| ID | Sujet bref | Module |
|---|---|---|
| DEC-001 | Acceptance filters + dette procédurale `--cov=src` | `filters.py` |
| DEC-002 | Acceptance trade_log + count `--collect-only -q` + #4-bis | `trade_log.py` |
| DEC-003 | Acceptance pivot + ligne 141 reclass + RUF002 | `pivot.py` |
| DEC-004 | Acceptance data/providers + I001 import order | `data/providers.py` |
| DEC-005 | Acceptance score — premier 100 % | `score.py` |
| DEC-006 | Acceptance utils/logging — deuxième 100 % + clôture N+3 | `utils/logging.py` |
| DEC-007 | Acceptance différée Round 3 runner + audit N+5 follow-up | `backtest/runner.py` |
| DEC-008 | 🚨 Bucket A #1 TRAILING fix mandate Option A (`Trade.current_regime`) | `backtest/runner.py` |
| DEC-009 | Acceptance Round 4 Bucket A #1 RESOLU ✅ + Mandate Round 5 fix Bucket A #2 OPEN_FREE skip | `backtest/runner.py` |
| DEC-010 | Acceptance Round 5 Bucket A #2 RESOLU ✅ + Mandate Round 6 fix Bucket A #3 DAILY TRAILING (symétrique #1) | `backtest/runner.py` |
| DEC-011 | 🎉 Acceptance Round 6 Bucket A #3 RESOLU ✅ + Trilogy clôturée + Bucket A #4 NON DETECTÉ + GO audit follow-up N+6-bis | `backtest/runner.py` |
| DEC-012 | ✅ Acceptance audit final runner.py 92.5 % + tag candidat `v0.4.1-phase-3b-runner-fully-fixed-and-audited` | `backtest/runner.py` |
| DEC-013 | ✅ Acceptance module 12 output.py 100 % + types.py 100 % + IDEA-023 ouverte + addendum recovery + GF-8 | `backtest/output.py` |
| DEC-014 | ✅ Acceptance module 13 reporting 98.8 % (types 100 / metrics 97.7 / regimes 100 / equity_curve 98.8) | `reporting/{types,metrics,regimes,equity_curve}.py` |
| **DEC-015** | 🎉 **Acceptance module 14 reports 96.4 % combiné + PHASE 3 CLOSE** (json_export 100 / html_report 95.4 / pdf_report 35.7 Bucket D / __init__ 93.6 orchestrateur) | `reporting/{json_export,html_report,pdf_report,__init__}.py` + templates |
| **DEC-016** | 🚀 **Acceptance module 15 broker/ib_paper.py 97.2 % combiné + PREMIER livrable Phase 4** (lock v1.1 L1+L2 acquittés, GF-2 trigger acquitté, 10 tests _translate_ib_status, 46 tests, effort réel ~5h) | `broker/{ib_paper,__init__}.py` + `configs/broker_ib_paper.yaml` |
| **DEC-017** | 🎉 **Acceptance module 18 state/persistence.py 100 % combiné + second livrable Phase 4 + bug latent OPEN_RISK évité via #4-bis bidirectionnel** (lock v1.1 §6.1 L1+L2+L3+L4 acquittés, PR1-PR8 + L1+L3 dédiés, 43 tests, effort réel ~3.5h, pattern « pure compute+I/O = 100 % » 7ème confirmation) | `state/{persistence,__init__}.py` + `configs/state_persistence.yaml` |
| **DEC-018** | 🚀 **Acceptance module 16 broker/orders.py 100 % + combined broker 98.2 % — 3ème livrable Phase 4** (3 implementation notes ORD-Q7/9/10 acquittées, OCA wiring Cancel With Block vérifié, ib_insync.StopOrder.auxPrice découverte, 40 tests OB1-OB8, effort réel ~3.5h, pattern « pure compute+I/O = ≥98 % » 8ème confirmation) | `broker/orders.py` + `broker/__init__.py` extension |
| **DEC-019** | 🚀 **Acceptance module 17 scheduler/jobs.py 100 % combined — 4ème livrable Phase 4** (2 implementation notes §6.1 namespace discipline grep-prouvée + §6.2 MISSED mapping caller docstringé, 34 tests SC1-SC7 + TestEmitMissed, effort réel ~3.0h, pattern « pure compute+I/O = 100 % » 9ème confirmation, convention durable discipline namespace via grep acquise) | `scheduler/{jobs,__init__}.py` + `configs/scheduler.yaml` |
| **DEC-020** | 🎉 **Acceptance finale module 19 pipeline/live.py 95.1 % combined + PHASE 4 CLOSE STRUCTURELLE** (Round 3 candidate `92d3b74` 94.9 % + audit follow-up 4 axes clean — 2 lacunes mineures fixées (`lot_size` mapping + SQLite-pending reconcile) + 0 Bucket A nouveau, sweep manuel Bucket A 4 questions discriminantes clean, 56 tests = 44 candidate + 12 audit, effort réel ~5.5h candidate + ~2.5h audit, pattern Trilogy Bucket A runner Phase 3b reproduit avec succès, Phase 4-bis ouverte pour wire `_friday_signal_eval` faithful IDEA-026 P1) | `pipeline/{live,__init__}.py` + `configs/pipeline_live.yaml` + `docs/audits/audit_pipeline_live.md` |
| **DEC-021** | 🎯 **Acceptance finale Phase 4-bis `pipeline/signal_eval_production.py` 89.0 % combined + PAPER TRADING UNBLOCKED** (lock v1.1 §6.1+§6.2+§6.3 acquittés intégralement — `compute_trade_levels` rename + `evaluate_pending_order` Friday-banned anti-régression empirique test + portfolio_engine 3-step pipeline post-loop, 20 tests, effort réel ~3.5h, plateau Bucket D justifié pattern « wire production = logique strategy déjà testée Phase 3a », convention durable wire production acquise) | `pipeline/signal_eval_production.py` + `pipeline/__init__.py` extension |
| **DEC-022** | 🚀 **Acceptance module 21 safety/kill_switches.py 100 % combined — premier livrable Phase 5** (6 SwitchName Literal + mode-aware severity PAPER WARN/PILOT HIGH+CRITICAL/BACKTEST bypass + 40 tests KS1-KS8, effort réel ~3h, pattern « pure compute + I/O = 100 % » 10ème confirmation, IDEA-027 P3 Phase 6+ OperatingMode alignement documenté) | `safety/{kill_switches,__init__}.py` + `configs/kill_switches.yaml` |
| **DEC-023** | 🚀 **Acceptance module 22 safety/alerts.py 99.7 % combined — 2ème livrable Phase 5** (3 backends Email/Slack/Telegram stdlib + AlertChannel Literal 3 + Protocol AlertBackend + 33 tests AL1-AL8, effort réel ~2.5h, pattern « pure compute + I/O = ≥99 % » 11ème confirmation, PH5-D8 ENV vars credentials only respecté, PH5-D11 tolérance failure validée empiriquement) | `safety/alerts.py` + `safety/__init__.py` extension + `configs/alerts.yaml` |
| **DEC-024** | 🚀 **Acceptance module 23 dashboard/app.py 100 % combined — 3ème livrable Phase 5** (create_app factory + lifespan + DI + CORS + /healthz + Pydantic HealthResponse + 28 tests DA1-DA7 + 3 new deps fastapi/uvicorn/httpx, effort réel ~3h, mypy 0 issues, pattern « pure compute + I/O = 100 % » 12ème confirmation, finding architectural thread-safety sqlite3 + IDEA-028 P2 Phase 6+) | `dashboard/{app,__init__}.py` + pyproject.toml extension |

---

## En cours / en attente

| Track | Brief / Audit | Auteur attendu | Statut |
|---|---|---|---|
| **N+5** | audit `backtest/runner.py` ([`docs/audits/audit_runner.md`](docs/audits/audit_runner.md)) | Trader | ✅ BLOCKED (Bucket A #1 détecté, fix Round 4 livré) |
| **Round 5** | fix Bucket A #2 OPEN_FREE skip (DEC-009 Option A) | Trader | ✅ RESOLU |
| **Round 6** | fix Bucket A #3 DAILY TRAILING (DEC-010 Option A) | Trader | ✅ RESOLU |
| **N+6-bis** | audit follow-up runner.py post-trilogy (B-4/B-5/B-6 + cible 90 %) | Trader | ✅ ACCEPTANCE READY 92.5 % |
| **N+5-bis** | module 12 `backtest/output.py` Round 1+2+3 | Trader | ✅ ACCEPTANCE READY 100 % (DEC-013) |
| **N+7** | module 13 reporting Round 1 → Round 2 → Round 3 | Trader/Strategist | ✅ ACCEPTANCE READY 98.8 % (DEC-014) |
| **N+8** | module 14 reports HTML/PDF/JSON Round 1 brief | Strategist | ✅ posé `docs/briefs/brief_reporting_reports_v1_0.md` |
| **N+8-suite** | module 14 Round 2 pre-code review | Trader | ✅ READY (10/10 REPRT-Q AGREE, deps confirmés absents) — commit `f56527a` |
| **N+8-review** | Strategist review Round 2 + GO Round 3 | Strategist | ✅ GO Round 3 émis (4 mini-directives R3-D1..D4 dans `bridge/inbox-trader.md`) |
| **N+8-end** | module 14 Round 3 implémentation + tests | Trader | ✅ ACCEPTANCE READY 96.4 % (DEC-015) — commit `bbcab85` |
| **Phase 3 close** | DEC-015 acceptance module 14 + mini-handoff | Strategist | ✅ émis (`docs/phase_3b_session_handoff_2026-05-11_phase_3_close.md`) |
| **Phase 3 close** | push origin/main + tag `v1.0.0-phase-3-complete` | Jean-Yves | ✅ tag `b149d0d8` annoté → `59d7ad7` (2026-05-11 21:04 +0200) |
| **Phase 4 open** | plan Phase 4 + brief module 15 broker/ib_paper Round 1 | Strategist | ✅ `docs/phase_4_plan.md` + `docs/briefs/brief_broker_ib_paper_v1_0.md` |
| **Phase 4 N+9-bis Track A** | script `run_backtest_demo.py` yfinance E2E | Trader | ✅ LIVRÉ (`2cde795`+`e832354`) — 0 crash 5 ans × 23 tickers, 0 trades = finding IDEA-025 |
| **Phase 4 N+9 Track B Round 2** | module 15 broker/ib_paper pre-code review | Trader | ✅ READY (`2720afd`) — 10/10 IB-Q AGREE, ib_insync 0.9.86 latest PyPI, 5 écarts mineurs/moyens |
| **Phase 4 N+9 Track B lock v1.1** | module 15 broker/ib_paper §6.1 cancel_order Option A + §6.4 OrderStatus 6 valeurs | Strategist | ✅ émis (`bridge/inbox-trader.md`) |
| **Phase 4 N+9 Track B Round 3** | module 15 broker/ib_paper implémentation + tests | Trader | ✅ ACCEPTANCE READY 97.2 % combiné — commit `c67c4ad` (effort réel ~5h) |
| **Phase 4 N+9 DEC-016** | acceptance module 15 broker/ib_paper.py | Strategist | ✅ émis (`bridge/decisions.md`) |
| **Phase 4 N+10** | module 18 state/persistence.py SQLite brief Round 1 | Strategist | ✅ posé (`docs/briefs/brief_state_persistence_v1_0.md`) |
| **Phase 4 N+10 Round 2** | module 18 state/persistence.py pre-code review | Trader | ✅ RFC ⚠️ (`1567bbd`) — 10/10 ST-Q AGREE, écart structurel §6.1 Phase enum vs CHECK constraint |
| **Phase 4 N+10 lock v1.1** | module 18 §6.1 Phase enum strict align (Option A) + exit_reason 13 valeurs TradeRecordExitReason | Strategist | ✅ émis (`bridge/inbox-trader.md`) — reconnaissance erreur Strategist #4 |
| **Phase 4 N+10 Round 3** | module 18 state/persistence.py implémentation + tests | Trader | ✅ ACCEPTANCE READY **100 %** combiné — commit `4ffe6a5` (effort réel ~3.5h) |
| **Phase 4 N+10 DEC-017** | acceptance module 18 state/persistence.py | Strategist | ✅ émis (`bridge/decisions.md`) |
| **Phase 4 N+11** | module 16 broker/orders.py brief Round 1 (StrategyOrder → IB bracket OCA + adjusted→raw prices) | Strategist | ✅ posé (`docs/briefs/brief_broker_orders_v1_0.md`) |
| **Phase 4 N+11 Round 2** | module 16 broker/orders.py pre-code review | Trader | ✅ READY (`1512974`) — 10/10 ORD-Q AGREE strict, 6/6 grep cohérent, 3 implementation notes acquittées sans lock |
| **Phase 4 N+11 GO Round 3** | module 16 broker/orders.py implémentation + tests | Trader | ✅ ACCEPTANCE READY **100 %** + combined broker **98.2 %** — commit `1cdec25` (effort réel ~3.5h) |
| **Phase 4 N+11 DEC-018** | acceptance module 16 broker/orders.py | Strategist | ✅ émis (`bridge/decisions.md`) |
| **Phase 4 N+12** | module 17 scheduler/jobs.py brief Round 1 (apscheduler façade + cron weekly/daily) | Strategist | ✅ posé (`docs/briefs/brief_scheduler_jobs_v1_0.md`) |
| **Phase 4 N+12 Round 2** | module 17 scheduler/jobs.py pre-code review | Trader | ✅ READY (`b12e2d3`) — 10/10 SCH-Q AGREE, 5/5 grep cohérent, 2 implementation notes acquittées sans lock |
| **Phase 4 N+12 GO Round 3** | module 17 scheduler/jobs.py implémentation + tests | Trader | ✅ ACCEPTANCE READY **100 %** combined — commit `70c9b3c` (effort réel ~3.0h) |
| **Phase 4 N+12 DEC-019** | acceptance module 17 scheduler/jobs.py | Strategist | ✅ émis (`bridge/decisions.md`) |
| **Phase 4 N+13** | module 19 pipeline/live.py brief Round 1 ⚠️ ORCHESTRATEUR FINAL + audit follow-up obligatoire | Strategist | ✅ posé (`docs/briefs/brief_pipeline_live_v1_0.md`) |
| **Phase 4 N+13 Round 2** | module 19 pipeline/live.py pre-code review | Trader | ✅ READY (`ede04ac`) — 15/15 LP-Q AGREE, 7/7 grep cohérent, 2 écarts (1 cosmétique + 1 structurel §6.1 deep-dived par Strategist) |
| **Phase 4 N+13 lock v1.1** | module 19 §6.1 L1+L2+L3+L4 approche hybride strategy/* direct Friday + runner daily | Strategist | ✅ émis (`bridge/inbox-trader.md`) |
| **Phase 4 N+13 Round 3** | module 19 pipeline/live.py implémentation + tests | Trader | ✅ ACCEPTANCE READY CANDIDATE **94.9 %** combined — commit `92d3b74` (effort réel ~5.5h, lock L1-L4 acquittés, _default_signal_eval stub à wirer audit axe 3) |
| **Phase 4 N+13 audit follow-up** | mandate sweep 4 axes (axe 3 wire `_friday_signal_eval` réel + 6 tests / axe 1 SQLite-pending path + test / axe 2 OrderBuildError grep / axe 4 transactions atomicity) | Strategist | ✅ mandate émis (`bridge/inbox-trader.md` + `docs/audits/audit_pipeline_live.md`) |
| **Phase 4 audit follow-up Round 3+** | sweep audit_pipeline_live.md + sign-off 6/7 items | Trader | ✅ AUDIT FOLLOW-UP CLEAN (commits `8d47b98`+`ffac203`+`ca0e84b`+`2ac1e47`) — 2 lacunes mineures fixées + 0 Bucket A nouveau, post-audit 95.1 % +12 tests |
| **Phase 4 close DEC-020** | acceptance finale module 19 post-audit clean | Strategist | ✅ émis (`bridge/decisions.md`) |
| **Phase 4 close mini-handoff** | docs/phase_4_session_handoff_2026-05-12_phase_4_close.md | Strategist | ✅ rédigé |
| **Phase 4 close tag** | tag `v1.1.0-phase-4-paper-trader` | Jean-Yves | ✅ pushed `b38e3328` annoté → `3819b3e` (2026-05-12 19:36 +0200) |
| **Phase 4-bis ouverture** | brief `signal_eval_production` Round 1 v1.0 | Strategist | ✅ posé (`docs/briefs/brief_signal_eval_production_v1_0.md`) |
| **Phase 4-bis Round 2** | pre-code review brief signal_eval_production | Trader | ✅ RFC ⚠️ (`ba78f69`) — 10/10 grep + 10/10 PSE-Q AGREE strict, 3 écarts brief catchés (compute_levels rename + evaluate_pending_order Monday/Friday + portfolio_engine pipeline omission) |
| **Phase 4-bis lock v1.1** | §6.1+§6.2+§6.3 (pipeline Friday réel via Signal + portfolio_engine 3-step, NO evaluate_pending_order Friday) | Strategist | ✅ émis (`bridge/inbox-trader.md`) |
| **Phase 4-bis Round 3** | implémentation production_signal_eval + tests | Trader | ✅ ACCEPTANCE READY — commit `a1d6b67`, 76.6 % isolated / 89.0 % combined plateau Bucket D justifié, lock v1.1 acquitté, 20 tests, effort réel ~3.5h |
| **Phase 4-bis DEC-021** | acceptance finale Phase 4-bis | Strategist | ✅ émis (`bridge/decisions.md`) — PAPER TRADING UNBLOCKED |
| **Phase 4-bis tag** | tag `v1.1.1-phase-4bis-paper-trading-ready` | Jean-Yves | ⏳ terminal local (GF-1) |
| **Post-Phase 4-bis décision** | Option D paper trading effective OU Option E Phase 5 dashboard OU Option F smoke validation | Jean-Yves | ✅ Option E retenue 2026-05-13 — Phase 5 dashboard d'abord |
| **Phase 5 plan** | docs/phase_5_plan.md (décomposition modules 21-26 + 20 optionnel) | Strategist | ✅ posé |
| **Phase 5 N+1** | module 21 safety/kill_switches.py brief Round 1 | Strategist | ✅ posé (`docs/briefs/brief_kill_switches_v1_0.md`) |
| **Phase 5 N+1 Round 2** | module 21 safety/kill_switches.py pre-code review | Trader | ✅ READY (`9564720`) — 4/4 grep cohérent, 10/10 KS-Q AGREE strict, 2 écarts mineurs (KillSwitchTrigger 7 fields cosmétique + OperatingMode local superset architectural) |
| **Phase 5 N+1 GO Round 3** | module 21 safety/kill_switches.py implémentation + tests | Trader | ✅ ACCEPTANCE READY **100 % combined** — commit `77d9276` (effort réel ~3h) |
| **Phase 5 N+1 DEC-022** | acceptance module 21 safety/kill_switches.py | Strategist | ✅ émis (`bridge/decisions.md`) |
| **Phase 5 N+2** | module 22 safety/alerts.py brief Round 1 (3 backends Email/Slack/Telegram) | Strategist | ✅ posé (`docs/briefs/brief_alerts_v1_0.md`) |
| **Phase 5 N+2 Round 2** | module 22 safety/alerts.py pre-code review | Trader | ✅ READY (`e68b34b`) — 5/5 grep cohérent + 10/10 AL-Q AGREE strict, 1 cosmétique §6.1 anticipé brief |
| **Phase 5 N+2 GO Round 3** | module 22 safety/alerts.py implémentation + tests | Trader | ✅ ACCEPTANCE READY **99.7 % combined** — commit `f634709` (effort réel ~2.5h) |
| **Phase 5 N+2 DEC-023** | acceptance module 22 safety/alerts.py | Strategist | ✅ émis (`bridge/decisions.md`) |
| **Phase 5 N+3** | module 23 dashboard/app.py brief Round 1 (FastAPI factory + lifespan + DI + CORS + /healthz) | Strategist | ✅ posé (`docs/briefs/brief_dashboard_app_v1_0.md`) |
| **Phase 5 N+3 Round 2** | module 23 dashboard/app.py pre-code review | Trader | ✅ READY (`98b9b81`) — 6/6 grep cohérent + 10/10 DA-Q AGREE strict, 1 écart §6.1 catché (fastapi non installé Phase 3b — brief faux) |
| **Phase 5 N+3 GO Round 3** | module 23 dashboard/app.py implémentation + tests | Trader | ✅ ACCEPTANCE READY **100 % combined** — commit `351714c` (effort réel ~3h, mypy 0 issues bonus) |
| **Phase 5 N+3 DEC-024** | acceptance module 23 dashboard/app.py | Strategist | ✅ émis (`bridge/decisions.md`) |
| **Phase 5 N+4** | module 24 dashboard/endpoints/audit.py brief Round 1 (5 endpoints + 5 Pydantic + pagination + filters) | Strategist | ✅ posé (`docs/briefs/brief_dashboard_audit_v1_0.md`) |
| **Phase 5 N+4 Round 2** | module 24 dashboard/endpoints/audit.py pre-code review | Trader | ✅ RFC ⚠️ (`4390591`) — 10/10 AU-Q AGREE strict + 4/4 grep #4-bis cohérent, écart §6.1 BLOQUANT (DEC-017 méthodes publiques insuffisantes pour 3/5 endpoints), §6.2 mineur signal_date Pydantic coerce auto |
| **Phase 5 N+4 lock v1.1** | module 24 Path A retenu — extension module 18 minimale (`list_runs` + `list_trades` + `query_events` étendu + `list_kill_triggers` étendu) | Strategist | ✅ émis (`bridge/inbox-trader.md` + addendum `docs/briefs/brief_dashboard_audit_v1_0.md`) — GF-8 #4-bis 4/4 claims Trader confirmés grep direct + 0 call-site src/ pour breaking signature `tuple → (tuple, int)` |
| **Phase 5 N+4 Round 3** | module 24 + extension module 18 implémentation + tests + migration 24 call-sites tests existants | Trader | ✅ ACCEPTANCE READY **100 % combined** — chaîne 5 commits `33a55b6` → `271bd16` (effort réel ~5h vs anticipation 8-10h Path A — accélération préparation Strategist #4-bis 0 call-site src/) |
| **Phase 5 N+4 DEC-025** | acceptance module 24 dashboard/endpoints/audit + extension module 18 Path A | Strategist | ✅ émis (`bridge/decisions.md`) — 13ème confirmation pattern « pure compute + I/O = 100 % », convention durable Phase 5 « audit filtres temporels sur sort key naturel » documentée, 64 tests +0 régression (1095 → 1159 PASS / 2 SKIP / 0 FAIL) |
| **Phase 5 N+5** | module 25 dashboard/endpoints/web.py + templates Jinja2 brief Round 1 (5 pages overview/signals/positions/history/kill_switches + 4 partials + Plotly CDN) | Strategist | ✅ posé (`docs/briefs/brief_dashboard_web_v1_0.md`) — L (12-18h estimé), 0 nouvelle dep, 0 lock v1.1 module 18 supplémentaire attendu |
| **Phase 5 N+5 Round 2** | module 25 dashboard/endpoints/web.py pre-code review | Trader | ✅ READY ✅ (`76587ae`) — 6/6 grep #4-bis cohérent + 10/10 WE-Q AGREE strict, 2 mineurs non-bloquants (§6.1 helper today_us_market inexistant + §6.2 KPIs list défensif faute accès brief détaillé) |
| **Phase 5 N+5 GO Round 3 direct** | module 25 + 3 mini-directives R3-D1..D3 (7 KPIs explicites + `_today_us_market()` inline + window history 30d sur `last_update_at`) | Strategist | ✅ émis (`bridge/inbox-trader.md`) — pas de lock v1.1, §6.1+§6.2 résolus inline |
| **Phase 5 N+5 Round 3** | module 25 implémentation 5 pages + 11 templates + factories + tests WE1-WE10 | Trader | ✅ ACCEPTANCE READY **100 % combined** — chaîne 5 commits `063ae4d` → `2c4dfa8` (effort réel ~6h vs estimation L 12-18h, 40 % plus rapide) |
| **Phase 5 N+5 DEC-026** | acceptance module 25 dashboard/endpoints/web + templates Jinja2 | Strategist | ✅ émis (`bridge/decisions.md`) — 14ème confirmation pattern « pure compute + I/O = 100 % », convention « workaround inline + Phase 6+ » 2ème confirmation (`_INITIAL_CAPITAL_EUR`), 37 tests +0 régression (1159 → 1196 PASS / 2 SKIP / 0 FAIL) |
| **Phase 5 N+6** | module 26 dashboard/main.py CLI entry brief Round 1 (sub-typer `dashboard run` + uvicorn programmatique) | Strategist | ✅ posé (`docs/briefs/brief_dashboard_main_v1_0.md`) — S 3-5h, AUCUNE nouvelle dep, dernier module core Phase 5 |
| **Phase 5 N+6 Round 2** | module 26 dashboard/main.py pre-code review | Trader | ✅ READY ✅ (`f62c679`) — 5/5 grep #4-bis cohérent + 7/7 DM-Q AGREE strict, 1 mineur §6.1 signature `PersistenceStore(db_path, operating_mode)` 2 params (mea culpa Strategist brief workflow §4 omettait operating_mode) |
| **Phase 5 N+6 GO Round 3 direct** | module 26 + R3-D1 correction §6.1 inline (PR1 raise PILOT en premier, ValueError catch unifié) | Strategist | ✅ émis (`bridge/inbox-trader.md`) — pas de lock v1.1 |
| **Phase 5 N+6 Round 3** | module 26 implémentation dashboard/main.py + cli.py registration + tests DM1-DM6 | Trader | ✅ ACCEPTANCE READY **100 % combined** — chaîne 4 commits `96593c5` → `6694d82` (effort réel ~2.5h match exact anticipation S, **DERNIER core Phase 5**) |
| **Phase 5 N+6 DEC-027** | acceptance module 26 dashboard/main.py CLI + **PHASE 5 CLOSE STRUCTURELLE** | Strategist | ✅ émis (`bridge/decisions.md`) — 15ème confirmation pattern « pure compute + I/O = 100 % », 1211 PASS / 2 SKIP / 0 FAIL, 6/6 modules core Phase 5 à 100 % coverage |
| **Phase 5 close mini-handoff** | `docs/phase_5_session_handoff_2026-05-13_phase_5_close.md` | Strategist | ✅ rédigé — conventions PH5-D1..D28 + 5 patterns durables + IDEA-027/028 Phase 6+ + actions Jean-Yves push + tag |
| **Phase 5 close tag** | tag `v1.2.0-phase-5-safety-dashboard` | Jean-Yves | ⏳ terminal local (GF-1) — `git push origin main` + `git tag -a v1.2.0-phase-5-safety-dashboard` |
| **(Optionnel) Module 20** | reporting/daily_summary.py post-tag si désir observabilité quotidienne | Strategist/Trader | ⏳ optionnel non bloquant paper trading (S 4-6h estimé) |
| **Phase 5 close tag** | tag `v1.2.0-phase-5-safety-dashboard` → `4aea1c7` | Jean-Yves | ✅ pushé sur GitHub 2026-05-13 |
| **Phase 6+ plan** | `docs/phase_6_plan.md` (2 modules 27 thread-safety + 28 OperatingMode alignment, module 29 univers reporté post-paper-trading) | Strategist | ✅ posé |
| **Phase 6+ N+1** | module 27 `state/persistence.py` thread-safety brief Round 1 (IDEA-028 P0 BLOCKER, lock v2.0 acceptée pour `dashboard/app.py` DEC-024 retrait workaround) | Strategist | ✅ posé (`docs/briefs/brief_persistence_thread_safety_v1_0.md`) — M-L 10-15h |
| **Phase 6+ N+1 Round 2** | module 27 pre-code review | Trader | ✅ READY ✅ (`05c780c`) — 6/6 grep #4-bis cohérent + 10/10 PT-Q AGREE strict, bonus confirmation `sqlite3.threadsafety=3` SERIALIZED, 2 nuances mineures non-bloquantes (§6.1 `_close_lock` hot-path + §6.2 `_init_schema` main-thread contract) |
| **Phase 6+ N+1 GO Round 3 direct** | module 27 + R3-D1 `collections.deque` thread-safe `_all_connections` (CPython atomic, pas de lock hot-path) + R3-D2 `_init_schema` main-thread contract documenté docstring | Strategist | ✅ émis (`bridge/inbox-trader.md`) — pas de lock v1.1, audit follow-up sweep 4 axes mandate confirmé post-Round 3 candidate |
| **Phase 6+ N+1 Round 3** | module 27 implémentation refactor `state/persistence.py` + retrait `dashboard/app.py` workaround + tests multi-thread PT1-PT9 + audit follow-up sweep 4 axes | Trader | ✅ ACCEPTANCE CANDIDATE **100 % maintenu** + audit CLEAN Bucket A=0 — chaîne 5 commits `c0e8ad8` → `b71e67f` (effort réel ~5h vs anticipation M-L 8-12h, ~40 % plus rapide) |
| **Phase 6+ N+1 DEC-028** | acceptance module 27 thread-safety + IDEA-028 P0 BLOCKER RÉSOLU | Strategist | ✅ émis (`bridge/decisions.md`) — 16ème confirmation pattern « pure compute + I/O = 100 % », 19 thread tests +0 régression (1211 → 1230 PASS), convention durable « refactor structurant lock v2.0 + audit follow-up CLEAN » documentée |
| **Phase 6+ N+2** | module 28 `state/types.py` OperatingMode TypeAlias central + propagation cross-modules brief Round 1 (IDEA-027 P2, pure typing refactor, 0 audit follow-up requis) | Strategist | ✅ posé (`docs/briefs/brief_operating_mode_alignment_v1_0.md`) — S 3-5h, 0 nouvelle dep, dernier module core Phase 6+ |
| **Phase 6+ N+2 Round 2** | module 28 pre-code review | Trader | ✅ READY ✅ (`0a821eb`) — 5/5 grep #4-bis cohérent + bonus inventaire exhaustif 6 modules Literal local + 6/6 OM-Q AGREE strict, 1 mineur §6.1 Bucket B légitime (scheduler/jobs.py + pipeline/live.py manquants brief §4.2) + §6.2 mineur `DashboardOperatingMode` alias |
| **Phase 6+ N+2 GO Round 3 direct** | module 28 + R3-D1 scope 7 modules (vs 5 brief, lock v3.0 acceptée scheduler+pipeline migration typing only) + R3-D2 `DashboardOperatingMode` backward compat alias 1-ligne | Strategist | ✅ émis (`bridge/inbox-trader.md`) — pas de lock v1.1, mea culpa Strategist mineur brief §4.2 incomplet documenté |
| **Phase 6+ N+2 Round 3** | module 28 implémentation `state/types.py` NEW + migration typing 7 modules + tests OM1-OM6 | Trader | ✅ ACCEPTANCE READY **100 % combined state+dashboard** — chaîne 10 commits `c45008e` → `0d12324` (effort réel ~2.5h vs anticipation S 3-4h, ~30 % plus rapide) |
| **Phase 6+ N+2 DEC-029** | acceptance module 28 OperatingMode TypeAlias + IDEA-027 P2 RÉSOLU + 🎉 PHASE 6+ CLOSE STRUCTURELLE | Strategist | ✅ émis (`bridge/decisions.md`) — 17ème confirmation pattern « pure compute = 100 % » (state/types.py NEW), convention durable « TypeAlias central + frozenset refused sets » documentée, 14 type tests +0 régression (1230 → 1244 PASS), 9 erreurs mypy pré-existantes ouvertes IDEA-030 P3 Phase 7+ |
| **Phase 6+ close mini-handoff** | `docs/phase_6_session_handoff_2026-05-14_phase_6_close.md` | Strategist | ✅ rédigé — conventions PH6-D1..D8 + 4 patterns durables + IDEAs Phase 7+ + actions Jean-Yves push + tag |
| **Phase 6+ close tag** | tag `v1.3.0-phase-6-thread-safe-aligned` → `7323477` | Jean-Yves | ✅ pushé sur GitHub 2026-05-14 |
| **Phase 7 ouverture** | Plan Phase 7 univers étendu (IDEA-025) + décision propriétaire Jean-Yves amend décision #1 CLAUDE.md (SP500+Nasdaq100 → +Russell 2000 +IBD 50 optionnel) | Strategist + Jean-Yves | ✅ `docs/phase_7_plan.md` posé |
| **Phase 7 N+1** | module 29 `data/universe.py` extension multi-source Russell 2000 + IBD 50 optionnel brief Round 1 | Strategist | ✅ `docs/briefs/brief_universe_extension_v1_0.md` posé — M-L 8-15h |
| **Phase 7 N+1 Round 2** | module 29 pre-code review | Trader | ✅ READY ✅ (`73271ee`) — 5/5 grep #4-bis + bonus fetch live iShares URL confirmé empiriquement + 8/8 UE-Q AGREE strict, 1 mineur §6.1 (nom dataclass `Universe` vs brief `UniverseSnapshot`) + 1 confirmation §6.2 (pipeline/live.py NON caller, 0 lock v1.1 DEC-020) |
| **Phase 7 N+1 GO Round 3 direct** | module 29 + R3-D1 préserver nom `Universe` + étendre fields russell2000/ibd50 defaults `()` (backward compat 100 %) + R3-D2 confirmation 0 lock v1.1 DEC-020 + mandate validation UE10 backtest 5y trades > 0 | Strategist | ✅ émis (`bridge/inbox-trader.md`) — pas de lock v1.1, pas de Round 2-bis |
| **Phase 7 N+1 Round 3** | module 29 implémentation `Universe` extension + Russell 2000 source + 3 YAML configs + tests UE1-UE10 + validation UE10 backtest 5y | Trader | ✅ ACCEPTANCE READY scope brief **95.4 % `data/universe.py`** — chaîne 6 commits `454bff8` → `2d88bde` (effort réel ~5h, ~50 % plus rapide). ⚠️ UE10 BLOCKED = découverte empirique critique FILTER A1 systematic veto |
| **Phase 7 N+1 DEC-030** | acceptance module 29 universe extension (scope brief intégral) + UE10 escalation séparée | Strategist | ✅ émis (`bridge/decisions.md`) — 18ème confirmation pattern « pure compute + I/O ≥ 95 % », 27 tests universe +0 régression (1244 → 1271 PASS), hypothèse « élargir univers résout IDEA-025 » EMPIRIQUEMENT INVALIDÉE par UE10 |
| **Phase 7 N+2** | module 30 `scripts/audit_filter_a1.py` audit non-intrusif brief Round 1 (0 modif strategy/filters ni strategy.yaml — output data brute pour Jean-Yves charter decision) | Strategist | ✅ posé (`docs/briefs/brief_audit_filter_a1_v1_0.md`) — S-M 4-7h, AUCUNE nouvelle dep, AUCUN audit follow-up |
| **Phase 7 N+2 Round 2** | module 30 pre-code review | Trader | ✅ READY ✅ (`18e6f05`) — 5/5 grep #4-bis + finding clé architectural (`FilterAResult.details["a1"] = {gspc, ixic}` réutilisable, pas de réimplémentation) + 6/6 FA-Q AGREE strict, 1 mineur §6.1 Bucket B (3 indices `^GSPC`+`^IXIC`+`^VIX` au lieu de 1 dans ma reco FA-Q1 — 4ème mea culpa Strategist cumulé) |
| **Phase 7 N+2 GO Round 3 direct** | module 30 + R3-D1 inclusion 3 indices macro (^GSPC + ^IXIC + ^VIX) | Strategist | ✅ émis (`bridge/inbox-trader.md`) — pas de lock v1.1, convention « brief listing best-effort, Trader grep authoritative » 4 confirmations consécutives Phase 6+/7 |
| **Phase 7 N+2 Round 3** | module 30 implémentation `scripts/audit_filter_a1.py` 3-indices + tests + run audit réel + commit output | Trader | ✅ ACCEPTANCE READY **93.5 % `scripts/audit_filter_a1.py`** — chaîne 4 commits `c31ab00` → `43bba81` (effort réel ~4h, match anticipation) + bonus flake fix `test_persistence_threading` |
| **Phase 7 N+2 DEC-031** | acceptance module 30 + 🎯 RÉVÉLATION EMPIRIQUE FILTER A passe 49.6 % 10y + ✅ IDEA-025 RÉSOLUE non-problème stratégique | Strategist | ✅ émis (`bridge/decisions.md`) — 19ème confirmation pattern « pure compute ≥ 80 % », convention « smoke test empirique double itération » Phase 7 confirmée, UE10 BLOCKED empiriquement invalidé biaisé fenêtre 2020-2024, FILTER A by-design correct |
| **Jean-Yves arbitrage path α/β/γ** | α paper trading direct (recommandé) / β mini backtest 2024 validation ~1h / γ charter amendment NON recommandé | Jean-Yves | ⏳ décision attendue |
| **Phase 7 module 31 mini-validation 2024 (option β retenue)** | extension `scripts/run_backtest_demo.py` `--universe-yaml` + `--max-tickers` + run 148 tickers × 2024 | Trader | ✅ EXECUTED `c2467bd` → `3c3dde4` — **0 trades** sur 148 × 2024 (75 % A pass) — diagnostic 3-layer révèle bottleneck **A ∧ B ∧ C ∧ D collective veto** |
| **Phase 7 DEC-032** | acceptance module 31 mini-validation + 🎯 BOTTLENECK SHIFT empirique + ouverture IDEA-032 audit B/C/D Phase 8+ | Strategist | ✅ émis (`bridge/decisions.md`) — pattern « bottleneck shift » Phase 7 = 3 itérations empiriques consécutives, IDEA-025 partiellement RÉSOLUE (FILTER A clarifié), IDEA-032 NEW P1 |
| **Jean-Yves arbitrage final post-DEC-032** | 3 paths : a tag close as-is + paper conservateur / **b audit B/C/D Phase 8+ RECOMMANDÉ Strategist** / c charter amendment NON recommandé | Jean-Yves | ✅ option (b) retenue 2026-05-14 « GO brief module 32 » post 5ème mea culpa Strategist méthodologique (cap 150 SP500-only) |
| **Phase 8 ouverture** | Plan Phase 8 audit B/C/D non-intrusif (IDEA-032) + 4 hypothèses à discriminer (A charter / B bug / C stub earnings / D pivot detection) | Strategist | ✅ `docs/phase_8_plan.md` posé |
| **Phase 8 N+1** | module 32 `scripts/audit_filters_bcd.py` audit non-intrusif brief Round 1 (réutilisation cache OHLCV module 31, 0 modif strategy/filters ni strategy.yaml) | Strategist | ✅ `docs/briefs/brief_audit_filters_bcd_v1_0.md` posé — S-M 4-5h |
| **Phase 8 N+1 Round 2** | module 32 pre-code review | Trader | ✅ READY ✅ (`212f08a`) — 6/6 grep #4-bis cohérent + bonus structurels (4 helpers publics séparés `evaluate_filter_a/b/c/d`, 14 sub-conditions exhaustives, 179 parquet cache files, `pd.read_parquet` direct) + 8/8 BCD-Q AGREE strict, 1 mineur §6.1 architectural légitime (C exige Pivot REQUIS) |
| **Phase 8 N+1 GO Round 3 direct** | module 32 + R3-D1 pattern C gated sur B pivot (eligibility rate + pass rate parmi évaluables) | Strategist | ✅ émis (`bridge/inbox-trader.md`) — pas de lock v1.1, pattern naturel cohérent architecture |
| **Phase 8 N+1 Round 3** | module 32 implémentation `scripts/audit_filters_bcd.py` + tests BCD1-BCD8 + run audit réel + commit output | Trader | ✅ ACCEPTANCE READY **90.3 %** — chaîne 4 commits `476db84` → `128e0c8` (effort réel ~5h within S-M 4-5h) |
| **Phase 8 N+1 DEC-033** | acceptance module 32 + 🎯 RÉVÉLATION EMPIRIQUE Suspect #1 b4 1.1 % CRITICAL + ✅ IDEA-032 RÉSOLUE | Strategist | ✅ émis (`bridge/decisions.md`) — 20ème confirmation pattern « pure compute ≥ 80 % », 4 hypothèses discriminées (C ruled out, A confirmed, B/D partielles), CLAUDE.md « biais survie » confirmé empiriquement |
| **Jean-Yves arbitrage post-DEC-033 → option (c) retenue** | path (c) Russell ciblé mini-audit 2024 | Jean-Yves | ✅ option (c) retenue 2026-05-14 |
| **Phase 8 N+2 Russell mini-audit (module 32-bis)** | re-run `scripts/audit_filters_bcd.py --universe-yaml configs/universe_russell2000.yaml --max-tickers 150 --year 2024` (0 code modifié, réutilisation pure) | Trader | ✅ EXECUTED chaîne 2 commits `c4c0c8c` artifacts + `935bcc9` handoff — 118/150 cachés OK, 4578 A-passing tuples, 0 fetch yfinance |
| **Phase 8 N+2 DEC-034** | acceptance module 32-bis + 🎯 **PATH (c) EMPIRIQUEMENT INVALIDÉ** + ✅ IDEA-025 RÉSOLUE DÉFINITIVEMENT | Strategist | ✅ émis (`bridge/decisions.md`) — b4 SP500 1.1 % vs Russell 0.7 % cross-universe consistency, hypothèse A confirmée 5 investigations indépendantes, pattern « bottleneck shift » 4 itérations consécutives |
| **Jean-Yves arbitrage post-DEC-034 → option (β) retenue** | proposition validation chartiste empirique ADOCIA tirée formation chartiste | Jean-Yves | ✅ proposition retenue 2026-05-14 — pattern « test chartiste connu » 6ème investigation décisive |
| **Phase 9 ouverture** | Plan Phase 9 validation chartiste empirique + DEC-035 amendement décision #1 ajout EURONEXT Paris | Strategist + Jean-Yves | ✅ `docs/phase_9_plan.md` posé + DEC-035 documentée |
| **Phase 9 N+1** | module 33 `scripts/validation_chartiste.py` OU extension `audit_filters_bcd.py` flag `--ticker` brief Round 1 (ADOCIA.PA breakout sept 2014 single-ticker) | Strategist | ✅ `docs/briefs/brief_validation_chartiste_adocia_v1_0.md` posé — S 2-3h |
| **Phase 9 N+1 Round 2** | module 33 pre-code review | Trader Agent #2 | ✅ READY ⚠️ RFC mineur VC-Q1 (`28718b7` worktree `claude/pensive-nobel-319391`) — 6/6 grep #4-bis authoritative + 5/6 VC-Q AGREE strict + 1 counter-proposition architecturale légitime (new script vs extension) + 2 gaps techniques (fetch indices 2013-04 + ADOC.PA) |
| **Phase 9 N+1 GO Round 3 direct** | module 33 + R3-D1 nouveau script `scripts/validation_chartiste.py` (préserve DEC-033 + helpers importables + `signal_eval_production` réutilisable) + R3-D2 fetch extensions yfinance acceptables v1.0 (~5-10 min cumul) + sanity check `.PA` 1-jour récent | Strategist | ✅ émis (`bridge/inbox-trader.md`) — pas de lock v1.1, 6ème mea culpa Strategist cumulé Phase 6+/7/8/9 |
| **Phase 9 N+1 Round 3** | module 33 implémentation `scripts/validation_chartiste.py` + fetch yfinance + run ADOC.PA 2013-2014 + tests VC1-VC5 + verdict décisif | Trader Agent #2 | ✅ ACCEPTANCE READY **84.4 %** + verdict ❌ NOT_DETECTED — chaîne 4 commits HEAD `800ff74` (effort réel ~2.5h within S 2.5-3h, 100 weeks × 63 A-passing × 0 signals) |
| **Phase 9 N+1 DEC-036** | acceptance module 33 + 🐛 BUG pivot detector confirmé empiriquement + DEC-034 hypothèse A RÉVISÉE invalide + IDEA-025 RÉOUVERTE | Strategist | ✅ émis (`bridge/decisions.md`) — méta-pattern Phase 9 « 5 audits stats invalidés par 1 test chartiste empirique », pattern « bottleneck shift + smoke test empirique multi-itération » 6 itérations Phase 7+8+9 |
| **Jean-Yves arbitrage post-DEC-036 → option (i) retenue** | « Ok pour (i) » explicit approval écrit 2026-05-14 — Fix code `strategy/pivot.py` DEC-003 lock v1.1.X | Jean-Yves | ✅ approval retenu 2026-05-14 |
| **Phase 10 ouverture** | Plan Phase 10 implicite + brief module 34 fix pivot detector v1.0 | Strategist | ✅ `docs/briefs/brief_fix_pivot_detector_v1_0.md` posé — M-L 8-12h, refactor cohérent CLAUDE.md « Pas de magic numbers » + re-run module 33 obligatoire + audit follow-up Trilogy |
| **Phase 10 N+1 Round 2** | module 34 pre-code review | Trader Agent #2 | ✅ READY ⚠️ BLOQUÉ RFC (`c0d4715`) — 7ème mea culpa Strategist cumulé : brief v1.0 FX-Q1/Q2/Q3/Q4 OFF-TARGET (OUTLIER_RATIO + stale pivot WARN logs seuls). Cause réelle empirique : drift callers vs YAML + YAML B3 trop strict. Empirical sweep direct ADOCIA : (lookback=35, spread≥0.13) → PIVOT 18.79€ détecté |
| **Phase 10 N+1 Jean-Yves charter approval** | « ok (i.a) + (i.b) » 2026-05-14 — refactor callers + adjust YAML B3 params | Jean-Yves | ✅ explicit approval écrit |
| **Phase 10 N+1 Brief v1.1 (REMPLACE v1.0)** | refactor 4 callers lecture YAML + adjust YAML B3 (lookback 26→35, max_spread 0.015→0.15) + 0 modif `strategy/pivot.py` (DEC-001 conservé) | Strategist | ✅ `docs/briefs/brief_fix_pivot_detector_v1_1.md` posé — S 4-6h révisé (vs M-L 8-12h v1.0) |
| **Phase 10 N+1 Round 3** | module 34 v1.1 implémentation + re-run module 33 ADOCIA + audit Trilogy | Trader Agent #2 | ✅ ACCEPTANCE READY PARTIAL — chaîne 5 commits HEAD `f0508b6` (effort within S 4-6h, **pivot bug fixed ✅ b3 1.6 %→31.7 %**, mais 2ème bug b2/b4 identifié hors-scope) |
| **Phase 10 N+1 DEC-037** | acceptance partial module 34 v1.1 + 🎯 PIVOT BUG FIXED EMPIRIQUEMENT + ⚠️ BOTTLENECK SHIFT 7ème itération b2/b4 identifié | Strategist | ✅ émis (`bridge/decisions.md`) — scope brief livré correctement (5 callers refactor + YAML adjust + audit Trilogy CLEAN), PH10-D3 NOT MET dû 2ème bug hors-scope |
| **Jean-Yves arbitrage CRITIQUE post-DEC-037** | 3 paths : (α) accept partial + tag + IDEA Phase 11+ b2/b4 / **(β) Phase 11/module 35 fix b2/b4 RECOMMANDÉ** (requires Jean-Yves explicit charter approval écrit DEC-001 strategy/filters.py) / (γ) re-scope v1.2 REJETÉ | Jean-Yves | ✅ option (β) retenue 2026-05-14 « go B » explicit charter approval écrit |
| **Phase 11 ouverture** | Plan Phase 11 implicite (module 35 fix b2/b4 + re-run module 33 ADOCIA + audit Trilogy + DEC-038) | Strategist | ✅ ouverte 2026-05-14 post-« go B » |
| **Phase 11 N+1** | module 35 fix `_evaluate_b2`+`_evaluate_b4` brief Round 1 v1.0 (slice `[-6:-1]` au lieu de `[-5:]` exclut breakout candle, aligne spec chartiste textbook) | Strategist | ✅ `docs/briefs/brief_fix_b2_b4_evaluate_v1_0.md` posé — S-M 4-7h, 6 FB-Q + 5 FB-CASES, conditions acceptance DEC-038 stricte |
| **Phase 11 N+1 Round 2** | module 35 pre-code review | Trader Agent #2 | ✅ READY ⚠️ RFC pré-emptif (`21685dd` worktree) — 6/6 FB-Q AGREE + 8ème #4-bis catch Strategist (brief §4 omission `bb_widths.iloc[-1]` 4ème slice) + sweep empirique direct ADOCIA prédit b2b STILL False post-fix (parabolic run-up 2 semaines pré-breakout) |
| **Phase 11 N+1 Jean-Yves arbitrage Round 2** | 3 paths : (a) accept partial ADOCIA / (b) re-spec window plus large DÉCONSEILLÉ / **(c) ou combo (a)+(c) re-test ticker canonique Minervini** | Jean-Yves | ✅ combo (a)+(c) retenu 2026-05-14 « ok pour ta recommandation » |
| **Phase 11 N+1 GO Round 3 direct** | module 35 fix v1.0 + 4ème slice `bb_widths.iloc[-2]` (8ème #4-bis catch intégré) + re-run validation chartiste 2 tickers (ADOCIA + ANET 2024 canonique Minervini default Strategist) | Strategist | ✅ émis (`bridge/inbox-trader.md`) — ANET 2024 default, Trader libre proposer alternative si setup non-canonique post-grep |
| **Phase 11 N+1 Round 3** | module 35 v1.0 implémentation 4 slices + tests Minervini + re-run ANET 2024 + ADOCIA + audit Trilogy | Trader Agent #2 | ✅ ACCEPTANCE READY PARTIAL — chaîne 2 commits HEAD `80ee835` worktree (transformation empirique massive +260%/+377%/+260%, 12 nouveaux tests FB1-FB5, 0 régression 417/417, audit Trilogy 3/4 CLEAN). PH11-D3 NOT MET dû b4a 0.03 hardcoded magic number (9ème bottleneck shift) |
| **Phase 11 N+1 DEC-038** | acceptance partial module 35 + 🎯 fix sémantique livré + ⚠️ 9ème bottleneck shift b4a magic number | Strategist | ✅ émis (`bridge/decisions.md`) — scope brief intégral livré, b4a 0.03 magic number scope Phase 11 N+2 |
| **Jean-Yves arbitrage post-DEC-038** | 3 paths : (α) accept partial + tag direct / **(β) Phase 11 N+2 module 36 fix b4a threshold YAML RECOMMANDÉ Strategist** S 2-3h + timebox (γ) conditionnel / (γ) big picture review immédiat | Jean-Yves | ✅ option (β) retenue 2026-05-14 « go b » explicit charter approval écrit |
| **Phase 11 N+2 ouverture** | Plan Phase 11 N+2 implicite (module 36 fix b4a YAML + re-run 4 tickers canoniques + audit Trilogy + DEC-039 + timebox γ conditionnel) | Strategist | ✅ ouverte 2026-05-14 post-« go b » |
| **Phase 11 N+2** | module 36 fix b4a threshold YAML extract brief Round 1 v1.0 (`strategy/filters.py:466` → `configs/strategy_shl_us_v1.1.yaml:82-84` `b4a_range_pct`, adjust empirique 0.03 → 0.10) | Strategist | ✅ `docs/briefs/brief_fix_b4_range_threshold_v1_0.md` posé — S 2-3h, 6 FX-Q, conditions DEC-039 stricte (≥1 ticker NVDA/CROX/AVGO DETECTED → FULL ACCEPTANCE) |
| **Phase 11 N+2 Round 2** | module 36 pre-code review | Trader Agent #2 | ✅ READY ⚠️ RFC CRITIQUE (`cd46b2c`) — sweep empirique 2 niveaux décisifs : (1) 24/24 runs 0 signals × [0.03, 0.15] (2) b4 TOTALEMENT désactivé STILL 0 signals → bottleneck shifte b2 + c3 = 10ème bottleneck shift consécutif Phase 7-11 |
| **Phase 11 N+2 Jean-Yves arbitrage Round 2** | 3 paths : (I) GO Round 3 + accept PARTIAL DEC-039 / (II) STOP + escalation γ directe / **(III) Bundle (β)+(γ) ARCHITECTURAL ACCEPTANCE RECOMMANDÉ Strategist** | Jean-Yves | ✅ option (III) retenue 2026-05-14 « ok pour recommandation » |
| **Phase 11 N+2 GO Round 3 ARCHITECTURAL** | module 36 scope étendu (b4a + b4b YAML extract symétrie + typed config + caller param passage, PAS de re-run validation chartiste obligatoire dû empirique impasse) | Strategist | ✅ émis (`bridge/inbox-trader.md`) — DEC-039 = nouveau pattern ARCHITECTURAL ACCEPTANCE, effort S ~1h révisé |
| **Phase 11 N+2 Round 3** | module 36 architectural implémentation (b4a + b4b YAML extract + FilterBB4TightMicroBaseConfig + tests FB6-FB8 + audit Trilogy axes 1+3+4) | Trader Agent #2 | ✅ ACCEPTANCE READY ARCHITECTURAL — chaîne 2 commits HEAD `32fe320` worktree (scope 5/5 conforme, +3 tests 1352 PASS, 0 régression strategy.* 417/417, coverage 100% maintenu, audit Trilogy CLEAN axes 1+3+4, Bucket A=0) |
| **Phase 11 N+2 DEC-039** | acceptance module 36 + 🎯 nouveau pattern ARCHITECTURAL ACCEPTANCE + ⏸️ STAND-BY γ Jean-Yves | Strategist | ✅ émis (`bridge/decisions.md`) — pattern « CLAUDE.md tout en YAML » cumul B3+B4, pattern « bottleneck shift » CLÔTURÉ Phase 11 N+2 (10 itérations) |
| **Phase 12 ouverture big picture review γ** | Plan Phase 12 + 5 options stratégiques (a)-(e) + recommandation Strategist combo (b) sweep paramétrique multi-filtre → (d) GO paper trading | Strategist | ✅ `docs/phase_12_big_picture_review_plan.md` posé — 10ème bottleneck shift confirmé empiriquement (Trader sweep b4 désactivé décisif) |
| **Phase 12 N+1 arbitrage option** | 5 paths : (a) continuer bottleneck shifts NON RECO / **(b) charter amendment v1.2 paramètres assouplis sweep multi-filtre CONDITIONAL RECO** / (c) charter amendment v1.2 moins filtres AND NON RECO / (d) accept ultra-selective + GO paper trading 0-2 trades/an POSSIBLE post (b) / (e) refonte framework chartiste NON RECO | Jean-Yves | ✅ option (b) retenue 2026-05-14 « ok pour recommandation » combo (b)→(d) |
| **Phase 12 N+1** | module 37 `scripts/sweep_params_multi_filter.py` sweep paramétrique multi-filtre brief Round 1 v1.0 (non-intrusif, 6 params × 4-5 valeurs × 4 tickers canoniques + SP500 cohérence, pattern Phase 7-8 modules 30/32 reproduit) | Strategist | ✅ `docs/briefs/brief_sweep_params_multi_filter_v1_0.md` posé — M-L 5-10h, 6 FB-Q, conditions DEC-040 stricte calibration cohérente OU « 0 candidate » preuve option (d) |
| **Phase 12 N+1 Round 2** | module 37 pre-code review | Trader Agent #2 | ✅ READY ⚠️ RFC architecture FB-Q5 (`28e52e2` worktree) — 10ème #4-bis catch Strategist : 5/6 magic numbers LITERAL inline strategy/filters.py (c1b 244 / c1c 246 / c3b 260 / c3c 261 / b2b 467) non-paramétrables via dataclass replace, seul b4a_range_pct paramétrable post-DEC-039 |
| **Phase 12 N+1 GO Round 3 OPTION (A)** | module 37 inline replication ~50-80 lignes paramétriques (préserve scope brief 100 % non-intrusif, pattern Phase 7-8 modules 30/32 reproduit naturellement, charter lock v1.1.X préservé intégral) | Strategist | ✅ émis (`bridge/inbox-trader.md`) — décision technique d'implémentation pas propriétaire, GO direct |
| **Phase 12 N+1 Round 3** | module 37 implémentation script `scripts/sweep_params_multi_filter.py` inline replication + sweep preview pré-emptif inline + tests + matrice empirique + recommandation calibration cohérente OU (d) | Trader Agent #2 | ⛔ **ABANDONNÉ 2026-05-14** — pivot fondamental post-mandat Jean-Yves comparaison formation LSL réelle |
| **Mandat Jean-Yves 2026-05-14 « Compare formation LSL vs charter v1.1 »** | Lecture intégrale 7 PDFs LSL + rapport comparatif | Strategist | ✅ rapport `docs/audits/comparison_charter_v1.1_vs_LSL_formation.md` posé (564 lignes) — 1er mea culpa STRUCTUREL Strategist Phase 1-3 acquitté |
| **Jean-Yves arbitrage rebase v2.0** | 3 paths : (A) Charter v2.0 LSL-faithful complet M-L 10-15h RECOMMANDÉ Strategist / (B) Charter v1.2 patché S-M 5-8h / (C) Combo (B)→(A) | Jean-Yves | ✅ option (A) retenue 2026-05-14 « go A » explicit charter approval écrit |
| **Phase 12bis ouverture** | Module 37bis Charter v2.0 LSL-faithful rebase complet (brief avec discipline source-traceability stricte chaque règle) | Strategist | ✅ `docs/briefs/brief_charter_v2_lsl_faithful_v1_0.md` posé — M-L 10-15h, 10 FB-Q, conditions DEC-040 stricte (ADOCIA DETECTED + ≥5/8 tickers canoniques) |
| **Phase 12bis Round 2** | module 37bis pre-code review | Trader Agent #2 | ✅ READY ⚠️ RFC architecture CRITIQUE (`23f7d0e` worktree) — 10ème #4-bis catch Strategist : 3 gaps brief v1.0 (strategy/exits.py inexistant / cascade callers massive / tests v1.1 1349) + effort sous-estimé XL 18-30h vs 10-15h |
| **Phase 12bis GO Round 3 SCOPE RÉVISÉ** | module 37bis sous-périmètre filtres uniquement (charter_version param `Literal["v1.1", "v2.0"]` préserve signatures + tests + cascade) + exits différé module 38 séparé | Strategist | ✅ émis (`bridge/inbox-trader.md`) — 3 counter-propositions Trader adoptées intégralement, FB-Q5 min_touches=2 préservé DEC-037 (ADOCIA detection) |
| **Phase 12bis Round 3** | module 37bis implémentation filters LSL-faithful + YAML v2.0 + tests + validation_chartiste_lsl_corpus + 5-8 tickers canoniques DETECTED | Trader Agent #2 | ✅ ARCHITECTURAL ACCEPTANCE READY — chaîne 2 commits HEAD `87ea9b4` worktree (charter_version dispatcher + 8 typed configs v2.0 + YAML source-annotated + filters_v2_lsl.py 650+ lignes + 33 tests + audit Trilogy Bucket A=0). Effort réel ~5h. **B-cascade ADOCIA PROUVÉE** ✅. Finding Filter C strict reject ADOCIA parabolic candle. |
| **Phase 12bis DEC-040** | acceptance module 37bis + 🎯 victoire B-cascade LSL-faithful + ⚠️ finding Filter C strict vs parabolic | Strategist | ✅ émis (`bridge/decisions.md`) — 2ème application pattern ARCHITECTURAL ACCEPTANCE, discipline source-traceability stricte 1ère application acquise |
| **Jean-Yves arbitrage post-DEC-040** | 3 paths : **(α) Phase 12ter LSL corpus large 8 tickers BE/FR (Picanol/DBV/Skechers/Lotus/Resilux/Direct Energie/Delta Plus/ADOCIA) ~30-60 min Trader avant module 38 RECOMMANDÉ STRATEGIST** / (β) loosen Filter C anti-pattern / (γ) re-spec ticker alternatif | Jean-Yves | ⏳ arbitrage attendu |
| **Jean-Yves arbitrage 2026-05-15 post-DEC-040** | (α) Phase 12ter LSL corpus large 8 tickers BE/FR avant module 38 RECOMMANDÉ | Jean-Yves | ✅ option (α) retenue 2026-05-15 « ok pr α » |
| **Phase 12ter ouverture** | Brief module 37ter validation LSL corpus large posé (8 tickers BE/FR fetch yfinance + run validation_chartiste_lsl_corpus charter v2.0 + matrice empirique + analyse divergences) | Strategist | ✅ `docs/briefs/brief_validation_lsl_corpus_v1_0.md` posé — S ~30-60 min, decision tree ≥4/8 DETECTED → DEC-041 / <4/8 → sweep micro_base_lookback_days |
| **Phase 12ter Round 3 direct** | module 37ter implémentation script validation_chartiste_lsl_corpus + 8 tickers fetchés + matrice empirique + analyse divergences | Trader Agent #2 | ✅ ACCEPTANCE READY — chaîne 3 commits HEAD `6aa0824` worktree (script 410L + 8 tickers (3 originals + 5 substitutes) + JSON + Markdown summary + matrice + 6/6 conditions). Effort ~40 min. **Verdict empirique 0/8 strict DETECTED** + architecture v2.0 B-cascade structurellement VALIDÉE (DBV.PA 3 weeks PASS + ADOCIA Sept 26 PASS) |
| **Phase 12ter DEC-041** | acceptance module 37ter + finding empirique majeur (c) weekly candle semantics confirmé | Strategist | ✅ émis (`bridge/decisions.md`) — Pattern ACCEPTANCE empirique transparent, 3 hypothèses post-DEC-040 discriminées : (a) RÉFUTÉ / (b) PARTIELLEMENT / (c) ✅ CONFIRMÉ MAJEUR |
| **Jean-Yves arbitrage post-DEC-041** | 4 paths : (α) accept v2.0 + module 38 + paper 0-2 trades/an Trader RECO / (β) loosen anti-pattern / (γ) re-design XL hors scope / **(δ) NEW refonte sémantique Filter C daily-aware** (best candle daily de la semaine BO, cohérent Breakouts.pdf, M ~3-5h Trader) — **RECOMMANDÉ STRATEGIST** | Jean-Yves | ✅ option (δ) retenue 2026-05-15 « OK pour (δ) » + mandat tableau récapitulatif exhaustif tous les exemples formation |
| **Phase 12quater ouverture** | Brief module 37quater Filter C daily-aware (refonte sémantique option δ) + Validation corpus EXHAUSTIF 23 tickers Miss_Monde + tableau récapitulatif Markdown clair pour validation Jean-Yves | Strategist | ✅ `docs/briefs/brief_filter_c_daily_aware_corpus_exhaustif_v1_0.md` posé — M-L ~6-10h, decision tree ≥12/23 → DEC-041bis architecture validée empirique + GO module 38 / 5-11/23 PARTIAL + arbitrage propriétaire / <5/23 re-évaluation |
| **Phase 12quater Round 3 direct** | module 37quater implémentation refonte Filter C daily-aware + extension corpus 23 tickers + tableau récapitulatif | Trader Agent #2 | ✅ ARCHITECTURAL ACCEPTANCE READY — chaîne 4 commits HEAD `f7f64f7` worktree (9/9 conditions livrées). **🎯 1ère détection canonique LSL strict** : MTV.MI 2015-01-30 (concordance ±1 mois). 1/23 strict mais B-cascade 8/13 (62%) PASS + daily-aware refonte effet positif (1 vs 0 weekly-only) |
| **Phase 12quater DEC-041bis** | acceptance module 37quater + 1ère détection canonique LSL + architecture v2.0 + daily-aware structurellement VALIDÉE | Strategist | ✅ émis (`bridge/decisions.md`) — 3ème application pattern ARCHITECTURAL ACCEPTANCE, 10/23 yfinance unavailable (43% corpus gap incl. SKX US suspect erreur format) |
| **Jean-Yves arbitrage post-DEC-041bis** | 4 paths : (α) accept + module 38 + paper 0-2 trades/an Trader RECO / (β) loosen anti-pattern NON RECO / (γ) re-design XL hors scope / **(δ-quinquies) NEW : follow-up yfinance ticker codes vérification + re-run AVANT arbitrage final** | Jean-Yves | ⛔ paths α/β/γ/δ-quinquies **OBSOLÈTES** — Jean-Yves clarification 2026-05-15 3 messages changent direction fondamentale |
| **🚨 PIVOT STRATÉGIQUE FONDAMENTAL Jean-Yves 2026-05-15** | 3 messages clarification : extension marchés européens + détection 11 exemples + AUCUNE limite trades + Jean-Yves gère money management. **Bot devient screener high recall** (vs trader autonome low precision) | Jean-Yves | ✅ direction confirmée |
| **Phase 12quinquies ouverture** | Brief module 37quinquies calibration empirique « high recall » + univers européen complet posé (5 items : univers européen 16 bourses + calibration seuils sur valeurs réelles 11 exemples Jean-Yves + souplesse TB longues + Filter A/D OFF + re-run validation) | Strategist | ✅ `docs/briefs/brief_charter_v2_calibration_empirique_11_exemples_v1_0.md` posé — M-L ~5-9h, cible ≥ 11/11 DETECTED (compromis 9-10/11) |
| **Phase 12quinquies Round 3 direct** | module 37quinquies implémentation calibration empirique + univers européen complet + 11 exemples validation | Trader Agent #2 | ✅ ACCEPTANCE READY — chaîne 4 commits HEAD `e36b5da` worktree (10/10 conditions livrées). **🎯 10/11 DETECTED = 100% yfinance available** (VAL8.AS seul not_available hors contrôle). Effort réel ~3h (~50% sous brief M-L 5-9h). 3 concordances perfect (ADOC.PA, PPC, DIB.MI) + 7 signaux antérieurs |
| **Phase 12quinquies DEC-042 FULL ACCEPTANCE** | acceptance module 37quinquies + 🎯 pivot stratégique « high recall » confirmé empiriquement + 1ère FULL ACCEPTANCE Phase 12+ | Strategist | ✅ émis (`bridge/decisions.md`) — 10 seuils calibrés empirique fact-based, source-traceability stricte, sortie définitive cycles bottleneck shift + calibration |
| **Path forward Phase 12sexies** | (1) Tag candidat `v2.1.0-charter-v2-calibrated` (Jean-Yves push GF-1) + (2) Module 38 exits LSL refonte 6 tactiques (R1/R2/escalier/climax/hyper-climax/belle au bois dormant/coupe) sur 4 modules Phase 4 lockés, **pre-condition Jean-Yves explicit lock release DEC-019/020/024 obligatoire** — M-L 8-12h Trader + (3) Plan paper trading IBKR univers européen complet + US | Jean-Yves + Strategist + Trader | ⏸️ différé conditional Jean-Yves test BLIND `COR.LS` 2011-11 à 2014-04 préalable |
| **🔬 Module 37sexies — Test BLIND charter v2.0 pré-push tag v2.1.0** | Jean-Yves mandat validation modèle sur nouvel exemple non-utilisé pour calibration : Corticeira Amorim SGPS SA (`COR.LS` Euronext Lisbon Portugal) fenêtre 2011-11 à 2014-04, détail point par point tous critères calcul. Pure validation BLIND — aucune modif code/YAML | Strategist | ✅ `docs/briefs/brief_blind_test_corticeira_amorim_v1_0.md` posé — S ~15-45 min Trader |
| **Phase 12sexies Round 3 direct** | module 37sexies test BLIND COR.LS implémentation | Trader Agent #2 | ✅ DELIVERED — chaîne 2 commits HEAD `74cafce` worktree (sanity COR.LS 767 rows + 6 signaux TB DETECTED en 3 clusters : A nov-déc 2012 @ 1.50€ / B nov 2013 @ 2.14€ / C avr 2014 @ 3.10€, progression +107% sur 17 mois). Effort réel ~25 min. **Mais format insuffisant pour validation chartiste Jean-Yves** |
| **Jean-Yves feedback critique post-37sexies** | 3 questions : (1) format insuffisant — besoin début pattern / fin BO / zone vente / gain ; (2) Cluster A pas de TB visible chartiste ; (3) Cluster C avril 2014 point haut donc pas TB | Jean-Yves | ✅ feedback transmis Strategist 2026-05-15 |
| **🔬 Phase 12septies — module 37septies Clarification format chartiste + investigation clusters A/C** | Réécriture `docs/audits/blind_test_corticeira_amorim_2011_2014.md` format sections 1-9 par cluster (début pattern + fin BO + entry/stop/R/exit/gain + justification chartiste) + investigation hypothèses divergence Jean-Yves clusters A + C | Strategist | ✅ `docs/briefs/brief_blind_test_corticeira_clarification_v1_0.md` posé — S ~30-60 min Trader, aucune modif code/YAML |
| **Phase 12septies Round 3 direct** | module 37septies clarification format BLIND COR.LS | Trader Agent #2 | ✅ DELIVERED — commit `69af4dd` worktree. Verdicts chartiste sincères concordance Jean-Yves 100% : A faux positif probable (drawdown 14.6% > seuil), B TB valide marginal, C faux positif avéré (sommet run vertical). 3 gaps architecturaux v2.0 identifiés : drawdown adaptive sous-estime + climax entry-side absent + sur-signalisation |
| **🔄 PIVOT STRATÉGIQUE JEAN-YVES 2026-05-15** | « Pas accès TradingView, postpose décision calibration, implémente module 39 pour visualiser bot avant décision » — re-séquencement : module 39 audit/visualisation AVANT décision module 37octies / push tag v2.1.0 / module 38 | Jean-Yves | ✅ pivot acquitté |
| **🚀 Phase 13 — Module 39 audit/visualisation patterns dashboard** | 7 composants : SQLite signals + validations tables + script backfill historique + page `/signals` liste + page `/signals/{id}` détail + chart Plotly annoté + tableau sections 1-9 + boutons Validate/Reject + Notes + lien `/history`. PAS de TradingView (Plotly natif). PAS de IBKR submission (Phase 13 future). Outil calibration informée + base infrastructure Phase 13 | Strategist | ✅ `docs/briefs/brief_module_39_signals_visualization_dashboard_v1_0.md` posé — M ~13-14h |
| **Phase 13 Round 3 direct** | module 39 implémentation | Trader Agent #2 | ⛔ **brief v1.0 OBSOLÈTE — pivot architectural majeur** |
| **🚨 PIVOT ARCHITECTURAL Module 39 v2.0** | Scoring 0-100 multi-critères (Filter B 60pts + C 30pts + D 10pts + bonus/malus ±10) + slider score min dashboard + **TradingView widget tv.js embed** (PAS Plotly). 11ème mea culpa STRUCTUREL Strategist : AND collective stricte inadéquat vs LSL Miss_Monde p.7 « sans exiger forme parfaite » | Strategist | ✅ `docs/briefs/brief_module_39_signals_scoring_tradingview_v2_0.md` posé — M-L ~17-21h, 8 items, 15 conditions DEC-044 |
| **Phase 13 Round 3 #4-bis pre-code review module 39 v2.0** | Trader sanity check architecture brief v2.0 + 9 RFCs constructifs | Trader Agent #2 | ✅ READY ⚠️ RFC (`a5ba88f` worktree) — 2 architecturaux + 7 tactiques. Aucun BLOQUÉ |
| **Phase 13 GO Round 3 explicit module 39 v2.0** | Strategist acquitte 9 RFCs intégralement : RFC-1 fonctions séparées `evaluate_filter_*_v2_scored` (préserve 0 régression empirique boolean) + RFC-2 schema additif strict + 7 tactiques. Pas d'arbitrage Jean-Yves requis (décisions techniques pures) | Strategist | ✅ émis (`bridge/inbox-trader.md`) — effort cible M-L ~16-21h |
| **Phase 13 Round 3 implémentation module 39 v2.0** | module 39 v2.0 implémentation : 2 fonctions séparées boolean/scored + SQLite additif + backfill async + mapping TV + slider JS vanilla + TradingView widget tv.js + validate/reject | Trader Agent #2 | ⏳ attente |
| **Phase 12quater (post-LSL corpus)** | module 38 refonte exits 6 tactiques LSL sur 4 modules Phase 4 (exit_engine + regimes + state_machine + swing_lows DEC-019/020/024) | Strategist + Trader | ⏳ pre-condition : ≥4/8 tickers canoniques DETECTED OR sweep micro_base_lookback_days + Jean-Yves explicit lock release DEC-019/020/024 — M-L 8-12h |
| **Utility launcher** | `launch_dashboard.bat` Windows double-click launcher (active venv + init state.db + lance dashboard + ouvre navigateur) | Strategist | ✅ commit `a2e28e6` |
| **GO paper trading effectif** | 6-8 semaines IBKR paper trading (cible août-septembre 2026, après Phase 6+ close) | Jean-Yves | ⏳ post Phase 6+ close + tag `v1.3.0-phase-6-thread-safe-aligned` |

Les 2 tracks sont **indépendants** — Trader choisit l'ordre.

---

## Prochains milestones

1. ✅ **Phase 3 close** → tag `v1.0.0-phase-3-complete` (2026-05-11)
2. **Phase 4 N+9** module 15 (`broker/ib_paper.py`) Round 2 pre-code review → Round 3 implémentation → DEC-016
3. **Phase 4 N+10** module 18 (`state/persistence.py`) brief + cycle Round 1/2/3
4. **Phase 4 N+11** module 16 (`broker/orders.py`) brief + cycle
5. **Phase 4 N+12** module 17 (`scheduler/jobs.py`) brief + cycle
6. **Phase 4 N+13** module 19 (`pipeline/live.py`) brief + cycle + **audit follow-up obligatoire** (pattern Trilogy Bucket A)
7. **Phase 4 close** → tag candidat `v1.1.0-phase-4-paper-trader` (juillet 2026 cible)
8. **Phase 5** kill switches + alertes + dashboard FastAPI → juillet 2026
9. **Paper trading 6-8 semaines** → août-septembre 2026
10. **Possible bascule réel** (Go/No-Go) → oct-nov 2026 tentatif

---

## IDEAs ouvertes (sélection)

| ID | Priorité | Sujet | Phase validation |
|---|---|---|---|
| IDEA-022 | P3 | `np.bool_` rugosity `_no_climax_run` | Pré-Phase 4 mypy strict |
| IDEA-022bis | **P0** | 🚨 Bucket A #1 TRAILING crash runner.py (RESOLU Round 4) | Closed post-DEC-009 |
| IDEA-022ter | **P0** | 🚨 Bucket A #2 OPEN_FREE skip runner.py (RESOLU Round 5) | Closed post-DEC-010 |
| IDEA-022quater | **P0** | 🚨 Bucket A #3 DAILY TRAILING runner.py (RESOLU Round 6) | Closed post-DEC-011 |
| IDEA-023 | P3 | `StrategyConfig.raw Field(exclude=True)` permanent fix circular reference | Pending Phase 4+ |
| IDEA-024 | P3 | Docstring `_build_jinja_env` cohérent R3-D3 déviation (cosmétique) | Pending Phase 4+ |
| IDEA-025 | **P2** | Validation chartiste post-Phase 4 : 0 trades sur 20 mega-caps SP500 → tester univers mid-cap growth | Phase 4 paper trading (module 19 pipeline live) |
| **IDEA-026** | **P1** (NEW) | 🚨 **Phase 4-bis : wire faithful `_friday_signal_eval` AVANT paper trading effective** — `_default_signal_eval` stub retourne `()`, caller doit injecter wire production ~150-200 lignes (gating obligatoire paper trading effective) | Phase 4-bis (effort 8-12h) |

Liste complète : `IDEAS.md` (18+ idées ouvertes Phase 1-3).

---

## Conventions UI Code Desktop (depuis charte v1.1)

- **Tasks panel** : utilisé côté Strategist ET Trader pour to-dos de session courante. Pas partagé via git.
- **Plan panel** : ignoré (overlap avec briefs durables `docs/briefs/*.md`).
- **Preview panel** : Phase 5 only (dashboard FastAPI).
- **Worktree/git panel** : surveiller diff avant commit.

---

## Garde-fous récents

- **GF-7** (depuis 2026-05-10) : vérifier l'architecture opérationnelle réelle en début de session (capture d'écran ou question explicite si ambiguïté). Cf. `bridge/context/garde_fous.md`.
- **GF-8** (depuis 2026-05-11) : Strategist review #4-bis exige `git diff <prev>..<trader_head> -- src/` et `git status --short` clean avant ACCEPTANCE claim. Origine DEC-013 addendum recovery.
- **GF-2 (Phase 4, candidate brief module 15)** : refus dur du démarrage du client broker si `operating_mode != "PAPER_TRADING"`. Premier garde-fou Phase 4 spécifique. Sera officialisé au moment de DEC-016 acceptance.

---

## Calendrier projet (rappel révisé)

| Période | Phase / Action | Statut |
|---|---|---|
| Mai 2026 | Phase 3b modules 11-14 | **en cours** |
| Juin-juillet 2026 | Phase 4 IBKR paper + Phase 5 safety/dashboard | planifié |
| Août-septembre 2026 | Paper trading 6-8 semaines | planifié |
| Octobre-novembre 2026 | Possible bascule réel | tentatif |

---

*Maintenu par Claude Strategist. Auto-actualisé à chaque DEC-XXX milestone. Pour le contexte complet et historique : `bridge/context/project_state.md`, `bridge/decisions.md`, `docs/phase_3b_session_handoff_2026-05-*.md`.*
