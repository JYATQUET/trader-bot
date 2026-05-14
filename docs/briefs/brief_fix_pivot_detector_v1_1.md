# Brief implémentation — Fix pivot detector callers + YAML params B3 (v1.1)

> **v1.1 remplace v1.0** (`brief_fix_pivot_detector_v1_0.md`) suite Trader
> Round 2 §6.1/§6.2/§6.3 — diagnostic empirique sweep ADOCIA direct
> révèle que v1.0 FX-Q1/Q2/Q3/Q4 OFF-TARGET (OUTLIER_RATIO + stale pivot
> sont WARN logs uniquement, pas root cause). **7ème mea culpa Strategist
> cumulé** Phase 6+/7/8/9/10.

**Module** : 34 — Fix pivot detector callers drift + adjust YAML B3 params (lock v1.1.X DEC-001 + DEC-035)
**Phase** : 10 — Fix pivot detector + re-validation chartiste
**Source spec** : Trader Round 2 `c0d4715` empirical sweep ADOCIA + DEC-036 + **Jean-Yves explicit charter approval écrit 2026-05-14** : « ok (i.a) + (i.b) »
**Tests cibles** : `tests/strategy/test_pivot.py` (existant) + `tests/strategy/test_pivot_callers_alignment.py` (NEW)
**Coverage cible** : ≥ **100 %** maintenu (héritage Phase 2-3)
**Dépendances code** :
- `src/trader_bot/backtest/runner.py` (DEC-012) — caller 1
- `src/trader_bot/scripts/audit_filters_bcd.py` (DEC-033) — caller 2 (DIVERGENT)
- `src/trader_bot/scripts/validation_chartiste.py` (DEC-036) — caller 3
- (Autres callers à identifier Round 2-bis grep authoritative)
- `configs/strategy_shl_us_v1.1.yaml` (DEC-035 lock v1.1.X) — adjust B3 params
- `strategy/types.py` — `StrategyConfig.b3_clean_pivot` (existant à lire)

**Auteurs spec** : Claude Strategist + Jean-Yves (explicit charter approval écrit « ok (i.a) + (i.b) » 2026-05-14)
**Date Round 1** : 2026-05-14 (v1.1 post-Round 2 c0d4715)
**HEAD agent attendu** : `c9c29fe` (Strategist Phase 10 ouverture v1.0) OU plus récent (v1.1 commit Strategist)

---

## 1. Diagnostic empirique correct (Trader Round 2 c0d4715)

**v1.0 misdiagnose** : brief v1.0 supposait `OUTLIER_RATIO = 3.0` + stale pivot causaient le rejet ADOCIA. **EMPIRIQUEMENT FAUX** :
- `pivot.py:237-244` (OUTLIER_RATIO) = `logger.warning` uniquement. Le swing est **toujours ajouté** ensuite.
- `pivot.py:319-324` (stale pivot) = `logger.info` uniquement. Le pivot est **toujours ajouté** ensuite.
- Modifier ces seuils = **zéro effet fonctionnel** sur la détection.

**Trader empirical sweep direct ADOCIA 2014-09-26** :
```
(lookback=26, ANY spread 0.015→0.30)  → None à toutes
(lookback=35, spread ≥0.13)           → PIVOT 18.79€ détecté
                                         (2 touches, spread 12.88%)
```

**Cause empirique précise** :
1. **`lookback_weeks=26` insuffisant** pour bases Minervini-style 35-weeks (consolidation Feb-Sept 2014).
2. **`max_spread_pct=0.015` trop strict** pour cluster naturel 12.88% empirique.
3. **`min_touches=3` (audit divergent) trop strict** (YAML B3 dit 2).

**+ Drift callers vs YAML** :
- `runner.py:105-107` : `lookback=26, mt=2, spread=0.015` ← match YAML B3 (mais hardcoded, devrait lire YAML)
- `audit_filters_bcd.py:103-109` : `lookback=60, mt=3, spread=0.030` ← **DIVERGENT du YAML !** (viole CLAUDE.md « tout en YAML »)
- `validation_chartiste.py` : import depuis audit → utilise les divergents

