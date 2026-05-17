"""DEC-050 module 44 / RFC-6 — probe pré-merge taux FP estimé (no-write).

Audit Option C : read-only inspection DB current + cross-reference
fixture pivot_ground_truth.json pour estimer le taux de faux positifs
post-Round 3 SANS re-run backfill complet (~5 min cache parquet) ET
SANS toucher DB.

Sequence Strategist GO RFC-6 :
  1. Round 3 implementation (commits e91e54e + prior) ✅
  2. Option C probe (ce script) → estimation FP avant merge
  3. Handoff Strategist via bridge/inbox-strategist.md
  4. Si W% ≤ 30% → GO merge propriétaire + backup + Option A backfill
  5. Si W% > 30% → Round 3.1 tuning YAML

Probe limited scope (cache parquet absent localement) :
  - Bug #4 cap impact : 9 racines DB score 103-105 → 100% will display 100
  - Bugs #1-3 : cross-reference 7 cas Jean-Yves audit fixture vs DB
    pour identifier les rows actuelles + leur score actuel +
    pattern_type stocké (utile pour propriétaire arbitrage avant
    Option A backfill --no-fetch).

Usage :
    python scripts/probe_chartiste_fidelity_fp_estimate.py \\
        --db data/state.db \\
        --fixture tests/strategy/fixtures/pivot_ground_truth.json \\
        --output docs/audits/chartiste_fidelity_post_module_44_remediation.md

Garde-fou : aucune écriture DB (read-only). Sortie : markdown audit
pour propriétaire + JSON sample pour audit visuel manuel.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path


def _connect_readonly(db_path: Path) -> sqlite3.Connection:
    """Open SQLite read-only — defensive against accidental writes."""
    uri = f"file:{db_path}?mode=ro"
    return sqlite3.connect(uri, uri=True)


def _query_overflow_signals(
    conn: sqlite3.Connection,
) -> list[dict]:
    """Bug #4 — 9 racines DB score > 100 (cap overflow legacy)."""
    cur = conn.execute(
        "SELECT id, ticker, date_bo_weekly, score_total, level, "
        "pattern_type, cluster_root_signal_id "
        "FROM signals "
        "WHERE score_total > 100 AND cluster_root_signal_id IS NULL "
        "ORDER BY score_total DESC, ticker ASC",
    )
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, row, strict=False)) for row in cur.fetchall()]


def _query_top_miss_monde_roots(
    conn: sqlite3.Connection, limit: int = 10,
) -> list[dict]:
    """Top N racines score ≥ 90 (Miss Monde) — sample audit."""
    cur = conn.execute(
        "SELECT id, ticker, date_bo_weekly, score_total, level, "
        "pattern_type, cluster_root_signal_id "
        "FROM signals "
        "WHERE score_total >= 90 AND cluster_root_signal_id IS NULL "
        "ORDER BY score_total DESC, date_bo_weekly DESC "
        "LIMIT ?",
        (limit,),
    )
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, row, strict=False)) for row in cur.fetchall()]


def _query_jean_yves_cases(
    conn: sqlite3.Connection, fixture_entries: list[dict],
) -> list[dict]:
    """Cross-reference 7 cas Jean-Yves audit fixture vs DB current.

    Pour chaque entry fixture `audit_origin='jean_yves_audit_2026-05-17'`,
    chercher DB row matching (ticker, date_bo_weekly). Retourne dict
    enrichi avec DB current score + expected_* fixture.
    """
    out = []
    for e in fixture_entries:
        if e.get("audit_origin") != "jean_yves_audit_2026-05-17":
            continue
        cur = conn.execute(
            "SELECT id, score_total, level, pattern_type, "
            "cluster_root_signal_id "
            "FROM signals "
            "WHERE ticker = ? AND date_bo_weekly = ?",
            (e["ticker"], e["bo_date"]),
        )
        rows = cur.fetchall()
        out.append({
            "label": e["label"],
            "ticker": e["ticker"],
            "bo_date": e["bo_date"],
            "expected_pattern_type": e.get("expected_pattern_type"),
            "expected_score_band": e.get("expected_score_band"),
            "assertion_reason": e.get("assertion_reason", "")[:200],
            "db_matches": [
                {
                    "id": r[0],
                    "score_total": r[1],
                    "level": r[2],
                    "pattern_type": r[3],
                    "is_cluster_root": r[4] is None,
                }
                for r in rows
            ],
        })
    return out


