# Brief module 42-bis — Bug fix urgent peuplement 3 colonnes SQLite + U-shape discriminant Cluster A v1.0

**Phase** : 13quater (post-DEC-047 CONDITIONAL ACCEPTANCE)
**Module** : 42-bis (peuplement `peak_date` / `bo_chartiste_date` / `pattern_high` + U-shape discriminant `_detect_pattern_type`)
**Auteur** : Claude Strategist
**Date** : 2026-05-17
**Statut** : Round 1 brief urgent — GO Round 2 pre-code review direct
**Effort** : S ~2-4h Trader
**Antécédent** : DEC-047 CONDITIONAL ACCEPTANCE post-backfill #4 module 42 ; 2 issues identifiées par audit Strategist

---

## §1. Contexte — 2 issues révélées par backfill #4

### Issue #1 — Peuplement 3 colonnes SQLite à 0%

Audit Strategist post-backfill #4 module 42 :

```
Total module 42 signals: 8956
  avec peak_date         : 0 (0%)
  avec bo_chartiste_date : 0 (0%)
  avec pattern_high      : 0 (0%)
```

**Schema OK** (Item 8a module 42 livré : 3 colonnes additives via `_add_columns_if_missing` SCHEMA_VERSION=1).

**Population FAIL** : aucun signal post-backfill n'a ces colonnes peuplées. Le wiring `compute_signal_score` → `SignalRecord` → `insert_signal` est **incomplet** :

- `scoring.py compute_signal_score` retourne `SignalScore` (avec `annotation_dates: AnnotationDates`) mais ne calcule/expose pas `peak_date`/`bo_chartiste_date`/`pattern_high` séparément (uniquement via `AnnotationDates.peak_date`, `AnnotationDates.bo_chartiste_date`, `AnnotationDates.pattern_high` enrichis module 42).
- `backfill_signals_historical.py` lignes 180-215 construit `SignalRecord` avec `annotation_*_date` + `pivot_*_date` mais **PAS** les 3 nouvelles colonnes `peak_date`/`bo_chartiste_date`/`pattern_high`.
- `state/persistence.py insert_signal` n'écrit pas ces 3 champs (probablement absents de `SignalRecord` dataclass ou de la `INSERT` SQL).

### Issue #2 — Cluster A COR.LS jan 2012 non éliminé (DEC-047 #10 fail)

Tuning simple Item 5 module 42 (RFC-3) :
- `consolidation_lookback_weeks: 30 → 40`
- `ta_min_drawdown: 0.15 → 0.18`

**Résultat empirique** : Cluster A still `pattern_type=TB` score 90-98 miss_monde :
```
id=11331 BO=2012-01-06 pattern=TB score=90
id=11332 BO=2012-01-13 pattern=TB score=98
id=11333 BO=2012-01-20 pattern=TB score=98
id=11334 BO=2012-01-27 pattern=TB score=85
id=11335 BO=2012-02-03 pattern=TB score=90
id=11336 BO=2012-02-10 pattern=TB score=75
```

Tuning seuils insuffisant pour discriminer TA "tasse longue" (avril-déc 2011 = ~36 sem) vs TB latérale serrée. **U-shape discriminant** (RFC-3 Round 4 conditional) nécessaire.

### Conséquence bloquante Item 7 Round 4 (JS revert)

Sans peuplement `peak_date` / `bo_chartiste_date` / `pattern_high` :
- Item 7 JS revert IMPOSSIBLE — `signal_detail.html` ne pourra pas remplacer les workarounds JS R11-R17 par les dates SQLite (toutes NULL).
- Dashboard markers vides post-revert → UI cassée.

Module 42-bis = **prerequisite** pour Round 4.

---

## §2. Mission

Compléter le wiring `compute_signal_score` → `SignalRecord` → `insert_signal` pour les 3 colonnes module 42 + ajouter U-shape discriminant `_detect_pattern_type` pour éliminer Cluster A faux positif TA mal détecté en TB.

---

## §3. Scope module 42-bis (4 items, S ~2-4h Trader)

### Item 1 — Audit grep #4-bis discipline étendue (S ~30 min)

Grep authoritative chemin données `compute_signal_score` → SQLite :
- `scoring.py SignalScore` retourne quels champs ? Comment exposer peak_date / bo_chartiste_date / pattern_high ?
- `pattern_dates.AnnotationDates` contient déjà ces champs ?
- `backfill_signals_historical.py SignalRecord` construction : quels champs propagés ?
- `state/persistence.py SignalRecord dataclass + insert_signal SQL` : quels INSERT colonnes ?

