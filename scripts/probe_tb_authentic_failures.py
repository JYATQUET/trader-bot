"""Round 3.4.2 Étape 2 — Diagnostic _is_tb_authentic (no-write).

Pour 2 cas TB d'école (PKBK Jan 2014, LOTB.BR Jan 2015) + 3 cas TA
(ADOC, DBV, COR) en comparaison : mesurer empiriquement range, BB CV,
tight_count à chaque durée [4..32] pour identifier si tuning seuils
suffit ou si bug logique.

Output : docs/audits/tb_authentic_failures_2026-05-19.md
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

# YAML config courant (post Round 3.4)
CFG_DEFAULT = {
    "consolidation_lookback_weeks": 32,
    "tb_max_range_pct": 0.12,
    "tb_max_bb_cv": 0.05,
    "tb_duration_min_weeks": 4,
    "tb_duration_max_weeks": 12,
}

CASES = [
    {"ticker": "PKBK",     "bo_date": "2014-01-10", "category": "TB-ecole"},
    {"ticker": "LOTB.BR",  "bo_date": "2015-01-16", "category": "TB-ecole"},
    {"ticker": "ADOC.PA",  "bo_date": "2014-09-19", "category": "TA-comp"},
    {"ticker": "DBV.PA",   "bo_date": "2014-09-05", "category": "TA-comp"},
    {"ticker": "COR.LS",   "bo_date": "2013-10-04", "category": "TA-comp"},
]


def _load_weekly(cache_dir: Path, ticker: str) -> pd.DataFrame:
    fname = ticker.replace(".", "-") + ".parquet"
    path = cache_dir / fname
    if not path.exists():
        msg = f"daily cache not found: {path}"
        raise FileNotFoundError(msg)
    daily = pd.read_parquet(path)
    if not isinstance(daily.index, pd.DatetimeIndex):
        idx = pd.to_datetime(daily.iloc[:, 0])
        daily = daily.iloc[:, 1:].copy(); daily.index = idx
    daily.index = daily.index.tz_localize(None)
    cols_lower = {c.lower(): c for c in daily.columns}
    rename = {
        cols_lower[k]: k for k in ("open", "high", "low", "close", "volume")
        if k in cols_lower
    }
    daily = daily.rename(columns=rename)
    return daily.resample("W-FRI").agg({
        "open": "first", "high": "max", "low": "min",
        "close": "last", "volume": "sum",
    }).dropna(subset=["close"])


def _diagnose_tb(  # noqa: PLR0915
    weekly: pd.DataFrame, bo_iso: str,
) -> dict:
    """Diagnostic _is_tb_authentic step by step."""
    diag: dict = {"bo_date": bo_iso}
    bo_ts = pd.Timestamp(bo_iso)
    sub = weekly.loc[weekly.index <= bo_ts]
    if len(sub) < CFG_DEFAULT["consolidation_lookback_weeks"] + 5:
        diag["error"] = "insufficient history"
        return diag
    window = sub.tail(CFG_DEFAULT["consolidation_lookback_weeks"])

    # Step 1 : tight_count from end backward
    band_pct = CFG_DEFAULT["tb_max_range_pct"] / 2.0
    median_recent = float(window["close"].tail(min(8, len(window))).median())
    upper = median_recent * (1 + band_pct)
    lower = median_recent * (1 - band_pct)
    closes_rev = list(reversed(window["close"].tolist()))
    tight_count = 0
    for close in closes_rev:
        if lower <= close <= upper:
            tight_count += 1
        else:
            break
    diag["median_recent"] = round(median_recent, 4)
    diag["band_lower"] = round(lower, 4)
    diag["band_upper"] = round(upper, 4)
    diag["tight_count"] = tight_count
    diag["tight_duration_pass"] = (
        CFG_DEFAULT["tb_duration_min_weeks"]
        <= tight_count
        <= CFG_DEFAULT["tb_duration_max_weeks"]
    )

    # Step 2 : range + BB CV pour chaque durée [4..32] (audit)
    diag["range_by_duration"] = {}
    diag["bb_cv_by_duration"] = {}
    for dur in [4, 6, 8, 10, 12, 14, 16, 20, 25, 32]:
        if dur > len(window):
            continue
        zone = window.tail(dur)
        high_max = float(zone["high"].max())
        low_min = float(zone["low"].min())
        z_median = float(zone["close"].median())
        if z_median <= 0:
            continue
        range_pct = (high_max - low_min) / z_median
        diag["range_by_duration"][dur] = round(range_pct * 100, 2)

        # BB CV (need 20 bars for SMA20)
        bb_window = window.tail(max(20, dur))
        if len(bb_window) < 20:
            continue
        sma20 = bb_window["close"].rolling(20).mean()
        rolling_std = bb_window["close"].rolling(20).std()
        bb_width = (4 * rolling_std / sma20).dropna()
        if len(bb_width) > 0 and bb_width.mean() > 0:
            bb_cv = float(bb_width.std() / bb_width.mean())
            diag["bb_cv_by_duration"][dur] = round(bb_cv * 100, 2)

    # Step 3 : verdict best duration
    best_dur = None
    for dur in [4, 6, 8, 10, 12]:
        if dur in diag["range_by_duration"]:
            r = diag["range_by_duration"][dur]
            bb = diag["bb_cv_by_duration"].get(dur, 100)
            if r < CFG_DEFAULT["tb_max_range_pct"] * 100 and bb < CFG_DEFAULT["tb_max_bb_cv"] * 100:
                best_dur = dur
                break
    diag["best_passing_duration"] = best_dur

    # Step 4 : ce qui devrait passer avec seuils relaxés
    # Test : range < 15% + bb_cv < 8% (proposition tuning)
    best_relax = None
    for dur in [4, 6, 8, 10, 12]:
        if dur in diag["range_by_duration"]:
            r = diag["range_by_duration"][dur]
            bb = diag["bb_cv_by_duration"].get(dur, 100)
            if r < 15.0 and bb < 8.0:
                best_relax = dur
                break
    diag["best_passing_with_relax"] = best_relax

    return diag


def _render_markdown(rows: list[dict]) -> str:
    timestamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    lines = [
        "# Probe diagnostic _is_tb_authentic — Round 3.4.2 Étape 2",
        "",
        f"**Date** : {timestamp}",
        "**Mode** : read-only OHLCV cache",
        "**Empirical context** : DB current 0 TB total (8956 signaux) post backfill #9 = _is_tb_authentic trop strict.",
        "",
        "## §1. Configuration YAML courante (post Round 3.4)",
        "",
        f"| Param | Valeur |",
        f"|---|---|",
        f"| tb_max_range_pct | {CFG_DEFAULT['tb_max_range_pct']} ({CFG_DEFAULT['tb_max_range_pct']*100}%) |",
        f"| tb_max_bb_cv | {CFG_DEFAULT['tb_max_bb_cv']} ({CFG_DEFAULT['tb_max_bb_cv']*100}%) |",
        f"| tb_duration_min_weeks | {CFG_DEFAULT['tb_duration_min_weeks']} |",
        f"| tb_duration_max_weeks | {CFG_DEFAULT['tb_duration_max_weeks']} |",
        "",
        "## §2. Tableau synthèse 5 cas",
        "",
        "| Ticker | BO | Catégorie | tight_count | Best dur PASS | Range@8w | BB CV@8w | Verdict default | Verdict relax (15%/8%) |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        d = r["diag"]
        case = r["case"]
        if "error" in d:
            lines.append(
                f"| {case['ticker']} | {case['bo_date']} | "
                f"{case['category']} | — | — | — | — | "
                f"{d['error']} | — |",
            )
            continue
        range_8w = d["range_by_duration"].get(8, "—")
        bb_8w = d["bb_cv_by_duration"].get(8, "—")
        best_def = d.get("best_passing_duration", "FAIL")
        best_rlx = d.get("best_passing_with_relax", "FAIL")
        lines.append(
            f"| {case['ticker']} | {case['bo_date']} | "
            f"{case['category']} | {d['tight_count']} | "
            f"{best_def} | {range_8w}% | {bb_8w}% | "
            f"{'TB OK' if best_def else 'FAIL (TB→AMBIGUOUS)'} | "
            f"{best_rlx if best_rlx else 'FAIL'} |",
        )

    # Details par cas
    for r in rows:
        d = r["diag"]
        case = r["case"]
        if "error" in d:
            continue
        lines.extend([
            "",
            f"## §3. Détail {case['ticker']} BO {case['bo_date']} "
            f"({case['category']})",
            "",
            f"- **tight_count** (back from BO, band {d['band_lower']:.2f}-{d['band_upper']:.2f}) : "
            f"**{d['tight_count']}** sem",
            f"  - Critère durée [{CFG_DEFAULT['tb_duration_min_weeks']}, "
            f"{CFG_DEFAULT['tb_duration_max_weeks']}] : "
            f"{'✅ PASS' if d['tight_duration_pass'] else '❌ FAIL'}",
            f"- **median_recent** (last 8 close median) : {d['median_recent']:.2f}",
            "",
            "**Range + BB CV par durée fenêtre** :",
            "",
            "| Durée (sem) | Range % | BB CV % | Range PASS (<12%) | BB CV PASS (<5%) |",
            "|---|---|---|---|---|",
        ])
        for dur in sorted(d["range_by_duration"].keys()):
            r_pct = d["range_by_duration"][dur]
            bb = d["bb_cv_by_duration"].get(dur, "—")
            r_ok = "✅" if r_pct < CFG_DEFAULT["tb_max_range_pct"] * 100 else "❌"
            bb_ok = "—"
            if bb != "—":
                bb_ok = "✅" if bb < CFG_DEFAULT["tb_max_bb_cv"] * 100 else "❌"
            lines.append(
                f"| {dur} | {r_pct}% | {bb}% | {r_ok} | {bb_ok} |",
            )

    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    rows = []
    for case in CASES:
        try:
            weekly = _load_weekly(args.cache, case["ticker"])
            diag = _diagnose_tb(weekly, case["bo_date"])
        except FileNotFoundError as e:
            diag = {"error": str(e)}
        rows.append({"case": case, "diag": diag})
        print(f"\n=== {case['ticker']} {case['bo_date']} {case['category']} ===")
        for k, v in diag.items():
            print(f"  {k}: {v}")

    md = _render_markdown(rows)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(md, encoding="utf-8")
    print(f"\nDiagnostic complete -> {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
