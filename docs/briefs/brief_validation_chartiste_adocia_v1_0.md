# Brief implémentation — Validation chartiste ADOCIA septembre 2014 (v1.0)

**Module** : 33 — Validation chartiste empirique single-ticker (premier module Phase 9)
**Phase** : 9 — Validation chartiste + ouverture EURONEXT
**Source spec** : `docs/phase_9_plan.md` + chart formation Jean-Yves 2026-05-14 + 5 investigations stats préalables (modules 29-32-bis)
**Tests cibles** : `tests/scripts/test_validation_chartiste.py` (NEW)
**Coverage cible** : ≥ 80 % script (héritage pattern audit non-intrusif)
**Dépendances code** :
- `strategy/filters.py` (DEC-001 verrouillé) — **LECTURE SEULE** helpers B/C/D + A
- `strategy/types.py` — `StrategyConfig`, `FilterResult`, types
- `data/providers.py` (DEC-004) — `YFinanceProvider` fetch ADOCIA.PA
- `strategy/pivot.py` (DEC-003) — pivot detector lecture seule
- `loguru` (DEC-006) — logger structured

**Auteurs spec** : Claude Strategist + Jean-Yves (proposition validation chartiste 2026-05-14)
**Date Round 1** : 2026-05-14 (post-DEC-034 Phase 8 close conditionnel)
**HEAD agent attendu** : `266c091` (Strategist DEC-034) ou plus récent

---

## 1. Objectif

**Tester empiriquement** que la stratégie SHL-US v1.1 détecte un setup
chartiste **textbook validé** : ADOCIA.PA (Euronext Paris) breakout
septembre 2014, cas-test référence formation chartiste.

**Setup chartiste annoté** (chart Jean-Yves) :
- Point 1 (févr. 2014) : spike volume → formation pivot ~18-20€.
- Point 1bis (avril-juin 2014) : consolidation latérale ≥ 5 mois sous pivot.
- Point 2 (sept. 2014) : triangle ascendant + base micro tight.
- Point 3 (fin sept. 2014) : **breakout candle volume 2000k+** (3-4× moyen).

**Décision charter critique** :
- **Si bot détecte trade signal** sur le breakout → 5 audits stats préalables biaisés par périodes/univers défavorables, stratégie OK → tag Phase 9 close + paper trading.
- **Si bot NE détecte PAS** → **bug confirmé** sur une sub-condition spécifique → debug Phase 9+ ou charter amendment ciblé Jean-Yves.

**Contrats fondamentaux** :

1. **0 modif `strategy/filters.py`** (DEC-001 charte). Le script appelle helpers existants.
2. **0 modif `configs/strategy_shl_us_v1.1.yaml`** (charte). Test avec charter immuable.
3. **Indices macros US par défaut** (PH9-D2) — `^GSPC` + `^IXIC` + `^VIX`. 2014 US bull + EU bull corrélés → FILTER A passera probablement.
4. **Single-ticker mode** : ADOCIA.PA seul (vs multi-ticker audit module 32).
5. **Earnings stub permissive** `date(2099, 1, 1)` cohérent module 32 BCD-Q7.
6. **Output diagnostic clair** : trade détecté week-by-week OU sub-condition bloquante identifiée.

---

## 2. Décisions verrouillées (rappel + nouvelles)

| ID | Décision | Source |
|---|---|---|
| **PH9-D1** | Validation chartiste empirique = 6ème investigation décisive | Phase 9 plan |
| **PH9-D2** | Indices macros US par défaut (2014 corrélation US/EU) | Phase 9 plan |
| **PH9-D3** | Output diagnostic clair trade détecté OU sub-condition bloquante | Phase 9 plan |
| **DEC-035** (bundle) | Amendement décision #1 CLAUDE.md : + EURONEXT Paris (3ème amendement) | Décision propriétaire Jean-Yves 2026-05-14 |

---

## 3. Open questions Round 1 (VC-Q1..6)

### VC-Q1 — Architecture script

**Question** : Nouveau script `scripts/validation_chartiste.py` OU extension `audit_filters_bcd.py` single-ticker mode ?

