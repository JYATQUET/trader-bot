# Brief implémentation — `reporting/html_report.py` + `reporting/pdf_report.py` + `reporting/json_export.py` + wrapper `generate_report` (v1.0)

**Module** : 14 — reporting reports (HTML/PDF/JSON + orchestrator)
**Phase** : 3b — module 14 (**DERNIER module Phase 3** — close Phase 3 attendu post-acceptance)
**Source spec** : `docs/reporting_design.md` v1.0 §5 + §6 + §7 + §8 + §9 (DR1-DR10) + §10
**Tests cibles** : `tests/reporting/test_html_report.py` + `test_pdf_report.py` + `test_json_export.py` + `test_generate_report_integration.py`
**Coverage cible** : ≥ 90 % combiné (pattern pure compute + I/O frontière — pour HTML/PDF stack templating, pas 100 % strict attendu)
**Dépendances code** (toutes existantes Phase 3b modules 1-13) :
- `reporting/types.py` — `PerformanceMetrics`, `PhaseReachRates`, `ReportSection`, `EquityCurve` (livrés DEC-014, **100 %**)
- `reporting/metrics.py` — `compute_performance_metrics`, `compute_phase_reach_rates`, `build_global_section`, `build_yearly_sections`, `build_regime_sections` (livrés DEC-014, 97.7 %)
- `reporting/regimes.py` — `compute_market_regimes`, `bucket_trades_by_regime` (livré DEC-014, 100 %)
- `reporting/equity_curve.py` — `build_equity_curve`, `compute_max_drawdown`, `compute_monthly_returns` (livré DEC-014, 98.8 %)
- `backtest/types.py` — `BacktestResult`, `BacktestMetadata` (livrés DEC-012)
- `backtest/output.py` — `serialize_result` (livré DEC-013) — réutilisable pour les 4 fichiers core (records.jsonl, events.jsonl, metadata.json, config.yaml)
- `strategy/types.py` — `TradeRecord` (verrouillé Phase 3a)
- **Nouvelles dépendances Python** : `jinja2`, `plotly`, `weasyprint`. Confirmer présence dans `pyproject.toml` ou requirements — sinon installation à mandater.
- stdlib : `json`, `csv`, `pathlib`, `dataclasses`, `typing`

**Pas de dépendance sur** : `backtest/runner.py` directement (consomme `BacktestResult` produit par runner), aucun module Phase 4-5.
**Auteurs spec** : Claude Strategist + Jean-Yves
**Date Round 1** : 2026-05-11 (post-DEC-014 module 13 ACCEPTANCE READY)
**HEAD agent attendu** : `<commit ce brief>` ou plus récent

---

## 1. Objectif

Implémenter la **couche présentation** du reporting Phase 3 : 3 fichiers de rendu (HTML, PDF, JSON additionnels) + un wrapper `generate_report` qui orchestre tout.

**Contrats** :
1. **JSON additionnels** : 3 fichiers en complément des 4 produits par `output.serialize_result` (records/events/metadata/config) :
   - `metrics.json` (ReportSection global + yearly + regime sérialisés)
   - `equity_curve.csv` (date, capital_eur, drawdown_pct)
   - `regimes.csv` (date, regime BULL/BEAR/UNKNOWN)
2. **HTML** : single-file `report.html` (jinja2 + plotly CDN). Header + 5 sections (Global, Année, Régime, Top trades, Tableau complet). Cf. design §6.2.
3. **PDF** : conversion HTML → PDF via `weasyprint` + CSS print spécifique. One-pager exécutif + annexes optionnelles. Cf. design §7.2.
4. **Wrapper** : `generate_report(result, output_dir, formats=["html","pdf","json"])` orchestre les 3 formats. Cf. design §8.2.
5. Modules **purs fonctionnels** + I/O frontière. Pas de classe stateful (cohérent convention Phase 3b modules 1-13).
6. **Spy historique passé en input** (pas de fetch yfinance interne — cohérent REP-Q3 module 13 lock).
7. Pas de calcul de critères Go/No-Go (Bloc 6 hors scope).
8. Pas de comparaison entre runs (Phase 4+ hors scope).

---

## 2. Décisions verrouillées (rappel design v1.0)

