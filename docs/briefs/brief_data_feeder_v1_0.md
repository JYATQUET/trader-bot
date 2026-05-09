# Brief implémentation — `backtest/data_feeder.py` (v1.0)

**Module** : `backtest/data_feeder.py`
**Phase** : 3b — module 10 (orchestration temporelle, partie 2/2)
**Source spec** : `phase_3b_module_10_round_1.md` + `phase_3b_module_10_round_2.md` + `backtest_engine_design.md` §5.2 + brief CA v1.1 §3.5 (consommation `actions_window`)
**Source design** : ce brief
**Tests cibles** : `tests/backtest/test_data_feeder.py`
**Coverage cible** : ≥ 90 %
**Dépendances code** :
- `data/cache.py` — `OHLCVCache.get(ticker, frequency) → tuple[DataFrame, ...]` (R2-2)
- `data/providers.py` — `OHLCVBundle.adjusted` schema (R2-3)
- `utils/timeframes.py` — `resample_to_weekly(daily_df) -> pd.DataFrame` (R2-5)
- `strategy/types.py` — `DailyBar` schema réutilisé (R2-4)
- `pandas` (DataFrame slicing, reindex)
- `loguru` (logging MEDIUM)
- `yfinance` (fallback FX init uniquement, R2-9 Option α)
**Pas de dépendance sur** : modules `strategy/*` (sauf types `DailyBar`), modules `backtest/*` (sauf data_feeder.py lui-même)
**Auteurs spec** : Claude Strategist + Jean-Yves
**Date lock v1.0** : 4 mai 2026
**Path cible repo** : `dev/trader-bot/docs/briefs/brief_data_feeder_v1_0.md`

---

## 1. Objectif

Implémenter la couche d'accès aux données OHLCV du backtest engine. La classe `DataFeeder` charge eager-mode tous les bundles tickers + FX EURUSD à l'init, pré-resample en weekly, et expose 5 méthodes O(1)/O(log N) consommées par le runner module 11 et indirectement par modules stratégie.

**Contrats** :

1. **Construction eager** : tous les bundles OHLCV daily sont chargés depuis `OHLCVCache` à l'init (pas de lazy fetch en cours de boucle backtest).
2. **Pré-resampling weekly** : weekly bundles précalculés à l'init (R2-6) pour O(log N) accès en boucle.
3. **FX séparé** : EURUSD chargé via `pd.Series` distincte (cache-first, fallback yfinance fetch init si miss, R2-9 Option α). Forward-fill via `reindex(method="ffill")` à l'init.
4. **Cache miss partiel toléré** (DEC-B) : tickers absents du cache → log warning + skip, exposé via `effective_universe`. Exception fatale uniquement si zéro ticker chargé.
5. **5 méthodes publiques** : `trading_dates`, `bar_at`, `weekly_history`, `fx_rate`, `actions_window` (DEC-A).
6. **Lecture seule** : pas d'écriture cache, pas de fetch tickers actions yfinance live (no live fallback Phase 3, M10-Q2).
7. **Logging MEDIUM** : warnings sur cache miss / data missing à l'init. Pas de DEBUG en boucle (perf B4.6).
8. **Reproductibilité** : 2 runs avec même cache → même DataFeeder → mêmes outputs (B6.1).

---

## 2. Décisions verrouillées (FEED-1 → FEED-15)

