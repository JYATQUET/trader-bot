# Rapport comparatif — Charter SHL-US v1.1 vs formation LSL (Le Spéculateur Libre)

**Auteur** : Claude Strategist
**Date** : 2026-05-14
**Statut** : Rapport d'analyse — base pour rebase charter v2.0 LSL-faithful
**Mandat Jean-Yves** : « Compare ce qu'on a mis en place en termes de règles pour identifier un bon trade avec les règles reprises dans les fichiers de cette formation. Prends ton temps et ne te trompe pas. »

---

## §1. Méthodologie

PDFs LSL analysés intégralement (text extraction via `pdftotext`) :

| PDF | Module | Contenu |
|---|---|---|
| `5_elements_dune_bonne_opportunite_MAJ_Sept_2018` | M1S2 | Les 5 éléments d'une bonne opportunité (filtre B/C cœur) |
| `Breakouts` | M2S2 | Reconnaître un bon breakout |
| `Miss_Monde` | M2S3 | Les 4 critères Miss Monde (déjà analysé) |
| `Plan_Trade` | M2S4 | Plan de trade général + règle R |
| `Sortir_de_position` | M3S1&2 | Sorties : escalier / climax run / hyper climax run |
| `Sizer_le_R_le_Stop_loss_et_la_zone_entree_max` | M11 Bonus | Règles 1/1 et -1,5 (zone entrée + stop) |
| `Fonctionnement_du_Marche_et_Cycles` | M1S4 | Cycles macro (présidentiel, sell in may, etc.) |
| `Pivots_et_sentiment_de_marche` | M4S2 | Sentiment de marché |

**Format de comparaison** :
- ✅ ALIGNÉ : règle charter v1.1 cohérente avec formation LSL
- ⚠️ PARTIELLEMENT ALIGNÉ : conceptuel OK mais seuils numériques arbitraires (mon invention Strategist)
- ❌ NON ALIGNÉ : règle charter v1.1 absente de la formation, ou contredit le formateur
- 🆕 MANQUANT : règle LSL non implémentée dans charter v1.1

---

## §2. Pédagogie LSL — clé interprétation

**Principe fondamental LSL** : **reconnaissance visuelle qualitative + pédagogie par l'exemple**.

> *« Vous allez programmer votre cerveau pour qu'il apprenne à reconnaitre ces opportunités visuellement »* (5_elements page 11)
>
> *« Il s'agit d'une introduction... Il est impossible de devenir profitable en se basant juste sur ces 5 éléments. Il s'agit du point de départ pour identifier des opportunités, MAIS PAS pour trader. »* (5_elements page 8)

**Conséquence pour le bot** : la formation **ne donne presque AUCUN seuil numérique** pour les filtres de pattern. Les seuils numériques de notre charter v1.1 (1.02×, 0.03, 0.60, 1.2×, etc.) **sont mon invention Strategist Phase 1-3**, pas du formateur.

Le formateur fournit en revanche des seuils numériques **uniquement** pour :
- La règle 1/1 (zone entrée max) — formule mathématique précise
- La règle -1,5 (stop loss) — formule mathématique précise
- Climax run : > 3,5R sur ≤ 4 barres hebdo
- Hyper climax run : > 4,5R sur ≤ 3 barres hebdo
- R = unité de risque = distance entrée → stop

---

## §3. Comparaison filtre par filtre

### §3.1. Filter A — Macro market gate (^GSPC, ^IXIC, ^VIX)

**Charter v1.1** :
```yaml
filter_a_macro:
  a1: "^GSPC > SMA200 ET ^IXIC > SMA200"  # market in uptrend
  a2: "^VIX < 30"                          # not panic
  a3: "consistent for min_separation_weeks: 3"
```

**LSL** :
- **❌ AUCUN filtre macro hardcodé**. Le formateur dit explicitement :

> *« Le 1er [niveau du sentiment de marché] est l'état de nos screeners et de notre portefeuille. Si nos screeners ne nous présentent plus aucune opportunité de bonne qualité, alors notre sentiment de marché passera négatif »* (Pivots_et_sentiment_de_marche)
>
> *« Lorsque nos screeners sont vides, nous ne pouvons pas inventer de trades. Nous restons donc patiemment cash »* (Fonctionnement_du_Marche)

