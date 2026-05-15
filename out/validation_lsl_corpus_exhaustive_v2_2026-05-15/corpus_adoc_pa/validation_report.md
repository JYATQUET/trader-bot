# Validation chartiste — Phase 9 module 33 (ADOC.PA)

**Ticker** : `ADOC.PA`
**Window** : 2012-04-01 → 2014-12-31
**Fridays evaluated** : 139
**FILTER A passing weeks** : 139
**Signals emitted** : 0
**Generated** : 2026-05-15T10:24:12+00:00

## VERDICT

### ❌ NOT DETECTED

The bot **did NOT emit a single trade signal** across 139 Friday slices in the window. A specific sub-condition blocks the textbook setup — see the diagnosis section.

### Suspect sub-condition (lowest pass-rate)

`b3` — 0.0 % pass rate over A-passing weeks.

## Chartist annotations vs bot detection

| Annotation | Date | Bot row | Pivot ? | B / C / D | Signal ? |
|---|---|---|---|---|---|
| Adocia breakout sept 2014 (1er ex. formateur) | 2014-09-26 | 2014-09-26 | ✓ | B=True C=False D=True | ❌ |

## Per-week sub-conditions (focus window ± 5 weeks)

| Friday | A | B1 | B2 | B3 | B4 | B-pass | Piv | D1 | D2 | D3 | D4 | D5 | D6 | D-pass | C-elig | C1 | C2 | C3 | C4 | C-pass | Signal |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2014-08-22 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | · | ✓ | · | ✓ | · | ❌ |
| 2014-08-29 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | · | · | · | ✓ | · | ❌ |
| 2014-09-05 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | · | · | · | ✓ | · | ❌ |
| 2014-09-12 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | · | · | · | · | ❌ |
| 2014-09-19 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | · | ✓ | · | · | ❌ |
| 2014-09-26 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | · | · | · | · | ❌ |
| 2014-10-03 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | · | · | · | · | ❌ |
| 2014-10-10 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | · | ✓ | · | · | ❌ |
| 2014-10-17 | ✓ | ✓ | ✓ | · | ✓ | · | ✓ | · | · | · | · | · | ✓ | · | ✓ | ✓ | · | ✓ | · | · | ❌ |
| 2014-10-24 | ✓ | ✓ | ✓ | · | · | · | ✗ | · | · | · | · | · | ✓ | · | ✗ | · | · | · | · | · | ❌ |
| 2014-10-31 | ✓ | ✓ | ✓ | · | · | · | ✗ | · | · | · | · | · | ✓ | · | ✗ | · | · | · | · | · | ❌ |

## Sub-condition pass-rates (A-passing weeks only)

| Sub | Pass-rate (%) |
|---|---|
| b1 | 15.8 |
| b2 | 96.4 |
| b3 | 0.0 |
| b4 | 26.6 |
| d1 | 0.0 |
| d2 | 0.0 |
| d3 | 15.8 |
| d4 | 0.0 |
| d5 | 0.0 |
| d6 | 23.7 |
| c1 | 59.5 |
| c2 | 18.9 |
| c3 | 16.2 |
| c4 | 43.2 |

## How to read this report

* **A** = macro bullish gate (^GSPC + ^IXIC + ^VIX). Weeks where A fails are excluded from sub-condition rate denominators — the validation isolates per-ticker filters.
* **B / C / D** = per-ticker filters (base + breakout + exclusions). C is gated on B yielding a bullish pivot (R3-D1 héritage module 32).
* **Signal** = a trade signal is emitted when *every* filter passes and ``compute_trade_levels`` returns valid entry / stop / targets. This is the same definition the live Friday pipeline uses (signal_eval_production DEC-021).