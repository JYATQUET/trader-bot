# Miss Mondes ground truth audit — Round 3.1 module 44

**Date** : 2026-05-18
**Source absolue** : `C:\Users\tanvi\Downloads\Trading Agent\Exemples de Miss Mondes\`
(13 PNG charts TradingView weekly chartistement validés par propriétaire)
**Trader** : Agent #3 worktree `claude/thirsty-goldwasser-4cebf1`
**Mission** : Calibration empirique YAML DEC-050 vs ground truth Jean-Yves

## §1. Synthèse 13 cas

| # | PNG | Ticker | Univers DB | Pattern | BO chartiste estimé | Pivot estimé |
|---|---|---|---|---|---|---|
| 1 | ATOSS TA Avr 2013-Déc 2014 XETR | AOF.DE | ✅ | TA (long base) | Nov-Déc 2014 | ~7.5€ |
| 2 | ADOCIA TA Fév-Sept 2014 EuroNext Paris | ADOC.PA | ✅ | TA | Sept 2014 | ~7.20€ |
| 3 | DBV EuroNext Paris (sans date dans titre) | DBV.PA | ✅ | TA shallow | ~Sept-Nov 2014 | ~20€ |
| 4 | Digital Bros TA Mars 2014-Fév 2015 MIL | DIB.MI | ✅ | TA | Fév 2015 | ~3.5€ |
| 5 | Hypoport TA Juil 2014-Fév 2015 XETR | HYQ.DE | ✅ | TA | Fév 2015 | ~9.5€ |
| 6 | Jensen Group TA Mai-Nov 2013 EuroNext Bruxelles | JEN.BR | ✅ | TA | Nov 2013 | ~11.5€ |
| 7 | Pilgrim's Pride TA Août 2013-Mars 2014 NASDAQ | PPC | ✅ | TA | **Mars 2014** | ~18€ |
| 8 | Gilead Sciences TA Fév-Août 2012 NASDAQ | GILD | ❌ hors univers | TA | Août 2012 | ~21$ |
| 9 | Corticeira TA Mars-Oct 2013 EuroNext Lisbon | COR.LS | ✅ | TA | Oct-Nov 2013 | ~2.05€ |
| 10 | Mondo TV TB Déc 2015 MIL | MTV.MI | ✅ | TB | Déc 2015 | ~1.7€ (post-split ~0.046) |
| 11 | Parke Bancorp TB Août 2013-Jan 2014 NASDAQ | PKBK | ✅ | TB | Jan 2014 | ~8$ |
| 12 | Value 8 TB 2013 EuroNext Amsterdam | VLP.AS | ❌ hors univers | TB | fin 2013 | ~5.5€ |
| 13 | Lotus Bakeries Juin 2014-Jan 2015 TB EuroNext Brussels | LOTB.BR | ✅ | TB | Jan 2015 | ~920-1000€ |

**11/13 dans univers DB current** (univers backfill : ADOC.PA, AOF.DE, COR.LS,
DBV.PA, DIB.MI, HYQ.DE, JEN.BR, LOTB.BR, MTV.MI, PKBK, PPC).

## §2. Caractéristiques chartistes visuelles par cas (univers DB)

### Cas 1 — ATOSS (AOF.DE) TA Avr 2013-Déc 2014

- **Zone ascendante préalable** : début 2013 sharp rise 4.9 → 7.5€ (slope élevé, ~3-4 mois)
- **Base latérale** : Mai 2013 → Nov 2014 (~18 mois) range 6.0-7.5€
- **Drawdown base** : 7.5 → 5.9 ≈ 21% (cohérent ta_min_drawdown 0.18)
- **Type** : visuellement = TIGHT BASE LONGUE (pas U-shape clair, plutôt rectangle/coffre)
- **Lèvre droite pré-BO** : revient à 7.5€ Sept-Oct 2014 = OK rim recovery
- **Anse** : 4-5 sem près 7.5 Oct-Nov 2014
- **BO** : Nov-Déc 2014 close > 7.5 vol 1.5x+
- **Pivot** : ~7.5€

### Cas 2 — ADOCIA (ADOC.PA) TA Fév-Sept 2014

- **Référence canonical DEC-042** : déjà fixture ground truth (BO 2014-09-26, pivot 7.20€)
- **Structure** : Trend 2013 5→10€, cup + handle Fév-Sept 2014, BO Sept 2014

### Cas 3 — DBV (DBV.PA) TA — date BO sur PNG

- **Trend ascendant** : 2013 (3€) → mi-2014 (20€) = +666% sur ~18 mois (PARABOLIC!)
- **Base** : été 2014 → fin 2014 plate ~18-22€ (~4-5 mois)
- **Lèvre droite pré-BO** : remonte à 22€ Nov-Déc 2014
- **BO** : Déc 2014-Jan 2015 → 50€+
- **Pivot** : ~22€
- **Note** : gain pré-pattern parabolic ~666% → malus parabolic 30%/24sem va déclencher !

### Cas 4 — Digital Bros (DIB.MI) TA Mars 2014-Fév 2015

- **Trend ascendant** : 2013 1.3 → 3.7€ (peak Mars 2014)
- **Cup** : Mars 2014 → Jan 2015 : top 3.7 → bottom 2.5 (~Nov 2014) → recovery 3.3
- **Drawdown** : 3.7 → 2.5 = 32% (TA OK)
- **Handle** : Jan-Fév 2015 mini-base ~3.3€
- **BO** : Fév 2015 close > 3.5 → 10€
- **Pivot** : ~3.5€

### Cas 5 — Hypoport (HYQ.DE) TA Juil 2014-Fév 2015

- **Trend** : 2014 9.0 → 10.5 (modéré)
- **Cup** : Juil 2014 (10.5) → Nov 2014 (8.4) → recovery 11 = drawdown ~20% (TA OK, drawdown léger)
- **Handle** : Jan-Fév 2015 mini-base 11-12€
- **BO** : Fév 2015 close > 12.5 → 28+
- **Pivot** : ~12€

### Cas 6 — Jensen Group (JEN.BR) TA Mai-Nov 2013

- **Trend** : 2012 7-8€ → Mai 2013 11.5€ (sharp 50%+ in 6 months)
- **Cup** : Mai 2013 (11.5) → Sept 2013 (10) → recovery 11.5 = drawdown ~13% (zone grise TB/TA frontière)
- **Handle** : Oct-Nov 2013 mini-base ~11€
- **BO** : Nov 2013 close > 12 → 16
- **Pivot** : ~11.5€
- **Note** : drawdown 13% est entre tb_max 10% et ta_min 18% = **zone grise → side-fix F3 AMBIGUOUS** !

### Cas 7 — Pilgrim's Pride (PPC) TA Août 2013-Mars 2014

- **Trend** : Mai-Août 2013 : 8 → 18€ (parabolic +125% en 3 mois)
- **Base** : Août 2013 → Fév 2014 range 14-18€
- **Drawdown base** : 18 → 14 = 22% (TA OK)
- **Handle** : Fév-Mars 2014 mini-base 17-18€
- **BO** : Mars 2014 close > 18 → 30+
- **Pivot** : ~18€
- **⚠️ TENSION CRITIQUE** : Jean-Yves audit DEC-049 verdict "PPC 2014-03-14 score 103 = ❌ fin tasse ne rejoint pas pivot + score overflow". **Le PNG Miss Monde correspond exactement à ce signal**. La FP labeling était possiblement liée au cap overflow (Bug #4 fixé DEC-050) + au pivot detection sub-optimal, PAS au pattern lui-même.

### Cas 8 — GILD : hors univers (skip empirique, audit visuel seul)

### Cas 9 — Corticeira (COR.LS) TA Mars-Oct 2013

- **Trend** : 2012-Mars 2013 : 1.0 → 2.05€ (lent ~3 mois recovery)
- **Cup** : Mars (2.05) → Mai 2013 (1.85) → recovery 2.05 = drawdown ~10% (TB frontière)
- **Handle** : Sept-Oct 2013 mini-base 2.0
- **BO** : Oct-Nov 2013 close > 2.1 → 3.0
- **Pivot** : ~2.05-2.10€
- **Note fixture existante** : COR.LS BO 2013-11-01 pivot 2.10€ MUST DETECT (DEC-046 acceptance)

### Cas 10 — Mondo TV (MTV.MI) TB Déc 2015

- **Note** : ticker en valeur post-stock-split (close ~0.05€ vs PNG montre 1.7€)
- **Base latérale** : 2014-Déc 2015 longue (~12-18 mois) range ~1.5-2.0€ (post-split ~0.045-0.06)
- **BO** : Déc 2015 (post-split fixture DEC-042 : 2021-02-26 pivot 2.0€)
- **Note fixture existante** : MTV.MI BO 2021-02-26 pivot 2.0€ MUST DETECT

### Cas 11 — Parke Bancorp (PKBK) TB Août 2013-Jan 2014

- **Trend** : 2012-Mars 2013 : 4 → 8$ (sharp recovery)
- **Base latérale** : Mars-Nov 2013 range 6-8$ (~8 mois)
- **Tightness** : visuellement tight Bollinger
- **BO** : Jan 2014 close > 8 → 11+
- **Pivot** : ~8$

### Cas 13 — Lotus Bakeries (LOTB.BR) TB Juin 2014-Jan 2015

- **Trend** : 2013 600 → Mai 2014 980€
- **Base latérale** : Mai 2014-Jan 2015 range 920-1000€ (~8 mois)
- **Tightness** : très serrée Bollinger, slope plat
- **BO** : Jan-Fév 2015 close > 1000 → 1700+
- **Pivot** : ~1000€

## §3. Tension critique Miss Monde vs 7 FP Jean-Yves DEC-049

| Ticker | BO | Statut Miss Monde PNG | Statut audit Jean-Yves DEC-049 (FP) | Tension ? |
|---|---|---|---|---|
| PPC | 2014-03-14 | ✅ Miss Monde PNG #7 | ❌ FP catastrophique #1 | **OUI majeure** |
| AOF.DE | 2025-06-06 | (Miss Monde PNG est 2014-12, pas 2025) | ❌ FP #2 | NON (dates différentes) |
| JEN.BR | 2021-06-18 | (Miss Monde PNG est 2013-11, pas 2021) | ❌ FP #3 | NON (dates différentes) |
| HYQ.DE | 2016-05-27 | (Miss Monde PNG est 2015-02, pas 2016) | ❌ FP #4 | NON (dates différentes) |
| COR.LS | 2015-01-30 | (Miss Monde PNG est 2013-10, pas 2015) | ⚠️ partiel | NON (dates différentes) |
| PPC | 2015-01-16 | (Miss Monde PNG est 2014-03, pas 2015) | ❌ FP | NON (dates différentes) |
| COR.LS | 2014-01-31 | (Miss Monde PNG est 2013-10, pas 2014) | ❌ FP | NON (dates différentes) |

**Conclusion** : 6/7 FP Jean-Yves DEC-049 sont à des dates DIFFÉRENTES des Miss Mondes PNG → tuning YAML peut être strict sans contradiction.

**1/7 tension majeure** : **PPC 2014-03-14**. Le signal qui a été labellé FP par Jean-Yves est exactement le Miss Monde Pilgrim's Pride. Hypothèse : Jean-Yves a critiqué le score 103 overflow + pivot mal détecté + zone ascendante mal tracée, MAIS le pattern reste un Miss Monde valide.

**Action requise** : pour PPC 2014-03-14, **changer expected_score_band fixture DEC-050 de "faible" → "miss_monde"** (= MUST PASS). Le test FP doit être supprimé/inversé.

**Voir Étape 4** pour analyse complète + reconciliation.

## §4. Cibles empiriques calibration Round 3.1

Cible idéale post-tuning :
- **11/11 Miss Mondes (univers DB)** → score ≥ 75 (visible dashboard mode défaut)
- **8-9/11 Miss Mondes** → score ≥ 90 (Miss Monde quasi-parfaite)
- **6/7 FP Jean-Yves** → restent FAIL (score < 75 ou AMBIGUOUS) — **sauf PPC 2014-03-14** qui doit passer en Miss Monde
- **23 tests DEC-050** → 23/23 PASS (avec mise à jour fixture PPC 2014-03-14)
- **1545 tests baseline** → 1545/1545 PASS

## §5. Notes méthodologiques

- PNGs sont weekly TradingView → BO dates approximatives au quartile (semaine, parfois ±2 sem)
- Pivots estimés visuellement (±5-10% tolérance)
- Drawdown estimé visuellement
- L'audit DB Étape 2 va resserrer ces estimations en utilisant date_bo_weekly exacte + pivot.value du module 41
- Pour les cas avec parabolic pré-pattern (DBV : +666% trend 18 mois), le malus parabolic 30%/24sem va déclencher → impact score à mesurer

## §6. Étape 2-3 résultats empirique cartographie DB (post DEC-050 backfill #7)

DB state : 8956 signaux / 722 racines / 155 score≥75 / 17 Miss Monde affichés.

### 11 Miss Mondes ground truth — best match DB au BO chartiste

| # | Miss Monde | DB best match | Score | PT | Status |
|---|---|---|---|---|---|
| 1 | ATOSS AOF.DE Nov 2014 | 2014-11-28 | **95** | TB | ✅ PASS |
| 2 | ADOCIA ADOC.PA Sept 2014 | 2014-09-26 | **35** | TA | ❌ FAIL |
| 3 | DBV.PA Dec 2014 | 2014-12-19 | **20** | AMBIGUOUS | ❌ FAIL |
| 4 | Digital Bros DIB.MI Fév 2015 | 2015-02-20 | **93** | TA | ✅ PASS |
| 5 | Hypoport HYQ.DE Fév 2015 | 2015-02-06 | **90** | TA | ✅ PASS |
| 6 | Jensen JEN.BR Nov 2013 | 2013-11-15 | **95** | TA | ✅ PASS |
| 7 | PPC Mars 2014 | 2014-03-14 | **93** | TA | ✅ PASS (= tension PPC résolue post-DEC-050) |
| 8 | Corticeira COR.LS Nov 2013 | 2013-11-01 | **80** | AMBIGUOUS | ⚠️ PT downgrade (mais bonne_opp) |
| 9 | Mondo TV MTV.MI Déc 2015 | 2015-12-11 | **45** | TA | ❌ FAIL |
| 10 | Parke PKBK Jan 2014 | 2014-01-17 | **90** | TB | ✅ PASS |
| 11 | Lotus LOTB.BR Jan 2015 | 2015-01-16 | **95** | TB | ✅ PASS (ROOT direct) |

**Bilan empirique** : **7/11 PASS** (>=90), **3/11 FAIL** (<60), **1/11 PARTIAL** (80 mais PT AMBIGUOUS = COR.LS).

### Diagnostic structurel par cas FAIL (breakdown JSON)

#### ADOC.PA 2014-09-26 (score 35)
- **b1=0** : "post-crash recovery rejected (drawdown 39.8% > 30%)" → **RFC-3 reject**
- **b4=0** : "no pivot found" → **module 41 fail**
- **b6=0** : "no pivot for micro base" (cascade)
- **c1-c4=0** : "no pivot" (cascade)
- **malus=-10** : "parabolic gain 204.1% > 30% sur 24sem" → **malus parabolic strict**

#### DBV.PA 2014-12-19 (score 20)
- **b1=10** OK
- **b3=0** : "ambiguous (insufficient history)" → **OHLCV trop court (IPO Sept 2012, ~2 ans avant Dec 2014)**
- **b4=0** : "no pivot found" → **module 41 fail**
- **b5=0** : "slope 2.87%/sem > 2%" → **BB stability strict pour parabolic**
- **malus=-10** : "parabolic gain 120.7%" → **malus parabolic**

#### MTV.MI 2015-12-11 (score 45)
- **b1=10** OK + **b3=10** OK "TA drawdown 45.8%"
- **b4=0** : "no pivot found" → **module 41 fail (root cause)**
- **c1-c4=0** : cascade
- **malus=-10** : "parabolic gain 128.4%" → **malus parabolic**

#### COR.LS 2013-11-01 (score 80, PT AMBIGUOUS)
- **b1=0** : "no pre-pattern uptrend (slope 0.21%/w < 0.50%/w)" → **RFC-3 reject (Bug #3)**
- **b3=0** : "ambiguous (insufficient history)" → **OHLCV trop court**
- **b4=10** OK + **c1-c4 all 10** OK
- **malus=0** OK (pas de parabolic)

### Findings structurels

| # | Issue | Cas impactés | Type | Action |
|---|---|---|---|---|
| F1 | b4 pivot detector "no pivot found" | ADOC + DBV + MTV (3/4) | **module 41 algo** | Escalation Strategist Round 3.2 (préservé strict) |
| F2 | b1 RFC-3 max drawdown 30% strict | ADOC | YAML | **HOT tuning : 0.30 → 0.50** |
| F3 | b1 RFC-3 min_slope 0.5%/w strict | COR.LS 2013-11-01 | YAML | **HOT tuning : 0.005 → 0.002** |
| F4 | b3 "ambiguous insufficient history" | DBV + COR.LS | YAML (lookback) | MEDIUM : consolidation_lookback 40 → 26 ? |
| F5 | malus parabolic 30%/24sem trop strict | ADOC + DBV + MTV (IPO/recovery) | YAML | **HOT : parabolic_pre_base_gain_pct 0.30 → 1.50** |
| F6 | b5 BB slope 2%/sem trop strict | DBV (parabolic) | YAML | MEDIUM : sma20_slope_max 0.02 → 0.04 ? |

### 7 cas FP Jean-Yves DEC-049 — état post-DEC-050

| Cas FP | Score | PT | Root/Follow-up | Action recommandée |
|---|---|---|---|---|
| PPC 2014-03-14 | 93 | TA | fu-8337 | ✅ **Reclassifier en MISS MONDE** (= Pilgrim's Pride PNG) |
| AOF.DE 2025-06-06 | 90 | TA | fu-1520 | masqué dashboard (cluster) — pas critique |
| JEN.BR 2021-06-18 | 100 | TB | fu-5378 | masqué dashboard (cluster) — pas critique |
| HYQ.DE 2016-05-27 | 90 | TA | fu-4272 | masqué dashboard (cluster) — pas critique |
| COR.LS 2015-01-30 | 100 | TB | **ROOT** | ⚠️ **AFFICHÉ — vrai FP à downgrader** |
| PPC 2015-01-16 | 90 | TA | fu-8378 | masqué dashboard (cluster) — pas critique |
| COR.LS 2014-01-31 | 95 | TB | fu-1771 | masqué dashboard (cluster) — pas critique |

**Re-évaluation FP** : 6/7 "FP" sont follow-ups dédupliqués par module 43 → masqués en dashboard mode défaut (ne polluent pas l'audit visuel). Seul **COR.LS 2015-01-30 ROOT** est un vrai FP affiché. PPC 2014-03-14 est en fait un Miss Monde légitime.

**Conclusion FP** : module 43 dedup a déjà résolu 5/7 du problème FP en masquant les follow-ups. La fixture DEC-050 doit être corrigée pour refléter la réalité (PPC 2014-03-14 = Miss Monde, pas FP).

## §7. Stratégie Round 3.1 — HOT tuning YAML + escalation Strategist

**Decision tree** :

- **HOT tuning YAML autorisé** (RFC-3 + bonus_malus parabolic) : peut récupérer COR.LS 2013-11-01 (b1 slope) + potentiellement ADOC.PA (drawdown 0.50) — sous réserve résolution pivot detector
- **module 41 pivot detector** : 3/4 cas FAIL ont `b4=0` "no pivot found" → **PAS résolu par YAML, escalation Strategist Round 3.2** (touche pivot.py = module préservé strict)
- **Fixture PPC 2014-03-14** : corriger expected_score_band "faible" → "miss_monde" (pattern Miss Monde validé par Jean-Yves PNG)

**Cible empirique réaliste Round 3.1 post-YAML tuning** :
- **Sans module 41 fix** : 7-8/11 Miss Mondes PASS (COR.LS récupéré, potentiel ADOC si pivot tolère)
- **Avec module 41 fix Round 3.2** : 10-11/11 Miss Mondes PASS attendu

**Cas extrême COR.LS 2015-01-30 FP** : reste ROOT score 100 visible dashboard → bug à traiter Round 3.2 (handle detector trop permissif sur ce cas spécifique ou rim recovery trop permissive).

---

*Trader Agent #3 — Round 3.1 module 44 Étapes 1-4. Audit visuel ground truth
13 Miss Mondes propriétaire (folder externe) + diagnostic structurel DB + 
recommandations HOT YAML tuning + escalation Strategist module 41 + 
correction fixture PPC. Worktree GF-1 strict.*
