# Scoring engine chartiste audit — DEC-047 module 42

**Date** : 2026-05-17
**Brief** : `docs/briefs/brief_module_42_backend_chartiste_complete_v1_0.md`
**Trigger** : DEC-046 FULL ACCEPTANCE (modules 41 + 41-bis + 41-ter)
+ recadrage Jean-Yves R17 anti-workaround JS + findings audit visuel
R18 (Cluster A jan 2012 + B+ déc 2012 faux positifs) + finding bonus
DEC-046 greedy cluster chain effect.

## §1. Méthodologie

Grep authoritative GF-8 #4-bis **ÉTENDU** (lesson learned modules
41-bis → 41-ter) couvrant 4 niveaux :

1. **Orchestrateurs** : `compute_signal_score`,
   `evaluate_filter_*_v2_scored`
2. **Helpers Filter B/C/D** : tous `_score_*`
3. **Détection patterns** : `_detect_pattern_type`,
   `compute_annotation_dates`
4. **Pivot detection** : `detect_pivot_horizontal`, `_greedy_cluster`,
   `_build_candidates`

## §2. Résultats audit (par item du brief)

### §2.1. Item 2 — Détection sommet "1 Fin hausse"

**État actuel** : aucune fonction backend ne calcule le peak post-pivot.
Workaround R11 JS dans `signal_detail.html` calcule
`max(high)` côté frontend.

**Cible module 42** : NEW fonction backend
`detect_post_pivot_peak()` dans nouveau module
`src/trader_bot/strategy/pattern_dates.py` (RFC-6 fusion Items 2/3/4).

**Algorithme retenu (RFC-1 acquit)** :
- Slice `weekly[first_touch:ref_date]`
- Track `running_max_high` monotone
- Détecter retracement quand `(running_max - high_i) / running_max ≥ 0.05`
  ET ≥ 4 candles consécutives lower highs
- Retourner date du `running_max`
- Return `None` si pas de retracement confirmé (pattern en cours)

### §2.2. Item 3 — `compute_annotation_dates` enrichie

**État actuel** : `scoring.py:1068-1112` :
- `annotation_2a_date = pivot.touches[0]` (première touche)
- `annotation_2b_date = pivot.touches[-1]` (dernière touche)
- `annotation_1_start_date = first_touch - b1_trend_duration_weeks`

**Cible module 42 (RFC-6 fusion)** : déplacée vers `pattern_dates.py` +
enrichie :
- `annotation_2a_date = peak_date + 1 weekly bar` (candle suivant
  sommet, vs first_touch approximation)
- `annotation_2b_date = breakout_date - 1 week` (vs last_touch)
- `peak_date` exposé comme champ AnnotationDates additif

### §2.3. Item 4 — `validate_breakout_chartiste`

**État actuel** : aucune fonction backend, workarounds R12 + R15 JS.

**Cible module 42** : NEW fonction `validate_breakout_chartiste()`
dans `pattern_dates.py`. **Architecture RFC-2 acquit Option B+C
hybride** :
- Additif SQLite strict : `bo_chartiste_date TEXT`
- Pas de gate downgrade (évite régression scoring v2.3)
- Flag `bo_chartiste_validated` exposé dans breakdown JSON
- Dashboard badge informationnel (Round 4 conditional Item 7)

### §2.4. Item 5 — `_detect_pattern_type` Cluster A fix

**État actuel** : `filters_v2_lsl.py:522-557` :
- `consolidation_lookback_weeks=30` (YAML)
- `ta_min_drawdown=0.15`, `tb_max_drawdown=0.10`
- Cluster A jan 2012 chartiste : tasse avril-déc 2011 (~36 sem)
  + anse jan 2012 — non capté par lookback 30
- Classifié `TB` au lieu de `TA` → permet score 98 (faux positif)

**Cible module 42 (RFC-3 acquit tuning simple)** :
- `consolidation_lookback_weeks: 30 → 40` (capture tasse TA longue)
- `ta_min_drawdown: 0.15 → 0.18` (tasse propre LSL ≥ 18 % retracement)
- U-shape discriminant Round 4 conditional si Cluster A persiste

### §2.5. Item 6 — `_greedy_cluster` chain effect

