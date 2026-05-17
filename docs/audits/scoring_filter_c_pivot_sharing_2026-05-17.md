# Scoring engine Filter C pivot sharing audit — DEC-046ter module 41-ter

**Date** : 2026-05-17
**Brief** : `docs/briefs/brief_module_41ter_filter_c_pivot_sharing_v1_0.md`
**Trigger** : backfill propriétaire post-module 41-bis révèle
régression catastrophique : **0/11 ex DEC-042 préservés**, **0 signal
score ≥ 75** sur 8956 signaux backfill, Cluster Corticeira B nov 2013
(DEC-046 OBLIGATOIRE #4) clamp **74 partielle** (vs 75
bonne_opportunite attendu).

## §1. Méthodologie

Grep authoritative GF-8 #4-bis **étendu** à `compute_signal_score`
orchestrateur (gap audit module 41-bis qui s'était focalisé sur les
12 helpers `_score_*` Filter B/C/D). Discipline #4-bis : audit
**au-dessus** des helpers, pas juste au niveau helper.

## §2. Résultats audit (orchestrateur + 12 helpers)

| Layer | Symbol | Pivot resolution | Status |
|---|---|---|---|
| **Orchestrateur** | **`compute_signal_score:911-915`** | `effective_pivot = pivot` (sans fallback) | **🚨 BUG** |
| Filter B helper | `_score_b4_pivot:362` (post-41-bis) | slice `<= ref_date` + `pivot_detector(weekly_sliced)` | OK |
| Filter C | `evaluate_filter_c_v2_scored:515` | consomme `pivot` arg (= `effective_pivot`) | OK localement (mais reçoit `None` du bug upstream) |
| Filter D | `evaluate_filter_d_v2_scored:694` | n'utilise pas pivot | OK (indépendant) |
| Bonus/Malus | `_evaluate_bonus_malus:762` | utilise `_detect_pattern_type` indépendant | OK |
| 12 helpers `_score_*` | (audit module 41-bis) | tous slicent `df.loc[<= ref/breakout_date]` | OK |

### §2.1. Code path bug pre-fix

`scoring.py:911-915` :
```python
# Pivot resolution for c-scoring: prefer external Pivot arg ; b4
# criterion only carries pivot_value (no full Pivot reconstruction).
# Callers that need accurate c-scoring should pass the Pivot
# explicitly via the ``pivot`` argument.
effective_pivot = pivot
```

→ `effective_pivot = pivot` arg directement. Le commentaire dit
*"callers that need accurate c-scoring should pass the Pivot
explicitly"* — mais le caller backfill (`backfill_signals_historical.py:139`)
passe `pivot=None` :

```python
score = compute_signal_score(
    weekly, daily, pivot=None,  # ← backfill caller (always None)
    config=config, ref_date=friday, breakout_date=friday,
    pivot_detector=pivot_detector,
)
```

→ `effective_pivot=None` → Filter C bypass `scoring.py:917-938` :
```python
if effective_pivot is None:
    c_score = 0
    c = FilterScoreBreakdown(..., criteria=(
        CriterionScore("c1", 0, ..., None, "no pivot"),
        ...
    ))
```

→ **Filter C = 0/30** → gate `gate_filter_c_required` (DEC-046)
clamp `score_total = 75 → 74` (partielle) pour **tous** les signaux
backfill où Filter B passe.

### §2.2. Callers `compute_signal_score`

| Fichier:Line | `pivot` arg | Trigger bug ? |
|---|---|---|
| `backfill_signals_historical.py:139` | `pivot=None` | **OUI** (production) |
| `test_recalibration_v2_1.py:206/231/265` | `pivot=existing` | NON (tests passent) |
| `test_score_b4_pivot_slice.py:288` | `pivot=None` | NON (daily minimaliste — pas de BO clean, Filter C scoring serait 0 même avec pivot) |
| `test_scoring.py:*` | mix (legacy) | NON (configurations spécifiques) |

**Conclusion audit** : `compute_signal_score:911-944` est **l'unique
point de propagation pivot affecté** par le bug. Fix ponctuel
upstream suffit.

## §3. Root cause — bug évolution timeline

