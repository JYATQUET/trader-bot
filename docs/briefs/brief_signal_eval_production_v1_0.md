# Brief implémentation — `pipeline/signal_eval_production.py` (v1.0)

**Module** : Phase 4-bis — wire faithful production signal_eval (IDEA-026 P1)
**Phase** : 4-bis (sub-phase post-Phase 4 close, pré-Phase 5)
**Source spec** : DEC-020 axe 3 deferral + IDEA-026 + `docs/audits/audit_pipeline_live.md` §2.3 punch-list
**Tests cibles** : `tests/pipeline/test_signal_eval_production.py`
**Coverage cible** : ≥ 90 % (pattern wire production — testable mais avec MockDataProvider, smoke test manuel séparé)
**Dépendances code** :
- `pipeline/live.py` (DEC-020) — `LivePipeline` consomme `signal_eval_callable`
- `strategy/*` (Phase 3a verrouillé) — `filters`, `score`, `pivot`, `levels`, `order_engine`, `portfolio_engine`
- `data/providers.py` (Phase 1) — `YFinanceProvider` (pour fetch indices)
- `data/calendars.py` — `MacroFreshnessReport` (single source of truth — CLAUDE.md)
- `data/universe.py` — `Universe`
- `backtest/types.py` (DEC-012) — `BacktestConfig`
- `strategy/types.py` (Phase 3a) — `PendingOrder`, `Pivot`, `Signal`
- `utils/logging.py` (DEC-006) — `logger`

**Pas de dépendance sur** : `broker/*` (caller responsibility), `state/*` (caller persist post-eval), `scheduler/*`.

**Auteurs spec** : Claude Strategist + Jean-Yves
**Date Round 1** : 2026-05-12 (post-tag `v1.1.0-phase-4-paper-trader`)
**HEAD agent attendu** : `<commit ce brief>` ou plus récent

---

## 1. Objectif

Implémenter la fonction **caller-side wire** `production_signal_eval`
qui réutilise `strategy.*` helpers Phase 3a pour produire des
`PendingOrder` réels à partir des données yfinance fetchées. Cette
fonction est injectée dans `LivePipeline(signal_eval_callable=
production_signal_eval)` (DEC-020 contract). **Préalable critique
paper trading effective** (IDEA-026 P1).

**Contrats fondamentaux** :

1. **Caller-side wire** : nouveau module `pipeline/signal_eval_production.py`
   distinct de `pipeline/live.py` (verrouillé DEC-020). **0 modif
   `pipeline/live.py`**.
2. **Ré-implémentation pattern runner** (~150-200 lignes) — pas de
   copy-paste stratégie. Les fonctions appelées sont **publiques
   `strategy.*`** (verrouillées Phase 3a).
3. **Stateless fonction** — pas de classe avec état. Inputs explicites :
   ohlcv_bundles, spy_history, macro_report, earnings_lookup, config,
   universe, ref_date, fx_rate, risk_budget_per_trade_eur.
4. **FAIL-CLOSED Q3 earnings** + **NO FALLBACK Q4 FX** (CLAUDE.md
   immuable) — propagés via signatures.
5. **Mode-safety** : non instanciable directement (fonction pure),
   mais consommé par `LivePipeline` mode `PAPER_TRADING` (GF-2
   délégué).
6. **Signature compatible `LivePipeline.signal_eval_callable`** :
   doit retourner `tuple[PendingOrder, ...]`.
7. **Tests via MockDataProvider** principalement ; smoke test manuel
   (TWS paper ouvert + 1 cycle weekly) séparé post-acceptance.

---

## 2. Décisions verrouillées (rappel)

| ID | Décision | Source |
|---|---|---|
| **PH4bis-D1** | Caller-side wire (PAS modif pipeline/live.py verrouillé) | DEC-020 |
| **PH4bis-D2** | Ré-implémentation pattern runner `_evaluate_ticker_friday` | Audit follow-up §2.3 |
| **PH4bis-D3** | Stateless fonction pure (pas de classe) | Cohérent broker/orders.py module 16 |
| **PH4bis-D4** | FAIL-CLOSED Q3 + NO FALLBACK Q4 propagés | CLAUDE.md immuable |
| **PH4bis-D5** | Single source of truth `MacroFreshnessReport` injecté | CLAUDE.md invariant |
| **PH4bis-D6** | Smoke test manuel TWS paper ouvert séparé | IB-Q10 héritage DEC-016 |

---

