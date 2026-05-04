# Merge Phase 3b → main — Plan d'analyse et d'exécution

**Date** : 2026-05-04
**Auteur** : agent (session `tender-lehmann-ba15b0`, mode merge analyse)
**Statut** : ⏸ Plan en attente de validation stratège + Jean-Yves
**Référence préalable** : [`docs/probes/idea_020_probe_report.md`](./idea_020_probe_report.md)

---

## 1. Pre-flight (résumé §0)

### 1.1 État initial vérifié

| Check | Résultat |
|---|---|
| `.claude/settings.local.json` reverté côté stoic-hawking | ❌ **non reverté** (toujours +40/-1) |
| Worktree probe (`idea-020-probe`) supprimé côté Git | ✅ Confirmé |
| Dossier physique `idea-020-probe/` (filesystem) | ⚠ Existe encore (OneDrive bloque suppression) — inerte côté Git, ignoré pour ce plan |

⚠ **Surface stratège** : le fichier `.claude/settings.local.json` est resté dirty depuis la session précédente (entrées Bash auto-générées par le harness pendant les sessions Phase 3b). Pas un blocage merge mais à garder en tête.

### 1.2 Fix typo `coverage_tooling_setup.md`

Commit dédié réalisé avant diagnostic merge :

```
2da18f0 docs: fix typo in coverage_tooling_setup §7 (≥ 90% → < 90%)
```

Diff minimal, ligne 152 uniquement. Cohérent avec engagement #6 dans `CLAUDE.md`.

### 1.3 ⚠ Découverte critique : working tree main corrompu

`git status` sur main repo (branche `main` à `221380c`) montre **6 fichiers tracked marqués "deleted"** :

```
deleted:    .env.example
deleted:    .gitignore
deleted:    CLAUDE.md
deleted:    IDEAS.md
deleted:    README.md
deleted:    pyproject.toml
```

Ces fichiers existent à HEAD (intacts) mais ont disparu du working tree. Origine probable : sync OneDrive ou intervention manuelle entre sessions. **Impact sur le plan merge** : pre-flight de la session merge devra `git restore` ces fichiers AVANT toute opération git pour ne pas bloquer le fast-forward (cf. §7).

⚠ **Conséquence aggravante** : la version IDEAS.md 367 lignes (working tree main avec renumbering IDEA-020 + ajouts IDEA-013…IDEA-021) **est perdue**. La file est physiquement absente, n'existe dans aucun worktree, n'est pas dans le reflog ni stash. Cf. §5.2 pour l'impact stratégique.

---

## 2. Inventaire untracked docs main (§A)

### 2.1 Inventaire exhaustif

`git status --porcelain` filtré sur `??` depuis main repo :

**À tracker (docs/) — 39 fichiers, ~18407 lignes** :

| Catégorie | Fichiers |
|---|---|
| **TRACK_DESIGNS** (7 fichiers, ~2300 lignes) | `docs/backtest_engine_design.md`, `docs/portfolio_engine_design.md`, `docs/q5_weekly_stairs_design.md`, `docs/q5_weekly_stairs_design_v1.2.md`, `docs/reporting_design.md`, `docs/state_machine_design.md`, `docs/idea_validation_plan.md` |
| **TRACK_BRIEFS** (21 fichiers, ~12000 lignes) | `docs/briefs/brief_clock_v1_0.md`, `brief_clock_v1_1.md`, `brief_corporate_actions.md`, `brief_corporate_actions_v1_1.md`, `brief_data_feeder_v1_0.md`, `brief_data_feeder_v1_1.md`, `brief_earnings.md`, `brief_earnings_v1_1.md`, `brief_exit_engine.md`, `brief_exit_engine_hotfix_q14.md`, `brief_levels_entry_max.md`, `brief_order_engine.md`, `brief_portfolio_engine_v1_0.md`, `brief_portfolio_engine_v1_1.md`, `brief_regimes.md`, `brief_regimes_v1.1.md`, `brief_regimes_v1.2.md`, `brief_state_machine.md`, `brief_swing_lows.md`, `brief_trade_log.md`, `brief_trade_log_v1_1.md` |
| **TRACK_HANDOFFS** (9 fichiers, ~4000 lignes) | `docs/phase_3_handoff.md`, `docs/phase_3b_handoff_intermediate_modules_1_5.md`, `docs/phase_3b_module_7_round_1.md`, `phase_3b_module_7_round_2.md`, `phase_3b_module_7_round_3.md`, `phase_3b_module_9_handoff.md`, `phase_3b_module_10_handoff.md`, `phase_3b_module_10_round_2.md`, `phase_3b_tooling_dette.md` |
| **TRACK_OTHER** (1 fichier) | `docs/go_nogo_phase4.md` (transition de phase, non strictement design ni handoff — pertinent à tracker) |

**À ignorer (déjà couvert ou à ajouter au .gitignore)** :

