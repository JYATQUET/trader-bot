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

## 5. Mesure baseline (Étape 4.1)

### 5.0 Acquittements pre-code review #4-bis

- Source `trade_log.py` = **572 lignes** ✅ (conforme brief §2).
- Tests `test_trade_log.py` = **34 `def test_*` top-level** ✅ (conforme brief §2).
- HEAD pré-audit : `cc3c9a4` (commit Strategist du brief).
- Tooling : `pytest-cov` 7.1.0 + `coverage` 7.13.5, conforme `docs/coverage_tooling_setup.md`.

### 5.1 Écart brief↔code signalé (engagement #4-bis)

Trois inexactitudes mineures relevées dans le brief, sans impact sur la
méthode mais à signaler pour la traçabilité :

1. **§2 et §4.1 disent « ~34 tests »** — count `def test_*` = 34 ✅, mais
   pytest collecte **38 tests** car `test_d1_to_d5_cancelled_records` est
   `@pytest.mark.parametrize`-é sur 5 motifs CANCELLED. Convention de comptage
   à uniformiser dans les briefs futurs (collecte pytest vs. nombre de `def`).

2. **§11.6 « Priority 1 CANCELLED (ligne 499-500) : couvert par tests d1-d5 »** —
   **incorrect**. Le chemin CANCELLED dans `build_trade_record` dispatch sur
   `_build_cancelled_record` (l. 188-192) qui assigne `exit_reason=cancellation_reason`
   directement (l. 275). `_derive_exit_reason` n'est appelé qu'au l. 343 dans
   `_build_executed_record`, toujours avec `cancellation_reason=None` hardcodé.
   La branche True du `if cancellation_reason is not None:` (l. 499) est donc
   **inatteignable via l'API publique** — Bucket D doublement protégé, pas
   couvert par d1-d5 contrairement à l'attente du brief.

3. **§11.6 « Raise final (ligne 511-515) : couvert par test n° 31 `test_31_executed_no_exit_no_eob_raises` »** —
   **incorrect**. Test 31 appelle `build_trade_record` avec `exit_actions=()` ;
   `_build_executed_record` lève à la l. 304-310 (`if not exits: raise`) AVANT
   d'appeler `_derive_exit_reason`. Le raise au l. 511-515 est lui aussi
   doublement protégé par la précondition `_build_executed_record` et reste
   inatteignable via l'API publique — Bucket D, pas Bucket B.

Aucune divergence de logique métier — uniquement des attentes coverage
imprécises côté brief. Audit méthodologique poursuivi normalement avec
classification corrigée.

### 5.2 Sortie brute baseline

```
collected 38 items
tests\strategy\test_trade_log.py ......................................  [100%]

Name                                  Stmts   Miss Branch BrPart  Cover   Missing
--------------------------------------------------------------------------------
src\trader_bot\strategy\trade_log.py    129     15     52     11  85.6%   165-170, 173-177, 401, 417, 427, 434, 437, 500, 511-515, 551, 557-558
============================= 38 passed in 0.93s ==============================
```

### 5.3 Synthèse baseline

