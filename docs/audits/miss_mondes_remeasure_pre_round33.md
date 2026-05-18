# Miss Mondes ground truth — re-mesure post re-backfill #8

**Date** : 2026-05-18T17:52:07Z
**Mode** : read-only DB query (audit empirique propriétaire #2)
**Source ground truth** : Tableau cibles bucket propriétaire 2026-05-18

## §1. Tableau diagnostic 11 cas vs cibles

| Ticker | BO mois | Cible | Score | Δ | PT | Root? | Status | Level |
|---|---|---|---|---|---|---|---|---|
| AOF.DE | 2015-01 | 80-89 | **90** | +10 | TB | fu-982 | **PASS_OVERSHOOT** | miss_monde_quasi_parfaite |
| ADOC.PA | 2014-09 | >=90 | **35** | -55 | TA | ROOT | **FAIL_GAP** | faible |
| DBV.PA | 2014-09 | >=90 | **45** | -45 | TA | ROOT | **FAIL_GAP** | faible |
| DIB.MI | 2015-02 | ~80 | **93** | +18 | TA | fu-3375 | **PASS_OVERSHOOT** | miss_monde_quasi_parfaite |
| HYQ.DE | 2015-02 | 70-75 | **90** | +20 | TA | fu-4207 | **PASS_OVERSHOOT** | miss_monde_quasi_parfaite |
| JEN.BR | 2013-11 | ~70 | **95** | +30 | TA | fu-4971 | **PASS_OVERSHOOT** | miss_monde_quasi_parfaite |
| PPC | 2014-03 | <70 | **93** | +24 | TA | fu-8337 | **FAIL_GAP_OVERSHOOT** | miss_monde_quasi_parfaite |
| COR.LS | 2013-10 | >=90 | **70** | -20 | AMBIGUOUS | fu-1753 | **FAIL_GAP** | partielle |
| MTV.MI | 2015-02 | 70-75 | **80** | +10 | TA | fu-6709 | **PASS_OVERSHOOT** | bonne_opportunite |
| PKBK | 2014-01 | >=90 | **65** | -25 | AMBIGUOUS | ROOT | **FAIL_GAP** | partielle |
| LOTB.BR | 2015-01 | >=90 | **95** | +5 | TB | ROOT | **PASS_STRICT** | miss_monde_quasi_parfaite |

## §2. Décompte global

- **PASS** (cible bucket respectée) : **6/11**
- **NEAR** (proche cible ±10pts) : **0/11**
- **FAIL_GAP** (gap > 10pts) : **5/11**

## §3. Critères acceptance DEC-050.3 (Strategist Round 3.3 Q4)

| Critère | Cible | Mesuré | Status |
|---|---|---|---|
| Cas d'école Miss Monde score≥90 | 5/5 | 0/5 | ⚠️ |
| PPC downgrade F5 < 75 | True | False | ❌ |
| 9-10/11 cas dans bucket cible | 9+ PASS | 6 PASS | ⚠️ |

## §4. Verdict : ⚠️ Critères partiels → Round 3.3.1 tuning empirique tolérance F5 ou autres seuils YAML.