| Phase | charter | lookback | Filter C `effective_pivot` source | Bug visibilité |
|---|---|---|---|---|
| DEC-044 (module 39 v2.0) | scoring | 78 | `pivot` external arg (callers passent `None` au backfill) | **Présent mais masqué** : `lookback=78` permet à b4 de trouver un pivot "par hasard" sur tail dataframe, et Filter C re-utilise le même pivot via path différent (legacy code path) |
| DEC-046 (module 41 v2.1) | scoring | 32 | `pivot` external arg uniquement | **Bug latent** : `lookback=32` réduit la chance, mais Filter C avait encore code legacy qui détectait pivot indirectement |
| DEC-046bis (module 41-bis) | scoring | 32 | `pivot` external arg uniquement (b4 fixe son slice mais Filter C non-affecté du fix) | **Bug RÉVÉLÉ catastrophique** : b4 détecte correctement (slice ref_date) mais Filter C reçoit toujours `pivot=None` du caller → bypass total |

**Le bug est antérieur à module 41-bis** — module 41-bis a **rendu
l'écart visible** en corrigeant b4 sans propager à Filter C. Audit
gap : focus exclusif sur `_score_*` helpers, pas sur orchestrateur.

## §4. Fix appliqué (module 41-ter Option A)

### §4.1. Refactor `compute_signal_score` lignes 904-945

**Avant (pre-fix)** :
```python
scoring = _resolve_scoring_cfg(config)

b = evaluate_filter_b_v2_scored(
    weekly, daily, config=config, ref_date=ref_date,
    pivot_detector=pivot_detector,
)

# Pivot resolution for c-scoring: prefer external Pivot arg ; b4
# criterion only carries pivot_value (no full Pivot reconstruction).
# Callers that need accurate c-scoring should pass the Pivot
# explicitly via the ``pivot`` argument.
effective_pivot = pivot   # ← bug : None pour backfill caller
```

**Après (DEC-046ter Option A)** :
```python
scoring = _resolve_scoring_cfg(config)

# DEC-046ter module 41-ter / RFC-1 Option A — Filter C pivot
# sharing fix. Detect the pivot upstream UNE SEULE FOIS (slice
# to ref_date, cohérent module 41-bis _score_b4_pivot pattern)
# so the same pivot is used by ``b4`` AND propagated to Filter C
# via ``effective_pivot``. Pre-fix : ``effective_pivot = pivot``
# left ``effective_pivot=None`` for backfill callers that pass
# ``pivot=None``, triggering Filter C bypass "no pivot" → gate
# downgrade clamp 75 → 74 (catastrophic regression post-DEC-046bis
# revealed by propriétaire backfill 2026-05-17 : 0/11 ex DEC-042
# preserved, 0 signal ≥ 75 sur 8956). External ``pivot`` arg
# keeps priority (RFC-2 fallback semantic).
detected_pivot: Pivot | None = pivot
if detected_pivot is None and pivot_detector is not None:
    weekly_sliced = weekly.loc[weekly.index <= ref_date]
    try:
        detected_pivot = pivot_detector(weekly_sliced)
    except Exception as err:
        logger.debug(
            "compute_signal_score pivot_detector raised on "
            "ref_date={}: {}", ref_date, err,
        )
        detected_pivot = None

b = evaluate_filter_b_v2_scored(
    weekly, daily, config=config, ref_date=ref_date,
    pivot_detector=pivot_detector,
)

# DEC-046ter / RFC-1 — use upstream-detected pivot when caller did
# not pre-supply one. External arg keeps priority (test compat +
# explicit pre-detection use cases).
effective_pivot = detected_pivot
```

### §4.2. Diff résumé

- `scoring.py` : ~22 lignes diff (import logger + 18 lignes upstream
  detection + 1 ligne renommage `effective_pivot` assignment +
  commentaires DEC-046ter).
- **Aucun autre fichier source modifié** (RFC-6 preservation
  stricte modules 41 + 41-bis).

### §4.3. RFC-1 Option A justification

