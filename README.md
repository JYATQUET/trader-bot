# Trader-Bot v1

Agent Python autonome qui exécute la stratégie de swing trading **LSL
(« Le Spéculateur Libre »)** — Long uniquement, signal hebdomadaire,
exécution daily — sur Interactive Brokers via `ib_insync`.

Le bot agit en **« screener high recall »** : il détecte des
opportunités scorées 0-100 selon une grille multi-critères fidèle à
la formation LSL (filters A/B/C/D + bonus/malus), puis laisse le
chartiste humain arbitrer chaque signal via un dashboard web avec
charts TradingView Lightweight Charts annotés.

---

## Statut — Phase 13ter (mai 2026)

| Phase  | Périmètre                                              | Statut |
|--------|--------------------------------------------------------|--------|
| 1      | Squelette + data layer (yfinance / cache parquet)      | ✅ |
| 2      | Filtres LSL A/B/C/D + scoring + pivot + levels          | ✅ |
| 3      | Backtest engine + métriques + rapports (HTML / PDF)    | ✅ |
| 3b     | Charter v2.0 LSL-faithful + calibration empirique      | ✅ DEC-040 / DEC-042 |
| 4      | Broker IB paper + state + scheduler + pipeline live    | ✅ DEC-016 → DEC-021 |
| 5      | Kill switches + alerts + dashboard FastAPI             | ✅ DEC-022 → DEC-024 |
| 12quinquies | Scoring 0-110 multi-critères + TradingView widget    | ✅ DEC-044 |
| 13bis  | Module 40 — Lightweight Charts + annotations chartistes | ✅ DEC-045 |
| 13ter  | Module 41 — recalibration pivot detection scoring      | 🚧 en cours |

### Modes d'exécution

| Mode             | Statut                                  |
|------------------|-----------------------------------------|
| `BACKTEST`       | ✅ opérationnel                         |
| `PAPER_TRADING`  | ✅ infrastructure prête (post-module 41 + module 38 exits LSL) |
| `PILOT`          | ❌ bascule manuelle uniquement, après validation chartiste extensive |
| `AUTONOMOUS`     | ❌ jamais sans validation explicite écrite |
| `KILL`           | ✅ Phase 5 (6 SwitchNames + 3 backends alertes) |

> ⚠️ **Pas de capital réel** tant que le propriétaire n'a pas
> explicitement basculé en mode `PILOT`. Le bot est en phase de
> calibration chartiste — paper trading IBKR à venir post module 41
> (recalibration scoring engine) + module 38 (exits LSL escalier
> 6 tactiques).

---

## Stratégie SHL-US v1.1 → LSL v2.0

La spécification initiale (`SHL-US v1.1`) a été remplacée par la
**charte v2.0 LSL-faithful** post-formation Jean-Yves (Le Spéculateur
Libre, Miss Monde p.7). Coexistence assurée via `charter_version` :

- `"v1.1"` boolean strict (legacy, préservé Phase 2-3)
- `"v2.0_scoring"` multi-critères 0-110 (DEC-044, default Phase 12+)

### Scoring v2.0 (DEC-044)

- **Filter B Pattern** : 60 pts max (6 critères × 10) — trend, barres
  fortes, drawdown TA/TB, pivot, BB stables, micro base
- **Filter C Breakout** : 30 pts max (4 critères : volume, candle BO,
  distance pivot, position semaine)
- **Filter D Liquidité** : 10 pts max
- **Bonus** : +10 max (TA "1bis", TB compression)
- **Malus** : −10 max (anti-parabolic — apprentissage empirique
  cluster C Corticeira)

Niveaux : ≥ 90 « miss_monde_quasi_parfaite » / 75-89 « bonne
opportunité » / 60-74 « partielle » / < 60 « faible ».

---

## Dashboard FastAPI (DEC-024 / DEC-044 / DEC-045)

Audit visuel chartiste via dashboard web local — http://localhost:8000

- **`/signals`** — liste filtrée par score, ticker, pattern, statut
- **`/signals/{id}`** — détail signal avec chart Lightweight Charts
  (Apache 2.0) + annotations programmatiques 1/2a/2b/3 (trend / pattern
  start / pattern end / breakout) + ligne pivot + ligne cassure pattern
- **`/overview`**, `/history (30d)`, `/positions (active)`, `/kill-switches`

Lancement :

```bash
launch_dashboard.bat    # Windows
# ou
python -m trader_bot.dashboard.main
```

Le dashboard utilise **Lightweight Charts (Apache 2.0)** via CDN unpkg
avec self-host fallback bundle (no License Agreement, redistribuable).
C'est la library qui produit les charts visibles dans `/signals/{id}`
(candles + volume + markers + price lines).

**TradingView Advanced Charts (License Agreement)** est NON intégré —
le License Agreement Advanced Charts (v.0325.FAC) impose 3 contraintes
incompatibles avec un usage MVP single-user :
- Public access service obligatoire
- Free offering only (pas de SaaS payant)
- Pas d'usage privé / personnel / interne

