# Brief module 41-bis — Bug fix urgent `_score_b4_pivot` slice à `breakout_date` v1.0

**Phase** : 13ter (post-DEC-046 CONDITIONAL — bug structurel scoring engine révélé par backfill propriétaire)
**Module** : 41-bis (fix architectural Filter B / C — slice weekly à `<= breakout_date` AVANT pivot_detector)
**Auteur** : Claude Strategist
**Date** : 2026-05-17
**Statut** : Round 1 brief urgent — GO Round 2 pre-code review direct
**Effort** : S ~2-4h Trader
**Antécédent** : DEC-046 CONDITIONAL acceptance module 41 v2.1, bug révélé par backfill historical propriétaire 2026-05-17

---

## §1. Contexte — bug critique révélé empiriquement

### Symptôme

Backfill historical propriétaire post-module 41 (`scripts/backfill_signals_historical.py --tickers <univers européen> --start 2010-01-01 --end 2025-12-31`) produit des résultats incohérents :

- **8956 signaux insérés**, mais 100% avec `pivot_eur=None` quand la closure pivot_detector du backfill réussit empiriquement à détecter le pivot via appel direct.
- **Cluster Corticeira B nov 2013** (OBLIGATOIRE DEC-046 condition #4) : signal id=2472 BO=2013-11-15 → `pivot_eur=None`, `score=65`, `level=partielle` (downgrade Filter C gate)
- Empirical Trader validation préalable : pivot 2.075€ détecté (delta 1.2% vs chartiste 2.10€) ✅
- **Discordance** : test direct OK, backfill via `compute_signal_score` KO

### Root cause analyse Strategist

**`src/trader_bot/strategy/scoring.py` ligne 228-229** :

```python
b4_score, b4_value, b4_reason = _score_b4_pivot(
    weekly, pivot_detector, weights.b4_pivot,
)
```

→ `_score_b4_pivot(weekly, pivot_detector, ...)` reçoit le **weekly complet** (2010-2025 pour un backfill historical) **sans `ref_date` ni `breakout_date`**.

**`_score_b4_pivot` lignes 362-379** :

```python
def _score_b4_pivot(
    weekly: pd.DataFrame, pivot_detector: Any, max_score: int,
) -> tuple[int, dict[str, Any], str]:
    if pivot_detector is None:
        return 0, {"pivot_value": None, "touches": 0}, "no pivot detector"
    try:
        pivot = pivot_detector(weekly)  # ← bug : weekly NON slicé à breakout_date
    ...
```

→ `pivot_detector(weekly)` reçoit le weekly **complet**. `detect_pivot_horizontal` cherche dans les `lookback_weeks` les **plus récents** du dataframe = ~mai 2025 → oct 2025 pour un backfill end=2025-12-31, **pas** la fenêtre pré-BO.

### Évidence empirique (yfinance live propriétaire 2026-05-17)

```python
# Test 1 : weekly slicé à BO 2013-11-15
weekly_sliced = weekly.loc[:pd.Timestamp('2013-11-15')]
detect_pivot_horizontal(weekly_sliced, lookback_weeks=32, ...)
→ Pivot(value=2.075, touches=4, span=28w)  ✅

# Test 2 : weekly complet 2010-2025 (= chemin compute_signal_score)
detect_pivot_horizontal(weekly_full, lookback_weeks=32, ...)
→ None  ❌ (scan ~mai 2025 → oct 2025 où pas de pivot 2.075€)
```

### Antériorité du bug

**Le bug existait pré-module 41** mais était **masqué** :
- Pre-module 41 : `lookback_weeks=78` (~18 mois) — la fenêtre récente du weekly pouvait inclure des touches anciennes "par chance" (le pivot 2.178€ s'imposait à tous les signaux COR.LS legacy car détecté sur la fenêtre 2024-2025 où une touche basse existe)
- Post-module 41 : `lookback_weeks=32` (~7 mois) — la fenêtre récente est trop courte pour capturer historiquement le pivot 2013 → le bug devient visible

**Donc module 41 n'a pas créé le bug — il l'a rendu observable.** Le fix relève du module 41-bis.

---

## §2. Mission

Slicer le `weekly` à `<= breakout_date` (ou `ref_date`) **AVANT** d'appeler `pivot_detector` dans `_score_b4_pivot`, ET vérifier la même problématique dans tous les autres `_score_*` qui consomment `weekly`/`daily`.

---

## §3. Scope module 41-bis (5 items, S ~2-4h Trader)

### Item 1 — Audit complet propagation `ref_date` / `breakout_date` (S ~30 min)

Grep authoritative dans `src/trader_bot/strategy/scoring.py` pour tous les `_score_*` :
- Lesquels reçoivent `ref_date` / `breakout_date` ?
- Lesquels reçoivent `weekly` / `daily` complets sans slicing ?
- Quels appellent `pivot_detector` / fonctions externes sur le dataframe non slicé ?

Livrable : table markdown des findings (n fonctions affectées + diagnose individuelle).

### Item 2 — Fix `_score_b4_pivot` signature + slicing (S ~30 min)

**Changement signature** :
```python
def _score_b4_pivot(
    weekly: pd.DataFrame,
    pivot_detector: Any,
    max_score: int,
    *,
    breakout_date: pd.Timestamp,  # NEW required
) -> tuple[int, dict[str, Any], str]:
    if pivot_detector is None:
        return 0, {"pivot_value": None, "touches": 0}, "no pivot detector"
    # Slice weekly to data available at breakout_date (inclusive).
    weekly_sliced = weekly.loc[:breakout_date]
    try:
        pivot = pivot_detector(weekly_sliced)
    ...
```

**Caller update** (`evaluate_filter_b_v2_scored` ligne 228) :
```python
b4_score, b4_value, b4_reason = _score_b4_pivot(
    weekly, pivot_detector, weights.b4_pivot,
    breakout_date=ref_date,  # passe ref_date comme breakout_date
)
```

**Trader propose via RFC** si `ref_date` vs `breakout_date` est la sémantique correcte (probablement `ref_date` puisque c'est le Friday évalué).

### Item 3 — Fix similaires sur autres `_score_*` (S ~1h)

Si Item 1 révèle d'autres fonctions affectées (e.g. `_score_b1_trend`, `_score_b5_bb_stability`, Filter C scoring), apply same fix pattern : slicer à breakout_date avant scan/computation.

**Trader libre proposer alternative architecturale** via RFC si fix systématique préférable (e.g. slice weekly une seule fois en entrée de `compute_signal_score` puis propager le slice partout).

### Item 4 — Tests régression (S ~30 min)

- Nouveau test `tests/strategy/test_score_b4_pivot_slice.py` :
  - `test_b4_uses_breakout_date_slice` : passe weekly 2010-2025 + breakout_date 2013-11-15 + pivot_detector qui assert input `weekly` se termine à `<= 2013-11-15`
  - `test_b4_pre_fix_regression` : reproduit le bug (weekly complet) → confirme b4 retourne pivot None (sentinel — test gardien que le bug est cassé)
- Update `tests/strategy/test_recalibration_v2_1.py` TR5 régression COR.LS 165 :
  - Adapt assertion pour utiliser le nouveau slicing — devrait maintenant détecter pivot 2.075€ pour Cluster B nov 2013 et NOT pour signal 165 (BO trop éloigné post-recalibration)

### Item 5 — Re-run backfill propriétaire + audit comparatif (M ~2-3h propriétaire, optionnel Trader)

Trader **NE LANCE PAS** le backfill (Jean-Yves authority + yfinance rate limits). Trader livre Items 1-4. Jean-Yves re-run backfill post-fix avec :
```cmd
python scripts/backup_signals_db.py --source data/state.db
python scripts/backfill_signals_historical.py --tickers <univers européen> --start 2010-01-01 --end 2025-12-31 --min-score 0 --db data/state.db
```

Audit post-backfill (Trader peut documenter dans `calibration_v2_1bis_comparison.md` à partir des queries SQLite si Jean-Yves partage les counts) :
- Cluster Corticeira B nov 2013 : pivot 2.075€ et score 75 attendu (PRÉSERVÉ obligatoire)
- 11 ex DEC-042 ≥ 8/11 préservés
- COR.LS 165 BO 2015-02-27 : pivot None ou pivot ~3.10€ (chartiste-correct, faux positif éliminé)

---

## §4. Conditions DEC-046bis acceptance (6 critères)

1. ✅ Audit Item 1 livré (table markdown propagation `ref_date`/`breakout_date`)
2. ✅ `_score_b4_pivot` slice à `<= breakout_date` (Item 2)
3. ✅ Fix similaires Items 3 si findings (ou justification "aucun autre affecté")
4. ✅ Tests régression Item 4 (≥ 2 nouveaux tests + TR5 adapté)
5. ✅ 0 régression Phase 2-3 (tests existants tous PASS)
6. ✅ Ruff + mypy clean

### Decision tree post-Round 3

- Si 1-6 MET → DEC-046bis « Bug fix _score_b4_pivot slice » → Jean-Yves re-run backfill → re-évaluation DEC-046 critères 4 + 5 + 6 (Cluster B + 11 ex + backfill OK)
- Si bug persiste post-fix → escalation Strategist (probablement Filter C ou _score_b1/b5 affectés aussi)

---

## §5. Effort estimé

**S ~2-4h Trader** :

| Item | Effort |
|---|---|
| 1. Audit propagation ref_date/breakout_date | S ~30 min |
| 2. Fix `_score_b4_pivot` signature + slicing | S ~30 min |
| 3. Fix similaires autres `_score_*` (conditional) | S ~1h |
| 4. Tests régression | S ~30 min |
| 5. Re-run backfill (propriétaire authority) | hors scope Trader |
| **Total Trader** | **S ~2-4h** |

---

## §6. Rappels critiques

- **GF-1** : no push sans propriétaire — worktree only
- **GF-8 #4-bis** : grep authoritative avant implémentation (Item 1 audit complet)
- **Backward compat** : préserver `charter_version="v1.1"` boolean default + `evaluate_filter_*_v2` boolean inchangés
- **Module 41 v2.1 préservé** : lookback=32 + min_pattern_weeks=16 + Filter C gate downgrade = OK, ne PAS rollback ces changements
- **Module 41-bis = COMPLÉMENT** module 41, pas rollback ni alternative
- **Pas de modification charter conventions LSL** (Miss_Monde p.7 source autoritative)
- **Backup DB obligatoire** AVANT re-run backfill (RFC-5 backup_signals_db.py)

---

## §7. Méta-contexte

Module 41-bis = **finalisation propre de la calibration module 41**. Le bug structurel `_score_b4_pivot` slicing était présent depuis l'origine du scoring v2.0 (DEC-044), masqué par lookback large. Module 41 a réduit lookback → bug observable.

Post-Module 41-bis :
- Re-run backfill propriétaire → données SQLite cohérentes
- Re-évaluation DEC-046 critères backfill-conditional (#5 + #6) avec données fiables
- Si OK → DEC-046 FULL ACCEPTANCE émise → tag `v2.3.0-recalibration-fixed` + GO module 38 exits LSL
- Si nouveau bug → escalation Round 4 ajustement empirique

---

*Brief module 41-bis émis par Claude Strategist le 2026-05-17 post-
backfill propriétaire DEC-046 CONDITIONAL révélant bug structurel
`_score_b4_pivot` (weekly complet non slicé à breakout_date). Le bug
existait pré-module 41 mais était masqué par lookback=78 large. Module
41 (lookback=32) a rendu observable. Fix simple slicing weekly à
`<= breakout_date` avant pivot_detector. Effort S ~2-4h Trader. Workflow
Round 2 → 3 standard (pre-code review RFC focus audit propagation
ref_date/breakout_date + Trader peut proposer architecture alternative
slice systématique en entrée compute_signal_score). Pre-requis aucun
(rollback DB côté propriétaire à backup_v2.0 pre-recalibration pour
dashboard fonctionnel pendant fix).*
