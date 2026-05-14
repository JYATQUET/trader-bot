# Brief implémentation — Fix pivot detector `strategy/pivot.py` (v1.0)

**Module** : 34 — Fix pivot detector logic alignment spec chartiste textbook (premier fix code DEC-003 lock v1.1.X)
**Phase** : 10 — Fix pivot detector + re-validation chartiste
**Source spec** : DEC-036 verdict NOT_DETECTED + bug pivot detector confirmé empiriquement + Jean-Yves explicit approval écrit 2026-05-14 « Ok pour (i) »
**Tests cibles** : `tests/strategy/test_pivot.py` (existant, ext) + nouveaux tests targeted Minervini-style scenarios
**Coverage cible** : ≥ **100 %** maintenu `strategy/pivot.py` (pattern Phase 2-3 héritage DEC-003)
**Dépendances code** :
- `strategy/pivot.py` (DEC-003 verrouillé — **REFACTOR autorisé lock v1.1.X Jean-Yves approval**)
- `configs/strategy_shl_us_v1.1.yaml` (charte — extension paramètres pivot pour cohérence CLAUDE.md « Pas de magic numbers »)
- Tests existants Phase 2-3 (régression 0 obligatoire)
- `scripts/validation_chartiste.py` (DEC-036 module 33 — re-run post-fix obligatoire)

**Auteurs spec** : Claude Strategist + Jean-Yves (explicit approval écrit « Ok pour (i) » 2026-05-14)
**Date Round 1** : 2026-05-14 (post-DEC-036 bug pivot detector confirmé)
**HEAD agent attendu** : `b26d687` (Strategist DEC-036) ou plus récent

---

## 1. Objectif

**Aligner la logique implémentée `strategy/pivot.py` avec la spec
chartiste textbook SHL-US v1.1** — fix bug confirmé empiriquement par
module 33 validation chartiste ADOCIA (DEC-036).

**Constat empirique DEC-036** :
- ADOCIA.PA breakout 2014-09-26 (chartiste textbook formation) =
  **NOT_DETECTED** par le bot.
- Logs Trader Agent #2 :
  - `outlier swing at 2014-09-26: 39.56 ratio 3.2× window median 12.2€`
    → breakout candle rejetée comme « anomalie données »
  - `stale pivot: last touch 35 weeks ago` → base Feb-Sept 2014 (35 weeks)
    flagged (WARN log seulement, peut-être ne cause pas le rejet réel)
- b3 pivot detector = **1.6 %** pass rate (1/63 weeks A-passing).

**Hypothèses fix** :
- **H1** : `OUTLIER_RATIO = 3.0` (hardcoded `pivot.py:52`) trop strict
  → rejette les breakout candles characteristic Minervini-style
  (3-4× volume + price thrust). Seuil 3.0 traite la breakout candle
  comme anomalie au lieu de la traiter comme **signal pattern**.
- **H2** : Logique outlier filter applique-t-elle aux swings de
  construction du pivot OU uniquement aux validation swings ?
  Trader Round 2 doit grep authoritative pour confirmer la vraie
  mécanique du rejet observable empirique.
- **H3** : `max_spread_pct` paramètre fonction (exposé caller-side)
  pourrait aussi être trop strict — à vérifier Round 2.

**Contrats fondamentaux** :

1. **Modification autorisée `strategy/pivot.py`** explicitement via
   Jean-Yves approval écrit 2026-05-14 « Ok pour (i) » documenté
   dans le commit acceptance.
2. **0 modification de la SPEC chartiste** SHL-US v1.1 (CLAUDE.md row #2
   décisions verrouillées) — c'est un **fix code, pas modif stratégique**.
3. **Refactor cohérent CLAUDE.md** : exposer constants `OUTLIER_RATIO` +
   éventuels autres seuils dans `configs/strategy_shl_us_v1.1.yaml`
   (résout dette technique « Pas de magic numbers »).
4. **0 régression tests Phase 2-3** sur `tests/strategy/test_pivot.py`
   existants — patch maintenu via élargissement paramètres permissifs,
   pas resserrement.
5. **Re-run module 33 ADOCIA validation OBLIGATOIRE post-fix** → trade
   détecté ✅ sur breakout 2014-09-26 (smoke test fix réussi).
6. **Audit follow-up Trilogy OBLIGATOIRE** pattern Bucket A pour
   refactor low-level critique (DEC-003 verrouillé Phase 2-3 historique).
7. **Coverage `strategy/pivot.py` 100 % maintenu** (pattern Phase 2-3).

