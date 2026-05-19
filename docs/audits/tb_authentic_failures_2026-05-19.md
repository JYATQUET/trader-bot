# Probe diagnostic _is_tb_authentic — Round 3.4.2 Étape 2

**Date** : 2026-05-19T06:39:42Z
**Mode** : read-only OHLCV cache
**Empirical context** : DB current 0 TB total (8956 signaux) post backfill #9 = _is_tb_authentic trop strict.

## §1. Configuration YAML courante (post Round 3.4)

| Param | Valeur |
|---|---|
| tb_max_range_pct | 0.12 (12.0%) |
| tb_max_bb_cv | 0.05 (5.0%) |
| tb_duration_min_weeks | 4 |
| tb_duration_max_weeks | 12 |

## §2. Tableau synthèse 5 cas

| Ticker | BO | Catégorie | tight_count | Best dur PASS | Range@8w | BB CV@8w | Verdict default | Verdict relax (15%/8%) |
|---|---|---|---|---|---|---|---|---|
| PKBK | 2014-01-10 | TB-ecole | 27 | None | 7.2% | nan% | FAIL (TB→AMBIGUOUS) | FAIL |
| LOTB.BR | 2015-01-16 | TB-ecole | 0 | None | 7.79% | nan% | FAIL (TB→AMBIGUOUS) | FAIL |
| ADOC.PA | 2014-09-19 | TA-comp | 0 | None | 124.97% | nan% | FAIL (TB→AMBIGUOUS) | FAIL |
| DBV.PA | 2014-09-05 | TA-comp | 0 | None | 23.55% | nan% | FAIL (TB→AMBIGUOUS) | FAIL |
| COR.LS | 2013-10-04 | TA-comp | 32 | None | 6.97% | nan% | FAIL (TB→AMBIGUOUS) | FAIL |

## §3. Détail PKBK BO 2014-01-10 (TB-ecole)

- **tight_count** (back from BO, band 6.91-7.79) : **27** sem
  - Critère durée [4, 12] : ❌ FAIL
- **median_recent** (last 8 close median) : 7.35

**Range + BB CV par durée fenêtre** :

| Durée (sem) | Range % | BB CV % | Range PASS (<12%) | BB CV PASS (<5%) |
|---|---|---|---|---|
| 4 | 4.9% | nan% | ✅ | ❌ |
| 6 | 7.2% | nan% | ✅ | ❌ |
| 8 | 7.2% | nan% | ✅ | ❌ |
| 10 | 7.17% | nan% | ✅ | ❌ |
| 12 | 7.35% | nan% | ✅ | ❌ |
| 14 | 8.03% | nan% | ✅ | ❌ |
| 16 | 8.07% | nan% | ✅ | ❌ |
| 20 | 10.87% | nan% | ✅ | ❌ |
| 25 | 10.9% | 1.26% | ✅ | ✅ |
| 32 | 23.48% | 57.87% | ❌ | ❌ |

## §3. Détail LOTB.BR BO 2015-01-16 (TB-ecole)

- **tight_count** (back from BO, band 869.08-980.02) : **0** sem
  - Critère durée [4, 12] : ❌ FAIL
- **median_recent** (last 8 close median) : 924.55

**Range + BB CV par durée fenêtre** :

| Durée (sem) | Range % | BB CV % | Range PASS (<12%) | BB CV PASS (<5%) |
|---|---|---|---|---|
| 4 | 7.63% | nan% | ✅ | ❌ |
| 6 | 7.8% | nan% | ✅ | ❌ |
| 8 | 7.79% | nan% | ✅ | ❌ |
| 10 | 7.81% | nan% | ✅ | ❌ |
| 12 | 7.79% | nan% | ✅ | ❌ |
| 14 | 8.32% | nan% | ✅ | ❌ |
| 16 | 8.33% | nan% | ✅ | ❌ |
| 20 | 9.3% | nan% | ✅ | ❌ |
| 25 | 9.29% | 28.11% | ✅ | ❌ |
| 32 | 10.44% | 19.88% | ✅ | ❌ |

## §3. Détail ADOC.PA BO 2014-09-19 (TA-comp)

- **tight_count** (back from BO, band 15.51-17.49) : **0** sem
  - Critère durée [4, 12] : ❌ FAIL
- **median_recent** (last 8 close median) : 16.50

**Range + BB CV par durée fenêtre** :

| Durée (sem) | Range % | BB CV % | Range PASS (<12%) | BB CV PASS (<5%) |
|---|---|---|---|---|
| 4 | 89.95% | nan% | ❌ | ❌ |
| 6 | 111.75% | nan% | ❌ | ❌ |
| 8 | 124.97% | nan% | ❌ | ❌ |
| 10 | 127.72% | nan% | ❌ | ❌ |
| 12 | 133.03% | nan% | ❌ | ❌ |
| 14 | 133.03% | nan% | ❌ | ❌ |
| 16 | 134.06% | nan% | ❌ | ❌ |
| 20 | 162.59% | nan% | ❌ | ❌ |
| 25 | 166.88% | 31.83% | ❌ | ❌ |
| 32 | 182.68% | 28.06% | ❌ | ❌ |

## §3. Détail DBV.PA BO 2014-09-05 (TA-comp)

- **tight_count** (back from BO, band 18.88-21.29) : **0** sem
  - Critère durée [4, 12] : ❌ FAIL
- **median_recent** (last 8 close median) : 20.09

**Range + BB CV par durée fenêtre** :

| Durée (sem) | Range % | BB CV % | Range PASS (<12%) | BB CV PASS (<5%) |
|---|---|---|---|---|
| 4 | 22.27% | nan% | ❌ | ❌ |
| 6 | 23.76% | nan% | ❌ | ❌ |
| 8 | 23.55% | nan% | ❌ | ❌ |
| 10 | 23.55% | nan% | ❌ | ❌ |
| 12 | 23.55% | nan% | ❌ | ❌ |
| 14 | 25.34% | nan% | ❌ | ❌ |
| 16 | 28.03% | nan% | ❌ | ❌ |
| 20 | 43.72% | nan% | ❌ | ❌ |
| 25 | 43.72% | 3.75% | ❌ | ✅ |
| 32 | 53.15% | 5.63% | ❌ | ❌ |

## §3. Détail COR.LS BO 2013-10-04 (TA-comp)

- **tight_count** (back from BO, band 1.89-2.13) : **32** sem
  - Critère durée [4, 12] : ❌ FAIL
- **median_recent** (last 8 close median) : 2.01

**Range + BB CV par durée fenêtre** :

| Durée (sem) | Range % | BB CV % | Range PASS (<12%) | BB CV PASS (<5%) |
|---|---|---|---|---|
| 4 | 3.48% | nan% | ✅ | ❌ |
| 6 | 6.97% | nan% | ✅ | ❌ |
| 8 | 6.97% | nan% | ✅ | ❌ |
| 10 | 7.44% | nan% | ✅ | ❌ |
| 12 | 8.93% | nan% | ✅ | ❌ |
| 14 | 11.94% | nan% | ✅ | ❌ |
| 16 | 11.97% | nan% | ✅ | ❌ |
| 20 | 12.03% | nan% | ❌ | ❌ |
| 25 | 12.12% | 1.17% | ❌ | ✅ |
| 32 | 18.14% | 6.95% | ❌ | ❌ |