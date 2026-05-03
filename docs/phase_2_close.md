# Phase 2 — close

> **État** : Phase 2 fermée le 2026-05-03. Commit Git de référence :
> `0ccef62` (initial commit Phase 1+2) puis ce document
> (`Phase 2 — close document for handoff`).
>
> **Périmètre Phase 2** : strategy layer (filters A/B/C/D, levels, score,
> pivot v5) + integration tests sur fixtures TV-validées.
>
> **Pré-requis Phase 3** : GO explicite du propriétaire transmis depuis
> sa nouvelle conversation Claude Code, après co-rédaction d'un
> `phase_2_handoff.md` côté project knowledge.

---

## A. État final Phase 2

### Métriques

| Métrique | Valeur |
|----------|--------|
| Tests passants | **148 / 148** (138 unit + 10 intégration) |
| Coverage globale | **90.5 %** |
| Lint `ruff` | All checks passed |
| Run time | ~7 s |
| Quick-check pivot fixtures | **8 / 8** |

### Modules livrés

| Module | Coverage | Rôle |
|--------|----------|------|
| `strategy/types.py` | 100.0 % | `Pivot` v5 (avec `touch_statuses`), `FilterResult`, `BreakoutCandle`, type aliases |
| `strategy/__init__.py` | 100.0 % | Re-exports publics dont `detect_pivot_horizontal` |
| `strategy/config.py` | 97.6 % | `StrategyConfig` pydantic v2, sub-models `FilterAA3PivotDefinition`, `TradeLevelsConfig`, `ScoreConfig`, `FilterBB1Config` |
| `strategy/levels.py` | 94.3 % | `compute_trade_levels`, `compute_share_count(usd_per_eur=...)` (locked Q4) |
| `strategy/score.py` | 89.1 % | `compute_score` 5 composantes (momentum, volume, tightness, r_quality, mm_align), pondération configurable |
| `strategy/filters.py` | 84.3 % | `evaluate_filter_a/b/c/d`, accepte `pivot_detector` injecté (PivotDetector callable) |
| `strategy/pivot.py` | 87.4 % | `detect_pivot_horizontal` + helpers `_detect_swings`, `_greedy_cluster`, `_collapse_close_in_time`, `_tiebreak_distance` |

### Décisions verrouillées (CLAUDE.md)

| ID | Sujet | Décision |
|----|-------|----------|
| Q1 | Univers | S&P 500 + Nasdaq 100 via Wikipedia versionné, biais survie tracé pour Phase 3 |
| Q2 | Pivot detection | Design v5 validé (`docs/pivot_detection_design.md`) avant tout code |
| Q3 | Calendars | Earnings FAIL-CLOSED ; macro YAML statique avec `expires_at_imminent` à 60 j |
| Q4 | EUR/USD | Pas de fallback. Param `usd_per_eur` (convention naturelle yfinance) ; `None` → 0 shares |
| Q5 | Weekly stairs | Design détaillé attendu en début Phase 3 |
| Q6 | Belle au bois dormant | Évaluation vendredi clôture uniquement |
| Q7 | Adjusted prices | Travail sur prix ajustés ; OHLCV brut conservé en cache |
| Q-pivot-tf | Pivot timeframe | **Hebdomadaire uniquement** ; multi-timeframe = IDEA-004 (Phase 3+) |

### Options design v5 verrouillées (Round 5 + 5bis review)

