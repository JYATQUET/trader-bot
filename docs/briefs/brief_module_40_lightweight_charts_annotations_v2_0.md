# Brief module 40 — TradingView Lightweight Charts + annotations chartistes programmatiques v2.0

**Phase** : 13bis (extension dashboard signaux post-DEC-044)
**Module** : 40 (migration widget tv.js → Lightweight Charts + annotations 1/2a/2b/3 sur chart)
**Auteur** : Claude Strategist
**Date** : 2026-05-16
**Statut** : Round 1 brief posé — GO Round 2 pre-code review direct
**Remplace** : `brief_module_40_charting_library_annotations_v1_0.md` (Advanced Charts License Agreement incompatible avec usage trader-bot — pivot Lightweight Charts open source Apache 2.0)

---

## §1. Contexte mandat Jean-Yves + pivot v2.0

Post-DEC-044 + 3 rounds UX fixes (commits `7c6f55f` / `5829696` / `b22122f`),
le dashboard module 39 v2.0 affiche les signaux scorés et un widget
TradingView gratuit (`tv.js`). Limitations identifiées par Jean-Yves
2026-05-16 :

1. Annotations chartistes 1/2a/2b/3 affichées **en texte** sous le
   chart, pas **dessinées sur** le chart (flèches, labels, lignes).
2. Widget gratuit ne supporte pas `setVisibleRange()` — chart ne peut
   pas être centré sur la date du signal historique.
3. Certains tickers Euronext Brussels (JEN.BR, LOTB.BR) et Lisbon
   (COR.LS) ont des data feeds restreints dans le widget gratuit.

### Pivot v2.0 Lightweight Charts

Brief v1.0 ciblait **Advanced Charts** (ex Charting Library). Analyse
License Agreement (`v.0325.FAC Free Advanced Charts Agreement`) +
décision Jean-Yves 2026-05-16 → **pivot Lightweight Charts** :

- Advanced Charts License : *"intended for Implementations as a public
  access service (as a **free offering only**), and **not for private,
  personal or internal uses**"* → incompatible dashboard MVP local
  single-user, requires public+free deployment + TradingView audit
  rights (§4 License Agreement)
- Lightweight Charts : **Apache 2.0 open source**, npm install,
  redistribuable, zéro restriction usage privé/public/payant
- Site primas1.odoo.com créé pour permettre future application Advanced
  Charts si besoin (probabilité approbation ~60-75% post-website live)
- Trade-off : custom primitives requis pour rectangles (annotation 1) +
  lignes verticales (2a/2b) → +2-3h effort vs Advanced Charts, mais
  zéro friction d'accès + licence saine long terme

---

## §2. Mission

Migrer le widget `tv.js` actuel (DEC-044 Item 6) vers la **Lightweight
Charts library** (Apache 2.0, npm `lightweight-charts` 4.x) pour
permettre :

1. **Annotations programmatiques** sur le chart :
   - Marker arrowUp sur la candle BO (annotation 3)
   - Price line horizontale au niveau pivot (rouge dashed)
   - Lignes verticales aux dates 2a/2b (custom primitive)
   - Rectangle zone trend pré-base (custom primitive ou overlay)
   - Labels texte au-dessus de chaque annotation
2. **Centrage du chart** sur la date du signal historique via
   `timeScale().setVisibleRange({ from, to })`
3. **Contrôle complet** du chart via API JS (zoom, indicateurs, etc.)
4. **OHLCV depuis cache parquet** sans nouveau fetch yfinance

---

## §3. Pre-requis Trader

### §3.1. Installation Lightweight Charts

**Pas d'approbation requise** — library Apache 2.0 publique.

Deux options d'intégration :
- **CDN** (simple, immédiat) :
  ```html
  <script src="https://unpkg.com/lightweight-charts@4.2.0/dist/lightweight-charts.standalone.production.js"></script>
  ```
- **Self-hosted** (production-ready, contrôle version) :
  ```bash
  npm install lightweight-charts@4.2.0
  # Copy dist/lightweight-charts.standalone.production.js to
  # src/trader_bot/dashboard/static/lightweight_charts/
  ```

