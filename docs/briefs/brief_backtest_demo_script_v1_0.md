# Brief express — `scripts/run_backtest_demo.py` (v1.0)

**Type** : Mini-cycle express — script utilitaire (PAS un module métier
`src/`). Format raccourci : pas de Round 2 pre-code review formel ; Round 3
implémentation directe avec checkpoint Strategist sur le résultat.
**Phase** : intercalation Phase 4 N+9-bis (avant module 15 Round 2 IBKR)
**Date Round 1** : 2026-05-11 (post-tag `v1.0.0-phase-3-complete`)
**Demandeur** : Jean-Yves (impatient de voir le bot tourner sur cours
réels avant Phase 4 IBKR paper).
**HEAD agent attendu** : `<commit ce brief>` ou plus récent

---

## 1. Objectif

Livrer un script `scripts/run_backtest_demo.py` qui exécute un
**backtest end-to-end** sur **vraies données yfinance** et produit le
**rapport HTML** (réutilisation `reporting.generate_report` DEC-015) pour
visualisation Jean-Yves dans son navigateur.

**Contrats** :
1. Script `scripts/` standalone — pas de modif `src/`.
2. **Vraies données yfinance** (pas de fixtures factices). Cache parquet
   réutilisé (`OHLCVCache` existant Phase 1).
3. Période **3 ans** par défaut (2022-01-01 → 2024-12-31) configurable
   via CLI.
4. Univers : **sous-ensemble fixe de ~20 tickers** S&P 500 (mega-caps
   liquides) pour fetch raisonnable sur connexion résidentielle.
5. Output : `out/backtest_<timestamp>/report.html` + artefacts
   (records.jsonl, events.jsonl, metadata.json, config.yaml,
   metrics.json, equity_curve.csv, regimes.csv).
6. Format `["html", "json"]` (skip PDF — weasyprint GTK+ unavailable
   Windows dev).
7. **Pas une commande CLI `trader-bot`** : c'est un script utilitaire,
   pas un point d'entrée pérenne. Phase 5 portera une vraie commande
   CLI `trader-bot backtest run` si besoin.

---

## 2. API CLI proposée (argparse standard, pas typer)

```bash
.venv/Scripts/python.exe scripts/run_backtest_demo.py \
    --start 2022-01-01 \
    --end 2024-12-31 \
    --tickers AAPL,MSFT,NVDA,GOOGL,AMZN \
    --strategy-config configs/strategy_shl_us_v1.1.yaml \
    --output-root out \
    [--refresh]            # force network refresh, bypass cache
    [--open]               # auto-open report.html in default browser
```

**Defaults** (si flags omis) :
- `--start` : 2022-01-01
- `--end` : 2024-12-31
- `--tickers` : 20 mega-caps hardcoded (cf. §3)
- `--strategy-config` : `configs/strategy_shl_us_v1.1.yaml`
- `--output-root` : `out`
- `--refresh` : False (utilise cache parquet si présent)
- `--open` : False

Logs sur stdout via loguru (cohérent DEC-006 pattern). Print du path
final HTML en fin de run.

---

## 3. Univers par défaut (hardcoded fallback)

```python
DEFAULT_TICKERS = (
    "AAPL", "MSFT", "NVDA", "GOOGL", "AMZN",
    "META", "TSLA", "AVGO", "ADBE", "COST",
    "LLY", "V", "JPM", "XOM", "WMT",
    "MA", "PG", "JNJ", "HD", "NFLX",
)
```

20 tickers ≈ 3 ans daily + weekly = ~40 fetch yfinance ≈ 5-10 min
première exécution (réseau dépendant), instantané après cache parquet.

Override via `--tickers AAPL,MSFT,...` accepté pour expérimentation.

---

## 4. Flow d'exécution

