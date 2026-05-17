# Brief module 42 — Algo chartiste backend complet (sommet "1" + 2a + BO validation + greedy cluster + `_detect_pattern_type` + revert workarounds JS) v1.0

**Phase** : 13quater (post-DEC-046 FULL ACCEPTANCE module 41-ter)
**Module** : 42 (scoring engine backend chartiste-complet + revert workarounds JS R11-R17)
**Auteur** : Claude Strategist
**Date** : 2026-05-17
**Statut** : Round 1 brief posé — GO Round 2 pre-code review direct
**Effort** : M ~6-10h Trader
**Antécédent** : DEC-046 FULL ACCEPTANCE post-modules 41 + 41-bis + 41-ter (5 FULL ACCEPTANCE consécutives Trader). Backfill v2.3 validé : 11/11 ex DEC-042 préservés score ≥ 75, Cluster Corticeira B nov 2013 amélioré à 90-100 miss_monde, Cluster C 2014-2015 préservé.

---

## §1. Contexte — recadrage propriétaire + findings audit visuel

### Recadrage Jean-Yves R17 2026-05-17 (anti-workaround JS)

> *"Gaffe, je ne veux pas de changement purement cosmétique. Il faut que l'algo calcule correctement les 0, 1, 2 et 3 !"*

5+ rounds de workarounds JS dans `signal_detail.html` (R11-R17) calculent côté frontend ce qui devrait être backend :
- R11 : "1 Fin hausse" = max(high) JS
- R11 : "2a" = candle suivant peak JS
- R12 : "3 BO" chartiste recalculé JS
- R12 : "Cassure pattern" = max(high) 2a/2b JS
- R15 : 2a + type pattern split JS (markers séparés)
- R17 : "0 Début zone ascendante" = close anno_1_start JS

Discipline Strategist confirmée : **pas de nouveau workaround JS**, backend scoring engine = source de vérité.

### Findings audit visuel R10/R12/R18 propriétaire (4 clusters COR.LS)

| Cluster | Période BO | Verdict chartiste | Pattern réel | Status post-fix v2.3 |
|---|---|---|---|---|
| A | 13/20-01-2012 | ❌ FAUX POSITIF | TA chartiste avril-déc 2011 | Score 98 (NON éliminé) — bug `_detect_pattern_type` |
| B+ | 14/21/28-12-2012 | ❌ FAUX POSITIF | TB pas propre | Score 103 (NON éliminé) — Filter B critères permissifs |
| B | 15-11-2013 → 31-01-2014 | ✅ VRAI POSITIF "pas mal" | TB confirmé | Score 90-100 ✅ |
| C | 14-11-2014 → 06-03-2015 | ✅ VRAI POSITIF "OK" | TB consolidation | Score 75-100 ✅ |

### Findings AOF.DE BO précoce R12

Audit visuel R12 : AOF.DE BO scoring 09-10-2015 vs chartiste 23-10-2015 (BO précoce, première candle non-confirmée par follow-through).

**Post-backfill v2.3 validation** : `AOF.DE BO_real=23-10-2015 pivot=9.836 score=100` ✅ — détection BO chartiste alignée empiriquement. Mais l'algo reste sensible : validation BO date sera explicitée (vs hasard de cassure pattern).

### Finding bonus DEC-046 — greedy cluster chain effect

Documenté `docs/audits/calibration_v2_1_comparison.md §3` :

`_greedy_cluster` agrège toutes les swings sous `max_spread_pct=0.20` via chaînage transitif. Exemple COR.LS swings 2015-02 :
```
[2.90, 3.04, 3.14, 3.20, 3.25, 3.40, 3.75, 3.84]
forment UN SEUL CLUSTER (2.90×1.20=3.48 absorbe 3.04..3.40,
puis 3.48×1.20=4.18 absorbe 3.75, 3.84). Spread totale 30% > 20%
→ _build_candidates rejette → aucun pivot.
```

Lookback réduit (32) aide mais ne résout pas le chain effect quand BO très au-dessus du pattern.

---

## §2. Mission

Implémenter **algo chartiste backend complet** dans le scoring engine pour :

1. **Détection sommet "1 Fin hausse"** algorithmique (max high post-pivot, pré-retracement)
2. **Calcul `annotation_2a_date` chartistement-correct** (candle suivant sommet, pas approximation BO-24 sem)
3. **Validation BO date chartiste** (vs détection précoce première touche)
4. **Détection structure pattern complète** (peak + retracement + base/anse + breakout confirmé)
5. **Bug fix `_detect_pattern_type`** Cluster A misclassification TB → TA
6. **Recalibration empirique Filter B** (Cluster B+ faux positif)
7. **Greedy cluster refactor** (non-transitif ou DBSCAN-style)
8. **Revert workarounds JS R11-R17** (`signal_detail.html` utilise SQLite directement)

