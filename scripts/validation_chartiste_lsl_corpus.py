"""LSL canonical corpus validation (DEC-041 / module 37ter).

Runs ``validate_chartiste`` with ``charter_version="v2.0"`` on 8
canonical Le Speculateur Libre (LSL) formation tickers to discriminate
3 hypotheses post-DEC-040 architectural acceptance :

* (a) ``micro_base_lookback_days: 5`` too short (LSL visual = 4-8 weeks)
* (b) ADOCIA = parabolic edge case, not representative
* (c) Weekly candle eval semantics vs chartiste « semaine BO »

Pattern: non-intrusive script (Phase 7-8 + 9 héritage). 0 modif
filters.py / filters_v2_lsl.py / configs/strategy_shl_us_v2.0.yaml.

Per Trader sanity check 2026-05-15 yfinance availability :
* Available originals (3) : ADOC.PA, DBV.PA, LOTB.BR
* Substitutes (5)         : DLTR (US substitute SKX),
                              HYQ.DE (DE substitute PIC.BR),
                              JEN.BR (BE substitute RES.BR),
                              FAGR.BR (BE substitute DLT.PA),
                              MTV.MI (IT substitute ATO.DE)

Substitutions documented in output Markdown ; LSL substitutions
pattern-preserve TA→TA / TB→TB where possible (same Minervini-style
profile target).
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from scripts.validation_chartiste import validate_chartiste  # noqa: E402
from trader_bot.utils.logging import configure_logging, logger  # noqa: E402


@dataclass(slots=True)
class CorpusEntry:
    """One ticker in the LSL canonical corpus."""

    requested_ticker: str
    actual_ticker: str
    pattern_type_expected: str  # "TA" or "TB"
    formation_page: str  # PDF page reference
    window_start: str  # ISO date
    window_end: str  # ISO date
    annotation_label: str  # short label for the chart
    annotation_date: str  # ISO date of canonical breakout
    note: str = ""


@dataclass(slots=True)
class CorpusResult:
    """Per-ticker validation outcome."""

    requested_ticker: str
    actual_ticker: str
    pattern_type_expected: str
    formation_page: str
    n_weeks: int
    n_signals: int
    detected: bool
    suspect: dict[str, Any] | None
    error: str | None = None
    note: str = ""


# LSL canonical tickers per brief docs/briefs/brief_validation_lsl_corpus_v1_0.md
# + Trader yfinance availability sanity check substitutions.
CORPUS: list[CorpusEntry] = [
    CorpusEntry(
        requested_ticker="ADOC.PA",
        actual_ticker="ADOC.PA",
        pattern_type_expected="TA",
        formation_page="Miss_Monde p.8",
        window_start="2013-01-01",
        window_end="2014-12-31",
        annotation_label="ADOCIA breakout sept 2014 (1er ex. formateur)",
        annotation_date="2014-09-26",
        note="Original chartiste reference. Parabolic run-up.",
    ),
    CorpusEntry(
        requested_ticker="PIC.BR",
        actual_ticker="JEN.BR",
        pattern_type_expected="TA",
        formation_page="Miss_Monde p.18",
        window_start="2013-01-01",
        window_end="2014-12-31",
        annotation_label="Jensen-Group BE substitute Picanol 2013-2014",
        annotation_date="2014-06-01",
        note="SUBSTITUTE Picanol (delisted yfinance). Jensen-Group BE "
             "selected as Belgian mid-cap TA proxy.",
    ),
    CorpusEntry(
        requested_ticker="DBV.PA",
        actual_ticker="DBV.PA",
        pattern_type_expected="TA",
        formation_page="Miss_Monde p.10",
        window_start="2013-01-01",
        window_end="2014-12-31",
        annotation_label="DBV Technologies 2014",
        annotation_date="2014-09-15",
        note="Original chartiste reference. French biotech mid-cap.",
    ),
    CorpusEntry(
        requested_ticker="SKX",
        actual_ticker="DLTR",
        pattern_type_expected="TA",
        formation_page="Miss_Monde p.20",
        window_start="2013-01-01",
        window_end="2015-06-30",
        annotation_label="Dollar Tree US substitute Skechers 2014-2015",
        annotation_date="2014-06-01",
        note="SUBSTITUTE Skechers SKX (yfinance unavailable). Dollar "
             "Tree DLTR US selected as US retail TA proxy.",
    ),
    CorpusEntry(
        requested_ticker="DLT.PA",
        actual_ticker="FAGR.BR",
        pattern_type_expected="TA",
        formation_page="Miss_Monde p.11",
        window_start="2013-01-01",
        window_end="2015-06-30",
        annotation_label="Fagron BE substitute Delta Plus 2014-2015",
        annotation_date="2014-08-01",
        note="SUBSTITUTE Delta Plus (delisted yfinance). Fagron BE "
             "selected as Belgian mid-cap TA proxy.",
    ),
    CorpusEntry(
        requested_ticker="LOTB.BR",
        actual_ticker="LOTB.BR",
        pattern_type_expected="TB",
        formation_page="Miss_Monde p.31",
        window_start="2013-01-01",
        window_end="2014-12-31",
        annotation_label="Lotus Bakeries 2014",
        annotation_date="2014-08-15",
        note="Original chartiste reference. Belgian biscuit mid-cap.",
    ),
    CorpusEntry(
        requested_ticker="RES.BR",
        actual_ticker="MTV.MI",
        pattern_type_expected="TB",
        formation_page="Miss_Monde p.29",
        window_start="2013-01-01",
        window_end="2014-12-31",
        annotation_label="Mediaset IT substitute Resilux 2013-2014",
        annotation_date="2014-04-01",
        note="SUBSTITUTE Resilux RES.BR (delisted yfinance). Mediaset "
             "MTV.MI selected as IT mid-cap TB proxy.",
    ),
    CorpusEntry(
        requested_ticker="ATO.DE",
        actual_ticker="HYQ.DE",
        pattern_type_expected="TB",
        formation_page="Miss_Monde p.9",
        window_start="2013-01-01",
        window_end="2016-06-30",
        annotation_label="Hypoport DE substitute Atoss Software AG 2014-2016",
        annotation_date="2015-03-01",
        note="SUBSTITUTE Atoss ATO.DE (delisted yfinance). Hypoport "
             "HYQ.DE selected as German tech TB proxy.",
    ),
]


def _run_one(
    entry: CorpusEntry,
    *,
    cache_dir: Path,
    output_root: Path,
    fetch_if_missing: bool,
    strategy_yaml: Path,
) -> CorpusResult:
    """Run validate_chartiste on a single corpus entry and capture outcome."""
    out_dir = output_root / f"corpus_{entry.actual_ticker.replace('.', '_').lower()}"
    try:
        result = validate_chartiste(
            ticker=entry.actual_ticker,
            start=date.fromisoformat(entry.window_start),
            end=date.fromisoformat(entry.window_end),
            output_dir=out_dir,
            cache_dir=cache_dir,
            fetch_if_missing=fetch_if_missing,
            strategy_yaml=strategy_yaml,
            charter_version="v2.0",
            annotations={entry.annotation_label: date.fromisoformat(
                entry.annotation_date,
            )},
        )
        return CorpusResult(
            requested_ticker=entry.requested_ticker,
            actual_ticker=entry.actual_ticker,
            pattern_type_expected=entry.pattern_type_expected,
            formation_page=entry.formation_page,
            n_weeks=result["n_weeks"],
            n_signals=result["n_signals"],
            detected=result["verdict"] == "DETECTED",
            suspect=result["diagnosis"].get("suspect"),
            note=entry.note,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("corpus run failed for {}: {}", entry.actual_ticker, exc)
        return CorpusResult(
            requested_ticker=entry.requested_ticker,
            actual_ticker=entry.actual_ticker,
            pattern_type_expected=entry.pattern_type_expected,
            formation_page=entry.formation_page,
            n_weeks=0,
            n_signals=0,
            detected=False,
            suspect=None,
            error=f"{type(exc).__name__}: {exc}",
            note=entry.note,
        )


def _render_markdown(
    *,
    results: list[CorpusResult],
    output_path: Path,
) -> None:
    n_detected = sum(1 for r in results if r.detected)
    n_total = len(results)
    lines: list[str] = []
    lines.append("# LSL canonical corpus validation — DEC-041 module 37ter")
    lines.append("")
    lines.append(f"**Generated** : {datetime.now(UTC).isoformat(timespec='seconds')}")
    lines.append(f"**Charter version** : v2.0 LSL-faithful (DEC-040)")
    lines.append(f"**Tickers run** : {n_total}")
    lines.append(f"**Detected** : **{n_detected} / {n_total}**")
    lines.append("")
    if n_detected >= 4:
        verdict = "✅ ACCEPTANCE — architecture v2.0 LSL-faithful empirically validated"
    elif n_detected >= 1:
        verdict = "⚠️ PARTIAL — sweep micro_base_lookback_days recommended"
    else:
        verdict = "❌ NOT_DETECTED on full corpus — escalation Strategist+Jean-Yves"
    lines.append(f"## Verdict global : {verdict}")
    lines.append("")
    lines.append("## Matrice empirique")
    lines.append("")
    lines.append(
        "| Requested | Actual | Pattern | Formation | Weeks | Signals "
        "| Detected | Suspect | Note |",
    )
    lines.append("|" + "---|" * 9)
    for r in results:
        suspect_str = (
            f"{r.suspect['sub']} ({r.suspect['pass_rate_pct']} %)"
            if r.suspect else "—"
        )
        if r.error:
            suspect_str = f"ERR : {r.error}"
        detected_mark = "✅" if r.detected else "❌"
        note_short = (r.note or "").replace("\n", " ")[:60]
        lines.append(
            f"| {r.requested_ticker} | {r.actual_ticker} | "
            f"{r.pattern_type_expected} | {r.formation_page} | "
            f"{r.n_weeks} | {r.n_signals} | {detected_mark} | "
            f"{suspect_str} | {note_short} |",
        )
    lines.append("")
    lines.append("## Substitutions documentees")
    lines.append("")
    lines.append("| Original | Substitute | Reason |")
    lines.append("|---|---|---|")
    for r in results:
        if r.requested_ticker != r.actual_ticker:
            lines.append(
                f"| {r.requested_ticker} | {r.actual_ticker} | "
                f"{r.note} |",
            )
    lines.append("")
    lines.append("## Hypotheses post-DEC-040 discrimination")
    lines.append("")
    lines.append(
        "* **(a) micro_base_lookback_days too short** : if multiple "
        "tickers fail with `b6` or `c4` (regle 1/1) suspect, sweep "
        "[5, 15, 25, 40] recommended.",
    )
    lines.append(
        "* **(b) ADOCIA parabolic edge case** : if other tickers "
        "(non-parabolic) DETECTED, ADOCIA is the outlier and v2.0 "
        "architecture is empirically validated.",
    )
    lines.append(
        "* **(c) Weekly candle eval semantics** : if multiple tickers "
        "fail with `c2`/`c3` suspect (volume / candle), weekly "
        "granularity may miss daily pic-volume + green-candle of the "
        "actual breakout day.",
    )
    output_path.write_text("\n".join(lines), encoding="utf-8")


def _render_json(
    *,
    results: list[CorpusResult],
    output_path: Path,
) -> None:
    n_detected = sum(1 for r in results if r.detected)
    payload = {
        "schema_version": "1.0",
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "charter_version": "v2.0",
        "n_total": len(results),
        "n_detected": n_detected,
        "verdict_global": (
            "ACCEPTANCE" if n_detected >= 4
            else "PARTIAL" if n_detected >= 1
            else "NOT_DETECTED"
        ),
        "results": [asdict(r) for r in results],
    }
    output_path.write_text(
        json.dumps(payload, indent=2, sort_keys=False),
        encoding="utf-8",
    )


def run_corpus(
    *,
    output_dir: Path | None = None,
    cache_dir: Path = Path("cache/ohlcv"),
    fetch_if_missing: bool = True,
    strategy_yaml: Path | None = None,
) -> dict[str, Any]:
    """Run validation_chartiste over the LSL canonical corpus."""
    if strategy_yaml is None:
        strategy_yaml = ROOT / "configs" / "strategy_shl_us_v2.0.yaml"
    if output_dir is None:
        output_dir = (
            ROOT / "out"
            / f"validation_lsl_corpus_{datetime.now(UTC).strftime('%Y-%m-%d')}"
        )
    output_dir.mkdir(parents=True, exist_ok=True)

    results: list[CorpusResult] = []
    for entry in CORPUS:
        logger.info(
            "Running corpus entry : {} (actual={}) — {}",
            entry.requested_ticker, entry.actual_ticker, entry.formation_page,
        )
        results.append(_run_one(
            entry,
            cache_dir=cache_dir,
            output_root=output_dir,
            fetch_if_missing=fetch_if_missing,
            strategy_yaml=strategy_yaml,
        ))

    _render_markdown(
        results=results, output_path=output_dir / "corpus_summary.md",
    )
    _render_json(
        results=results, output_path=output_dir / "corpus_results.json",
    )

    n_detected = sum(1 for r in results if r.detected)
    return {
        "n_total": len(results),
        "n_detected": n_detected,
        "verdict_global": (
            "ACCEPTANCE" if n_detected >= 4
            else "PARTIAL" if n_detected >= 1
            else "NOT_DETECTED"
        ),
        "output_dir": output_dir,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="LSL canonical corpus validation (DEC-041 module 37ter).",
    )
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument(
        "--cache-dir", type=Path, default=ROOT / "cache" / "ohlcv",
    )
    parser.add_argument("--no-fetch", action="store_true")
    args = parser.parse_args(argv)

    configure_logging()
    result = run_corpus(
        output_dir=args.output_dir,
        cache_dir=args.cache_dir,
        fetch_if_missing=not args.no_fetch,
    )
    print(
        f"validation_lsl_corpus done: detected={result['n_detected']}/"
        f"{result['n_total']} verdict={result['verdict_global']}",
    )
    print(f"Artefacts: {result['output_dir']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