---

## 2. Mission v1.1 (corrigée empiriquement)

**Objectif** : aligner les callers du pivot detector sur le YAML existant + ajuster YAML B3 params empiriquement pour supporter bases Minervini-style.

**Approval Jean-Yves explicit écrit 2026-05-14** : « ok (i.a) + (i.b) »

| Sous-modif | Description | Charter implication |
|---|---|---|
| **(i.a) Refactor callers** | Refactor 3-4 callers pour lire `StrategyConfig.b3_clean_pivot` (YAML existant) au lieu de constants hardcodées | Clean-up cohérent CLAUDE.md « Pas de magic numbers » — pas une modif stratégique |
| **(i.b) Adjust YAML B3 params** | `lookback_weeks: 26 → 35` + `max_spread_pct: 0.015 → 0.15` | **MODIFICATION CHARTER STRATÉGIE** (DEC-035 lock v1.1.X strategy.yaml — approval Jean-Yves écrit 2026-05-14 documenté commit) |

**Contrats fondamentaux** :

1. **0 modif `strategy/pivot.py`** (logique conforme spec v5 ✅ — Trader Round 2 confirmé). DEC-003 reste verrouillé.
2. **Refactor 4 callers** pour lire YAML existant (élimine drift hardcoded).
3. **Adjust YAML B3 params** empiriquement (Jean-Yves explicit charter approval).
4. **0 régression tests Phase 2-3** (suite existante doit rester verte).
5. **Re-run module 33 ADOCIA OBLIGATOIRE post-fix** → trade détecté ✅.
6. **Audit follow-up Trilogy OBLIGATOIRE** pattern Bucket A.
7. **Coverage `strategy/pivot.py` 100 % maintenu** + callers ≥ 95 %.

---

## 3. Décisions verrouillées v1.1

| ID | Décision | Source |
|---|---|---|
| **PH10-D1** (révisée) | Refactor callers vs YAML (i.a) + adjust YAML B3 params (i.b) — DEC-001 pivot.py reste verrouillé | Jean-Yves explicit approval écrit « ok (i.a) + (i.b) » 2026-05-14 |
| **PH10-D2** (révisée) | YAML expose déjà b3_clean_pivot.params — pas besoin section pivot_detector NEW | Trader Round 2 grep §6.2 |
| **PH10-D3** | Re-run module 33 ADOCIA OBLIGATOIRE post-fix — verdict trade détecté ✅ | Lock v1.0 ici |
| **PH10-D4** | Audit follow-up Trilogy OBLIGATOIRE | Lock v1.0 ici |
| **DEC-035 lock v1.1.X** | Modification YAML B3 params autorisée explicit Jean-Yves charter approval | Jean-Yves écrit 2026-05-14 |

---

## 4. Open questions Round 1 v1.1 (FX-Q1..6 réécrites)

### FX-Q1 (v1.1) — Inventaire exhaustif callers `detect_pivot_horizontal`

**Question** : Combien de callers de `detect_pivot_horizontal` (ou `detect_pivot_horizontal_haussier`) dans la codebase ? Trader Round 2 a identifié 3 (runner + audit_filters_bcd + validation_chartiste). **Y en a-t-il d'autres** ?

**Reco Strategist** : **grep authoritative Round 2-bis** `detect_pivot_horizontal` cross-codebase. Identifier exhaustivement tous les call-sites + leurs params actuels. Lock v1.1 si trouvailles inattendues.

### FX-Q2 (v1.1) — Pattern refactor caller lecture YAML

**Question** : Comment chaque caller lit-il `StrategyConfig.b3_clean_pivot` ?

**Reco Strategist** :
- **Pattern Phase 2-3 héritage** : `StrategyConfig` chargé via `load_strategy_config(Path)` (DEC-001).
- Caller refactor : remplacer constants hardcodées par lecture `config.b3_clean_pivot.lookback_weeks` + `.max_spread_pct` + `.min_touches`.
- **Vérifier `strategy/types.py`** : `B3CleanPivotConfig` dataclass existe-t-il ? Sinon extension nécessaire (lock v1.1 mineur strategy/types.py).

