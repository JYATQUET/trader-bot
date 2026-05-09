# Template — entrée `decisions.md`

> Squelette pour append une décision verrouillée dans `bridge/decisions.md`.

```markdown
## DEC-XXX — <titre court>

- **Date** : YYYY-MM-DD
- **Session** : N+X
- **Contexte** : <2-4 lignes : situation problème, dépendances, contraintes>
- **Options évaluées** :
  - **A — <option A>** : <courte description, pour/contre>
  - **B — <option B>** : <courte description, pour/contre>
  - **C — <option C>** : <courte description, pour/contre>
- **Option retenue** : <lettre> — <option choisie>
- **Justification** : <2-4 lignes pourquoi cette option, raisons techniques + opérationnelles>
- **Impact** : <fichiers / commits / branches / process touchés>
- **Statut** : `active` (ou `superseded by DEC-YYY` si remplacée plus tard)
- **Références commits** : <hash>, <hash>
- **Tag(s) impacté(s)** : <tag annoté si applicable>
```

## Conventions

- ID monotone croissant (`DEC-001`, `DEC-002`, …) sans recyclage des numéros même pour les `superseded`.
- Append-only : ne jamais réécrire une décision passée. Un changement d'avis = nouvelle décision avec mention `supersedes DEC-XXX`.
- La justification est obligatoire et doit être suffisamment dense pour qu'un lecteur futur (humain ou agent) comprenne le pourquoi sans relire le brief complet.