---

## 2. Décisions verrouillées (rappel + nouvelles)

| ID | Décision | Source |
|---|---|---|
| **PH10-D1** | Fix code `strategy/pivot.py` autorisé lock v1.1.X DEC-003 réouvert | Jean-Yves explicit approval écrit 2026-05-14 |
| **PH10-D2** | Refactor cohérent : expose params hardcoded dans `strategy.yaml` (résout dette CLAUDE.md « tout en YAML ») | Lock v1.0 ici |
| **PH10-D3** | Re-run module 33 ADOCIA OBLIGATOIRE post-fix — trade détecté ✅ = condition acceptance DEC-037 | Lock v1.0 ici |
| **PH10-D4** | Audit follow-up Trilogy OBLIGATOIRE (pattern Bucket A low-level critique) | Lock v1.0 ici |

---

## 3. Open questions Round 1 (FX-Q1..8)

### FX-Q1 — Cause précise du rejet pivot empirique ADOCIA 2014

**Question** : Trader Round 2 grep authoritative pour identifier la
**mécanique exacte** qui rejette le pivot sur ADOCIA fenêtre 2014.
H1 (OUTLIER_RATIO trop strict) ? H2 (logique outlier swing filter) ?
H3 (max_spread_pct) ? Autre ?

**Reco Strategist** : Round 2 doit fournir **diagnostic empirique précis**
avec logs + lignes code spécifiques + traces breakpoint si nécessaire.
Sans ce diagnostic, le fix risque de modifier la mauvaise chose.

### FX-Q2 — Valeur OUTLIER_RATIO permissive

**Question** : Si H1 confirmée → nouvelle valeur OUTLIER_RATIO ?

**Reco Strategist** :
- 3.0 actuel → trop strict (rejette breakout 3.2×)
- Option A : **5.0** (laisse passer breakouts 3-5× volume, rejette
  outliers >5× = anomalies réelles)
- Option B : **désactiver** outlier filter sur swings de construction
  pivot (logique « breakout candle = feature, pas bug »)
- Option C : **exemption explicite** breakout candle reconnaissable
  (volume + price thrust pattern)

À arbitrer Round 2 selon investigation Trader + cohérence empirique
ADOCIA + tests régression Phase 2-3.

### FX-Q3 — Logique stale pivot freshness (WARN log)

**Question** : `weeks_since_last_touch > 20` (ligne 319 `pivot.py`)
est-ce un WARN log seulement OU cause-t-il un rejet ailleurs ?

**Reco Strategist** : grep Round 2 authoritative. Si WARN seul →
non-bloquant. Si rejet réel quelque part → FX-Q4 ci-dessous.

### FX-Q4 — Stale pivot freshness threshold

**Question** : Si stale pivot REJETTE (pas juste WARN), nouvelle
valeur ?

**Reco Strategist** : si applicable, 8 weeks → **26-52 weeks** pour
supporter consolidations Minervini multi-mois. À aligner empirique
ADOCIA (35 weeks de consolidation Feb-Sept 2014).

### FX-Q5 — max_spread_pct caller-side

**Question** : `max_spread_pct` est-il caller-side ou hardcoded
quelque part ?

**Reco Strategist** : grep Round 2 callers `detect_pivot_horizontal`
pour identifier valeur passée + cohérence FILTER B3 spec.

### FX-Q6 — Refactor expose params YAML

**Question** : Exposer `OUTLIER_RATIO` + (éventuellement) `STALE_WEEKS_THRESHOLD`
dans `configs/strategy_shl_us_v1.1.yaml` ?

**Reco Strategist** : **OUI** — cohérent CLAUDE.md « Pas de magic
numbers : tout en YAML ». Section probable `pivot_detector:` avec
`outlier_ratio: 5.0` + `stale_weeks_threshold: 52` + autres params
identifiés.

`strategy/pivot.py` modifié pour lire ces params via `StrategyConfig`
(pattern Phase 2-3).

### FX-Q7 — Tests régression Phase 2-3

**Question** : Tests existants `tests/strategy/test_pivot.py`
(probable 30+ tests Phase 2-3) doivent rester verts ?

**Reco Strategist** : **OUI obligatoire**. Si modification permissive
casserait des tests existants → revoir le scope (les tests Phase 2-3
encodent peut-être des comportements à préserver). Si modification
permissive **élargit** sans casser → OK.

### FX-Q8 — Re-run module 33 ADOCIA post-fix

**Question** : Acceptance DEC-037 conditionnelle au verdict module 33
re-run post-fix ?

