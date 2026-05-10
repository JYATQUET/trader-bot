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

## 5. Mesure baseline (à remplir Étape 4.1)

> *À remplir par l'agent Trader. Coller la sortie brute filtrée sur
> `logging.py`.*

```
<sortie pytest --cov à coller>
```

Synthèse :
- Statement coverage : __ %
- Branch coverage : __ %
- Stmt couverts : __ / __
- Branch couverts : __ / __

Acquittements pre-code review #4-bis :
- Source `logging.py` = __ lignes (attendu 46) ✅/❌
- Tests `tests/utils/test_logging.py` = **N/A** (à créer)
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
- Bucket D : __ entrées (attendu 0 — pattern pure compute confirmé sur `score.py`)

---

## 8. Plan d'action Bucket B + C (à remplir Étape 4.4)

> Engagement #1 — descriptions **symboliques** uniquement à ce stade.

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

- Statement coverage final : __ %
- Branch coverage final : __ %
- Suite : __ passed / __ failed / __ total
- Cible 90 % atteinte : OUI / NON
- Plateau résiduel justifié Bucket D : __ entrées
- Engagement #6 acquitté : OUI / NON.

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

## 15. Format du verdict final (template)

```
=== Audit utils/logging.py — verdict session N+3 ===
Coverage initial : 46.7 % (probe IDEA-020)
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

*Brief audit `utils/logging.py` rédigé par Claude Strategist, session
N+3, 10 mai 2026. **Dernier des 6 audits**. Discipline non-overlap :
Trader exécute, Strategist attend en stand-by jusqu'à append
`bridge/inbox-strategist.md`. Post-acceptance : DEC-006 + clôture
session N+3 + tag éventuel `v0.3.1-phase-3b-audits-n+3` à arbitrer.*