| ID | Décision | Source |
|---|---|---|
| **B5.4** | Stack HTML : jinja2 + Plotly statique (CDN, single-file) | design §6.1 + §11 |
| **B5.5** | Stack PDF : HTML → weasyprint avec CSS print | design §7.1 + §11 |
| **B5.6** | JSON : JSONL/CSV/JSON multiformat | design §5.1 + §11 |
| **B5.7** | Visuels HTML : equity, drawdown, distrib, table métriques, heatmap monthly, scatter R×duration, top/bot, full table | design §6.2 + §11 |

---

## 3. API publique

### 3.1 `reporting/__init__.py` (extension)

```python
@dataclass(frozen=True, slots=True)
class ReportArtifacts:
    """Paths to all artifacts produced by generate_report."""

    output_dir: Path
    # Core (from output.serialize_result, module 12)
    records_path: Path
    events_path: Path
    metadata_path: Path
    config_path: Path
    # Additional JSON
    metrics_path: Path
    equity_curve_path: Path
    regimes_path: Path
    # HTML / PDF
    html_path: Path | None         # None si "html" pas dans formats
    pdf_path: Path | None          # None si "pdf" pas dans formats
    # Counts
    n_records: int
    n_events: int
    formats_produced: tuple[Literal["html", "pdf", "json"], ...]


def generate_report(
    result: BacktestResult,
    config: BacktestConfig,
    spy_history: pd.DataFrame,
    output_dir: Path,
    *,
    formats: list[Literal["html", "pdf", "json"]] = ["html", "pdf", "json"],
    rf_annual: float = 0.0,
    top_n_trades: int = 10,
) -> ReportArtifacts: ...
```

**Justification signature étendue** :
- `config: BacktestConfig` séparé du `result` (cohérent DEC-013 L1 lock `serialize_result`).
- `spy_history` passé en input (cohérent REP-Q3 module 13 — pas de fetch interne).
- `formats` Literal pour future-proof.
- `rf_annual` + `top_n_trades` kwargs avec défaut (cohérent design §8.3 YAML config).

### 3.2 `reporting/json_export.py`

```python
def serialize_metrics_json(
    sections: tuple[ReportSection, ...],
    output_path: Path,
) -> None:
    """Sérialise tuple ReportSection en metrics.json (JSON-natif)."""


def serialize_equity_curve_csv(
    equity_curve: EquityCurve,
    output_path: Path,
) -> None:
    """Écrit equity_curve.csv (date, capital_eur, drawdown_pct)."""


def serialize_regimes_csv(
    regimes: pd.Series,                       # from compute_market_regimes
    output_path: Path,
) -> None:
    """Écrit regimes.csv (date, regime)."""
```

### 3.3 `reporting/html_report.py`

```python
def render_html_report(
    result: BacktestResult,
    config: BacktestConfig,
    sections: dict[str, tuple[ReportSection, ...]],   # {"global": (...), "yearly": (...), "regime": (...)}
    equity_curve: EquityCurve,
    output_path: Path,
    *,
    top_n_trades: int = 10,
) -> None:
    """Render single-file report.html via jinja2 + plotly CDN.

    Structure cf. design §6.2 : Header + Global + Yearly + Regime +
    Top trades + Full table. Plotly visuels embeddés via
    `plotly.offline.plot(..., output_type='div')`.
    """
```

### 3.4 `reporting/pdf_report.py`

```python
def render_pdf_report(
    html_path: Path,                          # depuis render_html_report
    output_path: Path,
) -> None:
    """Convert report.html → report.pdf via weasyprint + CSS print.

    Le HTML doit avoir été rendu auparavant. weasyprint utilise la
    CSS print embedée (cf. design §7.1).
    """
```

---

## 4. Templates jinja2 + CSS

### 4.1 Localisation

```
src/trader_bot/reporting/templates/
├── report.html.j2          # template principal HTML
└── report_print.css        # CSS print pour PDF (média print)
```

### 4.2 Convention chargement

`jinja2.Environment(loader=PackageLoader("trader_bot.reporting", "templates"))` — packaging Python standard. Pas de chargement filesystem `__file__` direct (anti-pattern packaging).

### 4.3 Contenu template

