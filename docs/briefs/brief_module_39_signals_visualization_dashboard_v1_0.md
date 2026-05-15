# Brief module 39 — Signals visualization dashboard (Phase 13 audit/visualisation) v1.0

**Phase** : 13 (audit/visualisation post-DEC-042 + DEC-041bis)
**Module** : 39 (`state/persistence.py` extension + `scripts/backfill_signals_historical.py` NEW + dashboard pages `/signals` + Plotly charts annotés)
**Auteur** : Claude Strategist
**Date** : 2026-05-15
**Statut** : Round 1 brief posé — attente Trader Agent #2 (Round 2 court ou GO Round 3 direct)

---

## §1. Contexte pivot stratégique Jean-Yves 2026-05-15

Post-module 37septies clarification (3 gaps confirmés : drawdown adaptive sous-estime + climax entry-side absent + sur-signalisation), Jean-Yves pivot stratégique :

> *« Je n'ai pas accès à trading view. On postpose la réponse aux questions à plus tard. Peux-tu préparer prompt pour agent trader pour qu'il implémente le module 39? L'idée est de visualiser comment l'agent trader détecte les opportunités de trade. En implémentant le module 39, je pourrai voir dans le dashboard (partie historique ou ailleurs?) s'il identifie correctement les patterns. »*

### Décisions impactantes

| Question pending Jean-Yves | Status |
|---|---|
| Module 37octies recalibration ciblée vs push tag v2.1.0 inchangé | **Différé** — décision informée post-visualisation |
| Module 38 exits LSL refonte | **Différé** — pas requis pour audit patterns d'entrée |
| Workflow validation Phase 13 (IBKR submission) | **Différé** — Phase 13 future post-audit |
| TradingView API embed | **Annulé** — Jean-Yves pas accès TradingView |

### Re-séquencement stratégique

- **Avant** : module 37octies → tag v2.1.0 → module 38 exits → module 39 IBKR
- **Maintenant** : **module 39 audit/visualisation** → décision informée recalibration OU tag → module 38 → module 39 extension IBKR

---

## §2. Mission module 39 audit/visualisation

**Objectif** : permettre à Jean-Yves de visualiser dans le dashboard tous les signaux détectés par le bot v2.0 calibré (DEC-042) sur historique complet (univers européen + US 2010-2024), avec charts Plotly annotés natifs + détails sections 1-9 + boutons Validate/Reject pour annotation chartiste.

**Pas de TradingView** : utiliser Plotly natif (déjà intégré dashboard Phase 5 + module 14 reporting).

**Pas de IBKR submission** : différé Phase 13 future (module 39b ou similaire).

---

## §3. Scope module 39 (7 composants)

### §3.1. Item 1 — Persistance SQLite `signals` table

Étendre `src/trader_bot/state/persistence.py` avec nouvelle table `signals` :

```python
# state/persistence.py
SIGNALS_SCHEMA = """
CREATE TABLE IF NOT EXISTS signals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticker TEXT NOT NULL,
    market TEXT NOT NULL,                -- "EURONEXT_PARIS", "NASDAQ", etc.
    date_bo_weekly TEXT NOT NULL,        -- ISO date semaine BO
    date_bo_daily TEXT,                  -- ISO date candle daily détectée (daily-aware loop)
    pattern_type TEXT NOT NULL,          -- "TA" / "TB"
    pivot_eur REAL NOT NULL,
    entry_eur REAL NOT NULL,
    stop_loss_eur REAL NOT NULL,
    r_amplitude_eur REAL NOT NULL,
    r1_target_eur REAL,
    r2_target_eur REAL,
    r3_target_eur REAL,
    -- Sub-conditions Filter B
    b1_trend_gain_pct REAL,
    b1_sma_alignment INTEGER,             -- bool
    b2_personnalite_count INTEGER,
    b3_drawdown_pct REAL,
    b4_pivot_touches INTEGER,
    b5_bb_slope_pct REAL,
    b5_bb_cv REAL,
    b6_amplitude_pct REAL,
    -- Sub-conditions Filter C (daily candle détectée)
    c1_distance_pivot_pct REAL,
    c2_vol_ratio REAL,
    c3_body_to_range REAL,
    c3_green_candle INTEGER,              -- bool
    c4_regle_1_1_ratio REAL,
    -- Sub-conditions Filter D
    d3_pass_through INTEGER,              -- bool
    d6_avg_volume_20d INTEGER,
    -- JSON détails complets
    sub_conditions_details_json TEXT,    -- JSON brut tous sub-conditions
    -- Métadata
    charter_version TEXT NOT NULL DEFAULT 'v2.0',
    detected_at TIMESTAMP NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_signals_ticker ON signals(ticker);
CREATE INDEX IF NOT EXISTS idx_signals_date_bo ON signals(date_bo_weekly);
CREATE INDEX IF NOT EXISTS idx_signals_pattern_type ON signals(pattern_type);
"""

VALIDATIONS_SCHEMA = """
CREATE TABLE IF NOT EXISTS signal_validations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    signal_id INTEGER NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('pending', 'validated', 'rejected', 'traded')),
    notes TEXT,
    validated_at TIMESTAMP,
    validated_by TEXT,                   -- "jean_yves" par défaut
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (signal_id) REFERENCES signals(id)
);
"""
```

