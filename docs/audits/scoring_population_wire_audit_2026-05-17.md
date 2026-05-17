# Scoring engine population wire audit — DEC-047bis module 42-bis

**Date** : 2026-05-17
**Brief** : `docs/briefs/brief_module_42bis_population_wire_ushape_v1_0.md`
**Trigger** : DEC-047 CONDITIONAL ACCEPTANCE post-backfill #4 module 42
révèle 2 issues : (1) peuplement 3 colonnes SQLite à 0 % post-backfill
(`peak_date` / `bo_chartiste_date` / `pattern_high`), (2) Cluster A
COR.LS jan 2012 non éliminé (still `pattern_type=TB` score 90-98) —
tuning simple Item 5 (RFC-3) module 42 insuffisant.

## §1. Méthodologie

Grep authoritative GF-8 #4-bis ÉTENDU à la **chain wire**
`compute_signal_score` → SQLite (5 couches) :

1. **Detection** : `pattern_dates.AnnotationDates`,
   `compute_annotation_dates`, `validate_breakout_chartiste`
2. **Orchestrateur** : `scoring.compute_signal_score`,
   `scoring.SignalScore`
3. **Backfill caller** : `scripts/backfill_signals_historical.py:209-214`
4. **Persistence dataclass** : `state.persistence.SignalRecord`
5. **Persistence SQL** : `insert_signal`, `_row_to_signal`

## §2. Résultats audit (wire chain par couche)

| Layer | File:Symbol | Wire state | Gap module 42-bis |
|---|---|---|---|
| Detection | `pattern_dates.AnnotationDates:36-56` | `peak_date` field OK (module 42 RFC-1) | **🚨 NO `bo_chartiste_date`, `pattern_high`** — séparés via `BreakoutValidation` |
| Detection | `pattern_dates.BreakoutValidation:228-242` | produit `validated_bo_date + pattern_high + validated + breakdown` | **🚨 JAMAIS APPELÉE** depuis orchestrateur scoring |
| Detection | `pattern_dates.compute_annotation_dates:144-220` | calcule `peak_date` via `detect_post_pivot_peak` interne | **🚨 ne reçoit pas `daily` arg** → impossible appeler `validate_breakout_chartiste` |
| Orchestrateur | `scoring.compute_signal_score:1041-1045` | appelle `compute_annotation_dates(pivot, weekly, breakout_date, b1=...)` | **🚨 ne passe pas `daily`**, ne récupère pas `BreakoutValidation` |
| Orchestrateur | `scoring.SignalScore:88` | `annotation_dates` field (avec `peak_date`) | OK pour Option A (extension via `AnnotationDates`) |
| Backfill | `backfill_signals_historical.py:209-214` | propage 6 fields `annotation_*` + `pivot_*` à SignalRecord | **🚨 NO `peak_date`, `bo_chartiste_date`, `pattern_high`** |
| Persistence | `SignalRecord:255-265` | 9 fields (6 modules 40 + 3 module 42 RFC-8) | ✅ OK |
| Persistence | `insert_signal` SQL | INSERT 33 colonnes (30 modules 39 + 3 module 42 RFC-8) | ✅ OK |
| Persistence | `_row_to_signal` SELECT mapper | 9 annotation fields mappés | ✅ OK |

**Conclusion audit** : chain UPSTREAM cassée à **4 endroits**
(detection + orchestrateur + backfill). Persistence layer **OK
depuis module 42 RFC-8** — uniquement wire upstream à corriger.

## §3. Root cause — gap discovery timeline

| Phase | État | Issue |
|---|---|---|
| DEC-046 module 41 + bis + ter | Stable | Pas de colonnes peak_date/bo_chartiste_date/pattern_high |
| DEC-047 module 42 Item 8a RFC-8 | Schema additif strict | 3 colonnes SQLite ajoutées + `_add_columns_if_missing` |
| DEC-047 module 42 Items 2-3-4 | `pattern_dates.py` NEW | `detect_post_pivot_peak` exposé via `AnnotationDates.peak_date`. **`validate_breakout_chartiste` standalone**, jamais orchestré |
| DEC-047 module 42 RFC-6 fusion | Items 2/3/4 séparation | Schéma 2 dataclasses (`AnnotationDates` + `BreakoutValidation`) — wire `BreakoutValidation` non implémenté Round 3 |
| Backfill #4 propriétaire post-DEC-047 | 8956 signals | peak_date/bo_chartiste_date/pattern_high à 0 % — wire upstream silencieusement non câblé |

**Le bug est wire d'orchestration manquant** : module 42 a livré le
SCHEMA additif (Item 8a) + algorithme isolés (Items 2/3/4) mais
**l'orchestration `compute_signal_score` → `compute_annotation_dates`
→ `validate_breakout_chartiste`** n'a pas été câblée. Item 1 audit
module 42 a focalisé `_detect_pattern_type` + `_greedy_cluster`
(algorithmes existants) mais n'a pas inspecté le **wire des nouveaux
helpers vers backfill**.

