# Audit coverage — `src/trader_bot/backtest/runner.py`

> **Brief Strategist → Trader, session Phase 3b N+5 (audit follow-up post-DEC-007), 10 mai 2026.**
> Module : orchestrateur backtest 5 ans (livré Round 3 N+4 sub-cible).
> Coverage de référence (post-Round 3 livraison) : **57.8 %** (statement + branch).
> Cible : **≥ 90 %** OU plateau résiduel intégralement classé Bucket D justifié.

---

## 1. Contexte

Audit follow-up post-DEC-007 (acceptance différée Round 3 N+4). Module
`backtest/runner.py` livré comme orchestrateur 5 ans (modules 1-10 +
clock + data_feeder), mais coverage cible 90 % non atteinte (57.8 %)
parce que les chemins **downstream-of-filter-pass** (trade execution
OPEN, state machine transitions P0→P4 dans DAILY CLOSE,
corporate_actions split/exit, trailing weekly P4) nécessitent un
fixture synthétique full-pass calibré sur ~30 paramètres OHLCV
simultanément — effort hors scope single-session Round 3.

DEC-007 a verrouillé la décision : audit ciblé N+5 (pattern N+3 audit
DEC-001..DEC-006) plutôt que Round 4 full-pass fixtures. Ce brief en
est la matérialisation.

Spécificités vs audits N+3 :

- **Module orchestrateur** (vs pure compute / I/O frontière). Branches
  défensives **rares** — la plupart des branches non-couvertes sont
  des **chemins réalisables** (Bucket B/C) qui demandent juste les
  bons fixtures.
- **880 lignes** — le plus gros des modules audités session N+3 +
  runner (filters était 679, trade_log 572, pivot 419 ; runner 880).
- **Tests existants** : 3 fichiers, 31 tests :
  - `tests/backtest/test_runner.py` (851 lignes, 29 tests)
  - `tests/backtest/test_runner_integration.py` (139 lignes, 1 test)
  - `tests/backtest/test_determinism.py` (91 lignes, 1 test)
- **Mapping DB1-DB11** : 11 cas extrêmes du design doc déjà partiellement
  couverts. L'audit doit identifier ceux non-couverts ou couverts
  partiellement.

Méthodologie identique aux 6 audits N+3 (6 étapes / 4 buckets).
**Bucket A = STOP escalation immédiate**.

---

## 2. Pre-flight 4 checks

À faire en début de session Trader, avant toute commande pytest :

1. `git branch --show-current` → attendu `main`
2. `git status --short` → attendu working tree clean (sauf untracked
   `docs/probes/migration_github_push.md` toléré)
3. `git rev-parse HEAD` → attendu `<DEC-007 commit hash>` ou plus
   récent si Strategist a déjà committé ce brief.
4. Présence du fichier source : `src/trader_bot/backtest/runner.py`
   (~880 lignes attendues). Tests :
   `tests/backtest/test_runner.py` (~29 tests),
   `test_runner_integration.py` (1 test),
   `test_determinism.py` (1 test). Confirmer count via
   `pytest --collect-only -q tests/backtest/::` (DEC-002).

Si déviation sur un check : **STOP escalation** (ne pas continuer).

---

## 3. Pré-requis tooling

`pytest-cov` opérationnel sur stack courante (Python 3.12.3 / Windows
11 / `pytest-cov` 7.1.0 / `coverage` 7.13.5 / `numpy` 2.4.4) depuis
clôture **IDEA-020**.

> ⚠️ **DEC-001 / DEC-003 / DEC-004 / DEC-005 / DEC-006 / DEC-007
> acquittés** :
> - `--cov=src` exclusif (pas `--cov=src/trader_bot/backtest/runner`).
> - ` * ` ASCII (pas `×` U+00D7).
> - Import order stdlib → third-party → local (I001).
> - Pattern « modules orchestrateurs = audit follow-up vs Round 4 full-pass ».

