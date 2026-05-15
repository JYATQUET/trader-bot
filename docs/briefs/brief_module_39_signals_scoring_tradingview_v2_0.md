# Brief module 39 v2.0 — Signals scoring 0-100 + TradingView widget + Dashboard audit

**Phase** : 13 (audit/visualisation avec scoring multi-critères + TradingView embed)
**Module** : 39 v2.0 (REMPLACE brief v1.0 `brief_module_39_signals_visualization_dashboard_v1_0.md` qui devient OBSOLETE)
**Auteur** : Claude Strategist
**Date** : 2026-05-15
**Statut** : Round 1 brief v2.0 posé — GO Round 3 direct

---

## §1. Contexte — pivot architectural MAJEUR Jean-Yves 2026-05-15

**Brief v1.0 OBSOLÈTE** — 2 changements fondamentaux Jean-Yves :

### Changement 1 — Architecture scoring 0-100 (NEW)

Jean-Yves :
> *« Au lieu de cocher toutes les cases (du permissif au plus restrictif), pq ne pas indiquer les différents critères qui sont remplis par l'opportunité? Plus il y a de critères remplis [...], meilleur est le score. On pourrait alors grâce à un curseur demander d'afficher toutes les opportunités avec un niveau de score de plus de X (ex: 75/100+). »*

**Cohérent LSL Miss_Monde p.7** (formateur cité) :
> *« Il faut donc sélectionner les actions qui ont, certes, ces 4 critères, mais sans pour autant en exiger une forme parfaite. »*

→ **11ème mea culpa Strategist STRUCTUREL** : architecture AND collective stricte v2.0 inadéquate vs LSL qualitatif multi-critères. Remplacement par scoring 0-100 fidèle pédagogie.

### Changement 2 — TradingView widget tv.js (pas Plotly)

Jean-Yves :
> *« J'aimerais que l'intégration de trading view soit optimale. On oublie plotty. »*

Widget TradingView gratuit `tv.js` = **pas de compte requis**. JS embed simple navigateur. Charts interactifs full-features.

### Statut Trader

Jean-Yves : *« Je n'ai pas encore lancé le module 39. »*

→ Brief v2.0 remplace v1.0 sans perte work. Trader démarre directement sur v2.0.

---

## §2. Mission module 39 v2.0

**Objectif** : permettre à Jean-Yves de visualiser dans le dashboard tous les signaux détectés par bot v2.0 + scoring 0-100, avec :
- **Slider filtre score min** (e.g. ≥ 75/100)
- **TradingView widget embed** (chart interactif)
- **Breakdown score par critère** (transparence)
- **Boutons Validate/Reject + Notes** (action immédiate persistée)

---

## §3. Architecture scoring v3.0 — schéma 100 points

### §3.1. Pondération par filtre

| Catégorie | Poids | Détail |
|---|---|---|
| **Filter B — Pattern Miss Monde** | **60 pts** | 6 critères × 10 pts |
| **Filter C — Breakout validation** | **30 pts** | 4 critères variables (10 + 10 + 5 + 5) |
| **Filter D — Defensive minimal** | **10 pts** | Liquidité |
| **Bonus / Malus** | **±10 pts** | TA/TB type bonus + anti-parabolic malus |
| **TOTAL** | **0-100 pts** | (avant bonus/malus) |

### §3.2. Filter B (60 pts) — détail par critère

| Critère | Pondération | Mode scoring | Source |
|---|---|---|---|
| **b1 trend haussière préalable** | 10 pts | 0 si gain <5% / 5 si 5-15% / 10 si >15% sur 13 sem | Miss_Monde p.6 + Boik |
| **b2 personnalité (barres fortes)** | 10 pts | 0 si 0 barre ≥5% / 5 si 1 barre / 10 si ≥2 barres | Miss_Monde p.3 critère 1 |
| **b3 pattern type (TA/TB)** | 10 pts | 10 si TA (drawdown ≥15%) OU TB (<10%) / 5 si zone grise 10-15% / 0 si non classifié | Miss_Monde p.2-7 + p.23 |
| **b4 pivot horizontal** | 10 pts | 0 si <2 touches / 5 si 2 touches / 10 si ≥3 touches | 5_elements p.2 + Miss_Monde |
| **b5 BB stables** | 10 pts | 0 si slope SMA20 >2%/sem / 5 si 1-2% / 10 si <1% | Miss_Monde p.5 critère 3 |
| **b6 micro base serrée** | 10 pts | 10 si amplitude <5% / 7 si 5-15% / 5 si 15-30% / 0 si >30% | Miss_Monde p.4 critère 2 |

