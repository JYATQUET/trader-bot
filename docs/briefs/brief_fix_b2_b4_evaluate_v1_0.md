# Brief implémentation — Fix `_evaluate_b2` + `_evaluate_b4` (v1.0)

**Module** : 35 — Fix b2/b4 logique tightness check (sémantique pré-breakout, pas breakout-inclusif) — lock v1.1.X DEC-001 `strategy/filters.py`
**Phase** : 11 — Fix b2/b4 evaluate + closure boucle Minervini-style
**Source spec** : DEC-037 partial acceptance + diagnostic empirique Trader Agent #2 Round 3 module 34 v1.1 + **Jean-Yves explicit charter approval écrit 2026-05-14 « go B »**
**Tests cibles** : `tests/strategy/test_filters.py` (existant, ext) + tests Minervini-style ciblés
**Coverage cible** : ≥ **100 %** maintenu `strategy/filters.py` (pattern Phase 2-3 DEC-001)
**Dépendances code** :
- `strategy/filters.py` (DEC-001 verrouillé — **REFACTOR autorisé lock v1.1.X Jean-Yves approval écrit « go B »**)
- Tests existants Phase 2-3 (régression 0 obligatoire)
- `scripts/validation_chartiste.py` (DEC-036 module 33 — re-run post-fix obligatoire)

**Auteurs spec** : Claude Strategist + Jean-Yves (explicit charter approval écrit « go B » 2026-05-14)
**Date Round 1** : 2026-05-14 (post-DEC-037 partial bottleneck shift b2/b4)
**HEAD agent attendu** : `818286a` (Strategist DEC-037 partial) ou plus récent

---

## 1. Objectif

**Aligner la logique implémentée `_evaluate_b2` + `_evaluate_b4`
(`strategy/filters.py:431-471`) avec la spec chartiste textbook
SHL-US v1.1** — fix bug confirmé empiriquement par Trader Agent #2
Round 3 module 34 v1.1.

**Constat empirique DEC-037** :
- Pivot detector bug fixed ✅ (DEC-037 module 34 v1.1).
- ADOCIA 2014-09-26 : pivot 18.79€ détecté, b3 + b1 passent.
- **Trade signal toujours NOT_DETECTED** dû à 2ème bug post-fix :

**Bug `_evaluate_b2`** :
- Code current : `last_5_high.iloc[-5:].max()` **INCLUT la breakout candle**
- ADOCIA 2014-09-26 : last_5_high.max() = 39.56€ (breakout candle)
- Comparaison vs `prev_5_high * 1.02` ≈ 17€ → **fail**
- **Sémantique incorrecte** : B2 vérifie tightness consolidation **PRÉ-breakout**,
  pas du breakout candle.

**Bug `_evaluate_b4`** :
- Code current : `daily.tail(5)` **range explose** = 56 % avec breakout dedans
- ADOCIA : 56 % >> 3 % seuil → **fail**
- **Sémantique incorrecte** : B4 vérifie tightness daily micro base
  **PRÉ-breakout**, pas du breakout candle.

**Hypothèse fix** : exclure la breakout candle de la fenêtre tightness
check pour b2 et b4. Implementation precise = Trader Round 2 grep
authoritative pour choisir entre :
- (a) Slice fenêtre `[-5:-1]` au lieu de `[-5:]` (exclut current bar)
- (b) Slice fenêtre `[-6:-1]` (5 bars pré-breakout strict)
- (c) Autre approche identifiée par Trader

**Contrats fondamentaux** :

1. **Modification autorisée `strategy/filters.py`** explicitement
   Jean-Yves approval écrit 2026-05-14 « go B » documenté commit
   acceptance.
