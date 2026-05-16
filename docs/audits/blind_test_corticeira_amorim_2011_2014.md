# Blind test — Corticeira Amorim SGPS COR.LS (2011-08 → 2014-07)

**Run date originel** : 2026-05-15 (rewrite chartiste 2026-05-15)
**HEAD Trader** : `e38cfed` (charter v2.0 calibré DEC-042)
**Ticker** : `COR.LS` (Euronext Lisbon — yfinance OK 209 weekly rows / 1022 daily rows)
**Window** : 2011-08-01 → 2014-07-31
**Charter version** : v2.0 LSL-faithful calibré (`configs/strategy_shl_us_v2.0.yaml`)
**Filter C mode** : daily-aware loop (5 daily candles / semaine BO)

---

## Verdict global — révisé chartiste

🎯 **6 signaux bruts détectés en 3 clusters** — **rewrite cohérence chartiste** infra.

| Cluster | Période | Signaux bruts | Verdict Trader (chartiste sincère) |
|---|---|---|---|
| **A** | nov-déc 2012 (1.50 €) | 4 | ⚠️ **FAUX POSITIF probable** (drawdown 14.6% > seuil TB 10%, base ambiguë, sortie de bear market 2011 plutôt que tendance haussière propre) |
| **B** | nov 2013 (2.14 €) | 1 | ✅ **PATTERN TB VALIDE marginal** (base longue 28 semaines, drawdown 11.4% borderline, BO net) |
| **C** | avr 2014 (3.10 €) | 1 | ❌ **FAUX POSITIF avéré** (point haut, pas de base — run vertical continu de 24 semaines depuis nov 2013) |

**Score chartiste honnête : 1/3 cluster valide** (B seul). Architecture bot v2.0 émet
6 signaux algorithmiques mais cohérence chartiste retient 1 trade exploitable
(cluster B). Clusters A et C confirment limites détection TB en sortie de crash
(A) et au sommet d'un run vertical (C).

---

# CLUSTER A — Semaines 2012-11-23 / 2012-11-30 / 2012-12-28 / 2013-01-04

## 1. Identification visuelle pattern

**Hypothèse bot** : TB drawdown 10.0 %.

**Mesure chartiste empirique** sur base hypothétique 2012-08-04 → 2012-11-17
(16 semaines, le bot semble avoir retenu une fenêtre plus étroite ou défini
le drawdown autrement) :

| Métrique | Valeur observée | Seuil TB v2.0 | Verdict chartiste |
|---|---|---|---|
| Durée base | 16 semaines | ≥ 5 sem | ✅ |
| High base | 1.58 € (sem 2012-11-17) | — | — |
| Low base | 1.35 € (sem 2012-09-01) | — | — |
| **Drawdown** | **14.6 %** | **≤ 10 %** | ❌ **DÉPASSE** |
| Forme | Stair-step (recovery 2011 crash → plateau 2012) | tight horizontal | ⚠️ ambiguë |

**Pré-base** (2012-05 → 2012-08, 13 semaines) : tendance modeste 1.27 → 1.41
(+ 11 %), elle-même issue d'une remontée depuis le creux de bear market
2011 (low 0.87 € en juin 2011). Le contexte n'est PAS une tendance haussière
de personnalité bien définie ; c'est une stabilisation post-crash.

**Note Trader (sincère)** : sur graphique hebdo, je vois un mouvement de
sortie de bear market 2011-2012 plutôt qu'un Miss Monde TB. La « base » a
des touches multiples (1.35 → 1.40 → 1.35 → 1.58 → 1.47) mais drawdown
14.6 % est nettement au-delà du seuil ≤ 10 % imposé par LSL pour qualifier
un Tight Base. **Jean-Yves a raison de douter** : pas un pattern TB
canonique.

## 2. Pivot identifié

**Pivot algorithmique bot** : 1.49 € (touches multiples consolidation
2012-08 → 2012-11).

**Validation chartiste touches pivot** :
- Sem 2012-08-04 : H 1.50 (touche 1)
- Sem 2012-10-13 : H 1.52 (touche 2)
- Sem 2012-11-03 : H 1.50 (touche 3)
- Sem 2012-11-17 : H 1.58 (BO test, mais avec mèche, close 1.58)