## 3. API publique

### 3.1 `pipeline/__init__.py` (extension)

```python
from trader_bot.pipeline.signal_eval_production import (
    production_signal_eval,
    SignalEvalError,
)

__all__ = [
    # ... existing DEC-020 ...
    "production_signal_eval",
    "SignalEvalError",
]
```

### 3.2 `pipeline/signal_eval_production.py`

```python
class SignalEvalError(RuntimeError):
    """Raised on definitive signal eval failures (macro STALE+strict,
    universe empty, etc.). Distinct from individual ticker rejection
    which simply skips that ticker."""


def production_signal_eval(
    ohlcv_bundles: dict[str, OHLCVBundle],   # ticker → bundle (caller pre-fetched)
    spy_history: pd.DataFrame,                 # SPY daily closes for regime detection
    indices_weekly: dict[str, pd.DataFrame],   # {"^GSPC": ..., "^IXIC": ...}
    vix_daily: pd.DataFrame,                   # VIX daily
    config: BacktestConfig,                    # strategy config (loaded YAML)
    universe: Universe,                        # S&P 500 + Nasdaq 100 tickers
    macro_report: MacroFreshnessReport,        # single source of truth (CLAUDE.md)
    earnings_lookup: Callable[[str], date | None],  # FAIL-CLOSED Q3
    fx_rate_usd_per_eur: float,                # NO FALLBACK Q4 (caller raises if missing)
    risk_budget_per_trade_eur: float,          # portfolio_engine budget
    ref_date: date,                            # Friday close
) -> tuple[PendingOrder, ...]:
    """Production signal eval — wire pattern runner pour Phase 4 live.

    Per Phase 4-bis IDEA-026 + DEC-020 axe 3 deferral. Cette fonction
    réimplémente le pattern :class:`backtest.runner._evaluate_ticker_friday`
    en utilisant les helpers ``strategy.*`` publics Phase 3a verrouillés.

    Cohérent ``LivePipeline.signal_eval_callable`` contract (DEC-020).
    Injecter via :

        pipeline = LivePipeline(
            config=...,
            operating_mode="PAPER_TRADING",
            ib_client=...,
            persistence=...,
            data_provider=...,
        )
        # Caller wraps to provide all 9 args:
        pipeline._signal_eval_callable = lambda: production_signal_eval(
            ohlcv_bundles=feeder.snapshot(),
            spy_history=feeder.spy_history(),
            indices_weekly=feeder.indices_weekly(),
            vix_daily=feeder.vix_daily(),
            config=config,
            universe=universe,
            macro_report=macro_report,
            earnings_lookup=earnings_lookup,
            fx_rate_usd_per_eur=fx_rate,
            risk_budget_per_trade_eur=10_000.0 / 100.0,  # 1% per trade
            ref_date=last_friday,
        )

    Steps (per audit_pipeline_live.md §2.3 punch-list) :

    1. **FILTER A** (macro bullish gate, shared) :
       ``evaluate_filter_a(sp500_weekly, nasdaq_weekly, vix_daily,
       macro_report, *, config, ref_date, a3_pivot_detector)``. If
       rejected → return ``()`` empty.

    2. Per-ticker loop ``universe.all_tickers`` :
       a. Skip if ``ticker not in ohlcv_bundles`` (no data).
       b. Build ``weekly`` + ``daily`` frames from bundle.
       c. **FILTER B** : ``evaluate_filter_b(weekly, daily, config=...,
          ref_date=ts_friday, pivot_detector=detector_bullish)``.
          Skip ticker if rejected.
       d. ``pivot = detector_bullish(weekly)``. Skip if None.
       e. **FILTER C** : ``evaluate_filter_c(daily, pivot, config=...,
          breakout_date=ts_friday)``. Catch ValueError → skip ticker.
       f. **FILTER D** : ``evaluate_filter_d(daily, weekly, ...,
          earnings_lookup, macro_report)``. FAIL-CLOSED Q3 = skip
          ticker if earnings missing. Skip if rejected.
       g. **SCORE** : ``compute_score(...)``.
       h. **LEVELS** : ``compute_levels(pivot, ...)`` → entry_max,
          stop_initial.
       i. **PORTFOLIO** : 3-step pipeline strategy.portfolio_engine
          (cf. RUN-Q L3 lock) → produces ``risk_budget_eur`` per trade.
       j. **ORDER_ENGINE** : ``evaluate_pending_order(...)`` → PendingOrder.
       k. Append to `pending_orders` list.

    3. Return `tuple(pending_orders)`.

    Args:
        ohlcv_bundles: Per-ticker OHLCV (caller pre-fetched via feeder).
        spy_history: SPY daily closes (regime detection — caller fetched).
        indices_weekly: ^GSPC + ^IXIC weekly close series (FILTER A1/A2).
        vix_daily: VIX daily close series (FILTER A4).
        config: Backtest config (strategy YAML loaded).
        universe: Tickers to evaluate.
        macro_report: Single source of truth (caller produced via
            check_macro_freshness).
        earnings_lookup: FAIL-CLOSED Q3 (caller wraps fetch_earnings_calendar).
        fx_rate_usd_per_eur: NO FALLBACK Q4 (caller raises if fetch fails).
        risk_budget_per_trade_eur: Portfolio config budget per trade.
        ref_date: Friday close date.

    Returns:
        Tuple of PendingOrder for tickers passing all filters A/B/C/D
        + having valid pivot + score + levels + portfolio acceptance.
        Empty tuple if FILTER A fails or no ticker qualifies.

    Raises:
        SignalEvalError: On definitive failures (universe empty, etc.).
            Individual ticker rejection silent (skip + log DEBUG).
    """
    ...
```

