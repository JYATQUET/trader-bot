# Brief implémentation — `data/earnings.py` (v1.1)

**Module** : `data/earnings.py`
**Phase** : Phase 1 retardé — work-item amont module 7 corporate_actions
**Source spec** : ce brief + `phase_3b_module_7_round_1.md` + `phase_3b_module_7_round_2.md` (DEC-A) + `phase_3b_module_7_round_3.md` (arbitrages conflits)
**Tests cibles** : `tests/data/test_earnings.py`
**Coverage cible** : ≥ 90 %
**Dépendances code** : file I/O direct (`pathlib`, `json`), `pandas_market_calendars` (NEW dep), `yfinance` (Phase 1)
**Pas de dépendance sur** : `data/cache.py` (séparation, cf E-1 Option α), `strategy/*`, `backtest/*`
**Pattern de référence** : `data/calendars.py` (`MacroCalendar` + `MacroFreshnessReport`) — politique FAIL-OPEN inversée en FAIL-CLOSED
**Auteurs spec** : Claude Strategist + Jean-Yves
**Date lock v1.0** : 4 mai 2026
**Date amendement v1.1** : 4 mai 2026 (corrections post-livraison code)
**Statut implémentation** : ✅ Livré commit `1ec7da3`, 21 tests verts, ruff propre

---

## Changelog v1.0 → v1.1

Corrections éditoriales appliquées suite à 3 conflits brief ↔ code surfacés par l'agent en pre-code (procédure `workflow_phase_3b.md` — dérive bloquée). Aucune décision ED-Q ou CA-Q modifiée. Le code livré (`1ec7da3`) suit la v1.1.

1. **E-1 Cache API** : `data/cache.py` (classe `OHLCVCache`) trop spécialisée (parquet, namespace `ohlcv/{frequency}/`). Refactor générique hors scope. **Bypass cache.py, file I/O direct** sous `cache/earnings/{TICKER}.json`. Signature publique perd `cache: Cache | None`, gagne `cache_dir: Path | None = None` (default `Path("cache/earnings/")`). Helpers privés `_load_cache(ticker, cache_dir)` / `_save_cache(ticker, entries, fetched_at, cache_dir)` au lieu de `cache.get/set`.

2. **E-2 pandas_market_calendars absent de pyproject** : ajout `pandas-market-calendars>=4.0` dans `pyproject.toml` dependencies. Lib mature, dep minimale, évite hardcoding de la liste des US holidays.

3. **E-3 Retry pattern brief expo vs code linéaire** : la mention « pattern cohérent `data/providers.py` » du brief v1.0 était imprécise. Le pattern réel est **linéaire** : `time.sleep(base_delay_s * attempt)` avec `_DEFAULT_BACKOFF_S = 1.5`. Adopté tel quel (Option L) pour cohérence inter-module. Signature `_retry_with_backoff(fn, max_retries=3, base_delay_s=1.5)` — paramètre `multiplier` retiré, pas utilisé en linéaire. Délais 1.5s / 3s / 4.5s (vs 1s/3s/9s expo prévu v1.0).

Ces corrections sont **éditoriales uniquement** : aucune décision ED-Q1..Q5 ou CA-Q modifiée, aucun changement sémantique. Le brief v1.1 est le source design de référence.

**Note méta** : la v1.0 avait été rédigée en assumant un `Cache` générique key-value (avec TTL paramétré) et une cohérence inter-pattern providers.py basée sur la lecture du Round 2 sans grep ligne par ligne du code. L'engagement #4-bis a permis de surfacer les divergences en pre-code, conformément à son intent. Tous les conflits ont été surfacés et arbitrés par le propriétaire AVANT toute écriture de code (procédure `workflow_phase_3b.md` validée).

---

## 1. Objectif

Implémenter la couche d'accès aux dates d'earnings (publications de résultats trimestriels) pour module 7 (`corporate_actions.py`), avec politique **FAIL-CLOSED** stricte sur calendrier absent ou stale.

