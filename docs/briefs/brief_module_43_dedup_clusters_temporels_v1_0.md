# Brief module 43 — Déduplication signaux clusters temporels par ticker (regroupement opportunités chartistes) v1.0

**Phase** : 13quinquies (post-DEC-048 + tag local v2.4.0-chartiste-complete)
**Module** : 43 (déduplication clusters temporels backend + UI filtre Roots only)
**Auteur** : Claude Strategist
**Date** : 2026-05-17
**Statut** : Round 1 brief posé — GO Round 2 pre-code review direct
**Effort** : S ~3-5h Trader
**Antécédent** : DEC-048 FULL ACCEPTANCE post-Round 4 JS revert. 7 FULL ACCEPTANCE consécutives Trader. Roadmap Option C Étape 13.

---

## §1. Contexte chartiste + finding empirical

### Constat propriétaire 2026-05-17

Backfill #5 module 42-bis produit **8956 signaux pour 11 tickers européens** (= ~815 signaux/ticker sur 15 ans). Mais **1 opportunité chartiste LSL = 1 trade**, pas N signaux.

**Audit visuel post-Round 4 DEC-048** :
- AOF.DE oct-déc 2015 : **14 signaux consécutifs** ids 22039-22052 (BO 25-09 → 25-12) pour **1 opportunité chartiste** (BO racine 23-10-2015)
- COR.LS Cluster B nov 2013 → jan 2014 : **18 signaux consécutifs** ids 20378-20395 pour **1 opportunité chartiste** (BO racine 15-11-2013)
- COR.LS Cluster A jan 2012 : 6 signaux pour 1 opportunité (faux positif TA chartiste)
- COR.LS Cluster C 2014-2015 : 14 signaux >=75 pour 1 opportunité

### Convention chartiste LSL (Miss_Monde p.7)

Un trader humain LSL :
1. Identifie **1 BO** chartiste confirmé (volume + close + follow-through)
2. **Entre une fois** sur ce BO
3. Gère la position avec **exits escalier dynamiques** (module 38 futur)
4. Sortie sur stop, target R1/R2/R3, ou trailing

→ Les signaux follow-up (BO+1, BO+2, ...sem) **ne sont pas de nouveaux trades** mais des continuations de la même position ouverte. Bruit pour audit chartiste.

### Mission

Regrouper les signaux par **cluster temporel par ticker** :
- 1 cluster = 1 opportunité chartiste = 1 signal racine + N follow-ups
- Backend détecte automatiquement clusters via fenêtre adaptive selon pattern_type
- UI dashboard affiche par défaut **Roots only** (= ~50-80 signaux au lieu de ~3000)

---

## §2. Scope module 43 (7 items, S ~3-5h Trader)

### Item 1 — Audit Item 1 + ground truth fixture (S ~30 min)

Grep authoritative chain :
- `backfill_signals_historical.py` : où détecter cluster ? Online during loop OR post-process script ?
- `state/persistence.py` : SignalRecord + insert_signal SQL pour `cluster_root_signal_id`
- `dashboard/templates/signals_list.html` : où injecter filtre Roots only

Ground truth enrichi `tests/strategy/fixtures/pivot_ground_truth.json` :
- Cluster Corticeira A jan 2012 → racine = signal 13-01-2012 (faux positif documenté)
- Cluster Corticeira B+ déc 2012 → racine = signal 14-12-2012 (faux positif documenté)
- Cluster B nov 2013 → racine = signal 15-11-2013 (vrai positif chartiste)
- Cluster C 2014-2015 → racine = signal 23-01-2015 ou 27-02-2015 (vrai positif chartiste R18)

Livrable : `docs/audits/dedup_clusters_audit_2026-05-17.md`.

### Item 2 — Schema SQLite additif `cluster_root_signal_id` (S ~30 min)

`state/persistence.py` :

```python
ALTER TABLE signals ADD COLUMN cluster_root_signal_id INTEGER NULLABLE REFERENCES signals(id);
```