2. **0 modification de la SPEC chartiste** SHL-US v1.1 (CLAUDE.md row
   #2 mission).
3. **Fix uniquement logique tightness check b2 + b4** — pas d'autres
   modifications `strategy/filters.py`.
4. **0 régression tests Phase 2-3** sur `tests/strategy/test_filters.py`
   existants.
5. **Re-run module 33 ADOCIA OBLIGATOIRE post-fix** → trade détecté ✅
   sur 2014-09-26 (PH11-D3).
6. **Audit follow-up Trilogy OBLIGATOIRE** pattern Bucket A
   low-level critique (PH11-D4).
7. **Coverage `strategy/filters.py` 100 % maintenu** (pattern Phase 2-3).

---

## 2. Décisions verrouillées

| ID | Décision | Source |
|---|---|---|
| **PH11-D1** | Fix code `strategy/filters.py:431-471` `_evaluate_b2` + `_evaluate_b4` autorisé lock v1.1.X DEC-001 réouvert | Jean-Yves explicit charter approval écrit « go B » 2026-05-14 |
| **PH11-D2** | Sémantique correcte : tightness check **exclut breakout candle** (fenêtre pré-breakout uniquement) | Lock v1.0 ici, basé spec chartiste textbook |
| **PH11-D3** | Re-run module 33 ADOCIA OBLIGATOIRE post-fix — trade détecté ✅ = condition acceptance DEC-038 | Lock v1.0 ici |
| **PH11-D4** | Audit follow-up Trilogy OBLIGATOIRE (pattern Bucket A low-level critique) | Lock v1.0 ici |

---

## 3. Open questions Round 1 (FB-Q1..6)

### FB-Q1 — Approche fix exact `_evaluate_b2`

**Question** : 3 approches possibles pour exclure breakout candle du
window tightness check :

- (a) Slice fenêtre `[-5:-1]` au lieu de `[-5:]` (exclut current bar)
- (b) Slice fenêtre `[-6:-1]` (5 bars pré-breakout strict)
- (c) Autre approche (e.g. paramètre `exclude_current_bar: bool`,
  passage explicite `bars_pre_breakout`)

**Reco Strategist** : Trader Round 2 grep authoritative `filters.py:431-471`
pour identifier la signature actuelle + naming convention + tests
qui valident le comportement. Approche (b) `[-6:-1]` semble la plus
claire sémantiquement (5 bars pré-breakout strict, exclut la breakout
candle reconnue à `[0]` ou `[-1]` selon convention).

### FB-Q2 — Approche fix exact `_evaluate_b4`

**Question** : Idem que FB-Q1 mais pour `_evaluate_b4` (daily micro base).

**Reco Strategist** : Trader Round 2 grep `_evaluate_b4` signature
+ window slicing. Probablement `daily.tail(5)` → `daily.tail(6).head(5)`
ou `daily.iloc[-6:-1]` selon convention.

### FB-Q3 — Tests régression Phase 2-3

**Question** : Tests existants `tests/strategy/test_filters.py` testent
b2/b4 avec quelles fixtures ? Si fixtures actuelles **incluaient** breakout
candle dans window tightness check (le bug actuel) → fixtures à mettre
à jour pour refléter sémantique correcte.

**Reco Strategist** : grep Round 2 authoritative tests b2/b4 existants.
Si tests existants validaient le bug actuel (comportement « inclusif
breakout ») → tests à updates pour valider le comportement correct
(« exclusif breakout »). Ce sont des tests qui encodaient un bug, à
corriger.

### FB-Q4 — Nouveaux tests Minervini-style

**Question** : Nouveaux tests pour valider le fix sur setups
Minervini-style textbook ?

**Reco Strategist** : OUI — tests dédiés `tests/strategy/test_filters_b2_b4_minervini.py` NEW :
- Fixture ADOCIA 2014-09-26 (breakout candle 39.56€ + consolidation
  pré-breakout tight) → b2 = TRUE, b4 = TRUE
- Fixture inverse (no breakout, range large) → b2 = FALSE, b4 = FALSE
- Edge cases : window juste 5 bars exact, window <5 bars, etc.

### FB-Q5 — Re-run module 33 ADOCIA post-fix

**Question** : Verdict attendu ?

**Reco Strategist** :
- Run `python scripts/validation_chartiste.py --ticker ADOC.PA --start 2013-01-01 --end 2014-12-31`
- Output `out/validation_chartiste_adoc_2014_post_b2_b4_fix_<date>/`
- **Verdict attendu** : trade signal détecté ✅ sur **2014-09-26**
  (breakout candle ADOCIA) — c'est la condition acceptance DEC-038
  obligatoire PH11-D3.
- Si NOT_DETECTED post-fix → bug encore résiduel → escalation Strategist
  Round 3-bis.

### FB-Q6 — Effort réel

**Question** : Effort cible Trader anticipé ?

**Reco Strategist** : **S-M (4-7h)** :
- Investigation Round 2 grep `_evaluate_b2` + `_evaluate_b4` signatures
  + tests existants : 0.5-1h
- Fix code window slicing : 1-2h
- Tests régression + nouveaux Minervini-style : 1-2h
- Re-run module 33 ADOCIA : 0.5h
- Audit follow-up sweep 4 axes : 1-1.5h
- Lint + commits granularité : 0.5h

---

## 4. Localisation fichiers

### 4.1 Fichiers modifiés (lock v1.1.X DEC-001 réouvert)

```
src/trader_bot/strategy/filters.py            (FIX b2 + b4 window slicing — ~10-30 lignes)
tests/strategy/test_filters.py                (EXT régression tests + update fixtures si nécessaire)
tests/strategy/test_filters_b2_b4_minervini.py  (NEW ~80-150 lignes, 6-10 tests dédiés)
```

### 4.2 Modifications autorisées explicitement Jean-Yves approval

- `strategy/filters.py:431-471` : fix b2 + b4 window slicing.
- `tests/strategy/test_filters.py` : extension tests + update fixtures
  si elles validaient le bug actuel.
- `tests/strategy/test_filters_b2_b4_minervini.py` : NEW tests Minervini.

### 4.3 Modifications interdites strictes

- ❌ Modif **autres parties** `strategy/filters.py` hors `_evaluate_b2`
  + `_evaluate_b4` window slicing (autres logiques A/B1/B3/C/D
  inchangées).
- ❌ Modif `strategy/pivot.py` (DEC-001 conservé — déjà OK post module 34).
- ❌ Modif `configs/strategy_shl_us_v1.1.yaml` (B2/B4 spec déjà OK,
  seul le code l'implémente mal).
- ❌ Modif autres modules verrouillés DEC-001..037.
- ❌ Resserrement filtres (modification doit ÉLARGIR pour supporter
  spec chartiste textbook).
- ❌ Régression tests Phase 2-3 (0 fail obligatoire).
- ❌ Nouvelle dépendance Python.
- ❌ `git push` (GF-1).

---

## 5. API publique attendue

### 5.1 `strategy/filters.py:431-471` fix exemple

```python
# AVANT (bug — inclut breakout candle)
def _evaluate_b2(...) -> bool:
    last_5_high = weekly_high.iloc[-5:]  # ← inclut breakout candle
    prev_5_high = weekly_high.iloc[-10:-5]
    return last_5_high.max() <= prev_5_high.max() * (1 + tightness_pct)


# APRÈS (fix — exclut breakout candle, sémantique correcte)
def _evaluate_b2(...) -> bool:
    last_5_high = weekly_high.iloc[-6:-1]  # ← exclut breakout candle (last bar)
    prev_5_high = weekly_high.iloc[-11:-6]
    return last_5_high.max() <= prev_5_high.max() * (1 + tightness_pct)
```

**Note** : signature exacte à confirmer Round 2 grep authoritative.
L'idée centrale = la fenêtre tightness check **n'inclut pas la
breakout candle**.

### 5.2 Idem `_evaluate_b4`

```python
# AVANT (bug — inclut breakout candle daily)
def _evaluate_b4(...) -> bool:
    last_5_daily = daily.tail(5)  # ← inclut breakout candle
    return (last_5_daily.high.max() - last_5_daily.low.min()) / pivot <= micro_base_pct


# APRÈS (fix)
def _evaluate_b4(...) -> bool:
    last_5_daily = daily.iloc[-6:-1]  # ← exclut breakout candle
    return (last_5_daily.high.max() - last_5_daily.low.min()) / pivot <= micro_base_pct
```

---

## 6. Cas extrêmes (FB1-FB5) → mapping tests

| ID | Cas | Test attendu |
|---|---|---|
| **FB1** | ADOCIA 2014-09-26 fixture → b2 = TRUE post-fix | `test_fb1_adocia_breakout_b2_passes` |
| **FB2** | ADOCIA 2014-09-26 fixture → b4 = TRUE post-fix | `test_fb2_adocia_breakout_b4_passes` |
| **FB3** | Range large pré-breakout → b2 = FALSE | `test_fb3_wide_pre_breakout_b2_fails` |
| **FB4** | Daily micro base wide → b4 = FALSE | `test_fb4_wide_daily_b4_fails` |
| **FB5** | Window <5 bars edge case | `test_fb5_window_edge_case` |

---

## 7. Tests attendus

### 7.1 Fichiers

```
tests/strategy/test_filters.py               (EXT régression — 0 modif logique, possibly update fixtures)
tests/strategy/test_filters_b2_b4_minervini.py  (NEW ~80-150 lignes, 6-10 tests)
```

### 7.2 Coverage cible

- **`strategy/filters.py`** : **100 %** maintenu.
- **Régression suite** : 1337 → 1345+ PASS attendu (+6-10 tests).

---

## 8. Re-run module 33 ADOCIA post-fix OBLIGATOIRE (PH11-D3)

Acceptance DEC-038 conditionnelle :
- Run `python scripts/validation_chartiste.py --ticker ADOC.PA
  --start 2013-01-01 --end 2014-12-31`.
- Output `out/validation_chartiste_adoc_2014_post_b2_b4_fix_<date>/`.
- **Verdict attendu** : trade signal détecté ✅ sur **2014-09-26**
  (breakout ADOCIA).
- Trade record doit inclure :
  - Entry @ ~39.56€ (breakout candle close)
  - Stop ~17-18€ (sous pivot)
  - Target R1 ~62-65€ (1.5x range pré-breakout) [valeurs indicatives]
  - Phase = BREAKOUT_PENDING ou OPEN
- Si NOT_DETECTED post-fix → bug encore résiduel → escalation Strategist
  Round 3-bis.

---

## 9. Audit follow-up Trilogy OBLIGATOIRE (PH11-D4)

Document `docs/audits/audit_b2_b4_fix.md` (NEW). Sweep 4 axes :
- Axe 1 : régression Phase 2-3 (0 test cassé sur suite existante).
- Axe 2 : Minervini-style breakouts détectés (ADOCIA + 2-3 setups
  supplémentaires si possible — ANET 2024, NVDA 2023, autres
  identifiables).
- Axe 3 : outliers extrêmes / setups non-conformes toujours rejetés
  (pas dégradation qualité signal).
- Axe 4 : intégration B2+B4 avec B1+B3 (cascade complète passe sur
  setups textbook).

DEC-038 acceptance **uniquement post-audit clean Bucket A=0**.

---

## 10. Conventions Phase 11 (héritées + spécifiques)

**Héritées** : #1 #2 #3 #4-bis #6 + GF-1..8.

**Spécifiques module 35** :
- **Lock v1.1.X DEC-001 réouvert** avec Jean-Yves explicit approval écrit
  « go B » 2026-05-14 documenté commit acceptance.
- **Fix ciblé window slicing b2/b4** uniquement — pas refactor large.
- **Re-run validation chartiste empirique** = smoke test fix réussi.
- **Audit follow-up Trilogy obligatoire** = pattern Phase 6+
  thread-safety + Phase 10 pivot reproduit.

---

## 11. Interdits stricts

- ❌ Modif **autres parties** `strategy/filters.py` hors b2/b4 window
  slicing (cible précise).
- ❌ Modif `strategy/pivot.py` (DEC-001 OK post module 34).
- ❌ Modif `configs/strategy_shl_us_v1.1.yaml` (spec B2/B4 déjà OK,
  bug est dans code).
- ❌ Modif autres modules verrouillés DEC-001..037.
- ❌ Resserrement filtres (modif doit ÉLARGIR Minervini).
- ❌ Régression tests Phase 2-3 (0 fail).
- ❌ Nouvelle dépendance Python.
- ❌ `git push` (GF-1).

---

## 12. Pre-flight Round 2 (avant écriture code)

Trader Round 2 :

1. Confirmer HEAD = Strategist commit brief v1.0 (~`<commit ce brief>`) ou plus récent.
2. **Grep #4-bis impératif** :
   - `strategy/filters.py:431-471` `_evaluate_b2` signature exacte +
     window slicing actuel.
   - `_evaluate_b4` signature + window slicing actuel.
   - `tests/strategy/test_filters.py` tests b2/b4 existants — fixtures
     valident-elles le bug actuel ? Si oui, à updates.
   - Naming conventions (`bars_pre_breakout`, `exclude_current_bar`,
     etc.).
3. Répondre aux 6 FB-Q1..6.
4. Estimer effort (S-M 4-7h).
5. Signaler tout écart.

### Format Round 2 attendu

```
=== Round 2 — Pre-code review brief_fix_b2_b4_evaluate_v1_0.md ===

§1 HEAD pré-code : <hash>
§2 Pre-flight grep #4-bis :
   - _evaluate_b2 signature + window slicing : <vérifié>
   - _evaluate_b4 signature + window slicing : <vérifié>
   - tests existants b2/b4 : <fixtures count + comportement validé>
   - naming conventions : <vérifié>
§3 Réponses FB-Q1..6 : <agree / contre-prop / RFC>
§4 API à modifier : <liste lignes précises>
§5 Effort estimé : <S/M + heures>
§6 Écarts design↔réalité : <0 ou liste>
§7 Verdict : READY / BLOQUÉ / RFC
```

---

## 13. Livrable Round 3

### Code
- `strategy/filters.py:431-471` fix b2 + b4 (~10-30 lignes refactor
  ciblé).

### Tests
- `tests/strategy/test_filters.py` extension (régression + updates
  fixtures si nécessaire).
- `tests/strategy/test_filters_b2_b4_minervini.py` NEW (~80-150 lignes,
  6-10 tests).
- Coverage ≥ 100 % `strategy/filters.py` maintenu.

### Re-run module 33 ADOCIA post-fix (PH11-D3 obligatoire)
- `out/validation_chartiste_adoc_2014_post_b2_b4_fix_<date>/`
- Verdict trade détecté ✅ sur 2014-09-26.

### Audit follow-up Trilogy (PH11-D4 obligatoire)
- `docs/audits/audit_b2_b4_fix.md` NEW.
- Sweep 4 axes + Bucket A=0.

### Commits (4-6 séparés)

```
fix(strategy): _evaluate_b2 window tightness check excludes breakout candle (pre-breakout semantic)
fix(strategy): _evaluate_b4 daily micro base check excludes breakout candle (pre-breakout semantic)
test(strategy): cover FB1-FB5 + 6-10 tests Minervini-style + regression Phase 2-3
trader: validation chartiste post-b2-b4-fix ADOC.PA 2014 (out/validation_chartiste_adoc_2014_post_b2_b4_fix_<date>/)
docs(audits): audit follow-up b2 b4 fix — sweep 4 axes CLEAN
trader: report module 35 fix b2 b4 ACCEPTANCE READY + ADOCIA détecté ✅
```

---

## 14. Effort estimé

**S-M (4-7h)** :
- Investigation Round 2 grep b2/b4 signatures + tests : 0.5-1h
- Fix code window slicing : 1-2h
- Tests régression + nouveaux Minervini : 1-2h
- Re-run module 33 ADOCIA : 0.5h
- Audit follow-up sweep 4 axes : 1-1.5h
- Lint + commits : 0.5h

---

## 15. Note méta — Module 35 = 2ème fix code DEC-001 lock v1.1.X Phase 11

Module 35 livraison + DEC-038 acceptance (post-audit clean) →
**Phase 11 close + tag candidat `v1.4.0-phase-11-b2-b4-fix`**.

Path post-DEC-038 :
1. ✅ Module 35 fix b2/b4 + re-run module 33 ADOCIA trade détecté ✅
2. Mini-handoff Phase 11 close (Strategist)
3. Jean-Yves push + tag (terminal local GF-1)
4. 🚀 **GO paper trading effectif** sur stratégie SHL-US v1.1
   RÉELLEMENT FONCTIONNELLE (pivot bug + b2/b4 bug = tous résolus)

**8ème itération bottleneck shift Phase 7+8+9+10+11 — convergence
diagnostic finale attendue**.

---

*Brief implémentation module 35 (fix `_evaluate_b2` + `_evaluate_b4`)
v1.0 rédigé par Claude Strategist le 2026-05-14 post-DEC-037 +
Jean-Yves explicit charter approval écrit « go B ». **2ème fix code
DEC-001 lock v1.1.X** Phase 11 (après module 34 pivot callers +
YAML). Argument empirique solide : bug fix code (logique tightness
inclut breakout candle = sémantiquement faux vs spec chartiste
textbook), pas modification stratégique. Re-run module 33 ADOCIA
OBLIGATOIRE post-fix (PH11-D3). Audit follow-up Trilogy OBLIGATOIRE
(PH11-D4). 59 cycles bidirectionnels #4-bis cumulés.*
