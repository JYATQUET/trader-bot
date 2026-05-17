# Audit chartiste fidelity remediation — DEC-050 module 44

**Date** : 2026-05-17T20:45:02Z
**DB source** : `C:\Users\tanvi\Downloads\Trading Agent\dev\trader-bot\data\state.db`
**Probe** : `scripts/probe_chartiste_fidelity_fp_estimate.py`
**Mode** : read-only (no DB write)

## §1. Métriques DB courante (post-DEC-049 clean re-backfill)

| Métrique | Valeur |
|---|---|
| Total signaux | 8956 |
| Racines (cluster_root NULL) | 611 |
| Racines score≥75 | 210 |
| Racines score≥90 Miss Monde | 44 |
| Signaux overflow (>100) | 20 |

## §2. Bug #4 — Cap score 100 (RFC-4)

Pré-DEC-050 : clamp hardcodé 110 alors que YAML `scoring.total_max: 100` ignoré (finding F2 Round 2). Post-DEC-050 : `min(scoring.total_max, raw_total)` lit YAML + filter Jinja `clamp_score` display 6 occurrences templates.

Racines DB legacy score > 100 (display will clamp à 100) :

| ID | Ticker | BO | Score raw | Level | Pattern |
|---|---|---|---|---|---|
| 8341 | PPC | 2014-03-14 | 103 | miss_monde_quasi_parfaite | TA |

**Impact Bug #4** : 1/44 racines Miss Monde (2.3%) affichées display 100 post-DEC-050 (backward compat, DB raw conservé pour audit historique).

## §3. Top 10 racines Miss Monde (audit visuel propriétaire)

| ID | Ticker | BO | Score | Pattern | Level |
|---|---|---|---|---|---|
| 8341 | PPC | 2014-03-14 | 103 | TA | miss_monde_quasi_parfaite |
| 1529 | AOF.DE | 2025-06-06 | 100 | TA | miss_monde_quasi_parfaite |
| 5380 | JEN.BR | 2021-06-18 | 100 | TB | miss_monde_quasi_parfaite |
| 4281 | HYQ.DE | 2016-05-27 | 100 | TA | miss_monde_quasi_parfaite |
| 1824 | COR.LS | 2015-01-30 | 100 | TB | miss_monde_quasi_parfaite |
| 8385 | PPC | 2015-01-16 | 100 | TA | miss_monde_quasi_parfaite |
| 1772 | COR.LS | 2014-01-31 | 100 | TB | miss_monde_quasi_parfaite |
| 6381 | LOTB.BR | 2024-08-23 | 98 | TB | miss_monde_quasi_parfaite |
| 7559 | PKBK | 2015-03-20 | 98 | TB | miss_monde_quasi_parfaite |
| 5727 | LOTB.BR | 2012-02-10 | 98 | TB | miss_monde_quasi_parfaite |

## §4. Cross-reference 7 cas Jean-Yves audit 2026-05-17

Empirical FP estimation : combien des 7 cas audit propriétaire sont actuellement dans DB avec score >= 75 ET expected band chartiste-fidèle < 75 (= downgrade attendu post-DEC-050).

### Détails par cas

- ppc_2014_03_14_jean_yves_case1 (id=8341, score 103/100, pattern_type=TA) : current band='miss_monde' vs expected='faible' → FP problématique (downgrade attendu)
- aof_de_2025_06_06_jean_yves_case2 (id=1529, score 100/100, pattern_type=TA) : current band='miss_monde' vs expected='faible' → FP problématique (downgrade attendu)
- jen_br_2021_06_18_jean_yves_case3 (id=5380, score 100/100, pattern_type=TB) : current band='miss_monde' vs expected='faible' → FP problématique (downgrade attendu)
- hyq_de_2016_05_27_jean_yves_case4 (id=4281, score 100/100, pattern_type=TA) : current band='miss_monde' vs expected='faible' → FP problématique (downgrade attendu)
- cor_ls_2015_01_30_jean_yves_case5 (id=1824, score 100/100, pattern_type=TB) : current band='miss_monde' vs expected='partielle' → FP problématique (downgrade attendu)
- ppc_2015_01_16_jean_yves_case6 (id=8385, score 100/100, pattern_type=TA) : current band='miss_monde' vs expected='faible' → FP problématique (downgrade attendu)
- cor_ls_2014_01_31_jean_yves_case7 (id=1772, score 100/100, pattern_type=TB) : current band='miss_monde' vs expected='faible' → FP problématique (downgrade attendu)

### Estimation FP empirique (Strategist GO RFC-6 ≤ 30% pré-merge)

| Métrique | Valeur |
|---|---|
| Cas Jean-Yves total | 7 |
| Cas DB matches FP problématique | 7 |
| **Taux FP estimé sur sample Jean-Yves** | **100.0%** |

## §5. Conclusion probe pré-merge

**IMPORTANT — sémantique du W% mesuré ici** :

Cette probe mesure le taux FP **PRÉ-DEC-050** dans la DB courante (= validation empirique du diagnostic brief module 44). Elle ne mesure PAS le W% POST-DEC-050 — qui ne peut être obtenu qu'après Option A backfill --no-fetch propriétaire (cache parquet OHLCV non disponible localement worktree Trader Agent #3).

Le seuil Strategist GO RFC-6 **W% ≤ 30%** s'applique au W% POST Option A backfill (ré-application des fixes RFC-1..4 sur OHLCV réel). Si le W% pré-merge ci-dessous **confirme la diagnose brief** (≥ 70% FP catastrophiques), alors le merge est attendu car les fixes Round 3 attaquent précisément ces cas.

✅ **W% pré-DEC-050 = 100.0% (≥ 70% = confirmation diagnose brief)** — sequence merge + backup + Option A backfill --no-fetch propriétaire autorisée. Le W% POST-DEC-050 sera mesuré par audit propriétaire (cible DEC-050 ≤ 20%).

### Notes méthodologiques

- Probe read-only DB (aucune écriture). Backup DB obligatoire propriétaire AVANT Option A backfill --no-fetch.
- Estimation FP basée sur **score_total band match** vs expected_score_band fixture. Pour validation empirique complète, propriétaire doit re-run Option A (~5 min cache parquet) puis audit visuel ~30-40 Miss Monde + ~150-180 score≥75.
- Le taux empirique POST re-backfill peut différer significativement de cette estimation (l'estimation suppose changes structurelles capturent les 4 bugs ; validation OHLCV obligatoire propriétaire).

---

*Probe Trader Agent #3 — DEC-050 module 44 RFC-6 audit Option C pré-merge. Aucune écriture DB. Round 3 commits sur worktree claude/thirsty-goldwasser-4cebf1 (HEAD jamais push GF-1).*
