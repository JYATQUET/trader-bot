# Brief module 41-ter — Bug fix urgent partage pivot b4 → Filter C scoring v1.0

**Phase** : 13ter (post-DEC-046bis catastrophic regression revealed by backfill)
**Module** : 41-ter (Filter C pivot sharing — `compute_signal_score` détecte pivot une seule fois en amont et le propage à b4 + Filter C)
**Auteur** : Claude Strategist
**Date** : 2026-05-17
**Statut** : Round 1 brief urgent — GO Round 2 pre-code review direct
**Effort** : S ~2-4h Trader
**Antécédent** : DEC-046bis ACCEPTANCE post-module 41-bis fix `_score_b4_pivot` slicing ; bug NOUVEAU révélé par backfill propriétaire 2026-05-17 (0/11 ex DEC-042 préservés, 0 signal score ≥ 75 sur 8956 nouveaux)

---

## §1. Contexte — régression catastrophique post-module 41-bis

### Symptômes empiriques (backfill propriétaire 2026-05-17 post-module 41-bis)

| Critère DEC-046 | Attendu | Mesuré | Verdict |
|---|---|---|---|
| #4 Cluster Corticeira B nov 2013 préservé | score 75 bonne_opportunite | score **74 partielle** (downgrade Filter C gate) | ⚠️ MITIGÉ |
| #5 11 ex DEC-042 ≥ 8/11 préservés | 8/11 | **0/11** dans ±4 sem | ❌ ÉCHEC |
| Signaux ≥75 post-fix | équivalent legacy (58) | **0** sur 8956 | ❌ MASSIVE RÉGRESSION |

### Analyse breakdown signal id=11428 (Cluster B 2013-11-15, post-module 41-bis)

```
Filter B = 60/60 ✅
  b1=10 (gain 19.5% >= 15%)
  b2=10 (9 barres fortes)
  b3=10 (TB drawdown 4.4%)
  b4=10 (5 touches >= 3, pivot 1.313€)
  b5=10 (slope 0.20%/sem < 1%)
  b6=10 (TB pattern exempt)

Filter C = 0/30 ❌
  c1=0 reason="no pivot"
  c2=0 reason="no pivot"
  c3=0 reason="no pivot"
  c4=0 reason="no pivot"

Filter D = 10/10 ✅
Bonus TB compression = 5
gate_filter_c_required = -1 (clamp 75 → 74)
Score = 74 partielle
```

**Contradiction** : b4 détecte pivot 1.313€ (5 touches), mais Filter C dit "no pivot".

### Root cause — `compute_signal_score` lignes 911-915

`src/trader_bot/strategy/scoring.py:911-915` :

```python
# Pivot resolution for c-scoring: prefer external Pivot arg ; b4
# criterion only carries pivot_value (no full Pivot reconstruction).
# Callers that need accurate c-scoring should pass the Pivot
# explicitly via the ``pivot`` argument.
effective_pivot = pivot
```

→ `effective_pivot = pivot` (= arg `pivot` passé par caller). Pour `backfill_signals_historical.py:142` :
```python
score = compute_signal_score(
    weekly, daily, pivot=None,  # ← jamais pré-détecté
    config=config, ref_date=friday, breakout_date=friday,
    pivot_detector=pivot_detector,
)
```

→ `effective_pivot=None` → Filter C bypass (`scoring.py:917-938`) :
```python
if effective_pivot is None:
    c_score = 0
    c = FilterScoreBreakdown(..., criteria=(
        CriterionScore("c1", 0, ..., None, "no pivot"),
        CriterionScore("c2", 0, ..., None, "no pivot"),
        ...
    ))
```

→ **Tous les signaux backfill ont Filter C = 0** → gate downgrade → **max score 74 partielle**.

### Antériorité du bug

Le bug existait pré-module 41 et pré-module 41-bis. Il était **masqué** par :
- Pre-module 41 : `lookback_weeks=78` large → b4 pouvait détecter un pivot "par hasard" sur données récentes, Filter C aussi avec son propre re-detect (qui partageait le même hasard)
- Post-module 41-bis : b4 détecte correctement (slice ref_date), Filter C n'a **plus son propre re-detect** ou ne reçoit plus le hasard → écart révélé

**Module 41-bis a corrigé le slicing b4 mais n'a pas propagé le pivot à Filter C.** L'audit Item 1 grep s'est concentré sur les `_score_*` Filter B et n'a pas vu cette couche higher-level dans `compute_signal_score`.

**Cohérent message Strategist module 41-bis brief §1** : *"si bug persiste post-fix → escalation Strategist (probablement Filter C ou _score_b1/b5 affectés aussi)"*. C'est arrivé.

