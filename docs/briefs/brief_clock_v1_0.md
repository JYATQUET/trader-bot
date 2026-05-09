# Brief implémentation — `backtest/clock.py` (v1.0)

**Module** : `backtest/clock.py`
**Phase** : 3b — module 10 (orchestration temporelle, partie 1/2)
**Source spec** : `phase_3b_module_10_round_1.md` + `phase_3b_module_10_round_2.md` + `backtest_engine_design.md` §5.1 + `state_machine_design.md` §4.1
**Source design** : ce brief
**Tests cibles** : `tests/backtest/test_clock.py`
**Coverage cible** : ≥ 90 %
**Dépendances code** :
- `strategy/types.py` — Protocol `Clock` existant (à étendre additivement, R2-1)
- stdlib uniquement (`datetime`, `bisect`, `collections.abc`)
**Pas de dépendance sur** : `pandas`, `loguru`, modules `data/*`, modules `strategy/*` (autres que types.py), modules `backtest/*` (autres que clock.py lui-même)
**Auteurs spec** : Claude Strategist + Jean-Yves
**Date lock v1.0** : 4 mai 2026
**Path cible repo** : `dev/trader-bot/docs/briefs/brief_clock_v1_0.md`

---

## 1. Objectif

Implémenter une horloge calendaire concrète des jours de bourse pour le backtest engine. La classe `Clock` encapsule un set immutable de `trading_dates` et expose 4 méthodes utilitaires consommées par le runner module 11 et les modules stratégie 7 (corporate_actions) et autres.

**Contrats** :

1. `Clock` est construit une fois en début de backtest depuis `data_feeder.trading_dates()` (cf pseudo-code design §3.1) et reste **immutable** pour toute la durée du run.
2. `Clock` implémente le Protocol `Clock` défini dans `strategy/types.py` (post-`aeb5213`), avec **extension additive non-breaking** des 2 méthodes existantes (`previous_trading_day`, `next_trading_day`) par 2 méthodes utilitaires (`is_friday`, `is_trading_day`).
3. **Module pur** : zéro import `logging`, zéro I/O, zéro mutation post-init.
4. **Performance** : O(1) pour `is_friday` / `is_trading_day` (frozenset lookup), O(log N) pour `previous_trading_day` / `next_trading_day` (bisect sur tuple trié).
5. **Validation ctor stricte** : `trading_dates` non-vide, dédupliqué, tous lundi-vendredi (pas de weekend), ordre indifférent en input (tri appliqué en interne).
6. **Bornes** : `previous_trading_day(d)` lève `KeyError` si `d <= trading_dates[0]`. `next_trading_day(d)` lève `KeyError` si `d >= trading_dates[-1]`. Cohérent avec signature Protocol `-> date` (pas Optional). Caller garantit ne pas hit ces bornes en pratique.
7. **Reproductibilité** : même `trading_dates` input → même `Clock` (déterministe, B6.1).

---

## 2. Décisions verrouillées (CLK-1 → CLK-8)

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

### 3.1 Extension Protocol `strategy/types.py` (R2-1)

```python
# Édition additive de strategy/types.py — extension non-breaking
# Position : à côté du Protocol Clock existant (post-aeb5213)

class Clock(Protocol):
    """Trading-day calendar interface.
    
    Concrete implementation lives in `backtest/clock.py`.
    """
    
    # Existing (post-aeb5213) — UNCHANGED signatures
    def previous_trading_day(self, day: date) -> date: ...
    def next_trading_day(self, day: date) -> date: ...
    
    # NEW Round 2 R2-1 — additive, non-breaking
    def is_friday(self, day: date) -> bool: ...
    def is_trading_day(self, day: date) -> bool: ...
```

**Action #4-bis Round 3** : grep agent confirme aucun call site existant (module 7 production + tests) ne casse avec extension additive. Extension non-breaking par construction (les 2 nouvelles méthodes ne contraignent pas le Protocol existant), mais validation mypy / runtime à exécuter.

