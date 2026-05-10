# Audit coverage — `src/trader_bot/strategy/trade_log.py`

> **Brief Strategist → Trader, session Phase 3b N+3, 10 mai 2026.**
> Module priorité 2 : builder de `TradeRecord` + sérialiseurs JSONL,
> point d'entrée du runner (module 11 futur) à la clôture d'un trade.
> Coverage de référence (probe IDEA-020, 4 mai 2026) : **85.6 %** (statement + branch).
> Cible : **≥ 90 %** OU plateau résiduel intégralement classé Bucket D justifié.

---

## 1. Contexte

Deuxième des 6 audits coverage de la session N+3, après `filters.py`
clos en `ACCEPTANCE READY` (cf. **DEC-001** dans `bridge/decisions.md`,
commit `a2410e2`). Le module `trade_log.py` est à 85.6 % combiné
stmt+branch — moins en retrait que `filters.py` (84.3 %), mais critique
sémantiquement : il matérialise le contrat brief↔runner pour la
construction des `TradeRecord` finaux et leur sérialisation JSONL
(modules 12-14 reporting downstream).

Spécificité du module vs `filters.py` :

- **Beaucoup de raises pré-condition** : `build_trade_record` lève
  `ValueError` sur 3 invariants distincts (len mismatch, cancellation
  ↔ ctx/state coherence, EXECUTED requires both ctx + state).
  `_build_executed_record` lève si `exit_actions` vide.
  `_derive_exit_reason` lève si EXECUTED sans exit_action et sans
  END_OF_BACKTEST. `_scalar_to_json` lève `TypeError` sur type non
  géré.
- **Plusieurs guards "défensifs ceinture-bretelles"** : `_compute_pnl`
  `if not exits`, `_compute_duration_days/weeks` None branch,
  `_compute_weighted_avg` `total_qty == 0`. Certains sont protégés
  par un raise amont (donc Bucket D contractuel) — l'audit doit
  trancher au cas par cas.
- **Sérialisation `_scalar_to_json`** : 9 types dispatchés (None, str,
  bool, int, float, NaN-float, date, Enum, dict, list/tuple,
  dataclass→raise). Quelques sous-branches peuvent ne pas être
  exercées par les tests existants.

Méthodologie identique à l'audit `filters.py` (6 étapes / 4 buckets).
**Bucket A = STOP escalation immédiate** (ne pas corriger, ne pas
écrire de test, attendre arbitrage Jean-Yves + Strategist).

---

## 2. Pre-flight 4 checks

À faire en début de session Trader, avant toute commande pytest :

1. `git branch --show-current` → attendu `main`
2. `git status --short` → attendu working tree clean (sauf untracked
   `docs/probes/migration_github_push.md` toléré)
3. `git rev-parse HEAD` → attendu `a2410e2…` (DEC-001 Strategist) ou
   plus récent si Strategist a déjà committé ce brief.
4. Présence du fichier source : `src/trader_bot/strategy/trade_log.py`
   (572 lignes attendues), tests : `tests/strategy/test_trade_log.py`
   (~34 tests attendus, top-level `def test_xxx`).

Si déviation sur un check : **STOP escalation** (ne pas continuer).

---

## 3. Pré-requis tooling

`pytest-cov` opérationnel sur stack courante (Python 3.12.3 / Windows
11 / `pytest-cov` 7.1.0 / `coverage` 7.13.5 / `numpy` 2.4.4) depuis
clôture **IDEA-020** (4 mai 2026). Workflow standard : `docs/coverage_tooling_setup.md`.

> ⚠️ **DEC-001 dette procédurale acquittée** — ne PAS utiliser la forme
> `--cov=src/trader_bot/strategy/<file>` ni la forme dottée
> `--cov=trader_bot.strategy.<file>` : les deux sont inopérantes sur
> `coverage 7.13.5` Py3.12/Win (warning `Module … was never imported`
> ou `ImportError: cannot load module more than once per process`).
> **Forme imposée : `--cov=src` + lecture filtrée du rapport.**

Commandes attendues :

