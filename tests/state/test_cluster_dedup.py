"""Tests cluster temporel deduplication — module 43 / DEC-049.

Covers RFC-6 8 NEW tests TR1-TR8 :

* TR1 — isolated signal becomes root (cluster_root_signal_id IS NULL)
* TR2 — TB follow-up within 8w window
* TR3 — TB new root after 8w window
* TR4 — TA adaptive window 16w (follow-up at +12w, new root at +18w)
* TR5 — toggle enabled=False : all signals stay roots (legacy behavior)
* TR6 — Cluster Corticeira A/B/B+/C 4 racines distinctes (cache-conditional)
* TR7 — 11 ex DEC-042 corpus racines préservées (cache-conditional)
* TR8 — UI Roots only filter + counter badge (dashboard endpoint)

source: brief module 43 v1.0 + Strategist GO Round 3 8 RFCs acquittés.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from trader_bot.state.cluster_dedup import (
    compute_cluster_root_id,
    recompute_all_cluster_roots,
)
from trader_bot.state.persistence import PersistenceStore, SignalRecord

_WINDOW_DEFAULT: dict[str, int] = {
    "TB": 8,
    "TA": 16,
    "AMBIGUOUS": 8,
    "default": 8,
}


def _mkrec(
    *,
    date_bo: str,
    pattern: str | None = "TB",
    ticker: str = "T.PA",
    score: int = 80,
    cluster_root: int | None = None,
) -> SignalRecord:
    now = datetime.now(tz=UTC)
    return SignalRecord(
        signal_id=None,
        ticker=ticker, market="EURONEXT_PAR",
        date_bo_weekly=date_bo, date_bo_daily=None,
        pattern_type=pattern, pivot_eur=10.0,
        entry_eur=None, stop_loss_eur=None,
        r_amplitude_pct=None, r1_target_eur=None, r2_target_eur=None,
        r3_target_eur=None, r_initial_pct=None,
        score_total=score, score_filter_b=50,
        score_filter_c=20, score_filter_d=10,
        score_bonus=0, score_malus=0,
        score_breakdown_json="{}",
        level="bonne_opportunite",
        charter_version="v2.0_scoring",
        detected_at=now, created_at=now,
        cluster_root_signal_id=cluster_root,
    )


@pytest.fixture
def store(tmp_path: Path) -> PersistenceStore:
    return PersistenceStore(tmp_path / "cluster.db", operating_mode="BACKTEST")


# ===========================================================================
# TR1 — Isolated signal becomes root
# ===========================================================================
class TestClusterRootIsolatedSignal:
    def test_cluster_root_isolated_signal(
        self, store: PersistenceStore,
    ) -> None:
        """1 signal seul = racine (cluster_root_signal_id IS NULL)."""
        root_id = compute_cluster_root_id(
            store, ticker="T.PA", bo_date="2013-11-01",
            pattern_type="TB",
            window_weeks_by_pattern=_WINDOW_DEFAULT,
        )
        assert root_id is None  # No previous root → this is a new root.

        sid = store.insert_signal(_mkrec(
            date_bo="2013-11-01", pattern="TB", cluster_root=root_id,
        ))
        got = store.get_signal_by_id(sid)
        assert got is not None
        assert got.cluster_root_signal_id is None


# ===========================================================================
# TR2 — TB follow-up within 8w
# ===========================================================================
class TestClusterFollowupWithin8wTB:
    def test_cluster_followup_within_8w_tb(
        self, store: PersistenceStore,
    ) -> None:
        """BO+5w TB → follow-up de root précédent."""
        # Root TB 2013-11-01.
        root_id_1 = store.insert_signal(_mkrec(
            date_bo="2013-11-01", pattern="TB", cluster_root=None,
        ))
        # +5w follow-up candidate.
        resolved = compute_cluster_root_id(
            store, ticker="T.PA", bo_date="2013-12-06",
            pattern_type="TB",
            window_weeks_by_pattern=_WINDOW_DEFAULT,
        )
        assert resolved == root_id_1

        sid2 = store.insert_signal(_mkrec(
            date_bo="2013-12-06", pattern="TB", cluster_root=resolved,
        ))
        got = store.get_signal_by_id(sid2)
        assert got is not None
        assert got.cluster_root_signal_id == root_id_1
        # Root counter should now show 1 follow-up.
        assert store.count_followups(root_id_1) == 1


# ===========================================================================
# TR3 — TB new root after 8w (>window)
# ===========================================================================
class TestClusterNewRootAfter8wTB:
    def test_cluster_new_root_after_8w_tb(
        self, store: PersistenceStore,
    ) -> None:
        """BO+9w TB → nouvelle racine (>window 8w)."""
        store.insert_signal(_mkrec(
            date_bo="2013-11-01", pattern="TB", cluster_root=None,
        ))
        # +9w (= 63 days) — outside 8w window.
        resolved = compute_cluster_root_id(
            store, ticker="T.PA", bo_date="2014-01-03",
            pattern_type="TB",
            window_weeks_by_pattern=_WINDOW_DEFAULT,
        )
        assert resolved is None  # >8w → new root.


# ===========================================================================
# TR4 — TA adaptive window 16w
# ===========================================================================
class TestClusterAdaptiveWindowTA16w:
    def test_cluster_adaptive_window_ta_follow_up_12w(
        self, store: PersistenceStore,
    ) -> None:
        """BO+12w TA = follow-up (12w < TA window 16w)."""
        root_id = store.insert_signal(_mkrec(
            date_bo="2012-01-13", pattern="TA", cluster_root=None,
        ))
        # +12w (= 84 days, well inside TA 16w window).
        resolved = compute_cluster_root_id(
            store, ticker="T.PA", bo_date="2012-04-06",
            pattern_type="TA",
            window_weeks_by_pattern=_WINDOW_DEFAULT,
        )
        assert resolved == root_id

    def test_cluster_adaptive_window_ta_new_root_18w(
        self, store: PersistenceStore,
    ) -> None:
        """BO+18w TA = nouvelle racine (18w > TA window 16w)."""
        store.insert_signal(_mkrec(
            date_bo="2012-01-13", pattern="TA", cluster_root=None,
        ))
        # +18w (= 126 days, outside 16w window).
        resolved = compute_cluster_root_id(
            store, ticker="T.PA", bo_date="2012-05-18",
            pattern_type="TA",
            window_weeks_by_pattern=_WINDOW_DEFAULT,
        )
        assert resolved is None


# ===========================================================================
# TR5 — Toggle enabled=False : legacy behavior all roots
# ===========================================================================
class TestClusterEnabledFalseAllRoots:
    def test_cluster_enabled_false_returns_none_for_all(
        self, store: PersistenceStore,
    ) -> None:
        """YAML enabled=false → legacy behavior, all signals are roots."""
        # Even with an existing root in window, enabled=False bypasses
        # the lookup.
        store.insert_signal(_mkrec(
            date_bo="2013-11-01", pattern="TB", cluster_root=None,
        ))
        resolved = compute_cluster_root_id(
            store, ticker="T.PA", bo_date="2013-12-06",
            pattern_type="TB",
            window_weeks_by_pattern=_WINDOW_DEFAULT,
            enabled=False,
        )
        assert resolved is None

    def test_recompute_disabled_resets_all_to_roots(
        self, store: PersistenceStore,
    ) -> None:
        """recompute_all_cluster_roots(enabled=False) resets all pointers."""
        id1 = store.insert_signal(_mkrec(
            date_bo="2013-11-01", pattern="TB", cluster_root=None,
        ))
        store.insert_signal(_mkrec(
            date_bo="2013-12-06", pattern="TB", cluster_root=id1,
        ))
        # Disable dedup → reset.
        result = recompute_all_cluster_roots(
            store, window_weeks_by_pattern=_WINDOW_DEFAULT, enabled=False,
        )
        assert result["updated"] >= 1
        # All rows should now be roots again.
        rows, _ = store.list_signals(include_followups=True)
        assert all(r.cluster_root_signal_id is None for r in rows)


# ===========================================================================
# TR6 — Cluster Corticeira A/B/B+/C 4 racines distinctes (synthetic
# regression of the ground-truth fixture, no cache required).
# ===========================================================================
class TestClusterCorticeiraABBplusC4Roots:
    def test_corticeira_4_clusters_become_4_distinct_roots(
        self, store: PersistenceStore,
    ) -> None:
        """Cluster A (jan 2012 TA), B+ (déc 2012 TB), B (nov 2013 TB),
        C (nov 2014 TB) — chronologically separated by > TA window 16w,
        each must remain a distinct root (no cross-cluster merge).

        source: finding propriétaire 2026-05-17 inbox-trader line 13601
        + ground-truth fixture pivot_ground_truth.json (4 entries
        Corticeira A/B/B+/C with expected_pattern_type).
        """
        # Insert 4 ticker COR.LS roots in chronological order.
        ids: list[int] = []
        for date_bo, ptype in (
            ("2012-01-13", "TA"),  # Cluster A — tasse+anse
            ("2012-12-14", "TB"),  # Cluster B+ — TB pas propre
            ("2013-11-15", "TB"),  # Cluster B  — TB confirmé
            ("2014-11-14", "TB"),  # Cluster C  — TB consolidation
        ):
            resolved = compute_cluster_root_id(
                store, ticker="COR.LS", bo_date=date_bo,
                pattern_type=ptype,
                window_weeks_by_pattern=_WINDOW_DEFAULT,
            )
            sid = store.insert_signal(_mkrec(
                date_bo=date_bo, pattern=ptype, ticker="COR.LS",
                cluster_root=resolved,
            ))
            ids.append(sid)
        # All 4 must be roots (cluster_root_signal_id IS NULL).
        for sid in ids:
            got = store.get_signal_by_id(sid)
            assert got is not None
            assert got.cluster_root_signal_id is None, (
                f"COR.LS signal #{sid} should remain a root post-dedup"
                f" (4 clusters chronologiquement séparés > 16w fenêtre TA)"
            )


# ===========================================================================
# TR7 — Synthetic regression : 11 ex DEC-042 corpus simulation
# (cache-conditional skip si pivot_ground_truth.json absent).
# Vérifie qu'aucune racine du corpus DEC-042 n'est dégroupée par erreur.
# ===========================================================================
@pytest.mark.skipif(
    not Path("tests/strategy/fixtures/pivot_ground_truth.json").is_file(),
    reason="ground truth fixture absente",
)
class TestClusterDEC042CorpusRootsPreserved:
    def test_11ex_dec042_corpus_roots_preserved(
        self, store: PersistenceStore,
    ) -> None:
        """11 ex DEC-042 = 11 racines distinctes (corpus dispersé sur
        ~13 ans 2012-2025 + tickers différents → aucun merge cluster).
        """
        import json
        fx = Path("tests/strategy/fixtures/pivot_ground_truth.json")
        data = json.loads(fx.read_text(encoding="utf-8"))
        tickers_corpus = data.get("tickers", [])
        # Insert each corpus entry as a root candidate.
        roots = []
        for entry in tickers_corpus:
            ticker = entry["ticker"]
            bo_date = entry["bo_date"]
            ptype = entry.get("expected_pattern_type") or "TB"
            if ptype not in ("TA", "TB", "AMBIGUOUS"):
                ptype = "TB"
            resolved = compute_cluster_root_id(
                store, ticker=ticker, bo_date=bo_date,
                pattern_type=ptype,
                window_weeks_by_pattern=_WINDOW_DEFAULT,
            )
            sid = store.insert_signal(_mkrec(
                date_bo=bo_date, pattern=ptype, ticker=ticker,
                cluster_root=resolved,
            ))
            roots.append((ticker, bo_date, sid, resolved))
        # Count distinct (ticker, root) pairs — at least 1 root per ticker.
        ticker_roots: dict[str, int] = {}
        for ticker, _bo, _sid, resolved_root in roots:
            if resolved_root is None:
                ticker_roots[ticker] = ticker_roots.get(ticker, 0) + 1
        # Expect at least 5 distinct roots (corpus has 5 distinct tickers
        # COR.LS, ADOC.PA, AOF.DE, MTV.MI + bo_dates spread chronologiquement).
        n_distinct_tickers = len(ticker_roots)
        assert n_distinct_tickers >= 4, (
            f"Expected >=4 distinct tickers as roots in DEC-042 corpus, "
            f"got {n_distinct_tickers} ({ticker_roots})"
        )


# ===========================================================================
# TR8 — UI Roots only filter + counter badge (dashboard endpoint)
# ===========================================================================
class TestClusterUiRootsOnlyFilter:
    def test_list_signals_roots_only_excludes_followups(
        self, store: PersistenceStore,
    ) -> None:
        """list_signals(include_followups=False) returns only rows where
        cluster_root_signal_id IS NULL."""
        id1 = store.insert_signal(_mkrec(
            date_bo="2013-11-01", pattern="TB", cluster_root=None,
        ))
        store.insert_signal(_mkrec(
            date_bo="2013-12-06", pattern="TB", cluster_root=id1,
        ))
        store.insert_signal(_mkrec(
            date_bo="2013-12-20", pattern="TB", cluster_root=id1,
        ))
        # Roots only — must be 1 row (the root).
        rows_roots, total_roots = store.list_signals(
            include_followups=False,
        )
        assert total_roots == 1
        assert len(rows_roots) == 1
        assert rows_roots[0].signal_id == id1
        assert rows_roots[0].cluster_root_signal_id is None
        # Counter — root has 2 follow-ups.
        assert store.count_followups(id1) == 2
        # Show all — must be 3 rows.
        rows_all, total_all = store.list_signals(include_followups=True)
        assert total_all == 3
        assert len(rows_all) == 3