**Méthodes** :
- `persist_signal(signal_data: dict) -> int` : insert signal, retourne ID
- `list_signals(filters: dict) -> list[Signal]` : liste avec filtres ticker/pattern/date/status
- `get_signal_by_id(signal_id: int) -> Signal` : détail
- `update_validation(signal_id: int, status: str, notes: str)` : update validation

**Effort** : S ~2h

### §3.2. Item 2 — Script backfill historique

`scripts/backfill_signals_historical.py` NEW :

```python
"""
Backfill signaux historiques : run v2.0 calibré sur univers + période, persister SQLite.

Usage:
    python scripts/backfill_signals_historical.py \
        --universe configs/universe_european_full.yaml \
        --start 2010-01-01 \
        --end 2024-12-31 \
        --charter-version v2.0
"""
```

Logique :
- Charger univers (e.g. universe_european_full.yaml)
- Pour chaque ticker, fetch yfinance daily + weekly historique
- Run `evaluate_filter_b/c/d_v2` sur chaque semaine candidate
- Pour chaque DETECTED, construire signal_data + persist SQLite
- Stats finales : N signaux détectés, par ticker, par pattern, par bourse

**Effort** : S ~2h

### §3.3. Item 3 — Page `/signals` dashboard liste + filtres

`src/trader_bot/dashboard/endpoints/signals.py` NEW + templates :

```python
@router.get("/signals", response_class=HTMLResponse)
def signals_list(
    ticker: Optional[str] = None,
    pattern_type: Optional[str] = None,
    status: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
):
    signals = persistence.list_signals(filters)
    return templates.TemplateResponse("signals_list.html", {...})
```

Template `templates/signals_list.html` :
- Table sortable signaux (ticker, date BO, pattern type, pivot, entry, status)
- Filtres en haut : dropdowns
- Pagination si > 100 signaux
- Lien clickable chaque ligne → `/signals/{id}` détail

**Effort** : S ~2h

### §3.4. Item 4 — Page `/signals/{id}` détail + chart Plotly annoté

`src/trader_bot/dashboard/endpoints/signals.py` extension :

```python
@router.get("/signals/{signal_id}", response_class=HTMLResponse)
def signal_detail(signal_id: int):
    signal = persistence.get_signal_by_id(signal_id)
    weekly_data = fetch_or_cache_ohlcv(signal.ticker, period="weekly")
    daily_data = fetch_or_cache_ohlcv(signal.ticker, period="daily")
    chart_html = build_plotly_chart(signal, weekly_data, daily_data)
    return templates.TemplateResponse("signal_detail.html", {
        "signal": signal,
        "chart_html": chart_html,
        ...
    })
```

**Chart Plotly annoté** — fonction `build_plotly_chart(signal, weekly, daily)` :

