# Inbox trader — messages Strategist → Trader (append-only)

> Le strategist (claude.ai) dépose ici les briefs / questions / consignes destinés au trader (agent local Claude Code).
> Format : voir `bridge/PROTOCOL.md` §3.
> Convention : append-only, jamais réécrire, jamais supprimer.

---

*Vide à l'initialisation — bootstrap session N+2, 9 mai 2026.*

---

## 2026-05-10 — Session N+3, Étape 2.1.1 — Audit `filters.py` (priorité 1)

Brief long → **`docs/audits/audit_filters.md`**.

Synthèse :
- Module : `src/trader_bot/strategy/filters.py` (679 lignes), tests
  `tests/strategy/test_filters.py` (~25 tests).
- Coverage de référence (probe IDEA-020, 4 mai 2026) : **84.3 %**.
- Cible : **≥ 90 %** OU plateau résiduel intégralement Bucket D justifié.
- Méthodologie : 6 étapes / 4 buckets (A bug latent / B test manquant
  réalisable / C défensive testable / D défensive non testable).
- **Bucket A = STOP escalation immédiate** (ne pas corriger, ne pas
  écrire de test, attendre arbitrage Jean-Yves + Strategist).
- Pré-requis tooling : `pytest-cov` 7.1.0 OK depuis clôture **IDEA-020**
  (cf. `docs/coverage_tooling_setup.md`). Si régression observée :
  STOP escalation.
- Engagements actifs : #1 symbolique, #2 anti-monotonicité, #3 types,
  #4 / #4-bis cohérence, **#6 coverage report par module au handoff**.
- Interdits : modifier `src/trader_bot/strategy/filters.py`, modifier
  `configs/strategy_shl_us_v1.1.yaml`, `git push` sans validation
  Jean-Yves, ops Git destructives (GF-1).

Livrable Trader (cf. brief §12) : compléter sections §5–§10 (et §9 si
Bucket A) du fichier `docs/audits/audit_filters.md`, éventuel commit
tests `test(filters): cover bucket B+C branches — audit N+3`, et
append message court dans `bridge/inbox-strategist.md` avec verdict
`ACCEPTANCE READY` / `WORK REQUIRED` / `BLOQUÉ`.

GO Étape 2.1.2 (Trader).

