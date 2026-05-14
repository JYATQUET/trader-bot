# Plan Phase 9 — Validation chartiste empirique (ADOCIA) + ouverture EURONEXT

> Phase 9 ouverte le 2026-05-14 post-DEC-034 (path c invalidé, hypothèse
> A confirmée cross-universe). Cible : **validation chartiste** d'un
> setup SHL-US v1.1 textbook (ADOCIA breakout sept. 2014) connu de la
> formation chartiste. Si le bot détecte le trade → stratégie
> fonctionnelle, 5 audits stats biaisés par périodes/univers défavorables.
> Si non → bug confirmé, debug sub-condition spécifique.

---

## 1. Mission Phase 9

**Constat critique post-DEC-034** : 5 investigations stats indépendantes
(modules 29/30/31/32/32-bis) ont confirmé hypothèse A « défense
by-design » empiriquement sans détecter aucun trade sur 2 univers
(SP500 + Russell) × 2 fenêtres (2020-2024 + 2024). **Mais aucune
investigation n'a testé un setup chartiste VALIDÉ connu**.

**Proposition Jean-Yves 2026-05-14** : tester avec **ADOCIA.PA** (Euronext
Paris, biotech mid-cap) qui apparaît dans la **formation chartiste
référence** comme cas-test SHL-US v1.1 textbook avec **breakout
septembre 2014** :

- Point 1 (février 2014) : spike volume → formation pivot ~18-20€.
- Point 1bis (avril-juin 2014) : consolidation latérale ≥ 5 mois.
- Point 2 (septembre 2014) : triangle ascendant base micro tight.
- Point 3 (fin septembre 2014) : breakout candle volume 2000k+ (3-4× moyen).

Si la stratégie SHL-US v1.1 ne détecte PAS ce setup textbook → **bug
confirmé** (suspect b4 module 32 audit OU autre sub-condition).

Si détection → 5 audits stats biaisés periodes/univers défavorables,
stratégie réellement fonctionnelle, paper trading peut démarrer.

---

## 2. Modules Phase 9

| # | Module | Rôle | Priorité | Effort |
|---|---|---|---|---|
| **33** | `scripts/validation_chartiste.py` (OU extension `audit_filters_bcd.py`) — validation chartiste ADOCIA septembre 2014 | Sweep ADOCIA.PA × 25 weeks fenêtre breakout, log sub-conditions B/C/D week-by-week, détecter trade signal OU identifier sub-condition bloquante | **P0 BLOQUANT décision charter post-IDEA-025** | S (2-3h Trader) |

Module 34 conditionnel post-DEC-036 :
- **Si trade détecté ADOCIA** → 5 audits stats biaisés, charter OK,
  **Phase 9 close direct + paper trading**.
- **Si trade non détecté** → suspect sub-condition identifié → debug
  ciblé Phase 9+ (fix bug OU charter amendment ciblé Jean-Yves
  approval).

---

## 3. Décisions verrouillées + nouvelles

| ID | Décision | Source |
|---|---|---|
| **DEC-035** | Amendement décision verrouillée #1 CLAUDE.md : univers + **EURONEXT Paris** (3ème amendement après Russell 2000 + IBD 50) — décision propriétaire Jean-Yves 2026-05-14 | DEC-035 ici, bundle avec module 33 |
| **PH9-D1** | Validation chartiste empirique = 6ème investigation, **test décisif** complémentaire 5 audits stats | Lock v1.0 ici |
| **PH9-D2** | Module 33 utilise indices macros US (`^GSPC`/`^IXIC`/`^VIX`) comme proxy 2014 (US + EU bull corrélés). Adapter indices européens reporté Phase 10+ si EURONEXT universe ouverture complète | Lock v1.0 ici |
| **PH9-D3** | Output diagnostic clair : trade détecté ✅ OU sub-condition X bloque → debug ciblé | Lock v1.0 ici |

---

## 4. Path critique Phase 9

```
Module 33 brief Round 1 (Strategist, 2026-05-14)   ← cette session
  ↓
Module 33 Round 2 pre-code review (Trader)
  ↓
Lock v1.1 si arbitrage VC-Q nécessaire (Strategist)
  ↓
Module 33 Round 3 implémentation + run réel ADOCIA (Trader)
  ↓
DEC-036 acceptance + diagnostic empirique
  ↓
ARBITRAGE JEAN-YVES post-DEC-036 selon diagnostic :
  ✅ Trade détecté ADOCIA → 5 audits biaisés, stratégie OK
     → tag Phase 9 close + paper trading démarre
  ❌ Trade non détecté → suspect sub-condition X bloque
     → debug ciblé Phase 9+ (fix bug OU charter amendment ciblé)
```

---

## 5. Conventions Phase 9 (héritées + spécifiques)

**Héritées (56 cycles cumulés)** :
- #1 #2 #3 #4-bis #6 + GF-1..8
- Pattern « pure compute ≥ 80 % » 20 confirmations cumulées
- Pattern « bottleneck shift + smoke test empirique multi-itération »
  5 confirmations Phase 7+8.

**Spécifiques Phase 9** :
- **Validation chartiste empirique** = nouveau type investigation
  (test ciblé setup connu vs stats agrégées).
- Pattern à préserver post-Phase 9 : tout doute stratégie ultra-stricte
  → validation chartiste empirique avant arbitrage charter.

---

## 6. EURONEXT universe ouverture (DEC-035)

Décision propriétaire Jean-Yves 2026-05-14 : amend décision #1 CLAUDE.md
pour inclure EURONEXT Paris (et autres marchés européens à terme).

**Module 33** utilise ADOCIA.PA single-ticker test. Pas d'ouverture
universe pleine encore — c'est Phase 10+ si validation chartiste OK.

**Note technique FILTER A indices européens** : reporté Phase 10+ si
EURONEXT universe ouverture pleine. Module 33 utilise indices US par
défaut (PH9-D2 — 2014 US bull + EU bull corrélés).

---

*Plan Phase 9 rédigé par Claude Strategist le 2026-05-14 post-DEC-034 +
confirmation Jean-Yves « GO brief module 33 ». **1 module core
validation chartiste empirique** (S 2-3h). Test décisif vs 5 audits
stats préalables. Post-DEC-036 = décision finale charter OK ou debug
ciblé. 56 cycles bidirectionnels #4-bis cumulés à préserver Phase 9.*
