# Phase 3b — Module 10 (`backtest/clock.py` + `backtest/data_feeder.py`) — Mini-handoff post-livraison

**Date livraison** : 4 mai 2026
**HEAD** : `07c1640`
**Branche** : `claude/stoic-hawking-2b36ed`
**Statut** : ✅ Livré et validé (acceptance stratège)
**Path cible repo** : `dev/trader-bot/docs/handoffs/phase_3b_module_10_handoff.md`
**Auteurs** : Claude Strategist + Jean-Yves + agent Trader-Bot (Claude Code)

---

## 1. Synthèse exécutive

Module 10 = orchestration temporelle Phase 3b livrée en 1 commit (`07c1640`). Deux composants :

- **`backtest/clock.py`** : horloge calendaire des jours de bourse (`Clock` classe concrète + extension Protocol `strategy/types.py`)
- **`backtest/data_feeder.py`** : couche d'accès OHLCV eager-loading (cache parquet + pré-resampling weekly + FX EURUSD)

**Compte tests** : 528 / 528 verts (476 baseline + 24 clock + 28 data_feeder).

**Module 7 non-régression** : 39 / 39 verts (validation B-2 `_StubClock` étendu).

**Coverage** : ≥ 90 % par inspection manuelle (IDEA-009 toujours active — pytest-cov non opérationnel Py3.12/Win).

**Conflits surfacés** : 5 (3 critiques + 2 bonus) en pre-code review #4-bis. Tous arbitrés Option A/a/α (pattern Phase 3b 5/5 cycles consécutifs).

**Régression** : 0.

---

## 2. Décisions verrouillées (récap consolidé)

### Architecture (Round 1)

- **M10-Q1** : Clock + DataFeeder en classes stateful (data plane ≠ stratégie pure)
- **M10-Q2** : Lecture cache parquet OK, pas d'écriture, pas de fetch live (sauf FX init)
- **M10-Q3** : Logging zéro Clock, MEDIUM DataFeeder
- **M10-Q5** : Universe injecté à l'init (pas chargé par DataFeeder)
- **M10-Q6** : Pre-open ≠ méthode Clock (= step 1 OPEN du runner pseudo-code §3.1)
- **M10-Q7** : 2 fichiers tests (`test_clock.py`, `test_data_feeder.py`)
- **M10-Q8** : Test integration mini-backtest reporté module 11

### Clock (Round 1 + Round 2)

- **CLK-Q1** : trading_dates inférés union des bundles OHLCV (B4.5)
- **CLK-Q2 / R2-1** : extension Protocol existant additive (`is_friday`, `is_trading_day`)
- **CLK-Q3 / R2-14** : 4 méthodes finales (`is_friday`, `is_trading_day`, `previous_trading_day`, `next_trading_day`)
- **CLK-Q4 / R2-1** : bornes lèvent `KeyError`. Cohérent Protocol `-> date` non-Optional
- **CLK-Q5** : tuple immutable, frozensets précomputés (O(1) lookup, O(log N) navigation)

### DataFeeder (Round 1 + Round 2)

- **FEED-Q1 / R2-6** : construction eager + pré-resampling weekly + pré-fill FX à l'init
- **FEED-Q2 / R2-2** : consomme `OHLCVCache.get(ticker, "daily") -> tuple | None`
- **FEED-Q3 / R2-4** : retourne `DailyBar` existant (6 champs sans ticker post C-2)
- **FEED-Q4 / R2-5** : `weekly_history` via `data.indicators.resample_to_weekly` (post C-3)
- **M10-Q4 / R2-8/9/10** : FX yfinance "EURUSD=X" USD/EUR, fetch fallback init Option α, forward-fill `reindex(ffill)`

### Décisions structurantes Round 2

- **DEC-A** : `actions_window(ticker, start, end) -> pd.DataFrame` — 5ème méthode publique DataFeeder pour module 7
- **DEC-B** : cache miss partiel toléré, log warning, `RuntimeError` fatal si zero ticker chargé

### Conflits arbitrés en pre-code review #4-bis (Round 4)