3 options considérées Round 2 :
- **Option A (retenue)** : détection upstream + b4 re-détecte interne
  (Option A Strategist brief). Redondance ~2ms × 9k signaux backfill
  = <30s waste total (vs heures yfinance, négligeable). API contracts
  `evaluate_filter_b_v2_scored` + `_score_b4_pivot` INCHANGÉS
  (préservation module 41-bis intacte). Single change point.
- **Option B** (rejetée) : `precomputed_pivot` kwarg propagé 3
  fonctions → skip re-detect b4. API contract changes plus
  invasive, plus de regression risk pour fix URGENT.
- **Option C** (rejetée) : `_score_b4_pivot` expose full Pivot dans
  value dict. Pivot dataclass non JSON-clean (date objects dans
  touches) → casse `score_breakdown_json` serialization.

Option A retenue pour : minimal change, lower regression risk, API
contracts intactes.

## §5. Tests régression (6 NEW tests + invariant)

`tests/strategy/test_filter_c_pivot_sharing.py` :

| Test | Couverture |
|---|---|
| `test_compute_signal_score_propagates_pivot_to_filter_c` | RFC-4 #1 : empirical regression — pivot=None + detector → c_score > 0 post-fix (vs 0 pre-fix) |
| `test_external_pivot_priority` | RFC-2 sémantique : external `pivot` arg prioritaire sur detected |
| `test_no_detector_no_pivot_filter_c_bypass` | Legitimate bypass préservé : pivot=None + detector=None → c_score=0 |
| `test_cluster_b_nov2013_synthetic_full_score_post_fix` | RFC-4 #4 : DEC-046 #4 OBLIGATOIRE — synthetic Cluster B + clean BO → c_score > 0 + gate criterion absent |
| `test_compute_signal_score_handles_pivot_detector_exception` | RFC-3 robustness : detector raise → silent fail, Filter C bypass propre, pas de crash |
| `test_compute_signal_score_accepts_pivot_detector_kwarg` | Architectural invariant `inspect.signature` — `compute_signal_score` doit toujours accepter `pivot_detector` + `pivot` (prévient régression future refactor) |

**Total 6 NEW tests passants**, 0 régression sur les 1501 tests
préexistants (suite complète **1507 passing**).

## §6. Scope module 41-ter — preservation modules 41 + 41-bis (RFC-6)

Aucun changement à :
- `src/trader_bot/strategy/pivot.py` (`min_pattern_weeks` DEC-046 préservé)
- `configs/strategy_shl_us_v2.0.yaml` (`lookback_weeks: 32` + `min_pattern_weeks: 16` préservés)
- `src/trader_bot/strategy/filters_v2_lsl.py` (charter v1.1 boolean path inchangé)
- `_score_b4_pivot` (fix module 41-bis slice `<= ref_date` préservé strict)
- `gate_filter_c_required` (Filter C gate downgrade DEC-046 préservé)
- 10 tests `test_score_b4_pivot_slice.py` (module 41-bis préservés)
- 15 tests `test_recalibration_v2_1.py` (DEC-046 préservés)

## §7. Backward compat (RFC-7 cohérent module 41-bis)

- `charter_version="v1.1"` boolean path : inchangé.
- Callers existants passant `pivot=existing_pivot` : comportement
  **identique** (priorité absolue maintenue).
- Callers passant `pivot=None` + `pivot_detector=None` : Filter C
  bypass legitimement préservé (cas tests sans détection).
- Caller backfill passant `pivot=None` + `pivot_detector=detector` :
  **fix appliqué** → Filter C scoring effectif.
- Tests Phase 2-3 : 0 régression (1507 passing total vs 1501 baseline).

## §8. Path forward — backfill propriétaire authority (Item 4)

Trader livre Items 1-3 (audit + fix + tests + markdown). Item 4
backfill complet = propriétaire authority pure RFC-7 :

```cmd
python scripts/backup_signals_db.py --source data/state.db
# Note: rollback préalable optionnel si DB triple duplication
# (état propriétaire 2026-05-17 : DB déjà rollback vers
# state.db.backup_v2.0_pre_DEC046bis, DB cassée préservée
# state.db.dec046bis_failed_<TIMESTAMP>).
python scripts/backfill_signals_historical.py ^
    --tickers <univers européen> ^
    --start 2010-01-01 --end 2025-12-31 ^
    --db data/state.db --min-score 0
```

