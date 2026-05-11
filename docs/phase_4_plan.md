# Plan Phase 4 — IBKR paper trader (mai-juillet 2026)

> Décomposition haut niveau Phase 4. **Source de vérité projet** pour
> l'ordre des modules + leurs dépendances + l'effort estimé. Maintenu
> par Claude Strategist, append-only sur révisions.
>
> **Date ouverture** : 2026-05-11 (post-tag `v1.0.0-phase-3-complete`).
> **Cible Phase 4 close** : juillet 2026 (avant Phase 5 safety/dashboard).

## 1. Périmètre Phase 4

Connecter le bot à Interactive Brokers en **mode paper uniquement**
(`PAPER_TRADING`). Implémenter le pipeline live quotidien : data
refresh → state reconcile depuis IB → execute pending orders →
evaluate trailing/exits → place new weekly orders.

**Contraintes immuables (rappel CLAUDE.md)** :
- ❌ Pas de connexion compte IBKR **live** (paper seulement).
- ❌ Pas de mode `AUTONOMOUS` ni `PILOT` sans validation Jean-Yves
  explicite documentée.
- ❌ Pas de modification stratégie SHL-US v1.1 (paramètres verrouillés).
- ✅ LONG only.
- ✅ Earnings FAIL-CLOSED, macro `must_block_in_pilot` (mais BACKTEST/
  PAPER en WARN log uniquement).
- ✅ EUR/USD no fallback → no trade si fetch échoue.
- ✅ Adjusted prices en backtest, **conversion ajusté → non-ajusté
  obligatoire** pour exécution live (cf. CLAUDE.md décision 7).

## 2. Stack technique (déjà imposée CLAUDE.md)

- `ib_insync` (sync/async, port TWS paper 7497 ou IB Gateway 4002).
- `apscheduler` (BackgroundScheduler + cron triggers US market hours).
- `sqlite3` via stdlib pour state + audit.
- `loguru` JSON logging.
- Tests : `pytest` + mocks `IB()` (jamais connexion réelle dans CI/CD).

## 3. Décomposition modules Phase 4

| # | Module | Rôle | Effort | Deps |
|---|---|---|---|---|
| **15** | `broker/ib_paper.py` | Client IB paper + primitives `connect/disconnect/place_order/cancel_order/get_positions/get_open_orders/get_account_summary`. Façade thin autour `ib_insync.IB`. | M (10-14h) | ib_insync >=0.9.86 (NEW dep) |
| **16** | `broker/orders.py` | Couche métier : conversion `StrategyOrder` → IB `Order`. Bracket entry + stop + R1/R2 targets via OCA groups. Mapping ticker → `Stock("AAPL","SMART","USD")`. Adjusted → non-adjusted conversion. | M-L (12-18h) | 15 + strategy/order_engine (Phase 3a) + data/corporate_actions |
| **17** | `scheduler/jobs.py` | `apscheduler` setup. Weekly cron job (vendredi 22h Brussels = 16h US close, eval « belle au bois dormant »). Daily cron job (15h30 Brussels = 9h30 US open). Earnings refresh + EUR/USD fetch. Macro freshness check au démarrage + chaque cycle. | M (10-14h) | apscheduler >=3.10 (NEW dep) + 15 + 19 |
| **18** | `state/persistence.py` | SQLite store pour audit + state recovery. Tables : `runs`, `trades_state`, `orders_ledger`, `events`, `kill_switches_log`. Idempotence sur redémarrage (rejoin in-flight trades). Append-only audit. | M (10-14h) | stdlib sqlite3 + strategy/types (TradeRecord) |
| **19** | `pipeline/live.py` | Orchestrateur Phase 4. Boucle quotidienne `run_daily_cycle()` + weekly `run_weekly_signal_eval()`. Réutilise `backtest/runner.py` adapté pour cas live (1 jour à la fois, état persistent SQLite). Pattern audit follow-up obligatoire (cohérent runner.py DEC-007 → DEC-012). | L (16-24h) | 15 + 16 + 17 + 18 + tout backtest/strategy/reporting |
| **20** | `reporting/daily_summary.py` (optionnel) | Reporting léger quotidien post-clôture US (text/email/file). Réutilise `reporting.generate_report` Phase 3b. | S (4-6h) | reporting Phase 3b |

