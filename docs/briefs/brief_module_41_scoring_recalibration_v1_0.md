# Brief module 41 — Recalibration scoring engine v2.1 (pivot detection + Filter C obligatoire + pattern duration) v1.0

**Phase** : 13ter (post-DEC-045 module 40 audit visuel)
**Module** : 41 (recalibration `detect_pivot_horizontal` + Filter C obligatoire + pattern duration constraints)
**Auteur** : Claude Strategist
**Date** : 2026-05-16
**Statut** : Round 1 brief posé — GO Round 2 pre-code review direct

---

## §1. Contexte mandat Jean-Yves

Post-DEC-045 module 40 Lightweight Charts + 9 rounds UX fixes
(commits `63798ae` / `8673a34` / `661b69a` / `702faed` / `c4d55a6` / `2225206`)
+ audit visuel chartiste Jean-Yves 2026-05-16.

### Finding chartiste — signal COR.LS 165 (BO 27-02-2015, score 75/100)

| Élément | Détecté par scoring | Réalité chartiste Jean-Yves |
|---|---|---|
| Pivot | **2.18€** (zone historique 2013) | **~3.10€** (cassure pattern TB pré-BO 2014-2015) |
| Trend haussier (1) | (héritage scoring, sans dates fiables) | **déc 2013 → avril 2014** (~5 mois) |
| Pattern (2a-2b) | (idem) | **avril 2014 → fév 2015** (~10 mois TB) |
| Écart pivot | — | **~42%** entre détecté et chartiste |

