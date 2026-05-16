# Validation chartiste — Phase 9 module 33 (MTV.MI)

**Ticker** : `MTV.MI`
**Window** : 2013-01-01 → 2014-12-31
**Fridays evaluated** : 100
**FILTER A passing weeks** : 100
**Signals emitted** : 0
**Generated** : 2026-05-15T08:50:17+00:00

## VERDICT

### ❌ NOT DETECTED

The bot **did NOT emit a single trade signal** across 100 Friday slices in the window. A specific sub-condition blocks the textbook setup — see the diagnosis section.

### Suspect sub-condition (lowest pass-rate)

`b3` — 0.0 % pass rate over A-passing weeks.

## Chartist annotations vs bot detection

| Annotation | Date | Bot row | Pivot ? | B / C / D | Signal ? |
|---|---|---|---|---|---|
| Mediaset IT substitute Resilux 2013-2014 | 2014-04-01 | 2014-04-04 | ✓ | B=False C=False D=False | ❌ |

## Per-week sub-conditions (focus window ± 5 weeks)

| Friday | A | B1 | B2 | B3 | B4 | B-pass | Piv | D1 | D2 | D3 | D4 | D5 | D6 | D-pass | C-elig | C1 | C2 | C3 | C4 | C-pass | Signal |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2014-02-28 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | · | · | · | · | ❌ |
| 2014-03-07 | ✓ | · | ✓ | · | ✓ | · | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | · | · | · | · | ❌ |
| 2014-03-14 | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | · | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | · | · | · | · | ❌ |
| 2014-03-21 | ✓ | ✓ | ✓ | · | ✓ | · | ✓ | · | · | · | · | · | ✓ | · | ✓ | ✓ | · | · | · | · | ❌ |
| 2014-03-28 | ✓ | ✓ | ✓ | · | ✓ | · | ✓ | · | · | · | · | · | ✓ | · | ✓ | ✓ | · | · | · | · | ❌ |
| 2014-04-04 | ✓ | ✓ | ✓ | · | ✓ | · | ✓ | · | · | · | · | · | ✓ | · | ✓ | ✓ | ✓ | · | · | · | ❌ |
| 2014-04-11 | ✓ | ✓ | ✓ | · | ✓ | · | ✓ | · | · | · | · | · | ✓ | · | ✓ | ✓ | ✓ | · | · | · | ❌ |
| 2014-04-18 | ✓ | ✓ | ✓ | · | ✓ | · | ✓ | · | · | · | · | · | ✓ | · | ✓ | · | · | · | · | · | ❌ |
| 2014-04-25 | ✓ | ✓ | ✓ | · | ✓ | · | ✓ | · | · | · | · | · | ✓ | · | ✓ | ✓ | · | · | · | · | ❌ |
| 2014-05-02 | ✓ | ✓ | ✓ | · | ✓ | · | ✓ | · | · | · | · | · | ✓ | · | ✓ | ✓ | ✓ | ✓ | · | · | ❌ |

## Sub-condition pass-rates (A-passing weeks only)

| Sub | Pass-rate (%) |
|---|---|
| b1 | 16.0 |
| b2 | 97.0 |
| b3 | 0.0 |
| b4 | 49.0 |
| d1 | 0.0 |
| d2 | 0.0 |
| d3 | 37.0 |
| d4 | 0.0 |
| d5 | 0.0 |
| d6 | 94.0 |
| c1 | 28.6 |
| c2 | 16.3 |
| c3 | 8.2 |
| c4 | 67.3 |

## How to read this report

* **A** = macro bullish gate (^GSPC + ^IXIC + ^VIX). Weeks where A fails are excluded from sub-condition rate denominators — the validation isolates per-ticker filters.
* **B / C / D** = per-ticker filters (base + breakout + exclusions). C is gated on B yielding a bullish pivot (R3-D1 héritage module 32).
* **Signal** = a trade signal is emitted when *every* filter passes and ``compute_trade_levels`` returns valid entry / stop / targets. This is the same definition the live Friday pipeline uses (signal_eval_production DEC-021).