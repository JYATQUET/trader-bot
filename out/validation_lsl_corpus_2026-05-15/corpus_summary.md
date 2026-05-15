# LSL canonical corpus validation — DEC-041 module 37ter

**Generated** : 2026-05-15T08:50:21+00:00
**Charter version** : v2.0 LSL-faithful (DEC-040)
**Tickers run** : 8
**Detected** : **0 / 8**

## Verdict global : ❌ NOT_DETECTED on full corpus — escalation Strategist+Jean-Yves

## Matrice empirique

| Requested | Actual | Pattern | Formation | Weeks | Signals | Detected | Suspect | Note |
|---|---|---|---|---|---|---|---|---|
| ADOC.PA | ADOC.PA | TA | Miss_Monde p.8 | 100 | 0 | ❌ | b3 (0.0 %) | Original chartiste reference. Parabolic run-up. |
| PIC.BR | JEN.BR | TA | Miss_Monde p.18 | 100 | 0 | ❌ | b1 (0.0 %) | SUBSTITUTE Picanol (delisted yfinance). Jensen-Group BE sele |
| DBV.PA | DBV.PA | TA | Miss_Monde p.10 | 100 | 0 | ❌ | b3 (0.0 %) | Original chartiste reference. French biotech mid-cap. |
| SKX | DLTR | TA | Miss_Monde p.20 | 126 | 0 | ❌ | b1 (0.0 %) | SUBSTITUTE Skechers SKX (yfinance unavailable). Dollar Tree  |
| DLT.PA | FAGR.BR | TA | Miss_Monde p.11 | 126 | 0 | ❌ | b3 (0.0 %) | SUBSTITUTE Delta Plus (delisted yfinance). Fagron BE selecte |
| LOTB.BR | LOTB.BR | TB | Miss_Monde p.31 | 100 | 0 | ❌ | b1 (0.0 %) | Original chartiste reference. Belgian biscuit mid-cap. |
| RES.BR | MTV.MI | TB | Miss_Monde p.29 | 100 | 0 | ❌ | b3 (0.0 %) | SUBSTITUTE Resilux RES.BR (delisted yfinance). Mediaset MTV. |
| ATO.DE | HYQ.DE | TB | Miss_Monde p.9 | 178 | 0 | ❌ | b3 (0.0 %) | SUBSTITUTE Atoss ATO.DE (delisted yfinance). Hypoport HYQ.DE |

## Substitutions documentees

| Original | Substitute | Reason |
|---|---|---|
| PIC.BR | JEN.BR | SUBSTITUTE Picanol (delisted yfinance). Jensen-Group BE selected as Belgian mid-cap TA proxy. |
| SKX | DLTR | SUBSTITUTE Skechers SKX (yfinance unavailable). Dollar Tree DLTR US selected as US retail TA proxy. |
| DLT.PA | FAGR.BR | SUBSTITUTE Delta Plus (delisted yfinance). Fagron BE selected as Belgian mid-cap TA proxy. |
| RES.BR | MTV.MI | SUBSTITUTE Resilux RES.BR (delisted yfinance). Mediaset MTV.MI selected as IT mid-cap TB proxy. |
| ATO.DE | HYQ.DE | SUBSTITUTE Atoss ATO.DE (delisted yfinance). Hypoport HYQ.DE selected as German tech TB proxy. |

## Hypotheses post-DEC-040 discrimination

* **(a) micro_base_lookback_days too short** : if multiple tickers fail with `b6` or `c4` (regle 1/1) suspect, sweep [5, 15, 25, 40] recommended.
* **(b) ADOCIA parabolic edge case** : if other tickers (non-parabolic) DETECTED, ADOCIA is the outlier and v2.0 architecture is empirically validated.
* **(c) Weekly candle eval semantics** : if multiple tickers fail with `c2`/`c3` suspect (volume / candle), weekly granularity may miss daily pic-volume + green-candle of the actual breakout day.