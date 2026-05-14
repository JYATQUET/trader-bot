# Validation chartiste — Phase 9 module 33 (ANET)

**Ticker** : `ANET`
**Window** : 2023-01-01 → 2024-12-31
**Fridays evaluated** : 100
**FILTER A passing weeks** : 57
**Signals emitted** : 0
**Generated** : 2026-05-14T16:02:50+00:00

## VERDICT

### ❌ NOT DETECTED

The bot **did NOT emit a single trade signal** across 100 Friday slices in the window. A specific sub-condition blocks the textbook setup — see the diagnosis section.

### Suspect sub-condition (lowest pass-rate)

`b2` — 0.0 % pass rate over A-passing weeks.

## Chartist annotations vs bot detection

| Annotation | Date | Bot row | Pivot ? | B / C / D | Signal ? |
|---|---|---|---|---|---|
| Point 1 (tight base Aug 16) | 2024-08-16 | 2024-08-16 | ✗ | B=False C=False D=False | ❌ |
| Point 2 (tight base Aug 23) | 2024-08-23 | 2024-08-23 | ✗ | B=False C=False D=False | ❌ |
| Point 3 (tight base Aug 30) | 2024-08-30 | 2024-08-30 | ✗ | B=False C=False D=False | ❌ |
| Point 4 (shakeout Sep 6) | 2024-09-06 | 2024-09-06 | ✗ | B=False C=False D=False | ❌ |
| Point 5 (breakout Sep 20) | 2024-09-20 | 2024-09-20 | ✗ | B=False C=False D=False | ❌ |
| Point 6 (continuation Oct 11) | 2024-10-11 | 2024-10-11 | ✗ | B=False C=False D=False | ❌ |

## Per-week sub-conditions (focus window ± 5 weeks)

| Friday | A | B1 | B2 | B3 | B4 | B-pass | Piv | D1 | D2 | D3 | D4 | D5 | D6 | D-pass | C-elig | C1 | C2 | C3 | C4 | C-pass | Signal |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2024-07-12 | ✓ | ✓ | · | · | · | · | ✗ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | ✗ | · | · | · | · | · | ❌ |
| 2024-07-19 | ✓ | · | · | · | · | · | ✗ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | ✗ | · | · | · | · | · | ❌ |
| 2024-07-26 | ✓ | · | · | · | · | · | ✗ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | ✗ | · | · | · | · | · | ❌ |
| 2024-08-02 | · | · | · | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | · |
| 2024-08-09 | · | · | · | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | · |
| 2024-08-16 | · | · | · | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | · |
| 2024-08-23 | · | · | · | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | · |
| 2024-08-30 | · | · | · | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | · |
| 2024-09-06 | · | · | · | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | · |
| 2024-09-13 | · | · | · | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | · |
| 2024-09-20 | · | · | · | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | · |
| 2024-09-27 | · | · | · | · | · | · | ✗ | · | · | · | · | · | · | · | ✗ | · | · | · | · | · | · |
| 2024-10-04 | ✓ | ✓ | · | · | · | · | ✗ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | ✗ | · | · | · | · | · | ❌ |
| 2024-10-11 | ✓ | ✓ | · | · | · | · | ✗ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | ✗ | · | · | · | · | · | ❌ |
| 2024-10-18 | ✓ | ✓ | · | · | · | · | ✗ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | ✗ | · | · | · | · | · | ❌ |
| 2024-10-25 | ✓ | ✓ | · | · | · | · | ✗ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | ✗ | · | · | · | · | · | ❌ |
| 2024-11-01 | ✓ | ✓ | · | · | · | · | ✗ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | ✗ | · | · | · | · | · | ❌ |
| 2024-11-08 | ✓ | · | · | · | · | · | ✗ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | ✗ | · | · | · | · | · | ❌ |
| 2024-11-15 | ✓ | · | · | · | · | · | ✗ | ✓ | ✓ | · | ✓ | ✓ | ✓ | · | ✗ | · | · | · | · | · | ❌ |

## Sub-condition pass-rates (A-passing weeks only)

| Sub | Pass-rate (%) |
|---|---|
| b1 | 40.4 |
| b2 | 0.0 |
| b3 | 38.6 |
| b4 | 1.8 |
| d1 | 100.0 |
| d2 | 100.0 |
| d3 | 8.8 |
| d4 | 100.0 |
| d5 | 100.0 |
| d6 | 100.0 |
| c1 | 13.6 |
| c2 | 18.2 |
| c3 | 9.1 |
| c4 | 9.1 |

## How to read this report

* **A** = macro bullish gate (^GSPC + ^IXIC + ^VIX). Weeks where A fails are excluded from sub-condition rate denominators — the validation isolates per-ticker filters.
* **B / C / D** = per-ticker filters (base + breakout + exclusions). C is gated on B yielding a bullish pivot (R3-D1 héritage module 32).
* **Signal** = a trade signal is emitted when *every* filter passes and ``compute_trade_levels`` returns valid entry / stop / targets. This is the same definition the live Friday pipeline uses (signal_eval_production DEC-021).