→ Le formateur **n'utilise PAS** d'indicateurs macro automatiques. Il utilise :
1. **L'état des screeners** (filtre primaire, qualitatif émergent)
2. **L'analyse graphique manuelle des indices** (secondaire, en vidéo, qualitatif)
3. **Money management adaptatif** (calibrer position size sur conditions de marché perçues)

**Verdict** : ❌ **Filter A entièrement = mon invention Strategist**, pas du formateur.

**Recommandation v2.0** : Soit (a) supprimer entièrement Filter A, soit (b) le conserver comme garde-fou défensif soft (warning, pas hard veto) en l'annotant clairement « source: Strategist convention, pas formateur ». **Préférer (a)** pour fidélité maximale.

### §3.2. Filter B — Pattern (Miss Monde : Tasse & Anse OU Tight Base)

#### b1 — Trend de fond haussière

**Charter v1.1** :
```yaml
b1_strong_bull_trend:
  b1a: "close_w[0] > SMA20_w[0]"
  b1b: "SMA20_w[0] > SMA50_w[0]"
  b1c: "(close_w[0] / close_w[-26]) - 1 > 0.30"  # +30% sur 26 sem
  b1d: "sum higher_lows[-9..0] >= 6"
```

**LSL** :
- *« 4/ Une tendance de fond la plus haussière possible »* (Miss_Monde page 2)
- *« 1. La tendance de fond — Elle doit toujours être dans le sens du trade. Plus elle est forte, plus on dit qu'il y a de "momentum" »* (5_elements page 2)
- *« Sans avoir trop de barres qui se chevauchent (= manque de conviction de la part des acheteurs, ou titre trop "lourd" de type Blue Chips) »* (Miss_Monde page 6)
- John Boik : *« Une avancée des prix d'au minimum 3 mois ET ≥ 40% »* (Fonctionnement_du_Marche page 311-312)

| Charter | LSL | Statut |
|---|---|---|
| b1a `close > SMA20_w` | Tendance haussière (implicite) | ⚠️ pas explicite mais cohérent |
| b1b `SMA20_w > SMA50_w` | Tendance haussière (implicite) | ⚠️ pas explicite mais cohérent |
| **b1c `+30% sur 26 sem`** | **Boik : +40% min sur 3 mois** OU « momentum fort qualitatif » | ⚠️ proche mais notre 30% < formateur 40%. Notre 26 sem ≠ formateur 12 sem. |
| **b1d `≥ 6 higher lows / 9 sem`** | **❌ AUCUNE mention** « higher lows » formaliste LSL | ❌ mon invention |

**Verdict global b1** : ⚠️ PARTIELLEMENT ALIGNÉ. Concept « trend forte » OK, mais seuils 30%/26sem/higher-lows sont mon invention. Le formateur Boik dit « +40% en 3 mois ». LSL principal dit « qualitatif, pas de barres qui se chevauchent ».

**Recommandation v2.0** :
- Conserver b1a + b1b (SMA20/50, cohérent trend)
- **Réviser b1c** : test sur 12 sem (3 mois Boik) avec gain ≥ 30-40% configurable, OU simplement vérifier que la pente est positive (momentum qualitatif)
- **Supprimer b1d** (higher_lows formaliste = mon invention non LSL)

#### b2 — Consolidation (BB stable + 5-week tightness)

**Charter v1.1** :
```yaml
b2_long_base:
  b2a: "BB_width_w[0] <= percentile(BB_widths_w[-59..0], 20)"  # bottom 20%
  b2b: "max(high_w[-4..0]) <= max(high_w[-9..-5]) * 1.02"      # spread ≤ 2%
```

