# Template — brief strategist → trader

> Squelette pour rédiger un brief strategist → trader. Copier ce contenu dans `bridge/inbox-trader.md` (append) puis l'éditer.

```markdown
=== Phase 3b session N+X — Étape Y : <titre court> ===

CONTEXTE

<2-5 lignes : état projet entrée d'étape, dépendances aux étapes précédentes>

PRE-FLIGHT 4 CHECKS

1. git branch --show-current → <attendu>
2. git status --short → <attendu>
3. git rev-parse HEAD → <attendu>
4. <check 4 spécifique étape : tag, ref externe, fichier, etc.>

Si déviation : STOP escalation. Sinon continuer.

ÉTAPE Y.A — <action 1>

<commande exacte>
<comportement attendu>
<sanity checks>

ÉTAPE Y.B — <action 2>

...

LIVRABLE EN RÉPONSE DE TOUR

§1 Pre-flight 4 checks
§2 <action 1 résultat>
§3 <action 2 résultat>
...
§N État working tree final
§N+1 Pre-code-review #4-bis (X items checklist)

INTERDIT
- <ops destructives non autorisées>
- <patterns à éviter>

ENGAGEMENTS
- #1 briefs symboliques
- #4-bis cohérence brief↔code
- <autres engagements applicables>

GO Étape Y.
```