### 3.2 Classe concrète `backtest/clock.py`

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
        # 1. De-duplicate + sort
        unique_sorted = tuple(sorted(set(trading_dates)))
        
        # 2. Validation : non-empty
        if not unique_sorted:
            raise ValueError("trading_dates must be non-empty")
        
        # 3. Validation : all weekdays
        for d in unique_sorted:
            if d.weekday() >= 5:                     # 5=Saturday, 6=Sunday
                raise ValueError(
                    f"trading_dates must contain only weekdays (Mon-Fri), "
                    f"got {d} ({d.strftime('%A')})"
                )
        
        # 4. Store immutable
        # Note: __slots__ + tuple/frozenset = effective immutability post-init.
        # `object.__setattr__` is used because `__slots__` does not interact
        # with frozen=True dataclass; we manage immutability manually.
        object.__setattr__(self, "trading_dates", unique_sorted)
        object.__setattr__(
            self, "_fridays",
            frozenset(d for d in unique_sorted if d.weekday() == 4),
        )
        object.__setattr__(
            self, "_trading_set", frozenset(unique_sorted),
        )
    
    def is_friday(self, day: date) -> bool:
        """O(1). True iff day is a trading day AND day.weekday() == 4.
        
        Convention spec design §5.1: "vrai vendredi de bourse, pas vendredi férié".
        Returns False for any non-trading-day, even if it falls on a Friday weekday.
        """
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

**Notes implémentation** :

- `__slots__` + `object.__setattr__` au ctor : immutabilité runtime sans dépendance à `dataclass(frozen=True)`. Pattern cohérent avec types Phase 3b mais adapté au cas "classe avec méthodes" (vs dataclass pure).
- `bisect_left` pour `previous_trading_day` : trouve l'index où insérer `day` à gauche. Si `day` est dans `trading_dates`, `idx` pointe sur lui → `idx - 1` = previous strict. Si `day` n'est pas dans, `idx` pointe sur le suivant → `idx - 1` = previous strict. Correct dans les 2 cas.
- `bisect_right` pour `next_trading_day` : trouve l'index où insérer `day` à droite. Si `day` est dans, `idx` pointe sur le suivant → next strict. Si `day` n'est pas dans, `idx` pointe sur le suivant → next strict. Correct dans les 2 cas.

---

## 4. Cas extrêmes documentés (DC1-DC10)