> ⚠️ **DEC-002 acquitté** : count via `pytest --collect-only -q`,
> brief §11 sans présomption de couverture.

Commandes attendues :

```bash
pytest --cov=src --cov-branch --cov-report=term-missing \
       tests/backtest/

# Optionnel HTML
pytest --cov=src --cov-branch \
       --cov-report=html:.coverage_html_runner \
       tests/backtest/
```

Filtrer la sortie sur la ligne `src\trader_bot\backtest\runner.py`.
`.coverage` et `.coverage_html_runner/` sont gitignored.

Si régression IDEA-020 / hang / `ImportError` : **STOP escalation**.

---

## 4. Méthodologie en 6 étapes

Identique aux 6 audits N+3.

### Étape 4.1 — Mesure baseline

Exécuter §3, consigner dans **§5** : statement %, branch %, total
stmt/branch couverts vs total, sortie brute filtrée sur `runner.py`.

**Note baseline** : 57.8 % combiné est déjà documenté dans le rapport
Round 3 Trader (commit `b556646`). Cette baseline est **post-Round 3
livraison**, pas un baseline pré-tests comme dans les audits N+3.

### Étape 4.2 — Cartographie des branches manquantes

Régions du module :

- **API publique** : `run_backtest(config) → BacktestResult`.
- **Boucle principale** : event-driven jour par jour (OPEN → DAILY
  CLOSE → WEEKLY CLOSE si vendredi → end-of-backtest cleanup).
- **Helpers privés** (à découvrir lors de la lecture du source) :
  probable `_evaluate_open(...)`, `_evaluate_daily_close(...)`,
  `_evaluate_weekly_close(...)`, `_setup(...)`, `_finalize(...)`,
  `_make_cancelled(...)`, etc.

Consigner dans **§6** :

| Ligne(s) | Fonction | Sous-zone | Description courte de la branche |

### Étape 4.3 — Classification par bucket

Mêmes définitions que briefs N+3.

⚠️ **Spécificité runner.py** :
- **Module orchestrateur** : la plupart des branches non-couvertes
  seront **Bucket B/C** (chemins réalisables avec fixtures
  synthétiques ciblés).
- **Bucket D probable** sur les guards défensifs caller-validated
  par les modules 1-10 (e.g. ExitEngine return shapes, OrderEngine
  result shapes, PortfolioEngine SelectionResult shapes).
- **Bucket A potentiel** sur les chemins downstream qui, si
  inatteignables contractuellement, signaleraient un bug logique
  dans l'orchestration (e.g. impossible de recevoir CLOSED du
  state_machine au DAILY CLOSE alors que l'open_trades non vide).

⚠️ **Cohérence brief↔code (DEC-002)** : §11 ci-dessous décrit les
zones structurelles **sans attribuer de couverture présumée**.
Trader vérifie sur la sortie coverage brute Étape 4.1.

Consigner dans **§7** :

| Ligne(s) | Bucket | Justification | Action prévue |

### Étape 4.4 — Plan d'action Bucket B + C

Lister dans **§8**. Engagement #1 : **symbolique** uniquement.

⚠️ **Construction de fixtures full-pass** : pour exercer les chemins
downstream-of-filter-pass, fixtures probable :
- DataFeeder synthétique avec OHLCV calibrés pour passer filtres
  A/B/C/D (e.g. SMA20w croissante > SMA50w, BB compressée, pivot
  detected, breakout candle volume spike, etc.).
- Univers minimal 1-3 tickers calibrés.
- Calendrier minimal 2 ans (1 warm-up + 1 effectif).
- Seed déterministe.

⚠️ **Réutilisation tests existants** : avant d'ajouter des fixtures
nouveaux, vérifier que `test_runner_integration.py` n'inclut pas
déjà un fixture base utilisable.

### Étape 4.5 — Implémentation tests Bucket B + C

