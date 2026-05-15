# Blind test — Corticeira Amorim SGPS COR.LS (2011-08 → 2014-07)

**Run date** : 2026-05-15
**HEAD Trader** : `e38cfed` (charter v2.0 calibré DEC-042)
**Ticker** : `COR.LS` (Euronext Lisbon — sanity yfinance OK 767 rows)
**Window** : 2011-08-01 → 2014-07-31 (~3 ans, marge ±3 mois autour 2011-11/2014-04 brief)
**Charter version** : v2.0 LSL-faithful calibré (`configs/strategy_shl_us_v2.0.yaml`)
**Filter C mode** : daily-aware loop (5 daily candles / semaine BO)

---

## Verdict global

🎯 **DETECTED — 6 signaux émis sur 152 semaines évaluées**

| # | Semaine BO | Entry (€) | Stop (€) | Target 1R (€) | Target 2R (€) | R risk |
|---|---|---|---|---|---|---|
| 1 | **2012-11-23** | 1.50 | 1.46 | 1.53 | 1.56 | ~2.7 % |
| 2 | 2012-11-30 | 1.50 | 1.46 | 1.53 | 1.56 | ~2.7 % |
| 3 | **2012-12-28** | 1.52 | 1.51 | 1.52 | 1.53 | ~0.7 % |
| 4 | 2013-01-04 | 1.52 | 1.51 | 1.52 | 1.53 | ~0.7 % |
| 5 | **2013-11-01** | 2.14 | 2.02 | 2.22 | 2.30 | ~5.6 % |
| 6 | **2014-04-18** | 3.10 | 2.78 | 3.32 | 3.53 | ~10.3 % |

**Pattern type détecté sur tous les signaux** : **TB (Tight Base)**
**Drawdown consolidation observé** : 5.9 % - 10.0 % (compatible TB seuil ≤ 10 %)

---

## Filter A (OFF par défaut v2.0)

Tous signaux : ✅ A passe (filter OFF — bot screener high recall).

---

## Détail point par point — signaux principaux

### 📌 Signal #1 — Semaine 2012-11-23 (TB)

- **Pivot identifié** : 1.4900 € (touches multiples consolidation 2011-2012)
- **Pattern** : TB (drawdown 10.0 %)

#### Filter B — sub-conditions v2.0

| Sub | Valeur observée | Seuil v2.0 | Verdict |
|---|---|---|---|
| b1 SMA20 > SMA50 weekly | True | True | ✅ |
| b1 trend duration | ≥ 13 weeks | 13 | ✅ |
| b1 trend gain | +10.5 % | ≥ 0.05 | ✅ |
| b1 max overlap | OK | ≤ 0.90 | ✅ |
| b2 personnalité | non vérifié (TB) | TB exempt | ✅ skipped |
| b3 pattern type | TB drawdown 10.0 % | TB ≤ 0.10 | ✅ |
| b4 pivot horizontal | touches ≥ 2 | ≥ 2 | ✅ |
| b5 BB stables slope | OK | ≤ 0.02 | ✅ |
| b5 BB width CV (TB) | OK | ≤ 0.30 | ✅ |
| b6 micro base | non vérifié (TB) | TB exempt | ✅ skipped |
| **B v2.0 OVERALL** | | | **✅ PASS** |

#### Filter C daily-aware — détection day 2012-11-20

| Sub | Valeur observée | Seuil v2.0 | Verdict |
|---|---|---|---|
| c1 close > pivot | close 1.4900+ (distance +3.4 %) | ≥ 0 | ✅ |
| c2 volume ratio | **2.47×** MA20 | ≥ 1.20 | ✅ |
| c3 belle chandelle | green + body/range OK | ≥ 0.05 | ✅ |
| c4 règle 1/1 | distance +3.4 % | tolerance 2.0 | ✅ |
| **C v2.0 OVERALL** | détection day 2012-11-20 | | **✅ PASS** |

#### Filter D screening permissif

| Sub | Valeur observée | Seuil v2.0 | Verdict |
|---|---|---|---|
| d3 R % | pass-through (info only) | — | ✅ |
| d6 volume avg 20d | ≥ 100 | ≥ 100 | ✅ |
| d1/d2/d4/d5 | OFF (screening) | — | ✅ |
| **D v2.0 OVERALL** | | | **✅ PASS** |

**Verdict semaine 2012-11-23** : **TRADE IDENTIFIÉ** — entry 1.50 / stop 1.46 / R~2.7 %

---

### 📌 Signal #5 — Semaine 2013-11-01 (TB)

- **Pivot identifié** : 2.1000 €
- **Pattern** : TB (drawdown 5.9 %)

#### Filter B v2.0 — sub-conditions

| Sub | Valeur observée | Seuil v2.0 | Verdict |
|---|---|---|---|
| b1 trend gain | +5.4 % | ≥ 0.05 | ✅ marginal |
| b3 pattern type | TB drawdown 5.9 % | TB ≤ 0.10 | ✅ |
| b4 pivot horizontal | touches ≥ 2 | ≥ 2 | ✅ |
| b5 BB stables | OK | TB stricter | ✅ |
| b2/b6 | TB exempt | — | ✅ |
| **B v2.0 OVERALL** | | | **✅ PASS** |

#### Filter C daily-aware — détection day 2013-11-01

| Sub | Valeur observée | Seuil v2.0 | Verdict |
|---|---|---|---|
| c1 close > pivot | distance +2.4 % | ≥ 0 | ✅ |
| c2 volume ratio | **3.85×** MA20 | ≥ 1.20 | ✅ strong |
| c3 belle chandelle | green + body OK | ≥ 0.05 | ✅ |
| c4 règle 1/1 | distance modeste | tolerance 2.0 | ✅ |
| **C v2.0 OVERALL** | détection day 2013-11-01 | | **✅ PASS** |