---

## §2. Mission

Modifier `compute_signal_score` pour **détecter le pivot une seule fois en amont** (via `pivot_detector` + slice à `ref_date`) et le propager à **b4 ET Filter C** simultanément. Éviter le re-detect dupliqué et corriger le bypass Filter C "no pivot".

---

## §3. Scope module 41-ter (4 items, S ~2-4h Trader)

### Item 1 — Audit grep complémentaire (S ~30 min)

Grep authoritative dans `scoring.py` pour confirmer :
- `compute_signal_score` ligne 911-915 = unique point de propagation pivot b4 → Filter C
- Aucun autre chemin de scoring affecté (Filter D ne dépend pas du pivot, bonus/malus utilisent `_detect_pattern_type` indépendant)

Livrable : `docs/audits/scoring_filter_c_pivot_sharing_2026-05-17.md` table markdown.

### Item 2 — Refactor `compute_signal_score` (S ~1h)

Stratégie : détecter le pivot **une seule fois** au début, passer aux 2 filters.

**Avant (lignes 904-915)** :
```python
scoring = _resolve_scoring_cfg(config)

b = evaluate_filter_b_v2_scored(
    weekly, daily, config=config, ref_date=ref_date,
    pivot_detector=pivot_detector,
)

# b4 a fait son propre pivot_detector(weekly_sliced) en interne
# mais le résultat n'est pas exposé.

effective_pivot = pivot  # = None du backfill
```

**Après (proposition Strategist, Trader libre proposer alternative via RFC)** :
```python
scoring = _resolve_scoring_cfg(config)

# R3 — Détection pivot UNIQUE en amont (slice ref_date cohérent
# module 41-bis _score_b4_pivot pattern).
detected_pivot = pivot
if detected_pivot is None and pivot_detector is not None:
    weekly_sliced = weekly.loc[weekly.index <= ref_date]
    try:
        detected_pivot = pivot_detector(weekly_sliced)
    except Exception as err:
        logger.debug("compute_signal_score pivot_detector raised: {}", err)
        detected_pivot = None

b = evaluate_filter_b_v2_scored(
    weekly, daily, config=config, ref_date=ref_date,
    pivot_detector=pivot_detector,  # b4 fait son re-detect identique
                                     # (no-op si même slice/params)
                                     # OU passer detected_pivot via param
                                     # additionnel — RFC Trader
)

effective_pivot = detected_pivot  # ← FIX : utilise pivot detected
                                   #         si pas externe fourni
```

**Trader propose via RFC** :
- Architecture alternative : passer `detected_pivot` à `evaluate_filter_b_v2_scored` via param pour éviter double détection ?
- Sémantique du fallback : `pivot or detected_pivot` cohérent ?
- Gestion exception pivot_detector (silent fail vs log warning) ?

### Item 3 — Tests régression (S ~30 min)

- `test_compute_signal_score_propagates_pivot_to_filter_c` : pass `pivot=None` + valid `pivot_detector` → assert `c_score > 0` (Filter C scoring effectif, pas bypass "no pivot")
- `test_compute_signal_score_external_pivot_overrides_detected` : pass `pivot=external_pivot` + `pivot_detector=other_detector` → assert Filter C utilise `external_pivot` (pas re-detect)
- `test_cluster_b_nov2013_full_score_post_fix` : Cluster Corticeira B 2013-11-15 → assert `score_total >= 75` post-fix (vs 74 partielle pre-fix)
- Test architectural invariant `inspect.signature` :
  - `evaluate_filter_b_v2_scored` doit accepter `pivot_detector` kwarg (inchangé)
  - `compute_signal_score` doit gérer `pivot is None` fallback à `pivot_detector` automatiquement

### Item 4 — Re-run backfill propriétaire (M ~2-3h propriétaire, hors scope Trader)

Trader livre Items 1-3. Propriétaire re-run :
```cmd
python scripts/backup_signals_db.py --source data/state.db
# Note: rollback préalable peut-être nécessaire si DB triple duplication non nettoyée
python scripts/backfill_signals_historical.py --tickers <univers européen> --start 2010-01-01 --end 2025-12-31 --db data/state.db
```

