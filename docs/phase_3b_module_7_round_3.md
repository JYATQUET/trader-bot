# Phase 3b — Module 7 (`corporate_actions.py`) — Round 3 lock + livraison

**Date** : 4 mai 2026
**Statut** : Round 3 fermé. Module 7 + work-item earnings livrés et validés. 374 tests verts. Suite Phase 3b prête pour module 8 (`trade_log.py`).
**Prérequis pour module 8** : ce document + `phase_3b_module_7_round_1.md` + `phase_3b_module_7_round_2.md` + `phase_3b_handoff_intermediate_modules_1_5.md` + briefs v1.1 (`brief_earnings_v1_1.md`, `brief_corporate_actions_v1_1.md`)
**Engagement #4-bis** : appliqué à toutes les phases — grep data layer (Round 2), grep types stratégie (Round 1), pre-code review agent (Round implémentation, 5 conflits surfacés et arbitrés AVANT code).
**HEAD agent** : `aeb5213` (corporate_actions livré). Branche `claude/`.

---

## Périmètre Round 3

Round 3 a couvert :
1. **Locking de 9 questions ouvertes** identifiées en début de session (ED-Q1..Q5 pour data/earnings + CA-Q16..Q19 pour corporate_actions)
2. **Rédaction de DEUX briefs v1.0** (DEC-A oblige : module amont `data/earnings.py` + module 7 `strategy/corporate_actions.py`)
3. **Cycle d'implémentation agent** avec procédure `workflow_phase_3b.md` :
   - Pre-code review systématique (5 conflits brief↔code surfacés)
   - Arbitrages stratège AVANT toute écriture de code
   - Implémentation conforme aux arbitrages
   - 374 tests verts du premier coup, zéro régression
4. **Amendement éditorial briefs v1.0 → v1.1** post-livraison, archivant les corrections issues des conflits arbitrés

---

## Décisions lockées Round 3 — récap exhaustif

### data/earnings.py — ED-Q1 à ED-Q5

| ID | Décision | v1.0 | v1.1 (post-livraison) |
|---|---|---|---|
| **ED-Q1** | Source : `yfinance.Ticker(ticker).earnings_dates` index uniquement, EPS data ignoré V1 | Locké | Inchangé |
| **ED-Q2** | Horizon fetch : `[today − 30j, today + 365j]` | Locké | Inchangé |
| **ED-Q3** | Cache : double-niveau (disque + snapshot mémoire) | `data/cache.py` Cache générique TTL | **E-1 amendé v1.1** : file I/O direct sous `cache/earnings/{TICKER}.json`, TTL 24h via `Path.stat().st_mtime` |
| **ED-Q4** | Calendrier US holidays via `pandas_market_calendars` (NYSE) | Locké | **E-2 amendé** : dep `pandas-market-calendars>=4.0` ajoutée à `pyproject.toml` |
| **ED-Q5** | Network failure : 3 retries avec backoff | Expo `1s/3s/9s`, `multiplier=3` | **E-3 amendé v1.1** : linéaire `1.5s/3s/4.5s`, `base_delay_s=1.5` (cohérent `data/providers.py`) |

### strategy/corporate_actions.py — CA-Q16 à CA-Q19

| ID | Décision | v1.0 | v1.1 (post-livraison) |
|---|---|---|---|
| **CA-Q16** | Format `actions_window: pd.DataFrame` indexé `date`, colonnes `"Stock Splits"` et `"Dividends"` | Locké | Inchangé |
| **CA-Q17** | Module 7 consomme un `Clock` Protocol minimal (`previous_trading_day`, `next_trading_day`) | Locké | Inchangé. Implémentation concrète fournie par module 11 (runner). |
| **CA-Q18** | Convention payload events : clé `ohlcv_date` (cohérent module 6) | Locké | Inchangé. Renforcé v1.1 : `day` du forced exit vit **uniquement** dans payload, pas dans `ExitAction` (C-1 amendé). |
| **CA-Q19** | Edge case `state.qty == 0` au moment d'un split : event SPLIT_APPLIED émis quand même, qty_old=qty_new=0 | Locké | Inchangé. Test bonus structurel ajouté par agent. |