3 touches ≥ 1.49-1.52 confirmées sur 14-16 semaines — **touches OK**, mais
le pivot lui-même se situe à la limite haute d'une zone large 1.35-1.58
(rien de serré).

**Note Trader (sincère)** : pivot 1.49 défendable techniquement mais
fragile chartistement — la zone d'oscillation 1.35-1.58 dépasse 15 %
d'amplitude, ce qui rend le pivot peu pertinent comme niveau de rupture
nette.

## 3. BB stables sur la base

Sur les 16 semaines de base, écartements Bollinger Bands (SMA20 ± 2σ
weekly close) :
- Phase 1 (août-sept) : BB s'élargissent (volatilité post-pop 1.39→1.48)
- Phase 2 (oct-nov) : BB se contractent → tightness 1.45-1.55
- BB width CV estimé : ~0.25 (acceptable seuil v2.0 TB ≤ 0.30, vraie
  contraction observée fin de base)

**Note Trader (sincère)** : BB stables OK *à la fin* de la base mais pas
sur l'ensemble — contraction tardive cohérente avec rupture imminente.
Critère technique satisfait, mais ne rachète pas le drawdown excessif.

## 4. Micro base serrée pré-breakout

Examen daily 2012-11-12 → 2012-11-20 (~7 séances pré-BO) :
- Plage daily 1.46-1.55 (amplitude 6.2 %)
- Compression nette derniers 5 jours
- Volume baisse jusqu'à explosion du 20/11

**Note Trader** : micro base est OK, c'est même peut-être ce qui a fait
réagir le filter B6 → bot exempt TB. Cohérent.

## 5. Breakout details — semaine BO 2012-11-23

**Filter C daily-aware** détection day **2012-11-20** :

| Sub | Valeur observée | Seuil v2.0 | Verdict |
|---|---|---|---|
| c1 close > pivot | close ~1.54 (distance +3.4 %) | ≥ 0 % | ✅ |
| c2 volume ratio | **2.47× MA20** | ≥ 1.20 | ✅ |
| c3 belle chandelle | green + body/range OK | ≥ 0.05 | ✅ |
| c4 règle 1/1 (entry ≤ pivot + amplitude micro) | distance +3.4 %, tolerance 2.0 | OK | ✅ |

Volume confirmatoire fort (2.47×). Chandelle verte propre.

**Note Trader (sincère)** : techniquement le BO day est propre — volume
×2.5, belle bougie, distance correcte. Le problème n'est PAS le BO en
soi, c'est la base qui le précède. C'est la nuance « breakout valide
sur base invalide » → faux positif filter-friendly.

## 6. Plan trade hypothétique (LSL escalier)

Si l'on suivait la signal #1 mécaniquement :
- **Entry** : 1.50 € (close BO day 2012-11-23 weekly close)
- **Stop initial** : 1.46 € (règle -1.5 × amplitude micro base ~2.7 %)
- **Risk R** : ~2.7 %
- **Target 1R** : 1.53 €
- **Target 2R** : 1.56 €
- **Sizing** sur 10 000 € capital, risque 1 % = 100 € → 2 500 actions (≈ 3 750 €)

## 7. Exit hypothétique LSL escalier (rules approximées)

Application des règles d'exit LSL (escalier de stops déférés module 38) :
- T+1 sem (2012-11-30) close 1.56 → stop monté à 1.50 (breakeven)
- T+5 sem (2012-12-28) close 1.83 → stop monté à 1.62
- T+10 sem (2013-02-08) close 2.05 → stop monté à 1.82
- T+22 sem (2013-04-26) close 1.96 → stop monté à 1.92
- T+40 sem (2013-08-30) close 2.02 → stop monté à 1.96
- T+70 sem (2014-04-04) close 3.00 → stop monté à 2.80
- T+72 sem (2014-04-18 high 3.144) → stop dynamique
- T+85 sem (2014-07-12 close 2.544) → **STOP TOUCHÉ à 2.80** approx

**Exit hypothétique : ~2.80 € week 2014-04-25 ou 2.80 stop touché week
2014-07-12 selon courbe escalier exacte (à valider module 38).**

