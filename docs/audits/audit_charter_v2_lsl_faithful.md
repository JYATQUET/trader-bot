# Audit follow-up — Charter v2.0 LSL-faithful (DEC-040 / module 37bis)

**Auteur** : Claude Trader Agent #2
**Date** : 2026-05-15
**Scope** : Refonte charter v2.0 LSL-faithful — 4 typed configs, YAML
source-annotated, dispatch via `charter_version` param. Exits HORS SCOPE
(module 38 séparé post-DEC-040).
**Pattern** : Bucket A low-level critique (héritage Phase 6+/10/11/11N+2).
**Trigger** : DEC-040 acceptance Phase 12bis.

---

## Sweep 4 axes

### Axe 1 — Régression Phase 2-3 ✅ CLEAN

```
1352 → 1385 PASS / 2 SKIP / 0 FAIL  (+33 nouveaux tests v2.0 LSL)
432 → 432 tests/strategy/ verts pre-fix ET post-fix (0 régression)
```

`tests/strategy/test_filters.py` (Phase 2-3) : tous verts. Cascade
callers production (runner / live / signal_eval / scripts) **0
impact** grâce à Option (B) `charter_version="v1.1"` default.

`tests/strategy/test_filters_v2_lsl.py` NEW :
- T1 (6) — charter v2.0 YAML loads correctly
- T2 (2) — v1.1 default cascade preserved
- T3 (4) — v2.0 routing (FILTER A/B/C/D names + behavior)
- T4 (4) — TA/TB pattern detection (drawdown thresholds)
- T5 (3) — b1 trend Boik-style
- T6 (3) — b2 personnalité barres fortes
- T7 (3) — b5 BB stables (SMA20 slope + CV BB width)
- T8 (2) — b6 micro base TA-only avec scan widest tightest
- T9 (4) — c4 règle 1/1 LSL Sizer_le_R p.4
- T10 (2) — Phase 2-3 default preservation

Coverage `strategy/filters.py` 100 % maintenu (v1.1 path inchangé).
`strategy/filters_v2_lsl.py` ≥ 90 % via les 33 tests + smoke ADOCIA.

**Verdict axe 1** : ✅ CLEAN.

### Axe 2 — Validation chartiste LSL canonique ⚠️ PARTIEL

Smoke test ADOCIA 2014 — empirical post-charter v2.0 :

| Layer | v1.1 (DEC-039) | v2.0 (DEC-040) | Delta |
|---|---|---|---|
| Pivot detection (b3/b4) | ✓ (post Phase 10) | ✓ (DEC-037 préservé min_touches=2) | inchangé |
| B1 trend (Sept 26) | True | **True** ✓ | OK |
| B2 « personnalité » (Sept 26) | n/a (BB+5w-tight Strategist invention) | **True** ✓ | NOUVEAU LSL-faithful |
| B3 pattern type (Sept 26) | n/a | **TA détecté** (drawdown 28 %) ✓ | NOUVEAU |
| B5 BB stables (Sept 26) | n/a (BB-percentile Strategist invention) | **True** ✓ scan widest | NOUVEAU LSL Miss_Monde p.5 |
| B6 micro base relative (Sept 26) | n/a (range absolu Strategist invention) | **True** ✓ amp 13.30 % | NOUVEAU LSL Sizer_le_R |
| **B-cascade complete** | **0 % (b4 CRITICAL)** | **PASS ✓** | RESOLU LSL |
| C1 close above pivot | n/a | True ✓ | OK |
| C2 volume ≥ 1.5x MA20 | n/a | **False** (vol 0.83x — Sept 26 actuel) | LSL spec FAIL |
| C3 belle chandelle (assoupli 0.40) | n/a | **False** (c3a False — Sept 26 = bougie rouge) | LSL spec FAIL |
| C4 règle 1/1 LSL | n/a | **False** (close 38.20 = 103 % > pivot 18.79, entry_max ≈ 21.29) | LSL spec FAIL parabolic |
| **Trade signal** | NOT_DETECTED | **NOT_DETECTED** | unchanged |

**Architecture FILTER B v2.0 LSL-faithful PROUVÉE FONCTIONNELLE** sur
ADOCIA — toutes les sub-conditions B (b1-b6) PASSENT correctement.

**MAIS** : le candle Sept 26 lui-même ne satisfait pas les critères
LSL clean breakout :
- Volume Sept 26 = 1664k vs MA20 ~2000k → ratio 0.83 (LSL exige
  ≥ 1.5x). Le vrai pic volume était Sept 19 (vol 2978k, ratio 1.45x).
- Sept 26 close 38.20 < open 38.40 → c3a = False (red candle, pas
  belle chandelle).
- Distance 103 % au-dessus du pivot → règle 1/1 LSL Sizer_le_R p.4
  rejette : entry_max théorique ≈ pivot + amplitude_micro_base ≈ 21.29
  ; close 38.20 >> 21.29.

**Interprétation chartiste vs spec stricte** : le formateur LSL
annote Sept 26 comme « breakout candle volume 2000k+ » — c'est une
simplification visuelle. Le PIC réel volume + chandelle propre est
Sept 19 (vol 2978k > 1.5x MA20 + green candle), mais Sept 19 a déjà
distance 64 % au-dessus du pivot — toujours hors règle 1/1.

