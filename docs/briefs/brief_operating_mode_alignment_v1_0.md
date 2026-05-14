# Brief implémentation — `OperatingMode` Literal alignment cross-modules (v1.0)

**Module** : 28 — OperatingMode TypeAlias unification (2ème et DERNIER module core Phase 6+)
**Phase** : 6+ — Pré-PILOT thread-safety + alignment
**Source spec** : `docs/phase_6_plan.md` §2 module 28 + IDEA-027 (P3 → P2 Phase 6+)
**Tests cibles** : tests/state/test_persistence.py + tests/dashboard/test_app.py + tests/dashboard/test_main.py + tests/safety/test_kill_switches.py + tests/broker/test_ib_paper.py (mises à jour minimes assertions Literal)
**Coverage cible** : 100 % maintenu sur tous les modules touchés
**Dépendances code** :
- `state/persistence.py` (DEC-017 + lock v1.1 Path A DEC-025 + lock v2.0 DEC-028) — PR1 PILOT raise
- `dashboard/app.py` (DEC-024) — DashboardConfig DA-Q7 raise PILOT
- `dashboard/main.py` (DEC-027) — DM-Q5 ENV var fallback
- `safety/kill_switches.py` (DEC-022) — mode-aware severity
- `broker/ib_paper.py` (DEC-016) — GF-2 refus PILOT
- `typing.Literal` + `typing.TypeAlias` stdlib

**Auteurs spec** : Claude Strategist + Jean-Yves
**Date Round 1** : 2026-05-14 (post-DEC-028 module 27 thread-safety)
**HEAD agent attendu** : `b71e67f` (Trader Round 3 module 27 ACCEPTANCE) ou plus récent

---

## 1. Objectif

Résoudre **IDEA-027 (P3 → P2 Phase 6+)** : unifier le type
`OperatingMode` dispersé en supersets distincts à travers
PersistenceStore, DashboardConfig, BrokerClient, kill_switches,
main.py CLI.

**Problème actuel** :
- `state/persistence.py` PR1 accepte `Literal["PAPER_TRADING", "BACKTEST", "PILOT", "AUTONOMOUS"]` (4 valeurs) mais raise `ValueError` sur `{PILOT, AUTONOMOUS}`.
- `dashboard/app.py` DashboardConfig DA-Q7 accepte les 4, raise PILOT.
- `broker/ib_paper.py` GF-2 accepte 4, raise non-PAPER.
- `safety/kill_switches.py` accepte 4 (mode-aware severity).
- Chaque module a sa propre déclaration `Literal[...]` locale → drift potentiel.

**Solution proposée** : `TypeAlias` central unique référencé partout.

**Contrats fondamentaux** :

1. **Type alias central** : `OperatingMode: TypeAlias = Literal["PAPER_TRADING", "BACKTEST", "PILOT", "AUTONOMOUS"]` dans **`state/types.py`** (NEW, reco PH6-Q5).
2. **Strict superset 4 valeurs partout** (PH6-Q6 reco) — toutes les annotations `OperatingMode` acceptent les 4 valeurs ; les validations runtime (raise PILOT/AUTONOMOUS) restent inchangées **comportementalement**.
3. **0 changement runtime** : pure refactor typing. Tests existants passent **sans modification fonctionnelle** (assertions Literal isinstance peuvent nécessiter ajustements mineurs).
4. **0 changement API publique** : signatures publiques préservées (paramètres typed `OperatingMode` au lieu de `str` direct).
5. **Tag candidat Phase 6+ close** post-DEC-029 : `v1.3.0-phase-6-thread-safe-aligned`.

---

## 2. Décisions verrouillées (rappel + nouvelles)

| ID | Décision | Source |
|---|---|---|
| **PH6-D6** | `OperatingMode` TypeAlias dans `state/types.py` (NEW module) | Lock v1.0 ici, PH6-Q5 |
| **PH6-D7** | Strict superset 4 valeurs partout, runtime validations inchangées | Lock v1.0 ici, PH6-Q6 |
| **PH6-D8** | 0 changement comportemental — pure refactor typing | Lock v1.0 ici |