**Recommandation Round 3** : CDN initialement (Item 1), self-host
si latence/disponibilité CDN problématique en prod.

### §3.2. Préservation de la régression DEC-044

Le widget `tv.js` actuel **reste fonctionnel** comme fallback. Feature
flag YAML pour bascule contrôlée :

```yaml
# configs/strategy_shl_us_v2.0.yaml — section dashboard (à ajouter)
dashboard:
  chart_engine: "lightweight_charts"   # "tv_js" (legacy) | "lightweight_charts"
```

Default : `lightweight_charts` post-installation, `tv_js` fallback si
le script CDN/static fail au load (JS try/catch + error handler).

---

## §4. Scope module 40 v2.0 (8 items, M-L ~10-15h Trader)

### Item 1 — Intégration Lightweight Charts CDN (S ~30 min)

- Ajouter le `<script>` CDN unpkg dans `templates/base.html` bloc
  `{% block lightweight_charts %}{% endblock %}` (similaire pattern
  `{% block plotly %}` existant)
- Activer le block uniquement sur `signal_detail.html`
- Test : `window.LightweightCharts` accessible côté JS

### Item 2 — Backend OHLCV API endpoint (M ~1-2h)

Lightweight Charts ne demande pas un Datafeed (vs Advanced Charts UDF) —
on push les données directement via `series.setData([...])`. Mais on
veut servir l'OHLCV historique depuis le cache parquet sans
re-rendering du template à chaque zoom.

Endpoint NEW `dashboard/endpoints/ohlcv.py` :

```python
@router.get("/api/ohlcv/{ticker}")
def get_ohlcv(
    ticker: str,
    from_date: str = Query(...),  # ISO YYYY-MM-DD
    to_date: str = Query(...),
    resolution: str = Query("W", regex="^(D|W)$"),
) -> dict:
    """Return OHLCV from parquet cache in Lightweight Charts format.

    Format : { candles: [{ time, open, high, low, close }, ...],
               volumes: [{ time, value, color }, ...] }
    Time = ISO YYYY-MM-DD string (LWC supports both ISO and Unix).
    """
    cache = OHLCVCache(Path("cache/ohlcv"))
    cached = cache.get(ticker, "daily" if resolution == "D" else "weekly")
    if cached is None:
        raise HTTPException(404, f"No cache for {ticker}")
    ohlcv, _actions, _meta = cached
    sliced = ohlcv.loc[from_date:to_date]
    candles = [
        {"time": idx.date().isoformat(),
         "open": float(row["open"]), "high": float(row["high"]),
         "low": float(row["low"]), "close": float(row["close"])}
        for idx, row in sliced.iterrows()
    ]
    volumes = [
        {"time": idx.date().isoformat(),
         "value": float(row["volume"]),
         "color": "#26a69a" if row["close"] >= row["open"] else "#ef5350"}
        for idx, row in sliced.iterrows()
    ]
    return {"candles": candles, "volumes": volumes}
```

### Item 3 — Backend : calculer + persister les 4 dates annotations (S ~2h)

**INCHANGÉ vs v1.0** — Schéma SQLite signals étendu avec 4 nouveaux
champs (additif strict, RFC-2 pattern) :

```sql
ALTER TABLE signals ADD COLUMN annotation_1_start_date TEXT;
ALTER TABLE signals ADD COLUMN annotation_1_end_date TEXT;
ALTER TABLE signals ADD COLUMN annotation_2a_date TEXT;
ALTER TABLE signals ADD COLUMN annotation_2b_date TEXT;
```

Modifier `strategy/scoring.py` pour calculer ces dates depuis les
fenêtres réelles utilisées par le scoring engine :
- `annotation_1_start_date` = `bo_weekly_date - b1.lookback_window` (trend pré-base)
- `annotation_1_end_date` = `annotation_2a_date`
- `annotation_2a_date` = `bo_weekly_date - b4.lookback_weeks` (début pattern, depuis pivot detection window)
- `annotation_2b_date` = `bo_weekly_date - 1 semaine` (micro base pré-BO)