### §3.3. Filter C (30 pts) — détail par critère

| Critère | Pondération | Mode scoring | Source |
|---|---|---|---|
| **c1 close > pivot** | 10 pts | 0 si <0.5% above / 5 si 0.5-2% / 10 si 2-5% | Breakouts p.27 |
| **c2 volume sur BO** | 10 pts | 0 si <1× MA20 / 5 si 1-1.5× / 10 si ≥1.5× | Miss_Monde p.5 critère 5 + Breakouts p.6 |
| **c3 belle chandelle** | 5 pts | 0 si red / 3 si green body <40% range / 5 si green body ≥40% | Breakouts p.27/53 |
| **c4 distance pivot (règle 1/1)** | 5 pts | 5 si ≤1× amplitude micro base / 3 si 1-2× / 0 si >2× (parabolic) | Sizer_le_R p.4 |

### §3.4. Filter D (10 pts) — défensif minimal

| Critère | Pondération | Mode scoring | Source |
|---|---|---|---|
| **d6 liquidité minimale** | 10 pts | 10 si vol_avg_20d ≥ 100 / 0 sinon (filtre absolu) | LSL liquidité pratique |

### §3.5. Bonus / Malus (±10 pts)

| Bonus / Malus | Effet | Critère | Source |
|---|---|---|---|
| **Bonus TA "1bis"** | +5 pts | TA + 1-2 barres fortes terminant la tasse (Miss_Monde "1bis") | Miss_Monde p.3 |
| **Bonus TB compression maximale** | +5 pts | TB + BB width CV < 0.20 (fluctuations très serrées) | Miss_Monde p.6 |
| **Malus parabolic** | -10 pts | Gain pré-base > 30% sur 24 sem (anti-pattern cluster C Corticeira) | Sortir_de_position p.428 climax run |

**Score final** : `score_base (0-100) + bonus - malus` → **clampé [0, 110]** (peut dépasser 100 avec bonus).

### §3.6. Niveaux d'opportunité — interprétation

| Score | Niveau | Action attendue |
|---|---|---|
| **≥ 90** | 🏆 Miss Monde quasi-parfaite | Priorité validation chartiste haute |
| **75-89** | ⭐ Bonne opportunité | À examiner sérieusement |
| **60-74** | ⚠️ Opportunité partielle | À examiner si peu de signaux meilleurs |
| **< 60** | ❌ Setup faible | Probablement ignorer |

### §3.7. Configuration YAML scoring

`configs/strategy_shl_us_v2.0.yaml` extension :

```yaml
# source: Jean-Yves mandat scoring 2026-05-15 + LSL Miss_Monde p.7

scoring:
  enabled: true
  total_max: 100

  filter_b_weights:
    b1_trend: 10
    b2_personnalite: 10
    b3_pattern_type: 10
    b4_pivot: 10
    b5_bb_stables: 10
    b6_micro_base: 10

  filter_c_weights:
    c1_close_above: 10
    c2_volume: 10
    c3_candle: 5
    c4_distance_pivot: 5

  filter_d_weights:
    d6_liquidity: 10

  bonus_malus:
    bonus_ta_1bis: 5
    bonus_tb_compression: 5
    malus_parabolic: -10

  # Levels thresholds for UI badges
  levels:
    miss_monde_quasi_parfaite: 90
    bonne_opportunite: 75
    partielle: 60
```

---

## §4. Scope module 39 v2.0 (8 items, M-L ~17-21h Trader)

### Item 1 — Refonte `strategy/filters_v2_lsl.py` scoring (M ~4-5h)

- Nouvelle dataclass `SignalScore` avec breakdown par critère + score total
- `evaluate_filter_b/c/d_v2` retournent maintenant `ScoreResult` (avec score 0-X + détails)
- Mode `charter_version="v2.0_scoring"` coexiste avec `"v2.0"` boolean (rétro-compat)
- Lecture YAML `scoring_weights` configurable

### Item 2 — Persistance SQLite signals avec score (S ~2-3h)

Schéma `state/persistence.py` extension :