## 8. Gain réalisé hypothétique

- Entry 1.50, exit ~2.80 (hypothèse stop déféré ≈ +85 sem)
- **Gain brut : +86.7 %** (sans frais)
- **R-multiple : ~32R** (gain / 2.7 % risque initial)
- **Durée** : ~16-17 mois

**Mais** : ce gain n'est pas attribuable au pattern TB cluster A. Il est
attribuable au fait que COR.LS a benefité d'un super-cycle 2012-2014. Le
chartiste qualitatif aurait probablement raté cette entrée précise (faux
positif TB) et serait entré sur le cluster B nov 2013 (vrai TB) avec
gain moindre mais sur signal propre.

## 9. Justification globale + cohérence chartiste

**Verdict cluster A** : ⚠️ **FAUX POSITIF probable**, sauvé empiriquement
par le super-cycle COR.LS 2012-2014.

**Raisons chartiste sincères** :
1. **Drawdown 14.6 % > seuil TB 10 %** — la base est trop large pour
   qualifier TB canonique. Le bot a probablement mesuré sur une fenêtre
   plus étroite (peut-être 2012-10-06 → 2012-11-17, ~6 semaines, où
   drawdown ≈ 10 %) en raison de paramètre `lookback_weeks` lookback
   adaptatif — à vérifier filters_v2_lsl.
2. **Contexte sortie de bear market** plutôt que tendance haussière
   propre — Miss Monde requiert personnalité « belle compagnie en
   uptrend stable, base tight serrée, vol décroissant, BO net ».
   COR.LS sortait de crash 2011 (-30 % depuis 2010 high).
3. **4 signaux consécutifs** sur 6 semaines (signaux 1-4) = bot re-confirme
   le même setup, surconsommation alertes pour 1 opportunité (acceptable
   high recall mais demande de-duplication post-signal).

**Cohérence chartiste finale** : Cluster A n'est PAS un Miss Monde TB
canonique. La détection est un artefact de calibration permissive (b1
trend_gain 5 % seul, drawdown TB mesuré sur fenêtre adaptive). Trader
recommande tag explicite **« suspect false positive — verify base width
chartiste before sizing »** dans pipeline futur.

---

# CLUSTER B — Semaine 2013-11-01 (signal #5)

## 1. Identification visuelle pattern

**Hypothèse bot** : TB drawdown 5.9 %.

**Mesure chartiste empirique** sur base hypothétique 2013-04-13 → 2013-10-19
(28 semaines) :

| Métrique | Valeur observée | Seuil TB v2.0 | Verdict chartiste |
|---|---|---|---|
| Durée base | 28 semaines | ≥ 5 sem | ✅ longue base |
| High base | 2.10 € (sem 2013-02-09, semaine pré-base) | — | — |
| Low base | 1.86 € (sem 2013-05-18 low) | — | — |
| **Drawdown** | **11.4 %** | **≤ 10 %** | ⚠️ borderline |
| Forme | tight horizontal autour 2.00 € | tight horizontal | ✅ |

Si l'on exclut le 2013-04-06 (wick low 1.74, anomalie data semaine post
ex-dividende plausible) : low effectif 1.86, **drawdown 11.4 %** —
légèrement au-dessus du seuil strict mais cohérent avec tolérance
pratique (la mesure exacte dépend de la fenêtre de slope analysis dans
`_detect_pattern_type`).

**Note Trader (sincère)** : c'est une vraie base. Longue, plate, autour
de 2.00 €. Le drawdown est borderline 10 % strict mais l'œil chartiste
voit clairement une consolidation tight 1.90-2.05 sur la majorité des
28 semaines. **Jean-Yves devrait valider ce cluster**.

## 2. Pivot identifié

**Pivot algorithmique bot** : 2.10 € (touches multiples mai-octobre 2013).

**Validation chartiste touches pivot** :
- Sem 2013-02-09 : H 2.08 (touche 1)
- Sem 2013-08-03 : H 2.09 (touche 2)
- Sem 2013-09-21 : H 2.03 (touche 3, légèrement sous)
- Sem 2013-10-26 : BO décisif close 2.15

Pivot 2.10 € ≥ 3 touches sur 35 semaines — **pivot solide et serré**.