```python
def build_plotly_chart(signal: Signal, weekly: pd.DataFrame, daily: pd.DataFrame) -> str:
    """
    Build Plotly figure avec annotations LSL pattern :
    - Subplot 1 : weekly candlestick + SMA20 + BB upper/lower
        + ligne horizontale pivot (rouge dashed)
        + zone micro base (rectangle semi-transparent jaune)
        + flèche annotation breakout candle weekly
        + ligne entry (vert)
        + ligne stop loss (rouge)
        + lignes R1/R2/R3 (vert clair pointillé)
    - Subplot 2 : daily candlestick zoom semaine BO ±2 sem
        + flèche annotation breakout candle daily précise (date_bo_daily)
        + volumes en barres bas
    """
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots

    fig = make_subplots(rows=2, cols=1, shared_xaxes=False,
                        subplot_titles=("Weekly view", "Daily zoom BO"))

    # Subplot 1 weekly
    fig.add_trace(go.Candlestick(...), row=1, col=1)
    fig.add_hline(y=signal.pivot_eur, line_dash="dash", line_color="red",
                  annotation_text=f"Pivot {signal.pivot_eur}€", row=1, col=1)
    fig.add_vrect(x0=micro_base_start, x1=micro_base_end, fillcolor="yellow",
                  opacity=0.2, line_width=0, annotation_text="Micro base", row=1, col=1)
    fig.add_annotation(x=signal.date_bo_weekly, y=signal.entry_eur,
                       text="BO weekly", arrowhead=2, row=1, col=1)
    fig.add_hline(y=signal.entry_eur, line_color="green", annotation_text="Entry", row=1, col=1)
    fig.add_hline(y=signal.stop_loss_eur, line_color="red", annotation_text="Stop", row=1, col=1)
    fig.add_hline(y=signal.r1_target_eur, line_dash="dot", line_color="lightgreen",
                  annotation_text="R1", row=1, col=1)
    # ... R2, R3

    # Subplot 2 daily zoom
    fig.add_trace(go.Candlestick(...), row=2, col=1)
    fig.add_annotation(x=signal.date_bo_daily, ..., text="BO daily", arrowhead=2, row=2, col=1)

    return fig.to_html(include_plotlyjs="cdn", full_html=False)
```

Template `templates/signal_detail.html` :
- Header : ticker + pattern type + date BO + verdict
- Chart Plotly embed (raw HTML)
- Tableau sections 1-9 (format BLIND test) sous le chart
- Boutons [✓ Valider] [✗ Rejeter] [📝 Notes]
- Lien retour `/signals`

**Effort** : M ~4-5h

### §3.5. Item 5 — Tableau sections 1-9 sous chart

Réutilise format du brief module 37septies :
- Section 1 : Identification visuelle pattern
- Section 2 : Pivot identifié
- Section 3 : Bandes Bollinger stables
- Section 4 : Micro base serrée
- Section 5 : Breakout semaine BO + daily candle
- Section 6 : Plan trade hypothétique (entry/stop/R/R1/R2/R3)
- Section 7 : Exit hypothétique (non requis si module 38 pas livré — placeholder)
- Section 8 : Gain réalisé hypothétique (non requis idem)
- Section 9 : Justification globale bot

**Effort** : S ~1h (rendering depuis SQLite déjà persisté)

### §3.6. Item 6 — Boutons Validate/Reject + Notes + persistance

```python
@router.post("/signals/{signal_id}/validate")
def validate_signal(signal_id: int, notes: str = Form(...)):
    persistence.update_validation(signal_id, "validated", notes, validated_by="jean_yves")
    return RedirectResponse(url=f"/signals/{signal_id}", status_code=303)

@router.post("/signals/{signal_id}/reject")
def reject_signal(signal_id: int, notes: str = Form(...)):
    persistence.update_validation(signal_id, "rejected", notes, validated_by="jean_yves")
    return RedirectResponse(url=f"/signals/{signal_id}", status_code=303)
```

Template avec form HTML :
```html
<form action="/signals/{{ signal.id }}/validate" method="POST">
    <textarea name="notes" placeholder="Notes optionnelles">{{ existing_notes or '' }}</textarea>
    <button type="submit">✓ Valider</button>
</form>
<form action="/signals/{{ signal.id }}/reject" method="POST">
    <textarea name="notes" placeholder="Pourquoi rejeté">{{ existing_notes or '' }}</textarea>
    <button type="submit">✗ Rejeter</button>
</form>
```

**Effort** : S ~2h

### §3.7. Item 7 — Lien depuis page `/history` vers `/signals`

Extension page `/history` existante (Phase 5 module 25) :
- Ajouter section "Historique signaux détectés" en haut
- Tableau résumé : N signaux total / N validés / N rejetés / N pending
- Lien "Voir tous les signaux" → `/signals`

**Effort** : XS ~30 min

---

## §4. Effort total module 39 audit/visualisation

**M ~13-14h Trader** :

| Item | Effort |
|---|---|
| 1. Persistance SQLite `signals` table | S ~2h |
| 2. Script backfill historique | S ~2h |
| 3. Page `/signals` liste + filtres | S ~2h |
| 4. Page `/signals/{id}` détail + Plotly chart annoté | M ~4-5h |
| 5. Tableau sections 1-9 sous chart | S ~1h |
| 6. Boutons Validate/Reject + Notes + persistance | S ~2h |
| 7. Lien depuis `/history` | XS ~30 min |
| **Total** | **M ~13-14h** |

---

## §5. Conditions DEC-044 acceptance

