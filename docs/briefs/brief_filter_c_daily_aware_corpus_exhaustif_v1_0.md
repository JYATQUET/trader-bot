# Brief module 37quater — Filter C v2.0 daily-aware + Validation corpus EXHAUSTIF 23 tickers LSL v1.0

**Phase** : 12quater
**Module** : 37quater (refonte `evaluate_filter_c_v2` daily-aware + extension `validation_chartiste_lsl_corpus.py` corpus EXHAUSTIF)
**Auteur** : Claude Strategist
**Date** : 2026-05-15
**Statut** : Round 1 brief posé — attente Trader Agent #2

---

## §1. Contexte mandat Jean-Yves

Post-DEC-041 (verdict empirique 0/8 strict) + Jean-Yves 2026-05-15 :

> *« OK pour (δ). Avant d'y aller, ce n'est pas clair pour moi si le trader a détecté tous les exemples de trades de la formation? »*

Strategist recap transparent : **8/23 tickers testés** (3 originaux + 5 substitutes), **0 DETECTED strict**. Jean-Yves demande :

> *« J'aimerais avoir un tableau récapitulatif du trader après avoir testé tous les exemples de la formation pour qu'on s'assure que les règles qu'on a mises en place sont OK »*

**Mission combinée** : refonte Filter C daily-aware (option δ) + validation EXHAUSTIVE 23 tickers Miss_Monde + tableau récapitulatif clair pour validation Jean-Yves.

---

## §2. Mission

### §2.1. Refonte sémantique Filter C daily-aware (option δ)

**Source LSL Breakouts.pdf** :
> *« Un breakout peut mettre plusieurs jours à se mettre en place »* (p.6)
> *« Le BO est clair avec une chandelle entière au-dessus du pivot »* (graph **DAILY**, p.27)
> *« Breakout hebdo — Construction sur plusieurs séances en journalier »* (p.46)

**Refactor** : `evaluate_filter_c_v2` n'évalue plus seulement la candle hebdo Friday close. Pour chaque semaine candidate BO, évaluer Filter C sur **les 5 candles daily** de la semaine et retourner DETECTED si **≥ 1 candle daily** satisfait c1+c2+c3+c4 strict simultanément.

```python
def evaluate_filter_c_v2_daily_aware(
    weekly_candle: WeekCandle,
    daily_candles_of_week: list[DailyCandle],  # 5 daily candles
    pivot: float, config: FilterCConfig,
) -> FilterCResult:
    # source: Breakouts p.6 + p.27 + p.46
    for daily in daily_candles_of_week:
        c1 = daily.close > pivot * (1 + config.c1b_min_pct_above)  # 0.5% above
        c2 = daily.volume >= config.c2_vol_ratio_min * daily.volume_ma20  # 1.5x
        c3 = daily.close > daily.open and (
            (daily.close - daily.open) / (daily.high - daily.low) >= config.c3b_body_to_range_min
            and (daily.close - daily.open) >= config.c3c_body_to_mean_min_ratio * daily.body_mean_20d
        )
        c4 = règle_1_1(daily.close, pivot, micro_base_amplitude_daily)
        if c1 and c2 and c3 and c4:
            return FilterCResult(detected=True, detection_day=daily.date, ...)
    return FilterCResult(detected=False, divergence=...)
```

### §2.2. Corpus validation EXHAUSTIF 23 tickers Miss_Monde

**Mission additionnelle** : élargir `scripts/validation_chartiste_lsl_corpus.py` pour scanner **TOUS les 23 tickers canoniques Miss_Monde** avec **fenêtres breakout précises** (inférables des chart axes PDF).

### §2.3. Tableau récapitulatif Markdown — LIVRABLE PRINCIPAL

Format attendu (à livrer `docs/audits/validation_lsl_corpus_exhaustive.md`) :