```sql
CREATE TABLE signals (
    id INTEGER PRIMARY KEY,
    ticker TEXT, market TEXT,
    date_bo_weekly TEXT, date_bo_daily TEXT,
    pattern_type TEXT,
    pivot_eur REAL, entry_eur REAL, stop_loss_eur REAL,
    r_amplitude REAL, r1_target REAL, r2_target REAL, r3_target REAL,
    -- Scoring
    score_total INTEGER NOT NULL,           -- 0-110
    score_filter_b INTEGER,                  -- 0-60
    score_filter_c INTEGER,                  -- 0-30
    score_filter_d INTEGER,                  -- 0-10
    score_bonus INTEGER,                     -- 0-10
    score_malus INTEGER,                     -- 0-10
    score_breakdown_json TEXT,               -- JSON détail par critère
    -- Métadata
    charter_version TEXT DEFAULT 'v2.0_scoring',
    detected_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE signal_validations (
    id INTEGER PRIMARY KEY,
    signal_id INTEGER REFERENCES signals(id),
    status TEXT CHECK(status IN ('pending','validated','rejected','traded')),
    notes TEXT, validated_at TIMESTAMP, validated_by TEXT
);
```

### Item 3 — Script `scripts/backfill_signals_historical.py` (S ~2h)

Run v2.0 scoring sur univers européen + US 2010-2024, persister signaux SQLite. Args : `--universe`, `--start`, `--end`, `--charter-version v2.0_scoring`, `--min-score 0` (default).

### Item 4 — Mapping ticker yfinance → TradingView symbol (XS ~1h)

`configs/tradingview_ticker_mapping.yaml` NEW :

```yaml
# source: mapping yfinance → TradingView symbols (Jean-Yves mandat 2026-05-15)
mappings:
  # Euronext Paris
  ADOC.PA: EURONEXT:ADOC
  DBV.PA: EURONEXT:DBV
  DLT.PA: EURONEXT:DLT

  # Euronext Bruxelles
  LOTB.BR: EURONEXT:LOTB
  PIC.BR: EURONEXT:PIC
  JEN.BR: EURONEXT:JEN
  RES.BR: EURONEXT:RES
  FAGR.BR: EURONEXT:FAGR

  # Xetra Allemagne
  AOF.DE: XETR:AOF
  HYQ.DE: XETR:HYQ

  # Milano
  DIB.MI: MIL:DIB
  MTV.MI: MIL:MTV

  # NL Amsterdam
  VAL8.AS: EURONEXT:VAL8

  # US
  PKBK: NASDAQ:PKBK
  PPC: NASDAQ:PPC
  SKX: NYSE:SKX
  AXON: NASDAQ:AXON
  DLTR: NASDAQ:DLTR

  # Lisbon
  COR.LS: EURONEXT:COR

# Fallback : si ticker absent, format auto inferred from yfinance suffix
suffix_fallback:
  .PA: EURONEXT
  .BR: EURONEXT
  .AS: EURONEXT
  .LS: EURONEXT
  .IR: EURONEXT
  .DE: XETR
  .MI: MIL
  .MC: BME
  .SW: SIX
  .L: LSE
  .ST: OMXSTO
  # ...
```

Fonction utilitaire `ticker_yf_to_tv(yf_ticker: str) -> str`.

### Item 5 — Page `/signals` liste + filtres + **slider score** (S ~2-3h)

`dashboard/endpoints/signals.py` NEW + template :

- **Slider HTML score min** (0-100, default 75) → filtre signaux en temps réel
- Filtres : ticker, pattern type (TA/TB), date range, status (pending/validated/rejected)
- Tri par score desc default
- Colonnes table : ticker, date BO, pattern, **score (badge couleur selon level)**, status, action
- Pagination si > 100

Exemple slider HTML :
```html
<label>Score min : <span id="score_value">75</span>/100</label>
<input type="range" id="score_slider" min="0" max="100" value="75"
       hx-get="/signals" hx-trigger="change"
       hx-target="#signals_table">
```

### Item 6 — Page `/signals/{id}` détail + **TradingView widget tv.js** (M ~3-4h)

`dashboard/endpoints/signals.py` extension :

```python
@router.get("/signals/{signal_id}", response_class=HTMLResponse)
def signal_detail(signal_id: int):
    signal = persistence.get_signal_by_id(signal_id)
    tv_symbol = ticker_yf_to_tv(signal.ticker)
    bo_date_unix = int(datetime.fromisoformat(signal.date_bo_weekly).timestamp())
    return templates.TemplateResponse("signal_detail.html", {
        "signal": signal,
        "tv_symbol": tv_symbol,
        "tv_date_unix": bo_date_unix,
        ...
    })
```

