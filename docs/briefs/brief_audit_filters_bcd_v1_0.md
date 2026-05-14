# Brief implémentation — `scripts/audit_filters_bcd.py` audit non-intrusif B/C/D (v1.0)

**Module** : 32 — Audit non-intrusif filtres B/C/D collective intersection (premier module Phase 8 résolution IDEA-032)
**Phase** : 8 — Audit filtres B/C/D collective intersection
**Source spec** : `docs/phase_8_plan.md` + DEC-032 bottleneck shift empirique + `out/backtest_validation_2024_universe_combined/VALIDATION_NOTE.md`
**Tests cibles** : `tests/scripts/test_audit_filters_bcd.py` (NEW)
**Coverage cible** : ≥ 80 % script + 0 modif logique métier strategy/*
**Dépendances code** :
- `strategy/filters.py` (DEC-001 verrouillé) — **LECTURE SEULE** (helpers FILTER B + C + D)
- `strategy/types.py` (Phase 2-3) — `StrategyConfig`, `Signal`, dataclasses
- `data/providers.py` (DEC-004) — `YFinanceProvider` lecture cache parquet (pas de re-fetch)
- `data/universe.py` (DEC-030) — `Universe.all_tickers` priority order
- `loguru` (DEC-006) — logger structured

**Auteurs spec** : Claude Strategist + Jean-Yves (confirmation « GO brief module 32 » 2026-05-14)
**Date Round 1** : 2026-05-14 (post-DEC-032 bottleneck shift)
**HEAD agent attendu** : `6a9a060` (Strategist DEC-032) ou plus récent

---

## 1. Objectif

Discriminer empiriquement entre **4 hypothèses possibles** expliquant le **0 trade absolu** sur 5772 (ticker, week) opportunités module 31 validation 2024 :

| # | Hypothèse | Comment l'audit la détecte |
|---|---|---|
| A | Stratégie ultra-défensive collective (charter strict by-design correct) | Distribution éparpillée sur sub-conditions B/C/D, aucune ne veto >90 % seule mais l'AND collectif ne converge jamais |
| **B** | **Bug subtil dans un filtre downstream** (B3 pivot weekly, B4 micro base, C breakout candle) | 1 sub-condition spécifique veto >95 % du temps → suspect #1 → debug |
| **C** | **Stub earnings ne bypass pas FILTER D2** | D2 earnings veto >95 % du temps (logique inverse — stub `date(2099)` devrait laisser passer mais ne le fait pas) |
| **D** | **Pivot detection issue IDEA-002** order-dependent | B3 pivot weekly veto >95 % du temps (aucun pivot valide détecté) |

**Mission** : `scripts/audit_filters_bcd.py` sweep 5772 (ticker, week) tuples → eval B/C/D **sub-conditions séparées** → aggregate distribution per sub-condition → identifier **suspect #1** (sub-condition qui veto le plus).

**Contrats fondamentaux** :

1. **0 modif `strategy/filters.py`** (DEC-001 verrouillé charte). Le script audit appelle les helpers existants comme client externe.
2. **0 modif `configs/strategy_shl_us_v1.1.yaml`** (charte). Lecture seule des params strategy.
3. **Réutilisation cache OHLCV module 31** : tickers déjà fetched dans `cache/` parquet (148 SP500 × 2023-2024). **PAS de re-fetch yfinance** — cache hit garantit pas de rate-limit + reproductibilité exacte.
4. **Standalone script** `scripts/audit_filters_bcd.py` — pas un module métier `src/`. Pattern Phase 7 `scripts/audit_filter_a1.py`.
5. **Tests via cache parquet local** (pas de network).
6. **Output déterministe** : `out/audit_filters_bcd_<YYYY-MM-DD>/` Markdown report + JSON metrics + Plotly bar chart per sub-condition.
7. **Output data-driven uniquement** (PH7-D8 héritage). Pas de recommandation auto charter modif.

---

## 2. Décisions verrouillées (rappel + nouvelles)

| ID | Décision | Source |
|---|---|---|
| **PH8-D1** | Audit B/C/D non-intrusif (PAS modif filters.py ni strategy.yaml) | IDEA-032 héritage |
| **PH8-D2** | Réutilisation cache OHLCV module 31 (148 SP500 × 2023-2024) | Lock v1.0 ici |
| **PH8-D3** | Output data brute pour Jean-Yves charter decision | PH7-D8 héritage |

---

## 3. Open questions Round 1 (BCD-Q1..8)

### BCD-Q1 — Helpers B/C/D publics dans `strategy/filters.py` ?

**Question** : `evaluate_filter_b` / `evaluate_filter_c` / `evaluate_filter_d` existent-ils avec API similaire à `evaluate_filter_a` (DEC-001) ? Ou faut-il appeler `evaluate_signal` complet et extraire les sub-results ?

**Reco Strategist** : à **vérifier Round 2 grep** `strategy/filters.py`. Si helpers séparés existent → réutilisation directe (cohérent module 30 audit A). Sinon → appeler le pipeline filter complet et extraire `FilterResult.details` per filter step.

### BCD-Q2 — Sub-conditions exhaustives B/C/D ?

**Question** : Liste exhaustive des sub-conditions B/C/D selon spec SHL-US v1.1 ?

**Reco Strategist** : à **identifier Round 2 grep** exhaustive. Per brief CLAUDE.md / strategy_shl_us_v1.1.yaml :

**FILTER B (consolidation / pivot)** :
- B1 : consolidation duration weeks
- B2 : consolidation tightness range %
- B3 : weekly pivot detection (≥5 weeks touches — IDEA-002 sensitive)
- B4 : daily micro base

**FILTER C (breakout entry)** :
- C1 : breakout candle quality
- C2 : volume surge
- C3 : entry/stop range computation
- (autres si exposées dans filters.py)

**FILTER D (defensive checks)** :
- D1 : no climax run
- D2 : earnings clean (FAIL-CLOSED Q3)
- D3 : macro calendar fresh
- D4 : liquidity threshold
- D5 : price threshold
- D6 : no recent gap
- (autres si exposées)

Trader Round 2 grep authoritative dans `filters.py` + `strategy_shl_us_v1.1.yaml` pour extraire la liste **exhaustive** sub-conditions exposées via `FilterResult.details`.

### BCD-Q3 — Sweep set : 5772 tuples ou échantillon ?

**Question** : Sweep tous 5772 (ticker, week) tuples ou échantillon stratifié ?

**Reco Strategist** : **Tous les 5772 tuples v1.0**. Sweep complet permet identification précise distribution sub-conditions. Effort calcul rapide via cache (pas de network). Si Round 2 révèle effort prohibitif, fallback échantillon 1000 stratifié.

### BCD-Q4 — Tuples ticker-week eligibles

**Question** : Quels tuples (ticker, week) inclure dans sweep ?

**Reco Strategist** : **Tuples où FILTER A passe** (75 % weeks 2024 × 148 tickers ≈ 4329 tuples au lieu de 5772). Filter A non-passing weeks ne sont pas pertinents pour audit B/C/D (FILTER A veto en amont). Identifier les ~39 macro-open weeks 2024 via lecture cache `^GSPC` + `^IXIC` + appel `evaluate_filter_a` pour chaque week → ne sweep que les A-passing weeks pour B/C/D.

### BCD-Q5 — Format output report

**Question** : Markdown + JSON + Plotly per sub-condition ?

**Reco Strategist** :
- **`audit_report.md`** : Markdown table per sub-condition (pass rate %, top 10 tickers passing/failing).
- **`audit_metrics.json`** : structured per (sub_condition, year_month) pass rate + suspect ranking.
- **`audit_chart.html`** : Plotly bar chart per sub-condition pass rate global + per regime (BULL/BEAR/CHOPPY si métadonnée disponible).

### BCD-Q6 — Suspect #1 identification

**Question** : Comment identifier le suspect #1 (sub-condition qui veto le plus) ?

**Reco Strategist** : **Sub-condition avec lowest pass rate** sur les A-passing tuples. Si >1 sub-condition tied <5 % pass rate → suspects #1, #2, #3 listés. Logique de seuils :
- Pass rate <5 % → **CRITICAL** (vraisemblablement hypothèse B/C/D selon nature)
- Pass rate 5-20 % → SUSPECT (à investiguer mais peut-être normal pour ce setup)
- Pass rate 20-50 % → NORMAL (typique défense partielle)
- Pass rate >50 % → PASSING (pas le bottleneck)

### BCD-Q7 — Stub earnings investigation

**Question** : Comment vérifier que stub `date(2099, 1, 1)` bypass effectivement FILTER D2 ?

**Reco Strategist** : **Test ciblé dans l'audit** :
- Eval FILTER D2 sur 1 ticker (e.g. AAPL) × 1 semaine arbitraire avec stub earnings → result expected « D2 passing ».
- Si D2 **fails** malgré stub → hypothèse C confirmée (stub ne fonctionne pas comme prévu).
- Rapport audit doit avoir une section dédiée **« Earnings stub bypass smoke test »**.

### BCD-Q8 — Effort réel + scope ajusté

**Question** : effort cible Trader anticipé ?

**Reco Strategist** : **S-M (4-5h)** grâce cache reuse :
- Script ~250-350 lignes : 2-3h
- Tests fixtures (cache parquet simulé) : 1-1.5h
- Run audit réel + commit output + lint : 0.5h
- (Bonus : analyse Strategist post-output peut prendre 30 min de plus côté Strategist mais hors scope Trader)

---

## 4. Localisation fichiers

### 4.1 Fichiers créés

```
scripts/audit_filters_bcd.py                  (NEW ~250-350 lignes)
tests/scripts/test_audit_filters_bcd.py        (NEW ~150-200 lignes, ~10-15 tests)
```

### 4.2 Fichiers consommés (lecture seule)

```
src/trader_bot/strategy/filters.py             (LECTURE SEULE — helpers B/C/D)
src/trader_bot/strategy/types.py               (LECTURE SEULE — types)
src/trader_bot/strategy/pivot.py               (LECTURE SEULE — pivot detector)
configs/strategy_shl_us_v1.1.yaml              (LECTURE SEULE — params)
cache/ohlcv/                                    (LECTURE SEULE — parquet module 31)
out/backtest_validation_2024_universe_combined/ (LECTURE SEULE — metadata 148 tickers)
```

### 4.3 Modifications scope strict

Modifications **autorisées explicitement** lock v1.0 :
- `scripts/audit_filters_bcd.py` NEW.
- `tests/scripts/test_audit_filters_bcd.py` NEW.

Modifications **interdites strictes** :
- ❌ Modif `strategy/filters.py` (DEC-001 verrouillé charte).
- ❌ Modif `strategy/pivot.py` (DEC-003 verrouillé).
- ❌ Modif `configs/strategy_shl_us_v1.1.yaml` (charte interdits stricts).
- ❌ Modif autres modules verrouillés DEC-001..032.
- ❌ Modif `data/universe.py` post-DEC-030.
- ❌ Tests network réel (cache parquet local exclusivement).
- ❌ Re-fetch yfinance pendant audit (PH8-D2 cache reuse obligatoire).
- ❌ Nouvelle dépendance Python.
- ❌ Hardcode credentials.
- ❌ Output recommandation auto charter modification (PH7-D8 héritage).
- ❌ `git push` (GF-1).

---

## 5. API publique attendue

### 5.1 `scripts/audit_filters_bcd.py`

```python
"""Audit non-intrusif filtres B/C/D — Phase 8 module 32.

Per DEC-032 bottleneck shift empirique : 0 trade sur 5772 (ticker,
week) opportunités module 31 validation 2024 → cause racine
intersection B ∧ C ∧ D collective. Module 32 audit sweep ces tuples
+ eval sub-conditions B/C/D séparément → suspect #1 identification.

Output report `out/audit_filters_bcd_<date>/` :
- audit_report.md   : Markdown per sub-condition pass rate
- audit_metrics.json: structured metrics + suspect ranking
- audit_chart.html  : Plotly bar chart per sub-condition

PAS de modif strategy/filters.py — appel helpers existants comme
client externe. Output data-driven (PH7-D8) pour Jean-Yves charter
decision post-DEC-033.
"""

import argparse
from pathlib import Path
from datetime import date

from trader_bot.strategy.filters import (
    # À identifier via grep Round 2 :
    # evaluate_filter_a / evaluate_filter_b / evaluate_filter_c / evaluate_filter_d
    # OU evaluate_signal complet
)
from trader_bot.data.providers import YFinanceProvider
from trader_bot.data.universe import Universe, load_universe_yaml
from trader_bot.utils.logging import logger


def audit_filters_bcd(
    universe_path: Path = Path("configs/universe_combined.yaml"),
    max_tickers: int = 150,
    year: int = 2024,
    output_dir: Path | None = None,
    cache_dir: Path = Path("cache/ohlcv"),
) -> dict:
    """Run B/C/D audit on tuples where FILTER A passes.
    
    Per BCD-Q4 : sweep only tuples (ticker, week) where FILTER A
    passes (~75% weeks 2024). For each tuple, eval B + C + D
    sub-conditions separately → aggregate distribution per
    sub-condition → identify suspect #1.
    
    Per BCD-Q7 : runs a dedicated « earnings stub bypass smoke
    test » section in the audit report.
    
    Returns:
        Dict with metrics (per_sub_condition_pass_rate, suspect_ranking,
        earnings_stub_smoke_test_result, ...).
    """
    ...


def _sweep_a_passing_tuples(...) -> list[tuple[str, date]]:
    """Identify (ticker, week) tuples where FILTER A passes.
    
    Returns list of tuples for B/C/D sweep.
    """
    ...


def _evaluate_bcd_per_tuple(
    ticker: str,
    week: date,
    ohlcv_cache: ...,
    config: ...,
) -> dict:
    """Eval B + C + D sub-conditions on (ticker, week) tuple.
    
    Returns dict with each sub-condition pass/fail + diagnostic
    details.
    """
    ...


def _earnings_stub_smoke_test(...) -> dict:
    """Verify stub date(2099, 1, 1) actually bypasses FILTER D2.
    
    Per BCD-Q7 : critical test to discriminate hypothèse C.
    """
    ...


def _render_markdown_report(metrics: dict, output_path: Path) -> None: ...
def _render_json_metrics(metrics: dict, output_path: Path) -> None: ...
def _render_plotly_chart(metrics: dict, output_path: Path) -> None: ...


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit FILTERS B/C/D non-intrusive")
    parser.add_argument("--universe-yaml", type=Path,
                        default=Path("configs/universe_combined.yaml"))
    parser.add_argument("--max-tickers", type=int, default=150)
    parser.add_argument("--year", type=int, default=2024)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--cache-dir", type=Path, default=Path("cache/ohlcv"))
    args = parser.parse_args()
    
    audit_filters_bcd(...)


if __name__ == "__main__":
    main()
```

---

## 6. Cas extrêmes (BCD1-BCD8) → mapping tests

| ID | Cas | Test attendu |
|---|---|---|
| **BCD1** | Sweep 148 SP500 × 39 A-passing weeks 2024 → distribution per sub-condition | `test_bcd1_sweep_distribution` |
| **BCD2** | Cache OHLCV reuse (mocked parquet) — pas de network call | `test_bcd2_cache_reuse_no_network` |
| **BCD3** | Suspect #1 identification (sub-condition lowest pass rate <5 %) | `test_bcd3_suspect_identification` |
| **BCD4** | Earnings stub bypass smoke test (BCD-Q7) | `test_bcd4_earnings_stub_smoke_test` |
| **BCD5** | Output report files créés (md + json + html) | `test_bcd5_output_files_created` |
| **BCD6** | Empty A-passing tuples → graceful no-op | `test_bcd6_empty_a_passing_tuples` |
| **BCD7** | Custom output_dir respect | `test_bcd7_custom_output_dir` |
| **BCD8** | Ticker without cache → skip + WARN log | `test_bcd8_ticker_no_cache_skip` |

---

## 7. Tests attendus

### 7.1 Fichiers

```
tests/scripts/test_audit_filters_bcd.py        (NEW ~150-200 lignes, 10-15 tests)
```

### 7.2 Catégories

- **TestSweepDistribution** (BCD1 + 2-3) : sweep tuples eval per sub-condition correct.
- **TestCacheReuse** (BCD2 + 1) : parquet cache mocked, 0 network call.
- **TestSuspectIdentification** (BCD3 + 2) : lowest pass rate → suspect #1.
- **TestEarningsStubSmoke** (BCD4 + 1-2) : stub bypass verification.
- **TestOutputFiles** (BCD5 + 1) : 3 files created.
- **TestEdgeCases** (BCD6-BCD8 + 2-3) : empty tuples / custom output / cache miss.

### 7.3 Coverage cible

- **`scripts/audit_filters_bcd.py`** : ≥ **80 %** (Plotly rendering peut être plateau Bucket D).
- **Régression suite globale** : 1292 → 1300-1305 PASS attendu (+10-15 tests).

### 7.4 Pas d'audit follow-up obligatoire

Pas un refactor low-level concurrency. Pure tooling diagnostic. La
sortie audit elle-même est la « validation » empirique.

---

## 8. Conventions Phase 8 (héritées + spécifiques)

**Héritées** :
- #1 symbolique, #2 anti-monotonicité, #3 types exhaustifs,
  #4-bis, #6.
- GF-1 → GF-8.
- Pattern « pure compute ≥ 80 % » 20ème confirmation cible.

**Spécifiques module 32** :
- **Non-intrusif** : aucun changement strategy/filters.py logique métier.
- **Cache reuse efficiency** : PH8-D2 — pas de network call audit.
- **Earnings stub smoke test dédié** : BCD-Q7 critique pour hypothèse C.

---

## 9. Interdits stricts

- ❌ Modif `strategy/filters.py` (DEC-001 verrouillé charte CLAUDE.md).
- ❌ Modif `strategy/pivot.py` / `score.py` (Phase 2-3 verrouillés).
- ❌ Modif `configs/strategy_shl_us_v1.1.yaml` (charte interdits stricts).
- ❌ Modif autres modules verrouillés DEC-001..032.
- ❌ Tests network réel (cache parquet local exclusivement).
- ❌ Re-fetch yfinance (PH8-D2 cache reuse obligatoire).
- ❌ Nouvelle dépendance Python.
- ❌ Output recommandation auto charter modification.
- ❌ `git push` (GF-1).

---

## 10. Pre-flight Round 2 (avant écriture code)

Trader doit en Round 2 :

1. Confirmer HEAD = `6a9a060` (Strategist DEC-032) ou plus récent.
2. **Grep #4-bis impératif** sur :
   - `strategy/filters.py` : identifier helpers publics B/C/D
     (séparés ou pipeline complet ?). Signature + return type avec
     sub-conditions dict/details.
   - **Liste exhaustive sub-conditions B/C/D** exposées via
     FilterResult.details (cf BCD-Q2).
   - `strategy/pivot.py` `evaluate_pivot_detector()` API stable (IDEA-002 warnings tracked).
   - `data/providers.py` `YFinanceProvider` cache parquet read API.
   - `cache/ohlcv/` parquet files actuellement présents (validate
     148 SP500 × 2023-2024 fetched module 31).
   - `out/backtest_validation_2024_universe_combined/metadata.json` pour récupérer la liste exacte 148 tickers fetched.
   - `out/backtest_validation_2024_universe_combined/VALIDATION_NOTE.md` contexte UE10 + diagnostic 3-layer.
3. Répondre aux 8 BCD-Q1..8.
4. Estimer effort (S-M 4-5h annoncé).
5. Signaler tout écart.

### Format Round 2 attendu

```
=== Round 2 — Pre-code review brief_audit_filters_bcd_v1_0.md ===

§1 HEAD pré-code : <hash>
§2 Pre-flight grep #4-bis :
   - filters.py helpers B/C/D publics : <signature + return>
   - Sub-conditions B/C/D exhaustive list : <liste>
   - pivot.py detector API : <vérifié>
   - YFinanceProvider cache read : <signature>
   - cache/ohlcv/ parquet files présents : <list 148 tickers OU partiel>
   - VALIDATION_NOTE.md UE10 relu : <contexte>
§3 Réponses BCD-Q1..8 : <agree / contre-prop / RFC>
§4 API à étendre : <liste>
§5 Effort estimé : <S/M/L + heures>
§6 Écarts design↔réalité : <0 ou liste>
§7 Verdict : READY / BLOQUÉ / RFC
```

---

## 11. Livrable Round 3

### Code
- `scripts/audit_filters_bcd.py` NEW (~250-350 lignes).

### Tests
- `tests/scripts/test_audit_filters_bcd.py` NEW (~150-200 lignes, 10-15 tests).
- Coverage ≥ 80 % script.

### Output validation
- Run `python scripts/audit_filters_bcd.py --year 2024` →
  3 fichiers générés dans `out/audit_filters_bcd_2026-05-14/`.
- Commit le report dans `out/audit_filters_bcd_2026-05-14/` pour
  archivage + lecture Jean-Yves data-driven decision.

### Bridge
Append `bridge/inbox-strategist.md` avec verdict + coverage + **résumé
empirique distribution sub-conditions + suspect #1 identifié**.

### Commits (3-5 séparés)

```
feat(scripts): add audit_filters_bcd.py non-intrusive B/C/D audit
test(scripts): cover BCD1-BCD8 + 10-15 tests audit_filters_bcd
trader: audit run output (out/audit_filters_bcd_<date>/audit_report.md + JSON + Plotly)
trader: report module 32 audit_filters_bcd ACCEPTANCE READY + distribution résumé + suspect #1
```

---

## 12. Effort estimé

**S-M (4-5h)** détail :
- `scripts/audit_filters_bcd.py` 250-350 lignes : 2-3h
- Tests BCD1-BCD8 + cache mocked : 1-1.5h
- Run audit réel + commit output : 0.5h
- Lint + handoff + commits : 0.5h

---

## 13. Note méta — Module 32 = premier module Phase 8

Module 32 livraison + DEC-033 acceptance → **Jean-Yves arbitrage**
selon hypothèse révélée :

- **Hypothèse C confirmée** (earnings stub) → fix immédiat 1-2h
  Trader (charter respecté car bug).
- **Hypothèse D confirmée** (pivot detection IDEA-002) → fix pivot
  detector (charter respecté car bug).
- **Hypothèse B confirmée** (autre bug downstream) → fix bug (charter
  respecté).
- **Hypothèse A confirmée** (charter ultra-défensif by-design) →
  décision Jean-Yves : (i) charter amendment lock v1.1.X loosen B/C/D
  ciblé OU (ii) accepter défense informed + paper trading conservateur.

Path Phase 8 close + tag candidat `v1.4.0-phase-8-bcd-audited` post-DEC-033 + (éventuellement) module 33/34 fix.

Russell 2000 ciblé backtest 2024 (~1h post-fix si applicable) avant
mini-handoff Phase 8 close final.

---

*Brief implémentation module 32 (`scripts/audit_filters_bcd.py` audit
non-intrusif B/C/D collective intersection) v1.0 rédigé par Claude
Strategist le 2026-05-14 post-DEC-032 + confirmation Jean-Yves « GO
brief module 32 ». **Premier brief Phase 8**. Pattern symétrique
module 30 audit A appliqué B/C/D downstream. Réutilisation cache
OHLCV module 31 (PH8-D2 efficient). Discriminate empiriquement 4
hypothèses (A/B/C/D) pour comprendre pourquoi 0 trade absolu sur
5772 tuples module 31. Pattern Phase 3b/4/4bis/5/6/7/8 reproduit
(53 cycles bidirectionnels cumulés).*
