# Audit coverage — `src/trader_bot/utils/logging.py`

> **Brief Strategist → Trader, session Phase 3b N+3, 10 mai 2026.**
> Module priorité 4 : configuration loguru centralisée — fonction
> `configure_logging` + export `logger`. **6e et dernier audit** de la
> session N+3.
> Coverage de référence (probe IDEA-020, 4 mai 2026) : **46.7 %** (statement + branch).
> Cible : **≥ 90 %** OU plateau résiduel intégralement classé Bucket D justifié.

---

## 1. Contexte

Sixième et **dernier** audit coverage de la session N+3. Module
spécifique :

- Le **plus petit** des 6 modules audités : **46 lignes** seulement.
- Le **plus mal couvert** au baseline : **46.7 %** (vs >= 84.3 % pour
  les 5 autres). Gap énorme à combler : ~25 pp à gagner pour
  atteindre la cible.
- **Pas de fichier de tests dédié** identifié : `tests/utils/`
  n'existe pas, et `tests/conftest.py` consomme `logger` mais ne
  teste pas `configure_logging`. **Le Trader devra probablement
  créer `tests/utils/test_logging.py` from scratch**.
- Découverte tardive : ce module n'était PAS dans la liste initiale
  des 5 modules sub-90 % de la probe IDEA-020 (filters, trade_log,
  pivot, providers, score). Il a été identifié à l'**Étape 5 de la
  session N+2** comme effet secondaire et ajouté au scope N+3
  (cf. `bridge/context/project_state.md` ligne 28).

Spécificités du module :

- **1 fonction publique** unique : `configure_logging(level=None)`.
- **Idempotency check** : variable globale `_CONFIGURED` empêche
  double-configuration.
- **Sources de level** : argument explicite > `os.getenv("LOG_LEVEL")`
  > default `"INFO"`. Cascade testable.
- **Side effects loguru** : `logger.remove()` + `logger.add(sys.stderr, …)`
  avec format coloré multi-tag, `backtrace=False`, `diagnose=False`.
- **Export** : `__all__ = ["configure_logging", "logger"]`.

Méthodologie identique aux 5 audits précédents (6 étapes / 4 buckets).
**Bucket A = STOP escalation immédiate**.

⚠️ **Spécificité audit #6** : la création d'un fichier test from
scratch est **autorisée** (pas seulement une extension). Le Trader
peut créer `tests/utils/test_logging.py` + `tests/utils/__init__.py`
si la structure le requiert. Cette dérogation est **explicite** —
pour tous les autres audits, on n'ajoutait que des tests dans des
fichiers existants.

---

## 2. Pre-flight 4 checks

À faire en début de session Trader, avant toute commande pytest :

1. `git branch --show-current` → attendu `main`
2. `git status --short` → attendu working tree clean (sauf untracked
   `docs/probes/migration_github_push.md` toléré)
3. `git rev-parse HEAD` → attendu `<DEC-005 commit hash>` ou plus
   récent si Strategist a déjà committé ce brief.
4. Présence du fichier source : `src/trader_bot/utils/logging.py`
   (46 lignes attendues). **Pas** de fichier
   `tests/utils/test_logging.py` à ce stade (à créer Étape 4.5).

Si déviation sur un check : **STOP escalation** (ne pas continuer).

---

## 3. Pré-requis tooling

`pytest-cov` opérationnel sur stack courante (Python 3.12.3 / Windows
11 / `pytest-cov` 7.1.0 / `coverage` 7.13.5 / `numpy` 2.4.4) depuis
clôture **IDEA-020**.

> ⚠️ **DEC-001 / DEC-003 / DEC-004 acquittés** :
> - `--cov=src` exclusif (pas `--cov=src/trader_bot/utils/logging`).
> - ` * ` ASCII (pas `×` U+00D7) dans docstrings/commentaires.
> - Import order stdlib → third-party → local (I001).

> ⚠️ **DEC-002 acquitté** : count via `pytest --collect-only -q`.

Commande baseline (avant création test file) :

```bash
pytest --cov=src --cov-branch --cov-report=term-missing tests/
# Filtrer la sortie sur la ligne `src\trader_bot\utils\logging.py`.
```

Commande post-audit (après création `tests/utils/test_logging.py`) :

