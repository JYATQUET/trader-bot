# Brief module 37 — Sweep paramétrique multi-filtre v1.0

**Phase** : 12 N+1
**Module** : 37 (`scripts/sweep_params_multi_filter.py` NEW — non-intrusif read-only)
**Auteur** : Claude Strategist
**Date** : 2026-05-14
**Statut** : Round 1 brief posé — attente Trader Agent #2 Round 2 pre-code review

---

## §1. Contexte

Post-DEC-039 ARCHITECTURAL ACCEPTANCE module 36 (b4 YAML extract) + Trader Round 2 sweep empirique 2 niveaux décisifs (24/24 runs 0 signals + b4 désactivé STILL 0 signals → bottleneck shifte b2 + c3).

**10 itérations bottleneck shift Phase 7-11 cumulées** → pattern « fix isolé » terminé.

**Jean-Yves explicit charter approval écrit** : « ok pour recommandation » 2026-05-14 — option (b) Phase 12 γ retenue : **sweep paramétrique multi-filtre fact-based AVANT décision charter amendment v1.2**.

Combo Strategist : (b) sweep paramétrique → si calibration empirique cohérente identifiée → DEC-040 charter amendment v1.2 paramètres assouplis → (d) GO paper trading 6-8 semaines IBKR.

---

## §2. Mission

**Objectif** : produire matrice empirique fact-based identifiant **≥1 calibration paramétrique cohérente Minervini textbook** où strategy SHL-US v1.1 détecte ≥1 ticker canonique sur 4 (ANET 2024 / NVDA 2023 / CROX 2023 / AVGO 2024).

**Méthode** : sweep paramétrique multi-filtre non-intrusif (pattern Phase 7+ `audit_filter_a1` + `audit_filters_bcd` reproduit) — **0 modif strategy/filters.py ni configs/strategy_shl_us_v1.1.yaml**.

**Out-of-scope** :
- Modification code strategy (lock DEC-001 v1.1.X préservé intégral)
- Modification YAML defaults
- Re-implémentation logique filters (réutilisation `evaluate_filter_a/b/c/d` helpers existants)
- Audit Trilogy 4 axes (script non-intrusif comme module 30/32)
- Charter amendment v1.2 décision (décision propriétaire post-Round 3)

---

## §3. Filtres + magic numbers identifiés sweep

Magic numbers actuels `configs/strategy_shl_us_v1.1.yaml` à sweep (filtres documentés bottleneck shift Phase 7-11) :

| Filtre | Param | Default actuel | Range sweep | Justification |
|---|---|---|---|---|
| **b2b** weekly tightness | `multiplier` (filters.py hardcoded 1.02) | 1.02 | [1.02, 1.05, 1.10, 1.20, 1.50] | Bottleneck Trader Round 2 (NVDA/ANET) |
| **b4a** range 5d | `b4a_range_pct` | 0.10 (post-DEC-039) | [0.03, 0.05, 0.10, 0.15, 0.20] | Module 36 sweep prouvé insuffisant isolé |
| **c1b** distance pivot | `(close - pivot) / pivot >= 0.005` | 0.005 | [0.005, 0.010, 0.020, 0.050] | Possible bottleneck cascade C |
| **c1c** close position | `(close - low) / (high - low) >= 0.70` | 0.70 | [0.50, 0.60, 0.70, 0.80] | Possible bottleneck cascade C |
| **c3b** body/range | `body / total_range >= 0.60` | 0.60 | [0.40, 0.50, 0.60, 0.70] | Bottleneck Trader Round 2 (CROX) |
| **c3c** body/mean_body_20d | `body >= 1.2 * mean_body_20d` | 1.2 | [0.8, 1.0, 1.2, 1.5] | Possible bottleneck cascade C |

**6 paramètres × 4-5 valeurs = 30 configurations × 4 tickers = 120 runs**.

**Approche sweep** : OAT (One-At-a-Time) baseline + bivariate sweep prioritaires (b2b × b4a, c3b × c3c) si OAT insuffisant.

---

## §4. FB-Q questions

**FB-Q1** : Scope filtres sweep correct (6 params identifiés §3) ou subset prioritaire ?
- **Default brief** : 6 params § 3 (couvre 100 % bottleneck shifts Phase 7-11)
- **Alternative simpler** : 4 params prioritaires (b2b multiplier + b4a_range + c3b + c3c) si Trader grep révèle c1b/c1c non-bloquants empiriquement

**FB-Q2** : Granularité tickers test (4 canoniques OU + SP500 cohérence validation) ?
- **Default brief** : 4 canoniques Minervini (ANET 2024 + NVDA 2023 + CROX 2023 + AVGO 2024) baseline + **SP500 148×2024 cohérence validation** (vérifier non-explosion faux positifs)
- **Critère cohérence SP500** : ≤5 % signals SP500 par calibration (vs strategy actuelle 0 % → cible empirique 0.5-3 %)

**FB-Q3** : Format output matrice ?
- **Default brief** :
  - JSON détaillé `out/sweep_params_multi_filter_2026-05-14/sweep_results.json` (toutes runs)
  - Markdown summary `docs/audits/sweep_params_multi_filter.md` (calibrations cohérentes top-5)
  - **Recommandation YAML targets** : top calibration cohérente (≥1 ticker canonique DETECTED + ≤3 % faux positifs SP500)

