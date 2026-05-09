# IDEA Validation Plan — Design Document v1.0

**Auteurs** : Claude Strategist + Jean-Yves
**Date** : mai 2026
**Statut** : Locked — plan d'investigation
**Phase** : 3 (post-backtest principal)
**Localisation cible** : `docs/idea_validation_plan.md`
**Documents liés** :
- `docs/pivot_detection_design.md` v5 (référence pour option 5α / 5β)
- `docs/go_nogo_phase4.md` (déclencheur conditionnel)

---

## 1. Contexte et périmètre

Deux IDEAs ouvertes en fin de Phase 2 demandent une validation empirique sur le dataset 5 ans :

- **IDEA-007** : Asymétrie pro-bullish du tie-break Recency #2 dans `pivot.py` v5 (handoff l. 105)
- **IDEA-002** : Alternative pairwise/hierarchical au clustering greedy actuel (handoff l. 100)

Ce document définit **comment** les valider, **quand** les valider, et **selon quels critères** conclure.

**En périmètre** :
- Méthodologie d'analyse statistique des décisions de tie-break observées
- Méthodologie de "shadow backtest" pour comparer une variante stratégie
- Cadrage temporel selon résultat Bloc 6 (Go/No-Go)

**Hors périmètre** :
- Implémentation des corrections (option 5α / 5β) — détail dans `pivot_detection_design.md`
- Validation d'autres IDEAs (e.g. IDEA-001 survival bias, traité Phase 4 avec Polygon)

---

## 2. Cadrage temporel (locked B7.1 = d)

Les validations sont déclenchées **conditionnellement** au résultat de la grille Bloc 6 :

| Résultat Bloc 6 | IDEA-007 | IDEA-002 |
|---|---|---|
| **GO sans condition** | Optionnelle, peut être faite Phase 4 en parallèle | Optionnelle, Phase 4 ou 5 |
| **GO conditional** | **Obligatoire avant** brief agent Trader Phase 4 | Optionnelle |
| **NO-GO** | **Obligatoire** : peut révéler la cause de NO-GO | Si temps avant relance backtest |

Justification : si le backtest principal valide la stratégie sans réserve, l'asymétrie de tie-break est par construction marginale en pratique. Si le backtest est limite (conditional/NO-GO), il faut creuser pour comprendre.

---

## 3. Plan d'investigation IDEA-007

### 3.1 Hypothèse à tester

> Le tie-break Recency #2 du `pivot.py` v5 introduit une asymétrie systématique selon la direction du pivot considéré. Cette asymétrie biaise les décisions de pivot d'une manière statistiquement significative, et son écho est observable dans les métriques agrégées du backtest.

### 3.2 Phase A — Diagnostic descriptif

```
1. Extraire de events.jsonl tous les événements liés à la sélection de pivot
   (à émettre via niveau DEBUG de trade_log Phase 3)
2. Pour chaque pivot retenu, logger :
   - Direction (bullish: pivot.value < current_close, bearish: pivot.value >= current_close)
   - Tie-break appliqué (Recency #1, #2, #4)
   - Alternatives écartées (avec leur tie-break)
3. Calculer les statistiques descriptives :
   - Distribution des tie-breaks par direction
   - Fréquence d'application Recency #2 par direction
4. Mesurer l'écart relatif :
   asymmetry = |freq_bullish_R2 - freq_bearish_R2| / max(freq_bullish_R2, freq_bearish_R2)
```

**Critère décisionnel A** :
- `asymmetry < 0.10` (< 10 %) → asymétrie marginale, IDEA-007 closed avec note
- `asymmetry >= 0.10` → passer en Phase B

### 3.3 Phase B — Shadow backtest comparatif