```bash
pytest --cov=src --cov-branch --cov-report=term-missing \
       tests/utils/test_logging.py
# OU full suite pour vérifier 0 régression :
pytest --cov=src --cov-branch --cov-report=term-missing tests/
```

`.coverage` et `.coverage_html_logging/` sont gitignored — ne PAS
committer.

Si régression IDEA-020 / hang / `ImportError` : **STOP escalation**.

---

## 4. Méthodologie en 6 étapes

Identique aux audits précédents.

### Étape 4.1 — Mesure baseline

Exécuter §3, consigner dans **§5** : statement %, branch %, total
stmt/branch couverts vs total, sortie brute filtrée sur `logging.py`.

**Note importante baseline** : la couverture actuelle (46.7 %) provient
**uniquement** de l'import indirect via `tests/conftest.py` (qui
consomme `logger`) et des modules production qui le ré-importent. La
fonction `configure_logging` n'est jamais explicitement appelée par
les tests existants.

### Étape 4.2 — Cartographie des branches manquantes

Régions du module :

- API publique : `configure_logging(level=None)`.
- État module-level : `_CONFIGURED`, `logger` (re-export loguru).

Consigner dans **§6** :

| Ligne(s) | Fonction | Sous-zone | Description courte de la branche |

### Étape 4.3 — Classification par bucket

Mêmes définitions que briefs précédents.

⚠️ **Spécificité `utils/logging.py`** :
- **Module ultra-pur** (46 lignes, 1 fonction, 1 état booléen). Le
  pattern « pure compute = pas de Bucket D » constaté sur `score.py`
  (DEC-005) **devrait s'appliquer ici aussi**.
- Toutes les branches de `configure_logging` sont **trivialement
  testables** :
  - Idempotency `if _CONFIGURED: return` (l. 26-27) : 2 sous-cas
    (premier appel / appel suivant).
  - Cascade level : `level argument` / `os.getenv("LOG_LEVEL")` /
    default `"INFO"` (l. 29) : 3 sous-cas mutuellement exclusifs.
  - `logger.remove()` + `logger.add(...)` : pas de branche, mais
    side effects observables via mock loguru ou inspection
    `logger._core.handlers` (loguru API).
- **Risque Bucket A potentiel** : si l'audit révèle un `assert` ou
  un guard dans le code module-level de configuration qui serait
  inatteignable par construction → STOP escalation.

⚠️ **Réinitialisation `_CONFIGURED`** : la variable globale rend les
tests sensibles à l'ordre d'exécution. **Solution** : pour chaque
test qui appelle `configure_logging`, monkeypatch le module pour
remettre `_CONFIGURED = False` avant l'appel, OU utiliser une
fixture pytest qui restaure l'état :

```python
@pytest.fixture
def reset_logging_state(monkeypatch):
    """Force re-configuration on each test that touches configure_logging."""
    import trader_bot.utils.logging as log_mod
    monkeypatch.setattr(log_mod, "_CONFIGURED", False)
    yield
    # Optional: re-configure with default after the test.
```

⚠️ **Cohérence brief↔code (DEC-002)** : §11 ci-dessous décrit les
zones structurelles **sans attribuer de couverture présumée**.
Trader vérifie sur la sortie coverage brute Étape 4.1.

Consigner dans **§7** :

| Ligne(s) | Bucket | Justification | Action prévue |

### Étape 4.4 — Plan d'action Bucket B + C

Lister dans **§8** les tests à ajouter. Engagement #1 :
**symbolique** uniquement.

Convention : créer `tests/utils/test_logging.py` avec une classe
`TestConfigureLogging` (par convention vs flat `def test_*`) ou
fonctions top-level — au choix Trader, justifier §8.

Si `tests/utils/__init__.py` n'existe pas, le créer vide (convention
package pytest discovery).

### Étape 4.5 — Implémentation tests Bucket B + C

Sous **réserve d'accord Jean-Yves** sur §8, créer
`tests/utils/test_logging.py`. Conventions :
- Nom : `test_<scénario_symbolique>` (avec / sans classe).
- Fixture `reset_logging_state` recommandée pour isoler les tests.
- **Aucune modification de `src/trader_bot/utils/logging.py`**
  (interdit §13).
- Mock loguru side effects via `monkeypatch.setattr(log_mod.logger,
  "add", mock_add)` si besoin de vérifier les arguments passés à
  `logger.add(...)`.