Livrable : `docs/audits/scoring_population_wire_audit_2026-05-17.md` table markdown identification points de wire manquants.

### Item 2 — Fix wiring peuplement 3 colonnes (S ~1-2h)

Modifications coordonnées (à confirmer per Item 1 audit) :

**Si `pattern_dates.AnnotationDates` expose déjà peak_date/bo_chartiste_date/pattern_high** :
- `backfill_signals_historical.py` : extraire ces champs de `score.annotation_dates` et passer à `SignalRecord(..., peak_date=..., bo_chartiste_date=..., pattern_high=...)`
- `state/persistence.py SignalRecord` : ajouter les 3 attributs dataclass
- `state/persistence.py insert_signal` : INSERT inclut les 3 colonnes

**Si `AnnotationDates` ne les expose pas** :
- `pattern_dates.py` AnnotationDates dataclass : ajouter `peak_date`, `bo_chartiste_date`, `pattern_high` Optional fields
- `compute_annotation_dates` retourne ces 3 valeurs computed (peak_date depuis `detect_post_pivot_peak`, bo_chartiste_date depuis `validate_breakout_chartiste`, pattern_high = max(high) entre 2a-2b)
- Wire backfill + persistence comme ci-dessus

Trader propose RFC architecture optimale via audit Item 1.

### Item 3 — U-shape discriminant Cluster A (S ~1-2h)

Hypothèse chartiste LSL (Miss_Monde p.7) : TA = tasse "U-shape" avec :
- Bord gauche (left rim) ≈ bord droit (right rim) en hauteur
- Fond (cup bottom) au milieu temporel + drawdown profond (typique 15-30%)
- Anse après tasse (handle = consolidation latérale finale pré-BO)

**TB** = base latérale serrée (consolidation plate) sans U-shape.

`_detect_pattern_type` enrichi :
```python
def _is_ta_ushape(
    weekly: pd.DataFrame,
    *,
    ref_date: pd.Timestamp,
    config: ...
) -> bool:
    """Detect TA U-shape pattern :
    1. Identifier left rim (premier haut local pré-fond)
    2. Identifier cup bottom (min low entre left_rim et ref_date - handle)
    3. Identifier right rim (haut local post-fond)
    4. Vérifier left_rim ≈ right_rim (tolérance e.g. ±5%)
    5. Vérifier drawdown left_rim → cup_bottom ≥ ta_min_drawdown (0.18)
    6. Vérifier duration left_rim → ref_date ≥ consolidation_lookback_weeks (40)
    Returns True si U-shape détectée.
    """
    ...
```

`_detect_pattern_type` modifié :
- Si U-shape détectée → `pattern_type=TA`
- Sinon si base latérale serrée → `pattern_type=TB`
- Sinon → `pattern_type=AMBIGUOUS` ou `None`

**Trader propose RFC** :
- Threshold rim equality tolerance (`rim_equality_pct`)
- Threshold cup bottom timing window (e.g. middle 30-70% of consolidation duration)
- Préservation Cluster B/C TB classification (= scénarios sans U-shape)

Cas test : Cluster A COR.LS BO 2012-01-13 → `pattern_type=TA` post-fix (vs TB current).

### Item 4 — Tests régression + re-run backfill (S ~30 min Trader, M ~2-3h propriétaire)

Trader livre :
- `tests/strategy/test_population_wire.py` (Items 1-2)
- `tests/strategy/test_ushape_discriminant.py` (Item 3) — assert Cluster A `pattern_type=TA`
- `tests/strategy/test_cluster_a_eliminated_post_ushape.py` — assert Cluster A score post-tuning + U-shape

Propriétaire hors scope Trader (cohérent module 41 pattern RFC-7) :
- `python scripts/backup_signals_db.py --source data/state.db`
- `python scripts/backfill_signals_historical.py --tickers <univers européen> --start 2010-01-01 --end 2025-12-31 --db data/state.db`
- Audit post-backfill : peak_date / bo_chartiste_date / pattern_high peuplés > 0% + Cluster A `pattern_type=TA` détecté

---

## §4. Conditions DEC-047bis acceptance (7 critères)

