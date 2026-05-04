# coverage_tooling_setup.md

> Document de référence du tooling coverage du projet trader-bot.
> Path repo cible : `dev/trader-bot/docs/coverage_tooling_setup.md`
> Origine : fermeture IDEA-020 (probe non-reproductible) le 4 mai 2026.

---

## 1. Workflow standard

### 1.1 Suite complète Phase 3b

```bash
pytest --cov=src --cov-branch --cov-report=term-missing tests/
```

- Statement + branch coverage activés
- Sortie terminale avec lignes manquantes
- Cible : ≥ 90 % cumul, ≥ 90 % par module

### 1.2 Sortie HTML pour inspection visuelle

```bash
pytest --cov=src --cov-branch --cov-report=html tests/
```

Génère `htmlcov/index.html` à la racine. Utile pour explorer les branches non couvertes module par module.

### 1.3 Ciblage module spécifique

```bash
pytest --cov=src/trader_bot/strategy/levels --cov-branch tests/strategy/test_levels.py
```

Permet d'isoler le coverage d'un module pendant son développement, sans bruit des autres modules.

### 1.4 Accélération `sys.monitoring` (Py3.12+)

```powershell
# Windows PowerShell
$env:COVERAGE_CORE = "sysmon"
pytest --cov=src --cov-branch tests/

# Linux / WSL2
export COVERAGE_CORE=sysmon
pytest --cov=src --cov-branch tests/
```

`sys.monitoring` (PEP 669, Py3.12+) est plus rapide que `sys.gettrace()` classique et évite l'incompatibilité historique numpy/Win.

---

## 2. Stack outillée validée

| Composant | Version | Statut |
|---|---|---|
| Python | 3.12.3 | Validé Win 11 |
| pytest | 9.0.3 | Validé |
| pytest-cov | 7.1.0 | Validé |
| coverage | 7.13.5 | Validé |
| numpy | 2.4.4 | Validé (pas d'erreur d'import avec coverage) |
| pandas | 3.0.2 | Validé |

Compatibilité validée par probe IDEA-020 le 4 mai 2026 (cf. `docs/probes/idea_020_probe_report.md`).

---

## 3. Configuration projet

Branch coverage activé par défaut via `pyproject.toml` section `[tool.coverage.run]` (cf. fichier source pour valeurs exactes). Les flags CLI `--cov-branch` ne sont nécessaires que pour rappel explicite.

---

## 4. Cibles coverage

### 4.1 Cibles bloquantes

- **Coverage cumul Phase 3b** : ≥ 90 % statement + branch
- **Coverage par module production** : ≥ 90 % statement + branch
- **Coverage modules nouveaux** (pendant développement) : ≥ 90 % avant acceptance handoff

### 4.2 Mesure actuelle (4 mai 2026, post module 10)

- Cumul Phase 3b : **93.5 %**
- Module 10 (`clock.py` + `data_feeder.py`) : **97.9 %**

### 4.3 Modules sous cible identifiés

| Module | Coverage | Statut |
|---|---|---|
| `filters.py` | 84.3 % | À auditer |
| `trade_log.py` | 85.6 % | À auditer |
| `pivot.py` | 87.4 % | À auditer |
| `providers.py` | 88.0 % | À auditer |
| `score.py` | 89.1 % | À auditer |

Plan d'audit à programmer avant brief module 11 (runner). Voir IDEAS.md (à ouvrir IDEA-022 si validé) ou plan d'action stratège.

---

## 5. Fallback options (réserve)

Si une régression future bloque le coverage natif Windows + Py3.12, options de remédiation par ordre de coût croissant :

### Option (c) `COVERAGE_CORE=sysmon`
- Si bug coverage classique avec `sys.gettrace`, sysmon offre méthode alternative native
- Effort : 0 (variable env)
- Déjà en place

### Option (a) WSL2
- Linux subsystem, environnement complet pytest-cov natif
- Effort initial : 2-4h installation Ubuntu 22.04 + venv + dépendances
- Trade-off : repo accessible via `/mnt/c/...` (perfs I/O dégradées 2-5x) ou migration ext4 (perfs maximales mais setup additionnel)
- À reconsidérer en début Phase 4 (IBKR Linux natif anyway)

### Option (b) Docker
- Conteneur Linux pour exécution tests + coverage
- Effort initial : 4-8h (Dockerfile + image + volumes + cache deps)
- Bénéfice : reproductibilité CI parfaite
- Phase 4+ si pipeline CI nécessaire

---

## 6. Troubleshooting

### 6.1 Coverage cumul brutalement < 90 %
- Vérifier intégrité venv : `pip list | grep -E "pytest|coverage|numpy"`
- Vérifier qu'un nouveau module n'est pas ajouté sans tests (`git diff main -- src/`)
- Re-run avec `COVERAGE_CORE=sysmon` pour exclure problème de méthode trace

### 6.2 ImportError numpy ou pandas pendant `pytest --cov`
- Symptôme historique IDEA-020 sur coverage < 7.4
- Si reproduit : downgrade ciblé `pip install "coverage>=7.10,<7.14"`, ou bascule `COVERAGE_CORE=sysmon`
- Si persiste : escalader vers WSL2 (option a §5)

### 6.3 Tests verts mais coverage report manquant
- Vérifier `[tool.pytest.ini_options]` du `pyproject.toml` n'a pas `--cov` désactivé
- Vérifier que `pytest-cov` est bien dans le venv actif (pas un venv parent)

### 6.4 Branch coverage 100 % mais une branche non testée visible dans le code
- Probablement une exclusion `# pragma: no cover` non documentée
- Lister les exclusions : `grep -rn "pragma: no cover" src/`
- Pour chaque exclusion, vérifier qu'elle est justifiée (ex. branche défensive impossible à atteindre)

---

## 7. Engagement procédural (proposition stratège, à valider)

À compter du module 11, à chaque livraison agent :
- Rapport coverage par fichier livré (statement + branch) joint au handoff de livraison
- Si module < 90 %, justification écrite des branches non couvertes (catégorisation : défensive `# pragma: no cover` documenté, ou vraie lacune à fixer dans la session courante)
- Acceptance bloquée si rapport absent ou si lacune non-défensive avec coverage < 90 %

Cet engagement (à formaliser comme #6 stratège) ferme la faille de procédure révélée par la probe IDEA-020 : 5 modules sous cible avaient échappé à la pre-code review #4-bis sur 5 cycles consécutifs (modules 6-10).

---

## 8. Historique IDEA-020 / IDEA-009

- **Inscription** : module 6 (commit `3456d0e`), symptôme « numpy import broken Py3.12/Win avec pytest-cov »
- **Numérotation** : initialement IDEA-009 dans handoffs Round 1+2 module 10 (erreur), rectifiée en IDEA-020 dans IDEAS.md repo officiel
- **Statut modules 6-10** : validation coverage par inspection manuelle, acceptable mais fragile à l'échelle
- **Probe** : 4 mai 2026, worktree `dev/trader-bot.worktrees/idea-020-probe/` détaché sur `07c1640`, venv dédié
- **Résultat** : non-reproductible avec stack actuelle (cf. §2)
- **Hypothèse de fond** : `coverage` ≥ 7.4 a bifurqué vers `sys.monitoring` (PEP 669) sur Py3.12, contournant le bug historique de `sys.gettrace()` avec numpy
- **Statut** : Closed 4 mai 2026

Référence détaillée : `docs/probes/idea_020_probe_report.md`.

---

*Document généré par Claude Strategist le 4 mai 2026. À mettre à jour si la stack tooling évolue ou si une régression coverage apparaît en Phase 3-5.*
