# Brief implémentation — `reporting/metrics.py` + `reporting/regimes.py` + `reporting/equity_curve.py` (v1.0)

**Module** : 13 — reporting metrics + regimes + equity_curve
**Phase** : 3b — module 13 (metrics & analytics, pure compute)
**Source spec** : `docs/reporting_design.md` v1.0 (locked mai 2026) §2 + §3 + §4 + §10
**Tests cibles** : `tests/reporting/test_metrics.py` + `test_regimes.py` + `test_equity_curve.py`
**Coverage cible** : ≥ 90 % (pattern « pure compute = Bucket D=0 » attendu cf. DEC-005/006/013 → 100 % atteignable)
**Dépendances code** (toutes existantes Phase 3b modules 1-12) :
- `backtest/types.py` — `BacktestResult`, `BacktestMetadata` (livrés DEC-012, **100 %**)
- `strategy/types.py` — `TradeRecord` + sous-types `Phase`, `Regime` (verrouillé Phase 3a, lecture-only)
- `pandas` — DataFrames, Series, rolling, cummax
- `numpy` — sqrt, isnan
- stdlib : `datetime`, `dataclasses`, `typing`
**Pas de dépendance sur** : `backtest/output.py` (consommé en aval par module 14 reports), `reporting/html_report.py`/`pdf_report.py` (module 14 futur), aucun I/O réseau.
**Auteurs spec** : Claude Strategist + Jean-Yves
**Date Round 1** : 10 mai 2026 (post-DEC-013 module 12 ACCEPTANCE READY)
**HEAD agent attendu** : `<commit ce brief>` ou plus récent

---

## 1. Objectif

Implémenter la **couche analytics** du reporting Phase 3 : 3 fichiers purs computes consommant un `BacktestResult` + un historique SPY pour produire :

1. **`reporting/metrics.py`** : `PerformanceMetrics` (winrate, expectancy, Sharpe, max DD, etc.) + `PhaseReachRates` (% trades atteignant R1/BE/R2/P4) + `ReportSection` (découpage Global/Année/Régime).
2. **`reporting/regimes.py`** : `compute_market_regimes(spy_history)` → Series BULL/BEAR/UNKNOWN via SPY vs SMA200.
3. **`reporting/equity_curve.py`** : `build_equity_curve(records, capital_eur)` + `compute_max_drawdown(equity)`.

**Contrats** :
1. Modules **purs fonctionnels** (aucune classe, aucun I/O, aucun side effect). Convention Phase 3b stricte.
2. Inputs immutables (`BacktestResult` frozen, lecture-only).
3. Outputs déterministes (mêmes inputs → mêmes outputs au bit près, modulo flottants stables).
4. Pas de calcul de rapport HTML/PDF/JSON (module 14 futur).
5. Pas de calcul de critères Go/No-Go (Bloc 6 hors scope).
6. Convention Pydantic v2 si nouvelle dataclass nécessaire (cohérent modules 1-12). Sinon `@dataclass(frozen=True, slots=True)` standard.

---

## 2. Décisions verrouillées (rappel design v1.0)

| ID | Décision | Source |
|---|---|---|
| **B5.1** | Métriques standard cf §2 design doc | design §2.1-2.5 |
| **B5.2** | Découpages : Global + Année + Régime | design §3.1 |
| **B5.3** | Régimes : SPY vs SMA200 | design §4.1 |
| Sharpe | rf = 0 par défaut Phase 3 | design §2.3 |
| Equity curve | Réalisée (sur exits seulement) Phase 3 | design §2.5 |
| Bucketing régime | Au moment de `entry_date` | design §3.2 |
| `entry_date` for CANCELLED | use `signal_date` | design §3.2 |

---

## 3. API publique

### 3.1 `reporting/metrics.py`

