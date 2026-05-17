"""Post-process recompute cluster_root_signal_id — module 43 / DEC-049.

source: brief module 43 v1.0 + RFC-1 Option C hybride (bonus path
standalone).

Use case : the dashboard shows 8956 signaux post-module 42-bis but
``cluster_root_signal_id`` is NULL for every row (legacy DB pré-DEC-049).
This script walks the existing rows and writes the cluster pointer
in place without re-running the full backfill (~2-3h yfinance).

It is also useful to recalibrate the adaptive window (e.g. tune TB
8 -> 10 weeks) without re-running scoring.

Usage::

    # Recompute on data/state.db using the default YAML window
    python scripts/dedup_clusters_temporel.py --db data/state.db

    # Dry-run (compute counts but do not commit)
    python scripts/dedup_clusters_temporel.py --db data/state.db --dry-run

    # Custom YAML (test a different window)
    python scripts/dedup_clusters_temporel.py --db data/state.db \
        --config configs/strategy_shl_us_v2.0.yaml

Output (stdout) ::

    [dedup_clusters] DB: data/state.db
    [dedup_clusters] window: {'TB': 8, 'TA': 16, 'AMBIGUOUS': 8, 'default': 8}
    [dedup_clusters] enabled: True
    [dedup_clusters] dry_run: False
    [dedup_clusters] updated=8898 roots=58 followups=8898

Backup strongly recommended before non-dry-run (the script overwrites
every cluster_root_signal_id including non-NULL values).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from trader_bot.state.cluster_dedup import (  # noqa: E402
    recompute_all_cluster_roots,
)
from trader_bot.state.persistence import PersistenceStore  # noqa: E402
from trader_bot.strategy.config import load_strategy_config  # noqa: E402

V2_YAML = ROOT / "configs" / "strategy_shl_us_v2.0.yaml"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--db", required=True,
        help="Path to the SQLite signals DB (e.g. data/state.db).",
    )
    parser.add_argument(
        "--config", default=str(V2_YAML),
        help="Strategy YAML (defaults to configs/strategy_shl_us_v2.0.yaml).",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Compute counts without committing UPDATEs.",
    )
    parser.add_argument(
        "--mode", default="BACKTEST",
        choices=("BACKTEST", "PAPER_TRADING"),
        help="PersistenceStore operating_mode (default BACKTEST).",
    )
    args = parser.parse_args()

    db_path = Path(args.db)
    if not db_path.is_file():
        sys.stderr.write(f"ERROR: DB not found: {db_path}\n")
        return 2

    config = load_strategy_config(args.config)
    cluster_cfg = config.charter_v2_lsl.cluster_dedup
    window = dict(cluster_cfg.window_weeks_by_pattern_type)
    enabled = bool(cluster_cfg.enabled)

    print(f"[dedup_clusters] DB: {db_path}")
    print(f"[dedup_clusters] window: {window}")
    print(f"[dedup_clusters] enabled: {enabled}")
    print(f"[dedup_clusters] dry_run: {args.dry_run}")

    store = PersistenceStore(db_path, operating_mode=args.mode)
    try:
        result = recompute_all_cluster_roots(
            store,
            window_weeks_by_pattern=window,
            enabled=enabled,
            dry_run=args.dry_run,
        )
    finally:
        store.close()

    print(
        "[dedup_clusters] updated={} roots={} followups={}".format(
            result["updated"], result["roots"], result["followups"],
        ),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
