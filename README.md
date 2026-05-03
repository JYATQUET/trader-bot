# Trader-Bot v1

Agent Python autonome qui exécute la stratégie de swing trading **SHL-US v1.1**
(Long uniquement, actions US, signal hebdo / exécution daily) sur Interactive Brokers.

## Statut

**Phase 1 — Squelette + data layer.**

| Mode             | Statut                                  |
| ---------------- | --------------------------------------- |
| `BACKTEST`       | en cours d'implémentation (Phase 1 → 3) |
| `PAPER_TRADING`  | à venir Phase 4                         |
| `PILOT`          | bascule manuelle uniquement, plus tard  |
| `AUTONOMOUS`     | jamais sans validation explicite écrite |
| `KILL`           | Phase 5                                 |

> ⚠️ **Pas de capital réel** tant que le propriétaire n'a pas explicitement basculé en mode `PILOT`.

## Stack

- Python 3.11+
- `pandas`, `numpy`, `yfinance`, `pyarrow`
- `pydantic` v2, `loguru`, `typer`, `pyyaml`
- Tests : `pytest` + `pytest-cov`
- Qualité : `ruff`, `black`, `mypy`

## Installation

```bash
git clone <repo>
cd trader-bot
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env
```

## Utilisation

### Récupérer des OHLCV (daily, ajustés)

```python
from datetime import date
from trader_bot.data.cache import OHLCVCache
from trader_bot.data.providers import YFinanceProvider

cache = OHLCVCache(root="./cache")
provider = YFinanceProvider(cache=cache)

bundle = provider.fetch_ohlcv(
    "AAPL",
    start=date(2020, 1, 1),
    end=date(2024, 12, 31),
    frequency="daily",
)

print(bundle.adjusted.tail())   # back-adjusted OHLCV (utilisé partout)
print(bundle.raw.tail())        # OHLCV brut (audit / exécution Phase 4)
print(bundle.actions.tail())    # splits + dividends
```

### Calculer SMA20 / Bollinger Bands hebdo

```python
from trader_bot.data.indicators import (
    sma, bollinger_bands, resample_to_weekly,
)

weekly = resample_to_weekly(bundle.adjusted)
sma20w = sma(weekly["close"], 20)
sma50w = sma(weekly["close"], 50)
bb = bollinger_bands(weekly["close"], window=20, num_std=2.0)
print(bb.width.tail())
```

### Rafraîchir l'univers (S&P 500 + Nasdaq 100)

```bash
python scripts/refresh_universe.py
```

Le fichier `configs/universe_sp500_nasdaq100.yaml` est versionné dans Git :
chaque rafraîchissement crée un commit traçable, ce qui documente le **biais de
survie** introduit en Phase 1 (à corriger avec Polygon en Phase 2+).

### Rafraîchir le calendrier macro (FOMC + NFP + élections)

```bash
# défauts: years=2026,2027  output=configs/macro_calendar.yaml
python scripts/refresh_macro_calendar.py
# ou explicitement
python scripts/refresh_macro_calendar.py --years 2026,2027,2028
```

- **FOMC** : scrape best-effort de
  [federalreserve.gov](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm)
  avec un fallback hardcodé par année à mettre à jour annuellement (voir
  `_FOMC_FALLBACK` dans `scripts/refresh_macro_calendar.py`).
- **NFP** : calcul déterministe du 1ᵉʳ vendredi du mois à 8:30 ET
  (DST-aware), shifté d'un jour ouvré si le 1ᵉʳ vendredi est un jour
  férié US fédéral.
- **Élections** : liste manuelle (événements rares).
- Le YAML inclut `snapshot.expires_at = fetched_at + 12 mois` ; le
  module `data.calendars` lève un flag `expires_at_imminent` quand cette
  date passe sous 60 jours.

Politique d'utilisation du calendrier (voir `CLAUDE.md`) :

| Mode               | `EXPIRING_SOON`      | `STALE` / `MISSING`        |
|--------------------|----------------------|----------------------------|
| `BACKTEST`         | WARN log             | WARN log                   |
| `PAPER_TRADING`    | WARN + HIGH (P5)     | WARN + HIGH (P5)           |
| `PILOT` / `AUTONOMOUS` | HIGH alert        | **KILL switch démarrage**  |

### CLI

```bash
trader-bot --help
trader-bot data fetch AAPL --start 2024-01-01 --end 2024-12-31
trader-bot universe show
```

## Tests

```bash
# Tests unitaires rapides (no network)
pytest

# Avec coverage
pytest --cov=trader_bot --cov-report=term-missing

# Tests d'intégration (réseau yfinance/Wikipedia requis)
pytest -m integration
```

Cibles Phase 1 :
- Tests unitaires < 30 s
- Coverage ≥ 90 % sur la logique métier (indicators, cache, adjustment)

## Documentation

- [`CLAUDE.md`](./CLAUDE.md) — brief, contraintes, décisions verrouillées
- [`IDEAS.md`](./IDEAS.md) — pistes d'optimisation à valider avec le propriétaire
- [`configs/strategy_shl_us_v1.1.yaml`](./configs/strategy_shl_us_v1.1.yaml) — paramètres stratégie (single source of truth, **pas de magic numbers dans le code**)
- [`configs/universe_sp500_nasdaq100.yaml`](./configs/universe_sp500_nasdaq100.yaml) — univers tradable
- [`docs/architecture.md`](./docs/architecture.md) — vue d'ensemble par phase

## Garde-fous

- ❌ Mode `AUTONOMOUS` jamais activé sans validation explicite documentée
- ❌ Capital réel jamais engagé sans bascule manuelle vers `PILOT`
- ❌ Paramètres de stratégie jamais modifiés sans approbation (toute idée → `IDEAS.md`)
- ❌ Pas de short, pas de ML auto-optimisant, pas de contournement de kill switch