Description **symbolique** des fixtures (engagement #1). L'agent construit les setups numériques.

| ID | Description symbolique | Outcome attendu |
|---|---|---|
| **DC1** | Ctor nominal : 5 trading days consécutifs lundi-vendredi | `clock.trading_dates` length 5, sorted asc, `is_friday(vendredi)` True |
| **DC2** | Ctor avec dates dupliquées | Dédupliquées, length unique |
| **DC3** | Ctor avec dates non-triées (vendredi, lundi, mardi) | Triées asc en interne |
| **DC4** | Ctor avec date weekend (samedi) | `ValueError` levée, message mentionne le jour |
| **DC5** | Ctor avec dimanche dans trading_dates | `ValueError` |
| **DC6** | Ctor avec liste vide | `ValueError` "must be non-empty" |
| **DC7** | `is_friday(vrai vendredi de bourse)` | `True` |
| **DC8** | `is_friday(samedi ou dimanche)` | `False` |
| **DC9** | `is_friday(vendredi férié US, ex Good Friday)` — pas dans trading_dates | `False` (cohérent spec §5.1 "vrai vendredi de bourse, pas vendredi férié") |
| **DC10** | `is_friday(jeudi)` | `False` (weekday() == 3, pas 4) |
| **DC11** | `is_trading_day(date dans trading_dates)` | `True` |
| **DC12** | `is_trading_day(date hors trading_dates)` | `False` |
| **DC13** | `previous_trading_day(date_milieu)` | Dernier trading day strict avant |
| **DC14** | `previous_trading_day(date_dans_trading_dates)` | Trading day juste avant celui-ci (strict) |
| **DC15** | `previous_trading_day(trading_dates[0])` | `KeyError` |
| **DC16** | `previous_trading_day(date < trading_dates[0])` | `KeyError` |
| **DC17** | `next_trading_day(date_milieu)` | Premier trading day strict après |
| **DC18** | `next_trading_day(date_dans_trading_dates)` | Trading day juste après celui-ci (strict) |
| **DC19** | `next_trading_day(trading_dates[-1])` | `KeyError` |
| **DC20** | `next_trading_day(date > trading_dates[-1])` | `KeyError` |
| **DC21** | Mutabilité : tentative `clock.trading_dates = (...)` | `AttributeError` (slots) |
| **DC22** | Tuple immutability : tentative `clock.trading_dates[0] = date(...)` | `TypeError` (tuple immutable) |

---

## 5. Tests requis

### 5.1 Fichier `tests/backtest/test_clock.py`

Coverage cible ≥ 90 %.

### 5.2 Plan de tests (15-20 tests)

#### Section 1 — Ctor validation (5-6 tests)

1. **Test ctor nominal** : 5 dates lundi-vendredi → `clock.trading_dates` length 5, sorted asc
2. **Test ctor avec doublons** : input avec doublons → dédupliqués
3. **Test ctor non-trié** : input vendredi-lundi-mardi → trié asc en interne
4. **Test ctor reject samedi** : `ValueError` levée, message mentionne le samedi
5. **Test ctor reject dimanche** : `ValueError` levée
6. **Test ctor reject empty** : input `[]` ou `set()` → `ValueError` "must be non-empty"

#### Section 2 — `is_friday` (3-4 tests)

7. **Test is_friday vendredi nominal** : True
8. **Test is_friday non-vendredi** : lundi/mardi/mercredi/jeudi → False
9. **Test is_friday vendredi férié** : vendredi pas dans trading_dates → False (cohérent spec §5.1)
10. **Test is_friday samedi** : False (week-end pas dans trading_dates par construction, mais double-check)

#### Section 3 — `is_trading_day` (2 tests)

11. **Test is_trading_day positif** : date dans trading_dates → True
12. **Test is_trading_day négatif** : date hors trading_dates → False

#### Section 4 — `previous_trading_day` (3-4 tests)

13. **Test previous nominal milieu** : `previous_trading_day(milieu)` → trading_day juste avant
14. **Test previous strict sur date dans set** : `previous_trading_day(d in trading_dates)` → strict avant (pas d lui-même)
15. **Test previous KeyError sur première date** : `previous_trading_day(trading_dates[0])` → `KeyError`
16. **Test previous KeyError sur date < min** : `previous_trading_day(date < trading_dates[0])` → `KeyError`

#### Section 5 — `next_trading_day` (3-4 tests)

17. **Test next nominal milieu** : `next_trading_day(milieu)` → trading_day juste après
18. **Test next strict sur date dans set** : `next_trading_day(d in trading_dates)` → strict après (pas d lui-même)
19. **Test next KeyError sur dernière date** : `next_trading_day(trading_dates[-1])` → `KeyError`
20. **Test next KeyError sur date > max** : `next_trading_day(date > trading_dates[-1])` → `KeyError`

#### Section 6 — Protocol satisfaction & immutability (1-2 tests, structurels)

21. **Test Clock satisfies types.Clock Protocol** : `isinstance(clock, types.Clock)` ou check par typing.runtime_checkable / mypy assertion
22. **Test immutability** : tentative mutation `clock.trading_dates = (...)` → `AttributeError` (slots) ; tentative mutation tuple item → `TypeError`

**Total** : ~20 tests. Marge confortable vs cible 12-18 si nécessaire on ajoute :
- Test perf O(log N) (assertion temps < seuil sur set de 1260 dates)
- Test integration runtime : `Clock(data_feeder.trading_dates())` puis usage dans pseudo-code runner step 1

### 5.3 Fixtures factories

Aucune fixture complexe nécessaire. Helpers locaux dans le fichier de test :

```python
# tests/backtest/test_clock.py

from datetime import date, timedelta

def make_workdays(start: date, n: int) -> list[date]:
    """Generate n consecutive weekdays starting from start (skipping weekends)."""
    result = []
    d = start
    while len(result) < n:
        if d.weekday() < 5:
            result.append(d)
        d = d + timedelta(days=1)
    return result
```

---

## 6. YAML / Config Pydantic

**Aucun.** Le `Clock` ne consomme aucun paramètre configurable. Tous les paramètres viennent en runtime (les `trading_dates` injectées par DataFeeder).

---

## 7. Critères d'acceptation revue stratège

- [ ] CLK-1 à CLK-8 implémentés conformément
- [ ] Protocol `Clock` étendu dans `strategy/types.py` (additif, non-breaking) avec `is_friday` + `is_trading_day`
- [ ] `Clock` concrète dans `backtest/clock.py` implémente le Protocol étendu
- [ ] `__slots__ = ("trading_dates", "_fridays", "_trading_set")` strict
- [ ] Ctor valide non-vide + tous weekdays, lève `ValueError` sinon
- [ ] `previous_trading_day` / `next_trading_day` lèvent `KeyError` aux bornes
- [ ] Aucun import `logging`, `pandas`, `numpy`, modules `data/*`, modules `strategy/*` (sauf types.py Protocol)
- [ ] `bisect_left` / `bisect_right` utilisés pour O(log N)
- [ ] `frozenset` pour `_fridays` et `_trading_set`
- [ ] 20 tests présents et verts (cible 12-18, marge OK)
- [ ] 476 tests Phase 3b modules 1-9 + Phase 1 toujours verts (zéro régression cumulé)
- [ ] Coverage `clock.py` ≥ 90 %
- [ ] Module 7 (corporate_actions) tests existants toujours verts (Protocol Clock extension non-breaking validée)
- [ ] `ruff check` propre (lowercase, INV-1 immutability)
- [ ] Naming Python lowercase strict (cohérent Phase 3b §6 conventions)

---

## 8. Glossaire types

| Type | Origine | Rôle dans `clock.py` |
|---|---|---|
| `Clock` (Protocol) | Existant (`types.py` post-`aeb5213`), étendu Round 2 R2-1 | Interface implémentée par classe concrète |
| `Clock` (classe concrète) | NOUVEAU (`backtest/clock.py`) | Implémentation Phase 3 du Protocol |
| `date` | stdlib `datetime` | Type des trading days et arguments méthodes |
| `Iterable[date]` | stdlib `collections.abc` | Type ctor argument |
| `tuple[date, ...]` | stdlib | Type `trading_dates` exposé public |
| `frozenset[date]` | stdlib | Type `_fridays`, `_trading_set` (lookup O(1)) |

Aucun import depuis `pandas`, `data/*`, `strategy/*` (autre que types.py Protocol), `backtest/*` (autres modules).

---

## 9. Notes de relecture (engagements #4, #4-bis)

### Engagement #4 — Cohérence interne brief v1.0

**Vérification signature ↔ pseudo-code §3.2** :
- `__init__(self, trading_dates: Iterable[date]) -> None` : ✓
- `is_friday(self, day: date) -> bool` : ✓
- `is_trading_day(self, day: date) -> bool` : ✓
- `previous_trading_day(self, day: date) -> date` : ✓ (raises `KeyError` documented)
- `next_trading_day(self, day: date) -> date` : ✓ (raises `KeyError` documented)

**Vérification critères d'acceptation §7 ↔ décisions §2** : 1-1 mapping, OK.

**Vérification glossaire §8 ↔ imports §3.2** : OK (stdlib uniquement).

### Engagement #4-bis — Pre-code review agent (Round 3)

**Surfaces à grep avant code** :

1. **Surface Protocol `Clock` actuel** (`strategy/types.py` post-`aeb5213`) : confirmer signatures exactes des 2 méthodes existantes (`previous_trading_day`, `next_trading_day`). Confirmer Protocol décoré `@runtime_checkable` ou non. Confirmer position dans le fichier (proximité avec autres types Protocol).

2. **Call sites Protocol Clock** : grep sur `clock.previous_trading_day` / `clock.next_trading_day` dans tout le code source + tests pour confirmer qu'aucun call site ne casse avec extension additive (les 2 nouvelles méthodes ne devraient rien casser, mais validation runtime).

3. **Tests fixtures `make_clock(holidays)`** (mentionnées dans `phase_3b_module_7_round_2.md`) : confirmer la fixture existe dans `tests/strategy/conftest.py` (ou fichier équivalent). Si oui, confirmer son comportement et l'aligner avec le `Clock` concret produit module 10. Si la fixture utilise un mock minimal qui ne couvre que les 2 méthodes existantes du Protocol, l'étendre avec `is_friday` / `is_trading_day` (extension cohérente).

**Si conflits surfacés** : amendement éditorial brief v1.0 → v1.1 (pattern Phase 3b).

---

## 10. Prochaine étape

### Cycle implémentation agent (Round 3 post grep #4-bis)

1. Agent grep les 5 fichiers data layer + Protocol Clock + call sites + fixtures tests
2. Agent surface 0-3 conflits brief↔code (estimation, ratio cohérent modules 6-9)
3. Stratège arbitre conflits (option A pattern systématique Phase 3b : fidélité au code livré)
4. Brief v1.0 amendé v1.1 si conflits
5. Agent implémente `backtest/clock.py` + extension Protocol `types.py` + tests
6. Agent fait passer `pytest` + `ruff check` + check Protocol satisfaction
7. Agent commit (1 commit `module 10 part 1: backtest/clock.py + types.Clock extension`)
8. Stratège revue + acceptance ✓

### Estimation effort

- Agent : 2-4 heures (module mineur, 12-22 tests, no logique métier complexe)
- Stratège : 30-60 min revue + acceptance
- Cumul Round 3 part 1 : 1 demi-journée

### Cible livraison Clock

- Tests verts cumul Phase 3b : **476 baseline + 20 (clock) + 25 (data_feeder, partie 2/2)** = ~520
- Coverage `clock.py` ≥ 90 %
- HEAD commit Clock livré (module 10 partie 1/2)
- Module 7 (corporate_actions) tests existants toujours verts (validation extension Protocol non-breaking)

---

*Brief v1.0 généré conjointement par Claude Strategist et Jean-Yves le 4 mai 2026. Décisions CLK-1 à CLK-8 lockées Round 1 + Round 2. Pre-code review #4-bis attendu Round 3 (3 surfaces grep). Brief v1.1 amendé post-livraison si conflits surfacés (pattern Phase 3b validé 4×).*
