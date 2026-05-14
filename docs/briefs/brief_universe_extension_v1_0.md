# Brief implémentation — Univers étendu Russell 2000 + IBD 50 (v1.0)

**Module** : 29 — Universe extension multi-source (premier module Phase 7)
**Phase** : 7 — Univers étendu (IDEA-025) pré-paper-trading effectif
**Source spec** : `docs/phase_7_plan.md` §2 module 29 + IDEA-025 P2 + décision propriétaire Jean-Yves 2026-05-14
**Tests cibles** : `tests/data/test_universe.py` (existant, ext) + `tests/data/test_universe_russell2000.py` (NEW)
**Coverage cible** : ≥ 95 % `data/universe.py` post-refactor + tests Russell 2000 source dédiés
**Dépendances code** :
- `data/universe.py` (Phase 1 décision #1 — refactor multi-source accepté lock v1.0)
- `scripts/refresh_universe.py` (Phase 1 utility — extension Russell 2000)
- `configs/universe_sp500_nasdaq100.yaml` (existant, conservé)
- `requests` stdlib + mock (pattern yfinance Phase 1)

**Auteurs spec** : Claude Strategist + Jean-Yves (décision propriétaire univers extension)
**Date Round 1** : 2026-05-14 (post-Phase 6+ close)
**HEAD agent attendu** : `a2e28e6` (post launcher .bat) ou plus récent

---

## 1. Objectif

Élargir l'univers du bot de **SP500 + Nasdaq100 mega-caps** (décision
verrouillée #1 originale CLAUDE.md) à **SP500 + Nasdaq100 + Russell
2000** (+ optionnel IBD 50 manuel) pour résoudre **IDEA-025 P2** :
0 trade sur 5 ans backtest constaté `out/backtest_*/report.html`.

**Décision propriétaire Jean-Yves 2026-05-14** verrouille cet élargissement.
DEC-030 documentera l'amendement décision #1.

**Contrats fondamentaux** :

1. **Multi-source loader** : `data/universe.py` accepte une **liste**
   de sources YAML au lieu d'un seul fichier. Dedup par ticker.
2. **Nouvelle source Russell 2000** : iShares IWM holdings CSV
   download via `requests` (PH7-D3). Refresh mensuel via
   `scripts/refresh_universe.py`. Fallback hardcoded list si download
   échoue (pattern macro_calendar fallback).
3. **IBD 50 optionnel v1.0** : `configs/universe_ibd50.yaml` format
   manuel YAML (snapshot + tickers + freshness check similaire
   macro_calendar). PAS scrappé v1.0.
4. **Backward compat** : caller `load_universe_yaml(path)` actuel
   continue de fonctionner (single source). Nouvelle API
   `load_universe_multi(paths)` pour merge multi-source.
5. **0 modif `configs/strategy_shl_us_v1.1.yaml`** (charte CLAUDE.md
   interdits stricts) — nouveau fichier `configs/universe_combined.yaml`
   liste les sources actives.
6. **Tests network mockés** : pattern Phase 1 yfinance — `requests.get`
   mocké, JAMAIS de network dans CI.

---

## 2. Décisions verrouillées (rappel + nouvelles)

| ID | Décision | Source |
|---|---|---|
| **PH7-D1** | Univers v1.1 : SP500 + Nasdaq100 + Russell 2000 (amendement décision originale #1) | Jean-Yves 2026-05-14 |
| **PH7-D2** | IBD 50 optionnel v1.0 (manuel YAML, scraping reporté) | Lock v1.0 ici |
| **PH7-D3** | Source Russell 2000 : iShares IWM CSV download + fallback hardcoded | Lock v1.0 ici |
| **PH7-D4** | Merge multi-source via `configs/universe_combined.yaml` (PAS modif strategy.yaml) | Lock v1.0 ici |

---

## 3. Open questions Round 1 (UE-Q1..8)

### UE-Q1 — URL iShares IWM stable ?

**Question** : l'URL iShares IWM CSV est-elle stable / maintenue ?

**Reco Strategist** : **vérifier Round 2 par fetch test manuel**.
L'URL fournie dans phase_7_plan.md §3.1 est typique iShares mais peut
changer. Trader Round 2 doit confirmer accessibilité + format CSV
exact (skip lines, colonnes). Si URL change, fallback list manuelle.

### UE-Q2 — Fallback Russell 2000 si download échoue

**Question** : si iShares download timeout ou format change, comment
dégrader gracieusement ?

**Reco Strategist** : **fallback hardcoded list** dans
`scripts/refresh_universe.py` (~50-100 tickers Russell 2000 phares
mid-cap growth, e.g. `ANET, DKNG, RH, OLLI, SMAR, etc.`). Logger
WARN. Pattern cohérent macro_calendar fallback hardcoded FOMC dates.

### UE-Q3 — Dedup logic multi-source

**Question** : si ticker présent dans 2 sources (e.g. NVDA dans
Nasdaq100 ET potentiellement Russell 2000 sur date X), quelle source
gagne ?

**Reco Strategist** : **dedup par ticker symbol uppercase**, première
source gagnante (ordre liste `universe_combined.yaml`). Logger
DEBUG si conflit. Pas de logique métier sur duplicates v1.0.

### UE-Q4 — Refresh frequency Russell 2000

**Question** : refresh mensuel suffit ? hebdo ? quotidien ?

**Reco Strategist** : **mensuel** v1.0 (Russell 2000 rebalance annuel
juin, churn faible mois à mois). Refresh manuel via cron Jean-Yves
ou ajout scheduler.yaml entry Phase 8+ si désiré.

### UE-Q5 — Validation downloaded universe (sanity check)

**Question** : comment vérifier qu'un download iShares n'est pas
corrompu ?

**Reco Strategist** : **min/max tickers count check** (e.g.
`1500 ≤ count ≤ 2200` pour Russell 2000 nominal ~2000). Si hors
bornes → logger ERROR + reject (garder ancienne liste). Pattern
robuste pour API drift.

### UE-Q6 — Univers combined config schema

**Question** : format `configs/universe_combined.yaml` ?

**Reco Strategist** :
```yaml
# configs/universe_combined.yaml
version: "1.0"
last_update_at: "2026-05-14T10:00:00+00:00"
sources:
  - name: sp500_nasdaq100
    file: universe_sp500_nasdaq100.yaml
    priority: 1
  - name: russell2000
    file: universe_russell2000.yaml
    priority: 2
  - name: ibd50
    file: universe_ibd50.yaml
    priority: 3
    optional: true   # si fichier manquant, skip silencieux
```

### UE-Q7 — Strategy.yaml référence univers

**Question** : `configs/strategy_shl_us_v1.1.yaml` doit-il référencer
`universe_combined.yaml` ou la décision est ailleurs (pipeline_live ?) ?

**Reco Strategist** : à vérifier Round 2 grep — où le caller appelle
`load_universe_yaml(...)` ? Probablement dans
`scripts/run_backtest_demo.py` + `pipeline/live.py` (DEC-020). Si
appel hardcoded path, le caller passera `universe_combined.yaml`
explicitement (no modif strategy.yaml).

### UE-Q8 — Effort réel + scope ajusté

**Question** : effort cible Trader anticipé ?

**Reco Strategist** : **M-L 8-15h** :
- Refactor `data/universe.py` multi-source : 2-3h
- `scripts/refresh_universe.py` extension Russell 2000 + fallback : 2-3h
- `configs/universe_russell2000.yaml` + `universe_combined.yaml` + (opt) `universe_ibd50.yaml` : 0.5h
- Tests `tests/data/test_universe_russell2000.py` NEW + ext universe : 2-4h
- Backtest re-run validation (genre 5 ans Russell 2000 univers étendu)
  pour vérifier que la stratégie génère maintenant des trades : 1-2h
- Lint + mypy + commits : 0.5-1h

---

## 4. Localisation fichiers

### 4.1 Fichiers créés

```
configs/universe_russell2000.yaml            (NEW, ~2000 tickers refresh-friendly)
configs/universe_combined.yaml                (NEW, ~20 lignes — merge sources)
configs/universe_ibd50.yaml                   (NEW optionnel ~50 tickers manuel)
tests/data/test_universe_russell2000.py       (NEW ~150-200 lignes, ~10-15 tests)
out/backtest_validation_russell2000_5y/       (généré post-implémentation pour valider stratégie)
```

### 4.2 Fichiers modifiés

```
src/trader_bot/data/universe.py               (REFACTOR multi-source ~80-120 lignes ajout)
scripts/refresh_universe.py                    (EXTENSION Russell 2000 source ~50-80 lignes ajout)
tests/data/test_universe.py                    (EXTENSION ~30-50 lignes tests multi-source)
```

### 4.3 Modifications scope strict

Modifications **autorisées explicitement** lock v1.0 Phase 7 :
- `data/universe.py` refactor multi-source (Phase 1 décision #1
  amendée par Jean-Yves 2026-05-14).
- `scripts/refresh_universe.py` extension Russell 2000.
- `configs/universe_*.yaml` (univers extension only, PAS strategy.yaml).
- `tests/data/test_universe*` extension + NEW.

Modifications **interdites strictes** :
- ❌ Modif `configs/strategy_shl_us_v1.1.yaml` (charte CLAUDE.md).
- ❌ Modif `strategy/*` modules (filtres, score, pivot — décisions
  verrouillées Phase 2-3).
- ❌ Modif `pipeline/live.py` DEC-020 sauf si besoin avéré (caller
  passe universe_combined.yaml param).
- ❌ Modif autres modules verrouillés DEC-001..029.
- ❌ Tests qui font network reel (`requests.get` mocké systématique).
- ❌ Nouvelle dépendance Python (requests déjà dispo via yfinance/
  ib_insync transitive).
- ❌ `git push` (GF-1).

---

## 5. API publique attendue

### 5.1 `data/universe.py` extension

```python
# Existant (préservé backward compat)
def load_universe_yaml(path: Path) -> UniverseSnapshot:
    """Load single universe YAML (DEC-001 Phase 1 compat)."""
    ...

# NEW
def load_universe_multi(combined_path: Path) -> UniverseSnapshot:
    """Load multi-source universe via configs/universe_combined.yaml.
    
    Per Phase 7 PH7-D4 : merge sources avec dedup ticker symbol
    uppercase, première source gagnante.
    
    Args:
        combined_path: chemin vers universe_combined.yaml
    
    Returns:
        UniverseSnapshot mergé (ordered list tickers + metadata).
    
    Raises:
        FileNotFoundError: source non-optionnelle manquante.
        ValueError: validation count out-of-bounds (PH7-D5 sanity).
    """
    ...

# Helper privé
def _merge_sources(sources: list[UniverseSnapshot]) -> UniverseSnapshot:
    """Dedup par ticker uppercase, première source gagnante."""
    ...
```

### 5.2 `scripts/refresh_universe.py` extension

```python
# Extension argparse
parser.add_argument(
    "--source",
    choices=["sp500", "nasdaq100", "russell2000", "all"],
    default="all",
)

# Nouvelle fonction
def refresh_russell2000_from_ishares(...) -> list[str]:
    """Download iShares IWM holdings CSV, parse tickers, validate
    count bounds (1500-2200 PH7-D5)."""
    ...

# Fallback hardcoded
_RUSSELL_2000_FALLBACK_TICKERS = [
    "ANET", "DKNG", "RH", "OLLI", "SMAR", ...  # ~50-100 phares
]
```

---

## 6. Cas extrêmes (UE1-UE10) → mapping tests

| ID | Cas | Test attendu |
|---|---|---|
| **UE1** | Russell 2000 download success → parse CSV → ~2000 tickers | `test_ue1_russell2000_download_parse` |
| **UE2** | Russell 2000 download timeout → fallback hardcoded | `test_ue2_russell2000_fallback_timeout` |
| **UE3** | Russell 2000 download corrupted (count out-of-bounds) → reject + WARN | `test_ue3_russell2000_count_bounds` |
| **UE4** | Dedup ticker présent dans 2 sources → première gagnante | `test_ue4_multi_source_dedup` |
| **UE5** | `universe_combined.yaml` source optionnelle manquante → skip silencieux | `test_ue5_optional_source_missing` |
| **UE6** | `universe_combined.yaml` source obligatoire manquante → FileNotFoundError | `test_ue6_required_source_missing` |
| **UE7** | Backward compat `load_universe_yaml` (single source) inchangé | `test_ue7_backward_compat_single_source` |
| **UE8** | IBD 50 manuel YAML format snapshot + tickers + freshness | `test_ue8_ibd50_manual_yaml_format` |
| **UE9** | Univers combined merge SP500 + Nasdaq100 + Russell 2000 → ~2500-2200 tickers cumul dedup | `test_ue9_combined_merge_count` |
| **UE10** | Backtest 5 ans sur univers étendu génère trades > 0 (validation IDEA-025) | `test_ue10_backtest_validation_trades_generated` |

---

## 7. Tests attendus

### 7.1 Fichiers

```
tests/data/test_universe_russell2000.py   (NEW ~150-200 lignes, 10-15 tests)
tests/data/test_universe.py                (EXT 30-50 lignes — tests multi-source)
```

### 7.2 Catégories

- **TestRussell2000Download** (UE1-UE3 + 2-3) : success / timeout / count
  bounds via `requests` mock.
- **TestMultiSourceMerge** (UE4-UE6 + 2-3) : dedup logic + optional
  source + required missing.
- **TestBackwardCompat** (UE7 + 1) : single source loader inchangé.
- **TestIBD50Manual** (UE8 + 1-2) : format YAML manuel + freshness.
- **TestBacktestValidation** (UE10 + 1) : ré-exécution backtest 5 ans
  sur univers étendu → trades > 0 (validation IDEA-025 résolue).

### 7.3 Coverage cible

- **`data/universe.py`** : ≥ **95 %** combined post-refactor.
- **`scripts/refresh_universe.py`** : ≥ **80 %** (network mocked).
- **Régression suite globale** : 1244 → 1260+ PASS attendu
  (+10-15 tests univers).

### 7.4 Pas d'audit follow-up obligatoire

Pas un refactor low-level concurrency. Validation backtest UE10 sert
de smoke test global IDEA-025 résolu.

---

## 8. Conventions Phase 7 (héritées + spécifiques)

**Héritées** :
- #1 symbolique factories, #2 anti-monotonicité, #3 types exhaustifs,
  #4-bis bidirectionnel grep authoritative, #6 coverage report par
  fichier au handoff.
- GF-1 → GF-8.
- Pattern « pure compute + I/O = ≥95 % » Phase 1 (data/universe.py
  preserve 95 % cible).

**Spécifiques Phase 7** :
- **Décision propriétaire univers étendu** (Jean-Yves 2026-05-14)
  amend décision verrouillée #1 CLAUDE.md. DEC-030 acceptance Trader
  Round 3 documentera l'amendement.
- **Network test fixtures** : `requests.get` mocké systématique
  (pattern Phase 1 yfinance). JAMAIS de network dans CI.
- **Validation IDEA-025 empirique** : test UE10 backtest 5 ans univers
  étendu → trades > 0 (smoke test stratégie sur univers correct).

---

## 9. Interdits stricts

- ❌ Modif `configs/strategy_shl_us_v1.1.yaml` (charte CLAUDE.md).
- ❌ Modif `strategy/{filters,score,pivot}.py` (verrouillés Phase 2-3).
- ❌ Modif `pipeline/live.py` DEC-020 (sauf si grep révèle caller
  hardcoded à modifier — alors lock v1.1 à demander).
- ❌ Modif autres modules verrouillés DEC-001..029.
- ❌ Tests network réel (requests.get mocked).
- ❌ Nouvelle dépendance Python (`requests` déjà transitive).
- ❌ Hardcode credentials / API keys.
- ❌ `git push` (GF-1).

---

## 10. Pre-flight Round 2 (avant écriture code)

Trader doit en Round 2 :

1. Confirmer HEAD = `a2e28e6` (post launcher .bat) ou plus récent.
2. **Grep #4-bis impératif** sur :
   - `data/universe.py` API actuelle (signatures, types `UniverseSnapshot`).
   - `scripts/refresh_universe.py` structure actuelle (argparse, helpers).
   - Callers de `load_universe_yaml` (probablement `scripts/run_backtest_demo.py` + `pipeline/live.py` DEC-020). Si pipeline/live.py hardcoded sans param → lock v1.1 nécessaire (signaler).
   - iShares IWM CSV URL accessibilité (manual fetch test) + format.
   - `requests` import path Python venv (déjà dispo via transitive ?).
3. Répondre aux 8 UE-Q1..8.
4. Estimer effort (M-L 8-15h annoncé).
5. Signaler tout écart.

### Format Round 2 attendu

```
=== Round 2 — Pre-code review brief_universe_extension_v1_0.md ===

§1 HEAD pré-code : <hash>
§2 Pre-flight grep #4-bis :
   - data/universe.py API : <vérifié>
   - scripts/refresh_universe.py structure : <vérifié>
   - Callers load_universe_yaml : <liste exhaustive>
   - iShares IWM CSV URL accessibilité + format : <test manual>
   - requests stdlib import : <vérifié dispo>
§3 Réponses UE-Q1..8 : <agree / contre-prop / RFC>
§4 API à modifier : <liste fichiers>
§5 Effort estimé : <S/M/L + heures>
§6 Écarts design↔réalité : <0 ou liste, incl. potentiellement pipeline/live caller>
§7 Verdict : READY / BLOQUÉ / RFC
```

---

## 11. Livrable Round 3

### Code
- `src/trader_bot/data/universe.py` REFACTOR multi-source.
- `src/trader_bot/scripts/refresh_universe.py` EXTENSION Russell 2000.
- `configs/universe_russell2000.yaml` NEW (généré refresh).
- `configs/universe_combined.yaml` NEW.
- `configs/universe_ibd50.yaml` NEW (optionnel manuel, stub vide).

### Tests
- `tests/data/test_universe_russell2000.py` NEW.
- `tests/data/test_universe.py` EXT.
- Coverage ≥ 95 % combined data/universe + 80 % refresh_universe.

### Validation backtest IDEA-025
- Re-run `scripts/run_backtest_demo.py --tickers <combined>` 5 ans →
  rapport `out/backtest_validation_russell2000_5y/report.html`
  doit afficher **trades > 0** (smoke test stratégie sur univers
  correct).

### Bridge
Append `bridge/inbox-strategist.md` avec verdict + coverage.

### Commits (5-7 séparés)

```
feat(data): refactor universe.py multi-source loader + dedup
feat(scripts): extend refresh_universe.py with Russell 2000 source
feat(configs): add universe_russell2000.yaml + universe_combined.yaml + universe_ibd50.yaml stub
test(data): cover UE1-UE10 + 10-15 tests universe extension
trader: backtest 5y validation IDEA-025 trades > 0 (out/backtest_validation_russell2000_5y)
trader: report module 29 universe extension ACCEPTANCE READY
```

---

## 12. Effort estimé

**M-L (8-15h)** détail §3 UE-Q8.

---

## 13. Note méta — Module 29 = premier module Phase 7

Module 29 livraison + DEC-030 acceptance (qui documente l'amendement
décision #1 CLAUDE.md univers étendu) → GO module 30 validation
chartiste (Jean-Yves fournit 10-20 tickers + brief + cycle).

Path critique Phase 7 :
1. ⏳ Module 29 universe extension (**ce brief**)
2. Module 30 validation chartiste (S-M 4-8h, Jean-Yves fournit tickers)
3. (Optionnel) module 31 daily_summary post-DEC-031
4. Mini-handoff Phase 7 close + tag candidat `v1.4.0-phase-7-universe-extended`
5. Jean-Yves push + tag terminal local PowerShell (GF-1)
6. 🚀 GO paper trading effectif sur univers étendu + stratégie validée chartiste

---

*Brief implémentation module 29 (universe extension Russell 2000 +
IBD 50 optionnel) v1.0 rédigé par Claude Strategist le 2026-05-14
post-Phase 6+ close. **Premier brief Phase 7.** Amendement décision
verrouillée #1 CLAUDE.md par décision propriétaire Jean-Yves
2026-05-14. Discipline non-overlap : Trader Round 2 pre-code review
puis Strategist mini-directives R3-D inline ou GO Round 3 direct
puis Round 3 implémentation + validation backtest IDEA-025 résolu.
Pattern Phase 3b/4/4bis/5/6 reproduit (48 cycles bidirectionnels
cumulés).*