```
## Tableau récapitulatif validation corpus EXHAUSTIF LSL — charter v2.0 daily-aware

| # | Ticker | Pattern | Fenêtre formation | yfinance dispo | Verdict | Semaine BO v2.0 | vs date pédago | Sub-cond bloquante | Notes |
|---|---|---|---|---|---|---|---|---|---|
| 1 | ADOCIA.PA | TA | 2014-08 à 2014-10 | ✅ | DETECTED | 2014-09-19 | concordance | - | premier exemple p.8 |
| 2 | ATOSS (ATO.DE?) | TA | 2014-09 à 2014-12 | ⚠️ vérif | NOT_DETECTED | - | - | c4 règle 1/1 fail | sub. HYQ.DE ? |
| ... | ... | ... | ... | ... | ... | ... | ... | ... | ... |

**Verdict global** : N/23 DETECTED daily-aware
- TA : N_ta/15
- TB : N_tb/8
```

---

## §3. Corpus EXHAUSTIF 23 tickers Miss_Monde — liste détaillée

### Tasse & Anse (15 tickers)

| # | Nom | Ticker yfinance probable | Pays | Fenêtre formation (chart PDF) | Source |
|---|---|---|---|---|---|
| 1 | **Adocia** | `ADOCIA.PA` | FR EURONEXT | 2014-08 → 2014-10 | Miss_Monde p.8 |
| 2 | **Atoss Software AG** | `ATO.DE` ou `AOF.DE` | DE XETRA | 2014-09 → 2014-12 | Miss_Monde p.9 |
| 3 | **DBV Technologies** | `DBV.PA` | FR EURONEXT | 2014-07 → 2014-10 | Miss_Monde p.10 |
| 4 | **Delta Plus** | `DLTA.PA` ou `DLT.PA` | FR EURONEXT | 2014-12 → 2015-02 | Miss_Monde p.11 |
| 5 | **Digital Bros** | `DIB.MI` | IT Milan | 2014-12 → 2015-02 | Miss_Monde p.12 |
| 6 | **Direct Energie** | `DREN.PA` (acquis Total 2018) | FR EURONEXT | 2015-02 → 2015-04 | Miss_Monde p.13 |
| 7 | **F RAMA** | `FRA.PA` | FR EURONEXT | 2014-09 → 2014-11 | Miss_Monde p.14 (TA) |
| 8 | **Fagron** | `FAGR.BR` | BE Brussels | 2014-09 → 2014-11 | Miss_Monde p.15 |
| 9 | **Hypoport AG** | `HYQ.DE` | DE XETRA | 2015-01 → 2015-03 | Miss_Monde p.16 |
| 10 | **Jensen Group** | `JEN.BR` | BE Brussels | 2013-09 → 2014-01 | Miss_Monde p.17 |
| 11 | **Picanol** | `PIC.BR` | BE Brussels | 2013-09 → 2014-02 | Miss_Monde p.18 |
| 12 | **Pilgrim's Pride** | `PPC` | US NASDAQ | 2013-10 → 2014-01 | Miss_Monde p.19 |
| 13 | **Skechers** | `SKX` | US NYSE | 2014-12 → 2015-02 | Miss_Monde p.20 |
| 14 | **Syzygy AG** | `SYZ.DE` | DE XETRA | 2013-09 → 2013-12 | Miss_Monde p.21 |
| 15 | **Taser** | `AXON` (anciennement TASR, renommé 2017) | US NASDAQ | 2013-07 → 2013-10 | Miss_Monde p.22 |

### Tight Base (8 tickers)

| # | Nom | Ticker yfinance probable | Pays | Fenêtre formation (chart PDF) | Source |
|---|---|---|---|---|---|
| 16 | **Colon Real Estate AG** | `COL.DE` | DE XETRA | 2015-08 → 2015-11 | Miss_Monde p.24 |
| 17 | **Erytech Pharma** | `ERYP.PA` | FR EURONEXT | 2014-07 → 2014-10 | Miss_Monde p.25 |
| 18 | **F Rama** (TB) | `FRA.PA` | FR EURONEXT | 2014-12 → 2015-02 | Miss_Monde p.26 (TB) |
| 19 | **Mondo TV** | `MTV.MI` | IT Milan | 2014-11 → 2015-02 | Miss_Monde p.27 |
| 20 | **Parke Bancorp** | `PKBK` | US NASDAQ | 2013-10 → 2014-01 | Miss_Monde p.28 |
| 21 | **Resilux** | `RES.BR` | BE Brussels | 2013-10 → 2014-02 | Miss_Monde p.29 |
| 22 | **Value 8** | `VAL8.AS` ou `VLU8.AS` | NL Amsterdam | 2013-09 → 2013-12 | Miss_Monde p.30 |
| 23 | **Lotus Bakeries** | `LOTB.BR` | BE Brussels | 2014-11 → 2015-02 | Miss_Monde p.31 |