**Reco Strategist** : **Extension `audit_filters_bcd.py`** avec flag `--ticker ADOC.PA`. Pattern cohérent (réutilisation). Si extension trop intrusive → nouveau script dédié.

### VC-Q2 — Ticker yfinance ADOCIA

**Question** : Ticker exact yfinance pour ADOCIA Euronext Paris ?

**Reco Strategist** : **`ADOC.PA`** (Euronext suffix `.PA` standard yfinance). À vérifier Round 2 par fetch test (sample 1 week récent).

### VC-Q3 — Fenêtre temporelle audit

**Question** : Quelle fenêtre exacte pour capturer le setup formation ?

**Reco Strategist** : **2013-01-01 → 2014-12-31** (~1 an warmup pour SMA20w + 1 an signaux 2014). Focus diagnostic semaines **août-octobre 2014** (~12 weeks) avec attention spéciale **semaine du 22 septembre 2014** (breakout candle).

### VC-Q4 — Indices macros US 2014

**Question** : Indices US adapté pour FILTER A sur action EU 2014 ?

**Reco Strategist** : **OUI v1.0** (PH9-D2). 2014 US S&P en bull market (SPY +13.7 %), Nasdaq Composite +13.4 %, VIX < 25 majoritairement. FILTER A devrait passer la plupart des weeks 2014. À confirmer Round 3 empiriquement.

### VC-Q5 — Format output diagnostic

**Question** : Markdown + JSON + Plotly chart ? OU plus simple ?

**Reco Strategist** : **Markdown report + JSON metrics minimum**. Plotly chart bonus si effort marginal. Sections rapport :
- Trade signal détecté ✅/❌ avec date + price + entry/stop/targets si détecté
- Week-by-week sub-conditions B/C/D autour breakout sept. 2014
- Comparaison side-by-side annotations chartiste (1/1bis/2/3) vs détection bot
- **Diagnostic clair** : « stratégie OK » OU « sub-condition X bloque ».

### VC-Q6 — Effort réel

**Question** : Effort cible Trader anticipé ?

**Reco Strategist** : **S (2-3h)** :
- Extension `audit_filters_bcd.py` flag `--ticker` : 0.5-1h.
- Fetch ADOCIA.PA + run audit 25 weeks fenêtre 2014 : 0.5h.
- Tests (fixtures + mock cache parquet) : 0.5-1h.
- Run réel + diagnostic + handoff : 0.5h.

---

## 4. Localisation fichiers

### 4.1 Fichiers modifiés OU créés

```
scripts/audit_filters_bcd.py             (EXT ~30-50 lignes — flag --ticker)
  OU
scripts/validation_chartiste.py          (NEW ~150-200 lignes si pas extension)
tests/scripts/test_validation_chartiste.py (NEW ~80-120 lignes, 6-10 tests)
```

### 4.2 Modifications scope strict

Modifications **autorisées** :
- Extension `scripts/audit_filters_bcd.py` (déjà DEC-033 verrouillé mais extension utility script OK).
- OU nouveau script `scripts/validation_chartiste.py`.
- Tests dédiés.

Modifications **interdites strictes** :
- ❌ Modif `strategy/filters.py` (DEC-001).
- ❌ Modif `strategy/pivot.py` (DEC-003).
- ❌ Modif `configs/strategy_shl_us_v1.1.yaml` (charte).
- ❌ Modif modules verrouillés DEC-001..034.
- ❌ Tests network réel (cache parquet OU mock fetch).
- ❌ Nouvelle dep Python.
- ❌ Output recommandation auto charter (PH7-D8 héritage).
- ❌ `git push` (GF-1).

---

## 5. API publique attendue

### 5.1 Extension `scripts/audit_filters_bcd.py`