Template `templates/signal_detail.html` :

```html
<h1>{{ signal.ticker }} — Score {{ signal.score_total }}/100
    <span class="badge {{ level_class }}">{{ level_label }}</span></h1>

<!-- TradingView widget embed -->
<div id="tradingview_widget" style="height:600px"></div>
<script src="https://s3.tradingview.com/tv.js"></script>
<script>
new TradingView.widget({
    "symbol": "{{ tv_symbol }}",
    "interval": "W",
    "container_id": "tradingview_widget",
    "studies": [
        "BB@tv-basicstudies",
        "MAExp@tv-basicstudies"
    ],
    "theme": "light",
    "autosize": true,
    "save_image": false,
    "details": true,
    "hotlist": false,
    "calendar": false
});
</script>

<!-- Score breakdown -->
<h2>Détail score {{ signal.score_total }}/100</h2>
<table>
  <tr><th>Critère</th><th>Score</th><th>Détail</th></tr>
  <!-- Filter B -->
  <tr><td>b1 Trend haussière</td><td>{{ score.b1 }}/10</td><td>Gain {{ b1_gain_pct }}% sur 13sem</td></tr>
  <tr><td>b2 Personnalité</td><td>{{ score.b2 }}/10</td><td>{{ b2_strong_bars }} barres ≥5%</td></tr>
  <!-- ... etc pour tous les 11 critères + bonus/malus -->
</table>

<!-- Sections 1-9 détails -->
[Format BLIND test module 37septies]

<!-- Boutons Validate/Reject -->
<form action="/signals/{{ signal.id }}/validate" method="POST">
  <textarea name="notes"></textarea>
  <button type="submit">✓ Valider</button>
</form>
<form action="/signals/{{ signal.id }}/reject" method="POST">
  <textarea name="notes"></textarea>
  <button type="submit">✗ Rejeter</button>
</form>
```

### Item 7 — Boutons Validate/Reject + Notes + persistance (S ~2h)

POST endpoints + form HTML (cf. brief v1.0 §3.6 réutilisé).

### Item 8 — Lien depuis `/history` vers `/signals` (XS ~30 min)

Extension page `/history` existante :
- Section "Historique signaux détectés" avec stats (N total, N validés, score moyen)
- Lien "Voir tous les signaux →" → `/signals`

---

## §5. Conditions DEC-044 acceptance

1. ✅ Refonte `evaluate_filter_b/c/d_v2` retour `ScoreResult` + breakdown
2. ✅ `charter_version="v2.0_scoring"` mode coexiste avec `"v2.0"` (rétro-compat)
3. ✅ YAML `scoring_weights` configurable
4. ✅ Tests scoring : ≥ 10 nouveaux tests (un par critère + bonus/malus)
5. ✅ Persistance SQLite `signals` + `signal_validations` avec score complet
6. ✅ Script `backfill_signals_historical.py` opérationnel
7. ✅ Mapping ticker yfinance → TradingView symbol (config + utility function)
8. ✅ Page `/signals` liste + filtres + **slider score min** (HTML/htmx ou JS vanilla)
9. ✅ Page `/signals/{id}` détail + **TradingView widget tv.js embed** + score breakdown + sections 1-9
10. ✅ Boutons Validate/Reject + Notes + persistance
11. ✅ Lien depuis `/history` vers `/signals`
12. ✅ Tests E2E workflow (backfill → liste avec slider → détail TradingView → validate)
13. ✅ 0 régression Phase 2-3 (charter_version="v1.1" default préservé)
14. ✅ Coverage dashboard + state + strategy ≥ 85%
15. ✅ Ruff + mypy clean

### Decision tree post-Round 3

**Si conditions 1-15 toutes MET** :
→ DEC-044 « workflow scoring + TradingView visualisation opérationnel »
→ Jean-Yves utilise dashboard pour audit signaux historiques avec slider score
→ **Décision propriétaire informée sur Phase 12octies** :
  - Si signaux ≥ 75 majoritairement OK chartiste → push tag v2.1.0 + module 38
  - Si encore beaucoup de faux positifs ≥ 75 → ajustement pondérations scoring OU recalibration ciblée

---

## §6. Workflow attendu Jean-Yves