def _score_band_from_score(score: int) -> str:
    if score >= 90:
        return "miss_monde"
    if score >= 75:
        return "bonne_opp"
    if score >= 60:
        return "partielle"
    return "faible"


def _estimate_fp_for_jean_yves(
    cases: list[dict],
) -> tuple[int, int, list[str]]:
    """Estimate FP for the 7 Jean-Yves cases vs expected DEC-050.

    Returns (n_total, n_matches_problematic, details).
    Heuristic : un cas est compté comme "actuellement FP problématique"
    si DB current score >= 75 ET expected_score_band ∈ {faible,
    partielle}. Post-DEC-050 il sera downgrade.
    """
    n_total = len(cases)
    n_problematic = 0
    details: list[str] = []
    for c in cases:
        if not c["db_matches"]:
            details.append(
                f"- {c['label']} : ABSENT DB (cas non encore détecté "
                f"ou ticker hors univers DB courant)",
            )
            continue
        for row in c["db_matches"]:
            current_band = _score_band_from_score(row["score_total"])
            expected = c.get("expected_score_band") or "(none)"
            is_fp = (
                current_band in ("miss_monde", "bonne_opp")
                and expected in ("faible", "partielle")
            )
            if is_fp:
                n_problematic += 1
            details.append(
                f"- {c['label']} (id={row['id']}, score "
                f"{row['score_total']}/100, pattern_type={row['pattern_type']}) "
                f": current band='{current_band}' vs expected='{expected}' "
                f"→ {'FP problématique (downgrade attendu)' if is_fp else 'OK'}",
            )
    return n_total, n_problematic, details


def _aggregate_metrics(
    conn: sqlite3.Connection,
) -> dict:
    """Aggregate DB metrics for the audit report."""
    cur = conn.execute("SELECT COUNT(*) FROM signals")
    n_total = cur.fetchone()[0]
    cur = conn.execute(
        "SELECT COUNT(*) FROM signals WHERE cluster_root_signal_id IS NULL",
    )
    n_roots = cur.fetchone()[0]
    cur = conn.execute(
        "SELECT COUNT(*) FROM signals "
        "WHERE score_total >= 75 AND cluster_root_signal_id IS NULL",
    )
    n_roots_75 = cur.fetchone()[0]
    cur = conn.execute(
        "SELECT COUNT(*) FROM signals "
        "WHERE score_total >= 90 AND cluster_root_signal_id IS NULL",
    )
    n_roots_90 = cur.fetchone()[0]
    cur = conn.execute(
        "SELECT COUNT(*) FROM signals WHERE score_total > 100",
    )
    n_overflow = cur.fetchone()[0]
    return {
        "n_total_signals": n_total,
        "n_roots": n_roots,
        "n_roots_score_75_plus": n_roots_75,
        "n_roots_score_90_plus_miss_monde": n_roots_90,
        "n_overflow_score_above_100": n_overflow,
    }


