# Validation chartiste — Phase 9 module 33 (COR.LS)

**Ticker** : `COR.LS`
**Window** : 2011-08-01 → 2014-07-31
**Fridays evaluated** : 152
**FILTER A passing weeks** : 152
**Signals emitted** : 6
**Generated** : 2026-05-15T15:10:52+00:00

## VERDICT

### ✅ DETECTED

The bot **emitted at least one trade signal** within the audit window — the SHL-US v1.1 strategy detects the chartist textbook setup. The 5 stats audits (modules 29-32-bis) were biased by periods/universes that do not exhibit this kind of growth-mid-cap base breakout.

### Trade signals emitted

| Friday | Entry ref | Stop | Target 1R | Target 2R |
|---|---|---|---|---|
| 2012-11-23 | 1.50 | 1.46 | 1.53 | 1.56 |
| 2012-11-30 | 1.50 | 1.46 | 1.53 | 1.56 |
| 2012-12-28 | 1.52 | 1.51 | 1.52 | 1.53 |
| 2013-01-04 | 1.52 | 1.51 | 1.52 | 1.53 |
| 2013-11-01 | 2.14 | 2.02 | 2.22 | 2.30 |
| 2014-04-18 | 3.10 | 2.78 | 3.32 | 3.53 |

## Chartist annotations vs bot detection

| Annotation | Date | Bot row | Pivot ? | B / C / D | Signal ? |
|---|---|---|---|---|---|
| Blind test window | 2013-01-01 | 2013-01-04 | ✓ | B=True C=True D=True | ✅ |

## Per-week sub-conditions (focus window ± 5 weeks)

| Friday | A | B1 | B2 | B3 | B4 | B-pass | Piv | D1 | D2 | D3 | D4 | D5 | D6 | D-pass | C-elig | C1 | C2 | C3 | C4 | C-pass | Signal |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2012-11-23 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✅ |
| 2012-11-30 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✅ |
| 2012-12-07 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | · | · | ✓ | · | ❌ |
| 2012-12-14 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ❌ |
| 2012-12-21 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | · | ✓ | ✓ | · | ❌ |
| 2012-12-28 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✅ |
| 2013-01-04 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✅ |
| 2013-01-11 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | · | · | · | · | ❌ |
| 2013-01-18 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | · | · | · | ❌ |
| 2013-01-25 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | · | ✓ | · | · | ❌ |
| 2013-02-01 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | · | ✓ | · | · | ❌ |
| 2013-11-01 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✅ |
| 2014-04-18 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✅ |

## Sub-condition pass-rates (A-passing weeks only)

| Sub | Pass-rate (%) |
|---|---|
| b1 | 40.8 |
| b2 | 96.1 |
| b3 | 0.0 |
| b4 | 36.8 |
| d1 | 0.0 |
| d2 | 0.0 |
| d3 | 100.0 |
| d4 | 0.0 |
| d5 | 0.0 |
| d6 | 100.0 |
| c1 | 44.6 |
| c2 | 33.9 |
| c3 | 46.4 |
| c4 | 69.6 |

## How to read this report

* **A** = macro bullish gate (^GSPC + ^IXIC + ^VIX). Weeks where A fails are excluded from sub-condition rate denominators — the validation isolates per-ticker filters.
* **B / C / D** = per-ticker filters (base + breakout + exclusions). C is gated on B yielding a bullish pivot (R3-D1 héritage module 32).
* **Signal** = a trade signal is emitted when *every* filter passes and ``compute_trade_levels`` returns valid entry / stop / targets. This is the same definition the live Friday pipeline uses (signal_eval_production DEC-021).