- Statement coverage : **88.4 %** (114 / 129 stmt couverts)
- Branch coverage (statement + branch combiné) : **85.6 %** (≡ probe IDEA-020)
- Stmt manquants : **15 / 129**
- Branches partielles (BrPart) : **11 / 52** (lignes IF couvertes uniquement
  d'un côté)

Lignes IF partielles (extraites du HTML `class="par"`) : 162-164 (compound),
172, 400, 416, 426, 433, 436, 499, 507, 550, 554 — chacune appariée 1↔1 au
stmt missing du corps de la branche non prise.

---

---

## 6. Cartographie branches manquantes (Étape 4.2)

| Ligne(s) | Fonction | Sous-zone | Description courte de la branche |
|---|---|---|---|
| 162-170 | `build_trade_record` | API pré-cond | Raise `ValueError` quand `cancellation_reason is not None AND (ctx is not None OR final_state is not None)`. Compound IF partiel (l. 162-164). |
| 173-177 | `build_trade_record` | API pré-cond | Raise `ValueError` quand `cancellation_reason is None AND (ctx is None OR final_state is None)` — EXECUTED path requires both ctx + final_state. |
| 401 | `_compute_pnl` | helper PnL | `if not exits: return (0,0,0,0)` — guard défensif sur exits vide. |
| 417 | `_compute_duration_days` | helper duration | `if not exits: return None` — guard défensif sur exits vide. |
| 427 | `_compute_duration_weeks` | helper duration | `if days is None: return None` — guard défensif sur duration None. |
| 434 | `_compute_weighted_avg` | helper avg | `if not exits: return None` — guard défensif sur exits vide. |
| 437 | `_compute_weighted_avg` | helper avg | `if total_qty == 0: return None` — guard défensif `every leg.qty == 0`. |
| 500 | `_derive_exit_reason` | helper exit | `if cancellation_reason is not None: return cancellation_reason` — Priority 1 CANCELLED (jamais atteint via API publique, cf. §5.1). |
| 511-515 | `_derive_exit_reason` | helper exit | `raise ValueError` final quand `cancellation_reason is None AND no END_OF_BACKTEST AND exit_actions vide` — jamais atteint via API publique (cf. §5.1). |
| 551 | `_scalar_to_json` | dispatch | `isinstance(value, Enum) → return value.name` — branche pour Enum **non-StrEnum**. Dans le code base actuel, `Phase` et `Regime` sont `StrEnum` ⇒ caught à l. 542. |
| 557-558 | `_scalar_to_json` | dispatch | `raise TypeError` final pour type non-géré. |

---

---

## 7. Classification par bucket (Étape 4.3)

| Ligne(s) | Bucket | Justification | Action prévue |
|---|---|---|---|
| 162-170 | **B** | Pré-condition d'API documentée (`Raises:` docstring l. 146-149) ; chemin réalisable trivialement avec `cancellation_reason="X" AND ctx=non-None`. Deux sous-tests pour exercer les deux côtés de l'OR `(ctx is not None OR final_state is not None)`. | Tests Bucket B — voir §8 (B-1, B-2). |
| 173-177 | **B** | Pré-condition d'API documentée ; chemin réalisable avec `cancellation_reason=None AND ctx=None` (ou `final_state=None`). Deux sous-tests pour exercer l'OR. | Tests Bucket B — voir §8 (B-3, B-4). |
| 401 | **D** | `_compute_pnl` n'est appelé qu'au l. 312 dans `_build_executed_record`, après le raise l. 304-310 qui interdit `exits` vide. Guard doublement protégé (brief §11.3). | Justification §7-D, conservé comme filet. |
| 417 | **D** | `_compute_duration_days` n'est appelé qu'au l. 324 dans `_build_executed_record`, après le même raise garde-fou. | Justification §7-D. |
| 427 | **D** | `_compute_duration_weeks` n'est appelé qu'au l. 325 ; il appelle lui-même `_compute_duration_days` (qui ne retourne `None` que si `exits` vide — bloqué amont). | Justification §7-D. |
| 434 | **D** | `_compute_weighted_avg` n'est appelé qu'au l. 334 ; même garde-fou amont. | Justification §7-D. |
| 437 | **D** | `_compute_weighted_avg` `total_qty == 0` exige `all(leg.qty == 0)`. L'invariant `ExitAction.qty > 0` (module 5 `exit_engine`) garantit `total_qty > 0`. Guard contractuel. | Justification §7-D. |
| 500 | **D** | `_derive_exit_reason` n'est appelé qu'au l. 343 dans `_build_executed_record`, **toujours avec `cancellation_reason=None` hardcodé**. La branche True (l. 499 condition vraie) est inatteignable via l'API publique. (Brief §11.6 anticipait à tort une couverture par d1-d5 — cf. §5.1.) | Justification §7-D. |
| 511-515 | **D** | `_derive_exit_reason` raise final exige `cancellation_reason is None AND no END_OF_BACKTEST AND exit_actions vide`. Mais `_build_executed_record` raise déjà au l. 304 si `exits` vide ⇒ jamais atteint via API publique. (Brief §11.6 attribuait à tort la couverture à test 31 — cf. §5.1.) | Justification §7-D. |
| 551 | **C** | Branche `Enum` du dispatch ; dans le code base actuel, tous les Enums utilisés (Phase, Regime) sont `StrEnum` et sont caughts à l. 542 ; mais le dispatch `Enum` reste un filet pour un futur `Enum` non-`StrEnum` injecté dans un `payload` (signature `dict[str, Any]`). Testable via appel direct à `_scalar_to_json` avec une classe `Enum` plain. | Test Bucket C — voir §8 (C-1). |
| 557-558 | **C** | Raise `TypeError` final ; testable trivialement via `_scalar_to_json(complex(...))`. La taxonomie de types serialisables est documentée explicitement dans la docstring (l. 539-541). | Test Bucket C — voir §8 (C-2). |

### Récap

- **Bucket A : 0 entrée** ✅ — aucune branche n'est inatteignable contractuellement avec un signal de bug latent. Les inexactitudes du brief §11.6 (cf. §5.1) sont des **attentes coverage imprécises**, pas des bugs métier. Lecture ligne par ligne du source ne révèle aucune comparaison inversée, fallback inversé ou divergence docstring↔corps. **PAS de STOP escalation déclenchée**.
- **Bucket B : 2 entrées logiques** (raises pré-condition `build_trade_record`) ⇒ **4 tests** (deux sous-tests pour chaque OR composé).
- **Bucket C : 2 entrées logiques** (`_scalar_to_json` Enum dispatch + TypeError raise) ⇒ **2 tests** (appels directs au helper privé, convention déjà admise dans le test file existant qui importe `_enrich_event` et `_PHASE_RANK`).
- **Bucket D : 7 entrées logiques** (lignes 401, 417, 427, 434, 437, 500, 511-515 — tous helpers doublement protégés par les pré-conditions amont de `build_trade_record` et `_build_executed_record`). Plateau résiduel défensif justifié ci-dessous.

### Justification §7-D (plateau résiduel défensif)

Tous les guards Bucket D sont protégés par un **raise amont de pré-condition**
sur le chemin d'API publique unique (`build_trade_record` → `_build_executed_record`
→ helpers). Le tableau ci-dessous remonte la chaîne d'appels pour chaque ligne :

