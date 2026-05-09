# Phase 3b — Module 10 (`backtest/clock.py` + `backtest/data_feeder.py`) — Round 2 lock

**Date** : 4 mai 2026
**Statut** : Round 2 (détails) lockée. Round 3 (briefs v1.0 → pre-code review #4-bis → brief v1.1 → livraison) à venir dans nouvelle conversation.
**Path cible repo** : `dev/trader-bot/docs/briefs/phase_3b_module_10_round_2.md`
**Prérequis Round 3** : ce document + `phase_3b_module_10_round_1.md` + `backtest_engine_design.md` §5/§7 + `state_machine_design.md` §4.1 + grep ciblé agent (cf §"Action #4-bis Round 3" ci-dessous)
**HEAD agent attendu** : `8509e5f` (post module 9). Stand-by jusqu'au brief v1.0 (deux briefs : `clock.py` + `data_feeder.py`, rédigés ensemble).
**Engagement #4-bis stratège** : matière project knowledge consolidée (briefs modules 6/7/9 + handoffs) suffisante pour arbitrer 13 open questions Round 1. Grep agent obligatoire Round 3 sur `strategy/types.py` (`DailyBar`, `Clock` Protocol), `data/cache.py` (`OHLCVCache`), `data/providers.py` (`OHLCVBundle`, `YFinanceProvider`), `data/universe.py` (loader signature), `utils/timeframes.py` (resample weekly). 0-3 conflits brief↔code surfacés attendus (ratio cohérent modules 6-9).

---

## Périmètre Round 2

Round 2 couvre :
- Résolution des 13 open questions Round 1
- 2 décisions structurantes émergentes (DEC-A `actions_window`, DEC-B partial cache tolerant)
- Surface API finalisée Clock + DataFeeder
- Pseudo-code init et méthodes core
- 3 IDEAs préfigurées Round 1 logguées (IDEA-015, IDEA-016, IDEA-017)
- Open questions Round 3 résiduelles (estimation 0-3)

---

## Décisions lockées Round 2 (R2-1 à R2-15 + DEC-A + DEC-B)

### Résolution des 13 open questions Round 1

#### R2-1 (résout Q1 Round 1) — Surface Protocol `Clock` étendue

**Décision** : Extension du Protocol `Clock` existant (`strategy/types.py` post-`aeb5213`) pour ajouter 2 méthodes utilitaires, sans modifier la signature des 2 méthodes existantes.

**Protocol Clock final (post Round 2)** :

```python
class Clock(Protocol):
    """Trading-day calendar interface, consumed by modules 7 (corporate_actions)
    and 11 (runner)."""
    
    # Existing (post-aeb5213) — unchanged signatures
    def previous_trading_day(self, day: date) -> date: ...
    def next_trading_day(self, day: date) -> date: ...
    
    # NEW Round 2 — additive, non-breaking
    def is_friday(self, day: date) -> bool: ...
    def is_trading_day(self, day: date) -> bool: ...
```

**Justification** :
- Extension additive : aucun call site existant cassé (module 7 ne consomme que `previous_trading_day` / `next_trading_day`)
- `is_friday` consommé par runner step 3 (pseudo-code design §3.1)
- `is_trading_day` consommé en interne par `Clock.previous_trading_day` / `Clock.next_trading_day` mais utile aussi pour le runner (assertions, edge cases)
- Conservation des signatures `-> date` (pas `date | None`) : caller s'engage à ne jamais appeler aux bornes (le runner garantit par construction)

**Caveat aux bornes** : `previous_trading_day(d)` avec `d <= trading_dates[0]` lève `KeyError` (idem `next_trading_day(d)` avec `d >= trading_dates[-1]`). Le runner garantit ne pas hit ces cas (boucle sur `effective_dates` post warm-up). Test unitaire dédié à ces edge cases.

**Conséquence #4-bis Round 3** : grep agent sur tous les call sites de `clock.previous_trading_day(...)` / `next_trading_day(...)` dans le repo pour confirmer aucun appel borne réel.

#### R2-2 (résout Q2 Round 1) — `OHLCVCache.get` API confirmée

**Décision** : DataFeeder consomme directement `OHLCVCache.get(ticker, frequency) -> tuple[DataFrame, ...]` sans modification. La structure du tuple est `(ohlcv_df, actions_df, metadata)` (cohérent signature `put` qui prend ces 3 arguments).

**Justification** :
- API confirmée par module 7 surface E-1 (`phase_3b_module_7_round_3.md`)
- Pattern `tuple[DataFrame, ...]` plutôt qu'objet `OHLCVBundle` : cohérent avec convention Phase 3b (types figés serialization-friendly)
- DataFeeder fait : `bundle = cache.get(ticker, "daily")` puis `ohlcv_df, actions_df, metadata = bundle`

**Action #4-bis Round 3** : agent confirme structure exacte du tuple (3 éléments ? plus ?) et ordre.

#### R2-3 (résout Q3 Round 1) — `OHLCVBundle` schema confirmé

**Décision** : DataFeeder consomme `bundle.adjusted` (DataFrame OHLCV adjusted, index = `pd.DatetimeIndex` de trading days, colonnes `["open", "high", "low", "close", "volume"]`).

**Justification** :
- Schema confirmé par module 7 DEC-B (`phase_3b_module_7_round_2.md`) : "OHLCVBundle.adjusted = raw OHLC * Adj Close / Close"
- DEC-B garantit que `bundle.adjusted` est sur grille post-tous-splits-et-dividends → directement consommable par DataFeeder sans re-adjustment
- `bundle.actions` consommé séparément (cf DEC-A Round 2 ci-dessous)

**Hypothèse** : `bundle` est soit un dataclass, soit un namedtuple, soit le tuple `(ohlcv, actions, metadata)` lui-même retourné par cache. **Hypothèse forte Round 2** : si cache retourne `tuple[DataFrame, DataFrame, ...]`, alors `OHLCVBundle` est probablement un wrapper. Mais DataFeeder peut consommer le tuple directement sans dépendance à un wrapper.

**Action #4-bis Round 3** : agent confirme si `OHLCVBundle` est un type vivant ou si DataFeeder consomme tuple directement.

#### R2-4 (résout Q4 Round 1) — `DailyBar` schema réutilisé

**Décision** : DataFeeder convertit row du DataFrame adjusted en `DailyBar` (type existant `strategy/types.py`, modules 1-5).

**`DailyBar` schema attendu** (à confirmer Round 3 grep) :

```python
@dataclass(frozen=True, slots=True)
class DailyBar:
    ticker: str
    date: date              # ou pd.Timestamp ?
    open: float
    high: float
    low: float
    close: float
    volume: float           # ou int ?
```

**Justification** :
- Type vivant utilisé par modules 4 (state_machine), 5 (exit_engine), 6 (order_engine), 7 (corporate_actions)
- Pseudo-code modules 4-7 confirme `bar.open`, `bar.high`, `bar.low`, `bar.close` (comportement NaN possible sur `bar.open`)
- Cohérent INV-1 frozen+slots Phase 3b

**Méthode privée DataFeeder** : `_row_to_daily_bar(ticker, row, day) -> DailyBar` — convertit pandas row en DailyBar.

**Action #4-bis Round 3** : grep agent confirme champs exacts (`date` vs `bar_date`, `volume` int vs float, type `date` vs `pd.Timestamp`).

#### R2-5 (résout Q5 Round 1) — `utils.timeframes.resample_to_weekly` réutilisé

**Décision** : DataFeeder appelle `utils.timeframes.resample_to_weekly(daily_df) -> weekly_df` existant Phase 1 pour produire les weekly histories.

**Convention W-FRI confirmée** : index weekly = vendredis de bourse (timezone-naïve, cohérent yfinance daily).

**Justification** :
- Module Phase 1 livré (`phase_2_handoff.md` §"Modules data layer")
- Convention W-FRI cohérente avec strategy/filters Phase 2 (anchor weekly)
- Pas de duplication de logique resample

**Action #4-bis Round 3** : agent confirme signature exacte (nom fonction, params, return type, conventions colonnes/index).

#### R2-6 (résout Q6 Round 1) — Pré-resampling weekly à l'init DataFeeder : OUI

**Décision** : Le DataFeeder précompute les bundles weekly à l'init (post-load daily), une fois pour toutes.

**Stockage interne** :
- `_daily_bundles: dict[str, pd.DataFrame]` — adjusted daily par ticker
- `_weekly_bundles: dict[str, pd.DataFrame]` — adjusted weekly par ticker (post-resample)
- `_actions: dict[str, pd.DataFrame]` — actions DataFrame par ticker (splits + dividends)
- `_fx_series: pd.Series` — EURUSD daily (cf R2-7)
- `_trading_dates: tuple[date, ...]` — union des dates daily

**Justification perf** :
- 600 tickers × 1260 jours daily × 5 colonnes ≈ 60 MB float
- 600 tickers × 250 weeks weekly × 5 colonnes ≈ 12 MB additional
- Total ~72 MB RAM. Acceptable.
- Gain : `weekly_history(ticker, as_of)` devient O(log N) (slice indexed) plutôt que O(N) resample on-the-fly chaque vendredi
- Sur 5 ans × 600 tickers × 250 vendredis = 150k appels weekly_history évités → gain perf substantiel pour B4.6 (cible < 30 min)

**Conséquence** : init DataFeeder plus lent (~5-10s pour 600 tickers + resample). Acceptable, init = 1 fois par run.

#### R2-7 (résout Q7 Round 1) — `MIN_HISTORY_WEEKS` exposé via `BacktestConfig`

**Décision** : `MIN_HISTORY_WEEKS` n'est PAS dans module 10 ni hardcoded constante. Il vit dans la config strategy / backtest et est consommé par le **runner** (module 11) au moment du filtrage des candidates.

**Default proposé** : `min_history_weeks: int = 52` (1 an, cohérent SMA200 daily ≈ 40 weeks + buffer).

**Justification** :
- Module 10 = data plane, pas de seuils stratégie
- `weekly_history(ticker, as_of)` retourne tout l'historique disponible jusqu'à `as_of` (pas de min imposé côté DataFeeder)
- Caller (runner) filtre : `if weekly_data is None or len(weekly_data) < config.strategy.min_history_weeks: continue`
- Cohérent pseudo-code design §3.1 step 3b

**À documenter dans `BacktestConfig` Pydantic Round 3** : champ `min_history_weeks: int = Field(default=52, ge=4, le=200)`.

#### R2-8 (résout Q8 Round 1) — EURUSD : ticker spécial dans DataFeeder, pas via OHLCVBundle

**Décision** : Le rate FX EUR/USD est traité **séparément** des bundles tickers actions :
- Méthode privée `_load_fx_bundle()` appelée à l'init
- Source : `yfinance` ticker `"EURUSD=X"` ou cache si dispo
- Stockage : `_fx_series: pd.Series` indexed par date, valeurs USD per EUR
- Pas de wrapping en OHLCVBundle (FX ≠ action)

**Justification** :
- "EURUSD=X" est un ticker FX yfinance, pas une action. Cache OHLCV existant peut le supporter (yfinance le sert), mais sémantiquement différent.
- Évite de polluer `_daily_bundles` avec un "ticker" qui n'est pas dans l'univers
- Stockage `pd.Series` plutôt que `DataFrame` : seul le `close` daily intéresse pour le rate spot

**Cas où EURUSD absent du cache** : 
- Phase 3 : DataFeeder fetch direct yfinance à l'init (1 ticker, ~100ms — acceptable hors B4.6 sensible)
- À locker R2-9 ci-dessous : option α (fetch yfinance autorisé pour FX uniquement) vs option β (FAIL-CLOSED si cache miss)

#### R2-9 (résout Q8 Round 1, suite) — Politique fetch FX : Option α (fetch yfinance pour EURUSD si cache miss)

**Décision** : **Option α** — autorise fetch yfinance pour EURUSD uniquement à l'init si cache miss. Pas pour les tickers actions.

**Justification** :
- EURUSD est un seul "ticker" léger, fetch ~100ms acceptable
- Cohérent workflow : utilisateur peut lancer backtest sans avoir pré-fetch FX explicitement
- Asymétrie tickers actions / FX justifiée : 600 fetchs vs 1 fetch

**Caveat** : si yfinance fail à l'init sur EURUSD → exception fatale (FAIL-CLOSED total, pas de FX = pas de backtest).

#### R2-10 (résout Q9 Round 1) — Forward-fill FX par reindex pandas à l'init

**Décision** : Forward-fill EURUSD à l'init via `_fx_series.reindex(trading_dates_daily, method="ffill")`.

**Conséquence** :
- `fx_rate(d)` retourne le rate "valid" pour `d` : si EURUSD coté ce jour-là → ce rate ; si weekend (rare car FX coté 24/5 sauf lundi early Asia) ou férié US → dernier rate connu strictement avant `d`
- Si `d` < first known FX date : `fx_rate(d)` retourne `None` (FAIL-CLOSED, cohérent locked Q4 Phase 2)
- Si `d` > last known FX date : `fx_rate(d)` retourne `None` (idem)

**Justification** :
- Pré-rempli à l'init = O(1) accès à l'exécution (perf B4.6)
- Forward-fill méthode pandas standard, déterministe, reproductible (B6.1)
- Cohérent avec convention IBKR réelle (broker utilise dernier rate connu)

#### R2-11 (résout Q10 Round 1) — Pas de `MissingDataPolicy` enum

**Décision** : Politique unique implicite "soft" : `bar_at(absent_or_no_data, d)` retourne `None`. Pas d'enum séparé.

**Justification** :
- Une seule politique testée Phase 3, pas besoin de configurabilité
- Caller (runner) traite explicitement `None` selon contexte (step 1 OPEN → CANCELLED_MISSING_BAR ; step 2 DAILY → MISSING_BAR_HOLD warning)
- Phase 4 si politique différente émerge → introduire enum à ce moment-là

#### R2-12 (résout Q11 Round 1) — Pas de `add_trading_days` méthode Phase 3

**Décision** : `Clock` n'expose pas `add_trading_days(d, n)` Phase 3.

**Justification** :
- Runner module 11 itère directement sur `clock.trading_dates` (cf pseudo-code §3.1 `effective_dates = [d for d in clock.trading_dates if d >= warm_up_end]`)
- Pas d'arithmétique sur trading days dans la stratégie modules 4-9
- IDEA-018 ouverte si besoin émerge module 11 (à locker dans IDEAS.md Round 3)

#### R2-13 (résout Q12 Round 1) — DB6 Thanksgiving : géré naturellement, pas de méthode spéciale

**Décision** : Aucun traitement spécial DB6 (holiday-only week) dans Clock.

**Justification** :
- `trading_dates` exclut naturellement les jours sans data
- Si Thanksgiving Thursday + Black Friday early-close = vendredi avec data → vendredi de bourse normal
- Si exceptionnellement aucun jour de la semaine : runner saute la semaine (pas de `is_friday(d)` qui retourne True)
- Pattern "holiday-only week" empirique acceptable Phase 3 (rare)

#### R2-14 (résout Q5 Round 1, post-locked CLK-Q3) — Méthodes Clock finales = 4

**Décision finale** des méthodes du `Clock` concret (cohérence Protocol étendu R2-1) :

```python
class Clock:
    """Concrete trading-day calendar implementing types.Clock Protocol."""
    
    trading_dates: tuple[date, ...]    # immutable, sorted ascending
    _fridays: frozenset[date]          # precomputed for O(1) is_friday
    _trading_set: frozenset[date]      # precomputed for O(1) is_trading_day
    
    def __init__(self, trading_dates: Iterable[date]) -> None:
        sorted_dates = tuple(sorted(set(trading_dates)))
        # ... assert non-empty, all weekdays ...
    
    def is_friday(self, day: date) -> bool: ...
    def is_trading_day(self, day: date) -> bool: ...
    def previous_trading_day(self, day: date) -> date: ...   # raises KeyError on bound
    def next_trading_day(self, day: date) -> date: ...        # raises KeyError on bound
```

**Total** : 4 méthodes publiques + ctor.

**Notes implémentation** :
- `_fridays` et `_trading_set` = `frozenset` pour O(1) lookup
- `previous_trading_day` / `next_trading_day` via `bisect_left` / `bisect_right` sur `trading_dates` triées : O(log N)
- ctor valide non-vide + tous weekdays (lundi-vendredi) : strict, pas de samedi/dimanche dans trading_dates

#### R2-15 — Universe injecté à l'init DataFeeder

**Décision (réaffirme M10-Q5 Round 1)** : `DataFeeder.__init__(universe: tuple[str, ...], start_date: date, end_date: date, cache: OHLCVCache)`.

**Universe** :
- `tuple[str, ...]` immutable
- Construction par `data/universe.load_universe_snapshot(...)` Phase 1, en amont du DataFeeder
- Runner orchestre l'enchaînement (cf pseudo-code §3.1)

**`cache: OHLCVCache`** :
- Injecté en dépendance (DI pattern, pas de construction interne par DataFeeder)
- Permet test isolation avec fake cache
- Phase 3 : runner construit `OHLCVCache(...)` avant `DataFeeder(...)`

---

### Décisions structurantes émergentes

#### DEC-A — `actions_window` exposé par DataFeeder (consommé par runner pour module 7)

**Contexte** : Module 7 `evaluate_corporate_actions` consomme `actions_window: pd.DataFrame` (cf brief CA v1.1 §3.5). Cette fenêtre est un slice de `bundle.actions` autour du `today` du runner.

**Décision** : DataFeeder expose une 5ème méthode publique `actions_window(ticker, start_date, end_date) -> pd.DataFrame`.

**Surface** :

```python
class DataFeeder:
    # ... 4 méthodes existantes (bar_at, weekly_history, fx_rate, trading_dates) ...
    
    def actions_window(
        self, ticker: str, start_date: date, end_date: date,
    ) -> pd.DataFrame:
        """Return splits + dividends DataFrame for `ticker` between `start_date` 
        (inclusive) and `end_date` (inclusive). Empty DataFrame if no actions."""
```

**Justification** :
- Module 7 consomme `actions_window` (CA-Q16 Round 2) — surface stable
- DataFeeder est le seul à connaître les bundles → naturel d'exposer le slicing
- Évite que le runner manipule directement `bundle.actions` (couche d'isolation maintenue)

**Conséquence** : 5 méthodes publiques DataFeeder au final (vs 4 spec design §5.2). Extension non-breaking.

**Pseudo-code runner consommant DEC-A** (extrait, à valider module 11) :

```python
# Step 2a corporate_actions
window_start = clock.previous_trading_day(current_date)  # ou today si premier jour
window_end = current_date
actions_window = data_feeder.actions_window(trade.ticker, window_start, window_end)
ca_result = evaluate_corporate_actions(
    ctx, state, today=current_date, bar=bar,
    earnings_calendar=earnings_calendar,
    actions_window=actions_window,
    consecutive_no_data_days=...,
    last_known_close=...,
    last_known_close_date=...,
    clock=clock,
)
```

#### DEC-B — Cache miss partiel toléré, log warning, univers effectif réduit

**Contexte** : Si cache contient 580 tickers sur 600 demandés à l'init DataFeeder.

**Décision** : Option α — **tolérer le cache miss partiel**, log warning par ticker absent, exclure du `_daily_bundles` les tickers absents.

**Conséquence** :
- `bar_at(absent_ticker, d)` retourne `None` pour toute date
- `weekly_history(absent_ticker, as_of)` retourne `None` pour toute date
- `actions_window(absent_ticker, ...)` retourne `pd.DataFrame()` (vide)
- Runner skip le ticker dans la boucle de génération signaux (filtre `weekly_data is None`)

**Justification** :
- Cohérent B4.4 ("tickers incomplets : skip avec log warning")
- Permet de tourner le backtest même avec cache imparfait (exploration / dev)
- Reproductibilité préservée : 2 runs avec même cache → mêmes universes effectifs

**Cas pathologique** : si `len(_daily_bundles) == 0` (cache totalement vide) → exception fatale `RuntimeError("DataFeeder init failed: no tickers loaded from cache")`. Pas de backtest possible sans data.

**Métadonnée traçable** : DataFeeder expose `effective_universe: tuple[str, ...]` (= `tuple(self._daily_bundles.keys())` triés) pour reporting.

---

## Surface API finalisée

### `backtest/clock.py`

```python
from collections.abc import Iterable
from datetime import date

class Clock:
    """Concrete trading-day calendar implementing the Clock Protocol
    defined in `strategy/types.py`.
    
    Built once at the start of a backtest run, immutable thereafter.
    All methods are O(log N) or O(1).
    
    Implements types.Clock Protocol (post Round 2 extension R2-1).
    """
    
    trading_dates: tuple[date, ...]
    
    def __init__(self, trading_dates: Iterable[date]) -> None: ...
    
    def is_friday(self, day: date) -> bool:
        """O(1). True iff day is a trading day AND day.weekday() == 4."""
    
    def is_trading_day(self, day: date) -> bool:
        """O(1). True iff day in trading_dates."""
    
    def previous_trading_day(self, day: date) -> date:
        """O(log N). Most recent trading day strictly before day.
        Raises KeyError if day <= trading_dates[0]."""
    
    def next_trading_day(self, day: date) -> date:
        """O(log N). Earliest trading day strictly after day.
        Raises KeyError if day >= trading_dates[-1]."""
```

**Aucun import** : `logging`, I/O, `pandas` — module pur.

### `backtest/data_feeder.py`

```python
from collections.abc import Iterable
from datetime import date
from pathlib import Path

import pandas as pd

from trader_bot.data.cache import OHLCVCache
from trader_bot.strategy.types import DailyBar


class DataFeeder:
    """Eager-loading data layer for backtest runs.
    
    Loads all daily OHLCV bundles + EURUSD FX series from cache at init.
    Pre-resamples weekly bundles for O(1) weekly_history access.
    
    Built once at the start of a backtest run, immutable thereafter
    (no mutation of internal state post-init).
    """
    
    universe_input: tuple[str, ...]      # input from caller
    effective_universe: tuple[str, ...]  # post cache filtering (DEC-B)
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
    
    def trading_dates(self) -> tuple[date, ...]:
        """Return immutable sorted tuple of all dates with at least 1 ticker bar.
        Consumed by Clock(...) ctor."""
    
    def bar_at(self, ticker: str, day: date) -> DailyBar | None:
        """O(1). Adjusted DailyBar for ticker at day, or None if missing.
        Returns None if:
        - ticker not in effective_universe
        - day not in ticker's daily index"""
    
    def weekly_history(
        self, ticker: str, as_of: date,
    ) -> pd.DataFrame | None:
        """O(log N) slice. Adjusted weekly OHLCV up to and including the friday
        of as_of's week. Columns: ['open', 'high', 'low', 'close', 'volume'].
        Index: pd.DatetimeIndex of fridays, timezone-naive.
        
        Returns None if ticker not in effective_universe OR if no weekly bars
        available up to as_of."""
    
    def fx_rate(self, day: date) -> float | None:
        """O(1). USD per EUR for day (forward-filled from last known FX date).
        Returns None if day before first known FX date OR after last known."""
    
    def actions_window(
        self, ticker: str, start_date: date, end_date: date,
    ) -> pd.DataFrame:
        """Splits + dividends DataFrame slice for ticker between start_date 
        (inclusive) and end_date (inclusive). Empty DataFrame if no actions
        OR ticker not in effective_universe.
        
        Schema cohérent with module 7 actions_window consumption (CA-Q16)."""
```

**Imports autorisés** : `pandas`, `loguru`, `pathlib`, types Phase 1 (`OHLCVCache`), types stratégie (`DailyBar`).

---

## Pseudo-code init DataFeeder

```python
def __init__(self, universe, start_date, end_date, cache, fx_ticker="EURUSD=X"):
    self.universe_input = tuple(universe)
    self.start_date = start_date
    self.end_date = end_date
    
    # ----- 1. Load daily bundles per ticker (cache only, no live fetch)
    self._daily_bundles: dict[str, pd.DataFrame] = {}
    self._actions: dict[str, pd.DataFrame] = {}
    skipped = []
    
    for ticker in self.universe_input:
        try:
            bundle = cache.get(ticker, "daily")
        except KeyError:                          # cache miss
            logger.warning("DataFeeder: cache miss for ticker %s, skipping", ticker)
            skipped.append(ticker)
            continue
        
        ohlcv_df, actions_df, _metadata = bundle  # R2-2 hypothesis
        
        # Slice to backtest window
        ohlcv_window = ohlcv_df.loc[start_date:end_date]
        actions_window_full = actions_df.loc[start_date:end_date]
        
        if ohlcv_window.empty:
            logger.warning("DataFeeder: ticker %s has no bars in window, skipping", ticker)
            skipped.append(ticker)
            continue
        
        self._daily_bundles[ticker] = ohlcv_window
        self._actions[ticker] = actions_window_full
    
    if not self._daily_bundles:                   # DEC-B fatal case
        raise RuntimeError("DataFeeder init failed: no tickers loaded from cache")
    
    self.effective_universe = tuple(sorted(self._daily_bundles.keys()))
    
    # ----- 2. Compute trading_dates (union of all daily indices)
    all_dates: set[date] = set()
    for df in self._daily_bundles.values():
        all_dates.update(d.date() for d in df.index)
    self._trading_dates = tuple(sorted(all_dates))
    
    # ----- 3. Pre-resample weekly bundles (R2-6)
    self._weekly_bundles: dict[str, pd.DataFrame] = {}
    for ticker, daily_df in self._daily_bundles.items():
        weekly_df = utils.timeframes.resample_to_weekly(daily_df)
        self._weekly_bundles[ticker] = weekly_df
    
    # ----- 4. Load and forward-fill FX (R2-7, R2-8, R2-9)
    self._fx_series = self._load_fx_bundle(fx_ticker, cache)
    # Forward-fill on trading_dates
    daily_index = pd.DatetimeIndex(self._trading_dates)
    self._fx_series = self._fx_series.reindex(daily_index, method="ffill")
    
    logger.info(
        "DataFeeder init: %d/%d tickers loaded (%d skipped), %d trading_dates, "
        "%d weekly bars total",
        len(self.effective_universe), len(self.universe_input),
        len(skipped), len(self._trading_dates),
        sum(len(df) for df in self._weekly_bundles.values()),
    )


def _load_fx_bundle(self, fx_ticker, cache) -> pd.Series:
    """Load EURUSD FX series. Cache-first, fallback to yfinance fetch."""
    try:
        bundle = cache.get(fx_ticker, "daily")
        ohlcv_df, _, _ = bundle
        return ohlcv_df["close"]                  # USD per EUR
    except KeyError:
        # FX cache miss → fetch yfinance (R2-9 Option α)
        logger.warning(
            "DataFeeder: FX cache miss for %s, fetching from yfinance", fx_ticker,
        )
        import yfinance as yf
        df = yf.Ticker(fx_ticker).history(
            start=self.start_date, end=self.end_date, auto_adjust=False,
        )
        if df.empty:
            raise RuntimeError(
                f"DataFeeder init failed: cannot fetch FX series {fx_ticker}"
            )
        return df["Close"]
```

**Note méta** : pseudo-code à valider Round 3 grep agent (ex. nom exact `cache.get` vs `cache.get_bundle`, type retourné, signature `resample_to_weekly`).

---

## Open questions Round 3 (résiduelles)

Très peu de matière reste à arbitrer Round 3. Les questions résiduelles sont essentiellement éditoriales (signatures exactes après grep agent #4-bis).

### OQ-Round3-1 — Structure exacte du tuple retourné par `OHLCVCache.get`

**Hypothèse Round 2** : `(ohlcv_df, actions_df, metadata)` (3 éléments).

**À confirmer** : grep agent sur `data/cache.py` (signature `get` return type docstring) + `tests/data/test_cache.py` (assertions sur structure tuple).

**Risque divergence** : faible. Ratio précédent (modules 6-9) suggère 0-1 conflit.

**Si divergence** : ajustement éditorial brief v1.0 → v1.1 (option A pattern systématique Phase 3b).

### OQ-Round3-2 — Schema exact `DailyBar`

**Hypothèse Round 2** : `(ticker, date, open, high, low, close, volume)` frozen+slots.

**À confirmer** : grep `strategy/types.py` `DailyBar`.

**Risque divergence** : faible-moyen. Précédent C-1 module 7 (`ExitAction(qty, execution_price, reason)` vs brief `(reason, price, qty, date)`) suggère possibilité d'écart de naming/ordre/type.

**Si divergence** : ajustement éditorial brief v1.0 → v1.1.

### OQ-Round3-3 — Signature exacte `utils.timeframes.resample_to_weekly`

**Hypothèse Round 2** : `resample_to_weekly(daily_df: pd.DataFrame) -> pd.DataFrame`.

**À confirmer** : grep `utils/timeframes.py`.

**Risque divergence** : faible. Module Phase 1 livré, signature stable.

**Si divergence** : ajustement éditorial brief v1.0 → v1.1.

---

## IDEAs ouvertes / fermées Round 2

### Préfigurées Round 1, à logger formellement IDEAS.md Round 3

| ID | Titre | Phase de validation |
|---|---|---|
| **IDEA-015** | `pandas_market_calendars` NYSE comme source authoritative trading_dates | Phase 4 IBKR live (option B4.5 alternative) |
| **IDEA-016** | Pré-resampling weekly à l'init DataFeeder (✅ adopté Round 2 R2-6) | **CLOSED** — implémenté Round 2 |
| **IDEA-017** | Fenêtre rolling weekly_history (e.g. 200 weeks max) pour réduire RAM | Post-premier backtest tournant si RAM problématique |

### Ouverte nouvelle Round 2

| ID | Titre | Phase de validation |
|---|---|---|
| **IDEA-018** | `add_trading_days(d, n)` méthode utilitaire Clock | Si besoin émerge runner module 11 |
| **IDEA-019** | `last_trading_day_of_week(d)` pour évaluation weekly close en cas de vendredi férié | Phase 4 ou si analyse backtest révèle biais (cf design §5.1 caveat) |

### Restées ouvertes (rappel) modules précédents

- IDEA-008 (worktree + editable install)
- IDEA-009 (coverage tooling Py3.12/Win — **doit être résolue avant module 11**)
- IDEA-010 (Merger/Acquisition, P3)
- IDEA-011 (Spinoff, P3)
- IDEA-013 (BMO/AMC earnings, V2)
- IDEA-014 (Earnings P3/P4 paranoid exit, P3 post-backtest)

---

## Surface types finale (post Round 2)

### Aucun nouveau type `strategy/types.py` côté module 10

Module 10 = data plane, pas stratégie. Les types vivent dans les fichiers `backtest/clock.py` et `backtest/data_feeder.py` directement (la classe `Clock` et la classe `DataFeeder`).

### Extension `strategy/types.py` Protocol Clock (R2-1)

```python
# strategy/types.py — extension additive Round 2

class Clock(Protocol):
    """Trading-day calendar interface."""
    
    # Existing (post-aeb5213) — unchanged
    def previous_trading_day(self, day: date) -> date: ...
    def next_trading_day(self, day: date) -> date: ...
    
    # NEW — additive Round 2
    def is_friday(self, day: date) -> bool: ...
    def is_trading_day(self, day: date) -> bool: ...
```

**Action #4-bis Round 3** : agent confirme aucun call site existant casse avec extension additive (extension non-breaking par construction, mais grep mypy / Protocol satisfaction à exécuter).

### Pas d'extension `StateMachineEventType`

Module 10 n'émet pas d'events stratégie. Pas de nouveaux event types.

### Pas d'extension config Pydantic obligatoire pour module 10 lui-même

Le paramètre `min_history_weeks` (R2-7) vit dans `BacktestConfig` (qui n'est pas dans le périmètre module 10 mais module 11 runner). À ajouter au brief module 11 Round 1.

---

## Récap consolidé Round 1 + Round 2

### Architecture (Round 1)

- **M10-Q1** : 2 classes stateful (Clock + DataFeeder), pas fonctions pures
- **M10-Q2** : I/O lecture cache parquet OK, pas d'écriture, pas de fetch live (sauf FX init R2-9 Option α)
- **M10-Q3** : Logging zéro dans Clock, MEDIUM dans DataFeeder
- **M10-Q5** : Universe injecté à l'init (Round 2 confirmé R2-15)
- **M10-Q6** : Pre-open ≠ méthode Clock (= step 1 runner)
- **M10-Q7** : Tests dans 2 fichiers `tests/backtest/test_clock.py` + `tests/backtest/test_data_feeder.py`
- **M10-Q8** : Pas de test integration mini-backtest dans module 10 (reporté module 11)

### Clock (Round 1 + Round 2)

- **CLK-Q1** : trading_dates inférés union des bundles OHLCV (B4.5)
- **CLK-Q2 / R2-1** : extension Protocol existant (additif, non-breaking) avec `is_friday`, `is_trading_day`
- **CLK-Q3 / R2-14** : 4 méthodes finales : `is_friday`, `is_trading_day`, `previous_trading_day`, `next_trading_day`
- **CLK-Q4 / R2-1** : bornes lèvent KeyError (cohérent Protocol existant `-> date`). Caller garantit ne pas hit
- **CLK-Q5** : tuple immutable, frozensets précomputés

### DataFeeder (Round 1 + Round 2)

- **FEED-Q1 / R2-6** : construction eager + pré-resampling weekly + pré-fill FX
- **FEED-Q2 / R2-2** : consomme `OHLCVCache.get(ticker, "daily")` → tuple
- **FEED-Q3 / R2-4** : retourne `DailyBar` existant via helper `_row_to_daily_bar`
- **FEED-Q4 / R2-5** : `weekly_history` via `utils.timeframes.resample_to_weekly` Phase 1, pré-resampled à l'init

### Transverse (Round 1 + Round 2)

- **M10-Q4 / R2-8 / R2-9 / R2-10** : FX yfinance "EURUSD=X" USD/EUR, fetch yfinance autorisé init si cache miss (FX uniquement), forward-fill via reindex

### Décisions structurantes Round 2

- **DEC-A** : `actions_window(ticker, start, end) -> pd.DataFrame` ajoutée comme 5ème méthode publique DataFeeder (consommée par runner pour module 7)
- **DEC-B** : cache miss partiel toléré (Option α), log warning par ticker, exception si zéro ticker chargé

### Tests (Round 1 + Round 2)

- 2 fichiers tests : `test_clock.py` + `test_data_feeder.py`
- Coverage cible ≥ 90% par module
- Tests couvrent DB1, DB2, DB3 (côté data — sortie forcée module 7), DB4, DB5, DB6, DB9, tous CLK-Q4 + R2-* edge cases
- Estimation 30-40 nouveaux tests cumul module 10

---

## Engagements stratège — état Round 2 module 10

| ID | Engagement | Statut Round 2 module 10 |
|---|---|---|
| **#1** | Briefs symboliques | Maintenu (validé) |
| **#2** | Anti-monotonicité conditions composées | N/A (pas de conditions composées dans module 10) |
| **#3** | Types exhaustifs glossaire brief | Maintenu (préfiguré §"Surface types finale") |
| **#4** | Cohérence interne brief | Maintenu (signatures Round 2 cohérentes avec usage R2-* + DEC-A/B) |
| **#4-bis** | Cohérence brief ↔ code livré (pre-code review agent) | **Partial Round 2** : matière project knowledge consolidée. Grep agent obligatoire Round 3 sur 5 fichiers data layer. 0-3 conflits surfacés attendus (ratio cohérent modules 6-9). |

---

## Prochaine étape — Round 3

### Contenu Round 3 (nouvelle conversation)

**Pré-requis grep #4-bis agent (obligatoire avant brief v1.0)** :
- `strategy/types.py` (Protocol `Clock` actuel + `DailyBar` schema)
- `data/cache.py` (`OHLCVCache.get` signature + return tuple structure + comportement cache miss)
- `data/providers.py` (`OHLCVBundle` schema confirmé ou tuple direct)
- `data/universe.py` (signature loader)
- `utils/timeframes.py` (signature `resample_to_weekly` ou équivalent)

**Décisions à locker Round 3** :
- 3 OQ-Round3-* résolues post-grep
- Extension Protocol `Clock` types.py confirmée non-breaking
- Surfaces API Clock + DataFeeder finalisées

**Contenu briefs v1.0** : **DEUX briefs** Round 3, cohérent pattern modules 6-7 :

1. **`brief_clock_v1.0.md`** — `backtest/clock.py`
   - Path cible : `dev/trader-bot/docs/briefs/brief_clock_v1_0.md`
   - Estimation : 6-10 décisions formalisées, 12-18 tests, ~300-400 lignes brief
   - Coverage cible ≥ 90 %

2. **`brief_data_feeder_v1.0.md`** — `backtest/data_feeder.py`
   - Path cible : `dev/trader-bot/docs/briefs/brief_data_feeder_v1_0.md`
   - Estimation : 10-15 décisions formalisées, 20-25 tests, ~500-700 lignes brief
   - Coverage cible ≥ 90 %

**Estimation Round 3** : 4-7 échanges (cohérent modules 6/7/9). Pre-code review attendu 0-3 surfaces arbitrées. Brief v1.1 amendé post-livraison cohérent pattern.

### Cible livraison module 10

- Tests verts cumul Phase 3b : **476 baseline + 30-40 nouveaux** = ~510-520 tests
- Coverage `clock.py` ≥ 90 %, `data_feeder.py` ≥ 90 %
- HEAD commit module 10 livré (estimation 1 ou 2 commits si refactor types.py Protocol Clock séparé du commit principal)
- Mini-handoff post-livraison `phase_3b_module_10_handoff.md` à uploader project knowledge
- IDEA-016 fermée (pré-resampling adopté)
- IDEA-018, IDEA-019 ouvertes formellement IDEAS.md

---

## État du projet en fin de Round 2 module 10

| Élément | Statut |
|---|---|
| Modules 1-9 livrés | ✅ HEAD `8509e5f` (476 tests verts) |
| Round 1 module 10 | ✅ 12 décisions architecturales lockées |
| Round 2 module 10 | ✅ 13 open questions résolues (R2-1 à R2-15) + DEC-A `actions_window` + DEC-B partial cache tolerant |
| Round 3 module 10 (briefs v1.0 × 2) | 🟡 À démarrer (nouvelle conversation, grep #4-bis prérequis) |
| Cycle implémentation agent | ⏸️ Stand-by post briefs v1.0 |
| IDEA-009 coverage tooling | 🟡 À résoudre avant module 11 (rappel) |
| Fiscaliste belge follow-up | 🟡 À programmer juin-juillet 2026 |
| Modules 11-14 restants | ⏸️ Attente module 10 |

---

*Document généré conjointement par Claude Strategist et Jean-Yves le 4 mai 2026. Round 2 → 13 open questions résolues (R2-1..R2-15) + 2 décisions structurantes (DEC-A actions_window, DEC-B partial cache tolerant) + 4 IDEAs gérées (015 reporté, 016 closed, 017 reporté, 018 + 019 ouvertes). Engagement #4-bis matière project knowledge consolidée — grep agent #4-bis obligatoire Round 3 pour validation finale signatures. Round 3 attendu : 2 briefs v1.0 (clock + data_feeder) → pre-code review → briefs v1.1 → livraison.*