| Conflit | Sévérité | Décision finale | Justification |
|---|---|---|---|
| **C-1** `OHLCVCache.get` retourne `None` (pas `KeyError`) | CRITIQUE | Option A : pattern `if cached is None: skip` | Fidélité code livré `data/cache.py:67-93` |
| **C-2** `DailyBar` 6 champs sans `ticker` | CRITIQUE | Option A : helper `_row_to_daily_bar` garde `ticker` en arg mais ne le propage pas au constructeur | Fidélité code livré `types.py:316-330`. Pattern cohérent modules 4-7 (ticker tracé séparément par caller) |
| **C-3** `resample_to_weekly` dans `data/indicators.py` (pas `utils/timeframes.py`) | CRITIQUE | Option A : `from trader_bot.data.indicators import resample_to_weekly` | Fidélité code livré `data/indicators.py:100` |
| **B-1** Clock Protocol pas `@runtime_checkable` | NORMAL | Option a : décorateur ajouté | Permet `isinstance` test 21. Additif non-breaking (corporate_actions.py duck-typing) |
| **B-2** `_StubClock` minimaliste | MINEURE | Option α : extension 2 méthodes | Cohérence Protocol étendu. ~10 lignes additionnelles. Module 7 non-régression validée |

---

## 3. Connaissances tacites accumulées (mémoire institutionnelle)

### 3.1 Pattern de pre-code review consolidé (5/5 cycles)

Modules 6, 7, 8, 9, 10 → 5 cycles consécutifs avec procédure `workflow_phase_3b.md` appliquée. Cumul ~21 conflits surfacés AVANT code, 0 régression silencieuse. **Politique systématique Option A** (fidélité au code livré) éprouvée :

- Brief v1.0 = source design idéale
- Pre-code review #4-bis = surface des écarts brief ↔ code livré
- Brief v1.1 = source design alignée code livré (édition éditoriale uniquement)
- Code = implémentation v1.1 strict

Aucune décision sémantique CLK-/FEED-/DEC- n'a jamais été modifiée par les arbitrages de pre-code. Toutes les corrections ont été éditoriales.

### 3.2 Cas particuliers data_feeder.py

**Structure du tuple `OHLCVCache.get`** : `(ohlcv_df, actions_df, metadata: dict)` — confirmé en pre-code. Convention destructuring `ohlcv, actions, _metadata = cached`.

**Forward-fill FX** : `pd.Series.reindex(daily_index, method="ffill")` à l'init. Permet O(1) accès `fx_rate(d)` runtime via `self._fx_series.loc[pd.Timestamp(d)]`. NaN guard préserve la sémantique FAIL-CLOSED Q4 Phase 2 (date avant first known FX → `None`).

**Pré-resampling weekly** : ~12 MB additionnel pour 600 tickers. Trade-off RAM accepté pour gain perf (~150k re-resample évités sur 5 ans backtest). Cohérent cible B4.6 < 30 min.

**Skip ticker silencieux** : 2 sources possibles — cache miss (`cached is None`) OU bars vides post-slice fenêtre `[start_date, end_date]` (typiquement IPO post-end ou delist pre-start). Les deux logguées warning séparément avec décompte explicite (cohérent DEC-B traçabilité).

**Defensive copies** : `weekly_history` et `actions_window` retournent `.copy()` du slice DataFrame. Empêche mutation côté caller d'affecter `_weekly_bundles[ticker]` / `_actions[ticker]` internal state.

### 3.3 Cas particuliers clock.py

**`__slots__` + `object.__setattr__`** : pattern utilisé pour immutabilité runtime sans dépendance à `dataclass(frozen=True)`. Adapté au cas "classe avec méthodes" (vs dataclass pure).

**`bisect_left` vs `bisect_right`** :
- `bisect_left(trading_dates, day)` pour `previous_trading_day` : retourne l'index gauche, `idx-1` = strict avant
- `bisect_right(trading_dates, day)` pour `next_trading_day` : retourne l'index droit, `idx` = strict après

Sémantique strict-avant / strict-après garantie même si `day` est lui-même dans `trading_dates`.

**Protocol `Clock` `@runtime_checkable`** : décoration additive sur Protocol existant. Aucun call site existant cassé (corporate_actions.py utilise duck-typing). Permet `isinstance(clock, ClockProtocol)` runtime.

### 3.4 Bonus tests clock (24 au lieu de 22)

L'agent a ajouté 2 tests bonus non-prévus :
- `test_bonus_clock_two_weeks_spans_intervening_weekend` : couvre previous/next à travers weekend long (cas non explicitement testé DC13/DC17)
- `test_bonus_iterable_input_accepted` : valide signature `Iterable[date]` accepte set/generator (pas juste list/tuple)

