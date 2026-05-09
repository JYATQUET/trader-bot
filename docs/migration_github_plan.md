# Plan migration GitHub — trader-bot

> Document de plan pour la migration du repo trader-bot depuis OneDrive local vers GitHub privé.
> Path repo cible : `dev/trader-bot/docs/migration_github_plan.md`
> Origine : décision stratège + Jean-Yves le 5 mai 2026 suite à la corruption working tree main détectée pendant la session merge analyse Phase 3b.
> Statut : plan, exécution à valider session par session.

---

## 1. Contexte et justification

### 1.1 Pourquoi cette migration

Le repo trader-bot vit actuellement sur OneDrive local :

```
C:\Users\tanvi\OneDrive\AI Projects\Trading Agent\dev\trader-bot\
```

OneDrive a causé plusieurs frictions documentées au cours de Phase 3b :

- Phase 2 handoff : index Git corrompu, fichiers déchargés via Files On-Demand, lock fichier pendant `git commit`/`checkout`
- Session probe IDEA-020 (4 mai 2026) : `git worktree remove` failed sur permissions denied, cleanup partiel
- Session merge analyse (5 mai 2026) : working tree main avec 7 fichiers tracked marqués deleted (CLAUDE.md, IDEAS.md, README.md, pyproject.toml, .gitignore, .env.example, .coverage), version IDEAS.md untracked 367 lignes "perdue" (en réalité cloud-only OneDrive)

Cause profonde : OneDrive Files On-Demand décharge des fichiers tracked Git pour économiser l'espace local, ce qui crée un working tree fantôme que Git voit deleted.

**Pas de remote configuré** : `git remote -v` vide. Aucun filet de sécurité hors OneDrive. Si OneDrive perd ou corrompt le repo, le projet est sinistré.

### 1.2 Pourquoi GitHub privé

- Sauvegarde cloud immuable avec historique Git complet
- Filet de sécurité contre corruption locale (OneDrive ou autre)
- Standard de l'industrie, gratuit pour repos privés illimités
- Compatible Claude Code (qui invoque git en CLI)
- Compatible avec tous les hosts (PC, laptop, machine virtuelle, futur déploiement Phase 4)
- Repo privé = stratégie SHL-US v1.1 protégée (pas exposée publiquement)

### 1.3 Décisions verrouillées (Jean-Yves + stratège)

