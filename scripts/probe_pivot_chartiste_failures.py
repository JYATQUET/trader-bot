"""Round 3.4.2 — Diagnostic profond detect_pivot_chartiste v2 (no-write).

Probe instrumenté étape par étape pour 5 cas d'école (ADOC.PA, DBV.PA,
COR.LS, PKBK, LOTB.BR) qui FAIL pivot v2 post Round 3.4 backfill #9.

Pour chaque cas :
  - Load OHLCV daily cache parquet → resample weekly W-FRI
  - Slice tail(lookback_max_weeks) à BO date
  - Compute step by step :
    * sommet pré-pattern (max high sur premier 2/3 fenêtre)
    * pivot candidat (max high sur derniers 1/3 fenêtre)
    * delta sommet/pivot (H2 test)
    * BO close + c1 distance (H6 test)
    * touches count (H3 test)
  - Identifier quel H fail spécifiquement → return None ?

Output markdown : docs/audits/pivot_chartiste_v2_failures_2026-05-19.md

Read-only OHLCV + DB. Pas de modification code/YAML (Round 3.4.2
diagnostic seul, process improvement propriétaire).
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

# 5 cas d'école Round 3.4.2 (BO dates exacts du backfill #9)
CASES = [
    {"ticker": "ADOC.PA",  "bo_date": "2014-09-19", "pivot_estime": 22.0,
     "category": "Cas ecole TA", "target": ">=90"},
    {"ticker": "DBV.PA",   "bo_date": "2014-09-05", "pivot_estime": 24.0,
     "category": "Cas ecole TA", "target": ">=90"},
    {"ticker": "COR.LS",   "bo_date": "2013-10-04", "pivot_estime": 2.05,
     "category": "Cas ecole TA", "target": ">=90"},
    {"ticker": "PKBK",     "bo_date": "2014-01-10", "pivot_estime": 8.0,
     "category": "Cas ecole TB", "target": ">=90"},
    {"ticker": "LOTB.BR",  "bo_date": "2015-01-16", "pivot_estime": 1000.0,
     "category": "Cas ecole TB", "target": ">=90"},
]

# YAML config courant (post Round 3.4)
CFG = {
    "lookback_max_weeks": 52,
    "pre_pattern_weeks": 13,
    "pivot_to_sommet_tol_pct": 0.05,  # H2
    "c1_max_distance_pct": 0.05,       # H6
    "min_touches": 2,                  # H3
    "touches_tolerance_pct": 0.02,
}


def _load_weekly_from_daily(cache_dir: Path, ticker: str) -> pd.DataFrame:
    fname = ticker.replace(".", "-") + ".parquet"
    path = cache_dir / fname
    if not path.exists():
        msg = f"daily cache not found: {path}"
        raise FileNotFoundError(msg)
    daily = pd.read_parquet(path)
    if not isinstance(daily.index, pd.DatetimeIndex):
        idx = pd.to_datetime(daily.iloc[:, 0])
        daily = daily.iloc[:, 1:].copy()
        daily.index = idx
    daily.index = daily.index.tz_localize(None)
    cols_lower = {c.lower(): c for c in daily.columns}
    rename = {
        cols_lower[k]: k for k in ("open", "high", "low", "close", "volume")
        if k in cols_lower
    }
    daily = daily.rename(columns=rename)
    weekly = daily.resample("W-FRI").agg({
        "open": "first", "high": "max", "low": "min",
        "close": "last", "volume": "sum",
    }).dropna(subset=["close"])
    return weekly


def _diagnose_case(  # noqa: PLR0915
    cache_dir: Path, case: dict,
) -> dict:
    """Diagnostic step-by-step detect_pivot_chartiste pour 1 cas."""
    ticker = case["ticker"]
    bo_iso = case["bo_date"]
    pivot_estime = case["pivot_estime"]

    diag: dict = {"ticker": ticker, "bo_date": bo_iso,
                  "pivot_estime": pivot_estime}

    try:
        weekly = _load_weekly_from_daily(cache_dir, ticker)
    except FileNotFoundError as e:
        diag["error"] = str(e)
        return diag

    bo_ts = pd.Timestamp(bo_iso)
    sub = weekly.loc[weekly.index <= bo_ts]
    diag["history_weeks"] = len(sub)

    lookback = CFG["lookback_max_weeks"]
    pre_weeks = CFG["pre_pattern_weeks"]

    if len(sub) < lookback:
        diag["fail_H"] = "INSUFFICIENT_HISTORY"
        diag["reason"] = f"have {len(sub)} weeks, need {lookback}"
        return diag

    window = sub.tail(lookback)
    n_window = len(window)
    diag["window_size"] = n_window
    diag["window_start"] = str(window.index[0].date())
    diag["window_end"] = str(window.index[-1].date())

    if n_window <= pre_weeks:
        diag["fail_H"] = "WINDOW_TOO_SHORT"
        return diag

    # Step 2 : sommet pré-pattern
    pre_pattern_zone = window.iloc[: n_window - pre_weeks]
    sommet_1 = float(pre_pattern_zone["high"].max())
    diag["sommet_pre_pattern"] = round(sommet_1, 4)
    sommet_idx = pre_pattern_zone["high"].idxmax()
    diag["sommet_date"] = str(sommet_idx.date())

    # Step 3 : consolidation pré-BO
    consolidation = window.iloc[n_window - pre_weeks: -1]
    pivot_candidate = float(consolidation["high"].max())
    pivot_idx = consolidation["high"].idxmax()
    diag["pivot_candidate"] = round(pivot_candidate, 4)
    diag["pivot_date"] = str(pivot_idx.date())

    # H2 test : pivot vs sommet
    h2_threshold = sommet_1 * (1.0 - CFG["pivot_to_sommet_tol_pct"])
    delta_sommet = (pivot_candidate - sommet_1) / sommet_1 * 100
    diag["delta_sommet_pct"] = round(delta_sommet, 2)
    diag["h2_threshold"] = round(h2_threshold, 4)
    diag["h2_pass"] = pivot_candidate >= h2_threshold

    # H6 test : c1 distance
    bo_row = window.iloc[-1]
    bo_close = float(bo_row["close"])
    c1_distance = (bo_close - pivot_candidate) / pivot_candidate * 100
    diag["bo_close"] = round(bo_close, 4)
    diag["c1_distance_pct"] = round(c1_distance, 2)
    diag["h6_threshold_pct"] = CFG["c1_max_distance_pct"] * 100
    diag["h6_pass"] = abs(c1_distance) <= CFG["c1_max_distance_pct"] * 100

    # H3 test : touches count
    tol = pivot_candidate * CFG["touches_tolerance_pct"]
    touch_mask = (
        (consolidation["high"] >= pivot_candidate - tol)
        & (consolidation["high"] <= pivot_candidate + tol)
    )
    touch_bars = consolidation.loc[touch_mask]
    diag["touches_count"] = len(touch_bars)
    diag["touches_min"] = CFG["min_touches"]
    diag["h3_pass"] = len(touch_bars) >= CFG["min_touches"]
    if len(touch_bars) > 0:
        diag["touches_dates"] = [
            str(ts.date()) for ts in touch_bars.index
        ]

    # Test pivot estimé (Étape 1 audit visuel) — distance vs estimé
    diag["delta_pivot_vs_estime_pct"] = round(
        (pivot_candidate - pivot_estime) / pivot_estime * 100, 2,
    )

    # Identifier le premier fail
    if not diag["h2_pass"]:
        diag["fail_H"] = "H2 (pivot < sommet * (1 - tol))"
    elif not diag["h6_pass"]:
        diag["fail_H"] = "H6 (c1 distance > tol)"
    elif not diag["h3_pass"]:
        diag["fail_H"] = "H3 (touches < min)"
    else:
        diag["fail_H"] = "ALL_PASS"

    return diag


def _render_markdown(diags: list[dict]) -> str:
    timestamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    lines = [
        "# Probe diagnostic detect_pivot_chartiste v2 — Round 3.4.2 Étape 1",
        "",
        f"**Date** : {timestamp}",
        "**Mode** : read-only OHLCV cache + DB (no write)",
        "**Source** : Round 3.4.2 Strategist GO diagnostic profond avant tuning",
        "",
        "## §1. Configuration YAML courante (post Round 3.4)",
        "",
        f"| Param | Valeur |",
        f"|---|---|",
        f"| lookback_max_weeks | {CFG['lookback_max_weeks']} |",
        f"| pre_pattern_weeks | {CFG['pre_pattern_weeks']} |",
        f"| pivot_to_sommet_tol_pct (H2) | {CFG['pivot_to_sommet_tol_pct']} ({CFG['pivot_to_sommet_tol_pct']*100}%) |",
        f"| c1_max_distance_pct (H6) | {CFG['c1_max_distance_pct']} ({CFG['c1_max_distance_pct']*100}%) |",
        f"| min_touches (H3) | {CFG['min_touches']} |",
        f"| touches_tolerance_pct | {CFG['touches_tolerance_pct']} |",
        "",
        "## §2. Tableau diagnostic 5 cas d'école",
        "",
        "| Ticker | BO | Pivot estimé (Étape 1) | Pivot v2 calculé | Sommet | Δ sommet | c1 dist | Touches | H fail |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for d in diags:
        if "error" in d:
            lines.append(
                f"| {d['ticker']} | {d['bo_date']} | "
                f"{d.get('pivot_estime', '—')} | ERROR | — | — | — | — | "
                f"{d['error'][:40]} |",
            )
            continue
        if "fail_H" in d and d["fail_H"] in (
            "INSUFFICIENT_HISTORY", "WINDOW_TOO_SHORT",
        ):
            lines.append(
                f"| {d['ticker']} | {d['bo_date']} | "
                f"{d['pivot_estime']} | — | — | — | — | — | "
                f"**{d['fail_H']}** |",
            )
            continue
        lines.append(
            f"| {d['ticker']} | {d['bo_date']} | "
            f"{d['pivot_estime']:.2f} | **{d['pivot_candidate']:.2f}** | "
            f"{d['sommet_pre_pattern']:.2f} | "
            f"{d['delta_sommet_pct']:+.2f}% | "
            f"{d['c1_distance_pct']:+.2f}% | "
            f"{d['touches_count']}/{d['touches_min']} | "
            f"**{d['fail_H']}** |",
        )

    # Détails par cas
    for d in diags:
        if "error" in d:
            continue
        lines.extend([
            "",
            f"## §3. Détail {d['ticker']} BO {d['bo_date']}",
            "",
            f"- **Pivot chartiste estimé (Étape 1)** : {d['pivot_estime']:.2f}",
            f"- **Window** : {d.get('window_start', '?')} → "
            f"{d.get('window_end', '?')} ({d.get('window_size', '?')} sem)",
        ])
        if "fail_H" in d and d["fail_H"] in (
            "INSUFFICIENT_HISTORY", "WINDOW_TOO_SHORT",
        ):
            lines.append(f"- ❌ **{d['fail_H']}**")
            continue
        lines.extend([
            f"- **Sommet pré-pattern** : {d['sommet_pre_pattern']:.4f} "
            f"({d.get('sommet_date', '?')})",
            f"- **Pivot candidat v2** : {d['pivot_candidate']:.4f} "
            f"({d.get('pivot_date', '?')})",
            f"  - Écart vs pivot estimé Étape 1 : "
            f"{d['delta_pivot_vs_estime_pct']:+.2f}%",
            f"- **H2 test** (pivot >= sommet * 0.95) : "
            f"{'✅ PASS' if d['h2_pass'] else '❌ FAIL'}",
            f"  - delta sommet : {d['delta_sommet_pct']:+.2f}% "
            f"(threshold -5%, pivot doit être >= {d['h2_threshold']:.4f})",
            f"- **H6 test** (|c1_distance| <= 5%) : "
            f"{'✅ PASS' if d['h6_pass'] else '❌ FAIL'}",
            f"  - BO close {d['bo_close']:.4f}, c1 distance : "
            f"{d['c1_distance_pct']:+.2f}%",
            f"- **H3 test** (touches >= {d['touches_min']}) : "
            f"{'✅ PASS' if d['h3_pass'] else '❌ FAIL'}",
            f"  - touches count : {d['touches_count']} (tolerance ±2%)",
        ])
        if d.get("touches_dates"):
            lines.append(
                f"  - touches dates : "
                f"{', '.join(d['touches_dates'])}",
            )
        lines.append(
            f"- **Verdict global** : {d['fail_H']}",
        )

    # Synthèse
    lines.extend([
        "",
        "## §4. Synthèse fails",
        "",
        "Décompte fails par hypothèse :",
        "",
    ])
    fail_counts: dict[str, int] = {}
    for d in diags:
        f = d.get("fail_H", "ERROR")
        fail_counts[f] = fail_counts.get(f, 0) + 1
    for h, n in sorted(fail_counts.items(), key=lambda x: -x[1]):
        lines.append(f"- **{h}** : {n}/5 cas")

    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    diags = []
    for case in CASES:
        diag = _diagnose_case(args.cache, case)
        diags.append(diag)
        print(f"\n=== {case['ticker']} BO {case['bo_date']} ===")
        for k, v in diag.items():
            print(f"  {k}: {v}")

    md = _render_markdown(diags)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(md, encoding="utf-8")
    print(f"\nDiagnostic complete -> {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
