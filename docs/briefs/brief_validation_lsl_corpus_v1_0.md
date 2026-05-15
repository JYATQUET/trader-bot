# Brief module 37ter — Validation LSL corpus large 8 tickers BE/FR v1.0

**Phase** : 12ter
**Module** : 37ter (`scripts/validation_chartiste_lsl_corpus.py` étendu / completed)
**Auteur** : Claude Strategist
**Date** : 2026-05-15
**Statut** : Round 1 brief posé — attente Trader Agent #2 (Round 2 court ou GO direct)

---

## §1. Contexte

Post-DEC-040 ARCHITECTURAL ACCEPTANCE module 37bis (commit Trader `87ea9b4`) :
- ✅ Architecture v2.0 LSL-faithful livrée intégrale
- ✅ B-cascade ADOCIA Sept 26 PROUVÉE empiriquement (résout bug structurel v1.1)
- ⚠️ Filter C v2.0 strict reject ADOCIA Sept 26 candle (parabolic atypique)

**Jean-Yves arbitrage 2026-05-15 « ok pour α »** : Phase 12ter validation corpus LSL large 8 tickers BE/FR AVANT décision module 38.

**Objectif** : valider empiriquement architecture v2.0 sur **corpus large** (vs ADOCIA seul) pour discriminer 3 hypothèses :
1. `micro_base_lookback_days: 5` trop court (4-8 semaines visuel formateur)
2. ADOCIA = cas LIMITE parabolic non-représentatif
3. Évaluation candle hebdo vendredi vs intention « semaine BO »

---

## §2. Mission

**Mission courte** (~30-60 min Trader) :
1. Compléter / étendre `scripts/validation_chartiste_lsl_corpus.py` (créé Round 3 module 37bis ?)
2. Fetch yfinance OHLCV pour 8 tickers canoniques LSL aux fenêtres pédagogiques formation
3. Run validation avec `charter_version="v2.0"` sur chaque ticker (scan toutes les semaines candidates breakout dans la fenêtre formation)
4. Output **matrice empirique** : `ticker × (b_pass, c_pass, signal_detected, divergence_reason)` + JSON détaillé + Markdown summary
5. Analyse divergences (combien tickers DETECTED strict v2.0 vs combien identifiés visuellement formateur)

**Effort cible** : S ~30-60 min (script existant + fetch + run + summary).

---

## §3. Corpus tickers prioritaires (8 canoniques)

### Tickers Tasse & Anse (TA — référence Miss_Monde PDF)

| # | Ticker yfinance | Nom | Pays | Fenêtre formation | Source PDF |
|---|---|---|---|---|---|
| 1 | **`ADOCIA.PA`** ⭐ | Adocia | FR EURONEXT | sept 2014 | Miss_Monde p.8 (TA n°1) |
| 2 | **`PIC.BR`** | Picanol | BE Brussels | 2013-2014 | Miss_Monde p.18 (TA Picanol) + Sortir_de_position |
| 3 | **`DBV.PA`** | DBV Technologies | FR EURONEXT | 2014 (sept-oct?) | Miss_Monde p.10 (TA DBV) |
| 4 | **`SKX`** | Skechers | US NYSE | 2014-2015 | Miss_Monde p.20 (TA Skechers) + Sortir_de_position |
| 5 | **`DLT.PA`** ⚠️ | Delta Plus | FR EURONEXT | 2014-2015 | Miss_Monde p.11 (TA Delta Plus) |

### Tickers Tight Base (TB)

| # | Ticker yfinance | Nom | Pays | Fenêtre formation | Source PDF |
|---|---|---|---|---|---|
| 6 | **`LOTB.BR`** | Lotus Bakeries | BE Brussels | 2014 | Miss_Monde p.31 (TB Lotus Bakeries) |
| 7 | **`RES.BR`** | Resilux | BE Brussels | 2013-2014 | Miss_Monde p.29 (TB Resilux) |
| 8 | **`ATO.DE`** ⚠️ | Atoss Software AG | DE XETRA | 2014-2016 | Miss_Monde p.9 (TA Atoss) |

### Tickers de réserve si certains non-disponibles yfinance

Tickers possibles si tickers prioritaires indisponibles ou délistés :
- `HYQ.DE` (Hypoport AG, Miss_Monde p.16)
- `ERY.PA` (Erytech Pharma, Miss_Monde p.25 — TB)
- `MTV.MI` (Mondo TV, Italie, Miss_Monde p.27 — TB)
- `JEN.BR` (Jensen Group, Miss_Monde p.17)
- `FAGR.BR` (Fagron, Miss_Monde p.15)
- `TASR` (Taser, US, Miss_Monde p.22)
- `VLU8.AS` ou `VAL8.AS` (Value 8 NL, Miss_Monde p.30 — TB)

**Note Trader** : pour chaque ticker, **vérifier disponibilité yfinance** au démarrage. Si non-disponible → substituer par ticker de réserve équivalent (TA → TA, TB → TB).

---

## §4. Méthode validation

### Étape 1 — Fetch yfinance

Pour chaque ticker :
- Fenêtre fetch : ~1 an autour de la fenêtre formation (pour avoir contexte trend pré + breakout + post)
- Intervalles : `1d` (daily) + `1wk` (weekly)
- Cache parquet possible (réutilisation Phase 8 patterns si applicable)

### Étape 2 — Identifier semaines candidates breakout

