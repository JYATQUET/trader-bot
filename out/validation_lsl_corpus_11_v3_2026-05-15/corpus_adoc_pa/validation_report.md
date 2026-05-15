# Validation chartiste — Phase 9 module 33 (ADOC.PA)

**Ticker** : `ADOC.PA`
**Window** : 2012-02-02 → 2014-10-31
**Fridays evaluated** : 137
**FILTER A passing weeks** : 137
**Signals emitted** : 2
**Generated** : 2026-05-15T12:37:19+00:00

## VERDICT

### ✅ DETECTED

The bot **emitted at least one trade signal** within the audit window — the SHL-US v1.1 strategy detects the chartist textbook setup. The 5 stats audits (modules 29-32-bis) were biased by periods/universes that do not exhibit this kind of growth-mid-cap base breakout.

### Trade signals emitted

| Friday | Entry ref | Stop | Target 1R | Target 2R |
|---|---|---|---|---|
| 2014-09-12 | 20.04 | 16.29 | 22.54 | 25.04 |
| 2014-09-19 | 20.04 | 16.29 | 22.54 | 25.04 |

## Chartist annotations vs bot detection

| Annotation | Date | Bot row | Pivot ? | B / C / D | Signal ? |
|---|---|---|---|---|---|
| ADOCIA TA Fev-Sept 2014 EuroNext Paris | 2014-09-26 | 2014-09-26 | ✓ | B=True C=False D=True | ❌ |

## Per-week sub-conditions (focus window ± 5 weeks)

| Friday | A | B1 | B2 | B3 | B4 | B-pass | Piv | D1 | D2 | D3 | D4 | D5 | D6 | D-pass | C-elig | C1 | C2 | C3 | C4 | C-pass | Signal |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2014-08-22 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | ❌ |
| 2014-08-29 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | · | · | · | ✓ | · | ❌ |
| 2014-09-05 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | · | ✓ | · | ✓ | · | ❌ |
| 2014-09-12 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✅ |
| 2014-09-19 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✅ |
| 2014-09-26 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | · | · | · | · | ❌ |
| 2014-10-03 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | · | ✓ | · | · | ❌ |
| 2014-10-10 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | · | ✓ | · | · | ❌ |
| 2014-10-17 | ✓ | ✓ | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | · | ✓ | · | · | ❌ |
| 2014-10-24 | ✓ | ✓ | ✓ | · | · | · | ✗ | · | · | ✓ | · | · | ✓ | ✓ | ✗ | · | · | · | · | · | ❌ |
| 2014-10-31 | ✓ | ✓ | ✓ | · | · | · | ✗ | · | · | ✓ | · | · | ✓ | ✓ | ✗ | · | · | · | · | · | ❌ |

## Sub-condition pass-rates (A-passing weeks only)

| Sub | Pass-rate (%) |
|---|---|
| b1 | 21.2 |
| b2 | 86.9 |
| b3 | 0.0 |
| b4 | 27.7 |
| d1 | 0.0 |
| d2 | 0.0 |
| d3 | 100.0 |
| d4 | 0.0 |
| d5 | 0.0 |
| d6 | 100.0 |
| c1 | 57.9 |
| c2 | 28.9 |
| c3 | 44.7 |
| c4 | 52.6 |

## How to read this report

* **A** = macro bullish gate (^GSPC + ^IXIC + ^VIX). Weeks where A fails are excluded from sub-condition rate denominators — the validation isolates per-ticker filters.
* **B / C / D** = per-ticker filters (base + breakout + exclusions). C is gated on B yielding a bullish pivot (R3-D1 héritage module 32).
* **Signal** = a trade signal is emitted when *every* filter passes and ``compute_trade_levels`` returns valid entry / stop / targets. This is the same definition the live Friday pipeline uses (signal_eval_production DEC-021).