```python
# Argparse extension
parser.add_argument(
    "--ticker",
    type=str,
    default=None,
    help="Single ticker mode (e.g. ADOC.PA). Skips universe loading.",
)
parser.add_argument(
    "--start",
    type=str,
    default="2024-01-01",
    help="Start date YYYY-MM-DD (default 2024-01-01)",
)
parser.add_argument(
    "--end",
    type=str,
    default="2024-12-31",
    help="End date YYYY-MM-DD (default 2024-12-31)",
)

# Si --ticker fourni :
if args.ticker is not None:
    tickers_to_audit = [args.ticker]
    # Skip Universe.load_universe_multi
else:
    tickers_to_audit = load_universe_multi(...).all_tickers[:max_tickers]
```

### 5.2 OR nouveau script `scripts/validation_chartiste.py`

```python
"""Validation chartiste empirique — Phase 9 module 33.

Test single-ticker SHL-US v1.1 detection sur setup chartiste validé
référence formation. Cas-test ADOCIA.PA breakout sept. 2014.

PAS de modif strategy/filters.py — appel helpers existants.
Output diagnostic clair pour décision charter Jean-Yves.
"""

def validate_chartiste(
    ticker: str = "ADOC.PA",
    start: date = date(2013, 1, 1),
    end: date = date(2014, 12, 31),
    output_dir: Path | None = None,
) -> dict:
    """Run single-ticker validation chartiste audit.
    
    Returns:
        Dict with trade_signals + sub_conditions_per_week.
    """
    ...
```

---

## 6. Cas extrêmes (VC1-VC5) → mapping tests

| ID | Cas | Test attendu |
|---|---|---|
| **VC1** | ADOC.PA fetch + parse OHLCV → DataFrame valid | `test_vc1_adoc_fetch_parse` (mock yfinance) |
| **VC2** | Sweep 25 weeks 2014 sub-conditions distribution | `test_vc2_sweep_distribution` |
| **VC3** | Trade signal detection sur semaine 22 sept 2014 | `test_vc3_breakout_detection_targeted` |
| **VC4** | Empty data range → ValueError | `test_vc4_empty_range` |
| **VC5** | Output diagnostic file created | `test_vc5_output_created` |

---

## 7. Tests attendus

### 7.1 Fichiers

```
tests/scripts/test_validation_chartiste.py  (NEW ~80-120 lignes, 6-10 tests)
```

### 7.2 Coverage cible

- **Script** : ≥ **80 %** (héritage pattern audit Phase 7/8).
- **Régression suite** : 1318 → 1325 PASS attendu (+6-10 tests).

---

## 8. Conventions Phase 9 (héritées + spécifiques)

**Héritées** : #1 #2 #3 #4-bis #6 + GF-1..8.

**Spécifiques module 33** :
- **Validation chartiste empirique** = test ciblé setup connu vs stats
  agrégées préalables.
- **Output décisif** : verdict clair « trade détecté ✅ stratégie OK » OU
  « sub-condition X bloque » pour décision charter immédiate.

---

## 9. Interdits stricts

- ❌ Modif `strategy/filters.py` DEC-001 charte.
- ❌ Modif `strategy/pivot.py` DEC-003.
- ❌ Modif `configs/strategy_shl_us_v1.1.yaml` charte.
- ❌ Modif modules verrouillés DEC-001..034.
- ❌ Tests network réel (cache parquet + mock fetch).
- ❌ Nouvelle dep Python.
- ❌ Output recommandation auto charter (PH7-D8 héritage).
- ❌ `git push` (GF-1).

---

## 10. Pre-flight Round 2 (avant écriture code)

Trader doit en Round 2 :

1. Confirmer HEAD = `266c091` (Strategist DEC-034) ou plus récent.
2. **Grep #4-bis impératif** sur :
   - `scripts/audit_filters_bcd.py` extension point (argparse, function audit_filters_bcd) — choix VC-Q1 extension vs nouveau.
   - ADOC.PA yfinance fetch test (1 week récent confirme support `.PA` suffix).
   - `data/providers.py` cache parquet path pour ADOC.PA (peut-être pas dans cache existant — fetch sera nécessaire).
   - `strategy/filters.py` helpers signature (réutilisation héritage module 32).
3. Répondre aux 6 VC-Q1..6.
4. Estimer effort (S 2-3h annoncé).
5. Signaler tout écart.

### Format Round 2 attendu