Aboutissement : **scoring engine chartiste-fidèle**, JS frontend = afficheur passif, élimination faux positifs Cluster A + B+ identifiés audit R18.

---

## §3. Scope module 42 (8 items, M ~6-10h Trader)

### Item 1 — Audit grep complet scoring engine (S ~1h)

Grep authoritative ÉTENDU (cohérent lesson learned module 41-bis → 41-ter) :
- Orchestrateurs : `compute_signal_score`, `evaluate_filter_*_v2_scored`
- Helpers : tous `_score_*` Filter B/C/D
- Detection : `_detect_pattern_type`, `compute_annotation_dates`
- Pivot : `detect_pivot_horizontal`, `_greedy_cluster`, `_build_candidates`

Livrable : `docs/audits/scoring_engine_chartiste_audit_2026-05-17.md` table markdown avec :
- Fonctions affectées par chaque sub-item du brief
- Dependencies cross-modules
- Points d'intégration ground truth fixture

### Item 2 — Détection sommet "1 Fin hausse" backend (M ~2h)

**`strategy/scoring.py` ou nouveau `strategy/pattern_dates.py`** :

```python
def detect_post_pivot_peak(
    weekly: pd.DataFrame,
    pivot: Pivot,
    *,
    ref_date: pd.Timestamp,
    retracement_min_weeks: int = 4,
) -> pd.Timestamp | None:
    """Detect the post-pivot peak (highest high after pivot_first_touch
    before a confirmed retracement of >= retracement_min_weeks consecutive
    weeks of lower highs).

    Convention chartiste LSL : "1 Fin hausse" = sommet de la zone
    ascendante = max(high) entre pivot_first_touch et début du retracement.

    Returns None if no peak with confirmed retracement found.
    """
    ...
```

Algorithme :
1. Restreindre `weekly` à `weekly.loc[pivot.first_touch:ref_date]`
2. Itérer candles, suivre `running_max_high`
3. Détecter retracement quand `running_max - current_high > retracement_threshold` ET ≥ `retracement_min_weeks` consécutifs lower highs
4. Retourner `running_max` candle date

**Trader libre proposer alternative via RFC** :
- Threshold `retracement_threshold_pct` (ex: 5% drawdown)
- Variation `retracement_min_weeks` selon `pattern_type` (TB courte vs TA longue tasse)

### Item 3 — Calcul `annotation_2a_date` chartistement-correct (S ~30 min)

**`compute_annotation_dates`** (déjà existante module 40) enrichie :

```python
def compute_annotation_dates(
    pivot: Pivot | None,
    weekly: pd.DataFrame,
    breakout_date: pd.Timestamp,
    *,
    b1_trend_duration_weeks: int,
) -> AnnotationDates:
    """Compute LWC chart annotation dates.

    R18 amendment : annotation_2a_date = candle SUIVANT le sommet "1"
    (= peak_date + 1 weekly bar), pas BO - b4.lookback_weeks ni
    pivot.touches[0/-1] approximation.
    """
    if pivot is None:
        return AnnotationDates(...)  # all None

    peak_date = detect_post_pivot_peak(weekly, pivot, ref_date=breakout_date)
    if peak_date is None:
        # Fallback : utiliser pivot.touches[-1] comme proxy
        peak_date = pivot.touches[-1][0]

    # 2a = candle suivant immédiatement le sommet
    peak_idx = weekly.index.searchsorted(peak_date)
    anno_2a_date = weekly.index[peak_idx + 1] if peak_idx + 1 < len(weekly) else peak_date

    # 2b = BO - 1 week
    anno_2b_date = breakout_date - pd.Timedelta(weeks=1)

    # 1 = sommet (peak)
    # 0 = pivot value (level horizontal)
    # ...
```

### Item 4 — Validation BO date chartiste (M ~2h)

Nouveau critère Filter C ou nouvelle fonction :

```python
def validate_breakout_chartiste(
    daily: pd.DataFrame,
    weekly: pd.DataFrame,
    pivot: Pivot,
    pattern_high: float,
    *,
    breakout_date: pd.Timestamp,
    follow_through_min_weeks: int = 1,
    volume_threshold_factor: float = 1.0,  # multiplier of MA20
) -> tuple[pd.Timestamp | None, dict]:
    """Validate BO date chartistement :
    - close > pattern_high
    - close > open (bullish candle)
    - volume > MA20 × volume_threshold_factor
    - follow-through : ≥ follow_through_min_weeks bullish candles

    Returns (validated_bo_date, breakdown_dict).
    Si validation échoue → returns (None, breakdown).
    """
    ...
```

