# Validation chartiste — Phase 9 module 33 (JEN.BR)

**Ticker** : `JEN.BR`
**Window** : 2013-01-01 → 2014-12-31
**Fridays evaluated** : 100
**FILTER A passing weeks** : 100
**Signals emitted** : 0
**Generated** : 2026-05-15T08:50:05+00:00

## VERDICT

### ❌ NOT DETECTED

The bot **did NOT emit a single trade signal** across 100 Friday slices in the window. A specific sub-condition blocks the textbook setup — see the diagnosis section.

### Suspect sub-condition (lowest pass-rate)

`b1` — 0.0 % pass rate over A-passing weeks.

## Chartist annotations vs bot detection

| Annotation | Date | Bot row | Pivot ? | B / C / D | Signal ? |
|---|---|---|---|---|---|
| Jensen-Group BE substitute Picanol 2013-2014 | 2014-06-01 | 2014-06-06 | ✗ | B=False C=False D=False | ❌ |

## Per-week sub-conditions (focus window ± 5 weeks)

| Friday | A | B1 | B2 | B3 | B4 | B-pass | Piv | D1 | D2 | D3 | D4 | D5 | D6 | D-pass | C-elig | C1 | C2 | C3 | C4 | C-pass | Signal |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2014-05-02 | ✓ | · | ✓ | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | ❌ |
| 2014-05-09 | ✓ | · | ✓ | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | ❌ |
| 2014-05-16 | ✓ | · | ✓ | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | ❌ |
| 2014-05-23 | ✓ | · | ✓ | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | ❌ |
| 2014-05-30 | ✓ | · | ✓ | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | ❌ |
| 2014-06-06 | ✓ | · | ✓ | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | ❌ |
| 2014-06-13 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | · | · | · | ✓ | · | ❌ |
| 2014-06-20 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | · | · | · | ✓ | · | ❌ |
| 2014-06-27 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | · | · | · | ✓ | · | ❌ |
| 2014-07-04 | ✓ | · | · | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | · | · | · | ✓ | · | ❌ |

## Sub-condition pass-rates (A-passing weeks only)

| Sub | Pass-rate (%) |
|---|---|
| b1 | 0.0 |
| b2 | 65.0 |
| b3 | 0.0 |
| b4 | 52.0 |
| d1 | 0.0 |
| d2 | 0.0 |
| d3 | 33.0 |
| d4 | 0.0 |
| d5 | 0.0 |
| d6 | 0.0 |
| c1 | 50.0 |
| c2 | 13.5 |
| c3 | 25.0 |
| c4 | 55.8 |

## How to read this report

* **A** = macro bullish gate (^GSPC + ^IXIC + ^VIX). Weeks where A fails are excluded from sub-condition rate denominators — the validation isolates per-ticker filters.
* **B / C / D** = per-ticker filters (base + breakout + exclusions). C is gated on B yielding a bullish pivot (R3-D1 héritage module 32).
* **Signal** = a trade signal is emitted when *every* filter passes and ``compute_trade_levels`` returns valid entry / stop / targets. This is the same definition the live Friday pipeline uses (signal_eval_production DEC-021).