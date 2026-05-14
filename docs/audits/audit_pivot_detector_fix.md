# Audit follow-up — pivot detector fix (DEC-037 / module 34 v1.1)

**Auteur** : Claude Trader Agent #2
**Date** : 2026-05-14
**Scope** : Refactor callers pivot detector (`runner` / `signal_eval_production`
/ `audit_filters_bcd` / `audit_filter_a1` / `validation_chartiste`) + YAML B3
params adjust (`lookback_weeks 26→35`, `max_spread_pct 0.015→0.15`).
**Pattern** : Bucket A low-level critique (héritage Phase 6+ thread-safety).
**Trigger** : DEC-037 acceptance PH10-D4.

---

## Sweep 4 axes

### Axe 1 — Régression Phase 2-3 ✅ CLEAN

`tests/strategy/test_pivot.py` (8 fixtures TradingView-validated design v5,
624 lignes) + autres suites stratégie : **0 régression**.

```
1337 PASS / 2 SKIP / 0 FAIL (suite complète post-fix)
2 skip = weasyprint host-only pré-existant.
```

Pre-fix → post-fix : aucun test pivot existant cassé. La modification
des callers (lecture YAML au lieu de constants hardcodées) préserve le
comportement pour les fixtures Phase 2-3 car YAML B3 défauts couvrent
les cas testés.

**Verdict axe 1** : ✅ CLEAN.

### Axe 2 — Minervini-style breakouts détectés ⚠️ PARTIEL

Run `scripts/validation_chartiste.py --ticker ADOC.PA --start 2013-01-01
--end 2014-12-31` post-fix vs pre-fix :

| Métrique | Pre-fix (module 33 DEC-036) | Post-fix (DEC-037) | Delta |
|---|---|---|---|
| Pivot detection rate (b3 %) | **1.6 %** | **31.7 %** | **+1881 % relatif** |
| Pivot at Point 2 (2014-09-12) | ✗ | **✓** | détecté |
| Pivot at Point 3 (2014-09-26) | ✗ | **✓** | détecté |
| B1 at Point 3 | ✗ | **✓** | passe |
| Trade signal at Point 3 | ❌ | ❌ | inchangé |
| Verdict global | NOT_DETECTED | NOT_DETECTED | partial fix |

**Bug pivot detector : RÉSOLU** ✅. Pivot ADOCIA détecté correctement
maintenant.

Le trade signal reste NOT_DETECTED car d'autres sub-conditions filtrent :

| Sub | Pre-fix % | Post-fix % | Suspect ? |
|---|---|---|---|
| b2 (long base) | 0.0 | **0.0** | NEW SUSPECT post-pivot-fix |
| b4 (tight micro base) | 0.0 | **0.0** | NEW SUSPECT post-pivot-fix |
| c1 (close above pivot) | 0.0 | 15.0 | improved |
| c3 (strong green candle) | 0.0 | 10.0 | improved |
| c4 (distance check) | 0.0 | 5.0 | improved |
| d3 (distance R %) | 0.0 | 11.1 | improved |
| d4 (liquidity ?) | 0.0 | **0.0** | NEW SUSPECT post-pivot-fix |

Analyse code authoritative `strategy/filters.py:431-471` :

- `_evaluate_b2` calcule `last_5_high = sub["high"].iloc[-5:].max()` qui
  **INCLUT la breakout candle 2014-09-26** (high 39.56 €). Comparé à
  `prev_5_high * 1.02` (~16-17 €), b2b fail par construction.
- `_evaluate_b4` calcule `range_5d / mean_price_5d` sur les 5 derniers
  jours **incluant le breakout** → range explose, b4a fail par construction.

**Hypothèse spec-design** : b2 / b4 vérifient « base flat just BEFORE
breakout » mais incluent la breakout candle dans la fenêtre courante.
La chartist spec Minervini-style attend signal AT breakout — donc la
sub-condition « base flat » doit exclure le bar courant.