| Pattern | Couvert par .gitignore actuel ? |
|---|---|
| `.venv/` | ✅ ligne 12 |
| `cache/` | ✅ ligne 43 |
| `**/__pycache__/` | ✅ ligne 2 |
| `.pytest_cache/` | ✅ ligne 31 |
| `.ruff_cache/` | ✅ ligne 40 |
| `.coverage`, `.coverage.*` | ✅ lignes 32-33 |
| `htmlcov/` | ✅ ligne 35 |
| `.claude/worktrees/` | ❌ **à ajouter** (worktrees git nichés, ne doivent pas être trackés) |

### 2.2 Classification UNCLEAR à arbitrer

- `docs/phase_3b_tooling_dette.md` — j'ai classé HANDOFFS mais pourrait être un design / piste IDEA. Lecture rapide nécessaire pour confirmer. À arbitrer stratège.
- `docs/q5_weekly_stairs_design.md` (v1.0) coexiste avec `q5_weekly_stairs_design_v1.2.md` (v1.2). Tracker les deux ou seulement la version finale ? Ma recommandation : tracker les deux (historique conceptuel utile pour comprendre les itérations, cohérent avec le pattern brief vN.0 + vN.1 ailleurs).

### 2.3 Organisation de commits proposée

**Recommandation : Option β (3 commits par catégorie)**.

| Commit | Message | Fichiers | Lignes |
|---|---|---|---|
| C1 | `docs: import Phase 3b design documents` | 7 fichiers TRACK_DESIGNS | ~2300 |
| C2 | `docs: import Phase 3b module briefs` | 21 fichiers TRACK_BRIEFS | ~12000 |
| C3 | `docs: import Phase 3b handoffs and phase transition` | 9 fichiers TRACK_HANDOFFS + 1 TRACK_OTHER | ~4000 |
| C4 | `chore: ignore .claude/worktrees in gitignore` | `.gitignore` (1 ligne ajoutée) | 1 |

**Justification** :

- **Pas option α (1 commit fourre-tout)** : 18000 lignes en un seul commit ne sont pas reviewables. Casse le rule "histoire utile" du repo.
- **Pas option γ (1 commit par module)** : trop granulaire pour des imports de docs (vs livraison de code). 14 commits modules + designs/handoffs séparés = bruit, sans gain de traçabilité (le contenu de chaque doc se suffit).
- **Option β** est le bon compromis : 3 catégories sémantiquement distinctes, chaque commit reviewable indépendamment, et les 3 messages décrivent clairement leur scope.

