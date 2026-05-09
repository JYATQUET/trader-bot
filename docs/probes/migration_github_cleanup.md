# Migration GitHub — Cleanup Git (Étape 4/7)

**Date** : 2026-05-09
**Working copy** : `C:\Users\tanvi\Downloads\Trading Agent\dev\trader-bot\`
**Branch HEAD** : `main` (`221380c`)
**Mode** : mutations Git locales autorisées (update-ref, branch -d, rm --cached, edit .gitignore). Aucun commit, aucun push, aucune suppression filesystem.
**Référence** : plan §3.4 ; arbitrages stratège UNCLEAR A/B/C/D/E/F validés.

---

## §1. Pre-flight safety check

| Vérification | Commande | Résultat | Verdict |
|---|---|---|---|
| Dangling 19a9649 toujours présent | `git fsck --lost-found` | `dangling commit 19a964983bab4c5fc0c7b16c9159d7eed9c380d7` | ✅ |
| HEAD = main, IDEAS.md modified, untracked attendu | `git status --short` | `M IDEAS.md` + 19 fichiers `??` + `?? .claude/worktrees/` + `?? docs/briefs/` | ✅ |
| Stoic count pre-fix | `git rev-list --count main..claude/stoic-hawking-2b36ed` | `21` | ✅ |
| 19a9649 valide | `git cat-file -t 19a9649` | `commit` | ✅ |
| 2da18f0 valide | `git cat-file -t 2da18f0` | `commit` | ✅ |
| HEAD courante | `git rev-parse --abbrev-ref HEAD` | `main` | ✅ |

🟢 **Toutes conditions vertes — GO mutations**.

---

## §2. Update-ref `claude/stoic-hawking-2b36ed` → `19a9649`

### §2.1 Avant
```
$ git rev-parse claude/stoic-hawking-2b36ed
9cb48f371f2481363df1e384b9fdcd533a41077f
```

### §2.2 Mutation
```
$ git update-ref refs/heads/claude/stoic-hawking-2b36ed 19a9649
(exit 0)
```

### §2.3 Après — vérifications
```
$ git rev-parse claude/stoic-hawking-2b36ed
19a964983bab4c5fc0c7b16c9159d7eed9c380d7

$ git log --oneline main..claude/stoic-hawking-2b36ed | head -5
19a9649 docs: merge phase 3b to main analysis plan
2da18f0 docs: fix typo in coverage_tooling_setup §7 (≥ 90% → < 90%)
9cb48f3 process: add stratège engagement #6 (coverage report per module)
9f3e425 docs: close IDEA-009 in IDEAS.md (non-reproductible)
a04427a docs: add coverage tooling setup reference (closes IDEA-020)

$ git rev-list --count main..claude/stoic-hawking-2b36ed
23

