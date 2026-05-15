# Validation chartiste — Phase 9 module 33 (SYZ.DE)

**Ticker** : `SYZ.DE`
**Window** : 2011-06-02 → 2014-03-31
**Fridays evaluated** : 144
**FILTER A passing weeks** : 144
**Signals emitted** : 0
**Generated** : 2026-05-15T10:24:42+00:00

## VERDICT

### ❌ NOT DETECTED

The bot **did NOT emit a single trade signal** across 144 Friday slices in the window. A specific sub-condition blocks the textbook setup — see the diagnosis section.

### Suspect sub-condition (lowest pass-rate)

`b1` — 0.0 % pass rate over A-passing weeks.

## Chartist annotations vs bot detection

| Annotation | Date | Bot row | Pivot ? | B / C / D | Signal ? |
|---|---|---|---|---|---|
| Syzygy AG breakout 2013 | 2013-11-01 | 2013-11-01 | ✓ | B=False C=False D=False | ❌ |

## Per-week sub-conditions (focus window ± 5 weeks)

| Friday | A | B1 | B2 | B3 | B4 | B-pass | Piv | D1 | D2 | D3 | D4 | D5 | D6 | D-pass | C-elig | C1 | C2 | C3 | C4 | C-pass | Signal |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2013-09-27 | ✓ | · | · | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | · | · | ✓ | ✓ | · | ❌ |
| 2013-10-04 | ✓ | · | · | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | · | · | ✓ | ✓ | · | ❌ |
| 2013-10-11 | ✓ | · | · | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | · | ✓ | ✓ | ✓ | · | ❌ |
| 2013-10-18 | ✓ | · | · | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | · | · | ✓ | ✓ | · | ❌ |
| 2013-10-25 | ✓ | · | · | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | · | · | · | ✓ | · | ❌ |
| 2013-11-01 | ✓ | · | · | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | · | · | · | ✓ | · | ❌ |
| 2013-11-08 | ✓ | · | · | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | · | · | · | ✓ | · | ❌ |
| 2013-11-15 | ✓ | · | · | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | ✓ | ✓ | · | · | · | ❌ |
| 2013-11-22 | ✓ | · | · | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | ✓ | ✓ | ✓ | · | · | ❌ |
| 2013-11-29 | ✓ | · | · | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | ❌ |
| 2013-12-06 | ✓ | · | · | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | ✓ | · | ✓ | · | · | ❌ |

## Sub-condition pass-rates (A-passing weeks only)

| Sub | Pass-rate (%) |
|---|---|
| b1 | 0.0 |
| b2 | 41.7 |
| b3 | 0.0 |
| b4 | 69.4 |
| d1 | 0.0 |
| d2 | 0.0 |
| d3 | 59.0 |
| d4 | 0.0 |
| d5 | 0.0 |
| d6 | 0.0 |
| c1 | 24.0 |
| c2 | 23.0 |
| c3 | 23.0 |
| c4 | 81.0 |

## How to read this report

* **A** = macro bullish gate (^GSPC + ^IXIC + ^VIX). Weeks where A fails are excluded from sub-condition rate denominators — the validation isolates per-ticker filters.
* **B / C / D** = per-ticker filters (base + breakout + exclusions). C is gated on B yielding a bullish pivot (R3-D1 héritage module 32).
* **Signal** = a trade signal is emitted when *every* filter passes and ``compute_trade_levels`` returns valid entry / stop / targets. This is the same definition the live Friday pipeline uses (signal_eval_production DEC-021).