- **Compte GitHub** : JYATQUET (existant, opérationnel)
- **Visibilité repo** : privé
- **Authentification** : HTTPS + Personal Access Token (PAT)
- **Path cible local** : `C:\Users\tanvi\Downloads\Trading Agent\dev\trader-bot\` (accepté risque transitoire Downloads, à reconsidérer si déclencheurs Storage Sense)
- **Nom repo GitHub** : `trader-bot`
- **Package Python** : `trader_bot` (inchangé, cohérence repo↔package préservée)

### 1.4 Hors scope de cette migration

- Refactoring de code
- Renommage du package `trader_bot`
- Renommage de la branche `claude/stoic-hawking-2b36ed` ou autres branches feature
- Mise en place de pipeline CI GitHub Actions (Phase 4)
- Configuration de protection de branche (master), Dependabot, secrets scanning, etc. (post-migration, séparé)

---

## 2. État de référence et contraintes

### 2.1 État repo actuel (5 mai 2026)

- Branche `main` : HEAD `221380c` (Phase 1+2 stable)
- Branche `claude/stoic-hawking-2b36ed` : HEAD `19a9649` (Phase 3b complète, 24 commits ahead of main)
- Branches `claude/confident-montalcini-3a1bee`, `claude/tender-lehmann-ba15b0` : statut à diagnostiquer pendant l'audit
- Working tree main : 7 fichiers tracked marqués deleted (cause OneDrive Files On-Demand) — récupérables via `git restore` ou téléchargement OneDrive cloud
- Aucun remote configuré

### 2.2 Repo working copy hors OneDrive (5 mai 2026)

Jean-Yves a copié le repo vers `C:\Users\tanvi\Downloads\Trading Agent\dev\trader-bot\` qui contient :
- Structure code et config complète (`.git/`, `src/`, `tests/`, `configs/`, `scripts/`, `docs/`)
- Les 7 fichiers récupérés de OneDrive cloud (CLAUDE.md, IDEAS.md v386 avec IDEA-020 closed, README.md, pyproject.toml, .gitignore, .env.example, .coverage)
- Pas de .venv (à recréer post-migration)

### 2.3 Contraintes de migration

- Préserver l'historique Git complet (tous les commits, toutes les branches)
- Ne PAS modifier les commits existants (pas de rebase/squash sur l'historique)
- Préserver `.gitignore` enrichi pour exclure correctement `.venv`, `.coverage`, `htmlcov/`, `__pycache__/`, `cache/`, `.claude/worktrees/`, `dev/trader-bot.worktrees/` (worktree probe résiduel)
- Migration filesystem destructive (suppression OneDrive ancien) UNIQUEMENT après validation push initial GitHub réussi
- Aucun secret API / credential ne doit fuiter vers GitHub (audit `.env`, `.coverage` SQLite content)

---

## 3. Plan détaillé en 7 étapes

### 3.1 Étape 1 — Pre-flight audit (agent, 30-45 min)

**Acteur** : Claude Code agent.
**Prérequis** : ce document validé par stratège + Jean-Yves.
**Working copy de travail** : `C:\Users\tanvi\Downloads\Trading Agent\dev\trader-bot\` (la version hors OneDrive).

**Tâches** :

1. Vérifier l'état des fichiers récupérés de OneDrive cloud (CLAUDE.md, IDEAS.md, README.md, pyproject.toml, .gitignore, .env.example) sont présents et bien-formés
2. Lister tous les fichiers présents dans le working copy
3. Pour chaque fichier, classifier en :
   - TRACK (à versionner sur GitHub)
   - IGNORE (à exclure via `.gitignore`)
   - SECRET (à NE PAS pousser sur GitHub, à protéger)
   - UNCLEAR (surface stratège)
4. Audit du `.gitignore` actuel (54 lignes) : couvre-t-il tous les patterns nécessaires ?
   - Patterns à vérifier : `.venv/`, `__pycache__/`, `*.pyc`, `.coverage`, `htmlcov/`, `cache/`, `*.parquet` (si présent), `.pytest_cache/`, `.ruff_cache/`, `.mypy_cache/`, `.claude/worktrees/`, `dev/trader-bot.worktrees/`, `*.log`
5. Audit secrets : 
   - Vérifier que `.env.example` ne contient que des variables d'exemple, pas de vraies clés
   - Vérifier qu'aucun fichier `.env` réel (avec credentials) n'est dans le working copy
   - Vérifier `.coverage` SQLite : pas de leak de paths sensibles dans la base
   - Grep récursif sur des patterns suspects : "API_KEY=", "SECRET=", "TOKEN=", "PASSWORD=", "ACCESS_KEY=", etc.
6. Audit untracked docs (briefs / handoffs / designs Phase 3b qui sont sur le main repo working tree) :
   - Lister exhaustivement
   - Confirmer qu'ils sont à tracker (décision option I tour précédent)
7. Vérifier les 3 worktrees claude/* dans `.claude/worktrees/` : sont-ils à conserver ou nettoyer pré-migration ?

**Livrable** : rapport markdown `docs/probes/migration_github_audit.md` avec :
- Liste des fichiers TRACK/IGNORE/SECRET/UNCLEAR
- `.gitignore` proposé enrichi (diff)
- Liste des secrets détectés (s'il y en a)
- Inventaire untracked docs main avec proposition de découpage commits (cohérent avec section A.3 du rapport merge analyse précédent)
- État des 3 branches claude/* + recommandation conservation/cleanup

**Stop point** : agent stoppe et attend validation stratège du rapport audit avant Étape 2.

### 3.2 Étape 2 — Migration filesystem hors OneDrive (toi, 5 min)

**Acteur** : Jean-Yves.
**Prérequis** : Étape 1 validée.

Le working copy actuel est déjà dans `C:\Users\tanvi\Downloads\Trading Agent\dev\trader-bot\` (option C). On le garde tel quel pour cette migration.

**Pas d'action filesystem nouvelle à cette étape**. Juste vérification :

```powershell
cd "C:\Users\tanvi\Downloads\Trading Agent\dev\trader-bot"
git status
git log --oneline -3
git branch -avv
```

**Critères de succès** :
- `git status` montre tous les fichiers attendus
- `git log` montre l'historique récent
- `git branch -avv` liste les branches locales

**Note importante sur le risque Downloads** : ce dossier peut être nettoyé par Storage Sense Windows ou par habitude de nettoyage. Une fois la migration GitHub réussie, GitHub devient la source de vérité — la perte du local Downloads ne sera plus un sinistre. Mais entre maintenant et la fin de l'étape 6 (push initial validé), **ne pas supprimer ni déplacer ce dossier**.

### 3.3 Étape 3 — Désactivation OneDrive sync sur l'ancien repo (toi, 5 min)

**Acteur** : Jean-Yves.
**Prérequis** : Étape 2 validée.

**Objectif** : empêcher OneDrive de continuer à syncer l'ancien repo `C:\Users\tanvi\OneDrive\AI Projects\Trading Agent\dev\trader-bot\` pendant qu'on travaille sur le working copy Downloads. Ça évite les conflits OneDrive si tu touches accidentellement à l'ancien.

**Procédure** :
1. Dans l'explorateur Windows, navigue vers `C:\Users\tanvi\OneDrive\AI Projects\Trading Agent\dev\`
2. Clic droit sur le dossier `trader-bot` → "Libérer de l'espace" (mode cloud-only) — OU mieux, exclure du sync :
3. Clic droit sur l'icône OneDrive de la taskbar → "Paramètres" → onglet "Compte" → "Choisir les dossiers" → décocher `AI Projects/Trading Agent/dev/trader-bot/` → OK

**Vérification** : le dossier OneDrive ancien n'apparaît plus matérialisé localement (icône cloud), ou disparaît localement.

**Critères de succès** : OneDrive ne touche plus à l'ancien repo. Le working copy Downloads reste intact.

**Procédure de retour arrière** : recocher le dossier dans la sélection OneDrive si problème détecté.

### 3.4 Étape 4 — Nettoyage Git (agent, 30 min)

**Acteur** : Claude Code agent.
**Prérequis** : Étapes 1-3 validées.
**Working copy de travail** : `C:\Users\tanvi\Downloads\Trading Agent\dev\trader-bot\`.

**Tâches** :

1. Restaurer les 7 fichiers tracked deleted sur main :
   - Si versions `Downloads/...` sont les bonnes versions (cohérence avec OneDrive cloud confirmée Étape 1) : `git checkout HEAD -- CLAUDE.md README.md pyproject.toml .gitignore .env.example` (les versions HEAD de main pour `main`)
   - Pour IDEAS.md : la version 386 lignes (avec IDEA-020 closed) est dans le filesystem mais pas dans le HEAD. NE PAS la restaurer depuis HEAD. La conserver telle quelle, elle sera traitée à l'Étape 6 lors du commit IDEAS.md sur la branche appropriée.
   - Pour `.coverage` : c'est un artefact de pytest, pas tracké. À ajouter à `.gitignore` (Étape 5).
2. Restaurer ou enrichir `.gitignore` selon le rapport Étape 1
3. Vérifier `git status` propre sur main (pas de tracked deleted)
4. Vérifier l'état de `claude/stoic-hawking-2b36ed` : HEAD `19a9649`, working tree clean
5. Vérifier l'état des 2 autres branches claude/* selon recommandation Étape 1
6. Si nettoyage de branches obsolètes recommandé Étape 1 : `git branch -d <branch>` (uniquement si déjà mergée ou si stratège valide la suppression). Pas de `git branch -D` (force delete) sans validation.
7. Cleanup worktree probe résiduel `dev/trader-bot.worktrees/idea-020-probe/` :
   - Vérifier `git worktree list` ne le contient plus (déjà cleané côté Git lors session précédente)
   - Si dossier physique persiste sur le filesystem : laisser tel quel (sera exclu via `.gitignore`)

**Livrable** : rapport markdown `docs/probes/migration_github_cleanup.md` avec :
- Liste des `git restore` effectués
- Diff `.gitignore` enrichi
- État final `git status` (doit être clean)
- État final `git branch -avv`
- Worktrees résiduels et leur statut

**Stop point** : agent stoppe et attend validation stratège.

### 3.5 Étape 5 — Création repo GitHub privé + setup PAT (toi, 15 min)

**Acteur** : Jean-Yves.
**Prérequis** : Étape 4 validée.

**Tâches** :

#### 5.1 Création du repo

1. Aller sur https://github.com/new (connecté avec ton compte JYATQUET)
2. Configurer :
   - **Repository name** : `trader-bot`
   - **Description** : `Trader-Bot v1: SHL-US v1.1 swing long strategy on Interactive Brokers` (cohérent avec `pyproject.toml`)
   - **Visibility** : Private ✅
   - **Initialize this repository with** : NE COCHE RIEN (pas de README, pas de .gitignore, pas de licence — on importe l'existant)
3. Clique "Create repository"

GitHub te montre une page d'instructions style "Quick setup". Copie l'URL HTTPS du style `https://github.com/JYATQUET/trader-bot.git`. Note-la, on en a besoin Étape 6.

