# IDEA-020 — Probe Report

**Date** : 2026-05-04
**Auteur** : agent (session `tender-lehmann-ba15b0`)
**Statut conclusion** : ✅ **NON-REPRODUCTIBLE — IDEA-020 candidate à fermeture**
**Référence IDEA** : `IDEAS.md` IDEA-020 (Coverage tooling Py3.12/Win)

---

## TL;DR

`pytest --cov` fonctionne nativement sur l'environnement Python 3.12 / Windows
avec les versions actuelles du venv (`pytest-cov==7.1.0`,
`coverage==7.13.5`, `numpy==2.4.4`, `pandas==3.0.2`). Aucune erreur
d'import, aucun warning bloquant, statement + branch coverage produits
proprement.

**Cumul Phase 3b** : 528/528 tests verts en 16 s, coverage = **93.5 %**.
**Module 10 (validation rétroactive)** : `clock.py` 100 %,
`data_feeder.py` 97.3 %, cumul module 10 = **97.9 %**.

→ Recommandation : fermer IDEA-020 et inscrire le workflow `pytest --cov`
   natif Windows comme outillage standard. WSL2 / Docker / Slipcover
   restent en réserve si une régression future apparaît.

---

## 1. Setup probe

| Élément | Valeur |
|---|---|
| Worktree probe | `dev/trader-bot.worktrees/idea-020-probe/` (détaché à `07c1640`) |
| HEAD probe | `07c1640` — Phase 3b module 10 (clock + data_feeder) |
| Venv probe | `.venv/` dédié, isolé du venv principal (qui pointe encore sur main `221380c`) |
| Python | 3.12.3 (tags/v3.12.3:f6650f9, Apr 9 2024, MSC v.1938 64 bit AMD64) |
| OS | Windows 11 Pro 10.0.26220 |

Versions installées (extrait pertinent) :

```
coverage==7.13.5
pytest==9.0.3
pytest-cov==7.1.0
pytest-mock==3.15.1
numpy==2.4.4
pandas==3.0.2
pyarrow==24.0.0
exchange-calendars==4.13.2
pandas-market-calendars==5.3.2
```

Smoke test imports : `numpy`, `pandas`, `pytest`, `coverage`,
`trader_bot.backtest.clock`, `trader_bot.backtest.data_feeder` — tous
chargent sans erreur.

Config coverage active (lue dans `pyproject.toml`) :

```toml
[tool.coverage.run]
source = ["src/trader_bot"]
branch = true
omit = ["*/cli.py"]

[tool.coverage.report]
precision = 1
show_missing = true
exclude_lines = [
    "pragma: no cover",
    "if TYPE_CHECKING:",
    "raise NotImplementedError",
    "if __name__ == .__main__.:",
]
```

---

## 2. Reproduction IDEA-020

### Commande

```bash
cd dev/trader-bot.worktrees/idea-020-probe
.venv/Scripts/python.exe -m pytest tests/ --cov=src --cov-report=term-missing
```

### Résultat

```
============================= test session starts =============================
platform win32 -- Python 3.12.3, pytest-9.0.3, pluggy-1.6.0
rootdir: C:\...\idea-020-probe
configfile: pyproject.toml
plugins: cov-7.1.0, mock-3.15.1
collected 528 items

tests\backtest\test_clock.py ........................                    [  4%]
tests\backtest\test_data_feeder.py ............................          [  9%]
... (toutes les autres collections OK)
tests\strategy\test_trade_log.py ......................................  [100%]

============================ 528 passed in 16.02s =============================
```

**Aucune erreur d'import numpy, aucune erreur coverage, aucun warning
bloquant.** Statement + branch coverage produits ; rapport complet en §3.

→ **IDEA-020 ne reproduit pas sur cet environnement.**

---

## 3. Coverage cumul Phase 3b et par module

### Cumul

| Métrique | Valeur |
|---|---|
| Tests | 528 / 528 ✅ |
| Stmts | 2499 |
| Stmts manquants | 118 |
| Branches | 650 |
| Branches partielles | 78 |
| **Cover (combined)** | **93.5 %** |
| Wall time | 16.02 s |

### Détail par fichier (trié par couverture croissante)

