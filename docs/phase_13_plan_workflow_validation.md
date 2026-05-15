# Phase 13 — Plan workflow validation dashboard (post-module 38 exits)

**Auteur** : Claude Strategist
**Date** : 2026-05-15
**Statut** : Plan documentaire pour Phase 13 future (post-module 38 + module 37octies si retenu)

---

## §1. Contexte mandat Jean-Yves 2026-05-15

Jean-Yves a clarifié ses préférences workflow validation post-test BLIND Corticeira :

> *« Mix de a et b? Possible d'utiliser l'api de trading view et d'inclure les graphiques des opportunités de trade dans le dashboard financier? »*
>
> *« J'aime bien aussi ta proposition "Action immédiate (validation/rejet stocké)" dans l'option B, à rajouter ds les idées pour la suite. »*
>
> *« On oublie par contre l'option C, aucun intérêt. Option d pas très utile si rapport journalier par email. »*
>
> *« Une fois le trade validé via le dashboard, il faudra facilement pouvoir placer l'ordre sur IBKR. »*

### Décisions documentées

| Option proposée Strategist | Décision Jean-Yves |
|---|---|
| (A) Liens TradingView clickables | ✅ RETENU (mix avec B) |
| (B) Dashboard charts annotés + validation/rejet stocké | ✅ RETENU |
| (C) PNG par signal | ❌ REJETÉ (aucun intérêt) |
| (D) Rapport PDF mensuel | ❌ REJETÉ (rapport journalier email suffit) |
| **(E) Bouton "Placer ordre IBKR" depuis dashboard** | ✅ **AJOUT Jean-Yves** |

---

## §2. Workflow cible Phase 13

```
SCAN VENDREDI SOIR (scheduler.jobs)
    ↓
SIGNAUX DÉTECTÉS → SQLite signals table
    ↓
EMAIL RÉCAP QUOTIDIEN samedi matin (alerts.py)
    ↓
DASHBOARD /signals → liste avec filtres
    ↓
CLIC SIGNAL → /signals/{id} :
    • TradingView widget embed (chart interactif)
    • Détails sections 1-9
    • Boutons [Valider] [Rejeter] [Notes]
    • Bouton [Placer ordre IBKR]
    ↓
PLACER ORDRE → preview + confirmation
    ↓
SUBMISSION via broker/orders.py + ib_paper.py
    ↓
POSITION trackée /positions
```

---

## §3. Scope Module 39 (Phase 13)

### 3.1. Composants

| # | Composant | Effort | Description |
|---|---|---|---|
| 1 | Wire signaux v2.0 → SQLite `signals` table | S ~2h | Persister chaque signal détecté avec sub_conditions JSON dans `state/persistence.py` table dédiée |
| 2 | Page `/signals` dashboard active | S ~2h | Liste signaux pending avec filtres (date, ticker, pattern type, bourse, status) |
| 3 | Page `/signals/{id}` détail + TradingView widget | M ~2-3h | Embed TradingView widget gratuit `tv.js` + détails sections 1-9 |
| 4 | Mapping ticker yfinance → TradingView symbol | XS ~1h | Table config YAML (e.g. `LOTB.BR` → `EURONEXT:LOTB`) |
| 5 | Boutons Validate/Reject + persistance | S ~2h | SQLite `validations` table : signal_id, status (pending/validated/rejected/traded), notes, timestamp |
| 6 | Bouton "Placer ordre IBKR" | M ~3-4h | Preview ordre (entry limit + OCA stop + R1 target 50%) + confirmation + submission via `broker/orders.py` + `ib_paper.py` (modules 15+16 livrés Phase 4) |
| 7 | Email récap quotidien samedi | S ~1-2h | Markdown email avec liens dashboard + résumé signaux + template Polymarket-inspired |
| **Total** | **M-L ~13-16h Trader** | |

### 3.2. TradingView widget embed — recherche technique

**TradingView Widget gratuit** :
- Script : `<script src="https://s3.tradingview.com/tv.js"></script>`
- Container : `<div id="tradingview_widget"></div>`
- Config JS :
```javascript
new TradingView.widget({
    "symbol": "EURONEXT:ADOC",
    "interval": "W",
    "container_id": "tradingview_widget",
    "width": 800,
    "height": 500,
    "theme": "light",
    "studies": ["BB@tv-basicstudies", "MA@tv-basicstudies"]
});
```

Limitations widget gratuit :
- Pas d'API pour récupérer données via cette intégration
- Bot continue d'utiliser yfinance pour ses calculs
- Widget = juste visualisation chartiste pour Jean-Yves

**Alternative TradingView Charting Library** :
- Plus puissant, customisable
- Compte développeur gratuit + clé API
- Effort intégration : 2-3h additionnels

