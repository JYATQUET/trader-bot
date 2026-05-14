# UE10 — Phase 7 backtest validation IDEA-025 (BLOCKED ESCALATION)

**Date** : 2026-05-14 (post Phase 7 module 29 universe extension).
**Trader** : Claude Trader Agent.
**Status** : UE10 smoke test **BLOCKED**. Module 29 universe
extension code delivery **READY**.

## Setup

* Universe (override `--tickers`) : 30 hand-picked Russell 2000
  mid-cap growth tickers from
  ``_RUSSELL_2000_FALLBACK_TICKERS`` (ANET, DKNG, RH, OLLI, SMAR,
  AXON, FIVE, FN, CRDO, BE, STRL, ELF, IDXX, CROX, DASH, ZS, PANW,
  DDOG, MDB, OKTA, NET, ESTC, TEAM, WDAY, DOCU, HUBS, VEEV, TYL,
  NOW, INTU).
* Period : **2020-01-01 → 2024-12-31** (5 years, includes COVID
  recovery + 2021 bull market + 2022 bear + 2023 recovery + 2024).
* Warm-up : 1 year (signals from 2021-01-01).
* Strategy YAML : ``configs/strategy_shl_us_v1.1.yaml`` (default
  charter-locked).
* Fetcher : ``YFinanceProvider`` (29/30 tickers fetched OK).
* Earnings : permissive stub (date(2099, 1, 1)) — demo
  pattern Phase 3b.

## Result

| Metric | Value |
|---|---|
| Trades executed | **0** |
| Trades cancelled | 0 |
| Win rate | N/A |
| Profit factor | null |
| Sharpe | null |
| Max drawdown | 0.00 € |
| Regimes covered | BULL / BEAR / CHOPPY (all 0 trades) |

## Diagnostic — FILTER A1 systematic failure

Logger trail across the entire 5-year window shows the same
sub-filter pattern recurring weekly :

```
FILTER A failed: SHL-US-v1.1 (sub={'a1': False, 'a2': True,
'a3': True, 'a4': True}, on=YYYY-MM-DD)
```

**FILTER A1** (typically the macro index uptrend / market-regime
filter) is **systematically False** week after week, in every
market regime (BULL 2021, BEAR 2022, recovery 2023, 2024) and
across all 30 mid-cap growth tickers. A2 / A3 / A4 pass.

This means the strategy's macro pre-filter is the bottleneck —
**universe extension alone (Phase 7 module 29 scope) cannot
resolve IDEA-025**. The filter gate is upstream of the universe
selection. Even an infinite-size universe would yield 0 trades
because FILTER A vetoes every week.

## Conclusion

* **Module 29 universe extension : DELIVERED ✅**.
  * iShares IWM live download 2026-05-14 : 1917 Russell 2000
    tickers (within sanity bounds 1500-2200).
  * Multi-source merge via ``configs/universe_combined.yaml`` :
    1947 unique tickers (sp500/nasdaq100 seed + russell2000).
  * 25 tests UE1-UE9 + 4 parser defensive + extras ; coverage
    95.4 % ; pattern « pure compute + I/O = 100 % » 18ème
    confirmation attendue.
* **UE10 IDEA-025 smoke test : BLOCKED**.
  * 0 trades over 2020-2024 on 30 Russell mid-cap growth tickers.
  * Root cause : FILTER A1 systematically vetoes (not a universe
    issue).
  * **ESCALATION Strategist required** per brief §10 fallback
    path : "Si filtres trop stricts même sur Russell 2000 →
    ESCALATION Strategist (réouverture brief OU IBD 50 prio
    Phase 7+)".

## Recommandation

Trader recommends ESCALATION Strategist for follow-up
investigation. Three independent paths to consider :

1. **Phase 8+ filter audit** — instrument FILTER A1 logger trail
   over the 30-ticker × 5-year window to identify the exact
   sub-condition (uptrend slope threshold ? lookback window ?
   index benchmark choice ?) blocking every week.
2. **IBD 50 priority promotion** — curate a high-growth, high-RS
   universe manually and validate IDEA-025 there before
   re-broadening.
3. **Strategy YAML lock v1.1.X loosen-then-validate** — propose
   a controlled filter relaxation (e.g. FILTER A1 lookback
   3M → 6M, or threshold 0.0 → -0.02) and re-run UE10 ; only
   accept the relaxation if IDEA-025 resolves and the backtest
   metrics stay reasonable.

Per CLAUDE.md interdits stricts (no modif strategy YAML), **option 3
requires explicit Jean-Yves approval**. Option 1 is non-intrusive
investigation. Option 2 is data curation.

## Artifacts

Co-located files :

* ``report.html`` — HTML report (trades 0).
* ``metrics.json`` — global + per-regime metrics.
* ``records.jsonl`` — empty.
* ``events.jsonl`` — empty.
* ``equity_curve.csv`` — flat (no trades).
* ``regimes.csv`` — market regime classification.
* ``metadata.json`` — run metadata.
* ``config.yaml`` — strategy + portfolio config snapshot.

---

*UE10 backtest validation note rédigée par Claude Trader le
2026-05-14. Module 29 universe extension code delivery READY ✅ ;
UE10 IDEA-025 smoke test BLOCKED → ESCALATION Strategist.
DEC-030 acceptance gated sur résolution stratégique.*