### FX-Q3 (v1.1) — Valeurs YAML B3 ajustées

**Question** : Confirmer valeurs ajustées :
- `lookback_weeks: 26 → 35`
- `max_spread_pct: 0.015 → 0.15` (factor ×10)

**Reco Strategist** :
- **Approval Jean-Yves**: « ok (i.a) + (i.b) » → ces valeurs ajustées approuvées.
- **Calibration empirique** : valeurs minimales identifiées par sweep ADOCIA 2014-09-26. Trader peut tester +safety margin (e.g. lookback 40 weeks au lieu de 35 strict, max_spread 0.17 au lieu de 0.15) si justifié empiriquement.
- **`min_touches`** : YAML B3 dit déjà 2 (pas modif). Caller `audit_filters_bcd.py` divergent 3 → refactor lecture YAML rend caller cohérent (élimine divergence sans modif YAML pour min_touches).

### FX-Q4 (v1.1) — Tests régression Phase 2-3

**Question** : Tests existants `tests/strategy/test_pivot.py` testent-ils explicitement avec params hardcodées 26/2/0.015 ?

**Reco Strategist** : grep Round 2-bis. Si tests utilisent constants hardcodées identiques → tests passent toujours (logique pivot.py inchangée). Si tests utilisent fixtures avec autres params → vérifier 0 régression.

### FX-Q5 (v1.1) — Re-run module 33 ADOCIA post-fix

**Question** : Confirmer protocole re-run validation chartiste post-fix.

**Reco Strategist** :
- Run `python scripts/validation_chartiste.py --ticker ADOC.PA --start 2013-01-01 --end 2014-12-31` post-fix.
- Output `out/validation_chartiste_adoc_2014_post_fix_v11_<date>/`.
- **Verdict attendu** : trade détecté ✅ sur 2014-09-26 (ou semaine adjacente).
- Si NOT_DETECTED post-fix → fix incomplet → escalation Strategist Round 3-bis.

### FX-Q6 (v1.1) — Audit follow-up Trilogy sweep 4 axes

**Question** : Sweep 4 axes pour audit follow-up ?

**Reco Strategist** :
- Axe 1 : régression Phase 2-3 (0 test pivot cassé).
- Axe 2 : Minervini-style breakouts détectés (ADOCIA + 2-3 setups supplémentaires si Trader peut sampler 5-10 tickers Russell mid-cap growth 2017-2024 où bot devrait détecter — ANET, NVDA, DDOG, etc.).
- Axe 3 : Cohérence callers (4 callers tous lisent YAML, 0 hardcoded restant pour b3 pivot params).
- Axe 4 : Backward compat YAML load (anciens YAMLs sans `b3_clean_pivot.lookback_weeks` ? probablement N/A car YAML déjà expose).

---

## 5. Localisation fichiers

### 5.1 Fichiers modifiés (lock v1.1.X DEC-035 strategy.yaml + DEC-012/033 callers)

```
configs/strategy_shl_us_v1.1.yaml             (ADJUST B3 params : lookback_weeks 26→35, max_spread_pct 0.015→0.15)
src/trader_bot/backtest/runner.py             (REFACTOR caller lecture YAML — DEC-012 lock mineur)
src/trader_bot/scripts/audit_filters_bcd.py    (REFACTOR caller lecture YAML — DEC-033 lock mineur)
src/trader_bot/scripts/validation_chartiste.py (REFACTOR caller lecture YAML — DEC-036 lock mineur)
src/trader_bot/strategy/types.py              (EXT B3CleanPivotConfig dataclass si pas existant)
tests/strategy/test_pivot_callers_alignment.py (NEW ~80-150 lignes, tests cohérence callers vs YAML)
tests/strategy/test_pivot.py                  (régression suite existante — 0 modif logique)
```