- Mock env via `monkeypatch.setenv("LOG_LEVEL", "DEBUG")` pour
  tester la cascade.

### Étape 4.6 — Validation finale

Re-run §3 (full suite). Consigner dans **§10** :
- Coverage final stmt+branch sur `utils/logging.py`.
- Suite passed/failed/total (suite cumulée 577 → 577+N).
- 0 régression sur les autres modules.
- Cible 90 % atteinte ?
- Plateau Bucket D = ?

---

## 5. Mesure baseline (Étape 4.1)

### 5.0 Acquittements pre-code review #4-bis

- Source `logging.py` = **46 lignes** ✅ (conforme brief §2).
- Tests `tests/utils/test_logging.py` = **N/A** (création autorisée par dérogation §1, l. 45-50 du brief).
- Structure existante : `tests/utils/` n'existe pas ; `tests/__init__.py`, `tests/backtest/__init__.py`, `tests/data/__init__.py`, `tests/strategy/__init__.py` présents ⇒ convention package pytest discovery.
- HEAD pré-audit : `0dd78f3` (commit Strategist du brief).
- Tooling : `pytest-cov` 7.1.0 + `coverage` 7.13.5, conforme.

### 5.1 Écart brief↔code signalé

Aucun écart matériel. Brief §1 anticipe « pas de fichier de tests dédié » ⇒ création de `tests/utils/test_logging.py` + `tests/utils/__init__.py` from scratch en Étape 4.5 (dérogation explicite §13 respectée).

### 5.2 Sortie brute baseline (full suite, filtrée)

```
src\trader_bot\utils\logging.py     13      6      2      0  46.7%   26-43
TOTAL                             2499     56    650     37  97.0%
============================ 577 passed in 14.13s =============================
```

### 5.3 Synthèse baseline

- Statement coverage : **53.8 %** (7 / 13 stmt couverts — uniquement les imports + `_CONFIGURED = False` initial)
- Branch + Stmt combiné : **46.7 %** (≡ probe IDEA-020)
- Stmt manquants : **6 / 13** — toute la fonction `configure_logging` (l. 26-43)
- Branches partielles (BrPart) : **0 / 2** — aucune branche IF rencontrée car la fonction n'est jamais appelée (les tests existants importent `logger` mais n'invoquent pas `configure_logging`)

Lignes manquantes : **26-43** = corps complet de `configure_logging` (idempotency check, cascade level, `logger.remove`, `logger.add`, set `_CONFIGURED=True`).

---

---

## 6. Cartographie branches manquantes (Étape 4.2)

| Ligne(s) | Fonction | Sous-zone | Description courte de la branche |
|---|---|---|---|
| 25 | `configure_logging` | global | `global _CONFIGURED` declaration. |
| 26 | `configure_logging` | idempotency check | `if _CONFIGURED:` IF (les deux branches True/False non testées). |
| 27 | `configure_logging` | idempotency return | True branch body : `return` court-circuit quand `_CONFIGURED=True`. |
| 29 | `configure_logging` | level cascade | `effective = (level or os.getenv("LOG_LEVEL") or "INFO").upper()` — OR-chained 3-way. |
| 30 | `configure_logging` | side effect | `logger.remove()` — supprime tous les handlers loguru existants. |
| 31-42 | `configure_logging` | side effect | `logger.add(sys.stderr, level=effective, format=..., backtrace=False, diagnose=False)` — ajout du sink stderr (1 stmt multiline). |
| 43 | `configure_logging` | state mutation | `_CONFIGURED = True` — set le flag idempotency post-configuration. |

NB : la cascade ligne 29 est un seul stmt avec 3 sous-conditions OR-chained
mais le tracker statement+branch ne décompose pas l'OR au niveau sub-clause —
exercer les 3 chemins est imposé par engagement #2 (anti-monotonicité) au-delà
de la couverture coverage tool.

---

---

## 7. Classification par bucket (Étape 4.3)

| Ligne(s) | Bucket | Justification | Action prévue |
|---|---|---|---|
| 25-43 (corps complet) | **B** | Toute la fonction `configure_logging` est trivialement testable via appel direct + monkeypatch sur `_CONFIGURED` et `logger`. Aucun guard doublement protégé, aucune branche défensive contre invariant amont — le module est purement configuration. Pattern « pure compute = Bucket D = 0 » confirmé sur `score.py` (DEC-005) **s'applique ici aussi**. | Tests Bucket B — voir §8 (B-1 à B-5). |

