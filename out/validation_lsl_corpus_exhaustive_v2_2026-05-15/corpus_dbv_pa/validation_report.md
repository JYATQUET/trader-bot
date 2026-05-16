# Validation chartiste — Phase 9 module 33 (DBV.PA)

**Ticker** : `DBV.PA`
**Window** : 2012-04-01 → 2014-12-31
**Fridays evaluated** : 139
**FILTER A passing weeks** : 139
**Signals emitted** : 0
**Generated** : 2026-05-15T10:24:19+00:00

## VERDICT

### ❌ NOT DETECTED

The bot **did NOT emit a single trade signal** across 139 Friday slices in the window. A specific sub-condition blocks the textbook setup — see the diagnosis section.

### Suspect sub-condition (lowest pass-rate)

`b3` — 0.0 % pass rate over A-passing weeks.

## Chartist annotations vs bot detection

| Annotation | Date | Bot row | Pivot ? | B / C / D | Signal ? |
|---|---|---|---|---|---|
| DBV Technologies breakout 2014 | 2014-09-15 | 2014-09-19 | ✗ | B=False C=False D=False | ❌ |

## Per-week sub-conditions (focus window ± 5 weeks)

| Friday | A | B1 | B2 | B3 | B4 | B-pass | Piv | D1 | D2 | D3 | D4 | D5 | D6 | D-pass | C-elig | C1 | C2 | C3 | C4 | C-pass | Signal |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2014-08-15 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | · | · | · | ✓ | · | ❌ |
| 2014-08-22 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | · | ✓ | · | ✓ | · | ❌ |
| 2014-08-29 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | · | · | ✓ | ✓ | · | ❌ |
| 2014-09-05 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | · | · | · | ✓ | · | ❌ |
| 2014-09-12 | ✓ | · | ✓ | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | ❌ |
| 2014-09-19 | ✓ | · | ✓ | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | ❌ |
| 2014-09-26 | ✓ | ✓ | ✓ | · | · | · | ✗ | · | · | · | · | · | ✓ | · | ✗ | · | · | · | · | · | ❌ |
| 2014-10-03 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | · | ✓ | · | · | ❌ |
| 2014-10-10 | ✓ | ✓ | ✓ | · | · | · | ✗ | · | · | · | · | · | ✓ | · | ✗ | · | · | · | · | · | ❌ |
| 2014-10-17 | ✓ | ✓ | ✓ | · | · | · | ✗ | · | · | · | · | · | ✓ | · | ✗ | · | · | · | · | · | ❌ |

## Sub-condition pass-rates (A-passing weeks only)

| Sub | Pass-rate (%) |
|---|---|
| b1 | 20.9 |
| b2 | 93.5 |
| b3 | 0.0 |
| b4 | 51.1 |
| d1 | 0.0 |
| d2 | 0.0 |
| d3 | 46.0 |
| d4 | 0.0 |
| d5 | 0.0 |
| d6 | 9.4 |
| c1 | 22.5 |
| c2 | 18.3 |
| c3 | 15.5 |
| c4 | 81.7 |

## How to read this report

* **A** = macro bullish gate (^GSPC + ^IXIC + ^VIX). Weeks where A fails are excluded from sub-condition rate denominators — the validation isolates per-ticker filters.
* **B / C / D** = per-ticker filters (base + breakout + exclusions). C is gated on B yielding a bullish pivot (R3-D1 héritage module 32).
* **Signal** = a trade signal is emitted when *every* filter passes and ``compute_trade_levels`` returns valid entry / stop / targets. This is the same definition the live Friday pipeline uses (signal_eval_production DEC-021).