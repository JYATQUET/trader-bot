# Brief module 44 — Remédiation chartiste fidélité TA/TB v1.0

**Phase** : 13sexies (post-DEC-049 + audit visuel propriétaire 2026-05-17)
**Module** : 44 (remédiation algo détection TA/TB + cap score 100)
**Auteur** : Claude Strategist
**Date** : 2026-05-17
**Statut** : Round 1 brief posé — GO Round 2 pre-code review direct
**Effort** : M ~5-8h Trader
**Antécédent** : DEC-049 FULL ACCEPTANCE module 43 dedup clusters
+ audit visuel propriétaire post clean re-backfill 8956 signaux.
9 FULL ACCEPTANCE consécutives Trader.

---

## §1. Contexte chartiste + finding empirique

### Audit propriétaire 2026-05-17 post DEC-049

Jean-Yves a audité visuellement les **44 racines score≥90 Miss Monde**
post clean re-backfill (DB 8956 signaux propres, 1.00x duplication).
Sur les 5 premiers Miss Monde score 100+ examinés :

| Ticker  | BO          | Score  | Pattern | Verdict propriétaire                          |
|---------|-------------|--------|---------|-----------------------------------------------|
| PPC     | 2014-03-14  | **103**| TA      | ❌ Fin tasse ne rejoint pas pivot + zone asc mal tracée + score > 100 max |
| AOF.DE  | 2025-06-06  | 100    | TA      | ❌ Ni TA ni TB                                |
| JEN.BR  | 2021-06-18  | 100    | TB      | ❌ Pas de zone ascendante préalable           |
| HYQ.DE  | 2016-05-27  | 100    | TA      | ❌ Tasse sans anse (= U-shape, pas TA)        |
| COR.LS  | 2015-01-30  | 100    | TB      | ⚠️ OK partiellement                           |

**Taux faux positifs Miss Monde : 80% (4/5 cas catastrophiques)**.

Verdict propriétaire : « le moteur détecte moins bien qu'avant ».

### Cause racine — 4 bugs algo fidélité chartiste

#### Bug #1 — Critère anse (handle) totalement absent

`_is_ta_ushape()` (module 42-bis RFC-2) valide :
1. Rim equality (lèvre gauche ≈ lèvre droite)
2. Cup bottom middle position (tiers central)
3. Drawdown ≥ `ta_min_drawdown` (18%)

→ **TA = Tasse-ET-Anse** convention LSL Miss_Monde p.7. L'anse
(handle) est ABSENTE du discriminant : tasse seule + breakout vertical
= faussement TA. HYQ.DE 2016 (U-shape jan-juin 2016 + BO vertical
27-05) = exemple type.

#### Bug #2 — Lèvre droite ≈ pivot avant BO absente

Convention LSL : entre cup_bottom et BO, la lèvre droite doit
**revenir près du pivot** (= début zone ascendante) et **former
une mini-base de N sem** AVANT le breakout. Sans cette validation,
n'importe quel rebound post-cup_bottom devient un BO TA.

PPC 2014 : pivot 17.52€, lèvre droite ~17.0€ (50 cents en-dessous),
puis BO direct à 19.14€ = pas de mini-base anse, pas de retour
à la ligne de cassure.

#### Bug #3 — Zone ascendante préalable b1 trop permissive

`b1` exige : `gain ≥ 15%` + `sma_ok` (close > SMA50). JEN.BR 2021 :
crash 36€ → 19€ mars 2020 puis remontée à 30€ — la "remontée" valide
b1 mais ce n'est PAS une zone ascendante LSL (qui exigerait hausse
durable AVANT la base, pas récupération post-crash).

**Manque** : critère "zone ascendante établie sur N sem AVANT le
début pattern" (vs "récupération post-bear-trap").

#### Bug #4 — Affichage `X/100` trompeur, cap réel 110

`scoring.py:15` docstring : `score_total clampé [0, 110]`. Bonus
peuvent ajouter +10 (bonus_ta_1bis 5 + bonus_tb_compression 5). PPC
2014 affiche **103/100** dans le dashboard — incorrect.

9 signaux racines à score 103-105 détectés (1 PPC, 4 HYQ.DE, 2 AOF.DE,
1 DBV.PA, 1 DIB.MI).

### Convention chartiste LSL Miss_Monde p.7 (référence)

Un trader humain LSL valide un signal **Miss Monde quasi-parfaite**
sur :
1. **Zone ascendante préalable durable** (3-12 mois minimum, pente
   stable >+0.5%/sem, pas de récupération post-crash)
2. **Pattern propre** :
   - TA : Tasse U-shape (rim gauche ≈ rim droite) + **anse
     (handle)** finale (mini-base 2-6 sem près rim droite)
   - TB : Base latérale serrée (Bollinger CV < 5%, plage < 12%)
3. **Breakout confirmé** : close > pivot + 2% + volume > 1.5x
   moyenne 20 sem
