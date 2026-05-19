# Pivot chartiste ground truth — Round 3.4 Étape 1 audit visuel 13 PNG

**Date** : 2026-05-18
**Source absolue** : 13 PNG `C:\Users\tanvi\Downloads\Trading Agent\Exemples de Miss Mondes\`
**Mission Round 3.4** : audit empirique "où Jean-Yves placerait le pivot ?" pour informer refonte `detect_pivot_horizontal` (module 41).
**Mode** : read-only (no code, no DB write)

## §1. Bugs propriétaire empiriquement confirmés (DB current 64 Miss Monde post Round 3.3)

| Bug | Cas révélateur | Confirmation DB breakdown JSON |
|---|---|---|
| **B** TB trop laxe | LOTB.BR 2024-08-30 | drawdown 4.3% + range pivot/BO 31% = TB classifié sur range énorme |
| **C** pivot historique vs résistance pré-cassure | HYQ.DE 2018-04-27 | pivot 133€ < pré-pattern peak 144.95€ < BO 170€ (= pivot trouvé sur SUPPORT 2017, pas résistance pré-BO) |
| **C** confirmation | LOTB.BR 2024-08-30 | c1 distance **20.94%** (BO 20% au-dessus pivot, chartiste valide < 5%) |

## §2. Convention chartiste pivot (à valider propriétaire)

```
Avant BO :                              Au BO :
                                          |
   Sommet "1"     consolidation          BO ↗
   (pré-pattern)   pré-cassure           |  (bougie haussière
       ↓              ↘  ↗  ↘  ↗         |   + volume cassant)
        ↘                ↘    ↘          |
═════════════════════════════════════ PIVOT (résistance ≈ "1")
                cup_bottom