**Lesson learned cumulative** :
- Module 41-bis : audit `_score_*` helpers, gap orchestrateur
  `compute_signal_score`
- Module 41-ter : extension audit à `compute_signal_score`
- Module 42 : audit algorithmes nouveaux, gap **wire upstream** des
  nouveaux helpers vers backfill SQLite
- Module 42-bis : extension audit chain **complète** detection →
  orchestrateur → backfill → persistence (5 couches)

## §4. Fix appliqué (module 42-bis Option A RFC-1)

### §4.1. `pattern_dates.AnnotationDates` expanded (+2 fields)

```python
@dataclass(frozen=True, slots=True)
class AnnotationDates:
    # ... existing 7 fields (module 40 + peak_date module 42)
    # DEC-047bis module 42-bis / RFC-1 Option A — wire population
    # peuplement 3 colonnes SQLite (peak_date déjà + 2 NEW).
    bo_chartiste_date: str | None = None
    pattern_high: float | None = None
```

### §4.2. `pattern_dates.compute_annotation_dates` orchestre `validate_breakout_chartiste`

```python
def compute_annotation_dates(
    pivot, weekly, daily, breakout_date, *,    # ← daily NEW kwarg
    b1_trend_duration_weeks, ...
) -> AnnotationDates:
    # ... existing peak detection + anno_2a/2b
    # DEC-047bis module 42-bis / RFC-1 — orchestre validate_breakout_chartiste
    validation = validate_breakout_chartiste(
        daily, weekly, pivot,
        breakout_date=breakout_date,
        peak_date=peak_ts,
    )
    return AnnotationDates(
        ..., peak_date=peak_iso,
        bo_chartiste_date=validation.validated_bo_date,
        pattern_high=validation.pattern_high,
    )
```

### §4.3. `scoring.compute_signal_score` pass `daily`

```python
annotation_dates = compute_annotation_dates(
    effective_pivot, weekly, daily, breakout_date,    # ← daily NEW
    b1_trend_duration_weeks=v2.filter_b_pattern.b1_trend.trend_duration_min_weeks,
)
```

### §4.4. `backfill_signals_historical.py` wire 3 fields

```python
rec = SignalRecord(
    ...,
    annotation_1_start_date=anno.annotation_1_start_date,
    ...,
    pivot_last_touch_date=anno.pivot_last_touch_date,
    # DEC-047bis module 42-bis — wire 3 fields population.
    peak_date=anno.peak_date,
    bo_chartiste_date=anno.bo_chartiste_date,
    pattern_high=anno.pattern_high,
)
```

## §5. U-shape discriminant (Item 3 RFC-2 + RFC-3)

### §5.1. YAML configurable 3 NEW fields (`b3_pattern_type`)

```yaml
b3_pattern_type:
  ta_min_drawdown: 0.18                  # module 42 préservé
  tb_max_drawdown: 0.10                  # préservé
  consolidation_lookback_weeks: 40       # module 42 préservé
  # DEC-047bis module 42-bis / RFC-2 — U-shape discriminant Cluster A.
  ushape_rim_equality_pct: 0.05          # NEW (left_rim ≈ right_rim ± 5%)
  ushape_cup_bottom_min_position: 0.30   # NEW (cup_bottom middle 30-70%)
  ushape_cup_bottom_max_position: 0.70   # NEW
```

### §5.2. NEW `_is_ta_ushape()` helper (`filters_v2_lsl.py`)

```python
def _is_ta_ushape(
    weekly, ref_date, cfg,
    *, rim_equality_pct, cup_bottom_min_position, cup_bottom_max_position,
) -> bool:
    # 1. Slice window [ref_date - lookback, ref_date]
    # 2. left_rim = max(high) sur premier tiers
    # 3. right_rim = max(high) sur dernier tiers
    # 4. cup_bottom = min(low) entre left_rim_ts et right_rim_ts
    # 5. Verify drawdown >= ta_min_drawdown
    # 6. Verify |left_rim - right_rim| / left_rim <= rim_equality_pct
    # 7. Verify cup_bottom position ratio dans [min, max]
    # Returns True si tous critères satisfaits.
```

### §5.3. `_detect_pattern_type` integration (RFC-3 priority + fallback)

```python
def _detect_pattern_type(weekly, ref_date, cfg):
    sub = weekly.loc[weekly.index <= ref_date]
    # ... compute pre_high, cons_low, drawdown (logic existant)

    # DEC-047bis RFC-3 — U-shape discriminant first (TA priority).
    if _is_ta_ushape(weekly, ref_date, cfg, ...):
        return _PatternTypeDetection(pattern_type="TA", ...)

    # Existing threshold-based fallback.
    if drawdown <= cfg.tb_max_drawdown:
        pattern = "TB"
    elif drawdown >= cfg.ta_min_drawdown:
        pattern = "TA"
    else:
        pattern = "TA"  # lenient
    return _PatternTypeDetection(pattern_type=pattern, ...)
```

