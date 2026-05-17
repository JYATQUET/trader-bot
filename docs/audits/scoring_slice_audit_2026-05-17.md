# Scoring engine slicing audit — DEC-046bis module 41-bis

**Date** : 2026-05-17
**Brief** : `docs/briefs/brief_module_41bis_score_b4_pivot_slice_v1_0.md`
**Trigger** : backfill propriétaire DEC-046 CONDITIONAL post-module 41
v2.1 produit 8956 signaux avec `pivot_eur=None` à 100%, dont signal
cluster Corticeira B nov 2013 (id=2472, OBLIGATOIRE DEC-046 #4).

## §1. Méthodologie

Grep authoritative GF-8 #4-bis sur `src/trader_bot/strategy/scoring.py`
+ `src/trader_bot/strategy/filters_v2_lsl.py` :
- Repérage des `def _score_*` / `def evaluate_filter_*_v2_scored`
- Vérification présence kwarg `ref_date` / `breakout_date`
- Vérification slicing `weekly.loc[weekly.index <= ref_date]` ou
  `daily.loc[daily.index <= breakout_date]` AVANT toute computation
  ou appel à des helpers externes (`pivot_detector`,
  `_detect_pattern_type`, etc.)

## §2. Résultats audit (12 helpers vérifiés)

| Fonction | Fichier:Line | Reçoit date kwarg ? | Slice avant compute ? | Statut |
|---|---|---|---|---|
| `_score_b1_trend` | `scoring.py:267` | ✅ `ref_date` | ✅ l.274 `weekly.loc[weekly.index <= ref_date]` | **OK** |
| `_score_b2_personnalite` | `scoring.py:307` | ✅ `ref_date` | ✅ l.314 idem | **OK** |
| `_score_b3_pattern_type` | `scoring.py:338` | (consomme `pattern` dataclass) | n/a | **OK** |
| `_detect_pattern_type` | `filters_v2_lsl.py:522` | ✅ `ref_date` | ✅ l.526 idem | **OK** |
| **`_score_b4_pivot`** | **`scoring.py:362`** | ❌ **AUCUN** | ❌ **NON** (pre-fix) | **🚨 BUG** |
| `_score_b5_bb_stables` | `scoring.py:402` | ✅ `ref_date` | ✅ l.411 idem | **OK** |
| `_score_b6_micro_base` | `scoring.py:447` | ✅ `ref_date` | ✅ l.469 `daily.loc[daily.index <= ref_date]` | **OK** |
| `evaluate_filter_c_v2_scored` | `scoring.py:515` | ✅ `breakout_date` | ✅ l.535 `daily.loc[daily.index <= breakout_date]` | **OK** |
| `evaluate_filter_d_v2_scored` | `scoring.py:694` | ✅ `breakout_date` | ✅ l.709 idem | **OK** |
| `_evaluate_bonus_malus` | `scoring.py:762` | ✅ `ref_date` | ✅ l.762/819 idem | **OK** |
| `compute_annotation_dates` | `scoring.py:1023` | (consomme Pivot détecté) | n/a | **OK** |
| `_compute_bb_width_cv` | `scoring.py:~1074` | ✅ `ref_date` | ✅ l.~1074 idem | **OK** |

**Conclusion audit** : `_score_b4_pivot` est **l'unique offender**
parmi les 12 helpers du scoring engine. Tous les autres helpers
appliquent le pattern défensif `df.loc[df.index <= date]` avant
toute computation ou appel externe.

## §3. Root cause — bug évolution timeline

| Phase | charter | lookback_weeks | Bug visibilité |
|---|---|---|---|
| DEC-044 (module 39 v2.0) | v2.0 scoring | 78 | **Présent mais masqué** : le scan ~18 mois capture par chance des touches anciennes sur le tail du backfill (e.g. COR.LS legacy pivot 2.178 EUR détecté sur fenêtre 2024-2025 grâce à une touche basse fortuite) |
| DEC-046 (module 41 v2.1) | v2.0 scoring | 32 | **Devenu observable** : le scan ~7 mois sur le tail est trop court pour capturer historiquement le pivot pré-BO → `pivot_eur=None` pour 100 % des signaux backfill |

**Le bug n'a pas été créé par module 41 — module 41 l'a révélé**.
Le fix relève de module 41-bis (scope DEC-046bis).

## §4. Fix appliqué (module 41-bis)

### §4.1. Signature `_score_b4_pivot`

```python
# Avant (pre-fix, scoring.py:362) — bug
def _score_b4_pivot(
    weekly: pd.DataFrame, pivot_detector: Any, max_score: int,
) -> tuple[int, dict[str, Any], str]:
    if pivot_detector is None:
        return 0, ...
    try:
        pivot = pivot_detector(weekly)  # ← weekly NON slicé
    ...

# Après (DEC-046bis post-fix)
def _score_b4_pivot(
    weekly: pd.DataFrame,
    pivot_detector: Any,
    max_score: int,
    *,
    ref_date: pd.Timestamp,   # ← RFC-1 ref_date / RFC-4 kwarg-only required
) -> tuple[int, dict[str, Any], str]:
    if pivot_detector is None:
        return 0, ...
    weekly_sliced = weekly.loc[weekly.index <= ref_date]  # ← RFC-1 slice
    try:
        pivot = pivot_detector(weekly_sliced)
    ...
```

### §4.2. Caller update (`evaluate_filter_b_v2_scored:228`)

```python
# Avant
b4_score, b4_value, b4_reason = _score_b4_pivot(
    weekly, pivot_detector, weights.b4_pivot,
)

# Après
b4_score, b4_value, b4_reason = _score_b4_pivot(
    weekly, pivot_detector, weights.b4_pivot,
    ref_date=ref_date,
)
```

### §4.3. Diff résumé

- `scoring.py` : 12 lignes diff (signature + 1 ligne slice + 1 ligne
  caller update + comments DEC-046bis).
- Aucun autre fichier source modifié.

## §5. Tests régression (10 NEW tests)

`tests/strategy/test_score_b4_pivot_slice.py` :

| Test | Couverture |
|---|---|
| `test_b4_slices_weekly_before_calling_detector` | RFC-3 #1 : mock pivot_detector asserts input weekly.index.max() ≤ ref_date |
| `test_b4_unsliced_scenario_real_detector_returns_none` | RFC-3 #2 : sentinel — pre-fix detector on full weekly returns None ; post-fix slice returns pivot |
| `test_b4_cluster_b_nov2013_synthetic_with_2025_tail` | RFC-3 #3 : DEC-046 #4 OBLIGATOIRE regression — synthetic weekly 700 weeks with touches pivot 2.10 at indices 70/85/95 + flat tail 1.50 ⇒ slice à ref_date=2013-11-15 ⇒ pivot 2.10 détecté, score 10/10 |
| `test_compute_signal_score_propagates_ref_date_to_b4` | RFC-3 #4 : end-to-end via compute_signal_score(weekly, daily, ref_date=...) ⇒ b4_crit.value["pivot_value"] non-None |
| `test_helper_accepts_ref_date` (parametrized × 5) | RFC-2 bonus défensif : architectural invariant `inspect.signature` — chaque future Filter B helper doit accepter ref_date |
| `test_b4_ref_date_is_kwarg_only_required` | RFC-4 : signature inspection confirme `ref_date` kwarg-only + no default (no silent bug re-introduction) |

**Total 10 NEW tests passants**, 0 régression sur les 1491 tests
préexistants (suite complète **1501 passing**).

## §6. Scope module 41-bis — preservation module 41 v2.1 (RFC-5)

Aucun changement à :
- `src/trader_bot/strategy/pivot.py` (`min_pattern_weeks` kwarg DEC-046 préservé)
- `configs/strategy_shl_us_v2.0.yaml` (`lookback_weeks: 32` + `min_pattern_weeks: 16` DEC-046 préservés)
- `src/trader_bot/strategy/filters_v2_lsl.py` (charter v1.1 boolean path inchangé)
- Filter C gate `gate_filter_c_required` CriterionScore DEC-046 préservé
- 15 tests `test_recalibration_v2_1.py` DEC-046 préservés (45 passing pre-fix → 45 passing post-fix)

## §7. Backward compat (RFC-7)

- `charter_version="v1.1"` boolean path : inchangé (zero régression via
  `evaluate_filter_*_v2` boolean signature preservée).
- Unique caller modifié : `evaluate_filter_b_v2_scored` (scoring path).
- Tests Phase 2-3 : 0 régression (1501 passing total).

## §8. Path forward — backfill propriétaire authority (Item 5)

Trader livre Items 1-4 (audit + fix + tests + markdown). Item 5
backfill complet = propriétaire authority pure :

```cmd
python scripts/backup_signals_db.py --source data/state.db
python scripts/backfill_signals_historical.py ^
    --tickers <univers européen> ^
    --start 2010-01-01 --end 2025-12-31 ^
    --db data/state.db --min-score 0
```

Attendu post-fix :
- Cluster Corticeira B nov 2013 : `pivot_eur≈2.10`, `score≥75`,
  `level=bonne_opportunite` (DEC-046 OBLIGATOIRE #4 ✅)
- 11 ex DEC-042 : ≥ 8/11 préservés (DEC-046 #5)
- COR.LS 165 BO 2015-02-27 : pivot None ou pivot ≈ 3.10 EUR (DEC-046
  RFC-8 — legacy 2.18 EUR ÉLIMINÉ)
- Distribution scores cohérente : moins de "bonne_opportunite" pré-fix
  (faux positifs Filter C=0 + pivot None mal scorés), plus de
  signaux propres post-fix

Trader peut produire `docs/audits/calibration_v2_1bis_comparison.md`
post-backfill si Jean-Yves partage counts SQLite via inbox-trader.md.

## §9. Conclusion DEC-046bis acceptance

| # | Critère | Statut |
|---|---|---|
| 1 | Audit Item 1 livré (table markdown propagation) | ✅ (ce document) |
| 2 | `_score_b4_pivot` slice à `<= ref_date` | ✅ (RFC-1 ref_date) |
| 3 | Fix similaires Items 3 (si findings) | ✅ skipped (audit prouve bug isolé, RFC-2 ponctuel) |
| 4 | Tests régression Item 4 (≥ 2 nouveaux + TR5 adapté) | ✅ 10 NEW tests (vs 2 brief, RFC-3 + bonus invariant) |
| 5 | 0 régression Phase 2-3 | ✅ 1501 passing (vs 1491 baseline) |
| 6 | Ruff + mypy clean | (à confirmer ruff final) |

**Verdict** : DEC-046bis ACCEPTANCE READY ✅ post-livraison Items 1-4.

Item 5 backfill = propriétaire authority post-acceptance.

---

*Audit scoring slice émis par Claude Trader Agent #2 le 2026-05-17
dans le cadre DEC-046bis module 41-bis fix bug structurel
`_score_b4_pivot` slice manquant révélé par backfill propriétaire
DEC-046 CONDITIONAL. Grep authoritative GF-8 #4-bis effectué sur
12 helpers Filter B/C/D scoring engine — `_score_b4_pivot` confirmé
unique offender. Fix ponctuel RFC-2 appliqué (12 lignes diff scoring.py)
+ 10 tests régression RFC-3 incl. architectural invariant
inspect.signature RFC-2 bonus. Module 41 v2.1 préservé intégralement
(RFC-5). Stand-by backfill propriétaire (Item 5 authority pure).*