### Notes Trader

- **Vérification yfinance disponibilité** : pour chaque ticker, sanity check au démarrage. Documenter dans output si indisponible (e.g. délisté, mauvais code).
- **Si ticker original indisponible** : ne PAS substituer arbitrairement — laisser `not_available` dans le tableau (cf. demande Jean-Yves « exemples de la formation »).
- **Fenêtre formation** : dates approximatives basées sur l'axe x des charts PDF. Marge ±3 mois acceptable pour scanner toutes les semaines candidates BO autour de la date pédagogique.

---

## §4. Tableau récapitulatif — format strict attendu

```markdown
# Validation corpus EXHAUSTIF LSL — charter v2.0 daily-aware (module 37quater)

**Run date** : 2026-05-XX
**HEAD Trader** : <commit hash>
**Charter version** : v2.0
**Filter C mode** : daily-aware (5 candles daily de la semaine BO)

## Verdict global

- **DETECTED daily-aware** : N/23 (N_ta/15 TA + N_tb/8 TB)
- **NOT_DETECTED** : M/23 (M_ta/15 TA + M_tb/8 TB)
- **yfinance unavailable** : K/23

## Tableau détaillé

| # | Ticker | Pattern LSL | Fenêtre formation | yfinance | Verdict v2.0 daily-aware | Semaine BO détectée | Concordance date | Sub-condition bloquante | B-cascade weeks | Notes |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | ADOCIA.PA | TA | 2014-08 → 2014-10 | ✅ | DETECTED | 2014-09-19 | ✅ concordance | - | 1 | premier ex. p.8 |
| 2 | ATO.DE | TA | 2014-09 → 2014-12 | ✅ | NOT_DETECTED | - | - | c4 règle 1/1 fail | 5 | - |
| ... | ... | ... | ... | ... | ... | ... | ... | ... | ... | ... |

## Analyse par catégorie

### Tickers DETECTED (N) — concordance dates pédagogiques ?
- ADOCIA Sept 19 : concordance ✅ (formateur p.8 marque BO ~mi-sept)
- ...

### Tickers NOT_DETECTED — pattern des sub-conditions bloquantes
- c1 (close > pivot) bloquant : X tickers
- c2 (vol ≥ 1.5×MA20) bloquant : X tickers
- c3 (green + body) bloquant : X tickers
- c4 (règle 1/1) bloquant : X tickers
- Plusieurs simultanément : X tickers

### Tickers yfinance unavailable
- Liste avec raisons (délistage, mauvais code testé, etc.)

## Interprétation Strategist

[À remplir post-Round 3 par Strategist]
```

---

## §5. Conditions DEC-041bis acceptance

1. ✅ Refonte `evaluate_filter_c_v2_daily_aware` livrée dans `strategy/filters_v2_lsl.py`
2. ✅ Tests v2.0 nouveaux pour Filter C daily-aware (≥ 5 tests : c-pass on daily / c-fail / different days / no daily data / edge cases)
3. ✅ Régression Phase 2-3 : 0 régression (`charter_version="v1.1"` default préservé)
4. ✅ Coverage `strategy/filters_v2_lsl.py` ≥ 90% maintenu
5. ✅ `scripts/validation_chartiste_lsl_corpus.py` étendu pour scanner **23 tickers exhaustifs** avec **fenêtres formation précises**
6. ✅ JSON détaillé + Markdown summary livrés avec **tableau récapitulatif format §4**
7. ✅ Vérification disponibilité yfinance documentée (tickers indisponibles listés explicitly)
8. ✅ Analyse divergences claire pour chaque NOT_DETECTED (sub-condition bloquante identifiée)
9. ✅ Ruff + mypy clean
10. ✅ Audit Trilogy optionnel (script non-intrusif Phase 7-8 pattern)

