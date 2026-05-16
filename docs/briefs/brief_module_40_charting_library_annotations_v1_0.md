# Brief module 40 — TradingView Charting Library + annotations chartistes programmatiques v1.0

**Phase** : 13bis (extension dashboard signaux post-DEC-044)
**Module** : 40 (migration widget tv.js → Charting Library + annotations 1/2a/2b/3 sur chart)
**Auteur** : Claude Strategist
**Date** : 2026-05-16
**Statut** : Round 1 brief posé — GO Round 3 direct possible

---

## §1. Contexte mandat Jean-Yves

Post-DEC-044 + 3 rounds UX fixes (commits 7c6f55f / 5829696 / b22122f),
le dashboard module 39 v2.0 affiche les signaux scorés et un widget
TradingView gratuit (`tv.js`). Limitations identifiées par Jean-Yves
2026-05-16 :

1. Annotations chartistes 1/2a/2b/3 affichées **en texte** sous le
   chart, pas **dessinées sur** le chart (flèches, labels, lignes).
2. Widget gratuit ne supporte pas `setVisibleRange()` — chart ne peut
   pas être centré sur la date du signal historique.
3. Certains tickers Euronext Brussels (JEN.BR, LOTB.BR) et Lisbon
   (COR.LS) ont des data feeds restreints dans le widget gratuit.

Jean-Yves « Go module 40 » 2026-05-16 → migration TradingView
**Charting Library** (voie A retenue précédemment).

---

## §2. Mission