---

## Journal des conflits brief ↔ code surfacés en pre-code

L'engagement #4-bis a permis à l'agent de détecter **5 divergences** entre briefs v1.0 et code livré post-`157185a`, AVANT toute écriture. Procédure `workflow_phase_3b.md` exécutée à la lettre.

### C-1 — ExitAction signature (CRITIQUE)

| Champ | Brief v1.0 | Code livré (`types.py:405-421`) |
|---|---|---|
| Field | `reason`, `price`, `qty`, `date` | `qty`, `execution_price`, `reason` |
| `date` field | Présent | **Absent** |
| Naming `price` | `price` | `execution_price` |

**Famille** : identique au précédent module 6 (`r1/r2 → target_r1/target_r2`, `date= → payload["ohlcv_date"]`).
**Arbitrage** : Option A (fidélité au code, politique systématique Phase 3b).
**Application** : `ExitAction(qty=qty_exited, execution_price=exit_price, reason="FORCED_EARNINGS")`. La `day` du forced exit reste accessible via `event.payload["ohlcv_date"]` (CA-Q18 déjà prévu).
**Impact** : éditorial uniquement, aucune décision CA-Q modifiée. Brief v1.1 §3.6 + §4.3 + §4.4 amendés.

### E-1 — Cache API (CRITIQUE)

| Champ | Brief v1.0 | Code livré (`data/cache.py`) |
|---|---|---|
| Classe | `Cache` générique key-value avec TTL paramétré | `OHLCVCache` spécialisée parquet, namespace `ohlcv/{frequency}/` |
| API | `cache.get(key, max_age_seconds)`, `cache.set(key, value)` | `get(ticker, frequency) → tuple[DataFrame, ...]`, `put(ticker, frequency, ohlcv, actions, metadata)` |
| TTL | Paramétré | Non géré (parquet hard-wired) |

**Arbitrage** : Option α (bypass `cache.py`, file I/O direct dans `earnings.py`).
**Application** : Helpers privés `_load_cache(ticker, cache_dir)` / `_save_cache(...)`. Format JSON sous `cache/earnings/{TICKER}.json`. TTL 24h via `Path.stat().st_mtime`. Signature publique perd `cache: Cache | None`, gagne `cache_dir: Path | None = None` (default `Path("cache/earnings/")`).
**Impact** : éditorial. Conforme à l'esprit DEC-A « module séparé ». Brief earnings v1.1 §3.4 + §3.5 + §4.1 + §4.4 amendés.

### E-2 — pandas_market_calendars absent de pyproject (NORMAL)

**Détection** : `pyproject.toml:13-27` — 13 deps, aucune trace de `pandas-market-calendars`.
**Arbitrage** : Option I (ajouter la dep).
**Application** : `pandas-market-calendars>=4.0` ajoutée à `pyproject.toml`. Lib mature, dep minimale, évite hardcoding holidays = dette technique.
**Impact** : éditorial + ajout dep externe. Brief earnings v1.1 §11 amendé.

### E-3 — Retry pattern brief expo vs code linéaire (MINEUR)

| Aspect | Brief v1.0 | Code livré (`providers.py:271-272`) |
|---|---|---|
| Pattern | Expo `base_delay_s * multiplier^attempt`, `multiplier=3` | Linéaire `backoff_s * attempt`, `_DEFAULT_BACKOFF_S = 1.5` |
| Délais | 1s / 3s / 9s | 1.5s / 3s / 4.5s |

**Détection** : la mention « pattern cohérent `data/providers.py` » du brief v1.0 était imprécise. Le pattern réel est linéaire.
**Arbitrage stratège** : **Option L** (linéaire, cohérence inter-module) — divergence par rapport à la reco initiale agent (Option E « suivre brief littéralement »).
**Justification du choix L** : la phrase brief était une rédaction imprécise post-Round 3, pas un design intentionnel. Adopter linéaire = cohérence projet > intent design théorique. Différence négligeable (8.5s vs 13s total).
**Application** : `_retry_with_backoff(fn, max_retries=3, base_delay_s=1.5)`, paramètre `multiplier` retiré. Délais `1.5s / 3s / 4.5s`.
**Impact** : éditorial. Brief earnings v1.1 §3.5 + §4.3 amendés.