| ID | Décision | Justification |
|---|---|---|
| **FEED-1** | 5 méthodes publiques : `trading_dates`, `bar_at`, `weekly_history`, `fx_rate`, `actions_window` | DEC-A Round 2 ajoute `actions_window` (consommé par runner pour module 7). 4 méthodes spec design §5.2 + 1. |
| **FEED-2** | Signature ctor : `(universe, start_date, end_date, cache, fx_ticker="EURUSD=X")` | DI pattern : cache injecté. Universe externe (R2-15). FX ticker overridable pour tests. |
| **FEED-3** | Construction eager + pré-resampling weekly à l'init | R2-6. Coût RAM ~72 MB pour 600 tickers, gain perf B4.6. |
| **FEED-4** | DEC-A : 5ème méthode `actions_window(ticker, start_date, end_date) -> pd.DataFrame` | Module 7 consomme `actions_window` (CA-Q16). Couche d'isolation maintenue : runner ne manipule pas directement `bundle.actions`. |
| **FEED-5** | DEC-B : cache miss partiel toléré (Option α) | B4.4 cohérent. `effective_universe` expose les tickers réellement chargés. Exception fatale si zéro. |
| **FEED-6** | FX EURUSD : `pd.Series` séparée, pas dans `_daily_bundles` | EURUSD ≠ ticker action. Storage `pd.Series` (close uniquement) plutôt que DataFrame OHLCV complet. |
| **FEED-7** | FX cache miss → fetch yfinance fallback init (Option α R2-9) | EURUSD = 1 fetch léger acceptable hors B4.6. Asymétrie tickers actions / FX justifiée. Si fetch fail → `RuntimeError` fatale. |
| **FEED-8** | Forward-fill FX via `reindex(trading_dates, method="ffill")` à l'init | Pré-rempli = O(1) accès. Convention IBKR réelle (dernier rate connu). |
| **FEED-9** | Helper privé `_row_to_daily_bar(ticker, day, row) -> DailyBar` | Encapsule conversion pandas row → `DailyBar` typé (réutilisé `strategy/types.py`). |
| **FEED-10** | Attribut public `effective_universe: tuple[str, ...]` exposé | Métadonnée traçable runner / reporting (vs `universe_input`). |
| **FEED-11** | Lookup interne par `date` (stdlib), pas `pd.Timestamp` | Cohérent INV-1 frozen+slots Phase 3b (`DailyBar.date: date`). Conversion à l'accès. |
| **FEED-12** | `OHLCVCache.get(ticker, "daily")` retourne `(ohlcv_df, actions_df, metadata)` (3-tuple destructuring, hypothèse Round 2 R2-2) | À confirmer #4-bis Round 3. Si tuple ≠ 3-éléments, ajustement éditorial v1.0 → v1.1. |
| **FEED-13** | `trading_dates` = **union** des dates daily de tous les tickers chargés (B4.5) | Tolère IPO post-start, delistings (ticker présent au moins 1 jour suffit). Cohérent CLK-Q1 Round 1. |
| **FEED-14** | Skip ticker silencieusement si bars dans `[start_date, end_date]` est vide post-cache (en plus du cache miss) | Cas IPO post `end_date` ou delisting pre `start_date`. Log warning. Cohérent DEC-B. |
| **FEED-15** | `RuntimeError("DataFeeder init failed: no tickers loaded")` si `effective_universe` vide post-init | DEC-B fatal case. Distinct du cache miss partiel (1 ticker manquant ≠ tous manquants). |

---

## 3. Surface API

### 3.1 Imports et signature classe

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
from trader_bot.strategy.types import DailyBar
from trader_bot.utils import timeframes


