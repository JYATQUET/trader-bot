# FILTER A audit — Phase 7 module 30 (DEC-030 escalation)

**Period** : 2015-01-01 → 2024-12-31
**Weekly bars evaluated** : 522
**Generated** : 2026-05-14T11:23:23+00:00

## Global distribution

| Sub-condition | Pass % | Notes |
|---|---|---|
| A1 overall (^GSPC ∧ ^IXIC > SMA20w · 4 weeks) | **56.5%** | systematic veto when False |
| A1 ^GSPC alone | 63.6% | only S&P 500 above SMA20w · 4 weeks |
| A1 ^IXIC alone | 61.5% | only Nasdaq Composite above SMA20w · 4 weeks |
| A2 (SMA20w slope positive both indices) | 71.6% | |
| A3 (no bearish pivot break, last 8 weeks) | 100.0% | |
| A4 (VIX < 25) | 86.4% | |
| **FILTER A overall (all sub-conds AND)** | **49.6%** | the gate that the live agent observes |

## Per-year distribution

| Year | Weeks | A1 overall % | A1 GSPC % | A1 IXIC % | FILTER A % | Mean VIX |
|---|---|---|---|---|---|---|
| 2015 | 52 | 30.8% | 30.8% | 55.8% | 30.8% | 16.50 |
| 2016 | 53 | 52.8% | 56.6% | 58.5% | 37.7% | 15.82 |
| 2017 | 52 | 100.0% | 100.0% | 100.0% | 100.0% | 11.01 |
| 2018 | 52 | 48.1% | 50.0% | 50.0% | 38.5% | 16.43 |
| 2019 | 52 | 59.6% | 69.2% | 59.6% | 53.8% | 14.97 |
| 2020 | 52 | 61.5% | 61.5% | 75.0% | 34.6% | 28.68 |
| 2021 | 53 | 71.7% | 92.5% | 71.7% | 66.0% | 19.39 |
| 2022 | 52 | 3.8% | 11.5% | 3.8% | 0.0% | 25.34 |
| 2023 | 52 | 61.5% | 63.5% | 65.4% | 59.6% | 16.67 |
| 2024 | 52 | 75.0% | 100.0% | 75.0% | 75.0% | 15.31 |

## How to read this report

* **A1 overall** is the AND of ``a1_gspc`` and ``a1_ixic`` — both indices must close above their 20-week SMA for 4 consecutive weeks. A low overall % despite either single-index column being high indicates the *combined* condition is the bottleneck (one index pulls the other down).
* **FILTER A %** is the live gate the agent observes (``A1 ∧ A2 ∧ A3 ∧ A4``). When this is 0%, **no signals are ever evaluated** by FILTER B/C/D — which is the root cause behind the UE10 BLOCKED outcome (DEC-030).
* The report is **data only** (PH7-D8) — no charter recommendation. Jean-Yves arbitrates based on these numbers.