$ git fsck --lost-found
(aucune sortie — propre)
```

✅ **Update-ref réussie**. Tip stoic : `9cb48f3` → `19a9649`. Count : 21 → **23**. Plus aucun dangling. Les 2 commits orphelins (`19a9649`, `2da18f0`) sont désormais accessibles via la ref `claude/stoic-hawking-2b36ed`.

L'écart résiduel 23 vs 24 (mini-handoff) → confirmé imprécision rédactionnelle, pas de 24ᵉ commit caché (fsck propre, aucun second dangling racine).

---

## §3. Worktree prune

### §3.1 Avant
```
$ git worktree list
C:/Users/tanvi/Downloads/...                                            221380c [main]
C:/Users/tanvi/OneDrive/.../worktrees/confident-montalcini-3a1bee       e987767 [claude/confident-montalcini-3a1bee] prunable
C:/Users/tanvi/OneDrive/.../worktrees/stoic-hawking-2b36ed              19a9649 [claude/stoic-hawking-2b36ed]        prunable
C:/Users/tanvi/OneDrive/.../worktrees/tender-lehmann-ba15b0             221380c [claude/tender-lehmann-ba15b0]       prunable
```

### §3.2 Mutation
```
$ git worktree prune --verbose
Removing worktrees/confident-montalcini-3a1bee: gitdir file points to non-existent location
error: failed to delete '.git/worktrees/confident-montalcini-3a1bee': Permission denied
Removing worktrees/idea-020-probe: gitdir file does not exist
error: failed to delete '.git/worktrees/idea-020-probe': Permission denied
Removing worktrees/stoic-hawking-2b36ed: gitdir file points to non-existent location
error: failed to delete '.git/worktrees/stoic-hawking-2b36ed': Permission denied
Removing worktrees/tender-lehmann-ba15b0: gitdir file points to non-existent location
error: failed to delete '.git/worktrees/tender-lehmann-ba15b0': Permission denied
(exit 0)
```

### §3.3 Après
```
$ git worktree list
C:/Users/tanvi/Downloads/...  221380c [main]
```

⚠ **Note Permission denied** : sur Windows, `git worktree prune` a logiquement déréférencé les 4 entrées (3 attendues + une bonus `idea-020-probe` héritée de la probe IDEA-020 antérieure) mais n'a pas pu supprimer physiquement les sous-dossiers `.git/worktrees/{confident,stoic,tender,idea-020-probe}/`. Cause typique Windows : antivirus / OneDrive / handle Git en arrière-plan verrouillant les dirs.

✅ **Côté logique Git** : `git worktree list` est propre (uniquement le working copy actif). Exit code 0. Toutes les autres commandes Git voient un état propre.

🟡 **Côté filesystem** : `.git/worktrees/` peut conserver 4 sous-dossiers résiduels. Sans impact fonctionnel. Suppression manuelle Jean-Yves possible plus tard (terminal admin), mais non requise.

---

## §4. Suppression branche `claude/tender-lehmann-ba15b0`

### §4.1 Mutation
```
$ git branch -d claude/tender-lehmann-ba15b0
Deleted branch claude/tender-lehmann-ba15b0 (was 221380c).
(exit 0)
```

### §4.2 Vérification
```
$ git branch -avv
  claude/confident-montalcini-3a1bee e987767 Phase 3b: exit_engine hotfix EXE-Q14 — align on official brief structure
  claude/stoic-hawking-2b36ed        19a9649 docs: merge phase 3b to main analysis plan
* main                               221380c Phase 2 — close document for handoff
```

✅ **Tender supprimée proprement avec `-d` (safe delete)**. Pas de `-D` forcé. La branche était identique à main (0 commits uniques), suppression sans perte d'information.

`claude/confident-montalcini-3a1bee` **conservée** comme filet de sécurité pour la session merge N+3 (instruction stratège §4 brief).

---

## §5. Untrack `.claude/settings.local.json`

### §5.1 Mutation
```
$ git rm --cached .claude/settings.local.json
rm '.claude/settings.local.json'
(exit 0)
```

### §5.2 Vérification
- `git ls-files .claude/settings.local.json` → vide (plus tracké) ✅
- `ls -la .claude/settings.local.json` → `-rw-r--r-- 1 tanvi 197609 173 May 6 06:43 .claude/settings.local.json` → fichier toujours présent sur disque ✅
- `git status` :
  - **Staged** : `deleted: .claude/settings.local.json` (mutation untrack)
  - **Untracked** : le fichier **n'apparaît PAS** dans la liste untracked car il est désormais ignoré par le pattern `.claude/settings.local.json` ajouté au `.gitignore` (cf §6). Comportement nominal et désiré.

✅ **Untrack propre**. Le fichier est conservé pour usage local Claude Code (skills + permissions per-user) mais ne sera plus poussé sur GitHub.

---

## §6. Patch `.gitignore`

### §6.1 Diff appliqué (7 lignes ajoutées, 0 supprimée)

```diff
diff --git a/.gitignore b/.gitignore
index 0a296cc..59fbaf8 100644
--- a/.gitignore
+++ b/.gitignore
@@ -27,6 +27,13 @@ ENV/
 *.swo
 .DS_Store

+# Claude Code worktrees (filesystem leftovers from disaster-recovery)
+.claude/worktrees/
+# Legacy worktree path (reserve for any future reuse)
+dev/trader-bot.worktrees/
+# Local Claude Code permissions (per-user override, not for repo)
+.claude/settings.local.json
+
 # Testing & coverage
 .pytest_cache/
 .coverage
