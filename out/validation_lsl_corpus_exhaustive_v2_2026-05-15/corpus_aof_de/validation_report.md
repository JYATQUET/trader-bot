# Validation chartiste — Phase 9 module 33 (AOF.DE)

**Ticker** : `AOF.DE`
**Window** : 2012-04-01 → 2015-03-31
**Fridays evaluated** : 152
**FILTER A passing weeks** : 152
**Signals emitted** : 0
**Generated** : 2026-05-15T10:24:16+00:00

## VERDICT

### ❌ NOT DETECTED

The bot **did NOT emit a single trade signal** across 152 Friday slices in the window. A specific sub-condition blocks the textbook setup — see the diagnosis section.

### Suspect sub-condition (lowest pass-rate)

`b3` — 0.0 % pass rate over A-passing weeks.

## Chartist annotations vs bot detection

| Annotation | Date | Bot row | Pivot ? | B / C / D | Signal ? |
|---|---|---|---|---|---|
| Atoss Software AG breakout fin 2014 | 2014-11-15 | 2014-11-21 | ✓ | B=False C=True D=False | ❌ |

## Per-week sub-conditions (focus window ± 5 weeks)

| Friday | A | B1 | B2 | B3 | B4 | B-pass | Piv | D1 | D2 | D3 | D4 | D5 | D6 | D-pass | C-elig | C1 | C2 | C3 | C4 | C-pass | Signal |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2014-10-17 | ✓ | · | · | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | · | · | · | ✓ | · | ❌ |
| 2014-10-24 | ✓ | · | · | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | · | · | ✓ | ✓ | · | ❌ |
| 2014-10-31 | ✓ | · | · | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | · | · | · | ✓ | · | ❌ |
| 2014-11-07 | ✓ | · | · | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | · | · | · | ✓ | · | ❌ |
| 2014-11-14 | ✓ | · | · | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | · | · | ✓ | ✓ | · | ❌ |
| 2014-11-21 | ✓ | · | · | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ❌ |
| 2014-11-28 | ✓ | · | · | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | ✓ | ✓ | · | · | · | ❌ |
| 2014-12-05 | ✓ | · | · | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | ✓ | · | · | · | · | ❌ |
| 2014-12-12 | ✓ | · | · | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | ✓ | · | · | · | · | ❌ |
| 2014-12-19 | ✓ | · | · | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | ✓ | ✓ | ✓ | · | · | ❌ |

## Sub-condition pass-rates (A-passing weeks only)

| Sub | Pass-rate (%) |
|---|---|
| b1 | 1.3 |
| b2 | 57.2 |
| b3 | 0.0 |
| b4 | 66.4 |
| d1 | 0.0 |
| d2 | 0.0 |
| d3 | 57.2 |
| d4 | 0.0 |
| d5 | 0.0 |
| d6 | 0.0 |
| c1 | 27.7 |
| c2 | 17.8 |
| c3 | 18.8 |
| c4 | 73.3 |

## How to read this report

* **A** = macro bullish gate (^GSPC + ^IXIC + ^VIX). Weeks where A fails are excluded from sub-condition rate denominators — the validation isolates per-ticker filters.
* **B / C / D** = per-ticker filters (base + breakout + exclusions). C is gated on B yielding a bullish pivot (R3-D1 héritage module 32).
* **Signal** = a trade signal is emitted when *every* filter passes and ``compute_trade_levels`` returns valid entry / stop / targets. This is the same definition the live Friday pipeline uses (signal_eval_production DEC-021).