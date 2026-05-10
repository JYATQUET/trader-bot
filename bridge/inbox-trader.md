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

---

## 2026-05-10 — Session N+3, Étape 2.2.1 — Audit `trade_log.py` (priorité 2)

Brief long → **`docs/audits/audit_trade_log.md`**.

Synthèse :
- Module : `src/trader_bot/strategy/trade_log.py` (572 lignes), tests
  `tests/strategy/test_trade_log.py` (~34 tests top-level, pas de
  classes — convention à respecter ou justifier).
- Coverage de référence (probe IDEA-020, 4 mai 2026) : **85.6 %**.
- Cible : **≥ 90 %** OU plateau résiduel intégralement Bucket D justifié.
- Méthodologie : 6 étapes / 4 buckets identique à l'audit `filters.py`
  (cf. brief §4 + §11 zones structurellement candidates).
- **Bucket A = STOP escalation immédiate** (ne pas corriger, ne pas
  écrire de test, attendre arbitrage Jean-Yves + Strategist).

⚠️ **DEC-001 dette procédurale acquittée** — commande coverage
imposée : `--cov=src --cov-branch tests/strategy/test_trade_log.py`
puis lecture filtrée du rapport sur la ligne `trade_log.py`. Ne PAS
utiliser `--cov=src/trader_bot/strategy/trade_log` ni la forme dottée
(les deux sont inopérantes sur stack `coverage 7.13.5` Py3.12/Win).

Spécificité du module (cf. brief §1 + §11) :
- Beaucoup de raises pré-condition (`build_trade_record` 3 cas,
  `_build_executed_record`, `_derive_exit_reason`, `_scalar_to_json`).
- Plusieurs guards défensifs **doublement protégés** par des raises
  amont (`_compute_pnl`, `_compute_duration_*`, `_compute_weighted_avg`)
  — candidats Bucket D forts à justifier en remontant la chaîne
  d'appels.
- Sérialisation `_scalar_to_json` : 9 dispatch + raise final TypeError,
  branches NaN-float et `TypeError` final candidates Bucket B.

Engagements actifs : #1 symbolique, #2 anti-monotonicité, #3 types
exhaustifs (pertinent sur `_scalar_to_json`), #4 / #4-bis cohérence,
**#6 coverage report par module au handoff**.

Interdits : modifier `src/trader_bot/strategy/trade_log.py`, modifier
`src/trader_bot/strategy/types.py`, modifier
`configs/strategy_shl_us_v1.1.yaml`, `git push` sans validation
Jean-Yves, ops Git destructives (GF-1), commandes coverage `--cov=src/...`
ou dottée (DEC-001).

Livrable Trader (cf. brief §12) : compléter sections §5–§10 (et §9 si
Bucket A) du fichier `docs/audits/audit_trade_log.md`, éventuel commit
tests `test(trade_log): cover bucket B+C branches — audit N+3`, et
append message court dans `bridge/inbox-strategist.md` avec verdict
`ACCEPTANCE READY` / `WORK REQUIRED` / `BLOQUÉ`.

GO Étape 2.2.2 (Trader).

---

## 2026-05-10 — Session N+3, Étape 2.3.1 — Audit `pivot.py` (priorité 2)

Brief long → **`docs/audits/audit_pivot.md`**.

Synthèse :
- Module : `src/trader_bot/strategy/pivot.py` (419 lignes), tests
  `tests/strategy/test_pivot.py` (18 méthodes dans 12 classes,
  fixtures parquet réelles dans `tests/fixtures/pivot/`).
- Coverage de référence (probe IDEA-020) : **87.4 %**.
- Cible : **≥ 90 %** OU plateau résiduel intégralement Bucket D justifié.
- Méthodologie identique aux 2 audits précédents (6 étapes / 4 buckets /
  Bucket A = STOP escalation).

⚠️ **DEC-001 dette procédurale** acquittée — commande coverage imposée :
`pytest --cov=src --cov-branch tests/strategy/test_pivot.py` +
filtrage manuel sur la ligne `pivot.py`.

⚠️ **DEC-002 correction procédurale** :
- Comptage tests via `pytest --collect-only -q tests/<file>::` (pas
  grep `^def test_`).
- Brief §11 zones structurelles **n'attribue pas** de couverture
  présumée par test existant — Trader vérifie sur la sortie coverage
  brute (engagement #4-bis post-audit `trade_log.py` qui a relevé
  2 attributions incorrectes en §11.6 du brief précédent).

Spécificités du module (cf. brief §1 + §11) :
- Algorithme 4-step (`_detect_swings` v5 right-edge + `_greedy_cluster`
  Pass1+Pass2 + `_build_candidates` collapse + tri tie-break 4-clés).
- 5 raises validation entrée (4 sur params + 1 sur colonne manquante).
- 3 logs branchés (outlier swing, divergence clustering Pass1↔Pass2
  IDEA-002, stale pivot > 20 weeks).
- Tie-break v5 §4 4 branches (`current_close` None / pivot ≥ close /
  bullish below / bearish below — IDEA-006).
- Status inheritance v5 §1 dans `_collapse_close_in_time`.

Engagements actifs : #1 symbolique (préférer DataFrame in-memory aux
nouveaux parquets ; ne PAS générer de fixtures parquet sans validation
Jean-Yves), #2 anti-monotonicité (condition composée
`not 0 < max_spread_pct < 1` + tri tie-break 4-clés), #3 types
exhaustifs (Literal `PivotSide`), #4 / #4-bis cohérence,
**#6 coverage report par module au handoff**.

Interdits : modifier `src/trader_bot/strategy/pivot.py`, modifier
`src/trader_bot/strategy/types.py`, modifier
`configs/strategy_shl_us_v1.1.yaml`, modifier `OUTLIER_RATIO`
(monkeypatch admis pour tests), générer fixtures parquet sans accord,
`git push` sans validation Jean-Yves, ops Git destructives (GF-1),
commandes coverage `--cov=src/...` ou dottée (DEC-001).

Livrable Trader (cf. brief §12) : compléter sections §5–§10 (et §9 si
Bucket A) du fichier `docs/audits/audit_pivot.md`, éventuel commit
tests `test(pivot): cover bucket B+C branches — audit N+3`, et append
message court dans `bridge/inbox-strategist.md` avec verdict
`ACCEPTANCE READY` / `WORK REQUIRED` / `BLOQUÉ`.

GO Étape 2.3.2 (Trader).

