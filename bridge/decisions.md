# Bridge decisions — log append-only des décisions verrouillées

> Toute décision verrouillée par le strategist en session est consignée ici.
> Format : voir `bridge/PROTOCOL.md` §5 (squelette `bridge/templates/decision.md`).
> Convention : append-only, jamais réécrire. Une décision obsolète est `superseded` (statut updaté en append).
> Activation effective : à compter session N+3.

---

*Log vide à l'initialisation — bootstrap session N+2, 9 mai 2026.*
*(Note : les décisions des sessions N+1 et N+2 ne sont pas réinjectées rétroactivement ici, elles sont tracées dans les mini-handoffs `docs/phase_3b_session_handoff_2026-05-09_*.md`.)*

---

## DEC-001 — Acceptance audit `filters.py` + dette procédurale brief coverage

- **Date** : 2026-05-10
- **Session** : N+3
- **Contexte** : Premier audit coverage de la session N+3 sur `src/trader_bot/strategy/filters.py` (priorité 1, baseline 84.3 % probe IDEA-020 du 4 mai 2026). Trader a livré rapport complet (commits `970568a` + `c9eb709`) avec 18 tests ajoutés (Bucket B=12, C=6 mutualisations), suite cumulée 546/546, ruff clean, cumul Phase 3b 93.5 % → 95.0 %. Engagement #6 acquitté, engagement #4-bis 1 écart procédural mineur signalé §5.1 du rapport.
- **Options évaluées** :
  - **A — ACCEPTANCE READY** : audit accepté, plateau Bucket D=4 lignes validé en review #4-bis Strategist, on enchaîne audit suivant.
  - **B — WORK REQUIRED** : demander Trader d'ajouter tests sur lignes Bucket D malgré justification §7-D.
  - **C — BLOQUÉ** : escalation Jean-Yves (réservée Bucket A ≥ 1 ou bloqueur tooling).
- **Option retenue** : **A — ACCEPTANCE READY**.
- **Justification** :
  1. Cible ≥ 90 % atteinte avec marge confortable : **97.8 %** combiné stmt+branch (+13.5 pp vs baseline).
  2. **Bucket A = 0** confirmé par audit ligne-par-ligne Trader §9 + relecture Strategist directe in situ des sections 380-390 / 460-470 / 505-520 du source. Aucune comparaison inversée, aucun fallback inversé, aucun oubli `bool(...)` sémantique ; les FAIL-OPEN documentés (`_no_climax_run` len<7 → True, `_macro_blackout_clear` MISSING/STALE → True) sont cohérents avec la politique CLAUDE.md macro single-source-of-truth.
  3. Plateau Bucket D = 4 lignes (385, 465, 514, 518) intégralement justifié : defense in depth vs. invariants amont OHLCV/yfinance (NaN-free, prix > 0) et vs. caller-validated (`_build_breakout_candle` exige ≥ 21 bars avant C4). Conforme §4.3 Bucket D du brief.
  4. Coverage théorique max calculé `(279-4)/279 stmt + (78-4)/78 branch = 349/357 ≈ 97.8 %` **match exact** la mesure → plus rien à couvrir sans modifier `src/trader_bot/strategy/filters.py` (interdit §13). Option B contradictoire avec définition Bucket D du brief.
  5. Option C non applicable (pas de Bucket A, pas de bloqueur tooling — IDEA-020 confirmée fixée).
- **Impact** :
  - **Tests** : `tests/strategy/test_filters.py` +18 tests, 4 nouvelles classes `TestFilterAAuditN3` / `TestFilterBAuditN3` / `TestFilterCAuditN3` / `TestFilterDAuditN3` (segmentation propre vs classes existantes).
  - **Docs** : `docs/audits/audit_filters.md` sections §5–§10 + §15 remplies par Trader.
  - **Bridge** : `bridge/inbox-strategist.md` entrée 2026-05-10 (premier vrai message Trader → Strategist du protocole `/bridge/`).
  - **Source intacte** : `git diff 114ee95..970568a -- src/trader_bot/strategy/filters.py configs/strategy_shl_us_v1.1.yaml` = 0 ligne (interdits §13 respectés).
  - **Cumul Phase 3b** : 93.5 % → 95.0 % (+1.5 pp).
