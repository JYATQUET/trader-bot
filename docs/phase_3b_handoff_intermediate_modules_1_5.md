# Phase 3b — Mini-handoff intermédiaire (modules 1-5 livrés)

**Date** : 3 mai 2026
**Auteurs** : Claude Strategist + Jean-Yves
**Statut** : Couche logique stratégie SHL-US v1.1 complète. Modules 6-14 à venir.
**Type** : Handoff intra-Phase 3b (transition entre conversations claude.ai)

---

## 1. État actuel — couche logique livrée

| Module | Coverage | Tests | Commit |
|---|---|---|---|
| 1 — `levels.py` (extension entry_max) | 95.0 % | 21 | a536c80 |
| 2 — `swing_lows.py` | 100.0 % | 11 | 692ff01 |
| 3 — `regimes.py` | 100.0 % | 26 | (post REG-Q6 v2) |
| 4 — `state_machine.py` | 99.5 % | 42 | 97cae7d |
| 5 — `exit_engine.py` (+ hotfix EXE-Q14) | 99.4 % | 44 + 1 | 072c777 + e987767 |
| **Suite totale** | — | **285** | — |

**Dérives bloquées avant code (cumulé Phase 3b) : 8**.
**Régressions : 0 sur 285 tests**.

---

## 2. Architecture — interfaces publiques livrées

### `levels.py` (Phase 2 + extension Phase 3b)
- `compute_trade_levels(...) → TradeLevels` (Phase 2)
- `compute_entry_max(daily_bars, breakout_date, pivot, k=10) → float | None` (Phase 3b)
- Convention : pivot.value + (pivot.value − low_micro_base)

### `swing_lows.py`
- `find_validated_swing_low(weekly_bars, as_of, k_max) → SwingLow | None`
- Contrat : `as_of == weekly_bars.index[-1]` strict (sinon ValueError)

### `regimes.py`
- `amplitude_r(weekly_bars, n, r_initial) → float` (helper)
- `gain_r(weekly_bars, n, r_initial, ending_offset=0) → float` (helper, signé)
- `detect_regime(weekly_history, r_initial, thresholds) → Regime`
- Branche compound HYPER : `bar_range_R(T) > 3.0 AND gain_R(N=2, ending=T-1) > 4.5` (Q5.14 v2 = REG-Q6 v2)

### `state_machine.py`
- `create_initial_state(ctx) → TradeState` (factory P0)
- `update_position_daily(state, ctx, ohlcv) → UpdateResult` (P0-P3 strict, raise NotImplementedError si P4)
- `apply_gap_at_open(state, ctx, ohlcv, gap_threshold_R) → UpdateResult | None`
- `update_physical_stop_with_monotonicity(state, proposed) → tuple[TradeState, event | None]` (INV-3 réutilisable)
- `check_exit_via_physical_stop(state, ohlcv) → ExitAction | None` (réutilisable P4)

### `exit_engine.py`
- `update_position_daily(state, ctx, ohlcv, config, current_regime=None) → UpdateResult` (wrapper unifié P0-P4)
- `update_position_weekly(state, ctx, weekly_history, config, current_regime=None) → UpdateResult` (P3→P4 + P4 evolution + dormant)

### Types dans `strategy/types.py`
`Phase` (StrEnum), `TradeContext`, `TradeState`, `DailyBar`, `Regime`, `RegimeThresholds`, `SwingLow`, `StateMachineEvent`, `StateMachineEventType` (Literal), `ExitAction`, `UpdateResult`. Tous frozen+slots.

### Config Pydantic — `ExitEngineConfig` (11 champs)
swing_low_k_max, hyper_climax_amp_3w, hyper_climax_bar_threshold_r, hyper_climax_gain_2w, climax_amp_4w, gap_open_threshold_r, stop_physical_r_offset, dormant_window_recent_weeks, dormant_window_previous_weeks, dormant_progression_r, dormant_min_phase.

---

## 3. Décisions verrouillées (référence rapide)

**Phase 3a (design Q5 v1.2)** : Q5.1 à Q5.14 v2 (cf `q5_weekly_stairs_design.md` v1.2 §11)

**Phase 3b modules 1-5 (~50 sub-décisions cumulées)** :
- **Module 1 — levels** : B2-LEV.1 à B2-LEV.11
- **Module 2 — swing_lows** : SWING-Q1 à SWING-Q5
- **Module 3 — regimes** : REG-Q1 à REG-Q6 v2
- **Module 4 — state_machine** : SM-Q1 à SM-Q9 (SM-Q9 post-impl gap_down P1/P2/P3 = exit at open)
- **Module 5 — exit_engine** : EXE-Q1 à EXE-Q14 (EXE-Q14 post-impl hotfix gap-down P4)

Détails ligne par ligne dans les briefs versionnés (`brief_*.md` dans le repo).

---

## 4. Engagements stratège actifs (4)

Adoptés au fil des modules après détection de classes d'erreurs récurrentes :

1. **Briefs symboliques** (depuis module 3) : descriptions qualitatives des fixtures de tests, pas de setups numériques précis. L'agent construit les fixtures qui satisfont les contraintes nommées.

2. **Anti-monotonicité étendue** (depuis module 3 v1.2) : pour chaque condition composée AND/OR portant sur des fonctions partageant des arguments (typique : amp_R, gain_R), vérifier l'indépendance **intra-régime** (HYPER vs HYPER) **et inter-régime/phase** (HYPER vs CLIMAX, P3 vs P4) avant publication du brief.

