"""Cluster temporel deduplication helper — module 43 / DEC-049.

source: brief module 43 v1.0 (RFC-1 Option C hybride : online during
backfill + bonus post-process script standalone).

Convention LSL : 1 trade par BO confirmé, N-1 signaux consécutifs =
follow-throughs algorithmiques (pas re-entrées). Réduit le bruit
dashboard (~99% attendu : 8956 signaux → ~50-80 racines empirique).

Two consumers:

* :func:`compute_cluster_root_id` — pure function called inline from
  ``scripts/backfill_signals_historical.py`` (online path) AND from
  ``scripts/dedup_clusters_temporel.py`` (post-process recompute path).
* :func:`recompute_all_cluster_roots` — batch helper used by the
  standalone post-process script (RFC-1 hybride bonus).

RFC-4 algorithm precision (Round 2 acquittement) :

* Window = ``[bo_date - window_weeks, bo_date)`` semi-open — a signal
  is never its own root.
* Filter ``cluster_root_signal_id IS NULL`` — depth-1 flat chain
  (a follow-up cannot itself be a follow-up of another follow-up).
* Tie-breaker : ``ORDER BY date_bo_weekly DESC, id ASC LIMIT 1``
  (most recent root in window ; if same date, earliest id wins
  deterministically — RFC-4 ajustement Round 3 ``id ASC`` au lieu de
  ``id DESC`` pour stabilité cross-runs où l'ordre d'insertion peut
  varier).
"""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING

import pandas as pd

if TYPE_CHECKING:
    from trader_bot.state.persistence import PersistenceStore


def compute_cluster_root_id(
    store: PersistenceStore,
    *,
    ticker: str,
    bo_date: pd.Timestamp | str,
    pattern_type: str | None,
    window_weeks_by_pattern: dict[str, int],
    enabled: bool = True,
) -> int | None:
    """Resolve the cluster root signal_id for a candidate (ticker, bo_date).

    Returns the ``signal_id`` of the most recent root signal within the
    adaptive window for the candidate's ``pattern_type`` ; returns
    ``None`` if no root exists in the window (the candidate is itself a
    new root) or if ``enabled`` is False (legacy behavior, all signals
    are roots).

    Args:
        store: open :class:`PersistenceStore` (DB connection reused).
        ticker: yfinance symbol — restricts cluster lookup to same ticker.
        bo_date: candidate breakout date (``pd.Timestamp`` or ISO str).
        pattern_type: ``"TA"`` / ``"TB"`` / ``"AMBIGUOUS"`` / ``None``
            (signaux pré-DEC-047) — selects the adaptive window.
        window_weeks_by_pattern: YAML mapping
            ``charter_v2_lsl.cluster_dedup.window_weeks_by_pattern_type``.
            Must contain key ``"default"`` as final fallback.
        enabled: master toggle (YAML ``cluster_dedup.enabled``).
            When False, returns None — legacy behavior all roots.

    Returns:
        ``signal_id`` (int) of the parent root, or ``None`` if no
        cluster match (this signal will itself become a root).
    """
    if not enabled:
        return None

    # Resolve adaptive window — pattern_type may be None for legacy
    # signaux pré-DEC-047, fallback "default" key.
    window_weeks = window_weeks_by_pattern.get(
        pattern_type or "default",
        window_weeks_by_pattern.get("default", 8),
    )

    # Normalise bo_date to ISO string for SQL comparison (SQLite stores
    # date_bo_weekly as TEXT ISO YYYY-MM-DD).
    bo_ts = pd.Timestamp(bo_date)
    bo_iso = bo_ts.strftime("%Y-%m-%d")
    window_start_iso = (
        bo_ts - timedelta(weeks=window_weeks)
    ).strftime("%Y-%m-%d")

    # RFC-4 — semi-open window [start, bo) + cluster_root_signal_id
    # IS NULL filter (depth-1 chain) + deterministic tie-breaker.
    conn = store._ensure_open()
    row = conn.execute(
        "SELECT id FROM signals "
        "WHERE ticker = ? "
        "AND cluster_root_signal_id IS NULL "
        "AND date_bo_weekly >= ? "
        "AND date_bo_weekly < ? "
        "ORDER BY date_bo_weekly DESC, id ASC LIMIT 1",
        (ticker, window_start_iso, bo_iso),
    ).fetchone()
    return int(row[0]) if row else None


def recompute_all_cluster_roots(
    store: PersistenceStore,
    *,
    window_weeks_by_pattern: dict[str, int],
    enabled: bool = True,
    dry_run: bool = False,
) -> dict[str, int]:
    """Post-process recompute pass — RFC-1 Option C hybride bonus path.

    Walks every (ticker, signal) ordered by ``(ticker, date_bo_weekly
    ASC, id ASC)``, sets ``cluster_root_signal_id = None`` initially
    (so each row is eligible as a root for subsequent rows), then re-
    derives the cluster pointer via :func:`compute_cluster_root_id`.

    Used by ``scripts/dedup_clusters_temporel.py`` to retro-fit existing
    DBs without a full backfill re-run (window tuning, signals legacy
    pré-DEC-049 where cluster_root_signal_id IS NULL by default).

    Args:
        store: open :class:`PersistenceStore`.
        window_weeks_by_pattern: YAML adaptive window mapping.
        enabled: master toggle.
        dry_run: if True, computes UPDATE counts but does not commit.

    Returns:
        Dict ``{"updated": N, "roots": R, "followups": F}`` —
        N rows whose pointer changed, R kept as roots, F marked as
        follow-ups after recompute.
    """
    conn = store._ensure_open()
    if not enabled:
        # Toggle off : reset all to roots (legacy behavior).
        with conn:
            cur = conn.execute(
                "UPDATE signals SET cluster_root_signal_id = NULL "
                "WHERE cluster_root_signal_id IS NOT NULL",
            )
            return {
                "updated": int(cur.rowcount or 0), "roots": 0, "followups": 0,
            }

    # Step 1: reset every cluster_root_signal_id to NULL so each row is
    # eligible as a root for the next ones (avoid sticky stale pointers).
    with conn:
        conn.execute(
            "UPDATE signals SET cluster_root_signal_id = NULL",
        )

    # Step 2: walk signals ordered (ticker, date_bo_weekly ASC, id ASC)
    # and compute the root pointer for each.
    rows = conn.execute(
        "SELECT id, ticker, date_bo_weekly, pattern_type FROM signals "
        "ORDER BY ticker ASC, date_bo_weekly ASC, id ASC",
    ).fetchall()

    updated = roots = followups = 0
    for row in rows:
        signal_id, ticker, bo_weekly, pattern_type = row
        root_id = compute_cluster_root_id(
            store, ticker=ticker, bo_date=bo_weekly,
            pattern_type=pattern_type,
            window_weeks_by_pattern=window_weeks_by_pattern,
            enabled=True,
        )
        if root_id is None:
            roots += 1
            continue
        # Follow-up : write the pointer.
        followups += 1
        if not dry_run:
            with conn:
                conn.execute(
                    "UPDATE signals SET cluster_root_signal_id = ? "
                    "WHERE id = ?",
                    (root_id, int(signal_id)),
                )
            updated += 1
        else:
            updated += 1

    return {"updated": updated, "roots": roots, "followups": followups}


__all__ = [
    "compute_cluster_root_id",
    "recompute_all_cluster_roots",
]