| Fichier | Stmts | Miss | Branch | BrPart | Cover | Note |
|---|---:|---:|---:|---:|---:|---|
| `utils/logging.py`              |  13 |  6 |   2 |   0 | 46.7 % | utilitaire singleton, faible enjeu |
| `strategy/filters.py`           | 279 | 32 |  78 |  18 | 84.3 % | < 90 % — voir §3.1 |
| `strategy/trade_log.py`         | 129 | 15 |  52 |  11 | 85.6 % | < 90 % — voir §3.1 |
| `strategy/pivot.py`             | 149 | 14 |  74 |  14 | 87.4 % | < 90 % — voir §3.1 |
| `data/providers.py`             | 145 | 12 |  46 |  11 | 88.0 % | < 90 % — error paths network |
| `strategy/score.py`             |  93 |  8 |  26 |   5 | 89.1 % | < 90 % — proche cible |
| `data/universe.py`              | 101 |  6 |  16 |   4 | 91.5 % | ≥ 90 % ✅ |
| `data/earnings.py`              | 161 | 13 |  32 |   1 | 92.7 % | ≥ 90 % ✅ |
| `strategy/levels.py`            |  95 |  4 |  24 |   2 | 95.0 % | ≥ 90 % ✅ |
| `data/indicators.py`            |  76 |  3 |  28 |   2 | 95.2 % | ≥ 90 % ✅ |
| `data/cache.py`                 |  73 |  1 |  10 |   1 | 97.6 % | ≥ 90 % ✅ |
| `backtest/data_feeder.py`       | 112 |  2 |  34 |   2 | 97.3 % | module 10 ✅ |
| `strategy/config.py`            | 152 |  2 |   4 |   1 | 98.1 % | ≥ 90 % ✅ |
| `strategy/types.py`             | 253 |  0 |   8 |   4 | 98.5 % | ≥ 90 % ✅ |
| `strategy/exit_engine.py`       | 119 |  0 |  48 |   1 | 99.4 % | ≥ 90 % ✅ |
| `strategy/state_machine.py`     | 137 |  0 |  60 |   1 | 99.5 % | ≥ 90 % ✅ |
| `__init__.py` (3 packages)      |  14 |  0 |   0 |   0 | 100  % | ✅ |
| `backtest/clock.py`             |  38 |  0 |  10 |   0 | 100  % | module 10 ✅ |
| `data/calendars.py`             |  90 |  0 |  18 |   0 | 100  % | ✅ |
| `strategy/corporate_actions.py` |  80 |  0 |  18 |   0 | 100  % | module 7 ✅ |
| `strategy/order_engine.py`      |  30 |  0 |  10 |   0 | 100  % | module 6 ✅ |
| `strategy/portfolio_engine.py`  |  70 |  0 |  16 |   0 | 100  % | module 9 ✅ |
| `strategy/regimes.py`           |  53 |  0 |  24 |   0 | 100  % | ✅ |
| `strategy/swing_lows.py`        |  24 |  0 |  10 |   0 | 100  % | ✅ |
| `utils/timeframes.py`           |  12 |  0 |   2 |   0 | 100  % | ✅ |

### 3.1 Modules sous 90 %

Les 5 fichiers production sous 90 % méritent une lecture du stratège
**avant module 11** :

- **`strategy/filters.py` (84.3 %)** — manquants : 323-324, 369, 385,
  394, 407, 413, 437, 465, 479-480, 512-519, 526, 531-532, 545, 548-552,
  571, 619-620, 623-624, 667. Le module est large (279 stmts) et
  contient probablement des branches d'erreur / paths défensifs peu
  testés. À auditer.
- **`strategy/trade_log.py` (85.6 %)** — manquants : 165-170, 173-177,
  401, 417, 427, 434, 437, 500, 511-515, 551, 557-558. Plage 165-177 +
  511-515 suggèrent deux blocs de logique non couverts.
- **`strategy/pivot.py` (87.4 %)** — manquants : 141, 203, 206, 221,
  235→246, 238, 264, 271-272, 309, 313, 316, 320, 350, 372. Plusieurs
  branches partielles (14 BrPart sur 74 — 19 % de partials).