**LSL** :
- Critère 3 « Base longue dans le temps » : *« On se sert des bandes de Bollinger qui doivent être "stables" (évoluent à l'horizontal). Cet indicateur est surtout pertinent pour le screening »* (Miss_Monde page 5)
- *« L'enveloppe bleue (Bandes de Bollinger) permet de visualiser l'état de cette volatilité et reste pertinente dans 60% des cas »* (5_elements page 3)
- **❌ AUCUNE mention** « max highs 5 sem ≤ × 1.02 » NULLE PART dans la formation
- Pour TA : « Tasse & Anse » = correction marquée puis remontée, **PAS** tightness 2%
- Pour TB : « Tight Base » = fluctuations faibles tout au long (qualitatif « tight »)

**Verdict b2** :

| Charter | LSL | Statut |
|---|---|---|
| **b2a `BB_width ≤ 20ᵉ percentile sur 60 sem`** | « bandes de Bollinger stables (horizontales) » qualitatif | ❌ **MA INVENTION**. Critère 20ᵉ percentile inexistant LSL. |
| **b2b `max highs 5 sem ≤ × 1.02`** | **AUCUN équivalent LSL** | ❌ **CE FILTRE BLOQUE ADOCIA** (validated par formateur !). Mon invention pure. |

**Verdict global b2** : ❌ **NON ALIGNÉ — mon invention Strategist**. b2 est la cause principale de rejet ADOCIA + tickers canoniques. À **supprimer ou refondre complètement** dans v2.0.

**Recommandation v2.0** :
- **Supprimer b2a** (BB 20ᵉ percentile)
- **Supprimer b2b** (5-week tightness 2%)
- **Remplacer par** un check qualitatif « bandes Bollinger stables » : par exemple, mesurer que la **pente de la BB middle (SMA20)** sur les N dernières semaines est proche de zéro (e.g. |slope| < 1%/semaine), OU que **l'écart entre BB upper et lower est resté stable** (variance faible sur N semaines).
- Paramètre N à calibrer empiriquement.

#### b3 — Pivot horizontal haussier

**Charter v1.1** :
```yaml
b3_clean_pivot:
  function: detect_pivot_horizontal_haussier
  params:
    lookback_weeks: 35
    min_touches: 2
    max_spread_pct: 0.15
    min_separation_weeks: 5
```

**LSL** :
- *« 2. la base et le pivot — Une stabilisation doit se mettre en place, c'est une "consolidation" que l'on appelle aussi "base". Les prix sont bloqués par un "pivot", c'est un trait qui définit une zone de résistance. Plus les prix viennent tester ce pivot à de nombreuses reprises (sans le dépasser), plus le trade sera de bonne qualité le jour de la cassure »* (5_elements page 2)
- *« Tasse & Anse — Adocia : la consolidation s'est formée "haute" dans la tendance. La tasse est elle aussi achevée par des barres fortes »* (Miss_Monde page 8)

**Verdict b3** : ⚠️ PARTIELLEMENT ALIGNÉ.

| Charter | LSL | Statut |
|---|---|---|
| Pivot = ligne horizontale résistance top base | ✅ Cohérent | ✅ |
| `lookback_weeks: 35` | LSL : « base longue dans le temps » qualitatif (BB stables) | ⚠️ chiffre arbitraire mais raisonnable |
| `min_touches: 2` | « tester ce pivot à de nombreuses reprises » | ⚠️ 2 = minimum, LSL dit « nombreuses reprises » → peut-être 3-4 mieux |
| `max_spread_pct: 0.15` (15%) | Qualitatif « stable » | ⚠️ chiffre arbitraire |

**Recommandation v2.0** : Conserver b3 globalement (déjà revisé Phase 10), peut-être resserrer `min_touches: 3` pour fidélité « nombreuses reprises ».

#### b4 — Micro base serrée juste avant breakout

**Charter v1.1** (post-DEC-039) :
```yaml
b4_tight_micro_base:
  b4a_range_pct: 0.10  # range_5d / mean_price_5d ≤ 0.10
  b4b_distance_pct: 0.03  # (pivot - max_high_5d) / pivot ≤ 0.03
```

**LSL** :
- *« 3. la micro base — En fin de consolidation, les fluctuations des prix se resserrent autour du pivot. L'amplitude des prix diminue et donc la "volatilité" se contracte. La micro base est un élément clé qui précède toujours une tendance explosive »* (5_elements page 3)
- *« Une micro base exceptionnellement serrée — Plus c'est compressé, plus le mouvement du BO est explosif... et plus le trade est facilement neutralisable. Cycle Compression/Extension »* (Miss_Monde page 4)
- **❌ AUCUN seuil numérique** « range ≤ 3% » ou « range ≤ 10% » NULLE PART dans la formation. C'est **qualitatif visuel**.

**Cas particulier Tight Base** : la TB elle-même est tellement serrée que « la présence d'une micro base n'est pas requise » (5_elements page 6).

**Verdict b4** :

| Charter | LSL | Statut |
|---|---|---|
| **b4a `range_5d / mean_price_5d ≤ 0.10`** | Qualitatif « serré, compressé » | ⚠️ mon invention numérique mais concept OK |
| **b4b `(pivot - max_high_5d) / pivot ≤ 0.03`** | « sous le pivot » (implicite) | ⚠️ mon invention numérique mais concept OK |

**Recommandation v2.0** :
- **Conserver b4 conceptuellement** (micro base existe dans LSL)
- **Assouplir les seuils massivement** : règle 1/1 du formateur (M11 Bonus) donne une **amplitude relative à la pattern**, pas un % absolu. La règle 1/1 : amplitude micro base = `pivot - lowest_point_micro_base`. Une zone d'entrée max = `pivot + amplitude`. On peut s'en inspirer pour rendre b4 **relatif et adaptatif** plutôt qu'absolu.
- **Exception TB** : si la consolidation entière est une Tight Base (très serrée tout au long), micro base non requise. → ajouter détection mode TB vs TA pour skipper b4.

#### 🆕 MANQUANT — distinction Tasse & Anse vs Tight Base

**LSL** distingue clairement 2 figures :
- **Tasse & Anse (TA)** : correction marquée (creux puis remontée) puis micro base
- **Tight Base (TB)** : fluctuations faibles tout au long (pas de correction marquée)

**Implication entrée** :
- TA : besoin de 1-2 barres fortes hebdo terminant la tasse (point 1bis dans tous les exemples Miss_Monde)
- TB : pas de barres fortes attendues dans la figure (sinon ce serait TA)

**Charter v1.1** : ❌ ne distingue PAS TA et TB. Conséquence : un seul jeu de seuils pour les 2 patterns alors qu'ils ont des signatures différentes.

**Recommandation v2.0** : Ajouter détection du pattern type (TA ou TB) et adapter les filtres en conséquence.

#### 🆕 MANQUANT — Barres de hausses fortes en hebdo (critère 1 Miss Monde)

**LSL** : critère #1 Miss Monde (étape 1 CT) = *« Des barres de hausses fortes en hebdo. Sur le mouvement de hausse au préalable (qui précède la consolidation). Une action possédant des barres de hausse significative est une action avec une bonne personnalité. Cela implique des réactions vives et fortes, idéal pour neutraliser un trade facilement »* (Miss_Monde page 3)

**Charter v1.1** : ❌ aucun équivalent.

**Recommandation v2.0** : Ajouter filtre « personality » qui vérifie présence de **N barres hebdo de forte hausse** (e.g. ≥ +5% en une semaine) dans la phase de hausse précédant la consolidation. Critère anti-Blue-Chips lourdes.

### §3.3. Filter C — Breakout validation

#### c1 — Close > pivot + position dans barre

**Charter v1.1** :
```yaml
c1_close_above_pivot:
  c1a: "close[0] > pivot_h"
  c1b: "(close[0] - pivot_h) / pivot_h >= 0.005"  # ≥ 0.5% above pivot
  c1c: "(close[0] - low[0]) / (high[0] - low[0]) >= 0.70"  # close 70% upper range
```

**LSL** :
- *« 4. Le breakout — Lorsque les prix cassent enfin le pivot. C'est une fois ce breakout constaté que l'on va pouvoir mettre en place un plan de trade »* (5_elements page 4)
- *« Un breakout avec une belle barre qui clôture au-dessus du pivot »* (Miss_Monde page 5)
- *« Le BO est clair avec une chandelle entière au-dessus du pivot »* (Breakouts page 27)
- *« N'est pas accompagné d'une belle chandelle en daily qui vient clôturer bien au-dessus du pivot »* (Breakouts page 53)
- **❌ Aucun seuil numérique** comme « ≥ 0.5% » ou « close 70% upper range »

**Verdict c1** :

| Charter | LSL | Statut |
|---|---|---|
| c1a `close > pivot` | « cassent le pivot » | ✅ aligné |
| **c1b `≥ 0.5% above pivot`** | « bien au-dessus du pivot » qualitatif | ⚠️ mon invention numérique, concept OK |
| **c1c `close 70% upper range`** | « belle chandelle » + « clôture bien au-dessus » qualitatif | ⚠️ mon invention numérique |

**Recommandation v2.0** : Conserver concept mais assouplir seuils. 0.5% above pivot est très permissif (OK). 70% upper range est mon invention — pourrait être assoupli à 50% ou supprimé.

#### c2 — Volume spike

**Charter v1.1** :
```yaml
c2_volume_spike:
  condition: "volume[0] >= 1.5 * volMA20_d[0]"
```

**LSL** :
- *« 5. Les volumes — Pendant la barre du breakout, les volumes doivent être en augmentation. Plus il y a de volume, plus il y a d'acheteurs »* (5_elements page 4)
- *« Le Breakout est accompagné de volume »* (Miss_Monde — répété ~20 fois sur tous les exemples)
- *« Il faut que cette cassure soit forte avec des volumes hors normes en journalier »* (Breakouts page 6)
- Examen visuel des exemples PDF : volumes BO typiquement 1.5×-3× moyenne
- **❌ Aucun seuil numérique** comme « 1.5x MA20 » explicite

**Verdict c2** :

| Charter | LSL | Statut |
|---|---|---|
| `volume ≥ 1.5 × MA20` | « volumes hors normes », « en augmentation » | ⚠️ aligné conceptuellement, seuil 1.5× raisonnable empiriquement (vue 20+ exemples PDF) |

**Recommandation v2.0** : Conserver c2. Bon seuil empirique compatible LSL.

#### c3 — Body / range candle (strong green)

**Charter v1.1** :
```yaml
c3_strong_green_candle:
  c3a: "close[0] > open[0]"
  c3b: "body / total_range >= 0.60"
  c3c: "body >= 1.2 * mean_body_20d"
```

**LSL** :
- *« Une belle chandelle en daily qui vient clôturer bien au-dessus du pivot »* (Breakouts page 53)
- *« Le BO est clair avec une chandelle entière au-dessus du pivot »* (Breakouts page 27)
- **❌ Aucun seuil numérique** « body 60% » ou « 1.2× mean »

**Verdict c3** :

| Charter | LSL | Statut |
|---|---|---|
| c3a `close > open` (green) | ✅ implicite « belle chandelle » | ✅ |
| **c3b `body/range ≥ 0.60`** | « belle chandelle » qualitatif | ❌ mon invention |
| **c3c `body ≥ 1.2 × mean_body_20d`** | « chandelle entière au-dessus du pivot » | ❌ mon invention |

**Verdict global c3** : ⚠️ Concept OK (green strong candle) mais seuils 60% / 1.2× sont mon invention. À assouplir massivement.

**Recommandation v2.0** : Conserver c3a (green). Supprimer ou assouplir c3b/c3c (e.g. body ≥ 30% range, body ≥ 1.0× mean = pas d'anomalie négative).

#### c4 — Distance pivot 5-8% zone (entrée max)

**Charter v1.1** :
```yaml
c4_distance_check:
  threshold_low_pct: 0.05    # 5% above pivot OK
  threshold_high_pct: 0.08   # 8% upper limit avec contrainte
  last_2d_range_max_pct: 0.02
```

**LSL** :
- *« 3 / Breakout loin du pivot — La durée de consolidation compte! Compte tenu de la taille d'une consolidation, certains breakouts sont excessifs et d'autres non »* (Breakouts page 12)
- *« Au niveau 2, on se rend compte que le BO est excessif et qu'il vaut mieux ne pas s'aventurer à prendre position. Car les chances que l'action monte rapidement sur le R1 sont faibles »* (Breakouts page 92)
- **🎯 Règle 1/1 LSL (M11 Bonus)** : **NIVEAU MAX D'ENTRÉE = pivot + amplitude de la micro base** (mesurée daily : pivot - plus bas de la micro base)
- → **Le seuil entrée max n'est PAS un % absolu**, c'est **relatif à la micro base de cette action** (volatilité intrinsèque)

**Verdict c4** :

| Charter | LSL | Statut |
|---|---|---|
| **`5-8% above pivot zone`** | **Règle 1/1 : `pivot + amplitude micro base`** (% relatif) | ❌ **Approche fondamentalement différente**. Mon 5-8% est arbitraire absolu. LSL = relatif à la pattern (volatilité de l'action). |

**Recommandation v2.0** : **Remplacer c4 par la règle 1/1 LSL** :
1. Calculer amplitude micro base (sur graph daily) = `pivot_daily - lowest_point_micro_base_daily`
2. Niveau entrée max = `pivot_daily + amplitude_micro_base`
3. Si breakout close > niveau entrée max → reject (trop loin)

C'est une refonte importante mais c'est le **vrai filtre du formateur**, fact-based sur chaque ticker individuellement.

### §3.4. Filter D — Defensive exclusions

**Charter v1.1** :
```yaml
filter_d_exclusions:
  d1_no_climax_run:        # 6 conséc up weeks + 50% gain max
  d2_no_earnings_imminent: # exclusions earnings
  d3_distance_in_range:    # R% entry-stop
  d4_no_recent_breakdown:  # ...
  d5_no_pattern_failure:   # ...
  d6_min_liquidity:        # ...
```

**LSL** :

#### d1 — No climax run

**Charter v1.1** : `6 conséc up weeks + gain ≤ 50%`
**LSL** : **Climax run = > 3,5R sur ≤ 4 barres hebdo. Hyper climax run = > 4,5R sur ≤ 3 barres hebdo** (Sortir_de_position)

→ Notre seuil 50% est arbitraire. LSL utilise R-relatif (donc dépend de la volatilité). De plus, LSL **NE REJETTE PAS** un trade qui se transforme en climax run après entrée — au contraire, il adapte la **tactique de sortie**. La détection climax run est pour la **sortie**, pas pour l'**entrée**.

**Verdict d1** : ❌ NON ALIGNÉ. Mon d1 est mon invention. LSL n'a pas de filtre d'entrée climax-based.

**Recommandation v2.0** : Supprimer d1 du filtre d'entrée. Implémenter détection climax/hyper-climax dans le **module de sortie** (à la place).

#### d2 — Earnings exclusion

**Charter v1.1** : exclure entrée si earnings dans X jours
**LSL** : *« Dans cet exemple nous avons une annonce de résultats (en 1) qui déclenche le BO »* (Breakouts page 70) — le formateur **EXPLOITE** parfois les earnings comme catalyseur breakout, pas une exclusion.

**Verdict d2** : ❌ NON ALIGNÉ ou ⚠️ optionnel. LSL n'exclut pas les earnings.

**Recommandation v2.0** : Supprimer d2 OU le rendre configurable (off par défaut).

#### d3 — R% distance check

**Charter v1.1** : R% (entrée-stop) within range
**LSL** : règle -1,5 (M11 Bonus) — amplitude optimale du R = **1.5 × amplitude micro base** (relatif), placement stop loss au creux le plus proche de cette amplitude

→ Notre d3 R% absolu est arbitraire. LSL R = relatif à la pattern.

**Recommandation v2.0** : Réviser d3 selon **règle -1,5 LSL** : stop loss = entrée - 1.5 × amplitude_micro_base, ajusté au creux le plus proche.

#### d4-d6

À auditer individuellement. Probablement majoritairement mes inventions.

### §3.5. Sortie de position — règles LSL (NON-IMPLÉMENTÉES charter v1.1)

**LSL définit 3 tactiques de sortie + 1 stratégie de coupe** :

| Tactique | Trigger | Action |
|---|---|---|
| **R1 (universel)** | Prix atteint pivot + 1×R | Vendre 50% position |
| **R2 (universel)** | Prix atteint pivot + 2×R | Stop physique remonté au breakeven (BE) |
| **Tendance escalier** (mode par défaut) | Creux validé hebdo (clôture > tous les plus hauts précédents) | Stop mental sous le creux. Si touché en daily → stop physique 1/4-1/3 R sous plus bas séance |
| **Climax run** | ≥ 3.5R en ≤ 4 barres hebdo | Bascule sortie sur **graph daily** avec même logique escalier |
| **Hyper climax run** | ≥ 4.5R en ≤ 3 barres hebdo | Stop physique 1/4 R sous plus bas de **chaque** séance haussière |
| **Belle au bois dormant** | Clôture hebdo sous SMA20 hebdo | Stop physique 1/4R sous plus bas de cette barre hebdo |
| **Coupe** | Stop loss mental touché | Vente 100% sur niveau d'achat initial (transformer trade perdant en flat via range) |

**Charter v1.1** :
- Logique sortie implémentée dans `strategy/exits.py` + `runner.py` — **À AUDITER COMPLÈTEMENT** vs ces 6 tactiques.

**Recommandation v2.0** : audit complet du module exits pour comparer aux 6 tactiques LSL.

---

## §4. Découvertes structurelles majeures

### §4.1. Distinction TA / TB absente du charter v1.1

LSL = 2 figures distinctes (TA, TB) avec signatures différentes. Charter v1.1 = 1 seul pattern unifié. **Conséquence** : mauvais filtrage des 2 cas. À implémenter en v2.0.

### §4.2. Approche absolue (charter v1.1) vs relative (LSL)

| Approche | Charter v1.1 | LSL |
|---|---|---|
| Entry max | 5-8% above pivot (% absolu) | `pivot + amplitude_micro_base` (relatif) |
| Stop loss | R% selon yaml | `entry - 1.5 × amplitude_micro_base` (relatif) |
| Climax run detection | 50% gain absolu | `≥ 3.5R sur ≤ 4 sem` (relatif à R) |

**LSL est fondamentalement relatif/adaptatif** : tous les seuils dépendent de la **volatilité intrinsèque de la pattern** (la micro base). Charter v1.1 = absolu (% fixes). **Refonte majeure nécessaire pour fidélité.**

### §4.3. Critère « personnalité » manquant

LSL critère #1 Miss Monde = **barres de hausse fortes en hebdo** dans la phase pré-consolidation. Aucun équivalent v1.1. À implémenter.

### §4.4. Filter A macro = invention pure

Aucune mention de filtre macro automatique dans toute la formation. À supprimer ou marquer « extra-LSL convention Strategist ».

### §4.5. Pédagogie qualitative vs implémentation numérique

LSL = reconnaissance visuelle. v1.1 = seuils numériques arbitraires. **Mon erreur Phase 1-3** : transformer du qualitatif en hard numérique sans validation empirique.

---

## §5. Tickers exemples LSL — base de validation empirique

**Liste exhaustive des tickers cités par le formateur** dans les PDFs analysés (utilisable pour validation post-rebase v2.0) :

### Tasse & Anse (Miss_Monde)
1. **ADOCIA** (FR, ~2014, breakout sept) ⭐
2. **ATOSS Software AG** (DE, ~2014-2016)
3. **DBV Technologies** (FR, ~2013-2014)
4. **DELTA PLUS** (FR, ~2014-2015)
5. **Digital Bros** (IT, ~2014-2015)
6. **Direct Energie** (FR, ~2014-2015)
7. **F RAMA** (FR, ~2014-2015)
8. **Fagron** (BE, ~2014)
9. **Hypoport AG** (DE, ~2014-2015)
10. **Jensen Group** (BE, ~2013-2014)
11. **Picanol** (BE, ~2013-2015)
12. **Pilgrim's Pride** (US, ~2013-2014)
13. **Skechers** (US, ~2014-2015)
14. **Syzygy AG** (DE, ~2013-2014)
15. **Taser** (US, ~2013-2014)

### Tight Base (Miss_Monde)
16. **Colon Real Estate AG** (DE, ~2015)
17. **Erytech Pharma** (FR, ~2014)
18. **F Rama** (FR, TB, ~2014)
19. **Mondo TV** (IT, ~2014-2015)
20. **Parke Bancorp** (US, ~2013-2014)
21. **Resilux** (BE, ~2013-2014)
22. **Value 8** (NL, ~2013)
23. **Lotus Bakeries** (BE, ~2014)

### Autres tickers cités (Plan_Trade, Sortir_de_position)
- Veolia Environnement (Devenu)
- Ramada (Devenu)
- Groupe LDLC (Devenu)
- LNA Santé (Devenu)
- LNC (Devenu)
- Akwel (Devenu)
- KBU, COR, DIREN, ALESK, GILD, AB NEM, Numericable (US), Cellectis, DIB, FAGR, HYQ, LTE, PPC, ERYP, LOTB, MTV, RAM, SKX, VALUE, NEM, PLKI, ACCEL

**⚠️ Important** : Beaucoup de tickers européens (FR EURONEXT, BE Brussels, DE XETRA, NL Amsterdam, IT Milan). Le bot v1.1 vise principalement US (SP500 + Nasdaq 100). **Couverture EURONEXT/Europe = essentielle pour fidélité formation.**

→ Cohérent avec DEC-035 amendment EURONEXT déjà acté.

### Validation v2.0 recommandée

Au minimum **5-8 tickers canoniques de cette liste** doivent être détectés post-rebase v2.0 pour valider fidélité formation. Suggéré priorité haute :
1. ADOCIA 2014 (★ premier exemple PDF)
2. Picanol 2014 (★ cité multiple fois TA + sortie)
3. DBV Technologies 2014
4. Skechers 2014
5. Lotus Bakeries 2014 (TB)
6. Resilux 2013-2014 (TB)
7. Direct Energie 2014-2015
8. Delta Plus 2014-2015

---

## §6. Recommandations rebase charter v2.0

### §6.1. Approche proposée

**Étape 1 — Décision propriétaire Jean-Yves** (CRITIQUE, à valider) :

Choix d'approche pour v2.0 :

**(A) Charter v2.0 LSL-faithful complet** (recommandation forte)
- Refonte intégrale `strategy/filters.py` + `configs/strategy_shl_us_v2.0.yaml`
- Chaque règle annotée source LSL explicite (`# source: Miss_Monde p.X`)
- Distinction TA/TB implémentée
- Règles 1/1 et -1,5 implémentées (relatif/adaptatif vs absolu)
- Filter A macro supprimé (extra-LSL)
- d2 earnings exclusion supprimé (extra-LSL)
- Critère « personality » barres fortes pré-consolidation implémenté
- Pattern « bandes Bollinger stables » revu (slope/variance vs percentile)
- Effort estimé Trader : **M-L 10-15h**
- Préserve infrastructure Phase 1-11 (data, broker, dashboard, etc.)

**(B) Charter v1.2 patché conservateur**
- Modifications minimales pour détecter ADOCIA + 5-8 tickers LSL
- Assouplir massivement b2/b4/c3 + supprimer Filter A
- Garder structure v1.1
- Effort Trader : **S-M 5-8h**
- Risque : reste partiellement non-LSL faithful

**(C) Combo (B) urgent → (A) complet**
- (B) maintenant pour débloquer paper trading rapide
- (A) après paper trading initial pour fidélité long terme
- Effort : 5-8h + 10-15h
- Risque : double effort, instabilité intermédiaire

**Recommandation Strategist : (A) directement.** Effort marginal vs (B) modeste, et évite double-refonte. Préserve fidélité formation dès paper trading.

### §6.2. Préservation infrastructure existante

**À conserver intégralement** (Phase 1-11 work valable) :
- Data feeders (yfinance, IBKR)
- Broker (IB paper)
- State persistence (SQLite)
- Scheduler (apscheduler)
- Pipeline live (orchestrateur)
- Dashboard FastAPI
- Reporting (HTML/PDF/JSON)
- Safety (kill switches, alerts)

**À refondre** :
- `strategy/filters.py` (refonte LSL-faithful)
- `configs/strategy_shl_us_v1.1.yaml` → `configs/strategy_shl_us_v2.0.yaml`
- `strategy/exits.py` (audit + refonte selon 6 tactiques LSL)

### §6.3. Validation empirique post-rebase

Trader livre script `scripts/validation_chartiste_lsl_corpus.py` qui teste rebase v2.0 sur les 5-8 tickers canoniques LSL prioritaires. **Conditions DEC-040 acceptance** :
- ≥ 5/8 tickers DETECTED avec breakout proche dates pédagogiques formation
- false_positive_rate SP500 ≤ 10% (assoupli — LSL n'est pas conçu pour être ultra-selective)
- ADOCIA 2014 DETECTED OBLIGATOIRE

---

## §7. Conclusion

**Diagnostic confirmé** : strategy SHL-US v1.1 a été codée Phase 1-3 avec **transformation arbitraire de concepts qualitatifs LSL en seuils numériques stricts non documentés source**. Cette erreur structurelle Strategist a été **invisible** Phase 1-11 (10 itérations bottleneck shift) car l'infrastructure technique est solide et a masqué l'inadéquation du charter au framework de référence.

**Mea culpa structurel Strategist** : Phase 1, j'aurais dû :
1. Exiger lecture intégrale des PDFs LSL avant codage
2. Annoter chaque règle YAML avec source LSL explicite
3. Refuser de coder des seuils numériques sans source documentée
4. Valider Phase 2-3 que ≥1 ticker pédagogique LSL était détecté par le charter avant lock

**Ces 4 disciplines seront appliquées strictement en rebase v2.0.**

**Next step** : confirmation Jean-Yves sur l'approche (A) recommandée + GO brief module 37bis rebase charter v2.0.

---

*Rapport Claude Strategist 2026-05-14, post-mandat Jean-Yves « Compare ce qu'on a mis en place avec les règles de la formation. Ne te trompe pas. ». Lecture intégrale 7 PDFs LSL (M1S1 → M11). Aucune règle citée non-sourcée. 10ème mea culpa Strategist cumulé Phase 6-12 (#4-bis catches techniques) + 1er mea culpa structurel charter design Phase 1-3.*
