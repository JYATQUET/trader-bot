# Go/No-Go Phase 4 — Decision Framework v1.0

**Auteurs** : Claude Strategist + Jean-Yves
**Date** : mai 2026
**Statut** : Locked — décisionnel
**Phase** : 3 → 4 transition
**Localisation cible** : `docs/go_nogo_phase4.md`
**Documents liés** :
- `docs/reporting_design.md` (métriques source)
- `docs/backtest_engine_design.md` (résultats produits)

---

## 1. Contexte et objectif

À la fin de Phase 3, le backtest 5 ans aura produit un rapport (HTML/PDF/JSON) avec toutes les métriques. Ce document définit **comment décider** si on enchaîne Phase 4 (paper IBKR) ou si on retourne en design.

**Pourquoi un framework formel** :
- Sans grille : biais de confirmation ("le résultat est OK, on y va") ou exigence infinie ("encore un peu mieux et on y va")
- Avec grille : décision traçable, justifiable, reproductible si on doit ré-évaluer

**Important — distinction Go-Live** :
- **Phase 3 → Phase 4** (objet de ce document) : décision de démarrer paper trading IBKR. Coût ≈ 0€, on apprend.
- **Phase 4 → argent réel** (handoff l. 174-178, hors scope) : décision plus exigeante car capital risqué.

Les seuils Phase 3→4 sont **plus permissifs** que les seuils Go-Live argent réel.

---

## 2. Grille à 3 niveaux

### 2.1 Niveau "GO sans condition"

**Tous** les critères suivants remplis → enchaînement Phase 4 direct.

| Métrique | Seuil | Source |
|---|---|---|
| Sharpe annualisé global | ≥ 0.5 | `metrics.json` global section |
| Profit factor global | ≥ 1.3 | idem |
| Max drawdown global | ≤ 25 % | idem |
| n_trades_executed | ≥ 100 | idem |
| Sharpe BEAR | ≥ 0 (non-négatif) | section régime BEAR |
| Pas de bug majeur identifié | True | inspection logs et rapport |

### 2.2 Niveau "GO conditional"

**Au moins 4 critères sur 6 remplis**, et les critères manqués sont **proches du seuil** (écart ≤ 20 %).

Action : Phase 4 démarrée avec **durée paper allongée** (cf §5.2) et **plan de monitoring renforcé** des trades pour identifier les leviers d'amélioration en parallèle du paper.

Exemples de scénarios "conditional" :
- Sharpe = 0.42 (manqué de 16 %), mais profit factor = 1.5 et max DD = 18 % → ✅ conditional
- Profit factor = 1.1 (manqué de 15 %), mais Sharpe = 0.6 et max DD = 22 % → ✅ conditional
- Sharpe = 0.3 (manqué de 40 %) → ❌ NO-GO (écart trop important)

### 2.3 Niveau "NO-GO"

**Au moins un** de ces critères → retour design Phase 3 ou abandon stratégie.