**État actuel** : `pivot.py:282-304` :
```python
sorted_swings = sorted(swings, key=..., reverse=not ascending)
clusters = [[sorted_swings[0]]]
for s in sorted_swings[1:]:
    ref = max(cluster_values)  # ← chain effect : ref = dernier max
    gap = abs(s.value - ref) / abs(ref)
    if gap > max_spread_pct:
        clusters.append([s])
    else:
        clusters[-1].append(s)
```

`ref = max(cluster_values)` = chaînage transitif. Exemple swings
[2.90, 3.04, 3.14, 3.20, 3.25, 3.40, 3.75, 3.84] :
- ref=2.90, +3.04 (gap 4.8%) → cluster_1=[2.90, 3.04]
- ref=3.04, +3.14 (gap 3.3%) → cluster_1=[2.90, 3.04, 3.14]
- ref=3.14, +3.20 (gap 1.9%) → ...
- chaîne complète → 1 seul cluster spread totale 30% > 20%
  → rejet `_build_candidates`

**Cible module 42 (RFC-4 acquit Option A)** :
```python
clusters = [[sorted_swings[0]]]
for s in sorted_swings[1:]:
    # Option A : ref = first/base (premier swing de la grappe)
    # — non-transitif, casse chain effect par construction.
    base = clusters[-1][0].value
    gap = abs(s.value - base) / abs(base)
    if gap > max_spread_pct:
        clusters.append([s])
    else:
        clusters[-1].append(s)
```

Cas COR.LS 2015-02 [2.90..3.84] post-fix Option A :
- cluster_1=[2.90, 3.04, 3.14, 3.20, 3.25, 3.40] (spread base 2.90 :
  3.40/2.90 = 17.2 % < 20 %)
- cluster_2=[3.75, 3.84] (spread base 3.75 : 3.84/3.75 = 2.4 %)
- 3.40 → 3.75 gap (3.75-2.90)/2.90 = 29.3 % > 20 % → nouveau cluster

### §2.6. Item 7 — Revert workarounds JS R11-R17

**État actuel** : `signal_detail.html` contient 5+ helpers JS
calculant dates côté frontend :
- R11 : `_computeAnnoDates` (peak, candle suivant)
- R11 : `_drawTrendLine` peak detection
- R12 : `_drawBreakoutLine` max(high) recalcul
- R15 : 2a + type pattern split markers
- R17 : `_findOriginCandle` originPrice

**Cible module 42 (RFC-5 critique acquit)** : **DEFERRED Round 4
conditional** post-backfill #4 propriétaire (évite dashboard markers
vides si signaux legacy pas re-backfillés). Round 3 livraison Items
1-6 + 8 uniquement.

## §3. Récap impact files

| File | Module 42 changes |
|---|---|
| **NEW** `src/trader_bot/strategy/pattern_dates.py` | Items 2/3/4 fusion : `detect_post_pivot_peak`, `compute_annotation_dates` (déplacé+enrichi), `validate_breakout_chartiste` |
| `src/trader_bot/strategy/filters_v2_lsl.py` | Item 5 : `_detect_pattern_type` tuning |
| `configs/strategy_shl_us_v2.0.yaml` | Item 5 : `consolidation_lookback_weeks` 30→40, `ta_min_drawdown` 0.15→0.18 |
| `src/trader_bot/strategy/pivot.py` | Item 6 : `_greedy_cluster` Option A anchored at first |
| `src/trader_bot/strategy/scoring.py` | `compute_annotation_dates` import depuis pattern_dates.py + appel ajusté (passe `weekly` + arg) |
| `src/trader_bot/state/persistence.py` | Item 8 RFC-8 : 3 colonnes additif `bo_chartiste_date`, `peak_date`, `pattern_high` via `_add_columns_if_missing` |
| `signal_detail.html` | **DEFERRED Round 4** (RFC-5) |
| Tests | NEW `test_pattern_dates.py` (Items 2/3/4), `test_pattern_type_cluster_a.py` (Item 5), `test_greedy_cluster_non_transitive.py` (Item 6), ground truth fixture enrichi (RFC-10) |

## §4. Préservation modules 41 + 41-bis + 41-ter (RFC-9)

Aucun changement à :
- `_score_b4_pivot` slice `<= ref_date` (module 41-bis fix préservé)
- `compute_signal_score` upstream pivot detection (module 41-ter fix
  préservé) — Items 3/4 utilisent l'output `effective_pivot`,
  ne modifient pas la fonction