```python
@dataclass(frozen=True, slots=True)
class PerformanceMetrics:
    # Counts
    n_trades_executed: int
    n_trades_cancelled: int
    n_wins: int
    n_losses: int
    n_breakeven: int
    # Win/Loss
    winrate: float
    expectancy_r: float
    expectancy_eur: float
    profit_factor: float
    # Magnitude
    avg_win_r: float
    avg_loss_r: float
    largest_win_r: float
    largest_loss_r: float
    # Risk-adjusted
    sharpe_annualized: float                # nan si insuffisant
    max_drawdown_eur: float
    max_drawdown_pct: float
    max_drawdown_duration_days: int
    # Duration
    avg_duration_days: float
    median_duration_days: float


@dataclass(frozen=True, slots=True)
class PhaseReachRates:
    pct_reached_r1: float
    pct_reached_be_traversed: float
    pct_reached_r2: float
    pct_reached_p4: float
    pct_p4_stairs: float
    pct_p4_climax: float
    pct_p4_hyper: float


@dataclass(frozen=True, slots=True)
class ReportSection:
    name: str                                 # "Global", "2021", "BULL", etc.
    metrics: PerformanceMetrics
    phase_reaches: PhaseReachRates
    n_trades: int
    period_start: date | None
    period_end: date | None


def compute_performance_metrics(
    records: tuple[TradeRecord, ...],
    capital_eur: float,
    *,
    rf_annual: float = 0.0,
) -> PerformanceMetrics: ...


def compute_phase_reach_rates(
    records: tuple[TradeRecord, ...],
) -> PhaseReachRates: ...


def build_global_section(
    records: tuple[TradeRecord, ...],
    capital_eur: float,
    *,
    rf_annual: float = 0.0,
) -> ReportSection: ...


def build_yearly_sections(
    records: tuple[TradeRecord, ...],
    capital_eur: float,
    *,
    rf_annual: float = 0.0,
) -> tuple[ReportSection, ...]: ...


def build_regime_sections(
    records: tuple[TradeRecord, ...],
    regimes: pd.Series,                       # from compute_market_regimes
    capital_eur: float,
    *,
    rf_annual: float = 0.0,
) -> tuple[ReportSection, ...]: ...
```

### 3.2 `reporting/regimes.py`

```python
RegimeLabel = Literal["BULL", "BEAR", "UNKNOWN"]


def compute_market_regimes(
    spy_history: pd.DataFrame,
    *,
    sma_period: int = 200,
) -> pd.Series:
    """Returns Series indexed by date, values BULL/BEAR/UNKNOWN.

    BULL  : SPY close > SMA200
    BEAR  : SPY close <= SMA200
    UNKNOWN : warm-up SMA200 OR SPY data missing

    Convention §4.2 : si SPY data manquante un jour donné, utiliser
    le dernier régime connu (forward-fill BULL/BEAR — pas UNKNOWN).
    UNKNOWN reste uniquement pour la période warm-up SMA200 initial.
    """


def bucket_trades_by_regime(
    records: tuple[TradeRecord, ...],
    regimes: pd.Series,
) -> dict[RegimeLabel, tuple[TradeRecord, ...]]:
    """Bucket each TradeRecord by regime at its entry_date (CANCELLED
    use signal_date). Returns dict with 3 keys (BULL, BEAR, UNKNOWN).
    """
```

### 3.3 `reporting/equity_curve.py`

```python
@dataclass(frozen=True, slots=True)
class EquityCurve:
    """Time series of cumulative realized equity in EUR.

    Convention Phase 3 §2.5 design : realized equity only (on exits),
    pas de MTM des positions ouvertes.
    """
    dates: tuple[date, ...]
    capital_eur: tuple[float, ...]            # cumulative
    drawdown_pct: tuple[float, ...]           # pct from running max


def build_equity_curve(
    records: tuple[TradeRecord, ...],
    initial_capital_eur: float,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
) -> EquityCurve:
    """Build chronological equity curve from exit dates of EXECUTED
    trades. CANCELLED trades excluded (pnl_eur=0 by definition).
    """


def compute_max_drawdown(
    equity_curve: EquityCurve,
) -> tuple[float, float, int]:
    """Returns (max_dd_eur, max_dd_pct, max_dd_duration_days).

    Duration : nombre de jours entre le dernier high pré-DD et le
    next high qui le dépasse. Si DD non terminé en fin de série :
    duration = (end_date - dernier_high).days.
    """


def compute_monthly_returns(
    equity_curve: EquityCurve,
    *,
    capital_reference_eur: float,
) -> pd.Series:
    """Returns mensuels EUR (PnL mensuel / capital_reference).

    Utilisé par compute_performance_metrics pour Sharpe annualisé.
    """
```