3. **Types exhaustifs dans Livrables** (depuis module 5) : liste exhaustive des types nécessaires dans la section "Livrables" du brief, même si déjà mentionnés dans les signatures précédentes. Pas d'implicite.

4. **Relecture signature ↔ pseudo-code** (depuis module 5 hotfix) : avant publication, relire chaque signature de fonction et vérifier qu'elle est cohérente avec le pseudo-code et les autres signatures du module.

Protocole agent **fix-and-report** validé pour ajustements numériques de fixtures (critères 4-tuples : intent préservé, outcome cohérent avec spec, justification commit, rapport explicite).

---

## 5. IDEAs ouvertes

- **IDEA-008** : Tooling debt — worktree + editable install. Workaround actif : `PYTHONPATH=$PWD/src pytest`. Permanent fix planifié post-Phase 3b.
- **IDEA-009** (CLOSED) : Spec rectification §6.2 design Q5 v1.0 → v1.2 final. Cause : monotonicité d'amp_R(N) non détectée en v1.0 et v1.1. Résolu via gain_R(2, ending=T-1).

---

## 6. Conventions projet appliquées

- **Naming Python** : lowercase strict (ruff N802/N803/N815). `r_initial` (pas `R_initial`), `target_r1`, `target_r2`, `gap_open_threshold_r`. La notation mathématique (`R`, `N`) est préservée dans les docstrings et les commentaires.
- **Dataclasses** : `frozen=True, slots=True` systématique pour types stratégie.
- **Mutations** : `dataclasses.replace(state, ...)` exclusivement, jamais d'attribut writes.
- **Comparaisons strictes** : `>` strict sur les seuils (REG-Q1, EXE-Q4, EXE-Q5). `≤` inclusif sur seuils gap (Q5.4-bis, EXE-Q14).
- **Pureté** : modules `levels`, `swing_lows`, `regimes`, `state_machine`, `exit_engine` n'ont aucun side effect (pas de logging, pas de I/O). Les events sont retournés dans `UpdateResult.events`, sérialisation finale déléguée à `trade_log` (module 8).

---

## 7. Roadmap modules restants (6-14)

| Module | Périmètre | Estimation |
|---|---|---|
| 6 — `order_engine.py` | PENDING → OPEN_RISK transition. Signal detection + validation entry_max + création TradeState initial. | 12-18 échanges |
| 7 — `corporate_actions.py` | Earnings forced exit, splits, dividendes (paramétrable). Consommé par exit_engine. | 15-20 |
| 8 — `trade_log.py` | Sérialisation TradeEvent finale (uuid, timestamp, payload riche). JSONL output. | 10-15 |
| 9 — `portfolio_engine.py` | Sizing, sélection signaux concurrents, exposition globale. | 25-35 |
| 10 — `backtest/clock.py` + `data_feeder.py` | 3 horloges (daily/weekly/pre-open), feeder OHLCV. | 12-18 |
| 11 — `backtest/runner.py` | Orchestration boucle complète. Consomme tous les modules précédents. | 25-35 |
| 12 — `backtest/output.py` | Persistence des trades + events + state final pour reporting. | 8-12 |
| 13 — `reporting/metrics.py` + `regimes_analysis.py` + `equity_curve.py` | Calculs métriques quanti (Sharpe, PF, MaxDD, win rate by regime). | 20-30 |
| 14 — `reporting/html_report.py` + `pdf_export.py` + `json_export.py` | Outputs reporting (Plotly, weasyprint, JSONL). | 20-25 |

**Cumul estimation 6-14 : 150-200 échanges**.

**Calendrier** : modules 6-7 mai 2026 → 8-9 mai-juin → 10-12 juin → 13-14 fin juin → premier backtest tournant mi-juin/début juillet 2026.

---

## 8. Démarrage nouvelle conversation modules 6-9

### Comment relancer

Ouvrir nouvelle conversation claude.ai dans le project Trader-Bot. Premier message suggéré pour Jean-Yves :

```
Phase 3b. Modules 1-5 livrés (couche logique stratégie complète). 
On démarre module 6 — order_engine.py.

Cf phase_3b_handoff_intermediate_modules_1_5.md dans project knowledge.

Démarre par le brief round 1.
```

### Ce que doit faire le stratège

1. Lire le mini-handoff (déjà uploadé dans project knowledge avec `q5_weekly_stairs_design_v1.2.md` v1.2)
2. Identifier les ambiguïtés du module 6 sur la base du design Q5 + Phase 2 docs
3. Round 1 questions à locker (estimation 5-8 questions vu la simplicité relative du module)
4. Brief consolidé après validation

### Ce que doit faire l'agent à la nouvelle conversation

L'agent reprendra à zéro côté contexte mais :
- Le repo `dev/trader-bot` est intact (5 modules livrés, 285 tests verts)
- Le code est testable directement (`pytest tests/strategy/`)
- Les types sont stables (`strategy/types.py` avec ~12 types frozen)
- Les helpers sont prêts à être consommés

Cycle revue habituel : nouvelle conversation pour revue à la livraison.

### Engagements stratège à maintenir

Les 4 engagements §4 ci-dessus sont actifs et doivent être appliqués à chaque brief des modules 6-14. Ne pas régresser sur la discipline acquise.

---

*Mini-handoff généré conjointement par Claude Strategist et Jean-Yves le 3 mai 2026. Couvre modules 1-5 Phase 3b. Successeur prévu après modules 9 (couche execution + portfolio) ou modules 12 (couche backtest infrastructure).*