**Bénéfice protection DEC-046 #4** : Cluster B nov 2013 (drawdown
~10 % → TB threshold) + U-shape false → preserved TB. Cluster A
jan 2012 (drawdown ~22 % + U-shape true tasse profonde avril-déc
2011) → reclassif TA.

## §6. Préservation modules 41 + 41-bis + 41-ter + 42 STRICTE (RFC-6)

Aucun changement à :
- `_score_b4_pivot` slice `<= ref_date` (module 41-bis)
- `compute_signal_score` upstream pivot detection (module 41-ter)
- YAML `lookback_weeks: 32` + `min_pattern_weeks: 16` (module 41)
- `gate_filter_c_required` Filter C gate (module 41)
- `_greedy_cluster` Option A anchored at first (module 42)
- `detect_post_pivot_peak` (module 42)
- `validate_breakout_chartiste` (module 42 — uniquement orchestration
  ajoutée depuis `compute_annotation_dates`)
- SQLite SCHEMA (déjà additif module 42 RFC-8)
- `evaluate_filter_*_v2` boolean charter v1.1 path

## §7. Tests régression (Item 4 RFC-4)

`tests/strategy/test_population_wire.py` (5 NEW) :
- `test_anno_dates_exposes_bo_chartiste_date_and_pattern_high`
- `test_compute_signal_score_passes_daily_to_anno_dates`
- `test_backfill_propagates_peak_date_to_signal_record`
- `test_backfill_propagates_bo_chartiste_date_to_signal_record`
- `test_backfill_propagates_pattern_high_to_signal_record`

`tests/strategy/test_ushape_discriminant.py` (8 NEW) :
- `test_ushape_detected_when_u_shape_pattern`
- `test_ushape_not_detected_when_flat_consolidation`
- `test_ushape_rim_equality_threshold_respected`
- `test_ushape_cup_bottom_position_validation`
- `test_ushape_drawdown_threshold_enforced`
- `test_detect_pattern_type_returns_TA_when_ushape_detected`
- `test_detect_pattern_type_returns_TB_when_no_ushape_low_drawdown`
- `test_cluster_a_cor_ls_jan2012_classified_TA` (cache-conditional
  skip — empirical regression)

Total **13 NEW tests**.

## §8. Path forward — backfill #5 propriétaire (Item 5 RFC-7)

Trader livre Items 1-4. Propriétaire re-run backfill #5 :
```cmd
python scripts/backup_signals_db.py --source data/state.db
python scripts/backfill_signals_historical.py ^
    --tickers <univers européen> ^
    --start 2010-01-01 --end 2025-12-31 ^
    --db data/state.db --min-score 0
```

Validation attendue post-backfill #5 module 42-bis :
- ✅ `peak_date` / `bo_chartiste_date` / `pattern_high` peuplés
  > 80 % des signaux (signaux avec pivot détecté)
- ✅ Cluster A jan 2012 reclassifié `pattern_type=TA` (vs TB current)
- ✅ Cluster B nov 2013 PRÉSERVÉ score ≥ 75 (DEC-046 #4)
- ✅ Cluster C 2014-2015 PRÉSERVÉ score ≥ 75 (audit R18)
- ✅ 11/11 ex DEC-042 préservés

Si OK → **DEC-047 FULL ACCEPTANCE** → Round 4 Item 7 JS revert
R11-R17 workarounds (`signal_detail.html` utilise SQLite directement).

## §9. Conclusion DEC-047bis acceptance

| # | Critère | Statut Trader Round 3 |
|---|---|---|
| 1 | Audit Item 1 livré (markdown + inline commit) | ✅ (ce document + table inline commit RFC-5) |
| 2 | `peak_date` / `bo_chartiste_date` / `pattern_high` peuplés > 80 % post-backfill | À valider **backfill #5 propriétaire** |
| 3 | U-shape discriminant opérationnel + tests | À livrer Round 3 |
| 4 | Cluster A jan 2012 reclassifié `pattern_type=TA` | À livrer + valider backfill #5 |
| 5 | 0 régression Phase 2-3 + 11/11 ex DEC-042 préservés | À livrer + valider backfill #5 |
| 6 | Cluster B nov 2013 PRÉSERVÉ score ≥ 75 | À valider backfill #5 |
| 7 | Cluster C 2014-2015 PRÉSERVÉ score ≥ 75 | À valider backfill #5 |

---

*Audit scoring engine population wire émis par Claude Trader Agent
#2 le 2026-05-17 dans le cadre DEC-047bis module 42-bis fix wire
chain compute_signal_score → SQLite (4 wire gaps identifiés
detection + orchestrateur + backfill) + U-shape discriminant Cluster
A. Lesson learned cumulative : audit Items 1 doivent couvrir chain
**complète** (5 couches detection → orchestrateur → backfill →
persistence dataclass → persistence SQL) pour empêcher gaps
silencieux. Modules 41 + 41-bis + 41-ter + 42 préservés strict
(RFC-6). Item 5 backfill #5 = propriétaire authority pure (RFC-7).*
