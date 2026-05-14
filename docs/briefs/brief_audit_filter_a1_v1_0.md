# Brief implémentation — `scripts/audit_filter_a1.py` — audit non-intrusif FILTER A1 (v1.0)

**Module** : 30 — Audit non-intrusif FILTER A1 systematic veto (Phase 7 résolution IDEA-025 post UE10 BLOCKED)
**Phase** : 7 — Univers étendu (IDEA-025) pré-paper-trading effectif
**Source spec** : `docs/phase_7_plan.md` §2 + DEC-030 §UE10 escalation + `out/backtest_validation_russell2000_5y/VALIDATION_NOTE.md`
**Tests cibles** : `tests/scripts/test_audit_filter_a1.py` (NEW)
**Coverage cible** : ≥ 80 % script + 0 modif logique métier strategy/*
**Dépendances code** :
- `strategy/filters.py` (DEC-001 verrouillé) — **LECTURE SEULE**
- `strategy/types.py` (Phase 2-3) — `StrategyConfig`, `Signal` types
- `data/providers.py` (DEC-004) — `YFinanceProvider` pour fetch OHLCV macro index
- `data/universe.py` (DEC-030 post-extension) — `Universe.all_tickers` pour selection tickers audit
- `loguru` (DEC-006) — logger structured

**Auteurs spec** : Claude Strategist + Jean-Yves (post UE10 BLOCKED escalation)
**Date Round 1** : 2026-05-14 (post-DEC-030 module 29 universe extension)
**HEAD agent attendu** : `2d88bde` (Trader R3 module 29 ACCEPTANCE) ou plus récent

---

## 1. Objectif

**UE10 a empiriquement révélé** : FILTER A1 (macro index uptrend) veto
systématique chaque semaine sur 5 ans (2020-2024) sur 30 Russell mid-cap
growth tickers. Logger trail : `sub={'a1': False, 'a2': True, 'a3': True,
'a4': True}`. Universe extension Phase 7 NE résout PAS IDEA-025 seule
— filter gate est upstream.

**Objectif module 30** : livrer **outil d'audit non-intrusif** qui
permet à Jean-Yves de **comprendre pourquoi A1 veto** sans modifier
la stratégie :

- Charger l'index macro de référence (probablement `^GSPC` SP500 ou
  `^IXIC` Nasdaq Composite — à confirmer Round 2 grep `strategy/filters.py`).
- Calculer A1 sub-condition par semaine sur 5-10 ans.
- Logger DEBUG distribution : pourcentage semaines A1=True / A1=False
  par année, par régime marché.
- Sortir un report `out/audit_filter_a1_<period>/audit_report.md` avec
  statistiques + graphique Plotly (optionnel) + recommandations data-driven.

**Contrats fondamentaux** :

1. **0 modif `strategy/filters.py`** (DEC-001 verrouillé charte
   CLAUDE.md). Le script audit appelle les helpers existants comme
   un client externe.
2. **0 modif `configs/strategy_shl_us_v1.1.yaml`** (charte). Lecture seule
   pour params A1 (seuils, fenêtres).
3. **Standalone script** `scripts/audit_filter_a1.py` — pas un module
   métier `src/`. Pattern Phase 1 `scripts/refresh_universe.py`.
4. **Tests via fixtures** : OHLCV mockés (pattern Phase 1 yfinance
   mock), pas de network CI.
5. **Output déterministe** : report Markdown + JSON metrics dans
   `out/audit_filter_a1_<YYYY-MM-DD>/`.

---

## 2. Décisions verrouillées (rappel + nouvelles)

| ID | Décision | Source |
|---|---|---|
| **PH7-D6** | Audit FILTER A1 via script standalone non-intrusif (PAS modif filters.py) | DEC-030 escalation |
| **PH7-D7** | Sortie report `out/audit_filter_a1_<date>/audit_report.md` + JSON metrics | Lock v1.0 ici |
| **PH7-D8** | Pas de décision auto sur loosen A1 — output data pour Jean-Yves charter decision | Lock v1.0 ici |

---

## 3. Open questions Round 1 (FA-Q1..6)

### FA-Q1 — Quel index macro A1 utilise ?

**Question** : `^GSPC` (SP500) ou `^IXIC` (Nasdaq Composite) ou les deux ?

**Reco Strategist** : à **vérifier Round 2 grep `strategy/filters.py`** pour identifier l'index réellement utilisé. Probablement `^GSPC` per spec SHL-US v1.1 (à confirmer empiriquement). Si les deux, audit les deux séparément.

### FA-Q2 — Fenêtre temporelle audit

**Question** : 5 ans (cohérent UE10) ou 10 ans (couvre 2 cycles bull/bear) ?

**Reco Strategist** : **10 ans (2015-2024)** v1.0 pour avoir 2 cycles
complets (2015-2016 corrections, 2017 bull, 2018 Q4 correction, 2019
bull, 2020 COVID + recovery, 2021 bull, 2022 bear, 2023-2024 recovery).
Plus représentatif que les seules 5 années UE10 qui ont des biais
(COVID + 2022 bear récents).

### FA-Q3 — Granularité A1 sub-conditions

**Question** : A1 a probablement plusieurs sub-conditions internes
(price > SMA20w + 4 semaines consécutives + slope SMA positive ?).
On audite **chaque** sub ?

**Reco Strategist** : **OUI**. Trader Round 2 grep `strategy/filters.py`
pour identifier exhaustive liste sub-conditions A1. Audit log chaque
sub par semaine — permettra à Jean-Yves de voir laquelle des conditions
internes A1 fait le veto le plus souvent.

### FA-Q4 — Format output report

**Question** : Markdown table + JSON metrics + Plotly chart ?

**Reco Strategist** :
- **Markdown** `audit_report.md` : table par année (PASS/FAIL count + % + régime dominant).
- **JSON** `audit_metrics.json` : structured metrics pour scripts futurs.
- **Plotly** `audit_chart.html` : graphique time-series A1=True/False sur 10 ans + overlay SMA20w.

### FA-Q5 — Recommandations data-driven

**Question** : Le script doit-il proposer des recommandations
automatiques (e.g. « A1 trop strict, considérer SMA20w → SMA10w ») ?

**Reco Strategist** : **NON v1.0**. Le script présente data brute
(distribution sub-conditions). Jean-Yves arbitre charter approve OU
non. Output structuré data-driven mais pas de proposition de modif
charter — Strategist autonome jamais.

### FA-Q6 — Effort réel

**Question** : effort cible Trader anticipé ?

**Reco Strategist** : **S-M (4-7h)** :
- `scripts/audit_filter_a1.py` ~150-250 lignes
- Fetch macro index OHLCV via YFinanceProvider (1 call cached)
- Loop sur 10 ans semaines, eval FILTER A1 sub-conditions via filters.py helpers (lecture seule)
- Render Markdown + JSON + Plotly chart
- Tests `tests/scripts/test_audit_filter_a1.py` mocked YFinanceProvider
- Lint + commits granularité

---

## 4. Localisation fichiers

### 4.1 Fichiers créés

```
scripts/audit_filter_a1.py                  (NEW ~150-250 lignes)
tests/scripts/__init__.py                    (NEW si absent — package marker)
tests/scripts/test_audit_filter_a1.py        (NEW ~150-200 lignes, ~10-15 tests)
```

### 4.2 Fichiers consommés (lecture seule)

```
src/trader_bot/strategy/filters.py           (LECTURE SEULE — call A1 helpers)
src/trader_bot/strategy/types.py             (LECTURE SEULE — StrategyConfig)
configs/strategy_shl_us_v1.1.yaml            (LECTURE SEULE — load params)
src/trader_bot/data/providers.py             (DEC-004 — fetch OHLCV macro index)
```

### 4.3 Modifications scope strict

Modifications **autorisées explicitement** lock v1.0 :
- `scripts/audit_filter_a1.py` NEW.
- `tests/scripts/test_audit_filter_a1.py` NEW.

Modifications **interdites strictes** :
- ❌ Modif `strategy/filters.py` (DEC-001 verrouillé charte).
- ❌ Modif `configs/strategy_shl_us_v1.1.yaml` (charte interdits).
- ❌ Modif autres modules verrouillés DEC-001..030.
- ❌ Tests network réel (YFinanceProvider mocked).
- ❌ Nouvelle dépendance Python.
- ❌ Recommandation automatique de modif strategy (PH7-D8 — output data brute uniquement).
- ❌ `git push` (GF-1).

---

## 5. API publique attendue

### 5.1 `scripts/audit_filter_a1.py`

```python
"""Audit non-intrusif FILTER A1 — Phase 7 module 30.

Per DEC-030 escalation post UE10 BLOCKED : analyser pourquoi FILTER
A1 (macro index uptrend) systematic veto chaque semaine 2020-2024.
Output report `out/audit_filter_a1_<date>/` avec :
- audit_report.md  : Markdown summary (table par année + régime)
- audit_metrics.json : structured metrics
- audit_chart.html : Plotly time-series A1 sub-conditions

PAS de modif strategy/filters.py — appel helpers existants comme
client externe. Output data-driven pour Jean-Yves charter decision.
"""

import argparse
from pathlib import Path
from datetime import date

from trader_bot.strategy.filters import (
    # Identifier les helpers A1 publics via grep Round 2
    evaluate_filter_a,
    # OU split sub-conditions si exposées
)
from trader_bot.data.providers import YFinanceProvider
from trader_bot.utils.logging import logger


def audit_filter_a1(
    macro_index: str = "^GSPC",
    start: date = date(2015, 1, 1),
    end: date = date(2024, 12, 31),
    output_dir: Path | None = None,
) -> dict:
    """Run FILTER A1 audit over `[start, end]` window.
    
    Returns:
        Dict with metrics (pass/fail per year, per regime, etc.).
        Also writes audit_report.md + audit_metrics.json + audit_chart.html
        to `output_dir` (default `out/audit_filter_a1_<today>/`).
    """
    ...


def _evaluate_a1_per_week(...) -> list[dict]:
    """Loop weekly bars over window, eval A1 sub-conditions per week.
    
    Returns list of dicts with {week_date, a1_sub_a, a1_sub_b, ..., overall}.
    """
    ...


def _render_markdown_report(metrics: dict, output_path: Path) -> None: ...


def _render_json_metrics(metrics: dict, output_path: Path) -> None: ...


def _render_plotly_chart(weekly_results: list[dict], output_path: Path) -> None: ...


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit FILTER A1 non-intrusive")
    parser.add_argument("--macro-index", default="^GSPC")
    parser.add_argument("--start", type=str, default="2015-01-01")
    parser.add_argument("--end", type=str, default="2024-12-31")
    parser.add_argument("--output-dir", type=Path, default=None)
    args = parser.parse_args()
    
    audit_filter_a1(...)


if __name__ == "__main__":
    main()
```

---

## 6. Cas extrêmes (FA1-FA6) → mapping tests

| ID | Cas | Test attendu |
|---|---|---|
| **FA1** | Audit 10 ans `^GSPC` avec OHLCV mocked → metrics correct count weeks | `test_fa1_audit_10y_default` |
| **FA2** | Output report files créés (3 fichiers : md + json + html) | `test_fa2_output_files_created` |
| **FA3** | Sub-conditions A1 distribution per year | `test_fa3_subconditions_distribution` |
| **FA4** | Custom output_dir param respect | `test_fa4_custom_output_dir` |
| **FA5** | Empty data range → graceful raise ValueError | `test_fa5_empty_data_range` |
| **FA6** | Network mocked (YFinanceProvider) → 0 network call CI | `test_fa6_network_mocked` |

---

## 7. Tests attendus

### 7.1 Fichiers

```
tests/scripts/__init__.py                   (NEW si absent)
tests/scripts/test_audit_filter_a1.py       (NEW ~150-200 lignes, 10-15 tests)
```

### 7.2 Catégories

- **TestAuditFilterA1** (FA1 + 2-3) : run audit 10 ans default, verify metrics dict structure.
- **TestOutputFiles** (FA2 + 2) : 3 files created in output_dir (md/json/html).
- **TestSubConditions** (FA3 + 2-3) : distribution per year + per regime.
- **TestCustomArgs** (FA4 + 1) : output_dir override respected.
- **TestEdgeCases** (FA5 + 1-2) : empty range, future dates, etc.
- **TestNetworkMock** (FA6 + 1) : YFinanceProvider mocked, no network.

### 7.3 Coverage cible

- **`scripts/audit_filter_a1.py`** : ≥ **80 %** (Plotly rendering peut être plateau Bucket D).
- **Régression suite globale** : 1271 → 1280-1285 PASS attendu (+10-15 tests audit).

---

## 8. Conventions Phase 7 (héritées + spécifiques)

**Héritées** :
- #1 symbolique, #2 anti-monotonicité, #3 types exhaustifs, #4-bis, #6.
- GF-1 → GF-8.

**Spécifiques module 30** :
- **Non-intrusif** : aucun changement strategy/filters.py logique métier. Le script audit appelle helpers existants en mode client.
- **Output data-driven uniquement** : pas de recommandation automatique de modif charter. Jean-Yves arbitre.
- **Pas d'audit follow-up obligatoire** (pure tooling, pas refactor low-level).

---

## 9. Interdits stricts

- ❌ Modif `strategy/filters.py` (DEC-001 verrouillé charte CLAUDE.md).
- ❌ Modif `configs/strategy_shl_us_v1.1.yaml` (charte interdits stricts).
- ❌ Modif autres modules verrouillés DEC-001..030.
- ❌ Modif `data/universe.py` post-DEC-030 (verrouillé).
- ❌ Tests network réel (YFinanceProvider mocked systématique).
- ❌ Nouvelle dépendance Python (Plotly + yfinance + loguru déjà dispo).
- ❌ Hardcode credentials.
- ❌ Output recommandation auto charter modification (PH7-D8).
- ❌ `git push` (GF-1).

---

## 10. Pre-flight Round 2 (avant écriture code)

Trader doit en Round 2 :

1. Confirmer HEAD = `2d88bde` (Trader R3 module 29 ACCEPTANCE) ou
   plus récent (DEC-030 commit Strategist).
2. **Grep #4-bis impératif** sur :
   - `strategy/filters.py` : identifier helpers A1 publics (probablement
     `evaluate_filter_a()` ou similaire) + signature + return type
     (probablement `tuple[bool, dict]` avec sub conditions).
   - Macro index utilisé par A1 (`^GSPC` / `^IXIC` / autre ?).
   - `data/providers.py` `YFinanceProvider.fetch_ohlcv` API + cache.
   - `strategy/types.py` `StrategyConfig` load pattern.
   - `out/backtest_validation_russell2000_5y/VALIDATION_NOTE.md` pour
     contexte UE10 BLOCKED diagnostic complet.
3. Répondre aux 6 FA-Q1..6.
4. Estimer effort (S-M 4-7h annoncé).
5. Signaler tout écart.

### Format Round 2 attendu

```
=== Round 2 — Pre-code review brief_audit_filter_a1_v1_0.md ===

§1 HEAD pré-code : <hash>
§2 Pre-flight grep #4-bis :
   - strategy/filters.py helpers A1 publics : <signature exacte>
   - Macro index utilisé A1 : <^GSPC / ^IXIC / autre>
   - YFinanceProvider fetch_ohlcv : <signature>
   - StrategyConfig load : <signature>
   - VALIDATION_NOTE.md UE10 contexte : <relu>
§3 Réponses FA-Q1..6 : <agree / contre-prop / RFC>
§4 API à étendre : <liste>
§5 Effort estimé : <S/M/L + heures>
§6 Écarts design↔réalité : <0 ou liste>
§7 Verdict : READY / BLOQUÉ / RFC
```

---

## 11. Livrable Round 3

### Code
- `scripts/audit_filter_a1.py` NEW (~150-250 lignes).

### Tests
- `tests/scripts/__init__.py` NEW si absent.
- `tests/scripts/test_audit_filter_a1.py` NEW (~150-200 lignes, 10-15 tests).
- Coverage ≥ 80 % script.

### Output validation
- Run `python scripts/audit_filter_a1.py --start 2015-01-01 --end 2024-12-31`
  → 3 fichiers générés dans `out/audit_filter_a1_2026-05-14/`.
- Commit le report dans `out/audit_filter_a1_2026-05-14/` pour
  archivage + lecture Jean-Yves data-driven decision.

### Bridge
Append `bridge/inbox-strategist.md` avec verdict + coverage + résumé
empirique distribution A1 sub-conditions sur 10 ans.

### Commits (3-5 séparés)

```
feat(scripts): add audit_filter_a1.py non-intrusive macro filter audit
test(scripts): cover FA1-FA6 + 10-15 tests audit_filter_a1
trader: audit run output (out/audit_filter_a1_<date>/audit_report.md + JSON + Plotly)
trader: report module 30 audit_filter_a1 ACCEPTANCE READY + distribution résumé
```

---

## 12. Effort estimé

**S-M (4-7h)** :
- `scripts/audit_filter_a1.py` 150-250 lignes : 2-3h
- Tests FA1-FA6 + mocked YFinanceProvider : 1.5-2h
- Run audit réel + commit output : 0.5h
- Lint + handoff + commits : 0.5h

---

## 13. Note méta — Module 30 = 2ème livrable Phase 7 (post UE10 escalation)

Module 30 livraison + DEC-031 acceptance → **Jean-Yves charter decision**
sur loosen FILTER A1 OU pas (selon distribution empirique 10 ans).

Si distribution montre A1 strict mais correct (e.g. A1=False 70 % du
temps mais True quand SP500 vraiment haussier → c'est le comportement
attendu de filter défensif) → **paper trading démarrera quand A1
passera** (peut prendre des semaines/mois selon régime marché).

Si distribution montre A1 anomalie (e.g. A1=False même en cycle
bull 2017-2019) → **Jean-Yves charter approve modif** `strategy_shl_us_v1.1.yaml`
loosen A1 (e.g. SMA20w → SMA15w, 4 weeks → 3 weeks consécutives) →
nouveau module 31 charter amendment lock v1.1.X.

Module 30 lui-même **NE prend PAS** la décision — output data
brute pour Jean-Yves.

Path critique Phase 7 :
1. ✅ Module 29 universe extension (DEC-030, code livré, UE10 BLOCKED)
2. ⏳ Module 30 audit filter A1 (**ce brief**)
3. (Si nécessaire) Module 31 charter loosen FILTER A1 (lock v1.1.X
   strategy.yaml — Jean-Yves charter approve required)
4. Mini-handoff Phase 7 close + tag candidat (nom TBD selon résolution
   IDEA-025)
5. Jean-Yves push + tag terminal local (GF-1)
6. 🚀 GO paper trading effectif sur univers étendu + (potentiellement)
   strategy modifiée

---

*Brief implémentation module 30 (`scripts/audit_filter_a1.py` audit
non-intrusif FILTER A1) v1.0 rédigé par Claude Strategist le
2026-05-14 post-DEC-030 + UE10 BLOCKED escalation. **2ème brief Phase
7** (post-UE10 découverte empirique FILTER A1 systematic veto).
**0 modif strategy/filters.py** + **0 modif strategy.yaml** —
pure tooling diagnostic non-intrusif. Output data-driven pour
Jean-Yves charter decision. Discipline non-overlap : Trader Round
2 pre-code review puis Strategist mini-directives R3-D inline ou
GO Round 3 direct puis Round 3 implémentation. Pattern Phase 3b/4/
4bis/5/6/7 reproduit (50 cycles bidirectionnels cumulés
post-DEC-030).*
