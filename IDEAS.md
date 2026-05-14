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

## IDEA-008 — Tooling debt: worktree + editable install silent test failures

**Status** : Open — palliative active
**Severity** : Medium (near-miss material, workaround stable)
**Discovery** : Phase 3b module 1 (`levels.py` entry_max), agent Trader, 3 mai 2026
**Permanent fix target** : Après Phase 3b module 2 (`swing_lows.py`)
**Linked doc** : `docs/phase_3b_tooling_dette.md`

### Issue

Le venv principal du projet a `trader_bot` installé via `pip install -e .` pointant vers `dev/trader-bot/src/`. Quand on travaille dans un worktree Git (`dev/trader-bot.worktrees/<branch>/`), `pytest` lancé depuis ce worktree charge silencieusement le code du repo principal, pas les éditions du worktree. Conséquence : tests verts sur du code non testé.

### Workaround

Avant chaque `pytest` depuis un worktree : `PYTHONPATH=<worktree>/src pytest ...` après vérification via `python -c "import trader_bot.strategy.<module> as M; print(M.__file__)"`. Inclus dans chaque brief module à partir de `swing_lows.py`.

### Permanent fix candidates

Voir `docs/phase_3b_tooling_dette.md` pour analyse comparée. Recommandation provisoire : option A (venv per-worktree).

### Trigger

Après livraison `swing_lows.py` (module 2/14). Pas plus tard sinon dette accumulée matérielle.

## IDEA-009 — Spec rectification §6.2: HYPER_CLIMAX compound branch (v1.0 → v1.1 → v1.2 final)

**Status** : Closed — rectification finale appliquée v1.2
**Severity** : Medium-High (logique de détection régime, deux tentatives nécessaires)
**Discovery** : Phase 3b module 3 (`regimes.py`), agent Trader, 3 mai 2026
**Locked** : Q5.14 v2 (`q5_weekly_stairs_design.md` v1.2) + REG-Q6 v2 (brief `regimes.py` v1.2)

### Issue trail

**v1.0 (spec source originale)** : la branche HYPER_CLIMAX compound était définie comme :
bar_range_R(T) > 3.0  AND  amp_R(1) > 4.5

Sous la définition §6.1, `amp_R(1) ≡ bar_range_R(T)` par identité mathématique. Le AND était redondant. Branche 2 = dead code.

**v1.1 (premier patch — INCOMPLET)** : `amp_R(1)` → `amp_R(2)`. Mais `amplitude_R(N)` est non-décroissant en N par construction (preuve : la fenêtre N2 contient strictement la fenêtre N1 quand N1 < N2). Donc `amp_R(2) > 4.5` implique `amp_R(3) > 4.5` qui fait fire la branche 1 en premier. Branche 2 = dead code masqué.

**v1.2 (rectification finale)** : `amp_R(2)` → `gain_R(2, ending=T-1)`. La métrique correcte est un **gain directionnel close-close** (signé, non monotone en N), distinct d'`amplitude_R`. Branche 2 véritablement indépendante de branche 1 par construction.

### Detection

Agent Trader a bloqué deux fois avant code :
- Round 1 : détection identité amp_R(1) ≡ bar_range_R(T) en analysant les setups de tests #10/#11
- Round 2 : détection monotonicité d'amp_R(N) après lecture du brief v1.1

À chaque round, l'agent a fourni une preuve mathématique stricte avant de proposer une résolution. Discipline exemplaire qui a sauvé deux régressions silencieuses.

### Resolution v1.2

**Lecture retenue** : la formation source [Source: Sortir_de_position__Fond_Blanc_] décrit l'hyper-climax 1-barre comme "1 barre > 3R **avec >4.5R de gains**". Le mot "gains" pointe explicitement vers une mesure directionnelle close-close, pas une amplitude max-min. La spec Phase 3a v1.0 avait mal traduit "gains" par "amplitude".

**Métrique introduite** :
gain_R(N, ending_at) = (close(ending_at) - close(ending_at - N)) / R_initial

Signée, non monotone en N, distincte d'`amplitude_R`.

**Branche 2 v1.2** :
bar_range_R(T) > 3.0  AND  gain_R(N=2, ending=T-1) > 4.5

L'ancrage `ending=T-1` (n'incluant pas T) garantit l'indépendance vis-à-vis de `bar_range_R(T)` et `amp_R(N)`.

### Documents mis à jour