### 5.2 Modifications interdites strictes

- ❌ Modif `strategy/pivot.py` (DEC-001 — logique conforme spec v5 ✅).
- ❌ Modif autres modules verrouillés DEC-001..036 sauf callers + strategy.yaml lock v1.1.X.
- ❌ Resserrement params (modification doit ÉLARGIR pour supporter Minervini-style).
- ❌ Régression tests Phase 2-3 (0 fail obligatoire).
- ❌ Nouvelle dépendance Python.
- ❌ `git push` (GF-1).

---

## 6. API publique attendue

### 6.1 `configs/strategy_shl_us_v1.1.yaml` ajustement B3

```yaml
# Section existante adjustment (lignes 73-79 actuelles)
b3_clean_pivot:
  function: detect_pivot_horizontal_haussier
  params:
    lookback_weeks: 35      # AJUSTÉ 26 → 35 (Minervini-style)
    min_touches: 2          # inchangé
    max_spread_pct: 0.15    # AJUSTÉ 0.015 → 0.15 (cluster naturel)
    min_separation_weeks: 1 # inchangé (si existant)
  condition: "pivot is not None"
```

### 6.2 Refactor caller pattern (exemple `audit_filters_bcd.py`)

```python
# AVANT (constants hardcodées DIVERGENTES)
PIVOT_LOOKBACK_WEEKS: int = 60
PIVOT_MIN_TOUCHES: int = 3
PIVOT_MAX_SPREAD_PCT: float = 0.030

# APRÈS (lecture YAML cohérent)
from trader_bot.strategy.config import load_strategy_config

config = load_strategy_config(Path("configs/strategy_shl_us_v1.1.yaml"))
# Use config.b3_clean_pivot.lookback_weeks, .min_touches, .max_spread_pct
```

### 6.3 `strategy/types.py` extension si nécessaire

```python
# Si B3CleanPivotConfig pas existant
@dataclass(frozen=True, slots=True)
class B3CleanPivotConfig:
    lookback_weeks: int
    min_touches: int
    max_spread_pct: float
    min_separation_weeks: int = 1

# StrategyConfig extension
@dataclass(frozen=True, slots=True)
class StrategyConfig:
    # ... existants
    b3_clean_pivot: B3CleanPivotConfig
```

---

## 7. Cas extrêmes (FX1-FX5 v1.1) → mapping tests

| ID | Cas | Test attendu |
|---|---|---|
| **FX1** | ADOCIA breakout 2014-09-26 → trade détecté post-fix | Re-run module 33 |
| **FX2** | Tests régression Phase 2-3 tous verts | Suite `tests/strategy/test_pivot.py` |
| **FX3** | Callers tous alignés YAML (0 hardcoded restant pour B3 params) | `tests/strategy/test_pivot_callers_alignment.py` NEW |
| **FX4** | YAML B3 params loaded correctement (StrategyConfig) | Test YAML extension |
| **FX5** | Minervini-style breakouts supplémentaires détectés (2-3 tickers sample) | Test bonus audit follow-up axe 2 |

---

## 8. Tests attendus

### 8.1 Fichiers

```
tests/strategy/test_pivot_callers_alignment.py   (NEW ~80-150 lignes, 6-10 tests)
tests/strategy/test_pivot.py                     (régression suite existante — 0 modif logique)
```

### 8.2 Catégories

- **TestCallersAlignment** (FX3 + 2-3) : 4 callers identifiés lisent tous `StrategyConfig.b3_clean_pivot` — 0 hardcoded pour B3.
- **TestYAMLB3Params** (FX4 + 1) : `lookback_weeks=35, max_spread_pct=0.15` loaded correctement.
- **TestRegressionPhase23** : suite existante verte (`pytest tests/strategy/test_pivot.py`).
- **(Bonus axe 2 audit)** : 2-3 setups Minervini-style détectés.

### 8.3 Coverage cible