Cf. design §6.2 pour structure. Sections jinja2 attendues (variables exposées au template) :
- `header` : run_id, dates, durée, hash config, KPIs
- `global_section` : `ReportSection` global + visuels Plotly (equity_curve_div, drawdown_div, distribution_div, heatmap_div, scatter_div, metrics_table_html, phase_reach_html)
- `yearly_sections` : iterable de `(name, ReportSection, equity_div)` par année
- `regime_sections` : iterable de `(name, ReportSection, distrib_div)` par BULL/BEAR
- `top_winners` : list de TradeRecord (top N)
- `top_losers` : list de TradeRecord (bottom N)
- `full_table_rows` : iterable de TradeRecord pour DataTable

---

## 5. Cas extrêmes (design §9 DR1-DR10) → mapping tests

| ID | Cas | Test attendu |
|---|---|---|
| **DR1** | 0 trades exécutés (tout CANCELLED) | `test_dr1_html_pdf_produced_with_no_executed_trades_section` |
| **DR2** | 1 trade unique exécuté | `test_dr2_sharpe_nan_displayed_as_NA_in_html` |
| **DR3** | SPY data manquante intégralement | `test_dr3_regimes_section_shows_warning_unknown` |
| **DR4** | Tous trades en BULL (aucun en BEAR) | `test_dr4_bear_section_shows_empty_message` |
| **DR5** | Mois sans trade exécuté | `test_dr5_heatmap_grey_cell_for_idle_month` |
| **DR6** | FX move 30 % pendant backtest | `test_dr6_pnl_eur_traceable_in_events_jsonl` (cf. module 12 — déjà couvert ?) |
| **DR7** | Trade sur ticker delisted dans top 10 | `test_dr7_delisted_annotation_in_top_trades_table` |
| **DR8** | Equity curve traverse 0 (faillite théorique) | `test_dr8_equity_negative_displayed_no_clipping` |
| **DR9** | Run avec n_trades > 1000 | `test_dr9_full_table_paginated_html_performant` |
| **DR10** | output_dir n'existe pas | `test_dr10_output_dir_created_automatically` |

---

## 6. Open questions Round 1 (REPRT-Q1..10)

### REPRT-Q1 — Réutilisation `output.serialize_result` pour les 4 fichiers core

**Question** : `generate_report` doit-il appeler `output.serialize_result(result, config, ...)` pour produire records.jsonl + events.jsonl + metadata.json + config.yaml, puis ajouter les 3 fichiers additionnels (metrics.json + equity_curve.csv + regimes.csv) + HTML + PDF ?

**Reco Strategist** : **OUI**. `generate_report` orchestre :
1. `output.serialize_result(result, config, output_dir)` → 4 fichiers + SerializeReport
2. Calcule metrics + regimes + equity_curve via module 13
3. `serialize_metrics_json`, `serialize_equity_curve_csv`, `serialize_regimes_csv` → 3 fichiers additionnels
4. Si "html" in formats : `render_html_report(...)` → report.html
5. Si "pdf" in formats : `render_pdf_report(...)` → report.pdf
6. Return ReportArtifacts agrégé

### REPRT-Q2 — `spy_history` source

**Question** : qui fetch SPY history pour passer à `generate_report` ?

**Reco Strategist** : **caller** (script CLI / Phase 4 paper). Pas de fetch interne dans module 14 (cohérent REP-Q3 module 13). Le caller utilise `DataFeeder.fetch_ohlcv("SPY", ...)` puis passe la DataFrame.

### REPRT-Q3 — Dépendances `jinja2`, `plotly`, `weasyprint`

**Question** : présentes dans `pyproject.toml` ?

**Reco Strategist** : **VÉRIFIER** en pre-code review Round 2. Si manquantes : ajouter à `pyproject.toml` `[project.dependencies]` (NOT `[project.optional-dependencies]` car module 14 = core Phase 3). Si Trader doit installer : `pip install jinja2 plotly weasyprint` puis update pyproject.toml.

### REPRT-Q4 — Format `metrics.json` structure

**Question** : top-level structure ?

**Reco Strategist** :
```json
{
  "schema_version": "1.0",
  "global": {<ReportSection>},
  "yearly": [{"year": 2021, "section": <ReportSection>}, ...],
  "regime": [{"regime": "BULL", "section": <ReportSection>}, ...]
}
```

