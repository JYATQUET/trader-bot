# Plan Phase 6+ — Pré-PILOT thread-safety + alignment

> Phase 6+ ouverte le 2026-05-13 par Claude Strategist post-Phase 5
> close + tag `v1.2.0-phase-5-safety-dashboard`. Cible : résoudre
> les dettes techniques **pré-PILOT** AVANT paper trading effectif
> + bascule réel.

---

## 1. Mission Phase 6+ pré-PILOT

Phase 5 a livré l'infrastructure surveillance complète, mais 2 dettes
techniques bloquent **PILOT** et fragilisent **paper trading effectif** :

1. **IDEA-028 (P2 → P0 maintenant)** — Thread-safety SQLite.
   `PersistenceStore.check_same_thread=True` + workaround
   `close + lazy reopen` DEC-024 ne supportent pas N threads
   concurrents. Dashboard + pipeline live + scheduler simultanés
   (paper trading effectif **comme** PILOT) → race conditions
   garanties.

2. **IDEA-027 (P3)** — OperatingMode Literal alignment cross-modules.
   `PersistenceStore.PR1` + `DashboardConfig.DA-Q7` + `BrokerClient.GF-2`
   non strictement alignés. Risque de dérive avant PILOT.

L'objectif Phase 6+ est de fermer ces 2 dettes proprement avant
toute mise en production paper trading effective.

---

## 2. Modules Phase 6+

| # | Module | Rôle | Priorité | Effort |
|---|---|---|---|---|
| **27** | Refactor `state/persistence.py` thread-safety (IDEA-028) | Connection-per-thread via `threading.local` OU alternative arbitrée Round 2. Tests multi-thread dédiés. Levée workaround DEC-024 `close + lazy reopen` dans `dashboard/app.py` lifespan. | **P0 BLOCKER** | M-L (10-15h) |
| **28** | Type alias `OperatingMode` central + propagation (IDEA-027) | Création `state/types.py` ou `utils/operating_mode.py` avec `OperatingMode: TypeAlias = Literal["PAPER_TRADING", "BACKTEST", "PILOT", "AUTONOMOUS"]`. Migration call-sites Persistence + Dashboard + Broker. | P2 propre | S (3-5h) |
| (29 optionnel) | Validation univers mid-cap growth (IDEA-025) | Élargissement universe.py SP500 mega-caps → SP500 + Nasdaq100 + mid-cap growth filtré. Re-backtest 5 ans. **Hors scope Phase 6+ immédiate** — à arbitrer post-paper-trading observations. | P2 reporté | M-L 8-12h |

**Total Phase 6+ pré-PILOT (modules 27+28)** : ~13-20h sur 2-4 semaines à ~1h/jour.

---

## 3. Ordre de livraison

```
27 (thread-safety)      ← P0 blocker, en premier
   ↓
28 (OperatingMode)      ← propre + court, second
   ↓
Phase 6+ close + tag v1.3.0-phase-6-thread-safe-aligned
   ↓
🚀 GO paper trading effectif (août-septembre 2026)
   ↓
(observations + IDEA-025 si validation chartiste insuffisante)
   ↓
Phase 7 PILOT-ready (séparée, post-paper-trading)
```

**Justification ordre** :
- Module 27 en premier car blocker PILOT et fragilise paper trading
  effectif (dashboard + pipeline parallèles).
- Module 28 après 27 car alignement OperatingMode peut surface
  des incohérences révélées par les tests multi-thread du 27.
- Module 29 (univers) reporté post-observations paper trading —
  pas urgent avant.

Discipline : **1 brief Round 1 / 1 pre-code review Round 2 / 1
implémentation Round 3 / 1 DEC-XXX acceptance** par module — pattern
Phase 3b/4/4bis/5 reproduit (45 cycles cumulés).

**Modules orchestrateurs** (audit follow-up obligatoire pattern
Trilogy Bucket A) :
- Module 27 thread-safety est un **refactor structurant** (low-level
  concurrency). Audit follow-up **OBLIGATOIRE** post-Round 3 pour
  scanner les race conditions résiduelles (4 axes : transaction
  scope, close() semantics, multi-reader+writer, FastAPI lifespan
  interaction).
- Module 28 type alias = pur typing refactor, audit follow-up **PAS
  obligatoire**.

---

## 4. Questions stratégiques ouvertes (à arbitrer par Jean-Yves au fil des briefs)

| ID | Question | Brief où arbitrer |
|---|---|---|
| **PH6-Q1** | Approche thread-safety : connection-per-thread (`threading.local`) OU pool OU queue OU `check_same_thread=False + Lock` ? | Module 27 |
| **PH6-Q2** | Tests multi-thread : `pytest-xdist` workers OU `threading.Thread` explicite OU `concurrent.futures.ThreadPoolExecutor` ? | Module 27 |
| **PH6-Q3** | Retirer workaround DEC-024 lifespan `close + lazy reopen` post-refactor (= modif `dashboard/app.py` verrouillé) ? | Module 27 |
| **PH6-Q4** | Lock contention writes — accepter latence (1 writer SQLite) OU optimiser (WAL `synchronous=NORMAL` ?) ? | Module 27 |
| **PH6-Q5** | OperatingMode `TypeAlias` localisation : `state/types.py` OU `utils/operating_mode.py` OU `__init__.py` racine ? | Module 28 |
| **PH6-Q6** | OperatingMode strict superset : 4 valeurs partout (`PAPER_TRADING` / `BACKTEST` / `PILOT` / `AUTONOMOUS`) ou supersets distincts conservés (Persistence accepte 4, Dashboard 2, Broker 1) ? | Module 28 |
| **PH6-Q7** | Tag candidat Phase 6+ close : `v1.3.0-phase-6-thread-safe-aligned` OU `v1.2.1-phase-6-patch` (semver patch) ? | Post-DEC-028 |
| **PH6-Q8** | Module 20 reporting/daily_summary reporté Phase 7 OU intégré Phase 6+ ? | Optionnel Phase 6+ |

