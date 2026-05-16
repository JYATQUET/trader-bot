# Validation chartiste — Phase 9 module 33 (HYQ.DE)

**Ticker** : `HYQ.DE`
**Window** : 2013-01-01 → 2016-06-30
**Fridays evaluated** : 178
**FILTER A passing weeks** : 178
**Signals emitted** : 0
**Generated** : 2026-05-15T08:50:21+00:00

## VERDICT

### ❌ NOT DETECTED

The bot **did NOT emit a single trade signal** across 178 Friday slices in the window. A specific sub-condition blocks the textbook setup — see the diagnosis section.

### Suspect sub-condition (lowest pass-rate)

`b3` — 0.0 % pass rate over A-passing weeks.

## Chartist annotations vs bot detection

| Annotation | Date | Bot row | Pivot ? | B / C / D | Signal ? |
|---|---|---|---|---|---|
| Hypoport DE substitute Atoss Software AG 2014-2016 | 2015-03-01 | 2015-03-06 | ✓ | B=True C=False D=False | ❌ |

## Per-week sub-conditions (focus window ± 5 weeks)

| Friday | A | B1 | B2 | B3 | B4 | B-pass | Piv | D1 | D2 | D3 | D4 | D5 | D6 | D-pass | C-elig | C1 | C2 | C3 | C4 | C-pass | Signal |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2015-01-30 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | ✓ | · | ✓ | · | · | ❌ |
| 2015-02-06 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | ✓ | ✓ | ✓ | · | · | ❌ |
| 2015-02-13 | ✓ | · | ✓ | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | ❌ |
| 2015-02-20 | ✓ | · | ✓ | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | ❌ |
| 2015-02-27 | ✓ | · | ✓ | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | ❌ |
| 2015-03-06 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | · | · | · | · | · | ✓ | ✓ | · | ✓ | · | · | ❌ |
| 2015-03-13 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | · | · | · | · | · | ✓ | ✓ | · | · | · | · | ❌ |
| 2015-03-20 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | · | · | · | · | · | ✓ | ✓ | · | · | · | · | ❌ |
| 2015-03-27 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | · | · | · | · | · | ✓ | ✓ | · | · | · | · | ❌ |
| 2015-04-03 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | · | · | · | · | · | ✓ | · | · | · | · | · | ❌ |

## Sub-condition pass-rates (A-passing weeks only)

| Sub | Pass-rate (%) |
|---|---|
| b1 | 30.9 |
| b2 | 94.4 |
| b3 | 0.0 |
| b4 | 58.4 |
| d1 | 0.0 |
| d2 | 0.0 |
| d3 | 37.1 |
| d4 | 0.0 |
| d5 | 0.0 |
| d6 | 0.0 |
| c1 | 48.1 |
| c2 | 23.1 |
| c3 | 19.2 |
| c4 | 50.0 |

## How to read this report

* **A** = macro bullish gate (^GSPC + ^IXIC + ^VIX). Weeks where A fails are excluded from sub-condition rate denominators — the validation isolates per-ticker filters.
* **B / C / D** = per-ticker filters (base + breakout + exclusions). C is gated on B yielding a bullish pivot (R3-D1 héritage module 32).
* **Signal** = a trade signal is emitted when *every* filter passes and ``compute_trade_levels`` returns valid entry / stop / targets. This is the same definition the live Friday pipeline uses (signal_eval_production DEC-021).