Pattern RFC-2 additif strict (cohérent modules 40 + 42), SCHEMA_VERSION inchangé. `_add_columns_if_missing` invoked.

**SignalRecord dataclass** : ajout `cluster_root_signal_id: int | None = None`.

**insert_signal SQL** : INSERT incluant nouveau champ.

### Item 3 — Backend détection cluster temporel (M ~1-2h)

**`scripts/backfill_signals_historical.py`** post-process pass OR online during loop.

Stratégie Trader propose via RFC :
- **Option A — Online during backfill** : pour chaque insert, query previous signal du même ticker dans fenêtre [bo - N sem, bo] avec `cluster_root_signal_id IS NULL`. Si match → propage `cluster_root_signal_id = root.id`. Sinon = nouveau root.
- **Option B — Post-process script** : `scripts/backfill_signal_clusters.py` itère sur signals existants groupé par ticker, calcule clusters via fenêtre temporelle.

**Trader libre proposer Option A vs B via RFC** selon performance + maintenabilité.

### Item 4 — Fenêtre adaptive selon pattern_type (S ~1h)

`configs/strategy_shl_us_v2.0.yaml` :

```yaml
charter_v2_lsl:
  signal_clustering:
    window_weeks_tb: 8   # TB pattern : cluster ~8 sem max
    window_weeks_ta: 16  # TA pattern : cluster ~12-16 sem max (tasse-anse longue)
    window_weeks_unknown: 8  # fallback
```

Algorithme :
- `cluster_window = window_weeks_ta if pattern_type == "TA" else window_weeks_tb`
- Si `current_bo_date - root.bo_date <= cluster_window` → follow-up du root
- Sinon = nouveau root

**Justification empirique** :
- AOF.DE TA Cluster oct-déc 2015 : 14 signaux sur ~12 sem (cohérent window_weeks_ta=16)
- COR.LS Cluster B TB nov 2013-jan 2014 : 18 signaux sur ~13 sem (cohérent window_weeks_tb=8 si on dédupe agressivement, mais TB peut durer plus)

**Trader propose via RFC** : valeurs empiriques optimales post-audit. Initial 8/16, ajustable YAML.

### Item 5 — UI dashboard `signals_list.html` (S ~1h)

Filtre par défaut **"Roots only"** :

```html
<div class="form-check form-switch">
  <input class="form-check-input" type="checkbox" id="roots_only_toggle" checked>
  <label class="form-check-label" for="roots_only_toggle">
    Roots only (1 signal par cluster)
  </label>
</div>
```

Backend endpoint `/signals` :
- Default : `cluster_root_signal_id IS NULL OR cluster_root_signal_id = id` (= racines seulement)
- Toggle off : full liste avec indentation visuelle follow-ups

Affichage racine : ajout colonne ou badge **"+N follow-ups"** (count signaux où `cluster_root_signal_id = root.id`).

### Item 6 — Tests régression (S ~30 min)

- `tests/strategy/test_signal_clustering.py` :
  - Test cluster détection AOF.DE oct-déc 2015 → 1 root + 13 follow-ups
  - Test cluster Corticeira B nov 2013 → 1 root + 17 follow-ups
  - Test transition pattern_type cluster (TA cluster suit jamais TB cluster même ticker, edge case)
- `tests/dashboard/test_signals_list_roots_only.py` :
  - Filter "Roots only" active par défaut
  - Toggle "Show all" affiche follow-ups indentés
  - Compteur "+N follow-ups" cohérent

### Item 7 — Re-run backfill #6 propriétaire + commit + handoff (hors scope Trader)

Trader livre Items 1-6. Propriétaire authority :
```cmd
python scripts/backup_signals_db.py --source data/state.db
python scripts/backfill_signals_historical.py --tickers <univers européen> --start 2010-01-01 --end 2025-12-31 --db data/state.db
```

Audit post-backfill #6 : 
- ~50-80 signaux racines (vs 8956 actuels)
- 11 ex DEC-042 racines détectables
- Clusters Corticeira A/B/B+/C 4 racines distinctes
- Module 43 effort : 8956 → ~80 signaux racines = **réduction ~99% bruit dashboard**