```
1. launch_dashboard.bat (Windows)
2. http://localhost:8000/signals
3. Slider en haut : "Score min" curseur (default 75)
4. Liste signaux historiques triés par score desc, filtrés ≥ 75
5. Filtre additionnel ex. ticker "COR.LS" → 6 signaux visibles
6. Clic signal cluster B (score probable ~92) → /signals/{id}
7. TradingView widget s'affiche avec chart Corticeira interactif
   - Tu zoomes, dessines, compares indicateurs sur ton chart habituel
8. En dessous : breakdown score 92/100
   - b1: 10/10 (gain +47%)
   - b2: 10/10 (3 barres fortes)
   - b3: 10/10 (TB drawdown 11.4%)
   - b4: 10/10 (3 touches pivot)
   - b5: 10/10 (slope 0.5%/sem)
   - b6: 7/10 (amplitude 8%)
   - c1: 10/10, c2: 10/10, c3: 5/5, c4: 5/5
   - d6: 10/10
   - Bonus TB compression: +5
   - Total: 92/100
9. Sections 1-9 détails sous breakdown
10. Bouton [✓ Valider] + notes "TB clean BO 2013-11"
11. Itère sur autres signaux selon score
```

---

## §7. Effort estimé module 39 v2.0

**M-L ~17-21h Trader** :

| Item | Effort |
|---|---|
| 1. Refonte filters_v2_lsl.py scoring + tests | M ~4-5h |
| 2. Persistance SQLite signals avec score | S ~2-3h |
| 3. Script backfill historique | S ~2h |
| 4. Mapping ticker yfinance → TradingView | XS ~1h |
| 5. Page /signals + filtres + slider score | S ~2-3h |
| 6. Page /signals/{id} + TradingView widget + breakdown | M ~3-4h |
| 7. Boutons Validate/Reject + Notes | S ~2h |
| 8. Lien depuis /history | XS ~30 min |
| **Total** | **M-L ~17-21h** |

---

## §8. Workflow Round 2

Brief scope clair → **GO Round 3 direct possible**.

Sinon Round 2 court :
1. Grep `strategy/filters_v2_lsl.py` actuel (signatures evaluate_*_v2)
2. Sanity check TradingView widget tv.js (test embed simple)
3. Vérifier dashboard FastAPI Phase 5 architecture extensible
4. Verdict READY / RFC / BLOQUÉ

---

## §9. Rappels critiques

- **GF-1** : no push sans Jean-Yves — worktree only
- **PAS de Plotly** — TradingView widget tv.js uniquement (mandat Jean-Yves)
- **PAS de IBKR submission** — Phase 13+ future
- **Sections 7-8 (exit/gain)** : placeholders si module 38 pas livré
- **Scoring 0-100 + bonus/malus** = nouveau mode `charter_version="v2.0_scoring"`
- **Mode v2.0 boolean** (DEC-042 actuel) **préservé pour rétro-compat** (callers existants)
- **Tests v1.1 strategy** préservés intégralement (régression 0)
- **Source-traceability stricte** : chaque pondération annotée YAML avec source LSL
- **Brief v1.0 OBSOLÈTE** — celui-ci v2.0 REMPLACE

---

## §10. Méta-contexte

**Module 39 v2.0 = pivot architectural fondamental** : passage AND collective → scoring multi-critères fidèle LSL Miss_Monde p.7.

**11ème mea culpa Strategist structurel** acquitté (v2.0 AND collective inadéquat vs LSL qualitatif).

**Préparation Phase 13+** :
- Tables SQLite signals avec score réutilisables IBKR submission future
- Pages dashboard extensibles (ajout boutons IBKR)
- TradingView widget intégré durable

**Test décisif post-module 39 v2.0** :
- Jean-Yves audit visuel signaux ≥ score X
- Si patterns chartiste OK → push tag v2.1.0 + module 38 exits
- Si encore problèmes → ajustement pondérations scoring (M ~1-2h) OU recalibration ciblée

---

*Brief module 39 v2.0 émis par Claude Strategist le 2026-05-15 post-pivot architectural Jean-Yves (scoring 0-100 + TradingView widget, REMPLACE brief v1.0 obsolète). 11ème mea culpa Strategist structurel (AND collective vs LSL qualitatif multi-critères). Effort M-L ~17-21h Trader. Trader pas encore lancé → démarrage direct sur v2.0.*