```bash
# Suite ciblée + coverage statement+branch + lignes manquantes
pytest --cov=src --cov-branch --cov-report=term-missing \
       tests/strategy/test_trade_log.py

# Optionnel : rapport HTML local pour navigation interactive
pytest --cov=src --cov-branch \
       --cov-report=html:.coverage_html_trade_log \
       tests/strategy/test_trade_log.py
```

Filtrer la sortie sur la ligne `src\trader_bot\strategy\trade_log.py`
pour ne lire que le module audité.

`.coverage` et `.coverage_html_trade_log/` sont gitignored — ne PAS
les committer (cf. **GF-6**).

Si l'environnement réagit différemment (régression IDEA-020, hang,
`ImportError` numpy) : **STOP escalation** — ne pas tenter WSL2 /
Docker / Slipcover en autonomie.

---

## 4. Méthodologie en 6 étapes

Identique à l'audit `filters.py`. Brève rappel :

### Étape 4.1 — Mesure baseline

Exécuter §3, consigner dans **§5** : statement %, branch %, total
stmt/branch couverts vs total, sortie brute `--cov-report=term-missing`
copier-coller pour le module audité.

### Étape 4.2 — Cartographie des branches manquantes

Pour chaque ligne / branche manquante, identifier la fonction et la
sous-zone logique (API publique : `build_trade_record` /
`serialize_record_jsonl` / `serialize_event_jsonl` ; helpers privés :
`_build_cancelled_record`, `_build_executed_record`, `_enrich_event`,
`_compute_pnl`, `_compute_duration_days`, `_compute_duration_weeks`,
`_compute_weighted_avg`, `_derive_max_phase`, `_derive_regime_info`,
`_derive_exit_reason`, `_derive_splits`, `_scalar_to_json`,
`_record_to_json_dict`, `_payload_to_json_dict`).

Consigner dans **§6** :

| Ligne(s) | Fonction | Sous-zone | Description courte de la branche |

### Étape 4.3 — Classification par bucket

Mêmes définitions que brief `filters.py` :

- **Bucket A — bug latent** : branche inatteignable contractuellement
  alors qu'elle devrait l'être ; OU branche couvrant un cas
  symptomatique (comparaison inversée, fallback inversé, `bool(...)`
  oublié, divergence docstring↔corps). **STOP escalation immédiate**
  dès le premier signal — documenter §9, attendre arbitrage.
- **Bucket B — test manquant chemin réalisable** : la branche est
  réalisable avec un fixture pandas/dataclass plausible compatible
  des conventions des tests existants. À ajouter par Trader.
- **Bucket C — défensive testable** : guard défensif (longueur,
  division par zéro, type non géré, etc.) testable via fixture
  artificiel mais sain. À tester par Trader.
- **Bucket D — défensive non testable raisonnablement** : guard
  protégé par un raise/invariant amont contractuel (e.g.
  `_compute_pnl if not exits` après que `_build_executed_record`
  lève déjà sur `exit_actions` vide). Justifier dans **§7**.

⚠️ **Spécificité `trade_log.py`** : plusieurs helpers privés ont des
guards défensifs `if not exits` / `if entries is None` qui sont
**doublement protégés** par les pré-conditions de `build_trade_record`
et `_build_executed_record`. Ces zones sont des candidats Bucket D
forts — les justifier explicitement en remontant la chaîne d'appels.

Consigner dans **§7** :

| Ligne(s) | Bucket | Justification (1 ligne) | Action prévue |

### Étape 4.4 — Plan d'action Bucket B + C

Lister dans **§8** les tests à ajouter (nom, fixture symbolique,
sous-zone ciblée, branche déclenchée, assertion attendue). Engagement
#1 : **symbolique** uniquement.

Particularité du fichier de tests existant : il n'utilise PAS de
classes (34 tests top-level `def test_xxx`) — convention à respecter.
Si tu juges qu'une classe `TestTradeLogAuditN3` aiderait la
segmentation, tu peux le proposer dans §8 et l'implémenter §4.5.

### Étape 4.5 — Implémentation tests Bucket B + C