---

## §3. Conditions DEC-049 acceptance (7 critères)

1. ✅ Audit Item 1 livré + ground truth fixture enrichi
2. ✅ Schema SQLite `cluster_root_signal_id` additif
3. ✅ Backend détection cluster temporel opérationnel (Option A ou B Trader RFC)
4. ✅ Fenêtre adaptive YAML configurable (TB 8 sem / TA 16 sem initial)
5. ✅ UI Roots only filtre + Show all toggle + compteur follow-ups
6. ✅ Tests régression clusters Corticeira A/B/B+/C
7. ✅ 0 régression Phase 2-3 + 11/11 ex DEC-042 racines préservés

### Decision tree post-Round 3

- Si 1-7 MET → DEC-049 « Déduplication clusters temporels » → propriétaire re-run backfill #6 → audit visuel ~50-80 signaux racines → tag candidate `v2.5.0-clusters-deduped`
- Si fenêtre trop courte / longue → ajustement YAML empirique (Round 3.1)
- Si Cluster B+ + B → 1 cluster fusionné (faux positif absorbe vrai positif) → escalation Strategist

---

## §4. Effort estimé

**S ~3-5h Trader** :

| Item | Effort |
|---|---|
| 1. Audit grep + ground truth fixture | S ~30 min |
| 2. Schema SQLite + SignalRecord + insert_signal | S ~30 min |
| 3. Backend détection cluster temporel | M ~1-2h |
| 4. Fenêtre adaptive YAML | S ~1h |
| 5. UI Roots only filter + compteur | S ~1h |
| 6. Tests régression | S ~30 min |
| 7. Re-run backfill (propriétaire hors scope) | M ~2-3h propriétaire |
| **Total Trader** | **S ~3-5h** |

---

## §5. Rappels critiques

- **GF-1** : no push sans propriétaire
- **GF-8 #4-bis** : grep authoritative chain `backfill → persistence → dashboard`
- **Modules 41 + 41-bis + 41-ter + 42 + 42-bis + Round 4 PRÉSERVÉS strict** : aucun changement scoring engine, schema additif seulement
- **Backward compat** `charter_version="v1.1"` + `evaluate_filter_*_v2` boolean inchangés
- **Schema SQLite additif strict** RFC-2 pattern (cohérent modules 40 + 42)
- **Backup DB obligatoire** AVANT re-run backfill #6
- **Ground truth fixture** : entries Cluster A/B/B+/C avec `expected_cluster_root_bo_date` field

---

## §6. Méta-contexte

Module 43 = **clôture roadmap Option C** déduplication finale post-algo chartiste backend complet (modules 41 → 42-bis + Round 4 JS revert).

Aboutissement Phase 13quinquies :
- Dashboard affiche **~50-80 opportunités chartistes** au lieu de ~3000 signaux bruts
- Audit visuel propriétaire 50x plus rapide
- Pré-paper trading IBKR débloqué

Post-Module 43 :
- Tag `v2.5.0-clusters-deduped`
- Brief module 38 exits LSL escalier 6 tactiques (Phase 12sexies historique, pre-condition propriétaire lock release DEC-019/020/024)
- Paper trading IBKR univers européen + US

---

*Brief module 43 émis par Claude Strategist le 2026-05-17 post-DEC-048
FULL ACCEPTANCE Round 4 JS revert + tag local v2.4.0-chartiste-complete.
7 FULL ACCEPTANCE consécutives Trader (DEC-042+044+045+046+046bis+
046ter+047+048). Roadmap Option C Étape 13 ouverte. Scope 7 items
S ~3-5h Trader : schema SQLite cluster_root_signal_id additif + backend
détection cluster temporel (fenêtre adaptive YAML TB 8 sem / TA 16
sem) + UI Roots only filter + tests régression + re-run backfill #6
(propriétaire authority hors scope). 7 conditions DEC-049 acceptance.
Modules 41-42-bis + Round 4 PRÉSERVÉS strict.*
