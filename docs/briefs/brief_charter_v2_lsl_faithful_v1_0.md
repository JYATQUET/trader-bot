# Brief module 37bis — Charter v2.0 LSL-faithful rebase complet v1.0

**Phase** : 12bis (refonte fondamentale post-Phase 11)
**Module** : 37bis (charter strategy v2.0 + refonte `strategy/filters.py` + `strategy/exits.py` + nouvelles configs YAML)
**Auteur** : Claude Strategist
**Date** : 2026-05-14
**Statut** : Round 1 brief posé — attente Trader Agent #2 Round 2 pre-code review

---

## §1. Contexte critique

Post-mandat Jean-Yves « Compare ce qu'on a mis en place avec les règles de la formation. Prends ton temps et ne te trompe pas. » → lecture intégrale 7 PDFs LSL (Le Spéculateur Libre, francophone) :

**Rapport comparatif livré** : `docs/audits/comparison_charter_v1.1_vs_LSL_formation.md` (564 lignes).

**Diagnostic structurel** : Charter v1.1 codé Phase 1-3 = **transformation arbitraire de concepts qualitatifs LSL en seuils numériques stricts non documentés source**. Conséquence empirique : strategy ultra-selective rejette **ADOCIA** (premier exemple validé par formateur, Miss_Monde page 8).

**Mea culpa structurel Strategist Phase 1-3** : 4 disciplines violées qui seront strictement appliquées en v2.0 :
1. Exigence lecture intégrale PDFs LSL avant codage
2. Annotation chaque règle YAML avec source LSL explicite (`# source: <PDF> p.<N>`)
3. Refus de coder des seuils numériques sans source documentée
4. Validation Phase 2-3 que ≥1 ticker pédagogique LSL est détecté avant lock

**Jean-Yves arbitrage 2026-05-14** : « go A » → approche **(A) Charter v2.0 LSL-faithful complet retenue**.

---

## §2. Mission

**Objectif** : Refondre intégralement le module strategy (`strategy/filters.py` + `strategy/exits.py` + configs YAML) pour fidélité maximale à la formation LSL, avec **traçabilité source pour chaque règle**.