Sous **réserve d'accord Jean-Yves** sur §8, écrire dans
`tests/strategy/test_trade_log.py`. Conventions :
- Nom : `test_<fonction>_<sous-zone>_<scénario_symbolique>` ou
  numéro continu de la convention existante (`test_NN_<...>` —
  les tests existants vont jusqu'au n° 37).
- Fixtures : réutiliser ce qui existe dans
  `tests/strategy/conftest.py` (s'il y a) ou les helpers en haut du
  fichier de tests si présents.
- **Aucune modification de `src/trader_bot/strategy/trade_log.py`**.
  Si une branche Bucket B/C s'avère intestable sans modification du
  code source : reclasser Bucket D ET signaler comme suspect
  Strategist (proche Bucket A).

### Étape 4.6 — Validation finale

Re-run la commande §3. Consigner dans **§10** : coverage final
stmt+branch, suite passed/failed/total, cible 90 % atteinte ?,
plateau résiduel = lignes Bucket D, engagement #6 acquitté.

---

## 5. Mesure baseline (à remplir Étape 4.1)

> *À remplir par l'agent Trader. Coller la sortie brute
> `--cov-report=term-missing` ci-dessous (filtrée sur la ligne
> `trade_log.py`).*

```
<sortie pytest --cov à coller>
```

Synthèse :
- Statement coverage : __ %
- Branch coverage : __ %
- Stmt couverts : __ / __
- Branch couverts : __ / __

Acquittements pre-code review #4-bis (avant audit) :
- Source `trade_log.py` = __ lignes (attendu 572) ✅/❌
- Tests `test_trade_log.py` = __ tests (attendu ~34) ✅/❌
- HEAD pré-audit : `<hash>`
- Tooling : `pytest-cov` `<version>` + `coverage` `<version>`

---

## 6. Cartographie branches manquantes (à remplir Étape 4.2)

| Ligne(s) | Fonction | Sous-zone | Description courte |
|---|---|---|---|
| | | | |

---

## 7. Classification par bucket (à remplir Étape 4.3)

| Ligne(s) | Bucket | Justification | Action prévue |
|---|---|---|---|
| | | | |

Récap :
- Bucket A : __ entrées (**STOP escalation si ≥ 1**)
- Bucket B : __ entrées
- Bucket C : __ entrées
- Bucket D : __ entrées

### Justification §7-D (plateau résiduel défensif, à remplir si Bucket D > 0)

| Ligne | Invariant amont qui rend la branche inatteignable en pipeline |
|---|---|
| | |

---

## 8. Plan d'action Bucket B + C (à remplir Étape 4.4)

> Engagement #1 — descriptions **symboliques** uniquement à ce stade.

| ID test (proposé) | Fonction / sous-zone | Branche ciblée | Fixture symbolique | Assertion |
|---|---|---|---|---|
| | | | | |

---

## 9. Signaux Bucket A — STOP escalation (si applicable)

> Ne remplir que si au moins un Bucket A à l'Étape 4.3.
> Dans ce cas, NE PAS continuer Étapes 4.4/4.5/4.6.

| Ligne(s) | Fonction | Symptôme | Hypothèse de bug |
|---|---|---|---|
| | | | |

---

## 10. Validation finale (à remplir Étape 4.6)

```
<sortie pytest --cov re-run à coller>
```

- Statement coverage final : __ %
- Branch coverage final : __ %
- Suite : __ passed / __ failed / __ total
- Cible 90 % atteinte : OUI / NON
- Plateau résiduel justifié Bucket D : __ entrées, soit coverage max
  atteignable __ %.
- Engagement #6 acquitté : OUI / NON.

---

## 11. Zones structurellement candidates (orientation, non normatif)

> **Orientation Strategist pour faciliter Étape 4.2** — pas une liste
> exhaustive, pas une liste à cocher. Engagement #1 : la lecture brute
> de `--cov-report=term-missing` reste l'autorité.

Lecture du source `trade_log.py` (572 lignes) — zones où des branches
défensives ou peu happy-path sont structurellement présentes :

### 11.1 Pré-conditions `build_trade_record` (l. 152-177)

- `len(events) != len(event_dates)` raise — **probablement déjà
  couvert** (test n° 33 `test_33_event_dates_length_mismatch_raises`).
- `cancellation_reason is not None and (ctx is not None or final_state is not None)` raise
  — branche **incohérence inverse** : à vérifier dans `term-missing`.
- `cancellation_reason is None and (ctx is None or final_state is None)` raise
  — branche **EXECUTED sans ctx ou sans final_state** : à vérifier.
  Deux sous-cas (ctx None / final_state None) : couvrir les deux.

### 11.2 `_build_executed_record` raise empty exits (l. 304-310)

- **Probablement couvert** par test n° 30
  `test_30_executed_empty_exits_raises`.

### 11.3 Helpers `_compute_*` — guards `if not exits` / `is None`

- `_compute_pnl` l. 400-401 (`if not exits: return (0,0,0,0)`) :
  **doublement protégé** par raise `_build_executed_record` l. 304-310.
  Candidat Bucket D fort.
- `_compute_duration_days` l. 416-417 (`if not exits: return None`) :
  même situation, candidat Bucket D fort.
- `_compute_duration_weeks` l. 426-427 (`if days is None: return None`) :
  même situation, candidat Bucket D fort.
- `_compute_weighted_avg` l. 433-434 (`if not exits: return None`) :
  même situation, candidat Bucket D fort.
- `_compute_weighted_avg` l. 436-437 (`if total_qty == 0: return None`) :
  branche `ExitLeg.qty` somme à 0. Candidat Bucket D — invariant
  amont garantit qty > 0 (module 5 `exit_engine` produit des
  ExitAction.qty > 0 ; à confirmer en lecture exit_engine si
  l'invariant est explicite).

### 11.4 `_derive_max_phase` l. 455-465

- Boucle avec `if candidate is None: continue` (event sans mapping
  Phase) — candidat Bucket B/C selon couverture existante.
- Cas `events vide` → return `None` : candidat Bucket B (CANCELLED
  passe peut-être par là, mais CANCELLED court-circuite avant
  d'appeler `_derive_max_phase`).

### 11.5 `_derive_regime_info` l. 481-489

- Branche `event_type == "REGIME_ENTERED"` : couverte par test n° 35
  vraisemblablement.
- Branche `event_type == "REGIME_CHANGED"` : couverte par test n° 36
  vraisemblablement.
- Cas events sans aucun regime event → return `(None, 0)` : à vérifier.

### 11.6 `_derive_exit_reason` l. 498-515

- Priority 1 CANCELLED (ligne 499-500) : couvert par tests d1-d5.
- Priority 2 END_OF_BACKTEST (ligne 503-504) : couvert par test
  d14.
- Priority 3 last action (ligne 507-509) : couvert par tests
  d6+ majoritairement.
- Raise final (ligne 511-515) : couvert par test n° 31
  `test_31_executed_no_exit_no_eob_raises`.

### 11.7 `_derive_splits` l. 520-529

- Génération via filtre `event_type == "SPLIT_APPLIED"`. Cas events
  sans split → tuple vide. Cas 1 split → 1 SplitEvent. Cas 2 splits →
  2 SplitEvents. Tests d17, d18 couvrent vraisemblablement les deux
  derniers ; cas vide à vérifier dans le `term-missing`.

### 11.8 `_scalar_to_json` l. 542-558

- 9 dispatch + raise final TypeError. Risque de sous-couverture sur
  certaines branches de type :
  - `None` (l. 542-543) — passe avec `bool` via OR.
  - `bool` (l. 542-543) — couvert ?
  - `int` (l. 544-545) — couvert ?
  - `float` non-NaN (l. 546-547) — couvert.
  - `float` NaN → None (l. 547) — candidat Bucket B.
  - `date` (l. 548-549) — couvert.
  - `Enum` (l. 550-551) — couvert.
  - `dict` (l. 552-553) — couvert.
  - `list | tuple` (l. 554-555) — couvert.
  - `raise TypeError` final (l. 557-558) — candidat Bucket B (test
    avec un objet exotique non géré : e.g. `complex`, `set`).

### 11.9 Points d'attention #4-bis

- Convention test file : 34 tests top-level (pas de classes).
  Respecter ou justifier dérogation §8.
- Numérotation continue `test_NN_<...>` : tests existants vont
  jusqu'au n° 37 + un `test_extra_*`. Pour les nouveaux audits,
  proposer une convention claire (continuer la numérotation `test_38_*`
  ou marquer `test_audit_n3_*`).
- ⚠️ Cette section est purement exploratoire. La classification
  définitive vient de la lecture brute coverage Étape 4.1 + 4.2.

---

## 12. Livrable attendu de l'agent Trader

À l'issue de l'audit, dans cet ordre :

1. Ce fichier `docs/audits/audit_trade_log.md` complété sections §5
   à §10 (et §9 si Bucket A).
2. Si Étape 4.5 effectuée : commit séparé sur
   `tests/strategy/test_trade_log.py` avec message
   `test(trade_log): cover bucket B+C branches — audit N+3`.
   Ne pas modifier `src/trader_bot/strategy/trade_log.py` (interdit
   strict, voir §13).
3. Append message court dans `bridge/inbox-strategist.md` pointant
   vers le rapport, indiquant verdict : `ACCEPTANCE READY`
   (cible atteinte ou plateau D justifié) / `WORK REQUIRED` (Bucket A
   ou bloqueur tooling) / `BLOQUÉ` (Bucket A en attente d'arbitrage).
4. Hash du commit produit (s'il y a lieu) reporté dans le message.
5. État working tree final propre.

---

## 13. Interdits stricts

- ❌ Modifier `src/trader_bot/strategy/trade_log.py` (logique métier
  protégée, signal Bucket A → STOP escalation).
- ❌ Modifier `src/trader_bot/strategy/types.py` (les dataclasses
  utilisées sont stables, hors scope audit).
- ❌ Modifier `configs/strategy_shl_us_v1.1.yaml` (paramètres
  verrouillés).
- ❌ Inventer un fixture / payload event / cas-test non documenté
  ailleurs dans le code base (engagement #1).
- ❌ Reclasser un Bucket A en Bucket B/C/D pour "débloquer" l'audit.
- ❌ Skip / xfail / pragma `no cover` sans justification écrite §7
  acceptée par Strategist en review #4-bis.
- ❌ Utiliser la commande coverage `--cov=src/trader_bot/...` ou
  `--cov=trader_bot.strategy.trade_log` (cf. **DEC-001 dette
  procédurale**, forme imposée `--cov=src`).
- ❌ `git push` sans validation Jean-Yves (réservée Strategist
  terminal local — GF-1).
- ❌ Toute opération destructive Git (cf. **GF-1**).

---

## 14. Engagements applicables

- **#1** Briefs symboliques — pas d'invention de fixtures à ce stade.
- **#2** Anti-monotonicité — vérifier que les conditions composées
  AND/OR ajoutées par les nouveaux tests ne dégénèrent pas en
  sous-condition redondante (peu probable sur ce module, mais à
  garder à l'esprit pour `_derive_exit_reason` priority chain).
- **#3** Types exhaustifs — `_scalar_to_json` dispatche sur 9 types ;
  la branche `raise TypeError` finale teste la complétude. Si une
  nouvelle branche est ajoutée par un test, vérifier la cohérence
  avec les types réels du code base.
- **#4** Cohérence interne du brief — relue avant exécution.
- **#4-bis** Cohérence brief↔code — tout écart entre ce brief et
  l'observation concrète signalé en début de rapport.
- **#6** Coverage report par fichier au handoff — ce rapport remplit
  l'engagement #6 pour `trade_log.py`.

---

## 15. Format du verdict final (template)

À reporter en §10 et résumer dans le message inbox-strategist :

```
=== Audit trade_log.py — verdict session N+3 ===
Coverage initial : 85.6 % (probe IDEA-020)
Coverage final   : __ %
Buckets : A=__ B=__ C=__ D=__
Tests ajoutés    : __
Cible 90 %       : ATTEINTE / NON-ATTEINTE
Plateau résiduel : __ % (Bucket D justifié)
Engagement #6    : OK
Suite            : __ passed / __ failed / __ total / __ régression
Lint             : ruff All checks passed / ECHEC
Verdict          : ACCEPTANCE READY / WORK REQUIRED / BLOQUÉ
```

---

*Brief audit `trade_log.py` rédigé par Claude Strategist, session N+3,
10 mai 2026. Discipline non-overlap : Trader exécute, Strategist
attend en stand-by jusqu'à append `bridge/inbox-strategist.md`.*
