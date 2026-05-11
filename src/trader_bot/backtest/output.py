"""Backtest output serialisation — Phase 3b module 12.

Implements ``serialize_result(result, config, output_dir) -> SerializeReport``
per ``docs/briefs/brief_backtest_output_v1_0.md`` + v1.1 lock L1-L3.

Conventions (Phase 3b):

* **Pure functional** — no class, no global state, no logging side
  effects other than the loguru calls inherited from upstream.
* **Atomic** writes — each file is written to a ``.<name>.tmp`` then
  renamed atomically. A crash mid-serialise leaves no half-written
  final file (the ``.tmp`` may remain).
* **Lossless** — every ``TradeRecord`` and ``TradeEvent`` from
  ``BacktestResult`` is serialised verbatim via
  :func:`trade_log.serialize_record_jsonl` /
  :func:`trade_log.serialize_event_jsonl` (audit N+3 DEC-002
  conventions: ``date`` → ISO, enums → ``.name``, NaN → null,
  nested dataclasses → JSON objects).

Locks v1.1 acquittés:

* **L1**: signature 3 args ``(result, config, output_dir)`` —
  ``BacktestConfig`` accepté explicitement (BacktestResult ne porte
  pas la config, interdit §9 v1.0 verrouille les 4 dataclasses
  existantes).
* **L2**: ``config.model_dump(mode='json')`` (Pydantic v2 API, vs
  ``asdict`` qui raise sur BaseModel). Coerce automatiquement
  Path/datetime/date/Enum en str/iso/name.
* **L3**: ``SerializeReport`` est la 5ème dataclass de
  ``backtest/types.py`` (commit ``92f6c87``).

Files produced (relative to ``output_dir``):

* ``records.jsonl`` — 1 ``TradeRecord`` per line, lossless.
* ``events.jsonl`` — 1 ``TradeEvent`` per line, lossless.
* ``metadata.json`` — ``BacktestMetadata`` dumped as a JSON object
  (indent=2 for readability).
* ``config.yaml`` — ``BacktestConfig`` dumped as YAML (indent=2,
  sort_keys=False — preserves declaration order).
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
from collections.abc import Iterable
from datetime import date, datetime
from pathlib import Path
from typing import Any

import yaml

from trader_bot.backtest.types import (
    BacktestConfig,
    BacktestResult,
    SerializeReport,
)
from trader_bot.strategy.trade_log import (
    serialize_event_jsonl,
    serialize_record_jsonl,
)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def serialize_result(
    result: BacktestResult,
    config: BacktestConfig,
    output_dir: Path,
) -> SerializeReport:
    """Serialize a :class:`BacktestResult` + :class:`BacktestConfig` to disk.

    Produces 4 files under ``output_dir`` atomically (write-temp-then-rename):

    * ``records.jsonl`` — one ``TradeRecord`` per line.
    * ``events.jsonl`` — one ``TradeEvent`` per line.
    * ``metadata.json`` — ``BacktestMetadata`` as JSON object (indent=2).
    * ``config.yaml`` — ``BacktestConfig`` dumped as YAML.

    Args:
        result: The :class:`BacktestResult` produced by ``run_backtest``.
        config: The :class:`BacktestConfig` used for the run (passed
            explicitly because ``BacktestResult`` does not carry it —
            v1.1 lock L1).
        output_dir: Path where the 4 files will be written. Created
            recursively if missing (``mkdir(parents=True, exist_ok=True)``).

    Returns:
        :class:`SerializeReport` with absolute paths, byte counts,
        record/event counts, and SHA256 digests of the 4 files.

    Raises:
        OSError: If ``output_dir`` cannot be created or written to.
        TypeError: If a record/event/config field is not JSON-serialisable
            (defensive — should not happen if upstream contracts are
            respected).
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    records_path = output_dir / "records.jsonl"
    events_path = output_dir / "events.jsonl"
    metadata_path = output_dir / "metadata.json"
    config_path = output_dir / "config.yaml"

    _write_atomic_jsonl(
        records_path,
        (serialize_record_jsonl(rec) for rec in result.records),
    )
    _write_atomic_jsonl(
        events_path,
        (serialize_event_jsonl(evt) for evt in result.events),
    )
    _write_atomic_json(metadata_path, _metadata_to_json_dict(result.metadata))
    # `strategy.raw` is excluded from the YAML dump: it is a redundant
    # snapshot of the original YAML payload (cohérent
    # `strategy.config.load_strategy_config`) which Pydantic v2's JSON
    # serialiser flags as containing a circular reference (shared
    # sub-dict references in the loaded YAML). All semantic information
    # lives in the typed fields already; the `raw` snapshot is for
    # internal diagnostics only and does not need to round-trip.
    config_dict = config.model_dump(mode="json", exclude={"strategy": {"raw"}})
    _write_atomic_yaml(config_path, config_dict)

    records_sha = _sha256_file(records_path)
    events_sha = _sha256_file(events_path)
    metadata_sha = _sha256_file(metadata_path)
    config_sha = _sha256_file(config_path)

    bytes_written = (
        records_path.stat().st_size
        + events_path.stat().st_size
        + metadata_path.stat().st_size
        + config_path.stat().st_size
    )

    return SerializeReport(
        output_dir=output_dir,
        records_path=records_path,
        events_path=events_path,
        metadata_path=metadata_path,
        config_path=config_path,
        n_records=len(result.records),
        n_events=len(result.events),
        bytes_written=bytes_written,
        records_sha256=records_sha,
        events_sha256=events_sha,
        metadata_sha256=metadata_sha,
        config_sha256=config_sha,
    )


