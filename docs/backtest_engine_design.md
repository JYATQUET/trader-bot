# Backtest Engine — Design Document v1.0

**Auteurs** : Claude Strategist + Jean-Yves
**Date** : mai 2026
**Statut** : Locked — ready for implementation
**Phase** : 3
**Localisation cible** : `docs/backtest_engine_design.md`
**Modules impactés** :
- `backtest/runner.py` (nouveau)
- `backtest/clock.py` (nouveau)
- `backtest/data_feeder.py` (nouveau)
- `backtest/output.py` (nouveau)

**Documents liés** :
- `docs/q5_weekly_stairs_design.md` (exit lifecycle individuel)
- `docs/state_machine_design.md` (PendingOrder, corporate actions, TradeRecord)
- `docs/portfolio_engine_design.md` (sélection vendredi)

---

## 1. Contexte et périmètre

Le backtest engine est l'**orchestrateur temporel** qui consomme les Blocs 1-3 et les fait tourner sur 5 ans d'historique. Il transforme les modules de stratégie (Phase 2 + nouveautés Phase 3) en une simulation reproductible produisant les `TradeRecord` à partir desquels le rapport sera généré.

**En périmètre** :
- Boucle event-driven sur la timeline globale (jour par jour)
- Calls aux Blocs 1-3 dans le bon ordre, à la bonne fréquence
- Gestion warm-up, calendrier, données manquantes
- Sérialisation finale des résultats

**Hors périmètre** :
- Calculs de métriques (Bloc 5)
- Format de rapport (Bloc 5)
- Critères Go/No-Go (Bloc 6)
- Validation IDEA-007/002 (Bloc 7)

---

## 2. Architecture en couches

```
┌─────────────────────────────────────────────────────────┐
│                  backtest/runner.py                      │
│  Orchestrateur principal, boucle temporelle              │
└────────────┬─────────────────────────┬──────────────────┘
             │                         │
             ▼                         ▼
   ┌─────────────────┐       ┌──────────────────┐
   │ backtest/clock  │       │ backtest/        │
   │ - timeline      │       │ data_feeder      │
   │ - is_friday()   │       │ - bars_at(date)  │
   │ - is_business() │       │ - weekly_history │
   └─────────────────┘       │ - fx_rate(date)  │
                             └────────┬─────────┘
                                      │
                                      ▼
                             ┌──────────────────┐
                             │  data/ (Phase 1) │
                             │ cache, providers │
                             └──────────────────┘

      ┌──────────────────────────────────────────┐
      │           strategy/ modules              │
      │ filters, pivot, score, levels (Phase 2)  │
      │ swing_lows, regimes, state_machine,      │
      │ exit_engine, order_engine,               │
      │ corporate_actions, portfolio_engine,     │
      │ trade_log (Phase 3 nouveaux)             │
      └──────────────────────────────────────────┘
                          ▲
                          │
                          │ appelés par runner
                          │
              ┌───────────┴───────────┐
              │                       │
       runner.py orchestrateur consomme tout

      ┌──────────────────────────────────────────┐
      │           backtest/output.py             │
      │ Sérialisation TradeRecord + events       │
      └──────────────────────────────────────────┘
```

---

## 3. Boucle principale

### 3.1 Pseudo-code