Pour chaque ticker dans la fenêtre formation :
- Scanner les semaines candidates où close hebdo dépasse SMA20 hebdo / pivot inferred / etc.
- OR : laisser le runner v2.0 scanner naturellement et collecter tous les signals émis

### Étape 3 — Run `evaluate_filter_*_v2` avec `charter_version="v2.0"`

Pour chaque semaine candidate :
- Évaluer Filter A (off) + B v2.0 + C v2.0 + D
- Capture détaillée : sub-conditions individuelles (b1-b6, c1-c4) avec valeurs

### Étape 4 — Output

**JSON détaillé** : `out/validation_chartiste_lsl_corpus_2026-05-15/results.json`
```json
{
  "ADOCIA.PA": {
    "window": "2014-08 to 2014-10",
    "candidate_weeks": ["2014-09-12", "2014-09-19", "2014-09-26"],
    "weeks": [
      {
        "date": "2014-09-12",
        "b_overall": true,
        "b_details": {"b1": true, "b2": true, "b3": true, ...},
        "c_overall": false,
        "c_details": {"c1": true, "c2": false, "c3": false, "c4": false},
        "signal_detected": false,
        "divergence": "c2 vol 0.83x + c3 RED + c4 règle 1/1 parabolic"
      },
      ...
    ],
    "overall_detected": false,
    "expected_per_formation": true,
    "verdict": "DIVERGENCE — formateur valide mais v2.0 strict reject"
  },
  ...
}
```

**Markdown summary** : `docs/audits/validation_lsl_corpus.md`
- Matrice 8 tickers × `(b_pass count, c_pass count, signal_detected, divergence_reason)`
- Verdict global : `count(detected_strict) / 8`
- Analyse divergences

---

## §5. Conditions DEC-041 acceptance

1. **Script `validation_chartiste_lsl_corpus.py` complet** (fetch + scan + evaluate v2.0 + output)
2. **8 tickers fetchés** (avec substitution si indisponible — documenter dans output)
3. **JSON détaillé + Markdown summary livrés**
4. **Matrice empirique avec verdict global** (count_detected / 8)
5. **Analyse divergences** : pour chaque ticker non-DETECTED, identifier le filtre bloquant (sub-condition précise) — permet diagnostic pattern
6. **Pas d'audit Trilogy obligatoire** (script non-intrusif type Phase 7-8)

### Decision tree post-Round 3

**Si ≥ 4/8 tickers canoniques LSL DETECTED strict** :
→ DEC-041 « architecture v2.0 LSL-faithful validée empirique »
→ Tag candidat `v2.0.0-charter-v2-validated`
→ GO module 38 exits LSL refonte (Phase 12quater, M-L 8-12h, pre-condition Jean-Yves explicit lock release DEC-019/020/024)

**Si < 4/8 tickers DETECTED strict** :
→ **Empirical sweep micro_base_lookback_days** [5, 15, 25, 40] x 8 tickers :
  - Mesurer évolution count_detected / 8 selon `micro_base_lookback_days`
  - Identifier valeur fidèle visuel formateur (probable ~25-30 jours = 5-6 semaines)
  - Brief module 37quater bref : YAML adjust `micro_base_lookback_days` + re-validation corpus
  - Effort additionnel ~30-60 min Trader

**Si 0/8 tickers DETECTED après sweep** :
→ Re-évaluation propriétaire Jean-Yves + Strategist (cas extrême, peu probable)
→ Possibles raisons : Filter C trop strict autre dimension (c2 volume, c3 candle), à investiguer

---

## §6. Effort estimé

**S ~30-60 min** :
- Compléter script `validation_chartiste_lsl_corpus.py` : 10-15 min
- Vérification disponibilité yfinance 8 tickers + substitution : 5-10 min
- Run validation 8 tickers : 5-10 min (network + compute)
- Output JSON + Markdown summary : 10-15 min
- Handoff + commit : 5-10 min

---

## §7. Rappels

- **GF-1** : no push sans Jean-Yves — commits worktree only
- **GF-8 #4-bis** : grep authoritative + empirical observation
- **Pas de modif** `strategy/filters.py` ni `strategy/filters_v2_lsl.py` ni YAML v2.0 (script lecture seule)
- **Pattern Phase 7-8 reproduit** : audit non-intrusif type modules 30/32/33
- **`charter_version="v2.0"`** explicit dans tous les calls — préserver default v1.1 par défaut callers
- **Disponibilité yfinance** : pour chaque ticker non-disponible → substituer par ticker de réserve équivalent type (TA→TA, TB→TB) + documenter substitution dans output

---

## §8. Méta-contexte

**Module 37ter = dernier diagnostic empirique fact-based** avant arbitrage propriétaire Jean-Yves module 38 (refonte exits LSL multi-modules Phase 4 lockés).

Module 37ter validation corpus large permet de :
1. **Distinguer cas ADOCIA isolé vs problème systémique v2.0**
2. **Calibrer `micro_base_lookback_days`** empiriquement si nécessaire
3. **Confirmer architecture v2.0** comme prête pour module 38 + paper trading

**Si validation positive** → preuve forte architecture LSL-faithful empiriquement validée + GO module 38.

---

*Brief émis par Claude Strategist le 2026-05-15 post-DEC-040 + Jean-Yves « ok pour α ». Effort cible S ~30-60 min Trader. Pattern audit non-intrusif Phase 7-8 reproduit. Dernier diagnostic empirique fact-based avant module 38 exits LSL.*