Valeurs depuis YAML scoring config — pas hardcodés.

Modifier `scripts/backfill_signals_historical.py` pour persister ces
champs lors du backfill (et un script one-off `scripts/backfill_signal_annotations.py`
pour les signaux existants en SQLite).

### Item 4 — Frontend Lightweight Charts + annotations (M ~4-5h)

Refonte `templates/signal_detail.html` section Chart :

```html
<div id="lwc_chart_container" style="height: 800px; position: relative;"></div>

<script>
  (function() {
    const container = document.getElementById('lwc_chart_container');
    if (!window.LightweightCharts) {
      container.innerHTML = '<div class="alert alert-warning">Lightweight Charts CDN unavailable — fallback to tv.js</div>';
      // TODO: optionally re-init tv.js widget here
      return;
    }

    const chart = LightweightCharts.createChart(container, {
      width: container.clientWidth,
      height: 800,
      layout: { background: { color: '#ffffff' }, textColor: '#1a1a1a' },
      grid: { vertLines: { color: '#e3e8ef' }, horzLines: { color: '#e3e8ef' } },
      timeScale: { timeVisible: true, secondsVisible: false, borderColor: '#5b6b7c' },
      rightPriceScale: { borderColor: '#5b6b7c' },
    });

    const candleSeries = chart.addCandlestickSeries({
      upColor: '#26a69a', downColor: '#ef5350',
      borderVisible: false,
      wickUpColor: '#26a69a', wickDownColor: '#ef5350',
    });
    const volumeSeries = chart.addHistogramSeries({
      priceFormat: { type: 'volume' },
      priceScaleId: '',  // overlay on bottom
      scaleMargins: { top: 0.8, bottom: 0 },
    });

    // Compute date range : BO ± 2 ans pour annotation 1 visibilité.
    const boStr = "{{ signal.date_bo_weekly }}";
    const boDate = new Date(boStr + "T00:00:00Z");
    const fromDate = new Date(boDate.getTime() - 2 * 365 * 86400000);
    const toDate = new Date(boDate.getTime() + 6 * 30 * 86400000);

    // Fetch OHLCV from backend.
    fetch(`/api/ohlcv/{{ signal.ticker }}?from_date=${fromDate.toISOString().slice(0,10)}&to_date=${toDate.toISOString().slice(0,10)}&resolution=W`)
      .then(r => r.json())
      .then(data => {
        candleSeries.setData(data.candles);
        volumeSeries.setData(data.volumes);
        drawAnnotations(chart, candleSeries);
        chart.timeScale().setVisibleRange({
          from: fromDate.toISOString().slice(0,10),
          to: toDate.toISOString().slice(0,10),
        });
      })
      .catch(err => {
        console.error('OHLCV fetch failed', err);
        container.innerHTML = '<div class="alert alert-danger">Erreur chargement données.</div>';
      });

    function drawAnnotations(chart, series) {
      const meta = {
        anno_1_start: "{{ signal.annotation_1_start_date or '' }}",
        anno_1_end:   "{{ signal.annotation_1_end_date or '' }}",
        anno_2a:      "{{ signal.annotation_2a_date or '' }}",
        anno_2b:      "{{ signal.annotation_2b_date or '' }}",
        anno_3:       "{{ signal.date_bo_weekly }}",
        pivot:        "{{ signal.pivot_eur or 0 }}",
      };

      // 3. BO marker — arrow up green on the BO candle.
      series.setMarkers([{
        time: meta.anno_3,
        position: 'belowBar',
        color: '#16a34a',
        shape: 'arrowUp',
        text: '3 — BO',
      }, {
        time: meta.anno_2a,
        position: 'belowBar',
        color: '#1a73e8',
        shape: 'circle',
        text: '2a — Début pattern',
      }, {
        time: meta.anno_2b,
        position: 'belowBar',
        color: '#1a73e8',
        shape: 'circle',
        text: '2b — Fin pattern',
      }, {
        time: meta.anno_1_start,
        position: 'belowBar',
        color: '#ca8a04',
        shape: 'square',
        text: '1 — Début trend',
      }]);

      // Pivot horizontal line — red dashed.
      if (parseFloat(meta.pivot) > 0) {
        series.createPriceLine({
          price: parseFloat(meta.pivot),
          color: '#dc2626',
          lineWidth: 2,
          lineStyle: 2,  // dashed
          axisLabelVisible: true,
          title: `Pivot ${parseFloat(meta.pivot).toFixed(2)}€`,
        });
      }

      // Optional Round 3+ : custom primitives for vertical lines (2a/2b)
      // and rectangle zone (annotation 1 trend).
      // Initial Round 3 implementation : markers below bar (above) suffisant
      // pour MVP, custom primitives = future enhancement.
    }
  })();
</script>
```

