# Migration GitHub — Pre-Flight Audit (Étape 1/7)

**Date** : 2026-05-09
**Working copy** : `C:\Users\tanvi\Downloads\Trading Agent\dev\trader-bot\`
**Branch HEAD au moment de l'audit** : `main` (`221380c`)
**Mode** : lecture seule, aucune mutation Git
**Auteur** : agent Phase 3b
**Référence plan** : `docs/migration_github_plan.md` §3.1

> Ce rapport ne sera pas committé maintenant. Il sera intégré au repo lors de l'Étape 6 (catégorie C3 ou C4 du découpage commits).

---

## §0. Vérification intégrité 7 fichiers récupérés OneDrive cloud

| Fichier | Taille | Lignes | mtime | Statut intégrité |
|---|---:|---:|---|---|
| `CLAUDE.md` | 9 233 B | 192 | 2026-05-06 06:02 | ✅ présent, lisible |
| `IDEAS.md` | 26 425 B | 386 | 2026-05-06 08:14 | ✅ présent, **18 entrées IDEA-***, IDEA-020 fermée |
| `README.md` | 5 160 B | 154 | 2026-05-06 06:02 | ✅ présent, lisible |
| `pyproject.toml` | 2 528 B | 106 | 2026-05-06 06:02 | ✅ présent, lisible |
| `.gitignore` | 576 B | 54 | 2026-05-06 06:02 | ✅ présent (cf §2 audit détaillé) |
| `.env.example` | 599 B | 25 | 2026-05-06 06:02 | ✅ placeholders uniquement (cf §3) |
| `.coverage` | 53 248 B | — (SQLite 3.x) | 2026-05-06 06:02 | ✅ présent, format SQLite valide, **gitignored** |

**IDEAS.md — entrées IDEA-* détectées (18)** :
IDEA-001, 002, 004, 005, 006, 007, 010, 011, 012, 013, 014, 015, 016, 017, 018, 019, 020, 021.
- IDEA-020 statut : `Closed — non-reproductible (4 mai 2026)` ✅
- Note : IDEA-005 apparaît à un index différent vs version git (`git diff IDEAS.md` montre +245/-17, principalement réordonnancement de la section IDEA-005). Aucune perte de contenu — diff additif net.

**Conclusion §0** : les 7 fichiers récupérés sont intègres et conformes aux attentes du brief. ✅

---

## §1. Inventaire fichiers — classification TRACK / IGNORE / SECRET / UNCLEAR

Working copy total : 59 fichiers tracked Git + arborescence untracked / ignored.

### §1.1 Fichiers déjà tracked par Git (59) → TRACK confirmé

| Catégorie | Fichiers | Verdict |
|---|---|---|
| Racine docs/config | `CLAUDE.md`, `IDEAS.md`, `README.md`, `.env.example`, `.gitignore`, `pyproject.toml` | TRACK ✅ |
| Settings Claude Code | `.claude/settings.json`, `.claude/settings.local.json` | TRACK ⚠ (cf UNCLEAR-A) |
| Configs YAML | `configs/macro_calendar.yaml`, `configs/strategy_shl_us_v1.1.yaml`, `configs/universe_sp500_nasdaq100.yaml` | TRACK ✅ |
| Designs Phase 1-2 | `docs/architecture.md`, `docs/phase_2_close.md`, `docs/pivot_detection_design.md` | TRACK ✅ |
| Scripts | `scripts/build_pivot_fixtures.py`, `scripts/refresh_macro_calendar.py`, `scripts/refresh_universe.py` | TRACK ✅ |
| Code source `src/trader_bot/` | 18 fichiers .py (cli, data/, strategy/, utils/) | TRACK ✅ |
| Tests | `tests/conftest.py`, `tests/__init__.py`, `tests/data/*.py` (5 fichiers), 1 fixture parquet README + 9 .parquet sous `tests/fixtures/pivot/` | TRACK ✅ (parquet whitelistés explicitement dans .gitignore) |

### §1.2 Fichiers untracked à intégrer (TRACK candidats) — docs Phase 3b

19 fichiers à la racine `docs/` + 21 fichiers dans `docs/briefs/` = **40 fichiers** untracked en attente d'intégration. Détail dans §4 (découpage commits).

→ Tous classifiés **TRACK** sauf si exclusion explicite ci-dessous.

### §1.3 IGNORE — déjà couvert par .gitignore actuel

| Pattern / chemin | Présent | Couvert par .gitignore | Verdict |
|---|---|---|---|
| `.venv/` (375 MB) | oui | `.venv/` ligne 12 | IGNORE ✅ |
| `cache/` (82 KB, contenu OHLCV) | oui (sous-dir `ohlcv/`) | `cache/` ligne 39 | IGNORE ✅ |
| `.pytest_cache/` (20 KB) | oui | ligne 28 | IGNORE ✅ |
| `.ruff_cache/` (24 KB) | oui | ligne 36 | IGNORE ✅ |
| `.coverage` (52 KB SQLite) | oui | ligne 32 | IGNORE ✅ |
| `__pycache__/` divers | oui | ligne 2 | IGNORE ✅ |
| `*.parquet` hors `tests/fixtures/` | non en racine | whitelist explicite ligne 47-49 | IGNORE ✅ |

### §1.4 IGNORE manquant — patterns à ajouter (cf §2 diff)

| Chemin | Taille / contenu | Verdict | Action |
|---|---|---|---|
| `.claude/worktrees/` | **5.3 MB**, 333 fichiers cumulés (snapshots stale des 3 worktrees OneDrive disparus) | IGNORE 🔴 **manquant** | ajout .gitignore Étape 4 |
| `dev/trader-bot.worktrees/` | absent du working copy actuel | IGNORE défensif | ajout .gitignore Étape 4 (si réutilisé) |
| `data/` (autre que `data/runtime/` déjà couvert) | non présent | — | ras |

### §1.5 SECRET — protection absolue (NE PAS pousser)

**Aucun fichier secret détecté dans le working copy** (cf §3 audit secrets exhaustif).

| Fichier candidat | Présent | Statut |
|---|---|---|
| `.env` (réel, non `.example`) | ❌ absent | OK |
| `*.pem` | ❌ absent | OK |
| `*.key` | ❌ absent | OK |
| `*.pfx` | ❌ absent | OK |
| `id_rsa*` | ❌ absent | OK |
| Tokens API hardcodés | ❌ aucun match | OK |

### §1.6 UNCLEAR — arbitrages stratège

| Réf | Item | Question stratège |
|---|---|---|
| **UNCLEAR-A** | `.claude/settings.local.json` est tracked Git | Convention Claude Code : `settings.local.json` est typiquement le fichier d'override local par utilisateur, NON tracké. Or il est commité depuis `0ccef62`. Risque modeste : il contient uniquement des permissions (Skill update-config, git init *, git config *), pas de secrets. Décision : (a) garder tracked tel quel — pragmatique, (b) untrack via `git rm --cached` Étape 4, (c) déplacer son contenu vers `settings.json` puis untrack. Recommandation agent : option (a) — pas bloquant pour push initial. |
| **UNCLEAR-B** | `.coverage` SQLite contient des paths absolus avec `tanvi/Downloads/Trading Agent/...` | Non-secret strict, mais info sur l'environnement local. **Déjà gitignored donc non poussé** → no-op. Mention pour transparence. |
| **UNCLEAR-C** | Worktree snapshots `.claude/worktrees/{stoic,confident,tender}/` contiennent des fichiers non-présents sur main : `docs/coverage_tooling_setup.md`, `docs/probes/idea_020_probe_report.md`, `docs/probes/merge_phase_3b_to_main_plan.md` | Ces fichiers sont déjà commités sur la branche `claude/stoic-hawking-2b36ed` (commits `a04427a`, `1c65f02`). À l'Étape 5 (merge stoic→main) ils arriveront automatiquement. Pas besoin de récupération manuelle. |
| **UNCLEAR-D** | Working copy main : `IDEAS.md` montre `git diff` non-trivial (+245/-17) avec la version commitée à `221380c` | C'est la version récupérée OneDrive cloud (386 lignes, 18 entrées dont IDEA-020 fermée). À reprendre lors de la session merge Étape 5 (commits déjà sur stoic-hawking : `9f3e425` close IDEA-009, `a04427a` close IDEA-020). Décision : ne PAS commit ici — laisser la merge stoic→main résoudre. |

---

## §2. Audit `.gitignore` — état actuel + diff proposé

### §2.1 Couverture actuelle vs liste brief

| Pattern brief | Couvert ? | Ligne |
|---|---|---|
| `.venv/` | ✅ | 12 |
| `__pycache__/` | ✅ | 2 |
| `*.pyc` | ✅ (`*.py[cod]`) | 3 |
| `.coverage` | ✅ | 32 |
| `htmlcov/` | ✅ | 34 |
| `cache/` | ✅ | 39 |
| `*.parquet` (avec whitelist `tests/fixtures/`) | ✅ | 47-49 |
| `.pytest_cache/` | ✅ | 28 |
| `.ruff_cache/` | ✅ | 36 |
| `.mypy_cache/` | ✅ | 35 |
| `.claude/worktrees/` | 🔴 **manquant** | — |
| `dev/trader-bot.worktrees/` | 🔴 **manquant** | — |
| `*.log` | ✅ | 43 |
| `.env` (réel) | ✅ | 18 |

### §2.2 Diff proposé (à appliquer Étape 4, pas maintenant)

```diff
--- a/.gitignore
+++ b/.gitignore
@@ -22,6 +22,11 @@
 *.swo
 .DS_Store

+# Claude Code worktrees (filesystem leftovers from disaster-recovery)
+.claude/worktrees/
+# Legacy worktree path (reserve for any future reuse)
+dev/trader-bot.worktrees/
+
 # Testing & coverage
 .pytest_cache/
 .coverage
```

**Justification** :
- `.claude/worktrees/` : 5.3 MB de snapshots des 3 worktrees OneDrive aujourd'hui prunables côté Git (cf §6) mais physiquement présents dans Downloads. Sans cette ligne, un futur `git add .` pollue le repo de 333 fichiers. Pattern défensif obligatoire.
- `dev/trader-bot.worktrees/` : non présent actuellement, mais référencé dans le plan Étape 6 et CLAUDE.md → ligne défensive pour usages futurs.
- Pas d'autre patch nécessaire — `.gitignore` actuel couvre tout le reste.

---

## §3. Audit secrets — verdict GO/NO-GO sécurité

### §3.1 Recherche fichiers sensibles (find)

| Pattern | Résultat |
|---|---|
| `.env` (sans `.example`) hors `.venv` | **0 hit** ✅ |
| `*.pem` | **0 hit** ✅ |
| `*.key` | **0 hit** ✅ |
| `*.pfx` | **0 hit** ✅ |
| `id_rsa*` | **0 hit** ✅ |

### §3.2 Grep récursif patterns suspects

Commande : `grep -rIE "(API_KEY|SECRET|TOKEN|PASSWORD|ACCESS_KEY|BEARER|PRIVATE KEY|BEGIN RSA|BEGIN OPENSSH|sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,})"` sur `*.md`, `*.py`, `*.yaml`, `*.yml`, `*.toml`, `*.json`, `*.cfg`, `*.ini`, `*.txt`, en excluant `.venv`, `.git`, `__pycache__`, caches.

**Résultat** : 3 hits, **tous bénins** :
- `docs/migration_github_plan.md` × 3 — auto-mention des patterns dans le plan d'audit lui-même (méta).

Aucune chaîne `sk-...`, `ghp_...`, `BEGIN RSA PRIVATE KEY`, ou clef en dur.

Grep complémentaire ciblé sur `configs/`, `scripts/`, `src/` : **0 hit**.

### §3.3 `.env.example` — inspection placeholders

Contenu : 25 lignes, sections `Logging`, `Local storage`, `Phase 4 (commenté)`, `Phase 5 (commenté)`. Toutes les variables Phase 4/5 sont **commentées** (`# IBKR_HOST=...`). `LOG_LEVEL=INFO`, `CACHE_DIR=./cache`, `DATA_DIR=./data` ne sont pas des secrets. ✅

### §3.4 `.coverage` SQLite — leak de paths

Format SQLite 3.x. Contient des paths absolus du working copy (paths sous `C:\Users\tanvi\Downloads\Trading Agent\...`). **Non secret strictement** (rien ne révèle de credentials), mais info environnement local. **Déjà gitignored** (`/.gitignore:32`) → ne sera jamais poussé. No-op.

### §3.5 Verdict sécurité

**🟢 GO sécurité pour push initial.**
- 0 fichier secret réel.
- 0 token / clef en dur dans le code ou la doc.
- `.env.example` propre (placeholders).
- `.coverage` non poussé (gitignored).
- Aucune intervention required avant Étape 6.

---

## §4. Untracked docs sur `main` — inventaire + découpage commits

### §4.1 Inventaire complet (40 fichiers)

#### Designs (`docs/*_design.md` + plans) — 7 fichiers

| Fichier | Taille |
|---|---:|
| `docs/backtest_engine_design.md` | 20 211 B |
| `docs/idea_validation_plan.md` | 10 679 B |
| `docs/portfolio_engine_design.md` | 19 118 B |
| `docs/q5_weekly_stairs_design.md` | 30 021 B |
| `docs/q5_weekly_stairs_design_v1.2.md` | 32 313 B |
| `docs/reporting_design.md` | 15 883 B |
| `docs/state_machine_design.md` | 24 198 B |

#### Briefs (`docs/briefs/*`) — 21 fichiers

| Fichier | Taille |
|---|---:|
| `brief_clock_v1_0.md` | 21 137 B |
| `brief_clock_v1_1.md` | 19 553 B |
| `brief_corporate_actions.md` | 44 340 B |
| `brief_corporate_actions_v1_1.md` | 24 022 B |
| `brief_data_feeder_v1_0.md` | 36 992 B |
| `brief_data_feeder_v1_1.md` | 25 393 B |
| `brief_earnings.md` | 26 662 B |
| `brief_earnings_v1_1.md` | 25 246 B |
| `brief_exit_engine.md` | 28 193 B |
| `brief_exit_engine_hotfix_q14.md` | 7 283 B |
| `brief_levels_entry_max.md` | 8 283 B |
| `brief_order_engine.md` | 23 679 B |
| `brief_portfolio_engine_v1_0.md` | 49 531 B |
| `brief_portfolio_engine_v1_1.md` | 19 585 B |
| `brief_regimes.md` | 13 878 B |
| `brief_regimes_v1.1.md` | 15 006 B |
| `brief_regimes_v1.2.md` | 21 037 B |
| `brief_state_machine.md` | 22 405 B |
| `brief_swing_lows.md` | 12 432 B |
| `brief_trade_log.md` | 52 632 B |
| `brief_trade_log_v1_1.md` | 37 814 B |

#### Handoffs + go/no-go — 11 fichiers

| Fichier | Taille |
|---|---:|
| `docs/go_nogo_phase4.md` | 10 792 B |
| `docs/phase_3_handoff.md` | 20 621 B |
| `docs/phase_3b_handoff_intermediate_modules_1_5.md` | 9 166 B |
| `docs/phase_3b_module_10_handoff.md` | 14 731 B |
| `docs/phase_3b_module_10_round_2.md` | 36 016 B |
| `docs/phase_3b_module_7_round_1.md` | 7 465 B |
| `docs/phase_3b_module_7_round_2.md` | 30 660 B |
| `docs/phase_3b_module_7_round_3.md` | 17 175 B |
| `docs/phase_3b_module_9_handoff.md` | 18 424 B |
| `docs/phase_3b_session_handoff_2026-05-05.md` | 12 890 B |
| `docs/phase_3b_tooling_dette.md` | 5 774 B |

#### Migration meta — 1 fichier (+ ce rapport = 2 à terme)

| Fichier | Taille |
|---|---:|
| `docs/migration_github_plan.md` | 22 904 B |
| `docs/probes/migration_github_audit.md` (ce rapport) | TBD |

### §4.2 Découpage commits proposé — alignement avec option β du plan §A.3

**Conformité option β** : 4 commits cohérents.

| Commit | Contenu | # fichiers | Taille cumulée |
|---|---|---:|---:|
| **C1** — `docs: add Phase 3b design documents` | les 7 designs ci-dessus | 7 | ~152 KB |
| **C2** — `docs: add Phase 3b briefs (modules 1-10)` | les 21 briefs `docs/briefs/*` | 21 | ~579 KB |
| **C3** — `docs: add Phase 3b handoffs + go/no-go Phase 4` | les 11 handoffs + go/no-go + ce rapport d'audit | 12 | ~196 KB |
| **C4** — `chore: gitignore worktree leftovers + migration plan` | patch `.gitignore` (cf §2.2) + `docs/migration_github_plan.md` | 2 (1 modif + 1 add) | ~23 KB |

**Écart vs brief** : brief mentionnait C3 ≈ 10 fichiers. Mon décompte donne 11 handoffs (+1 audit Étape 1 = 12 si inclus). Écart non significatif. Recommandation : intégrer ce rapport dans **C3** (le rapport est de nature « process / handoff »).

**Variante stratège possible** : si le stratège préfère un commit dédié pour la doc migration, C4 peut devenir `chore: gitignore worktree leftovers` (1 fichier modif) + `C5 docs: add migration plan + audit` (2 add). → 5 commits au lieu de 4. À arbitrer.

### §4.3 Ordre commits

Ordre recommandé : **C1 → C2 → C3 → C4** (designs d'abord, briefs qui les référencent, handoffs qui référencent designs+briefs, puis chore .gitignore + meta migration).

Justification : aucun commit ne dépend d'un précédent côté code (tous markdown), mais l'ordre logique de lecture suit l'ordre de production Phase 3b.

---

## §5. Branches `claude/*` — statut et recommandations

### §5.1 `claude/stoic-hawking-2b36ed` — branche active Phase 3b

| Métrique | Valeur |
|---|---|
| Tip | `9cb48f3 process: add stratège engagement #6 (coverage report per module)` |
| Ahead/behind main | **21 ahead, 0 behind** |
| Worktree Git | `prunable` (chemin OneDrive disparu) |
| Recommandation | **CONSERVER**. C'est la branche qui porte les 21 commits Phase 3b modules 1-10 + IDEA-020/IDEA-009 + engagement #6. À merger vers main lors de l'Étape 5 (post-création repo, pré-push GitHub) OU à pousser telle quelle puis PR depuis GitHub. |

**Note discrepancy** : le brief ouvrant l'audit annonce **24 commits ahead**, je compte **21**. Vérifié 3 méthodes (`git rev-list --count`, `git log --oneline main..stoic | wc -l`, comparaison à la liste fournie dans le brief). 21 est correct au moment de l'audit. L'écart vient probablement de la rédaction du brief avant les 3 derniers commits. **Non bloquant** — chiffre correct dans le rapport, à confirmer côté stratège.

Liste exhaustive des 21 commits sur stoic au-dessus de main :
```
9cb48f3 process: add stratège engagement #6 (coverage report per module)
9f3e425 docs: close IDEA-009 in IDEAS.md (non-reproductible)
a04427a docs: add coverage tooling setup reference (closes IDEA-020)
1c65f02 docs: add IDEA-020 probe report
07c1640 Phase 3b: backtest/clock.py + data_feeder.py — module 10
8509e5f Phase 3b: portfolio_engine.py — module 9
4fde0e2 Phase 3b: refactor IDEA-012 → SCREAMING_SNAKE_CASE
3c8f387 Phase 3b: trade_log.py — module 8
aeb5213 Phase 3b: corporate_actions.py — module 7
1ec7da3 Phase 3b: data/earnings.py — earnings calendar (FAIL-CLOSED)
3456d0e docs: open IDEA-009 (coverage tooling — Py3.12/Win)
157185a Phase 3b: order_engine.py — module 6
e987767 Phase 3b: exit_engine hotfix EXE-Q14 — align on official brief structure
0d45e8d Phase 3b: exit_engine hotfix EXE-Q14 — gap-down P4 exits at open
072c777 Phase 3b: exit_engine.py — P4 orchestrator
97cae7d Phase 3b: state_machine.py — P0-P3 phases
ac8d092 Phase 3b: regimes.py — P4 regime detection v1.2
692ff01 Phase 3b: swing_lows.py — validated swing low detection
a536c80 Phase 3b: tests/levels — lock WARNING-not-DEBUG contract
fe81328 Phase 3b: levels.py — add entry_max computation
2ca8bc7 Phase 3b: levels.py — remove stop-limit entry_max (dead code)
```

### §5.2 `claude/confident-montalcini-3a1bee` — branche hotfix exit_engine

| Métrique | Valeur |
|---|---|
| Tip | `e987767 Phase 3b: exit_engine hotfix EXE-Q14 — align on official brief structure` |
| Ahead/behind main | **9 ahead, 0 behind** |
| Relation à stoic | `git merge-base claude/confident-montalcini-3a1bee claude/stoic-hawking-2b36ed = e987767` (= **tip de confident**) → **fully merged dans stoic** |
| Worktree Git | `prunable` (chemin OneDrive disparu) |
| Recommandation | **CLEANUP SAFE après merge stoic→main**. Tous ses 9 commits sont déjà inclus dans stoic. À supprimer en Étape 4 ou immédiatement après confirmation merge stoic réussi (`git branch -D claude/confident-montalcini-3a1bee`, opération côté stratège terminal cf MEMORY destructive ops protocol). |

### §5.3 `claude/tender-lehmann-ba15b0` — orpheline

| Métrique | Valeur |
|---|---|
| Tip | `221380c Phase 2 — close document for handoff` (= identique à `main`) |
| Ahead/behind main | **0 ahead, 0 behind** |
| Worktree Git | `prunable` (chemin OneDrive disparu) |
| Recommandation | **CLEANUP SAFE immédiat**. Aucun commit unique. Pure bookmark résiduel sans valeur. À supprimer Étape 4 (`git branch -D claude/tender-lehmann-ba15b0`, terminal stratège). |

### §5.4 Synthèse branches

| Branche | Action recommandée | Étape |
|---|---|---|
| `main` | Conserver, recevoir merges | — |
| `claude/stoic-hawking-2b36ed` | **Conserver** ; merger vers main avant push GitHub | Étape 5 |
| `claude/confident-montalcini-3a1bee` | **Supprimer** après confirmation merge stoic | Étape 4 ou post-Étape 5 |
| `claude/tender-lehmann-ba15b0` | **Supprimer** immédiatement | Étape 4 |

---

## §6. Worktrees résiduels — état et recommandations

### §6.1 `git worktree list` actuel

```
C:/Users/tanvi/Downloads/Trading Agent/dev/trader-bot                                          [main]                              ← working copy actif
C:/Users/tanvi/OneDrive/.../worktrees/confident-montalcini-3a1bee  [claude/confident-montalcini-3a1bee]  prunable
C:/Users/tanvi/OneDrive/.../worktrees/stoic-hawking-2b36ed         [claude/stoic-hawking-2b36ed]         prunable
C:/Users/tanvi/OneDrive/.../worktrees/tender-lehmann-ba15b0        [claude/tender-lehmann-ba15b0]        prunable
```

→ Les 3 worktrees Git sont **marqués `prunable`** : leur chemin filesystem (OneDrive) n'existe plus suite au sinistre Files On-Demand du 5 mai. Côté Git interne, `git worktree prune` les retirera proprement (Étape 4).

### §6.2 Filesystem `.claude/worktrees/` dans Downloads

| Sous-dossier | Taille | # fichiers | Origine |
|---|---:|---:|---|
| `.claude/worktrees/stoic-hawking-2b36ed/` | 2.9 MB | 155 | snapshot working tree de stoic (CLAUDE.md, configs, src, tests, .pytest_cache, .ruff_cache, fixtures parquet, +`docs/coverage_tooling_setup.md`, +`docs/probes/idea_020_probe_report.md`, +`docs/probes/merge_phase_3b_to_main_plan.md`) |
| `.claude/worktrees/confident-montalcini-3a1bee/` | 1.9 MB | 118 | snapshot working tree de confident (sans backtest/) |
| `.claude/worktrees/tender-lehmann-ba15b0/` | 568 KB | 60 | snapshot working tree main (Phase 2 close) |
| **Total** | **5.3 MB** | **333** | leftovers post-récupération OneDrive |

→ Ces dossiers sont des **copies filesystem** rapatriées avec le working copy depuis OneDrive. Ils ne servent plus à rien (les worktrees Git correspondants sont prunables, et le contenu unique éventuel — coverage_tooling_setup.md, idea_020_probe_report.md, merge_phase_3b_to_main_plan.md — est déjà commité dans la branche `claude/stoic-hawking-2b36ed` via les commits `a04427a` et `1c65f02`).

### §6.3 Recommandations

| Action | Étape | Détail |
|---|---|---|
| `git worktree prune` (Git interne) | 4 | Nettoie les 3 entrées `prunable` dans `.git/worktrees/`. Opération non destructive côté filesystem. |
| Ajouter `.claude/worktrees/` au `.gitignore` | 4 | Cf §2.2. **Obligatoire** pour empêcher pollution accidentelle du push GitHub. |
| Supprimer filesystem `.claude/worktrees/{stoic,confident,tender}/` | 4 (optionnel) | Récupère 5.3 MB locaux. **Recommandation agent** : faire la suppression filesystem côté terminal stratège (cf MEMORY destructive ops protocol) APRÈS confirmation que les fichiers `coverage_tooling_setup.md`, `idea_020_probe_report.md`, `merge_phase_3b_to_main_plan.md` arrivent bien sur main via merge stoic. À défaut, `.gitignore` seul suffit pour la sécurité du push (les dossiers ne seront jamais commités), au prix de 5.3 MB filesystem permanents. |

---

## §7. Synthèse, risques résiduels, verdict GO/NO-GO Étape 2

### §7.1 Résumé exécutif

| Domaine | État | Verdict |
|---|---|---|
| Intégrité 7 fichiers récupérés OneDrive | ✅ tous lisibles, IDEA-020 fermée présente | GO |
| Inventaire fichiers tracked | ✅ 59 fichiers, classification claire | GO |
| Inventaire fichiers untracked à intégrer | ✅ 40 docs Phase 3b inventoriés, découpage 4 commits validé | GO |
| Audit `.gitignore` | ⚠ 1 patch nécessaire (`.claude/worktrees/`) | GO sous condition patch Étape 4 |
| Audit secrets | 🟢 0 fichier sensible, 0 token hardcodé | GO |
| Branches `claude/*` | ✅ stoic à merger, confident & tender à supprimer | GO |
| Worktrees résiduels | ⚠ 3 prunables côté Git + 5.3 MB filesystem | GO sous condition prune + gitignore Étape 4 |

### §7.2 Risques résiduels

| ID | Risque | Sévérité | Mitigation |
|---|---|---|---|
| **R1** | Sans patch `.gitignore`, un `git add .` Étape 6 pousse 5.3 MB de snapshots stale | 🔴 haute | Patch `.gitignore` Étape 4 (cf §2.2) — **bloquant pour Étape 6** |
| **R2** | Le merge stoic→main Étape 5 est non-trivial (working tree main modifié par récupération OneDrive : `IDEAS.md` diff 245/-17, 7 fichiers récupérés) | 🟡 moyenne | Session merge dédiée Étape 5 avec checklist détaillée, conflits attendus sur IDEAS.md uniquement (résolus au profit de la version récupérée 386 lignes) |
| **R3** | `.claude/settings.local.json` tracké atypique (UNCLEAR-A) | 🟢 faible | Pas bloquant ; arbitrage stratège pour décider untrack ou pas (Étape 4) |
| **R4** | Le brief mentionne 24 commits stoic ahead, l'audit en compte 21 | 🟢 faible | Discrepancy probablement due à rédaction antérieure ; chiffre correct = 21 ; à confirmer stratège |
| **R5** | Suppression filesystem `.claude/worktrees/{stoic,confident,tender}/` est destructive | 🟡 moyenne | Reportée à Étape 4 côté terminal stratège (MEMORY destructive ops protocol) ; alternative : `.gitignore` seul (sans suppression filesystem) |

Aucun risque rouge irrémédiable. Tous mitigés par les actions Étapes 4-5.

### §7.3 Points UNCLEAR à arbitrer stratège

| Réf | Question | Recommandation agent |
|---|---|---|
| UNCLEAR-A | Garder `.claude/settings.local.json` tracké ? | Garder tel quel (no-op). Pas bloquant. |
| UNCLEAR-B | `.coverage` paths leak | No-op (gitignored). Mention transparence. |
| UNCLEAR-C | Récupérer manuellement `coverage_tooling_setup.md`, `idea_020_probe_report.md`, `merge_phase_3b_to_main_plan.md` depuis snapshots ? | Non — ils arriveront via merge stoic→main Étape 5. |
| UNCLEAR-D | Que faire du diff `IDEAS.md` working tree ? | Laisser en l'état ; résolu par session merge Étape 5 (la version récupérée gagne). |
| UNCLEAR-E | C4 — un seul commit `.gitignore + migration plan` ou splitter en C4/C5 ? | C4 unifié (4 commits total). Variante 5 commits acceptable si stratège préfère. |
| UNCLEAR-F | Audit Étape 1 → C3 ou C4 ? | C3 (handoffs + process), nature du document = process meta. |

### §7.4 Verdict GO/NO-GO Étape 2

**🟢 GO Étape 2** sous réserve :
1. ✅ Intégrité fichiers OneDrive validée — pas d'action.
2. ✅ Sécurité secrets validée — pas d'action.
3. ⏳ Patch `.gitignore` (`.claude/worktrees/` + `dev/trader-bot.worktrees/`) à appliquer Étape 4.
4. ⏳ Cleanup branches `confident` et `tender` à exécuter Étape 4 (terminal stratège).
5. ⏳ `git worktree prune` à exécuter Étape 4.
6. ⏳ Décision stratège sur 6 points UNCLEAR (§7.3) — aucun bloquant pour Étape 2.

L'**Étape 2** (création repo GitHub privé `JYATQUET/trader-bot`, côté Jean-Yves via UI GitHub) peut démarrer immédiatement. Aucune intervention agent nécessaire avant Étape 3 (config remote local).

---

## §8. STOP POINT

Audit pre-flight terminé. Agent en attente review stratège.

Engagements check :
- **Engagement #6 (coverage report)** : N/A — pas de code livré, pas de modules production touchés.
- **Engagement #4-bis (cohérence brief↔code)** : N/A — brief décrit un audit, pas une implémentation. Aucune divergence brief↔code à signaler.

Procédure attendue : revue stratège du présent rapport → arbitrage des 6 points UNCLEAR §7.3 → GO/NO-GO Étape 2.
