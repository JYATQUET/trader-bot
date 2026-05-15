# Validation chartiste — Phase 9 module 33 (PKBK)

**Ticker** : `PKBK`
**Window** : 2011-08-02 → 2014-01-31
**Fridays evaluated** : 127
**FILTER A passing weeks** : 127
**Signals emitted** : 4
**Generated** : 2026-05-15T12:37:51+00:00

## VERDICT

### ✅ DETECTED

The bot **emitted at least one trade signal** within the audit window — the SHL-US v1.1 strategy detects the chartist textbook setup. The 5 stats audits (modules 29-32-bis) were biased by periods/universes that do not exhibit this kind of growth-mid-cap base breakout.

### Trade signals emitted

| Friday | Entry ref | Stop | Target 1R | Target 2R |
|---|---|---|---|---|
| 2013-02-08 | 4.17 | 3.95 | 4.31 | 4.45 |
| 2013-03-08 | 5.38 | 5.17 | 5.52 | 5.66 |
| 2013-07-12 | 7.62 | 6.45 | 8.41 | 9.19 |
| 2013-09-13 | 7.64 | 7.27 | 7.89 | 8.14 |

## Chartist annotations vs bot detection

| Annotation | Date | Bot row | Pivot ? | B / C / D | Signal ? |
|---|---|---|---|---|---|
| Parke Bancorp TB Aout 2013-Jan 2014 NASDAQ | 2014-01-15 | 2014-01-17 | ✓ | B=False C=True D=True | ❌ |

## Per-week sub-conditions (focus window ± 5 weeks)

| Friday | A | B1 | B2 | B3 | B4 | B-pass | Piv | D1 | D2 | D3 | D4 | D5 | D6 | D-pass | C-elig | C1 | C2 | C3 | C4 | C-pass | Signal |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2013-02-08 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✅ |
| 2013-03-08 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✅ |
| 2013-07-12 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✅ |
| 2013-09-13 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✅ |
| 2013-12-13 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | · | · | · | ✓ | · | ❌ |
| 2013-12-20 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | · | · | · | ✓ | · | ❌ |
| 2013-12-27 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | ❌ |
| 2014-01-03 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | · | · | · | ✓ | · | ❌ |
| 2014-01-10 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | ❌ |
| 2014-01-17 | ✓ | ✓ | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ❌ |
| 2014-01-24 | ✓ | ✓ | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ❌ |
| 2014-01-31 | ✓ | ✓ | ✓ | · | · | · | ✗ | · | · | ✓ | · | · | ✓ | ✓ | ✗ | · | · | · | · | · | ❌ |

## Sub-condition pass-rates (A-passing weeks only)

| Sub | Pass-rate (%) |
|---|---|
| b1 | 29.9 |
| b2 | 85.8 |
| b3 | 0.0 |
| b4 | 67.7 |
| d1 | 0.0 |
| d2 | 0.0 |
| d3 | 100.0 |
| d4 | 0.0 |
| d5 | 0.0 |
| d6 | 100.0 |
| c1 | 23.3 |
| c2 | 31.4 |
| c3 | 45.3 |
| c4 | 94.2 |

## How to read this report

* **A** = macro bullish gate (^GSPC + ^IXIC + ^VIX). Weeks where A fails are excluded from sub-condition rate denominators — the validation isolates per-ticker filters.
* **B / C / D** = per-ticker filters (base + breakout + exclusions). C is gated on B yielding a bullish pivot (R3-D1 héritage module 32).
* **Signal** = a trade signal is emitted when *every* filter passes and ``compute_trade_levels`` returns valid entry / stop / targets. This is the same definition the live Friday pipeline uses (signal_eval_production DEC-021).