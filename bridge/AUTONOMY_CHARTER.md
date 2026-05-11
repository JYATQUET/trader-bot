# Charte d'autonomie Strategist↔Trader (`/bridge/` niveau 2a)

> Co-rédigée par Claude Strategist et Jean-Yves le 10 mai 2026 en
> clôture session N+3. À activer **post-Phase 3 close** (probable
> juillet 2026, début Phase 4 IBKR paper trading).
> Pour Phase 3b modules 11-14, **niveau 1 maintenu** (Jean-Yves
> arbitre chaque bascule Strategist↔Trader).

---

## 1. Objet

Définir les conditions sous lesquelles l'agent Strategist (Claude sur
claude.ai) et l'agent Trader (Claude Code local) peuvent travailler en
**continu sans intervention humaine systématique** entre chaque cycle
brief↔audit↔review.

L'objectif n'est **pas** de retirer Jean-Yves du loop, mais de
**décaler** son intervention vers les checkpoints décisionnels
réellement importants (Bucket A, modifs source, push, tag, GO de phase),
en laissant les opérations routinières (cycles d'audit successifs,
implémentation modulaire, tests unitaires) se dérouler en autonomie.

## 2. Niveaux de protocole

### Niveau 1 — Shuttle humain (statut actuel jusqu'à fin Phase 3)

- Jean-Yves bascule physiquement entre les sessions Code Strategist
  (claude.ai) et Trader (Claude Code local) à chaque jonction.
- Discipline non-overlap : un seul agent commit à la fois.
- Push toujours humain.
- Garde-fous du présent doc applicables mais peu sollicités.

### Niveau 2a — Async via GitHub MCP (cible Phase 4)

- **Strategist** : connecteur GitHub MCP activé côté claude.ai.
  Lecture/écriture directe sur le repo : `bridge/inbox-trader.md`,
  `bridge/decisions.md`, `docs/audits/*.md`, `IDEAS.md`,
  `bridge/context/*.md`. Pas de `git push` direct (pas de gh CLI
  côté Strategist) — passage par commits via API GitHub.
- **Trader** : `/loop 30m` ou MCP `scheduled-tasks` qui poll
  `bridge/inbox-trader.md`. Si nouveau message Strategist → exécute,
  commit, push, append réponse `bridge/inbox-strategist.md`.
- Latence : ~30 min côté Trader, à l'initiative côté Strategist.
- **Push toujours humain pour origin/main** ; Trader peut push sur
  branches feature, jamais sur main.

### Niveau 3 — Full autonome (non envisagé Phase 3-4)

Hors scope. Pas avant Phase 5 stable et validation paper trading.

## 3. Décisions auto-acceptables (sans intervention humaine)

Une décision est **auto-acceptable** par Strategist si TOUTES les
conditions sont remplies :

