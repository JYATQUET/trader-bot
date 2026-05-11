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

## GF-7 — Vérifier l'architecture opérationnelle réelle en début de session

⚠️ **Ajouté 2026-05-10 (N+4) après détection mental-model erroné cumulé sur 7 cycles (DEC-001 → DEC-007).**

Toute nouvelle session Strategist (et Trader) doit, en pre-flight, **confirmer explicitement** :

1. **Plateforme exécutée** : Claude Code Desktop session « Strategist #1 » ou « Trader Agent #1 » ? Pas claude.ai web ? Pas une autre app ?
2. **Working directory** : `C:\Users\tanvi\Downloads\Trading Agent\dev\trader-bot\` (NB : hors OneDrive depuis sinistre 5 mai 2026) ?
3. **Accès Git** : terminal local intégré disponible ? Branche `main` ?
4. **Communication inter-sessions** : `bridge/` files OK ? Pas de connecteur MCP / API tierce à supposer ?

**En cas d'ambiguïté** :
- Demander à Jean-Yves une capture d'écran de l'app utilisée.
- OU question explicite « tu es sur Code Desktop ou claude.ai ? quel sidebar visible ? »
- **NE PAS supposer** silencieusement.

**Origine** : Strategist a passé 12+ sessions et écrit charte d'autonomie complète + 7 décisions verrouillées en supposant « claude.ai + GitHub MCP » alors que la réalité était « Code Desktop session distincte ». Capture d'écran Jean-Yves le 10 mai 2026 a révélé l'erreur. Cf. `bridge/AUTONOMY_CHARTER.md` Changelog v1.1.

**Impact si non respecté** :
- Erreurs cumulées dans la documentation (DEC-XXX mentions, charte d'autonomie §2, project_state.md).
- Décisions architecturales basées sur fausses prémisses (e.g. niveau 2a MCP inutile car déjà en local).
- Perte de temps en re-correction (charte v1.1, erratum DEC-001..007).

## GF-8 — Strategist review #4-bis exige diff source explicite (jamais confiance aveugle au rapport Trader)

⚠️ **Ajouté 2026-05-10 (post-DEC-013) après détection recovery fix output.py Round 3 oublié.**

Toute review #4-bis Strategist d'une livraison Trader (Round 3 implémentation ou Round 4+ fix) DOIT inclure :

1. **`git diff <prev_strategist_head>..<trader_last_commit> -- src/`** : diff explicite sur tous les fichiers src/ touchés pour confirmer que les modifications mentionnées dans le rapport Trader sont effectivement committées.
2. **`git status --short`** : vérifier qu'aucun fichier source n'est en working tree dirty (signal d'un fix oublié `git add`).
3. **Cross-check rapport vs diff** : pour chaque claim du rapport Trader (e.g. « exclude appliqué », « test ajouté », « bug fixé »), localiser le hunk correspondant dans le diff.

**Détection automatique recommandée** : Strategist exécute `git status --short && git diff --stat <prev>..<trader_head>` AVANT d'écrire DEC-XXX acceptance.

**En cas d'écart détecté** :
- Si fix dans working tree non-committé → escalation Jean-Yves + arbitrage recovery (Strategist commit attribué au Trader, OU bascule session Trader pour commit propre).
- Si test prétendu présent mais absent → WORK REQUIRED, Trader doit re-livrer.
- Si modif src/ déclarée hors mandate → Bucket A escalation.

**Origine** : Strategist a accepté DEC-013 (module 12 output.py 100 % coverage) en se fiant au rapport Trader `f439ecf` qui mentionnait le fix `exclude={"strategy": {"raw"}}` comme appliqué. La modification était bien faite côté working tree mais **jamais committée** : `git diff f439ecf..f439ecf -- src/` ne montrait pas le hunk attendu. Détection post-DEC-013 lors du `git status --short` montrant `M src/trader_bot/backtest/output.py`. Si HEAD avait été pushé/tagué tel quel, repo aurait été corrompu (tests passant localement, code production buggy).

**Impact si non respecté** :
- DEC-XXX acceptance fausses positives (claim non vérifié).
- Bugs production silencieux dans le code committé.
- Tag annoté pose sur état faux.
- Reproductibilité brisée (fresh clone échoue là où Trader local passe).

---

*Skeleton bootstrap — co-rédigé Claude Strategist + Jean-Yves, session N+2, 9 mai 2026. GF-7 ajouté session N+4, 10 mai 2026. GF-8 ajouté session N+7-suite (post-DEC-013 recovery), 10 mai 2026.*