**Reco Strategist** : **OUI obligatoire** (PH10-D3). Le fix doit
résoudre empiriquement le bug observé. Trader Round 3 doit :
1. Implémenter fix
2. Tests régression Phase 2-3 verts
3. **Re-run `scripts/validation_chartiste.py --ticker ADOC.PA --start
   2013-01-01 --end 2014-12-31`** → trade détecté ✅ sur breakout
   2014-09-26 (suspect b3 = 1.6 % devrait passer à >10 %).

Si trade pas détecté post-fix → fix incomplet → re-itération Round 3-bis.

---

## 4. Localisation fichiers

### 4.1 Fichiers modifiés (lock v1.1.X DEC-003 réouvert)

```
src/trader_bot/strategy/pivot.py             (FIX + REFACTOR ~50-100 lignes)
configs/strategy_shl_us_v1.1.yaml             (EXT ~10-20 lignes nouvelles params pivot_detector)
src/trader_bot/strategy/types.py              (extension StrategyConfig si nécessaire)
tests/strategy/test_pivot.py                  (EXT tests targeted ~50-100 lignes — couverture Minervini-style + régression)
```

### 4.2 Modifications autorisées explicitement Jean-Yves approval

- `strategy/pivot.py` : fix logique outlier filter + (éventuellement)
  stale freshness selon investigation Round 2.
- `configs/strategy_shl_us_v1.1.yaml` : extension `pivot_detector:`
  section avec `outlier_ratio` + autres params identifiés.
- `strategy/types.py` : extension `StrategyConfig.pivot_detector`
  dataclass si nécessaire.
- `tests/strategy/test_pivot.py` : extension tests Minervini-style +
  régression.

### 4.3 Modifications interdites strictes

- ❌ Modif **comportement attendu** par tests Phase 2-3 (régression 0).
- ❌ Modif autres modules verrouillés DEC-001..036 (sauf pivot.py DEC-003 +
  strategy.yaml DEC-035 via lock v1.1.X cette décision).
- ❌ Modif spec chartiste SHL-US v1.1 (CLAUDE.md mission).
- ❌ Resserrement filtres (modification doit **élargir**, pas resserrer).
- ❌ `git push` (GF-1).

---

## 5. API publique attendue

### 5.1 `strategy/pivot.py` constants exposition

```python
# AVANT (DEC-003 actuel)
OUTLIER_RATIO: float = 3.0   # hardcoded

# APRÈS (lock v1.1.X DEC-003 réouvert)
# Lecture depuis StrategyConfig.pivot_detector.outlier_ratio
# (valeur YAML, default 5.0 si absent — backward compat)
```

### 5.2 `configs/strategy_shl_us_v1.1.yaml` extension

```yaml
# Section ajoutée
pivot_detector:
  outlier_ratio: 5.0          # FX-Q2 — était 3.0 hardcoded
  stale_weeks_threshold: 52   # FX-Q4 — si applicable (sinon retirer)
  # Autres params identifiés Trader Round 2 grep
```

### 5.3 `strategy/types.py` extension

```python
# StrategyConfig extension
@dataclass(frozen=True, slots=True)
class PivotDetectorConfig:
    outlier_ratio: float
    stale_weeks_threshold: int
    # autres

@dataclass(frozen=True, slots=True)
class StrategyConfig:
    # ... existants
    pivot_detector: PivotDetectorConfig
```

---

## 6. Cas extrêmes (FX1-FX5) → mapping tests

| ID | Cas | Test attendu |
|---|---|---|
| **FX1** | ADOCIA breakout 2014-09-26 → trade détecté post-fix | Re-run module 33 |
| **FX2** | Tests régression Phase 2-3 tous verts | Suite existante 30+ tests pivot |
| **FX3** | Outlier ratio permissif rejette toujours >5× anomalies | Test dédié outlier extrême |
| **FX4** | Consolidation 35 weeks Feb-Sept type Minervini accepted | Test fixture Minervini-style |
| **FX5** | YAML params load correctement + backward compat default si manquant | Test YAML extension |

---

## 7. Tests attendus

### 7.1 Fichiers

```
tests/strategy/test_pivot.py                  (EXT ~50-100 lignes — 10-15 nouveaux tests)
tests/strategy/test_pivot_minervini.py        (NEW optionnel ~50 lignes si pas inclu existant)
```

### 7.2 Catégories

