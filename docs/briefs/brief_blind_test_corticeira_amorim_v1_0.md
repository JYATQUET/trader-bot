# Brief module 37sexies — Test blind charter v2.0 calibré sur COR.LS (Corticeira Amorim) v1.0

**Phase** : 12sexies (test blind validation pré-tag v2.1.0)
**Module** : 37sexies (validation blind nouveau ticker — pas de modification code/YAML)
**Auteur** : Claude Strategist
**Date** : 2026-05-15
**Statut** : Round 1 brief posé — GO Round 3 direct (test blind simple, pas refonte)

---

## §1. Contexte mandat Jean-Yves

Post-DEC-042 FULL ACCEPTANCE (10/11 DETECTED), Jean-Yves demande **test blind** avant push tag `v2.1.0-charter-v2-calibrated` :

> *« Avant de push Github, j'aimerais être sûr que le modèle fonctionne avec un nouvel exemple. Cette fois-ci, je ne dis pas si le trade est valide. »*
>
> *« Il s'agit de cette action [chart TradingView]. Tu peux uniquement dire à l'agent Trader de prendre les données entre novembre 2011 et avril 2014. J'aimerais qu'il me dise quel pattern il voit, à quelle date et si le trade est identifié avec les règles actuelles. Et ce, point par point, avec tous les critères de calcul. »*

**Information chart** :
- **Société** : Corticeira Amorim SGPS SA
- **Bourse** : Euronext Lisbon (Portugal)
- **Ticker yfinance probable** : `COR.LS` (Euronext Lisbonne suffix `.LS`)
- **Période** : **novembre 2011 → avril 2014** (~2.5 ans)

---

## §2. Mission

### §2.1. Test blind validation charter v2.0 calibré

**Objectif** : valider que le bot v2.1.0 calibré identifie correctement le(s) pattern(s) Miss Monde sur Corticeira Amorim 2011-11 → 2014-04, en blind (Strategist ne dit pas si trade valide).

**Méthode** :
1. Fetch yfinance `COR.LS` daily + weekly sur fenêtre 2011-11 → 2014-04 (avec marge ±3 mois pour contexte)
2. Run `scripts/validation_chartiste_lsl_corpus.py` (ou équivalent) avec `charter_version="v2.0"` sur ce ticker uniquement
3. Pour chaque semaine candidate breakout dans la fenêtre :
   - Évaluer Filter A → B → C → D selon charter v2.0 calibré (DEC-042)
4. Output verdict + **détail point par point** des sub-conditions

### §2.2. Pas de modification code / YAML

**Hors scope** :
- Aucune modif `strategy/filters_v2_lsl.py`
- Aucune modif `configs/strategy_shl_us_v2.0.yaml`
- Aucune modif tests
- Test pure validation blind sur état actuel charter v2.1.0 (commit `e36b5da` worktree)

### §2.3. Output structuré attendu

**Format suggéré** : `docs/audits/blind_test_corticeira_amorim_2011_2014.md`

```markdown
# Blind test Corticeira Amorim SGPS SA (COR.LS) — Charter v2.0 calibré

**Ticker** : COR.LS (Euronext Lisbon)
**Période analysée** : 2011-11 à 2014-04
**Charter version** : v2.0 (DEC-042 calibration empirique)
**Date analyse** : 2026-05-XX

## Résumé exécutif

- **Pattern(s) détecté(s)** : [aucun / TA / TB / multiple]
- **Semaine(s) breakout** : [liste dates]
- **Trade identifié** : [OUI / NON]

## Pour chaque semaine candidate breakout

### Semaine [date]

**Pattern type détecté** : TA / TB / non-classifié
**Pivot identifié** : [valeur EUR]
**Amplitude micro base** : [valeur EUR / pct]

#### Filter A — Macro
- Status : OFF (cohérent v2.0 screening permissif)

#### Filter B — Pattern Miss Monde

| Sub-condition | Valeur observée | Seuil v2.0 | Pass/Fail |
|---|---|---|---|
| b1 trend Boik (gain) | X% sur Y semaines | ≥ 0.05 sur 13w | ✅/❌ |
| b1 SMA20 > SMA50 weekly | True/False | True | ✅/❌ |
| b2 personnalité (barres fortes) | N barres ≥ 5% | ≥ 2 | ✅/❌ |
| b3 pattern type | TA/TB (drawdown X%) | TA si ≥ 15% / TB si < 10% | détecté |
| b4 pivot horizontal | min_touches X | ≥ 2 | ✅/❌ |
| b5 BB stables (slope SMA20) | X%/sem | ≤ 1%/sem | ✅/❌ |
| b5 BB width CV | X | ≤ 0.40 | ✅/❌ |
| b6 micro base amplitude | X% | ≤ 0.30 | ✅/❌ |
| **B v2.0 overall** | | | ✅/❌ |

#### Filter C — Breakout daily-aware (5 candles loop)

Si B PASS, évaluer Filter C sur les 5 candles daily de la semaine BO :

| Jour | c1 close > pivot | c2 vol ≥ 1.2× MA20 | c3 green + body | c4 règle 1/1 | TOUS pass ? |
|---|---|---|---|---|---|
| Lundi | ✅/❌ X% | ✅/❌ X× | ✅/❌ | ✅/❌ | ✅/❌ |
| Mardi | ... | ... | ... | ... | ... |
| ... | | | | | |

**C v2.0 daily-aware overall** : ✅ DETECTED (jour X) / ❌ NOT_DETECTED

#### Filter D — Defensive screening permissif

| Sub-condition | Valeur | Seuil | Pass/Fail |
|---|---|---|---|
| d3 R% | pass-through | - | ✅ |
| d6 liquidity (avg vol 20d) | X | ≥ 100 | ✅/❌ |
| d1-d2-d4-d5 | OFF / off-config | - | - |

#### Verdict semaine [date]

- **Trade identifié** : OUI / NON
- **Raison principale si NON** : sub-condition bloquante précise
- **Concordance pédagogique** : N/A (test blind)

## Verdict global Corticeira Amorim 2011-11 → 2014-04

- **Nombre semaines évaluées** : N
- **Nombre semaines DETECTED** : M
- **Patterns identifiés** : [liste avec dates]
- **Trade(s) identifié(s)** : [liste]

## Notes Trader

[Observations chartistes éventuelles sur la séquence COR.LS, sans validation Strategist]
```

