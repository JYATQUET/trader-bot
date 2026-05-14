# Module 31 — 2024 mini-backtest validation (IDEA-025 follow-up)

**Date** : 2026-05-14.
**Trader** : Claude Trader Agent.
**Status** : Validation **executed** but **0 trades** — finding propagates
beyond FILTER A (which the audit had cleared) into per-ticker
FILTER B/C/D layers.

## Setup

* Universe : `configs/universe_combined.yaml` → 1947 unique tickers.
  Capped to **150 tickers** via `--max-tickers 150` to stay inside the
  1-2h validation budget (fetching ~1900 fresh tickers via yfinance
  would take hours and risk rate-limit bans). Tickers are picked in
  `Universe.all_tickers` priority order, so the 150 are mega-caps
  (SP500 + Nasdaq100 first) plus the leading Russell 2000 mid-caps
  (the `_RUSSELL_2000_FALLBACK_TICKERS` list and similar).
* Period : **2023-01-01 → 2024-12-31** (1 year warm-up + 1 year of
  active signals 2024-01-01..2024-12-31).
* Strategy YAML : ``configs/strategy_shl_us_v1.1.yaml`` (charter-
  locked, no edits).
* Provider : ``YFinanceProvider`` — **148/150 tickers fetched OK**
  (MOGA delisted, one symbol skipped).
* Earnings : permissive far-future stub (demo pattern Phase 3b).
* Indices fetched : ``^GSPC`` + ``^IXIC`` + ``^VIX`` + ``SPY`` + ``EURUSD=X``.

## Result

| Metric | Value |
|---|---|
| Trades executed | **0** |
| Trades cancelled | 0 |
| Trade events emitted | 0 |
| Win rate | N/A |
| Profit factor | null |
| Sharpe | null |
| Max drawdown | 0.0 € |

## Diagnostic — three layers analysed

### 1. FILTER A (macro gate) — partial veto, NOT systematic

Logger trail confirms FILTER A **does pass** for many 2024 weeks
(consistent with the module 30 audit which measured **75 % pass**
across 2024). Recorded failures concentrate in two corrective
windows :

* 2024-04-19 → 2024-05-10 (April-May correction).
* 2024-08-02 → 2024-09-27 (August-September pullback).

Outside these windows the per-week macro gate is open. Cumulative
~13/52 = ~25 % macro veto for 2024 ; the remaining 39 weeks reach
the per-ticker layer.

### 2. FILTER B / C / D (per-ticker layer) — silent veto

On the 39 macro-open weeks, **no ticker (out of 148) passes the
full B ∧ C ∧ D AND** in either window. The logs do not surface
per-ticker veto details by default (they fire at DEBUG level), so
the exact sub-condition is opaque without a dedicated audit.

Candidates worth investigating in a follow-up :

* **FILTER B3** (clean bullish horizontal pivot) — Phase 2 lock
  Q-pivot-tf restricts pivot detection to the **weekly** timeframe
  with strict touch / spread / separation constraints. Many
  fast-moving mid-caps may never form such a pivot during the
  measurement window.
* **FILTER B4** (tight micro base on daily) — anchored on a B3
  pivot ; cannot fire if B3 already failed.
* **FILTER C** (daily breakout candle validation) — narrow gate
  by design.
* **FILTER D2** earnings : neutralised here by the permissive
  far-future stub, so it cannot be the bottleneck in this run.

### 3. Pivot detection — order-dependent warnings

The runner emits ~weekly ``pivot clustering is order-dependent``
warnings tied to IDEA-002 (already tracked). These are not vetoes
in themselves but indicate that the pivot detection layer has
known non-determinism risk on borderline configurations.

## Conclusion

The empirical revelation from module 30 (FILTER A passes ~50 % of
weeks over 10 years, 75 % in 2024) is **confirmed** by this run.
However, the **0 trades** outcome shows the live agent's combined
gate (A ∧ B ∧ C ∧ D, per ticker) is **strictly more restrictive
than A alone**. The strategy is fully charter-locked ; the residual
bottleneck lies in the per-ticker filters.

**Therefore** :

* IDEA-025 cannot yet be marked "resolved → trades flow" purely on
  the audit insight. The audit told us **the macro gate is not the
  bug** ; this validation shows **the per-ticker layer is the
  remaining bottleneck**.
* Two paths forward, per the strategist mandate's success criteria :

  1. **Tag Phase 7 close as-is** (option α-derived) — accept that
     paper trading will be conservative until per-ticker filters
     find a candidate. The macro audit + universe extension are
     delivered ; the strategy's defensive bias is intentional.
  2. **Open Phase 8+ audit** on per-ticker filters B/C/D —
     analogous to module 30 audit but per-ticker. Output would be
     a distribution showing which sub-condition (B1/B2/B3/B4/C/D)
     is the largest single contributor to silent vetoes across the
     1947-ticker universe.

## Artifacts

Co-located under ``out/backtest_validation_2024_universe_combined/`` :

* ``report.html`` — HTML summary (0 trades).
* ``metrics.json`` — global + per-regime metrics (all zero).
* ``records.jsonl`` / ``events.jsonl`` — empty.
* ``equity_curve.csv`` — flat.
* ``regimes.csv`` — SPY regime classification.
* ``metadata.json`` / ``config.yaml`` — run snapshot.
* This ``VALIDATION_NOTE.md``.

## Reproduce

```bash
python scripts/run_backtest_demo.py \
    --start 2023-01-01 --end 2024-12-31 \
    --universe-yaml configs/universe_combined.yaml \
    --max-tickers 150 --warm-up-years 1
```

---

*Module 31 mini-validation 2024 livré le 2026-05-14 par Claude
Trader. Extension `--universe-yaml` + `--max-tickers` du script
`run_backtest_demo.py` (commit ``c2467bd``). Audit window 2024 a
confirmé empiriquement la révélation module 30 (FILTER A 75 % pass),
mais le pipeline complet produit **0 trades** — la cause racine est
downstream FILTER B/C/D per-ticker. IDEA-025 partiellement résolue
(macro gate clarifié) ; bottleneck per-ticker reste ouvert.
Recommandation : tag Phase 7 close possible si Jean-Yves accepte le
caractère défensif du combined gate, sinon Phase 8+ audit per-ticker
filters.*