#### 5.2 Création du Personal Access Token

1. Aller sur https://github.com/settings/tokens
2. Cliquer "Generate new token" → "Generate new token (classic)"
3. Configurer :
   - **Note** : `trader-bot agent dev token (Claude Code + manual git CLI)`
   - **Expiration** : 90 days (à renouveler trimestriellement, plus sûr que "no expiration")
   - **Scopes** :
     - `repo` (full control of private repos) ✅
     - PAS `workflow` (pas de GitHub Actions Phase 3)
     - PAS `admin:org`, `admin:repo_hook`, `gist`, `notifications`, etc.
4. Clique "Generate token"
5. **CRUCIAL** : copie le token affiché immédiatement et stocke-le en lieu sûr. Il ne sera plus jamais affiché après cette page. Si perdu, il faudra en regénérer un.

**Stockage du PAT** : 
- À court terme : Windows Credential Manager le retiendra automatiquement quand tu pousseras (cf. Étape 6)
- À long terme : note le token dans un gestionnaire de mots de passe (1Password, Bitwarden, KeePass, etc.) avec mention "GitHub PAT trader-bot, expires YYYY-MM-DD"
- NE PAS stocker dans le repo, dans un .env, ou dans un fichier non-chiffré sur disque

**Critères de succès** :
- Repo `JYATQUET/trader-bot` créé sur GitHub, vide, privé
- PAT généré, copié, stocké hors repo