```

### §6.2 Vérification couverture
```
$ git check-ignore -v .claude/worktrees/ .claude/settings.local.json dev/trader-bot.worktrees/
.gitignore:31:.claude/worktrees/            .claude/worktrees/
.gitignore:35:.claude/settings.local.json   .claude/settings.local.json
.gitignore:33:dev/trader-bot.worktrees/     dev/trader-bot.worktrees/
```

✅ **Les 3 patterns nouveaux sont opérationnels**. Le `.gitignore` reste **non commité** (modification working tree uniquement, sera commitée dans C4 unifié Étape 6).

⚠ Note CRLF : Git affiche un warning standard `LF will be replaced by CRLF` lors du diff — comportement Windows par défaut, non-bloquant. Le fichier .gitignore lui-même reste en LF côté working tree.

---

## §7. État final

### §7.1 `git status`
```
On branch main
Changes to be committed:
  (use "git restore --staged <file>..." to unstage)
        deleted:    .claude/settings.local.json

Changes not staged for commit:
  (use "git add <file>..." to update what will be committed)
  (use "git restore <file>..." to discard changes in working directory)
        modified:   .gitignore
        modified:   IDEAS.md

Untracked files:
        docs/backtest_engine_design.md
        docs/briefs/
        docs/go_nogo_phase4.md
        docs/idea_validation_plan.md
        docs/migration_github_plan.md
        docs/phase_3_handoff.md
        docs/phase_3b_handoff_intermediate_modules_1_5.md
        docs/phase_3b_module_10_handoff.md
        docs/phase_3b_module_10_round_2.md
        docs/phase_3b_module_7_round_1.md
        docs/phase_3b_module_7_round_2.md
        docs/phase_3b_module_7_round_3.md
        docs/phase_3b_module_9_handoff.md
        docs/phase_3b_session_handoff_2026-05-05.md
        docs/phase_3b_tooling_dette.md
        docs/portfolio_engine_design.md
        docs/probes/
        docs/q5_weekly_stairs_design.md
        docs/q5_weekly_stairs_design_v1.2.md
        docs/reporting_design.md
        docs/state_machine_design.md
```

**Lecture** :
- 1 staged delete (`settings.local.json`)
- 2 modified working tree (`.gitignore`, `IDEAS.md`)
- 19 fichiers + 2 dirs untracked (`docs/briefs/` = 21 briefs ; `docs/probes/` = 2 rapports audit + ce rapport en cours)
- `.claude/settings.local.json` **absent** de la liste untracked (couvert par le nouveau pattern .gitignore §6)
- `.claude/worktrees/` **absent** de la liste untracked (couvert par le nouveau pattern .gitignore §6) — cf comparaison §7.4 ci-dessous

### §7.2 `git branch -avv`
```
  claude/confident-montalcini-3a1bee e987767 Phase 3b: exit_engine hotfix EXE-Q14 — align on official brief structure
  claude/stoic-hawking-2b36ed        19a9649 docs: merge phase 3b to main analysis plan
