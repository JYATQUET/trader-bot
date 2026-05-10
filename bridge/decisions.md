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