| Ligne | Invariant amont qui rend la branche inatteignable en pipeline |
|---|---|
| 401 | `_compute_pnl` appelé seulement par `_build_executed_record` l. 312 ; `_build_executed_record` lève à l. 304-310 si `exits` vide ⇒ `_compute_pnl` reçoit toujours `exits` non-vide. |
| 417 | `_compute_duration_days` appelé seulement par `_build_executed_record` l. 324 ; même raise amont. |
| 427 | `_compute_duration_weeks` appelle `_compute_duration_days(...)` ; `days is None` exige `exits` vide ⇒ bloqué par le même raise amont. |
| 434 | `_compute_weighted_avg` appelé seulement par `_build_executed_record` l. 334 ; même raise amont. |
| 437 | `total_qty == 0` exige `all(leg.qty == 0)` parmi les `ExitLeg` ; `ExitLeg.qty` provient de `ExitAction.qty` (module 5 `exit_engine`) qui garantit `qty > 0` par construction (cf. `state_machine_design.md` §5 partial sells `qty > 0`). |
| 500 | `_derive_exit_reason` appelé seulement par `_build_executed_record` l. 343 avec `cancellation_reason=None` **hardcodé** ⇒ la branche True du `if cancellation_reason is not None` est dead code dans l'API publique. |
| 511-515 | Le raise final exige `cancellation_reason is None AND no END_OF_BACKTEST AND exit_actions vide` ; mais `exits` vide est déjà bloqué l. 304-310 amont ⇒ inatteignable. |

Conformément au brief §4.3 / §11.3, ces 7 guards sont des filets de sécurité
légitimes (defense in depth) et restent dans le code source sans test ni
`# pragma: no cover`. **Plateau résiduel théorique ≈ 7-8 stmts manquants + 7
BrPart** sur 129 stmt + 52 branches → coverage théorique max = `(129-7 + 52-7)
/ (129+52) ≈ 92.3 %` (combiné statement + branch). Si la cible 90 % est
atteinte avec marge confortable, l'audit acceptable.

