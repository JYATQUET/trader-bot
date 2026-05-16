# Validation corpus EXHAUSTIF LSL — charter v2.0 daily-aware

**Run date**         : 2026-05-15T12:37:55+00:00
**Charter version**  : v2.0 LSL-faithful (DEC-040)
**Filter C mode**    : daily-aware loop (5 daily candles per week)
**Module**           : 37quater (DEC-041bis)

## Verdict global

### ⚠️ PARTIAL — 10/23 detected, discussion patterns TA vs TB + arbitrage proprietaire

- **DETECTED daily-aware** : **10 / 11** (7/7 TA + 3/4 TB)
- **NOT_DETECTED** : 0 / 10 evaluated tickers (yfinance disponible)
- **yfinance unavailable** : 1 / 11

## Tableau récapitulatif EXHAUSTIF

| # | Ticker | Pattern | Fenêtre formation | yfinance | Verdict v2.0 | Semaine BO détectée | Concordance vs date | Sub-cond bloquante | B-cascade weeks | Notes |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | ADOCIA→ADOC.PA | TA | 2014-02 → 2014-10 | ✅ | ✅ DETECTED | 2014-09-12 | concordance | — | 10 | Exemple 1/11 Jean-Yves — primary chartiste reference. |
| 2 | ATOSS→AOF.DE | TA | 2013-04 → 2014-12 | ✅ | ✅ DETECTED | 2013-01-11 | shifted_96_weeks | — | 31 | Exemple 2/11 Jean-Yves — Atoss Software AG (AOF.DE current code). |
| 3 | DBV→DBV.PA | TA | 2014-01 → 2014-12 | ✅ | ✅ DETECTED | 2014-01-17 | shifted_34_weeks | — | 17 | Exemple 3/11 Jean-Yves — DBV Technologies. |
| 4 | Digital Bros→DIB.MI | TA | 2014-03 → 2015-02 | ✅ | ✅ DETECTED | 2015-02-06 | shifted_3_weeks | — | 10 | Exemple 4/11 Jean-Yves — Italian Milan. |
| 5 | Hypoport→HYQ.DE | TA | 2014-07 → 2015-02 | ✅ | ✅ DETECTED | 2013-11-01 | shifted_67_weeks | — | 25 | Exemple 5/11 Jean-Yves — German Xetra. |
| 6 | Jensen Group→JEN.BR | TA | 2013-05 → 2013-11 | ✅ | ✅ DETECTED | 2012-12-21 | shifted_47_weeks | — | 10 | Exemple 6/11 Jean-Yves — Belgian Brussels. |
| 7 | Lotus Bakeries→LOTB.BR | TB | 2014-06 → 2015-01 | ✅ | ✅ DETECTED | 2013-09-20 | shifted_68_weeks | — | 42 | Exemple 7/11 Jean-Yves — Belgian biscuit blue chip. |
| 8 | Mondo TV→MTV.MI | TB | 2015-01 → 2016-02 | ✅ | ✅ DETECTED | 2015-01-30 | shifted_45_weeks | — | 14 | Exemple 8/11 Jean-Yves — Italian TB Dec 2015. |
| 9 | Parke Bancorp→PKBK | TB | 2013-08 → 2014-01 | ✅ | ✅ DETECTED | 2013-02-08 | shifted_48_weeks | — | 27 | Exemple 9/11 Jean-Yves — US NASDAQ small-cap. |
| 10 | Pilgrim's Pride→PPC | TA | 2013-08 → 2014-03 | ✅ | ✅ DETECTED | 2014-03-07 | concordance | — | 9 | Exemple 10/11 Jean-Yves — US NASDAQ. |
| 11 | Value 8→not_available | TB | 2013-01 → 2014-01 | ❌ | 🚫 NOT_AVAILABLE | — | — | yfinance_unavailable | 0 | Exemple 11/11 Jean-Yves — VAL8.AS yfinance unavailable, NOT EVALUATED. |

## Analyse par catégorie

### Tickers DETECTED — concordance dates pédagogiques

- **ADOCIA** (PNG ADOCIA TA Fev-Sept 2014 Paris) : BO week 2014-09-12 vs ped 2014-09-26 → concordance
- **ATOSS** (PNG ATOSS TA Avr 2013-Dec 2014 XETR) : BO week 2013-01-11 vs ped 2014-11-15 → shifted_96_weeks
- **DBV** (PNG DBV EuroNext Paris) : BO week 2014-01-17 vs ped 2014-09-15 → shifted_34_weeks
- **Digital Bros** (PNG Digital Bros TA Mars 2014-Fev 2015 MIL) : BO week 2015-02-06 vs ped 2015-01-15 → shifted_3_weeks
- **Hypoport** (PNG Hypoport TA Juillet 2014-Fev 2015 XETR) : BO week 2013-11-01 vs ped 2015-02-15 → shifted_67_weeks
- **Jensen Group** (PNG Jensen Group TA Mai 2013-Nov 2013 Euronext Bruxelles) : BO week 2012-12-21 vs ped 2013-11-15 → shifted_47_weeks
- **Lotus Bakeries** (PNG Lotus Bakeries Juin 2014-Jan 2015 TB Euronext Brussels) : BO week 2013-09-20 vs ped 2015-01-15 → shifted_68_weeks
- **Mondo TV** (PNG Mondo TV TB Dec 2015 MIL) : BO week 2015-01-30 vs ped 2015-12-15 → shifted_45_weeks
- **Parke Bancorp** (PNG Parke Bancorp TB Aout 2013-Jan 2014 NASDAQ) : BO week 2013-02-08 vs ped 2014-01-15 → shifted_48_weeks
- **Pilgrim's Pride** (PNG Pilgrim's pride TA Aout 2013-Mars 2014 NASDAQ) : BO week 2014-03-07 vs ped 2014-02-15 → concordance

### Tickers NOT_DETECTED — distribution sub-condition bloquante

*Aucun blocker identifié (corpus 100 % DETECTED ?).*

### Tickers yfinance unavailable

- **Value 8** (PNG Value 8 TB 2013 Euronext Amsterdam) : Exemple 11/11 Jean-Yves — VAL8.AS yfinance unavailable, NOT EVALUATED.

## Decision tree post-Round 3 (per brief §5)

- Si ≥ 12/23 → DEC-041bis ACCEPTANCE complete + tag `v2.0.0-charter-v2-validated` + GO module 38 exits LSL.
- Si 5/23 ≤ count < 12/23 → DEC-041bis PARTIAL + arbitrage propriétaire.
- Si < 5/23 → re-évaluation propriétaire structurelle (cas extrême).

**Empirique** : 10/23 → voir verdict ci-dessus.