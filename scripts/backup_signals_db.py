"""Backup ``data/state.db`` before backfill re-run.

DEC-046 module 41 / RFC-5 — timestamped, idempotent (refuses to
overwrite existing destination), validates ``schema_version`` and
``count_signals()`` before/after to confirm the copy is intact.

Usage :

    python scripts/backup_signals_db.py --source data/state.db
    # -> data/state.db.backup_v2.0_YYYYMMDD_HHMMSS

    python scripts/backup_signals_db.py --source data/state.db \
        --destination data/state.db.backup_pre_module41
"""

from __future__ import annotations

import argparse
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from trader_bot.state.persistence import PersistenceStore  # noqa: E402
from trader_bot.utils.logging import configure_logging, logger  # noqa: E402


def _probe(db_path: Path) -> dict:
    """Return ``{schema_version, count_signals}`` for the given DB."""
    store = PersistenceStore(db_path, operating_mode="BACKTEST")
    try:
        return {
            "schema_version": store.get_schema_version(),
            "count_signals": store.count_signals(),
        }
    finally:
        store.close()


def backup_db(
    source: Path,
    *,
    destination: Path | None = None,
    suffix: str = "backup_v2.0",
) -> Path:
    """Copy ``source`` to a timestamped backup destination.

    Raises:
        FileNotFoundError: when ``source`` is missing.
        FileExistsError: when ``destination`` already exists
            (idempotent safety — refuses to overwrite).
    """
    if not source.is_file():
        msg = f"Source DB not found: {source}"
        raise FileNotFoundError(msg)
    if destination is None:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        destination = source.with_name(f"{source.name}.{suffix}_{stamp}")
    if destination.exists():
        msg = f"Destination already exists, refusing overwrite: {destination}"
        raise FileExistsError(msg)

    source_probe = _probe(source)
    logger.info(
        "Source probe: schema_version={} count_signals={}",
        source_probe["schema_version"], source_probe["count_signals"],
    )
    shutil.copy2(source, destination)
    # Also copy the WAL companion files if present (SQLite WAL mode).
    for ext in ("-wal", "-shm"):
        sibling = source.with_name(source.name + ext)
        if sibling.is_file():
            shutil.copy2(sibling, destination.with_name(
                destination.name + ext,
            ))
    dest_probe = _probe(destination)
    logger.info(
        "Destination probe: schema_version={} count_signals={}",
        dest_probe["schema_version"], dest_probe["count_signals"],
    )
    if source_probe != dest_probe:
        msg = (
            f"Backup integrity check failed: source={source_probe} "
            f"vs destination={dest_probe}"
        )
        raise RuntimeError(msg)
    logger.info("Backup OK -> {}", destination)
    return destination


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source", default="data/state.db",
        help="Source SQLite DB path",
    )
    parser.add_argument(
        "--destination", default=None,
        help="Override destination (default: <source>.backup_v2.0_<ts>)",
    )
    parser.add_argument(
        "--suffix", default="backup_v2.0",
        help="Suffix used when destination is auto-generated.",
    )
    args = parser.parse_args()

    configure_logging(level="INFO")
    source = Path(args.source)
    destination = Path(args.destination) if args.destination else None
    try:
        out = backup_db(source, destination=destination, suffix=args.suffix)
    except FileNotFoundError as err:
        logger.error("{}", err)
        return 1
    except FileExistsError as err:
        logger.error("{}", err)
        return 2
    except RuntimeError as err:
        logger.error("{}", err)
        return 3
    logger.info("Backup written: {}", out)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