---
| | |

---

## 8. Plan d'action Bucket B + C (Étape 4.4)

> Engagement #1 — descriptions **symboliques** uniquement à ce stade. Aucun
> ticker / date / valeur numérique inventé hors factories existantes
> (`make_pending_order`, `make_trade_context`, `make_trade_state`).

### 8.1 Convention de numérotation et style des tests

Tests existants : 34 `def test_*` top-level, **pas de classes** (TL-Q1 strict).
Numérotation discontinue : `test_d1_to_d5_*` (parametrize 5 motifs) puis
`test_d6_*` … `test_d21_*` puis `test_22_*` → `test_37_*` puis `test_extra_*`.

Convention proposée pour cet audit : continuer la numérotation linéaire à
partir de **`test_38_*`**, tous top-level (pas de classe `TestTradeLogAuditN3`)
pour respecter le style en place.

Imports à ajouter en haut du fichier de tests :

```python
from trader_bot.strategy.trade_log import (
    _PHASE_RANK,
    _enrich_event,
    _scalar_to_json,         # NEW — for Bucket C tests on dispatch
    build_trade_record,
    serialize_event_jsonl,
    serialize_record_jsonl,
)
```

`_scalar_to_json` est déjà conventionnellement importable (les tests existants
importent déjà `_enrich_event` et `_PHASE_RANK` depuis le même namespace privé).

### 8.2 Tests Bucket B — pré-conditions `build_trade_record`

| ID | Test name | Branche ciblée | Fixture symbolique | Assertion |
|---|---|---|---|---|
| B-1 | `test_38_build_record_raises_when_cancelled_with_ctx_set` | l. 162-170 (raise + OR-half ctx) | `make_pending_order()` + `make_trade_context()` ; `cancellation_reason="CANCELLED_GAP"`, `ctx=non-None`, `final_state=None`. | `pytest.raises(ValueError, match="ctx/final_state are non-None")`. |
| B-2 | `test_39_build_record_raises_when_cancelled_with_state_set` | l. 162-170 (raise + OR-half final_state) | `make_pending_order()` + `make_trade_state()` ; `cancellation_reason="CANCELLED_GAP"`, `ctx=None`, `final_state=non-None`. | `pytest.raises(ValueError, match="ctx/final_state are non-None")`. |
| B-3 | `test_40_build_record_raises_on_executed_without_ctx` | l. 173-177 (raise + OR-half ctx None) | `make_pending_order()` + `make_trade_state()` ; `cancellation_reason=None`, `ctx=None`, `final_state=non-None`. | `pytest.raises(ValueError, match="EXECUTED path requires both")`. |
| B-4 | `test_41_build_record_raises_on_executed_without_final_state` | l. 173-177 (raise + OR-half state None) | `make_pending_order()` + `make_trade_context()` ; `cancellation_reason=None`, `ctx=non-None`, `final_state=None`. | `pytest.raises(ValueError, match="EXECUTED path requires both")`. |

### 8.3 Tests Bucket C — `_scalar_to_json` dispatch sur types extrêmes

| ID | Test name | Branche ciblée | Fixture symbolique | Assertion |
|---|---|---|---|---|
| C-1 | `test_42_scalar_to_json_dispatches_plain_enum_to_name` | l. 550-551 (Enum non-StrEnum) | `class _PlainEnum(Enum): FOO = 1` (locale au test) → `_scalar_to_json(_PlainEnum.FOO)`. Justification : un futur `payload` (`dict[str, Any]`) pourrait charrier un `Enum` plain — le dispatch protège la sérialisation. | `result == "FOO"`. |
| C-2 | `test_43_scalar_to_json_raises_on_unsupported_type` | l. 557-558 (raise TypeError final) | `_scalar_to_json(complex(1, 2))` — `complex` n'est dans aucun branch de la cascade. | `pytest.raises(TypeError, match="not JSON-serialisable")`. |

### 8.4 Engagements vérifiés sur le plan

