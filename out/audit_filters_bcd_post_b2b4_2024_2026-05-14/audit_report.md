# FILTER B / C / D audit — Phase 8 module 32 (DEC-032 follow-up)

**Year audited** : 2024
**Tickers swept** : 148
**A-passing tuples** : 5748
**C-eligible tuples** : 3750 (65.2 %)
**Generated** : 2026-05-14T16:06:14+00:00

## Section 1 — FILTER B distribution

| Sub | Pass | Eval | % | Bucket |
|---|---|---|---|---|
| b1 | 911 | 5748 | 15.8 % | SUSPECT |
| b2 | 363 | 5748 | 6.3 % | SUSPECT |
| b3 | 3750 | 5748 | 65.2 % | PASSING |
| b4 | 188 | 5748 | 3.3 % | CRITICAL |
| B_overall | 0 | 5748 | 0.0 % | CRITICAL |

## Section 2 — FILTER D distribution

| Sub | Pass | Eval | % | Bucket |
|---|---|---|---|---|
| d1 | 5727 | 5748 | 99.6 % | PASSING |
| d2 | 5748 | 5748 | 100.0 % | PASSING |
| d3 | 1811 | 5748 | 31.5 % | NORMAL |
| d4 | 4176 | 5748 | 72.7 % | PASSING |
| d5 | 5053 | 5748 | 87.9 % | PASSING |
| d6 | 5748 | 5748 | 100.0 % | PASSING |
| D_overall | 1163 | 5748 | 20.2 % | NORMAL |

## Section 3 — FILTER C eligibility & distribution

* **C eligibility** (% A-passing tuples where B yielded a bullish pivot) : **65.2 %** (3750 of 5748) — bucket **PASSING**.

| Sub | Pass | Eval (eligible) | % | Bucket |
|---|---|---|---|---|
| c1 | 415 | 3750 | 11.1 % | SUSPECT |
| c2 | 588 | 3750 | 15.7 % | SUSPECT |
| c3 | 458 | 3750 | 12.2 % | SUSPECT |
| c4 | 494 | 3750 | 13.2 % | SUSPECT |
| C_overall | 16 | 3750 | 0.4 % | CRITICAL |

## Suspect ranking (lowest pass-rate first)

| Rank | Sub-condition | Pass % | Bucket |
|---|---|---|---|
| 1 | b4 | 3.3 % | CRITICAL |
| 2 | b2 | 6.3 % | SUSPECT |
| 3 | c1 | 11.1 % | SUSPECT |
| 4 | c3 | 12.2 % | SUSPECT |
| 5 | c4 | 13.2 % | SUSPECT |
| 6 | c2 | 15.7 % | SUSPECT |
| 7 | b1 | 15.8 % | SUSPECT |
| 8 | d3 | 31.5 % | NORMAL |
| 9 | b3 | 65.2 % | PASSING |
| 10 | C_eligibility | 65.2 % | PASSING |
| 11 | d4 | 72.7 % | PASSING |
| 12 | d5 | 87.9 % | PASSING |
| 13 | d1 | 99.6 % | PASSING |
| 14 | d2 | 100.0 % | PASSING |
| 15 | d6 | 100.0 % | PASSING |

## Earnings stub bypass smoke test (BCD-Q7)

```json
{
  "status": "ok",
  "ticker": "AAPL",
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