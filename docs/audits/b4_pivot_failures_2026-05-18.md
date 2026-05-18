# Probe b4 pivot failures — DEC-050.3 module 44 Round 3.3 Item 1.2

**Date** : 2026-05-18T09:48:45Z
**Cache OHLCV daily** : `C:\Users\tanvi\Downloads\Trading Agent\dev\trader-bot\cache\ohlcv\daily`
**Mode** : read-only (no DB write, no scoring side-effect)

## §1. Variants testées

| Variant | lookback_weeks | min_touches | min_pattern_weeks | max_spread_pct |
|---|---|---|---|---|
| A_current_v2_0 | 32 | 2 | 16 | 0.2 |
| B_lookback_26 | 26 | 2 | 16 | 0.2 |
| C_lookback_52_min_pat_12 | 52 | 2 | 12 | 0.2 |
| D_lookback_26_min_pat_12_spread_25 | 26 | 2 | 12 | 0.25 |
| E_lookback_40_min_pat_12 | 40 | 2 | 12 | 0.25 |

## §2. ADOC.PA BO 2014-09-19

| Variant | Pivot | Touches | Span dates | Spread % | Note |
|---|---|---|---|---|---|
| A_current_v2_0 | **None** | 0 | — | — | no pivot returned |
| B_lookback_26 | **None** | 0 | — | — | no pivot returned |
| C_lookback_52_min_pat_12 | **18.79** | 2 ([20.0, 17.58]) | 2014-02-14 → 2014-06-20 | 12.88% | OK |
| D_lookback_26_min_pat_12_spread_25 | **None** | 0 | — | — | no pivot returned |
| E_lookback_40_min_pat_12 | **18.79** | 2 ([20.0, 17.58]) | 2014-02-14 → 2014-06-20 | 12.88% | OK |

## §2. DBV.PA BO 2014-09-05

| Variant | Pivot | Touches | Span dates | Spread % | Note |
|---|---|---|---|---|---|
| A_current_v2_0 | **None** | 0 | — | — | no pivot returned |
| B_lookback_26 | **None** | 0 | — | — | no pivot returned |
| C_lookback_52_min_pat_12 | **22.1** | 2 ([21.2, 23.0]) | 2014-06-13 → 2014-09-05 | 8.14% | OK |
| D_lookback_26_min_pat_12_spread_25 | **22.1** | 2 ([21.2, 23.0]) | 2014-06-13 → 2014-09-05 | 8.14% | OK |
| E_lookback_40_min_pat_12 | **23.0** | 3 ([23.5, 21.2, 23.0]) | 2014-02-21 → 2014-09-05 | 10.00% | OK |

## §3. Recommandation tuning

Si **Variant B/D/E** trouve un pivot pour les 2 cas → tuning YAML pur résout F1 sans toucher pivot.py.
Si **aucune variante ne trouve pivot** → bug algo, escalation Round 3.3.1 pre-code review #4-bis.