### Sanity checks passants (5/5)

| Vérif | Statut |
|---|---|
| `StateMachineEventType` doublons (avant ajout +4 SCREAMING_SNAKE) | ✓ pas de collision |
| `ExitActionReason` doublons (avant ajout +2) | ✓ pas de collision |
| `Phase.CLOSED` accepté par `replace(state, phase=CLOSED, qty=0)` | ✓ TradeState frozen+slots sans `__post_init__` |
| `EarningsCalendar.next_earnings_after` / `check_earnings_freshness` signatures | ✓ cohérentes brief earnings v1.0 §3.2/§3.4 |
| Convention payload `ohlcv_date` | ✓ alignée modules 4-5-6, CA-Q18 confirmé |

---

## Décisions autonomes agent (toutes documentées + justifiées)

1. **Conflits brief↔code surfacés AVANT code** (5 détectés). Procédure `workflow_phase_3b.md` exécutée intégralement.

2. **Test 33 INV-1 100 jours déplacé en P3** plutôt qu'en P0. Justification : en P0, le calendrier earnings au `fetched_at=2026-05-04` deviendrait STALE après 7 jours et déclencherait un FAIL-CLOSED, masquant le test d'identité ctx. P3 (OPEN_FREE) bypasse le step earnings (CA-Q9 gating) tout en gardant splits + dividends actifs (Q3-bis). Conforme à l'intent du brief test 33 (vérifier INV-1 strict sur 100 jours simulés avec splits + dividends).

3. **Bonus tests** : 5 régressors structuraux ajoutés au-delà des 34 cibles :
   1. `CorporateActionResult` frozen+slots
   2. P4 callable Q3-bis (vérification explicite)
   3. `replace(state, phase=Phase.CLOSED, qty=0)` accepté sans erreur
   4. Convention `ohlcv_date` partout dans payloads
   5. CA-Q19 : split sur `state.qty == 0` → event émis

   Procédure `fix-and-report` validée. 4-tuples justifiés (intent préservé, outcome cohérent, justification commit, rapport explicite).

4. **Test 19 Good Friday** : utilisé un vendredi férié fictif `2026-05-08` (jour fictif férié) au lieu de Good Friday 2026 réel pour rester déterministe par rapport au stub `Clock` fourni. Le test ne consomme pas `mcal` — la version data layer NYSE calendar est couverte par test E7 dans `tests/data/test_earnings.py` qui consomme `pandas_market_calendars` réel.

   **Découpage validé** : couches séparées sans duplication. E7 = logique data layer (ED-Q4). Test 19 = logique algo module 7 (eve via Clock Protocol).

---

## Engagements stratège — bilan Phase 3b modules 6-7

Engagements acquis et appliqués sur tous les modules de la Phase 3b à ce jour :

1. **Briefs symboliques** (depuis module 3) : descriptions qualitatives des fixtures, agent construit les setups numériques. ✓ Appliqué.
2. **Anti-monotonicité étendue** (depuis module 3 v1.2) : conditions composées AND/OR vérifiées indépendantes. N/A pour modules 6-7 mais maintenu actif.
3. **Types exhaustifs dans Livrables** (depuis module 5) : glossaire types complet dans chaque brief. ✓ Appliqué.
4. **Relecture cohérence interne brief** (depuis module 5 hotfix) : signatures ↔ pseudo-code vérifiées. ✓ Appliqué.
5. **#4-bis : Cohérence brief ↔ code livré** (depuis module 6 hotfix) : pre-code review agent obligatoire. ✓ Appliqué — **5 conflits surfacés Phase 3b modules 6-7, 0 dérive silencieuse**.

