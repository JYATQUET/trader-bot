# Bridge protocol — communication asynchrone Strategist ↔ Trader via Git

> Ce document spécifie le protocole d'échange entre Claude Strategist (claude.ai) et Claude Trader (Claude Code, agent local) pendant les sessions Phase 3b+.
> Statut : **skeleton** — formats détaillés à compléter en session dédiée future.
> Bootstrap : commit Étape 8 session N+2, 9 mai 2026.

---

## 1. But

Le `/bridge/` matérialise sur disque (et donc dans Git) les éléments de coordination strategist↔trader qui passaient jusqu'ici implicitement via la mémoire de session ou les briefs/handoffs. Objectifs :

- **Persistance contextuelle** : décisions verrouillées, engagements actifs, garde-fous, calendrier projet relus en début de chaque session.
- **Asynchronicité** : le strategist peut déposer un brief ou une question dans `inbox-trader.md` ; le trader répond dans `inbox-strategist.md`. Pas besoin que les deux soient connectés en même temps.
- **Traçabilité** : le log `decisions.md` consigne toutes les décisions cumulées par session, recherchable et auditable.
- **Templates** : briefs et reports suivent une trame standard pour réduire le coût rédactionnel et homogénéiser le rendu.

À compléter en session future avec exemples concrets et tooling (validation format, automation).

## 2. Structure du dossier

```
bridge/
├── PROTOCOL.md                  # ce document
├── inbox-trader.md              # messages strategist → trader (append-only)
├── inbox-strategist.md          # messages trader → strategist (append-only)
├── decisions.md                 # log décisions verrouillées (append-only, datées)
├── context/
│   ├── project_state.md         # état projet : phase, HEAD, tag, branches
│   ├── locked_decisions.md      # décisions design verrouillées (référençable par ID)
│   ├── engagements.md           # engagements stratège #1 à #N actifs
│   ├── garde_fous.md            # garde-fous opérationnels (ex : pas d'UI GitHub en session)
│   └── calendrier.md            # calendrier projet révisé
└── templates/
    ├── brief_strategist.md      # squelette brief strategist → trader
    ├── report_trader.md         # squelette report trader → strategist
    └── decision.md              # squelette entrée decisions.md
```

## 3. Format messages strategist → trader

> **À compléter session dédiée future.**
> Trame attendue (ébauche) : header (date, session, objectif), contexte, pre-flight checks, étapes, livrable, garde-fous, engagements, GO.
> Référence : briefs Phase 3b session N+1 et N+2 (migration + merge).

## 4. Format messages trader → strategist

> **À compléter session dédiée future.**
> Trame attendue (ébauche) : sections numérotées miroir du brief, état working tree final, pre-code-review #4-bis, écarts brief↔code signalés, hash commits produits, STOP/OK terminal.
> Référence : livrables agent N+1 et N+2.

## 5. Format `decisions.md`

> **À compléter session dédiée future.**
> Trame attendue (ébauche) : ID (`DEC-XXX`), date, session, titre, contexte, options évaluées, option retenue + justification, impact, statut (active/superseded), références commits.
> Activation log : à compter session N+3 (début audit modules <90%).

## 6. Routage et conventions

- **Append-only** : `inbox-trader.md`, `inbox-strategist.md`, `decisions.md` ne sont jamais réécrits, uniquement étendus en bas. Permet diff Git lisible et historique linéaire.
- **Context refresh** : `bridge/context/*.md` est la source de vérité du contexte projet. Doivent être actualisés à chaque session (sinon information stale).
- **Templates** : tout brief / report / decision suit le squelette `bridge/templates/*.md` correspondant.
- **Discipline non-overlap niveau 2** : si bascule connecteur GitHub MCP côté claude.ai, strategist et trader ne commitent **jamais en parallèle**. Le strategist annonce son commit avant de l'exécuter, le trader idem.

## 7. Engagement #7 — protocole bridge respecté

> **À activer post-validation niveau 1.**
>
> Une fois le protocole stabilisé (probablement après 2-3 sessions d'usage en mode niveau 1), un engagement stratège #7 sera ajouté à `CLAUDE.md` pour formaliser :
> "Le protocole `/bridge/` est respecté à chaque session : actualisation `context/`, log `decisions.md` pour toute décision verrouillée, format brief/report conforme `templates/`."

---

*Skeleton bootstrap — co-rédigé par Claude Strategist et Jean-Yves, session N+2, 9 mai 2026.*