Migrer le widget `tv.js` actuel (DEC-044 Item 6) vers la **TradingView
Charting Library** (open source, gratuite, demande d'accès simple) pour
permettre :

1. **Annotations programmatiques** sur le chart : flèches, labels,
   lignes verticales, rectangles aux dates 1/2a/2b/3.
2. **Centrage du chart** sur la date du signal historique via
   `setVisibleRange()`.
3. **Contrôle complet** du chart via API JS (zoom, indicateurs,
   timeframe, etc.).

---

## §3. Pre-requis Trader

### §3.1. Charting Library Access Request

⚠️ **TradingView a rebrandé "Charting Library" en "Advanced Charts"** (constaté
2026-05-16, ancien lien `/charting-library/` retourne 404).

Action Jean-Yves OU Trader :
1. Aller sur **https://www.tradingview.com/advanced-charts/**
   (alternative comparatif : https://www.tradingview.com/free-charting-libraries/)
2. Cliquer "Get the library" / formulaire d'accès
3. Remplir le formulaire (usage personnel OK, projet non-commercial)
4. Le repository est **privé sur GitHub** — accès accordé par invitation
   GitHub repo après approbation TradingView case-by-case (typiquement
   1-3 jours)

Doc officielle : https://www.tradingview.com/charting-library-docs/

Une fois l'invitation GitHub acceptée, cloner le repo et extraire les
assets dans `src/trader_bot/dashboard/static/charting_library/` (à créer).

⚠️ **Restrictions licence** :
- Library **non redistribuable** (interdit de pousser les assets sur un
  repo public GitHub)
- Si trader-bot est poussé sur GitHub public un jour (GF-1 actuellement
  no push) : ajouter `src/trader_bot/dashboard/static/charting_library/`
  au `.gitignore`
- Usage non-commercial OK pour notre cas (Jean-Yves SRL personnel)

### §3.2. Préservation de la régression DEC-044

Le widget tv.js actuel **reste fonctionnel** pour les tickers non-Brussels
et comme fallback. Le mode Charting Library est ajoutable en feature
flag YAML :

```yaml
# configs/strategy_shl_us_v2.0.yaml — section dashboard
dashboard:
  chart_engine: "charting_library"   # "tv_js" (legacy) | "charting_library"
```

Default : `charting_library` post-installation, `tv_js` fallback si
les assets ne sont pas trouvés.

---

## §4. Scope module 40 (8 items, M-L ~10-15h Trader)

### Item 1 — Static assets Charting Library (S ~1h)

- Créer `src/trader_bot/dashboard/static/charting_library/`
- Extraire les assets téléchargés (JS, CSS, librairies)
- Configurer FastAPI pour servir les statics : `app.mount("/static",
  StaticFiles(directory="src/trader_bot/dashboard/static"))`
- Vérifier que `bundles/`, `charting_library.standalone.js`, etc.
  sont accessibles

### Item 2 — UDF Datafeed mock (M ~2-3h)

Charting Library demande un datafeed. Plusieurs options :
- (a) UDF datafeed pointant vers un endpoint FastAPI custom qui sert
  les OHLCV depuis SQLite/cache parquet (préférable)
- (b) Mode "saveload_url" + sandbox datafeed officiel TradingView
  (pour démarrer rapidement)

**Recommandation** : (a) datafeed custom — `dashboard/endpoints/datafeed.py`
NEW :
```python
@router.get("/datafeed/config")
def config():
    return {"supports_search": True, "supports_group_request": False,
            "supported_resolutions": ["D", "W", "M"],
            "supports_marks": False, ...}

@router.get("/datafeed/symbols")
def symbols(symbol: str):
    # Lookup yfinance_to_tv mapping + OHLCV cache existence
    ...

@router.get("/datafeed/history")
def history(symbol: str, resolution: str, from_: int, to: int):
    # Read parquet cache, return UDF format
    # { s: "ok", t: [ts...], o: [...], h: [...], l: [...], c: [...], v: [...] }
    ...
```

### Item 3 — Backend : calculer + persister les 4 dates annotations (S ~2h)

Étendre `state/persistence.py` table `signals` avec 4 nouveaux
champs (additif strict, RFC-2 pattern) :

```sql
ALTER TABLE signals ADD COLUMN annotation_1_start_date TEXT;
ALTER TABLE signals ADD COLUMN annotation_1_end_date TEXT;
ALTER TABLE signals ADD COLUMN annotation_2a_date TEXT;
ALTER TABLE signals ADD COLUMN annotation_2b_date TEXT;
```

Modifier `strategy/scoring.py` pour calculer ces dates à partir des
fenêtres réelles utilisées :
- `annotation_1_start_date` = bo_weekly_date - b1.lookback_window (trend pré-base)
- `annotation_1_end_date` = annotation_2a_date
- `annotation_2a_date` = bo_weekly_date - b4.lookback_weeks (début pattern, depuis pivot detection)
- `annotation_2b_date` = bo_weekly_date - 1 semaine (micro base pré-BO)

(Note : valeurs réelles depuis YAML scoring config, pas hardcodés.)

Modifier `scripts/backfill_signals_historical.py` pour persister ces
champs lors du backfill.

### Item 4 — Frontend : remplacer widget tv.js par Charting Library (M ~3-4h)

Refonte `templates/signal_detail.html` section Chart :

```html
<div id="tv_chart_container" style="height: 800px;"></div>

<script src="/static/charting_library/charting_library.standalone.js"></script>
<script>
  const widget = new TradingView.widget({
    container_id: "tv_chart_container",
    library_path: "/static/charting_library/",
    datafeed: new Datafeeds.UDFCompatibleDatafeed("/datafeed"),
    symbol: "{{ tv_symbol }}",
    interval: "W",
    fullscreen: false,
    autosize: true,
    timezone: "Etc/UTC",
    locale: "fr",
    studies: ["BB@tv-basicstudies"],
  });

  widget.onChartReady(function() {
    const chart = widget.activeChart();

    // 1. Center chart on BO date.
    const boDate = new Date("{{ signal.date_bo_weekly }}");
    const from = (boDate.getTime() / 1000) - 60 * 86400 * 30;  // 5 ans avant
    const to = (boDate.getTime() / 1000) + 6 * 30 * 86400;      // 6 mois après
    chart.setVisibleRange({ from: from, to: to });

    // 2. Draw annotations 1 / 2a / 2b / 3.
    drawAnnotations(chart);
  });

  function drawAnnotations(chart) {
    const meta = {
      anno_1_start: "{{ signal.annotation_1_start_date }}",
      anno_1_end:   "{{ signal.annotation_1_end_date }}",
      anno_2a:      "{{ signal.annotation_2a_date }}",
      anno_2b:      "{{ signal.annotation_2b_date }}",
      anno_3:       "{{ signal.date_bo_weekly }}",
      pivot:        "{{ signal.pivot_eur }}",
    };

    // 1. Trend zone — yellow rectangle.
    chart.createMultipointShape(
      [
        { time: dateToUnix(meta.anno_1_start), price: 0 },
        { time: dateToUnix(meta.anno_1_end),   price: 99999 },
      ],
      { shape: "rectangle", text: "1 — Trend",
        overrides: { backgroundColor: "rgba(255, 235, 100, 0.15)" } }
    );

    // 2a. Pattern start — vertical line + label.
    chart.createMultipointShape(
      [{ time: dateToUnix(meta.anno_2a), price: 0 }],
      { shape: "vertical_line",
        text: "2a — Début pattern",
        overrides: { linecolor: "#1a73e8", linestyle: 2, linewidth: 2 } }
    );

    // 2b. Pattern end — vertical line + label.
    chart.createMultipointShape(
      [{ time: dateToUnix(meta.anno_2b), price: 0 }],
      { shape: "vertical_line",
        text: "2b — Fin pattern",
        overrides: { linecolor: "#1a73e8", linestyle: 2, linewidth: 2 } }
    );

    // 3. BO — arrow + label.
    chart.createMultipointShape(
      [{ time: dateToUnix(meta.anno_3), price: parseFloat(meta.pivot) }],
      { shape: "arrow_up",
        text: "3 — BO",
        overrides: { color: "#16a34a", size: 5 } }
    );

    // Pivot line — horizontal red dashed.
    chart.createMultipointShape(
      [{ time: dateToUnix(meta.anno_2a), price: parseFloat(meta.pivot) },
       { time: dateToUnix(meta.anno_3),  price: parseFloat(meta.pivot) }],
      { shape: "trend_line",
        text: "Pivot " + meta.pivot,
        overrides: { linecolor: "#dc2626", linestyle: 2, linewidth: 2 } }
    );
  }

  function dateToUnix(iso) {
    return Math.floor(new Date(iso + "T12:00:00Z").getTime() / 1000);
  }
</script>
```

### Item 5 — Pine Script alternatif (optionnel, S ~2h)

Pour Jean-Yves qui veut éventuellement utiliser TradingView directement
(compte gratuit) :

Écrire un Pine Script v5 publié (privé, partagé via lien) qui prend
en `input.time()` les dates 1/2a/2b/3 et dessine annotations identiques.
Jean-Yves charge le script depuis tradingview.com, configure les dates
manuellement OU via URL params si TradingView le supporte.

Référence : Pine Script v6 docs §Text and Shapes.

Pas obligatoire dans Module 40 — peut être différé si Charting Library
suffit côté dashboard.

### Item 6 — Tests (S ~1-2h)

- `tests/dashboard/test_datafeed.py` — UDF endpoints
- `tests/dashboard/test_signal_detail_charting_library.py` — render
  template + Charting Library script tag présence
- Tests régression : tv.js fallback fonctionne toujours (feature flag
  `chart_engine: "tv_js"`)

### Item 7 — Documentation utilisateur (XS ~30 min)

Mettre à jour `launch_dashboard.bat` ou README pour préciser :
- Téléchargement Charting Library requis
- Path extraction : `src/trader_bot/dashboard/static/charting_library/`
- Fallback automatique tv.js si assets manquants

### Item 8 — Commit + handoff (XS ~30 min)

---

## §5. Conditions DEC-045 acceptance

1. ✅ Static assets Charting Library installés et servis par FastAPI
2. ✅ Datafeed UDF endpoint fonctionnel (`/datafeed/config`,
   `/datafeed/symbols`, `/datafeed/history`)
3. ✅ Backend persiste les 4 dates annotations dans SQLite signals
4. ✅ Backfill script recalcule + écrit ces dates
5. ✅ Frontend signal_detail.html charge Charting Library + dessine
   annotations 1/2a/2b/3 sur le chart
6. ✅ `setVisibleRange()` centre le chart sur la date BO ± 2 ans
7. ✅ Feature flag YAML `chart_engine` permet fallback tv.js
8. ✅ Tests E2E nouveaux (datafeed + Charting Library render) ≥ 8
9. ✅ 0 régression Phase 2-3 (charter_version="v1.1" default préservé)
10. ✅ Coverage modules dashboard ≥ 85%
11. ✅ Ruff + mypy clean

### Decision tree post-Round 3

**Si conditions 1-11 toutes MET** :
→ DEC-045 « TradingView Charting Library + annotations programmatiques »
→ Jean-Yves audit signaux avec annotations sur le chart
→ Validation chartiste enrichie

**Si Charting Library assets non-reçus dans 1 semaine** :
→ Fallback temporaire : tv.js + iframe vers tradingview.com nouvelle
  fenêtre avec Pine Script publié
→ Différer items 1, 2, 4 jusqu'à réception assets

---

## §6. Effort estimé

**M-L ~10-15h Trader** :

| Item | Effort |
|---|---|
| 1. Static assets Charting Library | S ~1h |
| 2. UDF Datafeed backend | M ~2-3h |
| 3. Backend dates annotations persistence | S ~2h |
| 4. Frontend Charting Library + annotations | M ~3-4h |
| 5. Pine Script alternatif (optionnel) | S ~2h |
| 6. Tests | S ~1-2h |
| 7. Documentation | XS ~30 min |
| 8. Handoff + commit | XS ~30 min |
| **Total** | **M-L ~10-15h** |

---

## §7. Rappels critiques

- **GF-1** : no push sans Jean-Yves — worktree only
- **GF-8 #4-bis** : grep authoritative avant implémentation
- **Préservation widget tv.js** : feature flag fallback obligatoire
- **Datafeed depuis SQLite/parquet cache** : pas de nouveau fetch
  yfinance pendant rendering chart
- **Annotations basées sur dates persistées SQLite** (Item 3 backend)
  — pas de calcul JS approximatif
- **Charting Library = open source mais demande de téléchargement
  requise** : Jean-Yves OU Trader doit faire la demande TradingView
- **Pas de modifications scoring engine** dans ce module (out-of-scope)

---

## §8. Méta-contexte

Module 40 = **finalisation visualisation chartiste pro**. Permet à
Jean-Yves de voir directement sur le chart TradingView les annotations
1/2a/2b/3 calculées par le bot, comme dans les charts du PDF Miss_Monde
du formateur LSL.

Combiné avec scoring 0-110 multi-critères (DEC-044), le dashboard
devient un outil de calibration informée + validation chartiste
efficace.

Post-Module 40, étapes possibles :
- **Module 41** : recalibration scoring (Filter C obligatoire, durée
  pattern min, etc.) si l'audit visuel révèle des biais
- **Module 38** : exits LSL 6 tactiques (post Jean-Yves lock release
  DEC-019/020/024) → paper trading
- **Module 39bis** : workflow IBKR submission depuis dashboard (Phase
  13+ originale)

---

*Brief module 40 émis par Claude Strategist le 2026-05-16 post-trois
rounds UX fixes module 39 v2.0 + Jean-Yves « Go module 40 ». Voie A
Charting Library retenue (vs widget tv.js gratuit, Pine Script alternatif,
panneau annotations texte). Effort M-L ~10-15h Trader. Pre-requis :
Charting Library Access Request TradingView (gratuit, ~1-3 jours).*