- **`strategy/pivot.py`** : **100 %** maintenu (pas modifié).
- **Callers refactorés** : ≥ 95 % maintenu.
- **Régression suite** : 1337 → 1345-1355 PASS attendu (+8-15 tests).

---

## 9. Re-run module 33 ADOCIA post-fix OBLIGATOIRE (PH10-D3)

Acceptance DEC-037 conditionnelle au verdict :

```
python scripts/validation_chartiste.py --ticker ADOC.PA \
  --start 2013-01-01 --end 2014-12-31

→ Output : out/validation_chartiste_adoc_2014_post_fix_v11_<date>/

Verdict attendu :
  ✅ trade détecté sur 2014-09-26 (ou semaine adjacente)
  ✅ Pivot 18.79€ identifié, breakout candle 39.56€ passes B3
  ✅ FILTER C (breakout candle + volume + range) passes
  ✅ FILTER D (defensive) passes

Suspect b3 module 33 (1.6 % avant fix) devrait passer à >10 % post-fix.
```

Si NOT_DETECTED post-fix → fix incomplet → escalation Strategist Round 3-bis.

---

## 10. Audit follow-up Trilogy OBLIGATOIRE (PH10-D4)

Document `docs/audits/audit_pivot_callers_fix.md` NEW. Sweep 4 axes :
- Axe 1 régression Phase 2-3 (0 test pivot cassé)
- Axe 2 Minervini breakouts détectés (ADOCIA + 2-3 setups bonus)
- Axe 3 cohérence callers (0 hardcoded B3 restant)
- Axe 4 backward compat YAML load

DEC-037 acceptance **uniquement post-audit CLEAN Bucket A=0**.

---

## 11. Conventions Phase 10 (héritées + spécifiques v1.1)

**Héritées** : #1 #2 #3 #4-bis #6 + GF-1..8.

**Spécifiques v1.1** :
- **Refactor callers + adjust YAML** = double scope (i.a + i.b) apprové Jean-Yves explicit écrit.
- **0 modif `strategy/pivot.py`** — logique conforme spec v5 confirmée empiriquement (vs v1.0 misdiagnose).
- **Pattern convention 7 confirmations** : « Brief Strategist hypothesis based on logs/intuition → Trader grep authoritative + empirical sweep = ground truth ». À préserver Phase 11+.

---

## 12. Interdits stricts

- ❌ Modif `strategy/pivot.py` (DEC-001 — logique OK ✅).
- ❌ Modif `min_touches` YAML B3 (déjà 2, divergence audit caller seulement → refactor caller suffit).
- ❌ Modif autres modules verrouillés DEC-001..036 sauf callers + strategy.yaml lock v1.1.X.
- ❌ Resserrement params B3 (modif doit ÉLARGIR Minervini).
- ❌ Régression tests Phase 2-3 (0 fail).
- ❌ Nouvelle dépendance Python.
- ❌ `git push` (GF-1).

---

## 13. Pre-flight Round 3 (sans Round 2-bis nécessaire)

Trader Round 3 directement (Round 2 c0d4715 déjà fait + diagnostic empirique solide) :

1. Confirmer HEAD = Strategist commit brief v1.1 (~`<commit ce brief>`) ou plus récent.
2. **Grep authoritative final** : tous les callers `detect_pivot_horizontal` (FX-Q1) — exhaustivité critique.
3. Implémenter (i.a) refactor callers lecture YAML (3-4 callers identifiés + autres trouvés Round 3).
4. Implémenter (i.b) adjust YAML B3 params (lookback 26→35, max_spread 0.015→0.15).
5. Tests `test_pivot_callers_alignment.py` NEW + régression Phase 2-3 verts.
6. Re-run module 33 ADOCIA post-fix → verdict trade détecté ✅.
7. Audit follow-up Trilogy sweep 4 axes.
8. Lint + commits granularité.
9. Rapport ACCEPTANCE READY `bridge/inbox-strategist.md` avec verdict + coverage par fichier + audit verdict CLEAN.

---

## 14. Livrable Round 3