Décisions autonomes acceptées en revue. Marge confortable vs cible 12-18.

---

## 4. État du repo post-livraison

### Fichiers créés

- `src/trader_bot/backtest/__init__.py` (créé, exports `Clock`, `DataFeeder`)
- `src/trader_bot/backtest/clock.py` (~80 lignes prod + docstrings)
- `src/trader_bot/backtest/data_feeder.py` (~280 lignes prod + docstrings)
- `tests/backtest/__init__.py` (créé)
- `tests/backtest/conftest.py` (fixtures helpers : `fake_cache`, `make_daily_ohlcv`, `make_actions_df`, `make_fx_series`)
- `tests/backtest/test_clock.py` (24 tests)
- `tests/backtest/test_data_feeder.py` (28 tests)

### Fichiers modifiés

- `src/trader_bot/strategy/types.py` : ajout `Clock` Protocol étendu (`is_friday`, `is_trading_day`) + décorateur `@runtime_checkable`
- `tests/strategy/test_corporate_actions.py` : extension `_StubClock` avec `is_friday`, `is_trading_day` (~10 lignes)

### Fichiers inchangés (validation non-régression)

- `src/trader_bot/strategy/corporate_actions.py` (duck-typing préservé, aucune modification nécessaire)
- Tous les autres modules Phase 3b (1-9)

---

## 5. Tests cumul Phase 3b

| Module | Tests | Statut |
|---|---|---|
| Modules 1-5 (filters, levels, score, pivot, types, config) | ? (Phase 3b init) | ✅ |
| Module 6 (order_engine) | ? | ✅ |
| Module 7 (corporate_actions) | 39 | ✅ |
| Module 8 (trade_log) | ? | ✅ |
| Module 9 (?) | ? | ✅ |
| Phase 1 (data layer + utils) | ? | ✅ |
| **Module 10 (clock)** | **24** | **✅** |
| **Module 10 (data_feeder)** | **28** | **✅** |
| **TOTAL CUMUL** | **528** | **✅** |

Décompte exact des modules 1-9 non-disponible dans ce handoff (référer aux handoffs précédents). Total 528 = baseline 476 + 52 module 10. **Zéro régression** sur modules 1-9 + Phase 1.

---

## 6. IDEAs gérées module 10

### Fermées

- **IDEA-016** : pré-resampling weekly à l'init DataFeeder → adopté Round 2 R2-6, livré `07c1640`. **CLOSED**.

### Ouvertes / nouvelles

- **IDEA-018** (NEW) : `add_trading_days(d, n)` méthode utilitaire Clock. À évaluer module 11 si besoin runner.
- **IDEA-019** (NEW) : `last_trading_day_of_week(d)` pour gérer vendredi férié (weekly close évaluée jeudi). Phase 4 ou si analyse backtest révèle biais.

### Reportées

- **IDEA-015** : `pandas_market_calendars` NYSE comme source authoritative trading_dates. Phase 4 IBKR live.
- **IDEA-017** : fenêtre rolling weekly_history (e.g. 200 weeks max) pour réduire RAM. Post-premier backtest tournant.

### Restées ouvertes (rappel) modules précédents

- **IDEA-008** : worktree + editable install
- **IDEA-009** : coverage tooling Py3.12/Win — **deviendra contraignante module 11** (référence ci-dessous §7)
- **IDEA-010** : Merger/Acquisition, P3
- **IDEA-011** : Spinoff, P3
- **IDEA-013** : BMO/AMC earnings, V2
- **IDEA-014** : Earnings P3/P4 paranoid exit, P3 post-backtest

---

## 7. Open questions / dépendances bloquantes module 11

### IDEA-009 contraignante module 11

Le module 11 (runner) sera le premier à intégrer **tous** les modules Phase 3b en boucle complète. La validation de la couverture par inspection manuelle deviendra fragile à cette échelle. **Action recommandée AVANT démarrage module 11** : résolution IDEA-009.

Options :
- (a) WSL2 dev environment pour `pytest-cov`
- (b) Docker container Linux pour CI tests
- (c) Migration vers une autre tooling coverage (slipcover ?) compatible Win/Py3.12

### Décisions module 11 préfigurées par module 10

