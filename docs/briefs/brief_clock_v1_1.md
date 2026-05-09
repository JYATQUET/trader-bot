# Brief implémentation — `backtest/clock.py` (v1.1)

**Module** : `backtest/clock.py`
**Phase** : 3b — module 10 (orchestration temporelle, partie 1/2)
**Source spec** : `phase_3b_module_10_round_1.md` + `phase_3b_module_10_round_2.md` + `backtest_engine_design.md` §5.1 + `state_machine_design.md` §4.1
**Source design** : ce brief
**Tests cibles** : `tests/backtest/test_clock.py` + extension `tests/strategy/test_corporate_actions.py` (`_StubClock` étendu)
**Coverage cible** : ≥ 90 %
**Dépendances code** :
- `strategy/types.py` — Protocol `Clock` existant (à étendre additivement R2-1 + décorer `@runtime_checkable` B-1)
- stdlib uniquement (`datetime`, `bisect`, `collections.abc`, `typing.runtime_checkable`)
**Pas de dépendance sur** : `pandas`, `loguru`, modules `data/*`, modules `strategy/*` (autres que types.py), modules `backtest/*` (autres que clock.py lui-même)
**Auteurs spec** : Claude Strategist + Jean-Yves
**Date lock v1.0** : 4 mai 2026
**Date amendement v1.1** : 4 mai 2026 (corrections post pre-code review #4-bis)
**Path cible repo** : `dev/trader-bot/docs/briefs/brief_clock_v1_1.md`

---

## Changelog v1.0 → v1.1

Corrections éditoriales appliquées suite à 2 conflits brief↔code surfacés par l'agent en pre-code (procédure `workflow_phase_3b.md` — dérive bloquée). Aucune décision CLK-1 à CLK-8 ou R2-1 modifiée. Le code livré suivra la v1.1.

1. **B-1 Protocol `Clock` non décoré `@runtime_checkable`** : Le code livré `strategy/types.py:564` définit `class Clock(Protocol):` sans décorateur. Le test 21 du brief v1.0 §5.2 (`isinstance(clock, types.Clock)`) lèverait `TypeError`. **Option a (recommandée agent + retenue)** : décorer le Protocol étendu avec `@runtime_checkable`. Additif, non-breaking pour module 7 (qui n'utilise que duck-typing dans `corporate_actions.py:169`). Permet vrais tests d'isinstance.

2. **B-2 `_StubClock` existant tests module 7 ne couvre que 2 méthodes** : `tests/strategy/test_corporate_actions.py:131-156` définit un stub avec `previous_trading_day` + `next_trading_day` uniquement. Avec extension Protocol R2-1 + `@runtime_checkable` B-1, `isinstance(make_clock(), Clock)` retournerait False. Module 7 runtime tests passent (duck-typing OK), mais incohérence Protocol étendu. **Option α (recommandée agent + retenue)** : étendre `_StubClock` avec `is_friday(day)` + `is_trading_day(day)`. ~10 lignes additionnelles. Aucune régression module 7.

Ces corrections sont **éditoriales uniquement** : aucune décision CLK-1 à CLK-8 ou R2-1 modifiée, aucun changement sémantique. Le brief v1.1 est le source de référence pour l'implémentation.

**Note méta** : la v1.0 avait été rédigée en assumant que le Protocol `Clock` actuel était déjà décoré `@runtime_checkable` (test 21 §5.2 implicite) et qu'il n'y avait pas de fixture stub existante à amender. L'engagement #4-bis a permis de surfacer ces 2 surfaces en pre-code, conformément à son intent.

---

## 1. Objectif

Implémenter une horloge calendaire concrète des jours de bourse pour le backtest engine. La classe `Clock` encapsule un set immutable de `trading_dates` et expose 4 méthodes utilitaires consommées par le runner module 11 et les modules stratégie 7 (corporate_actions) et autres.

**Contrats** :

1. `Clock` est construit une fois en début de backtest depuis `data_feeder.trading_dates()` (cf pseudo-code design §3.1) et reste **immutable** pour toute la durée du run.
2. `Clock` implémente le Protocol `Clock` défini dans `strategy/types.py` (post-`aeb5213`), avec **extension additive non-breaking** des 2 méthodes existantes (`previous_trading_day`, `next_trading_day`) par 2 méthodes utilitaires (`is_friday`, `is_trading_day`), **et décoration `@runtime_checkable`** (B-1 amendé v1.1).
3. **Module pur** : zéro import `logging`, zéro I/O, zéro mutation post-init.
4. **Performance** : O(1) pour `is_friday` / `is_trading_day` (frozenset lookup), O(log N) pour `previous_trading_day` / `next_trading_day` (bisect sur tuple trié).
5. **Validation ctor stricte** : `trading_dates` non-vide, dédupliqué, tous lundi-vendredi (pas de weekend), ordre indifférent en input (tri appliqué en interne).
6. **Bornes** : `previous_trading_day(d)` lève `KeyError` si `d <= trading_dates[0]`. `next_trading_day(d)` lève `KeyError` si `d >= trading_dates[-1]`. Cohérent avec signature Protocol `-> date` (pas Optional). Caller garantit ne pas hit ces bornes en pratique.
7. **Reproductibilité** : même `trading_dates` input → même `Clock` (déterministe, B6.1).
8. **Cohérence stub tests module 7** : `_StubClock` dans `tests/strategy/test_corporate_actions.py` étendu avec `is_friday` + `is_trading_day` (B-2 amendé v1.1).

---

## 2. Décisions verrouillées (CLK-1 → CLK-8)

(inchangées v1.0)

| ID | Décision | Justification |
|---|---|---|
| **CLK-1** | Classe concrète `Clock` implémentant le Protocol `Clock` de `strategy/types.py` (extension additive R2-1) | Cohérence Phase 3b. Protocol existant inchangé sur les 2 signatures core. |
| **CLK-2** | 4 méthodes publiques : `is_friday`, `is_trading_day`, `previous_trading_day`, `next_trading_day`. Pas plus | Cible besoin runner step 3 (`is_friday`) + module 7 (`previous_trading_day` / `next_trading_day`). `add_trading_days`, `last_trading_day_of_week` reportés (IDEA-018, IDEA-019). |
| **CLK-3** | `trading_dates: tuple[date, ...]` immutable, exposé en attribut public | Cohérent INV-1 pattern Phase 3b. `tuple` empêche mutation accidentelle par caller. |
| **CLK-4** | Précomputation `_fridays: frozenset[date]` + `_trading_set: frozenset[date]` au ctor | O(1) lookup. Coût RAM négligeable (~1.2k dates × ~30 bytes = 36 KB). |
| **CLK-5** | `previous_trading_day(d)` / `next_trading_day(d)` lèvent `KeyError` aux bornes | Cohérent Protocol `-> date` (signature stable post-`aeb5213`). Caller garantit non-hit en pratique (runner itère `clock.trading_dates` post warm-up). |
| **CLK-6** | Ctor valide : non-vide + tous weekdays (lundi-vendredi). Lève `ValueError` sinon | Strict, attrape early errors (cache pollué). Pas de samedi/dimanche dans trading_dates par construction. |
| **CLK-7** | Module 100 % pur : zéro import `logging`, zéro I/O | Cohérent M10-Q3 Round 1. Tests fast, déterministes. |
| **CLK-8** | Recherche binaire `bisect_left` / `bisect_right` sur `trading_dates` triées | O(log N), sans dépendance externe (stdlib `bisect`). |

---

## 3. Surface API

### 3.1 Extension Protocol `strategy/types.py` (R2-1, amendé v1.1 B-1)

```python
# Édition additive de strategy/types.py — extension non-breaking
# Position : à côté du Protocol Clock existant (post-aeb5213)
# Amendement v1.1 : ajout décorateur @runtime_checkable (B-1)

from typing import Protocol, runtime_checkable

@runtime_checkable               # ← NEW v1.1 B-1 Option a
class Clock(Protocol):
    """Trading-day calendar interface.
    
    Concrete implementation lives in `backtest/clock.py`.
    Decorated with @runtime_checkable to support isinstance(...) checks
    in tests and runtime validation.
    """
    
    # Existing (post-aeb5213) — UNCHANGED signatures
    def previous_trading_day(self, day: date) -> date: ...
    def next_trading_day(self, day: date) -> date: ...
    
    # NEW Round 2 R2-1 — additive, non-breaking
    def is_friday(self, day: date) -> bool: ...
    def is_trading_day(self, day: date) -> bool: ...
```

**Justification décorateur `@runtime_checkable` (B-1)** :
- Permet `isinstance(clock, Clock)` au runtime (consommé par test 21 §5.2)
- Additif non-breaking : module 7 (`corporate_actions.py:169`) n'utilise que duck-typing `clock.previous_trading_day(...)` → comportement runtime inchangé
- Pattern standard `typing` pour Protocols destinés à isinstance checks

### 3.2 Classe concrète `backtest/clock.py`

(inchangée v1.0)

```python
"""Trading-day calendar for backtest runs.

Implements the `Clock` Protocol defined in `strategy/types.py`.
Built once at backtest setup, immutable thereafter.

No I/O, no logging, no pandas. Stdlib only.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections.abc import Iterable
from datetime import date


class Clock:
    """Trading-day calendar.
    
    Construction:
        clock = Clock(data_feeder.trading_dates())
    
    Usage:
        if clock.is_friday(today):
            # weekly close logic
            ...
        prev = clock.previous_trading_day(today)  # raises KeyError on bound
    
    Invariants:
    - trading_dates is non-empty after ctor
    - trading_dates contains only weekdays (Monday-Friday)
    - trading_dates is sorted ascending and de-duplicated
    - trading_dates is exposed as immutable tuple
    """
    
    __slots__ = ("trading_dates", "_fridays", "_trading_set")
    
    trading_dates: tuple[date, ...]
    _fridays: frozenset[date]
    _trading_set: frozenset[date]
    
    def __init__(self, trading_dates: Iterable[date]) -> None:
        """Build a Clock from a set of trading dates.
        
        Args:
            trading_dates: iterable of trading dates (any ordering, may contain
                          duplicates which are de-duplicated). All dates must be
                          weekdays (Monday-Friday).
        
        Raises:
            ValueError: if trading_dates is empty after de-duplication, or if
                       any date is a weekend (Saturday/Sunday).
        """
        unique_sorted = tuple(sorted(set(trading_dates)))
        
        if not unique_sorted:
            raise ValueError("trading_dates must be non-empty")
        
        for d in unique_sorted:
            if d.weekday() >= 5:
                raise ValueError(
                    f"trading_dates must contain only weekdays (Mon-Fri), "
                    f"got {d} ({d.strftime('%A')})"
                )
        
        object.__setattr__(self, "trading_dates", unique_sorted)
        object.__setattr__(
            self, "_fridays",
            frozenset(d for d in unique_sorted if d.weekday() == 4),
        )
        object.__setattr__(
            self, "_trading_set", frozenset(unique_sorted),
        )
    
    def is_friday(self, day: date) -> bool:
        """O(1). True iff day is a trading day AND day.weekday() == 4."""
        return day in self._fridays
    
    def is_trading_day(self, day: date) -> bool:
        """O(1). True iff day in trading_dates."""
        return day in self._trading_set
    
    def previous_trading_day(self, day: date) -> date:
        """O(log N). Most recent trading day strictly before `day`.
        
        Raises:
            KeyError: if day <= trading_dates[0] (no previous day exists).
        """
        idx = bisect_left(self.trading_dates, day)
        if idx == 0:
            raise KeyError(
                f"No trading day strictly before {day} "
                f"(earliest known: {self.trading_dates[0]})"
            )
        return self.trading_dates[idx - 1]
    
    def next_trading_day(self, day: date) -> date:
        """O(log N). Earliest trading day strictly after `day`.
        
        Raises:
            KeyError: if day >= trading_dates[-1] (no next day exists).
        """
        idx = bisect_right(self.trading_dates, day)
        if idx == len(self.trading_dates):
            raise KeyError(
                f"No trading day strictly after {day} "
                f"(latest known: {self.trading_dates[-1]})"
            )
        return self.trading_dates[idx]
```

### 3.3 Extension `_StubClock` tests module 7 (B-2 amendé v1.1)

**Édition additive de `tests/strategy/test_corporate_actions.py`** (lignes 131-156) :

```python
class _StubClock:
    """Implements :class:`Clock` skipping week-ends + supplied holidays.
    
    Amended v1.1 (B-2): extended with is_friday + is_trading_day
    for Protocol consistency post Round 2 extension R2-1.
    """

    def __init__(self, holidays: list[date] | None = None) -> None:
        self._holidays = frozenset(holidays or [])

    def previous_trading_day(self, day: date) -> date:
        # ... existing implementation unchanged ...
        ...

    def next_trading_day(self, day: date) -> date:
        # ... existing implementation unchanged ...
        ...
    
    # NEW v1.1 B-2 Option α — additive, no module 7 regression
    def is_friday(self, day: date) -> bool:
        """True iff day is a Friday weekday AND not a holiday."""
        return day.weekday() == 4 and day not in self._holidays
    
    def is_trading_day(self, day: date) -> bool:
        """True iff day is a weekday AND not a holiday."""
        return day.weekday() < 5 and day not in self._holidays


def make_clock(holidays: list[date] | None = None) -> Clock:
    """Factory for tests, returns a Clock-conforming stub.
    
    Post v1.1: stub satisfies isinstance(make_clock(), Clock) check
    (Protocol decorated @runtime_checkable, B-1).
    """
    return _StubClock(holidays)
```

**Justification (B-2)** :
- Cohérence Protocol étendu : tous les stubs `Clock` couvrent les 4 méthodes
- Aucun call site existant module 7 cassé (le code module 7 n'appelle pas `is_friday` / `is_trading_day`, mais le stub doit être conforme au Protocol pour passer un `isinstance(...)` test)
- Coût implémentation : ~10 lignes, logique simple (weekday check + holiday set)
- Future-proof : si module 11 runner consomme `make_clock()` dans tests integration, les méthodes `is_friday` / `is_trading_day` seront déjà disponibles

---

## 4. Cas extrêmes documentés (DC1-DC22)

(inchangés v1.0)

Description **symbolique** des fixtures (engagement #1). L'agent construit les setups numériques.

[Tableaux DC1-DC22 inchangés — voir brief v1.0 §4]

---

## 5. Tests requis

### 5.1 Fichier `tests/backtest/test_clock.py`

Coverage cible ≥ 90 %.

### 5.2 Plan de tests (15-22 tests)

(inchangés v1.0 sections 1-5)

#### Section 6 — Protocol satisfaction & immutability (1-2 tests, structurels) — amendé v1.1

21. **Test Clock satisfies types.Clock Protocol via isinstance** : `assert isinstance(clock, types.Clock)` — fonctionnel grâce au décorateur `@runtime_checkable` (B-1 amendé v1.1)
22. **Test immutability** : tentative mutation `clock.trading_dates = (...)` → `AttributeError` (slots) ; tentative mutation tuple item → `TypeError`

**Total** : ~22 tests. Marge OK vs cible 12-18.

### 5.3 Tests module 7 corporate_actions — non-régression (post B-2)

**Action agent** : exécuter `pytest tests/strategy/test_corporate_actions.py -v` après extension `_StubClock` pour confirmer **zéro régression** (les 34 tests existants module 7 doivent passer). Cette validation est requise par le workflow Phase 3b post-extension Protocol.

**Bonus optionnel** : ajouter 1-2 tests dans `test_corporate_actions.py` qui assertent `isinstance(make_clock(), Clock)` (preuve runtime de cohérence Protocol). Pas obligatoire mais cohérent v1.1.

### 5.4 Fixtures factories

(inchangées v1.0)

---

## 6. YAML / Config Pydantic

(inchangé v1.0) **Aucun.**

---

## 7. Critères d'acceptation revue stratège (amendés v1.1)

- [ ] CLK-1 à CLK-8 implémentés conformément
- [ ] Protocol `Clock` étendu dans `strategy/types.py` (additif, non-breaking) avec `is_friday` + `is_trading_day`
- [ ] **Protocol `Clock` décoré `@runtime_checkable` (B-1 v1.1)**
- [ ] `Clock` concrète dans `backtest/clock.py` implémente le Protocol étendu
- [ ] **`_StubClock` étendu dans `tests/strategy/test_corporate_actions.py` avec `is_friday` + `is_trading_day` (B-2 v1.1)**
- [ ] `__slots__ = ("trading_dates", "_fridays", "_trading_set")` strict
- [ ] Ctor valide non-vide + tous weekdays, lève `ValueError` sinon
- [ ] `previous_trading_day` / `next_trading_day` lèvent `KeyError` aux bornes
- [ ] Aucun import `logging`, `pandas`, `numpy`, modules `data/*`, modules `strategy/*` (sauf types.py Protocol)
- [ ] `bisect_left` / `bisect_right` utilisés pour O(log N)
- [ ] `frozenset` pour `_fridays` et `_trading_set`
- [ ] 22 tests présents et verts (cible 12-18, marge OK)
- [ ] **Test 21 `isinstance(clock, types.Clock)` passe (B-1 v1.1)**
- [ ] 476 tests Phase 3b modules 1-9 + Phase 1 toujours verts (zéro régression cumulé)
- [ ] **Module 7 corporate_actions tests existants (34 tests) toujours verts post extension `_StubClock` (B-2 v1.1)**
- [ ] Coverage `clock.py` ≥ 90 %
- [ ] `ruff check` propre (lowercase, INV-1 immutability)
- [ ] Naming Python lowercase strict

---

## 8. Glossaire types (amendé v1.1)

| Type | Origine | Rôle dans `clock.py` |
|---|---|---|
| `Clock` (Protocol) | Existant (`types.py` post-`aeb5213`), étendu Round 2 R2-1, **décoré `@runtime_checkable` v1.1 B-1** | Interface implémentée par classe concrète |
| `Clock` (classe concrète) | NOUVEAU (`backtest/clock.py`) | Implémentation Phase 3 du Protocol |
| `_StubClock` | Existant (`tests/strategy/test_corporate_actions.py`), **étendu v1.1 B-2** | Stub pour tests module 7 |
| `date` | stdlib `datetime` | Type des trading days et arguments méthodes |
| `Iterable[date]` | stdlib `collections.abc` | Type ctor argument |
| `tuple[date, ...]` | stdlib | Type `trading_dates` exposé public |
| `frozenset[date]` | stdlib | Type `_fridays`, `_trading_set` (lookup O(1)) |
| `runtime_checkable` | stdlib `typing` | Décorateur Protocol pour isinstance |

Aucun import depuis `pandas`, `data/*`, `strategy/*` (autre que types.py Protocol), `backtest/*` (autres modules).

---

## 9. Notes de relecture (engagements #4, #4-bis)

### Engagement #4 — Cohérence interne brief v1.1

Vérifications signatures ↔ pseudo-code ↔ critères acceptation : OK (mapping 1-1 maintenu post-amendement).

### Engagement #4-bis — Pre-code review agent (executé Round 3)

**Statut** : ✅ Effectué. 2 conflits surfacés (B-1, B-2) sur ce brief Clock. Arbitrage Option a + α retenue. Brief v1.1 amendé.

**Surfaces clean** (pour traçabilité) : Protocol `Clock` existant 2 méthodes signatures conformes R2-1 (extension additive valide).

---

## 10. Prochaine étape

### Cycle implémentation agent (post brief v1.1 + brief data_feeder v1.1)

1. ✅ Pre-code review #4-bis effectué — 5 conflits surfacés (2 sur clock, 3 sur data_feeder), arbitrages locked
2. ✅ Briefs v1.1 amendés (clock + data_feeder)
3. **À faire — Agent implémente** :
   - Extension Protocol `strategy/types.py` (ajout `is_friday`, `is_trading_day`, décoration `@runtime_checkable`)
   - `backtest/clock.py` classe concrète
   - Extension `_StubClock` dans `tests/strategy/test_corporate_actions.py`
   - `tests/backtest/test_clock.py` (~22 tests)
4. Validation : `pytest` cumul Phase 3b verts (cible ~498), `ruff check` propre, coverage ≥ 90 %
5. Module 7 corporate_actions 34 tests existants toujours verts (validation B-2 non-régression)

### Cible livraison Clock (post v1.1)

- Tests verts cumul Phase 3b : **476 baseline + 22 (clock)** = ~498
- Coverage `clock.py` ≥ 90 %
- HEAD commit Clock livré (module 10 partie 1/2)
- Module 7 (corporate_actions) tests existants toujours verts (validation extension Protocol non-breaking + `_StubClock` étendu)

---

*Brief v1.1 généré conjointement par Claude Strategist et Jean-Yves le 4 mai 2026. Décisions CLK-1 à CLK-8 + R2-1 lockées. Pre-code review #4-bis effectué Round 3 → 2 conflits éditoriaux surfacés (B-1 `@runtime_checkable`, B-2 `_StubClock` étendu) → arbitrages Option a + α (pattern Phase 3b). Brief v1.1 = source de référence implémentation.*
