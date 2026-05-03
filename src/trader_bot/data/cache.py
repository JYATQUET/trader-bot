"""Local OHLCV cache (parquet).

Layout::

    cache/
    └── ohlcv/
        └── {frequency}/                  # daily | weekly
            ├── {TICKER}.parquet          # raw OHLCV
            ├── {TICKER}.actions.parquet  # splits + dividends (optional)
            └── {TICKER}.meta.json        # provider metadata

Tickers containing dots (e.g. ``BRK.B``) are flattened to ``BRK-B`` in
filenames to remain filesystem-safe on all platforms.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from trader_bot.utils.timeframes import Frequency, validate_frequency


def _safe_filename(ticker: str) -> str:
    """Make a ticker safe to use as a filename (no dots, no slashes)."""
    return ticker.replace(".", "-").replace("/", "_").upper()


class OHLCVCache:
    """Parquet-backed cache for OHLCV bundles.

    The cache is **read-mostly**: providers write fresh data, then the
    rest of the system reads. There is no eviction logic in Phase 1.
    """

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self._ohlcv_root = self.root / "ohlcv"

    # ------------------------------------------------------------------
    # path helpers
    # ------------------------------------------------------------------
    def _dir(self, frequency: Frequency) -> Path:
        return self._ohlcv_root / frequency

    def _ohlcv_path(self, ticker: str, frequency: Frequency) -> Path:
        return self._dir(frequency) / f"{_safe_filename(ticker)}.parquet"

    def _actions_path(self, ticker: str, frequency: Frequency) -> Path:
        return self._dir(frequency) / f"{_safe_filename(ticker)}.actions.parquet"

    def _meta_path(self, ticker: str, frequency: Frequency) -> Path:
        return self._dir(frequency) / f"{_safe_filename(ticker)}.meta.json"

    # ------------------------------------------------------------------
    # public API
    # ------------------------------------------------------------------
    def has(self, ticker: str, frequency: str) -> bool:
        """Return True if OHLCV data exists in cache for the given key."""
        freq = validate_frequency(frequency)
        return self._ohlcv_path(ticker, freq).is_file()

    def get(
        self,
        ticker: str,
        frequency: str,
    ) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]] | None:
        """Read cached raw OHLCV + actions + metadata.

        Returns ``None`` if no entry exists.
        """
        freq = validate_frequency(frequency)
        ohlcv_path = self._ohlcv_path(ticker, freq)
        if not ohlcv_path.is_file():
            return None
        ohlcv = pd.read_parquet(ohlcv_path)
        actions_path = self._actions_path(ticker, freq)
        actions = (
            pd.read_parquet(actions_path)
            if actions_path.is_file()
            else _empty_actions()
        )
        meta_path = self._meta_path(ticker, freq)
        meta = (
            json.loads(meta_path.read_text(encoding="utf-8"))
            if meta_path.is_file()
            else {}
        )
        return ohlcv, actions, meta

    def put(
        self,
        ticker: str,
        frequency: str,
        ohlcv: pd.DataFrame,
        actions: pd.DataFrame | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Write raw OHLCV + actions + metadata atomically (per-file)."""
        freq = validate_frequency(frequency)
        target = self._dir(freq)
        target.mkdir(parents=True, exist_ok=True)

        ohlcv_path = self._ohlcv_path(ticker, freq)
        _atomic_write_parquet(ohlcv, ohlcv_path)

        actions_path = self._actions_path(ticker, freq)
        if actions is not None and not actions.empty:
            _atomic_write_parquet(actions, actions_path)
        elif actions_path.is_file():
            actions_path.unlink()

        meta = dict(metadata or {})
        meta.setdefault("ticker", ticker.upper())
        meta.setdefault("frequency", freq)
        meta["written_at"] = datetime.now(UTC).isoformat(
            timespec="seconds"
        )
        meta_path = self._meta_path(ticker, freq)
        _atomic_write_text(json.dumps(meta, indent=2, sort_keys=True), meta_path)

    def last_date(self, ticker: str, frequency: str) -> pd.Timestamp | None:
        """Return the latest indexed date in cache, or ``None`` if missing."""
        cached = self.get(ticker, frequency)
        if cached is None:
            return None
        ohlcv, _, _ = cached
        if ohlcv.empty:
            return None
        return pd.Timestamp(ohlcv.index.max())


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _empty_actions() -> pd.DataFrame:
    return pd.DataFrame(columns=["dividends", "splits"])


def _atomic_write_parquet(df: pd.DataFrame, path: Path) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(tmp)
    tmp.replace(path)


def _atomic_write_text(text: str, path: Path) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


__all__ = ["OHLCVCache"]