**Verdict axe 2** : ⚠️ PIVOT FIXED + breakout signal still gated by
distinct b2/b4 logic issue. Out of scope module 34 (brief = pivot
detector only). Recommandation Strategist Phase 11+ pour investigation
b2/b4 spec-design.

### Axe 3 — Outliers extrêmes >5× toujours rejetés ✅ CLEAN (moot)

Lecture authoritative `strategy/pivot.py:237-244` confirme que
`OUTLIER_RATIO = 3.0` est **un WARN log uniquement**, pas un mécanisme de
rejet. Le swing est toujours ajouté à la liste ligne 246-248.

Modification de ce seuil n'a aucun effet fonctionnel. **Axe 3 moot
post-#4-bis Round 2 catch** (mécanisme misdiagnose corrigé brief v1.1).

Aucune dégradation qualité signal — par construction, la modification
ne touche que `max_spread_pct` et `lookback_weeks` du pivot detector.
Les outliers extrêmes (e.g. ratio 10×+) continuent de produire un WARN
log diagnostic mais n'ont jamais rejeté de signal.

**Verdict axe 3** : ✅ CLEAN (vacant — pas de mécanisme à protéger).

### Axe 4 — YAML config load + backward compat ✅ CLEAN

Extension `FilterBPatternConfig.b3_clean_pivot` :

```python
class FilterBB3PivotParams(_BaseModel):
    lookback_weeks: int = 35
    min_touches: int = 2
    max_spread_pct: float = 0.15
    min_separation_weeks: int = 5

class FilterBB3CleanPivotConfig(_BaseModel):
    params: FilterBB3PivotParams = FilterBB3PivotParams()

class FilterBPatternConfig(_BaseModel):
    b1_strong_bull_trend: FilterBB1Config = FilterBB1Config()
    b3_clean_pivot: FilterBB3CleanPivotConfig = FilterBB3CleanPivotConfig()
```

Sanity check load :

```
B3 (bullish) : lookback=35 min_touches=2 max_spread_pct=0.15 min_separation_weeks=5
A3 (bearish) : lookback=26 min_touches=2 max_spread_pct=0.02 min_separation_weeks=3
```

Backward compat : `_BaseModel.model_config = ConfigDict(extra="ignore",
frozen=True)`. Un YAML sans section `b3_clean_pivot:` charge les
defaults (35 / 2 / 0.15 / 5) sans erreur.

Notes worktree gotcha : pyproject `[tool.pytest.ini_options]` ajout
`pythonpath = ["src"]` requis pour que pytest dans un git-worktree
résolve `trader_bot` depuis le worktree's `src/` plutôt que via
l'editable install pointant le main checkout. Documenté dans le commit
refactor callers.

**Verdict axe 4** : ✅ CLEAN.

---

## Bucket A=0 ?

| Axe | Verdict |
|---|---|
| 1 — Régression Phase 2-3 | ✅ CLEAN |
| 2 — Minervini breakouts | ⚠️ PARTIEL — pivot fixed, b2/b4 separate issue |
| 3 — Outliers extrêmes | ✅ CLEAN (moot) |
| 4 — YAML load + backward compat | ✅ CLEAN |

**Bucket A = 0** sur le scope module 34 (refactor + pivot params YAML).

**Hors scope module 34** : `_evaluate_b2` / `_evaluate_b4` includent
la breakout candle dans la fenêtre courante → fail par construction
sur ADOCIA. Ouvrir IDEA-XX (Phase 11+) si Strategist arbitre.

---

*Audit follow-up Trilogy émis Claude Trader Agent #2 le 2026-05-14
post-DEC-037 module 34 v1.1 refactor + YAML B3 params adjust. Pattern
Bucket A low-level critique respecté (héritage Phase 6+ thread-safety).
4 axes documentés : régression CLEAN, Minervini partial (pivot fixed),
outliers moot, YAML clean. Bucket A=0 sur scope brief. Hors scope :
b2/b4 spec-design issue surface — escalation Strategist requise pour
trade-signal-at-breakout détection complète.*