```python
def run_backtest(config: BacktestConfig) -> BacktestResult:
    # === Setup ===
    universe = load_universe_snapshot(config.universe_source, as_of=config.start_date)
    data_feeder = DataFeeder(universe, config.start_date, config.end_date)
    clock = Clock(data_feeder.trading_dates)
    portfolio_engine = PortfolioEngine(config.portfolio)
    exit_engine = ExitEngine(config.strategy)
    order_engine = OrderEngine(config.strategy)
    corp_actions = CorporateActionsEngine(...)
    trade_logger = TradeLogger(level=config.log_level)

    open_trades: list[Trade] = []
    closed_records: list[TradeRecord] = []
    pending_orders: list[PendingOrder] = []

    # === Warm-up ===
    warm_up_end = config.start_date + relativedelta(years=1)
    effective_dates = [d for d in clock.trading_dates if d >= warm_up_end]

    # === Boucle principale ===
    for current_date in effective_dates:

        # 1. OPEN : exécution PendingOrders accumulés
        if pending_orders:
            for pending in pending_orders:
                bar_open = data_feeder.bar_at(pending.ticker, current_date)
                if bar_open is None:
                    closed_records.append(make_cancelled(pending, "MISSING_BAR"))
                    continue

                result = order_engine.execute_pending(pending, bar_open, current_date)
                if result.executed:
                    open_trades.append(create_trade(result))
                    trade_logger.emit_executed(...)
                else:
                    closed_records.append(make_cancelled(pending, result.reason))
            pending_orders = []

        # 2. DAILY CLOSE : update toutes positions ouvertes
        for trade in list(open_trades):
            bar = data_feeder.bar_at(trade.ticker, current_date)
            if bar is None:
                trade_logger.emit_warning(trade, "MISSING_BAR_HOLD", current_date)
                continue

            # 2a. Corporate actions
            ca_result = corp_actions.check(trade, current_date)
            if ca_result.split_ratio is not None:
                trade = apply_split(trade, ca_result.split_ratio)
            if ca_result.exit_required:
                close_record = close_trade(trade, ca_result.exit_price, ca_result.reason)
                closed_records.append(close_record)
                open_trades.remove(trade)
                continue

            # 2b. State machine daily
            new_state = exit_engine.update_position(trade.ctx, trade.state, bar)
            if new_state.phase == "CLOSED":
                closed_records.append(build_record(trade, new_state))
                open_trades.remove(trade)
            else:
                trade.state = new_state

        # 3. WEEKLY CLOSE (vendredi seulement) : trailing + portfolio engine
        if clock.is_friday(current_date):
            # 3a. Weekly update for trailing positions
            for trade in list(open_trades):
                weekly_history = data_feeder.weekly_history(trade.ticker, current_date)
                trade.state = exit_engine.update_position_weekly(
                    trade.ctx, trade.state, weekly_history
                )
                if trade.state.phase == "CLOSED":
                    closed_records.append(build_record(trade, trade.state))
                    open_trades.remove(trade)

            # 3b. Génération des signaux pour la semaine prochaine
            candidates = []
            for ticker in universe:
                weekly_data = data_feeder.weekly_history(ticker, current_date)
                if weekly_data is None or len(weekly_data) < MIN_HISTORY_WEEKS:
                    continue
                if filters.passes_all(weekly_data, config.strategy):
                    score_val = score.compute(weekly_data, config.strategy)
                    levels = compute_levels(weekly_data, config.strategy)
                    candidates.append(PendingOrder(
                        ticker=ticker,
                        signal_date=current_date,
                        pivot=levels.entry_price_target,
                        stop_initial_candidate=levels.stop_initial,
                        entry_max=levels.entry_max,
                        score=score_val,
                    ))

            # 3c. Portfolio engine sélectionne
            portfolio_state = build_portfolio_state(
                open_trades, data_feeder, current_date
            )
            fx_rate = data_feeder.fx_rate(current_date)
            if fx_rate is None:
                # Q4 FAIL-CLOSED
                for c in candidates:
                    closed_records.append(make_cancelled(c, "CANCELLED_NO_FX"))
                pending_orders = []
            else:
                selection = portfolio_engine.select_orders(
                    candidates, portfolio_state, fx_rate
                )
                pending_orders = selection.accepted
                closed_records.extend(selection.rejected_records)

    # === End of backtest cleanup ===
    last_date = effective_dates[-1]
    for trade in open_trades:
        bar = data_feeder.bar_at(trade.ticker, last_date)
        exit_price = bar.close if bar else trade.state.last_known_close
        closed_records.append(build_record(
            trade, exit_reason="END_OF_BACKTEST", exit_price=exit_price
        ))

    return BacktestResult(
        records=closed_records,
        events=trade_logger.dump(),
        config=config,
        run_id=generate_run_id(),
        started_at=...,
        completed_at=...,
    )
```