Procédure `workflow_phase_3b.md` (workflow pre-code de l'agent) **validée 2 fois consécutives** (modules 6 et 7). Convention robuste pour modules 8-14.

---

## IDEAs ouvertes / fermées

### Fermées Round 3

Aucune (les IDEAs ouvertes Round 1-2 restent ouvertes, voir ci-dessous).

### Restées ouvertes Round 3 (à reporter dans `IDEAS.md`)

| ID | Titre | Phase de validation |
|---|---|---|
| **IDEA-010** | Merger/Acquisition support | P3, post-V1 |
| **IDEA-011** | Spinoff support | P3, post-V1 |
| **IDEA-012** | Relooking events module 6 SCREAMING_SNAKE (asymétrie module 6 `order_executed`/`order_cancelled` lower_snake_case vs modules 4-5-7 SCREAMING_SNAKE) | Confirmé future post-Phase 3b. Pas de renommage immédiat (dette esthétique sans risque fonctionnel) |
| **IDEA-013** | Earnings BMO/AMC distinction | P2, V2 |
| **IDEA-014** | Earnings P3/P4 paranoid exit configurable | P3, post-backtest 5 ans |
| **IDEA-009** | Coverage tooling (numpy import broken Py3.12/Win) | Active. Coverage 100% par inspection manuelle Round 3. Fix avant module 11 (runner) souhaitable. |

---

## Bilan cumulé Phase 3b post-Round 3

| Module | Coverage | Tests | Commit |
|---|---|---|---|
| 1 — `levels.py` (extension entry_max) | 95.0 % | 21 | `a536c80` |
| 2 — `swing_lows.py` | 100.0 % | 11 | `692ff01` |
| 3 — `regimes.py` | 100.0 % | 26 | (post REG-Q6 v2) |
| 4 — `state_machine.py` | 99.5 % | 42 | `97cae7d` |
| 5 — `exit_engine.py` (+ hotfix EXE-Q14) | 99.4 % | 44+1 | `072c777` + `e987767` |
| 6 — `order_engine.py` | 100 % | 29 | `157185a` |
| **earnings (work-item Phase 1 retardé)** | **100 %** | **21** | **`1ec7da3`** |
| **7 — `corporate_actions.py`** | **100 %** | **39** | **`aeb5213`** |
| **Suite totale** | — | **374** | — |

**Dérives bloquées avant code (cumulé Phase 3b)** : 8 (modules 1-5) + 0 (module 6) + 5 (module 7) = **13**.
**Régressions cumulées** : **0** sur 374 tests.

---

## Architecture finale livrée modules 6-7

### `strategy/types.py` (post-`aeb5213`)

```python
# NEW Phase 3b modules 6-7
PendingOrder, OrderEvaluationResult, OrderOutcome, CancellationReason  # module 6
CorporateActionResult, Clock                                            # module 7

# StateMachineEventType extensions (cumul modules 4-5-6-7)
"order_executed", "order_cancelled"                                     # module 6 (lower_snake)
"SPLIT_APPLIED", "FORCED_EXIT_EARNINGS",
"FORCED_EXIT_DELISTED", "DIVIDEND_RECORDED"                             # module 7 (SCREAMING_SNAKE)

# ExitActionReason extensions
"FORCED_EARNINGS", "FORCED_DELISTED"                                    # module 7
```

### `data/earnings.py` (NEW commit `1ec7da3`)

```python
EarningsEntry, EarningsCalendar, EarningsFreshnessReport
fetch_earnings_calendar(...)
check_earnings_freshness(...)
# Cache file I/O direct sous cache/earnings/{TICKER}.json
# Dépendance pyproject : pandas-market-calendars>=4.0
```

### `strategy/corporate_actions.py` (NEW commit `aeb5213`)

```python
evaluate_corporate_actions(ctx, state, today, bar, earnings_calendar,
                           actions_window, consecutive_no_data_days,
                           last_known_close, last_known_close_date, clock)
# 5 helpers privés : _read_split_ratio, _read_dividend_amount,
#                    _apply_split, _forced_exit_earnings, _forced_exit_delisted
# Algo D14 verrouillé : split → delisting → earnings → dividend
# Module pur, no I/O, no logging
```

---

## Roadmap modules restants Phase 3b (8-14)

| Module | Périmètre | Estimation | Statut |
|---|---|---|---|
| **8 — `trade_log.py`** | **Sérialisation TradeEvent finale (uuid, timestamp, payload riche). JSONL output. B2.6 design.** | **10-15 échanges** | **À DÉMARRER (prochaine conversation)** |
| 9 — `portfolio_engine.py` | Sizing, sélection signaux concurrents, exposition globale | 25-35 | Attente |
| 10 — `backtest/clock.py` + `data_feeder.py` | 3 horloges (daily/weekly/pre-open), feeder OHLCV | 12-18 | Attente |
| 11 — `backtest/runner.py` | Orchestration boucle complète. Consomme tous les modules précédents | 25-35 | Attente |
| 12 — `backtest/output.py` | Persistence trades + events + state final pour reporting | 8-12 | Attente |
| 13 — `reporting/metrics.py` + `regimes_analysis.py` + `equity_curve.py` | Calculs métriques (Sharpe, PF, MaxDD, win rate by regime) | 20-30 | Attente |
| 14 — `reporting/html_report.py` + `pdf_export.py` + `json_export.py` | Outputs Plotly, weasyprint, JSONL | 20-25 | Attente |

**Cumul restant 8-14** : 120-170 échanges.
**Calendrier indicatif** : module 8 mai 2026, modules 9-10 mai-juin, modules 11-12 juin, modules 13-14 fin juin, premier backtest tournant mi-juin/début juillet 2026.

---

## Démarrage module 8 — nouvelle conversation

### Contexte à charger en début de conversation module 8

Documents project knowledge à consulter prioritairement :
1. **`phase_3b_module_7_round_3.md`** (ce document) — état post-livraison modules 6-7, conventions consolidées
2. `phase_3b_handoff_intermediate_modules_1_5.md` — conventions générales Phase 3b
3. `state_machine_design.md` §B2.6 — spec TradeRecord dataclass riche
4. `reporting_design.md` §5.2 — format JSON raw events
5. `brief_order_engine.md` (template) — structure brief référence

### Garde-fous Round 1 module 8

- Module 8 est CONSUMER d'events (générés par modules 4-5-6-7), pas générateur.
- Sérialisation finale = responsabilité unique (cohérent SoC Phase 3b).
- Format JSONL streamable (`pd.read_json('records.jsonl', lines=True)`).
- Niveau MEDIUM standard, DEBUG optionnel (B2.5).
- Pas d'I/O dans les modules consumer (events tuple → trade_log les sérialise).

### Ce que doit faire le stratège (Round 1 module 8)

1. Lire ce handoff Round 3 + handoff modules 1-5
2. Identifier les ambiguïtés de la spec B2.6 (TradeRecord schema riche) + B2.5 (logging levels)
3. Round 1 questions à locker (estimation 5-10 questions vu la spec déjà bien définie)
4. Brief consolidé après validation

### Ce que doit faire l'agent à la nouvelle conversation

L'agent reprend à zéro côté contexte mais :
- Repo `dev/trader-bot` à `aeb5213` (374 tests verts, modules 1-7 + earnings livrés)
- Code testable directement (`PYTHONPATH=$PWD/src pytest`)
- Types stables (`strategy/types.py` ~16 types frozen+slots)
- Helpers prêts à être consommés

### Engagements stratège à maintenir module 8

Les 5 engagements actifs (1, 2, 3, 4, 4-bis) restent obligatoires. **Pas de régression sur la discipline acquise**.

---

*Mini-handoff Round 3 généré conjointement par Claude Strategist et Jean-Yves le 4 mai 2026. Round 1 → 14 décisions architecturales (CA-Q1..Q15). Round 2 → 6 open questions résolues + 2 décisions structurantes (DEC-A, DEC-B). Round 3 → 9 questions cohérence lockées (ED-Q1..Q5 + CA-Q16..Q19), 2 briefs v1.0 livrés, 5 conflits brief↔code surfacés et arbitrés en pre-code, 2 commits livrables (`1ec7da3` earnings + `aeb5213` corporate_actions), 374 tests verts, briefs v1.1 archivés. Suite Phase 3b prête pour module 8 (`trade_log.py`).*