```
1. Implémenter dans pivot.py une variante avec correction (option 5α ou 5β
   selon recommandation de pivot_detection_design.md v5)
2. Activer la variante via flag config (e.g. config.pivot.recency2_correction = "5_alpha")
3. Run shadow backtest avec mêmes inputs (mêmes seed, période, univers)
4. Produire un rapport Bloc 5 sur le shadow run
5. Comparer métriques principales :
   - Sharpe shadow vs principal
   - Profit factor shadow vs principal
   - Max DD shadow vs principal
   - n_trades shadow vs principal (pour vérifier que la correction ne sur-filtre pas)
```

**Critère décisionnel B** :
- Shadow `Sharpe > principal Sharpe + 0.1` ET `PF > principal PF + 0.1` → adopter la correction
- Shadow comparable au principal (écart < 5 % sur les 2 métriques) → asymétrie présente mais sans impact significatif, IDEA-007 closed
- Shadow significativement moins bon → la correction casse quelque chose, garder le greedy actuel, IDEA-007 closed avec leçon

### 3.4 Output Phase A + B

Document `docs/idea_007_validation.md` reportant :
- Asymétrie mesurée Phase A
- Métriques comparées Phase B (si Phase B atteinte)
- Décision finale (adopter / ignorer / approfondir)
- Plan d'action si "approfondir"

---

## 4. Plan d'investigation IDEA-002

### 4.1 Hypothèse

> Le clustering pairwise/hierarchical des pivots produit des décisions différentes du clustering greedy actuel, et ces différences se traduisent en métriques mesurablement différentes.

### 4.2 Méthodologie

```
1. Implémenter dans pivot.py une fonction soeur clustering_pairwise()
   qui prend les mêmes inputs que clustering_greedy() actuel
2. Activer la variante via flag config (e.g. config.pivot.clustering_method = "pairwise")
3. Run shadow backtest
4. Comparer comme IDEA-007 Phase B
```

### 4.3 Critère décisionnel

- Shadow significativement meilleur (Sharpe + 0.15) → adopter pairwise (sous réserve de coût computationnel acceptable)
- Shadow comparable → conclure que greedy suffit, IDEA-002 closed
- Shadow moins bon → IDEA-002 closed, greedy gardé

### 4.4 Coût computationnel

Le clustering pairwise est plus coûteux (typiquement O(n²) vs O(n log n) pour greedy avec heap). Si le shadow backtest dépasse **2× la durée** du principal, on instruit la pertinence avant de conclure :
- Si gains métriques marginaux → coût prohibitif, IDEA-002 closed
- Si gains métriques significatifs → coût accepté, optimisation possible plus tard

---

## 5. Outputs de cette validation

### 5.1 Si IDEA-007 et 002 closed sans correction

- Note dans `IDEAS.md` : "IDEA-007 closed après validation Phase 3, asymétrie < 10 % ou impact négligeable"
- Idem IDEA-002

### 5.2 Si correction adoptée

- Modification `pivot.py` avec nouvelle config par défaut
- Update `pivot_detection_design.md` vers v5.1
- Re-run backtest principal avec correction
- Re-application Bloc 6 grille Go/No-Go sur nouveau résultat

### 5.3 Si validation impossible

Cas où on ne peut pas conclure (DGN-style) :
- Trop peu de pivots dans le backtest (n < 50 par direction)
- Variance trop forte pour discriminer
- Bug détecté pendant la validation

→ IDEA reste **open** avec note "validation Phase 3 inconclusive, reporter Phase 5 avec dataset étendu"

---

## 6. Architecture impactée

### 6.1 Pour Phase A IDEA-007

Niveau DEBUG du `trade_log` Phase 3 doit logger :

```python
@dataclass(frozen=True)
class PivotSelectionEvent:
    event_type: Literal["PIVOT_SELECTED", "PIVOT_REJECTED"]
    timestamp: date
    ticker: str
    pivot_value: float
    pivot_direction: Literal["bullish", "bearish"]
    selected_via: Literal["recency_1", "recency_2", "tie_break_4", ...]
    alternatives: list[dict]  # autres pivots envisagés et leur scoring
```

C'est une **extension** du catalogue d'events Bloc 2. À ajouter au `trade_log` quand le DEBUG level est activé.