**Livrable Jean-Yves** : confirmation au stratège de l'URL du repo + confirmation que le PAT est stocké en lieu sûr.

### 3.6 Étape 6 — Push initial + tracker untracked docs (agent + toi mixte, 30-45 min)

**Acteur** : Claude Code agent (commands git) + Jean-Yves (saisie PAT au premier push).
**Prérequis** : Étapes 4-5 validées.

**Sous-étapes** :

#### 6.1 Configuration remote et premier push main

L'agent exécute :

```bash
cd "C:\Users\tanvi\Downloads\Trading Agent\dev\trader-bot"
git remote add origin https://github.com/JYATQUET/trader-bot.git
git remote -v  # vérification
git push -u origin main
```

Au premier `git push`, Windows demandera l'authentification :
- Username : `JYATQUET`
- Password : **le PAT généré Étape 5.2**, pas le mot de passe GitHub

Windows Credential Manager retient l'auth pour les pushs suivants.

**Vérification** : refresh la page GitHub `https://github.com/JYATQUET/trader-bot`. Le repo doit montrer le code main avec HEAD `221380c`.

#### 6.2 Push des branches claude/*

```bash
git push -u origin claude/stoic-hawking-2b36ed
```

Et pour les 2 autres si décidé conservées Étape 4 (sinon skip) :
```bash
git push -u origin claude/confident-montalcini-3a1bee
git push -u origin claude/tender-lehmann-ba15b0
```

**Vérification** : `https://github.com/JYATQUET/trader-bot/branches` doit lister toutes les branches poussées.

#### 6.3 Tracker les untracked docs Phase 3b sur main

Sur la branche `main` actuelle, faire les commits selon le découpage validé Étape 1 (option β du rapport merge analyse précédent : 4 commits par catégorie).

Approximativement :
- C1 designs (`state_machine_design.md`, `portfolio_engine_design.md`, etc.)
- C2 briefs (briefs de modules)
- C3 handoffs + go/no-go
- C4 `.gitignore` patch additionnel si nécessaire

**Note** : ces commits sont sur main, mais ils ne représentent PAS la Phase 3b code (qui vit sur `claude/stoic-hawking-2b36ed`). Ce sont juste les docs additionnels qui étaient untracked. Le merge `claude/stoic-hawking-2b36ed → main` (Phase 3b code) est traité dans une session séparée (plan merge exécution).