---

## 4. Algorithmes clés (récap design)

### 4.1 Sharpe annualisé (design §2.3)

```python
def _sharpe_annualized(monthly_returns: pd.Series, rf_annual: float) -> float:
    excess = monthly_returns - rf_annual / 12
    if excess.std() == 0 or len(excess) < 2:
        return float("nan")
    return float((excess.mean() / excess.std()) * np.sqrt(12))
```

### 4.2 Max drawdown (design §2.4)

```python
def _max_drawdown(equity: pd.Series) -> tuple[float, float, int]:
    running_max = equity.cummax()
    drawdown = equity - running_max
    drawdown_pct = (drawdown / running_max) * 100
    max_dd_eur = float(drawdown.min())
    max_dd_pct = float(drawdown_pct.min())
    # duration : voir helper _max_dd_duration ci-dessous
    return max_dd_eur, max_dd_pct, _max_dd_duration(equity)
```

### 4.3 Bucketing régime entry_date (design §3.2)

- EXECUTED trades : regime au jour `record.entry_date`.
- CANCELLED trades : regime au jour `record.signal_date`.
- Si date non présente dans la Series regimes (rare, gap data) : forward-fill (cf. §4.2 design).

### 4.4 Equity curve construction (design §2.5)

- Initialize : `capital_t0 = initial_capital_eur` à `start_date`.
- For each EXECUTED record (CANCELLED ignored) ordered by `exit_date` :
  - `capital_t_n+1 = capital_t_n + record.pnl_eur`.
- Resample daily (forward-fill entre exits) pour produire la series complète.
- Compute drawdown_pct = (capital - running_max) / running_max * 100.

---

## 5. Cas extrêmes (design §9 DR1-DR10) → mapping tests

| ID | Cas | Test attendu |
|---|---|---|
| **DR1** | 0 trades exécutés (tout CANCELLED) | `test_dr1_zero_executed_trades_returns_safe_metrics` (winrate=0, Sharpe=NaN, max_dd=0, sections produites) |
| **DR2** | 1 trade unique exécuté | `test_dr2_single_trade_sharpe_is_nan_due_to_insufficient_samples` |
| **DR3** | SPY data manquante intégralement | `test_dr3_missing_spy_buckets_all_unknown` |
| **DR4** | Tous trades en BULL (aucun en BEAR) | `test_dr4_bear_section_empty_no_trades` |
| **DR5** | Mois sans trade exécuté | `test_dr5_monthly_return_zero_for_idle_month` |
| **DR8** | Equity curve traverse 0 (faillite théorique) | `test_dr8_equity_below_zero_propagates_to_drawdown` |

---

## 6. Open questions Round 1 (REP-Q1..10)

### REP-Q1 — Structure module `reporting/` (init et entry point)

**Question** : `reporting/__init__.py` doit-il exposer un `generate_report(result, output_dir, formats)` (design §8.2) OU laisser les 3 modules `metrics.py`/`regimes.py`/`equity_curve.py` être importés individuellement ?

**Reco Strategist** : **modules individuels** Phase 3b module 13. La fonction wrapper `generate_report(...)` arrive avec module 14 reports (qui orchestre HTML+PDF+JSON depuis les metrics).

### REP-Q2 — Localisation dataclasses

**Question** : `PerformanceMetrics`/`PhaseReachRates`/`ReportSection`/`EquityCurve` dans :
- (A) Nouveau `reporting/types.py` (cohérent `backtest/types.py`).
- (B) Inline dans chaque module qui les définit (`metrics.py` → `PerformanceMetrics`, etc.).

**Reco Strategist** : **(A) `reporting/types.py`** pour grouper toutes les dataclasses + cohérent convention Phase 3b. `equity_curve.py` import `EquityCurve` de `reporting.types`.

### REP-Q3 — Source historique SPY pour régimes

**Question** : qui fournit `spy_history: pd.DataFrame` à `compute_market_regimes` ? Module 13 fait-il un fetch yfinance OU consomme-t-il un `DataFeeder.fetch_spy_history()` ?