**Contrats** :
1. Fetch des dates d'earnings via yfinance pour une liste de tickers donnée.
2. Normalisation des dates earnings vers le `next_trading_day` côté data layer (Q5 Round 2).
3. Snapshot immutable construit en début de backtest (CA-Q15), consommé sans modification durant tout le run.
4. Cache disque file I/O direct sous `cache/earnings/{TICKER}.json` (E-1 Option α), TTL 24h via `Path.stat().st_mtime`.
5. Freshness check par ticker avec 3 statuts : `FRESH`, `STALE`, `UNKNOWN`. `must_block` retourne `True` sur `STALE` et `UNKNOWN` (politique FAIL-CLOSED, CA-Q8).
6. API publique pure côté retour (pas d'exception levée pour échecs réseau ; ticker introuvable → `UNKNOWN`).
7. Provenance traçable : chaque entrée porte `raw_date` (yfinance brute) + `fetched_at` (datetime du fetch).

**Politique FAIL-CLOSED** : la moindre incertitude sur le calendrier earnings d'un ticker bloque les actions de risque (P0/P1) sur ce ticker. C'est la politique inverse de `MacroCalendar` qui est FAIL-OPEN.

---

## 2. Décisions verrouillées (CA-Q + DEC-A + ED-Q1..Q5)

| ID | Décision | Justification |
|---|---|---|
| **CA-Q8** | Seuil freshness earnings = 7 jours (vs 60j macro) | Earnings très volatils ; calendrier doit être quasi-temps réel. 7j = 1 semaine bourse, marge de tolérance pour week-end + 1 jour férié. |
| **CA-Q15** | `EarningsCalendar` immutable durant le run, freeze début backtest | Reproductibilité = critère d'acceptation. Pas de re-fetch in-flight. |
| **DEC-A** | Module `data/earnings.py` séparé de `data/calendars.py` | Politique FAIL-CLOSED ≠ FAIL-OPEN macro. |
| **ED-Q1** | Source : `yfinance.Ticker(ticker).earnings_dates` index uniquement | EPS Estimate / Reported / Surprise ignorés V1. IDEA-013 V2 si BMO/AMC. |
| **ED-Q2** | Horizon fetch : `[today − 30j, today + 365j]` | 30j arrière = sécurité contre désync. 365j avant = couvre swing + buffer. |
| **ED-Q3 (amendé v1.1)** | **Cache disque file I/O direct sous `cache/earnings/{TICKER}.json` (E-1 Option α)**, TTL 24h via `Path.stat().st_mtime`. **Pas de dépendance à `data/cache.py`**. | OHLCVCache trop spécialisé pour être réutilisé. File I/O JSON simple, séparation claire conforme à l'esprit DEC-A « module séparé ». |
| **ED-Q4** | Calendrier US holidays via `pandas_market_calendars` (NYSE) — **dep ajoutée pyproject E-2 Option I** | Lib dédiée mature. Évite hardcoding holidays = dette tech. Helper interne `_to_next_trading_day(raw_date, calendar)`. |
| **ED-Q5 (amendé v1.1)** | Network failure : 3 retries avec **backoff linéaire** `time.sleep(base_delay_s * attempt)`, `base_delay_s = 1.5` (E-3 Option L). Délais 1.5s / 3s / 4.5s. | Cohérent `_DEFAULT_BACKOFF_S` de `data/providers.py`. Échec définitif → ticker absent du calendar → `UNKNOWN` → FAIL-CLOSED naturel. Pas d'exception remontée à l'appelant. |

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

### 3.4 Signatures publiques (amendée v1.1)

```python
def fetch_earnings_calendar(
    tickers: Iterable[str],
    today: date | None = None,
    cache_dir: Path | None = None,                          # E-1 amendé v1.1
    horizon_back_days: int = 30,
    horizon_forward_days: int = 365,
    market_calendar: str = "NYSE",
) -> EarningsCalendar:
    """Build an EarningsCalendar for the given tickers (CA-Q15 snapshot).

    Behavior :
    - For each ticker, attempt to fetch yfinance Ticker.earnings_dates.
    - Apply 3-retry linear backoff on transient failures (ED-Q5 amendé v1.1, 1.5s * attempt).
    - Filter dates to [today − horizon_back_days, today + horizon_forward_days].
    - Snap each raw_date to next_trading_day on `market_calendar` (ED-Q4).
    - Persist successful fetches via JSON file I/O under cache_dir (TTL 24h via mtime).
    - Tickers with definitive fetch failure are absent from entries (ED-Q5).

    Args :
        tickers : tickers to fetch (typically S&P 500 + Nasdaq 100 universe)
        today : reference date for horizon filtering (defaults to date.today())
        cache_dir : directory for JSON cache files (default Path("cache/earnings/"))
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
    """
    ...
```

### 3.5 Helpers privés (non exportés, amendés v1.1)

```python
def _fetch_one_ticker(
    ticker: str,
    today: date,
    horizon_back_days: int,
    horizon_forward_days: int,
    cache_dir: Path,                                        # E-1 amendé
    market_calendar,
) -> tuple[tuple[EarningsEntry, ...], datetime] | None:
    """Returns (entries, fetched_at), or None on definitive failure (ED-Q5)."""
    ...

def _load_cache(ticker: str, cache_dir: Path) -> tuple[tuple[EarningsEntry, ...], datetime] | None:
    """Load cached entries from cache_dir/{TICKER}.json if mtime < 24h, else None.

    JSON format :
    {
      "entries": [
        {"ticker": "...", "earnings_date": "YYYY-MM-DD",
         "raw_date": "YYYY-MM-DD",
         "fetched_at": "YYYY-MM-DDTHH:MM:SS+00:00"},
        ...
      ],
      "fetched_at": "YYYY-MM-DDTHH:MM:SS+00:00"
    }

    TTL via Path.stat().st_mtime, 24h hard-coded (ED-Q3 amendé v1.1).
    Returns None if file missing, stale, malformed, or parse error.
    """
    ...

def _save_cache(
    ticker: str,
    entries: tuple[EarningsEntry, ...],
    fetched_at: datetime,
    cache_dir: Path,
) -> None:
    """Persist entries to cache_dir/{TICKER}.json. mkdir cache_dir if needed.

    Serialization :
    - date → ISO string (YYYY-MM-DD)
    - datetime → ISO string with UTC offset
    - json.dump with default=str fallback for safety
    """
    ...

def _to_next_trading_day(raw_date: date, market_calendar) -> date:
    """Snap raw_date to next NYSE trading day. Idempotent if raw_date is already a trading day.

    Edge cases handled :
    - Saturday/Sunday → Monday (or Tuesday if Monday is holiday)
    - US federal holidays (Memorial Day, Independence Day, Thanksgiving, MLK Day, Good Friday, ...)
    - Black Friday early-close → still trading day, no shift
    """
    ...

def _retry_with_backoff(
    fn: Callable[[], T],
    max_retries: int = 3,
    base_delay_s: float = 1.5,                              # E-3 amendé v1.1
) -> T | None:
    """Execute fn with linear backoff (delay = base_delay_s * attempt).

    Delays : 1.5s / 3s / 4.5s (cohérent _DEFAULT_BACKOFF_S de providers.py).
    Returns None on definitive failure after max_retries attempts.
    """
    ...
```

---

## 4. Pseudo-code (amendé v1.1)

### 4.1 `fetch_earnings_calendar`

```python
def fetch_earnings_calendar(
    tickers: Iterable[str],
    today: date | None = None,
    cache_dir: Path | None = None,
    horizon_back_days: int = 30,
    horizon_forward_days: int = 365,
    market_calendar: str = "NYSE",
) -> EarningsCalendar:

    today = today or date.today()
    cache_dir = cache_dir or Path("cache/earnings/")
    cache_dir.mkdir(parents=True, exist_ok=True)
    market_cal = mcal.get_calendar(market_calendar)

    entries_by_ticker: dict[str, tuple[EarningsEntry, ...]] = {}
    fetch_timestamps: list[datetime] = []

    for ticker in tickers:
        # ----- 1. Try cache (TTL 24h via mtime, E-1 amendé)
        cached = _load_cache(ticker, cache_dir)
        if cached is not None:
            entries, fetched_at = cached
            entries_by_ticker[ticker] = entries
            fetch_timestamps.append(fetched_at)
            continue

        # ----- 2. Fetch yfinance (with linear retry, E-3 amendé)
        result = _fetch_one_ticker(
            ticker, today, horizon_back_days, horizon_forward_days,
            cache_dir, market_cal,
        )

        if result is None:
            # Definitive failure → ticker absent → UNKNOWN policy (FAIL-CLOSED)
            continue

        entries, fetched_at = result
        entries_by_ticker[ticker] = entries
        fetch_timestamps.append(fetched_at)

        # ----- 3. Persist to JSON cache for next run
        _save_cache(ticker, entries, fetched_at, cache_dir)

    if not fetch_timestamps:
        latest_fetched_at = datetime.now(UTC)               # all-failed degenerate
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
    cache_dir: Path,
    market_calendar,
) -> tuple[tuple[EarningsEntry, ...], datetime] | None:

    def _do_fetch() -> pd.DataFrame:
        return yf.Ticker(ticker).earnings_dates           # may raise / return None

    df = _retry_with_backoff(_do_fetch, max_retries=3, base_delay_s=1.5)
    if df is None or df.empty:
        return None

    fetched_at = datetime.now(UTC)
    horizon_low = today - timedelta(days=horizon_back_days)
    horizon_high = today + timedelta(days=horizon_forward_days)

    entries: list[EarningsEntry] = []
    for ts in df.index:
        raw_d = ts.date()                                  # strip timezone, keep date
        if raw_d < horizon_low or raw_d > horizon_high:
            continue
        snapped = _to_next_trading_day(raw_d, market_calendar)
        entries.append(EarningsEntry(
            ticker=ticker, earnings_date=snapped,
            raw_date=raw_d, fetched_at=fetched_at,
        ))

    entries.sort(key=lambda e: e.earnings_date)
    return tuple(entries), fetched_at
```

### 4.3 `_retry_with_backoff` (amendé v1.1, linéaire)

```python
def _retry_with_backoff(
    fn: Callable[[], T],
    max_retries: int = 3,
    base_delay_s: float = 1.5,
) -> T | None:
    """Linear backoff retry. Delays : 1.5s / 3s / 4.5s."""
    for attempt in range(1, max_retries + 1):
        try:
            return fn()
        except Exception:
            if attempt < max_retries:
                time.sleep(base_delay_s * attempt)         # linear, not expo
            continue
    return None
```

### 4.4 `_load_cache` / `_save_cache` (NOUVEAUX v1.1)

```python
def _load_cache(ticker: str, cache_dir: Path) -> tuple[tuple[EarningsEntry, ...], datetime] | None:
    cache_path = cache_dir / f"{ticker}.json"
    if not cache_path.exists():
        return None

    # TTL 24h check via mtime
    mtime = datetime.fromtimestamp(cache_path.stat().st_mtime, tz=UTC)
    age = datetime.now(UTC) - mtime
    if age.total_seconds() > 24 * 3600:
        return None

    try:
        data = json.loads(cache_path.read_text())
        entries = tuple(
            EarningsEntry(
                ticker=e["ticker"],
                earnings_date=date.fromisoformat(e["earnings_date"]),
                raw_date=date.fromisoformat(e["raw_date"]),
                fetched_at=datetime.fromisoformat(e["fetched_at"]),
            )
            for e in data["entries"]
        )
        fetched_at = datetime.fromisoformat(data["fetched_at"])
        return entries, fetched_at
    except (json.JSONDecodeError, KeyError, ValueError):
        return None                                         # malformed → re-fetch


def _save_cache(
    ticker: str,
    entries: tuple[EarningsEntry, ...],
    fetched_at: datetime,
    cache_dir: Path,
) -> None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_path = cache_dir / f"{ticker}.json"
    payload = {
        "entries": [
            {
                "ticker": e.ticker,
                "earnings_date": e.earnings_date.isoformat(),
                "raw_date": e.raw_date.isoformat(),
                "fetched_at": e.fetched_at.isoformat(),
            }
            for e in entries
        ],
        "fetched_at": fetched_at.isoformat(),
    }
    cache_path.write_text(json.dumps(payload, indent=2))
```

### 4.5 `_to_next_trading_day` et `check_earnings_freshness`

(inchangés v1.0 — voir source brief v1.0 ou code livré commit `1ec7da3`)

---

## 5. Cas extrêmes documentés (E1-E12)

(inchangés v1.0)

| ID | Description symbolique | Outcome attendu |
|---|---|---|
| **E1** | Ticker fetch nominal : 4 earnings dans l'horizon | `entries[ticker]` contient 4 EarningsEntry triés croissant |
| **E2** | Ticker fetch retourne 0 earnings | `entries[ticker] = ()`. `is_known(ticker)` retourne `True`. |
| **E3** | yfinance retourne `None` ou DataFrame vide | `_fetch_one_ticker` retourne None, ticker absent → UNKNOWN |
| **E4** | yfinance lève exception transitoire | Retry 3x linéaire. Succès si une tentative passe. |
| **E5** | yfinance lève exception définitive | Retry 3x sans succès → ticker absent → UNKNOWN |
| **E6** | Earnings raw date = samedi | Snappée au lundi suivant |
| **E7** | Earnings raw date = vendredi férié (ex Good Friday) | Snappée au lundi suivant |
| **E8** | Earnings raw date passé > horizon_back_days | Filtrée out |
| **E9** | Earnings raw date futur > horizon_forward_days | Filtrée out |
| **E10** | Cache hit récent (mtime < 24h) | Pas de fetch yfinance, entries reconstituées depuis JSON |
| **E11** | Cache stale (mtime > 24h) | Re-fetch yfinance, JSON écrasé |
| **E12** | Tous les tickers échouent | `entries = {}`, `fetched_at = datetime.now(UTC)` |

---

## 6. Tests requis

### 6.1 Fichier `tests/data/test_earnings.py`

Coverage cible ≥ 90 %. Pattern d'inspiration : `tests/data/test_calendars.py` existant.

### 6.2 Plan de tests (17-20 tests)

(inchangé v1.0 — voir détail brief v1.0 §6.3)

**Statut livré commit `1ec7da3` : 21 tests verts** (E1-E12 + freshness + structural + cache schema). Marge confortable, +1-4 vs cibles.

---

## 7. YAML / Config Pydantic

**Aucun.** Tous les paramètres sont passés explicitement à `fetch_earnings_calendar` ou hardcodés.

---

## 8. Critères d'acceptation revue stratège (amendés v1.1)

- [x] CA-Q8, CA-Q15, DEC-A respectés
- [x] ED-Q1 à ED-Q5 (v1.1) implémentés conformément
- [x] `EarningsEntry`, `EarningsCalendar`, `EarningsFreshnessReport` avec `frozen=True, slots=True`
- [x] Signature `fetch_earnings_calendar(tickers, today, cache_dir, horizon_back_days, horizon_forward_days, market_calendar) → EarningsCalendar` (cache_dir au lieu de cache, E-1 amendé)
- [x] Signature `check_earnings_freshness(calendar, ticker, today, max_age_days) → EarningsFreshnessReport`
- [x] Aucune exception remontée par `fetch_earnings_calendar` sur échec réseau
- [x] Pattern retry **linéaire** 1.5s / 3s / 4.5s (E-3 amendé v1.1)
- [x] Cache JSON file I/O direct sous `cache/earnings/{TICKER}.json` (E-1 amendé v1.1)
- [x] TTL 24h via `Path.stat().st_mtime`
- [x] Snapshot run `EarningsCalendar` reste immutable (frozen)
- [x] `pandas-market-calendars>=4.0` ajouté à `pyproject.toml` (E-2)
- [x] Normalisation `next_trading_day` pour week-ends + jours fériés US via NYSE calendar
- [x] 21 tests présents et verts (cible 17-20)
- [x] 314 tests Phase 3b modules 1-6 + suite Phase 1 toujours verts (zéro régression → 335 total)
- [x] Coverage `data/earnings.py` ≥ 90 %
- [x] `ruff check` propre
- [x] Distinction `is_known(ticker) is False` (UNKNOWN) vs `is_known(ticker) is True and entries[ticker] == ()` (KNOWN_QUIET) — testée

---

## 9. Glossaire types (amendé v1.1)

| Type | Origine | Rôle dans `data/earnings.py` |
|---|---|---|
| `EarningsEntry` | NOUVEAU (§3.1) | Une publication d'earnings pour un ticker |
| `EarningsCalendar` | NOUVEAU (§3.2) | Snapshot run-frozen, retourné par `fetch_earnings_calendar` |
| `EarningsFreshnessReport` | NOUVEAU (§3.3) | Output de `check_earnings_freshness`, exposé `must_block` |
| ~~`Cache`~~ | ~~Existant `data/cache.py`~~ | **Retiré v1.1** : bypass cache.py (E-1 Option α) |
| `Path` | stdlib `pathlib` | Type de `cache_dir` pour file I/O direct |
| `date` | stdlib | Type des `earnings_date`, `raw_date`, `today` |
| `datetime` | stdlib | Type de `fetched_at`, en UTC |
| `Iterable[str]` | stdlib | Type des tickers en entrée |
| `pd.DataFrame` | pandas | Format brut yfinance `Ticker.earnings_dates` (interne uniquement) |

Aucun import depuis `strategy/*` ou `backtest/*` (séparation des couches stricte).

---

## 10. Notes de relecture (engagement #4)

**Vérification cohérence interne brief v1.1** :
- Signatures publiques (§3.4) cohérentes avec pseudo-code §4.1 (10 params reconciled).
- `_load_cache` / `_save_cache` documentent le format JSON exact (round-trippable).
- `_retry_with_backoff` linéaire signature alignée avec usage `_fetch_one_ticker`.
- Plus de référence à `data/cache.py` (Cache, CachedEarnings) — purgé v1.1.

**Vérification engagement #4-bis renforcée v1.1** :
- 3 conflits brief↔code surfacés et arbitrés AVANT code (procédure `workflow_phase_3b.md`).
- Brief v1.1 reflète le code livré (commit `1ec7da3`).
- Le brief v1.0 archivé pour traçabilité ; v1.1 = source design de référence.

**Documentation asymétrie retry vs providers.py** :
- `data/providers.py` : `_DEFAULT_BACKOFF_S = 1.5`, `time.sleep(self.backoff_s * attempt)` linéaire.
- `data/earnings.py` v1.1 : identique. ✓ cohérence inter-module.
- Si plus tard les retries earnings doivent être plus tolérants (ex: rate limit yfinance plus strict), bumper `base_delay_s` ou max_retries — pas remettre l'expo.

---

## 11. Estimation et ressources

**Estimation v1.0** : 5-8 échanges agent.
**Réel livraison** : 1 cycle propre — pre-code review → 3 conflits surfacés → arbitrages stratège → code → 21 tests verts du premier coup → ruff propre → commit `1ec7da3`.

**Modules consommés (lecture seule)** :
- `data/providers.py` : pattern retry linéaire (référence pour cohérence E-3)
- `data/calendars.py` : pattern `MacroCalendar` (référence structurelle)

**Modules créés** :
- `data/earnings.py` : `EarningsEntry`, `EarningsCalendar`, `EarningsFreshnessReport`, `fetch_earnings_calendar`, `check_earnings_freshness`, helpers privés
- `tests/data/test_earnings.py` : 21 tests

**Dépendances ajoutées dans `pyproject.toml`** :
- `pandas-market-calendars>=4.0` (E-2)

---

*Brief généré conjointement par Claude Strategist et Jean-Yves le 4 mai 2026. v1.0 lock après validation 9 questions Round 3 (ED-Q1..Q5 + CA-Q16..Q19) le même jour. v1.1 amendée le 4 mai 2026 après surfaçage 3 conflits brief ↔ code par l'agent en pre-code (E-1 cache, E-2 pandas-market-calendars, E-3 retry linéaire). Corrections éditoriales uniquement, aucune décision ED-Q ou CA-Q modifiée. Code livré commit `1ec7da3`, 21 tests verts.*