| Option | Localisation | Description |
|--------|--------------|-------------|
| **B** | [`pivot.py:177-244`](../src/trader_bot/strategy/pivot.py:177) + design v5 §1 | Right-edge tentative swings : drop right gate à `i + k >= n`, tag `tentative_right_edge` ; safety net : ≥ 1 confirmed touch par cluster |
| **D** | design v5 §7 | Cas 1 AAPL 2020-07-31 = `None` pédagogique ; nouveau cas 1bis AAPL 2020-12-18 ($122.11, TV-validé $122.27) |
| **E** | YAML + [`config.py` `FilterAA3PivotDefinition`](../src/trader_bot/strategy/config.py:1) | A3 `min_separation_weeks=3` (vs B3=5) |
| **F** | [`pivot.py` docstring](../src/trader_bot/strategy/pivot.py:1) + design v5 §5 | Detection scope : detector purement géométrique, contexte filtré par B1c |
| **G** | [`test_pivot.py:30`](../tests/strategy/test_pivot.py:30) | Tolérance ±1.5 % sur les valeurs numériques attendues |
| **5ε** | design v5 §7 cas 5 + [IDEA-007](../IDEAS.md) | Cas 5 ^GSPC 2022-04-29 → $4 119.46 (support en cours de cassure, signal A3 actionable) |

### Découvertes design issues du processus de review

| # | Découverte | Round | Localisation |
|---|-----------|-------|--------------|
| 1 | Right-edge buffer rend invisibles 3 cas sur 7 (touches dans `n-k..n-1`) | 5 | design v5 §1 + `pivot.py:_detect_swings` |
| 2 | Detection scope : géométrique vs contextuel ; séparation des concerns | 5 | design v5 §5 |
| 3 | A3 vs B3 : asymétrie de paramètres (`min_separation_weeks`) | 5 | YAML + `config.py` |
| 4 | Already-broken pivot vanit naturellement post-breakout (cas 7) | 5 | design v5 §7 cas 7 (None LOCKED) |
| 5 | Tie-break #4 split par side ne fire pas (recency #2 départage avant) | 5bis | IDEA-007 (open) |
| 6 | Recency #2 a même asymétrie pro-bullish que ancien #4 | 5bis | IDEA-007 + `pivot.py:163-170` |
| 7 | Equal-highs adjacent : asymétrie strict-left + ≥-right pour "earlier wins" | implicite | `pivot.py:_detect_swings` |

---

## B. Anchor keys utiles pour Phase 3

### Sort key actuel — à ajuster si IDEA-007 confirmée

[`pivot.py:163-170`](../src/trader_bot/strategy/pivot.py:163) — sort key principal :
```python
candidates.sort(
    key=lambda p: (
        -len(p.touches),                            # #1 plus de touches gagne
        -max(d for d, _ in p.touches).toordinal(),  # #2 plus récent gagne (BIAS pro-bullish, IDEA-007)
        p.spread_pct,                               # #3 plus serré gagne
        _tiebreak_distance(p, current_close, side), # #4 plus proche du bon côté gagne (v5 split)
    )
)
```

Les options de fix si IDEA-007 confirmée en Phase 3 backtest :
- **5α** : élever préférence-side en critère #1bis avant recency
- **5β** : inverser recency pour bearish (older wins)
- **ad hoc** : ajouter `prefer_older: bool` à `detect_pivot_horizontal` (B3=False, A3=True)

### Fixtures pivot — réutilisables comme régression

[`tests/fixtures/pivot/`](../tests/fixtures/pivot/) — 8 cas TV-validés par le propriétaire, 65 weekly bars chacun (+ 1 daily companion pour cas 7) :

| Slug | Use case |
|------|----------|
| `case_1_aapl_2020_07_31` | Pédagogique left-edge buffer + V-recovery |
| `case_1bis_aapl_2020_12_18` | Cup-and-handle bullish anchor |
| `case_2_nvda_2024_02_09` | Q-pivot-tf anchor (daily-only pivot, weekly None) |
| `case_3_msft_2023_10_31` | Right-edge tentative swing (cluster Sept + Oct) |
| `case_4_tsla_2022_12_15` | Detection scope (cluster $314 retourné dans bear market) |
| `case_5_gspc_2022_04_29` | A3 bearish, support en cours de cassure ($4 119) |
| `case_6_nvda_2024_03_08` | Hyper-trend sans base horizontale (None) |
| `case_7_msft_2024_01_26` (+ daily) | Already-broken pivot vanishes naturellement (None) |