- `MIN_HISTORY_WEEKS` (R2-7) : à locker dans `BacktestConfig` Pydantic, default 52, range [4, 200]
- `BacktestConfig` Pydantic : champs nécessaires `start_date`, `end_date`, `universe_source`, `log_level`, `strategy: StrategyConfig`, `portfolio: PortfolioConfig`
- Pseudo-code §3.1 design `backtest_engine_design.md` reste référence

### Surfaces grep #4-bis attendues module 11

Compte tenu que module 11 orchestre 1-10, le pre-code review devra grep :
- Tous les call sites des 9 modules amont (ordre d'invocation, signatures publiques)
- `Trade` type (pseudo-code mentionne `open_trades: list[Trade]` mais existence à confirmer)
- `TradeRecord` (mentionné `state_machine_design.md` §5.1)
- `BacktestResult` (mentionné `backtest_engine_design.md` §3.1)

Estimation : grand nombre de surfaces, ratio conflits potentiellement plus élevé que modules 6-10. Pre-code review #4-bis encore plus critique sur module 11.

---

## 8. Engagements stratège — bilan cumul 5/5 cycles consécutifs

| ID | Engagement | Bilan modules 6, 7, 8, 9, 10 |
|---|---|---|
| **#1** | Briefs symboliques (descriptions qualitatives, agent construit numerics) | 5/5 validé |
| **#2** | Anti-monotonicité conditions composées | Validé module 9 (régimes weekly stairs) |
| **#3** | Types exhaustifs glossaire brief | 5/5 validé |
| **#4** | Cohérence interne brief | 5/5 validé |
| **#4-bis** | Cohérence brief ↔ code livré (pre-code review agent) | 5/5 validé. ~21 conflits surfacés AVANT code cumul, 0 régression silencieuse |

Procédure `workflow_phase_3b.md` éprouvée et stable. À maintenir module 11.

---

## 9. Calendrier projet post module 10

### Cible révisée mai 2026 (cf identité projet)

- ✅ **Module 10 livré** : 4 mai 2026
- 🟡 **Module 11 (runner)** : démarrage post résolution IDEA-009. Brief Round 1 estimé 5-7 échanges. Module complexe (orchestration de 1-10 + warm-up + end-of-backtest cleanup).
- ⏸️ **Modules 12-14** : `trade_log` (output sérialisation) + reporting + safety. Estimation cumul 1-2 semaines après module 11.
- ⏸️ **Phase 4 (IBKR paper + pipeline live)** : juin-juillet 2026
- ⏸️ **Phase 5 (safety + dashboard + paper trading)** : août-septembre 2026
- ⏸️ **Réel possible** : octobre-novembre 2026 (avec capital réduit puis montée progressive, post validation fiscaliste belge)

### Action utilisateur immédiate

- Upload de ce handoff dans project knowledge
- Upload des briefs v1.0 + v1.1 + Round 1 + Round 2 module 10 (5 docs) dans project knowledge si pas déjà fait
- Décision IDEA-009 : démarrage des investigations résolution coverage tooling (ne bloque pas immédiatement, mais à finaliser sous 1-2 semaines avant module 11)

---

## 10. État du projet post module 10

| Élément | Statut |
|---|---|
| Modules livrés | ✅ 9/14 (modules 1-9 + 10) |
| Tests verts cumul Phase 3b | ✅ 528 |
| Pre-code review #4-bis cycles consécutifs | ✅ 5/5 |
| Procédure `workflow_phase_3b.md` | ✅ Stable, éprouvée |
| HEAD acceptance | ✅ `07c1640` |
| Mini-handoff module 10 (ce doc) | ✅ Livré |
| IDEA-009 coverage tooling | 🟡 À résoudre AVANT module 11 |
| Brief module 11 (runner) | ⏸️ À démarrer post IDEA-009 résolue |
| Modules 11-14 restants | ⏸️ Attente module 11 |
| Phase 4 (IBKR paper) | ⏸️ Cible juin-juillet 2026 |
| Phase 5 (safety + dashboard) | ⏸️ Cible août-septembre 2026 |
| Réel possible | ⏸️ Cible octobre-novembre 2026 |
| Fiscaliste belge follow-up | 🟡 À programmer juin-juillet 2026 |

---

*Mini-handoff généré conjointement par Claude Strategist, Jean-Yves et l'agent Trader-Bot le 4 mai 2026. Module 10 livré et validé `07c1640`. 5/5 cycles consécutifs de pre-code review #4-bis effectués avec succès. Procédure stable. Module 11 (runner) attendu post résolution IDEA-009.*