**FB-Q4** : Critère « calibration cohérente Minervini textbook » ?
- **Default brief** : ≥1 ticker canonique DETECTED hors macro veto (ANET 2024 exclu macro veto Yen carry) + ≤3 % faux positifs SP500 2024
- **Métriques output** :
  - Per-calibration : count_canonique_detected (0-4) + count_sp500_signals (sur 148×52 weeks)
  - Per-calibration : false_positive_rate = sp500_signals / 7696 (148 × 52)
  - **Calibration cohérente** : count_canonique_detected ≥ 1 AND false_positive_rate ≤ 0.03

**FB-Q5** : Réutilisation helpers existants ?
- **Default brief** : OUI — `evaluate_filter_a/b/c/d` (`scripts/audit_filters_bcd.py` Phase 8) + fetch yfinance `scripts/validation_chartiste.py` (Phase 9)
- Implémentation : injection params override dans dataclasses YAML (ne touche pas `configs/strategy_shl_us_v1.1.yaml` réel)

**FB-Q6** : Effort estimé M-L 5-10h confirmable ?
- **Default brief** : M-L 5-10h
- Pattern Phase 7-8 modules 30/32 reproduit (script audit non-intrusif)
- 120 runs × ~2-3s/run = ~5-10 min cumul (cache OHLCV existant Phase 8)

---

## §5. Conditions acceptance DEC-040 (sweep-only, pas charter amendment)

1. **Script `scripts/sweep_params_multi_filter.py` livré** (non-intrusif, 0 modif strategy/filters.py ni configs/strategy_shl_us_v1.1.yaml)
2. **Coverage script ≥ 85 %** (pattern Phase 7+ audit modules)
3. **Matrice empirique exhaustive** : 6 params × 4-5 valeurs × 4 tickers canoniques + SP500 148×2024 cohérence validation
4. **JSON détaillé + Markdown summary** livrés `out/` + `docs/audits/`
5. **Identification calibration cohérente** : ≥1 candidate ou conclusion empirique « aucune calibration cohérente identifiée » (preuve forte option d)
6. **Recommandation YAML targets** (top 1-3 candidatures) OU recommandation Strategist+Jean-Yves option (d) direct si 0 candidate
7. **Pas d'audit Trilogy obligatoire** (script non-intrusif Phase 7-8 pattern)
8. **Tests Trader minimaux** : ≥5 tests fonctionnels (param injection, sweep loop, output JSON/MD, edge case)
9. **Ruff + mypy clean**

---

## §6. Effort estimé

**M-L 5-10h** :
- Implémentation script sweep + param injection : 2-3h
- Run 120 configs × 4 tickers + 30 configs × SP500 cohérence : ~30 min
- Tests fonctionnels : 1-2h
- Output JSON + Markdown summary + analyse : 1-2h
- Handoff + commit : 30 min

---

## §7. Workflow Round 2 attendu

1. **Grep authoritative** :
   - Magic numbers strategy/filters.py b2b multiplier, c1b, c1c, c3b, c3c thresholds
   - `evaluate_filter_a/b/c/d` helpers réutilisables (Phase 8 audit_filters_bcd)
   - `fetch_yfinance` helpers (Phase 9 validation_chartiste)
   - StrategyConfig override pattern dataclass replace
2. **6 FB-Q AGREE/RFC strict**
3. **Sweep design empirique pré-emptif optionnel** : preview 5-10 calibrations défavorables avant Round 3 pour identifier ranges trop laxistes (e.g. b4a > 0.30 = faux positifs explosion)
4. **Verdict READY / RFC / BLOQUÉ + commit hash worktree**

---

## §8. Rappels

- **GF-1** : no push sans Jean-Yves — commits worktree only
- **GF-8 #4-bis** : grep authoritative + empirical sweep ground truth (10ème confirmation potentielle Phase 6-12)
- **Pas de modif strategy/filters.py ni configs YAML** : sweep override via dataclass replace (in-memory uniquement)
- **Pattern Phase 7-8 reproduit** : script audit non-intrusif (modules 30 audit_filter_a1, 32 audit_filters_bcd, 32-bis Russell)
- **Charter lock v1.1.X préservé intégral** : aucune modification code/YAML par module 37
- **Décision charter amendment v1.2** = post-Round 3 module 37 + arbitrage propriétaire Jean-Yves+Strategist sur matrice empirique

---

## §9. Méta-contexte Phase 12 γ

Module 37 = **dernier diagnostic empirique fact-based** avant décision propriétaire structurelle Jean-Yves sur strategy charter v1.1 → v1.2 (paramètres assouplis) OU statu quo + (d) GO paper trading ultra-selective.

**Si matrice révèle ≥1 calibration cohérente** → DEC-040 mandate charter amendment v1.2 → module 38 brief amend YAML (S-M 3-5h Trader) → tag `v1.5.0-phase-12-charter-v1.2-amended` → GO paper trading.

**Si matrice révèle 0 calibration cohérente** → preuve forte option (d) → tag `v1.4.0-phase-11-architectural-fixes` direct → GO paper trading 6-8 semaines IBKR attente réaliste 0-2 trades/an.

**Pas de 11ème bottleneck shift** quoi qu'il arrive — décision binaire arbitrage propriétaire post-module 37.

---

*Brief émis par Claude Strategist le 2026-05-14 post-DEC-039 ARCHITECTURAL ACCEPTANCE + Jean-Yves explicit charter approval écrit « ok pour recommandation » (option b combo (b) → (d) retenue). Pattern Phase 7-8 modules 30/32 reproduit (script audit non-intrusif). Module 37 = sortie cycle « bottleneck shift » par diagnostic empirique multi-filtre fact-based.*