### 3.2 Ordre d'évaluation impératif par jour

```
1. OPEN  : exécuter PendingOrders en attente
2. DAILY CLOSE : daily evaluation des positions ouvertes
3. WEEKLY CLOSE (si vendredi) :
    3a. Weekly update positions ouvertes
    3b. Génération signaux pour le vendredi
    3c. Portfolio selection
    3d. Mise à jour pending_orders pour lundi
```

Cet ordre est **non-négociable**. Le coupler garantit qu'un signal vendredi peut s'exécuter lundi sur des slots libérés par exit lundi matin (DAILY CLOSE évalué avant WEEKLY).

Wait — relecture attentive : un trade qui exit lundi matin libère un slot, mais ce slot ne peut être utilisé qu'au prochain vendredi (locked DP7). Donc l'ordre est bon : pas de conflit.

---

## 4. Warm-up et début effectif

**Période backtest** : 2020-01-01 → 2025-12-31
**Warm-up** : 2020-01-01 → 2020-12-31 (1 an strict, locked B4.3)
**Période effective** (signaux possibles) : 2021-01-01 → 2025-12-31

Pendant le warm-up :
- Les données sont chargées et indexées par `data_feeder`
- Les indicateurs (SMA, BB, RSI, ATR) sont calculés
- Aucun signal n'est généré
- Aucune position n'est ouverte

Premier vendredi évaluable : premier vendredi après ou égal au 2021-01-01 (typiquement 2021-01-01 si vendredi, sinon le 2021-01-08).

**Justification du warm-up 1 an** : couvre largement les besoins de la SMA200 et permet 1 an d'historique pour `pivot.py` (recherche pivots horizontaux) et `swing_lows.py` (creux validés).

---

## 5. Gestion des données

### 5.1 `Clock` — calendrier inféré

```python
class Clock:
    def __init__(self, trading_dates: list[date]):
        self.trading_dates = sorted(trading_dates)
        self._fridays = {d for d in trading_dates if d.weekday() == 4}

    def is_friday(self, d: date) -> bool:
        return d in self._fridays  # vrai vendredi de bourse, pas vendredi férié

    def previous_business_day(self, d: date) -> date | None: ...
    def next_business_day(self, d: date) -> date | None: ...
```

**Vendredi de bourse** = vendredi présent dans `trading_dates`. Si Black Friday hypothétiquement non-bourse, le vendredi correspondant n'est pas un "vendredi de bourse" pour le moteur.

**Cas où vendredi est férié** : la weekly close evaluation se fait au **dernier jour de bourse de la semaine** (typiquement jeudi). C'est traité via `last_business_day_of_week()` au besoin. Phase 3 first-pass : on évalue uniquement les vrais vendredis ; les semaines tronquées ne génèrent pas de signaux. Acceptable, à raffiner si l'analyse révèle un biais.

### 5.2 `DataFeeder` — accès aux données

```python
class DataFeeder:
    def bar_at(self, ticker: str, d: date) -> Bar | None:
        """Returns OHLCV bar for ticker at date d, or None if missing."""

    def weekly_history(self, ticker: str, as_of: date) -> pd.DataFrame | None:
        """Returns weekly OHLCV up to and including the friday of as_of's week."""

    def fx_rate(self, d: date) -> float | None:
        """Returns USD per EUR on date d, or None if missing."""

    def trading_dates(self) -> list[date]:
        """Returns sorted list of all trading dates with at least 1 ticker data."""
```

### 5.3 Univers et snapshot

L'univers est **figé en début de run** (snapshot Wikipedia à `config.start_date`). Cela évite les modifications d'univers en cours de simulation, qui poseraient des problèmes de causalité.