- **`data/providers.py` (88.0 %)** — paths network/erreur, prévisible.
- **`strategy/score.py` (89.1 %)** — manquants : 143-149, 160, 204, 218,
  220. Très proche du seuil.

**Note méta** : ces déficits étaient invisibles tant que la validation
restait manuelle. C'est précisément l'argument du stratège pour
réintroduire le tooling avant module 11. Ils ne sont **pas** des bugs,
seulement des branches non explicitement couvertes par les tests.

### 3.2 Validation rétroactive module 10

Commande ciblée :

```bash
.venv/Scripts/python.exe -m pytest tests/backtest/test_clock.py \
    tests/backtest/test_data_feeder.py \
    --cov=trader_bot.backtest --cov-report=term-missing
```

Résultat :

```
Name                                     Stmts   Miss Branch BrPart  Cover   Missing
------------------------------------------------------------------------------------
src\trader_bot\backtest\__init__.py          1      0      0      0 100.0%
src\trader_bot\backtest\clock.py            38      0     10      0 100.0%
src\trader_bot\backtest\data_feeder.py     112      2     34      2  97.3%   263, 293
------------------------------------------------------------------------------------
TOTAL                                      151      2     44      2  97.9%
============================= 52 passed in 1.51s
```

**Module 10 ≥ 90 % confirmé tooling-side.** L'inspection manuelle du
stratège était correcte ; le tooling le valide quantitativement.

### 3.3 Backend coverage (sysmon vs ctrace)

`COVERAGE_CORE=sysmon` (méthode native Py3.12 `sys.monitoring`) est
**rejeté automatiquement** quand `branch=true` :

```
CoverageWarning: Can't use core=sysmon: sys.monitoring can't measure
branches in this version, using default core (no-sysmon)
```

Coverage retombe sur le backend ctrace par défaut (qui marche
parfaitement). Le run avec `COVERAGE_CORE=sysmon` exporté donne
13.71 s pour 528 tests vs 16.02 s en run précédent — la différence est
dans le bruit (warm cache vs cold). Pas de gain perf attendu de sysmon
tant que `branch = true` reste activé (et il doit le rester pour la
qualité du rapport).

---

## 4. Hypothèse sur la non-reproductibilité

L'IDEA-020 (et la mémoire IDEA-009 associée) avaient été ouvertes sur la
base d'un échec de `import numpy` lors de runs `pytest --cov` antérieurs.
Sur l'environnement actuel ce symptôme ne se manifeste pas. Causes
probables (par ordre de vraisemblance) :

1. **Mise à jour packages depuis l'observation initiale.** Le venv
   actuel a numpy 2.4.4, coverage 7.13.5, pytest-cov 7.1.0. Une
   incompatibilité `coverage<→numpy` a pu être corrigée upstream. Sans
   le venv historique du moment de l'incident on ne peut pas le
   confirmer formellement.
2. **Différence d'environnement** entre venv principal (`dev/trader-bot/.venv`)
   et venv probe fraîchement créé. Les deux ont pourtant les mêmes
   versions clés ; mais le principal a été initialisé en mai 2026 et a
   pu accumuler des résidus. Le venv probe est garanti propre.
3. **Configuration coverage.** `branch = true` + `source = ["src/trader_bot"]`
   sont déjà correctement définis dans `pyproject.toml` du commit
   `07c1640`. Aucun ajustement n'a été nécessaire.

---

## 5. Recommandation

### 5.1 Décision proposée

**Fermer IDEA-020** avec mention "non-reproductible sur env probe
2026-05-04". Inscrire le workflow standard suivant comme tooling
coverage du projet :

```bash
# Run full suite + coverage (cumul Phase 3b)
.venv/Scripts/python.exe -m pytest tests/ --cov=src --cov-report=term-missing

# Run module ciblé (ex. backtest)
.venv/Scripts/python.exe -m pytest tests/backtest/ \
    --cov=trader_bot.backtest --cov-report=term-missing

# Pour CI ou archive : html report
.venv/Scripts/python.exe -m pytest tests/ --cov=src --cov-report=html
# → htmlcov/index.html
```

### 5.2 Comparaison rapide options a/b/c (pour mémoire stratège)