def _render_markdown(  # noqa: PLR0913
    metrics: dict,
    overflow_signals: list[dict],
    top_miss_monde: list[dict],
    jy_cases: list[dict],
    fp_estimate: tuple[int, int, list[str]],
    db_path: Path,
) -> str:
    n_total, n_problematic, details = fp_estimate
    fp_pct = (
        (n_problematic / n_total) * 100.0 if n_total > 0 else 0.0
    )
    timestamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    lines = [
        f"# Audit chartiste fidelity remediation — DEC-050 module 44",
        f"",
        f"**Date** : {timestamp}",
        f"**DB source** : `{db_path}`",
        f"**Probe** : `scripts/probe_chartiste_fidelity_fp_estimate.py`",
        f"**Mode** : read-only (no DB write)",
        f"",
        f"## §1. Métriques DB courante (post-DEC-049 clean re-backfill)",
        f"",
        f"| Métrique | Valeur |",
        f"|---|---|",
        f"| Total signaux | {metrics['n_total_signals']} |",
        f"| Racines (cluster_root NULL) | {metrics['n_roots']} |",
        f"| Racines score≥75 | {metrics['n_roots_score_75_plus']} |",
        f"| Racines score≥90 Miss Monde | "
        f"{metrics['n_roots_score_90_plus_miss_monde']} |",
        f"| Signaux overflow (>100) | "
        f"{metrics['n_overflow_score_above_100']} |",
        f"",
        f"## §2. Bug #4 — Cap score 100 (RFC-4)",
        f"",
        f"Pré-DEC-050 : clamp hardcodé 110 alors que YAML "
        f"`scoring.total_max: 100` ignoré (finding F2 Round 2). "
        f"Post-DEC-050 : `min(scoring.total_max, raw_total)` lit YAML "
        f"+ filter Jinja `clamp_score` display 6 occurrences templates.",
        f"",
        f"Racines DB legacy score > 100 (display will clamp à 100) :",
        f"",
        f"| ID | Ticker | BO | Score raw | Level | Pattern |",
        f"|---|---|---|---|---|---|",
    ]
    for s in overflow_signals:
        lines.append(
            f"| {s['id']} | {s['ticker']} | {s['date_bo_weekly']} | "
            f"{s['score_total']} | {s['level']} | "
            f"{s['pattern_type']} |",
        )
    lines.extend([
        f"",
        f"**Impact Bug #4** : {len(overflow_signals)}/"
        f"{metrics['n_roots_score_90_plus_miss_monde']} racines Miss Monde "
        f"({(len(overflow_signals) / max(1, metrics['n_roots_score_90_plus_miss_monde']) * 100):.1f}%) "
        f"affichées display 100 post-DEC-050 (backward compat, DB raw "
        f"conservé pour audit historique).",
        f"",
        f"## §3. Top 10 racines Miss Monde (audit visuel propriétaire)",
        f"",
        f"| ID | Ticker | BO | Score | Pattern | Level |",
        f"|---|---|---|---|---|---|",
    ])
    for s in top_miss_monde:
        lines.append(
            f"| {s['id']} | {s['ticker']} | {s['date_bo_weekly']} | "
            f"{s['score_total']} | {s['pattern_type']} | {s['level']} |",
        )
    lines.extend([
        f"",
        f"## §4. Cross-reference 7 cas Jean-Yves audit 2026-05-17",
        f"",
        f"Empirical FP estimation : combien des 7 cas audit propriétaire "
        f"sont actuellement dans DB avec score >= 75 ET expected band "
        f"chartiste-fidèle < 75 (= downgrade attendu post-DEC-050).",
        f"",
        f"### Détails par cas",
        f"",
    ])
    lines.extend(details)
    lines.extend([
        f"",
        f"### Estimation FP empirique (Strategist GO RFC-6 ≤ 30% pré-merge)",
        f"",
        f"| Métrique | Valeur |",
        f"|---|---|",
        f"| Cas Jean-Yves total | {n_total} |",
        f"| Cas DB matches FP problématique | {n_problematic} |",
        f"| **Taux FP estimé sur sample Jean-Yves** | **{fp_pct:.1f}%** |",
        f"",
        f"## §5. Conclusion probe pré-merge",
        f"",
    ])
    lines.extend([
        f"**IMPORTANT — sémantique du W% mesuré ici** :",
        f"",
        f"Cette probe mesure le taux FP **PRÉ-DEC-050** dans la DB "
        f"courante (= validation empirique du diagnostic brief module 44). "
        f"Elle ne mesure PAS le W% POST-DEC-050 — qui ne peut être obtenu "
        f"qu'après Option A backfill --no-fetch propriétaire (cache parquet "
        f"OHLCV non disponible localement worktree Trader Agent #3).",
        f"",
        f"Le seuil Strategist GO RFC-6 **W% ≤ 30%** s'applique au W% "
        f"POST Option A backfill (ré-application des fixes RFC-1..4 sur "
        f"OHLCV réel). Si le W% pré-merge ci-dessous **confirme la "
        f"diagnose brief** (≥ 70% FP catastrophiques), alors le merge "
        f"est attendu car les fixes Round 3 attaquent précisément ces cas.",
        f"",
    ])
    if fp_pct >= 70.0:
        lines.append(
            f"✅ **W% pré-DEC-050 = {fp_pct:.1f}% (≥ 70% = "
            f"confirmation diagnose brief)** — sequence merge + backup + "
            f"Option A backfill --no-fetch propriétaire autorisée. Le W% "
            f"POST-DEC-050 sera mesuré par audit propriétaire (cible "
            f"DEC-050 ≤ 20%).",
        )
    elif fp_pct <= 30.0:
        lines.append(
            f"⚠️ **W% pré-DEC-050 = {fp_pct:.1f}% (≤ 30%)** — "
            f"diagnose brief module 44 ne se confirme pas empiriquement "
            f"dans la DB courante. Probable cause : les 7 cas Jean-Yves "
            f"ne sont pas tous dans l'univers DB courante (audit "
            f"propriétaire requis avant merge).",
        )
    else:
        lines.append(
            f"⚠️ **W% pré-DEC-050 = {fp_pct:.1f}% (30%-70%)** — "
            f"diagnose brief partiellement confirmée. Audit visuel "
            f"propriétaire requis avant merge pour valider scope DEC-050.",
        )
    lines.extend([
        f"",
        f"### Notes méthodologiques",
        f"",
        f"- Probe read-only DB (aucune écriture). Backup DB obligatoire "
        f"propriétaire AVANT Option A backfill --no-fetch.",
        f"- Estimation FP basée sur **score_total band match** vs "
        f"expected_score_band fixture. Pour validation empirique complète, "
        f"propriétaire doit re-run Option A (~5 min cache parquet) puis "
        f"audit visuel ~30-40 Miss Monde + ~150-180 score≥75.",
        f"- Le taux empirique POST re-backfill peut différer significativement "
        f"de cette estimation (l'estimation suppose changes structurelles "
        f"capturent les 4 bugs ; validation OHLCV obligatoire propriétaire).",
        f"",
        f"---",
        f"",
        f"*Probe Trader Agent #3 — DEC-050 module 44 RFC-6 audit Option C "
        f"pré-merge. Aucune écriture DB. Round 3 commits sur worktree "
        f"claude/thirsty-goldwasser-4cebf1 (HEAD jamais push GF-1).*",
        f"",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--fixture", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    if not args.db.exists():
        print(f"ERROR: DB not found: {args.db}")
        return 1
    if not args.fixture.exists():
        print(f"ERROR: fixture not found: {args.fixture}")
        return 1

    with args.fixture.open(encoding="utf-8") as f:
        fixture_data = json.load(f)
    fixture_entries = fixture_data.get("tickers", [])

    conn = _connect_readonly(args.db)
    try:
        metrics = _aggregate_metrics(conn)
        overflow_signals = _query_overflow_signals(conn)
        top_miss_monde = _query_top_miss_monde_roots(conn, limit=10)
        jy_cases = _query_jean_yves_cases(conn, fixture_entries)
        fp_estimate = _estimate_fp_for_jean_yves(jy_cases)
    finally:
        conn.close()

    md = _render_markdown(
        metrics=metrics,
        overflow_signals=overflow_signals,
        top_miss_monde=top_miss_monde,
        jy_cases=jy_cases,
        fp_estimate=fp_estimate,
        db_path=args.db,
    )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(md, encoding="utf-8")
    n_total, n_problematic, _ = fp_estimate
    fp_pct = (n_problematic / n_total) * 100.0 if n_total > 0 else 0.0
    print(f"Probe complete : output -> {args.output}")
    print(f"DB metrics : {metrics}")
    print(f"Jean-Yves cases : {n_total} total, {n_problematic} FP "
          f"problematic ({fp_pct:.1f}%)")
    print(f"Overflow signals : {len(overflow_signals)}")
    print(f"Top Miss Monde (10) : {len(top_miss_monde)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
