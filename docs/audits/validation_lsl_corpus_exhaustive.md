# Validation corpus EXHAUSTIF LSL — charter v2.0 daily-aware

**Run date**         : 2026-05-15T10:24:56+00:00
**Charter version**  : v2.0 LSL-faithful (DEC-040)
**Filter C mode**    : daily-aware loop (5 daily candles per week)
**Module**           : 37quater (DEC-041bis)

## Verdict global

### ❌ NOT_DETECTED LARGE-SCALE — 1/23 strict, re-evaluation proprietaire structurelle

- **DETECTED daily-aware** : **1 / 23** (0/15 TA + 1/8 TB)
- **NOT_DETECTED** : 12 / 13 evaluated tickers (yfinance disponible)
- **yfinance unavailable** : 10 / 23

## Tableau récapitulatif EXHAUSTIF

| # | Ticker | Pattern | Fenêtre formation | yfinance | Verdict v2.0 | Semaine BO détectée | Concordance vs date | Sub-cond bloquante | B-cascade weeks | Notes |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | ADOCIA.PA→ADOC.PA | TA | 2014-04 → 2014-12 | ✅ | ❌ NOT_DETECTED | — | no_signal | B-cascade | 6 | Adocia.PA original chartist reference. Parabolic run-up. |
| 2 | ATO.DE→AOF.DE | TA | 2014-04 → 2015-03 | ✅ | ❌ NOT_DETECTED | — | no_signal | B-cascade | 0 | ATO.DE delisted ; AOF.DE = current Atoss code (verified yfinance). |
| 3 | DBV.PA | TA | 2014-04 → 2014-12 | ✅ | ❌ NOT_DETECTED | — | no_signal | B-cascade | 10 | Original chartist reference. French biotech mid-cap. |
| 4 | DLT.PA→not_available | TA | 2014-09 → 2015-04 | ❌ | 🚫 NOT_AVAILABLE | — | — | yfinance_unavailable | 0 | Delta Plus DLT.PA / DLTA.PA delisted yfinance. NOT EVALUATED. |
| 5 | DIB.MI | TA | 2014-09 → 2015-04 | ✅ | ❌ NOT_DETECTED | — | no_signal | B-cascade | 2 | Italian Milan ticker available yfinance. |
| 6 | DREN.PA→not_available | TA | 2014-11 → 2015-06 | ❌ | 🚫 NOT_AVAILABLE | — | — | yfinance_unavailable | 0 | Direct Energie acquired by Total 2018 — delisted yfinance. NOT EVALUATED. |
| 7 | FRA.PA→not_available | TA | 2014-06 → 2014-12 | ❌ | 🚫 NOT_AVAILABLE | — | — | yfinance_unavailable | 0 | FRA.PA F RAMA — yfinance unavailable. NOT EVALUATED. |
| 8 | FAGR.BR | TA | 2014-06 → 2014-12 | ✅ | ❌ NOT_DETECTED | — | no_signal | B-cascade | 10 | Belgian Brussels ticker available yfinance. |
| 9 | HYQ.DE | TA | 2014-09 → 2015-06 | ✅ | ❌ NOT_DETECTED | — | no_signal | B-cascade | 8 | German Xetra ticker available yfinance. |
| 10 | JEN.BR | TA | 2013-06 → 2014-04 | ✅ | ❌ NOT_DETECTED | — | no_signal | B-cascade | 2 | Belgian Brussels ticker available yfinance. |
| 11 | PIC.BR→not_available | TA | 2013-06 → 2014-06 | ❌ | 🚫 NOT_AVAILABLE | — | — | yfinance_unavailable | 0 | Picanol PIC.BR — yfinance unavailable. NOT EVALUATED. |
| 12 | PPC | TA | 2013-07 → 2014-04 | ✅ | ❌ NOT_DETECTED | — | no_signal | B-cascade | 0 | US NASDAQ ticker available yfinance. |
| 13 | SKX→not_available | TA | 2014-09 → 2015-04 | ❌ | 🚫 NOT_AVAILABLE | — | — | yfinance_unavailable | 0 | SKX yfinance returns 0 rows for 2014 — NOT EVALUATED. |
| 14 | SYZ.DE | TA | 2013-06 → 2014-03 | ✅ | ❌ NOT_DETECTED | — | no_signal | B-cascade | 0 | German Xetra ticker available yfinance. |
| 15 | AXON | TA | 2013-04 → 2014-01 | ✅ | ❌ NOT_DETECTED | — | no_signal | B-cascade | 4 | TASR renamed AXON 2017 — AXON ticker available yfinance. |
| 16 | COL.DE→not_available | TB | 2015-05 → 2015-12 | ❌ | 🚫 NOT_AVAILABLE | — | — | yfinance_unavailable | 0 | COL.DE Colon Real Estate — yfinance unavailable. NOT EVALUATED. |
| 17 | ERYP.PA→not_available | TB | 2014-04 → 2014-12 | ❌ | 🚫 NOT_AVAILABLE | — | — | yfinance_unavailable | 0 | ERYP.PA Erytech — yfinance unavailable. NOT EVALUATED. |
| 18 | FRA.PA_TB→not_available | TB | 2014-09 → 2015-04 | ❌ | 🚫 NOT_AVAILABLE | — | — | yfinance_unavailable | 0 | FRA.PA F RAMA TB version — same ticker unavailable. NOT EVALUATED. |
| 19 | MTV.MI | TB | 2014-08 → 2015-04 | ✅ | ✅ DETECTED | 2015-01-30 | shifted_4_weeks | — | 9 | Italian Milan ticker available yfinance. |
| 20 | PKBK | TB | 2013-07 → 2014-04 | ✅ | ❌ NOT_DETECTED | — | no_signal | B-cascade | 14 | US NASDAQ small-cap ticker available yfinance. |
| 21 | RES.BR→not_available | TB | 2013-07 → 2014-04 | ❌ | 🚫 NOT_AVAILABLE | — | — | yfinance_unavailable | 0 | Resilux RES.BR — yfinance unavailable. NOT EVALUATED. |
| 22 | VAL8.AS→not_available | TB | 2013-06 → 2014-03 | ❌ | 🚫 NOT_AVAILABLE | — | — | yfinance_unavailable | 0 | Value 8 VAL8.AS / VLU8.AS — yfinance unavailable. NOT EVALUATED. |
| 23 | LOTB.BR | TB | 2014-08 → 2015-04 | ✅ | ❌ NOT_DETECTED | — | no_signal | B-cascade | 4 | Belgian Brussels ticker available yfinance. |