**Reco Strategist** : **input passé en argument** (pure compute, pas d'I/O réseau). Le caller (module 14 ou runner downstream) fetch via `DataFeeder` existant et passe la DataFrame en entrée. Pas de dépendance réseau dans module 13.

### REP-Q4 — Capital_reference_eur source

**Question** : `compute_performance_metrics(records, capital_eur)` — d'où vient `capital_eur` ?

**Reco Strategist** : **explicite en argument**. Le caller le fournit depuis `BacktestConfig.portfolio.initial_capital_eur` (ou équivalent). Cohérent INV-P2 portfolio_engine (capital fixe 10k€ Phase 3b).

### REP-Q5 — Sharpe `rf_annual` configurable

**Question** : kwarg `rf_annual: float = 0.0` per design §2.3, OK ?

**Reco Strategist** : OUI, kwarg avec default 0.0. Phase 3 simplification. Override possible Phase 4 si Fed > 4 %.

### REP-Q6 — Equity curve daily resample requis ?

**Question** : design §2.5 dit "construite par accumulation chronologique des pnl_eur à la date d'exit". Daily resample (forward-fill) requis pour Sharpe mensuel + drawdown duration ? OU events-only series (1 point par exit) suffit ?

**Reco Strategist** : **daily resample forward-fill** pour cohérence Sharpe monthly returns + drawdown duration en jours calendaires. Trade-off : ~250 points × 5 ans = 1250 points/run, négligeable. Si plus tard problème perf, considérer business-days only.

### REP-Q7 — Monthly returns capital_reference vs courant

**Question** : `monthly_return = pnl_mensuel / capital_courant` (mark-to-market) OU `/ capital_reference` (fixe 10k€) ?

**Reco Strategist** : **capital_reference fixe** (10k€ Phase 3b). Cohérent INV-P2 (capital de référence figé). Simplification cohérente avec convention "equity réalisée" Phase 3 §2.5.

### REP-Q8 — `max_dd_duration_days` si DD non terminé

**Question** : duration si l'equity n'est jamais revenue au high pré-DD en fin de série (DD en cours) ?

**Reco Strategist** : `duration = (end_date - dernier_high_pre_DD).days`. Documenté dans la docstring. Convention claire.

### REP-Q9 — Bucketing trades CANCELLED

**Question** : design §3.2 dit "CANCELLED → assigné au régime du `signal_date` pour stats de rejet par contexte". Implémentation : oui ou skip ?

**Reco Strategist** : **OUI implémenter**. Cohérent design lock B5.2. Le caller peut filtrer si pas voulu (mais info disponible).

### REP-Q10 — Performance budget pour 5000+ trades

**Question** : pour un run avec n_trades > 5000 (cas hypothétique Phase 4), équerre des perfs ? Sharpe via pandas vectorisé OK.

**Reco Strategist** : **OK Phase 3** (5 ans backtest typique = 200-500 trades). À ré-instruire si Phase 4 montre > 5000 trades.

---

## 7. Tests attendus

### 7.1 Test files (3 fichiers, 1 par module)

```
tests/reporting/test_metrics.py        (~250-350 lignes, ~12-15 tests)
tests/reporting/test_regimes.py        (~150-200 lignes, ~7-10 tests)
tests/reporting/test_equity_curve.py   (~200-250 lignes, ~10-12 tests)
tests/reporting/__init__.py            (vide, package marker)
```

### 7.2 Tests structurels (cible ≥ 90 %)

**`test_metrics.py`** :
- `test_dr1_zero_executed_trades_returns_safe_metrics` (DR1).
- `test_dr2_single_trade_sharpe_is_nan` (DR2).
- `test_winrate_calculation_on_known_fixture`.
- `test_expectancy_r_and_eur_consistency`.
- `test_profit_factor_handles_zero_negative_pnl`.
- `test_avg_largest_win_loss_R`.
- `test_sharpe_annualized_with_rf_override`.
- `test_max_drawdown_propagates_from_equity_curve`.
- `test_phase_reach_rates_with_mixed_trade_phases`.
- `test_build_global_section_returns_consistent_data`.
- `test_build_yearly_sections_one_per_distinct_year`.
- `test_build_regime_sections_three_buckets`.

**`test_regimes.py`** :
- `test_compute_market_regimes_bull_when_spy_above_sma200`.
- `test_compute_market_regimes_bear_when_spy_below_sma200`.
- `test_compute_market_regimes_unknown_during_warmup`.
- `test_dr3_all_spy_missing_returns_all_unknown` (DR3).
- `test_spy_gap_forward_fills_last_known_regime` (§4.2).
- `test_bucket_trades_by_regime_executes_at_entry_date`.
- `test_bucket_trades_by_regime_cancelled_at_signal_date`.

**`test_equity_curve.py`** :
- `test_build_equity_curve_starts_at_initial_capital`.
- `test_equity_curve_cumulates_pnl_eur_chronologically`.
- `test_equity_curve_excludes_cancelled_trades`.
- `test_max_drawdown_simple_known_fixture`.
- `test_max_dd_duration_days_normal`.
- `test_max_dd_duration_days_unrecovered_at_end_of_series` (REP-Q8).
- `test_dr5_monthly_return_zero_for_idle_month` (DR5).
- `test_dr8_equity_below_zero_propagates_to_drawdown_pct` (DR8).
- `test_compute_monthly_returns_uses_capital_reference` (REP-Q7).

### 7.3 Coverage cible

≥ 90 % combiné sur les 3 modules. Pattern « pure compute = Bucket D=0 » attendu (cohérent DEC-005/006/013). **100 % atteignable** sans audit follow-up.

---

## 8. Conventions Phase 3b (engagements)

- **#1 symbolique** : tests utilisent `BacktestResult` minimal construit via factories existantes (`tests/backtest/test_runner.py` a déjà des helpers). Pas de nouvelle fixture parquet.
- **#2 anti-monotonicité** : `profit_factor` formule (sum_positive / |sum_negative|) — exercer cas all-positive, all-negative, mixed, all-zero (NaN).
- **#3 types exhaustifs** : `RegimeLabel` Literal `"BULL" | "BEAR" | "UNKNOWN"`. `Optional` partout où applicable (max_drawdown_duration_days quand DD never recovered).
- **#4 cohérence interne du brief** : relue avant rédaction.
- **#4-bis cohérence brief↔code** :
  - **GREP impératif Round 2** : `TradeRecord` fields (`pnl_eur`, `pnl_r`, `max_phase_reached`, `final_regime`, `entry_date`, `exit_date`, `exit_reason`, etc.) — vérifier signatures exactes dans `strategy/types.py` (livré modules 1-10 + audit DEC-002).
  - Vérifier `Regime` enum values exactes (`STAIRS`, `CLIMAX`, `HYPER_CLIMAX`...).
  - Vérifier `Phase` enum values (`OPEN_RISK`, `OPEN_HALF_BE`, ..., `TRAILING`, `CLOSED`).
- **#6 coverage report par fichier au handoff** : 3 fichiers livrés, 3 coverage % rapportés.

---

## 9. Interdits stricts

- ❌ Modifier `src/trader_bot/strategy/types.py` (verrouillé Phase 3a).
- ❌ Modifier `src/trader_bot/backtest/types.py` (verrouillé DEC-012 + DEC-013).
- ❌ Modifier `src/trader_bot/backtest/runner.py` ni `output.py` (verrouillés).
- ❌ Modifier `src/trader_bot/strategy/*.py` (verrouillés audits N+3).
- ❌ Modifier `configs/strategy_shl_us_v1.1.yaml`.
- ❌ Implémenter `reporting/html_report.py` / `pdf_report.py` / `json_export.py` (module 14 futur).
- ❌ Implémenter wrapper `generate_report(...)` (module 14, voir REP-Q1).
- ❌ Faire des appels yfinance dans `reporting/regimes.py` (input passé, pas fetch — REP-Q3).
- ❌ Inventer fixtures hors factories existantes (engagement #1).
- ❌ Utiliser `--cov=src/trader_bot/...` (DEC-001).
- ❌ Utiliser `×` U+00D7 (DEC-003).
- ❌ I001 import order (DEC-004).
- ❌ `git push` sans validation Jean-Yves (GF-1, charte §4.3).

---

## 10. Pre-flight Round 2 (avant écriture code)

Trader doit en Round 2 :

1. Confirmer HEAD = `<commit ce brief>`.
2. **Grep #4-bis impératif** sur :
   - `TradeRecord` fields complets dans `strategy/types.py` (audit DEC-002).
   - `Regime` enum values dans `strategy/types.py` ou `state_machine.py`.
   - `Phase` enum values.
   - `BacktestResult.records` type exact (`tuple[TradeRecord, ...]`).
   - `BacktestMetadata.universe_size` / autres fields exploitables pour metadata du rapport.
3. Vérifier convention dataclass (frozen+slots) vs Pydantic — modules 1-12 mixent les deux.
4. Répondre aux 10 REP-Q1..10 avec accept / contre-proposition / RFC.
5. Estimer effort (S/M/L + heures).
6. Signaler tout écart design v1.0 ↔ réalité.

### Format Round 2 attendu

```
=== Round 2 — Pre-code review brief_reporting_metrics_v1_0.md ===

§1 HEAD pré-code : <hash>
§2 Pre-flight grep #4-bis :
   - TradeRecord fields : <liste vérifiée>
   - Regime enum values : <vérifié>
   - Phase enum values : <vérifié>
   - BacktestResult.records type : <vérifié>
§3 Réponses REP-Q1..10 : <agree / contre-prop / RFC>
§4 Convention dataclass à confirmer : (a) frozen dataclass ou (b) Pydantic v2 BaseModel ?
§5 Effort estimé : <S/M/L + heures>
§6 Écarts design↔réalité : <0 ou liste>
§7 Verdict : READY / BLOQUÉ / RFC
```

---

## 11. Livrable Round 3

### Code

- `src/trader_bot/reporting/__init__.py` (vide ou re-exports).
- `src/trader_bot/reporting/types.py` (NEW — `PerformanceMetrics`, `PhaseReachRates`, `ReportSection`, `EquityCurve`).
- `src/trader_bot/reporting/metrics.py` (~200-300 lignes).
- `src/trader_bot/reporting/regimes.py` (~80-150 lignes).
- `src/trader_bot/reporting/equity_curve.py` (~100-180 lignes).

### Tests

- `tests/reporting/__init__.py` (vide).
- `tests/reporting/test_metrics.py` (~250-350 lignes, 12-15 tests).
- `tests/reporting/test_regimes.py` (~150-200 lignes, 7-10 tests).
- `tests/reporting/test_equity_curve.py` (~200-250 lignes, 10-12 tests).
- Coverage ≥ 90 % combiné (100 % attendu pattern pure compute).

### Bridge

Append `bridge/inbox-strategist.md` avec verdict Round 3 + métriques détaillées par fichier.

### Commits (4 séparés, granularité review)

```
feat(reporting): add PerformanceMetrics/PhaseReachRates/ReportSection/EquityCurve dataclasses
feat(reporting): implement metrics.py (compute_performance + phase_reach + sections)
feat(reporting): implement regimes.py (compute_market_regimes + bucket_trades)
feat(reporting): implement equity_curve.py (build + max_drawdown + monthly_returns)
test(reporting): cover metrics + regimes + equity_curve bucket B+C branches
```

(5 commits ou regrouper en 3-4 selon préférence Trader.)

---

## 12. Effort estimé Strategist

**M** (medium — 6-9h Trader Round 3 + 1h Round 2 pre-code). Plus volumineux que module 12 (3 fichiers vs 1) mais pattern pure compute connu. ~700-1100 lignes code + ~600-800 lignes tests = ~1300-1900 lignes total. Pas d'audit follow-up attendu (cohérent DEC-005/006/013).

---

*Brief implémentation module 13 (`reporting/metrics.py` + `reporting/regimes.py` + `reporting/equity_curve.py`) v1.0 rédigé par Claude Strategist le 10 mai 2026. Discipline non-overlap : Trader Round 2 pre-code review puis Strategist lock v1.1 puis Round 3 implémentation.*
