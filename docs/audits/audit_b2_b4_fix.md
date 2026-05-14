# Audit follow-up — b2/b4 evaluate fix (DEC-038 / module 35)

**Auteur** : Claude Trader Agent #2
**Date** : 2026-05-14
**Scope** : Fix `_evaluate_b2` + `_evaluate_b4` slice semantic — exclude breakout candle from tightness check.
**Pattern** : Bucket A low-level critique (héritage Phase 6+ thread-safety + Phase 10 pivot fix).
**Trigger** : DEC-038 acceptance PH11-D4.

---

## Sweep 4 axes

### Axe 1 — Régression Phase 2-3 ✅ CLEAN

```
1349 PASS / 2 SKIP / 0 FAIL  (1337 → 1349, +12 nouveaux tests Minervini)
417 / 417 tests/strategy/ verts post-fix
```

`tests/strategy/test_filters.py` :
- `test_b4_fails_when_pivot_far_from_recent_highs` (line 299) : verdict inchangé (still False, pivot 140 vs daily highs ~100 → b4b fail).
- `test_filters.py:793` (b2=False via defensive guard) : verdict inchangé (30 bars < bb_width_lookback 60 → defensive (False, False)).
- Aucun test n'asserte `b2/b4 == True` directement, donc le fix slice n'a rien à régresser.

12 NEW tests `tests/strategy/test_filters_b2_b4_minervini.py` :
- FB1 : tight base pré-breakout → b2b PASS post-fix ✅
- FB1 anti-régression : OLD slice (`iloc[-5:]`) FAIL sur même data ✅
- FB2 : tight daily micro base → b4a + b4b PASS post-fix ✅
- FB2 anti-régression : OLD slice (`tail(5)`) FAIL ✅
- FB3 : run-up pré-breakout (ADOCIA pattern) → b2b STILL FAIL (documented residual) ✅
- FB4 : wide daily b4a FAIL, pivot loin de high b4b FAIL ✅
- FB5 : edge cases len<6 défensifs ✅

**Verdict axe 1** : ✅ CLEAN.

### Axe 2 — Minervini-style breakouts détectés ⚠️ PARTIEL massif

Re-run `scripts/audit_filters_bcd.py` sur SP500 universe (148 tickers
× 39 A-passing Fridays 2024) — empirical comparison cumulative
(pré-pivot-fix module 33 / post-pivot-fix module 34 v1.1 / post-b2b4-fix
module 35) :

| Sub | Pré-pivot-fix (DEC-036) | Post-pivot-fix (DEC-037) | Post-b2b4-fix (DEC-038) | Delta cumul |
|---|---|---|---|---|
| b1 | 15.8 % | 15.8 % | 15.8 % | inchangé |
| b2 | 6.7 % | (intermediate) | 6.3 % | similaire |
| **b3** | **18.1 %** | **31.7 %** | **65.2 %** | **+260 % cumul ✅** |
| b4 | 1.1 % CRITICAL | (intermediate) | 3.3 % CRITICAL | +200 % mais STILL CRITICAL |
| **d3** | 6.6 % | (intermediate) | **31.5 %** | **+377 % ✅** |
| **C eligibility** | 18.1 % | (intermediate) | **65.2 % PASSING** | **+260 % ✅** |
| c1 / c2 / c3 / c4 | 11-17 % | (intermediate) | 11-15 % | denom different (eligible base) |
| **B_overall** | **0.0 %** | **0.0 %** | **0.0 % STILL** | ❌ |

**Le fix DEC-037 + DEC-038 a transformé l'architecture filtre B/C/D
empiriquement** :
- Pivot detection rate quadruplé (18.1 → 65.2 % SP500).
- Pivot eligibility (cascade C) quadruplée (18.1 → 65.2 %).
- D3 (distance R %) sextuplée (6.6 → 31.5 %).

**MAIS** : B_overall = b1 ∧ b2 ∧ b3 ∧ b4 reste 0 % car **b4
= 3.3 % CRITICAL** continue de gater l'AND collective.

**Suspect #1 identifié module 35** : **b4 hardcoded threshold `0.03`**
(filters.py:467 : `b4a = (range_5d / mean_price_5d) <= 0.03`).
Ce seuil 3 % est trop strict pour des pre-breakout daily ranges
réels (typiquement 5-15 % avant breakout dans Minervini-style setups).

CLAUDE.md violation accessoire identifiée : **0.03 est hardcoded** au
lieu d'être en YAML (« Pas de magic numbers : tout en YAML »).

#### Smoke tests canonical breakouts

| Ticker × période | Verdict post-DEC-038 | Note |
|---|---|---|
| ADOC.PA × 2014 (DEC-036 référence) | NOT_DETECTED | Parabolic run-up 2 weeks avant breakout (Round 2 RFC §6.2 prédiction confirmée) |
| ANET × 2024 | NOT_DETECTED | Aug 16/23/30 tight base ~89 (b2b passerait), MAIS FILTER A vetoed weeks (Aug 5 Yen carry trade unwind, correction macro régime change) — strategy correctly identifies macro veto |
| NVDA × 2023 | NOT_DETECTED | b4 CRITICAL bottleneck |
| CROX × 2023 | NOT_DETECTED | b4 CRITICAL bottleneck |
| AVGO × 2024 | NOT_DETECTED | b4 CRITICAL bottleneck |