```
1. parse_args() + validate dates
2. configure_logging() (INFO level)
3. Build OHLCVCache + YFinanceProvider
4. Fetch daily OHLCV for each ticker (loop, with cache).
   - On fetch failure: log WARNING, skip ticker, continue.
   - If 0 tickers fetched: abort with clear error.
5. Fetch weekly OHLCV identically.
6. Fetch SPY daily for the SAME period (needed by regimes module).
7. Load strategy config via load_strategy_config().
8. Build BacktestConfig (start, end, universe inline, warm_up_years=1).
9. Call run_backtest(config, ohlcv_bundles) from backtest.runner.
   - This is where Phase 3b modules 11 (runner) + 1-10 (strategy filters,
     score, pivot, levels, state_machine, exits, trade_log, portfolio,
     order_engine, regimes) all converge.
10. Build artifacts dir: out/backtest_<UTC timestamp>/
11. Call generate_report(result, config, spy_history, output_dir,
    formats=["html","json"], rf_annual=0.04, top_n_trades=10,
    initial_capital_eur=10000.0)
12. Print summary table on stdout: HEAD KPIs + paths of every file.
13. If --open: webbrowser.open(report.html absolute path).
14. Exit 0 on success, 1 on aborted-fetch / 2 on runtime exception.
```

---

## 5. Détails techniques

### 5.1 Réutilisation Phase 3b — RIEN à réécrire

Le script est ~150-200 lignes max. Toute la logique est déjà dans `src/` :

| Composant utilisé | Provenance |
|---|---|
| `OHLCVCache`, `YFinanceProvider` | `data.cache` + `data.providers` (Phase 1) |
| `load_strategy_config` | `strategy.config` (Phase 3a) |
| `BacktestConfig`, `BacktestResult` | `backtest.types` (DEC-012/013) |
| `run_backtest` | `backtest.runner` (DEC-007 → DEC-012) |
| `generate_report` | `reporting` (DEC-014/015) |
| `configure_logging`, `logger` | `utils.logging` (DEC-006) |

Aucun appel hors façade publique. Pas d'import `_underscore_private`.

### 5.2 Gestion des erreurs réseau yfinance

- **Timeout explicite** : déjà géré dans `YFinanceProvider` (Phase 1).
- **Ticker non-trouvé** : log WARNING + skip + continue. Pas d'abort.
- **0 ticker fetched** : abort `sys.exit(1)` avec message clair.
- **Earnings FAIL-CLOSED** : si `runner` refuse un trade faute d'earnings
  data, c'est le comportement attendu (CLAUDE.md décision Q3 verrouillée).

### 5.3 Sortie stdout (fin de run)

```
============================================================
BACKTEST DEMO — out/backtest_20260511_220000/
============================================================
Period      : 2022-01-01 → 2024-12-31
Tickers     : 20 (AAPL, MSFT, NVDA, ...)
Trades      : 47 executed / 12 cancelled
Win rate    : 58.5%
Expectancy  : 0.85 R
Sharpe      : 1.42
Max DD      : -8.3%

Files :
  report.html        125.4 KB
  records.jsonl       34.2 KB
  events.jsonl        28.1 KB
  metrics.json         6.8 KB
  equity_curve.csv    35.6 KB
  regimes.csv         18.2 KB
  metadata.json        0.6 KB
  config.yaml          3.8 KB

Open in browser :
  start out/backtest_20260511_220000/report.html
```

---

## 6. Open questions express (BTD-Q1..5)

### BTD-Q1 — Univers par défaut

**Question** : 20 mega-caps hardcoded acceptable ? Ou plus / moins ?

**Reco Strategist** : 20 hardcoded OK pour démo. Trader peut ajuster
selon expérience yfinance latency (si > 15 min sans cache, réduire à 10).

### BTD-Q2 — Période par défaut

**Question** : 2022-01-01 → 2024-12-31 (3 ans) ? Ou 5 ans (2020-2024) ?

**Reco Strategist** : **3 ans** pour démo. 5 ans accessible via CLI
`--start 2020-01-01`. Le SHL-US v1.1 cible swing weekly, 3 ans donne
~150 semaines = suffisant pour démontrer la stratégie sans surcharger
fetch initial.

### BTD-Q3 — Auto-open browser

**Question** : `--open` flag avec `webbrowser.open()` ?

**Reco Strategist** : **OUI**, mais OFF par défaut. Trader teste sur
sa machine que `start <path>` Windows fonctionne via `webbrowser`
module stdlib.

### BTD-Q4 — Comportement si fetch yfinance échoue

**Question** : skip ticker + warn, ou abort ?

**Reco Strategist** : **skip + warn**, sauf si 0 tickers fetched
(abort). Cohérent CLAUDE.md « pas de fallback EUR/USD → no trade »
mais ici on est en backtest, pas en placement live — résilience > strict.

### BTD-Q5 — Warmup years