---

## 5. Conventions Phase 6+ (héritées Phase 3b/4/4bis/5 + spécifiques)

**Héritées (45 cycles cumulés validés)** :
- Engagements #1 symbolique, #2 anti-monotonicité, #3 types exhaustifs,
  #4-bis bidirectionnel grep authoritative, #6 coverage report par
  fichier au handoff.
- GF-1 → GF-8 actifs (push humain only, etc.).
- `--cov=src --cov-branch`, `pytest --collect-only -q`, ` * ` ASCII,
  import order I001, ruff clean.
- Pattern « pure compute + I/O = 100 % » (15 confirmations Phase 5).
- Pattern « orchestrateur = ≥90 % + audit follow-up » (runner Phase 3b
  + pipeline Phase 4).
- Pattern « wire production = plateau Bucket D justifié » (DEC-021).
- Pattern « Mini-directives GO Round 3 inline vs lock v1.1 » (3
  confirmations Phase 5).
- Pattern « workaround inline + Phase N+1 documentation » (2
  confirmations Phase 5 — `_INITIAL_CAPITAL_EUR` + L2 `last_update_at`).

**Spécifiques Phase 6+** :
- **Refactor structurant** : levée explicite de verrouillage modules
  antérieurs (DEC-017 + DEC-024) acceptée pour Phase 6+ via lock v2.0
  spécifié au brief. Pattern Phase 4 N+10 + Phase 5 DEC-025 lock v1.1
  Path A reproduit (lock v2.0 cette fois).
- **Tests multi-thread** : nouveau pattern Phase 6+. Pas de précédent
  Phase 3b/4/4bis/5 (tous tests single-thread). À documenter dans
  brief 27.
- **0 régression** sur les 1211 tests Phase 5 — cible absolue.
- **Coverage cible** : ≥ 95 % module 27 refactoré (≥ 100 % maintenu
  module 18 lock v1.1 + nouveau code thread-safety bien testé).
- **Audit follow-up module 27** : pattern Trilogy Bucket A
  obligatoire (low-level concurrency = bug latent risk élevé).

---

## 6. Path critique Phase 6+

```
Module 27 brief Round 1 (Strategist, 2026-05-13)   ← cette session
  ↓
Module 27 Round 2 pre-code review (Trader)
  ↓
Lock v2.0 si arbitrage PH6-Q1..Q4 nécessaire (Strategist)
  ↓
Module 27 Round 3 implémentation + tests multi-thread (Trader)
  ↓
Module 27 audit follow-up sweep 4 axes (Trader, mandate Strategist)
  ↓
DEC-028 acceptance module 27 (Strategist)
  ↓
Module 28 brief Round 1
  ↓
Module 28 Round 2 → Round 3 → DEC-029 acceptance
  ↓
Mini-handoff Phase 6+ close
  ↓
Jean-Yves push + tag v1.3.0-phase-6-thread-safe-aligned (GF-1)
  ↓
🎉 PHASE 6+ CLOSE
  ↓
GO paper trading effectif 6-8 sem (août-septembre 2026)
```

---

## 7. Reporting / dependencies

Module 27 dépendances code :
- `state/persistence.py` (DEC-017 + lock v1.1 Path A DEC-025) — refactor cible.
- `dashboard/app.py` (DEC-024) — workaround `close + lazy reopen` à retirer (modif DEC-024 acceptée lock v2.0 Phase 6+).
- `sqlite3` stdlib (`threading.local`, `threading.Lock` selon arbitrage PH6-Q1).
- Tests : `pytest`, `concurrent.futures.ThreadPoolExecutor` ou `threading.Thread`.

Module 28 dépendances code :
- Tous modules consommant `OperatingMode` Literal :
  - `state/persistence.py` (PR1)
  - `dashboard/app.py` (DA-Q7, DashboardConfig)
  - `broker/ib_paper.py` (GF-2)
  - `safety/kill_switches.py` (mode-aware severity)
  - `dashboard/main.py` (DM-Q5 env var fallback)

---

## 8. Note méta

Phase 6+ est volontairement **courte et focalisée** (2 modules, ~15-20h).
Pas de scope creep. L'objectif est de débloquer paper trading effective
sans intégrer de nouvelles features.

Le mode **PILOT** reste **verrouillé interdit** jusqu'à Phase 7
(post-paper-trading observations). Phase 6+ rend l'infrastructure
PILOT-compatible sans l'activer.

Convention durable Phase 5 « workaround inline + Phase N+1 » est
maintenant **résolue** par Phase 6+ pour IDEA-028. `_INITIAL_CAPITAL_EUR`
constante module-level (DEC-026) reste en l'état — sera promote
configurable Phase 7+ si Jean-Yves le souhaite (PH7+ scope).

---

*Plan Phase 6+ rédigé par Claude Strategist le 2026-05-13 post-Phase 5
close. **2 modules core (27 thread-safety + 28 OperatingMode
alignment)** + 1 optionnel reporté (29 univers mid-cap). Tag candidat
post-Phase 6+ : `v1.3.0-phase-6-thread-safe-aligned`. Bot devient
PILOT-compatible (mais PILOT non activé — Phase 7 scope). 45 cycles
bidirectionnels #4-bis cumulés à préserver Phase 6+.*