```bash
# pour chaque commit
git add <fichiers de la catégorie>
git commit -m "docs: <message catégorie>"
git push origin main
```

**Critères de succès** :
- Tous les fichiers tracked listés Étape 1 sont présents sur main GitHub
- Toutes les branches claude/* préservées (selon décision Étape 4)
- HEAD main GitHub = HEAD main local + N commits docs

#### 6.4 Validation par fresh clone

Pour s'assurer que GitHub contient bien tout :

```bash
cd C:\temp
git clone https://github.com/JYATQUET/trader-bot.git trader-bot-fresh-clone
cd trader-bot-fresh-clone
git log --oneline -10
git branch -avv  # toutes branches visibles
```

Vérifier que tout est là. Si OK, `cd ..` puis `Remove-Item -Recurse trader-bot-fresh-clone` (le clone temporaire ne sert plus).

**Stop point** : agent stoppe et attend validation stratège que tout est en ordre sur GitHub.

### 3.7 Étape 7 — Cleanup OneDrive ancien (toi, 5 min)

**Acteur** : Jean-Yves.
**Prérequis** : Étape 6 validée par stratège (push GitHub confirmé propre via fresh clone).

**Décision : NE PAS supprimer immédiatement.**

Garder l'ancien `C:\Users\tanvi\OneDrive\AI Projects\Trading Agent\dev\trader-bot\` pendant **au moins 30 jours** comme ultime filet de sécurité. Pendant cette période :
- Ne pas modifier l'ancien
- Ne pas committer dessus
- Toujours travailler sur `C:\Users\tanvi\Downloads\Trading Agent\dev\trader-bot\` (déjà fait depuis Étape 2)

**Au bout de 30 jours** (réminder à programmer) :
- Si aucun problème détecté avec GitHub
- Si le working copy Downloads + GitHub couvrent tous les besoins
- Suppression : `Remove-Item -Recurse "C:\Users\tanvi\OneDrive\AI Projects\Trading Agent\dev\trader-bot"`

**Pourquoi pas suppression immédiate** : conservativement, vu les frictions OneDrive observées, garder une 3ème copie inerte pendant un mois est un coût de stockage ridicule pour une assurance complète.

---

## 4. Validation finale post-migration

Une fois Étape 6 terminée et validée :

1. `git remote -v` montre `origin https://github.com/JYATQUET/trader-bot.git`
2. `git push origin main` réussit sans demande d'auth (Windows Credential Manager retient)
3. `git fetch origin && git status` montre `Your branch is up to date with 'origin/main'`
4. `https://github.com/JYATQUET/trader-bot` est accessible privément, contient l'historique complet
5. `https://github.com/JYATQUET/trader-bot/branches` liste main + les branches claude/* préservées
6. Workflow standard de développement Phase 3b reprend normalement (commits + push réguliers)
7. Aucune dégradation de fonctionnement de Claude Code dans `C:\Users\tanvi\Downloads\Trading Agent\dev\trader-bot\`

---

## 5. Plan de rollback (si pépin)

### 5.1 Si push initial échoue

- Vérifier l'auth (username + PAT)
- Vérifier l'URL du remote (`git remote -v`)
- Si remote mal configuré : `git remote remove origin` puis recommencer §6.1
- Aucun risque de perte de données : le repo local est intact, GitHub n'a pas été touché

### 5.2 Si fresh clone Étape 6.4 incomplet

- Identifier ce qui manque (branche, fichier, commit)
- Re-push depuis local
- Re-tester clone

### 5.3 Si OneDrive sync est désactivée par erreur sur autre dossier

- Réactiver le sync via panneau OneDrive
- Vérifier intégrité du dossier non-affecté

### 5.4 Procédure de retour à l'état initial

Si la migration échoue catastrophiquement et qu'il faut tout abandonner :
- L'ancien `C:\Users\tanvi\OneDrive\AI Projects\Trading Agent\dev\trader-bot\` est intact (Étape 7 dit de ne pas supprimer)
- Réactiver son sync OneDrive
- Reprendre l'ancien comme working copy
- Repo GitHub : laisser tel quel (vide ou partiel) ou supprimer via Settings → Danger Zone

---

## 6. Décisions à arbitrer pendant l'exécution (non-bloquantes maintenant)

Liste des points qui apparaîtront probablement pendant l'exécution et qui demanderont arbitrage stratège ou Jean-Yves :

1. **Politique de protection de la branche `main` GitHub** : protéger contre push direct (force push, sans review) ? Ma reco : pas pour Phase 3, oui Phase 4. Repo perso solo, pas de besoin immédiat. À réviser.

2. **Activation Dependabot / secrets scanning GitHub** : utile, gratuit pour repos privés via plan GitHub Free. Ma reco : activer après migration réussie, hors scope ce plan.

3. **Branches à pousser ou pas** : selon résultat audit Étape 1, certaines branches `claude/*` peuvent être obsolètes. Décision au cas par cas.

4. **Tags Git** : on n'a pas encore créé `v0.3.0-phase-3b-complete` (prévu plan merge exécution). Ce tag sera créé lors de la session merge exécution, pas dans cette migration. La migration push juste les branches.

5. **GitHub Actions / CI** : hors scope. À planifier Phase 4.

6. **Multi-machines** : si Jean-Yves veut un jour cloner le repo sur un autre PC (laptop, VM, futur serveur de paper trading), GitHub permet ça nativement. Pas un sujet pour cette migration.

7. **Sauvegarde 30 jours OneDrive ancien** : programmer un rappel calendrier "Supprimer OneDrive trader-bot ancien" à J+30 (date à fixer post-migration).

---

## 7. Estimation effort total

| Étape | Acteur | Durée |
|---|---|---|
| 1. Pre-flight audit | Agent | 30-45 min |
| 2. Vérification working copy | Toi | 5 min |
| 3. Désactivation OneDrive sync | Toi | 5 min |
| 4. Nettoyage Git | Agent | 30 min |
| 5. Création repo + PAT | Toi | 15 min |
| 6. Push initial + untracked | Mixte | 30-45 min |
| 7. Cleanup OneDrive (à J+30) | Toi | 5 min |
| **Total session N+1** | | **~2h** (étapes 1-6) |

Étape 7 différée à J+30, hors session migration.

---

## 8. Ordre d'exécution dans la session N+1

Conseillé en une seule session si possible :

1. Stratège valide ce plan (toi, lecture)
2. Stratège prépare le message agent pour Étape 1 (audit pre-flight)
3. Toi : transmets message agent, attends rapport audit
4. Stratège review rapport audit (Étape 1)
5. Toi : Étape 2 + 3 (5+5 min)
6. Stratège prépare message agent Étape 4
7. Toi : transmets message agent Étape 4, attends rapport cleanup
8. Stratège review rapport cleanup
9. Toi : Étape 5 (création repo + PAT, 15 min)
10. Stratège prépare message agent Étape 6
11. Toi : transmets message agent Étape 6, fais l'auth premier push avec PAT
12. Stratège review fresh clone Étape 6.4
13. Mini-handoff post-migration et clôture session

---

## 9. Post-migration — workflow modifié

À partir de la migration réussie, le workflow change légèrement :

**Avant migration** :
- Commits sur `claude/stoic-hawking-2b36ed` (worktree)
- Pas de push (pas de remote)
- Backup uniquement via OneDrive (fragile)

**Après migration** :
- Commits sur `claude/stoic-hawking-2b36ed` (working copy Downloads)
- `git push origin claude/stoic-hawking-2b36ed` après chaque session (recommandé)
- Backup automatique via GitHub à chaque push
- Possibilité de cloner depuis n'importe quelle machine

À documenter dans `CLAUDE.md` post-migration : section "Workflow Git" avec procédure push fréquente.

---

## 10. Items reportés (post-migration, non-bloquants)

- Migration éventuelle Downloads → `C:\Users\tanvi\dev\trader-bot\` si Storage Sense devient un problème
- Activation GitHub Dependabot + secrets scanning
- Branch protection rules sur main (Phase 4)
- GitHub Actions CI (Phase 4)
- Documentation README.md GitHub-friendly (badges, instructions clone, etc.)
- Renumbering IDEAS.md (option I.D.γ session merge exécution, intégration version 386 lignes)

---

*Document généré par Claude Strategist le 5 mai 2026. À mettre à jour si les options changent ou si l'exécution révèle des éléments imprévus.*