Champ SQLite additif :
```sql
ALTER TABLE signals ADD COLUMN bo_chartiste_date TEXT;
```

`breakout_date` SQLite reste celui du scoring (BO scoring détecté), `bo_chartiste_date` = celui validé chartiste (peut différer si BO précoce).

### Item 5 — Bug fix `_detect_pattern_type` (Cluster A TB → TA) (M ~1-2h)

**`strategy/filters_v2_lsl.py` ou `scoring.py`** : revisiter `_detect_pattern_type` algorithm.

Cluster A COR.LS jan 2012 :
- Detected : `pattern_type=TB`
- Chartiste : TA (tasse avril-déc 2011 + anse jan 2012)

Hypothèse cause : drawdown TA insuffisamment profond pour discrimination claire vs TB. Trader investigation requise.

**Trader propose RFC** :
- Seuils drawdown TA vs TB (Miss_Monde p.7 référence)
- Durée tasse minimum pour TA (e.g. ≥ 12 semaines)
- Forme U-shape vs flat consolidation

Tests régression : Cluster A 13-01-2012 → `pattern_type=TA` post-fix.

### Item 6 — Greedy cluster refactor (M ~2h)

**`strategy/pivot.py`** : `_greedy_cluster` refactor non-transitif.

Trader propose RFC :
- Option A : greedy non-transitif (cluster = swings dans `[base, base × (1+max_spread)]`, pas chain)
- Option B : DBSCAN-style avec distance fixe (pas ratio)
- Option C : multi-pivot detection (retourne plusieurs pivots distincts si chain effect)

Cas test : COR.LS swings 2015-02 `[2.90, 3.04, ..., 3.84]` → doit produire 2-3 clusters distincts (ex: 2.90-3.40 + 3.75-3.84) au lieu d'un seul rejeté.

### Item 7 — Revert workarounds JS R11-R17 (XS ~30 min)

Une fois Items 2-6 livrés + DB repopulée avec dates SQLite chartistement-correctes :

**`signal_detail.html`** :
- Supprimer `_computeAnnoDates` JS (peak detection, candle suivant, boChartiste recalcul)
- Supprimer `_drawTrendLine` peak detection JS
- Supprimer `_drawBreakoutLine` max(high) JS recalcul
- Supprimer `_findOriginCandle` originPrice JS
- Restaurer markers utilisant directement :
  - `signal.peak_date` (NEW Item 2)
  - `signal.annotation_2a_date` (NEW Item 3 corrigé)
  - `signal.annotation_2b_date` (NEW Item 3 corrigé)
  - `signal.bo_chartiste_date` (NEW Item 4)
  - `signal.pivot_eur` (recalibré modules 41 + 41-bis + 41-ter)

JS frontend devient afficheur passif.

### Item 8 — Tests régression + commit + handoff (S ~1-2h)

- `tests/strategy/test_detect_post_pivot_peak.py` (Item 2)
- `tests/strategy/test_validate_breakout_chartiste.py` (Item 4)
- `tests/strategy/test_pattern_type_cluster_a.py` (Item 5)
- `tests/strategy/test_greedy_cluster_non_transitive.py` (Item 6)
- `tests/dashboard/test_signal_detail_no_workarounds.py` (Item 7 — vérifie absence des helpers JS removed)
- Ground truth fixture enrichie (4 clusters COR.LS + 11 ex DEC-042 post-backfill v2.3)
- Coverage scoring engine ≥ 85%, Ruff/mypy clean

---

## §4. Conditions DEC-047 acceptance (10 critères)

1. ✅ Audit Item 1 livré
2. ✅ `detect_post_pivot_peak` opérationnel + tests
3. ✅ `compute_annotation_dates` enrichie (peak_date + 2a corrigé)
4. ✅ `validate_breakout_chartiste` + champ SQLite `bo_chartiste_date` additif
5. ✅ `_detect_pattern_type` fix Cluster A TB → TA
6. ✅ `_greedy_cluster` refactor non-transitif (cas COR.LS 2015-02)
7. ✅ Workarounds JS R11-R17 revertés dans `signal_detail.html`
8. ✅ Tests régression Items 2-7 + ground truth fixture enrichie
9. ✅ 0 régression Phase 2-3 + 11/11 ex DEC-042 préservés
10. ✅ Cluster A jan 2012 + B+ déc 2012 ÉLIMINÉS (faux positifs R18)