**Cause analysée** : `detect_pivot_horizontal` `lookback_weeks=78` (~18 mois) trop large pour pattern LSL TA/TB typique 16-32 sem (4-8 mois). Le scan trouve des touches anciennes (zone d'accumulation 2013) qui ne sont **pas pertinentes pour le pattern récent**.

### Implication scoring

Le signal COR.LS 165 a `score_total=75` avec `score_filter_b=60` (b4=10/10 pivot trouvé) mais le pivot est non-pertinent → c'est un **faux positif** "Bonne opportunité" que le scoring engine valide à tort.

Cela invalide partiellement la calibration DEC-042 (10/11 = 100% yfinance available) qui mesurait DETECTED vs not_detected, pas la pertinence chartiste du pivot détecté.

### Mandat Jean-Yves 2026-05-16

> "C" — Option C choisie post-audit COR.LS 165 → recalibration scoring engine root cause (vs work-around heuristique BO-N sem fixe).

---

## §2. Mission

Recalibrer `detect_pivot_horizontal` + scoring engine pour :

1. **Aligner Pivot.touches sur le pattern récent chartiste pertinent** (réduction `lookback_weeks`)
2. **Rejeter les signaux faux positifs détection précoce** (Filter C obligatoire pour score ≥ 75)
3. **Filtrer les patterns insuffisamment formés** (pattern duration minimum)
4. **Permettre reprise affichage annotations sourcées Pivot.touches dans LWC chart** (revert R7 work-around module 40)

---

## §3. Scope module 41 (8 items, M ~5-8h Trader)

### Item 1 — Réduction `lookback_weeks` (S ~1h)

`configs/strategy_shl_us_v2.0.yaml` :
```yaml
charter_v2_lsl:
  filter_b_pattern:
    b4_pivot:
      lookback_weeks: 32  # was 78 — LSL pattern 6-8 mois max
```

**Trader libre de proposer une autre valeur via RFC** (probe empirique sur 11 exemples DEC-042 + cluster Corticeira). Bornes : entre 24 (~6 mois LSL) et 40 (~9 mois LSL).

### Item 2 — Filter C obligatoire pour score ≥ 75 (M ~2h)

`strategy/scoring.py` : si `score_filter_c == 0` ET `score_total >= 75`, downgrade le score à `min(score_total, 60)` ou reject signal.

**Rationale** : Filter C = breakout validation (volume + candle direction + distance pivot, 4 critères 30 pts). Sans Filter C, le signal est "détection précoce" pas un vrai BO réalisé. Cf. comment existant signal_detail.html (alert "Détection précoce — Filter C à 0/30 (no pivot)").

**Trader propose mécanisme via RFC** : downgrade vs reject vs flag-only. Strategist préfère downgrade (préserve la trace SQLite + permet audit chartiste post-coup).

### Item 3 — Pattern duration minimum (S ~1-2h)

`strategy/pivot.py` ou `scoring.py` : reject signaux où `pivot.touches[-1].date - pivot.touches[0].date < min_pattern_weeks`.

Configuration YAML :
```yaml
charter_v2_lsl:
  filter_b_pattern:
    b4_pivot:
      min_pattern_weeks: 16  # LSL pattern TA/TB minimum 4 mois
```

**Rationale** : un vrai pattern TA/TB LSL fait 4-8 mois. Si Pivot.touches couvrent < 16 sem, c'est probablement 1 touche isolée + bruit, pas un pattern formé.

### Item 4 — Tests recalibration (S ~2h)

- **Re-run BLIND test Corticeira** (COR.LS cluster A/B/C) post-recalibration :
  - Cluster A nov 2012 : statut chartiste = faux positif chartiste (suspect drawdown 14.6%) → expected : disparition acceptable
  - Cluster B nov 2013 : statut chartiste = **vrai positif chartiste** → **expected : préservé**
  - Cluster C avril 2014 : statut chartiste = faux positif (point haut, malus parabolic) → expected : disparition ou malus accentué
  - Signal 165 COR.LS BO 2015-02-27 : statut chartiste = à valider — re-detect pivot devrait donner ~3.10€ (cassure pre-BO), score reste ≥ 75
- **Re-run 11 exemples DEC-042** → expected ≥ 8/11 DETECTED préservés (perte acceptable si cause faux positifs anciens)
- **Audit total signals SQLite** avant/après recalibration

### Item 5 — Backfill historical re-run (M ~2-3h)

Re-run `scripts/backfill_signals_historical.py --tickers ALL --start 2010-01-01 --end 2025-12-31 --db data/state.db` pour repopuler la table `signals` avec le nouveau scoring engine.

**Préservation backward compat** : renommer ancien DB en `data/state.db.backup_v2.0` AVANT re-run. Permet rollback si recalibration introduit des régressions inattendues.

### Item 6 — Audit comparatif (S ~1-2h)

Rapport markdown `docs/audits/calibration_v2.1_comparison.md` :
- Nombre total signaux pre/post recalibration
- Distribution scores (≥90 / 75-89 / 60-74 / <60)
- Faux positifs disparus (échantillon avec justifications chartiste)
- Vrais positifs préservés (cluster Corticeira B notamment)
- Détection Filter C=0 → downgrade efficient

### Item 7 — Module 40 revert R7 work-around (XS ~30 min)

Une fois Module 41 livré et validé chartiste par Jean-Yves :
- `signal_detail.html` : revert R7 `subWeeksIso` heuristique BO-based
- Restaurer `var anno1Start = "{{ signal.annotation_1_start_date or '' }}";` etc.
- LWC chart utilise désormais les **vraies dates SQLite** (sourcées Pivot.touches recalibrées)
- Mettre à jour `_drawBreakoutLine` pour utiliser dates SQLite aussi

**Cette étape n'est PAS bloquante** — peut être faite Round 3 conditionnel ou Round 4.

### Item 8 — Commit + handoff (XS ~30 min)

Format commit habituel + entry `bridge/inbox-strategist.md` avec verdict.

---

## §4. Conditions DEC-046 acceptance (10 critères)

1. ✅ `lookback_weeks` reduced 78 → 32 (YAML v2.0) — valeur ajustable via RFC Trader
2. ✅ Filter C obligatoire pour score ≥ 75 (downgrade ou reject — Trader propose)
3. ✅ Pattern duration min 16 sem enforced
4. ✅ Cluster Corticeira B nov 2013 préservé (vrai positif chartiste)
5. ✅ Re-run 11 exemples DEC-042 : ≥ 8/11 préservés
6. ✅ Backfill complet ré-exécuté avec succès + backup DB v2.0 sauvegardé
7. ✅ Audit comparatif livré (markdown report)
8. ✅ 0 régression Phase 2-3 tests
9. ✅ Coverage scoring engine ≥ 85%
10. ✅ Ruff + mypy clean

### Decision tree post-Round 3

**Si conditions 1-10 toutes MET** :
→ DEC-046 « Recalibration scoring v2.1 »
→ **Re-audit visuel Jean-Yves** : COR.LS 165 doit montrer pivot ~3.10€ + annotations cohérentes avec pattern récent
→ Module 40 revert R7 work-around (Item 7)
→ Module 38 exits LSL Phase 12sexies débloqué (post-DEC-024 lock release par Jean-Yves)

**Si Cluster Corticeira B disparaît** :
→ STOP escalation Strategist + Jean-Yves arbitrage
→ Reconsidérer thresholds (lookback / Filter C / pattern duration)
→ Possible Round 4 ajustement

**Si re-detect COR.LS 165 donne pivot ~2.18€ malgré recalibration** :
→ Investigation Filter B sub-conditions (b1 trend, b3 drawdown, b4 pivot)
→ Possible bug additionnel non couvert par lookback reduction

---

## §5. Effort estimé

**M ~5-8h Trader** :

| Item | Effort |
|---|---|
| 1. Réduction lookback_weeks YAML | S ~1h (+ probe empirique) |
| 2. Filter C obligatoire | M ~2h |
| 3. Pattern duration min | S ~1-2h |
| 4. Tests recalibration BLIND + 11 ex | S ~2h |
| 5. Backfill re-run complet + backup | M ~2-3h |
| 6. Audit comparatif markdown | S ~1-2h |
| 7. Module 40 revert R7 (conditional) | XS ~30 min |
| 8. Commit + handoff | XS ~30 min |
| **Total** | **M ~5-8h** |

---

## §6. Rappels critiques

- **GF-1** : no push sans Jean-Yves — worktree only
- **GF-8 #4-bis** : grep authoritative avant implémentation
- **Backward compat** : préserver `charter_version="v1.1"` boolean default + scored separate functions (RFC-1 module 39 v2.0)
- **Backup DB** : rename `data/state.db` → `data/state.db.backup_v2.0` AVANT re-run backfill (rollback possible)
- **Préservation calibration DEC-042** : Cluster Corticeira B nov 2013 = vrai positif chartiste OBLIGATOIRE préservé
- **Pas de modification charter conventions LSL** (Miss_Monde p.7 reste source autoritative)

---

## §7. Méta-contexte

Module 41 = **clôture de la boucle audit visuel → recalibration informée**, exactement comme prévu DEC-045 §6 « workflow Jean-Yves post-audit » Option 3.

Combiné avec DEC-040 (charter v2.0 faithful) + DEC-042 (calibration 10/11) + DEC-044 (scoring 0-110 + TradingView widget) + DEC-045 (Lightweight Charts annotations) + DEC-046 (recalibration scoring v2.1), le bot atteint la **fiabilité chartiste pré-paper trading**.

Post-Module 41 :
- **Module 38 exits LSL escalier 6 tactiques** (Phase 12sexies) débloqué après Jean-Yves lock release DEC-019/020/024
- **Paper trading IBKR univers européen + US** opérationnel
- Module 40 R7 work-around revert (Item 7) — chart utilise désormais Pivot.touches recalibrées

---

*Brief module 41 émis par Claude Strategist le 2026-05-16 post-audit
visuel Jean-Yves COR.LS 165 (DEC-045 module 40 Lightweight Charts
fonctionnel) + décision Jean-Yves "C" = recalibration scoring root
cause. Effort M ~5-8h Trader. Pre-requis : aucun (Module 40 LWC chart
opérationnel pour audit comparatif pre/post recalibration). Workflow
Round 2 → 3 standard (pre-code review RFC focus lookback value +
Filter C mechanism + pattern duration threshold + Corticeira cluster
preservation).*