Comme l'option « tooling natif » fonctionne, les autres options
deviennent secondaires. Synthèse à titre d'archive :

| Option | Effort setup | Compat workflow | Perf 528 tests | Risque |
|---|---|---|---|---|
| **(0) Natif Win (état actuel)** | 0 h (déjà fonctionnel) | ✅ 100 % (worktree natif, bash MSYS, venv simple) | **16 s** sur cette machine | Régression possible si mise à jour package casse compat (low) |
| (a) WSL2 | 2-4 h (install distrib + venv + IO X-platform) | ⚠ overhead chemins X-Windows/Linux, worktree partagé fonctionne mais lent (`/mnt/c/...`) | Probablement comparable ou légèrement supérieur (Linux disk IO sur OneDrive monté = dégradé) | Médium (deux env à maintenir) |
| (b) Docker | 4-8 h (install Docker Desktop, Dockerfile, volumes) | ⚠ overhead build + run, mount volumes Windows lent, intéressant surtout pour CI | Build cold ~3-5 min, run estimé 20-30 s par cycle | Médium-haut (dépendance Docker Desktop, licensing) |
| (c) Slipcover | 2-6 h (test compat, intégration pytest) | ⚠ outil tiers moins mature, intégration pytest via plugin externe | Inconnu (annoncé "fast" mais non testé Phase 3b) | Haut (single-vendor, peu de communauté) |

### 5.3 Plan d'action minimal

1. Soumettre ce rapport au stratège pour arbitrage.
2. Si validation : marquer IDEA-020 CLOSED dans `IDEAS.md` (note
   "non-reproductible env 2026-05-04, tooling natif retenu").
3. Mémo `docs/coverage_tooling_setup.md` à produire (workflow standard,
   config attendue, commandes par usage). À faire après validation
   stratège uniquement.
4. **Pas d'autre action.** WSL2/Docker/Slipcover restent en réserve si
   une régression future réapparaît.

---

## 6. Reproduction du probe (instructions)

Pour qui voudrait reproduire / vérifier le rapport :

```bash
# Depuis dev/trader-bot/
git worktree add --detach ../trader-bot.worktrees/idea-020-probe 07c1640

cd ../trader-bot.worktrees/idea-020-probe
python -m venv .venv
.venv/Scripts/python.exe -m pip install --upgrade pip
.venv/Scripts/python.exe -m pip install -e ".[dev]"

# Suite complète + cumul
.venv/Scripts/python.exe -m pytest tests/ --cov=src --cov-report=term-missing

# Validation module 10 ciblée
.venv/Scripts/python.exe -m pytest tests/backtest/ \
    --cov=trader_bot.backtest --cov-report=term-missing
```

Cleanup quand investigation close :

```bash
# Depuis dev/trader-bot/
git worktree remove ../trader-bot.worktrees/idea-020-probe
```

---

## 7. Limitations / caveats

- Le probe a été exécuté **sur une seule machine** (poste dev de
  Jean-Yves, Win 11 Pro 10.0.26220). Si une autre machine cible existe
  (futur Phase 4 server, CI), il faudra re-tester là.
- Le probe utilise un **venv neuf**. Le venv principal `.venv` du main
  repo (qui était l'environnement où IDEA-020 était observée) n'a **pas
  été touché**. Si on veut absolument confirmer que c'est bien le venv
  principal qui pose problème (et non l'environnement Win en général),
  il faudrait re-pointer son editable install vers le probe et relancer
  le test. Hors scope de cette session ; à arbitrer si le stratège veut
  une preuve plus forte.
- Le rapport ne couvre pas l'option `Slipcover` (testée nulle part dans
  le probe — pas nécessaire vu la non-reproductibilité). Si une
  régression future motive un test, le code probe est minimal :
  `pip install slipcover` + `python -m slipcover -m pytest tests/`.

---

## 8. Engagements stratège — application

Cette session est une investigation tooling, pas un cycle de
développement. Les 5 engagements brief↔code (#1 symbolique,
#2 anti-monotonicité, #3 types exhaustifs, #4 cohérence brief,
#4-bis cohérence brief↔code) ne s'appliquent pas directement. Pour
mémoire ils restent en vigueur pour le brief module 11 à venir.