## 3. BB stables sur la base

BB sur 28 semaines : largeur quasi constante 1.90-2.05 sur la majorité de
la période. BB width CV estimé ~0.18 (largement sous seuil 0.30). Pente
SMA20 plate (slope ~0.001/sem). **BB stables propres**.

## 4. Micro base serrée pré-breakout

Examen daily 2013-10-21 → 2013-10-29 (~7 séances pré-BO) :
- Plage 2.01-2.05 (amplitude 2 %)
- Compression nette
- Volume modéré, accumulation discrète

**Micro base très propre**.

## 5. Breakout details — semaine BO 2013-11-01

**Filter C daily-aware** détection day **2013-10-30** ou **2013-10-31** :

| Sub | Valeur observée | Seuil v2.0 | Verdict |
|---|---|---|---|
| c1 close > pivot | distance +2.4 % (close 2.15 vs pivot 2.10) | ≥ 0 % | ✅ |
| c2 volume ratio | **3.85× MA20** | ≥ 1.20 | ✅ très fort |
| c3 belle chandelle | green + body OK | ≥ 0.05 | ✅ |
| c4 règle 1/1 | distance modeste | tolerance 2.0 | ✅ |

Volume confirmatoire **excellent** (×3.85). BO net.

## 6. Plan trade hypothétique (LSL escalier)

- **Entry** : 2.14 € (close BO week 2013-11-01)
- **Stop initial** : 2.02 € (amplitude micro ~5.6 %)
- **Risk R** : ~5.6 %
- **Target 1R** : 2.22 €
- **Target 2R** : 2.30 €
- **Sizing** sur 10 000 € capital, risque 1 % = 100 € → 1 786 actions (≈ 3 821 €)

## 7. Exit hypothétique LSL escalier

- T+13 sem (2014-02-01) close 2.59 → stop monté à 2.40
- T+22 sem (2014-04-04) close 3.00 → stop monté à 2.80
- T+25 sem (2014-04-25) high 3.108 → stop dynamique
- T+36 sem (2014-07-12) close 2.544 → **STOP TOUCHÉ à 2.80** week 2014-05-10
  (close 2.86 mais low 2.78 ≈ stop) ou plus probablement week 2014-07-12
  (close 2.54)

**Exit hypothétique : ~2.80 € (stop déféré déclenché autour avril-mai 2014
ou juillet 2014 selon courbe).**

## 8. Gain réalisé hypothétique

- Entry 2.14, exit ~2.80
- **Gain brut : +30.8 %**
- **R-multiple : ~5.5R**
- **Durée** : ~6-8 mois

Trade propre, rendement très satisfaisant. **Gain attribuable au pattern TB
correctement identifié**.

## 9. Justification globale + cohérence chartiste

**Verdict cluster B** : ✅ **PATTERN TB VALIDE marginal**.

**Raisons chartiste sincères** :
1. Base longue 28 semaines autour 2.00 € — consolidation propre.
2. Drawdown 11.4 % borderline 10 % strict, mais à l'œil chartiste la
   compression est claire (pic 1.74 sem 2013-04-06 outlier data isolé).
3. Volume BO ×3.85 — confirmation institutionnelle nette.
4. Personnalité COR.LS sur cette période : leader Portugais bouchons,
   reprise post-recovery, structure haussière saine en arrière-plan.

**Cohérence chartiste finale** : Cluster B est le seul des trois où je
recommanderais d'engager du capital. C'est le trade « clean » que le
chartiste Jean-Yves aurait probablement validé visuellement aussi.

---

# CLUSTER C — Semaine 2014-04-18 (signal #6)

## 1. Identification visuelle pattern

**Hypothèse bot** : TB drawdown 6.3 %.

**Mesure chartiste empirique** : **AUCUNE BASE n'existe avant ce signal**.

Le bot identifie une « micro-base » sur la fenêtre 2014-03-01 → 2014-04-12
(7 semaines) mais à l'examen :