### 3.3 Helpers privés

```python
def _build_filter_a_pivot_detector(config: StrategyConfig) -> Callable[[pd.DataFrame], Pivot | None]:
    """Reuse strategy.pivot.detect_pivot_horizontal partial-applied for FILTER A3."""

def _build_bullish_detector(config: StrategyConfig) -> Callable[[pd.DataFrame], Pivot | None]:
    """Reuse strategy.pivot.detect_pivot_horizontal partial-applied for FILTER B3."""

def _evaluate_one_ticker(
    ticker: str, friday: date, ts_friday: pd.Timestamp,
    ohlcv_bundle: OHLCVBundle, config: BacktestConfig,
    detector_bullish: Callable[[pd.DataFrame], Pivot | None],
    macro_report: MacroFreshnessReport,
    earnings_lookup: Callable[[str], date | None],
) -> PendingOrder | None:
    """Single-ticker eval (B/C/D + score + levels + portfolio + order_engine).
    Mirrors backtest.runner._evaluate_ticker_friday pattern.
    Returns PendingOrder or None (any reject → None, logged DEBUG)."""
```

---

## 4. Localisation fichiers

### 4.1 Fichiers créés

```
src/trader_bot/pipeline/signal_eval_production.py    (NEW, ~180-220 lignes)
tests/pipeline/test_signal_eval_production.py        (NEW, ~250-350 lignes, ~20-25 tests)
```

### 4.2 Fichiers modifiés

```
src/trader_bot/pipeline/__init__.py     (+5 lignes — re-exports)
tests/pipeline/_factories.py            (+30-50 lignes — make_indices_frames + make_vix_frame builders)
```

### 4.3 Aucune nouvelle dépendance

Tout déjà installé Phase 1-4. Aucun add `pyproject.toml`.

---

## 5. Open questions Round 1 (PSE-Q1..10)

### PSE-Q1 — Réutilisation `_evaluate_ticker_friday` runner.py ?

**Question** : importer le private `_evaluate_ticker_friday` ou ré-implémenter ?

**Reco Strategist** : **ré-implémenter** (~50-80 lignes) dans
`_evaluate_one_ticker`. Raisons :
- Import private `_underscore` cross-module = anti-pattern Python (cf.
  DEC-016 R3-D1 module 14).
- `_evaluate_ticker_friday` consomme `DataFeeder` interne ; le wire
  Phase 4-bis consomme `OHLCVBundle` directement (déjà préfetché).
- Re-impl permet d'adapter signatures (PendingOrder direct vs Signal
  intermédiaire).

### PSE-Q2 — Signature fetch ou pre-fetched bundles ?

**Question** : la fonction fetch elle-même via `YFinanceProvider`, ou
caller pre-fetch ?

**Reco Strategist** : **caller pre-fetch**. Cohérent
`LivePipeline.bootstrap` qui fait l'orchestration data. La fonction
signal_eval reste pure-compute sur les bundles fournis. Plus testable
+ plus rapide (cache parquet réutilisé entre cycles).

### PSE-Q3 — SPY history séparé ou dans bundles ?

**Question** : `spy_history: pd.DataFrame` arg séparé ou inclus dans
`ohlcv_bundles["SPY"]` ?