- YAML `lookback_weeks: 32` + `min_pattern_weeks: 16` (module 41
  préservé)
- `gate_filter_c_required` CriterionScore (module 41 préservé)
- `evaluate_filter_*_v2` boolean charter v1.1 path (preservation
  RFC-1 module 39 cohérent)

## §5. Backward compat (RFC-9)

- `charter_version="v1.1"` boolean path : inchangé.
- Callers existants passant `pivot=existing_pivot` : comportement
  inchangé.
- Callers `compute_annotation_dates` : signature change +
  `weekly: pd.DataFrame` kwarg — caller update dans
  `compute_signal_score` uniquement.
- Tests Phase 2-3 : 0 régression cible (vs 1507 baseline post-
  module 41-ter).

## §6. Path forward — Item 7 Round 4 + backfill #4 propriétaire

Trader livre Items 1-6 + 8 Round 3 (effort M ~5-7h cible). Propriétaire
re-run backfill #4 :
```cmd
python scripts/backup_signals_db.py --source data/state.db
python scripts/backfill_signals_historical.py ^
    --tickers <univers européen> ^
    --start 2010-01-01 --end 2025-12-31 ^
    --db data/state.db --min-score 0
```

Validation attendue post-backfill #4 module 42 :
- ✅ Cluster A jan 2012 ÉLIMINÉ ou downgrade (TA détecté, score < 75)
- ✅ Cluster B+ déc 2012 ÉLIMINÉ ou downgrade
- ✅ Cluster B nov 2013 + C 2014-2015 PRÉSERVÉS (DEC-046)
- ✅ 11/11 ex DEC-042 préservés
- ✅ Dates SQLite chartistement-correctes (`peak_date`,
  `annotation_2a_date` = candle suivant peak, `bo_chartiste_date`)

Si validation OK → **Round 4 Item 7** : JS revert R11-R17 dans
`signal_detail.html` (utilise SQLite directement, devient afficheur
passif).

## §7. Conclusion DEC-047 acceptance

| # | Critère | Statut Trader Round 3 |
|---|---|---|
| 1 | Audit Item 1 livré | ✅ (ce document + table inline commit RFC-7) |
| 2 | `detect_post_pivot_peak` opérationnel + tests | À livrer Round 3 |
| 3 | `compute_annotation_dates` enrichie (peak_date + 2a corrigé) | À livrer Round 3 |
| 4 | `validate_breakout_chartiste` + champ SQLite `bo_chartiste_date` | À livrer Round 3 (Option B+C hybride RFC-2) |
| 5 | `_detect_pattern_type` fix Cluster A TB → TA | À livrer Round 3 (tuning simple RFC-3) |
| 6 | `_greedy_cluster` refactor non-transitif (cas COR.LS 2015-02) | À livrer Round 3 (Option A anchored RFC-4) |
| 7 | Workarounds JS R11-R17 revertés dans `signal_detail.html` | ⏭️ DEFERRED Round 4 (RFC-5 critique) |
| 8 | Tests régression Items 2-7 + ground truth fixture enrichie | À livrer Round 3 (sans test JS R7 Round 4) |
| 9 | 0 régression Phase 2-3 + 11/11 ex DEC-042 préservés | À valider Round 3 + backfill #4 propriétaire |
| 10 | Cluster A jan 2012 + B+ déc 2012 ÉLIMINÉS | À valider backfill #4 propriétaire |

---

*Audit scoring engine chartiste émis par Claude Trader Agent #2 le
2026-05-17 dans le cadre DEC-047 module 42 algo chartiste backend
complet. Grep authoritative GF-8 #4-bis ÉTENDU (lesson learned
modules 41-bis → 41-ter) confirme 4 zones d'impact :
`_detect_pattern_type` (Item 5 Cluster A fix), `compute_annotation_dates`
(Item 3 enrichi peak_date), `_greedy_cluster` (Item 6 chain effect)
+ 2 NEW backend (`detect_post_pivot_peak` Item 2, `validate_breakout_chartiste`
Item 4). Items 2/3/4 fusion `pattern_dates.py` NEW (RFC-6). Item 7
JS revert DEFERRED Round 4 conditional post-backfill #4 propriétaire
(RFC-5 critique). Modules 41 + 41-bis + 41-ter préservés strict
(RFC-9).*
