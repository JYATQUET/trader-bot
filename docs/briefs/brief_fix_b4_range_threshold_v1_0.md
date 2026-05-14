# Brief module 36 — Fix b4a range threshold YAML extract + empirical adjust v1.0

**Phase** : 11 N+2
**Module** : 36 (`strategy/filters.py:466` + `configs/strategy_shl_us_v1.1.yaml:82-84`)
**Auteur** : Claude Strategist
**Date** : 2026-05-14
**Statut** : Round 1 brief posé — attente Trader Agent #2 Round 2 pre-code review

---

## §1. Contexte

Post-DEC-038 PARTIAL ACCEPTANCE module 35 (b2/b4 slicing fix livré, transformation empirique massive b3 +260% / d3 +377% / C +260% sur SP500 148×39 2024) **B_overall STILL 0%** car `_evaluate_b4` b4a check utilise hardcoded magic number `0.03` :

```python
# strategy/filters.py:466
b4a = (range_5d / mean_price_5d) <= 0.03
```

**Math empirique post-DEC-038** : `0.158 × 0.063 × 0.652 × 0.033 = 0.022 %` théorique trades → b4 0.033 = bottleneck collectif AND.

Trader Agent #2 Round 3 module 35 a identifié b4a 0.03 comme **9ème bottleneck shift Phase 7-11**, et également comme **violation CLAUDE.md « Pas de magic numbers »** documentée.

**Jean-Yves explicit charter approval écrit** : « go b » 2026-05-14 — 3ème fix code DEC-001 lock v1.1.X (Phase 10 pivot callers + YAML, Phase 11 b2/b4 slicing, **Phase 11 N+2 b4a threshold YAML**).

---

## §2. Mission

**Objectif** : extraire `0.03` hardcoded → YAML param `filter_b_pattern.b4_tight_micro_base.b4a_range_pct` (pattern Phase 10 module 34 v1.1) + ajuster empiriquement `0.03 → 0.10` (basé observation real-world 5-15 % pre-breakout daily ranges).

**Scope strict** :
1. Modif `strategy/filters.py:466` lecture YAML param
2. Modif `configs/strategy_shl_us_v1.1.yaml:82-84` ajout numeric threshold
3. Refactor caller(s) `_evaluate_b4` passage param (pattern Phase 10 callers drift)
4. Re-run `scripts/validation_chartiste.py` 4 tickers canoniques
5. Audit follow-up Trilogy 4 axes
6. 0 modif slicing logic (DEC-038 conservé intégralement)
7. **b4b distance check (3 %) inchangé** — sémantiquement légitime « near pivot » check

**Hors scope** :
- Aucune modif sémantique b2 / b3 / b4b
- Pas de refactor architectural strategy/filters.py
- Pas de modif `evaluate_filter_b` callers structure (juste param passage)

---

## §3. FX-Q questions

**FX-Q1** : `b4a_range_pct: 0.10` est-il le bon default empirique ?
- Observation Trader Round 3 : pre-breakout daily ranges réels 5-15 %
- Hypothèse : 0.10 = milieu range, capture majorité tight-base setups sans laxisme
- **Alternative à confirmer Trader** : sweep empirique 0.05 / 0.08 / 0.10 / 0.12 / 0.15 sur 4 tickers canoniques (ANET 2024 / NVDA 2023 / CROX 2023 / AVGO 2024) → choisir valeur minimale qui détecte ≥3/4 tickers
- **Default brief** : 0.10. Trader libre proposer alternative basée sweep empirique.

**FX-Q2** : Le param doit-il vivre dans `B4Config` typed dataclass (pattern Phase 10 `B3CleanPivotConfig`) ou dans `FilterBPatternConfig` flat ?
- **Default brief** : nouvelle typed config `B4TightMicroBaseConfig` cohérent pattern Phase 10
- Champs : `b4a_range_pct: float = 0.10`, `b4b_distance_pct: float = 0.03`
- Trader grep authoritative final.

**FX-Q3** : `_evaluate_b4` signature change : passage du param via caller ?
- **Default brief** : ajouter `config: B4TightMicroBaseConfig` param (pattern Phase 10 callers refactor)
- Callers identifiés à confirmer Trader grep : `evaluate_filter_b` (filters.py), tests existants, scripts (validation_chartiste, audit_filters_bcd, runner)

**FX-Q4** : Nouveau tests requis ?
- **Default brief** :
  - 1 test FB6 `b4a_range_pct` configurable (param injection)
  - 1 test FB7 default 0.10 + 1 test FB8 strict 0.03 legacy backward compat documenté
  - Régression Phase 2-3 verts (0 modif fixtures attendue)