class DataFeeder:
    """Eager-loading OHLCV access layer for backtest runs.
    
    Built once at the start of a backtest run, immutable thereafter
    (no mutation of internal state post-init).
    
    Construction:
        cache = OHLCVCache(...)
        universe = load_universe_snapshot(...)
        feeder = DataFeeder(universe, start_date, end_date, cache)
        clock = Clock(feeder.trading_dates())
    
    Usage in runner:
        bar = feeder.bar_at(ticker, current_date)
        weekly = feeder.weekly_history(ticker, friday_date)
        fx = feeder.fx_rate(current_date)
        actions = feeder.actions_window(ticker, prev_day, current_date)
    
    Invariants:
    - effective_universe is non-empty post-init (else RuntimeError)
    - effective_universe ⊆ universe_input
    - All accessor methods return None / empty DataFrame for tickers not in
      effective_universe (no exception raised in the hot path)
    - trading_dates is union of daily indices of all loaded tickers (B4.5)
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

```python
def trading_dates(self) -> tuple[date, ...]:
    """Return the union of daily index dates across all loaded tickers.
    
    Sorted ascending, immutable, deduplicated.
    Consumed by Clock(...) ctor to build the trading-day calendar.
    
    O(1) — pre-computed at init.
    """


def bar_at(self, ticker: str, day: date) -> DailyBar | None:
    """Return the adjusted DailyBar for ticker at day, or None if missing.
    
    Returns None if any of:
    - ticker not in self.effective_universe
    - day not present in ticker's daily bundle index
    - bar OHLC values contain NaN (defensive, rare with adjusted bundles)
    
    Adjusted prices (post-splits/dividends, DEC-B module 7).
    
    O(1) — dict + DataFrame.loc lookup.
    """


def weekly_history(
    self, ticker: str, as_of: date,
) -> pd.DataFrame | None:
    """Return adjusted weekly OHLCV up to and including the friday of as_of's week.
    
    Schema:
    - Columns: ['open', 'high', 'low', 'close', 'volume']
    - Index: pd.DatetimeIndex of fridays (timezone-naive, W-FRI convention)
    - Values: adjusted post-splits/dividends
    
    Bounds:
    - If as_of is itself a Friday: includes the bar at as_of
    - If as_of is mid-week (e.g. Tuesday): includes only the most recent past Friday
      (caller in pseudo-code §3.1 step 3a/3b always passes a Friday, so this is
      defensive only)
    
    Returns None if:
    - ticker not in self.effective_universe
    - no weekly bars available up to as_of (typical IPO recent)
    
    O(log N) — pre-resampled at init, slice via DataFrame.loc[:cutoff].
    """


def fx_rate(self, day: date) -> float | None:
    """Return USD per EUR rate for day.
    
    Forward-filled at init: if day falls on a weekend or US holiday, returns
    the most recent FX close strictly before or equal to day.
    
    Returns None if:
    - day < first known FX date in the loaded series
    - day > last known FX date in the loaded series
    
    Convention USD per EUR (cohérent portfolio_engine_design.md §5.1
    PortfolioState.fx_rate_usd_per_eur).
    
    Q4 Phase 2 FAIL-CLOSED: caller (runner / portfolio_engine) interprets
    None as "no FX → cancel all PendingOrders this Friday with CANCELLED_NO_FX".
    
    O(1) — pre-filled Series indexed lookup.
    """


def actions_window(
    self, ticker: str, start_date: date, end_date: date,
) -> pd.DataFrame:
    """Return splits + dividends DataFrame slice for ticker.
    
    Bounds: start_date inclusive, end_date inclusive.
    
    Schema (cohérent OHLCVBundle.actions, à confirmer #4-bis Round 3):
    - Columns typically: ['Stock Splits', 'Dividends'] (yfinance convention)
    - Index: pd.DatetimeIndex of action dates
    - Values: split ratios (float, 1.0 if no split that day) + dividend amounts (USD)
    
    Returns:
    - pd.DataFrame slice if actions exist in window
    - Empty pd.DataFrame (with same columns) if no actions in window OR
      ticker not in self.effective_universe
    
    Consumed by runner module 11 to feed module 7 evaluate_corporate_actions
    (CA-Q16 actions_window parameter).
    
    O(log N) — DataFrame.loc[start:end] slice.
    """
```

---

## 4. Pseudo-code

### 4.1 `__init__`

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
        try:
            bundle_tuple = cache.get(ticker, "daily")
        except KeyError:                                       # cache miss
            skipped_cache_miss.append(ticker)
            continue
        
        # FEED-12: tuple destructuring (hypothesis 3-elements)
        ohlcv_df, actions_df, _metadata = bundle_tuple
        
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
    
    # ----- 4. Pre-resample weekly bundles (R2-6, FEED-3)
    self._weekly_bundles: dict[str, pd.DataFrame] = {}
    for ticker, daily_df in self._daily_bundles.items():
        weekly_df = timeframes.resample_to_weekly(daily_df)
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

### 4.2 `_load_fx_series` (helper privé)

```python
def _load_fx_series(self, fx_ticker: str, cache: OHLCVCache) -> pd.Series:
    """Load EURUSD close series. Cache-first, fallback to yfinance (R2-9 Option α).
    
    Returns:
        pd.Series indexed by pd.DatetimeIndex (timezone-naive),
        values = close USD per EUR.
    
    Raises:
        RuntimeError: if both cache miss AND yfinance fetch fail.
    """
    # 1. Try cache first
    try:
        bundle_tuple = cache.get(fx_ticker, "daily")
        ohlcv_df, _actions, _metadata = bundle_tuple
        return ohlcv_df["close"].copy()
    except KeyError:
        pass  # fallback to yfinance fetch
    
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

### 4.3 `_row_to_daily_bar` (helper privé, FEED-9)

```python
def _row_to_daily_bar(
    self, ticker: str, day: date, row: pd.Series,
) -> DailyBar | None:
    """Convert a pandas Series (row from adjusted OHLCV) into a typed DailyBar.
    
    Returns None if any OHLC value is NaN (defensive, rare for adjusted bundles).
    """
    import math
    
    open_v = float(row["open"])
    high_v = float(row["high"])
    low_v = float(row["low"])
    close_v = float(row["close"])
    volume_v = float(row["volume"])
    
    if any(math.isnan(v) for v in (open_v, high_v, low_v, close_v)):
        return None
    
    return DailyBar(
        ticker=ticker,
        date=day,
        open=open_v,
        high=high_v,
        low=low_v,
        close=close_v,
        volume=volume_v,
    )
```

**Note #4-bis Round 3** : signature `DailyBar(...)` à confirmer par grep `strategy/types.py`. Hypothèse Round 2 : 7 champs `ticker`, `date`, `open`, `high`, `low`, `close`, `volume`. Si schema différent, ajustement éditorial.

### 4.4 `bar_at`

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

### 4.5 `weekly_history`

```python
def weekly_history(
    self, ticker: str, as_of: date,
) -> pd.DataFrame | None:
    if ticker not in self._weekly_bundles:
        return None
    
    weekly_df = self._weekly_bundles[ticker]
    if weekly_df.empty:
        return None
    
    # Cutoff: include the bar at as_of (or last past Friday if as_of mid-week)
    cutoff = pd.Timestamp(as_of)
    sliced = weekly_df.loc[:cutoff]
    
    if sliced.empty:
        return None
    
    return sliced.copy()                                  # defensive copy
```

### 4.6 `fx_rate`

```python
def fx_rate(self, day: date) -> float | None:
    timestamp = pd.Timestamp(day)
    
    if timestamp not in self._fx_series.index:
        return None
    
    value = self._fx_series.loc[timestamp]
    
    # NaN guard (e.g. day before first known FX)
    import math
    if value is None or math.isnan(value):
        return None
    
    return float(value)
```

### 4.7 `actions_window`

```python
def actions_window(
    self, ticker: str, start_date: date, end_date: date,
) -> pd.DataFrame:
    if ticker not in self._actions:
        # DEC-B: empty DataFrame for absent ticker
        return pd.DataFrame()
    
    actions_df = self._actions[ticker]
    
    start_ts = pd.Timestamp(start_date)
    end_ts = pd.Timestamp(end_date)
    
    sliced = actions_df.loc[start_ts:end_ts]
    
    return sliced.copy()                                  # defensive copy
```

### 4.8 `trading_dates` accessor

```python
def trading_dates(self) -> tuple[date, ...]:
    return self._trading_dates
```

---

## 5. Cas extrêmes documentés (DF1-DF22)

Description **symbolique** des fixtures (engagement #1).

### Catégorie 1 — Construction

| ID | Description symbolique | Outcome attendu |
|---|---|---|
| **DF1** | Ctor nominal : 3 tickers tous présents cache, FX présent cache | `effective_universe == universe_input`, log INFO succès |
| **DF2** | Ctor cache miss partiel : 2 tickers OK / 1 ticker miss (DEC-B) | `effective_universe` = 2 tickers, log warning miss, init OK |
| **DF3** | Ctor : 1 ticker présent cache mais bars vides dans fenêtre [start, end] (delisté pre-start) | Ticker skipped silencieusement, log warning, init OK |
| **DF4** | Ctor : tous tickers cache miss (DEC-B fatal) | `RuntimeError("DataFeeder init failed: no tickers loaded")` avec breakdown miss/empty |
| **DF5** | Ctor : universe_input vide à l'entrée | `RuntimeError` (cas de bord, runner garantit non-vide) |
| **DF6** | Ctor : FX cache hit nominal | `_fx_series` chargée, pas de fetch yfinance |
| **DF7** | Ctor : FX cache miss → fetch yfinance OK | log warning FX miss, fetch yfinance succès, init OK |
| **DF8** | Ctor : FX cache miss + yfinance fail (réseau, ticker invalide) | `RuntimeError("DataFeeder init failed: cannot fetch FX series")` |
| **DF9** | Ctor : FX cache miss + yfinance retourne empty DataFrame | `RuntimeError("DataFeeder init failed: yfinance returned empty FX series")` |
| **DF10** | Ctor : trading_dates = union (pas intersection) entre tickers d'historiques différents (IPO 2022) | `trading_dates` couvre la période [first IPO date, last delist date] |

### Catégorie 2 — Accès `bar_at`

| ID | Description symbolique | Outcome attendu |
|---|---|---|
| **DF11** | `bar_at(ticker, day_normal)` nominal | Retourne `DailyBar` valide, valeurs adjusted post-splits |
| **DF12** | `bar_at(ticker_absent, day)` | `None` (DEC-B silent) |
| **DF13** | `bar_at(ticker, day_avant_start)` | `None` |
| **DF14** | `bar_at(ticker_IPO_2022, day_2021)` | `None` (IPO post-start) |
| **DF15** | `bar_at(ticker, day_holiday)` | `None` (pas de bar ce jour-là) |
| **DF16** | `bar_at(ticker, day)` avec OHLC NaN | `None` (defensive guard `_row_to_daily_bar`) |

### Catégorie 3 — Accès `weekly_history`

| ID | Description symbolique | Outcome attendu |
|---|---|---|
| **DF17** | `weekly_history(ticker, vendredi_normal)` nominal | DataFrame avec ≥ 1 row, dernière row indexée au vendredi as_of |
| **DF18** | `weekly_history(ticker_absent, vendredi)` | `None` |
| **DF19** | `weekly_history(ticker_IPO_recent, vendredi_juste_apres_IPO)` | DataFrame avec 1-2 rows (insufficient pour MIN_HISTORY_WEEKS, runner filtre via `len < MIN_HISTORY_WEEKS`) |
| **DF20** | `weekly_history(ticker, mardi_milieu_semaine)` | DataFrame jusqu'au vendredi précédent (defensive) |
| **DF21** | `weekly_history(ticker, vendredi)` retourne copy défensive | Caller mute → original `_weekly_bundles[ticker]` inchangé |

### Catégorie 4 — Accès `fx_rate`

| ID | Description symbolique | Outcome attendu |
|---|---|---|
| **DF22** | `fx_rate(weekday_normal)` | Float USD per EUR > 0 |
| **DF23** | `fx_rate(samedi_apres_FX_close_vendredi)` | Float = close vendredi (forward-filled) |
| **DF24** | `fx_rate(holiday_US)` | Float forward-filled depuis dernier jour ouvré |
| **DF25** | `fx_rate(date_avant_first_known)` | `None` |
| **DF26** | `fx_rate(date_apres_last_known)` | `None` |

### Catégorie 5 — Accès `actions_window` (DEC-A)

| ID | Description symbolique | Outcome attendu |
|---|---|---|
| **DF27** | `actions_window(ticker, start, end)` avec split dans la fenêtre | DataFrame avec row split, valeurs cohérentes yfinance schema |
| **DF28** | `actions_window(ticker, start, end)` avec dividende dans la fenêtre | DataFrame avec row dividende |
| **DF29** | `actions_window(ticker_absent, start, end)` | `pd.DataFrame()` empty (DEC-B silent) |
| **DF30** | `actions_window(ticker, start, end)` sans actions dans la fenêtre | `pd.DataFrame()` empty (avec colonnes du schema préservées) |
| **DF31** | `actions_window(ticker, start, end)` retourne copy défensive | Caller mute → original `_actions[ticker]` inchangé |

### Catégorie 6 — Métadonnées

| ID | Description symbolique | Outcome attendu |
|---|---|---|
| **DF32** | `feeder.effective_universe` exposé après init | `tuple[str, ...]` immutable, sorted asc, non-vide |
| **DF33** | `feeder.trading_dates()` consommé par `Clock` ctor | `Clock(feeder.trading_dates())` ne lève pas d'exception |

---

## 6. Tests requis

### 6.1 Fichier `tests/backtest/test_data_feeder.py`

Coverage cible ≥ 90 %.

### 6.2 Plan de tests (22-28 tests)

#### Section 1 — Ctor success path (4 tests)

1. **DF1** Ctor nominal multi-tickers cache hit
2. **DF6** Ctor FX cache hit
3. **DF10** Ctor trading_dates union (mix tickers IPO différents)
4. **Test ctor effective_universe sorted** : effective_universe est un tuple sorted alphabétiquement

#### Section 2 — Ctor cache miss tolerant DEC-B (3 tests)

5. **DF2** Ctor cache miss partiel : 2/3 tickers OK
6. **DF3** Ctor empty window après slice cache : ticker skipped
7. **DF4** Ctor zero tickers chargés : `RuntimeError` avec breakdown explicit

#### Section 3 — Ctor FX (3 tests)

8. **DF7** Ctor FX cache miss → fetch yfinance OK (mock `yf.Ticker(...).history`)
9. **DF8** Ctor FX cache miss + yfinance raise → `RuntimeError`
10. **DF9** Ctor FX cache miss + yfinance returns empty → `RuntimeError`

#### Section 4 — `trading_dates` (1 test)

11. **DF33** `trading_dates()` cohérent post-init, consommable par `Clock` ctor (test integration mineur)

#### Section 5 — `bar_at` (4 tests)

12. **DF11** `bar_at(ticker, day_normal)` retourne `DailyBar` cohérent (asserts champs)
13. **DF12** `bar_at(ticker_absent_universe, day)` → `None`
14. **DF14** `bar_at(ticker_IPO_2022, day_2021)` → `None` (IPO post-start)
15. **DF16** `bar_at(ticker, day)` avec OHLC NaN dans bundle → `None` (defensive `_row_to_daily_bar`)

#### Section 6 — `weekly_history` (4 tests)

16. **DF17** `weekly_history(ticker, vendredi)` nominal : DataFrame schema correct, dernier row indexé as_of
17. **DF18** `weekly_history(ticker_absent, vendredi)` → `None`
18. **DF19** `weekly_history(ticker_IPO_recent)` retourne DataFrame court (caller filtre via MIN_HISTORY_WEEKS)
19. **DF21** `weekly_history` retourne copy défensive (mutation côté caller n'impacte pas internal state)

#### Section 7 — `fx_rate` (4 tests)

20. **DF22** `fx_rate(weekday_normal)` retourne float > 0
21. **DF23** `fx_rate(samedi)` retourne forward-filled close vendredi
22. **DF25** `fx_rate(avant_first_known_FX)` → `None`
23. **DF26** `fx_rate(apres_last_known_FX)` → `None`

#### Section 8 — `actions_window` (DEC-A) (3 tests)

24. **DF27** `actions_window(ticker, start, end)` avec split → DataFrame avec row split
25. **DF29** `actions_window(ticker_absent_universe, start, end)` → `pd.DataFrame()` empty
26. **DF31** `actions_window` retourne copy défensive (mutation côté caller n'impacte pas internal state)

#### Section 9 — Métadonnées + structurels (2 tests)

27. **DF32** `feeder.effective_universe` est un tuple immutable, sorted asc
28. **Test integration mini** : `feeder = DataFeeder(...)` puis `clock = Clock(feeder.trading_dates())` puis `clock.is_friday(date_known)` cohérent → smoke test bout-en-bout module 10

### 6.3 Fixtures factories à fournir

```python
# tests/backtest/conftest.py (extension recommandée)

@pytest.fixture
def fake_cache(tmp_path) -> OHLCVCache:
    """Build an in-memory or temp-dir OHLCVCache for isolated tests."""
    ...

def make_daily_ohlcv(
    start: date, n_days: int,
    open_pattern: list[float] | None = None,
    close_pattern: list[float] | None = None,
    ...
) -> pd.DataFrame:
    """Build a synthetic daily OHLCV DataFrame for tests.
    Skip weekends + US holidays naturally."""
    ...

def make_actions_df(
    splits: dict[date, float] | None = None,
    dividends: dict[date, float] | None = None,
) -> pd.DataFrame:
    """Build OHLCVBundle.actions-shaped DataFrame for tests.
    Cohérent avec helper module 7 (déjà existant tests/strategy/conftest.py)."""
    ...

def make_fx_series(
    start: date, n_days: int, base_rate: float = 1.10,
) -> pd.Series:
    """Build synthetic EURUSD close series."""
    ...

def populate_cache(
    cache: OHLCVCache, ticker: str, ohlcv: pd.DataFrame, actions: pd.DataFrame,
) -> None:
    """Helper to inject test data into a fake cache."""
    cache.put(ticker, "daily", ohlcv, actions, metadata={...})
```

**Action #4-bis Round 3** : signature exacte `cache.put(ticker, frequency, ohlcv, actions, metadata)` à confirmer.

---

## 7. YAML / Config Pydantic

**Aucun pour le module 10 lui-même.**

Le paramètre `min_history_weeks` (R2-7) vit dans `BacktestConfig` (module 11 runner Round 1). Pas dans le périmètre de ce brief.

---

## 8. Critères d'acceptation revue stratège

- [ ] FEED-1 à FEED-15 implémentés conformément
- [ ] DEC-A : 5ème méthode `actions_window` exposée et testée
- [ ] DEC-B : cache miss partiel toléré, fatal si zéro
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
- [ ] Aucune mutation internal state post-init (ni copy, ni `loc[]=`, ni `reindex(inplace=True)`)
- [ ] Logging MEDIUM : warnings cache miss / empty window / FX fallback à l'init
- [ ] Aucun logging DEBUG en boucle (perf B4.6)
- [ ] 28 tests présents et verts (cible 22-28, marge OK)
- [ ] 476 + 20 (clock) tests Phase 3b cumulés toujours verts (zéro régression)
- [ ] Coverage `data_feeder.py` ≥ 90 %
- [ ] `ruff check` propre (lowercase, INV-1 immutability)
- [ ] Naming Python lowercase strict
- [ ] Pas d'import `strategy/*` (sauf types `DailyBar`)
- [ ] Pas d'import `backtest/*` (sauf data_feeder.py lui-même)
- [ ] Test integration mini `Clock(feeder.trading_dates())` smoke test passe

---

## 9. Glossaire types

| Type | Origine | Rôle dans `data_feeder.py` |
|---|---|---|
| `DataFeeder` | NOUVEAU (`backtest/data_feeder.py`) | Classe principale, eager loading |
| `DailyBar` | Existant (`strategy/types.py`, modules 1-5) | Type retourné par `bar_at`. Réutilisé sans modification. |
| `OHLCVCache` | Existant Phase 1 (`data/cache.py`) | Injecté en DI au ctor, consommé via `cache.get(ticker, freq)` |
| `OHLCVBundle` (implicite) | Existant Phase 1 (`data/providers.py`) | Schema implicite via destructuring tuple `(ohlcv, actions, metadata)` (R2-2) |
| `pd.DataFrame` | pandas | Type interne `_daily_bundles`, `_weekly_bundles`, `_actions`. Type retourné `weekly_history`, `actions_window` |
| `pd.Series` | pandas | Type interne `_fx_series` |
| `pd.Timestamp` | pandas | Conversion `date` → `pd.Timestamp` à l'accès (lookup index) |
| `pd.DatetimeIndex` | pandas | Index de `_daily_bundles[ticker]` et `_weekly_bundles[ticker]` |
| `date` | stdlib `datetime` | Type des arguments publics et `DailyBar.date` |
| `Iterable[str]` | stdlib `collections.abc` | Type ctor argument `universe` |
| `tuple[str, ...]` | stdlib | Type `universe_input`, `effective_universe` |
| `tuple[date, ...]` | stdlib | Type `_trading_dates` (retour `trading_dates()`) |
| `float \| None` | stdlib | Type retour `fx_rate` |
| `DailyBar \| None` | stdlib + types.py | Type retour `bar_at` |
| `pd.DataFrame \| None` | pandas + stdlib | Type retour `weekly_history` |
| `loguru.Logger` | loguru | Logging MEDIUM |

Aucun import depuis `strategy/*` autre que `DailyBar`. Aucun import depuis `backtest/*` autre que self.

---

## 10. Notes de relecture (engagements #4, #4-bis)

### Engagement #4 — Cohérence interne brief v1.0

**Vérification signatures publiques §3.1 ↔ §3.2 ↔ pseudo-code §4** :
- `__init__(universe, start_date, end_date, cache, fx_ticker)` : ✓
- `trading_dates(self) -> tuple[date, ...]` : ✓
- `bar_at(self, ticker: str, day: date) -> DailyBar | None` : ✓
- `weekly_history(self, ticker: str, as_of: date) -> pd.DataFrame | None` : ✓
- `fx_rate(self, day: date) -> float | None` : ✓
- `actions_window(self, ticker: str, start_date: date, end_date: date) -> pd.DataFrame` : ✓

**Vérification décisions §2 ↔ critères acceptation §8** : 1-1 mapping, OK.

**Vérification glossaire §9 ↔ imports §3.1** : OK.

### Engagement #4-bis — Pre-code review agent (Round 3)

**Surfaces à grep avant code (3 surfaces critiques identifiées Round 2)** :

1. **`OHLCVCache.get(ticker, frequency)` signature exacte et return type**
   - Hypothèse Round 2 : `tuple[DataFrame, ...]` 3-éléments `(ohlcv_df, actions_df, metadata)`
   - À grep : `data/cache.py` méthode `get` docstring + return annotation
   - Si tuple ≠ 3 éléments, ou ordre différent : ajustement éditorial brief v1.0 → v1.1 (FEED-12 + pseudo-code §4.1 + §4.2)
   - Risque : MOYEN (E-1 module 7 a confirmé la classe `OHLCVCache` mais pas la structure exacte du retour)

2. **`DailyBar` schema exact**
   - Hypothèse Round 2 : 7 champs `(ticker, date, open, high, low, close, volume)` frozen+slots
   - À grep : `strategy/types.py` `DailyBar` dataclass
   - Si champs différents (ex `bar_date` au lieu de `date`, `volume: int` au lieu de `float`, ordre de champs différent, attributs additionnels) : ajustement éditorial helper `_row_to_daily_bar` §4.3 + glossaire §9
   - Risque : FAIBLE-MOYEN (précédent C-1 module 7 sur `ExitAction` montre que ce type d'écart arrive)

3. **`utils.timeframes.resample_to_weekly` signature**
   - Hypothèse Round 2 : `resample_to_weekly(daily_df: pd.DataFrame) -> pd.DataFrame` (W-FRI convention)
   - À grep : `utils/timeframes.py` fonction + tests existants
   - Si signature différente (ex paramètre additionnel `frequency` requis, nom différent) : ajustement éditorial pseudo-code §4.1 step 4
   - Risque : FAIBLE (module Phase 1 livré, signature stable)

**Surfaces secondaires à grep** :

4. **`OHLCVCache.put(ticker, frequency, ohlcv, actions, metadata)` signature** : pour les fixtures de tests `populate_cache`. Confirmation de la séquence d'arguments.

5. **Comportement `OHLCVCache.get` sur cache miss** : `KeyError` (hypothèse Round 2) vs autre exception vs `None` retourné. Détermine le `try/except` pseudo-code §4.1 et §4.2.

6. **Convention index `pd.DatetimeIndex` dans `OHLCVBundle.adjusted`** : timezone-naïve (hypothèse) vs timezone-aware. Détermine la conversion `pd.Timestamp(date)` lookup.

7. **`yfinance.Ticker(...).history(...)` paramètres `auto_adjust`** : confirmer `auto_adjust=False` est le bon défaut Phase 3 (cohérent avec `OHLCVBundle.adjusted = raw OHLC * Adj Close / Close`, donc on prend close raw + adj close + on calcule).

**Si conflits surfacés** : amendement éditorial brief v1.0 → v1.1 selon pattern Phase 3b. Aucune décision FEED-1 à FEED-15 ou DEC-A/B ne devrait être modifiée. Seulement les détails d'implémentation (signatures, séquence d'arguments, exceptions levées).

---

## 11. Prochaine étape

### Cycle implémentation agent (Round 3)

1. **Pre-code review #4-bis agent** : grep des 7 surfaces ci-dessus
2. **Surface conflits brief↔code** : 0-3 surfaces attendues
3. **Stratège arbitre** : option A (fidélité au code livré) systématique pattern Phase 3b
4. **Brief v1.0 amendé v1.1** si conflits
5. **Agent implémente** :
   - `backtest/clock.py` (cf brief Clock v1.0)
   - extension Protocol `strategy/types.py` (cf brief Clock v1.0)
   - `backtest/data_feeder.py` (ce brief)
   - tests `tests/backtest/test_clock.py` + `test_data_feeder.py`
   - extension `tests/backtest/conftest.py` (fixtures helpers)
6. **Validation** :
   - `pytest` cumul Phase 3b verts
   - `ruff check` propre
   - Coverage ≥ 90 % par fichier
   - 476 baseline + ~50 nouveaux tests = ~525-530 cumul
7. **Commits** :
   - Option A : 1 commit unique `module 10: backtest/clock.py + data_feeder.py + types.Clock extension`
   - Option B : 2 commits séparés (clock part 1, data_feeder part 2). Recommandé Option A si refactor types.py minimal et tests passent ensemble. Option B si refactor types.py + module 7 régressions à isoler.

### Estimation effort cumul module 10

- Agent : 1 journée (modules combinés clock + data_feeder + types.py extension + 50 tests)
- Stratège : 1-2 heures revue + acceptance
- Cumul Round 3 module 10 : 1 journée + 1 demi-journée stratège

### Cible livraison module 10

- HEAD post-livraison : commit unique ou 2 commits (selon stratégie agent)
- Tests cumul : ~525-530 verts, zéro régression
- Coverage `clock.py` ≥ 90 %, `data_feeder.py` ≥ 90 %
- IDEA-016 fermée (pré-resampling adopté)
- IDEA-018, IDEA-019 ouvertes formellement IDEAS.md
- Mini-handoff `phase_3b_module_10_handoff.md` à co-rédiger pour démarrage module 11

---

*Brief v1.0 généré conjointement par Claude Strategist et Jean-Yves le 4 mai 2026. Décisions FEED-1 à FEED-15 + DEC-A `actions_window` + DEC-B partial cache tolerant lockées Round 1 + Round 2. Pre-code review #4-bis attendu Round 3 (3 surfaces critiques + 4 secondaires à grep). Brief v1.1 amendé post-livraison si conflits surfacés (pattern Phase 3b validé 4×).*