### Decision tree post-Round 3

**Si ≥ 12/23 (≥ 50%) tickers DETECTED daily-aware** :
→ **DEC-041bis « architecture v2.0 LSL-faithful complète validée empirique »**
→ Tag candidat `v2.0.0-charter-v2-validated`
→ GO module 38 exits LSL Phase 12quinquies (M-L 8-12h, pre-condition Jean-Yves lock release DEC-019/020/024)

**Si 5/23 ≤ count < 12/23** :
→ DEC-041bis ARCHITECTURAL ACCEPTANCE PARTIAL
→ Discussion patterns TA vs TB performance + arbitrage propriétaire Jean-Yves
→ Possible : (a) Accept partial + paper trading, OU (b) re-design ciblé sur Filter sous-performant

**Si < 5/23** :
→ Re-évaluation propriétaire structurelle (cas extrême)
→ Possibles raisons : Filter C autre dimension bloquant (audit divergences clé)

---

## §6. Effort estimé

**M-L ~6-10h Trader** :

| Étape | Effort |
|---|---|
| Refonte `evaluate_filter_c_v2` daily-aware + tests | 3-4h |
| Extension corpus 23 tickers + sanity check yfinance | 1-2h |
| Run validation exhaustive 23 tickers daily-aware | 30-60 min |
| Output JSON + Markdown summary + tableau récapitulatif | 1-2h |
| Analyse divergences + interprétation patterns | 30-60 min |
| Handoff + commit | 30 min |

---

## §7. Workflow Round 2 attendu

Brief court + scope clair. **GO Round 3 direct possible** si pas de RFC architectural majeur.

Sinon Round 2 court :
1. Grep authoritative `strategy/filters_v2_lsl.py` (`evaluate_filter_c_v2` actuel)
2. Sanity check yfinance disponibilité 23 tickers (sample 5-8 tickers BE/FR/DE/IT/NL/US)
3. Vérification architecture daily-aware faisable
4. Verdict READY / RFC / BLOQUÉ + commit hash

---

## §8. Rappels critiques

- **GF-1** : no push sans Jean-Yves — worktree only
- **GF-8 #4-bis** : grep authoritative + empirical observation
- **Refonte Filter C v2.0 SEULEMENT** — pas de modif Filter B / b1-b6 (déjà validés DBV.PA + ADOCIA empiriquement)
- **Charter version param préservé** : refonte interne `evaluate_filter_c_v2_daily_aware`, signature externe `evaluate_filter_c_v2` préservée
- **Pas de modif YAML v2.0** sauf si nécessaire pour daily-aware threshold params (à signaler en Round 2 si requis)
- **Discipline source-traceability stricte** : nouvelles fonctions annotées `# source: Breakouts.pdf p.X`
- **Tableau récapitulatif format §4** = livrable principal pour Jean-Yves validation
- **Tickers indisponibles yfinance** : pas de substitution arbitraire (laisser `not_available`)

---

## §9. Méta-contexte

**Module 37quater = test décisif final** :
- Si ≥ 12/23 DETECTED → architecture v2.0 LSL-faithful complète validée empiriquement → GO module 38 + paper trading
- Si < 12/23 → arbitrage propriétaire Jean-Yves sur acceptance partial OU re-design ciblé
- **Pas de path bottleneck shift** quoi qu'il arrive (refonte sémantique architecturale, pas seuil)

**Tableau récapitulatif Jean-Yves = clarté finale** sur la fidélité LSL du bot :
- Combien d'exemples formateur le bot détecte-t-il effectivement ?
- Pour ceux qui fail, **quelle est la cause précise** ?
- Sommes-nous prêts pour paper trading IBKR ?

---

*Brief module 37quater émis par Claude Strategist le 2026-05-15 post-mandat Jean-Yves « tableau récapitulatif tous les exemples formation ». Combine option (δ) refonte sémantique Filter C daily-aware + corpus EXHAUSTIF 23 tickers Miss_Monde. Effort M-L ~6-10h. Livrable principal : tableau récapitulatif Markdown clair pour validation Jean-Yves. Test décisif final avant module 38 exits LSL.*
