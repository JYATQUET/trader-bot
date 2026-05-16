# Validation chartiste — Phase 9 module 33 (DIB.MI)

**Ticker** : `DIB.MI`
**Window** : 2012-09-01 → 2015-04-30
**Fridays evaluated** : 134
**FILTER A passing weeks** : 134
**Signals emitted** : 0
**Generated** : 2026-05-15T10:24:23+00:00

## VERDICT

### ❌ NOT DETECTED

The bot **did NOT emit a single trade signal** across 134 Friday slices in the window. A specific sub-condition blocks the textbook setup — see the diagnosis section.

### Suspect sub-condition (lowest pass-rate)

`b3` — 0.0 % pass rate over A-passing weeks.

## Chartist annotations vs bot detection

| Annotation | Date | Bot row | Pivot ? | B / C / D | Signal ? |
|---|---|---|---|---|---|
| Digital Bros breakout 2015 | 2015-01-15 | 2015-01-16 | ✓ | B=False C=False D=False | ❌ |

## Per-week sub-conditions (focus window ± 5 weeks)

| Friday | A | B1 | B2 | B3 | B4 | B-pass | Piv | D1 | D2 | D3 | D4 | D5 | D6 | D-pass | C-elig | C1 | C2 | C3 | C4 | C-pass | Signal |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2014-12-12 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | · | · | · | ✓ | · | ❌ |
| 2014-12-19 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | · | · | · | ✓ | · | ❌ |
| 2014-12-26 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | · | · | · | · | · | ❌ |
| 2015-01-02 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | · | · | · | ✓ | · | ❌ |
| 2015-01-09 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | · | · | ✓ | ✓ | · | ❌ |
| 2015-01-16 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | · | ✓ | · | ✓ | · | ❌ |
| 2015-01-23 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | · | ✓ | · | ✓ | · | ❌ |
| 2015-01-30 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | · | · | ✓ | ✓ | · | ❌ |
| 2015-02-06 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ❌ |
| 2015-02-13 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | ✓ | · | · | · | · | ❌ |

## Sub-condition pass-rates (A-passing weeks only)

| Sub | Pass-rate (%) |
|---|---|
| b1 | 26.9 |
| b2 | 80.6 |
| b3 | 0.0 |
| b4 | 50.7 |
| d1 | 0.0 |
| d2 | 0.0 |
| d3 | 38.1 |
| d4 | 0.0 |
| d5 | 0.0 |
| d6 | 26.1 |
| c1 | 39.7 |
| c2 | 29.4 |
| c3 | 17.6 |
| c4 | 61.8 |

## How to read this report

* **A** = macro bullish gate (^GSPC + ^IXIC + ^VIX). Weeks where A fails are excluded from sub-condition rate denominators — the validation isolates per-ticker filters.
* **B / C / D** = per-ticker filters (base + breakout + exclusions). C is gated on B yielding a bullish pivot (R3-D1 héritage module 32).
* **Signal** = a trade signal is emitted when *every* filter passes and ``compute_trade_levels`` returns valid entry / stop / targets. This is the same definition the live Friday pipeline uses (signal_eval_production DEC-021).