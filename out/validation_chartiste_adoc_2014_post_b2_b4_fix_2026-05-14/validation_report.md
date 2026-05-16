# Validation chartiste — Phase 9 module 33 (ADOC.PA)

**Ticker** : `ADOC.PA`
**Window** : 2013-01-01 → 2014-12-31
**Fridays evaluated** : 100
**FILTER A passing weeks** : 63
**Signals emitted** : 0
**Generated** : 2026-05-14T16:02:27+00:00

## VERDICT

### ❌ NOT DETECTED

The bot **did NOT emit a single trade signal** across 100 Friday slices in the window. A specific sub-condition blocks the textbook setup — see the diagnosis section.

### Suspect sub-condition (lowest pass-rate)

`b2` — 0.0 % pass rate over A-passing weeks.

## Chartist annotations vs bot detection

| Annotation | Date | Bot row | Pivot ? | B / C / D | Signal ? |
|---|---|---|---|---|---|
| Point 1 (spike volume pivot formation) | 2014-02-14 | 2014-02-14 | ✗ | B=False C=False D=False | ❌ |
| Point 1bis (consolidation start) | 2014-04-11 | 2014-04-11 | ✗ | B=False C=False D=False | ❌ |
| Point 2 (triangle ascendant base) | 2014-09-12 | 2014-09-12 | ✓ | B=False C=False D=False | ❌ |
| Point 3 (breakout candle volume 2000k+) | 2014-09-26 | 2014-09-26 | ✓ | B=False C=False D=False | ❌ |

## Per-week sub-conditions (focus window ± 5 weeks)

| Friday | A | B1 | B2 | B3 | B4 | B-pass | Piv | D1 | D2 | D3 | D4 | D5 | D6 | D-pass | C-elig | C1 | C2 | C3 | C4 | C-pass | Signal |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2014-01-10 | ✓ | · | · | · | · | · | ✗ | ✓ | ✓ | · | · | · | ✓ | · | ✗ | · | · | · | · | · | ❌ |
| 2014-01-17 | ✓ | · | · | · | · | · | ✗ | ✓ | ✓ | · | · | · | ✓ | · | ✗ | · | · | · | · | · | ❌ |
| 2014-01-24 | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | · | · | · | ✓ | · | ✓ | · | · | · | · | · | ❌ |
| 2014-01-31 | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | · | · | ✓ | · | ✓ | · | · | · | · | · | ❌ |
| 2014-02-07 | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | · | · | · | ✓ | · | ✓ | ✓ | · | · | ✓ | · | ❌ |
| 2014-02-14 | ✓ | · | · | · | · | · | ✗ | ✓ | ✓ | · | · | ✓ | ✓ | · | ✗ | · | · | · | · | · | ❌ |
| 2014-02-21 | ✓ | · | · | · | · | · | ✗ | ✓ | ✓ | · | · | ✓ | ✓ | · | ✗ | · | · | · | · | · | ❌ |
| 2014-02-28 | ✓ | · | · | · | · | · | ✗ | ✓ | ✓ | · | · | ✓ | ✓ | · | ✗ | · | · | · | · | · | ❌ |
| 2014-03-07 | ✓ | · | · | · | · | · | ✗ | ✓ | ✓ | · | · | ✓ | ✓ | · | ✗ | · | · | · | · | · | ❌ |
| 2014-03-14 | ✓ | · | · | · | · | · | ✗ | ✓ | ✓ | · | · | ✓ | ✓ | · | ✗ | · | · | · | · | · | ❌ |
| 2014-03-21 | ✓ | ✓ | · | · | · | · | ✗ | ✓ | ✓ | · | · | ✓ | ✓ | · | ✗ | · | · | · | · | · | ❌ |
| 2014-03-28 | ✓ | ✓ | · | · | · | · | ✗ | ✓ | ✓ | · | · | ✓ | ✓ | · | ✗ | · | · | · | · | · | ❌ |
| 2014-04-04 | · | · | · | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | · |
| 2014-04-11 | · | · | · | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | · |
| 2014-04-18 | · | · | · | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | · |
| 2014-04-25 | · | · | · | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | · |
| 2014-05-02 | · | · | · | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | · |
| 2014-05-09 | · | · | · | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | · |
| 2014-05-16 | · | · | · | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | · |
| 2014-08-08 | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | · | · | ✓ | ✓ | · | ✓ | · | · | · | · | · | ❌ |
| 2014-08-15 | ✓ | · | · | · | · | · | ✗ | ✓ | ✓ | · | · | ✓ | ✓ | · | ✗ | · | · | · | · | · | ❌ |
| 2014-08-22 | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | · | · | ✓ | ✓ | · | ✓ | · | ✓ | · | · | · | ❌ |
| 2014-08-29 | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | · | ✓ | ✓ | · | ✓ | · | · | · | · | · | ❌ |
| 2014-09-05 | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | · | ✓ | ✓ | · | ✓ | · | · | · | · | · | ❌ |
| 2014-09-12 | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | · | · | ✓ | ✓ | · | ✓ | ✓ | · | · | · | · | ❌ |
| 2014-09-19 | ✓ | ✓ | · | ✓ | · | · | ✓ | ✓ | ✓ | · | · | ✓ | ✓ | · | ✓ | · | · | ✓ | · | · | ❌ |
| 2014-09-26 | ✓ | ✓ | · | ✓ | · | · | ✓ | ✓ | ✓ | · | · | ✓ | ✓ | · | ✓ | · | · | · | · | · | ❌ |
| 2014-10-03 | ✓ | ✓ | · | ✓ | · | · | ✓ | ✓ | ✓ | · | · | ✓ | ✓ | · | ✓ | ✓ | · | · | · | · | ❌ |
| 2014-10-10 | · | · | · | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | · |
| 2014-10-17 | · | · | · | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | · |
| 2014-10-24 | · | · | · | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | · |
| 2014-10-31 | · | · | · | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | · |

## Sub-condition pass-rates (A-passing weeks only)

| Sub | Pass-rate (%) |
|---|---|
| b1 | 20.6 |
| b2 | 0.0 |
| b3 | 31.7 |
| b4 | 0.0 |
| d1 | 100.0 |
| d2 | 100.0 |
| d3 | 11.1 |
| d4 | 0.0 |
| d5 | 57.1 |
| d6 | 100.0 |
| c1 | 15.0 |
| c2 | 20.0 |
| c3 | 10.0 |
| c4 | 5.0 |

## How to read this report

* **A** = macro bullish gate (^GSPC + ^IXIC + ^VIX). Weeks where A fails are excluded from sub-condition rate denominators — the validation isolates per-ticker filters.
* **B / C / D** = per-ticker filters (base + breakout + exclusions). C is gated on B yielding a bullish pivot (R3-D1 héritage module 32).
* **Signal** = a trade signal is emitted when *every* filter passes and ``compute_trade_levels`` returns valid entry / stop / targets. This is the same definition the live Friday pipeline uses (signal_eval_production DEC-021).