### Récap

- **Bucket A : 0 entrée** ✅ — aucune branche n'est inatteignable contractuellement avec un signal de bug latent. Lecture du source ne révèle aucune comparaison inversée, aucun fallback contradictoire, aucune divergence docstring↔corps. La cascade `level or os.getenv("LOG_LEVEL") or "INFO"` est documentée explicitement docstring l. 21-22 (« Override log level. If `None`, reads `LOG_LEVEL` env var (default `"INFO"`) »). **PAS de STOP escalation déclenchée**.
- **Bucket B : 5 entrées logiques** (toutes les branches du corps) ⇒ **5 tests** à ajouter §8 :
  - B-1 first call configures
  - B-2 second call short-circuits (idempotency)
  - B-3 explicit level argument wins
  - B-4 env LOG_LEVEL override
  - B-5 default INFO fallback
- **Bucket C : 0 entrée** — aucun guard défensif testable séparément.
- **Bucket D : 0 entrée** — pattern « pure compute = Bucket D = 0 » confirmé. Aucun plateau résiduel défensif anticipé.

### Engagement #2 — couverture explicite des 3 chemins de la cascade OR

Brief §14 #2 demande d'exercer les 3 chemins de la cascade OR-chained
ligne 29 (`level or os.getenv("LOG_LEVEL") or "INFO"`) :

| Chemin | Test | Branche cible |
|---|---|---|
| Explicit argument wins | B-3 | `level="DEBUG"` non-None ⇒ retient l'argument |
| env LOG_LEVEL override | B-4 | `level=None`, env LOG_LEVEL="ERROR" ⇒ retient l'env |
| default INFO | B-5 | `level=None`, env vide ⇒ retient "INFO" |

Les 3 sous-cas mutuellement exclusifs sont exercés indépendamment ⇒ pas de
dégénérescence (un test couvrant les 3 simultanément serait monotone et
ne distinguerait pas les chemins).

### Justification §7-D (plateau résiduel défensif)

**Aucune entrée Bucket D** — `utils/logging.py` est un module de
configuration pure (1 fonction, 1 état booléen, 0 helper privé). Aucune
chaîne d'appels caller stricte, aucune pré-condition raise amont. Tous les
chemins du corps sont réalisables via inputs synthétiques contrôlés
(monkeypatch `_CONFIGURED`, env, `logger.remove`/`logger.add`).

Plateau résiduel théorique combiné = **0 stmt + 0 BrPart manquants** ⇒
**100 %** atteignable post-audit (à confirmer §10).

---

---

## 8. Plan d'action Bucket B + C (Étape 4.4)

> Engagement #1 — descriptions **symboliques** uniquement à ce stade.

### 8.1 Convention et structure

- **Création** `tests/utils/__init__.py` (vide, convention package pytest).
- **Création** `tests/utils/test_logging.py` avec :
  - Une fixture pytest **`reset_logging_state`** (function-scoped) qui force `_CONFIGURED=False` avant chaque test (via `monkeypatch.setattr(log_mod, "_CONFIGURED", False)`).
  - Une classe `TestConfigureLogging` regroupant les 5 tests Bucket B.
  - Mocks `logger.remove` et `logger.add` via `monkeypatch.setattr(log_mod.logger, ...)` pour capturer les kwargs (notamment `level=`).
  - `monkeypatch.delenv("LOG_LEVEL", raising=False)` puis `monkeypatch.setenv(...)` pour contrôler l'env entre tests.

### 8.2 Tests Bucket B