**Reco Strategist** : **séparé** (cohérent module 14 reporting REP-Q3
DEC-014 lock — SPY est consommé par regimes module, distinct des
ticker bundles). Caller fournit explicitement.

### PSE-Q4 — Indices weekly fetched ou re-resampled ?

**Question** : `^GSPC` + `^IXIC` weekly arrivent en weekly direct
ou re-resamplés depuis daily ?

**Reco Strategist** : **arg séparé `indices_weekly: dict[str,
pd.DataFrame]`** déjà re-resamplés par le caller. Cohérent
`_evaluate_weekly_close` runner pattern. Plus simple à mocker tests.

### PSE-Q5 — VIX daily ou weekly ?

**Question** : FILTER A4 utilise VIX **daily** (cohérent
`evaluate_filter_a` signature `vix_daily`).

**Reco Strategist** : **daily** confirmed. Arg `vix_daily:
pd.DataFrame`.

### PSE-Q6 — `risk_budget_per_trade_eur` constant ou per-trade calc ?

**Question** : portfolio_engine pipeline produce per-trade budget
ou caller passe constante ?

**Reco Strategist** : **caller passe constante** (10000 EUR initial /
100 = 1 % per trade typical SHL-US v1.1). portfolio_engine décide
ensuite si trade éligible (skip si déjà N trades open, etc.). Pour
Phase 4-bis simplicité v1.0, on garde constante. Phase 5+ revisitera
si dynamic budget allocation devient nécessaire.

### PSE-Q7 — `ref_date` Friday exact ou last Friday from clock ?

**Question** : caller calcule `last_friday = ref_date_from_clock()` ?

**Reco Strategist** : **caller** (cohérent clock injection
DEC-020 LP-Q9). Fonction signal_eval reçoit `ref_date: date` en
input direct.

### PSE-Q8 — Erreurs individuelles ticker : skip silencieux ou propagation ?

**Question** : si `evaluate_filter_b` raise (unexpected), skip ticker
ou propager ?

**Reco Strategist** : **skip silencieux + log WARN** (cohérent
runner). Un ticker buggé ne doit pas empêcher les autres signaux.
`SignalEvalError` raised UNIQUEMENT sur erreurs définitives
non-récupérables (universe empty, macro STALE strict, etc.).

### PSE-Q9 — Tests data : MockDataProvider ou fixtures parquet réelles ?

**Question** : tests utilisent quoi ?

**Reco Strategist** : **MockOHLCVBundle factories** principalement
(cohérent `tests/strategy/test_filters.py` Phase 3a + `make_pending_order`
DEC-018). 2-3 tests integration avec **cached parquet fixtures**
existants `tests/fixtures/` pour valider end-to-end. Pas de fetch
yfinance réel dans pytest.

### PSE-Q10 — Smoke test manuel post-acceptance

**Question** : Trader fait smoke test manuel TWS paper ouvert post-Round 3 ?

**Reco Strategist** : **NON** côté Trader. Smoke test manuel = action
Jean-Yves (cohérent IB-Q10 héritage DEC-016). Trader livre tests
pytest CI uniquement. Smoke test manuel Jean-Yves post-DEC-021 :
- TWS paper account ouvert
- Run script `scripts/smoke_signal_eval.py` (à créer Round 3 si
  utile) qui : fetch yfinance + run `production_signal_eval()` + print
  PendingOrder list. **PAS de place_order** côté smoke (visualisation
  uniquement).

---

## 6. Cas extrêmes (PSE1-PSE8) → mapping tests

| ID | Cas | Test attendu |
|---|---|---|
| **PSE1** | FILTER A rejette macro (^GSPC < SMA20w) | `test_pse1_filter_a_rejects_returns_empty` |
| **PSE2** | Universe vide (Universe.all_tickers = ()) | `test_pse2_empty_universe_raises_signal_eval_error` |
| **PSE3** | Ticker manque dans ohlcv_bundles | `test_pse3_missing_bundle_skips_ticker_silent` |
| **PSE4** | earnings_lookup retourne None (FAIL-CLOSED Q3) | `test_pse4_no_earnings_skips_ticker` |
| **PSE5** | Tous filters A∧B∧C∧D pass, 1 PendingOrder produit | `test_pse5_qualified_ticker_produces_pending_order` |
| **PSE6** | Score below threshold | `test_pse6_low_score_skips_ticker` |
| **PSE7** | `evaluate_filter_b` raise unexpected | `test_pse7_filter_exception_skips_ticker_warn_log` |
| **PSE8** | Multiple tickers qualified | `test_pse8_multiple_tickers_returns_multiple_pending_orders` |