**Survival bias accepté Phase 3** (handoff l. 53, IDEA-001). En clair : un ticker delisted entre 2020 et 2025 ne sera pas dans le snapshot 2020. Cela biaise les résultats vers le haut (tickers survivants statistiquement plus performants). À corriger Phase 4 avec Polygon qui fournit les compositions historiques.

### 5.4 Tickers IPO post-start

Un ticker présent dans le snapshot 2020 mais avec données yfinance ne commençant qu'en 2022 : il devient évaluable à partir du 2022 + 1 an warm-up local = 2023. Géré naturellement par `data_feeder.weekly_history()` qui retourne `None` si historique insuffisant.

### 5.5 Tickers delisted en cours

Position ouverte sur un ticker dont les données s'arrêtent au milieu du backtest :
- Le moteur log un warning `MISSING_BAR_HOLD` chaque jour où la bar manque
- Si > 5 jours consécutifs sans data → exit forcé `EXIT_DELISTING` au dernier close connu
- Cas DB3 documenté §7

---

## 6. Reproductibilité

### 6.1 Determinisme requis

Deux runs avec mêmes inputs (config + données + seed) doivent produire **exactement les mêmes** `TradeRecord`. Ceci impose :
- Pas d'ordering implicite des dicts (Python 3.7+ OK)
- Pas d'opérations parallèles non-déterministes
- Tous les tirages aléatoires (tie-break portfolio) seedés
- Calculs flottants stables (utiliser `pd.DataFrame` ops vectorisées propres)

### 6.2 Run ID et metadata

Chaque run produit un `run_id` (uuid4) et un `BacktestMetadata` :

```python
@dataclass(frozen=True)
class BacktestMetadata:
    run_id: str
    config_hash: str           # hash SHA256 de la config YAML complète
    universe_snapshot_date: date
    universe_size: int
    start_date: date
    end_date: date
    started_at: datetime
    completed_at: datetime
    duration_seconds: float
    n_trades_total: int
    n_trades_executed: int
    n_trades_cancelled: int
```

Ces metadata permettent de retrouver et comparer des runs ultérieurement.

---

## 7. Cas extrêmes documentés

| ID | Description | Résultat attendu |
|---|---|---|
| **DB1** | Premier vendredi de la période effective | Évaluation normale, pending_orders pour lundi suivant |
| **DB2** | Ticker IPO en cours de période (data débute en 2022) | Évaluable à partir de 2023 (1 an warm-up local) |
| **DB3** | Ticker delisted, position ouverte | Exit `EXIT_DELISTING` au dernier close connu après 5 jours sans data |
| **DB4** | Lundi férié US | Exécution PendingOrders au mardi |
| **DB5** | Vendredi férié US | Pas de weekly close cette semaine, pas de génération signaux |
| **DB6** | Holiday-only week (Thanksgiving) | Skip naturel par `clock.trading_dates` |
| **DB7** | Crash COVID mars 2020 | Pendant warm-up, pas d'impact direct |
| **DB8** | Univers Wikipedia mis à jour pendant backtest | Snapshot fixé en début de run, pas d'impact |
| **DB9** | yfinance fails sur 1 ticker pendant 1 jour | `bar_at` returns None, log warning, position non évaluée ce jour |
| **DB10** | Backtest se termine avec 4 positions ouvertes | 4 records `END_OF_BACKTEST` produits, exit_price = close last_date |
| **DB11** | Run avec config identique relancé | Mêmes records exactement (déterminisme) |

---

## 8. Architecture des modules

### 8.1 `backtest/runner.py`

Orchestrateur principal. Implémente la boucle §3.1.

**API** :
```python
def run_backtest(config: BacktestConfig) -> BacktestResult: ...
```

### 8.2 `backtest/clock.py`

Calendrier inféré des données.

**API** : voir §5.1.

### 8.3 `backtest/data_feeder.py`