Sous **réserve d'accord Jean-Yves** sur §8, écrire dans
`tests/backtest/test_runner.py` (étendre, ne pas créer un nouveau
fichier). Conventions :
- Nom : `test_<scénario_symbolique>` à l'intérieur d'une classe
  existante OU nouvelle classe `Test<Concept>AuditN5`.
- **Aucune modification de `src/trader_bot/backtest/runner.py`**
  ni de `src/trader_bot/backtest/types.py` (interdit §13).
- Mock module 1-10 si nécessaire via `monkeypatch.setattr(...)`.
  Convention : préférer fixtures réels (DataFeeder synthétique)
  aux mocks à grain fin.

### Étape 4.6 — Validation finale

Re-run §3 sur `tests/backtest/`. Consigner dans **§10** : coverage
final stmt+branch sur `runner.py`, suite passed/failed/total (suite
cumulée 613 → 613+N), 0 régression sur les autres modules, cible
90 % atteinte ?, plateau Bucket D = ?, engagement #6 acquitté.

---

## 5. Mesure baseline (à remplir Étape 4.1)

```
<sortie pytest --cov à coller>
```

Synthèse :
- Statement coverage : __ %
- Branch coverage : __ %
- Stmt couverts : __ / __
- Branch couverts : __ / __

Acquittements pre-code review #4-bis :
- Source `runner.py` = __ lignes (attendu ~880)
- Source `types.py` = __ lignes (attendu 173, **non audité ici**, 100 % déjà)
- Tests `tests/backtest/` = __ tests collectés via
  `pytest --collect-only -q` (attendu ~31)
- HEAD pré-audit : `<hash>`

### Écart brief↔code signalé (engagement #4-bis, si applicable)

> Section à remplir si écart procédural ou divergence de forme.

---

## 6. Cartographie branches manquantes (à remplir Étape 4.2)

| Ligne(s) | Fonction | Sous-zone | Description courte |
|---|---|---|---|
| | | | |

---

## 7. Classification par bucket (à remplir Étape 4.3)

| Ligne(s) | Bucket | Justification | Action prévue |
|---|---|---|---|
| | | | |

Récap :
- Bucket A : __ entrées (**STOP escalation si ≥ 1**)
- Bucket B : __ entrées
- Bucket C : __ entrées
- Bucket D : __ entrées

### Justification §7-D (plateau résiduel défensif, si Bucket D > 0)

| Ligne | Invariant amont qui rend la branche inatteignable en pipeline |
|---|---|
| | |

---

## 8. Plan d'action Bucket B + C (à remplir Étape 4.4)

> Engagement #1 — descriptions **symboliques** uniquement.

| ID test (proposé) | Classe / fonction | Branche ciblée | Fixture symbolique | Assertion |
|---|---|---|---|---|
| | | | | |

---

## 9. Signaux Bucket A — STOP escalation (si applicable)

| Ligne(s) | Fonction | Symptôme | Hypothèse de bug |
|---|---|---|---|
| | | | |

---

## 10. Validation finale (à remplir Étape 4.6)

```
<sortie pytest --cov re-run à coller>
```

- Statement coverage final `runner.py` : __ %
- Branch coverage final `runner.py` : __ %
- Suite : __ passed / __ failed / __ total
- Cible 90 % atteinte : OUI / NON
- Plateau résiduel justifié Bucket D : __ entrées
- Engagement #6 acquitté : OUI / NON

---

## 11. Zones structurellement candidates (orientation, non normatif)

> ⚠️ **Cohérence #4-bis (DEC-002)** : zones structurelles **sans
> attribution de couverture présumée**.

### 11.1 Boucle principale `run_backtest`

- **Setup phase** : universe load, DataFeeder/Clock instanciation,
  warm-up calculation. Couvert vraisemblablement par tests existants
  unitaires.