# ---------------------------------------------------------------------------
# Atomic writers (write-temp-then-rename, v1.0 §3.2 + OUT-Q2 lock)
# ---------------------------------------------------------------------------
def _write_atomic_jsonl(target: Path, lines: Iterable[str]) -> None:
    """Write an iterable of JSONL strings atomically.

    Each line is suffixed with ``'\\n'`` (the upstream serialisers
    return lines WITHOUT trailing newline per trade_log convention,
    cf. audit N+3 DEC-002 docstring).
    """
    tmp = target.with_name(f".{target.name}.tmp")
    with tmp.open("w", encoding="utf-8", newline="\n") as fh:
        for line in lines:
            fh.write(line)
            fh.write("\n")
    tmp.replace(target)  # atomic on POSIX + Windows (since Python 3.3)


def _write_atomic_json(target: Path, payload: dict[str, Any]) -> None:
    """Write a JSON object atomically (indent=2 for readability)."""
    tmp = target.with_name(f".{target.name}.tmp")
    text = json.dumps(payload, indent=2, sort_keys=False, default=_json_default)
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(target)


def _write_atomic_yaml(target: Path, payload: dict[str, Any]) -> None:
    """Write a YAML object atomically (indent=2, sort_keys=False)."""
    tmp = target.with_name(f".{target.name}.tmp")
    text = yaml.safe_dump(payload, indent=2, sort_keys=False, allow_unicode=True)
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(target)


# ---------------------------------------------------------------------------
# Helpers — metadata → JSON dict
# ---------------------------------------------------------------------------
def _metadata_to_json_dict(metadata: Any) -> dict[str, Any]:
    """Convert ``BacktestMetadata`` (frozen dataclass) to a JSON-native dict.

    ``date`` / ``datetime`` fields are converted to ISO-8601 strings
    via :func:`_json_default` during ``json.dumps``.
    """
    return dataclasses.asdict(metadata)


def _json_default(value: Any) -> Any:
    """Fallback encoder for non-JSON-native types used by metadata."""
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Path):
        return str(value)
    msg = f"Object of type {type(value).__name__} is not JSON-serialisable"
    raise TypeError(msg)


# ---------------------------------------------------------------------------
# SHA256 helper
# ---------------------------------------------------------------------------
def _sha256_file(path: Path) -> str:
    """Return the SHA256 hex digest of ``path``'s bytes."""
    hasher = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


__all__ = ["serialize_result"]
