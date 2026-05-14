"""Non-intrusive audit of FILTERS B / C / D — Phase 8 module 32.

Per DEC-032 + IDEA-032 — module 31 mini-validation 2024 produced
**0 trades over 5772 (ticker, week) opportunities** (148 SP500 x
~39 FILTER-A-passing weeks). The macro gate is cleared (module 30
audit), so the residual veto lives in the per-ticker filters B / C
/ D. This audit discriminates between four hypotheses :

* **A** — collective ultra-defensiveness by design (each sub-condition
  passes 20-70 %, but their AND never converges).
* **B** — subtle downstream bug (one sub-condition <5 % pass).
* **C** — earnings stub fails to bypass D2 (D2 <5 % despite the
  ``date(2099, 1, 1)`` lookup).
* **D** — pivot detection IDEA-002 issue (B3 <5 % → C eligibility
  cascades to ~0 %).

Implementation strategy :

1. **Cache-only OHLCV** (PH8-D2) : read the parquet files written by
   module 31 directly via :func:`pandas.read_parquet`, bypassing the
   :class:`YFinanceProvider` entirely. **Zero network call**.

2. **A-passing weeks restriction** (BCD-Q4) : reuse the module 30
   FILTER A logic — only Friday ref_dates where ``FilterAResult.passed``
   become audit tuples.

3. **B + D independent, C gated on B's pivot** (R3-D1) :

   * ``evaluate_filter_b`` is invoked with the bullish pivot
     detector mirrored from :func:`trader_bot.backtest.runner._make_
     pivot_detector` — produces a :class:`Pivot` when B3 succeeds.
   * ``evaluate_filter_d`` is independent ; we compute
     ``entry_pct_above_close`` / ``stop_pct_below_close`` via
     :func:`compute_trade_levels` when a pivot is available, else
     leave them ``None`` (D3 fails closed in that branch).
   * ``evaluate_filter_c`` requires a :class:`Pivot` (REQUIRED, not
     Optional) ; we run it **only when B produced one**. The audit
     report distinguishes C *eligibility* (% tuples where B yielded
     a pivot) from C *pass rate among the eligible*.

4. **Earnings stub smoke test** (BCD-Q7) : a dedicated section
   verifies that ``earnings_lookup = lambda _: date(2099, 1, 1)``
   actually flips ``FilterDResult.sub_results["d2"]`` to ``True`` on
   a known-cached ticker. If it doesn't, hypothesis **C** is
   confirmed irrespective of the rest of the distribution.

5. **Three deterministic artefacts** :

   * ``audit_report.md``  — Markdown with three sections (B / D / C
     eligibility & distribution) + suspect ranking + earnings smoke.
   * ``audit_metrics.json`` — structured metrics for follow-up
     tooling.
   * ``audit_chart.html`` — Plotly bar chart : pass-rate per
     sub-condition.

Output is **data-only** (PH7-D8 héritage) — the script never
proposes charter changes. Jean-Yves arbitrates.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

# Allow running as a script without installing the package.
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402

from trader_bot.data.calendars import MacroFreshnessReport  # noqa: E402
from trader_bot.data.universe import (  # noqa: E402
    load_universe_multi,
    load_universe_yaml,
)
from trader_bot.strategy.config import (  # noqa: E402
    StrategyConfig,
    load_strategy_config,
)
from trader_bot.strategy.filters import (  # noqa: E402
    evaluate_filter_a,
    evaluate_filter_b,
    evaluate_filter_c,
    evaluate_filter_d,
)
from trader_bot.strategy.levels import compute_trade_levels  # noqa: E402
from trader_bot.strategy.pivot import (  # noqa: E402
    Pivot,
    detect_pivot_horizontal,
)
from trader_bot.utils.logging import configure_logging, logger  # noqa: E402

# ---------------------------------------------------------------------------
# Constants (non-pivot only) — pivot params are now sourced from
# ``StrategyConfig`` (DEC-037 / module 34 v1.1).
# ---------------------------------------------------------------------------
_INDEX_GSPC = "^GSPC"
_INDEX_IXIC = "^IXIC"
_INDEX_VIX = "^VIX"

#: Earnings lookup stub matching the demo runner — far-future date
#: means FILTER D2 should treat every ticker as "no imminent earnings"
#: → ``d2 == True``. BCD-Q7 verifies this empirically.
_STUB_EARNINGS_DATE = date(2099, 1, 1)


# ---------------------------------------------------------------------------
# Helpers shared with module 30 (intentionally redefined to keep this
# script self-contained — minimal duplication, easy to read).
# ---------------------------------------------------------------------------
def _synthetic_fresh_macro_report() -> MacroFreshnessReport:
    return MacroFreshnessReport(
        status="FRESH",
        days_until_empty=365,
        latest_event=date(2099, 12, 31),
        expires_at_imminent=False,
        expires_at=date(2099, 12, 31),
        message="audit-time placeholder",
    )


def _bearish_pivot_detector(
    strategy: StrategyConfig,
) -> Callable[[pd.DataFrame], Pivot | None]:
    """Mirror runner._make_pivot_detector('bearish').

    Per DEC-037 module 34 v1.1, pivot params are sourced from
    ``StrategyConfig.filter_a_macro.a3_no_major_pivot_break_down
    .pivot_definition`` — eliminates historical divergence with
    runner/signal_eval hardcoded constants.
    """
    params = strategy.filter_a_macro.a3_no_major_pivot_break_down.pivot_definition

    def _detector(weekly: pd.DataFrame) -> Pivot | None:
        try:
            return detect_pivot_horizontal(
                weekly,
                lookback_weeks=params.lookback_weeks,
                min_touches=params.min_touches,
                max_spread_pct=params.max_spread_pct,
                min_separation_weeks=params.min_separation_weeks,
                side="bearish",  # type: ignore[arg-type]
            )
        except Exception as err:
            logger.warning("bearish pivot detector raised: {}", err)
            return None

    return _detector


def _bullish_pivot_detector(
    strategy: StrategyConfig,
) -> Callable[[pd.DataFrame], Pivot | None]:
    """Mirror runner._make_pivot_detector('bullish').

    Per DEC-037 module 34 v1.1, pivot params are sourced from
    ``StrategyConfig.filter_b_pattern.b3_clean_pivot.params``.
    """
    params = strategy.filter_b_pattern.b3_clean_pivot.params

    def _detector(weekly: pd.DataFrame) -> Pivot | None:
        try:
            return detect_pivot_horizontal(
                weekly,
                lookback_weeks=params.lookback_weeks,
                min_touches=params.min_touches,
                max_spread_pct=params.max_spread_pct,
                min_separation_weeks=params.min_separation_weeks,
                side="bullish",  # type: ignore[arg-type]
            )
        except Exception as err:
            logger.warning("bullish pivot detector raised: {}", err)
            return None

    return _detector


def _to_weekly(daily: pd.DataFrame) -> pd.DataFrame:
    if daily.empty:
        return daily
    agg = {
        "open": "first", "high": "max", "low": "min",
        "close": "last", "volume": "sum",
    }
    available = {k: v for k, v in agg.items() if k in daily.columns}
    return daily.resample("W-FRI").agg(available).dropna(how="all")


def _read_parquet_cache(
    ticker: str, cache_dir: Path,
) -> pd.DataFrame | None:
    """Load ``cache/ohlcv/daily/<TICKER>.parquet`` directly.

    Returns ``None`` if the file is missing — strict PH8-D2 no-fetch
    semantics. Lowercase column names are coerced to match the rest
    of the pipeline.
    """
    parquet = cache_dir / "daily" / f"{ticker}.parquet"
    if not parquet.exists():
        return None
    df = pd.read_parquet(parquet)
    df.columns = [str(c).lower() for c in df.columns]
    return df


def _fridays_in_year(year: int) -> list[pd.Timestamp]:
    start = pd.Timestamp(year=year, month=1, day=1)
    end = pd.Timestamp(year=year, month=12, day=31)
    return list(pd.date_range(start=start, end=end, freq="W-FRI"))


# ---------------------------------------------------------------------------
# Audit row.
# ---------------------------------------------------------------------------
@dataclass(slots=True)
class TupleAuditRow:
    """One (ticker, week) slice of the audit (B + D + C-if-eligible)."""

    ticker: str
    ref_date: date
    # FILTER B sub-conditions (4 + 9 sub-sub via details, but we
    # materialise only the top-level four for the table).
    b1: bool = False
    b2: bool = False
    b3: bool = False
    b4: bool = False
    b_passed: bool = False
    b_pivot_present: bool = False
    # FILTER D sub-conditions (6).
    d1: bool = False
    d2: bool = False
    d3: bool = False
    d4: bool = False
    d5: bool = False
    d6: bool = False
    d_passed: bool = False
    # FILTER C — only meaningful when B produced a pivot.
    c_evaluable: bool = False
    c1: bool = False
    c2: bool = False
    c3: bool = False
    c4: bool = False
    c_passed: bool = False
    # Errors (short-circuit reason if applicable).
    error: str | None = None


# ---------------------------------------------------------------------------
# Core sweep.
# ---------------------------------------------------------------------------
def _identify_a_passing_weeks(
    *,
    cache_dir: Path,
    year: int,
    config: StrategyConfig,
) -> list[pd.Timestamp]:
    """Return the Friday ref_dates where FILTER A passes in ``year``."""
    gspc_daily = _read_parquet_cache(_INDEX_GSPC, cache_dir)
    ixic_daily = _read_parquet_cache(_INDEX_IXIC, cache_dir)
    vix_daily = _read_parquet_cache(_INDEX_VIX, cache_dir)
    if gspc_daily is None or ixic_daily is None or vix_daily is None:
        msg = (
            "Missing index parquet(s) — expected ^GSPC + ^IXIC + ^VIX "
            f"under {cache_dir / 'daily'}"
        )
        raise FileNotFoundError(msg)
    sp500_weekly = _to_weekly(gspc_daily)
    nasdaq_weekly = _to_weekly(ixic_daily)
    macro_report = _synthetic_fresh_macro_report()
    a3_detector = _bearish_pivot_detector(config)
    passing: list[pd.Timestamp] = []
    for friday in _fridays_in_year(year):
        if friday not in sp500_weekly.index or friday not in nasdaq_weekly.index:
            continue
        try:
            result = evaluate_filter_a(
                sp500_weekly=sp500_weekly,
                nasdaq_weekly=nasdaq_weekly,
                vix_daily=vix_daily,
                macro_report=macro_report,
                config=config,
                ref_date=friday,
                a3_pivot_detector=a3_detector,
            )
        except Exception as err:
            logger.warning("filter A raised on {}: {}", friday.date(), err)
            continue
        if result.passed:
            passing.append(friday)
    logger.info(
        "A-passing Fridays in {}: {} weeks", year, len(passing),
    )
    return passing


def _evaluate_bcd_per_tuple(
    *,
    ticker: str,
    friday: pd.Timestamp,
    daily: pd.DataFrame,
    weekly: pd.DataFrame,
    config: StrategyConfig,
    macro_report: MacroFreshnessReport,
    earnings_lookup: Callable[[str], date | None],
    bullish_detector: Callable[[pd.DataFrame], Pivot | None],
) -> TupleAuditRow:
    """Evaluate B + D independently and C if B yielded a pivot."""
    row = TupleAuditRow(ticker=ticker, ref_date=friday.date())
    # FILTER B.
    try:
        b_result = evaluate_filter_b(
            weekly=weekly, daily=daily,
            config=config, ref_date=friday,
            pivot_detector=bullish_detector,
        )
    except Exception as exc:
        row.error = f"B raised: {exc}"
        return row
    row.b1 = bool(b_result.sub_results.get("b1", False))
    row.b2 = bool(b_result.sub_results.get("b2", False))
    row.b3 = bool(b_result.sub_results.get("b3", False))
    row.b4 = bool(b_result.sub_results.get("b4", False))
    row.b_passed = bool(b_result.passed)
    # Pivot for C (if B's pivot_detector produced one).
    pivot = bullish_detector(weekly)
    row.b_pivot_present = pivot is not None

    # FILTER D — independent of B (uses earnings_lookup stub).
    if pivot is not None:
        try:
            levels = compute_trade_levels(
                daily=daily, pivot=pivot,
                config=config, breakout_date=friday,
            )
            if levels.close > 0:
                entry_pct = (levels.entry_ref - levels.close) / levels.close
                stop_pct = (levels.close - levels.stop_loss) / levels.close
            else:
                entry_pct = stop_pct = None
        except Exception as exc:
            logger.debug(
                "compute_trade_levels raised for {} on {}: {}",
                ticker, friday.date(), exc,
            )
            entry_pct = stop_pct = None
    else:
        entry_pct = stop_pct = None
    try:
        d_result = evaluate_filter_d(
            daily=daily, weekly=weekly,
            ticker=ticker, config=config,
            breakout_date=friday,
            macro_calendar=None,
            macro_report=macro_report,
            earnings_lookup=earnings_lookup,
            entry_pct_above_close=entry_pct,
            stop_pct_below_close=stop_pct,
        )
    except Exception as exc:
        row.error = f"D raised: {exc}"
        return row
    row.d1 = bool(d_result.sub_results.get("d1", False))
    row.d2 = bool(d_result.sub_results.get("d2", False))
    row.d3 = bool(d_result.sub_results.get("d3", False))
    row.d4 = bool(d_result.sub_results.get("d4", False))
    row.d5 = bool(d_result.sub_results.get("d5", False))
    row.d6 = bool(d_result.sub_results.get("d6", False))
    row.d_passed = bool(d_result.passed)

    # FILTER C — gated on B's pivot (R3-D1).
    if pivot is None:
        row.c_evaluable = False
        return row
    row.c_evaluable = True
    try:
        c_result = evaluate_filter_c(
            daily=daily, pivot=pivot,
            config=config, breakout_date=friday,
        )
    except Exception as exc:
        row.error = f"C raised: {exc}"
        return row
    row.c1 = bool(c_result.sub_results.get("c1", False))
    row.c2 = bool(c_result.sub_results.get("c2", False))
    row.c3 = bool(c_result.sub_results.get("c3", False))
    row.c4 = bool(c_result.sub_results.get("c4", False))
    row.c_passed = bool(c_result.passed)
    return row


# ---------------------------------------------------------------------------
# Earnings stub smoke test (BCD-Q7).
# ---------------------------------------------------------------------------
def _earnings_stub_smoke_test(
    *,
    ticker: str,
    cache_dir: Path,
    config: StrategyConfig,
    a_passing_weeks: list[pd.Timestamp],
) -> dict[str, Any]:
    """Verify ``date(2099, 1, 1)`` earnings lookup flips D2 to True.

    Picks the first A-passing Friday where the ticker has enough
    daily history. Calls ``evaluate_filter_d`` with the stub lookup
    and reports ``d2`` plus the diagnostic ``details["d2"]``.

    A False ``d2`` despite the far-future stub *confirms hypothesis
    C* (the stub never bypasses D2 — possibly the lookup contract
    has changed or D2 ignores the lookup).
    """
    daily = _read_parquet_cache(ticker, cache_dir)
    if daily is None:
        return {
            "status": "skipped", "reason": f"ticker {ticker} not cached",
        }
    weekly = _to_weekly(daily)
    macro_report = _synthetic_fresh_macro_report()
    stub = (lambda _ticker: _STUB_EARNINGS_DATE)  # noqa: E731

    for friday in a_passing_weeks:
        if friday not in weekly.index:
            continue
        daily_slice = daily.loc[daily.index <= friday]
        if len(daily_slice) < 21:
            continue
        try:
            d_result = evaluate_filter_d(
                daily=daily_slice, weekly=weekly,
                ticker=ticker, config=config,
                breakout_date=friday,
                macro_calendar=None,
                macro_report=macro_report,
                earnings_lookup=stub,
                entry_pct_above_close=0.01,  # benign values for D3.
                stop_pct_below_close=0.02,
            )
        except Exception as exc:
            return {
                "status": "error", "ticker": ticker,
                "friday": friday.date().isoformat(),
                "error": str(exc),
            }
        return {
            "status": "ok",
            "ticker": ticker,
            "friday": friday.date().isoformat(),
            "d2": bool(d_result.sub_results.get("d2", False)),
            "d2_details": d_result.details.get("d2", {}),
            "stub_date": _STUB_EARNINGS_DATE.isoformat(),
            "interpretation": (
                "d2 True → stub bypass works → hypothesis C ruled out. "
                "d2 False → stub does NOT bypass → hypothesis C confirmed."
            ),
        }
    return {
        "status": "no_eligible_friday",
        "ticker": ticker,
        "n_a_passing_weeks": len(a_passing_weeks),
    }


# ---------------------------------------------------------------------------
# Aggregation.
# ---------------------------------------------------------------------------
@dataclass(slots=True)
class DistributionBuckets:
    """Pass-rate bucket label per BCD-Q6 thresholds."""

    sub: str
    pass_count: int
    eval_count: int
    pct: float
    bucket: str  # "CRITICAL" | "SUSPECT" | "NORMAL" | "PASSING"

    def to_dict(self) -> dict[str, Any]:
        return {
            "sub": self.sub,
            "pass_count": self.pass_count,
            "eval_count": self.eval_count,
            "pct": self.pct,
            "bucket": self.bucket,
        }


def _bucket(pct: float) -> str:
    if pct < 5.0:
        return "CRITICAL"
    if pct < 20.0:
        return "SUSPECT"
    if pct < 50.0:
        return "NORMAL"
    return "PASSING"


def _aggregate(rows: list[TupleAuditRow]) -> dict[str, Any]:
    """Build distribution buckets per sub-condition.

    Returns a dict with ``b``, ``d``, ``c`` sections plus ``overall``
    counts and a ``suspect_ranking`` list (most restrictive sub first).
    """
    n = len(rows)
    n_eligible_c = sum(1 for r in rows if r.c_evaluable)

    def _build(
        label: str, getter: Callable[[TupleAuditRow], bool],
        eval_count: int,
        denominator_filter: Callable[[TupleAuditRow], bool] | None = None,
    ) -> DistributionBuckets:
        if denominator_filter is not None:
            relevant = [r for r in rows if denominator_filter(r)]
        else:
            relevant = rows
        pass_count = sum(1 for r in relevant if getter(r))
        denom = max(len(relevant), 1)
        pct = round(100.0 * pass_count / denom, 1)
        return DistributionBuckets(
            sub=label, pass_count=pass_count, eval_count=eval_count,
            pct=pct, bucket=_bucket(pct),
        )

    b_buckets = [
        _build("b1", lambda r: r.b1, n),
        _build("b2", lambda r: r.b2, n),
        _build("b3", lambda r: r.b3, n),
        _build("b4", lambda r: r.b4, n),
        _build("B_overall", lambda r: r.b_passed, n),
    ]
    d_buckets = [
        _build(f"d{i}", lambda r, i=i: getattr(r, f"d{i}"), n)
        for i in range(1, 7)
    ]
    d_buckets.append(_build("D_overall", lambda r: r.d_passed, n))
    c_buckets = [
        _build("c1", lambda r: r.c1, n_eligible_c,
               denominator_filter=lambda r: r.c_evaluable),
        _build("c2", lambda r: r.c2, n_eligible_c,
               denominator_filter=lambda r: r.c_evaluable),
        _build("c3", lambda r: r.c3, n_eligible_c,
               denominator_filter=lambda r: r.c_evaluable),
        _build("c4", lambda r: r.c4, n_eligible_c,
               denominator_filter=lambda r: r.c_evaluable),
        _build("C_overall", lambda r: r.c_passed, n_eligible_c,
               denominator_filter=lambda r: r.c_evaluable),
    ]
    c_eligibility = DistributionBuckets(
        sub="C_eligibility",
        pass_count=n_eligible_c,
        eval_count=n,
        pct=round(100.0 * n_eligible_c / max(n, 1), 1),
        bucket=_bucket(round(100.0 * n_eligible_c / max(n, 1), 1)),
    )

    # Suspect ranking — all sub-conditions sorted ascending by pct.
    all_subs: list[DistributionBuckets] = (
        b_buckets[:-1]  # exclude overall in ranking.
        + d_buckets[:-1]
        + [c_eligibility]
        + c_buckets[:-1]
    )
    ranking = sorted(all_subs, key=lambda b: b.pct)

    return {
        "overall": {
            "n_tuples": n,
            "n_c_eligible": n_eligible_c,
            "c_eligibility_pct": c_eligibility.pct,
        },
        "filter_b": [b.to_dict() for b in b_buckets],
        "filter_d": [b.to_dict() for b in d_buckets],
        "filter_c": [b.to_dict() for b in c_buckets],
        "c_eligibility": c_eligibility.to_dict(),
        "suspect_ranking": [b.to_dict() for b in ranking],
    }


# ---------------------------------------------------------------------------
# Renderers.
# ---------------------------------------------------------------------------
def _render_markdown(
    *,
    metrics: dict[str, Any],
    earnings_smoke: dict[str, Any],
    n_tickers: int,
    year: int,
    output_path: Path,
) -> None:
    lines: list[str] = []
    overall = metrics["overall"]
    lines.append(
        "# FILTER B / C / D audit — Phase 8 module 32 "
        "(DEC-032 follow-up)",
    )
    lines.append("")
    lines.append(f"**Year audited** : {year}")
    lines.append(f"**Tickers swept** : {n_tickers}")
    lines.append(f"**A-passing tuples** : {overall['n_tuples']}")
    lines.append(
        f"**C-eligible tuples** : {overall['n_c_eligible']} "
        f"({overall['c_eligibility_pct']} %)",
    )
    lines.append(
        f"**Generated** : {datetime.now(UTC).isoformat(timespec='seconds')}",
    )
    lines.append("")
    lines.append("## Section 1 — FILTER B distribution")
    lines.append("")
    lines.append("| Sub | Pass | Eval | % | Bucket |")
    lines.append("|---|---|---|---|---|")
    for b in metrics["filter_b"]:
        lines.append(
            f"| {b['sub']} | {b['pass_count']} | {b['eval_count']} "
            f"| {b['pct']} % | {b['bucket']} |",
        )
    lines.append("")
    lines.append("## Section 2 — FILTER D distribution")
    lines.append("")
    lines.append("| Sub | Pass | Eval | % | Bucket |")
    lines.append("|---|---|---|---|---|")
    for d in metrics["filter_d"]:
        lines.append(
            f"| {d['sub']} | {d['pass_count']} | {d['eval_count']} "
            f"| {d['pct']} % | {d['bucket']} |",
        )
    lines.append("")
    lines.append("## Section 3 — FILTER C eligibility & distribution")
    lines.append("")
    elig = metrics["c_eligibility"]
    lines.append(
        f"* **C eligibility** (% A-passing tuples where B yielded "
        f"a bullish pivot) : **{elig['pct']} %** ({elig['pass_count']} "
        f"of {elig['eval_count']}) — bucket **{elig['bucket']}**.",
    )
    lines.append("")
    lines.append(
        "| Sub | Pass | Eval (eligible) | % | Bucket |",
    )
    lines.append("|---|---|---|---|---|")
    for c in metrics["filter_c"]:
        lines.append(
            f"| {c['sub']} | {c['pass_count']} | {c['eval_count']} "
            f"| {c['pct']} % | {c['bucket']} |",
        )
    lines.append("")
    lines.append("## Suspect ranking (lowest pass-rate first)")
    lines.append("")
    lines.append("| Rank | Sub-condition | Pass % | Bucket |")
    lines.append("|---|---|---|---|")
    for rank, sub in enumerate(metrics["suspect_ranking"], start=1):
        lines.append(
            f"| {rank} | {sub['sub']} | {sub['pct']} % | {sub['bucket']} |",
        )
    lines.append("")
    lines.append("## Earnings stub bypass smoke test (BCD-Q7)")
    lines.append("")
    lines.append(f"```json\n{json.dumps(earnings_smoke, indent=2)}\n```")
    lines.append("")
    lines.append(
        "**Interpretation key** : `d2 == True` → the stub date(2099) "
        "bypass works → hypothesis **C ruled out**. `d2 == False` → "
        "the stub does NOT bypass FILTER D2 → hypothesis **C "
        "confirmed**.",
    )
    lines.append("")
    lines.append("## How to read this report")
    lines.append("")
    lines.append(
        "* Each sub-condition pass-rate is computed on the **A-passing "
        "tuples only** (FILTER A veto is filtered out upstream so this "
        "audit isolates the per-ticker layer).",
    )
    lines.append(
        "* FILTER C uses **a different denominator** — only the tuples "
        "where B yielded a bullish pivot (R3-D1). The eligibility row "
        "shows how many tuples reach that gate.",
    )
    lines.append(
        "* Bucket thresholds (BCD-Q6) : "
        "`< 5 %` **CRITICAL** · `5-20 %` **SUSPECT** · "
        "`20-50 %` **NORMAL** · `> 50 %` **PASSING**.",
    )
    lines.append(
        "* The suspect ranking sorts every sub-condition ascending by "
        "pass-rate. A single sub at `CRITICAL` while all others are "
        "`NORMAL`/`PASSING` points at hypothesis B or D (concentrated "
        "bug). An eparpillé distribution with no single `CRITICAL` "
        "but a 0 % AND-pass points at hypothesis A (collective "
        "defense by design).",
    )
    output_path.write_text("\n".join(lines), encoding="utf-8")


def _render_json(
    *,
    metrics: dict[str, Any],
    earnings_smoke: dict[str, Any],
    n_tickers: int,
    year: int,
    output_path: Path,
) -> None:
    payload = {
        "schema_version": "1.0",
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "year": year,
        "n_tickers": n_tickers,
        "metrics": metrics,
        "earnings_stub_smoke": earnings_smoke,
    }
    output_path.write_text(
        json.dumps(payload, indent=2, sort_keys=False),
        encoding="utf-8",
    )


def _render_plotly_bar(
    *, metrics: dict[str, Any], output_path: Path,
) -> None:
    """Render a horizontal bar chart with sub-conditions sorted by
    pass-rate (suspect first)."""
    ranking = metrics["suspect_ranking"]
    if not ranking:
        output_path.write_text(
            "<html><body><p>No data.</p></body></html>",
            encoding="utf-8",
        )
        return
    labels = [b["sub"] for b in ranking]
    pcts = [b["pct"] for b in ranking]
    colors = []
    palette = {
        "CRITICAL": "#b04545",
        "SUSPECT": "#d4a14a",
        "NORMAL": "#4a7fb3",
        "PASSING": "#3a8a4a",
    }
    for b in ranking:
        colors.append(palette.get(b["bucket"], "#888"))
    fig = go.Figure(
        go.Bar(
            x=pcts, y=labels, orientation="h",
            marker={"color": colors},
            text=[f"{p} %" for p in pcts],
            textposition="auto",
        ),
    )
    fig.update_layout(
        title=(
            "FILTERS B / C / D audit — sub-condition pass rate "
            "(A-passing tuples)"
        ),
        xaxis_title="pass rate (%)",
        yaxis_title="sub-condition",
        height=max(420, 20 * len(labels) + 120),
        margin={"t": 60, "b": 50, "l": 100, "r": 30},
    )
    output_path.write_text(
        fig.to_html(include_plotlyjs="cdn", full_html=True),
        encoding="utf-8",
    )


# ---------------------------------------------------------------------------
# Top-level entry point.
# ---------------------------------------------------------------------------
def _select_tickers(
    universe_yaml: Path, max_tickers: int,
) -> list[str]:
    """Load the audit universe and return up to ``max_tickers``."""
    loader = (
        load_universe_multi
        if "combined" in universe_yaml.name
        else load_universe_yaml
    )
    universe = loader(universe_yaml)
    tickers = list(universe.all_tickers)
    if max_tickers > 0:
        tickers = tickers[:max_tickers]
    return tickers


def audit_filters_bcd(
    *,
    universe_yaml: Path = Path("configs/universe_combined.yaml"),
    max_tickers: int = 150,
    year: int = 2024,
    output_dir: Path | None = None,
    cache_dir: Path = Path("cache/ohlcv"),
    strategy_yaml: Path | None = None,
) -> dict[str, Any]:
    """Run the B / C / D audit and write three artefacts.

    Per BCD-Q4 + R3-D1 — sweeps only the (ticker, week) tuples where
    FILTER A passes ; B and D are evaluated independently ; C is
    gated on B's bullish pivot.

    Returns a dict with the resolved ``output_dir`` plus the
    ``metrics`` and ``earnings_smoke`` blocks for callers (tests).
    """
    if strategy_yaml is None:
        strategy_yaml = ROOT / "configs" / "strategy_shl_us_v1.1.yaml"
    config = load_strategy_config(strategy_yaml)

    tickers = _select_tickers(universe_yaml, max_tickers)
    cached_tickers = [
        t for t in tickers
        if _read_parquet_cache(t, cache_dir) is not None
    ]
    missing = set(tickers) - set(cached_tickers)
    if missing:
        logger.warning(
            "audit_filters_bcd: {} tickers without parquet cache, "
            "skipped: {}",
            len(missing), sorted(missing)[:10],
        )

    a_passing = _identify_a_passing_weeks(
        cache_dir=cache_dir, year=year, config=config,
    )
    macro_report = _synthetic_fresh_macro_report()
    earnings_lookup = (lambda _t: _STUB_EARNINGS_DATE)  # noqa: E731
    bullish_detector = _bullish_pivot_detector(config)

    rows: list[TupleAuditRow] = []
    for ticker in cached_tickers:
        daily_full = _read_parquet_cache(ticker, cache_dir)
        if daily_full is None or daily_full.empty:
            continue
        for friday in a_passing:
            daily_slice = daily_full.loc[daily_full.index <= friday]
            if len(daily_slice) < 21:
                continue
            weekly = _to_weekly(daily_slice)
            if weekly.empty or friday not in weekly.index:
                continue
            row = _evaluate_bcd_per_tuple(
                ticker=ticker, friday=friday,
                daily=daily_slice, weekly=weekly,
                config=config, macro_report=macro_report,
                earnings_lookup=earnings_lookup,
                bullish_detector=bullish_detector,
            )
            rows.append(row)

    metrics = _aggregate(rows)
    earnings_smoke = _earnings_stub_smoke_test(
        ticker=cached_tickers[0] if cached_tickers else "AAPL",
        cache_dir=cache_dir, config=config,
        a_passing_weeks=a_passing,
    )

    if output_dir is None:
        output_dir = (
            ROOT / "out"
            / f"audit_filters_bcd_{datetime.now(UTC).strftime('%Y-%m-%d')}"
        )
    output_dir.mkdir(parents=True, exist_ok=True)
    _render_markdown(
        metrics=metrics, earnings_smoke=earnings_smoke,
        n_tickers=len(cached_tickers), year=year,
        output_path=output_dir / "audit_report.md",
    )
    _render_json(
        metrics=metrics, earnings_smoke=earnings_smoke,
        n_tickers=len(cached_tickers), year=year,
        output_path=output_dir / "audit_metrics.json",
    )
    _render_plotly_bar(
        metrics=metrics, output_path=output_dir / "audit_chart.html",
    )
    logger.info(
        "audit_filters_bcd wrote 3 artefacts to {} (n_tuples={}, "
        "c_eligible={}, earnings_smoke={})",
        output_dir, metrics["overall"]["n_tuples"],
        metrics["overall"]["n_c_eligible"],
        earnings_smoke.get("d2"),
    )
    return {
        "output_dir": output_dir,
        "metrics": metrics,
        "earnings_smoke": earnings_smoke,
        "n_tickers": len(cached_tickers),
        "n_tuples": metrics["overall"]["n_tuples"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Non-intrusive audit of FILTERS B / C / D over a year.",
    )
    parser.add_argument(
        "--universe-yaml", type=Path,
        default=Path("configs/universe_combined.yaml"),
    )
    parser.add_argument("--max-tickers", type=int, default=150)
    parser.add_argument("--year", type=int, default=2024)
    parser.add_argument(
        "--output-dir", type=Path, default=None,
    )
    parser.add_argument(
        "--cache-dir", type=Path,
        default=ROOT / "cache" / "ohlcv",
    )
    args = parser.parse_args(argv)

    configure_logging()
    result = audit_filters_bcd(
        universe_yaml=args.universe_yaml,
        max_tickers=args.max_tickers,
        year=args.year,
        output_dir=args.output_dir,
        cache_dir=args.cache_dir,
    )
    overall = result["metrics"]["overall"]
    smoke = result["earnings_smoke"]
    print(
        f"audit_filters_bcd done: {overall['n_tuples']} A-passing tuples "
        f"on {result['n_tickers']} tickers ; "
        f"C eligibility {overall['c_eligibility_pct']} % ; "
        f"earnings stub d2={smoke.get('d2')}",
    )
    print(f"Artefacts: {result['output_dir']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