- **Dette procédurale identifiée (engagement #4-bis Trader §5.1)** :
  - La commande coverage du brief audit §3 (`--cov=src/trader_bot/strategy/filters`) est inopérante sur la stack `coverage 7.13.5` Py3.12/Win (warning `Module … was never imported` puis `ImportError: cannot load module more than once per process` en forme dottée).
  - Le standard `docs/coverage_tooling_setup.md §1.1` (`--cov=src --cov-branch tests/<module_path>`) reste l'autorité.
  - **Action** : les 5 briefs audit suivants (`trade_log`, `pivot`, `data/providers`, `score`, `utils/logging`) doivent utiliser exclusivement la forme standard `--cov=src` + lecture filtrée du rapport. Aucune modification de `docs/coverage_tooling_setup.md` requise (déjà correcte) ; correction côté Strategist sur la rédaction des briefs.
- **IDEA ouverte en cascade** : **IDEA-022** — rugosité typage `np.bool_` sur `_no_climax_run` ligne 532 (P3, à durcir avant Phase 4 mypy strict). Note `§10.4` du rapport audit, classée non-Bucket A par Trader, validée par Strategist.
- **Statut** : `active`
- **Références commits** :
  - `114ee95` (brief Strategist Étape 2.1.1)
  - `970568a` (audit Trader Étape 2.1.2)
  - `c9eb709` (correctif inbox Trader)
  - `<DEC-001 commit Strategist>` (cette décision)
  - `<IDEA-022 commit Strategist>` (chore(ideas))
- **Tag(s) impacté(s)** : aucun. Post `v0.3.0-phase-3b-complete` (`6d2f73a`), pré-tag éventuel post-audits N+3 complet (à arbitrer en fin de session).

---

## DEC-002 — Acceptance audit `trade_log.py` + correction procédurale brief + acquittement #4-bis Strategist←Trader

- **Date** : 2026-05-10
- **Session** : N+3
- **Contexte** : Deuxième audit coverage de la session N+3 sur `src/trader_bot/strategy/trade_log.py` (priorité 2, baseline 85.6 % probe IDEA-020). Trader a livré rapport complet (commits `ae28eb2` tests + `1b17b02` audit doc + inbox) avec 6 tests ajoutés (Bucket B=4 sur 2 raises × 2 sous-cas OR, Bucket C=2 sur dispatch `_scalar_to_json` Enum + TypeError), suite cumulée 552/552, ruff clean, cumul Phase 3b 95.0 % → 95.4 %. Engagement #6 acquitté. **3 inexactitudes mineures du brief Strategist signalées par Trader §5.1**, sans impact métier.
- **Options évaluées** :
  - **A — ACCEPTANCE READY** : audit accepté (cible atteinte, plateau Bucket D=7 lignes intégralement justifié), corrections procédurales actées en cascade pour les 4 briefs restants.
  - **B — WORK REQUIRED** : demander Trader d'ajouter tests sur lignes Bucket D malgré justification.
  - **C — BLOQUÉ** : escalation Jean-Yves (réservée Bucket A ≥ 1 ou bloqueur tooling).
- **Option retenue** : **A — ACCEPTANCE READY**.
- **Justification** :
  1. Cible ≥ 90 % atteinte : **91.7 %** combiné stmt+branch (+6.1 pp vs baseline). Marge confortable.
  2. **Bucket A = 0** confirmé par audit Trader §9 + relecture Strategist directe de la chaîne d'appels `build_trade_record` → `_build_executed_record` → helpers privés.
  3. Plateau Bucket D = 7 entrées (l. 401, 417, 427, 434, 437, 500, 511-515) **intégralement doublement protégé** : tous helpers privés sont uniquement appelés depuis `_build_executed_record`, qui lève à l. 304-310 si `exit_actions` vide ; et `_derive_exit_reason` est invoqué avec `cancellation_reason=None` hardcodé (l. 343), rendant la branche `if cancellation_reason is not None` (l. 499) inatteignable via l'API publique.
  4. Coverage théorique max calculé `(129-7+52-7) / (129+52) ≈ 92.3 %` ; mesure observée 91.7 % (écart -0.6 pp expliqué §10.5 du rapport — correspondance 1↔1 stmt-missing ↔ BrPart sur 7 guards Bucket D). Plus rien à couvrir sans modifier `src/trader_bot/strategy/trade_log.py` (interdit §13).
  5. Option C non applicable.
- **Impact** :
  - **Tests** : `tests/strategy/test_trade_log.py` +6 tests (`test_38` → `test_43`), top-level `def` (TL-Q1 strict respecté, pas de classes). Import `_scalar_to_json` ajouté à côté de `_enrich_event` et `_PHASE_RANK` déjà importés (convention privée déjà admise dans le test file).
  - **Docs** : `docs/audits/audit_trade_log.md` sections §5–§10 + §15 remplies par Trader.
  - **Bridge** : `bridge/inbox-strategist.md` entrée 2026-05-10 Étape 2.2.2 (deuxième message Trader → Strategist).
  - **Source intacte** : `git diff cc3c9a4..1b17b02 -- src/ configs/` = 0 ligne (interdits §13 respectés).
  - **Cumul Phase 3b** : 95.0 % → 95.4 % (+0.4 pp).
- **Engagement #4-bis acquittement Strategist←Trader (3 inexactitudes brief §11.6)** :
  1. Brief §2 et §4.1 « ~34 tests » → count `def` = 34 ✅, mais pytest collecte 38 (parametrize `test_d1_to_d5`). **Correction procédurale** : pour les 4 briefs restants (`pivot`, `data/providers`, `score`, `utils/logging`), utiliser le count pytest réel via `pytest --collect-only -q tests/<file>::` plutôt que `grep ^def test_`.
  2. Brief §11.6 « lignes 499-500 (`_derive_exit_reason` Priority 1 CANCELLED) couvertes par tests d1-d5 » : **incorrect**. Le chemin CANCELLED dispatch sur `_build_cancelled_record` (l. 188-192) qui assigne `exit_reason=cancellation_reason` directement (l. 275) ; `_derive_exit_reason` n'est appelé qu'au l. 343 dans `_build_executed_record` avec `cancellation_reason=None` hardcodé. La branche True du `if cancellation_reason is not None:` au l. 499 est dead code via l'API publique. Reclassification Trader Bucket D correcte.
  3. Brief §11.6 « ligne 511-515 (raise final) couverte par test n° 31 » : **incorrect**. Test 31 lève dans `_build_executed_record` l. 304-310 avant d'atteindre `_derive_exit_reason`. Reclassification Trader Bucket D correcte.
  - **Action procédurale ajoutée** : pour les 4 briefs restants, vérifier explicitement les chaînes d'appels (depth ≥ 2 helpers) avant d'attribuer une couverture présumée à un test existant. La méthode "lecture du code + remontée des invariants amont" appliquée par Trader §7-D devient le standard d'évaluation Strategist en pré-rédaction du brief.
- **Méta — Bucket A latent débusqué par #4-bis** : le rapport Trader §9 souligne qu'un brief annonçant à tort la couverture d'un code en réalité inatteignable peut, dans un autre contexte, signaler un vrai dead code (Bucket A). Ici le Trader a remonté la chaîne et conclu defense in depth volontaire. **Pattern à surveiller** dans les 4 audits restants : si Strategist annonce une couverture, Trader vérifie avant de classer.
- **Statut** : `active`
- **Références commits** :
  - `cc3c9a4` (brief Strategist Étape 2.2.1)
  - `ae28eb2` (audit Trader Étape 2.2.2 — tests)
  - `1b17b02` (audit Trader Étape 2.2.2 — doc + inbox)
  - `<DEC-002 commit Strategist>` (cette décision)
- **Tag(s) impacté(s)** : aucun.

---

## DEC-003 — Acceptance audit `pivot.py` + acquittement #4-bis ligne 141 reclassification + RUF002 procédural

- **Date** : 2026-05-10
- **Session** : N+3
- **Contexte** : Troisième audit coverage de la session N+3 sur `src/trader_bot/strategy/pivot.py` (priorité 2, baseline 87.4 % probe IDEA-020). Trader a livré rapport complet (commits `dc1ce96` tests + `a85b498` audit doc + inbox) avec 8 tests ajoutés (Bucket B=5 sur logs/structural filters/wrap, Bucket C=3 NaN guards). Suite cumulée 560/560, ruff clean, cumul Phase 3b 95.4 % → 95.9 %. Engagement #6 acquitté. **1 reclassification ligne 141 du brief §11.5 vers Bucket D documentée §7 avec preuve algorithmique** + 1 incident RUF002 procédural.
- **Options évaluées** :
  - **A — ACCEPTANCE READY** : audit accepté, plateau Bucket D=6 lignes intégralement justifié, reclassification ligne 141 acceptée avec preuve.
  - **B — WORK REQUIRED** : demander Trader d'ajouter test sur ligne 141 (clustering divergence Pass1↔Pass2).
  - **C — BLOQUÉ** : escalation Jean-Yves (réservée Bucket A ≥ 1).
- **Option retenue** : **A — ACCEPTANCE READY**.
- **Justification** :
  1. Cible ≥ 90 % atteinte avec marge confortable : **94.6 %** combiné stmt+branch (+7.2 pp vs baseline).
  2. **Bucket A = 0** confirmé par audit Trader §9 + relecture Strategist du source (validations entrées + tie-break v5 §4 cohérent IDEA-006).
  3. Plateau Bucket D = 6 entrées (l. 141, 235→246 False, 264, 271-272, 313, 350) intégralement justifié : invariants OHLCV (prix > 0) ou invariants caller (`detect_pivot_horizontal` court-circuit l. 134, `_build_candidates` boucle clusters non-vides) ou observability anti-régression future (l. 141 / IDEA-002).
  4. Coverage théorique max combiné ≈ 93.6 % (calculé §7-D du rapport) ; mesure observée 94.6 % — **au-dessus** du théorique parce que les BrPart partiels gagnés sur les chemins testés compensent (les 6 BrPart résiduels matchent strictement les 6 stmt missing). Match cohérent.
  5. Option B refusée : la branche ligne 141 (`_cluster_membership(asc) != _cluster_membership(desc)`) est **inatteignable en cas déterministe** d'après l'analyse statique du greedy `_greedy_cluster` (preuve §7 du rapport : `ref` est toujours « la dernière valeur jointe » dans les deux directions). Exiger un test exigerait soit modifier l'algorithme (interdit §13), soit construire un mock incohérent (anti-engagement #1). Le warning reste comme filet observability anti-régression future si IDEA-002 (clustering hiérarchique) est adopté ; classification Bucket D légitime.
  6. Option C non applicable.
- **Impact** :
  - **Tests** : `tests/strategy/test_pivot.py` +8 tests, 4 nouvelles classes synthétiques `TestNaNGuardsAuditN3`, `TestOutlierLoggingAuditN3`, `TestStructuralFiltersAuditN3`, `TestStaleAndStatusAuditN3`. Helper `_build_weekly_synthetic` interne au test file. **0 nouveau parquet** (interdit §13 respecté).
  - **Docs** : `docs/audits/audit_pivot.md` sections §5–§10 + §15 remplies par Trader.
  - **Bridge** : `bridge/inbox-strategist.md` entrée 2026-05-10 Étape 2.3.2.
  - **Source intacte** : `git diff 0431f1c..a85b498 -- src/ configs/` = 0 ligne. `OUTLIER_RATIO` non modifiée, monkeypatch utilisé pour B-1 ; loguru `logger` mocké via monkeypatch pour B-1 et B-4.
  - **Cumul Phase 3b** : 95.4 % → 95.9 % (+0.5 pp).
- **Engagement #4-bis Strategist↔Trader — ligne 141 reclassification** :
  - Brief Strategist §11.5 disait : « Candidat Bucket B **si constructible**, sinon Bucket D (invariant pratique) ». Hedging conditionnel volontaire post-DEC-002.
  - Trader a fait l'analyse statique de `_greedy_cluster` et démontré la symétrie : pour ascending `ref = max(cluster_values)` = dernier joint ; pour descending (sorted reversed) `ref = min(cluster_values)` = dernier joint. Conclusion : memberships symétriques par construction → branche divergence inatteignable → Bucket D légitime.
  - **Pas une inaccuracy du brief comme c'était le cas pour `trade_log.py` §11.6 (DEC-002)** — c'est l'application réussie du conditionnel hedged. **L'engagement #4-bis fonctionne comme prévu** : Strategist hedge, Trader analyse, classifie, justifie. **DEC-002 correction procédurale validée empiriquement**.
- **RUF002 procédural** :
  - Trader a introduit un caractère `×` (U+00D7) MULTIPLICATION SIGN dans une **docstring de test** (pas en source) lors de l'écriture de `test_all_tentative_right_edge_cluster_rejected`. Ruff RUF002 « ambiguous unicode » a relevé l'incident, Trader a corrigé inline en remplaçant par ` * ` ASCII.
  - **Convention durable acquise** : pour les multiplications dans les docstrings/commentaires (tests, briefs, audits), utiliser ` * ` ASCII et non `×` U+00D7. À retenir pour les 3 briefs restants.
- **Méta — Bucket A latent débusqué (consolidation pattern)** : 3 audits sur 3 ont validé le pattern « si un brief signale une zone "rare/inatteignable", remonter la chaîne d'appels OU faire l'analyse statique avant de classer Bucket D ». Vigilance maintenue pour les 3 audits restants : ce pattern reste un signal Bucket A potentiel si l'analyse révèle du vrai dead code.
- **Statut** : `active`
- **Références commits** :
  - `0431f1c` (brief Strategist Étape 2.3.1)
  - `dc1ce96` (audit Trader Étape 2.3.2 — tests)
  - `a85b498` (audit Trader Étape 2.3.2 — doc + inbox)
  - `<DEC-003 commit Strategist>` (cette décision)
- **Tag(s) impacté(s)** : aucun.

---

## DEC-004 — Acceptance audit `data/providers.py` + initiative #2 stricte Trader

- **Date** : 2026-05-10
- **Session** : N+3
- **Contexte** : Quatrième audit coverage de la session N+3 sur `src/trader_bot/data/providers.py` (priorité 3, baseline 88.0 % probe IDEA-020). Trader a livré rapport complet (commits `10e9404` tests + `7be107c` audit doc + inbox) avec 12 tests ajoutés (1 Bucket B, 9 Bucket C, **+2 tests E2 dédiés à l'engagement #2** au-delà du minimum). Suite cumulée 572/572, ruff clean, cumul Phase 3b 95.9 % → 96.6 %. Engagement #6 acquitté. **Coverage final 99.0 % combiné — la plus haute des 4 audits clos.**
- **Options évaluées** :
  - **A — ACCEPTANCE READY** : audit accepté, plateau Bucket D=1 ligne intégralement justifié.
  - **B — WORK REQUIRED** : refus du plateau Bucket D (non applicable ici, justification très solide).
  - **C — BLOQUÉ** : escalation Jean-Yves (réservée Bucket A ≥ 1).
- **Option retenue** : **A — ACCEPTANCE READY**.
- **Justification** :
  1. Cible ≥ 90 % atteinte avec marge **exceptionnelle** : **99.0 %** combiné stmt+branch (+11.0 pp vs baseline). La plus haute des 4 audits N+3.
  2. **Bucket A = 0** confirmé par audit Trader §9 + relecture Strategist du source (fallbacks legacy explicitement documentés dans la docstring du module Q7 adjustment strategy).
  3. Plateau Bucket D = 1 entrée (l. 192 `if self.cache is None: return None` dans `_from_cache`) justifié : caller `fetch_ohlcv` au l. 134-135 vérifie déjà `self.cache is not None` avant d'invoquer `_from_cache`. Guard défensif doublement protégé (même pattern que Bucket D plateau de `trade_log.py`).
  4. Coverage théorique max combiné ≈ 99.5 % ; mesure observée 99.0 % — match cohérent (1 stmt missing + 1 BrPart sur 145+46 = 99.5 % ≈ 99.0 %).
  5. Option B refusée : la branche est inatteignable via le pipeline normal d'API publique — l'exiger demanderait soit un test artificiel via appel direct au helper privé sans le caller-guard (anti-pattern défensif), soit modifier le source (interdit §13). La justification §7-D est aligné sur les conventions DEC-001 → DEC-003.
  6. Option C non applicable.
- **Impact** :
  - **Tests** : `tests/data/test_providers.py` +12 tests : classe `TestProvidersAuditN3` (7 tests fetch end-to-end, dont B-1, C-1, C-2, C-3, C-4, E2-1, E2-2) + 5 tests top-level pour helpers privés isolés (C-5 à C-9 sur `_scale_to_adjusted`, `_resample_adj_close_to_weekly`, `_extract_actions`).
  - **Docs** : `docs/audits/audit_providers.md` sections §5–§10 + §15 remplies par Trader. Engagement #2 explicitement acquitté §7 récap.
  - **Bridge** : `bridge/inbox-strategist.md` entrée 2026-05-10 Étape 2.4.2.
  - **Source intacte** : `git diff 9de514f..7be107c -- src/trader_bot/data/providers.py src/trader_bot/data/cache.py src/trader_bot/data/indicators.py src/trader_bot/utils/timeframes.py configs/` = 0 ligne. Constantes `_DEFAULT_RETRIES/_BACKOFF_S/_TIMEOUT_S` non modifiées (constructeur custom utilisé). 0 nouveau parquet (`tests/fixtures/` intact).
  - **Cumul Phase 3b** : 95.9 % → 96.6 % (+0.7 pp).
- **Initiative remarquable Trader — engagement #2 strict (E2-1, E2-2)** :
  - Trader a ajouté **2 tests dédiés** au-delà du minimum Bucket B/C (= 1 + 9 = 10) pour exercer explicitement les deux moitiés des OR composés `df is None or df.empty` (l. 258) et `idx_min > start or idx_max < end` (l. 202).
  - Ces lignes n'étaient PAS dans le `term-missing` baseline (coverage tool considérait les deux branches couvertes statistiquement), mais l'engagement #2 brief §14 demandait l'exercice explicite des deux moitiés.
  - **Application stricte de l'engagement, sans nécessité formelle** — bonne discipline. Pattern à reconnaître pour les 2 audits restants : si une condition composée est marquée engagement #2 dans le brief, vérifier l'exercice explicite des deux moitiés même si coverage tool dit "OK".
- **Note procédurale I001** :
  - Trader a relevé un I001 import order ruff dans son propre code de tests ajouté (`unittest.mock` mal placé après les imports `trader_bot`, isort convention violée) puis corrigé inline. **Pas RUF002** (DEC-003 sans incident sur cet audit). 0 modif source. Convention durable : pour les tests, respecter l'ordre stdlib → third-party → local.
- **Statut** : `active`
- **Références commits** :
  - `9de514f` (brief Strategist Étape 2.4.1)
  - `10e9404` (audit Trader Étape 2.4.2 — tests)
  - `7be107c` (audit Trader Étape 2.4.2 — doc + inbox)
  - `<DEC-004 commit Strategist>` (cette décision)
- **Tag(s) impacté(s)** : aucun.

---

## DEC-005 — Acceptance audit `score.py` — premier 100 % de la session

- **Date** : 2026-05-10
- **Session** : N+3
- **Contexte** : Cinquième audit coverage de la session N+3 sur `src/trader_bot/strategy/score.py` (priorité 3, baseline 89.1 % probe IDEA-020 — le plus proche du seuil 90 %). Trader a livré rapport (commits `a5a4d0e` tests + `9a385d7` audit doc + inbox) avec 5 tests ajoutés (Bucket B=3, C=2). **Coverage final 100.0 % combiné stmt+branch — premier audit de la session N+3 à atteindre le maximum**. Suite cumulée 577/577, ruff clean, cumul Phase 3b 96.6 % → 97.0 %.
- **Options évaluées** :
  - **A — ACCEPTANCE READY** : audit accepté, aucun plateau résiduel.
  - **B — WORK REQUIRED** : non applicable (100 % atteint, rien à demander de plus).
  - **C — BLOQUÉ** : non applicable.
- **Option retenue** : **A — ACCEPTANCE READY**.
- **Justification** :
  1. Cible largement dépassée : **100.0 %** (+10.9 pp vs baseline). 0 stmt missing, 0 BrPart résiduel.
  2. **Bucket A = 0** confirmé.
  3. **Bucket D = 0** — premier audit de la session sans plateau résiduel défensif. `score.py` étant pure compute (aucun I/O, aucune chaîne d'appels externe), aucun guard n'est doublement protégé strict ; toutes les branches sont réalisables via les inputs OHLCV/StrategyConfig/Pivot/TradeLevels.
  4. **Engagement #2 strictement honoré** : 4 branches `_linear_clamp` + 4 branches `_inverse_linear_clamp` + 3 raises `_normalise_weights` toutes exercées (5 nouveaux tests + parametrize existant `test_invalid_weights_raise`).
- **Impact** :
  - **Tests** : `tests/strategy/test_score.py` +5 tests : 1 nouvelle classe `TestSufficientHistoryAuditN3` (B-1 tightness else-path, B-2 mm_align ceiling) + 3 top-level pour helpers privés (B-3 `_inverse_linear_clamp` value ≤ best, C-1 `_linear_clamp` `high <= low`, C-2 `_inverse_linear_clamp` `worst <= best`).
  - **Docs** : `docs/audits/audit_score.md` sections §5–§10 + §15 remplies par Trader.
  - **Bridge** : `bridge/inbox-strategist.md` entrée 2026-05-10 Étape 2.5.2.
  - **Source intacte** : `git diff cbf08f1..9a385d7 -- src/ configs/` = 0 ligne. `DEFAULT_WEIGHTS` non modifiée (custom weights via argument).
  - **Cumul Phase 3b** : 96.6 % → 97.0 % (+0.4 pp).
- **Note méta — pattern « pure compute = pas de Bucket D »** :
  - 4 audits précédents avaient des plateaux Bucket D = 4 / 7 / 6 / 1 (filters / trade_log / pivot / providers).
  - `score.py` (pure compute, helpers stateless, aucune chaîne d'appels caller-validated) → Bucket D = 0 atteignable car toutes les branches défensives (`high <= low`, `value <= low`, `value >= high`, `prior > 0`, etc.) sont **toutes réalisables via les inputs publics** (config dégénérée injectable, OHLCV truncated injectable).
  - **Pattern à confirmer/infirmer sur `utils/logging.py`** (dernier audit) : encore plus pure (46 lignes, 1 fonction unique). Bucket D = 0 attendu.
- **Statut** : `active`
- **Références commits** :
  - `cbf08f1` (brief Strategist Étape 2.5.1)
  - `a5a4d0e` (audit Trader Étape 2.5.2 — tests)
  - `9a385d7` (audit Trader Étape 2.5.2 — doc + inbox)
  - `<DEC-005 commit Strategist>` (cette décision)
- **Tag(s) impacté(s)** : aucun.