Sérialisation via `dataclasses.asdict(section)` + cohérent `output._scalar_to_json` (réutilisable).

### REPRT-Q5 — `equity_curve.csv` colonnes exactes

**Question** : `date, capital_eur, drawdown_pct` OK ?

**Reco Strategist** : **OUI** cohérent design §5.1. Pas de colonnes supplémentaires. Format pandas-friendly (`pd.read_csv` direct).

### REPRT-Q6 — `regimes.csv` colonnes

**Question** : `date, regime` (BULL/BEAR/UNKNOWN) OK ?

**Reco Strategist** : **OUI**. 2 colonnes.

### REPRT-Q7 — Visuels Plotly : préférer offline `plot()` ou `to_html()` ?

**Question** : `plotly.offline.plot(fig, output_type='div', include_plotlyjs=False)` (recommandation design §6.3) OU `fig.to_html(include_plotlyjs='cdn', full_html=False)` (Plotly moderne) ?

**Reco Strategist** : **`fig.to_html(include_plotlyjs=False, full_html=False)` moderne**. `plotly.offline.plot` est legacy. `include_plotlyjs=False` car CDN référencé une fois en haut du template. Plus testable, moins de side effects.

### REPRT-Q8 — PDF generation : passer HTML string ou Path ?

**Question** : `render_pdf_report(html_str, output_path)` ou `render_pdf_report(html_path, output_path)` ?

**Reco Strategist** : **`html_path`** (Path-based). Permet à weasyprint de résoudre les assets relatifs (CSS, plotly CDN). Et le HTML est de toute façon écrit sur disque avant le PDF.

### REPRT-Q9 — DR9 pagination DataTable

**Question** : DataTable HTML avec 1000+ trades — pagination via JS (DataTables.net CDN) OU rendering server-side limité ?

**Reco Strategist** : **DataTables.net CDN** (JS client-side pagination + filtering + sorting). Cohérent stack single-file. Coût : 1 CDN script ajouté en plus de Plotly. Trade-off : nécessite JS activé (acceptable Phase 3, paper trading interne).

### REPRT-Q10 — `formats` empty list ?

**Question** : `generate_report(..., formats=[])` — comportement ?

**Reco Strategist** : **raise `ValueError("formats must not be empty")`**. Sinon `output.serialize_result` produit toujours les 4 core fichiers (le `formats` ne contrôle que html/pdf/json additionnels). Cas-test à inclure.

---

## 7. Tests attendus

### 7.1 Test files (4 fichiers)

```
tests/reporting/test_json_export.py             (~150-200 lignes, ~8-10 tests)
tests/reporting/test_html_report.py             (~200-300 lignes, ~10-12 tests)
tests/reporting/test_pdf_report.py              (~100-150 lignes, ~5-7 tests)
tests/reporting/test_generate_report_integration.py  (~150-200 lignes, ~6-8 tests)
```

### 7.2 Tests structurels (cible ≥ 90 %)

**`test_json_export.py`** :
- `test_serialize_metrics_json_global_yearly_regime_keys`.
- `test_serialize_metrics_json_handles_nan_sharpe`.
- `test_serialize_equity_curve_csv_columns_exact` (REPRT-Q5).
- `test_serialize_regimes_csv_columns_exact` (REPRT-Q6).
- `test_serialize_csv_handles_unknown_regime_values`.
- `test_serialize_metrics_json_pandas_read_roundtrip`.

**`test_html_report.py`** :
- `test_render_html_produces_single_file`.
- `test_html_has_kpi_header_section`.
- `test_html_has_global_section_with_plotly_div`.
- `test_html_has_yearly_subsections_per_year` (DR5).
- `test_html_has_regime_subsections_bull_bear` (DR4).
- `test_html_top_trades_table_size_top_n` (REPRT-Q9, default 10).
- `test_html_full_table_renders_all_trades` (DR9, performance < 5s pour 1000+ trades).
- `test_dr1_html_no_executed_trades_section` (DR1).
- `test_dr2_sharpe_nan_displayed_as_na` (DR2).
- `test_dr8_negative_equity_displayed` (DR8).

