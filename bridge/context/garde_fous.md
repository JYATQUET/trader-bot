# Garde-fous opérationnels

> Liste des règles opérationnelles (non-design, ops/process/sécurité) à respecter à chaque session.
> Statut : skeleton, à enrichir au fil des sessions.

---

## GF-1 — Ops Git destructives réservées au stratège

Les opérations Git destructives (`git branch -d/-D`, `git push --delete`, `git push --force*`, `git reset --hard`, `git clean -f`, `git tag -d`) sont **réservées au stratège côté terminal local**, jamais auto-exécutées par l'agent.

L'agent prépare le bloc de commandes, vérifie les pré-conditions de sécurité (commits orphelins, ancestor checks), observe le résultat. Le stratège exécute.

Origine : MEMORY garde-fous repo (cf. `memory/git_destructive_ops_protocol.md`).

## GF-2 — Pas de UI GitHub web pendant session locale

⚠️ **Pendant qu'une session N+X est en cours, AUCUNE modification du repo via UI GitHub web (upload, edit web, merge PR), uniquement via terminal local synchronisé.**

Cas légitimes UI GitHub web :
- Hotfix critique pendant qu'aucune session locale n'est ouverte → OK avec annonce début session suivante
- README typo / docs cosmétiques sans impact code, hors session → OK avec rebase/pull avant prochaine session
- Tout le reste → terminal local

**Origine** : leçon session N+2 (commit `a447c00` upload UI GitHub par Jean-Yves le 9 mai 18:02 a divergé de `origin/main` pendant que le travail local progressait, nécessitant Option A merge `origin/main` en Étape 6-bis pour résoudre sans force-push). Cf. `docs/phase_3b_session_handoff_2026-05-09_merge.md` §5.

## GF-3 — Pre-flight obligatoire chaque session

Toute session démarre par un pre-flight 4 checks (branche, status, HEAD, refs externes). Si déviation : STOP escalation immédiate, ne pas continuer.

## GF-4 — `--no-edit` sur commits agent

Tous les `git commit` agent utilisent `--no-edit -m "..."` pour éviter le déclenchement d'un éditeur interactif bloquant. Tags annotés multilignes : utiliser `-F <fichier UTF-8>` pour préserver caractères spéciaux (accents, em-dash, flèches).

## GF-5 — Intégrité PYTHONPATH worktree

Si travail dans un worktree Git nested (`.claude/worktrees/<branch>/`), exporter `PYTHONPATH=<worktree>/src` avant `pytest` pour éviter que les tests pointent silencieusement sur le repo principal via `pip install -e .`.

Origine : IDEA-008, MEMORY `worktree_pythonpath_gotcha.md`.

## GF-6 — `.coverage` paths leak (info)

Le fichier `.coverage` SQLite contient des paths absolus du working copy. Non-secret strict, mais déjà gitignored donc jamais poussé. Aucune action requise.

---

*Skeleton bootstrap — co-rédigé Claude Strategist + Jean-Yves, session N+2, 9 mai 2026.*