- **OPEN exécution PendingOrders** :
  - bar missing → CANCELLED record. Bucket B (testable mock).
  - rejection → CANCELLED + reason. Bucket B.
  - successful execute → ajout open_trades + emit ORDER_EXECUTED.
    Bucket B (chemin happy-path downstream).
- **DAILY CLOSE evaluation positions** :
  - corporate_actions split apply. Bucket B.
  - corporate_actions exit forced (earnings paranoid / delisting).
    Bucket B.
  - state_machine update_position_daily → CLOSED. Bucket B
    (transitions P0→P1, P1→P2, P2→P3, P3→P4, *_to_CLOSED).
- **WEEKLY CLOSE (vendredi)** :
  - trailing weekly update positions ouvertes en P4. Bucket B.
  - génération signaux : filtres pass + score + levels. Bucket B
    (probable couvert partiellement).
  - portfolio_engine 3-call sequence. Bucket B.
  - FX rate fetch + None handling (Q4 FAIL-CLOSED). Bucket B/C.
- **End-of-backtest cleanup** : positions ouvertes → records
  END_OF_BACKTEST. Bucket B (testable via fixture qui termine en
  open).

### 11.2 Helpers privés (à découvrir)

Probable décomposition runner :
- `_setup(config) → tuple[DataFeeder, Clock, ...]` — Bucket B/C.
- `_compute_warmup_end(config) → date` — Bucket C.
- `_evaluate_open(...)` — Bucket B.
- `_evaluate_daily_close(...)` — Bucket B (downstream-heavy).
- `_evaluate_weekly_close(...)` — Bucket B (downstream-heavy).
- `_finalize_open_trades(...)` — Bucket B (END_OF_BACKTEST).
- `_make_cancelled(...)` — Bucket B/C.
- `_build_signal_for_ticker(...)` — Bucket B.

### 11.3 Cas extrêmes DB1-DB11 mapping

Vérifier dans le rapport Round 3 lequel des DB1-DB11 a été couvert
intégralement, partiellement, ou pas du tout. Probable :

| DB | Statut probable | Action audit |
|---|---|---|
| DB1 | partiel (warm-up + first friday) | étendre Bucket B |
| DB2 | non couvert (IPO 2022) | Bucket B fixture IPO |
| DB3 | non couvert (delisted) | Bucket B fixture delisting 5j |
| DB4 | partiel (lundi férié) | Bucket B Calendar mock |
| DB5 | non couvert (vendredi férié) | Bucket B Calendar mock |
| DB6 | non couvert (holiday-only week) | Bucket B Calendar mock |
| DB7 | covered probably (warm-up no signal) | déjà OK |
| DB8 | partiel (snapshot frozen) | Bucket B/C |
| DB9 | partiel (missing bar warning) | Bucket B/C |
| DB10 | partiel (end-of-backtest) | Bucket B fixture |
| DB11 | covered probably (test_determinism) | déjà OK |

### 11.4 Logging et observability

Le runner émet des logs `loguru.logger` (DEC-006 utils/logging
audit) à plusieurs endroits — MISSING_BAR_HOLD, EXIT_DELISTING
warning, FX None warning, etc. Branches log vraisemblablement
non-couvertes Bucket B (mock loguru via monkeypatch comme dans
audit pivot N+3 DEC-003).

### 11.5 Points d'attention #4-bis

- **Lecture source intégrale** : `runner.py` 880 lignes — la lecture
  ligne par ligne est conséquente. Prévoir 30-45 min en Étape 4.2.
- **Construction fixtures synthétiques full-pass** : exigence
  technique réelle. Prévoir 1-2h pour 5-10 fixtures calibrés
  (filtres A/B/C/D pass + scores + breakouts).
- **Effort total audit estimé** : 3-4h (vs 1-2h pour les audits
  N+3 plus simples). Module orchestrateur, complexité supérieure.
- ⚠️ Cette section est purement exploratoire.

---

## 12. Livrable attendu de l'agent Trader

À l'issue de l'audit, dans cet ordre :

