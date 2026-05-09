# Brief implémentation — `data/earnings.py` (v1.0)

**Module** : `data/earnings.py`
**Phase** : Phase 1 retardé — work-item amont module 7 corporate_actions
**Source spec** : ce brief + `phase_3b_module_7_round_1.md` + `phase_3b_module_7_round_2.md` (DEC-A)
**Source formation** : N/A (infrastructure data layer, pas de règle de trading)
**Tests cibles** : `tests/data/test_earnings.py`
**Coverage cible** : ≥ 90 %
**Dépendances code** : `data/cache.py` (Phase 1), `data/providers.py` (Phase 1, pour pattern), éventuellement `pandas_market_calendars`
**Pas de dépendance sur** : `strategy/*`, `backtest/*`, autres modules consumer
**Pattern de référence** : `data/calendars.py` (`MacroCalendar` + `MacroFreshnessReport` + `check_macro_freshness`) — politique FAIL-OPEN inversée en FAIL-CLOSED
**Auteurs spec** : Claude Strategist + Jean-Yves
**Date lock v1.0** : 4 mai 2026

---

## 1. Objectif

Implémenter la couche d'accès aux dates d'earnings (publications de résultats trimestriels) pour module 7 (`corporate_actions.py`), avec politique **FAIL-CLOSED** stricte sur calendrier absent ou stale.