---

## 7. Tests attendus

### 7.1 Fichiers

```
tests/pipeline/test_signal_eval_production.py    (~250-350 lignes, ~20-25 tests)
tests/pipeline/_factories.py                     (+30-50 lignes — make_indices_frames + make_vix_frame)
```

### 7.2 Catégories

- **TestProductionSignalEval** (PSE1-PSE8 + 3-5 happy paths) : 12-15 tests.
- **TestEvaluateOneTicker** (helper privé) : 5-7 tests (B/C/D pass/fail, NaN handling).
- **TestPivotDetectors** (helpers privés) : 2-3 tests.
- **TestIntegrationCachedParquet** (2-3 tests avec fixtures parquet existants `tests/fixtures/`) : run sur 5 tickers reels + verify 0 régression vs runner.py output.

### 7.3 Coverage cible

≥ **90 %** combined `pipeline/signal_eval_production.py` (pattern wire
production — testable via mocks + integration avec parquet fixtures).
Plateau Bucket D acceptable sur :
- `except Exception` génériques wrapping strategy.* (skip ticker + log WARN).
- Branches FILTER D earnings edge cases (déjà couvert tests Phase 3a).

---

## 8. Conventions Phase 4-bis (héritage)

- **#1 symbolique** : factories `tests/pipeline/_factories.py` extension.
- **#2 anti-monotonicité** : filters A pass/fail + tickers qualified/rejected
  + earnings None/Some.
- **#3 types exhaustifs** : tous fields `PendingOrder` typés (cohérent
  `strategy/types.py:472-516`).
- **#4-bis cohérence brief↔code** :
  - GREP impératif Round 2 : signatures `evaluate_filter_a/b/c/d`,
    `compute_score`, `detect_pivot_horizontal`, `compute_levels`,
    `evaluate_pending_order`, `portfolio_engine` pipeline.
- **#6 coverage report par fichier au handoff**.
- **GF-2 délégué** (consommé par LivePipeline mode PAPER_TRADING).
- **GF-7 + GF-8**.

---

## 9. Interdits stricts

- ❌ Modifier `pipeline/live.py` (verrouillé DEC-020).
- ❌ Modifier `strategy/*` / `backtest/*` / `reporting/*` / `data/*` /
  `utils/*` / `broker/*` / `state/*` / `scheduler/*` (tous verrouillés
  DEC-001 → DEC-020).
- ❌ Modifier `configs/strategy_*.yaml` / autres configs verrouillés.
- ❌ Import private `_evaluate_ticker_friday` ou autres `_underscore`
  cross-module (cf. R3-D1 DEC-014).
- ❌ Fetch yfinance dans `production_signal_eval` (caller responsibility).
- ❌ Bypass FAIL-CLOSED Q3 ou NO FALLBACK Q4.
- ❌ Connexion IB réelle dans tests.
- ❌ Stocker credentials.
- ❌ `git push` (GF-1).

---

## 10. Pre-flight Round 2 (avant écriture code)

Trader doit en Round 2 :