**Question** : `BacktestConfig.warm_up_years` à combien ?

**Reco Strategist** : **1 an** (par défaut Phase 3b). Le pipeline a
besoin de SMA200, pivot detection rolling, regime SMA200 SPY. 1 an
suffit pour warmup. Si Trader observe des NaN au début, on bumpe à 1.5.

---

## 7. Livrable Round 3 (pas de Round 2 formel — script utilitaire)

### Code

- `scripts/run_backtest_demo.py` (~150-200 lignes).

### Pas de tests automatisés

Cohérent autres scripts utilitaires (`scripts/build_pivot_fixtures.py`,
`scripts/refresh_macro_calendar.py`, `scripts/refresh_universe.py` —
aucun ne couvre `tests/` ni `--cov`). Le script est validé par
**exécution manuelle** : Trader run une fois, vérifie l'output, partage
Jean-Yves screenshot ou copie stdout.

Coverage **N/A** pour les scripts/. Le code que le script utilise
(`backtest.runner`, `reporting.generate_report`, `data.providers`,
etc.) est déjà 92-100 % couvert par la suite Phase 3b (755 tests).

### Bridge

Append `bridge/inbox-strategist.md` avec verdict + path absolu du
rapport HTML produit + stdout summary (KPIs).

### Commits (2-3 séparés)

```
feat(scripts): add run_backtest_demo.py for yfinance end-to-end demo
docs(scripts): document usage in README or inline docstring
trader: report run_backtest_demo livré + rapport HTML produit
```

### Pas de modification

- ❌ Aucune modification `src/trader_bot/*` (verrouillé Phase 3b).
- ❌ Aucune modification `configs/strategy_*.yaml`.
- ❌ Aucune modification `pyproject.toml` (toutes deps déjà installées
  Phase 3b).
- ❌ Pas de tests `tests/scripts/` (les scripts utilitaires n'ont pas
  de coverage tracking — cohérent répertoire `scripts/` existant).

---

## 8. Conventions héritées Phase 3b

- **Logging structured** : configure_logging() puis logger.info / warning /
  error.
- **Type hints** partout (cohérent CLAUDE.md).
- **Pas de magic numbers** : constantes au top du fichier.
- **Docstring** : module-level + chaque fonction publique (Google style).
- **Import order** : stdlib → third-party → local (I001, DEC-004).
- **Ruff clean** sur le script.
- **GF-8** : `git status --short` clean avant claim ACCEPTANCE READY.

---

## 9. Effort estimé

**S (small, 3-4h)** :
- argparse + main flow : 1h
- fetch loop + error handling : 1h
- runner integration + report generation : 1h
- test manuel + ajustements + stdout summary : 1h

Pas d'effort tests automatisés (N/A pour scripts/).

---

## 10. Vigilance Bucket A (rappel)

Module pure-glue (script orchestrateur top-level). Si Trader observe
un crash du `runner.run_backtest()` sur les vraies données yfinance
qui n'apparaissait pas dans la suite mockée → **STOP escalation** vers
Strategist (probable nouveau Bucket A latent caché par les fixtures
tests). Cf. trilogy Bucket A runner DEC-008/009/010/011 — les vraies
données peuvent révéler des cas-limites non couverts par les fixtures
synthetic.

Si tout passe sans crash → ⓟ confirmation supplémentaire que runner.py
est production-ready.

---

## 11. Note méta — pourquoi ce mini-cycle existe

Jean-Yves a demandé à **voir le bot tourner sur cours réels** avant
d'engager Phase 4 IBKR paper. Ce script répond à ce besoin sans
toucher au path critique Phase 4 (Trader fait B en parallèle ou
intercalation rapide, puis enchaîne module 15 Round 2).

Coût : ~3-4h Trader. Bénéfice : confiance Jean-Yves + validation
production-readiness Phase 3b end-to-end + dernière chance de
détecter un Bucket A latent runner.py avant Phase 4.

**Path critique Phase 4 inchangé**. Tag candidat
`v1.1.0-phase-4-paper-trader` toujours cible juillet 2026.

---

*Brief express script demo backtest yfinance v1.0 rédigé par Claude
Strategist le 11 mai 2026 sur demande Jean-Yves. Mini-cycle Round 3
direct (pas de Round 2 formel — format pre-code review réservé aux
modules métier `src/`).*