1. ✅ Audit Item 1 livré (table markdown identification points wire)
2. ✅ `peak_date` / `bo_chartiste_date` / `pattern_high` peuplés post-backfill > 80% des signaux (signaux avec pivot détecté)
3. ✅ U-shape discriminant opérationnel + tests
4. ✅ Cluster A jan 2012 reclassifié `pattern_type=TA` (vs TB current)
5. ✅ 0 régression Phase 2-3 + 11/11 ex DEC-042 préservés
6. ✅ Cluster B nov 2013 PRÉSERVÉ score ≥ 75 (DEC-046 #4 obligatoire)
7. ✅ Cluster C 2014-2015 PRÉSERVÉ score ≥ 75 (audit R18)

### Decision tree post-Round 3

- Si 1-7 MET → **DEC-047bis** « Peuplement 3 colonnes + U-shape Cluster A » → propriétaire re-run backfill #5 → re-évaluation DEC-047 final avec peuplement complet → Round 4 Item 7 JS revert
- Si Cluster A persiste TB → escalation Round 4 (peut-être pivot_detection logic + b3 scoring revision)
- Si peuplement < 80% → escalation Strategist (gap audit Item 1 vs implementation)

---

## §5. Effort estimé

**S ~2-4h Trader** :

| Item | Effort |
|---|---|
| 1. Audit grep wire chain compute_signal_score → SQLite | S ~30 min |
| 2. Fix wiring peuplement 3 colonnes (backfill + SignalRecord + insert_signal) | S ~1-2h |
| 3. U-shape discriminant `_detect_pattern_type` | S ~1-2h |
| 4. Tests régression + handoff | S ~30 min |
| 5. Re-run backfill (propriétaire authority hors scope Trader) | M ~2-3h |
| **Total Trader** | **S ~2-4h** |

---

## §6. Rappels critiques

- **GF-1** : no push sans propriétaire — worktree only
- **GF-8 #4-bis** : grep authoritative chain compute_signal_score → SQLite (audit Item 1)
- **Modules 41 + 41-bis + 41-ter + 42 PRÉSERVÉS strict** : aucun changement `_score_b4_pivot`, `compute_signal_score` upstream pivot, YAML lookback/min_pattern_weeks/Filter C gate, `_greedy_cluster` Option A, `pattern_dates.py detect_post_pivot_peak`/`validate_breakout_chartiste`
- **Schema SQLite déjà additif Item 8a module 42** : `_add_columns_if_missing` invoked, 3 colonnes présentes. Module 42-bis = **POPULATION**, pas schema.
- **Backward compat** `charter_version="v1.1"` + `evaluate_filter_*_v2` boolean inchangés
- **Backup DB obligatoire** AVANT re-run backfill #5

---

## §7. Méta-contexte

Module 42-bis = **complément critique module 42**. Le module 42 a livré le SCHEMA additif (Item 8a) + l'algorithme backend chartiste (Items 2-3-4-6) + tuning simple Cluster A (Item 5) MAIS :
- gap **wire population** non audité Item 1 module 42 (= focus algorithm, pas chain backend → SQLite)
- gap **U-shape discriminant** identifié comme conditional Round 4 dans brief module 42 RFC-3 — réactivé urgent car tuning simple insuffisant

Module 42-bis = **prerequisite Round 4 Item 7 JS revert workarounds R11-R17** :
- Sans peuplement, dashboard markers SQLite-driven impossible
- Pattern défensif Round 4 deferred (RFC-5 module 42) préservé

Post-Module 42-bis :
- Re-run backfill #5 propriétaire avec peuplement complet
- Validation DEC-047 critères #4 + #10 + peuplement
- Si OK → DEC-047 FULL ACCEPTANCE → Round 4 Item 7 JS revert
- Si OK → roadmap Option C Étape 8 brief module 43 déduplication clusters temporels
- Tag candidate `v2.4.0-chartiste-complete` post-Round 4

---

*Brief module 42-bis émis par Claude Strategist le 2026-05-17 post-
DEC-047 CONDITIONAL ACCEPTANCE révélant 2 issues : (1) peuplement
peak_date / bo_chartiste_date / pattern_high à 0% post-backfill #4
(schema OK Item 8a mais wire population gap entre `compute_signal_score`,
`SignalRecord`, `insert_signal`) ; (2) Cluster A COR.LS jan 2012 non
éliminé (still pattern_type=TB score 90-98) — tuning simple Item 5
insuffisant, U-shape discriminant RFC-3 deferred réactivé urgent. Effort
S ~2-4h Trader. Module 42-bis = COMPLÉMENT module 42, prerequisite
Round 4 Item 7 JS revert. Modules 41 + 41-bis + 41-ter + 42 PRÉSERVÉS
strict. Workflow Round 2 → 3 standard (pre-code review RFC focus
architecture wire + thresholds U-shape).*