**FX-Q5** : Re-run validation chartiste obligatoire ?
- **OUI** : 4 tickers canoniques minimum
  - ANET 2024 (FILTER A macro veto Yen carry, NOT_DETECTED prévisible — by-design correct)
  - NVDA 2023 (b4 bottleneck pré-fix module 36 — test décisif)
  - CROX 2023 (b4 bottleneck pré-fix — test décisif)
  - AVGO 2024 (b4 bottleneck pré-fix — test décisif)
- **Condition DEC-039 FULL ACCEPTANCE** : ≥1 ticker canonique DETECTED hors veto macro
- **Si STILL 0 trades sur 4 tickers post-fix** : escalation Jean-Yves path (γ) big picture review obligatoire

**FX-Q6** : Effort estimé S 2-3h confirmable ?
- Pattern Phase 10 module 34 v1.1 reproduit (YAML extract + callers refactor)
- Scope minimal vs module 34 v1.1 (1 param vs 4 callers)
- **Default brief** : S 2-3h confirmable.

---

## §4. Conditions acceptance DEC-039 (stricte)

1. **Tests regression Phase 2-3 verts** (0 régression strategy.* — 417/417 maintenu)
2. **YAML extract clean** : 0 hardcoded `0.03` restant scope b4a (b4b distance 3% conservé)
3. **Re-run validation chartiste 4 tickers** :
   - ANET 2024 (NOT_DETECTED ok dû macro veto Yen carry — by-design)
   - **≥1 ticker NVDA 2023 / CROX 2023 / AVGO 2024 DETECTED** → FULL ACCEPTANCE
   - Si 0 trades 4 tickers → PARTIAL + escalation Jean-Yves path (γ)
4. **Audit follow-up Trilogy CLEAN** (Bucket A/B/C/D)
5. **Coverage maintenu** strategy/filters.py 100%
6. **Ruff + mypy clean**

---

## §5. Effort estimé

**S 2-3h** :
- Implémentation YAML + filters.py + callers : 1h
- Tests FB6/FB7/FB8 : 30 min
- Re-run validation chartiste 4 tickers + audit Trilogy : 1h
- Handoff + commit : 30 min

---

## §6. Workflow Round 2 attendu

1. **Grep authoritative** :
   - `_evaluate_b4` callers (`evaluate_filter_b` + tests + scripts)
   - Hardcoded `0.03` instances (b4a vs b4b discrimination)
   - `StrategyConfig` extension pattern Phase 10 `B3CleanPivotConfig`
2. **6 FX-Q AGREE/RFC strict**
3. **Sweep empirique optionnel** : test valeurs 0.05/0.08/0.10/0.12/0.15 sur 4 tickers AVANT validation default 0.10 (recommandé pour FX-Q1 fact-based)
4. **Verdict READY / RFC / BLOQUÉ + commit hash worktree**

---

## §7. Rappels

- **GF-1** : no push sans Jean-Yves — commits worktree only
- **GF-8 #4-bis** : grep authoritative + empirical sweep ground truth (9ème confirmation Phase 6+/7/8/9/10/11)
- **Charter lock v1.1.X** : `strategy/filters.py:466` + `configs/strategy_shl_us_v1.1.yaml:82-84` lock par « go b » 2026-05-14, modification autorisée scope brief uniquement
- **Pattern Phase 10 reproduit** : YAML extract + callers refactor (pas modif sémantique slicing)
- **Méta-pattern** : si 4 tickers STILL 0 trades post-fix → escalation path (γ) obligatoire

---

## §8. Méta-contexte

**9ème bottleneck shift consécutif** Phase 7-11. Pattern devient structurel — possible signal strategy SHL-US v1.1 accumulation magic numbers non-paramétrés YAML (problème paramétrage code, pas dérive stratégique).

**Test décisif** module 36 : si ≥1 ticker canonique DETECTED hors veto macro → fix sémantique + YAML param prouvés empiriquement → DEC-039 FULL ACCEPTANCE + GO paper trading + tag `v1.4.0`. Si STILL 0 trades → preuve forte γ big picture review (strategy structurellement trop selective, paper trading 0-2 trades/an réaliste).

---

*Brief émis par Claude Strategist le 2026-05-14 post-DEC-038 PARTIAL + Jean-Yves explicit charter approval écrit « go b » (option β retenue). 3ème fix code DEC-001 lock v1.1.X Phase 11 N+2. Pattern Phase 10 module 34 v1.1 reproduit (YAML extract + callers refactor).*