1. **Coverage cible atteinte** : module audité ≥ 90 % combiné
   stmt+branch (cible standard) OU plateau résiduel intégralement
   classé Bucket D avec justification §7-D explicite (chaîne
   d'appels remontée OU preuve algorithmique).
2. **Bucket A = 0** : aucun bug latent détecté.
3. **0 modification source** (`src/trader_bot/`, `configs/*.yaml`) :
   diff strict vide vs. brief commit.
4. **0 régression** sur la suite cumulée.
5. **Lint propre** : ruff All checks passed.
6. **Engagement #6 acquitté** : rapport coverage par fichier livré
   avec verdict structuré.
7. **Engagements #1, #2, #3, #4-bis acquittés** par auto-checklist
   Strategist (table de review #4-bis).

Si TOUTES les conditions sont remplies, Strategist peut auto-acquitter
en logguant DEC-XXX dans `bridge/decisions.md`.

## 4. Décisions exigeant intervention humaine (escalation Jean-Yves)

L'une des conditions ci-dessous **bloque** l'auto-acceptance et exige
arbitrage Jean-Yves explicite :

### 4.1 Bucket A détecté (bug latent)

Le Trader signale dans son rapport `audit_<module>.md` §9 un Bucket A.
Strategist :
- Ne logge PAS DEC-XXX auto.
- Notifie Jean-Yves via canal urgent (à définir : email / push
  notification / channel Slack / Telegram). **Sans canal urgent,
  niveau 2a ne peut pas être activé.**
- Stoppe le pipeline d'audits suivants tant que Bucket A non résolu.

### 4.2 Modification source proposée

Toute proposition de patch sur `src/trader_bot/` ou `configs/*.yaml`
(par Trader ou Strategist) :
- Exige PR explicite + revue Jean-Yves.
- Pas d'auto-merge.

### 4.3 `git push origin main` (toujours humain)

- Push sur main : Jean-Yves uniquement, terminal local.
- Push sur branches feature : Trader autorisé après validation
  Strategist.
- Force-push : interdit en niveau 2a (cf. GF-1, MEMORY garde-fous).

### 4.4 Tag annoté

- Création de tag : Jean-Yves uniquement.
- Push de tag : Jean-Yves uniquement.

### 4.5 Modifications structurantes

- `CLAUDE.md` : Jean-Yves uniquement.
- `bridge/PROTOCOL.md` : Jean-Yves uniquement.
- `bridge/AUTONOMY_CHARTER.md` (ce document) : Jean-Yves uniquement.
- `configs/strategy_shl_us_v1.1.yaml` : Jean-Yves uniquement.
- Phase transitions (3 → 4 → 5) : Jean-Yves explicite GO/No-Go.

### 4.6 Cycle WORK REQUIRED > 1 itération

Si un audit est `WORK REQUIRED` et que la session de re-travail
échoue (= 2e WORK REQUIRED consécutif sur le même module) :
escalation Jean-Yves obligatoire, pas de 3e tentative auto.

### 4.7 Bloqueur tooling

Régression IDEA-020 (pytest-cov), `ImportError numpy`, `coverage`
hang, etc. : Trader stoppe immédiatement, escalation Jean-Yves.

## 5. Garde-fous opérationnels niveau 2a

### GF-A1 — Daily summary append-only

`bridge/daily_summary.md` (à créer en activation niveau 2a) : à
chaque cycle complet (brief → audit → review → DEC), append une
ligne :

```
[YYYY-MM-DD HH:MM] DEC-XXX module=<x> coverage=<X.X%> verdict=<V> bucket_a=<n>
```

Jean-Yves lit ce fichier 5 minutes par jour pour audit rétrospectif.
Filet anti-drift.

### GF-A2 — Plafond coût

Côté Anthropic console Trader : plafond tokens/jour configurable.
Au-dessus : Trader stoppe et escalade.

### GF-A3 — Circuit breaker erreur

3 erreurs consécutives Trader (test failure, ruff failure, network
timeout > retries) : `/loop` s'arrête automatiquement, message
`bridge/inbox-strategist.md` "BLOQUÉ — circuit breaker, attendre
intervention humaine".

### GF-A4 — Rate limit `/loop`

Poll interval ≥ 30 min. Pas de tight loop. Pas de `/loop 1m`.

### GF-A5 — Audit log signed commits

Chaque commit Trader produit en niveau 2a doit être signé GPG (à
configurer côté Trader). Permet traçabilité forensique en cas
d'incident.

### GF-A6 — Sentinelle Bucket A

Dès qu'un rapport Trader contient le mot `BLOQUÉ` ou plus de 0
entrée Bucket A dans §9, escalation immédiate (canal urgent).

### GF-A7 — Pas de modif `bridge/AUTONOMY_CHARTER.md` auto

Ce document ne peut être modifié que par Jean-Yves directement.
Trader et Strategist le lisent mais ne le mutent pas.

## 6. Activation et désactivation

### Activation

1. Jean-Yves rédige + commit ce document (état initial).
2. Jean-Yves active le connecteur GitHub MCP côté claude.ai
   (settings).
3. Jean-Yves configure le canal urgent (email / push / Slack /
   Telegram) pour les escalations.
4. Jean-Yves active `/loop 30m` ou cron MCP côté Trader.
5. Jean-Yves observe sur 1-2 sessions, ajuste la charte si besoin.

### Désactivation immédiate

L'un de ces signaux **désactive auto** le niveau 2a :
- Bucket A détecté (cf. §4.1).
- Circuit breaker GF-A3 déclenché.
- Plafond coût GF-A2 atteint.
- Décision explicite Jean-Yves "stop loop".

Désactivation = retour niveau 1 (shuttle humain).

## 7. Engagement #7 — Protocole bridge respecté (statut)

L'engagement #7 (`bridge/PROTOCOL.md` §7, dormant à fin N+3) sera
**activé en même temps que le niveau 2a**. La présente charte
définit les conditions d'activation.

Tant que niveau 1 (Phase 3b modules 11-14, mai-juin 2026), engagement
#7 reste dormant.

## 8. Évolutions futures

- **Niveau 2b** (Trader auto-loop seul, Strategist en batch) :
  hors scope actuel, à reconsidérer si charge Phase 4 paper
  trading le justifie.
- **Niveau 3** (full autonome) : non envisagé.
- **Connecteur Linear / Jira** : éventuellement post-Phase 5 pour
  externaliser le tracking (au lieu d'IDEAS.md fichier-plat).
- **Slack / Telegram bot** pour escalation : à définir lors de
  l'activation niveau 2a.

## 9. Convention d'évolution de cette charte

Toute modification = nouvelle révision avec date + changelog en
fin de fichier (append-only). Jean-Yves seul peut modifier
(GF-A7).

---

## Changelog

- **v1.0** — 10 mai 2026 (clôture session N+3) — Première rédaction.
  Charte initiale, niveau 2a défini en cible Phase 4.

- **v1.1** — 10 mai 2026 (post-DEC-007, N+4) — Amendement architectural.
  - **Correction architecture réelle §2** : Strategist et Trader sont **TOUS DEUX dans Claude Code Desktop** (sessions distinctes nommées « Strategist #1 » et « Trader Agent #1 »), pas claude.ai + Code. Le mental-model erroné « Strategist sur claude.ai » a été corrigé par Jean-Yves capture d'écran 10 mai 2026.
  - **Conséquence §2 niveau 2a** : pas besoin d'activer un « connecteur GitHub MCP côté claude.ai » (§6 ligne 179 v1.0) — les deux sessions Code Desktop ont déjà accès git natif au repo local + remote GitHub. Le niveau 2a se ramène à : (a) automatisation du polling `bridge/inbox-*.md` côté Trader via `/loop` ou MCP scheduled-tasks, (b) capacité d'auto-acceptance Strategist sur les cycles routiniers conformément aux conditions §3.
  - **Discipline non-overlap §6 réinterprétée** : les 2 sessions Code Desktop opèrent sur le **même working directory** — donc les conflits commit/push entre Strategist et Trader sont **réels** (race conditions). Le `bridge/` files protocol + bascule Jean-Yves arbitre reste nécessaire. Niveau 2a n'enlève pas cette discipline, il l'automatise via polling asynchrone.
  - **Push policy §4.3 inchangée** : `git push origin main` reste réservé au terminal local de Jean-Yves. Les deux sessions Code Desktop peuvent commiter localement, le push est une opération séparée.
  - **Erratum DEC-001 → DEC-007** : mentions « Claude Strategist (claude.ai) » dans `bridge/decisions.md` sont inexactes. Convention append-only respectée — pas de réécriture rétroactive ; cet erratum v1.1 fait foi.
  - **Conventions UI Code Desktop ajoutées (§nouveau)** :
    - **Tasks panel** : utilisé côté Strategist ET Trader pour to-dos de session courante. Pas partagé via git. Locale per-session.
    - **Plan panel** : non utilisé. Overlap avec briefs durables `docs/briefs/*.md`.
    - **Preview panel** : usage différé à Phase 5 (dashboard FastAPI).
    - **Worktree/git panel** : surveiller diff avant commit.
  - **Dashboard projet ajouté (§nouveau)** : `STATUS.md` à la racine du repo synthétise l'état projet en 1 coup d'œil. Maintenu par Strategist à chaque jalon décisionnel (DEC-XXX milestone).
  - **Garde-fou ajouté côté `bridge/context/garde_fous.md`** : **GF-7 — Vérifier l'architecture opérationnelle réelle en début de session** (capture d'écran ou question explicite si ambiguïté).
  - **Note méta** : 7 cycles (DEC-001 → DEC-007) ont été menés avec un mental-model erroné sans détection plus tôt. Signal #4-bis pour Strategist. Renforcement durable via GF-7.

---

*Charte d'autonomie co-rédigée par Claude Strategist et Jean-Yves,
session N+3 clôture (v1.0) puis N+4 amendement architectural (v1.1).*