**`test_pdf_report.py`** :
- `test_render_pdf_creates_file`.
- `test_render_pdf_pages_count_reasonable` (1 + annexes optionnelles, < 10 pages typique).
- `test_render_pdf_includes_kpi_synthese_exec` (page 1).
- `test_render_pdf_print_css_hides_interactive_elements`.
- `test_pdf_from_minimal_html_works`.

**`test_generate_report_integration.py`** :
- `test_generate_report_produces_all_artifacts_default_formats`.
- `test_generate_report_html_only_returns_no_pdf_path`.
- `test_generate_report_empty_formats_raises_value_error` (REPRT-Q10).
- `test_dr10_output_dir_created_automatically`.
- `test_generate_report_orchestrates_serialize_result` (REPRT-Q1 — réutilisation module 12).
- `test_generate_report_consistency_run_id_in_all_files`.

### 7.3 Coverage cible

≥ 90 % combiné. **Pas 100 % strict attendu** (HTML/PDF stack templating contient des branches difficiles à exercer : weasyprint internal errors, plotly fallbacks, etc.). Plateau Bucket D acceptable sur :
- `weasyprint` runtime errors (font fallback, etc.) — défensif tooling externe.
- `plotly` figure construction edge cases — défensif fonctionnel.

---

## 8. Conventions Phase 3b (engagements)

- **#1 symbolique** : tests utilisent `BacktestResult` minimal + factories. Pas de nouvelle fixture parquet. Pour HTML/PDF, fixture HTML/PDF de référence golden file possible (à valider Round 2).
- **#2 anti-monotonicité** : `formats` Literal avec OR conditions ({"html","pdf","json"} subsets) — exercer plusieurs combinaisons.
- **#3 types exhaustifs** : `Optional[Path]` pour `html_path`/`pdf_path` selon `formats`. `Literal["html", "pdf", "json"]` exhaustif.
- **#4 cohérence interne du brief** : relue avant rédaction.
- **#4-bis cohérence brief↔code** :
  - **GREP impératif Round 2** :
    - `output.serialize_result(result, config, output_dir)` signature exacte (DEC-013 L1).
    - `SerializeReport` fields (output_dir, records_path, events_path, metadata_path, config_path, n_records, n_events, bytes_written, *_sha256).
    - `ReportSection`, `EquityCurve`, `PerformanceMetrics`, `PhaseReachRates` fields (DEC-014).
    - `pyproject.toml` dependencies (jinja2, plotly, weasyprint) — REPRT-Q3.
- **#6 coverage report par fichier au handoff** : 4 fichiers livrés, 4 coverage % rapportés.
- **GF-7** : confirmer architecture opérationnelle.
- **GF-8** : `git status --short` clean obligatoire avant ACCEPTANCE READY claim.

---

## 9. Interdits stricts