**Notes implémentation Trader** :

- **Markers** (`setMarkers`) couvrent annotations 1/2a/2b/3 visuellement
  pour MVP — chaque marker = forme + label texte sur la candle datée.
- **Custom primitives** (lignes verticales + rectangle zone trend) :
  LWC v4+ supporte `ISeriesPrimitive` API mais complexité +2-3h. Pour
  MVP, markers + price line suffisent. Si Jean-Yves demande après audit
  visuel → Round 4 custom primitives.
- **Volume sous-graphe** : `priceScaleId: ''` + `scaleMargins` pour
  overlay bas.
- **Pas de Bollinger Bands MVP** : peut être ajouté Round 4 si Jean-Yves
  demande (calcul Python côté backend + `addLineSeries`).

### Item 5 — Pine Script alternatif (optionnel, S ~2h)

**INCHANGÉ vs v1.0** — Pine Script v6 publié (script privé partagé
via lien) pour Jean-Yves chartiste sur TradingView.com avec compte
gratuit. Input.time() pour les 4 dates 1/2a/2b/3.

Pas obligatoire dans Module 40 — différable si LWC suffit dashboard.

### Item 6 — Tests (S ~1-2h)

- `tests/dashboard/test_ohlcv_api.py` — endpoint `/api/ohlcv/{ticker}`
  - 200 OK + format candles/volumes attendu
  - 404 si ticker pas en cache
  - 422 si dates invalides
- `tests/dashboard/test_signal_detail_lwc.py` — render template
  - `<script src="...lightweight-charts...">` présent
  - Feature flag `chart_engine: "tv_js"` → ancien widget tv.js rendu
- Tests régression existants : 0 régression Phase 5 DEC-024 + DEC-044

### Item 7 — Documentation utilisateur (XS ~30 min)