- **TestRegressionPhase23** : suite existante 30+ tests doit rester verte (0 régression).
- **TestMinerviniBreakout** (FX1, FX4) : fixtures inspirées ADOCIA + autres setups textbook → pivot détecté + breakout candle acceptée.
- **TestOutlierLimits** (FX3) : outliers extrêmes >5× toujours rejetés (anomalies réelles).
- **TestYAMLConfig** (FX5) : load `pivot_detector` section + backward compat default.

### 7.3 Coverage cible

- **`strategy/pivot.py`** : **100 %** maintenu (pattern Phase 2-3 DEC-003).
- **`configs/strategy_shl_us_v1.1.yaml`** : extension validée par load test.
- **Régression suite** : 1337 → **1350+ PASS** attendu (+10-15 tests).

### 7.4 Re-run module 33 ADOCIA post-fix OBLIGATOIRE (PH10-D3)

Acceptance DEC-037 conditionnelle :
- Re-run `scripts/validation_chartiste.py --ticker ADOC.PA --start
  2013-01-01 --end 2014-12-31`
- Output dans `out/validation_chartiste_adoc_2014_post_fix_<date>/`
- **Verdict attendu** : trade détecté ✅ sur breakout 2014-09-26
- Si NOT_DETECTED post-fix → fix incomplet → escalation Strategist
  Round 3-bis.

---

## 8. Audit follow-up Trilogy OBLIGATOIRE (PH10-D4)

Pattern Bucket A low-level critique (refactor logique core stratégie) :
- Document `docs/audits/audit_pivot_detector_fix.md` (NEW).
- Sweep 4 axes :
  - Axe 1 : régression Phase 2-3 (0 test pivot existant cassé).
  - Axe 2 : Minervini-style breakouts détectés (smoke test 3-5
    setups textbook si possible).
  - Axe 3 : outliers extrêmes >5× toujours rejetés (pas dégradation
    qualité signal).
  - Axe 4 : YAML config load + backward compat.

DEC-037 acceptance **uniquement post-audit clean Bucket A=0**.

---

## 9. Conventions Phase 10 (héritées + spécifiques)

**Héritées** :
- #1 #2 #3 #4-bis #6 + GF-1..8.
- Pattern « pure compute = 100 % » (héritage Phase 2-3 pivot).
- Pattern « refactor structurant + audit follow-up CLEAN » (héritage
  Phase 6+ thread-safety).

**Spécifiques Phase 10 module 34** :
- **Lock v1.1.X DEC-003 réouvert** avec Jean-Yves explicit approval
  écrit documenté commit acceptance.
- **Refactor cohérent CLAUDE.md** : expose hardcoded constants en YAML.
- **Re-run validation chartiste empirique** = smoke test fix réussi.
- **Audit follow-up Trilogy obligatoire** = pattern Phase 6+ thread-safety
  reproduit pour refactor low-level core stratégie.

---

## 10. Interdits stricts