- ❌ Modifier `src/trader_bot/strategy/*.py` (verrouillés Phase 3a + audits N+3).
- ❌ Modifier `src/trader_bot/backtest/*.py` (verrouillés DEC-012/013).
- ❌ Modifier `src/trader_bot/reporting/types.py` / `metrics.py` / `regimes.py` / `equity_curve.py` (verrouillés DEC-014).
- ❌ Modifier `src/trader_bot/data/*.py` / `utils/*.py`.
- ❌ Modifier `configs/strategy_shl_us_v1.1.yaml`.
- ❌ Fetch yfinance dans `html_report.py` / `pdf_report.py` / `json_export.py` / `__init__.py` (REPRT-Q2 lock — spy_history passé en input).
- ❌ Inventer fixtures hors factories existantes (engagement #1).
- ❌ Utiliser `--cov=src/trader_bot/...` (DEC-001).
- ❌ Utiliser `×` U+00D7 (DEC-003).
- ❌ I001 import order (DEC-004).
- ❌ `git push` sans validation Jean-Yves (GF-1, charte §4.3).
- ❌ Réécrire `output.serialize_result` interne (réutiliser tel quel — REPRT-Q1).

---

## 10. Pre-flight Round 2 (avant écriture code)

Trader doit en Round 2 :

1. Confirmer HEAD = `<commit ce brief>`.
2. **Grep #4-bis impératif** sur :
   - `output.serialize_result` signature (DEC-013 L1).
   - `SerializeReport` fields.
   - `ReportSection` / `EquityCurve` / `PerformanceMetrics` / `PhaseReachRates` fields.
   - **`pyproject.toml` deps** : jinja2, plotly, weasyprint présents ?
3. Répondre aux 10 REPRT-Q1..10 avec accept / contre-proposition / RFC.
4. Estimer effort (S/M/L + heures).
5. Signaler tout écart design v1.0 ↔ réalité.

### Format Round 2 attendu

```
=== Round 2 — Pre-code review brief_reporting_reports_v1_0.md ===

§1 HEAD pré-code : <hash>
§2 Pre-flight grep #4-bis :
   - output.serialize_result signature : <vérifié>
   - SerializeReport fields : <vérifié>
   - ReportSection/EquityCurve fields : <vérifié>
   - pyproject.toml deps : <jinja2/plotly/weasyprint présents ou manquants>
§3 Réponses REPRT-Q1..10 : <agree / contre-prop / RFC>
§4 API à étendre : <liste>
§5 Effort estimé : <S/M/L + heures>
§6 Écarts design↔réalité : <0 ou liste>
§7 Verdict : READY / BLOQUÉ / RFC
```

---

## 11. Livrable Round 3

### Code

- `src/trader_bot/reporting/__init__.py` (extension : `generate_report` wrapper + `ReportArtifacts`).
- `src/trader_bot/reporting/json_export.py` (~80-150 lignes).
- `src/trader_bot/reporting/html_report.py` (~250-400 lignes).
- `src/trader_bot/reporting/pdf_report.py` (~50-100 lignes).
- `src/trader_bot/reporting/templates/report.html.j2` (~150-250 lignes).
- `src/trader_bot/reporting/templates/report_print.css` (~50-100 lignes).

### Tests

- `tests/reporting/test_json_export.py` (~150-200 lignes, 8-10 tests).
- `tests/reporting/test_html_report.py` (~200-300 lignes, 10-12 tests).
- `tests/reporting/test_pdf_report.py` (~100-150 lignes, 5-7 tests).
- `tests/reporting/test_generate_report_integration.py` (~150-200 lignes, 6-8 tests).
- Coverage ≥ 90 % combiné (plateau Bucket D acceptable sur stack templating).

### Bridge

Append `bridge/inbox-strategist.md` avec verdict Round 3 + métriques détaillées par fichier.

### Commits (5-6 séparés, granularité review)

```
feat(reporting): add ReportArtifacts dataclass + generate_report skeleton
feat(reporting): implement json_export.py (metrics + equity_curve + regimes)
feat(reporting): implement html_report.py (jinja2 + plotly templates)
feat(reporting): implement pdf_report.py (weasyprint HTML → PDF)
feat(reporting): wire generate_report orchestrator in __init__.py
test(reporting): cover html + pdf + json_export + integration
```

---

## 12. Effort estimé

**M (medium, 8-12h)** : 4 fichiers code + 2 templates + 4 fichiers tests = ~1500-2200 lignes total. Plus volumineux que module 13 (3 fichiers vs 4-6 + templates) mais pattern HTML/PDF connu (templating standard). Pas d'audit follow-up attendu sauf si dépendances `jinja2/plotly/weasyprint` posent problème de coverage.

---

## 13. Note méta — module 14 = DERNIER module Phase 3b

Module 14 livraison + DEC-015 acceptance → **Phase 3 close**. Tag candidat
`v1.0.0-phase-3-complete`. GO Phase 4 IBKR paper trading.

Path critique restant Phase 3b après ce brief :
1. Round 2 Trader (pre-code review) → Strategist v1.1 lock si besoin
2. Round 3 Trader (implémentation)
3. DEC-015 Strategist (acceptance module 14)
4. Mini-handoff Phase 3 close
5. Tag `v1.0.0-phase-3-complete`
6. GO Phase 4 (Trader brief module IBKR paper trader Phase 4)

---

*Brief implémentation module 14 (`reporting/html_report.py` + `reporting/pdf_report.py` + `reporting/json_export.py` + wrapper) v1.0 rédigé par Claude Strategist le 11 mai 2026. **Dernier brief implémentation Phase 3b.** Discipline non-overlap : Trader Round 2 pre-code review puis Strategist lock v1.1 si besoin puis Round 3 implémentation.*