### 6.2 Pour Phase B / IDEA-002

Configuration YAML pour activer les variantes :

```yaml
pivot:
  recency2_correction: "none"        # "none" (default), "5_alpha", "5_beta"
  clustering_method: "greedy"        # "greedy" (default), "pairwise"
```

Aucun nouveau module — juste des flags dans `pivot.py` qui changent le comportement.

---

## 7. Cas extrêmes

| ID | Description | Résultat attendu |
|---|---|---|
| **DI1** | Asymétrie mesurée < 10 % Phase A | IDEA-007 closed, pas de Phase B |
| **DI2** | Asymétrie > 10 %, mais shadow backtest comparable | IDEA-007 closed, asymétrie présente mais marginale |
| **DI3** | Asymétrie > 10 % ET shadow significativement meilleur | Adopter correction, re-run backtest principal |
| **DI4** | n pivots < 50 par direction | IDEA-007 reste open, reporter Phase 5+ |
| **DI5** | Shadow backtest IDEA-002 > 2× durée principal | Instruire pertinence, possible abandon |
| **DI6** | Bug détecté pendant validation IDEA-007 | Corriger, relancer Phase A |
| **DI7** | Phase A et B prennent > 5 jours | Stop, ne bloque pas Phase 4 si grille Bloc 6 = GO |

---

## 8. Décisions verrouillées

| ID | Décision | Justification |
|---|---|---|
| B7.1 | IDEA-007 obligatoire seulement si Bloc 6 conditional/NO-GO | Si principal valide sans réserve, l'asymétrie est marginale en pratique |
| Méthodologie A | Diagnostic descriptif via events.jsonl niveau DEBUG | Transparent, traçable, reproductible |
| Méthodologie B | Shadow backtest avec config flag | Pas de duplication de code, comparabilité parfaite |
| Critère adoption A | Asymétrie ≥ 10 % | Seuil empirique, à ajuster si nécessaire |
| Critère adoption B | Sharpe shadow > principal + 0.1 ET PF shadow > principal + 0.1 | Double validation, évite faux positifs |
| IDEA-002 | Toujours optionnelle, après IDEA-007 | Lourde, gain attendu modeste |
| Coût computationnel | Shadow > 2× principal → instruction | Garde-fou opérationnel |

---

## 9. Glossaire

| Terme | Définition |
|---|---|
| **Tie-break** | Mécanisme de départage entre pivots candidats équivalents par critère primaire |
| **Asymétrie** | Différence systématique de comportement selon la direction du pivot |
| **Shadow backtest** | Run de backtest avec config alternative pour comparaison directe |
| **Phase A / B** | Diagnostic descriptif (A) puis validation comparative (B) |
| **Option 5α / 5β** | Corrections candidates de Recency #2, détaillées dans `pivot_detection_design.md` |
| **Pairwise clustering** | Méthode de regroupement comparant chaque paire d'éléments |
| **Greedy clustering** | Méthode séquentielle, l'élément suivant absorbé si critère rempli |

---

## 10. Mot final

Cette validation est **conditionnelle et bornée dans le temps**. Si la Phase 3 produit un backtest convaincant, ces investigations peuvent être reportées en Phase 4-5 sans risque. Si la Phase 3 est limite, elles deviennent essentielles pour comprendre où corriger.

Les deux IDEAs sont des **détails d'implémentation** du pivot detector, pas des changements stratégiques fondamentaux. Une "mauvaise" décision de tie-break sur 1-2 % des pivots n'invalide pas la stratégie SHL-US dans son ensemble.

**Anchor pour fin Phase 3** : avec ce document, les 7 blocs sont locked. La Phase 3 design est terminée. Reste à co-rédiger un `phase_3_handoff.md` qui résume tous les livrables, comme on l'a fait pour Phase 2.

---

*Document généré conjointement par Claude Strategist et Jean-Yves le 3 mai 2026. Version 1.0, locked.*