Interface unifiée vers `data/` Phase 1. Gère le caching pendant le run.

**API** : voir §5.2.

### 8.4 `backtest/output.py`

Sérialisation des résultats.

**API** :
```python
def serialize_result(result: BacktestResult, output_dir: Path) -> None:
    """
    Produces:
    - {output_dir}/records.jsonl (un TradeRecord par ligne)
    - {output_dir}/events.jsonl (TradeEvent niveau MEDIUM)
    - {output_dir}/metadata.json (BacktestMetadata)
    - {output_dir}/config.yaml (copie de la config utilisée)
    """
```

### 8.5 Configuration YAML

Ajout dans `strategy_shl_us_v1.1.yaml` :

```yaml
backtest:
  start_date: 2020-01-01
  end_date: 2025-12-31
  warm_up_years: 1
  log_level: MEDIUM       # ou DEBUG
  output_dir: ./output
  performance_target_seconds: 1800   # 30 minutes
```

---

## 9. Tests

Coverage cible : ≥ 90 %.

Test files attendus :
- `tests/backtest/test_runner.py` — DB1-DB11 + scénarios end-to-end
- `tests/backtest/test_clock.py` — vendredis fériés, business days
- `tests/backtest/test_data_feeder.py` — données manquantes, IPO, delisting
- `tests/backtest/test_determinism.py` — 2 runs identiques produisent records identiques
- `tests/backtest/test_warm_up.py` — pas de signaux avant 2021-01-01

**Test integration prioritaire** : mini-backtest sur 3 tickers (AAPL, MSFT, GOOG) sur 6 mois, vérifier qu'au moins 1 trade complet est produit avec records cohérents.

---

## 10. Décisions verrouillées (récap)

| ID | Décision | Justification |
|---|---|---|
| B4.1 | Mode hybride event-driven + vectorisation interne | Cohérent avec horloges 3-fois Bloc 1 |
| B4.2 | Step = 1 jour de bourse | Cohérent avec daily/weekly clocks Q5 |
| B4.3 | Warm-up 1 an strict (signal effectif 2021-01-01) | Couvre SMA200 + pivot history |
| B4.4 | Tickers incomplets : skip avec log warning | Information préservée, pas de blocage |
| B4.5 | Calendrier inferred from yfinance data | Pas de dépendance externe |
| B4.6 | Cible perf < 30 min pour 5 ans × 600 tickers | Raisonnable, ré-instruire si dépassée |
| B4.7 | Outputs en mémoire + sérialisation finale | Simplicité, backtest court |

---

## 11. Glossaire

| Terme | Définition |
|---|---|
| **Step** | 1 jour de bourse, unité atomique de la boucle |
| **Warm-up** | Période initiale (1 an) où aucun signal n'est généré |
| **Trading date** | Date présente dans yfinance pour au moins 1 ticker univers |
| **Snapshot univers** | Liste tickers figée en début de run |
| **Run ID** | UUID identifiant unique d'une exécution backtest |
| **Determinism** | Propriété : 2 runs avec mêmes inputs produisent mêmes outputs |
| **EXIT_DELISTING** | Exit forcé pour ticker dont les données s'arrêtent |
| **MISSING_BAR_HOLD** | Warning sans action quand 1 jour de data manque pour 1 position |

---

## 12. Mot final

Le backtest engine est l'**orchestrateur** des Blocs 1-3, pas un module avec sa propre logique métier. Sa complexité réside dans le séquencement temporel et la gestion des cas dégradés (données manquantes, jours fériés, IPO, delisting). Sa simplicité tient à ce qu'il délègue toute décision stratégique aux modules qu'il appelle.

**Anchor pour Bloc 5** : le rapport consomme `BacktestResult` (records + events + metadata) et produit les analyses agrégées. Le format de rapport est l'objet du document suivant.

---

*Document généré conjointement par Claude Strategist et Jean-Yves le 3 mai 2026. Version 1.0, locked.*