```
=== Round 2 — Pre-code review brief_validation_chartiste_adocia_v1_0.md ===

§1 HEAD pré-code : <hash>
§2 Pre-flight grep #4-bis :
   - scripts/audit_filters_bcd.py extension point : <vérifié>
   - ADOC.PA yfinance test : <fetch OK/échec>
   - data/providers cache path : <vérifié>
   - strategy/filters.py helpers : <vérifié héritage>
§3 Réponses VC-Q1..6 : <agree / contre-prop / RFC>
§4 API à modifier : <liste>
§5 Effort estimé : <S/M + heures>
§6 Écarts design↔réalité : <0 ou liste>
§7 Verdict : READY / BLOQUÉ / RFC
```

---

## 11. Livrable Round 3

### Code
- Extension `scripts/audit_filters_bcd.py` (~30-50 lignes flag `--ticker`).
- OU `scripts/validation_chartiste.py` NEW (~150-200 lignes).

### Tests
- `tests/scripts/test_validation_chartiste.py` NEW (~80-120 lignes, 6-10 tests).
- Coverage ≥ 80 %.

### Output validation
- Run `python scripts/audit_filters_bcd.py --ticker ADOC.PA --start 2013-01-01 --end 2014-12-31` (OU équivalent).
- Output `out/validation_chartiste_adoc_2014_2026-05-14/` :
  - `validation_report.md` Markdown verdict + week-by-week sub-conditions
  - `validation_metrics.json` structured
  - (Optionnel) `validation_chart.html` Plotly

### Bridge
Append `bridge/inbox-strategist.md` avec :
- **Verdict empirique critique** : trade détecté ✅ OU non détecté ❌.
- Si non détecté : suspect sub-condition identifié + recommandation
  debug ciblé.
- Si détecté : confirmation 5 audits stats biaisés, paper trading OK.

### Commits (2-3 séparés)

```
feat(scripts): extend audit_filters_bcd with --ticker single-ticker mode
trader: validation chartiste run ADOC.PA 2014 (out/validation_chartiste_adoc_2014_2026-05-14/)
test(scripts): cover VC1-VC5 + 6-10 tests validation_chartiste
trader: report module 33 validation chartiste ADOCIA ACCEPTANCE READY + verdict
```

---

## 12. Effort estimé

**S (2-3h)** détail §3 VC-Q6.

---

## 13. Note méta — Module 33 = test décisif Phase 9

**Module 33 livraison + DEC-036 acceptance** → décision finale charter
post-IDEA-025 :

### Path forward selon résultat empirique

**✅ Si trade détecté ADOCIA septembre 2014** :
- 5 audits stats préalables biaisés par périodes/univers défavorables.
- Stratégie SHL-US v1.1 **réellement fonctionnelle**.
- Charter OK, pas de modif requise.
- Tag Phase 9 close + tag `v1.4.0-phase-9-chartiste-validated`.
- Paper trading démarre — observation des trades 2026 confirmera.

**❌ Si trade NON détecté** :
- Bug confirmé sur sub-condition spécifique (b3 pivot ? b4 micro base ?
  c1 breakout candle ? autre ?).
- Diagnostic Trader identifie le suspect précis.
- Phase 9+ debug ciblé :
  - Option : fix bug code si logique implémentée ≠ spec chartiste.
  - Option : charter amendment ciblé Jean-Yves approval écrit
    (requires `strategy.yaml` modif lock v1.1.X).
- Tag candidat différé post-debug.

---

*Brief implémentation module 33 (validation chartiste ADOCIA single-ticker)
v1.0 rédigé par Claude Strategist le 2026-05-14 post-confirmation
Jean-Yves « GO brief module 33 ». **6ème investigation empirique
décisive** complémentaire aux 5 audits stats préalables. Test ciblé
setup chartiste validé connu. **DEC-035 bundle** amend décision #1
CLAUDE.md ajout EURONEXT Paris. Pattern « validation chartiste empirique »
établi Phase 9 — à préserver pour toute future investigation stratégie
ultra-stricte. 56 cycles bidirectionnels #4-bis cumulés.*