L'option β suppose qu'on lit/valide chaque catégorie comme un tout. Si Jean-Yves veut une review module-par-module il peut basculer en option γ (j'ai capacité technique de la générer, juste plus de commits).

### 2.4 .gitignore — patch proposé

`.gitignore` actuel (sur stoic-hawking, tracked, 55 lignes) couvre déjà l'essentiel. Patch minimal :

```diff
@@ -23,6 +23,9 @@ ENV/
 .vscode/
 *.swp
 *.swo
 .DS_Store

+# Git worktrees nichés (managés par le harness Claude Code)
+.claude/worktrees/
+
 # Testing & coverage
 .pytest_cache/
```

---

## 3. État branches + remote (§B)

### 3.1 Branches locales (`git branch -avv`)

| Branche | sha | Date dernier commit | Statut vs main |
|---|---|---|---|
| `main` (current) | `221380c` | 2026-05-03 09:31 | — |
| `claude/tender-lehmann-ba15b0` | `221380c` | 2026-05-03 09:31 | **= main** (ancêtre) — obsolète |
| `claude/confident-montalcini-3a1bee` | `e987767` | 2026-05-03 16:03 | **ancêtre de stoic-hawking** (commit `e987767` est dans le DAG de stoic-hawking) — obsolète post-merge |
| `claude/stoic-hawking-2b36ed` | `2da18f0` | 2026-05-04 22:07 | **22 commits ahead of main, 0 behind** |

Vérifications ancestor confirmées :

```
git merge-base --is-ancestor claude/confident-montalcini-3a1bee claude/stoic-hawking-2b36ed → YES
git merge-base --is-ancestor claude/tender-lehmann-ba15b0 main → YES
```

### 3.2 Worktrees actifs

```
dev/trader-bot                                                         221380c [main]
dev/trader-bot/.claude/worktrees/confident-montalcini-3a1bee           e987767 [claude/confident-montalcini-3a1bee]
dev/trader-bot/.claude/worktrees/stoic-hawking-2b36ed                  2da18f0 [claude/stoic-hawking-2b36ed]
dev/trader-bot/.claude/worktrees/tender-lehmann-ba15b0                 221380c [claude/tender-lehmann-ba15b0]
```

**Recommandation post-merge** :
- Garder le worktree main (c'est le worktree principal).
- Supprimer `tender-lehmann-ba15b0` (obsolète, = main).
- Supprimer `confident-montalcini-3a1bee` (ancêtre subsumé par le merge).
- Supprimer `stoic-hawking-2b36ed` après le merge réussi (la branche aura été mergée dans main).

### 3.3 Remote

```
git remote -v → (vide)
```

**Aucun remote configuré.** Conséquences pour le plan :
- Pas de `git fetch` à exécuter.
- Pas de risque de divergence remote / push refusé / force push.
- Pas de coordination multi-utilisateur — tout local.
- Le merge sera 100 % local. Pas de PR GitHub à créer.

⚠ Si Jean-Yves veut configurer un remote (GitHub privé, GitLab) pour publier le repo plus tard, à faire **après** ce merge — la session merge n'a pas à le gérer.

---

## 4. Historique divergence (§C)

### 4.1 Ancestor

```
git merge-base main claude/stoic-hawking-2b36ed → 221380cf5954865b30728439a93380cc9e88896f
git show -s --format='%ci %s' 221380c → 2026-05-03 09:31:02 +0200 Phase 2 — close document for handoff
```

### 4.2 Commits depuis ancestor

**Sur main depuis ancestor** : `git log main..claude/stoic-hawking-2b36ed` montre 22 commits sur stoic-hawking, 0 sur main. Symétrique : `git log claude/stoic-hawking-2b36ed..main` est vide.

**→ Main n'a pas avancé depuis ancestor. Pure fast-forward case.**

### 4.3 Liste des 22 commits stoic-hawking

```
2da18f0 docs: fix typo in coverage_tooling_setup §7 (≥ 90% → < 90%)
9cb48f3 process: add stratège engagement #6 (coverage report per module)
9f3e425 docs: close IDEA-009 in IDEAS.md (non-reproductible)
a04427a docs: add coverage tooling setup reference (closes IDEA-020)
1c65f02 docs: add IDEA-020 probe report
07c1640 Phase 3b: backtest/clock.py + data_feeder.py — module 10 (orchestration temporelle)
8509e5f Phase 3b: portfolio_engine.py — module 9 (Friday selection + sizing)
4fde0e2 Phase 3b: refactor IDEA-012 — order_executed/cancelled → ORDER_EXECUTED/CANCELLED
3c8f387 Phase 3b: trade_log.py — module 8 (TradeRecord builder + JSONL serialiser)
aeb5213 Phase 3b: corporate_actions.py — module 7 (splits, earnings, delisting, dividends)
1ec7da3 Phase 3b: data/earnings.py — earnings calendar (FAIL-CLOSED)
3456d0e docs: open IDEA-009 (coverage tooling — numpy import broken on Py3.12/Win)
157185a Phase 3b: order_engine.py — module 6 (PENDING → OPEN_RISK | CANCELLED)
e987767 Phase 3b: exit_engine hotfix EXE-Q14 — align on official brief structure
0d45e8d Phase 3b: exit_engine hotfix EXE-Q14 — gap-down P4 exits at open
072c777 Phase 3b: exit_engine.py — P4 orchestrator (STAIRS/CLIMAX/HYPER + dormant, EXE-Q1-13)
97cae7d Phase 3b: state_machine.py — P0-P3 phases + reusable helpers (SM-Q1-8, Q5.14 v2)
ac8d092 Phase 3b: regimes.py — P4 regime detection v1.2 (gain_R-based HYPER compound, REG-Q1-6 v2, Q5.14 v2)
692ff01 Phase 3b: swing_lows.py — validated swing low detection (Q5.6, Q5.10, SWING-Q1-5)
a536c80 Phase 3b: tests/levels — lock WARNING-not-DEBUG contract on entry_max NaN paths
fe81328 Phase 3b: levels.py — add entry_max computation (1/1 rule, B2-LEV.1-11)
2ca8bc7 Phase 3b: levels.py — remove stop-limit entry_max (dead code per state_machine_design §2.3)
```

Tous les commits ont l'auteur Jean-Yves (cf. `git config user.name`). Pas de commit "humain" ou "tiers" à arbitrer.

---

## 5. Diagnostic conflits (§D)

### 5.1 Diff main..stoic-hawking par catégorie

```
36 files changed, 12824 insertions(+), 24 deletions(-)
```

| Catégorie | Nombre | Détails |
|---|---|---|
| **A** (added) | 27 | 9 fichiers source + 9 fichiers tests + 2 docs (`coverage_tooling_setup.md`, `probes/idea_020_probe_report.md`) + 7 fichiers structure (`__init__.py`, conftest, etc.) |
| **M** (modified) | 9 | `CLAUDE.md`, `IDEAS.md`, `configs/strategy_shl_us_v1.1.yaml`, `pyproject.toml`, `src/trader_bot/strategy/{config.py, levels.py, types.py}`, `tests/conftest.py`, `tests/strategy/test_levels.py` |
| **D** (deleted) | 0 | aucune suppression côté commits |

**À HEAD level (commit), aucun conflit possible** car main n'a pas avancé. Fast-forward direct OK.

### 5.2 Focus IDEAS.md (CONFLIT WORKING TREE — version 367 lignes PERDUE)

**État vérifié des versions IDEAS.md disponibles** :

| Source | Lignes | État |
|---|---|---|
| Main HEAD (`e6d719d6`, blob) | 158 | Phase 1-2 era, IDEA-001…IDEA-007 (sans IDEA-009) |
| Worktree `tender-lehmann-ba15b0` | 158 | identique main HEAD |
| Worktree `confident-montalcini-3a1bee` | 158 | identique main HEAD (ancien snapshot du worktree) |
| Worktree `stoic-hawking-2b36ed` (HEAD `2da18f0`) | 233 | inclut IDEA-009 closed (mes commits Phase 3b) |
| Worktree `idea-020-probe` (détaché `07c1640`) | 217 | snapshot pré-IDEA-009-close |
| Working tree main (~ session précédente) | ~367 | **PERDU** (file deleted physiquement, pas dans reflog ni stash) |

**Impact stratégique** :

La version 367 lignes contenait :
- Le renumbering IDEA-009 → IDEA-020 (renumérotation explicite)
- Des ajouts IDEA-013…IDEA-021 jamais committés
- Des notes méta multiples (cf. mémoires session précédente)

Ces ajouts étaient des **brouillons jamais committés sur aucune branche**. Sans backup, sans reflog (puisqu'il s'agit de modifications working tree non staged), **ils sont perdus définitivement**.

⚠ Les 3 options I.D.α / I.D.β / I.D.γ du brief utilisateur partaient du présupposé que la version 367 lignes existait. Ce n'est plus le cas. Nouvelle option à substituer :

#### Option I.D.δ — recommandée : version 233 lignes de stoic-hawking gagne, renumbering différé

- Le merge fast-forward apporte la version stoic-hawking 233 lignes telle quelle.
- `IDEA-009` reste fermée (commit `9f3e425`) avec sa note méta "renumbering attendu post-merge".
- Le renumbering IDEA-020 + ajouts IDEA-013…IDEA-021 sont **à refaire dans une session dédiée post-merge** si le stratège souhaite ces évolutions.
- Action stratège recommandée : reconstituer mentalement (depuis transcripts Claude, mémoires, briefs) les 9 IDEAs 013-021 perdues, et les ré-injecter dans une session future avec un commit dédié `docs: re-add IDEA-013..IDEA-021 + renumber IDEA-009→IDEA-020`.

### 5.3 Autres conflits possibles (D.3)

| Fichier | État stoic-hawking | État main HEAD | État working tree main | Conflit ? |
|---|---|---|---|---|
| `CLAUDE.md` | M (engagement #6 + sections macro) | original Phase 2 | DELETED (working tree) | Pas de conflit commit. Working tree à restaurer avant merge. |
| `pyproject.toml` | M (deps Phase 3b) | original | DELETED | idem |
| `IDEAS.md` | M (IDEA-009 closed) | original 158 | DELETED | idem (cf. §5.2) |
| `README.md` | identique | identique | DELETED | idem (juste à restaurer) |
| `.gitignore` | identique | identique | DELETED | idem |
| `.env.example` | identique | identique | DELETED | idem |
| `configs/strategy_shl_us_v1.1.yaml` | M | original | présent | pas de conflit (working tree pas modifié) |
| `src/trader_bot/strategy/{config,levels,types}.py` | M | original | présent | idem |
| `tests/{conftest,strategy/test_levels}.py` | M | original | présent | idem |
| Fichiers ADDED (27) | nouveaux | absent | absent (sauf si untracked qui collide) | Pas de collision avec untracked main repo (vérifié : aucun match de path) |

**Conclusion §5.3** : aucun conflit commit-level. Tous les "conflits" potentiels sont des artefacts du working tree main corrompu (deletions §1.3) qui se résolvent par un `git restore` avant merge.

---

## 6. Stratégie merge (§E)

### 6.1 E.A — Fast-forward direct (`git merge --ff-only`)

| Critère | Évaluation |
|---|---|
| **Applicable au cas présent** | ✅ Oui (main = ancestor, 0 commit divergent) |
| **Préserve historique linéaire** | ✅ Oui (pas de merge commit) |
| **Simplicité** | ✅ La plus simple |
| **Pour/contre contexte (repo perso, agent + humain, traçabilité)** | + Lecture du log triviale (22 commits empilés sur main). + Les 22 messages portent eux-mêmes la traçabilité Phase 3b. + Pas de commit administratif "Merge branch" qui rajoute du bruit. − On perd le marqueur visuel "ici a fini Phase 3b" (compensable par un tag). |

### 6.2 E.B — Merge `--no-ff`

| Critère | Évaluation |
|---|---|
| **Applicable** | Techniquement oui mais inutile (pas de divergence à matérialiser) |
| **Préserve "bulle Phase 3b"** | ✅ Oui (commit de merge encadre les 22 commits) |
| **Pour/contre contexte** | + Visualisation DAG plus parlante avec `git log --graph`. − Crée un commit "Merge branch claude/stoic-hawking-2b36ed" sans valeur ajoutée. − Casse l'historique linéaire pour un seul utilisateur. |

### 6.3 E.C — Rebase + fast-forward

| Critère | Évaluation |
|---|---|
| **Applicable** | Inutile (rien à rebaser, main n'a pas avancé) |
| **Réécrit les SHA** | Oui mais pas de problème (pas de remote, pas de SHA pushés) |

### 6.4 E.D — Merge avec résolution manuelle

| Critère | Évaluation |
|---|---|
| **Applicable** | Pas nécessaire (pas de conflit commit-level) |
| **Procédure** | N/A — voir §7.1 pour la cleanup working tree pré-merge qui couvre tous les "conflits" working tree |

### 6.E.0 — Recommandation finale

**E.A (fast-forward direct) précédé d'un cleanup working tree main et complété par un tag annoté**.

Justification :
1. Pure fast-forward case (vérifié §4.2).
2. Repo perso, pas de remote, pas de coordination → simplicité prime.
3. La "bulle Phase 3b" est récupérable via un **tag annoté** `v0.3.0-phase-3b-complete` posé sur le HEAD post-merge — sans polluer le DAG avec un merge commit.
4. Les 22 commits ont des messages explicites qui portent leur sémantique (modules, ideas, refactors, docs).

```bash
# Stratégie retenue (commande à exécuter en session merge)
cd dev/trader-bot
git merge --ff-only claude/stoic-hawking-2b36ed
git tag -a v0.3.0-phase-3b-complete -m "Phase 3b complete — modules 1-10 + tooling/docs"
```

---

## 7. Plan séquencement opérations (§F)

⚠ **Aucune commande de cette section n'est exécutée dans la présente session.** Plan d'exécution pour la session merge à venir.

### 7.1 Phase 0 — Préflight session merge

```bash
# Cwd : dev/trader-bot (main worktree)
cd "C:/Users/tanvi/OneDrive/AI Projects/Trading Agent/dev/trader-bot"

# 0.a — Restaurer les 6 fichiers tracked deleted dans le working tree
git restore .env.example .gitignore CLAUDE.md IDEAS.md README.md pyproject.toml

# 0.b — Vérifier l'état clean post-restore (devrait montrer juste les untracked et settings.local.json)
git status

# 0.c — (optionnel) cleanup .claude/settings.local.json
#       Soit revert si Jean-Yves veut un clean slate :
#       git restore .claude/settings.local.json
#       Soit laisser (pas bloquant pour le merge fast-forward)
```

### 7.2 Phase F.1 — Préparer la branche stoic-hawking (commits docs)

Les docs untracked sont actuellement dans `dev/trader-bot/docs/...`. Il faut les **déplacer** vers le worktree stoic-hawking et committer là-bas.

```bash
# Cwd : dev/trader-bot/.claude/worktrees/stoic-hawking-2b36ed
cd "C:/Users/tanvi/OneDrive/AI Projects/Trading Agent/dev/trader-bot/.claude/worktrees/stoic-hawking-2b36ed"

# F.1.a — Copier les designs (TRACK_DESIGNS, 7 fichiers)
mkdir -p docs
cp ../../../docs/backtest_engine_design.md      docs/
cp ../../../docs/portfolio_engine_design.md     docs/
cp ../../../docs/q5_weekly_stairs_design.md     docs/
cp ../../../docs/q5_weekly_stairs_design_v1.2.md docs/
cp ../../../docs/reporting_design.md            docs/
cp ../../../docs/state_machine_design.md        docs/
cp ../../../docs/idea_validation_plan.md        docs/

git add docs/backtest_engine_design.md docs/portfolio_engine_design.md docs/q5_weekly_stairs_design.md docs/q5_weekly_stairs_design_v1.2.md docs/reporting_design.md docs/state_machine_design.md docs/idea_validation_plan.md

git commit -m "docs: import Phase 3b design documents

Apporte les 7 design docs Phase 3b construits par le stratège :
- backtest_engine_design.md
- portfolio_engine_design.md
- q5_weekly_stairs_design.md (v1.0)
- q5_weekly_stairs_design_v1.2.md (v1.2 finale)
- reporting_design.md
- state_machine_design.md
- idea_validation_plan.md

Ces docs étaient untracked dans le main repo working tree depuis
plusieurs sessions ; tracking décidé en pre-merge cleanup.

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>"

# F.1.b — Copier les briefs (TRACK_BRIEFS, 21 fichiers)
mkdir -p docs/briefs
cp ../../../docs/briefs/*.md docs/briefs/
git add docs/briefs/
git commit -m "docs: import Phase 3b module briefs

Apporte les 21 briefs de modules Phase 3b avec leurs versions v1.0 / v1.1 :
clock, corporate_actions, data_feeder, earnings, exit_engine,
levels_entry_max, order_engine, portfolio_engine, regimes,
state_machine, swing_lows, trade_log + hotfix exit_engine_q14.

Historique conceptuel complet pour chaque module. Tracking décidé en
pre-merge cleanup pour préserver le contexte de design.

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>"

# F.1.c — Copier les handoffs + go_nogo (TRACK_HANDOFFS + TRACK_OTHER, 10 fichiers)
cp ../../../docs/phase_3_handoff.md                          docs/
cp ../../../docs/phase_3b_handoff_intermediate_modules_1_5.md docs/
cp ../../../docs/phase_3b_module_7_round_1.md                docs/
cp ../../../docs/phase_3b_module_7_round_2.md                docs/
cp ../../../docs/phase_3b_module_7_round_3.md                docs/
cp ../../../docs/phase_3b_module_9_handoff.md                docs/
cp ../../../docs/phase_3b_module_10_handoff.md               docs/
cp ../../../docs/phase_3b_module_10_round_2.md               docs/
cp ../../../docs/phase_3b_tooling_dette.md                   docs/
cp ../../../docs/go_nogo_phase4.md                           docs/

git add docs/phase_3_handoff.md docs/phase_3b_handoff_intermediate_modules_1_5.md docs/phase_3b_module_7_round_1.md docs/phase_3b_module_7_round_2.md docs/phase_3b_module_7_round_3.md docs/phase_3b_module_9_handoff.md docs/phase_3b_module_10_handoff.md docs/phase_3b_module_10_round_2.md docs/phase_3b_tooling_dette.md docs/go_nogo_phase4.md
git commit -m "docs: import Phase 3b handoffs and phase transition

Apporte 9 handoffs cumulatifs + 1 go/no-go :
- phase_3_handoff.md (transition Phase 2→3)
- phase_3b_handoff_intermediate_modules_1_5.md (synthèse modules 1-5)
- phase_3b_module_7_round_{1,2,3}.md (rondes module 7)
- phase_3b_module_9_handoff.md, phase_3b_module_10_{handoff,round_2}.md
- phase_3b_tooling_dette.md
- go_nogo_phase4.md (transition Phase 3→4 attendue)

Synthèses cumulatives à conserver pour traçabilité décisionnelle.

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>"
```

### 7.3 Phase F.1.d — Patch .gitignore

```bash
# Toujours dans stoic-hawking worktree
cat >> .gitignore <<'EOF'

# Git worktrees nichés (managés par le harness Claude Code)
.claude/worktrees/
EOF

git add .gitignore
git commit -m "chore: ignore .claude/worktrees in gitignore

Les sous-worktrees créés par le harness Claude Code (sessions agent
parallèles) ne doivent jamais être trackés — ils contiennent leur
propre état Git.

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>"
```

### 7.4 Phase F.1.e — IDEAS.md (option I.D.δ retenue)

**Aucune action.** La version stoic-hawking 233 lignes (commit `9f3e425`) est utilisée telle quelle. Le renumbering IDEA-009→IDEA-020 + ré-ajouts IDEA-013…IDEA-021 sont à traiter dans une session dédiée post-merge.

### 7.5 Phase F.1.f — Validation finale stoic-hawking pre-merge

```bash
# Toujours dans stoic-hawking worktree
.venv/Scripts/python.exe -m pytest tests/ -q  # devrait montrer 528 passed
.venv/Scripts/python.exe -m pytest tests/ --cov=src --cov-report=term-missing | tail -5  # cumul ≥ 93.5%
.venv/Scripts/ruff.exe check src/ tests/  # propre
git log --oneline -10  # vérifier les 4 nouveaux commits docs/chore au-dessus de 2da18f0
git status  # devrait être clean (sauf .claude/settings.local.json)
```

⚠ **Note venv** : le worktree stoic-hawking n'a PAS de venv local actuellement. Si Jean-Yves veut tester depuis ce worktree, il devra créer un venv local (cf. workflow_phase_3b mémoire IDEA-008). Alternative recommandée : faire la validation depuis le main worktree **APRÈS** le merge (cf. §8 critères).

### 7.6 Phase F.2 — Fast-forward merge

```bash
# Cwd : main worktree
cd "C:/Users/tanvi/OneDrive/AI Projects/Trading Agent/dev/trader-bot"

# F.2.a — Vérifier l'état clean (post-§7.1)
git status  # devrait être propre côté tracked, untracked OK

# F.2.b — Supprimer les untracked docs déjà copiés sur stoic-hawking
rm docs/backtest_engine_design.md docs/portfolio_engine_design.md docs/q5_weekly_stairs_design.md docs/q5_weekly_stairs_design_v1.2.md docs/reporting_design.md docs/state_machine_design.md docs/idea_validation_plan.md
rm -rf docs/briefs/
rm docs/phase_3_handoff.md docs/phase_3b_handoff_intermediate_modules_1_5.md docs/phase_3b_module_7_round_1.md docs/phase_3b_module_7_round_2.md docs/phase_3b_module_7_round_3.md docs/phase_3b_module_9_handoff.md docs/phase_3b_module_10_handoff.md docs/phase_3b_module_10_round_2.md docs/phase_3b_tooling_dette.md docs/go_nogo_phase4.md

# F.2.c — Fast-forward
git merge --ff-only claude/stoic-hawking-2b36ed

# F.2.d — Tag annoté
git tag -a v0.3.0-phase-3b-complete -m "Phase 3b complete — modules 1-10 + tooling/docs

Cumul Phase 3b :
- 528 tests verts
- Coverage cumul 93.5 %, module 10 = 97.9 %
- IDEA-020 closed (probe non-reproductible 4 mai 2026)
- 22 commits Phase 3b + 4 commits docs import + 1 commit gitignore"

# F.2.e — Vérification
git log --oneline -5
git status
```

### 7.7 Phase F.3 — Cleanup post-merge

```bash
# F.3.a — Supprimer les branches obsolètes (pre-validation user)
# claude/tender-lehmann-ba15b0 = main → safe à supprimer
git worktree remove .claude/worktrees/tender-lehmann-ba15b0
git branch -d claude/tender-lehmann-ba15b0

# claude/confident-montalcini-3a1bee = ancêtre de stoic-hawking → safe
git worktree remove .claude/worktrees/confident-montalcini-3a1bee
git branch -d claude/confident-montalcini-3a1bee

# claude/stoic-hawking-2b36ed = mergée dans main → safe
git worktree remove .claude/worktrees/stoic-hawking-2b36ed
git branch -d claude/stoic-hawking-2b36ed

# F.3.b — Push vers remote
# (N/A — pas de remote configuré)

# F.3.c — Vérification finale
git worktree list  # devrait ne montrer que main
git branch -avv    # devrait ne montrer que main
git tag            # devrait inclure v0.3.0-phase-3b-complete
```

⚠ **Op destructive — confirmation user requise** : la suppression des branches `git branch -d` est destructive. Bien que `-d` (lowercase) refuse de supprimer une branche non-mergée, par sécurité je préfère que **Jean-Yves les exécute lui-même** côté terminal après validation de l'état post-merge. Cf. mémoire `git_destructive_ops_protocol`.

---

## 8. Plan validation post-merge (§G)

Toutes les commandes ci-dessous depuis `dev/trader-bot` (main worktree) après le merge :

| Critère | Commande | Résultat attendu |
|---|---|---|
| Tests verts | `.venv/Scripts/python.exe -m pytest tests/ -q` | 528 passed (+ ceux de F.1.f s'il y en a, sinon 528 strict) |
| Coverage cumul | `.venv/Scripts/python.exe -m pytest tests/ --cov=src --cov-report=term-missing \| tail -3` | TOTAL ≥ 93.5 % |
| Ruff propre | `.venv/Scripts/ruff.exe check src/ tests/` | "All checks passed!" |
| Git status | `git status` | clean (sauf éventuellement `.claude/settings.local.json` si pas reverté) |
| Editable install | `.venv/Scripts/python.exe -c "from trader_bot.backtest import clock; print(clock.__file__)"` | Path vers `dev/trader-bot/src/trader_bot/backtest/clock.py` (sur main, post-merge) |
| Modules production | `ls src/trader_bot/strategy/*.py src/trader_bot/backtest/*.py src/trader_bot/data/*.py \| sort` | Doit lister : config, corporate_actions, exit_engine, filters, levels, order_engine, pivot, portfolio_engine, regimes, score, state_machine, swing_lows, trade_log, types + clock, data_feeder + cache, calendars, earnings, indicators, providers, universe |
| Docs trackés | `git ls-tree -r HEAD --name-only \| grep "^docs/" \| wc -l` | ≥ 41 (3 docs originaux Phase 1-2 + 7 designs + 21 briefs + 9 handoffs + 1 go/no-go + 2 docs/probes) |
| Tag présent | `git tag` | inclut `v0.3.0-phase-3b-complete` |
| HEAD attendu | `git rev-parse HEAD` | la sha du dernier commit gitignore (commit 4 de F.1) |

---

## 9. Plan rollback (§H)

### 9.1 Pendant phase F.1 (avant merge)

Si quelque chose tourne mal pendant la prep stoic-hawking :

```bash
# Annule les commits non-pushés (4 commits docs/chore max)
cd .claude/worktrees/stoic-hawking-2b36ed
git reset --hard 2da18f0  # retour à l'état post-typo-fix (avant cette session merge)

# Restaurer les fichiers untracked dans main repo si besoin
# (les files copiés sont toujours dans dev/trader-bot/docs/ — rien à restaurer)
```

### 9.2 Pendant fast-forward (F.2.c)

```bash
# Si --ff-only échoue, git refuse simplement (état inchangé). Investiguer le diff puis retry.
# Pas de rollback nécessaire — opération atomique.
```

### 9.3 Post fast-forward réussi

```bash
# Annuler le fast-forward
cd dev/trader-bot
git reset --hard ORIG_HEAD  # ou explicite : git reset --hard 221380c

# Si tag déjà posé
git tag -d v0.3.0-phase-3b-complete

# stoic-hawking reste intact (les 4 nouveaux commits sont sur la branche, mais main revient à 221380c)
```

### 9.4 Rebase qui échoue (n/a — pas utilisé)

```bash
git rebase --abort  # restaure l'état pré-rebase
```

### 9.5 Restaurer une branche supprimée par erreur

```bash
git reflog --all | grep <branchname>
git checkout -b <branchname> <sha-from-reflog>
```

### 9.6 État de référence pré-merge (ground truth)

| Branche | sha pré-merge |
|---|---|
| `main` | `221380c` |
| `claude/stoic-hawking-2b36ed` | `2da18f0` |
| `claude/confident-montalcini-3a1bee` | `e987767` |
| `claude/tender-lehmann-ba15b0` | `221380c` |

Ces 4 sha sont les ancres de rollback. Les noter avant exécution.

---

## 10. Items à arbitrer avant exécution

### 10.1 Décisions stratège attendues

1. **§5.2 — Option I.D.δ pour IDEAS.md** : confirmer accept de la perte de la version 367 lignes (renumbering + IDEA-013…IDEA-021 perdus, à refaire dans session future) OU demande de tentative de récupération via reflog/loose objects approfondi (pas optimiste mais possible).
2. **§2.3 — Option β pour découpage commits docs** : confirmer 3 commits par catégorie (designs / briefs / handoffs) plutôt que 1 fourre-tout (α) ou 14 par module (γ).
3. **§2.2 — Classification UNCLEAR** : confirmer ou ajuster :
   - `phase_3b_tooling_dette.md` → handoff ou design ?
   - `q5_weekly_stairs_design.md` (v1.0) tracker en plus de v1.2 finale ?
4. **§6.E.0 — Stratégie merge E.A** : confirmer fast-forward direct + tag plutôt que `--no-ff`.
5. **§7.7 — Cleanup branches** : confirmer suppression des 3 branches claude/* après merge (avec ops destructives faites par Jean-Yves côté terminal).
6. **§1.3 / §7.1.c — `.claude/settings.local.json`** : revert ou laisser dirty ? Pas bloquant mais cosmétique.
7. **§3.3 — Remote** : pas de remote configuré. Confirmer que c'est intentionnel pour cette phase.

### 10.2 Décisions Jean-Yves attendues

- Tag annoté `v0.3.0-phase-3b-complete` : message OK (cf. §7.6) ou personnalisation ?
- Les ops destructives `git branch -d` et `git worktree remove` du §7.7 — qui les exécute ? (ma reco : Jean-Yves côté terminal après validation post-merge)
- ⚠ Le DOSSIER PHYSIQUE `dev/trader-bot.worktrees/idea-020-probe/` (jetable, hors Git) reste sur disque. Suppression filesystem à arbitrer en dehors de cette session merge — sans urgence.

### 10.3 Items remontés mais hors scope merge

- ⚠ Working tree main corrompu (§1.3) — origine inconnue (sync OneDrive ? action manuelle ?). À investiguer pour éviter la récidive future. Pas bloquant pour le merge (résolu par `git restore`).
- 🔍 Récupération éventuelle des 18000+ lignes d'untracked docs : aucun risque de perte (tous sur disque, prêts à committer §7.2).
- 🔍 Le `.coverage` qui était présent dans le main repo a aussi disparu ; sans importance (artefact runtime).

---

## 11. Synthèse pour validation

**État pré-merge (vérifié 2026-05-04 22:07)** :
- ✅ stoic-hawking à `2da18f0` avec typo fix (commit dédié §0.2)
- ✅ Probe worktree retiré côté Git
- ⚠ Working tree main : 6 fichiers tracked supprimés (recoverable via `git restore`)
- ⚠ IDEAS.md 367 lignes : perdue (option I.D.δ retenue)
- ✅ Pas de remote, pas de divergence main, pure fast-forward case

**Plan d'exécution proposé (~3h)** :
1. Pre-flight session merge — restore tracked files (§7.1)
2. Apporter 4 commits docs/chore sur stoic-hawking (§7.2-7.3)
3. Validation pre-merge stoic-hawking (§7.5)
4. Fast-forward merge + tag (§7.6)
5. Validation post-merge sur main (§8)
6. Cleanup branches (Jean-Yves) (§7.7)

**Estimation finale post-merge** :
- HEAD main : 27 commits ahead of `221380c` (22 phase 3b + 4 docs imports + 1 gitignore)
- Tag : `v0.3.0-phase-3b-complete`
- Branches restantes : `main` uniquement
- Worktree restant : `dev/trader-bot/` (main) uniquement (+ probe filesystem inerte à nettoyer hors session)

⏸ **Plan en attente de validation stratège + Jean-Yves avant exécution.**

---

*Rapport produit en session merge analyse, sans aucune opération git destructive ni merge effectif. Conforme aux contraintes : 1 commit pré-flight (typo fix `2da18f0`) + 1 commit pour ce rapport.*
