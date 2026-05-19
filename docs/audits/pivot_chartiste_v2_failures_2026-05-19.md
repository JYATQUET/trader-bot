# Probe diagnostic detect_pivot_chartiste v2 — Round 3.4.2 Étape 1

**Date** : 2026-05-19T06:36:03Z
**Mode** : read-only OHLCV cache + DB (no write)
**Source** : Round 3.4.2 Strategist GO diagnostic profond avant tuning

## §1. Configuration YAML courante (post Round 3.4)

| Param | Valeur |
|---|---|
| lookback_max_weeks | 52 |
| pre_pattern_weeks | 13 |
| pivot_to_sommet_tol_pct (H2) | 0.05 (5.0%) |
| c1_max_distance_pct (H6) | 0.05 (5.0%) |
| min_touches (H3) | 2 |
| touches_tolerance_pct | 0.02 |

## §2. Tableau diagnostic 5 cas d'école

| Ticker | BO | Pivot estimé (Étape 1) | Pivot v2 calculé | Sommet | Δ sommet | c1 dist | Touches | H fail |
|---|---|---|---|---|---|---|---|---|
| ADOC.PA | 2014-09-19 | 22.00 | **24.76** | 20.00 | +23.80% | +24.39% | 1/2 | **H6 (c1 distance > tol)** |
| DBV.PA | 2014-09-05 | 24.00 | **21.70** | 23.50 | -7.66% | +1.52% | 2/2 | **H2 (pivot < sommet * (1 - tol))** |
| COR.LS | 2013-10-04 | 2.05 | **2.10** | 2.10 | +0.00% | -3.81% | 3/2 | **ALL_PASS** |
| PKBK | 2014-01-10 | 8.00 | **7.58** | 7.57 | +0.11% | -1.09% | 11/2 | **ALL_PASS** |
| LOTB.BR | 2015-01-16 | 1000.00 | **956.95** | 989.95 | -3.33% | +2.92% | 6/2 | **ALL_PASS** |

## §3. Détail ADOC.PA BO 2014-09-19

- **Pivot chartiste estimé (Étape 1)** : 22.00
- **Window** : 2013-09-27 → 2014-09-19 (52 sem)
- **Sommet pré-pattern** : 20.0000 (2014-02-14)
- **Pivot candidat v2** : 24.7600 (2014-09-12)
  - Écart vs pivot estimé Étape 1 : +12.55%
- **H2 test** (pivot >= sommet * 0.95) : ✅ PASS
  - delta sommet : +23.80% (threshold -5%, pivot doit être >= 19.0000)
- **H6 test** (|c1_distance| <= 5%) : ❌ FAIL
  - BO close 30.8000, c1 distance : +24.39%
- **H3 test** (touches >= 2) : ❌ FAIL
  - touches count : 1 (tolerance ±2%)
  - touches dates : 2014-09-12
- **Verdict global** : H6 (c1 distance > tol)

## §3. Détail DBV.PA BO 2014-09-05

- **Pivot chartiste estimé (Étape 1)** : 24.00
- **Window** : 2013-09-13 → 2014-09-05 (52 sem)
- **Sommet pré-pattern** : 23.5000 (2014-02-21)
- **Pivot candidat v2** : 21.7000 (2014-08-29)
  - Écart vs pivot estimé Étape 1 : -9.58%
- **H2 test** (pivot >= sommet * 0.95) : ❌ FAIL
  - delta sommet : -7.66% (threshold -5%, pivot doit être >= 22.3250)
- **H6 test** (|c1_distance| <= 5%) : ✅ PASS
  - BO close 22.0300, c1 distance : +1.52%
- **H3 test** (touches >= 2) : ✅ PASS
  - touches count : 2 (tolerance ±2%)
  - touches dates : 2014-08-22, 2014-08-29
- **Verdict global** : H2 (pivot < sommet * (1 - tol))

## §3. Détail COR.LS BO 2013-10-04

- **Pivot chartiste estimé (Étape 1)** : 2.05
- **Window** : 2012-10-12 → 2013-10-04 (52 sem)
- **Sommet pré-pattern** : 2.1000 (2013-03-22)
- **Pivot candidat v2** : 2.1000 (2013-08-30)
  - Écart vs pivot estimé Étape 1 : +2.44%
- **H2 test** (pivot >= sommet * 0.95) : ✅ PASS
  - delta sommet : +0.00% (threshold -5%, pivot doit être >= 1.9950)
- **H6 test** (|c1_distance| <= 5%) : ✅ PASS
  - BO close 2.0200, c1 distance : -3.81%
- **H3 test** (touches >= 2) : ✅ PASS
  - touches count : 3 (tolerance ±2%)
  - touches dates : 2013-08-09, 2013-08-16, 2013-08-30
- **Verdict global** : ALL_PASS

## §3. Détail PKBK BO 2014-01-10

- **Pivot chartiste estimé (Étape 1)** : 8.00
- **Window** : 2013-01-18 → 2014-01-10 (52 sem)
- **Sommet pré-pattern** : 7.5702 (2013-09-13)
- **Pivot candidat v2** : 7.5785 (2013-10-25)
  - Écart vs pivot estimé Étape 1 : -5.27%
- **H2 test** (pivot >= sommet * 0.95) : ✅ PASS
  - delta sommet : +0.11% (threshold -5%, pivot doit être >= 7.1917)
- **H6 test** (|c1_distance| <= 5%) : ✅ PASS
  - BO close 7.4959, c1 distance : -1.09%
- **H3 test** (touches >= 2) : ✅ PASS
  - touches count : 11 (tolerance ±2%)
  - touches dates : 2013-10-18, 2013-10-25, 2013-11-01, 2013-11-08, 2013-11-15, 2013-11-22, 2013-11-29, 2013-12-06, 2013-12-13, 2013-12-27, 2014-01-03
- **Verdict global** : ALL_PASS

## §3. Détail LOTB.BR BO 2015-01-16

- **Pivot chartiste estimé (Étape 1)** : 1000.00
- **Window** : 2014-01-24 → 2015-01-16 (52 sem)
- **Sommet pré-pattern** : 989.9500 (2014-07-04)
- **Pivot candidat v2** : 956.9500 (2015-01-09)
  - Écart vs pivot estimé Étape 1 : -4.30%
- **H2 test** (pivot >= sommet * 0.95) : ✅ PASS
  - delta sommet : -3.33% (threshold -5%, pivot doit être >= 940.4525)
- **H6 test** (|c1_distance| <= 5%) : ✅ PASS
  - BO close 984.8500, c1 distance : +2.92%
- **H3 test** (touches >= 2) : ✅ PASS
  - touches count : 6 (tolerance ±2%)
  - touches dates : 2014-10-24, 2014-10-31, 2014-11-07, 2014-11-28, 2015-01-02, 2015-01-09
- **Verdict global** : ALL_PASS

## §4. Synthèse fails

Décompte fails par hypothèse :

- **ALL_PASS** : 3/5 cas
- **H6 (c1 distance > tol)** : 1/5 cas
- **H2 (pivot < sommet * (1 - tol))** : 1/5 cas