| Critère | Seuil bloquant |
|---|---|
| Sharpe annualisé global | < 0 (stratégie négative en risk-adjusted) |
| Profit factor global | < 1.0 (perd de l'argent) |
| Max drawdown global | > 40 % |
| n_trades_executed | < 30 (pas significatif statistiquement) |
| Bug critique non résolu | présent dans le code ou dans la donnée |

---

## 3. Checklist qualitative

Trois questions à répondre **explicitement par le propriétaire** (Jean-Yves), au-delà des métriques :

### Q1 — Robustesse à l'inspection visuelle

> En regardant l'equity curve, la distribution PnL_R, la heatmap monthly returns : la stratégie semble-t-elle **robuste** ou semble-t-elle **dépendre de quelques périodes / trades exceptionnels** ?

Indicateurs pour répondre :
- Heatmap monthly : pertes mensuelles concentrées sur 1-2 périodes ou réparties ?
- Top 10 trades : représentent quelle part du PnL total ? Si > 50 %, dépendance forte
- Equity curve : régulière ou en escalier brutal avec longues périodes plates ?

**Verdict** : robuste / fragile / incertain

### Q2 — Diversification temporelle et sectorielle

> Les trades exécutés sont-ils **diversifiés** dans le temps (pas tous concentrés sur 6 mois) et **diversifiés** entre tickers (pas 80 % du PnL sur un seul nom) ?

Indicateurs :
- Nombre de tickers distincts ayant produit > 1 trade
- Concentration top 5 tickers en pourcentage du PnL
- Distribution annuelle des trades

**Verdict** : diversifié / concentré / incertain

### Q3 — Confort psychologique

> Si je devais lancer cette stratégie sur mon argent **paper** demain matin, est-ce que je me sentirais à l'aise de la voir tourner sans mon intervention pendant 6-8 semaines ?

C'est une question d'instinct, pas de métrique. Si la réponse est "non, j'aurais peur de la laisser tourner seule", c'est un signal qu'il manque quelque chose qui n'est pas dans les métriques.

**Verdict** : confortable / inconfortable / incertain

### Synthèse qualitative

| Q1 | Q2 | Q3 | Conclusion qualitative |
|---|---|---|---|
| Robuste | Diversifié | Confortable | ✅ Quali GO |
| 1-2 "incertain" + reste positif | | | ✅ Quali GO conditional |
| Au moins 1 "fragile/concentré/inconfortable" | | | 🟡 Discussion approfondie avant GO |
| 2+ négatifs | | | ❌ Quali NO-GO |

---

## 4. Décision finale : croisement quanti × quali

| Quanti | Quali | Décision finale |
|---|---|---|
| GO sans condition | GO | **GO Phase 4 direct** |
| GO sans condition | GO conditional | **GO Phase 4 direct** + monitoring renforcé |
| GO sans condition | Discussion / NO-GO | **GO conditional** : Phase 4 + analyse approfondie en parallèle |
| GO conditional | GO ou GO conditional | **GO conditional** : durée paper allongée |
| GO conditional | Discussion / NO-GO | **NO-GO temporaire** : retour design Phase 3 |
| NO-GO | quel qu'il soit | **NO-GO** : retour design ou abandon |

**Principe** : la décision finale est **au minimum aussi exigeante** que le quanti et le quali pris séparément. On ne "compense" pas un mauvais quanti par un bon quali ou inversement.

---

## 5. Périmètre Phase 4 selon décision

### 5.1 GO Phase 4 direct

Périmètre standard :
- Connexion IBKR paper avec credentials test
- Univers complet S&P 500 + Nasdaq 100
- Capital paper : 10k€ (cohérent backtest)
- Durée : 6-8 semaines comme prévu (handoff l. 167-169)
- Monitoring quotidien standard

### 5.2 GO conditional

Périmètre standard mais durée allongée (locked B6.3) :
- Univers complet
- Capital paper 10k€
- **Durée : 10-12 semaines** au lieu de 6-8
- Monitoring renforcé : revue hebdomadaire des trades, identification des leviers d'amélioration
- Si les premières 4 semaines révèlent un bug ou un comportement non-modélisé, on stoppe et on retourne en design

### 5.3 NO-GO

Trois sous-cas :

| Cause | Action |
|---|---|
| Bug critique identifié | Correction du bug, relance backtest, ré-évaluation |
| Métriques très dégradées (e.g. Sharpe < 0) | Retour design Phase 3 : remettre en cause filtres, score, weekly stairs |
| Découverte d'un biais de la donnée | Corriger pipeline data Phase 1, relance |

---

## 6. Procédure d'évaluation

```
1. Backtest tourné avec config locked Phase 3
2. Rapport HTML/PDF/JSON généré (Bloc 5)
3. Stratège Claude (cette conversation suivante) :
   3a. Lecture rapport
   3b. Application grille quantitative §2 → niveau (GO / conditional / NO-GO)
   3c. Soumission checklist qualitative §3 au propriétaire
4. Propriétaire (Jean-Yves) :
   4a. Inspection rapport HTML
   4b. Réponse explicite aux 3 questions §3
   4c. Synthèse qualitative
5. Décision finale conjointe selon §4
6. Documentation décision dans docs/phase_3_close.md (handoff Phase 3)
7. Si GO ou GO conditional : briefing agent Trader Phase 4
   Si NO-GO : plan de remédiation
```

**Rôles** :
- Stratège Claude évalue la grille quantitative et facilite la checklist qualitative
- Propriétaire prend la décision finale (GO ou NO-GO)
- L'agent Trader exécute la décision (Phase 4 ou correction)

---

## 7. Cas extrêmes documentés

| ID | Description | Résultat attendu |
|---|---|---|
| **DGN1** | Tous critères quanti passent, mais top 3 tickers font 70 % du PnL | Quali = "concentré" → discussion approfondie avant GO |
| **DGN2** | 5/6 quanti passent (Sharpe = 0.45 manqué), reste OK | GO conditional, Phase 4 durée allongée |
| **DGN3** | Quanti passent, mais bug technique identifié en cours de backtest | Correction d'abord, relance, ré-évaluation |
| **DGN4** | NO-GO sur métriques, mais découverte qu'un bug pollue les résultats | Correction, relance, ré-évaluation |
| **DGN5** | 2 runs identiques donnent résultats légèrement différents | Investiguer déterminisme avant décision |
| **DGN6** | Tous quanti passent mais propriétaire répond "inconfortable" Q3 | Discussion approfondie, identification source de l'inconfort |
| **DGN7** | Backtest produit 25 trades seulement (< 30 → NO-GO seuil) | NO-GO : revoir filtres trop restrictifs ou élargir univers |
| **DGN8** | Sharpe BEAR très négatif mais Sharpe BULL très positif | Conditional, monitoring renforcé sur déclenchement bear |

---

## 8. Décisions verrouillées (récap)

| ID | Décision | Justification |
|---|---|---|
| B6.1 | Grille à 3 niveaux : GO / conditional / NO-GO | Évite le binaire trop tranchant |
| B6.2 | Checklist qualitative en plus du quantitatif | Métriques ne capturent pas tout (concentration, confort) |
| B6.3 | GO conditional : périmètre normal mais durée paper allongée | Plus de paper = plus de données pour valider l'edge |
| Décision finale | Au minimum aussi exigeante que quanti et quali séparément | Pas de compensation |
| Rôle décision | Propriétaire prend la décision, stratège évalue | Responsabilité claire |

---

## 9. Glossaire

| Terme | Définition |
|---|---|
| **GO sans condition** | Tous critères quanti remplis ET quali GO |
| **GO conditional** | 4/6 critères + écarts < 20 %, ou GO quanti avec quali "discussion" |
| **NO-GO** | Au moins 1 critère bloquant, ou 2+ négatifs en quali |
| **Critère bloquant** | Sharpe < 0, PF < 1.0, DD > 40 %, n_trades < 30, bug critique |
| **Conditional** | Phase 4 démarre, mais durée allongée + monitoring renforcé |
| **Décision finale** | Croisement quanti × quali §4 |

---

## 10. Mot final

Cette grille est **délibérément moins exigeante** que les critères Go-Live argent réel (Sharpe ≥ 0.5 vs ≥ 0.5 ici, mais aussi 6+ semaines paper, 0 crash, fiscaliste, etc.). C'est intentionnel : Phase 4 est une étape d'apprentissage, pas une étape de production.

L'objectif Phase 4 n'est pas de **gagner de l'argent paper** (le paper ne compte pas), mais de **valider le pipeline technique** (connexion IBKR, ordres, événements) et **observer le comportement réel** de la stratégie en conditions live.

**Anchor pour Bloc 7** : la validation IDEA-007 (et 002 si temps) est traitée séparément. Elle peut être faite **avant ou après** la décision Go/No-Go : si IDEA-007 confirme un biais significatif, on peut décider de corriger le sort key avant Phase 4 même en cas de GO direct sur la grille.

---

*Document généré conjointement par Claude Strategist et Jean-Yves le 3 mai 2026. Version 1.0, locked.*