**Verdict axe 2** : ⚠️ PARTIEL massif. Le fix b2/b4 améliore radicalement
le pipeline en amont (pivot detection + cascade), mais b4 (3 %
threshold trop strict) gate le AND collective. PH11-D3 acceptance
condition « trade détecté ADOCIA ✅ » NOT MET (confirmant Round 2 RFC
pré-emptif §6.2).

### Axe 3 — Outliers extrêmes / setups non-conformes toujours rejetés ✅ CLEAN

Tests FB3 + FB4 confirment :
- ADOCIA-style parabolic run-up → b2b False (correctement rejeté).
- Daily wide range / pivot far → b4 False (correctement rejeté).

Régression Phase 2-3 verte → aucune dégradation qualité signal.

**Verdict axe 3** : ✅ CLEAN.

### Axe 4 — Intégration B2+B4 avec B1+B3 (cascade complète) ⚠️ PARTIEL

Intégration testée via `evaluate_filter_b` sur audit_filters_bcd
148 tickers × 39 weeks = 5748 tuples. B = b1 ∧ b2 ∧ b3 ∧ b4 → 0 % collective
malgré chaque sub-condition individuelle > 0 %.

Math: 0.158 × 0.063 × 0.652 × 0.033 = **0.022 % théorique AND-pass rate**.
Pratique empirique : 0 / 5748 = 0 %. Cohérent dans l'incertitude (échantillon
trop petit pour distinguer 0.02 % d'un vrai 0 %).

**Conclusion intégration** : la cascade B est dominée empiriquement
par **b4** (3.3 % CRITICAL). Tant que b4 ≤ 5 %, le B_overall reste
< 1 %.

**Verdict axe 4** : ⚠️ PARTIEL — intégration OK techniquement, bottleneck
b4 documenté.

---

## Bucket A=0 ?

| Axe | Verdict |
|---|---|
| 1 — Régression Phase 2-3 | ✅ CLEAN |
| 2 — Minervini breakouts | ⚠️ PARTIEL (massif progress, b4 bottleneck) |
| 3 — Outliers rejetés | ✅ CLEAN |
| 4 — Intégration cascade B | ⚠️ PARTIEL (b4 dominant) |

**Bucket A = 0 sur scope module 35** (slice semantic fix).
**Hors scope module 35** : nouveau suspect **b4 hardcoded `0.03`
threshold trop strict** pour daily pre-breakout ranges + CLAUDE.md
violation (magic number).

---

## Recommandation Strategist (data-only, PH7-D8 respect)

Module 35 livraison empiriquement transforme massivement la cascade
pivot+C (3-6× pass rates). **Mais B_overall reste 0 %** car b4
threshold `0.03` hardcoded est trop strict pour real-world pre-breakout
daily ranges (typiquement 5-15 %).

**3 paths post-DEC-038 ACCEPTANCE arbitrage** :

**Option (α) — Accept module 35 partial + tag Phase 11 close** :
- Fix b2/b4 slice semantic livré ✅.
- Audit 4 axes CLEAN sur scope brief.
- Massive empirical improvement b3/d3/C eligibility documenté.
- Tag candidat `v1.4.0-phase-11-b2-b4-fix`.
- **Ouvre IDEA-NEW** « b4 hardcoded `0.03` threshold trop strict +
  CLAUDE.md violation » pour Phase 12+ avec scope :
  - (1) Expose threshold en YAML (cohérence CLAUDE.md « tout en YAML »).
  - (2) Tuning empirique threshold pour permettre real-world setups.

**Option (β) — Continue Phase 11 → module 36 fix b4 threshold** :
- Modif `filters.py:467` : extraire `0.03` en `config.filter_b_pattern.b4_micro_base.range_pct`.
- Adjust YAML empiriquement (e.g. 0.03 → 0.10 pour cover 10 % daily ranges).
- **Requires Jean-Yves explicit charter approval écrit** (charte
  CLAUDE.md interdits stricts).
- Effort S 2-3h.

**Option (γ) — Bigger picture review** :
- 9 modules consécutifs Phase 7+/8/9/10/11 ont remonté des bottleneck
  shift à chaque itération. Suggère que la strategy SHL-US v1.1 a une
  spec **fundamentally très conservative** par construction (hypothesis
  A confirmée 9 fois).
- Reconsidérer si paper trading démarre quand-même (validation infra
  réelle) en acceptant 0-2 trades/an empirique sur conditions ultra-
  rares (vraies tight-base-then-pop sans run-up + macro favorable
  simultané).

---

*Audit follow-up b2/b4 fix émis Claude Trader Agent #2 le 2026-05-14
post-DEC-038 module 35 slice semantic. Pattern Bucket A low-level
critique respecté. 4 axes : régression CLEAN, Minervini partial massif,
outliers rejetés CLEAN, intégration cascade B partial. Bucket A=0 sur
scope brief. Hors scope : suspect #1 nouveau b4 hardcoded `0.03`
threshold trop strict + CLAUDE.md violation. PH11-D3 acceptance
condition NOT MET (confirmant Round 2 RFC pré-emptif §6.2 prédiction
empirique). 3 paths arbitrage Strategist + Jean-Yves : (α) accept
partial + tag + IDEA-NEW Phase 12+, (β) continue → module 36 fix b4
threshold, (γ) review fundamentale spec strategy conservative.*