---

## 3. Open questions Round 1 (OM-Q1..6)

### OM-Q1 — Localisation TypeAlias (PH6-Q5 raffinement)

**Question** : `state/types.py` OU `utils/operating_mode.py` OU racine `trader_bot/types.py` ?

**Reco Strategist** : **`state/types.py`** (NEW) — cohérent avec
PersistenceStore propriétaire de PR1 validation. Pas trop générique.
Importé via `from trader_bot.state.types import OperatingMode`.

### OM-Q2 — Strict superset 4 valeurs (PH6-Q6)

**Question** : 4 valeurs partout (cohérent) OU supersets distincts
conservés (chaque module accepte ce qu'il veut au type-level) ?

**Reco Strategist** : **4 valeurs partout strict** (PH6-D7). Validations
raise PILOT/AUTONOMOUS restent runtime (cohérent charte CLAUDE.md
interdits stricts). Le type uniforme évite drift silencieux mais ne
relax pas les checks runtime.

### OM-Q3 — Constante set des valeurs

**Question** : Ajouter `OPERATING_MODES_REFUSED_BY_PERSISTENCE: frozenset = {"PILOT", "AUTONOMOUS"}` dans `state/types.py` pour réutilisation cross-modules ?

**Reco Strategist** : **OUI** — `frozenset` immuable + factor out le
set répété 5 fois dans le code. Constantes nommées :
- `OPERATING_MODES: frozenset[OperatingMode] = frozenset(get_args(OperatingMode))` (introspection Literal)
- `OPERATING_MODES_REFUSED_BY_PERSISTENCE: frozenset[OperatingMode] = frozenset({"PILOT", "AUTONOMOUS"})`
- `OPERATING_MODES_REFUSED_BY_DASHBOARD: frozenset[OperatingMode] = frozenset({"PILOT", "AUTONOMOUS"})`
- `OPERATING_MODES_REFUSED_BY_BROKER: frozenset[OperatingMode] = frozenset({"BACKTEST", "PILOT", "AUTONOMOUS"})` (broker accepte PAPER seul)

### OM-Q4 — Import cyclique

**Question** : `state/types.py` peut-il être importé par tous les
modules sans cycle ?

**Reco Strategist** : **OUI** par construction — `state/types.py` ne
dépend de rien (pure type aliases + frozensets). Tous les autres
modules peuvent l'importer librement.

### OM-Q5 — Tests assertions ajustement

**Question** : Tests existants vérifient parfois `assert isinstance(mode, str)` ou comparaisons string raw. Mise à jour nécessaire ?

**Reco Strategist** : **vérifier Round 2** via grep. Si certains tests
font des comparaisons `mode == "PAPER_TRADING"` direct, ça reste OK
(les Literal sont des str au runtime). Si des tests font
`Literal["PAPER_TRADING", "BACKTEST"]` local pour mock, à remplacer
par `OperatingMode`.

### OM-Q6 — Re-exports `state/__init__.py`

**Question** : Re-exporter `OperatingMode` depuis `state/__init__.py` pour shortcut `from trader_bot.state import OperatingMode` ?

**Reco Strategist** : **OUI** — pattern cohérent autres re-exports
DEC-017 (PersistenceStore, RunRecord, etc.). Section
`state/__init__.py` `__all__` étendue.

---

## 4. Localisation fichiers

### 4.1 Fichiers créés

```
src/trader_bot/state/types.py             (NEW, ~30-50 lignes)
tests/state/test_types.py                  (NEW, ~50-80 lignes, 5-8 tests)
```

### 4.2 Fichiers modifiés (propagation imports + typing)

```
src/trader_bot/state/__init__.py          (+2-3 lignes re-export OperatingMode + frozensets)
src/trader_bot/state/persistence.py        (refactor typing : remplace Literal local par OperatingMode import)
src/trader_bot/dashboard/app.py            (refactor typing DashboardConfig.operating_mode + DA-Q7)
src/trader_bot/dashboard/main.py           (refactor typing _DEFAULT_OPERATING_MODE + dashboard_run param)
src/trader_bot/safety/kill_switches.py     (refactor typing mode-aware severity helpers)
src/trader_bot/broker/ib_paper.py          (refactor typing GF-2 broker mode param)
```

### 4.3 Modifications scope strict

Modifications **autorisées explicitement** lock v3.0 Phase 6+ (pure typing
refactor) :
- Imports `from trader_bot.state.types import OperatingMode`.
- Annotations type `mode: OperatingMode` (au lieu de `Literal[...]` local).
- Constantes `frozenset` réutilisées depuis `state/types.py`.

Modifications **interdites strictes** :
- ❌ Modif comportement runtime (raise PILOT/AUTONOMOUS restent identiques).
- ❌ Modif signatures publiques (juste type annotations changées).
- ❌ Modif schema SQL / dataclasses fields.
- ❌ Modif `dashboard/endpoints/*` (DEC-025/026) sauf si import nécessaire.
- ❌ Modif `cli.py` (DEC-027 registration intacte).
- ❌ Nouvelle dépendance Python.
- ❌ `git push` (GF-1).

---

## 5. API publique (préservée + extension typing)

### 5.1 `state/types.py` (NEW)

```python
"""Type aliases for ``state`` module — Phase 6+ module 28.

Per IDEA-027 P2 Phase 6+ : unifie l'``OperatingMode`` Literal
dispersé en supersets distincts cross-modules en un seul
``TypeAlias`` central. Importé par persistence, dashboard, broker,
safety, main CLI.
"""

from __future__ import annotations

from typing import Literal, TypeAlias, get_args

OperatingMode: TypeAlias = Literal[
    "PAPER_TRADING",
    "BACKTEST",
    "PILOT",
    "AUTONOMOUS",
]
"""Operating mode of the bot. Strict superset 4 valeurs."""

OPERATING_MODES: frozenset[OperatingMode] = frozenset(
    get_args(OperatingMode),
)
"""All valid operating modes."""

OPERATING_MODES_REFUSED_BY_PERSISTENCE: frozenset[OperatingMode] = (
    frozenset({"PILOT", "AUTONOMOUS"})
)
"""Modes refused by ``PersistenceStore.__init__`` (PR1 DEC-017)."""

OPERATING_MODES_REFUSED_BY_DASHBOARD: frozenset[OperatingMode] = (
    frozenset({"PILOT", "AUTONOMOUS"})
)
"""Modes refused by ``DashboardConfig`` (DA-Q7 DEC-024)."""

OPERATING_MODES_REFUSED_BY_BROKER: frozenset[OperatingMode] = (
    frozenset({"BACKTEST", "PILOT", "AUTONOMOUS"})
)
"""Modes refused by ``IBPaperBroker`` (GF-2 DEC-016 — PAPER only)."""
```

### 5.2 Migration call-sites

Pattern uniforme dans chaque module :

```python
# Avant
from typing import Literal
_OperatingMode = Literal["PAPER_TRADING", "BACKTEST", "PILOT", "AUTONOMOUS"]

def __init__(self, ..., operating_mode: _OperatingMode) -> None:
    if operating_mode in {"PILOT", "AUTONOMOUS"}:
        raise ValueError(...)
    ...

# Après
from trader_bot.state.types import (
    OperatingMode,
    OPERATING_MODES_REFUSED_BY_PERSISTENCE,
)

def __init__(self, ..., operating_mode: OperatingMode) -> None:
    if operating_mode in OPERATING_MODES_REFUSED_BY_PERSISTENCE:
        raise ValueError(...)
    ...
```

---

## 6. Cas extrêmes (OM1-OM6) → mapping tests

| ID | Cas | Test attendu |
|---|---|---|
| **OM1** | `OperatingMode` accepte les 4 valeurs (mypy + runtime) | `test_om1_operating_mode_literal_4_values` |
| **OM2** | `OPERATING_MODES` frozenset contient exactement 4 | `test_om2_operating_modes_frozenset_4` |
| **OM3** | `OPERATING_MODES_REFUSED_BY_PERSISTENCE` exactement {PILOT, AUTONOMOUS} | `test_om3_persistence_refused_set` |
| **OM4** | `OPERATING_MODES_REFUSED_BY_DASHBOARD` exactement {PILOT, AUTONOMOUS} | `test_om4_dashboard_refused_set` |
| **OM5** | `OPERATING_MODES_REFUSED_BY_BROKER` exactement {BACKTEST, PILOT, AUTONOMOUS} | `test_om5_broker_refused_set` |
| **OM6** | All call-sites raise ValueError sur valeurs refusées (régression) | suite existante reste verte |

---

## 7. Tests attendus

### 7.1 Fichiers

```
tests/state/test_types.py     (NEW ~50-80 lignes, 5-8 tests OM1-OM6)
```

### 7.2 Catégories

- **TestOperatingModeLiteral** (OM1-OM2) : `get_args(OperatingMode)` retourne les 4 valeurs ; frozenset 4 éléments.
- **TestRefusedSets** (OM3-OM5) : 3 frozensets cohérents avec les validations runtime des modules.
- **TestRegression** (OM6) : assertion implicite via suite globale (1230 PASS verts).

### 7.3 Coverage cible

- **`state/types.py`** : 100 % (pure compute pattern Phase 6+, 17ème confirmation attendue).
- **Tous les autres modules touchés** : 100 % maintenu (DEC-016/017/022/024/027/028 préservés).
- **Régression suite globale** : 1230 → 1235-1240 PASS attendu (+5-8 tests types).

---

## 8. Conventions Phase 6+ (héritées + spécifiques)

**Héritées Phase 6+** :
- #1, #2, #3, #4-bis bidirectionnel, #6.
- GF-1 → GF-8.
- Pattern « pure compute + I/O = 100 % » 17ème confirmation cible.

**Spécifiques module 28** :
- **Pure typing refactor** : aucun changement comportemental runtime.
  Tests existants 1230 doivent rester verts **sans modification logique**
  (juste imports + annotations type changés).
- **Pas d'audit follow-up obligatoire** (pas un refactor low-level
  comme module 27 — c'est cosmetic typing).

---

## 9. Interdits stricts

- ❌ Modif comportement runtime (raise messages identiques).
- ❌ Modif signatures publiques (juste type annotations).
- ❌ Modif schema SQL / dataclasses fields.
- ❌ Modif `dashboard/endpoints/*` (DEC-025/026) sauf imports.
- ❌ Modif `cli.py` (DEC-027 registration intacte).
- ❌ Modif templates Jinja2 (DEC-026).
- ❌ Modif tests fonctionnels existants (juste imports si Literal local
  remplacé).
- ❌ Nouvelle dépendance Python.
- ❌ `git push` (GF-1).

---

## 10. Pre-flight Round 2 (avant écriture code)

Trader doit en Round 2 :

1. Confirmer HEAD = `b71e67f` (Trader Round 3 module 27 ACCEPTANCE) ou plus récent.
2. **Grep #4-bis impératif** sur :
   - `Literal\[.*PAPER_TRADING` cross-modules pour identifier tous les
     supersets locaux à unifier.
   - `state/types.py` n'existe pas encore (création NEW).
   - `state/__init__.py` `__all__` re-exports actuels (cohérence DEC-017).
   - `get_args` import (typing module Python 3.8+).
   - `typing.TypeAlias` import (Python 3.10+).
   - Validations raise PILOT/AUTONOMOUS exhaustives (5 call-sites attendus).
3. Répondre aux 6 OM-Q1..6.
4. Estimer effort (S 3-5h annoncé).
5. Signaler tout écart.

### Format Round 2 attendu

```
=== Round 2 — Pre-code review brief_operating_mode_alignment_v1_0.md ===

§1 HEAD pré-code : <hash>
§2 Pre-flight grep #4-bis :
   - Literal[...] supersets locaux : <liste exhaustive>
   - state/types.py NEW : <confirmé inexistant>
   - state/__init__.py re-exports : <vérifié>
   - typing.TypeAlias / get_args API : <vérifié>
   - Validations raise refused modes : <liste 5 call-sites>
§3 Réponses OM-Q1..6 : <agree / contre-prop / RFC>
§4 API à modifier : <liste fichiers>
§5 Effort estimé : <S/M/L + heures>
§6 Écarts design↔réalité : <0 ou liste>
§7 Verdict : READY / BLOQUÉ / RFC
```

---

## 11. Livrable Round 3

### Code
- `src/trader_bot/state/types.py` (NEW ~30-50 lignes).
- `src/trader_bot/state/__init__.py` (extension re-exports +2-3 lignes).
- `src/trader_bot/state/persistence.py` (refactor typing).
- `src/trader_bot/dashboard/app.py` (refactor typing).
- `src/trader_bot/dashboard/main.py` (refactor typing).
- `src/trader_bot/safety/kill_switches.py` (refactor typing).
- `src/trader_bot/broker/ib_paper.py` (refactor typing).

### Tests
- `tests/state/test_types.py` (NEW ~50-80 lignes, 5-8 tests OM1-OM6).
- Tests existants : 0 modification fonctionnelle (juste imports si
  Literal local mock remplacé).
- Coverage ≥ 100 % maintenu sur tous les modules touchés.

### Bridge
Append `bridge/inbox-strategist.md` avec verdict + coverage.

### Commits (3-5 séparés)

```
feat(state): add OperatingMode TypeAlias central + 4 frozenset constants
refactor(state): use central OperatingMode in persistence.py
refactor(dashboard): use central OperatingMode in app.py + main.py
refactor(safety): use central OperatingMode in kill_switches.py
refactor(broker): use central OperatingMode in ib_paper.py
test(state): cover OM1-OM6 + 5-8 type alias tests
trader: report module 28 OperatingMode alignment ACCEPTANCE READY
```

---

## 12. Effort estimé

**S (3-5h)** :
- `state/types.py` NEW + frozensets : 0.5h
- Migration 5 modules call-sites typing : 1.5-2h
- Tests `test_types.py` OM1-OM6 : 0.5-1h
- `state/__init__.py` re-exports + lint + mypy + commits : 0.5h
- (Pas d'audit follow-up — pure typing refactor)

Plan Phase 6+ §2 estime S (3-5h). Cohérent.

---

## 13. Note méta — Module 28 = 2ème et DERNIER module core Phase 6+

Module 28 livraison + DEC-029 acceptance → **PHASE 6+ CLOSE STRUCTURELLE**.

Path critique post-DEC-029 :
1. ✅ Module 27 thread-safety (DEC-028)
2. ⏳ Module 28 OperatingMode alignment (**ce brief**)
3. Mini-handoff Phase 6+ close + tag candidat `v1.3.0-phase-6-thread-safe-aligned`
4. Jean-Yves push + tag (terminal local GF-1)
5. 🎉 PHASE 6+ CLOSE
6. 🚀 GO paper trading effectif 6-8 sem août-septembre 2026

Module 29 univers mid-cap growth (IDEA-025) reste **reporté
post-paper-trading observations**. Hors scope Phase 6+ immédiate.

---

*Brief implémentation module 28 (`OperatingMode` Literal alignment
cross-modules) v1.0 rédigé par Claude Strategist le 2026-05-14 post-DEC-028
module 27 thread-safety. **2ème et dernier brief implémentation Phase
6+ pré-PILOT.** Discipline non-overlap : Trader Round 2 pre-code review
puis Strategist mini-directives R3-D inline ou GO Round 3 direct puis
Round 3 implémentation (pas d'audit follow-up requis — pure typing
refactor). Pattern Phase 3b/4/4bis/5/6 reproduit (47 cycles
bidirectionnels cumulés).*