* main                               221380c Phase 2 — close document for handoff
```

3 branches locales :
- `main` à 221380c (HEAD courante)
- `claude/stoic-hawking-2b36ed` à **19a9649** (tip post-update-ref)
- `claude/confident-montalcini-3a1bee` à e987767 (filet sécurité conservé)

### §7.3 `git fsck`
```
(aucune sortie)
```
✅ **Propre**. Aucune erreur, aucun dangling, aucun unreachable inattendu.

### §7.4 `git worktree list`
```
C:/Users/tanvi/Downloads/Trading Agent/dev/trader-bot 221380c [main]
```
✅ **Une seule entrée** — le working copy actif uniquement.

### §7.5 Comparaison status pré-cleanup vs post-cleanup

| Item | Pré (Étape 1) | Post (Étape 4) |
|---|---|---|
| Branches locales | 4 (main, stoic@9cb48f3, confident, tender) | 3 (main, stoic@19a9649, confident) |
| Stoic count ahead main | 21 | **23** |
| Worktrees Git listés | 4 (1 actif + 3 prunables) | 1 |
| Dangling commits | 1 (`19a9649`) | 0 |
| `.claude/settings.local.json` | tracké | **untracké + ignoré** |
| `.claude/worktrees/` (untracked) | apparaissait | **filtré par .gitignore** |
| `.gitignore` patterns | 14 | **17** (+3 patterns) |

---

## §8. Synthèse + verdict GO/NO-GO Étape 5

### §8.1 Tâches exécutées

| # | Tâche | Statut | Note |
|---|---|---|---|
| 1 | Pre-flight safety check | ✅ | dangling présent, HEAD main |
| 2 | Update-ref stoic → 19a9649 | ✅ | count 21 → 23, fsck propre |
| 3 | Worktree prune | ✅ logique / ⚠ filesystem | Permission denied sur cleanup `.git/worktrees/*` (Windows), non-bloquant |
| 4 | Branch -d tender | ✅ | safe delete, exit 0 |
| 5 | rm --cached settings.local.json | ✅ | staged delete, fichier conservé sur FS |
| 6 | Patch .gitignore | ✅ | 7 lignes ajoutées, 3 patterns vérifiés via check-ignore |
| 7 | Aucun commit | ✅ | working tree + index préparés pour Étape 6 |
| 8 | Aucune suppression filesystem | ✅ | `.claude/worktrees/{stoic,confident,tender}/` (5.3 MB) intacts |
| 9 | Vérification finale | ✅ | toutes assertions §9 brief validées |

### §8.2 Risques résiduels

| ID | Risque | Sévérité | Mitigation |
|---|---|---|---|
| **R-CL-1** | `.git/worktrees/` filesystem leftovers (Permission denied prune) | 🟢 nulle | Pas d'impact fonctionnel ; suppression manuelle stratège facultative |
| **R-CL-2** | `IDEAS.md` toujours modified non commité | 🟢 attendue | Résolu en session merge stoic→main N+3 (UNCLEAR-D validé) |
| **R-CL-3** | 5.3 MB `.claude/worktrees/{...}/` filesystem persistants | 🟢 nulle | Couvert par .gitignore (§6), ne sera jamais poussé. Suppression manuelle J+30 ou N+3 (instruction stratège) |
| **R-CL-4** | `.claude/settings.local.json` reste sur GitHub historique pre-Étape 4 ? | 🟢 nulle | Le repo n'a aucun commit poussé encore — suppression cached avant push initial (Étape 6) = jamais leaké à GitHub |
| **R-CL-5** | confident-montalcini conservée mais 100 % subset de stoic | 🟢 nulle | Filet sécurité validé stratège ; cleanup post-merge N+3 |

Aucun risque rouge ni jaune. État local cohérent et prêt pour Étape 5.

### §8.3 Restant à faire avant push GitHub Étape 6

| # | Action | Étape |
|---|---|---|
| a | Création repo privé `JYATQUET/trader-bot` côté UI GitHub | **5** (Jean-Yves) |
| b | Génération PAT classic scope `repo` | **5** (Jean-Yves) |
| c | `git remote add origin <url>` côté working copy | **6** |
| d | Création des 4 commits C1/C2/C3/C4 (option β) | **6** |
| e | `git push origin main` (initial) | **6** |
| f | `git push origin claude/stoic-hawking-2b36ed` | **6** |
| g | Vérification post-push (UI GitHub : count, fichiers, secrets) | **6** |
| h | Session merge stoic→main + cleanup confident | **N+3** (hors migration) |

### §8.4 Verdict

🟢 **GO Étape 5**.
- Pré-requis Git locaux 100 % réunis.
- Aucune intervention agent attendue avant Étape 6 (post-création repo + PAT).
- Working tree dans un état cohérent et reproductible (rollback documenté §brief si nécessaire, mais aucun déclencheur).

---

## §9. STOP POINT

Cleanup Git Étape 4 terminé. Agent en attente exécution Étape 5 par Jean-Yves (création repo GitHub + PAT).

Engagements check :
- **Engagement #6 (coverage)** : N/A — aucune mutation code.
- **Engagement #4-bis (cohérence brief↔code)** : N/A — opérations Git, pas de code livré.

Procédure attendue :
1. Jean-Yves crée le repo GitHub privé `JYATQUET/trader-bot` (UI).
2. Jean-Yves génère un PAT classic scope `repo`.
3. Reprise agent en Étape 6 pour `git remote add` + commits C1-C4 + push.
