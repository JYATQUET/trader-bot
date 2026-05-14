# Plan Phase 7 — Univers étendu (IDEA-025) pré-paper-trading effectif

> Phase 7 ouverte le 2026-05-14 par Claude Strategist post-Phase 6+
> close + tag `v1.3.0-phase-6-thread-safe-aligned`. Cible : élargir
> l'univers pour résoudre **IDEA-025 P2** (0 trade sur 5 ans backtest
> mega-caps SP500/Nasdaq100) avant le paper trading effectif.

---

## 1. Mission Phase 7

Le backtest 5 ans (2020-2024) sur l'univers actuel **SP500 + Nasdaq100
mega-caps** génère **0 trade** (vérifié `out/backtest_*/report.html`).
La stratégie SHL-US v1.1 — correctement implémentée + 100 % coverage
sur modules critiques + 1244 tests verts — est **trop sélective sur
les méga-capitalisations liquides**.

**Décision propriétaire Jean-Yves 2026-05-14** : étendre l'univers à
**Russell 2000** + **IBD 50** + validation chartiste sur 10-20 tickers,
**avant** le paper trading effectif. Sinon le paper trading observera
0 trade pendant 6-8 semaines.

Cette décision **modifie la décision verrouillée #1** (CLAUDE.md
« Univers : S&P 500 + Nasdaq 100 via scraping Wikipedia versionné »).
La nouvelle décision sera consignée DEC-030 lors de l'acceptance
module Phase 7.

---

## 2. Modules Phase 7

| # | Module | Rôle | Priorité | Effort |
|---|---|---|---|---|
| **29** | Extension univers `data/universe.py` + sources Russell 2000 + IBD 50 | Multi-source loader avec dedup + refresh scripts | **P0 BLOQUANT paper trading utile** | M-L (8-15h) |
| **30** | Validation chartiste 10-20 tickers connus | Test stratégie sur tickers où Jean-Yves prendrait un trade à la main. Si stratégie les capte → univers étendu OK. Si rate → débugger filtres. | P1 critique | S-M (4-8h) |
| (31 optionnel) | Module 20 reporting/daily_summary | Email passif quotidien post-clôture US (reporté Phase 5+6 close). À arbitrer post-DEC-030 selon désir Jean-Yves. | P3 confort | S (4-6h) |

**Total Phase 7 core (modules 29+30)** : ~12-23h sur 1-2 semaines à
~1h/jour.

---

## 3. Sources data univers étendu

### 3.1 Russell 2000 (~2000 mid-cap US)

**Source proposée v1.0** : iShares IWM holdings CSV download.

- URL : `https://www.ishares.com/us/products/239710/ishares-russell-2000-etf/1467271812596.ajax?fileType=csv&fileName=IWM_holdings&dataType=fund`
- Format : CSV téléchargeable (header skip ~9 lignes, colonnes `Ticker, Name, Sector, Asset Class, ...`).
- Refresh : mensuel suffisant (Russell 2000 rebalance annuel juin).
- Fallback si URL change : scraping Wikipedia "List of S&P 600 components" (≈30 % overlap Russell 2000) OU liste manuelle.

**Alternative** : `polygon.io` API si Jean-Yves veut souscrire Phase 8+ (cohérent décision Phase 2 plan original).

### 3.2 IBD 50

**Source proposée v1.0** : **liste manuelle YAML** maintenue par
Jean-Yves (similaire pattern `macro_calendar.yaml`).

- IBD 50 est un index propriétaire Investor's Business Daily.
- Pas de source publique scrappable légalement (paywall + droits IBD).
- Refresh hebdo manuel : Jean-Yves copie-colle la liste depuis IBD
  PrintPDF/abonnement.
- Format : `configs/universe_ibd50.yaml` avec snapshot daté + tickers
  + freshness check (similaire pattern macro_calendar).

**Pas urgent v1.0** : Russell 2000 seul suffit probablement pour
résoudre IDEA-025 (couvre déjà la sélection mid-cap growth). IBD 50
optionnel + manuel.

### 3.3 Merge sources

`configs/strategy_shl_us_v1.1.yaml` n'est **pas modifié** (verrouillé
charte). Nouveau fichier `configs/universe_combined.yaml` listant les
sources actives + dedup logic dans `data/universe.py`.

---

## 4. Décisions verrouillées Phase 7 + nouvelles