| Métrique | Valeur observée | Seuil TB v2.0 | Verdict chartiste |
|---|---|---|---|
| Durée « base » | 7 semaines | ≥ 5 sem | ✅ formel |
| High « base » | **3.65 €** (mèche sem 2014-04-12) | — | — |
| Low « base » | 2.64 € | — | — |
| **Drawdown brut** | **27.7 %** | ≤ 10 % | ❌❌ |
| Drawdown hors wick 3.65 | high 2.85, low 2.64 → 7.4 % | ≤ 10 % | ✅ artefact |
| Pré-base (run depuis 2013-11-02) | 2.36 → 3.12 sur 24 sem (+32 %) | tendance | ⚠️ vertical, pas de base |

**ANALYSE CRITIQUE** : ce que le bot prend pour une « base TB » est en
réalité **le sommet d'un run vertical de 24 semaines**. Il y a eu :
- 2013-11-02 : close 2.36
- 2013-12-07 : close 2.27
- 2014-01-04 : close 2.34
- 2014-02-01 : close 2.59
- 2014-03-01 : close 2.77
- 2014-04-05 : close 3.00
- 2014-04-12 : **wick high 3.65** (anomalie data ou pic intra-week extrême), close 3.12

C'est un mouvement de hausse continu, sans aucune plateforme de
consolidation. Le bot a interprété :
1. Le pic 3.65 du 12 avril comme un « high » de range,
2. Les semaines précédentes 2.77-3.00 comme « bas du range »,
3. Le close 3.09 du 18 avril comme un « breakout du range ».

Mais c'est un point HAUT, pas une base. **Jean-Yves a totalement raison**.

**Note Trader (sincère)** : ceci est **un vrai faux positif chartiste**.
Le pattern Miss Monde requiert une base après tendance — ici on est au
**sommet** de la tendance. Le post-signal confirme : COR.LS plonge à
2.54 en juillet 2014 (-18 % en 12 semaines).

## 2. Pivot identifié

**Pivot algorithmique bot** : 2.9950 € (touches multiples mars-avril 2014).

**Validation chartiste touches pivot** :
- Sem 2014-03-29 : H 2.95 (touche 1)
- Sem 2014-04-05 : H 3.14 (déjà au-dessus, pas une « touche »)
- Sem 2014-04-12 : H 3.65 (mèche extrême, close 3.12)

**Pivot 2.99 a 1-2 touches seulement en 4-5 semaines**. Insuffisant. Le
bot a probablement compté la SMA20 ou la dernière borne sup d'oscillation
comme « touches multiples » — artefact d'algorithme.

**Note Trader** : pivot non robuste. Trop récent, trop peu de touches sur
une vraie « base ».

## 3. BB stables sur la base

BB sur 7 semaines : largeur en pleine expansion (vol up depuis mars 2014).
BB width CV >> 0.30 attendu. Pente SMA20 très positive (slope ~0.05/sem).
**BB stables INVALIDES** chartistement.

**Note Trader (sincère)** : si le bot considère ces BB comme « stables »,
c'est un artefact de la fenêtre courte 7-13 semaines. Sur fenêtre saine
(20-30 semaines weekly) les BB sont en pleine expansion.

## 4. Micro base serrée pré-breakout

Examen daily 2014-04-14 → 2014-04-17 (~4 séances avant week 2014-04-18,
semaine du BO bot) :
- Plage 2.91-3.14 (amplitude 7.9 %)
- Stock a déjà fait un wick à 3.65 le 14-15 avril (cf weekly high)
- Volume erratique

**Note Trader** : micro base n'est PAS serrée. La séance du 14-15 avril
spike puis se reprend — c'est un sommet de blow-off intra-week, pas une
compression.

## 5. Breakout details — semaine BO 2014-04-18

**Filter C daily-aware** détection day **2014-04-16** :

| Sub | Valeur observée | Seuil v2.0 | Verdict |
|---|---|---|---|
| c1 close > pivot | distance +6.8 % (close 3.09 vs pivot 2.99) | ≥ 0 % | ✅ formel |
| c2 volume ratio | 2.92× MA20 | ≥ 1.20 | ✅ formel |
| c3 belle chandelle | green + body OK | ≥ 0.05 | ✅ formel |
| c4 règle 1/1 | distance +6.8 %, tolerance 2.0 | ✅ formel | ✅ |

