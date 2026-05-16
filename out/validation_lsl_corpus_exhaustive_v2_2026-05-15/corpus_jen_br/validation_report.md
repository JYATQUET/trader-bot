# Validation chartiste — Phase 9 module 33 (JEN.BR)

**Ticker** : `JEN.BR`
**Window** : 2011-06-02 → 2014-04-30
**Fridays evaluated** : 148
**FILTER A passing weeks** : 148
**Signals emitted** : 0
**Generated** : 2026-05-15T10:24:34+00:00

## VERDICT

### ❌ NOT DETECTED

The bot **did NOT emit a single trade signal** across 148 Friday slices in the window. A specific sub-condition blocks the textbook setup — see the diagnosis section.

### Suspect sub-condition (lowest pass-rate)

`b3` — 0.0 % pass rate over A-passing weeks.

## Chartist annotations vs bot detection

| Annotation | Date | Bot row | Pivot ? | B / C / D | Signal ? |
|---|---|---|---|---|---|
| Jensen Group breakout fin 2013 | 2013-11-15 | 2013-11-15 | ✗ | B=False C=False D=False | ❌ |

## Per-week sub-conditions (focus window ± 5 weeks)

| Friday | A | B1 | B2 | B3 | B4 | B-pass | Piv | D1 | D2 | D3 | D4 | D5 | D6 | D-pass | C-elig | C1 | C2 | C3 | C4 | C-pass | Signal |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2013-10-11 | ✓ | · | · | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | · | · | · | ✓ | · | ❌ |
| 2013-10-18 | ✓ | · | · | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | · | · | · | ✓ | · | ❌ |
| 2013-10-25 | ✓ | · | · | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | · | · | ✓ | ✓ | · | ❌ |
| 2013-11-01 | ✓ | · | · | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | · | · | · | ✓ | · | ❌ |
| 2013-11-08 | ✓ | · | · | · | ✓ | · | ✓ | · | · | ✓ | · | · | · | · | ✓ | ✓ | · | · | ✓ | · | ❌ |
| 2013-11-15 | ✓ | · | · | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | ❌ |
| 2013-11-22 | ✓ | · | · | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | ❌ |
| 2013-11-29 | ✓ | · | · | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | ❌ |
| 2013-12-06 | ✓ | · | · | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | ❌ |
| 2013-12-13 | ✓ | · | · | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | ❌ |
| 2013-12-20 | ✓ | · | ✓ | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | ❌ |

## Sub-condition pass-rates (A-passing weeks only)

| Sub | Pass-rate (%) |
|---|---|
| b1 | 8.1 |
| b2 | 60.8 |
| b3 | 0.0 |
| b4 | 62.8 |
| d1 | 0.0 |
| d2 | 0.0 |
| d3 | 50.0 |
| d4 | 0.0 |
| d5 | 0.0 |
| d6 | 0.0 |
| c1 | 26.9 |
| c2 | 17.2 |
| c3 | 22.6 |
| c4 | 72.0 |

## How to read this report

* **A** = macro bullish gate (^GSPC + ^IXIC + ^VIX). Weeks where A fails are excluded from sub-condition rate denominators — the validation isolates per-ticker filters.
* **B / C / D** = per-ticker filters (base + breakout + exclusions). C is gated on B yielding a bullish pivot (R3-D1 héritage module 32).
* **Signal** = a trade signal is emitted when *every* filter passes and ``compute_trade_levels`` returns valid entry / stop / targets. This is the same definition the live Friday pipeline uses (signal_eval_production DEC-021).