- `q5_weekly_stairs_design.md` v1.0 → v1.1 → v1.2 (§6.1 helper gain_R, §6.2 condition v1.2, §12.2 param renommé, Q5.14 v2 mis à jour, glossaire enrichi avec preuve monotonicité d'amp_R)
- Brief `regimes.py` v1.0 → v1.1 → v1.2 (REG-Q6 v2 + tests #11-22 reformulés)
- Param YAML : `hyper_climax_amp_1w` → `hyper_climax_amp_2w` → `hyper_climax_gain_2w` (final)

Aucun seuil chiffré modifié (4.5R, 3.0R, 3.5R inchangés). Modification structurelle = changement de métrique seulement.

### Lessons learned

1. **Monotonicité des fonctions composées** : tester systématiquement l'indépendance des conditions AND/OR. Pour deux conditions sur la même métrique avec des paramètres différents (typique : `f(a) > X AND f(b) > Y`), vérifier qu'il existe des configurations satisfaisant l'une sans l'autre.

2. **Sémantique vs syntaxe de spec** : "amplitude" et "gain" semblent interchangeables en langue naturelle mais sont mathématiquement distincts. La traduction code-spec doit préserver la sémantique, pas juste la syntaxe.

3. **Discipline anti-monotonicité** : Claude Strategist intègre désormais dans les briefs Phase 3b suivants un stress-test mathématique sur les conditions composées avant publication.

### Trigger pour lessons learned

Si une troisième dérive du même type apparaît sur un module suivant (4-14), envisager un round de relecture systématique des sections §3-§7 du design Q5 par un binôme stratège-agent avant de produire les briefs.

## IDEAs ouvertes — Module 7 corporate_actions (Rounds 1 + 2)

### IDEA-010 — Merger/Acquisition support
- **Statut** : Open
- **Priorité** : P3 (post-V1)
- **Origine** : Round 1, CA-Q13 (OUT_OF_SCOPE V1)
- **Description** : Gestion des fusions/acquisitions cash ou stock-for-stock pendant un trade ouvert. Cas typique : ticker A absorbé par ticker B avec ratio d'échange. Non couvert V1 (rare sur S&P 500 + Nasdaq 100, ~1-3 cas/an).
- **Phase de validation** : Phase 4 ou post-V1 si fréquence backtest 5 ans le justifie.

### IDEA-011 — Spinoff support
- **Statut** : Open
- **Priorité** : P3 (post-V1)
- **Origine** : Round 1, CA-Q14 (OUT_OF_SCOPE V1)
- **Description** : Gestion des spinoffs (entreprise mère distribue actions d'une filiale aux actionnaires). Impact : nouvelle position sur ticker spinoff + ajustement valeur position mère. Complexité : nécessite tracking 2 positions liées. Non couvert V1.
- **Phase de validation** : Phase 4 ou post-V1.

### IDEA-012 — Relooking events module 6 en SCREAMING_SNAKE_CASE
- **Statut** : Closed — résolu Cycle 1 module 9, commit `4fde0e2` (4 mai 2026)
- **Priorité** : P2 (cohérence)
- **Origine** : Round 1, CA-Q3
- **Description** : Module 6 (order_engine) utilise lower_snake_case pour ses events (`order_executed`, `order_cancelled`) alors que modules 4-5-7 utilisent SCREAMING_SNAKE_CASE (`R1_HIT`, `REGIME_ENTERED`, `SPLIT_APPLIED`, etc.). Refactor cosmétique pour cohérence : `order_executed` → `ORDER_EXECUTED`, `order_cancelled` → `ORDER_CANCELLED`.
- **Impact** : tests module 6 à mettre à jour, sérialisation trade_log à vérifier.
- **Résolution** : refactor `order_executed`/`order_cancelled` → `ORDER_EXECUTED`/`ORDER_CANCELLED` étendu à 5 fichiers (les 3 listés au brief module 9 §10 + `trade_log.py` mappage `_PHASE_TRANSITIONS` + `test_trade_log.py` ~26 occurrences). 412 tests verts post-rename, zéro régression. Brief module 9 §10 amendé en v1.1.
- **Phase de validation** : N/A (résolu).

### IDEA-013 — Earnings BMO/AMC distinction
- **Statut** : Open
- **Priorité** : P2 (V2)
- **Origine** : Round 1, CA-Q7
- **Description** : V1 traite `earnings_date` tel que livré par yfinance, sans distinction Before Market Open (BMO) vs After Market Close (AMC). Or :
  - **BMO J** : earnings publiée avant l'open J → eve = J-1 (sortie au close J-1) ✓ logique actuelle
  - **AMC J** : earnings publiée après le close J → eve "réelle" = J (sortie au close J), pas J-1
  V1 sortira systématiquement à J-1, donc rate la dernière journée de gain potentiel pour les AMC.
- **Impact attendu** : optimisation marginale, à mesurer empiriquement Phase 3 backtest.
- **Phase de validation** : V2 post-backtest 5 ans si edge mesurable.

### IDEA-014 — Earnings P3/P4 paranoid exit configurable
- **Statut** : Open
- **Priorité** : P3 (post-backtest 5 ans)
- **Origine** : Round 1, CA-Q9
- **Description** : V1 respect strict du design `state_machine_design.md` §6.2 — aucune action automatique sur earnings en P2/P3/P4 (le stop physique BE protège). Hypothèse : un gap-down post-earnings de 30% en P3 fait perdre le capital protégé entre BE et le close gap. Option configurable : `paranoid_earnings_exit_in_p3p4: bool` qui force exit at close J-1 même en P2-P4.
- **Impact attendu** : trade-off entre protection extrême et runner perdu sur les bons earnings (gap up 10%+).
- **Phase de validation** : Phase 3 post-backtest si analyse révèle des gap-downs P3/P4 catastrophiques.

---

### IDEA-015 — Utiliser FMP pour récupérer les données financières
- **Statut** : Open
- **Priorité** : P3 (post-backtest 5 ans)
- **Origine** : introduit par Jean-Yves Atquet
- **Description** : il semblerait que cet API soit plus performante que celle de Yahoo Finance. A tester.
- **Impact attendu** : gain de performance
- **Phase de validation** : A discuter
https://site.financialmodelingprep.com/developer/docs

---

## IDEAs ouvertes / fermées — Module 10 backtest/clock + data_feeder (Rounds 1 + 2 + 3)

### IDEA-016 — Pré-resampling weekly à l'init DataFeeder
- **Statut** : Closed — adopté Round 2 R2-6, livré commit `07c1640` (4 mai 2026)
- **Priorité** : —
- **Origine** : Round 1 module 10, FEED-Q1 trade-off mémoire/perf
- **Description** : Le DataFeeder précompute les bundles weekly à l'init (post-load daily), une fois pour toutes. Stockage `_weekly_bundles: dict[str, pd.DataFrame]` parallèle à `_daily_bundles`. Permet O(log N) accès `weekly_history(ticker, as_of)` runtime via DataFrame slice (vs O(N) resample on-the-fly chaque vendredi).
- **Justification adoption** :
  - Coût RAM ~12 MB additionnel pour 600 tickers (12 MB acceptable, total ~72 MB)
  - Gain perf substantiel : ~150k re-resample évités sur 5 ans backtest (600 tickers × 250 vendredis)
  - Cohérent cible B4.6 (< 30 min pour 5 ans × 600 tickers)
- **Implémentation** : Round 2 R2-6 design + pseudo-code §4.1 step 4 livré v1.1 brief `data_feeder.py`. Tests `test_data_feeder.py` valident le comportement post-livraison.
- **Trigger lessons learned** : si Phase 4 IBKR live nécessite un DataFeeder différent (streaming bars), reconsidérer le pré-resampling (probablement on-demand côté live).

### IDEA-017 — Fenêtre rolling weekly_history pour réduire RAM
- **Statut** : Open
- **Priorité** : P3 (optimisation conditionnelle)
- **Origine** : Round 1 module 10, FEED-Q4 trade-off RAM
- **Description** : Limiter `weekly_history(ticker, as_of)` à une fenêtre rolling (e.g. 200 weeks max au lieu de tout l'historique disponible). Réduit la mémoire de ~12 MB à ~5 MB pour 600 tickers. Cohérent avec le besoin réel des modules amont (filters/levels/score consomment typiquement 50-100 weeks max).
- **Risque** : si un module futur (e.g. analyse pivot multi-année) a besoin de plus de 200 weeks, fail silencieux.
- **Phase de validation** : post-premier backtest tournant Phase 3, si profil RAM problématique sur 600 tickers ou si on veut scaler à 1500 tickers (Russell 2000).
- **Trigger** : analyse `psutil.Process().memory_info()` pendant un backtest 5 ans, comparaison eager vs rolling.

### IDEA-018 — `add_trading_days(d, n)` méthode utilitaire Clock
- **Statut** : Open
- **Priorité** : P2 (à évaluer module 11)
- **Origine** : Round 2 module 10, R2-12 (reporté Phase 3)
- **Description** : Ajouter une méthode `Clock.add_trading_days(day, n)` qui retourne le n-ième trading day après (n>0) ou avant (n<0) `day`. Utile pour arithmétique calendaire dans le runner ou les modules stratégie (e.g. "stop dormant après 12 weeks d'inactivité" = 12 × 5 trading days). Phase 3 first-pass : runner itère directement `clock.trading_dates` et n'a pas besoin de cette méthode. À évaluer module 11.
- **Implémentation possible** : `bisect_left(self.trading_dates, day) + n` avec garde-fous bornes (KeyError si index hors range).
- **Risque** : aucun, additive non-breaking.
- **Phase de validation** : module 11 (runner). Si besoin émerge → ajout Clock + extension Protocol + 1-2 tests. Si pas de besoin module 11 → reporter Phase 4.

### IDEA-019 — `last_trading_day_of_week(d)` pour vendredi férié
- **Statut** : Open
- **Priorité** : P3 (raffinement post-backtest)
- **Origine** : Round 2 module 10, R2-13 + design `backtest_engine_design.md` §5.1 caveat
- **Description** : Pour les semaines où le vendredi est férié US (ex. Good Friday), Phase 3 first-pass évalue uniquement les vrais vendredis : `clock.is_friday(d)` retourne `False` et la weekly close logic est skippée pour cette semaine. Acceptable mais introduit un biais (perte d'opportunité ~1-2 semaines/an). Raffinement possible : ajouter `last_trading_day_of_week(d)` qui retourne le dernier jour de bourse de la semaine de `d` (typiquement jeudi si vendredi férié), et utiliser ce jour pour déclencher la weekly close logic.
- **Risque** : changement de comportement runner non-trivial. Nécessite révision pseudo-code design §3.1 et probablement tests integration module 11.
- **Phase de validation** : Phase 4 ou si analyse backtest Phase 3 révèle un biais matériel (>0.5% PnL annuel attribuable aux vendredis fériés).
- **Trigger** : analyse post-backtest des semaines manquées (compteur dédié à instrumenter dans le reporting Phase 3).

### IDEA-020 — Coverage tooling Py3.12/Win
- **Statut** : Closed — non-reproductible (4 mai 2026)
- **Priorité** : —
- **Origine** : Phase 3b modules 6-10 (validation coverage par inspection manuelle, non-tooling)
- **Description** : Sur l'environnement de dev actuel (Python 3.12 + Windows), `pytest-cov` n'est pas opérationnel (incompatibilité ou config requise). Conséquence : la validation coverage cible ≥ 90% par module est faite par **inspection manuelle** des branches couvertes par les tests. Acceptable pour modules 6-10 (taille limitée, branches énumérables), mais devient fragile pour le module 11 (runner) qui orchestre 1-10 en boucle complète avec centaines de chemins d'exécution potentiels et combinatoires d'edge cases.
- **Impact si non résolu** (constaté avant probe) :
  - Coverage validation module 11 par inspection manuelle = risque sous-couverture silencieuse élevé
  - Impossible de quantifier la couverture cumulée Phase 3b (cumul 528 tests sans métrique de coverage cumulée)
  - Pas de contrôle régression coverage entre modules
- **Options de résolution évaluées** (pré-probe) :
  - **Option (a) WSL2 dev environment** : Linux subsystem dans Windows, environnement complet pytest-cov natif. Effort 2-4h. Recommandée stratège.
  - **Option (b) Docker container CI** : conteneur Linux pour exécution tests + coverage. Effort 4-8h. Reproductibilité CI.
  - **Option (c) Tooling alternatif** : Slipcover ou autre coverage tool compatible Win/Py3.12. Effort 2-6h investigation.

#### Conclusion (4 mai 2026) — Closed non-reproductible

Probe d'investigation réalisée le 4 mai 2026 dans un worktree détaché sur HEAD `07c1640` (cf. `docs/probes/idea_020_probe_report.md`).

**Résultat** : `pytest --cov` fonctionne nativement sur la stack actuelle. Aucune erreur d'import numpy, aucun warning bloquant.

**Stack validée** : Python 3.12.3 / Windows 11 / `pytest-cov` 7.1.0 / `coverage` 7.13.5 / `numpy` 2.4.4.

**Chiffres mesurés** :
- Suite cumul Phase 3b : 528/528 tests verts en 16 s
- Coverage cumul (statement + branch) : **93.5 %**
- Module 10 rétroactif : `clock.py` 100 %, `data_feeder.py` 97.3 %, cumul 97.9 % (cible 90 %)

**Hypothèse de fond** : `coverage` ≥ 7.4 a bifurqué vers `sys.monitoring` (PEP 669) sur Py3.12, contournant le bug historique `sys.gettrace()` avec numpy qui était à l'origine de l'incompatibilité observée modules 6-10.

**Workflow standard documenté** : `docs/coverage_tooling_setup.md` (commandes par usage, config attendue, troubleshooting). WSL2 / Docker / Slipcover restent en réserve §5 du doc tooling si régression future.

**Engagement procédural** : la probe a révélé 5 modules production sous 90 % de coverage invisibles par inspection manuelle (`filters.py` 84.3 %, `trade_log.py` 85.6 %, `pivot.py` 87.4 %, `providers.py` 88.0 %, `score.py` 89.1 %). Engagement stratège #6 ajouté à `CLAUDE.md` : à compter du module 11, rapport coverage par fichier livré obligatoire au handoff. Audit modules <90% à programmer avant brief module 11.

- **Note méta numérotation** : cette IDEA était auparavant référencée par erreur "IDEA-009" dans le mini-handoff module 10 et les briefs Round 1+2 module 10. Numérotation rectifiée IDEA-020 (IDEA-009 du repo officiel = HYPER_CLIMAX rectification CLOSED, conflit numérotation).

### IDEA-021 — `pandas_market_calendars` NYSE comme source authoritative trading_dates
- **Statut** : Open
- **Priorité** : P3 (Phase 4)
- **Origine** : Round 1 module 10, CLK-Q1 (alternative B4.5)
- **Description** : Phase 3 utilise `trading_dates` inférés en union des bundles OHLCV (B4.5, cohérent CLK-Q1 R2-1). Alternative possible : utiliser `pandas_market_calendars` NYSE (lib déjà dep depuis earnings module 7) comme source authoritative du calendrier de bourse, plutôt que d'inférer depuis les données. Avantages :
  - Calendrier "officiel" indépendant de la qualité du fetch yfinance
  - Détection explicite des early-close (Black Friday, Christmas Eve) — utile pour Phase 4 live
  - Holiday-only weeks (DB6 design) gérées proprement (pas seulement par exclusion data)
- **Risque** : changement de source `trading_dates` peut altérer subtilement les tests et le comportement runner. À confronter vs B4.5 (calendrier inferred) en backtest A/B Phase 4.
- **Phase de validation** : Phase 4 IBKR live. Le DataFeeder Phase 4 (différent du Phase 3) pourra utiliser `pandas_market_calendars` directement comme source primaire, avec `OHLCVCache` consulté uniquement pour les bars (pas le calendrier).
- **Note méta** : cette IDEA était auparavant référencée par erreur "IDEA-015" dans les briefs Round 1+2 module 10. Numérotation rectifiée IDEA-021 (IDEA-015 du repo officiel = FMP API Jean-Yves, conflit numérotation).

### IDEA-022 — Rugosité typage : `_no_climax_run` retourne `np.bool_` sur la branche `consecutive_up=True`
- **Statut** : Open
- **Priorité** : P3 (cosmétique typage, non-bloquant Phase 3)
- **Origine** : Audit `filters.py` session N+3 (rapport `docs/audits/audit_filters.md` §10.4, livraison Trader `970568a` du 10 mai 2026, review #4-bis Strategist).
- **Description** : Dans `src/trader_bot/strategy/filters.py::_no_climax_run`, le chemin `consecutive_up=True` (ligne 532) retourne `gain <= cfg.gain_max_pct` où `gain` provient de `closes = sub["close"].to_numpy()`. La comparaison renvoie `np.bool_` plutôt que `bool` Python natif. Les deux autres sorties de la fonction (FAIL-OPEN `len(sub) < cfg.consecutive_up_weeks + 1` l. 526 → `True` natif ; `not consecutive_up` l. 530 → `True` natif) sont cohérentes Python natif. Sémantique préservée (`all()` et truthy-check traitent identiquement les deux), mais asymétrie de type observable.
  - Symptôme constaté lors de l'audit : test Bucket B-7 a dû utiliser `assert bool(sub_results["d1"]) is False` plutôt que `assert sub_results["d1"] is False`.
  - **Pas Bucket A** : pas un bug logique, juste une rugosité de typage de sortie. Escalation non déclenchée à l'audit.
- **Risque** :
  - Faible en Phase 3 (backtest interne, sérialisation simple).
  - Modéré en Phase 4 si on active `mypy --strict` (signature `-> bool` violée par `np.bool_`) ou si on durcit la sérialisation JSON `FilterDResult` (numpy types nécessitent encoder custom).
  - Dérive possible : autres helpers utilisant `.to_numpy()` peuvent contenir la même rugosité (`_evaluate_b1` higher_lows, `_evaluate_b4` range_5d, etc.). Audit ciblé à inclure si IDEA approuvée.
- **Idée de fix** : envelopper la comparaison ligne 532 dans `bool(...)` comme les retours l. 526/530, OU forcer `gain = float(closes[-1] / closes[0] - 1)` en amont. Sweep similaire sur les autres `to_numpy()` du module à envisager.
- **Phase de validation** : Pré-Phase 4 (durcissement mypy strict + audit sérialisation `FilterDResult`). Pas avant — modifier la logique `filters.py` pendant la Phase 3 audit-only contrevient à l'invariant "pas de modif src/ pendant audit coverage".
- **Décision** : `pending` (ouverte par Strategist en review #4-bis Étape 2.1.3 N+3 ; arbitrage propriétaire requis pour scheduler le fix Phase 4).

### IDEA-022bis — Bucket A latent runner.py TRAILING : `current_regime` non propagé à `exit_engine.update_position_weekly`
- **Statut** : **Active — fix mandaté DEC-008 (Option A)**
- **Priorité** : P0 BLOQUANT (Phase 3b modules 11-14 close impossible sans fix)
- **Origine** : Audit `backtest/runner.py` session N+5 (Trader rapport `2edf7b1`, audit doc `docs/audits/audit_runner.md` §9). **Premier Bucket A détecté en 8 audits cumulés** (6 N+3 + 1 Round 3 N+4 sub-cible + N+5).
- **Description du bug** :
  - **Localisation** : `src/trader_bot/backtest/runner.py:488-502`, fonction `_evaluate_weekly_close`.
  - **Symptôme** : appel `exit_engine.update_position_weekly(trade.state, trade.ctx, weekly, exit_cfg)` **sans le kwarg `current_regime`** quand `state.phase is Phase.TRAILING`.
  - **Crash trigger** : `src/trader_bot/strategy/exit_engine.py:182-188` raise `ValueError("update_position_weekly requires current_regime when state.phase == TRAILING")` quand `current_regime is None` (default kwarg).
  - **Impact production** : tout backtest qui voit ≥ 1 trade transitionner P3 → P4 (TRAILING) crashera à la prochaine Friday close avec `ValueError` non-récupérable (fail-fast RUN-Q13 lock v1.1).
  - **Severity** : **HIGH**. P4 (TRAILING) est la phase normale post-R2 hit pour un trade gagnant. Le bug bloque tout backtest 5 ans avec ≥ 1 signal performant. Backtest 5 ans complet sur S&P 500 + Nasdaq 100 = quasi certitude qu'au moins 1 trade atteint TRAILING → quasi certitude de crash.
- **Pourquoi non détecté en Round 3 N+4** :
  - Tests Round 3 (commit `6896247`) driven par fixtures synthétiques **flat** où aucun trade ne franchit R1/R2.
  - Branche TRAILING dans `_evaluate_weekly_close` inatteignable dans les tests existants.
  - Coverage runner.py 57.8 % combiné acceptée DEC-007 — dette de couverture **masquait précisément** ce Bucket A.
- **Confirmation Strategist** : bug vérifié par lecture directe des deux sources (`grep` + `sed` ranges) — pas de doute, pas d'ambiguïté, pas d'interprétation symbolique. Le call site `runner.py:488-502` n'a pas de kwarg `current_regime` ; le callee `exit_engine.py:182-188` raise quand le kwarg est `None`. Bug 100 % reproductible.
- **Roadmap fix** (mandaté DEC-008 Option A) :
  - Ajout `Trade.current_regime: Regime | None = None` (mutable dataclass `backtest/types.py`).
  - Update du runner pour passer `current_regime=trade.current_regime` en kwarg.
  - Update post-call pour scanner `update.events` et mettre à jour `trade.current_regime` via events `REGIME_ENTERED` / `REGIME_CHANGED`.
  - 3 tests Round 4 : TRAILING transition + event propagation REGIME_ENTERED + event propagation REGIME_CHANGED.
  - Coverage runner.py : 68.5 % → > 75 % après fix + tests (estimation Trader §9.5).
  - Audit follow-up complet : 3 zones Bucket B reportées (B-4/B-5/B-6) couvertes → cible finale 90 %.
- **Risque** :
  - **Faible côté implémentation** : Option A cohérente avec lock v1.1 RUN-Q1 (Trade mutable dataclass déjà prévu pour étendre).
  - **Élevé en l'absence de fix** : Phase 3 close impossible. Backtest 5 ans crashera. Phase 4 IBKR paper bloqué.
- **Phase de validation** : Round 4 fix immédiat (N+6), puis audit follow-up post-fix.
- **Décision** : **Active — fix mandaté DEC-008 Option A**.
- **Leçons méthodologiques** :
  - Les modules **orchestrateurs/intégrateurs** (vs pure compute / I/O frontière) peuvent masquer des Bucket A derrière des gaps de coverage. **Pattern « pure compute = Bucket D=0 » n'est pas extensible à tous les modules.**
  - Une **dette de couverture acceptée** (DEC-007) peut **camoufler un Bucket A**. Convention durable : tout module orchestrateur livré sub-cible doit être audité en follow-up sans complaisance.
  - L'engagement #4-bis « brief hedge → Trader vérifie chaîne d'appels → reclassification Bucket D » fonctionne empiriquement et a maintenant validé sa raison d'être en débusquant un **vrai Bucket A**.

### IDEA-022ter — Bucket A latent runner.py OPEN_FREE skip : transition P3 → P4 impossible
- **Statut** : **Active — fix mandaté DEC-009 (Option A)**
- **Priorité** : P0 BLOQUANT (Phase 3b modules 11-14 close impossible sans fix ; complémentaire au fix Bucket A #1)
- **Origine** : Audit Round 4 `backtest/runner.py` post-fix Bucket A #1 — observation méta Trader signalée dans rapport `ad66848`. **Second Bucket A en 24h sur le même module**, confirmation Strategist par lecture directe `exit_engine.py` + grep `Phase.TRAILING`.
- **Description du bug** :
  - **Localisation** : `src/trader_bot/backtest/runner.py:497-498`, fonction `_evaluate_weekly_close` 3a TRAILING loop.
  - **Symptôme** : guard `if trade.state.phase is not Phase.TRAILING: continue` skip les trades en **OPEN_FREE** (P3) au weekly close.
  - **Conséquence** : `update_position_weekly` n'est jamais appelé sur les trades OPEN_FREE, donc `_enter_trailing()` (`exit_engine.py:181`) n'est jamais exécuté pour eux, donc aucun trade ne peut transitionner P3 → P4 (TRAILING).
  - **Impact production** : la phase TRAILING (P4) entière est dead code. Backtest 5 ans produit des résultats incomplets : aucune position trailing-stop, contredisant la spec SHL-US v1.1 EXE-Q10. Trades performants restent OPEN_FREE jusqu'à exit via autre mécanisme (R2 hit, gap, dormant, fin de backtest, etc.), perdant les gains trailing-stop qu'aurait dû produire la phase P4.
  - **Severity** : **HIGH** — silencieux (pas de crash), donc plus pernicieux que Bucket A #1. Détectable uniquement par audit méthodique de la chaîne d'appels (ce que la méthodologie 6 étapes a fait).
- **Pourquoi non détecté en Round 3 N+4 ni en audit N+5** :
  - Round 3 : tests flat (aucun trade n'atteint R2 → pas de OPEN_FREE → pas de question).
  - Audit N+5 : focus Bucket A #1 (TRAILING crash). Trader a stoppé l'écriture de tests TRAILING (convention Bucket A) — donc le chemin OPEN_FREE-au-weekly n'a pas été exercé.
  - Round 4 fix Bucket A #1 : Trader a écrit 3 tests TRAILING (mock-based, bypass le runner skip). Les tests passent **parce qu'ils injectent directement un trade en TRAILING**, ils ne testent pas la transition.
  - **Le bug a été révélé par lecture statique post-fix** quand le Trader a tracé la chaîne d'appels et constaté que le runner skip empêche d'atteindre `_enter_trailing`.
- **Confirmation Strategist** : lecture directe `exit_engine.py:72-188 + 363-400` (zone `_enter_trailing`) + grep `Phase.TRAILING` partout dans `exit_engine.py`. Résultat sans ambiguïté :
  - `update_position_daily` (l. 72-140) : dispatch P0-P3 → state_machine ; P4 → `_update_p4_daily` ; CLOSED → raise. **Ne produit JAMAIS `phase=TRAILING`.**
  - Le seul setter `phase=Phase.TRAILING` est ligne 377 dans `_enter_trailing()`.
  - `_enter_trailing()` est appelé uniquement par `update_position_weekly(state.phase=OPEN_FREE, ...)` (l. 181).
  - Le runner skip OPEN_FREE bloque ce chemin unique.
- **Roadmap fix** (mandaté DEC-009 Option A) :
  - **1 ligne modifiée** : `runner.py:497` `is not Phase.TRAILING` → `not in {Phase.OPEN_FREE, Phase.TRAILING}`.
  - Update comment du bloc 3a pour refléter le double scope (TRAILING update + OPEN_FREE → TRAILING promotion).
  - 2-3 tests Round 5 :
    - `test_open_free_trade_promoted_to_trailing_at_weekly_close` (B-7).
    - `test_open_free_promotion_emits_regime_entered_and_updates_current_regime` (B-8).
    - Optionnel `test_open_free_promoted_then_re_evaluated_next_friday_with_current_regime` (B-9).
  - Coverage runner.py post-fix : > 75 % visé (B-7/B-8/B-9 exercent des chemins jusqu'ici dead code).
- **Risque** :
  - **Quasi nul côté implémentation** : pattern identique à `exit_engine.py:537` qui est déjà en production avec ce check.
  - **Round 4 fix est complémentaire par construction** : la propagation REGIME_ENTERED post-call est déjà en place pour propager le `current_regime` après la promotion `_enter_trailing`.
  - **Élevé en l'absence de fix** : Phase 3 close impossible. Backtest 5 ans produit résultats faux (sans trailing-stop). Phase 4 IBKR paper bloqué.
- **Phase de validation** : Round 5 fix immédiat (post-acceptance Round 4), puis audit follow-up N+6-bis post-fix complet.
- **Décision** : **Active — fix mandaté DEC-009 Option A**.
- **Leçons méthodologiques renforcées (au-delà IDEA-022bis)** :
  - **2 Bucket A en 24h sur le même module** confirme la criticité de l'audit follow-up systématique pour les **modules orchestrateurs**.
  - Le pattern « Trader détecte pendant Round 4 un bug indépendant lié à la chaîne d'appels » illustre la **valeur de l'audit ligne-par-ligne** (l'engagement #1 symbolique + #4-bis cohérence brief↔code + lecture statique combiné détecte les bugs invisibles au coverage tool).
  - **Convention durable acquise** : tout fix Bucket A doit être suivi d'un re-audit complet de la fonction touchée (pas juste de la branche fixée). Le scope « fix uniquement la branche reportée » est trop étroit.

### IDEA-022quater — Bucket A latent runner.py DAILY close TRAILING : symétrique #1 oublié
- **Statut** : **Active — fix mandaté DEC-010 (Option A 1-ligne identique pattern Round 4)**
- **Priorité** : P0 BLOQUANT (Phase 3b modules 11-14 close impossible sans fix ; complémentaire aux fix Bucket A #1 et #2)
- **Origine** : Vigilance §mandate Round 5 (Trader scan proactif post-fix Bucket A #2). Rapport Trader `6a225f1`. **Troisième Bucket A en 48h sur le même module**. Confirmation Strategist par lecture directe `runner.py:440-470` + `exit_engine.py:110-125`.
- **Description du bug** :
  - **Localisation** : `src/trader_bot/backtest/runner.py:449-454`, fonction `_evaluate_daily_close` 2b daily exit engine call.
  - **Symptôme** : `update_position_daily(trade.state, trade.ctx, bar, exit_cfg)` appelé **sans le kwarg `current_regime`** quel que soit `state.phase`.
  - **Crash trigger** : `exit_engine.py:113-119` raise `ValueError("update_position_daily requires current_regime when state.phase == TRAILING")`. **Symétrique parfait du Bucket A #1** (qui était sur `update_position_weekly`).
  - **Impact production** : avec Round 4 + Round 5 fixés (Bucket A #1 et #2 résolus), la transition P3 → P4 (TRAILING) est désormais atteignable. Dès qu'un trade atteint TRAILING via Friday weekly close, le **lendemain au daily close** crashera avec `ValueError` non-récupérable. Round 5 a débloqué la promotion → expose Bucket A #3 systématiquement.
  - **Severity** : **HIGH** — crash garanti chaque jour après transition TRAILING. Plus exposé que Bucket A #1 (qui crashait au Friday) car le daily close se produit chaque jour de trading.
- **Pattern symétrique consolidé** :

| Bucket A | Call site (runner) | DEC | Statut |
|---|---|---|---|
| #1 | `_evaluate_weekly_close` `update_position_weekly` | DEC-008 | ✅ Round 4 |
| #2 | `_evaluate_weekly_close` guard set `{OPEN_FREE, TRAILING}` | DEC-009 | ✅ Round 5 |
| #3 | `_evaluate_daily_close` `update_position_daily` | DEC-010 | ⏳ Round 6 |

- **Confirmation Strategist** : lecture directe sources confirme :
  1. `runner.py:449-454` (current code) : appel positionnel sans kwarg.
  2. `exit_engine.py:113-119` : guard raise identique au Bucket A #1.
  3. Le pattern est mécaniquement le même que Bucket A #1, juste sur l'autre call site (daily vs weekly).
- **Roadmap fix** (mandaté DEC-010 Option A) :
  - **1 ligne modifiée** : `runner.py:449-454` ajout `current_regime=trade.current_regime` kwarg.
  - Update comment du bloc 2b.
  - 2 tests Round 6 minimum :
    - `test_trailing_daily_close_passes_current_regime_to_exit_engine` (B-10).
    - `test_chained_round_4_5_6_full_trailing_workflow` (B-11) — integration bout-en-bout Round 4+5+6 chaînés.
  - Vigilance Bucket A #4 maintenue : sweep complet API surface `exit_engine` + `state_machine` dans le runner.
  - Coverage runner.py : stable ou +1-2 pp (zone partiellement couverte par tests Round 4 mock-based).
- **Risque** :
  - **Quasi nul côté implémentation** : pattern identique Round 4, 3ème fois.
  - **Élevé en l'absence de fix** : Round 4 + Round 5 livrent une chaîne incomplète. Le bot crashe après promotion P3 → P4 dès le lendemain. Le travail accumulé Round 4/5 reste inutile sans Round 6.
- **Phase de validation** : Round 6 fix immédiat, puis audit follow-up N+6-bis post-fix complet (couverture B-4/B-5/B-6 + sweep Bucket A #4).
- **Décision** : **Active — fix mandaté DEC-010 Option A**.
- **Analyse root cause Round 3 insuffisance** :
  - Round 3 (commit `9a98ab4`) a implémenté **2 call sites** `update_position_*` SANS aucun kwarg `current_regime=`. Les 2 sont des Bucket A en attente.
  - Tests Round 3 (commit `6896247`) drivent fixtures flat → aucun trade n'atteint TRAILING → **aucun des 2 call sites ne crashe** à l'exécution.
  - La sub-couverture acceptée DEC-007 (57.8 %) masquait **les 2 bugs symétriques co-localisés** + 1 bug indépendant guard scope (Bucket A #2).
  - **Pattern cause racine** : Round 3 a manqué la discipline « grep exhaustif des call sites consommant API à kwarg défensif raise ValueError » au moment de l'implémentation.
- **Leçons méthodologiques finales (3 Bucket A consécutifs)** :
  - **3/3 Bucket A détectés par la méthodologie 6 étapes + vigilance Trader** — pas un seul par hasard.
  - **Le coverage gap (57.8 % accepté DEC-007) cachait 3 bugs simultanés** sur le même module. La discipline « audit follow-up sans complaisance » a tout débusqué.
  - **Convention durable potentielle pour modules orchestrateurs Phase 4-5** : pre-code review brief implémentation obligatoire avec grep exhaustif des call sites consommant API à kwargs défensifs (`raise ValueError if X is None`). Type checker strict (mypy strict) pourrait également signaler ces oublis si les signatures sont annotées comme requérant le kwarg.
  - **Validation engagement #4-bis** : 3 fois la méthodologie a détecté un vrai bug avant production paper trading. Sans ces audits, Phase 4 IBKR aurait probablement révélé les 3 bugs successivement au pire moment.

### IDEA-023 — `StrategyConfig.raw Field(exclude=True)` pour permanent fix circular reference
- **Statut** : Open
- **Priorité** : P3 (cosmétique, contournement déjà en place via output.py)
- **Origine** : Discovery Trader Round 3 module 12 output.py (commit `478ef1e`). `model_dump(mode='json')` de `BacktestConfig` raise `ValueError: Circular reference detected` à cause de `StrategyConfig.raw` (snapshot redondant du YAML avec sous-dicts partagés).
- **Description** :
  - Le contournement actuel `exclude={"strategy": {"raw"}}` est appliqué côté caller (output.py l. ~XX) avec commentaire explicatif.
  - **Fix permanent proposé** : modifier `StrategyConfig.raw` field declaration dans `strategy/config.py` pour exclure systématiquement à la sérialisation :
    ```python
    raw: dict[str, Any] = Field(default_factory=dict, exclude=True)
    ```
  - Avantage : tout caller de `model_dump()` n'a plus à se soucier du circular reference. Convention Pydantic v2 idiomatique.
- **Risque** :
  - **Faible côté implémentation** : 1 mot-clé `exclude=True` ajouté.
  - **Modèle Phase 3a verrouillé** : `strategy/config.py` est dans le scope verrouillé Phase 3a. Modification nécessite arbitrage propriétaire + audit régression sur tous les callers actuels de `StrategyConfig`.
  - Les callers actuels qui font `model_dump()` SANS `exclude={"raw"}` continueraient de fonctionner sans le snapshot raw (perte sémantique acceptable car raw est redondant des champs typés).
- **Phase de validation** : **post-Phase 3 close** (modules 11-14 livrés + tag `v1.0.0-phase-3-complete`). Ne pas appliquer pendant Phase 3b modules 12-14 (risque régression sans bénéfice immédiat).
- **Workaround actuel** : `exclude={"strategy": {"raw"}}` côté output.py serialize_result. Fonctionne, testé, documenté.
- **Décision** : `pending` — propriétaire arbitrera post-Phase 3 close (priorité basse, peut attendre Phase 4 si Pydantic v2 strict mode envisagé).

### IDEA-024 — Corriger docstring `_build_jinja_env` cohérent R3-D3 déviation
- **Statut** : Open
- **Priorité** : P3 (cosmétique pur, pas d'impact fonctionnel)
- **Origine** : Cross-check Strategist DEC-015 review #4-bis. Le commit Trader Round 3 module 14 `f5edebb` a documenté la déviation R3-D3 (no force-include hatchling, hatchling default suffit) dans `pyproject.toml`, MAIS le docstring de `_build_jinja_env` à `src/trader_bot/reporting/html_report.py:160-173` dit :

  ```python
  """Build a jinja2 env loading templates via ``importlib.resources``.

  Per R3-D3 directive: templates packaged via hatch
  ``force-include``. We resolve at runtime through
  ``importlib.resources.files(...)`` so source layout and installed
  wheel layout both work.
  """
  ```

  Le commentaire mentionne `force-include` alors que la déviation R3-D3 retenue est explicitement **no force-include** (hatchling `packages = ["src/trader_bot"]` default walk le directory et inclut les `*.j2`/`*.css` automatiquement, cf. note dans `pyproject.toml` lignes 53-63).

- **Description** :
  - Réécrire le docstring `_build_jinja_env` pour refléter la réalité du packaging :
    ```python
    """Build a jinja2 env loading templates via ``importlib.resources``.

    Per R3-D3 directive (deviation accepted in DEC-015): templates
    are packaged via the default hatchling behaviour — ``packages =
    ["src/trader_bot"]`` already includes ``*.j2``/``*.css`` files.
    No explicit ``force-include`` is needed (would create duplicate
    entries in the wheel). We resolve at runtime through
    ``importlib.resources.files(...)`` so editable installs AND
    installed wheels both work.
    """
    ```
- **Risque** : zéro (modification commentaire uniquement, pas de changement comportement).
- **Phase de validation** : Phase 4+ (lors d'une passe « cleanup » incidente sur reporting, ou pre-commit hook si on en ajoute un linting docstrings).
- **Workaround actuel** : aucun — le code fonctionne, seul le docstring est mensonger. Lecteur attentif doit recouper avec `pyproject.toml` note R3-D3 pour comprendre la vérité.
- **Décision** : `pending` — pas bloquant Phase 3 close ni Phase 4. À corriger opportunément.

### IDEA-025 — Stratégie 0 trade : root cause comportement défensif SHL-US v1.1 by-design (FILTER A passe 49.6 % semaines 10y) — ✅ RÉSOLUE empiriquement 2026-05-14 (DEC-031)
- **Statut** : **✅ RÉSOLUE empiriquement** (DEC-031 acceptance 2026-05-14). Audit module 30 sur 10 ans (2015-2024, 522 semaines) révèle que FILTER A passe **49.6 %** des semaines avec forte saisonnalité régime marché. **N'est PAS un bug**. **N'est PAS un strict excessif**. C'est le comportement défensif **by-design** de SHL-US v1.1 — bot actif sur indices haussiers, inactif sur bear (2022 = 0 % A pass intentionnel).
- **Priorité** : ~~P0 BLOQUANT paper trading utile~~ → **RÉSOLUE non-problème stratégique**.
- **Distribution empirique FILTER A** (`out/audit_filter_a1_2026-05-14/`) :
  - 2017 : 100 % | 2024 : 75 % | 2021 : 66 % | 2023 : 60 % | 2019 : 54 %
  - 2018 : 38 % | 2016 : 38 % | 2020 : 35 % (COVID) | 2015 : 31 %
  - 2022 :   0 % (bear pur — A1 only 2/52, A4 26/52)
- **UE10 BLOCKED (2020-2024 = 0 trades) invalidé empiriquement** : fenêtre dominée par 2022 (0 %) + 2020 (35 %) + 2018 (38 %) = 3 années défensives sur 5. Sur 10 ans complets, A passe ~50 % du temps.
- **Convention durable Phase 7 confirmée empiriquement DEUX FOIS** :
  1. UE10 (module 29) invalide hypothèse Strategist « élargir univers résout IDEA-025 »
  2. Audit 10y (module 30) invalide diagnostic UE10 « A1 systematic veto » comme biaisé fenêtre
  → « smoke test empirique obligatoire » Phase 7 + double itération possible et précieuse. Pattern à préserver Phase 8+.
- **Décision révisée 2026-05-14 post-DEC-032** : ✅ **FILTER A macro gate clarifié** (50 % pass 10y, défensif normal). ⚠️ **Bottleneck shift** : intersection collective A ∧ B ∧ C ∧ D ne passe jamais simultanément sur backtests testés (UE10 + module 31 validation 2024). **IDEA-032 NEW** Phase 8+ ouverte pour audit B/C/D non-intrusif symétrique module 30. Statut IDEA-025 : **partiellement RÉSOLU** (FILTER A clarifié), bottleneck résiduel B/C/D documenté IDEA-032.
- **Décision FINALE 2026-05-14 post-DEC-034 (Russell mini-audit)** : ✅ **IDEA-025 RÉSOLUE DÉFINITIVEMENT**. 5 investigations indépendantes (UE10 module 29 + audit 10y module 30 + validation 2024 module 31 + audit B/C/D SP500 module 32 + Russell mini-audit module 32-bis) ont **empiriquement confirmé hypothèse A (défense by-design)**. Strategy filtre **UNIVERSE-AGNOSTIC** : b4 SP500 1.1 % vs Russell 0.7 % (Russell PIRE de 0.4 pp). Mid-caps Russell sont plus volatiles intrinsèquement → b4 (range ≤ 3 % sur 5 bars) intrinsèquement incompatible profil mid-cap. **N'est PAS un problème d'univers** — c'est le paramétrage charter SHL-US v1.1 lui-même qui est défensif by-design. Path (c) Russell ciblé EMPIRIQUEMENT INVALIDÉ. 2 paths viables restants : (a) accept défense informée + paper trading conservateur (RECOMMANDÉ) OU (b) charter amendment lock v1.1.X b4/d3 (requires Jean-Yves explicit charter approval).
- **Décision RÉVISÉE 2026-05-14 post-DEC-036 (module 33 validation chartiste ADOCIA)** : ⚠️ **IDEA-025 RÉOUVERTE sous angle bug code** — la conclusion DEC-034 « hypothèse A défense by-design CONFIRMED » est **EMPIRIQUEMENT INVALIDÉE** par le test chartiste ADOCIA. **Bug pivot detector confirmé** : 2 mécaniques en even-fail (outlier swing filter rejette breakout candle 3-4× volume comme « anomalie » + stale pivot rejette consolidations Minervini > 8 weeks) qui filtrent par construction les setups chartiste canoniques. La logique implémentée `strategy/pivot.py` (DEC-003) **NE CORRESPOND PAS** à la spec chartiste textbook SHL-US v1.1. **Méta-pattern Phase 9** : 5 audits stats peuvent confirmer une conclusion erronée — 1 seul test chartiste empirique sur setup textbook connu invalide tout. Convention durable Phase 10+ : « tout doute stratégie ultra-stricte + 0 trade absolu → validation chartiste empirique OBLIGATOIRE avant conclusion charter ». 3 paths remediation : **(i) Fix code `strategy/pivot.py`** RECOMMANDÉ Strategist (DEC-003 réouvert lock v1.1.X — argument bug fix code, pas modif stratégique — needs Jean-Yves explicit approval), (ii) Charter amendment YAML paramètres pivot si exposés, (iii) Accept current spec + documenter divergence chartiste (NON viable raison d'être SHL-US v1.1).

### IDEA-032 — Audit non-intrusif filtres B/C/D collective intersection — ✅ RÉSOLUE empiriquement 2026-05-14 (DEC-033)
- **Statut** : **✅ RÉSOLUE** (DEC-033 acceptance 2026-05-14). Module 32 audit livré (`scripts/audit_filters_bcd.py` 90.3 % coverage, 5748 A-passing tuples sur 148 SP500 × 2024) → 4 hypothèses discriminées sans ambiguïté empirique.
- **Verdicts hypothèses** :
  - ❌ **C (stub earnings)** : RULED OUT — d2 = 100 %, stub `date(2099)` bypass effectif (smoke test AAPL 2024-01-05 → d2 TRUE).
  - ⚠️ **D (pivot IDEA-002)** : PARTIELLE — b3 = 18.1 % SUSPECT mais pas CRITICAL.
  - ⚠️ **B (bug downstream)** : POSSIBLE sur **b4 = 1.1 % CRITICAL ⭐ SUSPECT #1** (tight micro base daily) — peut être strict réglage normal pour mid-caps growth OU bug subtil. Path (c) Russell ciblé tranchera.
  - ✅ **A (défense by-design)** : CONFIRMED — intersection AND mathématique converge à ~5 tuples théoriques sur 5748 (0.09 % effective rate) = stratégie défensive collective by-design.
- **Note méta CLAUDE.md confirmation empirique** : « biais de survie documenté pour Phase 3 » confirmé — SP500/Nasdaq100 mega-caps n'est PAS l'univers cible de SHL-US v1.1 conçue pour growth mid-cap setups (Minervini-style tight bases).
- **Path forward** : Russell 2000 ciblé mini-audit (path c recommandé, ~1h Trader) AVANT toute décision charter — confirmer si b4 ≠ 1.1 % sur l'univers théorique cible.
- **Origine** : Module 31 mini-validation 2024 (DEC-032 2026-05-14) — bottleneck shift de FILTER A vers intersection A ∧ B ∧ C ∧ D collective. 2 backtests indépendants (UE10 + validation 2024) ont confirmé 0 trades malgré FILTER A passing 75 % weeks 2024.
- **Pattern « bottleneck shift » Phase 7** : 3 itérations smoke test empirique ont successivement précisé le diagnostic (module 29 UE10 → module 30 audit A → module 31 validation 2024). À préserver Phase 8+.
- **Plan proposé** : module 32 `scripts/audit_filters_bcd.py` pattern symétrique module 30 audit A :
  - Sweep N candidat tickers × M weeks 2024 où FILTER A passe
  - Eval FILTER B sub-conditions + FILTER C sub-conditions + FILTER D sub-conditions séparément
  - Aggregate distribution per sub-condition (B1, B2, B3 weekly pivot, B4 daily micro base, C breakout candle, D earnings (FAIL-CLOSED stub bypass) + autres)
  - Output `out/audit_filters_bcd_<date>/` : Markdown report + JSON metrics + Plotly distribution chart
  - **0 modif `strategy/filters.py`** (DEC-001 verrouillé charte)
  - **0 modif `strategy.yaml`** (charte)
  - **Output data brute pour Jean-Yves charter decision** (PH7-D8 héritage)
- **Effort estimé** : S-M (5-8h) — un peu plus complexe que module 30 audit A (3 filtres × multi sub-conditions × multi tickers vs 1 filtre A × indices fixes).
- **Décision** : `pending` Jean-Yves arbitrage post-DEC-032 (path a / b recommandé / c).
- **Origine** : Track A intercalation Phase 4 N+9-bis (`run_backtest_demo.py` commits `2cde795` + `e832354`). Backtest end-to-end yfinance sur 20 mega-caps SP500 (AAPL, MSFT, NVDA, GOOGL, AMZN, META, TSLA, AVGO, ADBE, COST, LLY, V, JPM, XOM, WMT, MA, PG, JNJ, HD, NFLX) sur **5 ans (2020-01-01 → 2024-12-31)** a produit **0 trades exécutés / 0 cancelled**.
- **Analyse Trader (validée Strategist)** :
  - 101 weeks sur ~200 effectives ont vu FILTER A (macro bullish gate) **fail** — typiquement A1 (`^GSPC`/`^IXIC` > SMA20w pendant 4 semaines consécutives) ou A4 (VIX < 25) bloquant en 2022 bear + Q4 2024 + creux 2021/2023.
  - Sur les ~99 weeks où FILTER A passe, **aucun ticker** du panier n'a déclenché **simultanément** un breakout passing B (consolidation pivot hebdo) + C (entry/stop dans range) + D (no climax run, no earnings imminent, etc.).
  - earnings_lookup bypassé via stub `date(2099, 1, 1)` dans le script demo — donc FILTER D2 (FAIL-CLOSED Q3) **n'a PAS** vétoé. Le 0-trade est donc dû aux filtres A/B/C + D autre que earnings.
- **Interprétation stratégie** :
  - SHL-US v1.1 est calibré pour breakouts caractéristiques (pivots horizontaux nets sur weekly + score élevé).
  - Mega-caps SP500 (AAPL, MSFT, JPM, JNJ, WMT, etc.) sont **mature / établies** — leur upside breakout par rapport à un pivot hebdo > 5 semaines est rare.
  - **Pas un bug code** — caractéristique stratégie + sélection univers.
- **Hypothèse à valider** : un panier **mid-cap growth** (PLTR, SMCI, AVAV, ZS, NET, CRWD, DDOG, MDB, SNOW, etc.) déclencherait davantage de signaux cohérents avec le chartiste humain qui inspire SHL-US v1.1.
- **Référence charte CLAUDE.md décision Q-pivot-tf** : « Si le backtest montre que > 30 % des opportunités du chartiste humain sont manquées, on ajoutera un détecteur daily comme fallback ou complément ; sinon, on garde hebdo-seul. »
  - **Précision** : 0 trades sur mega-caps n'est **pas** la preuve d'un problème ; c'est plutôt l'indication que **l'univers cible doit être ajusté** pour matcher le profil swing-breakout SHL-US v1.1.
  - Le détecteur daily (IDEA-004) reste **ré-évalué après Phase 3 backtest, pas avant** — donc post-Phase 4 paper trading avec stats sur univers élargi.
- **Action immédiate possible (Jean-Yves, sans coder)** :
  ```bash
  .venv/Scripts/python.exe scripts/run_backtest_demo.py \
      --tickers PLTR,SMCI,AVAV,ZS,NET,CRWD,DDOG,MDB,SNOW,TSLA \
      --start 2020-01-01 --end 2024-12-31 --open
  ```
  Cache parquet se construira au 1er fetch (~5-10 min réseau), runs suivants instantanés.
- **Phase de validation** :
  1. **Phase 4 paper start** : observer 4-8 semaines comportement live sur SP500 + Nasdaq 100 univers complet (~600 tickers) — combien de signaux ?
  2. **Si < 5 signaux/mois** : élargir univers Russell 2000 mid-cap growth via `scripts/refresh_universe.py` extension.
  3. **Si > 30 % opportunités chartiste manquées** (cf. CLAUDE.md) : trigger IDEA-004 (daily pivot detector fallback).
- **Risque si on ne valide pas** :
  - Phase 4 paper trading produit 0-1 trade / mois sur SP500/Nasdaq 100 mega-caps → frustration Jean-Yves + données insuffisantes pour valider bot avant PILOT (CLAUDE.md « paper trading 6-8 semaines » nécessite volume statistique).
  - Risque mitigation : pré-élargir univers Phase 4 démarrage **OU** accepter Phase 4 paper comme "observation conservatrice" et préparer ajustement univers Phase 5.
- **Décision** : `pending` — à arbitrer Jean-Yves au moment de configurer l'univers Phase 4 paper trading (module 19 `pipeline/live.py` brief).

### IDEA-026 — Phase 4-bis : wire faithful `_friday_signal_eval` avant paper trading effective
- **Statut** : Open (P1 — gating paper trading effective)
- **Priorité** : **P1** (critique pour démarrer paper trading)
- **Origine** : DEC-020 audit follow-up module 19 pipeline/live.py axe 3 deferral justifié. `_default_signal_eval` stub Round 3 retourne `()` (tuple vide) — le caller (Jean-Yves / Phase 4-bis) doit injecter `signal_eval_callable` avec wire production. Architecture orchestrateur prête, le wire est hors scope module 19.
- **Description** :
  - Phase 4-bis = sub-phase wire production signal_eval.
  - ~150-200 lignes ré-implémentation runner pattern.
  - Composants à wirer :
    - Fetch `^GSPC`/`^IXIC`/`^VIX` weekly + daily via `DataProvider`.
    - Per-ticker loop universe :
      - `evaluate_filter_a(sp500_weekly, nasdaq_weekly, vix_daily, macro_report, *, config, ref_date, a3_pivot_detector)`.
      - `evaluate_filter_b/c/d` avec daily + weekly bars + `earnings_lookup` (FAIL-CLOSED Q3).
      - Si A∧B∧C∧D pass : `detect_pivot_horizontal` → `compute_score` → portfolio_engine pipeline.
      - Construct `PendingOrder` from output + `risk_budget_eur` + FX (`fx_no_fallback` Q4).
    - Append `SIGNAL_DETECTED` event par PendingOrder qualifié.
  - **Pattern dependency injection respecté** : Phase 4-bis ne touche PAS le pipeline core module 19 (verrouillé DEC-020). Caller-side wire uniquement.
- **Risque** :
  - **Critique pour paper trading effective** : sans ce wire, le bot ne placera jamais d'ordre en production. C'est P1 obligatoire.
  - Effort modéré (8-12h estimé) — pattern Phase 3b runner connu.
  - Tests integration end-to-end avec DataProvider réel (cached parquet) à ajouter.
  - Smoke test manuel TWS paper ouvert post-wire avant 1er cycle live.
- **Phase de validation** : Phase 4-bis (effort 8-12h Strategist brief + Trader Round 1/2/3). Brief à rédiger quand Jean-Yves donne GO post-Phase 4 close.
- **Workaround actuel** : aucun — Phase 4-bis est la voie. Alternative : caller production fournit son propre `signal_eval_callable` ad-hoc (mais cela contournerait la rigueur audit Phase 4-bis).
- **Décision** : `pending` — Jean-Yves arbitre démarrage Phase 4-bis post-tag `v1.1.0-phase-4-paper-trader`. **Préalable à Phase 5 paper trading effective.**

### IDEA-027 — Alignement `OperatingMode` Literal cross-modules (Phase 6+ pré-PILOT)
- **Statut** : Open (P3 — préalable Phase 6 bascule PILOT)
- **Priorité** : **P3** (refactor type centralisé, pas bloquant Phase 5 paper trading observation)
- **Origine** : Round 2 module 21 `safety/kill_switches.py` (commit `9564720`) écart §6.2 catché par Trader grep #4-bis. `OperatingMode` Literal actuel = **2 valeurs** (`"PAPER_TRADING", "BACKTEST"`) dans broker/ib_paper.py + scheduler/jobs.py + state/persistence.py + pipeline/live.py. Module 21 a besoin de **4 valeurs** (+ PILOT + AUTONOMOUS pour severity mode-aware).
- **Solution Phase 5 v1.0** : Module 21 définit type **local** `OperatingMode = Literal[4 valeurs]` (superset). Python type-check accepte caller passing `Literal[2]` value via subset compatibility. Pas de modif modules verrouillés DEC-016/017/019/020.
- **Mais dette technique** : à long terme (Phase 6 bascule PILOT octobre-novembre 2026 tentatif), il faudra aligner tous les modules pour éviter divergence silencieuse au runtime.
- **Description Phase 6+ refactor** :
  1. Promouvoir `OperatingMode = Literal["PAPER_TRADING", "BACKTEST", "PILOT", "AUTONOMOUS"]` au niveau module-partagé (probable `utils/types.py` ou `core/types.py` nouveau module).
  2. Remplacer les 5 définitions locales actuelles par import du type partagé :
     - `broker/ib_paper.py:56`
     - `state/persistence.py` (probable)
     - `scheduler/jobs.py` (probable)
     - `pipeline/live.py` (probable)
     - `safety/kill_switches.py` (local Phase 5 type — à supprimer post-refactor)
  3. Verifier tests anti-régression (mode validation refus dur PILOT/AUTONOMOUS sans config explicite — GF-2 héritage strict).
  4. Effort estimé : **S (2-4h refactor + tests verifier)**.
- **Risque** :
  - **Faible côté implémentation** : 5 import remplacés + 1 type partagé créé.
  - **Préalable critique avant bascule PILOT** : sans cet alignement, risque de type divergence silencieuse + bypass mode safety (BACKTEST devrait refuser broker, PILOT devrait activer kill switches actually-stop, etc.).
  - **Tests anti-régression nécessaires** : verifier GF-2 refus dur strict aux 5 modules consommateurs.
- **Phase de validation** : Phase 6 (bascule PILOT). Idéalement octobre 2026 pré-Go/No-Go (cf. CLAUDE.md calendrier).
- **Workaround actuel** : type local module 21 (Round 3 acceptable pour Phase 5 paper trading où seul PAPER_TRADING est instancié).
- **Décision** : ~~`pending` Phase 6+~~ → **✅ RÉSOLUE 2026-05-14 (DEC-029)**. Refactor module 28 livré : `state/types.py` NEW avec `OperatingMode: TypeAlias = Literal[...]` central + 4 frozensets refused sets (`OPERATING_MODES`, `OPERATING_MODES_REFUSED_BY_PERSISTENCE`, `_BY_DASHBOARD`, `_BY_BROKER`). 7 modules migrés (state/persistence + dashboard/{app,main} + safety/kill_switches + broker/ib_paper + scheduler/jobs + pipeline/live). R3-D2 `DashboardOperatingMode` backward compat alias 1-ligne. 14 tests OM1-OM6 + introspection. 100 % coverage maintenu sur tous les modules touchés. Convention durable « TypeAlias central + frozenset refused sets » documentée. Lock v3.0 acceptée scheduler+pipeline verrouillés pour migration typing uniquement. Effort réel ~2.5h vs anticipation 3-4h.

### IDEA-030 — 9 erreurs mypy pré-existantes Phase 4-5 (cleanup Phase 7+ pré-PILOT)
- **Statut** : Open P3 Phase 7+
- **Priorité** : **P3** — non bloquant paper trading. Cleanup avant PILOT si désiré.
- **Origine** : Round 3 module 28 (DEC-029) — Trader a documenté honnêtement 9 erreurs mypy pré-existantes Phase 4-5 révélées par scope mypy élargi Phase 6+ (`from trader_bot.state.types import OperatingMode` cross-modules force mypy à analyser plus de fichiers).
- **Modules concernés** :
  - `safety/alerts.py` Protocol assignments
  - `broker/ib_paper.py` `side: str | Literal` mismatches
  - `pipeline/live.py` divers typing mismatches
- **Pourquoi pré-existantes** : ces erreurs existaient déjà Phase 4-5 mais étaient hors scope mypy strict run par CI (scope ciblé `state/*` + `dashboard/*` historiquement). La migration Phase 6+ ne les a pas causées.
- **Solution proposée** : sweep mypy strict cross-codebase (`mypy src/trader_bot/`) avec corrections type annotations / Protocol implementations. Pas de changement comportemental runtime.
- **Effort estimé** : S (2-4h) — pure typing cleanup.
- **Phase de validation** : Phase 7+ pré-PILOT (octobre-novembre 2026 tentatif). Optionnel — peut être livré post-tag Phase 6+ avant paper trading effectif si Jean-Yves désire mypy strict clean cross-codebase.
- **Décision** : `pending` Phase 7+. À arbitrer post-paper-trading observations OU avant si volonté de clean.

### IDEA-028 — Thread-safety SQLite `PersistenceStore` Phase 6+ (multi-thread production) — ✅ RÉSOLUE 2026-05-14 (DEC-028)
- **Statut** : **✅ RÉSOLUE** (DEC-028 acceptance 2026-05-14) — refactor connection-per-thread via `threading.local` + `collections.deque` atomic CPython livré Round 3 Trader (chaîne 5 commits `c0e8ad8` → `b71e67f`). Audit follow-up sweep 4 axes **CLEAN Bucket A=0** (`docs/audits/audit_persistence_thread_safety.md`). 19 tests multi-thread ajoutés, 1211 → 1230 PASS sans régression. 100 % coverage maintenu sur `state/persistence.py`. PersistenceStore désormais thread-safe pour paper trading multi-thread + PILOT.
- **Priorité** : ~~P0 BLOCKER~~ → **RÉSOLUE**. Convention durable Phase 6+ documentée : « refactor structurant lock v2.0 + audit follow-up CLEAN ».
- **Origine** : Round 3 module 23 `dashboard/app.py` (commit `351714c`) finding architectural Trader. **Problème** : `PersistenceStore` (DEC-017) ouvre sqlite3 stdlib avec `check_same_thread=True` (défaut Python). FastAPI TestClient/uvicorn servent depuis un thread différent du caller qui a créé le store → handler raise `sqlite3.ProgrammingError: SQLite objects created in a thread can only be used in that same thread`.
- **Solution Phase 5 v1.0 (workaround Trader Round 3)** : `_build_lifespan` startup appelle `persistence.close()` AVANT yield. La fixture/caller crée le store, puis lifespan close la conn, puis lazy reopen dans le thread serveur sur premier `get_schema_version()` call. **Respecte DEC-017 close idempotent** (PR7). **Pas de modif `state/persistence.py` verrouillé**.
- **Pourquoi insuffisant Phase 6 PILOT** :
  - En production PILOT, dashboard + pipeline live + scheduler tourneront en multi-thread simultanément.
  - Le pattern « close + lazy reopen single thread » ne supporte pas N threads concurrents.
  - Race conditions possibles : pipeline live thread écrit `trades_state` pendant que dashboard thread lit `events_ledger`.
- **Description Phase 6+ refactor** :
  - **Option A — Connection per thread** : `PersistenceStore` utilise `threading.local()` pour conn locale. Chaque thread accède automatiquement à sa propre conn sqlite3. Effort moyen (refactor PersistenceStore + tests).
  - **Option B — Connection pool** : utiliser `sqlite3` avec `check_same_thread=False` + locks explicites pour write serialization. Plus complexe mais permet pool.
  - **Option C — SQLAlchemy** : migrer vers SQLAlchemy avec pool intégré. Gros refactor + nouvelle dep externe.
- **Reco Strategist** : **Option A** (connection per thread via `threading.local()`). Minimal impact API publique PersistenceStore. SQLite WAL mode déjà activé (DEC-017) supporte concurrence read-while-write naturellement. Effort estimé **M (8-12h refactor + tests)**.
- **Risque** :
  - **Modéré** : refactor module 18 verrouillé DEC-017 → nécessite réouverture lock (`brief_state_persistence_v1_1.md` ou similaire).
  - **Tests existants Phase 4 doivent continuer à passer** (43 tests state).
  - **Tests integration multi-thread à ajouter** (concurrent reads + write).
- **Phase de validation** : Phase 6 (préparation bascule PILOT octobre-novembre 2026 tentatif). Idéalement août-septembre 2026 pendant paper trading effective si Jean-Yves observe des erreurs threading.
- **Workaround actuel** : `_build_lifespan` close + lazy reopen module 23 (Phase 5 v1.0 acceptable car dashboard read-only seul, pas concurrence avec pipeline live).
- **Décision** : `pending` Phase 6+. **Surveillance pendant paper trading effective** : si Jean-Yves observe `sqlite3.ProgrammingError` ou divergence state durant les 6-8 semaines, escalation Phase 6+ avant PILOT.