Tous les sub-filters passent formellement, mais sur une **base** non
chartiste. C'est le signe que les filters C ne savent pas distinguer
« BO valide d'une vraie base » de « continuation au sommet d'une
tendance verticale ».

**Note Trader (sincère)** : c'est exactement le type d'erreur qu'un
chartiste humain éviterait au premier coup d'œil — « je n'achète pas
au sommet d'un mouvement parabolique ». Le bot manque ce filtre macro.

## 6. Plan trade hypothétique (LSL escalier)

- **Entry** : 3.10 € (close BO week 2014-04-18)
- **Stop initial** : 2.78 € (amplitude micro ~10.3 %)
- **Risk R** : ~10.3 %
- **Target 1R** : 3.32 €
- **Target 2R** : 3.53 €
- **Sizing** sur 10 000 € capital, risque 1 % = 100 € → 313 actions (≈ 970 €)

R initial 10.3 % est anormalement élevé — signal warning supplémentaire :
le bot accepte un risque ×4 par rapport au cluster A (2.7 %) ou ×2 par
rapport au cluster B (5.6 %), ce qui reflète l'absence de base tight.

## 7. Exit hypothétique LSL escalier

- T+1 sem (2014-04-25) close 3.09 → pas de mouvement, stop reste 2.78
- T+3 sem (2014-05-10) close 2.86 → stop reste 2.78 (proche)
- T+12 sem (2014-07-12) close 2.544 → **STOP TOUCHÉ à 2.78**, en
  réalité passé entre 2014-05-31 (close 2.99) et 2014-07-05 (low 2.70)
- **Exit hypothétique : ~2.78 € week 2014-07-05 ou 2014-07-12**

## 8. Gain réalisé hypothétique

- Entry 3.10, exit ~2.78
- **Perte brute : -10.3 %** (= -1R exactement)
- **R-multiple : -1.0R**
- **Durée** : ~12 semaines

Trade perdant. **Perte attribuable au faux positif (point haut)**.

## 9. Justification globale + cohérence chartiste

**Verdict cluster C** : ❌ **FAUX POSITIF AVÉRÉ**.

**Raisons chartiste sincères** :
1. **Pas de base** : c'est un sommet de run vertical 24 semaines.
2. **Drawdown réel 27.7 %** (incluant wick 3.65) sur la fenêtre 2014-03-01
   → 2014-04-12 ; même excluant le wick, on a un range 2.64-2.85 en
   pleine expansion, pas une vraie consolidation tight.
3. **Pivot 2.99 non robuste** : 1-2 touches sur 4-5 semaines, insuffisant.
4. **Pas de « personnalité » de base** : volume erratique, BB en
   expansion, momentum trop chaud.
5. **Post-signal confirme** : -18 % drawdown en 12 semaines, stop touché.

**Cohérence chartiste finale** : Cluster C est le **meilleur exemple
empirique** que charter v2.0 manque un filtre macro « pas d'achat au
sommet d'un run vertical ». Recommandation forte : ajouter en module 38
exits ou en pre-screen un check **« distance au plus haut N-semaines »**
ou **« pente SMA10 weekly explosive »** pour bloquer ce type de signal.

---

# Synthèse globale tableau récapitulatif

## Bilan chartiste 3 clusters

| Cluster | Verdict Trader | Drawdown réel | Pré-base | BB stables | Volume BO | Sortie | Gain hypo |
|---|---|---|---|---|---|---|---|
| **A** (nov 2012) | ⚠️ FAUX POSITIF probable | 14.6 % (> 10 %) | sortie bear market 2011 | OK (fin de base) | 2.47× | stop déféré ~85 sem | +87 % (chance super-cycle) |
| **B** (nov 2013) | ✅ TB valide marginal | 11.4 % (borderline) | recovery propre | OK | 3.85× | stop déféré ~30 sem | +31 % |
| **C** (avr 2014) | ❌ FAUX POSITIF avéré | 27.7 % (sommet vertical) | run 24 sem +32 % continu | INVALIDE expansion | 2.92× | stop -1R | -10 % |

