# Plan Phase 8 — Audit filtres B/C/D collective intersection (IDEA-032)

> Phase 8 ouverte le 2026-05-14 post-DEC-032 (bottleneck shift
> empirique). Cible : comprendre **pourquoi 0 trade absolu** sur
> SP500/Nasdaq100 × 2024 (75 % FILTER A pass) malgré 5772 opportunités
> évaluées.

---

## 1. Mission Phase 8

**Constat anormal Jean-Yves 2026-05-14** : 0 trade sur 148 SP500
mega-caps × 2024 (39 macro-open weeks) = 5772 (ticker, week) opportunités
avec FILTER A passing → AUCUNE ne passe le AND complet B ∧ C ∧ D.

C'est **statistiquement improbable** pour une stratégie même
ultra-défensive — un setup Minervini-style aurait dû passer sur AAPL
Q4 2023 ou NVDA 2024 ou MSFT range expansion.

**4 hypothèses possibles** à discriminer empiriquement :

| # | Hypothèse | Probabilité a priori |
|---|---|---|
| A | Stratégie SHL-US v1.1 ultra-défensive collectivement (charter strict by-design correct) | Possible mais douteux à 0 absolu |
| B | Bug subtil dans un filtre downstream (B3 pivot, B4 micro base, C breakout candle) | Plausible |
| C | Stub earnings `date(2099, 1, 1)` ne bypass pas réellement FILTER D2 | Plausible |
| D | Pivot detection IDEA-002 warnings → B3 veto par construction | Plausible |

**Module 32 audit B/C/D non-intrusif** permet de **discriminer** entre
ces 4 hypothèses **sans modif charter ni filters.py**.

---

## 2. Modules Phase 8

| # | Module | Rôle | Priorité | Effort |
|---|---|---|---|---|
| **32** | `scripts/audit_filters_bcd.py` audit B/C/D collective sub-conditions | Pattern symétrique module 30 audit A — sweep (ticker, week) tuples × eval sub-conditions B/C/D séparément → distribution per sub-condition → suspect #1 identifié | **P0 BLOQUANT paper trading effectif** | S-M (4-5h grâce cache reuse module 31) |

**Total Phase 8 core** : 1 module ~4-5h.

Module 33 (optionnel) : fix immédiat si audit révèle hypothèse C
(stub earnings) OU hypothèse D (pivot detection IDEA-002) — bug
correctement identifié. Effort à déterminer post-DEC-033.

Module 34 (optionnel) : charter amendment lock v1.1.X si audit
révèle hypothèse A — Jean-Yves explicit charter approval required.

---

## 3. Décisions verrouillées Phase 8 + nouvelles

| ID | Décision | Source |
|---|---|---|
| **PH8-D1** | Audit B/C/D non-intrusif (PAS modif filters.py ni strategy.yaml) | IDEA-032 héritage |
| **PH8-D2** | Réutilisation cache OHLCV module 31 (148 SP500 × 2023-2024) — pas de re-fetch yfinance | Lock v1.0 ici, efficient |
| **PH8-D3** | Output data brute pour Jean-Yves charter decision (PH7-D8 héritage) | DEC-031/032 héritage |

---

## 4. Path critique Phase 8

```
Module 32 brief Round 1 (Strategist, 2026-05-14)   ← cette session
  ↓
Module 32 Round 2 pre-code review (Trader)
  ↓
Lock v1.1 si arbitrage BCD-Q nécessaire (Strategist)
  ↓
Module 32 Round 3 implémentation + run audit réel (Trader)
  ↓
DEC-033 acceptance + révélation empirique B/C/D distribution
  ↓
ARBITRAGE JEAN-YVES post-DEC-033 selon hypothèse révélée :
  - Hypothèse C confirmée → fix stub earnings (1-2h Trader, charter respecté)
  - Hypothèse D confirmée → fix pivot detection IDEA-002 (cycle complet, charter respecté)
  - Hypothèse B confirmée → fix bug downstream filter (cycle complet, charter respecté)
  - Hypothèse A confirmée → décision charter amendment lock v1.1.X OU accepter défense informed
  ↓
(Module 33 ou 34 selon arbitrage)
  ↓
Russell 2000 ciblé backtest 2024 (~1h, post-fix si applicable)
  ↓
Mini-handoff Phase 8 close + tag v1.4.0-phase-8-bcd-audited
  ↓
🚀 GO paper trading effectif INFORMED
```

---

## 5. Conventions Phase 8 (héritées + spécifiques)

**Héritées (53 cycles cumulés)** :
- Engagements #1 symbolique, #2 anti-monotonicité, #3 types exhaustifs,
  #4-bis bidirectionnel grep authoritative, #6 coverage report par fichier.
- GF-1 → GF-8.
- Pattern « pure compute ≥ 80 % » 19 confirmations cumulées.

**Spécifiques Phase 8** :
- **Audit non-intrusif** : 0 modif `strategy/filters.py` (DEC-001
  verrouillé) ni `strategy.yaml` (charte). Le script appelle helpers
  existants en mode client.
- **Réutilisation cache OHLCV** module 31 — efficient (pas de re-fetch
  yfinance, pas de rate-limit risk).
- **Output data-driven uniquement** : PH7-D8 héritage — pas de
  recommandation auto charter modif. Jean-Yves arbitre charter post-DEC-033.

---

## 6. Note méta — Phase 8 vs Phase 9 future

Phase 8 = audit B/C/D non-intrusif + fix bug éventuel.
**Phase 9 (future)** = pré-PILOT (refus dur PILOT levé + audit trail real +
kill switch stop dur + sizing strict capital).

L'ordre temporel : Phase 8 (compréhension empirique stratégie) →
Phase 9 (préparation bascule réel). Logiquement inversé par rapport
au plan initial qui prévoyait Phase 7 = pré-PILOT.

Justification : tant qu'on ne sait pas pourquoi le bot ne génère
aucun trade, ouvrir Phase 9 PILOT preparation n'a pas de sens.

---

*Plan Phase 8 rédigé par Claude Strategist le 2026-05-14 post-DEC-032
+ confirmation Jean-Yves « GO brief module 32 ». **1 module core
audit B/C/D non-intrusif** (S-M 4-5h grâce cache reuse). Post-DEC-033
= arbitrage Jean-Yves selon hypothèse révélée (4 paths possibles).
53 cycles bidirectionnels #4-bis cumulés à préserver Phase 8.*