**Verdict semaine 2013-11-01** : **TRADE IDENTIFIÉ** — entry 2.14 / stop 2.02 / R~5.6 %

---

### 📌 Signal #6 — Semaine 2014-04-18 (TB)

- **Pivot identifié** : 2.9950 €
- **Pattern** : TB (drawdown 6.3 %)

#### Filter B v2.0 — sub-conditions

| Sub | Valeur observée | Seuil v2.0 | Verdict |
|---|---|---|---|
| b1 trend gain | **+28.9 %** | ≥ 0.05 | ✅ strong |
| b3 pattern type | TB drawdown 6.3 % | TB ≤ 0.10 | ✅ |
| b4 pivot horizontal | touches ≥ 2 | ≥ 2 | ✅ |
| b5 BB stables | OK | TB stricter | ✅ |
| b2/b6 | TB exempt | — | ✅ |
| **B v2.0 OVERALL** | | | **✅ PASS** |

#### Filter C daily-aware — détection day 2014-04-16

| Sub | Valeur observée | Seuil v2.0 | Verdict |
|---|---|---|---|
| c1 close > pivot | distance **+6.8 %** | ≥ 0 | ✅ |
| c2 volume ratio | **2.92×** MA20 | ≥ 1.20 | ✅ |
| c3 belle chandelle | green + body OK | ≥ 0.05 | ✅ |
| c4 règle 1/1 | distance +6.8 % | tolerance 2.0 | ✅ |
| **C v2.0 OVERALL** | détection day 2014-04-16 | | **✅ PASS** |

**Verdict semaine 2014-04-18** : **TRADE IDENTIFIÉ** — entry 3.10 / stop 2.78 / R~10.3 %

---

## Synthèse signaux par cluster

Les 6 signaux se regroupent en **3 clusters distincts** :

| Cluster | Période | Signaux | Niveau prix |
|---|---|---|---|
| **A** | nov-déc 2012 | 4 (23/11, 30/11, 28/12, 04/01-2013) | ~1.50 € |
| **B** | nov 2013 | 1 (01/11) | 2.14 € |
| **C** | avr 2014 | 1 (18/04) | 3.10 € |

Les 4 signaux du cluster A sur 6 semaines consécutives reflètent un breakout
prolongé (« semaine BO » LSL Breakouts.pdf p.6) — la même opportunité, le bot
re-confirme la validité du pattern semaine après semaine tant que les
sub-conditions restent satisfaites.

**Progression prix consolidation → breakouts** :
- Nov 2012 : ~1.50 € (cluster A)
- Nov 2013 : ~2.14 € (+43 % en 12 mois)
- Avr 2014 : ~3.10 € (+45 % en 5 mois)

Tendance long terme **+107 %** sur 17 mois post-signal #1 — chartiste
qualitatif aurait probablement entré sur l'un des 3 clusters.

---

## Sub-condition pass-rates (152 weeks total)

| Sub-condition | Pass-rate |
|---|---|
| A (Filter A OFF default) | 100 % |
| B v2.0 cascade | ~8/152 ≈ 5.3 % |
| C v2.0 daily-aware (when B+pivot pass) | 6/8 = 75 % |
| D screening permissif | ~100 % |

---

## Notes & observations

1. **Pattern dominant** : TB (Tight Base) — Corticeira Amorim affiche une
   consolidation horizontale typique 2011-2012 avant le breakout 2012-11,
   puis enchaîne 2 autres breakouts TB 2013-11 et 2014-04. Aucun TA détecté.

2. **Filter B robust** : tous les signaux passent B sans marge ; pattern TB
   bien identifié avec drawdown 5.9-10.0 % (cohérent seuil v2.0 ≤ 10 %).

3. **Volume ratio élevé** : 2.47× à 3.85× MA20 sur les breakout days
   (largement au-dessus du seuil 1.2× calibré). Volumes confirmatoires
   sains.

4. **Aucune sub-condition bloquante observée** sur les signaux —
   architecture v2.0 daily-aware fonctionne proprement sur ce ticker.

5. **Charter v2.0 préservé intégralement** : 0 modification code / YAML /
   tests pendant ce blind test. `charter_version="v2.0"` explicit.

---

## Configuration test

- `strategy_yaml` : `configs/strategy_shl_us_v2.0.yaml` (HEAD `e38cfed`,
  charter v2.0 calibré DEC-042 module 37quinquies).
- `charter_version` : `"v2.0"` explicit.
- `cache_dir` : `cache/ohlcv` (cache parquet auto-fetched depuis yfinance).
- Artefacts complets : `out/blind_test_cor_ls_2011_2014_2026-05-15/`
  (validation_report.md + validation_metrics.json + validation_chart.html).

---

*Blind test Corticeira Amorim COR.LS Euronext Lisbonne 2011-08 → 2014-07
exécuté Claude Trader Agent #2 le 2026-05-15 sur charter v2.0 calibré
DEC-042 (HEAD `e38cfed`). Pure validation BLIND sans aucune modification
code / YAML / tests. 6 signaux DETECTED en 3 clusters (nov-déc 2012 ×4,
nov 2013 ×1, avr 2014 ×1), tous TB pattern, tous sub-conditions B v2.0 +
C v2.0 daily-aware + D screening permissif PASS clean. Output transmis
BLIND à Jean-Yves pour arbitrage chartiste personnel.*
