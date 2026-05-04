# IDEAS.md — pistes d'optimisation à valider

> Ce fichier collecte les idées d'évolution / optimisation que je (Claude
> Code) repère pendant l'implémentation. **Aucune n'est appliquée sans
> validation explicite du propriétaire.** La stratégie SHL-US v1.1 est
> volontairement déterministe et ne doit pas être tunée à la volée.

## Format

Chaque entrée :
- **Phase observée** : où l'idée est apparue
- **Contexte** : ce qui a déclenché la réflexion
- **Idée** : la modification proposée
- **Risque** : ce qui peut casser si on l'applique
- **Décision** : `pending` / `approved` / `rejected` (+ date)

---

## Entrées

### IDEA-001 — Biais de survie de l'univers (Phase 1)
- **Contexte** : la liste S&P 500 / Nasdaq 100 scrapée aujourd'hui exclut
  les sociétés sorties de l'indice (faillites, rachats). Tout backtest
  Phase 3 sera biaisé positivement.
- **Idée** : passer à Polygon en Phase 2 et utiliser leur historique
  d'index constituents par date. Pour Phase 1/3, snapshot daté + warning
  explicite dans le rapport de backtest.
- **Risque** : Polygon payant ; complexité supplémentaire.
- **Décision** : `pending` — à reprendre début Phase 2.

### IDEA-002 — Clustering pivot pairwise / hierarchical (Phase 2)
- **Phase observée** : Phase 2, design pivot v2.
- **Contexte** : l'algo de clustering retenu pour `pivot.py` est
  *greedy single-pass* (ascendant), avec une *Pass 2* descendante en
  cross-validation et un WARN log si les deux passes divergent.
  Le greedy est sensible à l'ordre quand une chaîne de swings
  voisins respecte la tolérance pairwise mais pas globalement.
- **Idée** : remplacer le greedy par un clustering hierarchique
  (linkage complet, métrique = distance prix relative, cutoff =
  `max_spread_pct`). Élimine la dépendance à l'ordre, plus robuste
  aux chaînes longues.
- **Risque** : complexité algorithmique (`O(n²)` vs `O(n log n)`),
  mais sur ≤ 26 swings le coût reste négligeable. Plus de surface
  d'erreur ; Phase 3 backtest pourrait comparer les deux approches A/B.
- **Décision** : `pending` — à proposer après que pivot.py greedy v2
  soit livré et que le WARN log de Pass 2 ait remonté assez d'occurrences
  réelles pour quantifier le besoin.

### IDEA-004 — Multi-timeframe pivot detection (Phase 3+)
- **Phase observée** : Phase 2, validation TradingView des cas-tests
  pivot (round 4).
- **Contexte** : pendant la review TV, certains pivots significatifs
  sont apparus plus clairs en daily qu'en hebdo. Cas exemplaire :
  **NVDA 2024-02-09** — touches multiples au niveau ~$72 en daily
  (6 → 22 février 2024), mais en hebdo les touches sont trop proches
  dans le temps pour qualifier (`< min_separation_weeks=5`).
  Citation Froment (méthodologie de référence) : *« Il faut zoomer
  pour vérifier une cassure. »*
- **Trade-off** :
  - Détection daily seule = trop de bruit, faux signaux.
  - Détection hebdo seule = on rate des opportunités comme
    NVDA 2024-02-09.
  - Détection hybride = potentiellement le meilleur, mais à calibrer.
- **Décision Phase 2 (locked Q-pivot-tf, voir CLAUDE.md)** : conserver
  la détection HEBDO uniquement (comportement actuel SHL-US v1.1).
  Quantifier les trades manqués en Phase 3 backtest.
- **Décision potentielle Phase 3+** : si le backtest montre que > 30 %
  des opportunités du chartiste humain sont manquées, ajouter un
  détecteur daily comme fallback ou complément.
- **Implémentation possible** :
  - Variante `B3-daily` avec `lookback_days=130`,
    `min_separation_days=15`.
  - Soit en cascade : si pivot hebdo trouvé → utiliser ; sinon essayer
    daily.
  - Soit en parallèle : retourner les deux pivots, downstream choisit.
- **Décision** : `OPEN` — à reprendre après Phase 3 backtest, pas
  avant.

### IDEA-006 — Tie-break #4 par side : valider en Phase 3 backtest
- **Phase observée** : Phase 2, design pivot v5 (round 5).
- **Contexte** : la v4 du tie-break #4 favorisait, pour bearish,
  les pivots ``<= current_close`` (support encore intact). Cette
  logique inversait l'intention de FILTER A3, qui cherche **le
  support déjà cassé** (signal de changement de régime macro). La
  v5 unifie : ``preferred = pivot.value >= current_close`` dans les
  deux modes, mais le sens chartiste diffère (résistance future à
  briser pour bullish ; support déjà cassé pour bearish). Cas-test
  ancré : ^GSPC 2022-04-29 — la v4 retournait $4 119 (support
  intact), la v5 retourne $4 513 (support cassé), conforme à
  l'attente A3.
