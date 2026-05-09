# Brief implémentation — `backtest/data_feeder.py` (v1.1)

**Module** : `backtest/data_feeder.py`
**Phase** : 3b — module 10 (orchestration temporelle, partie 2/2)
**Source spec** : `phase_3b_module_10_round_1.md` + `phase_3b_module_10_round_2.md` + `backtest_engine_design.md` §5.2 + brief CA v1.1 §3.5 (consommation `actions_window`)
**Source design** : ce brief
**Tests cibles** : `tests/backtest/test_data_feeder.py`
**Coverage cible** : ≥ 90 %
**Dépendances code** :
- `data/cache.py` — `OHLCVCache.get(ticker, frequency) -> tuple[DataFrame, DataFrame, dict] | None` (C-1 amendé v1.1)
- `data/providers.py` — `OHLCVBundle.adjusted` schema (R2-3)
- `data/indicators.py` — `resample_to_weekly(daily, rule=WEEKLY_RULE) -> pd.DataFrame` (C-3 amendé v1.1)
- `strategy/types.py` — `DailyBar` schema 6 champs sans `ticker` (C-2 amendé v1.1)
- `pandas` (DataFrame slicing, reindex)
- `loguru` (logging MEDIUM)
- `yfinance` (fallback FX init uniquement, R2-9 Option α)
**Pas de dépendance sur** : modules `strategy/*` (sauf types `DailyBar`), modules `backtest/*` (sauf data_feeder.py lui-même)
**Auteurs spec** : Claude Strategist + Jean-Yves
**Date lock v1.0** : 4 mai 2026
**Date amendement v1.1** : 4 mai 2026 (corrections post pre-code review #4-bis)
**Path cible repo** : `dev/trader-bot/docs/briefs/brief_data_feeder_v1_1.md`

---

## Changelog v1.0 → v1.1

Corrections éditoriales appliquées suite à 3 conflits brief↔code surfacés par l'agent en pre-code (procédure `workflow_phase_3b.md` — dérive bloquée). Aucune décision FEED-1 à FEED-15, DEC-A, ou DEC-B modifiée. Le code livré suivra la v1.1.

1. **C-1 `OHLCVCache.get` retourne `None` sur cache miss, ne lève PAS `KeyError`** : Le code livré `data/cache.py:67-93` retourne `None` (pas d'exception) quand `ohlcv_path.is_file()` est False. Le pattern brief v1.0 `try: cache.get(...) except KeyError:` ne catcherait jamais → cache miss silencieux + `TypeError` au destructuring `ohlcv, actions, _ = None`. **Option A (recommandée agent + retenue)** : remplacer `try/except KeyError` par `if cached is None: skip`. Pattern `if/continue` cohérent fidélité code livré.

2. **C-2 `DailyBar` a 6 champs, PAS 7 (pas de `ticker`)** : Le code livré `types.py:316-330` définit `DailyBar(date, open, high, low, close, volume)` sans champ `ticker`. Le helper `_row_to_daily_bar` v1.0 §4.3 lèverait `TypeError: DailyBar.__init__() got an unexpected keyword argument 'ticker'`. Famille identique à C-1 module 6 (`ExitAction(qty, execution_price, reason)` vs brief `(reason, price, qty, date)`) et brief CA v1.1 C-1. **Option A (recommandée agent + retenue)** : retirer `ticker=ticker` du call `DailyBar(...)`. Le helper conserve `ticker` en argument (pour future utilité tracing/log) mais ne le propage pas au type. Le runner propage `ticker` séparément à côté du `DailyBar` au runtime — pattern déjà utilisé par tous les modules 4-7.

3. **C-3 `resample_to_weekly` vit dans `data/indicators.py`, PAS `utils/timeframes.py`** : Le code livré `utils/timeframes.py` ne contient que `Frequency` Literal + `validate_frequency()`. La fonction `resample_to_weekly(daily, rule=WEEKLY_RULE)` vit en `data/indicators.py:100` et est re-exportée via `data/__init__.py:13`. Le pattern brief v1.0 `from trader_bot.utils import timeframes` lèverait `ImportError`. **Option A (recommandée agent + retenue)** : `from trader_bot.data.indicators import resample_to_weekly` (forme directe, cohérent avec convention import explicite Phase 3b — la forme via `data` re-export est aussi acceptable mais l'import direct est plus traçable).

Ces corrections sont **éditoriales uniquement** : aucune décision FEED-1 à FEED-15, DEC-A, ou DEC-B modifiée, aucun changement sémantique. Le brief v1.1 est le source de référence pour l'implémentation.

**Note méta** : la v1.0 avait été rédigée en assumant 3 hypothèses cohérentes mais imprécises sur les surfaces data layer Phase 1 (cache miss exception, schema DailyBar avec ticker, localisation timeframes utility). L'engagement #4-bis a permis de surfacer ces 3 divergences en pre-code, conformément à son intent. Pattern Phase 3b 5/5 cohérent post modules 6-9.

---

## 1. Objectif

(inchangé v1.0)

---

## 2. Décisions verrouillées (FEED-1 → FEED-15) — amendées v1.1

| ID | Décision | Justification |
|---|---|---|
| **FEED-1** | 5 méthodes publiques : `trading_dates`, `bar_at`, `weekly_history`, `fx_rate`, `actions_window` | DEC-A Round 2 ajoute `actions_window`. |
| **FEED-2** | Signature ctor : `(universe, start_date, end_date, cache, fx_ticker="EURUSD=X")` | DI pattern. |
| **FEED-3** | Construction eager + pré-resampling weekly à l'init | R2-6. |
| **FEED-4** | DEC-A : `actions_window(ticker, start_date, end_date) -> pd.DataFrame` | Module 7 consume CA-Q16. |
| **FEED-5** | DEC-B : cache miss partiel toléré (Option α) | B4.4. |
| **FEED-6** | FX EURUSD : `pd.Series` séparée, pas dans `_daily_bundles` | EURUSD ≠ ticker action. |
| **FEED-7** | FX cache miss → fetch yfinance fallback init (Option α R2-9) | 1 fetch léger acceptable. |
| **FEED-8** | Forward-fill FX via `reindex(trading_dates, method="ffill")` à l'init | Pré-rempli = O(1). |
| **FEED-9 (amendé v1.1 C-2)** | Helper privé `_row_to_daily_bar(self, ticker, day, row) -> DailyBar` — `ticker` conservé en argument, **mais pas propagé au constructeur DailyBar** (qui n'a pas ce champ) | C-2 Option A : fidélité au code livré, ticker propagé séparément par le runner. |
| **FEED-10** | Attribut public `effective_universe: tuple[str, ...]` exposé | Métadonnée traçable. |
| **FEED-11** | Lookup interne par `date` (stdlib), pas `pd.Timestamp` | Cohérent INV-1 frozen+slots. |
| **FEED-12 (amendé v1.1 C-1)** | `OHLCVCache.get(ticker, "daily")` retourne `tuple[DataFrame, DataFrame, dict] \| None`. **Test `if cached is None: skip` au lieu de `try/except KeyError`** | C-1 Option A : fidélité au code livré (`data/cache.py:67-93` retourne None, pas exception). |
| **FEED-13** | `trading_dates` = union des dates daily de tous les tickers chargés (B4.5) | Tolère IPO/delisting. |
| **FEED-14** | Skip ticker silencieusement si bars dans `[start_date, end_date]` est vide post-cache | Cas IPO post `end_date` ou delisting pre `start_date`. |
| **FEED-15** | `RuntimeError("DataFeeder init failed: no tickers loaded")` si `effective_universe` vide post-init | DEC-B fatal case. |
| **FEED-16 (NEW v1.1 C-3)** | Import `resample_to_weekly` depuis `trader_bot.data.indicators` (pas `utils.timeframes`) | C-3 Option A : fidélité au code livré (`data/indicators.py:100`). |

---

## 3. Surface API

### 3.1 Imports et signature classe (amendée v1.1 C-3)

```python
"""Eager-loading data layer for backtest runs.

Loads all daily OHLCV bundles + EURUSD FX series from OHLCVCache at init.
Pre-resamples weekly bundles for O(1) weekly_history access.

Read-only. No live yfinance fetch except FX init fallback (R2-9).
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date

import pandas as pd
from loguru import logger

from trader_bot.data.cache import OHLCVCache
from trader_bot.data.indicators import resample_to_weekly  # ← C-3 v1.1
from trader_bot.strategy.types import DailyBar


class DataFeeder:
    """Eager-loading OHLCV access layer for backtest runs.
    
    [Docstring inchangé v1.0]
    """
    
    universe_input: tuple[str, ...]
    effective_universe: tuple[str, ...]
    start_date: date
    end_date: date
    
    def __init__(
        self,
        universe: Iterable[str],
        start_date: date,
        end_date: date,
        cache: OHLCVCache,
        fx_ticker: str = "EURUSD=X",
    ) -> None: ...
    
    # ----- Public API (5 methods) -----
    
    def trading_dates(self) -> tuple[date, ...]: ...
    def bar_at(self, ticker: str, day: date) -> DailyBar | None: ...
    def weekly_history(self, ticker: str, as_of: date) -> pd.DataFrame | None: ...
    def fx_rate(self, day: date) -> float | None: ...
    def actions_window(
        self, ticker: str, start_date: date, end_date: date,
    ) -> pd.DataFrame: ...
```

### 3.2 Détail méthodes publiques

(inchangé v1.0)

---

## 4. Pseudo-code (amendé v1.1)

### 4.1 `__init__` (amendé v1.1 C-1, C-3)

```python
def __init__(
    self,
    universe: Iterable[str],
    start_date: date,
    end_date: date,
    cache: OHLCVCache,
    fx_ticker: str = "EURUSD=X",
) -> None:
    self.universe_input = tuple(universe)
    self.start_date = start_date
    self.end_date = end_date
    
    # ----- 1. Load daily bundles per ticker (cache only)
    self._daily_bundles: dict[str, pd.DataFrame] = {}
    self._actions: dict[str, pd.DataFrame] = {}
    
    skipped_cache_miss: list[str] = []
    skipped_empty_window: list[str] = []
    
    for ticker in self.universe_input:
        # C-1 v1.1: cache.get returns None on miss (NOT KeyError)
        cached = cache.get(ticker, "daily")
        if cached is None:
            skipped_cache_miss.append(ticker)
            continue
        
        # FEED-12 amendé v1.1: tuple destructuring 3 elements
        ohlcv_df, actions_df, _metadata = cached
        
        # Slice to backtest window
        ohlcv_window = ohlcv_df.loc[
            pd.Timestamp(start_date):pd.Timestamp(end_date)
        ]
        
        if ohlcv_window.empty:
            skipped_empty_window.append(ticker)
            continue
        
        actions_window_full = actions_df.loc[
            pd.Timestamp(start_date):pd.Timestamp(end_date)
        ]
        
        self._daily_bundles[ticker] = ohlcv_window
        self._actions[ticker] = actions_window_full
    
    # ----- 2. DEC-B fatal check
    if not self._daily_bundles:
        raise RuntimeError(
            f"DataFeeder init failed: no tickers loaded "
            f"(input universe size: {len(self.universe_input)}, "
            f"cache miss: {len(skipped_cache_miss)}, "
            f"empty window: {len(skipped_empty_window)})"
        )
    
    self.effective_universe = tuple(sorted(self._daily_bundles.keys()))
    
    if skipped_cache_miss:
        logger.warning(
            "DataFeeder: cache miss for {} tickers (first 5: {})",
            len(skipped_cache_miss), skipped_cache_miss[:5],
        )
    if skipped_empty_window:
        logger.warning(
            "DataFeeder: empty bars in window for {} tickers (first 5: {})",
            len(skipped_empty_window), skipped_empty_window[:5],
        )
    
    # ----- 3. Compute trading_dates union (FEED-13, B4.5)
    all_dates: set[date] = set()
    for df in self._daily_bundles.values():
        all_dates.update(ts.date() for ts in df.index)
    self._trading_dates: tuple[date, ...] = tuple(sorted(all_dates))
    
    # ----- 4. Pre-resample weekly bundles (R2-6, FEED-3, FEED-16 v1.1 C-3)
    self._weekly_bundles: dict[str, pd.DataFrame] = {}
    for ticker, daily_df in self._daily_bundles.items():
        weekly_df = resample_to_weekly(daily_df)              # ← C-3 v1.1
        self._weekly_bundles[ticker] = weekly_df
    
    # ----- 5. Load FX series (FEED-6, FEED-7, FEED-8)
    self._fx_series: pd.Series = self._load_fx_series(fx_ticker, cache)
    
    # Forward-fill FX on trading_dates (FEED-8)
    daily_index = pd.DatetimeIndex([
        pd.Timestamp(d) for d in self._trading_dates
    ])
    self._fx_series = self._fx_series.reindex(daily_index, method="ffill")
    
    logger.info(
        "DataFeeder init OK: {}/{} tickers loaded, {} trading_dates, "
        "{} weekly bars total, FX series len={}",
        len(self.effective_universe), len(self.universe_input),
        len(self._trading_dates),
        sum(len(df) for df in self._weekly_bundles.values()),
        len(self._fx_series),
    )
```

### 4.2 `_load_fx_series` (helper privé, amendé v1.1 C-1)

```python
def _load_fx_series(self, fx_ticker: str, cache: OHLCVCache) -> pd.Series:
    """Load EURUSD close series. Cache-first, fallback to yfinance (R2-9 Option α).
    
    Returns:
        pd.Series indexed by pd.DatetimeIndex (timezone-naive),
        values = close USD per EUR.
    
    Raises:
        RuntimeError: if both cache miss AND yfinance fetch fail.
    """
    # 1. Try cache first (C-1 v1.1: None check, not exception)
    cached = cache.get(fx_ticker, "daily")
    if cached is not None:
        ohlcv_df, _actions, _metadata = cached
        return ohlcv_df["close"].copy()
    
    # 2. Fallback yfinance fetch (Option α)
    logger.warning(
        "DataFeeder: FX cache miss for {}, fetching from yfinance "
        "(this is acceptable for FX init, not for tickers actions)",
        fx_ticker,
    )
    
    try:
        import yfinance as yf
        df = yf.Ticker(fx_ticker).history(
            start=self.start_date,
            end=self.end_date,
            auto_adjust=False,
        )
    except Exception as e:
        raise RuntimeError(
            f"DataFeeder init failed: cannot fetch FX series {fx_ticker} "
            f"(cache miss + yfinance error: {e})"
        ) from e
    
    if df.empty:
        raise RuntimeError(
            f"DataFeeder init failed: yfinance returned empty FX series "
            f"for {fx_ticker} on [{self.start_date}, {self.end_date}]"
        )
    
    # yfinance returns capitalized columns
    return df["Close"].copy()
```

### 4.3 `_row_to_daily_bar` (helper privé, amendé v1.1 C-2)

```python
def _row_to_daily_bar(
    self, ticker: str, day: date, row: pd.Series,
) -> DailyBar | None:
    """Convert a pandas Series (row from adjusted OHLCV) into a typed DailyBar.
    
    Returns None if any OHLC value is NaN (defensive, rare for adjusted bundles).
    
    C-2 v1.1: ticker is kept in signature (for potential future tracing/log use)
    but is NOT propagated to DailyBar constructor (DailyBar has 6 fields, no ticker).
    The caller (runner) tracks ticker separately alongside DailyBar at runtime,
    pattern already used by modules 4-7.
    """
    import math
    
    open_v = float(row["open"])
    high_v = float(row["high"])
    low_v = float(row["low"])
    close_v = float(row["close"])
    volume_v = float(row["volume"])
    
    if any(math.isnan(v) for v in (open_v, high_v, low_v, close_v)):
        return None
    
    # C-2 v1.1: DailyBar has 6 fields, no `ticker` parameter
    return DailyBar(
        date=day,
        open=open_v,
        high=high_v,
        low=low_v,
        close=close_v,
        volume=volume_v,
    )
```

**Note méta C-2** : `ticker` est conservé en argument du helper privé pour 2 raisons :
- Future utilité tracing/log (e.g. `logger.debug("bar_at({}, {}): NaN guard hit", ticker, day)`)
- Symétrie API avec `bar_at(self, ticker, day)` (le helper interne consomme les mêmes args + le row)

Aucune divergence sémantique : le `DailyBar` retourné porte le minimum nécessaire (date + OHLCV), le ticker est tracé par le caller.

### 4.4 `bar_at` (inchangé v1.0)

```python
def bar_at(self, ticker: str, day: date) -> DailyBar | None:
    if ticker not in self._daily_bundles:
        return None
    
    daily_df = self._daily_bundles[ticker]
    timestamp = pd.Timestamp(day)
    
    if timestamp not in daily_df.index:
        return None
    
    row = daily_df.loc[timestamp]
    return self._row_to_daily_bar(ticker, day, row)
```

### 4.5 `weekly_history`, `fx_rate`, `actions_window`, `trading_dates`

(inchangés v1.0 — voir brief v1.0 §4.5 à §4.8)

---

## 5. Cas extrêmes documentés (DF1-DF33)

(inchangés v1.0)

---

## 6. Tests requis

### 6.1 Fichier `tests/backtest/test_data_feeder.py`

Coverage cible ≥ 90 %.

### 6.2 Plan de tests (22-28 tests) — amendé v1.1

Sections 1-9 inchangées vs v1.0, à l'exception des 3 ajustements suivants :

#### Ajustement test 5 (DF2 cache miss partiel) — amendé v1.1 C-1

**v1.0** : assume `cache.get` lève `KeyError` sur miss → patch / mock leve `KeyError`.
**v1.1** : `cache.get` retourne `None` sur miss → fixture cache préparée avec 2/3 tickers populated, 3ème ticker non-populated → `cache.get(ticker_absent, "daily")` retourne `None` naturellement.

**Avantage v1.1** : test plus simple (pas de mock exception), comportement réel du cache exercé.

#### Ajustement test 12 (DF11 `bar_at` nominal) — amendé v1.1 C-2

**v1.0** : asserts `bar.ticker == "AAPL"`.
**v1.1** : asserts `bar.date == day`, `bar.open == ...`, `bar.high == ...`, etc. (pas d'assertion sur `bar.ticker` car le champ n'existe pas).

**Note** : si test integration runner (module 11) a besoin de tracer le ticker, c'est le runner qui le fait via une variable locale `(ticker, bar)`. Pas la responsabilité du test data_feeder.

#### Ajustement test 28 (test integration mini) — amendé v1.1 C-3

**v1.0** : import implicite `from trader_bot.utils import timeframes`.
**v1.1** : pattern import direct `from trader_bot.data.indicators import resample_to_weekly` aligné avec implémentation `data_feeder.py` (le test ne fait pas l'import lui-même mais valide que le DataFeeder ne crash pas à l'init avec `resample_to_weekly` correct).

### 6.3 Fixtures factories à fournir — amendé v1.1

```python
# tests/backtest/conftest.py (extension recommandée)

@pytest.fixture
def fake_cache(tmp_path) -> OHLCVCache:
    """Build a temp-dir OHLCVCache for isolated tests.
    
    Use cache.put(ticker, "daily", ohlcv, actions, metadata) to populate.
    Use cache.get(ticker, "daily") which returns None on miss (C-1).
    """
    return OHLCVCache(cache_dir=tmp_path)

def make_daily_ohlcv(
    start: date, n_days: int,
    open_pattern: list[float] | None = None,
    close_pattern: list[float] | None = None,
    ...
) -> pd.DataFrame:
    """Build a synthetic daily OHLCV DataFrame for tests.
    Skip weekends + US holidays naturally.
    Columns: ['open', 'high', 'low', 'close', 'volume'] (lowercase, cohérent providers.py)."""
    ...

def make_actions_df(
    splits: dict[date, float] | None = None,
    dividends: dict[date, float] | None = None,
) -> pd.DataFrame:
    """Build OHLCVBundle.actions-shaped DataFrame for tests.
    Cohérent helper module 7 existant tests/strategy/conftest.py."""
    ...

def make_fx_series(
    start: date, n_days: int, base_rate: float = 1.10,
) -> pd.Series:
    """Build synthetic EURUSD close series."""
    ...
```

---

## 7. YAML / Config Pydantic

(inchangé v1.0) **Aucun pour le module 10 lui-même.**

---

## 8. Critères d'acceptation revue stratège (amendés v1.1)

- [ ] FEED-1 à FEED-16 (NEW v1.1) implémentés conformément
- [ ] DEC-A : 5ème méthode `actions_window` exposée et testée
- [ ] DEC-B : cache miss partiel toléré, fatal si zéro
- [ ] **C-1 v1.1 : pattern `if cached is None: skip` (pas `try/except KeyError`)**
- [ ] **C-2 v1.1 : `DailyBar(date, open, high, low, close, volume)` 6 champs sans `ticker`. Helper `_row_to_daily_bar` garde `ticker` en arg mais ne le propage pas**
- [ ] **C-3 v1.1 : import `from trader_bot.data.indicators import resample_to_weekly`**
- [ ] Eager loading + pré-resampling weekly à l'init
- [ ] FX EURUSD séparé, fallback yfinance fetch init si cache miss
- [ ] Forward-fill FX via `reindex(method="ffill")` à l'init
- [ ] `effective_universe: tuple[str, ...]` sorted asc, exposé public
- [ ] `bar_at` retourne `DailyBar | None`, `None` silent sur absences
- [ ] `weekly_history` retourne `pd.DataFrame | None`, copy défensive
- [ ] `fx_rate` retourne `float | None`, forward-filled
- [ ] `actions_window` retourne `pd.DataFrame` (vide si absent), copy défensive
- [ ] `trading_dates()` retourne `tuple[date, ...]` consommable par `Clock` ctor
- [ ] Conversion `pd.Timestamp(date)` ↔ `date` cohérente partout
- [ ] Aucune mutation internal state post-init
- [ ] Logging MEDIUM : warnings cache miss / empty window / FX fallback à l'init
- [ ] Aucun logging DEBUG en boucle
- [ ] 28 tests présents et verts (cible 22-28, marge OK)
- [ ] 476 + 22 (clock v1.1) tests Phase 3b cumulés toujours verts (zéro régression)
- [ ] Coverage `data_feeder.py` ≥ 90 %
- [ ] `ruff check` propre
- [ ] Naming Python lowercase strict
- [ ] Pas d'import `strategy/*` (sauf types `DailyBar`)
- [ ] Pas d'import `backtest/*` (sauf data_feeder.py lui-même)
- [ ] Test integration mini `Clock(feeder.trading_dates())` smoke test passe

---

## 9. Glossaire types (amendé v1.1)

| Type | Origine | Rôle dans `data_feeder.py` |
|---|---|---|
| `DataFeeder` | NOUVEAU (`backtest/data_feeder.py`) | Classe principale, eager loading |
| `DailyBar` | Existant (`strategy/types.py`, modules 1-5), **6 champs sans `ticker` (C-2 v1.1)** | Type retourné par `bar_at` |
| `OHLCVCache` | Existant Phase 1 (`data/cache.py`), **`get` retourne `tuple \| None` (C-1 v1.1)** | Injecté en DI au ctor |
| `OHLCVBundle` (implicite) | Existant Phase 1 (`data/providers.py`) | Schema implicite via destructuring 3-tuple `(ohlcv, actions, metadata)` |
| `resample_to_weekly` | Existant (`data/indicators.py`, **C-3 v1.1**) | Fonction utilitaire pré-resampling à l'init |
| `pd.DataFrame` | pandas | Type interne `_daily_bundles`, `_weekly_bundles`, `_actions` |
| `pd.Series` | pandas | Type interne `_fx_series` |
| `pd.Timestamp` | pandas | Conversion `date` → `pd.Timestamp` à l'accès |
| `pd.DatetimeIndex` | pandas | Index de DataFrames internes |
| `date` | stdlib `datetime` | Type des arguments publics et `DailyBar.date` |
| `Iterable[str]` | stdlib `collections.abc` | Type ctor argument `universe` |
| `tuple[str, ...]` | stdlib | Type `universe_input`, `effective_universe` |
| `tuple[date, ...]` | stdlib | Type `_trading_dates` |
| `loguru.Logger` | loguru | Logging MEDIUM |

Aucun import depuis `strategy/*` autre que `DailyBar`. Aucun import depuis `backtest/*` autre que self.

**Imports clés v1.1 (rappel)** :
```python
from trader_bot.data.cache import OHLCVCache
from trader_bot.data.indicators import resample_to_weekly      # ← C-3 v1.1
from trader_bot.strategy.types import DailyBar                  # 6 champs, C-2 v1.1
```

---

## 10. Notes de relecture (engagements #4, #4-bis)

### Engagement #4 — Cohérence interne brief v1.1

Vérifications signatures ↔ pseudo-code ↔ critères acceptation : OK (mapping 1-1 maintenu post-amendement). Helper `_row_to_daily_bar` signature inchangée mais corps amendé pour ne plus passer `ticker=` au constructeur `DailyBar`.

### Engagement #4-bis — Pre-code review agent (executé Round 3)

**Statut** : ✅ Effectué. 5 conflits surfacés au total (3 sur data_feeder, 2 sur clock). Arbitrages Option A × 3 + a + α retenus. Brief v1.1 amendé.

**Surfaces clean** (pour traçabilité) :
- `OHLCVCache.put` signature conforme `put(ticker, frequency, ohlcv, actions=None, metadata=None)` matches brief
- Timezone DatetimeIndex tz-naïve par défaut (parquet roundtrip)
- `yfinance.history(auto_adjust=False)` valide (yfinance 0.2.40 dep existant)

---

## 11. Prochaine étape

### Cycle implémentation agent (post brief v1.1 + brief clock v1.1)

1. ✅ Pre-code review #4-bis effectué — 5 conflits surfacés, arbitrages locked
2. ✅ Briefs v1.1 amendés (clock + data_feeder)
3. **À faire — Agent implémente** :
   - Extension Protocol `strategy/types.py` (Clock + `@runtime_checkable`, brief Clock v1.1)
   - `backtest/clock.py` (brief Clock v1.1)
   - Extension `_StubClock` dans `tests/strategy/test_corporate_actions.py` (brief Clock v1.1 §3.3)
   - `backtest/data_feeder.py` (ce brief)
   - `tests/backtest/test_clock.py` (~22 tests)
   - `tests/backtest/test_data_feeder.py` (~28 tests)
   - Extension `tests/backtest/conftest.py` (fixtures helpers, ce brief §6.3)
4. Validation :
   - `pytest` cumul Phase 3b verts (cible ~526 = 476 baseline + 22 clock + 28 data_feeder)
   - `ruff check` propre
   - Coverage ≥ 90 % par fichier
   - Module 7 corporate_actions 34 tests existants toujours verts (validation B-2 non-régression)
5. Commits :
   - **Option A recommandée** : 1 commit unique `module 10: backtest/clock.py + data_feeder.py + types.Clock extension + _StubClock extended`
   - Option B : 2 commits séparés (clock part 1 + data_feeder part 2). Recommandée si refactor types.py révèle régressions module 7 inattendues à isoler.

### Estimation effort cumul module 10 (post v1.1)

- Agent : 1 journée (modules combinés clock + data_feeder + types.py extension + `_StubClock` extension + 50 tests)
- Stratège : 1-2 heures revue + acceptance
- Cumul Round 3 module 10 : 1 journée + 1 demi-journée stratège

### Cible livraison module 10 (post v1.1)

- HEAD post-livraison : commit unique ou 2 commits
- Tests cumul : ~526 verts, zéro régression module 7
- Coverage `clock.py` ≥ 90 %, `data_feeder.py` ≥ 90 %
- IDEA-016 fermée (pré-resampling adopté)
- IDEA-018, IDEA-019 ouvertes formellement IDEAS.md
- Mini-handoff `phase_3b_module_10_handoff.md` à co-rédiger pour démarrage module 11

---

*Brief v1.1 généré conjointement par Claude Strategist et Jean-Yves le 4 mai 2026. Décisions FEED-1 à FEED-16 + DEC-A `actions_window` + DEC-B partial cache tolerant lockées Round 1 + Round 2. Pre-code review #4-bis effectué Round 3 → 3 conflits éditoriaux surfacés (C-1 cache None, C-2 DailyBar 6 champs, C-3 resample_to_weekly localisation) → arbitrages Option A systématique (pattern Phase 3b 5/5). Brief v1.1 = source de référence implémentation.*