Audit post-backfill (RFC Trader peut documenter `calibration_v2_1ter_comparison.md` à partir des queries SQLite si propriétaire partage) :
- Cluster Corticeira B nov 2013 : score 75 bonne_opportunite (vs 74 partielle pre-fix) ← **OBLIGATOIRE DEC-046 #4**
- 11 ex DEC-042 ≥ 8/11 préservés ← **OBLIGATOIRE DEC-046 #5**
- COR.LS Cluster C 2014-2015 : signaux préservés (audit visuel propriétaire 2026-05-17)
- DIB.MI / AOF.DE / HYQ.DE / JEN.BR / LOTB.BR : Filter C >0 et signaux ≥ 75 réapparaissent

---

## §4. Conditions DEC-046ter acceptance (6 critères)

1. ✅ Audit Item 1 livré
2. ✅ `compute_signal_score` propage pivot detected par `pivot_detector` à `effective_pivot` si `pivot=None`
3. ✅ Tests régression Item 3 (≥ 3 NEW + invariant)
4. ✅ 0 régression Phase 2-3 tests existants
5. ✅ Ruff + mypy clean
6. ✅ Backward compat : caller passe `pivot=pre_detected` → comportement inchangé (priorité external pivot)

### Decision tree post-Round 3

- Si 1-6 MET → DEC-046ter « Bug fix Filter C pivot sharing » → propriétaire re-run backfill → re-évaluation DEC-046 critères 4+5 avec données fiables
- Si Filter C reste 0/30 post-fix → escalation Strategist (probablement Filter C scoring lui-même affecté, pas juste la résolution pivot)

---

## §5. Effort estimé

**S ~2-4h Trader** :

| Item | Effort |
|---|---|
| 1. Audit grep `compute_signal_score` pivot propagation | S ~30 min |
| 2. Refactor `compute_signal_score` ligne 904-915 | S ~1h |
| 3. Tests régression (3 NEW + invariant) | S ~30 min |
| 4. Re-run backfill (propriétaire authority) | M ~2-3h propriétaire |
| **Total Trader** | **S ~2h** |

---

## §6. Rappels critiques

- **GF-1** : no push sans propriétaire — worktree only
- **GF-8 #4-bis** : grep authoritative avant implémentation (Item 1)
- **Module 41 v2.1 + 41-bis PRÉSERVÉS** : lookback=32 + min_pattern_weeks=16 + Filter C gate + `_score_b4_pivot` slice — ne **PAS** modifier ces fixes
- **Module 41-ter = COMPLÉMENT** modules 41 + 41-bis, pas alternative
- **Backward compat** : `charter_version="v1.1"` boolean default + `evaluate_filter_*_v2` boolean inchangés
- **Pas de modification charter conventions LSL** (Miss_Monde p.7 source autoritative)

---

## §7. Méta-contexte

Module 41-ter = **finalisation propre du fix scoring engine**. Le module 41-bis a correctement fixé `_score_b4_pivot` slicing mais l'audit Item 1 n'a pas vu cette couche higher-level (`compute_signal_score`). Bug "lurking" révélé empiriquement par backfill propriétaire.

Post-module 41-ter :
- Re-run backfill propriétaire → données SQLite cohérentes Filter C scoring effectif
- Re-évaluation DEC-046 critères backfill-conditional avec données fiables
- Si OK → DEC-046 FULL ACCEPTANCE émise → tag `v2.3.0-recalibration-fixed-bis` + GO module 38 exits LSL
- Si nouveau bug → escalation Round 4 ajustement empirique

**Discipline #4-bis pre-code review** : Item 1 audit grep doit cette fois inclure `compute_signal_score` (et plus largement orchestrateur scoring) en plus des `_score_*` helpers Filter B/C/D. Étendre le grep authoritative scope au-dessus.

---

*Brief module 41-ter émis par Claude Strategist le 2026-05-17 post-
backfill propriétaire DEC-046bis révélant bug architectural antérieur
Filter C pivot resolution (`compute_signal_score` ligne 915
`effective_pivot = pivot` sans fallback `pivot_detector` detected
pivot). Bug masqué pré-module 41-bis par hasard structurel (Filter C
re-detect indépendant trouvait pivot "par hasard" sur fenêtre large
lookback=78). Module 41-bis corrigé `_score_b4_pivot` slice → b4
détecte correctement mais Filter C reste 0/30 → gate downgrade catastrophique.
Régression empirique : 0/11 ex DEC-042 préservés, 0 signal ≥75, Cluster
B 74 partielle. Effort S ~2-4h Trader (similaire module 41-bis).
Modules 41 v2.1 + 41-bis PRÉSERVÉS — module 41-ter = COMPLÉMENT
finalisation propre. Workflow Round 2 → 3 standard. Pré-requis aucun
(rollback DB côté propriétaire optionnel — triple duplication à
nettoyer avant re-backfill module 41-ter).*