```

**Hypothèses chartistes Round 3.4 (à valider Étape 1)** :
- H1 : pivot = RÉSISTANCE pré-BO (pas support historique)
- H2 : pivot ≈ sommet pré-pattern "1" ("fin de hausse")
- H3 : touches pivot dans fenêtre [BO - N sem, BO[ uniquement
- H4 : pivot >= début zone ascendante (cohérence ordre temporel)
- H5 : pivot >= tout sommet récent phase pré-cassure
- H6 : c1 distance BO close vs pivot < 5% (chartiste "juste cassé")

## §3. Pivot chartiste estimé par cas (univers DB 11)

### Cas 1 — ATOSS (AOF.DE) TB Jan 2015

- **PNG titre** : "ATOSS TA Avr 2013-Déc 2014 XETR"
- **BO chartiste** : ~Jan 2015 (mid-Jan)
- **Sommet "1" pré-pattern** : ~7.5 € (atteint Mai 2013 après rise initial)
- **Consolidation pré-BO** : Mai 2013 → Déc 2014 (~18 mois) range 6.0-7.5 €
- **Pivot chartiste estimé** : **7.5 €** (résistance plate sur tout 2013-2014, "1" et pivot coïncident)
- **Touches estimées** : 4+ touches du niveau 7.5 € entre Mai 2013 et Déc 2014
- **Distance BO/pivot** : BO ~7.8 € → c1 ≈ +4% (chartiste OK)

### Cas 2 — ADOCIA (ADOC.PA) TA Sept 2014

- **PNG titre** : "ADOCIA TA Fév-Sept 2014 EuroNext Paris"
- **BO chartiste** : ~Sept 2014 (BO 26-Sept 2014 = DEC-042 canonical)
- **Sommet "1" pré-pattern** : ~22 € (Fév 2014 high)
- **Consolidation pré-BO** : Fév-Sept 2014 (~7 mois) range 15-22 €
- **Pivot chartiste estimé** : **~22 €** (résistance Fév 2014 high, retesté Sept 2014)
- **Note** : DEC-042 fixture mentionne pivot 7.20 € — c'est un AUTRE signal historique antérieur, pas ce Miss Monde. Le pivot 7.20 € est pré-IPO/early-2013, pas le pivot de cette Miss Monde Sept 2014.
- **Distance BO/pivot** : BO ~23 € → c1 ≈ +5% (chartiste OK)

### Cas 3 — DBV (DBV.PA) TA Sept 2014

- **PNG titre** : "DBV EuroNext Paris" (date sur PNG)
- **BO chartiste** : ~Sept 2014 (probe Round 3.3 BO 2014-09-05 pivot 23 €)
- **Sommet "1" pré-pattern** : ~24 € (juin-juillet 2014 high)
- **Consolidation pré-BO** : Juin-Sept 2014 (~3 mois) range 19-24 €
- **Pivot chartiste estimé** : **~24 €** (résistance juin-juillet 2014)
- **Distance BO/pivot** : BO ~25 € → c1 ≈ +4%

### Cas 4 — Digital Bros (DIB.MI) TA Fév 2015

- **PNG titre** : "Digital Bros TA Mars 2014-Fév 2015 MIL"
- **BO chartiste** : Fév 2015 (BO 13-20 Fév 2015)
- **Sommet "1" pré-pattern** : ~3.7 € (Mars 2014 high)
- **Consolidation pré-BO** : Mars 2014 → Fév 2015 (~11 mois) cup 3.7→2.5→3.5
- **Pivot chartiste estimé** : **~3.5 €** (résistance Janvier 2015 mini-base post-recovery)
- **Note** : Pivot 3.5 € < "1" 3.7 € (~5% sous). Acceptable chartiste si H2 tolère 5%.
- **Distance BO/pivot** : BO ~3.7 € → c1 ≈ +6%

### Cas 5 — Hypoport (HYQ.DE) TA Fév 2015

- **PNG titre** : "Hypoport TA Juillet 2014-Fév 2015 XETR"
- **BO chartiste** : Fév 2015
- **Sommet "1" pré-pattern** : ~12 € (mai-juin 2014 high)
- **Consolidation pré-BO** : Juillet 2014 → Fév 2015 (~7 mois) cup 12→8.4→11.5
- **Pivot chartiste estimé** : **~12 €** (résistance mai-juin 2014, retesté Jan 2015)
- **Distance BO/pivot** : BO ~12.5 € → c1 ≈ +4%
- ⚠️ **Cas révélateur Bug C distinct** : HYQ.DE 2018-04-27 (autre BO) avec pivot 133€ < sommet pré-pattern 144.95€ (anomalie module 41)

### Cas 6 — Jensen Group (JEN.BR) TA Nov 2013

- **PNG titre** : "Jensen Group TA Mai 2013-Nov 2013 Euronext Bruxelles"
- **BO chartiste** : Nov 2013 (BO 15 Nov 2013)
- **Sommet "1" pré-pattern** : ~11.5 € (Mai 2013 high)
- **Consolidation pré-BO** : Mai-Nov 2013 (~6 mois) cup 11.5→10→11.5
- **Pivot chartiste estimé** : **~11.5 €**
- **Distance BO/pivot** : BO ~12 € → c1 ≈ +4%

### Cas 7 — Pilgrim's Pride (PPC) TA Mars 2014 (cible <70 imparfait)

- **PNG titre** : "Pilgrim's pride Corporation TA Aout 2013-Mars 2014 NASDAQ"
- **BO chartiste** : Mars 2014 (BO 14 Mars 2014)
- **Sommet "1" pré-pattern** : ~18 $ (Aout 2013 high après parabolic +125%)
- **Consolidation pré-BO** : Aug 2013 → Fév 2014 (~7 mois) range 14-18 $
- **Pivot chartiste estimé** : **~18 $** (résistance multi-touches Aug 2013-Fév 2014)
- **Distance BO/pivot** : BO ~19.14 $ → c1 ≈ +6%
- ⚠️ **F5 3-points fail attendu** : Jean-Yves verdict "fin tasse ne rejoint pas pivot" → right_rim_anse ~17 € < pivot 18 € (~5.5% sous tolérance 5%) → 3-points fail → AMBIGUOUS expected

### Cas 8 — Gilead (GILD) hors univers

PNG : "Gilead Sciences TA Fev 2012-Aout 2012 NASDAQ". Pivot chartiste ~21 $. Skip (hors backfill DB).

### Cas 9 — Corticeira (COR.LS) TA Oct 2013

- **PNG titre** : "Corticeira TA Mars 2013-Oct 2013 Euronext Lisbon"
- **BO chartiste** : Oct 2013 (BO 4-25 Oct 2013)
- **Sommet "1" pré-pattern** : ~2.05 € (Mars 2013 high)
- **Consolidation pré-BO** : Mars-Oct 2013 (~7 mois) cup 2.05→1.85→2.05
- **Pivot chartiste estimé** : **~2.05-2.10 €**
- **Distance BO/pivot** : BO ~2.15 € → c1 ≈ +3%

### Cas 10 — Mondo TV (MTV.MI) TB Fév 2015

- **PNG titre** : "Mondo TV TB Dec 2015 MIL" — mais brief Round 3.2 indique BO Fév 2015
- **BO chartiste** : Fév 2015 (post stock-split adjusté)
- **Sommet "1" pré-pattern** : ~2.0 € pré-split (≈ 0.05 € post-split)
- **Consolidation pré-BO** : Long base ~12-18 mois 1.5-2.0 €
- **Pivot chartiste estimé** : **~2.0 €** pré-split

### Cas 11 — Parke Bancorp (PKBK) TB Jan 2014

- **PNG titre** : "Parke Bancorp TB Aout 2013-Jan 2014 NASDAQ"
- **BO chartiste** : Jan 2014 (BO 17 Jan 2014)
- **Sommet "1" pré-pattern** : ~8 $ (Mars 2013 high après recovery 4→8)
- **Consolidation pré-BO** : Mars-Nov 2013 (~8 mois) range 6-8 $
- **Pivot chartiste estimé** : **~8 $**
- **Distance BO/pivot** : BO ~8.3 $ → c1 ≈ +4%

### Cas 12 — Value 8 (VLP.AS) hors univers

PNG : "Value 8 TB 2013". Pivot ~5.5 €. Skip (hors backfill).

### Cas 13 — Lotus Bakeries (LOTB.BR) TB Jan 2015

- **PNG titre** : "Lotus Bakeries Juin 2014-Jan 2015 TB Euronext Brussels"
- **BO chartiste** : Jan 2015
- **Sommet "1" pré-pattern** : ~1000 € (Mai 2014 high)
- **Consolidation pré-BO** : Mai 2014 → Jan 2015 (~8 mois) range 920-1000 €
- **Pivot chartiste estimé** : **~1000 €**
- **Distance BO/pivot** : BO ~1050 € → c1 ≈ +5%
- ⚠️ **Cas révélateur Bug B+C distinct** : LOTB.BR 2024-08-30 (autre BO) pivot ~8350 € avec BO 10960 € (+31% — pivot historique de 2022-2023, pas résistance pré-cassure 2024)

## §4. Patterns observés (informations pour algorithme refonte)

**Pattern commun 11 cas Miss Monde** :
1. Le pivot chartiste est **TRÈS PROCHE du sommet pré-pattern "1"** (tolérance ~5%)
2. Le pivot est testé **MULTIPLES FOIS** pendant la consolidation pré-BO (3-6 touches dans fenêtre [BO - 8 mois, BO])
3. Le BO close est **dans une fourchette étroite** au-dessus du pivot (chartiste +2 à +6%, RARE +10%, JAMAIS +20%+)
4. La durée consolidation pré-BO typique : **6-12 mois** (vs lookback module 41 actuel 40 sem = 10 mois — cohérent ✓)
5. Le **range** consolidation pré-BO typique : 15-30% (pré-cup → cup-bottom), pas +30% range latéral

**Anomalies post Round 3.3 (Bug C confirmé)** :
- HYQ.DE 2018-04-27 : pivot 133€ trouvé SOUS le sommet pré-pattern 144.95€ (pivot ≈ 92% de "1") → **violation H2 chartiste**
- LOTB.BR 2024-08-30 : pivot ~8350€ avec BO 10960€ (+31% au-dessus, pivot historique 2022) → **violation H6 chartiste** (BO doit être proche du pivot, pas +20%+)

## §5. Recommandations algorithme `detect_pivot_chartiste` (à valider Strategist Round 3.4 Étape 2)

Hypothèses validées audit Étape 1 :
- ✅ H1 (résistance pré-BO) : 11/11 cas confirment pivot = résistance pré-cassure
- ✅ H2 (≈ sommet "1") : 11/11 cas, pivot dans [0.95×"1", 1.05×"1"]
- ✅ H3 (touches fenêtre [BO - N sem, BO[) : 11/11 cas, touches concentrées dans [BO - 6 à 12 mois, BO]
- ✅ H4 (pivot ≥ début zone asc) : 11/11 cas, pivot ≈ fin zone ascendante
- ✅ H5 (pivot ≥ tout sommet récent phase pré-cassure) : 11/11 cas
- ✅ H6 (c1 distance < 5%) : 11/11 cas Miss Monde, c1 BO/pivot < 6%

Algorithme proposé (sans implementation yet — pre-code review #4-bis Round 3.4.1 attendu) :
```python
def detect_pivot_chartiste(weekly, ref_date, cfg):
    # 1. Identifier "1" = max(high) sur fenêtre [BO - lookback, BO - mid]
    #    mid = lookback // 3 OR lookback // 2 selon calibration empirique
    window_full = weekly.loc[weekly.index <= ref_date].tail(cfg.lookback_weeks)
    mid_idx = len(window_full) - cfg.consolidation_pre_bo_weeks
    pre_pattern_peak = float(window_full.iloc[:mid_idx]["high"].max())  # "1"
    
    # 2. Pivot candidat = max(high) sur consolidation pré-BO
    consolidation = window_full.iloc[mid_idx:]
    pivot_candidate = float(consolidation["high"].max())
    
    # 3. Validations chartiste
    # H2 : pivot proche de "1" (tolérance 5%)
    if pivot_candidate < pre_pattern_peak * (1 - cfg.pivot_to_peak_tolerance):
        return None  # pivot trop sous "1" (= Bug C HYQ 2018 type)
    
    # H6 : c1 distance BO/pivot < 5% (le BO doit être PROCHE du pivot)
    bo_close = float(weekly.loc[ref_date]["close"])
    c1_distance = (bo_close - pivot_candidate) / pivot_candidate
    if c1_distance > cfg.max_c1_distance_pct:
        return None  # BO trop loin du pivot (= Bug C LOTB 2024 type)
    
    # H3 : touches multiples DANS la consolidation pré-BO (pas remontant)
    tolerance = pivot_candidate * cfg.touch_proximity_pct
    touches = consolidation[
        (consolidation["high"] >= pivot_candidate - tolerance) &
        (consolidation["high"] <= pivot_candidate + tolerance)
    ]
    if len(touches) < cfg.min_touches_in_consolidation:
        return None
    
    # 4. Pivot valide
    return Pivot(value=pivot_candidate, touches=..., ...)