- Mettre à jour `launch_dashboard.bat` ou README dashboard :
  - Mention Lightweight Charts CDN (pas d'install local sauf production)
  - Feature flag `chart_engine` documenté
  - Fallback automatique tv.js si CDN indisponible
- Pas de doc License Agreement (Apache 2.0 standard, pas de
  contrainte d'usage)

### Item 8 — Commit + handoff (XS ~30 min)

Format commit habituel + entry `bridge/inbox-strategist.md` avec verdict.

---

## §5. Conditions DEC-045 acceptance (11 critères)

1. ✅ Lightweight Charts CDN intégré via `{% block lightweight_charts %}`
2. ✅ Endpoint `/api/ohlcv/{ticker}` fonctionnel (200/404/422)
3. ✅ Backend persiste les 4 dates annotations dans SQLite signals
4. ✅ Backfill script + script one-off pour signaux existants
5. ✅ Frontend signal_detail.html charge Lightweight Charts + dessine
   markers 1/2a/2b/3 + price line pivot
6. ✅ `timeScale().setVisibleRange()` centre le chart sur BO ± 2 ans
7. ✅ Feature flag YAML `chart_engine` permet fallback tv.js
8. ✅ Tests E2E nouveaux (OHLCV API + LWC render) ≥ 8
9. ✅ 0 régression Phase 2-3 (charter_version="v1.1" default préservé)
10. ✅ Coverage modules dashboard ≥ 85%
11. ✅ Ruff + mypy clean

### Decision tree post-Round 3

**Si conditions 1-11 toutes MET** :
→ DEC-045 « Lightweight Charts + annotations programmatiques »
→ Jean-Yves audit signaux avec annotations sur le chart
→ Décision propriétaire post-audit (Round 4 custom primitives lignes
  verticales/rectangle ? Bollinger Bands ? Pine Script publié ?)

**Si CDN unpkg indisponible / réseau coupé** :
→ Fallback automatique tv.js (feature flag chart_engine="tv_js")
→ Round 3.1 : self-host lightweight-charts.standalone.production.js
  dans `src/trader_bot/dashboard/static/lightweight_charts/`

---

## §6. Effort estimé

**M-L ~10-15h Trader** :

| Item | Effort | Vs v1.0 (Advanced Charts) |
|---|---|---|
| 1. CDN integration | XS ~30 min | -30 min (vs static assets ZIP) |
| 2. Backend OHLCV API (vs UDF Datafeed) | M ~1-2h | -1h (LWC plus simple) |
| 3. Backend dates annotations persistence | S ~2h | Inchangé |
| 4. Frontend LWC + annotations (markers + price line) | M ~4-5h | +1-2h (custom primitives Round 4) |
| 5. Pine Script alternatif (optionnel) | S ~2h | Inchangé |
| 6. Tests | S ~1-2h | Inchangé |
| 7. Documentation | XS ~30 min | Inchangé |
| 8. Handoff + commit | XS ~30 min | Inchangé |
| **Total** | **M-L ~10-15h** | Similaire (rebalancé) |

---

## §7. Rappels critiques

- **GF-1** : no push sans Jean-Yves — worktree only
- **GF-8 #4-bis** : grep authoritative avant implémentation
- **Préservation widget tv.js** : feature flag fallback obligatoire
- **OHLCV depuis SQLite/parquet cache** : pas de nouveau fetch
  yfinance pendant rendering chart
- **Annotations basées sur dates persistées SQLite** (Item 3 backend)
  — pas de calcul JS approximatif
- **Lightweight Charts Apache 2.0** : redistribuable, pas de License
  Agreement à signer, pas d'audit TradingView, pas de branding
  obligatoire (mais courtoisie : laisser le copyright TradingView
  dans le bundle si self-host)
- **Pas de modifications scoring engine** dans ce module (out-of-scope
  ; recalibration Filter C obligatoire = module 41 futur)

---

## §8. Méta-contexte

Module 40 v2.0 = **finalisation visualisation chartiste**. Permet à
Jean-Yves de voir directement sur le chart Lightweight Charts les
annotations 1/2a/2b/3 calculées par le bot.

Combiné avec scoring 0-110 multi-critères (DEC-044), le dashboard
devient un outil de calibration informée + validation chartiste
efficace.

Post-Module 40, étapes possibles :
- **Module 40-bis** : custom primitives (lignes verticales 2a/2b +
  rectangle zone trend annotation 1) si Jean-Yves demande post-audit
- **Module 41** : recalibration scoring (Filter C obligatoire, durée
  pattern min, etc.) si audit visuel révèle des biais
- **Module 38** : exits LSL 6 tactiques (post Jean-Yves lock release
  DEC-019/020/024) → paper trading
- **Module 39bis** : workflow IBKR submission depuis dashboard (Phase
  13+ originale)
- **Module 40-ter (futur)** : si Jean-Yves obtient Advanced Charts
  license (site primas1.odoo.com live), migration LWC → Advanced
  Charts pour drawing tools utilisateur (out-of-scope court terme)

---

*Brief module 40 v2.0 émis par Claude Strategist le 2026-05-16 post-
trois rounds UX fixes module 39 v2.0 + Jean-Yves « Go module 40 » +
analyse License Agreement Advanced Charts (incompatible MVP private/
internal). Pivot Lightweight Charts Apache 2.0 retenu (vs Advanced
Charts License-locked). Site primas1.odoo.com créé pour future
upgrade Advanced Charts si besoin. Effort M-L ~10-15h Trader,
similaire au v1.0 mais rebalancé (CDN intégration plus simple, custom
primitives lignes verticales/rectangle différées en Round 4 si
demande Jean-Yves post-audit visuel).*