Régénérables via [`scripts/build_pivot_fixtures.py`](../scripts/build_pivot_fixtures.py).

### Filter integration tests existants — à étendre Phase 3

[`tests/strategy/test_filters.py`](../tests/strategy/test_filters.py) :
- `TestFilterD::test_real_detector_b3_passes_on_aapl_2020_12_18_fixture` — pipeline réel B3 sur fixture
- `TestFilterD::test_real_detector_b3_fails_on_nvda_2024_02_09_fixture` — Q-pivot-tf anchor
- `TestFilterD::test_d6_does_not_recompute_freshness_with_real_detector_optional` — type-compat sanity

Modèle à étendre Phase 3 : pour chaque cas pivot, exercer le pipeline complet (FILTER A → B → C → D → levels → score) sur les fixtures, valider les sub-results.

### Single source of truth — calendar status (Phase 5 wiring point)

[`data/calendars.py`](../src/trader_bot/data/calendars.py) `check_macro_freshness` est l'unique point de calcul du `MacroFreshnessReport`. Les consommateurs (filters D6 actuel, `safety/kill_switches.py` futur) lisent verbatim. Phase 5 `safety/kill_switches.py` doit utiliser `report.must_block_in_pilot` sans recomputer.

### Convention sizing (Phase 4 wiring point)

[`levels.py:compute_share_count`](../src/trader_bot/strategy/levels.py:179) attend `usd_per_eur` (convention yfinance `EURUSD=X`, ~1.08). PAS d'inversion côté caller. Locked Q4 : `None` → 0 shares.

---

## C. IDEAs ouvertes

Source de vérité : [`IDEAS.md`](../IDEAS.md).

| ID | Sujet | Statut | Phase de réévaluation |
|----|-------|--------|------------------------|
| IDEA-001 | Biais de survie de l'univers | `pending` | Reporté Phase 4 (décision propriétaire 2026-05-03) — Phase 3 backtest démarrera avec le seed Wikipedia courant, biais documenté dans le rapport |
| IDEA-002 | Clustering pivot pairwise/hierarchical (vs greedy v5) | `pending` | Phase 3 backtest (si WARN log Pass 2 fréquent) |
| **IDEA-003** | **— non attribuée —** | — | La numérotation a sauté de 002 à 004 ; pas de contenu à rappeler |
| IDEA-004 | Multi-timeframe pivot detection (daily fallback) | `OPEN` | Phase 3 backtest, seuil de réévaluation : > 30 % opportunités humaines manquées |
| IDEA-005 | Cas-test bearish A3 — TSLA support $176 cassé fin 2022 | `pending` | Après livraison `pivot.py` bullish path validé en backtest |
| IDEA-006 | Tie-break #4 split par side | **APPLIQUÉE en v5** | Validation Phase 3 backtest des effets sur signaux A3 |
| IDEA-007 | Sort key recency #2 asymétrie pro-bullish | `OPEN` | Phase 3 backtest — si insuffisant, plan B options 5α/5β/ad hoc |

---

## D. Pré-requis Phase 3

Avant tout code Phase 3 :

1. **GO explicite du propriétaire** transmis depuis sa nouvelle conversation Claude Code (avec stratège), après co-rédaction du `phase_2_handoff.md`.
2. **Spécifications backtest engine validées** (analogue au design pivot v5 attendu en début de Phase 2) :
   - State machine `PENDING → OPEN_RISK → OPEN_FREE → TRAILING → CLOSED` (gestion transitions, hooks)
   - Univers à utiliser (seed actuel ou autre) — décision propriétaire (cf. IDEA-001 reporté Phase 4)
   - Période backtest (par défaut 2020-2025 = 5 ans, à confirmer)
   - Format rapport (HTML / PDF / Jupyter / Markdown généré)
   - Métriques attendues (winrate, profit factor, Sharpe, max DD, expectancy minimums du brief Phase 1)