**Contrats** :
1. Fetch des dates d'earnings via yfinance pour une liste de tickers donnée.
2. Normalisation des dates earnings vers le `next_trading_day` côté data layer (Q5 Round 2).
3. Snapshot immutable construit en début de backtest (CA-Q15), consommé sans modification durant tout le run.
4. Cache disque versionné via `data/cache.py` (TTL 24h), pour limiter les appels yfinance.
5. Freshness check par ticker avec 3 statuts : `FRESH`, `STALE`, `UNKNOWN`. `must_block` retourne `True` sur `STALE` et `UNKNOWN` (politique FAIL-CLOSED, CA-Q8).
6. API publique pure côté retour (pas d'exception levée pour échecs réseau ; ticker introuvable → `UNKNOWN`).
7. Provenance traçable : chaque entrée porte `raw_date` (yfinance brute) + `fetched_at` (datetime du fetch).

**Politique FAIL-CLOSED** : la moindre incertitude sur le calendrier earnings d'un ticker bloque les actions de risque (P0/P1) sur ce ticker. C'est la politique inverse de `MacroCalendar` qui est FAIL-OPEN (data macro indisponible n'empêche pas les trades).

---

## 2. Décisions verrouillées (CA-Q + DEC-A + ED-Q1..Q5)

| ID | Décision | Justification |
|---|---|---|
| **CA-Q8** | Seuil freshness earnings = 7 jours (vs 60j macro) | Earnings très volatils ; calendrier doit être quasi-temps réel. 7j = 1 semaine bourse, marge de tolérance pour week-end + 1 jour férié. |
| **CA-Q15** | `EarningsCalendar` immutable durant le run, freeze début backtest | Reproductibilité = critère d'acceptation. Le run est figé → un re-fetch en cours de run violerait le déterminisme. |
| **DEC-A** | Module `data/earnings.py` séparé de `data/calendars.py` | Politique FAIL-CLOSED ≠ FAIL-OPEN macro. Mélanger forcerait branches conditionnelles partout. Pattern macro transposé tel quel sauf must_block. |
| **ED-Q1** | Source : `yfinance.Ticker(ticker).earnings_dates` index uniquement | EPS Estimate / Reported / Surprise ignorés V1. IDEA-013 V2 si BMO/AMC. |
| **ED-Q2** | Horizon fetch : `[today − 30j, today + 365j]` | 30j arrière = sécurité contre désync calendar/run. 365j avant = couvre swing 8-12 semaines + buffer large. |
| **ED-Q3** | Cache disque 24h (TTL) + snapshot mémoire run | Double-niveau identique à `MacroCalendar`. Cache disque évite re-fetch quotidien ; snapshot mémoire garantit immutabilité durant un run. |
| **ED-Q4** | Calendrier US holidays via `pandas_market_calendars` (NYSE) ou fallback SPY index OHLCV | Ne PAS construire un nouveau Clock — module 11 a son propre Clock. Helper interne `_to_next_trading_day(raw_date, calendar)`. |
| **ED-Q5** | Network failure handling : 3 retries (1s/3s/9s expo backoff). Échec définitif → ticker absent du calendar → `UNKNOWN` → FAIL-CLOSED naturel. | Pattern cohérent `data/providers.py`. Pas d'exception remontée à l'appelant : encapsulation propre. |

---

## 3. Surface API

### 3.1 Type `EarningsEntry`

```python
@dataclass(frozen=True, slots=True)
class EarningsEntry:
    """Single earnings event for one ticker.

    Invariants :
    - earnings_date is a US trading day (snapped via next_trading_day from raw_date)
    - raw_date is the original yfinance Earnings Date (date only, timezone-stripped)
    - fetched_at is the UTC datetime of the most recent successful fetch for this ticker
    """
    ticker: str
    earnings_date: date          # snapped to next trading day (ED-Q4)
    raw_date: date               # original yfinance date, for diagnostics only
    fetched_at: datetime         # UTC datetime, cache provenance
```

### 3.2 Type `EarningsCalendar`

```python
@dataclass(frozen=True, slots=True)
class EarningsCalendar:
    """Per-ticker earnings calendar, frozen for the run (CA-Q15).

    Invariants :
    - entries[ticker] is a tuple of EarningsEntry sorted ascending by earnings_date
    - entries excludes events more than 30 days in the past (ED-Q2)
    - fetched_at = max over all per-ticker fetched_at (most recent successful fetch)
    - A ticker absent from `entries` was never successfully fetched (ED-Q5 fallback)
    """
    entries: dict[str, tuple[EarningsEntry, ...]]
    fetched_at: datetime         # latest successful fetch across all tickers

    def next_earnings_after(self, ticker: str, ref: date) -> EarningsEntry | None:
        """Return the next EarningsEntry strictly after `ref` for `ticker`,
        or None if ticker absent or no upcoming earnings within horizon."""
        ...

    def is_known(self, ticker: str) -> bool:
        """Return True iff `ticker` was successfully fetched (independent of
        whether upcoming earnings exist). Used to distinguish UNKNOWN from FRESH."""
        return ticker in self.entries

    def latest_fetch_age_days(self, today: date) -> int:
        """Return integer days between today and `fetched_at` (UTC date)."""
        ...
```

### 3.3 Type `EarningsFreshnessReport`

```python
@dataclass(frozen=True, slots=True)
class EarningsFreshnessReport:
    """Per-ticker freshness — FAIL-CLOSED on UNKNOWN or STALE (CA-Q8).

    Invariants :
    - status == "FRESH"   ⇒ age_days is not None and age_days <= max_age_days
    - status == "STALE"   ⇒ age_days is not None and age_days > max_age_days
    - status == "UNKNOWN" ⇒ age_days is None (ticker absent from calendar)
    """
    ticker: str
    status: Literal["FRESH", "STALE", "UNKNOWN"]
    age_days: int | None
    message: str

    @property
    def must_block(self) -> bool:
        """FAIL-CLOSED policy : block on STALE or UNKNOWN."""
        return self.status in {"STALE", "UNKNOWN"}
```

### 3.4 Signatures publiques

```python
def fetch_earnings_calendar(
    tickers: Iterable[str],
    today: date | None = None,
    cache: Cache | None = None,
    horizon_back_days: int = 30,
    horizon_forward_days: int = 365,
    market_calendar: str = "NYSE",
) -> EarningsCalendar:
    """Build an EarningsCalendar for the given tickers (CA-Q15 snapshot).

    Behavior :
    - For each ticker, attempt to fetch yfinance Ticker.earnings_dates.
    - Apply 3-retry expo backoff on transient failures (ED-Q5).
    - Filter dates to [today − horizon_back_days, today + horizon_forward_days].
    - Snap each raw_date to next_trading_day on `market_calendar` (ED-Q4).
    - Persist successful fetches via `cache` (TTL 24h, ED-Q3).
    - Tickers with definitive fetch failure are absent from entries (ED-Q5).

    Args :
        tickers : tickers to fetch (typically S&P 500 + Nasdaq 100 universe)
        today : reference date for horizon filtering (defaults to date.today())
        cache : optional Cache from data/cache.py (auto-created if None)
        horizon_back_days : days backward to keep (default 30, ED-Q2)
        horizon_forward_days : days forward to keep (default 365, ED-Q2)
        market_calendar : pandas_market_calendars name (default "NYSE")

    Returns :
        EarningsCalendar (immutable for the rest of the run, CA-Q15)

    Raises : never. Failures are encoded as ticker absence (ED-Q5).
    """
    ...


def check_earnings_freshness(
    calendar: EarningsCalendar,
    ticker: str,
    today: date,
    max_age_days: int = 7,
) -> EarningsFreshnessReport:
    """Per-ticker freshness check (CA-Q8 = 7 days lock).

    Logic :
    - If `ticker not in calendar.entries`           → status = "UNKNOWN", age_days = None
    - Elif age_days(calendar.fetched_at, today) > max_age_days → status = "STALE"
    - Else                                          → status = "FRESH"

    Args :
        calendar : the run-frozen EarningsCalendar (CA-Q15)
        ticker : ticker to check
        today : current trading day
        max_age_days : freshness threshold (default 7, CA-Q8)

    Returns :
        EarningsFreshnessReport with `must_block` property reflecting FAIL-CLOSED.
    """
    ...
```

### 3.5 Helpers privés (non exportés)

```python
def _fetch_one_ticker(
    ticker: str,
    today: date,
    horizon_back_days: int,
    horizon_forward_days: int,
    cache: Cache,
    market_calendar,
) -> tuple[EarningsEntry, ...] | None:
    """Returns sorted entries tuple, or None on definitive failure (ED-Q5)."""
    ...

def _to_next_trading_day(raw_date: date, market_calendar) -> date:
    """Snap raw_date to next trading day. Idempotent if raw_date is already a trading day.

    Edge cases handled (Round 2 §Q5) :
    - Saturday/Sunday → Monday (or Tuesday if Monday is holiday)
    - US federal holidays (Memorial Day, Independence Day, Thanksgiving, MLK Day, ...)
    - Black Friday early-close → still trading day, no shift
    """
    ...

def _retry_with_backoff(
    fn: Callable[[], T],
    max_retries: int = 3,
    base_delay_s: float = 1.0,
    multiplier: float = 3.0,
) -> T | None:
    """Execute fn with expo backoff. Returns None on definitive failure."""
    ...
```

---

## 4. Pseudo-code

### 4.1 `fetch_earnings_calendar`

```python
def fetch_earnings_calendar(
    tickers: Iterable[str],
    today: date | None = None,
    cache: Cache | None = None,
    horizon_back_days: int = 30,
    horizon_forward_days: int = 365,
    market_calendar: str = "NYSE",
) -> EarningsCalendar:

    today = today or date.today()
    cache = cache or get_default_cache()                    # data/cache.py
    market_cal = mcal.get_calendar(market_calendar)         # pandas_market_calendars

    entries_by_ticker: dict[str, tuple[EarningsEntry, ...]] = {}
    fetch_timestamps: list[datetime] = []

    for ticker in tickers:
        # ----- 1. Try cache (TTL 24h, ED-Q3)
        cache_key = f"earnings/{ticker}/{today.isoformat()}"
        cached = cache.get(cache_key, max_age_seconds=24 * 3600)
        if cached is not None:
            entries_by_ticker[ticker] = cached.entries
            fetch_timestamps.append(cached.fetched_at)
            continue

        # ----- 2. Fetch yfinance (with retry, ED-Q5)
        result = _fetch_one_ticker(
            ticker, today, horizon_back_days, horizon_forward_days,
            cache, market_cal,
        )

        if result is None:
            # Definitive failure → ticker absent → UNKNOWN policy (FAIL-CLOSED)
            continue

        entries, fetched_at = result
        entries_by_ticker[ticker] = entries
        fetch_timestamps.append(fetched_at)

        # ----- 3. Persist in cache for next run
        cache.set(cache_key, CachedEarnings(entries=entries, fetched_at=fetched_at))

    if not fetch_timestamps:
        # All tickers failed — degenerate but representable
        latest_fetched_at = datetime.now(UTC)
    else:
        latest_fetched_at = max(fetch_timestamps)

    return EarningsCalendar(
        entries=entries_by_ticker,
        fetched_at=latest_fetched_at,
    )
```

### 4.2 `_fetch_one_ticker`

```python
def _fetch_one_ticker(
    ticker: str,
    today: date,
    horizon_back_days: int,
    horizon_forward_days: int,
    cache: Cache,
    market_calendar,
) -> tuple[tuple[EarningsEntry, ...], datetime] | None:

    def _do_fetch() -> pd.DataFrame:
        return yf.Ticker(ticker).earnings_dates           # may raise / return None

    df = _retry_with_backoff(_do_fetch, max_retries=3)
    if df is None or df.empty:
        return None

    fetched_at = datetime.now(UTC)
    horizon_low = today - timedelta(days=horizon_back_days)
    horizon_high = today + timedelta(days=horizon_forward_days)

    entries: list[EarningsEntry] = []
    for ts in df.index:
        # ts is a tz-aware Timestamp from yfinance
        raw_d = ts.date()                                  # strip timezone, keep date

        if raw_d < horizon_low or raw_d > horizon_high:
            continue

        snapped = _to_next_trading_day(raw_d, market_calendar)
        entries.append(EarningsEntry(
            ticker=ticker,
            earnings_date=snapped,
            raw_date=raw_d,
            fetched_at=fetched_at,
        ))

    entries.sort(key=lambda e: e.earnings_date)
    return tuple(entries), fetched_at
```

### 4.3 `_to_next_trading_day`

```python
def _to_next_trading_day(raw_date: date, market_calendar) -> date:
    """Snap raw_date to next NYSE trading day. Idempotent."""
    # mcal returns valid_days excluding weekends and US holidays
    valid_days = market_calendar.valid_days(
        start_date=raw_date,
        end_date=raw_date + timedelta(days=10),            # safety window
    )
    if len(valid_days) == 0:
        # Pathological : 10+ consecutive non-trading days → fall back
        return raw_date
    return valid_days[0].date()
```

### 4.4 `check_earnings_freshness`

```python
def check_earnings_freshness(
    calendar: EarningsCalendar,
    ticker: str,
    today: date,
    max_age_days: int = 7,
) -> EarningsFreshnessReport:

    # ----- 1. UNKNOWN : ticker not in calendar (ED-Q5 fallback)
    if not calendar.is_known(ticker):
        return EarningsFreshnessReport(
            ticker=ticker,
            status="UNKNOWN",
            age_days=None,
            message=f"Ticker {ticker} not in earnings calendar (fetch failed or "
                    f"never attempted). FAIL-CLOSED.",
        )

    # ----- 2. STALE / FRESH based on age
    age = calendar.latest_fetch_age_days(today)

    if age > max_age_days:
        return EarningsFreshnessReport(
            ticker=ticker,
            status="STALE",
            age_days=age,
            message=f"Earnings calendar fetch is {age} days old "
                    f"(threshold {max_age_days}). FAIL-CLOSED.",
        )

    return EarningsFreshnessReport(
        ticker=ticker,
        status="FRESH",
        age_days=age,
        message=f"Earnings calendar fetched {age} days ago.",
    )
```

### 4.5 Méthodes `EarningsCalendar`

```python
def next_earnings_after(self, ticker: str, ref: date) -> EarningsEntry | None:
    if ticker not in self.entries:
        return None
    for entry in self.entries[ticker]:                     # already sorted asc
        if entry.earnings_date > ref:
            return entry
    return None


def latest_fetch_age_days(self, today: date) -> int:
    fetched_date = self.fetched_at.astimezone(UTC).date()
    return (today - fetched_date).days
```

---

## 5. Cas extrêmes documentés (E1-E12)

| ID | Description symbolique | Outcome attendu |
|---|---|---|
| **E1** | Ticker fetch nominal : 4 earnings dans l'horizon | `entries[ticker]` contient 4 EarningsEntry triés croissant |
| **E2** | Ticker fetch retourne 0 earnings (action obscure, low coverage) | `entries[ticker] = ()` (tuple vide). `is_known(ticker)` retourne `True`. Distinction UNKNOWN vs « known but quiet ». |
| **E3** | yfinance retourne `None` ou DataFrame vide | `_fetch_one_ticker` retourne None, ticker absent du calendar → UNKNOWN |
| **E4** | yfinance lève exception transitoire (timeout, 503) | Retry 3x avec backoff 1s/3s/9s. Si tous échouent → ticker absent → UNKNOWN |
| **E5** | yfinance lève exception définitive (ticker délisté, 404) | Retry 3x sans succès → ticker absent → UNKNOWN |
| **E6** | Earnings raw date = samedi | Snappée au lundi suivant (sauf si lundi férié → mardi, etc.) |
| **E7** | Earnings raw date = vendredi férié (ex Good Friday) | Snappée au lundi suivant. Test explicite avec calendar 2024 (Good Friday = 29 mars 2024). |
| **E8** | Earnings raw date dans le passé > horizon_back_days | Filtrée out. Pas dans entries. |
| **E9** | Earnings raw date dans le futur > horizon_forward_days | Filtrée out. Pas dans entries. |
| **E10** | Cache hit récent (< 24h) | Pas de fetch yfinance, entries reconstituées depuis cache, `fetched_at` reflète le fetch original |
| **E11** | Cache stale (> 24h) | Re-fetch yfinance, cache écrasé, nouveau `fetched_at` |
| **E12** | Tous les tickers échouent au fetch | `entries = {}`, `fetched_at = datetime.now(UTC)` (degenerate but representable). Toute ticker checkée → UNKNOWN. |

**Note engagement #1 — briefs symboliques** : pour chaque cas E, l'agent construit la fixture qui satisfait les contraintes nommées. Pas de valeurs numériques imposées. Exemple E6 : « un earnings raw date qui tombe un samedi ; le test vérifie que earnings_date est le lundi suivant et que raw_date conserve le samedi. » L'agent choisit la date exacte.

---

## 6. Tests requis

### 6.1 Fichier `tests/data/test_earnings.py`

Coverage cible ≥ 90 %. Pattern d'inspiration : `tests/data/test_calendars.py` existant.

### 6.2 Fixtures factory recommandées (extension `tests/data/conftest.py`)

```python
@pytest.fixture
def make_earnings_dates_df() -> Callable:
    """Build a fake yfinance Ticker.earnings_dates DataFrame.

    Usage : make_earnings_dates_df([date(2024, 6, 15), date(2024, 9, 20)])
    Returns : DataFrame indexed on tz-aware Timestamps.
    """
    ...

@pytest.fixture
def mock_yfinance_ticker(monkeypatch) -> Callable:
    """Patch yf.Ticker(...).earnings_dates for a given ticker.

    Modes :
    - return_value : DataFrame to return
    - raise : exception to raise on call
    - empty : return empty DataFrame
    - none : return None
    """
    ...
```

### 6.3 Plan de tests (17 tests)

| # | Cas couvert | Référence |
|---|---|---|
| 1 | E1 — fetch nominal multi-tickers, calendar bien formé | §4.1 |
| 2 | E2 — ticker fetched mais 0 earnings : `is_known=True`, `entries[ticker]=()` | §3.2 invariant |
| 3 | E3 — yfinance retourne None : ticker absent, `is_known=False` | §4.2 |
| 4 | E3-bis — yfinance retourne DataFrame vide : ticker absent | §4.2 |
| 5 | E4 — exception transitoire : retry 3x puis succès au 2ᵉ | ED-Q5 |
| 6 | E5 — exception définitive : 3 échecs → ticker absent | ED-Q5 |
| 7 | E6 — raw_date = samedi → earnings_date = lundi, raw_date conservé | ED-Q4 |
| 8 | E7 — raw_date = vendredi férié → earnings_date = lundi suivant | ED-Q4 |
| 9 | E8 — raw_date passée > 30j filtrée out | ED-Q2 |
| 10 | E9 — raw_date future > 365j filtrée out | ED-Q2 |
| 11 | E10 — cache hit récent : pas de fetch yfinance, entries reconstituées | ED-Q3 |
| 12 | E11 — cache stale > 24h : re-fetch | ED-Q3 |
| 13 | `next_earnings_after` : retourne le bon entry trié, None si rien après ref | §3.2 |
| 14 | `is_known` : True si ticker fetched, False sinon | §3.2 |
| 15 | `check_earnings_freshness` FRESH : age ≤ 7j, must_block=False | §4.4 |
| 16 | `check_earnings_freshness` STALE : age > 7j, must_block=True | §4.4 |
| 17 | `check_earnings_freshness` UNKNOWN : ticker absent, must_block=True, age_days=None | §4.4 |

### 6.4 Tests structuraux/régression

| # | Cas | Vérifie |
|---|---|---|
| 18 | EarningsEntry, EarningsCalendar, EarningsFreshnessReport sont frozen+slots | dataclass.fields, hasattr `__slots__`, `frozen=True` via tentative de mutation |
| 19 | E12 — tous les tickers échouent : `entries={}`, calendar utilisable | §4.1 dégénéré |
| 20 | Régression : 314 tests Phase 3b modules 1-6 + tests Phase 1 toujours verts | Non-régression |

**Total : 17-20 tests**. Coverage ≥ 90 % atteinte par construction.

---

## 7. YAML / Config Pydantic

**Aucun.**

Tous les paramètres sont passés explicitement à `fetch_earnings_calendar` ou hardcodés (CA-Q8 max_age_days=7, ED-Q3 cache TTL=24h, ED-Q5 retry=3). Pas de seuils variables côté utilisateur final.

→ **Pas de modification de `configs/strategy_shl_us_v1.1.yaml`**.
→ **Pas de modification de `data/config.py`** (si existant).

C'est volontaire : le calendrier earnings est un service infrastructure, pas une stratégie configurable.

---

## 8. Critères d'acceptation revue stratège

- [ ] CA-Q8, CA-Q15, DEC-A respectés
- [ ] ED-Q1 à ED-Q5 implémentés conformément
- [ ] `EarningsEntry`, `EarningsCalendar`, `EarningsFreshnessReport` ajoutés à `data/earnings.py` (ou `data/types.py` selon convention existante) avec `frozen=True, slots=True`
- [ ] Signature publique strictement `fetch_earnings_calendar(tickers, today, cache, horizon_back_days, horizon_forward_days, market_calendar) → EarningsCalendar`
- [ ] Signature publique strictement `check_earnings_freshness(calendar, ticker, today, max_age_days) → EarningsFreshnessReport`
- [ ] Aucune exception remontée par `fetch_earnings_calendar` sur échec réseau (encapsulation ED-Q5)
- [ ] Pattern retry 3x avec backoff 1s/3s/9s
- [ ] Cache disque utilise `data/cache.py` existant (TTL 24h)
- [ ] Snapshot run `EarningsCalendar` reste immutable (frozen) — pas de mutation ni de re-fetch in-flight
- [ ] Normalisation `next_trading_day` pour week-ends + jours fériés US (NYSE calendar)
- [ ] 17-20 tests présents et verts
- [ ] 314 tests Phase 3b modules 1-6 + suite Phase 1 toujours verts (zéro régression)
- [ ] Coverage `data/earnings.py` ≥ 90 %
- [ ] `ruff check` propre
- [ ] Naming Python : `earnings_date`, `raw_date`, `fetched_at`, `max_age_days`, `must_block` (lowercase strict)
- [ ] Distinction `is_known(ticker) is False` (UNKNOWN) vs `is_known(ticker) is True and entries[ticker] == ()` (KNOWN_QUIET) — testée

---

## 9. Glossaire types (engagement #3 — exhaustif)

| Type | Origine | Rôle dans `data/earnings.py` |
|---|---|---|
| `EarningsEntry` | NOUVEAU (§3.1) | Une publication d'earnings pour un ticker |
| `EarningsCalendar` | NOUVEAU (§3.2) | Snapshot run-frozen, retourné par `fetch_earnings_calendar` |
| `EarningsFreshnessReport` | NOUVEAU (§3.3) | Output de `check_earnings_freshness`, exposé `must_block` |
| `Cache` | Existant (`data/cache.py` Phase 1) | Persistance disque versionnée TTL 24h |
| `date` | stdlib | Type des `earnings_date`, `raw_date`, `today` |
| `datetime` | stdlib | Type de `fetched_at`, en UTC |
| `Iterable[str]` | stdlib | Type des tickers en entrée |
| `pd.DataFrame` | pandas | Format brut yfinance `Ticker.earnings_dates` (interne uniquement) |

Aucun type créé en plus. Aucun import depuis `strategy/*` ou `backtest/*` (séparation des couches stricte).

---

## 10. Notes de relecture (engagement #4)

**Vérification cohérence interne brief** :
- `EarningsEntry.fetched_at` (datetime) vs `EarningsCalendar.fetched_at` (datetime) : sémantique différente. Le premier = fetch de ce ticker. Le second = max sur tous les tickers (le plus récent fetch réussi du calendar). Documenté §3.1 et §3.2 invariants.
- `latest_fetch_age_days` retourne un `int` (pas un float), cohérent avec `EarningsFreshnessReport.age_days: int | None`. Pas de risque d'arrondi.
- `check_earnings_freshness` n'utilise que `calendar.is_known()` et `calendar.latest_fetch_age_days()` — pas de duplication de logique.
- Les helpers privés `_fetch_one_ticker`, `_to_next_trading_day`, `_retry_with_backoff` sont utilisés exactement comme déclarés. Pas d'orphelins.

**Vérification cohérence avec convention Phase 3b et data layer Phase 1** :
- Frozen+slots : `EarningsEntry`, `EarningsCalendar`, `EarningsFreshnessReport` ✓
- Naming lowercase : `earnings_date`, `raw_date`, `fetched_at`, `max_age_days`, `is_known`, `next_earnings_after`, `latest_fetch_age_days` ✓
- Module pas pur (data layer accepte logging et I/O cache), mais retours déterministes
- Pattern transposé `MacroCalendar` : ✓ (vérifié grep Round 2)

**Vérification anti-monotonicité (engagement #2)** :
- Aucune condition composée AND/OR sur fonctions partageant des arguments. Les 3 branches de `check_earnings_freshness` sont mutuellement exclusives par construction (`is_known` puis `age > threshold`). N/A.

**Vérification engagement #4-bis (cohérence brief ↔ code livré post-157185a)** :
- `data/calendars.py` 276 lignes intégral consulté Round 2. Pattern `MacroCalendar`/`MacroFreshnessReport`/`check_macro_freshness` confirmé transposable.
- `data/providers.py` consulté Round 2 : aucune référence à `yf.Ticker.earnings_dates`. Le brief introduit cet appel comme nouveau (yfinance déjà dans deps Phase 1).
- `data/cache.py` consulté indirectement (mentionné Phase 1 livré). Le brief assume `cache.get(key, max_age_seconds)` et `cache.set(key, value)` — agent à vérifier signature exacte avant code, et signaler en pre-code si divergence (procédure dérive bloquée Phase 3b).
- `pandas_market_calendars` : à vérifier dans `pyproject.toml`/`requirements.txt`. Si absent, agent doit l'ajouter ou utiliser fallback (SPY index OHLCV pour valid_days).

**Pre-code review attendue** : agent vérifie `data/cache.py` API et `pandas_market_calendars` disponibilité avant écriture. Si divergence, surface en pre-code (cohérent procédure `workflow_phase_3b.md` — dérive bloquée Phase 3b).

---

## 11. Estimation et ressources

**Estimation v1.0** : 5-8 échanges agent.

**Modules consommés (lecture seule)** :
- `data/cache.py` : `Cache.get`, `Cache.set` (à vérifier signature exacte pre-code)
- `data/providers.py` : pattern retry/expo backoff (référence)
- `data/calendars.py` : pattern `MacroCalendar` (référence structurelle)

**Modules à créer** :
- `data/earnings.py` : `EarningsEntry`, `EarningsCalendar`, `EarningsFreshnessReport`, `fetch_earnings_calendar`, `check_earnings_freshness`, helpers privés
- `tests/data/test_earnings.py` : 17-20 tests

**Modules à étendre** :
- `tests/data/conftest.py` : fixtures `make_earnings_dates_df`, `mock_yfinance_ticker`

**Dépendances externes à vérifier dans `pyproject.toml`** :
- `pandas_market_calendars` (probable, pour NYSE calendar)
- `yfinance` (déjà présent Phase 1)

---

*Brief généré conjointement par Claude Strategist et Jean-Yves le 4 mai 2026. v1.0 lock après validation 9 questions Round 3 (ED-Q1..Q5 + CA-Q16..Q19) le même jour. Dépendance amont obligatoire pour module 7 `corporate_actions.py` (DEC-A).*
