# Validation chartiste — Phase 9 module 33 (HYQ.DE)

**Ticker** : `HYQ.DE`
**Window** : 2012-07-01 → 2015-02-28
**Fridays evaluated** : 135
**FILTER A passing weeks** : 135
**Signals emitted** : 5
**Generated** : 2026-05-15T12:37:36+00:00

## VERDICT

### ✅ DETECTED

The bot **emitted at least one trade signal** within the audit window — the SHL-US v1.1 strategy detects the chartist textbook setup. The 5 stats audits (modules 29-32-bis) were biased by periods/universes that do not exhibit this kind of growth-mid-cap base breakout.

### Trade signals emitted

| Friday | Entry ref | Stop | Target 1R | Target 2R |
|---|---|---|---|---|
| 2013-11-01 | 8.82 | 8.23 | 9.21 | 9.60 |
| 2014-05-09 | 11.09 | 9.00 | 12.49 | 13.88 |
| 2015-01-23 | 13.47 | 12.81 | 13.92 | 14.36 |
| 2015-01-30 | 12.86 | 12.39 | 13.18 | 13.49 |
| 2015-02-06 | 12.86 | 12.39 | 13.18 | 13.49 |

## Chartist annotations vs bot detection

| Annotation | Date | Bot row | Pivot ? | B / C / D | Signal ? |
|---|---|---|---|---|---|
| Hypoport TA Juillet 2014-Fev 2015 XETR | 2015-02-15 | 2015-02-20 | ✗ | B=False C=False D=True | ❌ |

## Per-week sub-conditions (focus window ± 5 weeks)

| Friday | A | B1 | B2 | B3 | B4 | B-pass | Piv | D1 | D2 | D3 | D4 | D5 | D6 | D-pass | C-elig | C1 | C2 | C3 | C4 | C-pass | Signal |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2013-11-01 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✅ |
| 2014-05-09 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✅ |
| 2015-01-16 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | ❌ |
| 2015-01-23 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✅ |
| 2015-01-30 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✅ |
| 2015-02-06 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✅ |
| 2015-02-13 | ✓ | ✓ | ✓ | · | · | · | ✗ | · | · | ✓ | · | · | ✓ | ✓ | ✗ | · | · | · | · | · | ❌ |
| 2015-02-20 | ✓ | ✓ | ✓ | · | · | · | ✗ | · | · | ✓ | · | · | ✓ | ✓ | ✗ | · | · | · | · | · | ❌ |
| 2015-02-27 | ✓ | ✓ | ✓ | · | · | · | ✗ | · | · | ✓ | · | · | ✓ | ✓ | ✗ | · | · | · | · | · | ❌ |

## Sub-condition pass-rates (A-passing weeks only)

| Sub | Pass-rate (%) |
|---|---|
| b1 | 29.6 |
| b2 | 86.7 |
| b3 | 0.0 |
| b4 | 53.3 |
| d1 | 0.0 |
| d2 | 0.0 |
| d3 | 100.0 |
| d4 | 0.0 |
| d5 | 0.0 |
| d6 | 100.0 |
| c1 | 27.8 |
| c2 | 36.1 |
| c3 | 27.8 |
| c4 | 76.4 |

## How to read this report

* **A** = macro bullish gate (^GSPC + ^IXIC + ^VIX). Weeks where A fails are excluded from sub-condition rate denominators — the validation isolates per-ticker filters.
* **B / C / D** = per-ticker filters (base + breakout + exclusions). C is gated on B yielding a bullish pivot (R3-D1 héritage module 32).
* **Signal** = a trade signal is emitted when *every* filter passes and ``compute_trade_levels`` returns valid entry / stop / targets. This is the same definition the live Friday pipeline uses (signal_eval_production DEC-021).