- **Idée** : valider en Phase 3 backtest que le nouveau tie-break
  capture mieux les changements de régime macro (transitions
  bull → bear ou bear → bull). Métriques à instrumenter : précision
  du signal A3, fréquence des faux positifs / faux négatifs,
  corrélation entre ``weeks_since_last_touch`` et la qualité du
  signal.
- **Risque** : si la nouvelle logique sur-déclenche A3 (trop de
  régimes "broken" détectés par excès), le bot peut entrer en
  STANDBY trop souvent. À mesurer en backtest.
- **Plan B si Phase 3 montre un problème** :
  - Re-splitter en deux fonctions distinctes : ``_tiebreak_b3`` et
    ``_tiebreak_a3`` avec sémantiques propres.
  - Ou ajouter un paramètre ``prefer_broken: bool`` à
    ``detect_pivot_horizontal`` (B3=False, A3=True) qui contrôle
    explicitement la préférence.
- **Décision** : `pending` — à reprendre après Phase 3 backtest avec
  les métriques ci-dessus.

### IDEA-007 — Sort key recency : asymétrie pro-bullish à valider en backtest A3
- **Phase observée** : Phase 2, design pivot v5 round 5bis (cas 5
  ^GSPC 2022-04-29).
- **Contexte** : le critère #2 du sort key (`-max_date_ord` =
  "most recent wins") a la même asymétrie cachée que l'ancien
  tie-break #4 corrigé en round 5. Pour B3 (entrée bullish), un
  pivot récent est meilleur (la résistance qu'on vient de tester est
  celle qu'on va casser). Pour A3 (régime check bearish), un pivot
  plus ancien et déjà cassé peut parfois être plus informatif qu'un
  pivot récent encore en cours de test.
- **État actuel (v5 round 5bis)** : sort key inchangé `(−touches,
  −recency, spread, distance)`. Pour cas 5 ^GSPC 2022-04-29, on
  retourne $4 119 (support en cours de cassure) plutôt que $4 513
  (support cassé en février, à la limite des 8 semaines A3).
  Décision propriétaire : c'est le bon comportement parce que le
  signal "support broken in the last 8 weeks" doit refléter la
  cassure la plus récente, pas la plus ancienne.
- **Hypothèse à valider en Phase 3 backtest** : la combinaison
  actuelle (recency wins + tie-break #4 splitté par side) capture-
  t-elle correctement les signaux A3 sur l'historique 5 ans ?
  Métriques à instrumenter :
  - Fréquence des STANDBY déclenchés par A3
  - Vrais positifs (régime baissier confirmé sur 8 semaines suivantes)
  - Faux positifs (rebond rapide après le STANDBY)
- **Plan B si le backtest montre un problème** :
  - Option 5α : élever la préférence de side (`>= current_close`)
    en critère #1bis du sort key, AVANT recency.
  - Option 5β : inverser le critère recency pour bearish (older
    wins) — symétrie cassée mais simple.
  - Option ad hoc : ajouter un paramètre `prefer_older: bool` à
    `detect_pivot_horizontal` (B3=False, A3=True).
- **Décision** : `OPEN` — à reprendre après Phase 3 backtest.

### IDEA-005 — Cas-test bearish A3 — TSLA support $176 cassé fin 2022
- **Phase observée** : Phase 2, validation TV cas-test pivot 4 (TSLA
  2022-12-15).
- **Contexte** : pendant la review du cas TSLA 2022-12-15 (qui retourne
  `None` côté bullish car bear market sans résistance horizontale), le
  propriétaire a observé qu'un **support à ~$176 a été testé puis
  cassé** sur la même période. C'est exactement le profil d'un pivot
  bearish A3 (cassure d'un creux multi-tested) — utile comme cas-test
  symétrique aux cas bullish quand on activera A3.
- **Idée** : ajouter un cas-test 8 (ou 4-bis) au design pivot quand
  l'algo bullish sera validé : TSLA bearish autour de novembre 2022,
  pivot attendu ~$176, validation TV.
- **Risque** : aucun — c'est un *additional test*, pas un changement
  de comportement.
- **Décision** : `pending` — à reprendre après livraison de
  `strategy/pivot.py` (couvrir d'abord le bullish, puis ajouter le
  cas bearish).

### IDEA-009 — coverage tooling — coverage.py 7.x casse import numpy sur Python 3.12 / Windows
- **Phase observée** : Phase 3b, livraison module 6 (`order_engine.py`,
  commit `157185a`).
- **Type** : tooling debt (cousin de IDEA-008 sur le PYTHONPATH
  worktree).
- **Contexte** : toute invocation du tracer `coverage.py 7.13.5`
  (`pytest --cov`, `coverage run` direct, `COVERAGE_CORE=sysmon`,
  `--rcfile branch=False`) provoque une `ImportError: cannot load
  module more than once per process` au moment de l'import de
  `numpy._core._multiarray_umath`. Conséquence : aucun rapport de
  coverage automatisé ne peut être généré sur ce poste, même pour
  un seul fichier strategy isolé. Reproduit sur Python 3.12.3,
  numpy 2.x, coverage 7.13.5, Windows 11.
- **Impact** : reports coverage automatiques indisponibles. Inspection
  manuelle (table de mapping branches ↔ tests) reste acceptable pour
  les modules courts (≤ ~200 LOC, peu de branches), KO pour les
  modules plus volumineux à venir Phase 3b — notamment le runner
  (module 11) et le reporting / métriques (Phase 3 backtest engine).
- **Workaround actuel** : inspection manuelle documentée par module
  (cf. récap module 6 / commit `157185a` pour le format).
- **Idée** : trois pistes à explorer dans l'ordre :
  1. Pinner numpy à une version compatible avec le tracer C de
     coverage.py (vérifier la matrice numpy 1.26 / 2.0 / 2.1).
  2. Ou attendre coverage.py ≥ 7.14 + activer `COVERAGE_CORE=sysmon`
     sans `branch = true` (le mode sys.monitoring de Python 3.12+
     ne traçait pas les branches sur 7.13).
  3. Ou exécuter coverage dans un sous-process WSL où l'incident ne
     se reproduit pas (à confirmer).
- **Risque** : aucun pour la stratégie. Risque uniquement sur la
  qualité de la mesure : si on relâche le seuil 90 % de coverage
  par défaut, on perd un garde-fou.
- **Priorité fix** : **avant module 11 (runner)** — au-delà de ~300
  LOC, l'inspection manuelle devient insuffisante et le risque de
  branche oubliée trop élevé. Plus tôt si possible.
- **Décision** : `closed` (4 mai 2026).

#### Conclusion (4 mai 2026)

Non-reproductible avec stack actuelle : Python 3.12.3 + Windows 11 +
pytest-cov 7.1.0 + coverage 7.13.5 + numpy 2.4.4. Aucune erreur
d'import, aucun warning bloquant. Hypothèse de fond : coverage ≥ 7.4 a
bifurqué vers `sys.monitoring` (PEP 669) sur Py3.12, contournant le bug
historique `sys.gettrace()` avec numpy. Probe rapporté dans
`docs/probes/idea_020_probe_report.md`. Workflow standard documenté
dans `docs/coverage_tooling_setup.md`. WSL2 / Docker / Slipcover
restent en réserve §5 du doc tooling si régression future.

**Note méta numérotation** : cette IDEA est référencée IDEA-020 dans le
repo officiel post-merge (cf. `IDEAS.md` du working tree main).
Renumbering à traiter dans la session merge
`claude/stoic-hawking-2b36ed` → `main`.

### IDEA-012 — Casing asymétrique events module 6 (CLOSED)
- **Phase observée** : Phase 3b, livraison module 6 (`order_engine.py`,
  commit `157185a`).
- **Type** : tooling debt / convention.
- **Contexte** : modules 4-5 émettent leurs events en
  SCREAMING_SNAKE_CASE (R1_HIT, REGIME_ENTERED, etc.) ; module 6 a
  livré `order_executed` / `order_cancelled` en lower_snake_case par
  fidélité au brief original. Asymétrie esthétique sans impact
  fonctionnel mais empêche un Literal type homogène.
- **Idée** : renommer les 2 valeurs lower_snake en SCREAMING_SNAKE
  partout (Literal, émission événements, tests, dictionnaires de
  mapping en aval).
- **Risque** : très faible — rename mécanique, aucun changement
  sémantique. Surface élargie pendant pre-code module 9 (Round 4
  arbitrage Surface #1) : 5 fichiers au lieu des 3 listés au brief
  module 9 §10 (les 2 manquants étant `trade_log.py` qui mappe
  `_PHASE_TRANSITIONS["order_executed"]` et `test_trade_log.py` avec
  ~26 occurrences string literal).
- **Décision** : `closed` — résolu en Cycle 1 du module 9
  portfolio_engine, commit `4fde0e2`. 412 tests verts post-rename,
  zéro régression. Brief module 9 §10 sera amendé en v1.1 pour
  refléter le périmètre 5 fichiers découvert lors du pre-code.
