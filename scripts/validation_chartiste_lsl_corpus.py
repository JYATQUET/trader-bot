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
    """Per-ticker validation outcome (DEC-041bis exhaustive corpus)."""

    requested_ticker: str
    actual_ticker: str
    pattern_type_expected: str
    formation_page: str
    window_start: str
    window_end: str
    yfinance_available: bool
    n_weeks: int
    n_signals: int
    detected: bool
    suspect: dict[str, Any] | None
    detected_breakout_week: str | None = None
    pedagogical_breakout_date: str | None = None
    concordance: str | None = None  # "concordance", "shifted_X_weeks", "no_match"
    blocking_subcondition: str | None = None  # "c1", "c2", "c3", "c4", "b1-b6"
    b_cascade_weeks: int = 0
    error: str | None = None
    note: str = ""


# LSL canonical tickers EXHAUSTIVE corpus per brief module 37quater
# (DEC-041bis). 23 tickers Miss_Monde formation (15 TA + 8 TB).
# Tickers indisponibles yfinance laissés `not_available` (no
# arbitrary substitution per Jean-Yves « exemples de la formation »).
def _e(
    requested: str, actual: str, pattern: str, page: str,
    win_start: str, win_end: str,
    annotation_label: str, annotation_date: str,
    note: str = "",
) -> CorpusEntry:
    """Compact CorpusEntry constructor."""
    return CorpusEntry(
        requested_ticker=requested, actual_ticker=actual,
        pattern_type_expected=pattern, formation_page=page,
        window_start=win_start, window_end=win_end,
        annotation_label=annotation_label,
        annotation_date=annotation_date, note=note,
    )


# Sentinel value for tickers Trader sanity check empirically marked
# as unavailable from yfinance (delisted, code unknown, etc.). We keep
# them in the corpus to surface "not_available" in the recap table per
# Jean-Yves request « exemples de la formation ».
_NA = "not_available"