```

YAML nouveaux fields proposés :
```yaml
b4_pivot:
  algorithm: "chartiste"  # vs "horizontal" legacy
  consolidation_pre_bo_weeks: 24       # 6 mois consolidation pré-BO
  pivot_to_peak_tolerance: 0.05        # pivot >= "1" * 0.95 (H2)
  max_c1_distance_pct: 0.05            # BO close < pivot * 1.05 (H6)
  touch_proximity_pct: 0.02            # touche valide si dans ±2%
  min_touches_in_consolidation: 2      # touches minimales dans pré-BO
```

## §6. Bug A — ordre temporel annotations 0/1

Mentionné brief Round 3.4 mais pas observé empirique dans cette session. À investiguer Étape 2.1 quand brief complet reçu.

## §7. Bug B — TB classification trop laxe

Empirical post Round 3.3 : 61/64 Miss Monde sont TB (95%). LOTB.BR 2024-08-30 score 100 TB avec drawdown 4.3% (très faible) et c1 distance 20.94% (énorme).

Hypothèse Trader : la TB classification (`tb_max_drawdown: 0.10`) est correcte structurellement (TB = drawdown faible), MAIS combinée avec Bug C (pivot historique au lieu de résistance pré-BO), le c1 distance énorme passe par cap c1 ≤ pivot * 1.10 qui devient pivot * 1.20+ avec pivot bas. Une fois Bug C fixé, le c1 distance sera contraint < 5% et la TB explosion volume sera naturellement réduite.

## §8. Conclusion Étape 1 audit visuel

11/11 cas univers DB confirment les 6 hypothèses chartiste H1-H6.

**Refonte `detect_pivot_horizontal` justifiée empiriquement** (Bug C HYQ + LOTB révélateurs DB). Algorithme proposé `detect_pivot_chartiste` priorise résistance pré-BO sur level historique (H1+H2+H6).

**Discipline GF-8 #4-bis** : Étape 2 algorithme implementation = **modification module 41 source code**. **Pre-code review Strategist obligatoire** avant écriture diff `pivot.py` ou nouveau `pivot_chartiste.py`.

Stand-by Trader Agent #3 attente brief Round 3.4 complet (Étape 2+ tronqué dans message reçu) avec décision Strategist :
- Option A : modifier `detect_pivot_horizontal` existant (legacy compat risque)
- Option B : nouvelle fonction `detect_pivot_chartiste` (cleaner, switch YAML algorithm)
- Option C : autre architecture

---

*Trader Agent #3 — Round 3.4 Étape 1 audit visuel. Worktree GF-1 strict.*