4. **Pivot horizontal légitime** : ≥ 3 touches sur ≥ 16 semaines
5. **Pas de parabolic move** pré-base (gain < 50% sur 3 mois)

---

## §2. Scope module 44 (6 items, M ~5-8h Trader)

### Item 1 — Audit ground truth fixture vs DB current (S ~1h)

Probe `tests/strategy/fixtures/pivot_ground_truth.json` : combien
de signals racines DB current passent les `expected_*` chartiste ?

Sample 10 racines score≥90 + 10 racines score 75-89 :
- For each, fetch chart annotations (1/2a/2b/3)
- Compare with chartiste convention : zone ascendante préalable ?
  anse présente ? rim recovery ? pivot legitime ?
- Compute taux faux positifs / vrais positifs / partiels

Livrable : `docs/audits/chartiste_fidelity_audit_2026-05-17.md`
+ tableau quantitatif faux positifs par bucket score.

### Item 2 — Cap score_total à 100 (S ~30 min)

`scoring.py` : `score_total = min(100, b + c + d + bonus - malus)`
(clamp explicit 0..100, pas 0..110).

Docstring update line 15 : "score_total clampé [0, 100]".

Backward compat : signaux existants en DB score > 100 → clamp
en lecture (function `display_score = min(100, score_total)`).

Alternative : ajuster bonus max à 10 absolu (au lieu de 5+5)
+ cap fort à 100. Trader RFC.

### Item 3 — Anse (handle) detector TA (M ~2h)

Add `_is_ta_handle_present()` after `_is_ta_ushape()` :

```python
def _is_ta_handle_present(window, cup_bottom_idx, cfg) -> bool:
    # Window post cup_bottom : look for mini-base of N weeks
    # near rim droite, before BO week.
    handle_weeks_min = cfg.ta_handle_min_weeks  # default 2
    handle_weeks_max = cfg.ta_handle_max_weeks  # default 6
    rim_proximity_pct = cfg.ta_handle_rim_proximity_pct  # default 0.05
    # ... slice between cup_bottom and end-of-window
    # ... compute mini-base : range / max < 0.12 + duration in [2, 6] sem
    # ... return True if base present near rim
```

YAML `configs/strategy_shl_us_v2.0.yaml` :

```yaml
charter_v2_lsl:
  pattern_detection:
    ta_handle_min_weeks: 2
    ta_handle_max_weeks: 6
    ta_handle_rim_proximity_pct: 0.05  # 5% near rim droite
    ta_handle_max_range_pct: 0.12      # mini-base plage max 12%
```

Modifier `_detect_pattern_type` : exiger U-shape **+ anse présente**
pour `pattern_type="TA"`. Sinon, downgrade vers AMBIGUOUS.

### Item 4 — Rim recovery + mini-base pré-BO (M ~1-2h)

Add `_validate_rim_recovery()` :

```python
def _validate_rim_recovery(window, pivot, bo_idx, cfg) -> bool:
    # Last K weeks before BO : close must be within X% of pivot
    # (= lèvre droite ≈ pivot avant cassure).
    pre_bo_weeks = cfg.rim_recovery_pre_bo_weeks  # default 3
    rim_pivot_tolerance_pct = cfg.rim_recovery_tolerance_pct  # default 0.03
    # ... slice [bo_idx - pre_bo_weeks, bo_idx)
    # ... max close in slice >= pivot * (1 - tolerance)
    # ... return True if recovery satisfied
```

Appliquer dans `compute_signal_score` ou `validate_breakout_chartiste`
selon Trader RFC.

YAML :
```yaml
charter_v2_lsl:
  breakout_validation:
    rim_recovery_pre_bo_weeks: 3
    rim_recovery_tolerance_pct: 0.03  # 3% under pivot OK
```

### Item 5 — Zone ascendante préalable durable (S ~1h)

Renforcer `b1` (`_score_b1_zone_ascendante`) :

```python
def _score_b1_zone_ascendante(...):
    # Existant : gain ≥ 15% + sma_ok
    # NEW : pente uptrend sur N sem AVANT début pattern
    pre_pattern_weeks = cfg.b1_pre_pattern_uptrend_weeks  # default 12
    min_slope_pct_per_week = cfg.b1_min_slope_pct_per_week  # default 0.005
    # ... slice [début_pattern - pre_pattern_weeks, début_pattern]
    # ... linregress(close) → slope > min_slope
    # ... AND no drawdown > 30% in slice (no post-crash recovery)
```

YAML :
```yaml
charter_v2_lsl:
  scoring:
    b1:
      pre_pattern_uptrend_weeks: 12
      min_slope_pct_per_week: 0.005  # +0.5%/sem mini
      max_pre_pattern_drawdown_pct: 0.30  # exclus post-crash recovery
```

### Item 6 — Tests régression 5 cas Jean-Yves + ground truth (M ~1-2h)