3. **Design détaillé "weekly stairs"** (locked Q5) attendu aussi en début de Phase 3, avant code de la state machine TRAILING.
4. **Périmètre maintenu** :
   - LONG only (pas de SHL bearish)
   - Signal hebdo, exécution daily
   - Modes BACKTEST / PAPER seulement
   - Pas de modification des paramètres stratégie sans approbation explicite (toute idée → IDEAS.md)

---

## E. Caveats opérationnels

### OneDrive synchronise activement le projet

* État vérifié au commit `0ccef62` : tous les fichiers `.git/` portent l'attribut Windows `P` (Pinned = "Always keep on this device"). OneDrive ne va pas les offloader vers le cloud-only, mais **synchronise toujours activement** ce dossier.
* Le clic UI "Toujours conserver sur cet appareil" a été fait par le propriétaire.
* **Risque** : OneDrive peut interférer pendant un `git commit` ou `git checkout` et corrompre l'index — exactement ce qui est arrivé au repo parent `C:/Users/tanvi/OneDrive/AI Projects/.git/`.
* **Signal d'alarme à surveiller** : `git status` qui retourne `unable to map index file: Invalid argument` ou `your current branch appears to be broken`. Si ça arrive : pause OneDrive (clic droit icône système → "Pause sync 2h"), `git fsck` pour diagnostiquer, recover si besoin.

### Plans de mitigation

* **Plan A (en place)** : attribut `P` sur tout `.git/` + clic UI propriétaire — minimise l'offload, n'empêche pas la sync.
* **Plan B (en réserve)** : junction Windows pour déplacer physiquement `.git/` hors OneDrive (`mklink /J`). À déclencher au premier signe de corruption d'index. Procédure dans la conversation Phase 2.
* **Plan C (avant Phase 4)** : déplacer le projet entier vers `C:/Users/tanvi/dev/trader-bot/`. Reporté à fin Phase 3 / début Phase 4 selon décision propriétaire.

### Repo parent cassé

* `C:/Users/tanvi/OneDrive/AI Projects/.git/` est corrompu (index unable-to-map). Pas touché par notre repo local. Ignoré.

### Permissions Claude Code

* `.claude/settings.json` (committé) configure les auto-approve pour : `pytest`, `ruff`, `python scripts/*`, `pip install`, git safe ops (status/diff/add/commit/log/branch/init/config/rev-parse/show/remote/fetch/clone), `gh *`, edition/write sous `./**`.
* Deny explicite : `rm -rf`, `git reset --hard`, `git push *` (any), `git checkout --`, `git clean -f*`, `sudo`, `chmod`, `chown`, `curl`, `wget`, édition hors projet (`/etc/**`, `C:/Windows/**`, `C:/Program Files/**`).
* `.claude/settings.local.json` (committé) garde les overrides personnels du propriétaire.

---

## Checklist de redémarrage Phase 3

Pour la nouvelle session Claude Code Phase 3, lire dans cet ordre :

1. [`CLAUDE.md`](../CLAUDE.md) — conventions projet + décisions Q1-Q7 + Q-pivot-tf
2. **Ce fichier** [`docs/phase_2_close.md`](./phase_2_close.md) — état de fin Phase 2
3. [`docs/pivot_detection_design.md`](./pivot_detection_design.md) v5 — référence pivot complète
4. [`IDEAS.md`](../IDEAS.md) — questions ouvertes + IDEA-007 (probable Phase 3 actionable)
5. [`configs/strategy_shl_us_v1.1.yaml`](../configs/strategy_shl_us_v1.1.yaml) — params single source of truth
6. (Optionnel) [`docs/architecture.md`](./architecture.md) — vue d'ensemble par phase

Tout est dans le repo Git au commit `0ccef62` + ce close document. Aucune mémoire institutionnelle à reconstituer.