CORPUS: list[CorpusEntry] = [
    # ----------------------------------------------------------------
    # Tasse & Anse (TA) — 15 tickers Miss_Monde p.8-22
    # ----------------------------------------------------------------
    _e("ADOCIA.PA", "ADOC.PA", "TA", "Miss_Monde p.8",
       "2014-04-01", "2014-12-31",
       "Adocia breakout sept 2014 (1er ex. formateur)", "2014-09-26",
       "Adocia.PA original chartist reference. Parabolic run-up."),
    _e("ATO.DE", "AOF.DE", "TA", "Miss_Monde p.9",
       "2014-04-01", "2015-03-31",
       "Atoss Software AG breakout fin 2014", "2014-11-15",
       "ATO.DE delisted ; AOF.DE = current Atoss code (verified yfinance)."),
    _e("DBV.PA", "DBV.PA", "TA", "Miss_Monde p.10",
       "2014-04-01", "2014-12-31",
       "DBV Technologies breakout 2014", "2014-09-15",
       "Original chartist reference. French biotech mid-cap."),
    _e("DLT.PA", _NA, "TA", "Miss_Monde p.11",
       "2014-09-01", "2015-04-30",
       "Delta Plus breakout 2014-2015", "2015-01-15",
       "Delta Plus DLT.PA / DLTA.PA delisted yfinance. NOT EVALUATED."),
    _e("DIB.MI", "DIB.MI", "TA", "Miss_Monde p.12",
       "2014-09-01", "2015-04-30",
       "Digital Bros breakout 2015", "2015-01-15",
       "Italian Milan ticker available yfinance."),
    _e("DREN.PA", _NA, "TA", "Miss_Monde p.13",
       "2014-11-01", "2015-06-30",
       "Direct Energie breakout 2015", "2015-03-15",
       "Direct Energie acquired by Total 2018 — delisted yfinance. NOT EVALUATED."),
    _e("FRA.PA", _NA, "TA", "Miss_Monde p.14",
       "2014-06-01", "2014-12-31",
       "F RAMA TA breakout 2014", "2014-10-15",
       "FRA.PA F RAMA — yfinance unavailable. NOT EVALUATED."),
    _e("FAGR.BR", "FAGR.BR", "TA", "Miss_Monde p.15",
       "2014-06-01", "2014-12-31",
       "Fagron breakout 2014", "2014-10-15",
       "Belgian Brussels ticker available yfinance."),
    _e("HYQ.DE", "HYQ.DE", "TA", "Miss_Monde p.16",
       "2014-09-01", "2015-06-30",
       "Hypoport AG breakout 2015", "2015-02-15",
       "German Xetra ticker available yfinance."),
    _e("JEN.BR", "JEN.BR", "TA", "Miss_Monde p.17",
       "2013-06-01", "2014-04-30",
       "Jensen Group breakout fin 2013", "2013-11-15",
       "Belgian Brussels ticker available yfinance."),
    _e("PIC.BR", _NA, "TA", "Miss_Monde p.18",
       "2013-06-01", "2014-06-30",
       "Picanol breakout 2014", "2014-01-15",
       "Picanol PIC.BR — yfinance unavailable. NOT EVALUATED."),
    _e("PPC", "PPC", "TA", "Miss_Monde p.19",
       "2013-07-01", "2014-04-30",
       "Pilgrim's Pride breakout fin 2013", "2013-12-01",
       "US NASDAQ ticker available yfinance."),
    _e("SKX", _NA, "TA", "Miss_Monde p.20",
       "2014-09-01", "2015-04-30",
       "Skechers breakout 2014-2015", "2015-01-15",
       "SKX yfinance returns 0 rows for 2014 — NOT EVALUATED."),
    _e("SYZ.DE", "SYZ.DE", "TA", "Miss_Monde p.21",
       "2013-06-01", "2014-03-31",
       "Syzygy AG breakout 2013", "2013-11-01",
       "German Xetra ticker available yfinance."),
    _e("AXON", "AXON", "TA", "Miss_Monde p.22",
       "2013-04-01", "2014-01-31",
       "Taser/Axon breakout 2013 (renamed AXON 2017)", "2013-09-01",
       "TASR renamed AXON 2017 — AXON ticker available yfinance."),
    # ----------------------------------------------------------------
    # Tight Base (TB) — 8 tickers Miss_Monde p.24-31
    # ----------------------------------------------------------------
    _e("COL.DE", _NA, "TB", "Miss_Monde p.24",
       "2015-05-01", "2015-12-31",
       "Colon Real Estate AG breakout fin 2015", "2015-09-15",
       "COL.DE Colon Real Estate — yfinance unavailable. NOT EVALUATED."),
    _e("ERYP.PA", _NA, "TB", "Miss_Monde p.25",
       "2014-04-01", "2014-12-31",
       "Erytech Pharma breakout 2014", "2014-08-15",
       "ERYP.PA Erytech — yfinance unavailable. NOT EVALUATED."),
    _e("FRA.PA_TB", _NA, "TB", "Miss_Monde p.26",
       "2014-09-01", "2015-04-30",
       "F RAMA TB breakout 2015", "2015-01-15",
       "FRA.PA F RAMA TB version — same ticker unavailable. NOT EVALUATED."),
    _e("MTV.MI", "MTV.MI", "TB", "Miss_Monde p.27",
       "2014-08-01", "2015-04-30",
       "Mondo TV breakout 2014-2015", "2015-01-01",
       "Italian Milan ticker available yfinance."),
    _e("PKBK", "PKBK", "TB", "Miss_Monde p.28",
       "2013-07-01", "2014-04-30",
       "Parke Bancorp breakout fin 2013", "2013-12-01",
       "US NASDAQ small-cap ticker available yfinance."),
    _e("RES.BR", _NA, "TB", "Miss_Monde p.29",
       "2013-07-01", "2014-04-30",
       "Resilux breakout 2013-2014", "2014-01-01",
       "Resilux RES.BR — yfinance unavailable. NOT EVALUATED."),
    _e("VAL8.AS", _NA, "TB", "Miss_Monde p.30",
       "2013-06-01", "2014-03-31",
       "Value 8 breakout 2013", "2013-11-15",
       "Value 8 VAL8.AS / VLU8.AS — yfinance unavailable. NOT EVALUATED."),
    _e("LOTB.BR", "LOTB.BR", "TB", "Miss_Monde p.31",
       "2014-08-01", "2015-04-30",
       "Lotus Bakeries breakout fin 2014", "2015-01-01",
       "Belgian Brussels ticker available yfinance."),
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
    base_kwargs = {
        "requested_ticker": entry.requested_ticker,
        "actual_ticker": entry.actual_ticker,
        "pattern_type_expected": entry.pattern_type_expected,
        "formation_page": entry.formation_page,
        "window_start": entry.window_start,
        "window_end": entry.window_end,
        "pedagogical_breakout_date": entry.annotation_date,
        "note": entry.note,
    }

    # Skip yfinance unavailable entries (no arbitrary substitution).
    if entry.actual_ticker == _NA:
        return CorpusResult(
            **base_kwargs,
            yfinance_available=False,
            n_weeks=0, n_signals=0, detected=False, suspect=None,
            blocking_subcondition="yfinance_unavailable",
        )

    out_dir = output_root / f"corpus_{entry.actual_ticker.replace('.', '_').lower()}"
    # Auto-extend window backward by 2 years for SMA50 + b1 trend
    # warmup (b1 needs ~63 weeks history before signal eval). The
    # window_start in CORPUS is the chart-precise formation window ;
    # we widen it backward for sufficient warmup so the bot doesn't
    # silently fail on insufficient history.
    from datetime import timedelta
    eff_start = (
        date.fromisoformat(entry.window_start) - timedelta(days=730)
    )
    eff_end = date.fromisoformat(entry.window_end)
    try:
        result = validate_chartiste(
            ticker=entry.actual_ticker,
            start=eff_start,
            end=eff_end,
            output_dir=out_dir,
            cache_dir=cache_dir,
            fetch_if_missing=fetch_if_missing,
            strategy_yaml=strategy_yaml,
            charter_version="v2.0",
            annotations={entry.annotation_label: date.fromisoformat(
                entry.annotation_date,
            )},
        )
        # Extract per-week diagnostic for B-cascade weeks count
        # and concordance check.
        b_cascade = sum(
            1 for r in result.get("rows", []) if r.b_passed
        )
        # Detection week = first signal week if any.
        detected_week: str | None = None
        if result["signals"]:
            detected_week = result["signals"][0].friday.isoformat()
        # Concordance vs pedagogical date.
        concordance: str | None = None
        if detected_week and entry.annotation_date:
            d_det = date.fromisoformat(detected_week)
            d_ped = date.fromisoformat(entry.annotation_date)
            delta_weeks = abs((d_det - d_ped).days) // 7
            concordance = (
                "concordance" if delta_weeks <= 2
                else f"shifted_{delta_weeks}_weeks"
            )
        elif not detected_week:
            concordance = "no_signal"
        # Blocking sub-condition heuristic.
        blocking = None
        if not result["signals"]:
            # Inspect last few rows to find primary blocker.
            for r in result.get("rows", [])[::-1]:
                if r.a_passed:
                    if not r.b_passed:
                        blocking = "B-cascade"
                    elif not r.c_passed:
                        blocking = "C (daily-aware)"
                    elif not r.d_passed:
                        blocking = "D"
                    break
        return CorpusResult(
            **base_kwargs,
            yfinance_available=True,
            n_weeks=result["n_weeks"],
            n_signals=result["n_signals"],
            detected=result["verdict"] == "DETECTED",
            suspect=result["diagnosis"].get("suspect"),
            detected_breakout_week=detected_week,
            concordance=concordance,
            blocking_subcondition=blocking,
            b_cascade_weeks=b_cascade,
        )
    except Exception as exc:
        logger.warning("corpus run failed for {}: {}", entry.actual_ticker, exc)
        return CorpusResult(
            **base_kwargs,
            yfinance_available=False,
            n_weeks=0, n_signals=0, detected=False, suspect=None,
            error=f"{type(exc).__name__}: {exc}",
        )


def _render_markdown(  # noqa: PLR0912, PLR0915
    *,
    results: list[CorpusResult],
    output_path: Path,
) -> None:
    n_total = len(results)
    n_evaluated = sum(1 for r in results if r.yfinance_available)
    n_unavailable = n_total - n_evaluated
    n_detected = sum(1 for r in results if r.detected)
    n_ta_total = sum(1 for r in results if r.pattern_type_expected == "TA")
    n_tb_total = sum(1 for r in results if r.pattern_type_expected == "TB")
    n_ta_detected = sum(
        1 for r in results
        if r.pattern_type_expected == "TA" and r.detected
    )
    n_tb_detected = sum(
        1 for r in results
        if r.pattern_type_expected == "TB" and r.detected
    )
    if n_detected >= 12:
        verdict = (
            "✅ ACCEPTANCE — architecture v2.0 LSL-faithful complete "
            "validated empirique (>= 12/23 strict)"
        )
    elif n_detected >= 5:
        verdict = (
            f"⚠️ PARTIAL — {n_detected}/23 detected, discussion "
            "patterns TA vs TB + arbitrage proprietaire"
        )
    else:
        verdict = (
            f"❌ NOT_DETECTED LARGE-SCALE — {n_detected}/23 strict, "
            "re-evaluation proprietaire structurelle"
        )

    lines: list[str] = []
    lines.append("# Validation corpus EXHAUSTIF LSL — charter v2.0 daily-aware")
    lines.append("")
    lines.append(f"**Run date**         : {datetime.now(UTC).isoformat(timespec='seconds')}")
    lines.append("**Charter version**  : v2.0 LSL-faithful (DEC-040)")
    lines.append("**Filter C mode**    : daily-aware loop (5 daily candles per week)")
    lines.append("**Module**           : 37quater (DEC-041bis)")
    lines.append("")
    lines.append("## Verdict global")
    lines.append("")
    lines.append(f"### {verdict}")
    lines.append("")
    lines.append(
        f"- **DETECTED daily-aware** : **{n_detected} / {n_total}** "
        f"({n_ta_detected}/{n_ta_total} TA + {n_tb_detected}/{n_tb_total} TB)",
    )
    lines.append(
        f"- **NOT_DETECTED** : {n_evaluated - n_detected} / {n_evaluated} "
        "evaluated tickers (yfinance disponible)",
    )
    lines.append(f"- **yfinance unavailable** : {n_unavailable} / {n_total}")
    lines.append("")
    lines.append("## Tableau récapitulatif EXHAUSTIF")
    lines.append("")
    lines.append(
        "| # | Ticker | Pattern | Fenêtre formation | yfinance | "
        "Verdict v2.0 | Semaine BO détectée | Concordance vs date | "
        "Sub-cond bloquante | B-cascade weeks | Notes |",
    )
    lines.append("|" + "---|" * 11)
    for i, r in enumerate(results, start=1):
        yfinance = "✅" if r.yfinance_available else "❌"
        if r.detected:
            verdict_cell = "✅ DETECTED"
        elif not r.yfinance_available:
            verdict_cell = "🚫 NOT_AVAILABLE"
        elif r.error:
            verdict_cell = "⚠️ ERROR"
        else:
            verdict_cell = "❌ NOT_DETECTED"
        bo_week = r.detected_breakout_week or "—"
        concordance = r.concordance or "—"
        blocker = r.blocking_subcondition or "—"
        b_weeks = str(r.b_cascade_weeks)
        ticker_label = (
            r.requested_ticker if r.requested_ticker == r.actual_ticker
            else f"{r.requested_ticker}→{r.actual_ticker}"
        )
        note_short = (r.note or "").replace("\n", " ")[:80]
        lines.append(
            f"| {i} | {ticker_label} | {r.pattern_type_expected} | "
            f"{r.window_start[:7]} → {r.window_end[:7]} | {yfinance} | "
            f"{verdict_cell} | {bo_week} | {concordance} | "
            f"{blocker} | {b_weeks} | {note_short} |",
        )
    lines.append("")
    # ----- Analyse par catégorie
    lines.append("## Analyse par catégorie")
    lines.append("")
    lines.append("### Tickers DETECTED — concordance dates pédagogiques")
    lines.append("")
    detected = [r for r in results if r.detected]
    if not detected:
        lines.append("*Aucun ticker DETECTED.*")
    else:
        for r in detected:
            lines.append(
                f"- **{r.requested_ticker}** ({r.formation_page}) : "
                f"BO week {r.detected_breakout_week} vs ped "
                f"{r.pedagogical_breakout_date} → {r.concordance}",
            )
    lines.append("")
    # Sub-conditions distribution
    lines.append("### Tickers NOT_DETECTED — distribution sub-condition bloquante")
    lines.append("")
    blockers: dict[str, int] = {}
    for r in results:
        if not r.detected and r.yfinance_available and r.blocking_subcondition:
            blockers[r.blocking_subcondition] = (
                blockers.get(r.blocking_subcondition, 0) + 1
            )
    if not blockers:
        lines.append("*Aucun blocker identifié (corpus 100 % DETECTED ?).*")
    else:
        for bk, cnt in sorted(blockers.items(), key=lambda kv: -kv[1]):
            lines.append(f"- **{bk}** : {cnt} ticker(s)")
    lines.append("")
    lines.append("### Tickers yfinance unavailable")
    lines.append("")
    unavailable = [r for r in results if not r.yfinance_available]
    if not unavailable:
        lines.append("*Tous les tickers disponibles yfinance.*")
    else:
        for r in unavailable:
            lines.append(
                f"- **{r.requested_ticker}** ({r.formation_page}) : {r.note}",
            )
    lines.append("")
    lines.append("## Decision tree post-Round 3 (per brief §5)")
    lines.append("")
    lines.append(
        "- Si ≥ 12/23 → DEC-041bis ACCEPTANCE complete + tag "
        "`v2.0.0-charter-v2-validated` + GO module 38 exits LSL.",
    )
    lines.append(
        "- Si 5/23 ≤ count < 12/23 → DEC-041bis PARTIAL + arbitrage propriétaire.",
    )
    lines.append(
        "- Si < 5/23 → re-évaluation propriétaire structurelle (cas extrême).",
    )
    lines.append("")
    lines.append(f"**Empirique** : {n_detected}/23 → voir verdict ci-dessus.")
    output_path.write_text("\n".join(lines), encoding="utf-8")


def _render_json(
    *,
    results: list[CorpusResult],
    output_path: Path,
) -> None:
    n_detected = sum(1 for r in results if r.detected)
    payload = {
        "schema_version": "2.0",
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "charter_version": "v2.0",
        "filter_c_mode": "daily-aware",
        "n_total": len(results),
        "n_detected": n_detected,
        "n_evaluated": sum(1 for r in results if r.yfinance_available),
        "n_unavailable": sum(1 for r in results if not r.yfinance_available),
        "verdict_global": (
            "ACCEPTANCE" if n_detected >= 12
            else "PARTIAL" if n_detected >= 5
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
            "ACCEPTANCE" if n_detected >= 12
            else "PARTIAL" if n_detected >= 5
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
