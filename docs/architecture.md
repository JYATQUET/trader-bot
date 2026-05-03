# Architecture — Trader-Bot v1

## Vue d'ensemble

```
                     ┌────────────────────────────────────┐
                     │  configs/strategy_shl_us_v1.1.yaml │  ← single source of truth
                     │  configs/universe_*.yaml           │
                     │  configs/macro_calendar.yaml       │
                     └─────────────────┬──────────────────┘
                                       │
   ┌───────────────────────────────────┼────────────────────────────────────┐
   │                                   │                                    │
┌──┴──────────┐  ┌────────────────┐  ┌─┴───────────────┐  ┌────────────────┐ │
│ data layer  │→ │ strategy layer │→ │ backtest engine │  │ broker layer   │ │
│ (Phase 1)   │  │ (Phase 2)      │  │ (Phase 3)       │  │ (Phase 4)      │ │
│             │  │                │  │                 │  │                │ │
│ - providers │  │ - filters A-D  │  │ - replay daily  │  │ - ib_insync    │ │
│ - cache     │  │ - levels       │  │ - state machine │  │ - paper only   │ │
│ - indicators│  │ - score        │  │ - portfolio mgmt│  │                │ │
│ - universe  │  │ - pivot        │  │ - metrics       │  │                │ │
└─────────────┘  └────────────────┘  └─────────────────┘  └───────┬────────┘ │
                                                                  │          │
                                                          ┌───────┴────────┐ │
                                                          │ agent layer    │◄┘
                                                          │ (Phase 4)      │
                                                          │ - pipeline     │
                                                          │ - state mach.  │
                                                          │ - scheduler    │
                                                          └───────┬────────┘
                                                                  │
                                                          ┌───────┴────────┐
                                                          │ safety + audit │
                                                          │ (Phase 5)      │
                                                          │ - kill switches│
                                                          │ - alerts       │
                                                          │ - dashboard    │
                                                          │ - recon        │
                                                          └────────────────┘
```

## Phase 1 — modules livrés

```
src/trader_bot/
├── data/
│   ├── providers.py     # YFinanceProvider (daily/weekly OHLCV + actions)
│   ├── cache.py         # OHLCVCache (parquet, par ticker × frequency)
│   ├── indicators.py    # SMA, BB, weekly resample, raw→adjusted
│   └── universe.py      # YAML loader/saver, Wikipedia scrapers
└── utils/
    ├── logging.py       # loguru config
    └── timeframes.py    # Frequency literal, week boundary helpers
```

## Modèle de données OHLCV

Un `OHLCVBundle` contient :

| champ      | description                                                    |
|------------|----------------------------------------------------------------|
| `raw`      | DataFrame (`open`, `high`, `low`, `close`, `volume`) brut.    |
| `adjusted` | DataFrame back-adjusté (splits + dividendes) — utilisé partout dans la stratégie. |
| `actions`  | DataFrame (`splits`, `dividends`) indexé par date.            |
| `metadata` | dict (`ticker`, `frequency`, `start`, `end`, `fetched_at`).   |

Le cache stocke `raw` + `actions`. `adjusted` est recalculé à la lecture
via `to_adjusted_ohlcv()` — déterministe à partir des actions.

## Cache layout (parquet)

```
cache/
└── ohlcv/
    └── {frequency}/         # daily | weekly
        ├── {TICKER}.parquet
        ├── {TICKER}.actions.parquet
        └── {TICKER}.meta.json
```

## Conventions

- **Index** : `pd.DatetimeIndex` UTC-naive (date de séance).
- **Colonnes OHLCV** : minuscules (`open`, `high`, `low`, `close`, `volume`).
- **Frequency** : `"daily"` ou `"weekly"` (Literal, pas d'enum).
- **Weekly resample** : fin de semaine = vendredi (`W-FRI`).
- **Adjusted prices** sont la base de tous les calculs stratégie ;
  `raw` est conservé pour audit et exécution Phase 4.