**Total Phase 4** : ~62-90h sur 5 modules core + 1 optionnel. Étalé
sur 6-10 semaines à ~1h/jour (cohérent budget Jean-Yves).

## 4. Ordre de livraison recommandé

```
15 (ib_paper)           ←─ fondation : pas de bot sans connexion IB
   ↓
18 (state persistence)  ←─ avant 16/19 (state recovery dépend de SQLite)
   ↓
16 (orders mapping)     ←─ business logic au-dessus de 15
   ↓
17 (scheduler)          ←─ peut commencer en parallèle de 16 (deps légères)
   ↓
19 (pipeline live)      ←─ orchestrateur final, intègre tout
   ↓
20 (daily summary)      ←─ optionnel, fin de Phase 4 ou Phase 5
```

**Justification ordre** :
- `15` premier car tout dépend de la connexion IB (même les tests
  d'intégration des autres modules).
- `18` avant `16/19` car la persistence définit le contrat de
  reconciliation que `16/19` doivent respecter.
- `16` avant `19` car le pipeline live consomme des `IBOrder` produits
  par la couche orders.
- `17` parallélisable avec `16` une fois `15+18` livrés.
- `19` en dernier car c'est l'intégration de tous les autres.

Discipline : **1 brief Round 1 / 1 pre-code review Round 2 / 1
implémentation Round 3 / 1 DEC-XXX acceptance** par module — pattern
Phase 3b modules 12-14 reproduit.

## 5. Questions stratégiques ouvertes (à arbitrer par Jean-Yves au fil des briefs)

| ID | Question | Brief où arbitrer |
|---|---|---|
| **PH4-Q1** | Port IB : TWS paper (7497) ou IB Gateway paper (4002) ? | Module 15 |
| **PH4-Q2** | ClientId convention : fixe (e.g. 42) ou variable (UUID) ? Cohabitation avec d'autres clients potentiels ? | Module 15 |
| **PH4-Q3** | Sync vs async `ib_insync` ? Async natif matche apscheduler async, sync est plus simple à tester. | Module 15 |
| **PH4-Q4** | Adjusted → non-adjusted conversion : où vit la logique ? `broker/orders.py` (vue marché) ou `data/corporate_actions.py` (existing Phase 3a) ? | Module 16 |
| **PH4-Q5** | Order types initial scope : LMT entry + STP loss + LMT targets via OCA bracket ? Ou MKT pour entry ? | Module 16 |
| **PH4-Q6** | Scheduler timezone : Brussels (Jean-Yves local) ou US/Eastern (marché) ? `apscheduler` accepte les 2. | Module 17 |
| **PH4-Q7** | SQLite path : `data/state.db` versionné `.gitignore` ? Cleanup à chaque run vs persistent ? | Module 18 |
| **PH4-Q8** | Kill switch architecture : trigger sync (boolean flag in-memory) vs async (event-driven via SQLite watcher) ? | Module 19 / Phase 5 |
| **PH4-Q9** | Single source of truth `MacroFreshnessReport` (CLAUDE.md décision) : injecté top-level dans `pipeline/live.py` puis passé en aval → confirmé pattern dès module 19 ? | Module 19 |
| **PH4-Q10** | Tests d'intégration IBKR : container Docker + simulateur ? Ou mocks uniquement + tests manuels TWS open ? | Module 15 |

Pas toutes à arbitrer ouverture Phase 4 — chaque brief module les
abordera dans son périmètre.

## 6. Conventions Phase 4 (héritées Phase 3b + spécifiques)

**Héritées Phase 3b** :
- Engagement #1 symbolique (factories, pas de tickers/fixtures invent.).
- Engagement #2 anti-monotonicité (conditions composées exercées).
- Engagement #3 types exhaustifs.
- Engagement #4-bis bidirectionnel (Trader + Strategist cross-check).
- Engagement #6 coverage report par fichier au handoff.
- GF-1 → GF-8 actifs.
- `--cov=src --cov-branch` + `pytest --collect-only -q`.
- ` * ` ASCII, import order I001, ruff clean.
- Pattern « pure compute = 100 % », « pure compute + I/O = ≥98 % »,
  « orchestrateur = ≥90 % + audit follow-up obligatoire ».

**Spécifiques Phase 4** :
- **Aucun appel IBKR réel dans CI/tests automatisés**. Tous via mocks
  `IB()`. Tests manuels en local avec TWS paper ouvert acceptables
  pour smoke-tests ad hoc, mais pas dans la suite pytest.
- **Mode actif obligatoirement loggé** au démarrage : `MODE=PAPER_TRADING`
  visible dans les logs JSON loguru, refusé si chargé en `LIVE`/`PILOT`/
  `AUTONOMOUS` (kill switch GF-2).
- **Timeout réseau explicite** sur tous les appels IB (cohérent CLAUDE.md
  « Tout appel réseau a un timeout explicite et une retry policy »).
- **Idempotency client-side** sur orders : `clientOrderId` stable
  (hash trade_id + leg). Permet reprise après crash sans double-placement.
- **State reconcile au startup** : avant placement nouvel ordre, fetch
  positions + open orders depuis IB, comparer avec SQLite state, alerter
  si divergence (drift handling).
- **Audit append-only** : chaque event (order placed, order filled,
  stop hit, exit) écrit dans `events_ledger` SQLite + log JSON loguru.

## 7. Path critique Phase 4

```
Module 15 brief Round 1 (Strategist, 2026-05-11)   ← cette session
  ↓
Module 15 Round 2 pre-code review (Trader, ~1-2j)
  ↓
Module 15 lock v1.1 si besoin (Strategist)
  ↓
Module 15 Round 3 implémentation + tests (Trader, 10-14h)
  ↓
DEC-016 acceptance module 15 (Strategist)
  ↓
Module 18 brief Round 1 (Strategist)
  ↓ [...]
  ↓
Module 19 pipeline live + audit follow-up acceptance
  ↓
DEC-XXX acceptance Phase 4 + mini-handoff Phase 4 close
  ↓
🎉 Tag candidat `v1.1.0-phase-4-paper-trader`
  ↓
GO Phase 5 (kill switches + alertes + dashboard FastAPI + audit endpoints)
```

## 8. Vigilances stratégiques Phase 4

- **Trilogy Bucket A pattern** : modules orchestrateurs nécessitent
  audit follow-up sans complaisance (preuve runner.py DEC-008/009/010/011).
  `pipeline/live.py` est l'orchestrateur Phase 4 — audit follow-up
  obligatoire post-Round 3 livraison.
- **Architecture v1.1 charte maintenue** : 2 sessions Code Desktop
  (Strategist + Trader), bridge files, bascule humaine Jean-Yves,
  pas claude.ai + MCP.
- **Engagement #7 (protocole bridge dormant)** : probablement à réveiller
  Phase 4 si volume de messages cross-session augmente.
- **IDEAs Phase 3+ reportées** : IDEA-022 (np.bool_ mypy strict),
  IDEA-023 (StrategyConfig.raw exclude=True), IDEA-024 (docstring
  _build_jinja_env). Aborder opportunément, pas bloquant Phase 4 démarrage.

## 9. Critères de clôture Phase 4

Avant tag `v1.1.0-phase-4-paper-trader` :

- 5 modules core (15-19) livrés + DEC-XXX acceptance individuelle.
- Suite cumul ≥ 850 tests (~755 + ~100 Phase 4), 0 régression.
- Coverage cumul ≥ 90 % (cohérent Phase 3b).
- Module 20 (daily summary) : livré OU explicitement reporté Phase 5.
- Smoke-test manuel réussi : démarrer pipeline live en local avec TWS
  paper ouvert, placer 1 ordre minimal, vérifier audit trail SQLite.
- Pas de Bucket A latent connu sur orchestrateur live.
- Mini-handoff Phase 4 close rédigé.

## 10. Note méta — Phase 4 ouverte le 2026-05-11

Post-tag `v1.0.0-phase-3-complete` sur GitHub. Brief module 15 (`broker/
ib_paper.py`) Round 1 v1.0 posé dans `docs/briefs/brief_broker_ib_paper_v1_0.md`.
GO Round 2 pre-code review Trader attendu.
