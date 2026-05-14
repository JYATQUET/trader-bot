# FILTER B / C / D audit — Phase 8 module 32 (DEC-032 follow-up)

**Year audited** : 2024
**Tickers swept** : 118
**A-passing tuples** : 4578
**C-eligible tuples** : 785 (17.1 %)
**Generated** : 2026-05-14T13:05:52+00:00

## Section 1 — FILTER B distribution

| Sub | Pass | Eval | % | Bucket |
|---|---|---|---|---|
| b1 | 716 | 4578 | 15.6 % | SUSPECT |
| b2 | 240 | 4578 | 5.2 % | SUSPECT |
| b3 | 785 | 4578 | 17.1 % | SUSPECT |
| b4 | 30 | 4578 | 0.7 % | CRITICAL |
| B_overall | 0 | 4578 | 0.0 % | CRITICAL |

## Section 2 — FILTER D distribution

| Sub | Pass | Eval | % | Bucket |
|---|---|---|---|---|
| d1 | 4557 | 4578 | 99.5 % | PASSING |
| d2 | 4578 | 4578 | 100.0 % | PASSING |
| d3 | 293 | 4578 | 6.4 % | SUSPECT |
| d4 | 3006 | 4578 | 65.7 % | PASSING |
| d5 | 3883 | 4578 | 84.8 % | PASSING |
| d6 | 4578 | 4578 | 100.0 % | PASSING |
| D_overall | 141 | 4578 | 3.1 % | CRITICAL |

## Section 3 — FILTER C eligibility & distribution

* **C eligibility** (% A-passing tuples where B yielded a bullish pivot) : **17.1 %** (785 of 4578) — bucket **SUSPECT**.

| Sub | Pass | Eval (eligible) | % | Bucket |
|---|---|---|---|---|
| c1 | 131 | 785 | 16.7 % | SUSPECT |
| c2 | 131 | 785 | 16.7 % | SUSPECT |
| c3 | 101 | 785 | 12.9 % | SUSPECT |
| c4 | 66 | 785 | 8.4 % | SUSPECT |
| C_overall | 4 | 785 | 0.5 % | CRITICAL |

## Suspect ranking (lowest pass-rate first)

| Rank | Sub-condition | Pass % | Bucket |
|---|---|---|---|
| 1 | b4 | 0.7 % | CRITICAL |
| 2 | b2 | 5.2 % | SUSPECT |
| 3 | d3 | 6.4 % | SUSPECT |
| 4 | c4 | 8.4 % | SUSPECT |
| 5 | c3 | 12.9 % | SUSPECT |
| 6 | b1 | 15.6 % | SUSPECT |
| 7 | c1 | 16.7 % | SUSPECT |
| 8 | c2 | 16.7 % | SUSPECT |
| 9 | b3 | 17.1 % | SUSPECT |
| 10 | C_eligibility | 17.1 % | SUSPECT |
| 11 | d4 | 65.7 % | PASSING |
| 12 | d5 | 84.8 % | PASSING |
| 13 | d1 | 99.5 % | PASSING |
| 14 | d2 | 100.0 % | PASSING |
| 15 | d6 | 100.0 % | PASSING |

## Earnings stub bypass smoke test (BCD-Q7)

```json
{
  "status": "ok",
  "ticker": "BE",
  "friday": "2024-01-05",
  "d2": true,
  "d2_details": {
    "next_earnings": "2099-01-01",
    "days_until": 27390
  },
  "stub_date": "2099-01-01",
  "interpretation": "d2 True \u2192 stub bypass works \u2192 hypothesis C ruled out. d2 False \u2192 stub does NOT bypass \u2192 hypothesis C confirmed."
}
```

**Interpretation key** : `d2 == True` → the stub date(2099) bypass works → hypothesis **C ruled out**. `d2 == False` → the stub does NOT bypass FILTER D2 → hypothesis **C confirmed**.

## How to read this report

* Each sub-condition pass-rate is computed on the **A-passing tuples only** (FILTER A veto is filtered out upstream so this audit isolates the per-ticker layer).
* FILTER C uses **a different denominator** — only the tuples where B yielded a bullish pivot (R3-D1). The eligibility row shows how many tuples reach that gate.
* Bucket thresholds (BCD-Q6) : `< 5 %` **CRITICAL** · `5-20 %` **SUSPECT** · `20-50 %` **NORMAL** · `> 50 %` **PASSING**.
* The suspect ranking sorts every sub-condition ascending by pass-rate. A single sub at `CRITICAL` while all others are `NORMAL`/`PASSING` points at hypothesis B or D (concentrated bug). An eparpillé distribution with no single `CRITICAL` but a 0 % AND-pass points at hypothesis A (collective defense by design).