`tests/strategy/test_chartiste_fidelity_remediation.py` :
- Test_PPC_2014_03_14 → expected pattern_type AMBIGUOUS ou score < 75
- Test_AOF_DE_2025_06_06 → expected score < 75 (ni TA ni TB)
- Test_JEN_BR_2021_06_18 → expected score < 75 (pas zone ascendante)
- Test_HYQ_DE_2016_05_27 → expected pattern_type AMBIGUOUS (tasse sans anse)
- Test_COR_LS_2015_01_30 → expected TB (preserved comme partiellement OK)
- Test_score_overflow → score_total <= 100 forcément (assert max)

Ground truth fixture mise à jour `pivot_ground_truth.json` :
ajouter 5 entries avec `expected_pattern_type`, `expected_score_band`.

---

## §3. Conditions DEC-050 acceptance (7 critères)

1. ✅ Audit Item 1 quantitatif faux positifs livré
2. ✅ Cap score_total à 100 (display + DB) backward compat
3. ✅ Anse detector TA opérationnel + YAML configurable
4. ✅ Rim recovery validator pré-BO opérationnel + YAML configurable
5. ✅ b1 zone ascendante durable renforcé + YAML configurable
6. ✅ 5 tests régression Jean-Yves cas + ground truth enrichi
7. ✅ Post clean re-backfill #7 : taux faux positifs Miss Monde
     ≤ 20% (vs 80% pré-DEC-050) sur audit 10 racines score≥90
     échantillon Trader

### Decision tree post-Round 3

- Si 1-7 MET → DEC-050 « Remédiation fidélité chartiste TA/TB »
  → propriétaire re-run backfill #7 → audit visuel ~30-40 Miss Monde
  + ~150-180 score≥75 → tag v2.6.0-fidelity-restored
- Si taux faux positifs Miss Monde > 30% (cible 80% → 20%) → escalation
  Strategist + Round 3.1 ajustement YAML
- Si rim recovery trop strict → exclus signaux légitimes → Round 3.1
  tuning YAML

---

## §4. Effort estimé

**M ~5-8h Trader** :

| Item | Effort |
|---|---|
| 1. Audit ground truth fixture + quantitatif | S ~1h |
| 2. Cap score 100 (display + storage) | S ~30 min |
| 3. Anse detector TA + YAML | M ~2h |
| 4. Rim recovery validator + YAML | M ~1-2h |
| 5. b1 zone ascendante durable renforcé | S ~1h |
| 6. Tests régression 5 cas + ground truth | M ~1-2h |
| **Total Trader** | **M ~5-8h** |

---

## §5. Rappels critiques

- **GF-1** : no push sans propriétaire
- **GF-8 #4-bis** : grep authoritative chain `scoring → filters_v2_lsl
  → state/persistence → dashboard`
- **Modules 41-43 PRÉSERVÉS strict** : module 43 dedup fonctionne, ne
  pas régresser. Schema additif seulement.
- **Backward compat** : signaux DB existants score > 100 → display
  clamp en lecture, pas migration destructrice DB
- **YAML config-driven** : tout nouveau seuil = entrée YAML + default
  conservateur (Trader RFC libre proposer valeurs initiales)
- **Backup DB obligatoire** AVANT re-run backfill #7
- **Ground truth fixture** : entries 5 cas Jean-Yves audit 2026-05-17
  avec `expected_score_band` + `expected_pattern_type`

---

## §6. Méta-contexte

Module 44 = **remédiation algo fidélité** post-audit propriétaire
révélant 80% faux positifs Miss Monde catastrophiques. Modules 41-43
ont apporté l'infrastructure (scoring engine v2.1, pivot detection,
dedup clusters) mais la **qualité chartiste fondamentale** des
critères TA/TB n'a pas été validée empiriquement contre Miss_Monde
p.7 convention.

Post-Module 44 :
- Audit propriétaire #2 sur 10 racines score≥90 (= taux faux positifs
  empirique mesurable)
- Si ≤ 20% → tag v2.6.0-fidelity-restored + module 38 exits LSL
  escalier (pré-condition lock release DEC-019/020/024)
- Si > 20% → Round 3.1 ajustement YAML empirique

Roadmap Option C Étape 14 ouverte (post-DEC-049 clôture Étape 13).

---

*Brief module 44 émis par Claude Strategist le 2026-05-17 post-DEC-049
FULL ACCEPTANCE + audit visuel propriétaire révélant 80% faux positifs
Miss Monde catastrophiques (PPC TA fin de tasse incorrecte, AOF.DE ni
TA ni TB, JEN.BR pas de zone ascendante, HYQ.DE tasse sans anse, COR.LS
partiel OK). 4 bugs algo identifiés : critère anse absent, rim recovery
pré-BO absent, b1 zone ascendante trop permissive (récupération
post-crash validée), score overflow cap 100→110. Brief 6 items M ~5-8h
Trader avec 7 conditions DEC-050 acceptance + cible empirique taux faux
positifs Miss Monde ≤ 20% post-remédiation.*
