"""Probe ``detect_pivot_horizontal`` lookback_weeks empirically.

DEC-046 module 41 / RFC-1 — runs the pivot detector against the
ground truth fixture
``tests/strategy/fixtures/pivot_ground_truth.json`` at multiple
``lookback_weeks`` values (default 24/28/32/36/40) and prints a
comparative Markdown table.

Output : for each (ticker, bo_date) ground truth entry, the detected
pivot value + pattern span (touches[-1] - touches[0]) at each lookback,
plus a `delta_pct` vs the expected chartiste pivot.

Usage :

    python scripts/probe_pivot_lookback.py \
        --cache-dir cache \
        --lookbacks 24,28,32,36,40

    # Optional :
    --fixture tests/strategy/fixtures/pivot_ground_truth.json
    --output  docs/audits/probe_pivot_lookback_2026-05-16.md
    --min-pattern-weeks 16   # apply pattern duration gate
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from trader_bot.data.cache import OHLCVCache  # noqa: E402
from trader_bot.strategy.config import load_strategy_config  # noqa: E402
from trader_bot.strategy.pivot import detect_pivot_horizontal  # noqa: E402
from trader_bot.utils.logging import configure_logging, logger  # noqa: E402

V2_YAML = ROOT / "configs" / "strategy_shl_us_v2.0.yaml"
DEFAULT_FIXTURE = ROOT / "tests" / "strategy" / "fixtures" / (
    "pivot_ground_truth.json"
)
DEFAULT_LOOKBACKS = (24, 28, 32, 36, 40)


def _to_weekly(daily: pd.DataFrame) -> pd.DataFrame:
    if daily.empty:
        return daily
    rules = {
        "open": "first", "high": "max", "low": "min",
        "close": "last", "volume": "sum",
    }
    return daily.resample("W-FRI").agg(rules).dropna()


def _probe_one_ticker(
    cache: OHLCVCache,
    entry: dict,
    *,
    cfg_b4,
    lookbacks: list[int],
    min_pattern_weeks: int | None,
) -> list[dict]:
    """Return one row per lookback for the given ground-truth entry."""
    ticker = entry["ticker"]
    bo_date_str = entry["bo_date"]
    expected_pivot = float(entry.get("expected_pivot_eur") or 0.0)
    rows: list[dict] = []

    cached = cache.get(ticker, "daily")
    if cached is None:
        logger.warning("[{}] cache miss — skip", ticker)
        return [{
            "ticker": ticker, "bo_date": bo_date_str,
            "label": entry["label"],
            "lookback": None, "pivot_detected": None,
            "delta_pct": None, "pattern_span_weeks": None,
            "status": "CACHE_MISS",
        }]
    daily, _actions, _meta = cached
    if daily.empty:
        return [{
            "ticker": ticker, "bo_date": bo_date_str,
            "label": entry["label"],
            "lookback": None, "pivot_detected": None,
            "delta_pct": None, "pattern_span_weeks": None,
            "status": "EMPTY_DAILY",
        }]

    weekly = _to_weekly(daily)
    bo_ts = pd.Timestamp(bo_date_str)
    weekly_sliced = weekly.loc[:bo_ts]

    for lookback in lookbacks:
        if len(weekly_sliced) < lookback:
            rows.append({
                "ticker": ticker, "bo_date": bo_date_str,
                "label": entry["label"], "lookback": lookback,
                "pivot_detected": None, "delta_pct": None,
                "pattern_span_weeks": None,
                "status": "INSUFFICIENT_HISTORY",
            })
            continue

        try:
            pivot = detect_pivot_horizontal(
                weekly_sliced,
                lookback_weeks=lookback,
                min_touches=cfg_b4.min_touches,
                max_spread_pct=cfg_b4.max_spread_pct,
                min_separation_weeks=cfg_b4.min_separation_weeks,
                side="bullish",
                min_pattern_weeks=min_pattern_weeks,
            )
        except Exception as err:
            rows.append({
                "ticker": ticker, "bo_date": bo_date_str,
                "label": entry["label"], "lookback": lookback,
                "pivot_detected": None, "delta_pct": None,
                "pattern_span_weeks": None,
                "status": f"ERROR: {err}",
            })
            continue

        if pivot is None:
            rows.append({
                "ticker": ticker, "bo_date": bo_date_str,
                "label": entry["label"], "lookback": lookback,
                "pivot_detected": None, "delta_pct": None,
                "pattern_span_weeks": None,
                "status": "NO_PIVOT",
            })
            continue

        touch_dates = sorted(d for d, _ in pivot.touches)
        span_days = (touch_dates[-1] - touch_dates[0]).days
        span_weeks = span_days / 7.0
        delta_pct = (
            abs(pivot.value - expected_pivot) / expected_pivot * 100
            if expected_pivot > 0 else None
        )
        rows.append({
            "ticker": ticker, "bo_date": bo_date_str,
            "label": entry["label"], "lookback": lookback,
            "pivot_detected": pivot.value, "delta_pct": delta_pct,
            "pattern_span_weeks": span_weeks,
            "n_touches": len(pivot.touches),
            "status": "OK",
        })
    return rows


def _render_markdown(
    rows: list[dict], expected_by_label: dict[str, float],
) -> str:
    lines: list[str] = [
        "# Pivot lookback empirical probe — DEC-046 / RFC-1",
        "",
        "Generated by `scripts/probe_pivot_lookback.py`.",
        "",
        "**Columns** : ticker, label, expected, lookback, detected, "
        "delta% (vs expected), pattern_span_weeks, n_touches, status",
        "",
        "| ticker | label | expected | lookback | detected | delta% | "
        "span_weeks | n_touches | status |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        exp = expected_by_label.get(r["label"])
        exp_str = f"{exp:.3f}" if exp else "-"
        lb_str = str(r.get("lookback") or "-")
        pv = r.get("pivot_detected")
        pv_str = f"{pv:.3f}" if pv else "-"
        dp = r.get("delta_pct")
        dp_str = f"{dp:.1f}%" if dp is not None else "-"
        sw = r.get("pattern_span_weeks")
        sw_str = f"{sw:.1f}" if sw is not None else "-"
        nt = r.get("n_touches", "-")
        lines.append(
            f"| {r['ticker']} | {r['label']} | {exp_str} | "
            f"{lb_str} | {pv_str} | {dp_str} | {sw_str} | "
            f"{nt} | {r['status']} |",
        )
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", default=str(DEFAULT_FIXTURE))
    parser.add_argument("--cache-dir", default="cache")
    parser.add_argument(
        "--lookbacks", default=",".join(str(x) for x in DEFAULT_LOOKBACKS),
    )
    parser.add_argument(
        "--min-pattern-weeks", type=int, default=None,
        help="Apply pattern duration gate (default: disabled).",
    )
    parser.add_argument(
        "--output", default=None,
        help="If set, write Markdown report to this file.",
    )
    parser.add_argument("--config", default=str(V2_YAML))
    args = parser.parse_args()

    configure_logging(level="INFO")
    config = load_strategy_config(args.config)
    if config.charter_v2_lsl is None:
        logger.error("v2.0 charter missing")
        return 1
    cfg_b4 = config.charter_v2_lsl.filter_b_pattern.b4_pivot

    fixture_path = Path(args.fixture)
    if not fixture_path.is_file():
        logger.error("fixture not found: {}", fixture_path)
        return 1
    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))

    lookbacks = [int(x) for x in args.lookbacks.split(",") if x]
    cache = OHLCVCache(Path(args.cache_dir))

    rows: list[dict] = []
    expected_by_label: dict[str, float] = {}
    for entry in fixture.get("tickers", []):
        expected_by_label[entry["label"]] = float(
            entry.get("expected_pivot_eur") or 0.0,
        )
        rows.extend(_probe_one_ticker(
            cache, entry,
            cfg_b4=cfg_b4,
            lookbacks=lookbacks,
            min_pattern_weeks=args.min_pattern_weeks,
        ))

    md = _render_markdown(rows, expected_by_label)
    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(md, encoding="utf-8")
        logger.info("Markdown probe report written: {}", out_path)
    else:
        sys.stdout.write(md)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
