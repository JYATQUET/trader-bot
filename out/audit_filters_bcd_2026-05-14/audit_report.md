# FILTER B / C / D audit — Phase 8 module 32 (DEC-032 follow-up)

**Year audited** : 2024
**Tickers swept** : 148
**A-passing tuples** : 5748
**C-eligible tuples** : 1042 (18.1 %)
**Generated** : 2026-05-14T12:41:36+00:00

## Section 1 — FILTER B distribution

| Sub | Pass | Eval | % | Bucket |
|---|---|---|---|---|
| b1 | 911 | 5748 | 15.8 % | SUSPECT |
| b2 | 385 | 5748 | 6.7 % | SUSPECT |
| b3 | 1042 | 5748 | 18.1 % | SUSPECT |
| b4 | 63 | 5748 | 1.1 % | CRITICAL |
| B_overall | 0 | 5748 | 0.0 % | CRITICAL |

## Section 2 — FILTER D distribution

| Sub | Pass | Eval | % | Bucket |
|---|---|---|---|---|
| d1 | 5727 | 5748 | 99.6 % | PASSING |
| d2 | 5748 | 5748 | 100.0 % | PASSING |
| d3 | 382 | 5748 | 6.6 % | SUSPECT |
| d4 | 4176 | 5748 | 72.7 % | PASSING |
| d5 | 5053 | 5748 | 87.9 % | PASSING |
| d6 | 5748 | 5748 | 100.0 % | PASSING |
| D_overall | 230 | 5748 | 4.0 % | CRITICAL |

## Section 3 — FILTER C eligibility & distribution

* **C eligibility** (% A-passing tuples where B yielded a bullish pivot) : **18.1 %** (1042 of 5748) — bucket **SUSPECT**.

| Sub | Pass | Eval (eligible) | % | Bucket |
|---|---|---|---|---|
| c1 | 180 | 1042 | 17.3 % | SUSPECT |
| c2 | 176 | 1042 | 16.9 % | SUSPECT |
| c3 | 144 | 1042 | 13.8 % | SUSPECT |
| c4 | 82 | 1042 | 7.9 % | SUSPECT |
| C_overall | 4 | 1042 | 0.4 % | CRITICAL |

## Suspect ranking (lowest pass-rate first)

| Rank | Sub-condition | Pass % | Bucket |
|---|---|---|---|
| 1 | b4 | 1.1 % | CRITICAL |
| 2 | d3 | 6.6 % | SUSPECT |
| 3 | b2 | 6.7 % | SUSPECT |
| 4 | c4 | 7.9 % | SUSPECT |
| 5 | c3 | 13.8 % | SUSPECT |
| 6 | b1 | 15.8 % | SUSPECT |
| 7 | c2 | 16.9 % | SUSPECT |
| 8 | c1 | 17.3 % | SUSPECT |
| 9 | b3 | 18.1 % | SUSPECT |
| 10 | C_eligibility | 18.1 % | SUSPECT |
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