| ID | Test name | Branche ciblée | Fixture symbolique | Assertion |
|---|---|---|---|---|
| B-1 | `TestConfigureLogging.test_first_call_configures_logger_and_sets_flag` | l. 25-43 (premier appel : entre dans le corps + configure + set flag) | `reset_logging_state` ; mock `logger.remove` et `logger.add` ; `monkeypatch.delenv("LOG_LEVEL")` ; appel `configure_logging()`. | `logger.remove` called once ; `logger.add` called once with `level="INFO"` (default) ; `log_mod._CONFIGURED is True`. |
| B-2 | `TestConfigureLogging.test_second_call_short_circuits` | l. 26-27 (idempotency return) | `reset_logging_state` ; appel #1 puis appel #2 ; mock `logger.remove`/`add` pour compter. | Après 2 appels : `logger.remove` called **once** (pas 2× — preuve du court-circuit l. 27). |
| B-3 | `TestConfigureLogging.test_explicit_level_argument_overrides_env` | l. 29 OR-chain first half (level non-None) | `reset_logging_state` ; `monkeypatch.setenv("LOG_LEVEL", "ERROR")` (devrait être ignoré) ; appel `configure_logging(level="DEBUG")`. | `logger.add` called avec `level="DEBUG"` (l'argument wins). |
| B-4 | `TestConfigureLogging.test_env_log_level_used_when_no_argument` | l. 29 OR-chain second half (level=None, env present) | `reset_logging_state` ; `monkeypatch.setenv("LOG_LEVEL", "ERROR")` ; appel `configure_logging()` (level=None default). | `logger.add` called avec `level="ERROR"` (env wins). |
| B-5 | `TestConfigureLogging.test_default_info_when_neither_argument_nor_env` | l. 29 OR-chain third half (default) | `reset_logging_state` ; `monkeypatch.delenv("LOG_LEVEL", raising=False)` ; appel `configure_logging()` (level=None). | `logger.add` called avec `level="INFO"`. |

### 8.3 Engagements vérifiés sur le plan

- **#1 symbolique** : 0 ticker / date / valeur numérique inventés ; les valeurs `"DEBUG"`, `"ERROR"`, `"INFO"` sont des constantes loguru-standard, alignées avec la docstring du module.
- **#2 anti-monotonicité** : les 3 chemins de la cascade OR (l. 29) exercés par tests B-3 / B-4 / B-5 mutuellement exclusifs.
- **#3 types exhaustifs** : `level: str | None` Optional couvert (None default + str non-None).
- **#4-bis cohérence brief↔code** : 0 écart matériel signalé §5.1.

---

---

## 9. Signaux Bucket A — STOP escalation

> **N/A — aucun Bucket A identifié à l'Étape 4.3.**

Lecture ligne par ligne du source `utils/logging.py` (46 l.) effectuée sans
détection des symptômes typiques :

- ❌ Aucune comparaison inversée détectée. La cascade `level or os.getenv("LOG_LEVEL") or "INFO"` est conforme à la sémantique Python OR (premier truthy wins).
- ❌ Aucun fallback retournant un default contradictoire avec la docstring (l. 21-22 : « default `"INFO"` » — match l. 29).
- ❌ Aucun oubli de `bool(...)` pertinent.
- ❌ Aucune incohérence entre la docstring (idempotence, level cascade) et le corps du code.
- ❌ Aucune branche structurellement inatteignable contractuellement avec symptôme de bug — Bucket D = 0.

Étapes 4.4 / 4.5 / 4.6 poursuivies normalement.

---

---

## 10. Validation finale (Étape 4.6)

### 10.1 Coverage post-audit (logging.py ciblé)

```
collected 5 items
tests\utils\test_logging.py .....                                        [100%]

Name                                  Stmts   Miss Branch BrPart  Cover   Missing
--------------------------------------------------------------------------------
src\trader_bot\utils\logging.py         13      0      2      0 100.0%
============================== 5 passed in 0.04s ==============================
```

### 10.2 Cumul Phase 3b post-audit

```
TOTAL                                           2499     50    650     37  97.2%
============================ 582 passed in 12.29s =============================
```

(Suite complète `tests/` — 582 tests, +5 nouveaux pour cet audit, 0 régression.)

### 10.3 Synthèse

- Statement coverage final logging.py : **100.0 %** (13 / 13 stmt couverts)
- Branch coverage final logging.py : **100.0 %** (2 / 2 branches couvertes)
- Statement + branch combiné : **100.0 %** (vs baseline 46.7 % ⇒ **+53.3 pp** — saut le plus important de la session)
- Suite : **5 passed / 0 failed / 5 total** sur `tests/utils/test_logging.py`
- Suite cumulée : **582 passed** (était 577 — +5 tests audit, 0 régression)
- Lint : **`ruff check` All checks passed**
- Cumul Phase 3b : **97.2 %** (vs 97.0 % post-score audit ⇒ **+0.2 pp**)
- **Cible 90 % atteinte : OUI** ✅ (100.0 % >> 90 %)
- **Plateau résiduel justifié Bucket D : 0 entrée** — coverage max théorique atteint exactement à 100.0 %, pattern « pure compute = Bucket D = 0 » confirmé pour la 2e fois consécutive.
- **Engagement #6 acquitté : OUI** — ce rapport tient lieu de coverage report par fichier.

### 10.4 Mapping branches manquantes baseline → résolution

| Ligne baseline | Bucket | Résolu par | État final |
|---|---|---|---|
| 25 (global) | B | `test_first_call_configures_logger_and_sets_flag` (entrée corps) | ✅ couvert |
| 26 (idempotency IF) | B | `test_first_call_configures_logger_and_sets_flag` (False side) + `test_second_call_short_circuits` (True side) | ✅ couvert (2 branches) |
| 27 (return short-circuit) | B | `test_second_call_short_circuits` | ✅ couvert |
| 29 (cascade level) | B | `test_explicit_level_argument_overrides_env` (1ère half) + `test_env_log_level_used_when_no_argument` (2e half) + `test_default_info_when_neither_argument_nor_env` (3e half) | ✅ couvert (3 chemins OR) |
| 30 (logger.remove) | B | tous les tests B-1, B-3, B-4, B-5 (mock capturé) | ✅ couvert |
| 31-42 (logger.add) | B | tous les tests B-1, B-3, B-4, B-5 (kwargs capturés) | ✅ couvert |
| 43 (set _CONFIGURED) | B | `test_first_call_configures_logger_and_sets_flag` | ✅ couvert |

### 10.5 Note méta — clôture session N+3

`utils/logging.py` est le **deuxième module Phase 3b à atteindre 100.0 %**
coverage post-audit (après `score.py` DEC-005). C'est aussi le **dernier
des 6 audits** de la session N+3.

**Saut coverage le plus important de la session** : +53.3 pp (46.7 % → 100.0 %).
Aucun autre module n'avait gap > 13.5 pp (filters.py +13.5, providers.py +11.0,
score.py +10.9, pivot.py +7.2, trade_log.py +6.1).