### Code
- `configs/strategy_shl_us_v1.1.yaml` adjust B3 params.
- 3-4 callers refactor (runner.py + audit_filters_bcd.py + validation_chartiste.py + autres trouvés).
- `strategy/types.py` extension si nécessaire.

### Tests
- `tests/strategy/test_pivot_callers_alignment.py` NEW (~80-150 lignes).
- 0 modif `tests/strategy/test_pivot.py` (régression verte).

### Re-run module 33 ADOCIA post-fix (PH10-D3)
- `out/validation_chartiste_adoc_2014_post_fix_v11_<date>/`
- Verdict trade détecté ✅.

### Audit follow-up Trilogy (PH10-D4)
- `docs/audits/audit_pivot_callers_fix.md` NEW.
- Sweep 4 axes CLEAN Bucket A=0.

### Commits (5-7 séparés)

```
refactor(strategy): yaml B3 params adjust lookback_weeks 26→35 + max_spread_pct 0.015→0.15 (Minervini-style)
refactor(backtest): runner caller reads StrategyConfig.b3_clean_pivot from YAML
refactor(scripts): audit_filters_bcd caller reads StrategyConfig (elim divergent hardcoded)
refactor(scripts): validation_chartiste caller reads StrategyConfig directly
test(strategy): cover FX3-FX5 + 6-10 tests callers alignment + YAML params
trader: validation chartiste post-fix ADOC.PA 2014 (out/validation_chartiste_adoc_2014_post_fix_v11_<date>/)
docs(audits): audit follow-up pivot callers fix — sweep 4 axes CLEAN
trader: report module 34 v1.1 fix pivot callers ACCEPTANCE READY + ADOCIA détecté ✅
```

---

## 15. Effort estimé v1.1 révisé

**S (4-6h)** (vs M-L 8-12h brief v1.0 misdiagnose) :
- Investigation Round 3 callers exhaustifs FX-Q1 : 0.5h
- Refactor 3-4 callers lecture YAML : 1-2h
- Adjust YAML B3 params : 0.25h
- Extension StrategyConfig si nécessaire : 0.25-0.5h
- Tests callers alignment + régression : 0.5-1h
- Re-run module 33 ADOCIA : 0.5h
- Audit follow-up sweep 4 axes + fixes éventuels : 1-1.5h
- Lint + commits granularité : 0.5h

---

## 16. Note méta — Brief v1.1 remplace v1.0 misdiagnose

**v1.0 publié 2026-05-14 (`c9c29fe`)** est officiellement **OBSOLÈTE** post-Trader Round 2 c0d4715 + Jean-Yves clarification approval « ok (i.a) + (i.b) ».

**7ème mea culpa Strategist cumulé** Phase 6+/7/8/9/10 documenté. Convention durable confirmée 7 fois consécutives :

> **« Brief Strategist hypothesis based on logs/intuition → Trader grep authoritative + empirical sweep = ground truth. Brief revision v1.1 obligatoire post-Trader empirical correction. »**

À préserver Phase 11+ et au-delà : tout brief Strategist hypothèse non vérifiée empiriquement par grep + sweep → expecter révision v1.1 post-Trader Round 2.

---

*Brief v1.1 (remplace v1.0 misdiagnose) rédigé par Claude Strategist
le 2026-05-14 post-Trader Round 2 c0d4715 empirical sweep + Jean-Yves
explicit charter approval écrit « ok (i.a) + (i.b) ». **Refactor 4 callers
lecture YAML** (cohérent CLAUDE.md « tout en YAML ») + **adjust YAML
B3 params empiriquement Minervini-style** (lookback 26→35, max_spread
0.015→0.15). **0 modif `strategy/pivot.py`** (DEC-001 verrouillé conservé
— logique conforme spec v5 ✅). Effort S 4-6h (réduit vs v1.0). Re-run
module 33 ADOCIA post-fix OBLIGATOIRE (PH10-D3) + audit follow-up
Trilogy OBLIGATOIRE (PH10-D4). 59 cycles bidirectionnels #4-bis cumulés.*