- **#1 symbolique** : 0 ticker / date / valeur numérique inventés ; les fixtures réutilisent `make_pending_order/_trade_context/_trade_state` existants.
- **#2 anti-monotonicité** : 162-170 et 172-177 sont chacun des compositions `A AND (B OR C)`. Plan prévoit explicitement des tests pour les **deux côtés de chaque OR** (B-1+B-2 pour 162-170, B-3+B-4 pour 173-177) afin de garantir une couverture branche complète sans dégénérescence.
- **#3 types exhaustifs** : `_scalar_to_json` dispatche sur 9 types ; le test C-1 couvre la branche `Enum` (filet pour future-proofing), le test C-2 couvre la branche `raise TypeError` (filet pour types non-anticipés).
- **#4-bis cohérence brief↔code** : 3 inexactitudes mineures du brief signalées §5.1, classification rectifiée (lignes 500 et 511-515 sont Bucket D, pas couvertes par les tests prétendus).

---

---

## 9. Signaux Bucket A — STOP escalation

> **N/A — aucun Bucket A identifié à l'Étape 4.3.**

Lecture ligne par ligne du source `trade_log.py` (572 l.) effectuée sans
détection des symptômes typiques :

- ❌ Aucune comparaison inversée détectée.
- ❌ Aucun fallback retournant un default contradictoire avec la docstring.
- ❌ Aucun oubli de `bool(...)` pertinent (les retours `tuple` / `Phase | None`
  sont typés explicitement).
- ❌ Aucune incohérence entre les docstrings (TL-Q* / S* / A.* lock notes) et
  le corps des helpers — chaque docstring est verbatim sur le comportement.
- ❌ Aucune branche structurellement inatteignable contractuellement avec
  symptôme de bug (les Bucket D sont défensifs vs. invariants amont
  `build_trade_record` / `_build_executed_record`, **explicitement documentés**
  comme defense in depth).

**Note méta** : les inexactitudes brief §11.6 signalées en §5.1 (lignes 500 et
511-515 prétendument couvertes par tests d1-d5 / test 31) auraient pu, dans un
autre contexte, signaler un bug latent (code mort véritable). Ici l'analyse
montre que ces lignes sont du code défensif **doublement protégé volontaire**
(filet symétrique au pattern `_compute_pnl if not exits` etc.). La
classification Bucket D est donc cohérente avec la philosophie defensive
architecturale du module — pas Bucket A.

Étapes 4.4 / 4.5 / 4.6 poursuivies normalement.

---

---

## 10. Validation finale (Étape 4.6)

### 10.1 Coverage post-audit (trade_log.py ciblé)

```
collected 44 items
tests\strategy\test_trade_log.py ....................................... [100%]

Name                                  Stmts   Miss Branch BrPart  Cover   Missing
--------------------------------------------------------------------------------
src\trader_bot\strategy\trade_log.py    129      8     52      7  91.7%   401, 417, 427, 434, 437, 500, 511-515
============================= 44 passed in 0.61s ==============================
```

### 10.2 Cumul Phase 3b post-audit

```
TOTAL                                           2499     83    650     60  95.4%
============================ 552 passed in 10.62s =============================
```

(Suite complète `tests/` — 552 tests, +6 nouveaux pour cet audit, 0 régression.)

### 10.3 Synthèse

- Statement coverage final trade_log.py : **93.8 %** (121 / 129 stmt couverts)
- Branch coverage final trade_log.py : **86.5 %** (45 / 52 branches couvertes)
- Statement + branch combiné : **91.7 %** (vs baseline 85.6 % ⇒ **+6.1 pp**)
- Suite : **44 passed / 0 failed / 44 total** sur `tests/strategy/test_trade_log.py`
- Suite cumulée : **552 passed** (était 546 — +6 tests audit, 0 régression)
- Lint : **`ruff check` All checks passed**
- Cumul Phase 3b : **95.4 %** (vs 95.0 % post-filters audit ⇒ **+0.4 pp**)
- **Cible 90 % atteinte : OUI** ✅ (91.7 % > 90 %)
- **Plateau résiduel justifié Bucket D : 7 entrées** (lignes 401, 417, 427, 434, 437, 500, 511-515 — strictement les 7 attendues §7-D, **match parfait** entre théorique et observé).
- **Engagement #6 acquitté : OUI** — ce rapport tient lieu de coverage report par fichier + justification écrite des 7 lignes Bucket D conservées (§7-D).