| ID | Décision | Source |
|---|---|---|
| **PH7-D1** | Univers v1.1 : SP500 + Nasdaq100 + Russell 2000 (Jean-Yves 2026-05-14 modifie décision originale #1 CLAUDE.md) | Décision propriétaire ici |
| **PH7-D2** | IBD 50 optionnel v1.0 (manuel YAML), reporté si besoin | Lock v1.0 ici |
| **PH7-D3** | Source Russell 2000 : iShares IWM CSV download (avec fallback) | Lock v1.0 ici |
| **PH7-D4** | Merge multi-source via `configs/universe_combined.yaml` (PAS modif strategy.yaml verrouillé) | Lock v1.0 ici |
| **PH7-D5** | Validation chartiste obligatoire post-extension (10-20 tickers fournis par Jean-Yves) | Lock v1.0 ici |

---

## 5. Path critique Phase 7

```
Module 29 brief Round 1 (Strategist, 2026-05-14)   ← cette session
  ↓
Module 29 Round 2 pre-code review (Trader)
  ↓
Lock v1.1 si arbitrage PH7-Q nécessaire (Strategist)
  ↓
Module 29 Round 3 implémentation + tests (Trader)
  ↓
DEC-030 acceptance module 29 (Strategist + Jean-Yves validation décision univers)
  ↓
Module 30 validation chartiste (Jean-Yves fournit 10-20 tickers + brief + cycle)
  ↓
DEC-031 acceptance module 30
  ↓
(Optionnel) module 31 daily_summary brief + cycle → DEC-032
  ↓
Mini-handoff Phase 7 close
  ↓
Jean-Yves push + tag v1.4.0-phase-7-universe-extended (GF-1)
  ↓
🚀 GO paper trading effectif (univers étendu, stratégie validée chartiste)
```

---

## 6. Conventions Phase 7 (héritées + spécifiques)

**Héritées (48 cycles cumulés Phase 3b+4+4bis+5+6)** :
- Engagements #1, #2, #3, #4-bis bidirectionnel, #6.
- GF-1 → GF-8.
- Pattern « pure compute + I/O = 100 % » (17 confirmations cumulées).

**Spécifiques Phase 7** :
- **Modif décision verrouillée #1 CLAUDE.md** acceptée explicitement Jean-Yves
  2026-05-14 (univers SP500+Nasdaq100 → +Russell 2000 +IBD 50). DEC-030
  documentera l'amendement.
- **Network test fixtures** : tests univers Russell 2000 doivent mocker
  le download iShares CSV (pas de network dans CI). Pattern cohérent
  Phase 3b yfinance mock.
- **Validation chartiste empirique** (module 30) : nouveau pattern Phase
  7+ — Jean-Yves fournit 10-20 tickers connus, test vérifie que la
  stratégie détecte au moins K signaux sur fenêtre 2-3 ans. Si zéro
  signal → débugger filtres (et non pas masquer le test).

---

## 7. Reporting / dependencies

Module 29 dépendances code :
- `data/universe.py` (Phase 1 décision #1) — refactor multi-source acceptée Jean-Yves PH7-D1.
- `scripts/refresh_universe.py` (Phase 1 utility) — extension Russell 2000 source.
- `configs/universe_sp500_nasdaq100.yaml` (Phase 1, conservé).
- `configs/universe_russell2000.yaml` NEW.
- `configs/universe_ibd50.yaml` NEW (optionnel manuel).
- `configs/universe_combined.yaml` NEW (merge list).
- Tests : `pytest`, `requests` mock (yfinance pattern Phase 1).

Module 30 dépendances code :
- `strategy/filters.py` (DEC-001) — lecture seule
- `strategy/score.py` (DEC-005) — lecture seule
- `strategy/pivot.py` (DEC-003) — lecture seule
- `backtest/runner.py` (DEC-012) — réutilisation
- `tests/strategy/test_chartist_validation.py` NEW

---

## 8. Note méta — Phase 7 vs Phase 8

Phase 7 livre l'univers étendu + validation chartiste = **préalable**
au paper trading effectif. Pas un préalable PILOT directement.

**Phase 8 (à venir)** = préparation bascule réel PILOT :
- Refus dur PILOT levé proprement (modules persistence + dashboard +
  broker)
- Audit trail real séparé paper (event `ORDER_PLACED_REAL` distinct)
- Kill switch « bilan jour > -X% » stop dur (pas WARN)
- Sizing strict capital limité

Phase 8 ouverte **après paper trading effectif observations** (6-8
semaines post-DEC-030/031 + tag Phase 7), donc plage temporelle
septembre-octobre 2026 tentatif.

---

## 9. Note méta — Module 20 daily_summary reporté

Module 20 reporting/daily_summary reste optionnel post-Phase 7 core.
À arbitrer post-DEC-030/031 selon désir Jean-Yves observabilité passive
quotidienne email/file. Sinon dashboard surveillance interactive
suffit en pratique.

---

*Plan Phase 7 rédigé par Claude Strategist le 2026-05-14 post-Phase 6+
close. **2 modules core (29 univers + 30 validation chartiste)** + 1
optionnel reporté (20 daily_summary). Décision propriétaire Jean-Yves
modifie décision verrouillée #1 CLAUDE.md (univers SP500+Nasdaq100 →
+Russell 2000 + IBD 50). Tag candidat post-Phase 7 close :
`v1.4.0-phase-7-universe-extended`. 48 cycles bidirectionnels #4-bis
cumulés à préserver Phase 7.*