### Decision tree post-Round 3

- Si 1-10 MET → **DEC-047** « Scoring engine chartiste-complet + revert workarounds JS »
- → Propriétaire re-run backfill #4 avec algo complet
- → Validation audit visuel Cluster A + B+ éliminés
- → Tag candidate `v2.4.0-chartiste-complete`
- → roadmap Option C Étape 8 = brief module 43 déduplication clusters

- Si Cluster A + B+ persistent → escalation Strategist (Round 4 ajustement seuils)
- Si workarounds JS revert casse l'UI → Round 4 conditional (algo SQLite incomplet)

---

## §5. Effort estimé

**M ~6-10h Trader** :

| Item | Effort |
|---|---|
| 1. Audit grep complet scoring engine | S ~1h |
| 2. Détection sommet "1 Fin hausse" backend | M ~2h |
| 3. `compute_annotation_dates` enrichie | S ~30 min |
| 4. Validation BO date chartiste | M ~2h |
| 5. Bug fix `_detect_pattern_type` Cluster A | M ~1-2h |
| 6. Greedy cluster refactor | M ~2h |
| 7. Revert workarounds JS R11-R17 | XS ~30 min |
| 8. Tests régression + commit + handoff | S ~1-2h |
| **Total** | **M ~6-10h** |

Trader libre proposer **scope reduction** via RFC si Items combinables (e.g. Items 2+3 fusionnables).

---

## §6. Rappels critiques

- **GF-1** : no push sans propriétaire — worktree only
- **GF-8 #4-bis ÉTENDU** : grep authoritative inclut orchestrateurs + helpers + détection + pivot (lesson learned modules 41-bis → 41-ter)
- **Modules 41 v2.1 + 41-bis + 41-ter PRÉSERVÉS strict** : `lookback_weeks=32`, `min_pattern_weeks=16`, `_score_b4_pivot` slice, `compute_signal_score` upstream pivot detection, Filter C gate downgrade
- **Backward compat** `charter_version="v1.1"` boolean default + `evaluate_filter_*_v2` boolean inchangés
- **Schema SQLite additif strict** (RFC-2 pattern) : `bo_chartiste_date` + éventuellement `peak_date`, `pattern_high`
- **Backup DB obligatoire** AVANT re-run backfill #4
- **Pas de modification charter conventions LSL** (Miss_Monde p.7 source autoritative)
- **Ground truth fixture enrichie** : entries clusters COR.LS A/B+/B/C + 11 ex DEC-042 post-backfill v2.3 validés

---

## §7. Méta-contexte

Module 42 = **scoring engine chartiste-fidèle complet**. Permet :

1. **Élimination workarounds JS** R11-R17 → JS frontend afficheur passif des dates SQLite
2. **Élimination faux positifs structurels** (Cluster A misclassif TB/TA, Cluster B+ TB pas propre, greedy chain effect)
3. **Algo aligné convention chartiste LSL** : sommet "1" + 2a (candle suivant) + 2b + BO validé follow-through

Post-Module 42 :
- Re-run backfill propriétaire avec algo complet
- Tag `v2.4.0-chartiste-complete`
- Roadmap Option C **Étape 8** = brief module 43 déduplication clusters temporels
- Roadmap Option C **Étape 9** = re-run backfill final avec déduplication
- Roadmap Option C **Étape 10** = tag `v2.5.0` + GO module 38 exits LSL Phase 12sexies + paper trading IBKR

---

*Brief module 42 émis par Claude Strategist le 2026-05-17 post-DEC-046
FULL ACCEPTANCE (modules 41 + 41-bis + 41-ter validés). Scope :
8 items M ~6-10h Trader couvrant détection sommet "1 Fin hausse"
backend + `compute_annotation_dates` enrichie + validation BO date
chartiste + `_detect_pattern_type` fix Cluster A + greedy cluster
refactor + revert workarounds JS R11-R17 + ground truth fixture
enrichie. 10 conditions DEC-047 acceptance dont élimination faux
positifs Cluster A jan 2012 + B+ déc 2012 (audit R18). Pre-requis
aucun (modules 41 + 41-bis + 41-ter livrés et validés). Workflow
Round 2 → 3 standard avec discipline #4-bis ÉTENDUE grep authoritative
orchestrateurs + helpers + détection + pivot (lesson learned
module 41-ter).*