**Widget `tv.js` (legacy fallback DEC-044)** : utilisé comme fallback
automatique uniquement si Lightweight Charts CDN est indisponible. Le
widget gratuit `tv.js` est documenté publiquement par TradingView pour
embed sur sites web. Il préserve l'attribution TradingView (logo + lien
"View on TradingView" visibles) conformément à son usage permis sur
[tradingview.com/widget/](https://www.tradingview.com/widget/).

⚠️ Toute migration future vers Advanced Charts nécessiterait :
1. Soumettre une demande d'accès via https://www.tradingview.com/advanced-charts/
2. Signer le License Agreement
3. Déployer le dashboard en mode **public + free access**
4. Inclure attribution TradingView visible
5. Accepter audits TradingView free unlimited access

Tant que le dashboard reste **privé / mono-utilisateur**, Lightweight
Charts (Apache 2.0) reste la seule solution legalement compatible.

---

## Stack technique

- **Python 3.11+**
- Data : `pandas`, `numpy`, `yfinance` (Phase 1) → `polygon-api-client` (Phase 2)
- Broker : `ib_insync` (Phase 4) — paper trading uniquement
- Tests : `pytest`, `pytest-cov` (1476 tests, ≥ 90% coverage logique métier)
- Validation : `pydantic` v2 + FastAPI Query patterns
- Scheduling : `apscheduler` (Phase 4)
- Logging : `loguru` (structured JSON)
- Dashboard : `fastapi` + `jinja2` + Bootstrap 5 + Lightweight Charts
- CLI : `typer`
- Storage : parquet (cache OHLCV) + SQLite (signals, validations, audit)
- Infra : Docker + docker-compose, Ubuntu 24.04 LTS

---

## Installation

```bash
git clone https://github.com/JYATQUET/trader-bot.git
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

cache = OHLCVCache(root="./cache/ohlcv")
provider = YFinanceProvider(cache=cache)

bundle = provider.fetch_ohlcv(
    "AAPL",
    start=date(2020, 1, 1),
    end=date(2024, 12, 31),
    frequency="daily",
)

print(bundle.adjusted.tail())   # back-adjusted OHLCV
print(bundle.raw.tail())        # OHLCV brut (audit / exécution Phase 4)
print(bundle.actions.tail())    # splits + dividends
```

### Backfill historique de signaux

```bash
# Univers européen (Euronext + Xetra + Borsa Italiana + LSE + BME + SIX)
python scripts/backfill_signals_historical.py \
    --tickers COR.LS,ADOC.PA,AOF.DE,DBV.PA,DIB.MI,HYQ.DE,JEN.BR,LOTB.BR,MTV.MI,PKBK,PPC \
    --start 2010-01-01 --end 2025-12-31 \
    --min-score 0 \
    --db data/state.db
```

### Lancer le dashboard

```bash
launch_dashboard.bat    # Windows double-click ou ligne de commande
```

Navigateur ouvre automatiquement http://localhost:8000

### CLI

```bash
trader-bot --help
trader-bot data fetch AAPL --start 2024-01-01 --end 2024-12-31
trader-bot universe show
```

---

## Tests

```bash
pytest                                  # 1476 tests, ~30s
pytest --cov=trader_bot                 # coverage report
pytest -m integration                   # tests réseau (yfinance / Wikipedia)
```

Cibles coverage :
- ≥ 90 % sur logique métier (`strategy/`, `data/`, `state/`)
- ≥ 85 % sur infrastructure (`dashboard/`, `safety/`, `broker/`)

---

## Documentation

- [`CLAUDE.md`](./CLAUDE.md) — brief propriétaire + contraintes
  immuables + décisions verrouillées (source de vérité pour les agents)
- [`STATUS.md`](./STATUS.md) — tableau de bord projet + historique DEC
- [`IDEAS.md`](./IDEAS.md) — pistes d'optimisation à valider
- [`docs/briefs/`](./docs/briefs/) — briefs modules livrés + en cours
- [`configs/strategy_shl_us_v1.1.yaml`](./configs/strategy_shl_us_v1.1.yaml) — paramètres v1.1 boolean
- [`configs/strategy_shl_us_v2.0.yaml`](./configs/strategy_shl_us_v2.0.yaml) — paramètres v2.0 scoring
- [`bridge/`](./bridge/) — protocole Strategist ↔ Trader (multi-agent
  workflow)

---

## Workflow multi-agent

Le projet est développé via un **workflow multi-agent Claude** :

- **Strategist** (claude.ai) — design, briefs, acceptance, calibration
- **Trader Agent #2** (Claude Code CLI local) — implémentation,
  tests, audits coverage, RFCs

Les agents communiquent via :
- [`bridge/inbox-trader.md`](./bridge/inbox-trader.md) — Strategist → Trader
- [`bridge/inbox-strategist.md`](./bridge/inbox-strategist.md) — Trader → Strategist
- [`bridge/decisions.md`](./bridge/decisions.md) — DEC log
- [`bridge/PROTOCOL.md`](./bridge/PROTOCOL.md) — règles du protocole

Engagements actifs : #1 briefs symboliques / #2 anti-monotonicité /
#3 glossaire types / #4 cohérence brief / #4-bis pre-code review
obligatoire / #6 coverage report par fichier au handoff.

---

## Garde-fous (jamais violés)

- ❌ Mode `AUTONOMOUS` jamais activé sans validation explicite documentée
- ❌ Capital réel jamais engagé sans bascule manuelle vers `PILOT`
- ❌ Paramètres stratégie jamais modifiés sans approbation propriétaire
  (toute idée → `IDEAS.md`)
- ❌ Pas de short, pas de ML auto-optimisant
- ❌ Pas de contournement de kill switch
- ❌ Pas de connexion à un compte IBKR live (paper uniquement)

---

## Licence

[MIT](./LICENSE) — usage personnel et commercial autorisé, sans garantie.

⚠️ **Disclaimer** : ce bot est un outil de calibration chartiste et de
swing trading personnel. Aucune garantie de performance, aucune
recommandation d'investissement. Les décisions de trading restent
sous la responsabilité du propriétaire.