Attendu post-fix module 41-ter :
- ✅ **Cluster Corticeira B nov 2013** : `pivot_eur≈2.10`,
  `score≥75` bonne_opportunite, Filter C scoring effectif
  (DEC-046 OBLIGATOIRE #4)
- ✅ **11 ex DEC-042** : ≥ 8/11 préservés (DEC-046 #5)
- ✅ **COR.LS Cluster C 2014-2015** : signaux préservés (audit
  visuel propriétaire pré-backfill 2026-05-17)
- ✅ **DIB.MI / AOF.DE / HYQ.DE / JEN.BR / LOTB.BR** : Filter C > 0
  et signaux ≥ 75 réapparaissent (vs 0 pre-fix)

Trader peut produire `docs/audits/calibration_v2_1ter_comparison.md`
post-backfill si Jean-Yves partage counts SQLite via
`bridge/inbox-trader.md`.

## §9. Discipline #4-bis lesson learned

**Audit Item 1 module 41-bis** s'est focalisé sur les helpers
`_score_*` Filter B/C/D (12 helpers vérifiés), mais n'a **pas
inspecté `compute_signal_score` orchestrateur**. Le bug Filter C
pivot sharing était au-dessus du périmètre audit.

**Lesson** : pour chaque #4-bis pre-code review touchant le scoring
engine, étendre le grep authoritative à :
- `compute_signal_score` (orchestrateur Filter B+C+D + bonus/malus)
- `evaluate_filter_b_v2_scored` (orchestrateur b1-b6)
- `evaluate_filter_c_v2_scored` (orchestrateur c1-c4)
- `evaluate_filter_d_v2_scored` (orchestrateur d6)
- Tous les `_score_*` helpers (déjà couvert module 41-bis audit)

Le brief 41-bis §4 decision tree avait anticipé : *"Si bug persiste
post-fix → escalation Strategist (probablement Filter C ou
_score_b1/b5 affectés aussi)"*. Confirmé empiriquement par backfill
propriétaire. Le module 41-ter audit RFC-1 a étendu le scope à
l'orchestrateur — pattern à généraliser pour audits scoring futurs.

## §10. Conclusion DEC-046ter acceptance

| # | Critère | Statut |
|---|---|---|
| 1 | Audit Item 1 livré (markdown standalone + table inline commit) | ✅ |
| 2 | `compute_signal_score` propage pivot detected à `effective_pivot` | ✅ |
| 3 | Tests régression (≥ 3 NEW + invariant) | ✅ 6 NEW tests + invariant `inspect.signature` |
| 4 | 0 régression Phase 2-3 | ✅ 1507 passing (vs 1501 baseline) |
| 5 | Ruff clean | (à confirmer ruff final) |
| 6 | Backward compat caller `pivot=external_pivot` priorité | ✅ (RFC-2 sémantique + test TR-FC-2) |

**Verdict** : DEC-046ter ACCEPTANCE READY ✅ post-livraison Items 1-3.

Item 4 backfill = propriétaire authority post-acceptance.

---

*Audit scoring Filter C pivot sharing émis par Claude Trader Agent
#2 le 2026-05-17 dans le cadre DEC-046ter module 41-ter fix
architectural `compute_signal_score:911-944` `effective_pivot = pivot`
sans fallback à pivot detected. Bug antérieur module 41-bis (présent
depuis DEC-044) mais masqué pré-module 41-bis par hasard structurel
Filter C re-detect indépendant. Module 41-bis fix `_score_b4_pivot`
slice a révélé l'écart : b4 détecte correctement mais Filter C reste
0/30 → gate downgrade catastrophique. Audit gap module 41-bis : focus
helpers `_score_*` sans inspection orchestrateur. Module 41-ter
étend grep authoritative à `compute_signal_score`, Option A
détection upstream retenue (~22 lignes diff scoring.py), 6 NEW tests
+ invariant. Modules 41 + 41-bis préservés strict (RFC-6). Item 4
backfill = propriétaire authority pure RFC-7.*