**Conditions de fidélité** :
- ≥ 5/8 tickers canoniques LSL DETECTED post-rebase
- ADOCIA 2014 DETECTED OBLIGATOIRE
- false_positive_rate SP500 2024 ≤ 10 % (assoupli — LSL n'est pas ultra-selective)
- Toute règle non-LSL clairement annotée `# source: Strategist convention (extra-LSL)` avec justification

**Préservation** : intégralité Phase 1-11 infrastructure (data, broker, state, scheduler, pipeline live, dashboard, reporting, safety, audit). Aucun impact sur ces modules.

---

## §3. Scope

### §3.1. À refondre (charter v2.0)

| Fichier | Action |
|---|---|
| `configs/strategy_shl_us_v1.1.yaml` | **Conservé pour rollback** (gelé, lock DEC-001 historique préservé) |
| `configs/strategy_shl_us_v2.0.yaml` | **NEW** — charter LSL-faithful avec annotations source |
| `src/trader_bot/strategy/filters.py` | **Refonte intégrale** signature évaluations + ajout TA/TB distinction + règles relatives 1/1 et -1,5 |
| `src/trader_bot/strategy/exits.py` | **Audit + refonte** selon 6 tactiques LSL (R1, R2, escalier, climax, hyper-climax, belle au bois dormant, coupe) |
| `src/trader_bot/strategy/config.py` | **Extension** typed configs v2.0 (nouvelles dataclasses) |
| `src/trader_bot/strategy/__init__.py` | **Extension** re-exports v2.0 |
| Tests `tests/strategy/*` | **Extension** suite tests v2.0 (préservation tests v1.1 pour régression contrôle) |
| `scripts/validation_chartiste_lsl_corpus.py` | **NEW** — script validation 5-8 tickers canoniques LSL |

### §3.2. À conserver intégralement (out-of-scope)

- Tous les modules `data/*`, `broker/*`, `state/*`, `scheduler/*`, `pipeline/*`, `dashboard/*`, `reporting/*`, `safety/*`
- Tests Phase 1-11 (sauf strategy/* qui seront étendus)
- Architecture orchestrateur, kill switches, alerts, dashboard
- DEC-001 → DEC-039 historique préservé intégralement

### §3.3. À supprimer / désactiver

- Filter A macro automatique (^GSPC SMA + ^IXIC SMA + ^VIX) — INEXISTANT LSL
- d1 climax run **filter d'entrée** (LSL : climax = règle de sortie pas entrée)
- d2 earnings exclusion (LSL : earnings = catalyseur possible)
- b1d higher_lows formaliste (mon invention non-LSL)

---

## §4. Architecture cible v2.0 — règle par règle avec source LSL

### §4.1. Structure générale du pattern Miss Monde

**LSL = 2 figures distinctes** (Miss_Monde + 5_elements) :

```
Pattern Miss Monde (LSL)
├── Type 1 : Tasse & Anse (TA)
│   ├── Tendance forte haussière préalable (critère 4)
│   ├── Barres fortes hebdo pré-tasse (critère 1)
│   ├── Correction marquée (la "tasse")
│   ├── 1-2 barres fortes achevant la tasse + volumes (critère 1bis)
│   ├── Bandes Bollinger stables (critère 3)
│   ├── Micro base serrée sous pivot (critère 2)
│   └── Breakout avec volume (critère 5)
│
└── Type 2 : Tight Base (TB)
    ├── Tendance forte haussière préalable (critère 4)
    ├── Pas de barres haussières significatives DANS la figure
    ├── Bandes Bollinger contractées au maximum (critère 3)
    ├── Micro base optionnelle (TB déjà serrée)
    └── Breakout avec volume (critère 5)
```

**Source** : Miss_Monde page 2 (4 critères Miss Monde), page 3-6 (détail), page 23 (TB), 5_elements page 2-7 (5 éléments).

### §4.2. Filters charter v2.0 — détail règle par règle

#### Filter A — Macro market gate

```yaml
# v2.0 : Filter A optionnel "soft" (warning only)
filter_a_market_health:
  enabled: false   # default OFF — LSL ne définit pas Filter A automatique
  # source: Strategist convention (extra-LSL)
  # Justification: garde-fou défensif optionnel pour mode PILOT/PAPER.
  # Le formateur utilise état screeners + analyse graphique manuelle (qualitative).
  # En mode automatisé, ce filtre peut être activé comme protection bear market.
  warning_only: true  # ne hard-veto pas, juste warning si activé
  conditions:
    spx_above_sma200: true     # ^GSPC > SMA200 hebdo
    nasdaq_above_sma200: true  # ^IXIC > SMA200 hebdo
    vix_threshold: 30          # ^VIX < 30
```

**FB-Q1** : activer Filter A soft warning OFF par default v2.0 (recommandé Strategist), OU le supprimer entièrement ?

#### Filter B — Pattern detection (TA OU TB)

**Étape B0 — Détection trend de fond haussière** (critère 4 LSL Miss_Monde)

```yaml
b1_trend_haussiere:
  # source: Miss_Monde p.2 critère 4 + 5_elements p.2 élément 1
  # "Tendance de fond... la plus haussière possible"
  # "Sans avoir trop de barres qui se chevauchent" (Miss_Monde p.6)
  # John Boik test : avancée ≥ 3 mois + ≥ 40% (Fonctionnement_du_Marche p.311)

  weekly_sma20_above_sma50: true  # alignement MA hebdo
    # source: Strategist interpretation cohérente trend qualitative LSL

  trend_duration_min_weeks: 13    # ~3 mois Boik
    # source: Boik (Fonctionnement_du_Marche p.311) "avancée ≥ 3 mois"

  trend_gain_min_pct: 0.40        # +40% Boik
    # source: Boik (Fonctionnement_du_Marche p.311) "≥ 40% sur 3 mois"
    # Note: peut être assoupli à 0.30 si trop sélectif. À calibrer empiriquement.

  max_overlap_ratio: 0.6          # < 60% barres qui se chevauchent (qualitatif LSL)
    # source: Miss_Monde p.6 "sans trop de barres qui se chevauchent"
    # Implementation : (count barres dont high > prev_high * 1.005) / total ≥ 0.4
```

**FB-Q2** : seuil `trend_gain_min_pct` 0.40 (Boik strict) ou 0.30 (Boik assoupli) ? Trader empirical sweep sur tickers LSL canoniques recommandé.

**Étape B1 — Personnalité (critère 1 Miss_Monde)** — NOUVEAU vs v1.1

```yaml
b2_personnalite_barres_fortes:
  # source: Miss_Monde p.3 critère 1
  # "Des barres de hausses fortes en hebdo. Une action possédant des barres
  # de hausse significative est une action avec une bonne personnalité."

  # Sur la phase de hausse pré-consolidation (avant tasse OU base) :
  # Vérifier présence de N barres hebdo avec gain ≥ X%
  enabled_for_TA: true     # critère 1 obligatoire TA
  enabled_for_TB: true     # cohérent tendance forte
  min_strong_bars: 2       # au moins 2 barres fortes
    # source: Miss_Monde p.3 "1 ou 2 barres de hausse bien propre"
  strong_bar_gain_pct: 0.05  # ≥ +5% en une semaine
    # source: Strategist interpretation qualitative "barres fortes". Empirical TBD.
  lookback_pre_consolidation_weeks: 26
    # source: Strategist convention — fenêtre amont consolidation
```

**FB-Q3** : `strong_bar_gain_pct: 0.05` à valider empiriquement sur tickers LSL canoniques (sweep [0.03, 0.05, 0.08, 0.10] x 8 tickers).

**Étape B2 — Type pattern (TA vs TB) — détection** — NOUVEAU

```yaml
b3_pattern_type_detection:
  # source: Miss_Monde p.2 + p.23 "Tasse & Anse" vs "Tight Base"

  detection_logic: |
    Sur fenêtre consolidation (lookback_weeks à définir) :
    - max_drawdown = (max_high_pre_consolidation - min_low_consolidation) / max_high_pre
    - Si max_drawdown ≥ 0.15 : pattern = "TA" (correction marquée)
    - Si max_drawdown < 0.10 : pattern = "TB" (tight base)
    - Sinon : pattern = "TA_marginal" (zone grise, accepter conservateur)

  # source: Strategist interpretation "correction marquée" vs "fluctuations faibles"
  # Pas de seuil explicite LSL — empirical sur 23 tickers PDF
  ta_min_drawdown: 0.15
  tb_max_drawdown: 0.10
```

**FB-Q4** : Trader empirical : observer max_drawdown sur les 23 tickers canoniques LSL (15 TA + 8 TB) et confirmer/ajuster seuils 0.15/0.10.

**Étape B3 — Pivot horizontal** (cohérent v1.1 post-Phase 10)

```yaml
b4_pivot_horizontal_haussier:
  # source: 5_elements p.2 élément 2 + Miss_Monde commentaires
  # "Les prix sont bloqués par un pivot, c'est un trait qui définit une zone de résistance"
  # "Plus les prix viennent tester ce pivot à de nombreuses reprises"

  function: detect_pivot_horizontal_haussier  # cohérent v1.1
  params:
    lookback_weeks: 35           # cohérent v1.1 Phase 10
    min_touches: 3               # LSL: "à de nombreuses reprises"
      # v1.1 = 2. Réviser à 3 pour fidélité LSL "nombreuses".
    max_spread_pct: 0.15         # cohérent v1.1 Phase 10
    min_separation_weeks: 5      # cohérent v1.1
  # source: pattern Phase 10 réutilisé. Note: min_touches révisé 2→3.
```

**FB-Q5** : `min_touches: 3` (LSL "nombreuses") vs 2 (v1.1) — confirmer Trader.

**Étape B4 — Bandes Bollinger stables** (critère 3 Miss_Monde, refonte)

```yaml
b5_bandes_bollinger_stables:
  # source: Miss_Monde p.5 critère 3
  # "Les bandes de bollinger doivent être stables (évoluent à l'horizontal)"
  # 5_elements p.3 "reste pertinente dans 60% des cas"

  # IMPLÉMENTATION : pente SMA20 sur N dernières semaines + variance BB width
  # NOT à comparer aux percentiles 20% (mon invention v1.1)

  sma20_slope_max_abs_pct_per_week: 0.01   # |slope SMA20| ≤ 1% / semaine
    # source: Strategist interpretation "horizontal"
  bb_width_stability_window_weeks: 6        # fenêtre stabilité
    # source: Strategist convention empirical
  bb_width_stability_cv_max: 0.20           # coefficient variation ≤ 20%
    # source: Strategist convention empirical
  # NOTE: TB requires plus serré (bb_width_stability_cv_max: 0.10)
  bb_width_stability_cv_max_TB: 0.10

  enabled_for_TA: true
  enabled_for_TB: true   # plus strict TB
```

**FB-Q6** : seuils slope 0.01 + cv 0.20 — Trader sweep empirique 23 tickers LSL pour calibrer.

**Étape B5 — Micro base serrée** (critère 2 Miss_Monde, refonte)

```yaml
b6_micro_base_serree:
  # source: Miss_Monde p.4 critère 2 + 5_elements p.3 élément 3
  # "Une micro base exceptionnellement serrée"
  # "En fin de consolidation, les fluctuations des prix se resserrent autour du pivot"
  # 5_elements p.6 "Dans le cas Tight Base, la présence d'une micro base n'est pas requise"

  # IMPLÉMENTATION RELATIVE :
  # Amplitude micro base = pivot_daily - lowest_daily_5d_pre_breakout
  # Mesurée en % du pivot
  amplitude_micro_base_max_pct: 0.05   # micro base ≤ 5% sous pivot
    # source: Strategist empirical (LSL = qualitatif "serrée").
    # À calibrer empiriquement sur tickers LSL.

  enabled_for_TA: true   # TA exige micro base
  enabled_for_TB: false  # TB skipée (5_elements p.6 "pas requise")

  # Distance pivot proche obligatoire
  distance_pivot_max_pct: 0.03         # max_high_5d ≤ pivot * 1.03
    # source: implicite Miss_Monde "sous le pivot avant breakout"
```

**FB-Q7** : `amplitude_micro_base_max_pct: 0.05` — Trader empirical 23 tickers TA. Possible 0.03-0.08 range.

### §4.3. Filter C — Breakout validation

#### c1 — Cassure pivot

```yaml
c1_cassure_pivot:
  # source: 5_elements p.4 élément 4 + Miss_Monde p.5 critère 5 + Breakouts complet

  close_above_pivot: true
    # source: "Lorsque les prix cassent enfin le pivot"
  close_above_pivot_min_pct: 0.005   # ≥ 0.5% above pivot
    # source: Strategist empirical (LSL = "bien au-dessus du pivot" qualitatif)
    # 0.5% raisonnable, peut être assoupli si trop sélectif
  enabled: true
```

#### c2 — Volume spike (critère 5 Miss_Monde)

```yaml
c2_volume_spike:
  # source: 5_elements p.4 élément 5
  # "Pendant la barre du breakout, les volumes doivent être en augmentation"
  # Miss_Monde "Le Breakout est accompagné de volume" (répété 20+ fois sur exemples)
  # Breakouts p.6 "volumes hors normes en journalier"

  volume_min_ratio_vs_ma20: 1.5
    # source: Strategist empirical compatible exemples PDF (~1.5x-3x visible).
    # 1.5 = seuil raisonnable bas. Peut être conservé.
  enabled: true
```

#### c3 — Belle chandelle (refonte douce)

```yaml
c3_belle_chandelle:
  # source: Breakouts p.27 "chandelle entière au-dessus du pivot"
  #         Breakouts p.53 "belle chandelle en daily clôture bien au-dessus du pivot"
  #         Miss_Monde p.5 "belle barre clôture au-dessus du pivot"

  green_candle: true                    # close > open
    # source: "belle chandelle" implicite verte
  body_to_range_min: 0.40              # body ≥ 40% range (assoupli vs v1.1 60%)
    # source: Strategist empirical (LSL qualitatif "belle"). 60% v1.1 trop strict.
  body_to_mean_min_ratio: 1.0          # body ≥ moyenne (pas anomalie négative)
    # source: Strategist empirical (LSL qualitatif). v1.1 1.2× était mon invention.
  enabled: true
```

**FB-Q8** : seuils c3 body_to_range 0.40 (assoupli) ou supprimer entièrement c3b/c3c ?

#### c4 — Distance pivot — RÈGLE 1/1 LSL (REFONTE MAJEURE)

```yaml
c4_distance_pivot_regle_1_1:
  # source: Sizer_le_R p.4 "La règle du 1/1"
  # "Sur le graph Daily, nous prenons l'amplitude (la hauteur entre le pivot
  # et le plus bas) de la micro base qui précède le breakout.
  # Nous reportons cette amplitude au-dessus du pivot.
  # Nous obtenons notre niveau théorique d'entrée MAX en position."

  # IMPLÉMENTATION :
  # 1. Calculer amplitude_micro_base = pivot_daily - lowest_daily_pre_breakout (5-10 jours)
  # 2. niveau_entry_max = pivot_daily + amplitude_micro_base
  # 3. Si close_breakout > niveau_entry_max : reject (breakout trop loin)

  use_relative_1_1_rule: true
    # source: Sizer_le_R règle 1/1 (M11 Bonus)

  micro_base_lookback_days: 5    # mesure micro base sur 5j daily
    # source: Strategist interpretation "5 derniers jours" cohérent v1.1 b4
  # Exception: si breakout très fort en 1 séance, possible tolérance
  tolerance_pct: 0.0             # 0% tolérance par défaut (strict)
    # source: Sizer_le_R p.8 "il faut parfois faire preuve d'un peu de souplesse"
    # Tolérance configurable, default 0%.

  enabled: true
```

**FB-Q9** : implémentation règle 1/1 — Trader confirme faisabilité technique (besoin amplitude micro base déjà calculée pour b6 → réutiliser).

### §4.4. Filter D — Defensive exclusions (RÉDUIT)

```yaml
filter_d_exclusions:
  # SUPPRESSIONS vs v1.1:
  # - d1 climax run (LSL = règle SORTIE pas entrée)
  # - d2 earnings (LSL = catalyseur breakout possible)

  d3_distance_in_range_regle_minus_1_5:
    # source: Sizer_le_R p.11-12 "La règle du -1,5"
    # "Nous allons prendre 1,5 de cette amplitude et la soustraire à notre niveau
    # d'entrée en position pour obtenir le niveau optimal de placement du stop loss."

    use_relative_minus_1_5_rule: true
      # source: Sizer_le_R règle -1,5 (M11 Bonus)
    # stop_loss = entry - 1.5 × amplitude_micro_base
    # Ajustement au creux significatif le plus proche (LSL Sizer_le_R p.12)
    adjust_to_nearest_pattern_low: true
      # source: Sizer_le_R p.12 "ajustement pertinent du stop loss"
    enabled: true

  d6_min_liquidity:
    # source: Miss_Monde p.14 (F.RAMA) "La liquidité est faible. Le plus important
    # est qu'elle soit présente pendant le breakout."
    # Plan_Trade p.273 "1/3 R si l'action est peu liquide"

    min_avg_volume_20d_eur: 50000  # liquidité minimum
      # source: Strategist convention extra-LSL — protection liquidité
      # LSL accepte titres peu liquides si volume BO présent
    enabled: true   # garde-fou défensif

  # REMOVED: d1, d2, d4, d5 (mes inventions non-LSL)
```

### §4.5. Exits — refonte 6 tactiques LSL (audit + restructuration)

**LSL définit 6 tactiques distinctes** (Sortir_de_position + Plan_Trade) :

```yaml
exits_lsl:
  # Tactique universelle : R1 + R2
  r1_partial_sell:
    # source: Plan_Trade p.16-22 "Pourquoi toujours revendre 50% sur le R1"
    enabled: true
    sell_pct_at_r1: 0.50          # vendre 50% sur R1
    move_stop_to_be_mental: true  # stop loss mental remonté au BE
      # source: Plan_Trade p.206-210
    physical_stop_after_be_touch: true
      # source: Plan_Trade p.210-218 "si BE touché → stop physique 1/4R sous plus bas"
    physical_stop_offset_r: 0.25  # 1/4 R sous plus bas séance

  r2_physical_stop_be:
    # source: Plan_Trade p.244-261
    enabled: true
    move_physical_stop_to_be: true   # stop physique au BE quand R2 atteint

  # Mode escalier (par défaut)
  trailing_escalier:
    # source: Sortir_de_position p.1-258
    # "creux validés en hebdomadaire avec barre haussière sur plus haut"
    enabled: true
    require_close_above_previous_highs: true
      # source: Sortir_de_position p.253 "cloture en hausse en hebdo sur plus haut"
    use_mental_stop: true
    physical_stop_after_mental_touch: true
    physical_stop_offset_r_normal: 0.25      # 1/4 R liquide
    physical_stop_offset_r_illiquid: 0.333   # 1/3 R peu liquide
      # source: Sortir_de_position p.273

  # Mode climax run
  climax_run_detection:
    # source: Sortir_de_position p.400-430
    enabled: true
    amplitude_min_r: 3.5         # ≥ 3.5R
    duration_max_weeks: 4        # en ≤ 4 barres hebdo
    on_detect: "switch_to_daily_escalier"
      # source: Sortir_de_position p.456-463

  # Mode hyper climax run
  hyper_climax_run_detection:
    # source: Sortir_de_position p.533-553
    enabled: true
    amplitude_min_r: 4.5         # ≥ 4.5R
    duration_max_weeks: 3        # en ≤ 3 barres hebdo
    on_detect: "tight_physical_stop_each_up_session"
      # source: Sortir_de_position p.566-577
    tight_stop_offset_r: 0.25    # 1/4 R sous plus bas chaque séance haussière

  # Mode belle au bois dormant
  sleeping_beauty:
    # source: Sortir_de_position p.353-399
    enabled: true
    trigger: "close_weekly_below_sma20_weekly_after_uptrend"
    stop_offset_r: 0.25          # 1/4 R sous plus bas barre hebdo

  # Stratégie coupe (transformation trade perdant)
  cut_strategy:
    # source: Sortir_de_position p.650-695
    enabled: true
    on_mental_stop_touch: "place_limit_sell_at_entry_price"
      # source: Sortir_de_position p.677 "ordre de vente pour 100% sur niveau d'achat"
```

**FB-Q10** : audit complet `strategy/exits.py` v1.1 actuel vs ces 6 tactiques. Lister gaps. Estimer effort refonte.

### §4.6. Position sizing — règle R

```yaml
position_sizing_lsl:
  # source: Plan_Trade p.14-22 "Comprendre les R (unités de risque)"
  # "Le R = amplitude entre niveau d'entrée et niveau d'invalidation"
  # "Risque max par trade = X% portefeuille (configurable)"

  risk_per_trade_pct: 0.01   # 1% portefeuille par trade
    # source: Plan_Trade p.50 "si vous décidez 1% portefeuille par trade qui tourne mal"

  position_size_calc: |
    nb_actions = (risk_per_trade_pct × portfolio_value) / R
    où R = entry_price - stop_loss_price
```

---

## §5. Questions FB-Q récapitulatif

| # | Question | Default Strategist | Trader empirical recommandé |
|---|---|---|---|
| FB-Q1 | Filter A soft warning OFF ou supprimer ? | OFF par default | N/A |
| FB-Q2 | b1 trend gain : 0.40 (Boik strict) ou 0.30 ? | 0.40 | Sweep sur 8 tickers TA |
| FB-Q3 | b2 personnalité barres fortes : 0.05 OK ? | 0.05 | Sweep [0.03, 0.05, 0.08, 0.10] |
| FB-Q4 | b3 type detection TA/TB seuils 0.15/0.10 ? | 0.15/0.10 | Observer 15 TA + 8 TB PDF |
| FB-Q5 | b4 pivot min_touches : 2 (v1.1) ou 3 (LSL "nombreuses") ? | 3 | Sweep |
| FB-Q6 | b5 BB stables : slope 0.01 + cv 0.20 ? | OUI | Sweep 23 tickers |
| FB-Q7 | b6 micro base amplitude max pct ? | 0.05 | Sweep [0.03, 0.05, 0.08] |
| FB-Q8 | c3 body 0.40 (assoupli) ou supprimer ? | 0.40 | Sweep |
| FB-Q9 | c4 règle 1/1 — implémentation OK ? | OUI | Confirmer technique |
| FB-Q10 | Exits 6 tactiques LSL — audit v1.1 gap effort ? | N/A | Audit complet |

---

## §6. Conditions DEC-040 acceptance (stricte)

1. **`configs/strategy_shl_us_v2.0.yaml` livré** avec annotation source LSL **chaque règle** (`# source: <PDF> p.<N>` ou `# source: Strategist convention (extra-LSL) + justification`)
2. **Refonte `strategy/filters.py`** : signatures `evaluate_filter_b/c/d` étendues TA/TB, règle 1/1 implémentée
3. **Refonte `strategy/exits.py`** : 6 tactiques LSL (R1, R2, escalier, climax, hyper-climax, belle au bois dormant, coupe)
4. **Tests Phase 2-3 régression** : 0 régression sur scope conservé. Tests v1.1 strategy peuvent être désactivés mais documentés (`xfail` avec raison `charter v1.1 deprecated v2.0 LSL-faithful`)
5. **Tests v2.0 nouveaux** : ≥ 30 tests couvrant TA/TB detection, règle 1/1, règle -1.5, 6 tactiques exits, FB-Q FB-CASES
6. **Coverage `strategy/filters.py` ≥ 95%** + `strategy/exits.py` ≥ 90%
7. **Script `scripts/validation_chartiste_lsl_corpus.py`** livré (validation 8 tickers canoniques LSL)
8. **Validation empirique** :
   - **ADOCIA 2014 DETECTED** (obligatoire — premier exemple validé formateur)
   - ≥ 5/8 tickers canoniques LSL DETECTED hors veto macro :
     - ADOCIA 2014, Picanol 2014, DBV 2014, Skechers 2014, Lotus Bakeries 2014, Resilux 2013-2014, Direct Energie 2014-2015, Delta Plus 2014-2015
   - false_positive_rate SP500 2024 ≤ 10 %
9. **Audit follow-up Trilogy** : 4 axes CLEAN (Bucket A=0)
10. **Ruff + mypy clean**

---

## §7. Effort estimé + workflow

**Effort total** : **M-L 10-15h** (refonte structurante mais infrastructure préservée).

Décomposition :
- §4.2 Refonte filters (TA/TB detection + règle 1/1 + B + C nouvelles) : 4-6h
- §4.5 Refonte exits (6 tactiques) : 3-5h
- Tests v2.0 (30+ tests) : 2-3h
- Script validation LSL corpus + run validation : 1-2h
- Audit follow-up Trilogy : 1-2h
- Handoff + commit : 30 min

### Workflow Round 2 attendu

1. **Grep authoritative #4-bis** :
   - `strategy/filters.py` actuel (toutes signatures)
   - `strategy/exits.py` actuel (audit gaps vs 6 tactiques LSL)
   - `strategy/config.py` actuel (dataclasses existantes)
   - Call-sites des helpers `evaluate_filter_*` dans `scripts/`, `pipeline/`, `audit_*`
2. **10 FB-Q AGREE/RFC strict**
3. **Empirical sweep préliminaire optionnel** : observer TA vs TB drawdown réel sur 5-8 tickers PDF pour confirmer seuils FB-Q4
4. **Verdict READY / RFC / BLOQUÉ + commit hash worktree**

---

## §8. Rappels critiques

- **GF-1** : no push sans Jean-Yves — commits worktree only
- **GF-8 #4-bis bidirectionnel** : grep authoritative obligatoire (10 confirmations consécutives Phase 6-11)
- **Charter lock v2.0** : nouveau fichier `configs/strategy_shl_us_v2.0.yaml`, v1.1 GELÉ pour rollback (NOT supprimé)
- **DISCIPLINE source-traceability** : chaque ligne YAML avec annotation `# source: <PDF> p.<N>` OU `# source: Strategist convention (extra-LSL) — justification`. **AUCUNE ligne non-sourcée tolérée.**
- **Tests v1.1 strategy** : `xfail` documenté plutôt que supprimés (préservation historique)
- **Validation empirique** : ADOCIA DETECTED = condition non-négociable DEC-040 (1er exemple formateur)

---

## §9. Méta-contexte

**Module 37bis = REFONTE FONDAMENTALE** sortie cycle « bottleneck shift » Phase 7-11. Pas une 11ème itération mais une REBASE LSL-faithful avec discipline source-traceability stricte.

**Si DEC-040 acceptance** :
- Tag candidat `v2.0.0-charter-lsl-faithful`
- GO paper trading 6-8 semaines IBKR avec attente RÉALISTE 5-15 trades/an (LSL = qualitative, moins ultra-selective que v1.1)

**Si module 37bis acceptance partielle (ex. < 5/8 tickers DETECTED)** :
- Itération empirique seuils calibration (FB-Q3, FB-Q6, FB-Q7, FB-Q8)
- Convention : itération empirique fact-based, **pas** invention nouveaux filtres

---

*Brief émis par Claude Strategist le 2026-05-14 post-rapport comparatif charter v1.1 vs LSL + Jean-Yves « go A » explicit charter approval écrit. Pattern « brief avec source explicite chaque règle » introduit (1ère application). Effort M-L 10-15h Trader Agent #2. Pas de 11ème bottleneck shift — refonte fondamentale.*