1. ✅ Persistance SQLite `signals` + `signal_validations` tables fonctionnelles
2. ✅ Script `backfill_signals_historical.py` opérationnel sur univers européen + US 2010-2024
3. ✅ Page `/signals` dashboard liste + filtres
4. ✅ Page `/signals/{id}` détail + chart Plotly weekly + daily annoté
5. ✅ Annotations chart : pivot, micro base, BO weekly/daily, entry, stop, R1/R2/R3
6. ✅ Tableau sections 1-9 sous chart
7. ✅ Boutons Validate/Reject + Notes persistence
8. ✅ Lien depuis page `/history` vers `/signals`
9. ✅ Tests E2E workflow (backfill → liste → détail → validate → SQLite stocké)
10. ✅ 0 régression Phase 2-3 (charter v1.1 default préservé)
11. ✅ Coverage modules dashboard + state ≥ 85%
12. ✅ Ruff + mypy clean

### Decision tree post-Round 3

**Si conditions 1-12 toutes MET** :
→ DEC-044 « workflow visualisation patterns opérationnel »
→ Jean-Yves utilise dashboard pour audit visuel signaux historiques
→ **Décision propriétaire informée sur Phase 12octies** :
  - Si patterns chartiste majoritairement OK → push tag v2.1.0 + module 38 exits LSL
  - Si trop faux positifs → module 37octies recalibration ciblée AVANT tag
  - Si mélangé → discussion structurée fact-based

---

## §6. Workflow attendu Jean-Yves post-livraison

```
1. Lance dashboard : launch_dashboard.bat (Windows)
2. Ouvre http://localhost:8000/signals
3. Liste tous les signaux historiques détectés par bot v2.0 calibré
4. Filtre ex. par ticker "COR.LS" ou "ADOC.PA" pour audit
5. Clique signal → /signals/{id}
6. Voit chart Plotly weekly + daily annoté :
   - Ligne pivot
   - Zone micro base
   - Flèche breakout candle
   - Lignes entry/stop/R1/R2/R3
7. Lit tableau sections 1-9 sous chart
8. Jugement chartiste personnel :
   - "OK" → bouton [✓ Valider] + note
   - "Faux positif" → bouton [✗ Rejeter] + note explicative
9. Itère sur 50-200 signaux selon temps disponible
10. Synthèse mentale : "Le bot identifie correctement les patterns ?"
11. Décision Phase 12octies informée
```

---

## §7. Pre-conditions Round 3

1. Charter v2.0 calibré (DEC-042) — ✅ livré module 37quinquies
2. Helpers `evaluate_filter_b/c/d_v2` opérationnels — ✅ livré module 37bis/37quater
3. Module 14 reporting Plotly — ✅ livré DEC-014/015 (réutilisable patterns)
4. Dashboard Phase 5 architecture — ✅ livré DEC-024/025/026/027

**Aucune dépendance** module 38 exits OU module 37octies recalibration.

---

## §8. Rappels critiques

- **GF-1** : no push sans Jean-Yves — worktree only
- **GF-8 #4-bis** : grep authoritative avant implémentation
- **PAS de TradingView** : Plotly natif uniquement (Jean-Yves pas accès TradingView)
- **PAS de IBKR submission** : différé Phase 13 future
- **PAS de module 38 exits** requis : visualisation patterns d'entrée seulement
- **Sections 7-8 sections (Exit / Gain)** : placeholders si module 38 pas livré
- **`charter_version="v2.0"`** explicit dans backfill
- **0 régression Phase 2-3** : tests v1.1 préservés

---

## §9. Méta-contexte

**Module 39 = pivot stratégique outil de calibration informée**.

Au lieu d'itérer en BLIND test sur 1 ticker, Jean-Yves obtient :
- Inventaire visuel complet patterns identifiés bot sur univers européen + US 2010-2024
- Annotations chartiste personnelles persistées (validations / rejets / notes)
- Base décisionnelle solide pour arbitrage module 37octies vs push tag v2.1.0

**Module 39 prépare aussi l'infrastructure pour Phase 13 future** :
- Tables SQLite `signals` + `signal_validations` réutilisables
- Pages dashboard `/signals` + `/signals/{id}` extensibles
- Plotly chart pattern réutilisable
- Module 39b future : ajout bouton "Placer ordre IBKR" + email récap quotidien

---

*Brief module 39 émis par Claude Strategist le 2026-05-15 post-pivot Jean-Yves « visualiser comment bot détecte opportunités avant décision Phase 12octies ». Pas de TradingView (Plotly natif). Pas de IBKR submission (Phase 13 future). Effort M ~13-14h Trader. Outil de calibration informée + base infrastructure Phase 13.*