1. Confirmer HEAD = `<commit ce brief>`.
2. **Grep #4-bis impératif** sur :
   - `evaluate_filter_a(sp500_weekly, nasdaq_weekly, vix_daily,
     macro_report, *, config, ref_date, a3_pivot_detector)` signature
     exact (`strategy/filters.py:60+`).
   - `evaluate_filter_b/c/d` signatures.
   - `compute_score` signature (`strategy/score.py`).
   - `detect_pivot_horizontal` signature (`strategy/pivot.py`).
   - `compute_levels` signature (`strategy/levels.py`).
   - `evaluate_pending_order` signature (`strategy/order_engine.py`).
   - `portfolio_engine` 3 fonctions séquentielles (cohérent RUN-Q L3
     lock) — `strategy/portfolio_engine.py`.
   - `PendingOrder` 9 fields exact (`strategy/types.py:472-516`).
   - `OHLCVBundle` signature (`data/providers.py`).
   - `Universe.all_tickers` accessor (`data/universe.py`).
   - `MacroFreshnessReport` consumed by FILTER A (cf. brief module 19
     §1 contrat #1 invariant).
3. Répondre aux 10 PSE-Q1..10 avec accept / contre-prop / RFC.
4. Estimer effort.
5. Signaler tout écart design v1.0 ↔ réalité.

### Format Round 2 attendu

```
=== Round 2 — Pre-code review brief_signal_eval_production_v1_0.md ===

§1 HEAD pré-code : <hash>
§2 Pre-flight grep #4-bis :
   - evaluate_filter_a signature : <vérifié>
   - evaluate_filter_b/c/d : <vérifié>
   - compute_score : <vérifié>
   - detect_pivot_horizontal : <vérifié>
   - compute_levels : <vérifié>
   - evaluate_pending_order : <vérifié>
   - portfolio_engine 3 fonctions : <vérifié>
   - PendingOrder fields : <vérifié 9 fields>
   - OHLCVBundle / Universe / MacroFreshnessReport : <vérifié>
§3 Réponses PSE-Q1..10 : <agree / contre-prop / RFC>
§4 API à étendre : <liste>
§5 Effort estimé : <S/M/L + heures>
§6 Écarts design↔réalité : <0 ou liste>
§7 Verdict : READY / BLOQUÉ / RFC
```

---

## 11. Livrable Round 3

### Code

- `src/trader_bot/pipeline/signal_eval_production.py` (~180-220 lignes).
- `src/trader_bot/pipeline/__init__.py` extension (re-exports).

### Tests

- `tests/pipeline/_factories.py` extension (+30-50 lignes —
  `make_indices_frames`, `make_vix_frame`).
- `tests/pipeline/test_signal_eval_production.py` (~250-350 lignes,
  ~20-25 tests).
- Coverage ≥ 90 % combined.

### Bridge

Append `bridge/inbox-strategist.md` avec verdict + coverage par fichier.

### Commits (3-4 séparés)

```
feat(pipeline): add SignalEvalError + production_signal_eval scaffold
feat(pipeline): implement production_signal_eval wiring strategy.* helpers
test(pipeline): cover PSE1-PSE8 + 20-25 tests signal_eval_production
trader: report Phase 4-bis signal_eval_production ACCEPTANCE READY
```

---

## 12. Effort estimé

**M (medium, 6-10h)** :
- Re-implémentation pattern `_evaluate_one_ticker` (~80 lignes) : 2-3h
- `production_signal_eval` orchestration (~100 lignes) : 2-3h
- Helpers privés (`_build_*_detector`) : 0.5-1h
- Factories extension (`make_indices_frames`, `make_vix_frame`) : 0.5-1h
- Tests PSE1-PSE8 + helpers + integration cached parquet : 2-3h
- Ruff + handoff : 0.5h

**Total estimé 6-10h** — plus court que estimation initiale IDEA-026
(8-12h) grâce à la précision audit follow-up §2.3 punch-list. Cohérent
pattern Phase 4 modules 15+16+17+18 rodé (~3.5h chacun module simple)
+ pipeline orchestrateur module 19 (~5.5h + 2.5h audit).

---

## 13. Note méta — Phase 4-bis = sub-phase wire (pas Phase 5)

Phase 4-bis livraison + DEC-021 acceptance → **paper trading effective
devient possible**. Path critique :

1. ✅ Phase 4 close STRUCTURELLE (DEC-016 → DEC-020) — tag
   `v1.1.0-phase-4-paper-trader`.
2. ⏳ Phase 4-bis (CE BRIEF) — wire faithful `production_signal_eval`.
3. DEC-021 acceptance Phase 4-bis.
4. (Optionnel) smoke test manuel Jean-Yves TWS paper ouvert.
5. Tag candidat `v1.1.1-phase-4bis-paper-trading-ready`.
6. **GO paper trading effective 6-8 semaines OU GO Phase 5** (dashboard
   + safety) selon décision Jean-Yves.

Phase 4-bis = **mini-phase** (~1 cycle module). Pas de mini-handoff
formel post-Phase 4-bis (juste DEC-021 + tag candidate).

---

*Brief implémentation Phase 4-bis `signal_eval_production.py` v1.0
rédigé par Claude Strategist le 12 mai 2026 sur demande Jean-Yves
(GO Phase 4-bis post-tag Phase 4 close). **Préalable critique paper
trading effective**. Discipline non-overlap : Trader Round 2 pre-code
review puis Strategist lock v1.1 si besoin puis Round 3 implémentation.
Pattern Phase 4 modules 15-19 reproduit (10 cycles successifs).*
