# Validation chartiste — Phase 9 module 33 (MTV.MI)

**Ticker** : `MTV.MI`
**Window** : 2012-08-01 → 2015-04-30
**Fridays evaluated** : 139
**FILTER A passing weeks** : 139
**Signals emitted** : 2
**Generated** : 2026-05-15T10:24:49+00:00

## VERDICT

### ✅ DETECTED

The bot **emitted at least one trade signal** within the audit window — the SHL-US v1.1 strategy detects the chartist textbook setup. The 5 stats audits (modules 29-32-bis) were biased by periods/universes that do not exhibit this kind of growth-mid-cap base breakout.

### Trade signals emitted

| Friday | Entry ref | Stop | Target 1R | Target 2R |
|---|---|---|---|---|
| 2015-01-30 | 2.14 | 1.73 | 2.42 | 2.69 |
| 2015-02-06 | 2.14 | 1.73 | 2.42 | 2.69 |

## Chartist annotations vs bot detection

| Annotation | Date | Bot row | Pivot ? | B / C / D | Signal ? |
|---|---|---|---|---|---|
| Mondo TV breakout 2014-2015 | 2015-01-01 | 2015-01-02 | ✗ | B=False C=False D=False | ❌ |

## Per-week sub-conditions (focus window ± 5 weeks)

| Friday | A | B1 | B2 | B3 | B4 | B-pass | Piv | D1 | D2 | D3 | D4 | D5 | D6 | D-pass | C-elig | C1 | C2 | C3 | C4 | C-pass | Signal |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2014-11-28 | ✓ | · | ✓ | · | · | · | ✗ | · | · | · | · | · | ✓ | · | ✗ | · | · | · | · | · | ❌ |
| 2014-12-05 | ✓ | · | ✓ | · | · | · | ✗ | · | · | · | · | · | ✓ | · | ✗ | · | · | · | · | · | ❌ |
| 2014-12-12 | ✓ | · | ✓ | · | · | · | ✗ | · | · | · | · | · | ✓ | · | ✗ | · | · | · | · | · | ❌ |
| 2014-12-19 | ✓ | · | ✓ | · | · | · | ✗ | · | · | · | · | · | ✓ | · | ✗ | · | · | · | · | · | ❌ |
| 2014-12-26 | ✓ | · | ✓ | · | · | · | ✗ | · | · | · | · | · | ✓ | · | ✗ | · | · | · | · | · | ❌ |
| 2015-01-02 | ✓ | · | ✓ | · | · | · | ✗ | · | · | · | · | · | ✓ | · | ✗ | · | · | · | · | · | ❌ |
| 2015-01-09 | ✓ | · | ✓ | · | · | · | ✗ | · | · | · | · | · | ✓ | · | ✗ | · | · | · | · | · | ❌ |
| 2015-01-16 | ✓ | · | ✓ | · | · | · | ✗ | · | · | · | · | · | ✓ | · | ✗ | · | · | · | · | · | ❌ |
| 2015-01-23 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | · | · | · | ✓ | · | ❌ |
| 2015-01-30 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✅ |
| 2015-02-06 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✅ |

## Sub-condition pass-rates (A-passing weeks only)

| Sub | Pass-rate (%) |
|---|---|
| b1 | 23.0 |
| b2 | 91.4 |
| b3 | 0.0 |
| b4 | 53.2 |
| d1 | 0.0 |
| d2 | 0.0 |
| d3 | 39.6 |
| d4 | 0.0 |
| d5 | 0.0 |
| d6 | 95.7 |
| c1 | 35.1 |
| c2 | 17.6 |
| c3 | 10.8 |
| c4 | 63.5 |

## How to read this report

* **A** = macro bullish gate (^GSPC + ^IXIC + ^VIX). Weeks where A fails are excluded from sub-condition rate denominators — the validation isolates per-ticker filters.
* **B / C / D** = per-ticker filters (base + breakout + exclusions). C is gated on B yielding a bullish pivot (R3-D1 héritage module 32).
* **Signal** = a trade signal is emitted when *every* filter passes and ``compute_trade_levels`` returns valid entry / stop / targets. This is the same definition the live Friday pipeline uses (signal_eval_production DEC-021).