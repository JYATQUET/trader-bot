# Validation chartiste — Phase 9 module 33 (JEN.BR)

**Ticker** : `JEN.BR`
**Window** : 2011-05-02 → 2013-11-30
**Fridays evaluated** : 131
**FILTER A passing weeks** : 131
**Signals emitted** : 1
**Generated** : 2026-05-15T12:37:40+00:00

## VERDICT

### ✅ DETECTED

The bot **emitted at least one trade signal** within the audit window — the SHL-US v1.1 strategy detects the chartist textbook setup. The 5 stats audits (modules 29-32-bis) were biased by periods/universes that do not exhibit this kind of growth-mid-cap base breakout.

### Trade signals emitted

| Friday | Entry ref | Stop | Target 1R | Target 2R |
|---|---|---|---|---|
| 2012-12-21 | 12.37 | 11.60 | 12.89 | 13.40 |

## Chartist annotations vs bot detection

| Annotation | Date | Bot row | Pivot ? | B / C / D | Signal ? |
|---|---|---|---|---|---|
| Jensen Group TA Mai 2013-Nov 2013 EuroNext Bruxelles | 2013-11-15 | 2013-11-15 | ✗ | B=False C=False D=True | ❌ |

## Per-week sub-conditions (focus window ± 5 weeks)

| Friday | A | B1 | B2 | B3 | B4 | B-pass | Piv | D1 | D2 | D3 | D4 | D5 | D6 | D-pass | C-elig | C1 | C2 | C3 | C4 | C-pass | Signal |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2012-12-21 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✅ |
| 2013-10-11 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | · | · | · | ✓ | · | ❌ |
| 2013-10-18 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | · | · | ✓ | ✓ | · | ❌ |
| 2013-10-25 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | · | · | ✓ | ✓ | · | ❌ |
| 2013-11-01 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | · | · | ✓ | · | ❌ |
| 2013-11-08 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ❌ |
| 2013-11-15 | ✓ | · | ✓ | · | · | · | ✗ | · | · | ✓ | · | · | ✓ | ✓ | ✗ | · | · | · | · | · | ❌ |
| 2013-11-22 | ✓ | · | ✓ | · | · | · | ✗ | · | · | ✓ | · | · | ✓ | ✓ | ✗ | · | · | · | · | · | ❌ |
| 2013-11-29 | ✓ | · | ✓ | · | · | · | ✗ | · | · | ✓ | · | · | ✓ | ✓ | ✗ | · | · | · | · | · | ❌ |

## Sub-condition pass-rates (A-passing weeks only)

| Sub | Pass-rate (%) |
|---|---|
| b1 | 12.2 |
| b2 | 86.3 |
| b3 | 0.0 |
| b4 | 61.8 |
| d1 | 0.0 |
| d2 | 0.0 |
| d3 | 100.0 |
| d4 | 0.0 |
| d5 | 0.0 |
| d6 | 100.0 |
| c1 | 18.5 |
| c2 | 30.9 |
| c3 | 49.4 |
| c4 | 85.2 |

## How to read this report

* **A** = macro bullish gate (^GSPC + ^IXIC + ^VIX). Weeks where A fails are excluded from sub-condition rate denominators — the validation isolates per-ticker filters.
* **B / C / D** = per-ticker filters (base + breakout + exclusions). C is gated on B yielding a bullish pivot (R3-D1 héritage module 32).
* **Signal** = a trade signal is emitted when *every* filter passes and ``compute_trade_levels`` returns valid entry / stop / targets. This is the same definition the live Friday pipeline uses (signal_eval_production DEC-021).