**Confirmation pattern « pure compute = Bucket D = 0 »** : `score.py` (DEC-005)
puis `utils/logging.py` (cet audit) ont tous deux atteint 100 % sans plateau
résiduel défensif. Hypothèse à confirmer Strategist : tout module pure-compute
(sans chaîne d'appels externe stricte) devrait pouvoir atteindre 100 % sans
Bucket D.

---

---

## 11. Zones structurellement candidates (orientation, non normatif)

> **Orientation Strategist** — pas une liste exhaustive. Engagement
> #1 : la lecture brute `--cov-report=term-missing` reste l'autorité.
>
> ⚠️ **Cohérence #4-bis (DEC-002)** : zones structurelles **sans
> attribution de couverture présumée**.

### 11.1 `configure_logging` — idempotency check (l. 25-27)

- `global _CONFIGURED` puis `if _CONFIGURED: return`.
- 2 sous-cas à exercer :
  - **B-1 first call** : `_CONFIGURED=False` → entre dans le corps,
    configure, set `_CONFIGURED=True`.
  - **B-2 second call** : `_CONFIGURED=True` → return immediate, le
    `logger.remove()`/`logger.add()` ne sont **pas** appelés.

### 11.2 `configure_logging` — cascade resolution level (l. 29)

`effective = (level or os.getenv("LOG_LEVEL") or "INFO").upper()`

3 sous-cas mutuellement exclusifs :
- **B-3 explicit level** : `level="DEBUG"` argument, env `LOG_LEVEL`
  ignoré → `effective="DEBUG"`.
- **B-4 env override** : `level=None`, `LOG_LEVEL="ERROR"` env →
  `effective="ERROR"`.
- **B-5 default** : `level=None`, env vide → `effective="INFO"`.

Engagement #2 : exercice des 3 chemins de l'OR-cascade (anti-monotonicité
sur l'expression `or`-chained).

### 11.3 `configure_logging` — side effects loguru (l. 30-42)

- `logger.remove()` (l. 30) — supprime tous les handlers existants.
  Vérifiable via mock `logger.remove`.
- `logger.add(sys.stderr, level=effective, format=..., backtrace=False,
  diagnose=False)` (l. 31-42) — ajoute le sink stderr. Vérifiable
  via mock `logger.add` (capturer kwargs).
- Pas de branche conditionnelle directe dans cette zone, mais
  l'exercice via `B-3/B-4/B-5` confirme que `effective` propage
  correctement vers `level=` du `add()`.

### 11.4 `configure_logging` — set `_CONFIGURED=True` (l. 43)

Final `_CONFIGURED = True`. Vérifiable post-call :
`from trader_bot.utils.logging import _CONFIGURED` (mais attention,
import direct = capture la valeur au moment de l'import, pas
l'état actuel — préférer `log_mod._CONFIGURED`).

### 11.5 Points d'attention #4-bis

- **Pas de fichier test existant** — création requise. Convention
  package : `tests/utils/__init__.py` vide (si pas déjà présent).
- **Variable globale `_CONFIGURED`** : utilisez la fixture
  `reset_logging_state` ou `monkeypatch.setattr` pour isoler chaque
  test. Sinon ordre-dépendant.
- **Loguru sink propre** : après les tests, `_CONFIGURED=True` peut
  rester contaminé entre fichiers de tests. La fixture doit être
  function-scoped, pas session-scoped.
- ⚠️ Cette section est purement exploratoire.

---

## 12. Livrable attendu de l'agent Trader

À l'issue de l'audit, dans cet ordre :

1. Ce fichier `docs/audits/audit_logging.md` complété sections §5
   à §10 (et §9 si Bucket A).
2. Si Étape 4.5 effectuée : commit séparé sur **création**
   `tests/utils/test_logging.py` (+ `tests/utils/__init__.py` si
   nécessaire) avec message
   `test(logging): cover bucket B+C branches — audit N+3`.
   Ne pas modifier `src/trader_bot/utils/logging.py` (interdit §13).
3. Append message court dans `bridge/inbox-strategist.md` pointant
   vers le rapport, indiquant verdict : `ACCEPTANCE READY` /
   `WORK REQUIRED` / `BLOQUÉ`.
4. Hash du commit produit reporté.
5. État working tree final propre.

---

## 13. Interdits stricts

- ❌ Modifier `src/trader_bot/utils/logging.py` (logique métier
  protégée, signal Bucket A → STOP escalation).
- ❌ Modifier la valeur de `_CONFIGURED` initiale (`False`) en
  source. Pour les tests : `monkeypatch.setattr(log_mod, "_CONFIGURED", False)`.
- ❌ Modifier le format string loguru (multi-tag coloré) en source.
  Pour les tests : capturer via mock `logger.add` kwargs.
- ❌ Modifier `tests/conftest.py` (la fixture `caplog_loguru` y est
  déjà, hors scope).
- ❌ Inventer un cas-test ne reposant pas sur des inputs réalistes
  (engagement #1).
- ❌ Reclasser un Bucket A en Bucket B/C/D pour "débloquer".
- ❌ Skip / xfail / pragma `no cover` sans justification écrite §7
  acceptée par Strategist.
- ❌ Utiliser la commande coverage `--cov=src/trader_bot/...` ou
  dottée (cf. **DEC-001**, forme imposée `--cov=src`).
- ❌ Utiliser `×` U+00D7 dans docstrings/commentaires (cf. **DEC-003**).
- ❌ I001 import order — respecter stdlib → third-party → local
  (cf. **DEC-004**).
- ❌ `git push` sans validation Jean-Yves (réservée Strategist
  terminal local — GF-1).
- ❌ Toute opération destructive Git (cf. **GF-1**).

---

## 14. Engagements applicables

- **#1** Briefs symboliques — pas d'invention de fixtures.
- **#2** Anti-monotonicité — la cascade
  `level or os.getenv("LOG_LEVEL") or "INFO"` (l. 29) est un OR-chained
  3-way ; exercer les 3 chemins (explicit / env / default) pour éviter
  la dégénérescence.
- **#3** Types exhaustifs — `level: str | None = None` (Optional).
  Tests doivent couvrir les deux cas (None / str non-None).
- **#4** Cohérence interne du brief — relue.
- **#4-bis** Cohérence brief↔code — tout écart signalé en début de
  rapport. **Application DEC-002** : ce brief n'attribue pas de
  couverture présumée.
- **#6** Coverage report par fichier au handoff — ce rapport remplit
  l'engagement #6 pour `utils/logging.py`.

---

## 15. Verdict final

```
=== Audit utils/logging.py — verdict session N+3 ===
Coverage initial : 46.7 % (probe IDEA-020 du 4 mai 2026)
Coverage final   : 100.0 % (statement + branch combiné — deuxième 100 %)
Buckets : A=0 B=5 C=0 D=0
Tests ajoutés    : 5 (Bucket B=5 idempotency + 3-way cascade + side effects)
Cible 90 %       : ATTEINTE LARGEMENT (100.0 % >> 90 %)
Plateau résiduel : 0 % (aucune entrée Bucket D — pattern pure compute confirmé)
Engagement #6    : OK
Suite            : 582 passed / 0 failed / 0 régression
Lint             : ruff All checks passed
Verdict          : ACCEPTANCE READY
```

### Notes complémentaires

- **Bucket A = 0** ⇒ aucune escalation, audit terminé en autonomie.
- **Bucket D = 0** — confirmation pattern « pure compute = pas de plateau » (2e occurrence consécutive après score.py / DEC-005).
- **Saut coverage le plus important de la session N+3** : +53.3 pp (46.7 % → 100.0 %), nettement au-dessus des autres audits (max précédent +13.5 pp sur filters.py).
- **Engagement #4-bis** : 0 écart matériel signalé §5.1 (création `tests/utils/test_logging.py` + `tests/utils/__init__.py` autorisée explicitement par dérogation §13).
- **Engagement #1** : 0 ticker / date / valeur numérique inventés ; constantes loguru-standard `"DEBUG"`, `"ERROR"`, `"INFO"` alignées avec docstring.
- **Engagement #2** : 3 chemins de la cascade OR exercés mutuellement exclusifs (B-3 explicit, B-4 env, B-5 default).
- **Engagement #3** : Optional `level: str | None` couvert (None default + str non-None).
- **DEC-001/002/003/004 acquittés** : `--cov=src` exclusif, count via `pytest --collect-only -q`, 0 `×` U+00D7, import order respecté (stdlib `unittest.mock` → third-party `pytest` → local `trader_bot.utils.logging`).
- **Cumul Phase 3b post-N+3** : 97.2 % (vs probe baseline 93.5 % avant N+3 ⇒ **+3.7 pp** sur le cumul session).

### Clôture session N+3

Cet audit clôture les 6 audits de la session N+3 :

| Étape | Module | Coverage avant → après | Verdict |
|---|---|---|---|
| 2.1 | `filters.py` | 84.3 % → 97.8 % (+13.5 pp) | ACCEPTED ✅ DEC-001 |
| 2.2 | `trade_log.py` | 85.6 % → 91.7 % (+6.1 pp) | ACCEPTED ✅ DEC-002 |
| 2.3 | `pivot.py` | 87.4 % → 94.6 % (+7.2 pp) | ACCEPTED ✅ DEC-003 |
| 2.4 | `data/providers.py` | 88.0 % → 99.0 % (+11.0 pp) | ACCEPTED ✅ DEC-004 |
| 2.5 | `score.py` | 89.1 % → **100.0 %** (+10.9 pp) | ACCEPTED ✅ DEC-005 |
| **2.6** | **`utils/logging.py`** | **46.7 % → 100.0 % (+53.3 pp)** | **ACCEPTANCE READY** (DEC-006 candidate) |

Cumul Phase 3b : 93.5 % (probe pré-N+3) → **97.2 %** (post-N+3). Tous les
modules ciblés sont au-dessus de 90 % (4 / 6 au-dessus de 95 %, 2 / 6 à 100 %).

---

*Brief audit `utils/logging.py` rédigé par Claude Strategist, session
N+3, 10 mai 2026. **Dernier des 6 audits**. Discipline non-overlap :
Trader exécute, Strategist attend en stand-by jusqu'à append
`bridge/inbox-strategist.md`. Post-acceptance : DEC-006 + clôture
session N+3 + tag éventuel `v0.3.1-phase-3b-audits-n+3` à arbitrer.*
