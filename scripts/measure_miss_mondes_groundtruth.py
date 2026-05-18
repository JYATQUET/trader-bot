"""DEC-050.3 module 44 Round 3.3 — re-mesure 11 cas Miss Mondes ground truth.

Script read-only DB pour automatiser l'audit propriétaire #2 post
re-backfill #8. Pour chaque cas du tableau ground truth Jean-Yves
(corrected BO months brief Round 3.2) :
  1. Query DB best signal dans fenêtre [YYYY-MM-01, YYYY-MM-31]
  2. Prendre racine (cluster_root NULL) si présente, sinon best follow-up
  3. Compute Δ vs cible bucket (PASS / NEAR / FAIL_GAP)
  4. Output table markdown + console summary

Cible bucket propriétaire 2026-05-18 :
  5 Miss Monde (>=90)  : ADOC.PA, DBV.PA, COR.LS, PKBK, LOTB.BR
  2 Bonne opp (80-89)  : AOF.DE, DIB.MI
  3 Partielles (70-75) : HYQ.DE, JEN.BR, MTV.MI
  1 Imparfait (<70)    : PPC

Critères acceptance DEC-050.3 (Strategist Round 3.3 Q4) :
  - 5 cas d'école score >= 90
  - PPC downgrade < 75 confirmé (F5 fonctionne)
  - 9-10/11 cas dans bucket cible

Usage :
    python scripts/measure_miss_mondes_groundtruth.py \\
        --db data/state.db \\
        --output docs/audits/miss_mondes_remeasure_post_backfill8.md
"""

from __future__ import annotations

import argparse
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

# Tableau ground truth corrected BO months (Round 3.2 brief propriétaire)
GROUND_TRUTH = [
    {"ticker": "AOF.DE",  "bo_start": "2015-01-01", "bo_end": "2015-01-31",
     "pattern": "TB", "target": "80-89", "category": "Bonne opp TB",
     "target_min": 80, "target_max": 89},
    {"ticker": "ADOC.PA", "bo_start": "2014-09-01", "bo_end": "2014-09-30",
     "pattern": "TA", "target": ">=90", "category": "Cas d'ecole TA",
     "target_min": 90, "target_max": 100},
    {"ticker": "DBV.PA",  "bo_start": "2014-09-01", "bo_end": "2014-09-30",
     "pattern": "TA", "target": ">=90", "category": "Cas d'ecole TA",
     "target_min": 90, "target_max": 100},
    {"ticker": "DIB.MI",  "bo_start": "2015-02-01", "bo_end": "2015-02-28",
     "pattern": "TA", "target": "~80", "category": "Bonne opp TA",
     "target_min": 75, "target_max": 89},
    {"ticker": "HYQ.DE",  "bo_start": "2015-02-01", "bo_end": "2015-02-28",
     "pattern": "TA", "target": "70-75", "category": "Partielle TA",
     "target_min": 70, "target_max": 75},
    {"ticker": "JEN.BR",  "bo_start": "2013-11-01", "bo_end": "2013-11-30",
     "pattern": "TA", "target": "~70", "category": "Partielle TA",
     "target_min": 65, "target_max": 75},
    {"ticker": "PPC",     "bo_start": "2014-03-01", "bo_end": "2014-03-31",
     "pattern": "TA", "target": "<70", "category": "Imparfait",
     "target_min": 0, "target_max": 69},
    {"ticker": "COR.LS",  "bo_start": "2013-10-01", "bo_end": "2013-10-31",
     "pattern": "TA", "target": ">=90", "category": "Cas d'ecole TA",
     "target_min": 90, "target_max": 100},
    {"ticker": "MTV.MI",  "bo_start": "2015-02-01", "bo_end": "2015-02-28",
     "pattern": "TB", "target": "70-75", "category": "Partielle TB",
     "target_min": 70, "target_max": 75},
    {"ticker": "PKBK",    "bo_start": "2014-01-01", "bo_end": "2014-01-31",
     "pattern": "TB", "target": ">=90", "category": "Cas d'ecole TB",
     "target_min": 90, "target_max": 100},
    {"ticker": "LOTB.BR", "bo_start": "2015-01-01", "bo_end": "2015-01-31",
     "pattern": "TB", "target": ">=90", "category": "Cas d'ecole TB",
     "target_min": 90, "target_max": 100},
]


def _query_best_signal(
    conn: sqlite3.Connection, ticker: str, start: str, end: str,
) -> dict | None:
    """Return best signal in BO month window (root prefer, else follow-up)."""
    # Try ROOT first
    cur = conn.execute(
        "SELECT id, date_bo_weekly, score_total, pattern_type, "
        "cluster_root_signal_id, level "
        "FROM signals WHERE ticker=? AND date_bo_weekly BETWEEN ? AND ? "
        "AND cluster_root_signal_id IS NULL "
        "ORDER BY score_total DESC LIMIT 1",
        (ticker, start, end),
    )
    row = cur.fetchone()
    if row is None:
        # Fallback : best follow-up
        cur = conn.execute(
            "SELECT id, date_bo_weekly, score_total, pattern_type, "
            "cluster_root_signal_id, level "
            "FROM signals WHERE ticker=? AND date_bo_weekly BETWEEN ? AND ? "
            "ORDER BY score_total DESC LIMIT 1",
            (ticker, start, end),
        )
        row = cur.fetchone()
    if row is None:
        return None
    return {
        "id": row[0], "date_bo": row[1], "score": row[2],
        "pattern_type": row[3] or "-",
        "is_root": row[4] is None,
        "cluster_root": row[4],
        "level": row[5] or "-",
    }