- ❌ Modif **spec chartiste** SHL-US v1.1 (CLAUDE.md row #2 mission).
- ❌ Modif autres modules verrouillés DEC-001..036 sauf
  `strategy/pivot.py` DEC-003 + `strategy.yaml` DEC-035 lock v1.1.X.
- ❌ Resserrement filtres (modification doit ÉLARGIR).
- ❌ Régression tests Phase 2-3 (0 fail obligatoire).
- ❌ Tests qui modifient logique attendue Phase 2-3.
- ❌ Nouvelle dépendance Python.
- ❌ `git push` (GF-1).

---

## 11. Pre-flight Round 2 (avant écriture code)

Trader doit en Round 2 :

1. Confirmer HEAD = `b26d687` (Strategist DEC-036) ou plus récent.
2. **Grep #4-bis impératif** :
   - `strategy/pivot.py` cause précise rejet ADOCIA empirique (FX-Q1)
     — investigation logs module 33 + breakpoint si nécessaire.
   - `OUTLIER_RATIO` usage exact dans logique outlier filter (FX-Q2).
   - `stale pivot` logique : WARN seul OU rejet réel (FX-Q3).
   - `max_spread_pct` caller-side investigation (FX-Q5).
   - `tests/strategy/test_pivot.py` existant tests count + comportements
     préservés (FX-Q7).
   - `out/validation_chartiste_adoc_2014_2026-05-14/validation_report.md`
     pour contexte ADOCIA empirique.
3. Répondre aux 8 FX-Q1..8 avec diagnostic empirique.
4. Estimer effort (M-L 8-12h annoncé).
5. Signaler tout écart.

### Format Round 2 attendu

```
=== Round 2 — Pre-code review brief_fix_pivot_detector_v1_0.md ===

§1 HEAD pré-code : <hash>
§2 Pre-flight grep #4-bis :
   - Cause précise rejet ADOCIA empirique : <diagnostic + lignes code>
   - OUTLIER_RATIO usage : <vérifié>
   - stale pivot WARN/rejet : <confirmé>
   - max_spread_pct caller : <vérifié>
   - tests existants count : <N tests>
   - validation_report.md relu : <contexte>
§3 Réponses FX-Q1..8 : <agree / contre-prop / RFC>
§4 API à modifier : <liste fichiers>
§5 Effort estimé : <M/L + heures>
§6 Écarts design↔réalité : <0 ou liste>
§7 Verdict : READY / BLOQUÉ / RFC
```

---

## 12. Livrable Round 3

### Code
- `strategy/pivot.py` fix (~50-100 lignes refactor).
- `configs/strategy_shl_us_v1.1.yaml` extension `pivot_detector:` section.
- `strategy/types.py` extension `PivotDetectorConfig` si nécessaire.

### Tests
- `tests/strategy/test_pivot.py` extension (~50-100 lignes — 10-15 nouveaux).
- Régression 0 sur suite existante.

### Re-run module 33 ADOCIA post-fix (PH10-D3 obligatoire)
- `python scripts/validation_chartiste.py --ticker ADOC.PA --start
  2013-01-01 --end 2014-12-31`
- Output `out/validation_chartiste_adoc_2014_post_fix_<date>/`
- Verdict attendu : trade détecté ✅ sur 2014-09-26.

### Audit follow-up Trilogy (PH10-D4 obligatoire)
- `docs/audits/audit_pivot_detector_fix.md` NEW.
- Sweep 4 axes documenté.
- Bucket A=0 verdict.

### Commits (5-7 séparés)

```
refactor(strategy): expose pivot_detector constants in strategy.yaml + StrategyConfig
fix(strategy): pivot detector outlier filter alignment Minervini-style spec chartiste
test(strategy): cover FX1-FX5 + 10-15 tests Minervini-style + regression Phase 2-3
trader: validation chartiste post-fix ADOC.PA 2014 (out/validation_chartiste_adoc_2014_post_fix_<date>/)
docs(audits): audit follow-up pivot detector fix — sweep 4 axes CLEAN
trader: report module 34 fix pivot detector ACCEPTANCE READY + verdict ADOCIA détecté
```

---

## 13. Effort estimé

**M-L (8-12h)** :
- Investigation Round 2 cause précise rejet : 1-2h
- Refactor expose constants YAML + StrategyConfig : 1-2h
- Fix logic outlier filter (et stale si applicable) : 2-3h
- Tests Minervini-style + régression Phase 2-3 : 1-2h
- Re-run module 33 ADOCIA validation post-fix : 0.5h
- Audit follow-up sweep 4 axes + fixes éventuels : 2-3h
- Lint + commits granularité : 0.5h

---

## 14. Note méta — Module 34 = premier fix code DEC-003 lock v1.1.X

Module 34 livraison + DEC-037 acceptance (post-audit clean) →
**Phase 10 close + tag candidat `v1.4.0-phase-10-pivot-fix`**.

Path post-DEC-037 :
1. ✅ Module 34 fix pivot detector + re-validation ADOCIA détecté ✅
2. Russell 2000 mini-audit re-run post-fix (vérifier b4 distribution
   améliorée) — ~0.5-1h Trader
3. Mini-handoff Phase 10 close (Strategist)
4. Jean-Yves push + tag `v1.4.0-phase-10-pivot-fix` (terminal local GF-1)
5. 🚀 GO paper trading effectif sur stratégie SHL-US v1.1 RÉELLEMENT
   fonctionnelle

---

*Brief implémentation module 34 (fix pivot detector `strategy/pivot.py`)
v1.0 rédigé par Claude Strategist le 2026-05-14 post-DEC-036 + Jean-Yves
explicit approval écrit « Ok pour (i) ». **Premier fix code DEC-003
lock v1.1.X réouvert** depuis ouverture Phase 2-3 (~1 mois). Argument
empirique solide : bug fix code (logique implémentée ≠ spec chartiste
textbook), pas modification stratégique. Refactor cohérent CLAUDE.md
« Pas de magic numbers : tout en YAML ». Re-run module 33 ADOCIA
validation OBLIGATOIRE post-fix (smoke test). Audit follow-up Trilogy
OBLIGATOIRE pattern Bucket A low-level critique. 58 cycles bidirectionnels
#4-bis cumulés.*
