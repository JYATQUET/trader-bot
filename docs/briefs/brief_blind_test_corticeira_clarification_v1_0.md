# Brief module 37septies — Clarification BLIND test Corticeira Amorim — format chartiste + justifications v1.0

**Phase** : 12septies (clarification format BLIND test pour validation chartiste Jean-Yves)
**Module** : 37septies (extension `docs/audits/blind_test_corticeira_amorim_2011_2014.md` — pas de modification code/YAML)
**Auteur** : Claude Strategist
**Date** : 2026-05-15
**Statut** : Round 1 brief posé — GO Round 3 direct

---

## §1. Contexte mandat Jean-Yves

Post-livraison module 37sexies (6 signaux TB détectés en 3 clusters), Jean-Yves rejette le format et demande clarifications majeures :

> *« Il faut que cela soit plus clair. Il faut que le trader identifie le début du pattern, la fin du pattern (avec le BO) et ensuite à quel zone de prix il vend et le gain apporté de son trade. »*
>
> *« De plus, je ne vois pas du tout de pattern TB (ou TA d'ailleurs) au cluster A, j'aimerais qu'il justifie avec les éléments du point précédent. »*
>
> *« Pour le cluster B, je réserve ma réponse en fct des détails qu'il va donner au point précédent. »*
>
> *« Pr le cluster C, avril 2014 est un point haut dc encore une fois je ne vois pas pq il considère que c'est un TB »*

**Implications critiques** :
1. Format output actuel insuffisant — Jean-Yves veut **vue chartiste** : début pattern + fin (BO) + zone vente + gain
2. Cluster A (nov-déc 2012) : Jean-Yves **ne voit pas de TB** → suspect faux positif
3. Cluster C (avril 2014) : Jean-Yves note **point haut** sur le chart → pas un breakout TB classique
4. **Validation chartiste suspendue** jusqu'à clarification détaillée

---

## §2. Mission

### §2.1. Pas de modification code / YAML

**Hors scope** :
- Aucune modif `strategy/filters_v2_lsl.py`
- Aucune modif `configs/strategy_shl_us_v2.0.yaml`
- Aucune calibration / ajustement seuils
- Pure clarification format output

### §2.2. Pour CHAQUE cluster (A, B, C) — format chartiste détaillé

Réécrire `docs/audits/blind_test_corticeira_amorim_2011_2014.md` avec, pour chaque cluster, le détail suivant :

```markdown
## Cluster X — Date BO ZZZZ-ZZ-ZZ — Pattern type [TA / TB]

### 1. Identification visuelle du pattern

**Début du pattern** : YYYY-MM-DD (semaine où la base commence à se former)
**Fin du pattern / Semaine breakout** : YYYY-MM-DD
**Durée pattern** : N semaines

**Justification chartiste pattern type [TA ou TB]** :
- Pré-base : prix de départ vers le high pré-base (mouvement de hausse précédant la consolidation)
- High pré-base : XX.XX € (date YYYY-MM-DD)
- Low base : XX.XX € (date YYYY-MM-DD)
- Drawdown observé : XX.X% = (high_pré_base - low_base) / high_pré_base
- Conclusion type : **TB** si drawdown < 10% / **TA** si drawdown ≥ 15% / **TA marginal** si entre

### 2. Pivot identifié

**Pivot** : XX.XX €
**Période identification pivot** : YYYY-MM-DD à YYYY-MM-DD
**Nombre de touches** : N (≥ seuil 2 v2.0)
**Détail touches** :
  - Touch 1 : YYYY-MM-DD à XX.XX €
  - Touch 2 : YYYY-MM-DD à XX.XX €
  - ...

### 3. Bandes de Bollinger stables

**SMA20 slope** : XX.XX % par semaine (≤ seuil 1%/sem v2.0)
**BB width CV** : X.XX (≤ seuil 0.40 v2.0)
**Fenêtre stabilité** : YYYY-MM-DD à YYYY-MM-DD (N semaines)

### 4. Micro base serrée (juste avant BO)

**Plus haut micro base (≈ pivot daily)** : XX.XX €
**Plus bas micro base (sur 5 jours daily pré-BO)** : XX.XX €
**Amplitude micro base** : XX.XX € (XX.X% du pivot, vs seuil 30% v2.0)
**Période micro base** : YYYY-MM-DD à YYYY-MM-DD (5 jours daily)

### 5. Breakout — semaine du BO

**Date BO weekly** : YYYY-MM-DD (close vendredi)
**Close BO** : XX.XX € (XX.X% above pivot)
**Daily candle BO détectée** : YYYY-MM-DD (jour précis daily-aware loop)
**Volume BO** : XXX (ratio XX.X× MA20)
**Body/Range candle** : XX.X%
**Type chandelle** : green / red
**Distance pivot** : XX.X% (vs seuil règle 1/1 amplitude micro base + tolérance 2.0)

### 6. Plan de trade hypothétique (selon règles LSL Plan_Trade + Sortir_de_position)

**Entry price** : XX.XX € (close BO ou next-day open)
**Stop loss initial** : XX.XX € (règle -1.5 LSL : entry - 1.5 × amplitude micro base)
**R amplitude** : XX.XX €
**R1 target** : entry + 1 × R = XX.XX €
**R2 target** : entry + 2 × R = XX.XX €
**R3 target** : entry + 3 × R = XX.XX €

### 7. Exit price hypothétique (simulation tactique LSL escalier)

**Date sortie** : YYYY-MM-DD (basé tactique sortie LSL — escalier / climax run / hyper-climax)
**Exit price** : XX.XX €
**Tactique sortie** : escalier / climax run / hyper-climax / R1 50% + R2 stop BE
**Holding period** : N semaines

### 8. Gain réalisé hypothétique

**Gain absolu** : XX.XX € par action
**Gain %** : XX.X%
**Gain en R** : X.XX R
**Risk-reward observé** : X:Y (combien de R gagné vs 1R risqué)

### 9. Justification globale du bot pour ce signal

**Pourquoi le bot considère cela comme un Miss Monde [TA / TB]** :
[Synthèse 3-5 lignes expliquant le raisonnement algorithmique du bot pour ce signal spécifique, en référençant les valeurs §1-§5]

**Cohérence chartiste attendue** :
[Notes Trader : selon ton œil chartiste vs le formateur LSL, est-ce que ce signal ressemble visuellement à un Miss Monde, OUI / NON / partiel — avec justification]
```

### §2.3. Synthèse globale post-tableaux

**À ajouter en fin de fichier** :

```markdown
## Synthèse globale — 3 clusters Corticeira Amorim

| Cluster | Pattern | Début pattern | Fin / BO | Entry | Stop | R | Exit hypothétique | Gain % | Gain R |
|---|---|---|---|---|---|---|---|---|---|
| A | TB | YYYY-MM-DD | YYYY-MM-DD | XX € | XX € | XX € | XX € | XX % | X R |
| B | TB | YYYY-MM-DD | YYYY-MM-DD | XX € | XX € | XX € | XX € | XX % | X R |
| C | TB | YYYY-MM-DD | YYYY-MM-DD | XX € | XX € | XX € | XX € | XX % | X R |

## Notes Trader sur cohérence chartiste

[Pour CHAQUE cluster, le Trader donne son avis chartiste personnel :
- Est-ce que la base ressemble à un TB / TA visuel formateur LSL ?
- Si OUI : justification visuelle
- Si NON / borderline : hypothèses sur la divergence (e.g. base trop courte, drawdown atypique, etc.)
- Pour cluster C avril 2014 spécifiquement : justification pourquoi le bot voit un TB malgré le « point haut » noté par Jean-Yves]
```

---

## §3. Investigation spécifique clusters A et C

### §3.1. Cluster A (nov-déc 2012)

Jean-Yves note : *« je ne vois pas du tout de pattern TB (ou TA d'ailleurs) »*.

**Investigation Trader requise** :
- Reconstituer le contexte visuel autour de novembre 2012 sur Corticeira Amorim
- Quel a été le mouvement de hausse précédant nov 2012 ?
- Y a-t-il une vraie base / consolidation, ou bot a détecté une pause très courte / non significative ?
- Drawdown réel observé vs seuil TB (< 10%) — si drawdown extrêmement faible (e.g. < 3%), c'est plus une « pause » qu'une base
- Bandes Bollinger stables sur quelle fenêtre exacte ?
- **Hypothèse à explorer** : le bot détecte un signal trop précoce dans une longue tendance haussière, pas un vrai pattern Miss Monde formateur

### §3.2. Cluster C (avril 2014)

Jean-Yves note : *« avril 2014 est un point haut »*.

**Investigation Trader requise** :
- Reconstituer le contexte visuel autour d'avril 2014
- Le « point haut » noté par Jean-Yves signifie que c'est la fin d'une tendance, pas le début d'un nouveau breakout
- Vérifier : avril 2014 = breakout vers nouveau plus haut, OU plateau / consolidation au sommet ?
- Drawdown pré-base réel
- **Hypothèse à explorer** : le bot détecte le dernier breakout d'une longue tendance fatiguée, vs un nouveau Miss Monde

### §3.3. Cluster B (nov 2013)

Jean-Yves *« réserve sa réponse »* en attente des détails A et C.

**Investigation Trader** :
- Format complet §2.2 appliqué
- Comparer avec ADOC.PA 2014 et autres exemples calibration DEC-042 pour cohérence

---

## §4. Conditions livrables module 37septies

1. ✅ Aucune modification code / YAML / tests
2. ✅ Réécriture complète `docs/audits/blind_test_corticeira_amorim_2011_2014.md` au format §2.2
3. ✅ 3 clusters (A, B, C) chacun avec sections 1-9 détaillées
4. ✅ Synthèse globale tableau §2.3
5. ✅ Notes Trader sur cohérence chartiste pour chaque cluster
6. ✅ Investigation spécifique clusters A + C §3 (hypothèses divergence)

### Decision tree post-Round 3

**Si clusters A + C sont confirmés faux positifs Trader** :
→ Probable revue calibration ciblée nécessaire (seuils trop permissifs, captures du bruit dans tendance)
→ Discussion Jean-Yves + Strategist : possible module 37octies recalibration ciblée
→ Tag v2.1.0 push différé

**Si clusters A + C sont justifiés cohérents chartiste post-clarification** :
→ Jean-Yves arbitre validation chartiste cluster B après lecture détails
→ Si OK → GO tag v2.1.0 push + module 38

**Si Jean-Yves valide cluster B uniquement** (A + C invalidés mais B OK) :
→ Discussion : capter au moins 1/3 sur exemple inconnu = bon résultat ? Ou recalibration ?

---

## §5. Effort estimé

**S ~30-60 min Trader** :
- Re-fetch données Corticeira Amorim daily + weekly fenêtre 2011 à 2014 (si pas en cache)
- Reconstitution contexte visuel pour chaque cluster : 15-20 min
- Calcul détaillé sections 1-9 pour chaque cluster : 15-25 min (3 clusters × 5-8 min)
- Synthèse globale + notes chartiste : 10 min
- Handoff + commit : 5 min

---

## §6. Rappels critiques

- **GF-1** : no push sans Jean-Yves — worktree only
- **AUCUNE modification code / YAML** — pure clarification format
- **Format chartiste obligatoire** : début pattern / fin pattern (BO) / entry / stop / R / exit / gain
- **Justification visuelle Trader requise pour chaque cluster** — pas juste valeurs numériques
- **Clusters A + C** : investigation hypothèses divergence (Jean-Yves « pas de pattern visible »)
- **Préparer arbitrage Jean-Yves** : faux positifs → recalibration ciblée OR justification cohérente → GO tag

---

## §7. Méta-contexte

**Module 37septies = clarification format BLIND test** pour validation chartiste personnelle Jean-Yves.

Output structuré chartiste-friendly = base décisionnelle solide :
- Si bot identifie correctement les patterns (sections 1-9 cohérentes chartiste) → GO tag v2.1.0 + module 38
- Si bot fait faux positifs (clusters A + C cas) → module 37octies recalibration ciblée AVANT push tag

**Pré-condition stricte tag v2.1.0** : validation chartiste personnelle Jean-Yves cohérente sur ≥ 1 cluster majeur.

---

*Brief module 37septies clarification émis par Claude Strategist le 2026-05-15 post-feedback Jean-Yves blind test (3 questions critiques sur format insuffisant + clusters A/C non visibles chartiste). Effort S ~30-60 min Trader. Format chartiste section 1-9 par cluster + investigation divergence A/C. Tag v2.1.0 push + module 38 différés conditional validation chartiste post-clarification.*