def _classify(score: int, tmin: int, tmax: int) -> tuple[str, int]:
    """Return (status, delta_from_target_min). delta < -10 = FAIL_GAP.

    For 'Imparfait' (target <70), over-shoot logic inverted : status
    FAIL_GAP if score > tmax (proche cible_max donc PASS si score < tmax).
    """
    if tmin == 0:  # Imparfait category (< target_max)
        if score <= tmax:
            return "PASS", 0
        if score <= tmax + 10:
            return "NEAR_OVERSHOOT", score - tmax
        return "FAIL_GAP_OVERSHOOT", score - tmax
    # Normal bucket category
    if score >= tmin:
        if score <= tmax:
            return "PASS_STRICT", score - tmin
        return "PASS_OVERSHOOT", score - tmin
    delta = score - tmin
    if delta >= -10:
        return "NEAR", delta
    return "FAIL_GAP", delta


def _render_markdown(rows: list[dict]) -> str:
    timestamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    lines = [
        "# Miss Mondes ground truth — re-mesure post re-backfill #8",
        "",
        f"**Date** : {timestamp}",
        "**Mode** : read-only DB query (audit empirique propriétaire #2)",
        "**Source ground truth** : Tableau cibles bucket propriétaire 2026-05-18",
        "",
        "## §1. Tableau diagnostic 11 cas vs cibles",
        "",
        "| Ticker | BO mois | Cible | Score | Δ | PT | Root? | Status | Level |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    n_pass = n_near = n_fail = 0
    miss_monde_count = 0
    ppc_downgrade = False
    for row in rows:
        gt = row["gt"]
        sig = row["signal"]
        if sig is None:
            lines.append(
                f"| {gt['ticker']} | {gt['bo_start'][:7]} | "
                f"{gt['target']} | — | — | — | — | **NO_SIGNAL** | — |",
            )
            n_fail += 1
            continue
        status, delta = _classify(
            sig["score"], gt["target_min"], gt["target_max"],
        )
        root_tag = "ROOT" if sig["is_root"] else f"fu-{sig['cluster_root']}"
        delta_str = f"+{delta}" if delta > 0 else str(delta)
        lines.append(
            f"| {gt['ticker']} | {gt['bo_start'][:7]} | {gt['target']} | "
            f"**{sig['score']}** | {delta_str} | {sig['pattern_type']} | "
            f"{root_tag} | **{status}** | {sig['level']} |",
        )
        if status.startswith("PASS"):
            n_pass += 1
        elif status.startswith("NEAR"):
            n_near += 1
        else:
            n_fail += 1
        if (
            gt["target_min"] >= 90
            and sig["score"] >= 90
            and sig["pattern_type"] == "TA"
        ):
            miss_monde_count += 1
        if gt["ticker"] == "PPC" and sig["score"] < 75:
            ppc_downgrade = True

    lines.extend([
        "",
        "## §2. Décompte global",
        "",
        f"- **PASS** (cible bucket respectée) : **{n_pass}/11**",
        f"- **NEAR** (proche cible ±10pts) : **{n_near}/11**",
        f"- **FAIL_GAP** (gap > 10pts) : **{n_fail}/11**",
        "",
        "## §3. Critères acceptance DEC-050.3 (Strategist Round 3.3 Q4)",
        "",
        f"| Critère | Cible | Mesuré | Status |",
        "|---|---|---|---|",
        f"| Cas d'école Miss Monde score≥90 | 5/5 | {miss_monde_count}/5 | "
        f"{'✅' if miss_monde_count >= 5 else '⚠️'} |",
        f"| PPC downgrade F5 < 75 | True | "
        f"{'True' if ppc_downgrade else 'False'} | "
        f"{'✅' if ppc_downgrade else '❌'} |",
        f"| 9-10/11 cas dans bucket cible | 9+ PASS | "
        f"{n_pass} PASS | {'✅' if n_pass >= 9 else '⚠️'} |",
        "",
    ])
    verdict_ok = (
        miss_monde_count >= 5 and ppc_downgrade and n_pass >= 9
    )
    if verdict_ok:
        lines.append(
            "## §4. Verdict : ✅ TOUS critères MET → tag v2.6.0-fidelity-restored",
        )
    else:
        lines.append(
            "## §4. Verdict : ⚠️ Critères partiels → Round 3.3.1 "
            "tuning empirique tolérance F5 ou autres seuils YAML.",
        )
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    if not args.db.exists():
        print(f"ERROR: DB not found: {args.db}")
        return 1

    conn = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
    try:
        rows = []
        for gt in GROUND_TRUTH:
            sig = _query_best_signal(
                conn, gt["ticker"], gt["bo_start"], gt["bo_end"],
            )
            rows.append({"gt": gt, "signal": sig})
    finally:
        conn.close()

    md = _render_markdown(rows)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(md, encoding="utf-8")

    # Console summary
    print(f"Re-measure complete -> {args.output}")
    for r in rows:
        gt = r["gt"]
        sig = r["signal"]
        if sig is None:
            print(f"  {gt['ticker']:8} {gt['bo_start'][:7]} target={gt['target']:7} NO_SIGNAL")
            continue
        status, delta = _classify(
            sig["score"], gt["target_min"], gt["target_max"],
        )
        delta_str = f"+{delta}" if delta > 0 else str(delta)
        root_tag = "ROOT" if sig["is_root"] else "fu"
        print(
            f"  {gt['ticker']:8} {gt['bo_start'][:7]} target={gt['target']:7} "
            f"score={sig['score']:3} delta={delta_str:>4} pt={sig['pattern_type']:9} "
            f"{root_tag:4} status={status}",
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