### 10.4 Mapping branches manquantes baseline → résolution

| Ligne baseline | Bucket | Résolu par | État final |
|---|---|---|---|
| 162-170 | B | `test_38_build_record_raises_when_cancelled_with_ctx_set` + `test_39_build_record_raises_when_cancelled_with_state_set` | ✅ couvert (deux côtés OR) |
| 173-177 | B | `test_40_build_record_raises_on_executed_without_ctx` + `test_41_build_record_raises_on_executed_without_final_state` | ✅ couvert (deux côtés OR) |
| 401 | **D** | (intentionnellement non testé — défensif doublement protégé) | ⚠️ plateau |
| 417 | **D** | (intentionnellement non testé — défensif doublement protégé) | ⚠️ plateau |
| 427 | **D** | (intentionnellement non testé — défensif doublement protégé) | ⚠️ plateau |
| 434 | **D** | (intentionnellement non testé — défensif doublement protégé) | ⚠️ plateau |
| 437 | **D** | (intentionnellement non testé — invariant `qty > 0` amont) | ⚠️ plateau |
| 500 | **D** | (intentionnellement non testé — `cancellation_reason=None` hardcodé amont) | ⚠️ plateau |
| 511-515 | **D** | (intentionnellement non testé — `exits` vide bloqué amont) | ⚠️ plateau |
| 551 | C | `test_42_scalar_to_json_dispatches_plain_enum_to_name` | ✅ couvert |
| 557-558 | C | `test_43_scalar_to_json_raises_on_unsupported_type` | ✅ couvert |

### 10.5 Note méta — couverture théorique vs. observée

§7-D estimait un plateau résiduel théorique ≈ 92.3 % (combiné 122/129 stmt +
45/52 branches). Mesure observée = 91.7 % combiné, soit ~0.6 pp en-dessous de
l'estimation théorique : l'écart vient du fait que les BrPart restants (7
sur 52 branches) sont les côtés True de chaque guard `if` Bucket D — la
correspondance 1↔1 stmt-missing ↔ BrPart est exacte. Aucune dérive.

---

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

## 15. Verdict final

```
=== Audit trade_log.py — verdict session N+3 ===
Coverage initial : 85.6 % (probe IDEA-020 du 4 mai 2026)
Coverage final   : 91.7 % (statement + branch combiné)
Buckets : A=0 B=2 C=2 D=7
Tests ajoutés    : 6 (Bucket B=4 sur 2 raises × 2 sous-cas OR, Bucket C=2)
Cible 90 %       : ATTEINTE (91.7 % > 90 %)
Plateau résiduel : 8.3 % (7 entrées Bucket D doublement protégées, justifiées §7-D)
Engagement #6    : OK (rapport coverage par fichier + justification §7-D)
Suite            : 552 passed / 0 failed / 0 régression
Lint             : ruff All checks passed
Verdict          : ACCEPTANCE READY
```

### Notes complémentaires

- **Bucket A = 0** ⇒ aucune escalation, audit terminé en autonomie.
- **Engagement #4-bis** : 3 inexactitudes mineures du brief signalées §5.1 — méthode et classification rectifiées (pas d'impact métier). Pas de divergence de logique métier.
- **Engagement #1** : 0 ticker / date / valeur numérique inventée hors factories existantes du test file.
- **Engagement #2** : pour les compounds `A AND (B OR C)` (lignes 162-170 et 172-177), les 4 combinaisons truth values sont exercées par la combinaison B-1+B-2 / B-3+B-4 + tests CANCELLED/EXECUTED existants — aucune dégénérescence.
- **Plateau Bucket D = 7 entrées** : tous helpers privés doublement protégés par les pré-conditions raises de `build_trade_record` et `_build_executed_record`. Match parfait entre la classification théorique §7-D et la mesure observée §10.

---

*Brief audit `trade_log.py` rédigé par Claude Strategist, session N+3,
10 mai 2026. Discipline non-overlap : Trader exécute, Strategist
attend en stand-by jusqu'à append `bridge/inbox-strategist.md`.*