1. Ce fichier `docs/audits/audit_runner.md` complété sections §5
   à §10 (et §9 si Bucket A).
2. Si Étape 4.5 effectuée : commit séparé sur
   `tests/backtest/test_runner.py` (et nouveaux fixtures synthétiques
   in-memory si pertinents) avec message
   `test(runner): cover bucket B+C branches — audit N+5`.
   Ne pas modifier `src/trader_bot/backtest/runner.py` ni
   `src/trader_bot/backtest/types.py` (interdit §13).
3. Append message court dans `bridge/inbox-strategist.md` pointant
   vers le rapport, indiquant verdict : `ACCEPTANCE READY` /
   `WORK REQUIRED` / `BLOQUÉ`.
4. Hash du commit produit reporté.
5. État working tree final propre.

---

## 13. Interdits stricts

- ❌ Modifier `src/trader_bot/backtest/runner.py` (signal Bucket A
  → STOP escalation).
- ❌ Modifier `src/trader_bot/backtest/types.py` (déjà 100 % coverage,
  hors scope).
- ❌ Modifier `src/trader_bot/backtest/{clock,data_feeder}.py` (livrés
  module 10, hors scope).
- ❌ Modifier `src/trader_bot/strategy/*.py` ni `data/*.py` ni
  `utils/logging.py` (audits N+3 DEC-001..006 verrouillent).
- ❌ Modifier `configs/*.yaml`.
- ❌ Inventer cas-test ne reposant pas sur fixtures synthétiques
  in-memory (engagement #1).
- ❌ Reclasser un Bucket A en Bucket B/C/D pour "débloquer".
- ❌ Skip / xfail / pragma `no cover` sans justification §7.
- ❌ Utiliser la commande coverage `--cov=src/trader_bot/...` ou
  dottée (DEC-001).
- ❌ Utiliser `×` U+00D7 (DEC-003).
- ❌ I001 import order — respecter stdlib → third-party → local
  (DEC-004).
- ❌ `git push` sans validation Jean-Yves (charte autonomie §4.3).
- ❌ Toute opération destructive Git (GF-1).

---

## 14. Engagements applicables

- **#1** Briefs symboliques — pas d'invention de fixtures hors
  conventions.
- **#2** Anti-monotonicité — branches downstream de filter pass
  doivent exercer chacune des 5 transitions state machine
  P0→P1, P1→P2, P2→P3, P3→P4, *_to_CLOSED.
- **#3** Types exhaustifs — `BacktestConfig`, `BacktestResult`,
  `BacktestMetadata`, `Trade` typés strictement (cf. DEC-007 lock
  v1.1).
- **#4** Cohérence interne du brief — relue.
- **#4-bis** Cohérence brief↔code — tout écart signalé en début de
  rapport. **Application DEC-002** : ce brief n'attribue pas de
  couverture présumée.
- **#6** Coverage report par fichier au handoff — ce rapport remplit
  l'engagement #6 pour `backtest/runner.py`.

---

## 15. Format du verdict final (template)

```
=== Audit backtest/runner.py — verdict session N+5 ===
Coverage initial : 57.8 % (post-Round 3 livraison)
Coverage final   : __ %
Buckets : A=__ B=__ C=__ D=__
Tests ajoutés    : __
Cible 90 %       : ATTEINTE / NON-ATTEINTE
Plateau résiduel : __ % (Bucket D justifié)
Engagement #6    : OK
Suite            : __ passed / __ failed / __ total / __ régression
Lint             : ruff All checks passed / ECHEC
Verdict          : ACCEPTANCE READY / WORK REQUIRED / BLOQUÉ
```

---

*Brief audit `backtest/runner.py` rédigé par Claude Strategist en
follow-up DEC-007, session N+5, 10 mai 2026. Premier audit module
orchestrateur (vs audits N+3 sur modules pure compute / I/O frontière
/ caller-validated). Discipline non-overlap maintenue.*
