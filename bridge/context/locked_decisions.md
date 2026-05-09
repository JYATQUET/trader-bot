# Locked decisions — décisions design verrouillées (référençables par ID)

> Index des décisions structurantes. Décisions plus granulaires (par module, par cycle) restent dans les briefs / handoffs / `decisions.md`.
> Statut format : skeleton, à enrichir au fil des sessions.

---

## Phase 1-2 (rappel synthétique)

- **Univers** : S&P 500 + Nasdaq 100 (snapshot daté, biais de survie accepté Phase 3 — cf. IDEA-001)
- **Détection pivot** : hebdomadaire seule (Phase 2 lock Q-pivot-tf)
- **Tie-break #4** v5 : préférence pivot ≥ current_close pour les deux sides B3/A3
- **Sort key recency** : `(−touches, −recency, spread, distance)` (cf. IDEA-007 à valider Phase 3 backtest)

## Phase 3a (designs)

- **State machine P0-P4** : 5 phases avec helpers réutilisables (`state_machine_design.md`, brief `state_machine.py`)
- **Régimes P4** : v1.2 finale avec `gain_R(N=2, ending=T-1)` pour HYPER_CLIMAX compound (rectification IDEA-009 spec, cf. v1.0 → v1.1 → v1.2)
- **Q5.14 v2** : weekly stairs design verrouillé (`q5_weekly_stairs_design_v1.2.md`)
- **Portfolio sizing** : max 6 positions, 30% exposure (`portfolio_engine_design.md`)
- **Reporting** : équity curve + métriques + régimes (`reporting_design.md`)

## Phase 3b (modules implémentés)

- **Modules 1-10** : levels, swing_lows, regimes, state_machine, exit_engine, order_engine, corporate_actions, trade_log, portfolio_engine, backtest/{clock, data_feeder}, data/earnings
- **Tag merge** : `v0.3.0-phase-3b-complete` → `6d2f73a`

## Session N+1 (migration GitHub) — décisions

- Repo cible : `JYATQUET/trader-bot` privé
- Découpage commits docs : option β (4 commits par catégorie : designs / briefs / handoffs+probes / chore)
- `.claude/settings.local.json` : untracked + ajouté `.gitignore` (per-user override)
- `.claude/worktrees/` : ignore via `.gitignore`, filesystem leftovers conservés (cleanup J+30)

## Session N+2 (merge stoic→main) — décisions

- **§10.1.1 IDEAS.md** : option I.D.γ' (working tree 386L gagne + patch ciblé IDEA-012 closed)
- **Stratégie merge** : E.B `--no-ff` (vs E.A initial, divergence main/stoic obligeait)
- **Résolution conflit IDEAS.md** : `--ours` (cohérent I.D.γ')
- **Étape 6 STOP** : Option A merge `origin/main` (vs B cherry-pick / C rebase / D force-push)
- **Inversion N+2/N+3** : N+2 merge / N+3 audit / N+4 module 11 brief

---

*Skeleton bootstrap — co-rédigé Claude Strategist + Jean-Yves, session N+2, 9 mai 2026.*