**Recommandation** : Widget gratuit suffit pour usage personnel.

### 3.3. Mapping ticker yfinance → TradingView symbol

Table mapping `configs/tradingview_ticker_mapping.yaml` :

```yaml
# source: usage personnel Jean-Yves — mapping symbols TradingView
# Format : <yfinance_ticker>: <tradingview_symbol>

# Euronext Paris
ADOC.PA: EURONEXT:ADOC
DBV.PA: EURONEXT:DBV
DLT.PA: EURONEXT:DLT

# Euronext Bruxelles
LOTB.BR: EURONEXT:LOTB
PIC.BR: EURONEXT:PIC
JEN.BR: EURONEXT:JEN
RES.BR: EURONEXT:RES

# Xetra Allemagne
AOF.DE: XETR:AOF
HYQ.DE: XETR:HYQ

# Borsa Milano
DIB.MI: MIL:DIB
MTV.MI: MIL:MTV

# US NASDAQ/NYSE
PKBK: NASDAQ:PKBK
PPC: NASDAQ:PPC
SKX: NYSE:SKX
# ...
```

Fallback : si ticker pas dans mapping, lien externe TradingView search.

### 3.4. Soumission ordre IBKR depuis dashboard

**Flow** :

1. **Preview ordre** (frontend dashboard) :
   - Calcul position size : `quantity = (portfolio_value * 0.01) / R` (1% risk per trade par défaut, configurable)
   - Affichage récap : ticker, qty, entry limit, stop loss, R1 target
   - Estimation coût total (entry × qty + frais)

2. **Confirmation** :
   - Bouton « Confirmer et placer ordre »
   - Mode dégradé : si IBKR offline OR mode `BACKTEST` → simulation seule
   - Mode `PAPER_TRADING` : soumission IBKR paper account
   - Mode `PILOT` : soumission IBKR live (avec confirmation x2)

3. **Submission** via modules existants Phase 4 :
   - `broker/orders.py` : construction `StrategyOrder` → IB bracket OCA
   - `broker/ib_paper.py` : façade `place_order()` 
   - `state/persistence.py` : tracking ordre + statut

4. **Suivi** :
   - Status signal : validated → traded
   - Position apparaît dans `/positions`
   - Notifications alerts : ordre filled / partial / cancelled

---

## §4. Pre-conditions Module 39 (Phase 13)

1. **Module 38 exits LSL refonte livré** (Phase 12octies post-Jean-Yves lock release DEC-019/020/024)
2. **Tag v2.1.0+ posé** (strategy LSL-faithful complète : filters + exits)
3. **Module 37octies recalibration ciblée livré** (si retenu post-37septies BLIND test)
4. **Paper trading IBKR opérationnel** (modules 15/16 livrés Phase 4)

---

## §5. Effort total Phase 13

**Module 39** : M-L ~13-16h Trader

Découpe possible en sous-modules pour livraison incrémentale :
- Module 39a — Persistance signaux + page liste (S ~4h)
- Module 39b — Détail + TradingView widget + validate/reject (M ~5-6h)
- Module 39c — Soumission IBKR + email récap (M ~4-6h)

---

## §6. Conditions DEC-XXX acceptance Module 39 (à définir Phase 13)

1. ✅ Persistance SQLite signaux + validations
2. ✅ Page `/signals` opérationnelle avec filtres
3. ✅ Page `/signals/{id}` détail + TradingView widget embed
4. ✅ Mapping ticker yfinance → TradingView symbol
5. ✅ Boutons Validate/Reject + Notes
6. ✅ Bouton "Placer ordre IBKR" avec preview + confirmation
7. ✅ Email récap quotidien
8. ✅ Tests E2E workflow complet (signal → email → validation → IBKR ordre)
9. ✅ Mode dégradé (IBKR offline, BACKTEST)
10. ✅ Modes PAPER_TRADING vs PILOT distincts

---

## §7. Méta-contexte

**Phase 13 = ergonomie opérationnelle Jean-Yves** post strategy LSL-faithful complète.

Préserve les principes :
- Bot = screener high recall (DEC-042)
- Jean-Yves = validateur chartiste manuel + money manager
- Soumission IBKR = action immédiate facile depuis dashboard
- TradingView = outil visualisation préféré Jean-Yves (intégré via widget gratuit)

Pas un module critique pour fonctionnement technique du bot (modules 15-26 Phase 4-5 déjà livrés), mais **critique pour adoption opérationnelle** Jean-Yves.

---

*Plan Phase 13 module 39 workflow validation documenté par Claude Strategist le 2026-05-15 post-clarification Jean-Yves préférences (mix A+B + ordre IBKR + pas C/D). À implémenter post-module 38 exits LSL + module 37octies recalibration ciblée (si retenu). Effort M-L ~13-16h Trader.*
