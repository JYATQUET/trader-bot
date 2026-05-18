"""DEC-050.3 module 44 Round 3.3 / Item 1.2 — probe b4 pivot failures.

Audit empirique : pour ADOC.PA 2014-09-19 et DBV.PA 2014-09-05, charge
OHLCV daily depuis cache parquet, resample weekly, slice à la BO date
(inclus), puis run detect_pivot_horizontal avec config courante v2.0
YAML + 4 variantes tuning :
  - Variant A : config v2.0 actuel (lookback 32, min_touches 2, min_pat_weeks 16)
  - Variant B : lookback 26 (vs 32)
  - Variant C : lookback 52 + min_pattern_weeks 12 (vs 16)
  - Variant D : lookback 26 + min_pattern_weeks 12 + max_spread 0.25 (vs 0.20)

Log pour chaque cas : swings détectés count, clusters count, candidate
returned (pivot value ou None), reason rejection.

Usage :
    PYTHONPATH=src python scripts/probe_b4_pivot_failures.py \\
        --cache cache/ohlcv/daily \\
        --output docs/audits/b4_pivot_failures_2026-05-18.md

Read-only OHLCV + read-only run (no DB write, no scoring side-effect).
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from trader_bot.strategy.pivot import detect_pivot_horizontal


def _load_weekly_from_daily(cache_dir: Path, ticker: str) -> pd.DataFrame:
    """Load daily parquet + resample to weekly (W-FRI close)."""
    fname = ticker.replace(".", "-") + ".parquet"
    path = cache_dir / fname
    if not path.exists():
        msg = f"daily cache not found: {path}"
        raise FileNotFoundError(msg)
    daily = pd.read_parquet(path)
    if isinstance(daily.index, pd.DatetimeIndex):
        idx = daily.index
    else:
        idx = pd.to_datetime(daily.iloc[:, 0])
        daily = daily.iloc[:, 1:].copy()
        daily.index = idx
    daily.index = daily.index.tz_localize(None)
    # Standard OHLCV columns expected
    cols_lower = {c.lower(): c for c in daily.columns}
    rename = {}
    for std in ("open", "high", "low", "close", "volume"):
        if std in cols_lower:
            rename[cols_lower[std]] = std
    daily = daily.rename(columns=rename)
    weekly = daily.resample("W-FRI").agg({
        "open": "first", "high": "max", "low": "min",
        "close": "last", "volume": "sum",
    }).dropna(subset=["close"])
    return weekly


VARIANTS = [
    {
        "name": "A_current_v2_0",
        "lookback_weeks": 32, "min_touches": 2, "min_pattern_weeks": 16,
        "max_spread_pct": 0.20, "min_separation_weeks": 4,
    },
    {
        "name": "B_lookback_26",
        "lookback_weeks": 26, "min_touches": 2, "min_pattern_weeks": 16,
        "max_spread_pct": 0.20, "min_separation_weeks": 4,
    },
    {
        "name": "C_lookback_52_min_pat_12",
        "lookback_weeks": 52, "min_touches": 2, "min_pattern_weeks": 12,
        "max_spread_pct": 0.20, "min_separation_weeks": 4,
    },
    {
        "name": "D_lookback_26_min_pat_12_spread_25",
        "lookback_weeks": 26, "min_touches": 2, "min_pattern_weeks": 12,
        "max_spread_pct": 0.25, "min_separation_weeks": 4,
    },
    {
        "name": "E_lookback_40_min_pat_12",
        "lookback_weeks": 40, "min_touches": 2, "min_pattern_weeks": 12,
        "max_spread_pct": 0.25, "min_separation_weeks": 4,
    },
]


CASES = [
    {"ticker": "ADOC.PA", "bo_date": "2014-09-19"},
    {"ticker": "DBV.PA", "bo_date": "2014-09-05"},
]


def _probe_case(
    cache_dir: Path, ticker: str, bo_date_iso: str,
) -> list[dict]:
    """Run all variants on a single case + return results."""
    weekly = _load_weekly_from_daily(cache_dir, ticker)
    bo_ts = pd.Timestamp(bo_date_iso)
    sub = weekly.loc[weekly.index <= bo_ts]
    results = []
    for v in VARIANTS:
        try:
            pivot = detect_pivot_horizontal(
                sub,
                lookback_weeks=v["lookback_weeks"],
                min_touches=v["min_touches"],
                max_spread_pct=v["max_spread_pct"],
                min_separation_weeks=v["min_separation_weeks"],
                min_pattern_weeks=v["min_pattern_weeks"],
                side="bullish",
            )
        except Exception as e:
            results.append({
                "variant": v["name"], "pivot": None,
                "touches": 0, "error": str(e),
            })
            continue
        if pivot is None:
            results.append({
                "variant": v["name"], "pivot": None,
                "touches": 0, "error": "no pivot returned",
            })
        else:
            touch_dates = [d.isoformat() for d, _ in pivot.touches]
            touch_vals = [round(v, 2) for _, v in pivot.touches]
            results.append({
                "variant": v["name"],
                "pivot": round(pivot.value, 4),
                "touches": len(pivot.touches),
                "touch_dates": touch_dates,
                "touch_vals": touch_vals,
                "spread_pct": round(pivot.spread_pct, 4),
                "weeks_since_last": pivot.weeks_since_last_touch,
                "swing_k": pivot.swing_order_k_used,
            })
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    lines = [
        "# Probe b4 pivot failures — DEC-050.3 module 44 Round 3.3 Item 1.2",
        "",
        f"**Date** : {datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')}",
        f"**Cache OHLCV daily** : `{args.cache}`",
        "**Mode** : read-only (no DB write, no scoring side-effect)",
        "",
        "## §1. Variants testées",
        "",
        "| Variant | lookback_weeks | min_touches | min_pattern_weeks | max_spread_pct |",
        "|---|---|---|---|---|",
    ]
    for v in VARIANTS:
        lines.append(
            f"| {v['name']} | {v['lookback_weeks']} | {v['min_touches']} | "
            f"{v['min_pattern_weeks']} | {v['max_spread_pct']} |",
        )

    for case in CASES:
        lines.extend([
            "",
            f"## §2. {case['ticker']} BO {case['bo_date']}",
            "",
            "| Variant | Pivot | Touches | Span dates | Spread % | Note |",
            "|---|---|---|---|---|---|",
        ])
        try:
            results = _probe_case(
                args.cache, case["ticker"], case["bo_date"],
            )
        except FileNotFoundError as e:
            lines.append(f"| ERROR | — | — | — | — | {e} |")
            continue
        for r in results:
            if r.get("pivot") is None:
                err = r.get("error", "—")
                lines.append(
                    f"| {r['variant']} | **None** | 0 | — | — | {err} |",
                )
            else:
                td = r["touch_dates"]
                span = (
                    f"{td[0][:10]} → {td[-1][:10]}" if td else "—"
                )
                touch_summary = (
                    f"{r['touches']} ({r['touch_vals']})"
                )
                lines.append(
                    f"| {r['variant']} | **{r['pivot']}** | "
                    f"{touch_summary} | {span} | "
                    f"{r['spread_pct'] * 100:.2f}% | OK |",
                )

    lines.extend([
        "",
        "## §3. Recommandation tuning",
        "",
        "Si **Variant B/D/E** trouve un pivot pour les 2 cas → tuning YAML pur "
        "résout F1 sans toucher pivot.py.",
        "Si **aucune variante ne trouve pivot** → bug algo, escalation "
        "Round 3.3.1 pre-code review #4-bis.",
        "",
    ])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines), encoding="utf-8")
    print(f"Probe complete : output -> {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