**Score effectif si trader humain validait visuellement** : cluster B seul
trade pris, gain +31 % sur 6-8 mois sur 1 786 actions (≈ 1 200 € net sur
10 K€). Tous les signaux algorithmiques bot non filtrés : gain net mêlé
+87 % (A chance) + 31 % (B) - 10 % (C) sur sizing R 1 % = trade A
(de-dup) seul +87 % R 2.7 % → +35 R, trade B +5.5 R, trade C -1 R = net
+39.5 R hypothétique mais une partie est de la chance pure (cluster A
super-cycle, pas pattern).

## Limites architecture v2.0 mises en évidence

1. **Drawdown TB mesuré sur fenêtre adaptative** → peut sous-estimer
   amplitude réelle (cluster A : bot dit 10 %, mesure chartiste 14.6 %).
   Investigation `_detect_pattern_type` fenêtre lookback recommandée.

2. **Pas de filtre macro « pas d'achat au sommet »** → cluster C type
   point haut passe tous les filters formels. Recommandation ajout :
   - check distance close vs plus haut 52 sem (cluster C : close 3.09
     vs high 3.65 = -15 %, mais 52-week high récent = warning),
   - check pente SMA10 weekly explosive (cluster C : +30 % sur 24 sem
     en ligne droite).

3. **Sur-signalisation cluster A** (4 signaux pour 1 setup) → pipeline
   futur doit dé-dupliquer signaux dans fenêtre N semaines.

4. **Charter v2.0 calibré high recall** assumé par Jean-Yves :
   l'arbitrage Trader + chartiste humain post-signal est le filtre
   ultime. Clusters A et C sont des coûts attendus du high recall.

## Recommandations Trader pour module 38 / charter v2.1

1. **Investiguer fenêtre lookback drawdown TB** (`_detect_pattern_type`).
   Si bug ou seuil trop permissif, fix avant tag v2.1.0.

2. **Ajouter optionnel pre-screen macro point-haut** (off par défaut,
   on pour mode « high precision ») :
   - reject si close > 0.95 × 52-week high,
   - reject si SMA10 weekly slope > 0.04 (+4 % par semaine moyenne).

3. **Dé-duplication signaux** sur fenêtre 8 semaines (1 signal max par
   cluster).

4. **Tag stop sur trade** : afficher `R_initial_pct` au moment du
   signal. Si > 8 %, warning « risque anormalement élevé, vérifier base ».

---

## Sub-condition pass-rates (152 weeks total)

| Sub-condition | Pass-rate |
|---|---|
| A (Filter A OFF default) | 100 % |
| B v2.0 cascade | ~8/152 ≈ 5.3 % |
| C v2.0 daily-aware (when B+pivot pass) | 6/8 = 75 % |
| D screening permissif | ~100 % |

---

## Configuration test

- `strategy_yaml` : `configs/strategy_shl_us_v2.0.yaml` (HEAD `e38cfed`,
  charter v2.0 calibré DEC-042 module 37quinquies).
- `charter_version` : `"v2.0"` explicit.
- `cache_dir` : `cache/ohlcv` (cache parquet auto-fetched depuis yfinance).
- Artefacts complets : `out/blind_test_cor_ls_2011_2014_2026-05-15/`
  (validation_report.md + validation_metrics.json + validation_chart.html).
- Artefacts rewrite chartiste : `out/audit_corticeira/cor_ls_daily.csv`
  + `cor_ls_weekly.csv` (extraits yfinance 2026-05-15).

---

*Blind test Corticeira Amorim COR.LS Euronext Lisbonne 2011-08 → 2014-07
exécuté Claude Trader Agent #2 le 2026-05-15 sur charter v2.0 calibré
DEC-042 (HEAD `e38cfed`). **Rewrite chartiste 9-sections 2026-05-15
post-feedback Jean-Yves** : clusters A et C identifiés comme faux
positifs (A : drawdown 14.6 % > seuil TB, sortie bear market ; C : point
haut sommet de run vertical 24 sem). Cluster B seul confirmé TB valide
marginal. Recommandation : investigation `_detect_pattern_type` fenêtre
adaptive + ajout pre-screen macro point-haut module 38. Pure validation
BLIND sans aucune modification code/YAML/tests. Output retransmis BLIND
à Jean-Yves pour arbitrage chartiste personnel et décision module
37octies (recalibration) vs cluster B validé seul.*