---

## §3. Conditions livrables module 37sexies

1. ✅ Script invocation `validation_chartiste_lsl_corpus.py` avec uniquement `COR.LS` + fenêtre 2011-11 à 2014-04
2. ✅ Pas de modification code / YAML / tests
3. ✅ Fetch yfinance OK (vérifier disponibilité `COR.LS` au démarrage)
4. ✅ Run validation charter_version="v2.0" calibré
5. ✅ Output `docs/audits/blind_test_corticeira_amorim_2011_2014.md` format §2.3
6. ✅ Pour chaque semaine candidate, détail point par point de TOUTES les sub-conditions (Filter A/B/C/D)
7. ✅ Verdict global clair (TOUS les trades identifiés sur la fenêtre)

### Decision tree post-Round 3

**Si Trader identifie ≥ 1 pattern + breakout(s) avec détail clair** :
→ Strategist transmet output à Jean-Yves pour validation blind
→ Jean-Yves valide si le pattern et la date correspondent à son chartiste œil
→ Si validation positive → GO tag `v2.1.0-charter-v2-calibrated` push + module 38

**Si Trader identifie 0 pattern** :
→ Strategist + Jean-Yves discussion : pourquoi bot ne voit pas ce setup ?
→ Possible re-calibration ciblée OU acceptation

---

## §4. Effort estimé

**S ~15-45 min Trader** :
- Sanity check yfinance `COR.LS` disponibilité : 5 min
- Run validation script : 5-10 min
- Output Markdown détaillé : 15-20 min
- Handoff + commit : 5-10 min

---

## §5. Rappels critiques

- **GF-1** : no push sans Jean-Yves — worktree only
- **Pas de modification code / YAML** — pure validation blind
- **`charter_version="v2.0"`** explicit dans tous les calls
- **Détail point par point obligatoire** — Jean-Yves veut transparence complète du modèle (mandat explicite)
- **Sanity check yfinance `COR.LS`** au démarrage — si indisponible, tester `CORA.LS` ou autres formats
- **Pas de validation Strategist sur résultat** — output blind transmis à Jean-Yves pour son arbitrage chartiste personnel

---

## §6. Méta-contexte

**Module 37sexies = test blind validation pré-tag v2.1.0**.

Si trade identifié + Jean-Yves valide cohérence chartiste → confirme bot v2.1.0 calibré opérationnel sur **nouvel exemple non-utilisé pour calibration** → preuve robustesse + push tag + GO module 38 exits LSL.

Si trade non identifié → discussion propriétaire chartiste vs algorithmique strict (Jean-Yves dispose des charts ; Strategist + Trader peuvent re-analyser).

---

*Brief module 37sexies test blind émis par Claude Strategist le 2026-05-15 post-mandat Jean-Yves « avant push GitHub, valider modèle sur nouvel exemple en blind ». Effort S ~15-45 min Trader. Aucune modification code/YAML — pure validation. Test décisif robustesse charter v2.1.0 calibré sur nouvel exemple non-utilisé pour calibration.*