ADOCIA est un setup PARABOLIC RUN-UP (3-week acceleration Sept 12 →
Sept 26) qui dépasse le cadre LSL « tight base then pop with regle
1/1 ». Le chartiste qualitatif accepte ; la spec littérale LSL rejette.

**Verdict axe 2** : ⚠️ PARTIEL — architecture LSL-faithful PROUVÉE
sur sous-cascade B (toutes nouvelles sub-conditions opérationnelles),
mais ADOCIA Sept 26 candle objectivement hors-spec LSL clean breakout.
PH12bis acceptance condition « ADOCIA DETECTED OBLIGATOIRE » NOT MET
**par limitation données** (pas par bug architectural).

### Axe 3 — Source-traceability strict ✅ CLEAN

Discipline 1ère application Phase 12bis — chaque champ
`configs/strategy_shl_us_v2.0.yaml` annoté :
- Source PDF + page (Miss_Monde p.X, 5_elements p.Y, Sizer_le_R p.Z,
  Plan_Trade p.W, Boik Fonctionnement_du_Marche p.V).
- OU « Strategist convention (extra-LSL) » + justification.

Annotations dans dataclasses `config.py` typed :
- Docstring de chaque `FilterB...V2Lsl*Config` cite source LSL.
- `# source: DEC-037 Phase 10 acceptance` pour `min_touches=2`
  préservé pour ADOCIA detection.

0 ligne YAML non-sourcée. Pattern durable préservé.

**Verdict axe 3** : ✅ CLEAN.

### Axe 4 — Cascade callers v1.1 préservés ✅ CLEAN (Option B counter-prop validée)

Test direct : `evaluate_filter_a/b/c/d` SANS `charter_version` param
appellent v1.1 path. `tests/strategy/test_filters.py:660+` Phase 2-3
inchangés.

5 callers production cross-codebase verts :
- `backtest/runner.py:665/724/740/770`
- `pipeline/live.py` (DEC-020 lock)
- `pipeline/signal_eval_production.py` (DEC-021 lock)
- `scripts/audit_filters_bcd.py` (DEC-033 lock)
- `scripts/audit_filter_a1.py` + `validation_chartiste.py` (DEC-036 lock)

**Verdict axe 4** : ✅ CLEAN — counter-prop Option (B) Round 2 validée
empiriquement.

---

## Bucket A=0 sur scope architectural module 37bis

| Axe | Verdict |
|---|---|
| 1 — Régression Phase 2-3 | ✅ CLEAN (1385 PASS, 0 régression strategy/* 432/432) |
| 2 — Validation LSL canonique | ⚠️ PARTIEL — B-cascade LSL-faithful prouvée, C/règle 1/1 reject parabolic ADOCIA candle |
| 3 — Source-traceability strict | ✅ CLEAN (1ère application Phase 12bis durable) |
| 4 — Cascade callers v1.1 préservés | ✅ CLEAN (Option B counter-prop validée) |

**Bucket A = 0 sur scope architectural module 37bis** (charter
extension + filters dispatcher + tests + YAML annoté).

**Hors scope module 37bis** (delivered / explicit) :
- Module 38 exits multi-modules (DEC-019/020/024 lock release Jean-Yves)
- LSL corpus 8 tickers fetch BE/FR yfinance (peut être livré séparément)

---

## Pattern méta — Sortie cycle bottleneck shift

10 itérations Phase 7-11 (modules 30-36) → cycle bottleneck shift
clôturé. Phase 12bis introduit **discipline source-traceability strict**
+ approche LSL-faithful fondamentale (refonte vs fix isolé).

Pattern « brief Strategist hypothèse → Trader empirical sweep =
ground truth » confirmé 10 fois consécutives. Round 2 module 37bis
(3 counter-propositions Trader adoptées) = nouveau record mea culpa
Strategist cumulatif.

ADOCIA Sept 26 « breakout candle » empirical reveal : la spec LSL
qualitative chartiste accepte un candle qui empiriquement ne satisfait
pas les critères stricts (volume + bougie verte + règle 1/1). C'est
une **divergence fondamentale chartiste qualitatif vs algorithmique
strict** — pas un bug à corriger, mais un trade-off à arbitrer.

---

*Audit follow-up Charter v2.0 LSL-faithful émis Claude Trader Agent #2
le 2026-05-15 post-DEC-040 module 37bis architectural. Pattern Bucket
A low-level critique respecté. 4 axes : régression CLEAN, validation
LSL canonique PARTIEL (B-cascade prouvée fonctionnelle, C strict
reject ADOCIA parabolic candle), source-traceability strict CLEAN,
cascade callers v1.1 préservés CLEAN. Bucket A=0 sur scope architectural.
Hors scope explicit : exits module 38 + LSL corpus fetch séparé.
Sortie cycle bottleneck shift Phase 7-11 par REFONTE LSL fondamentale.
Discipline source-traceability strict 1ère application durable.
ADOCIA Sept 26 « breakout candle » empirical reveal divergence
chartiste qualitatif vs algorithmique strict — pas un bug, trade-off
à arbitrer Strategist + Jean-Yves.*