## Analyse par catégorie

### Tickers DETECTED — concordance dates pédagogiques

- **MTV.MI** (Miss_Monde p.27) : BO week 2015-01-30 vs ped 2015-01-01 → shifted_4_weeks

### Tickers NOT_DETECTED — distribution sub-condition bloquante

- **B-cascade** : 12 ticker(s)

### Tickers yfinance unavailable

- **DLT.PA** (Miss_Monde p.11) : Delta Plus DLT.PA / DLTA.PA delisted yfinance. NOT EVALUATED.
- **DREN.PA** (Miss_Monde p.13) : Direct Energie acquired by Total 2018 — delisted yfinance. NOT EVALUATED.
- **FRA.PA** (Miss_Monde p.14) : FRA.PA F RAMA — yfinance unavailable. NOT EVALUATED.
- **PIC.BR** (Miss_Monde p.18) : Picanol PIC.BR — yfinance unavailable. NOT EVALUATED.
- **SKX** (Miss_Monde p.20) : SKX yfinance returns 0 rows for 2014 — NOT EVALUATED.
- **COL.DE** (Miss_Monde p.24) : COL.DE Colon Real Estate — yfinance unavailable. NOT EVALUATED.
- **ERYP.PA** (Miss_Monde p.25) : ERYP.PA Erytech — yfinance unavailable. NOT EVALUATED.
- **FRA.PA_TB** (Miss_Monde p.26) : FRA.PA F RAMA TB version — same ticker unavailable. NOT EVALUATED.
- **RES.BR** (Miss_Monde p.29) : Resilux RES.BR — yfinance unavailable. NOT EVALUATED.
- **VAL8.AS** (Miss_Monde p.30) : Value 8 VAL8.AS / VLU8.AS — yfinance unavailable. NOT EVALUATED.

## Decision tree post-Round 3 (per brief §5)

- Si ≥ 12/23 → DEC-041bis ACCEPTANCE complete + tag `v2.0.0-charter-v2-validated` + GO module 38 exits LSL.
- Si 5/23 ≤ count < 12/23 → DEC-041bis PARTIAL + arbitrage propriétaire.
- Si < 5/23 → re-évaluation propriétaire structurelle (cas extrême).

**Empirique** : 1/23 → voir verdict ci-dessus.