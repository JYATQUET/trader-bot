# Audit coverage — `src/trader_bot/strategy/score.py`

> **Brief Strategist → Trader, session Phase 3b N+3, 10 mai 2026.**
> Module priorité 3 : score composite qualité d'un trade candidat
> (5 composantes pondérées : momentum / volume / tightness / r_quality / mm_align).
> Coverage de référence (probe IDEA-020, 4 mai 2026) : **89.1 %** (statement + branch).
> Cible : **≥ 90 %** OU plateau résiduel intégralement classé Bucket D justifié.

---

## 1. Contexte

Cinquième des 6 audits coverage de la session N+3, après `filters.py`
(DEC-001), `trade_log.py` (DEC-002), `pivot.py` (DEC-003),
`data/providers.py` (DEC-004) — tous quatre ACCEPTANCE READY. Le
module `score.py` est à 89.1 % combiné stmt+branch — **le plus
proche du seuil 90 %** (à 0.9 pp près). Marge minimale, mais
structure simple : 1 fonction publique `compute_score` + 3 helpers
purs.

Spécificités du module vs `data/providers.py` :

- **Pure compute** : aucun I/O, aucun side effect. Tests unitaires
  trivialement déterministes.
- **5 composantes scorées** chacune avec son propre guard : momentum
  (`len < 27`, `prior > 0`), volume (`len < 21`, `vol_avg > 0`),
  tightness (`len(bb_widths) < lookback`), mm_align (`len < 5`,
  `mean_price > 0`).
- **3 helpers** : `_linear_clamp` (4 branches : `high <= low`,
  `value <= low`, `value >= high`, else linéaire), `_inverse_linear_clamp`
  (4 branches symétriques), `_normalise_weights` (3 raises : keys
  invalides, négatifs, somme ≤ 0).
- **Composite final** : weighted mean avec re-normalisation +
  clamping `[0, 1]`.
- **Tests existants** : 4 classes (`TestComponentClamping`,
  `TestComponentMonotonicity`, `TestCompositeAndWeights`,
  `TestEdgeCases`) avec 8 méthodes top-level visibles via grep.
  Compter via `pytest --collect-only -q tests/strategy/test_score.py::`
  pour count réel (DEC-002).

Méthodologie identique aux audits précédents (6 étapes / 4 buckets).
**Bucket A = STOP escalation immédiate**.

---

## 2. Pre-flight 4 checks

À faire en début de session Trader, avant toute commande pytest :

1. `git branch --show-current` → attendu `main`
2. `git status --short` → attendu working tree clean (sauf untracked
   `docs/probes/migration_github_push.md` toléré)
3. `git rev-parse HEAD` → attendu `<DEC-004 commit hash>` ou plus
   récent si Strategist a déjà committé ce brief.
4. Présence du fichier source : `src/trader_bot/strategy/score.py`
   (249 lignes attendues), tests : `tests/strategy/test_score.py`
   (4 classes / 8 méthodes visibles via grep — count réel à
   confirmer via `pytest --collect-only -q`).

Si déviation sur un check : **STOP escalation** (ne pas continuer).

---

## 3. Pré-requis tooling

`pytest-cov` opérationnel sur stack courante (Python 3.12.3 / Windows
11 / `pytest-cov` 7.1.0 / `coverage` 7.13.5 / `numpy` 2.4.4) depuis
clôture **IDEA-020**.

> ⚠️ **DEC-001 dette procédurale acquittée** — forme imposée
> `--cov=src` + lecture filtrée. Ne PAS utiliser
> `--cov=src/trader_bot/strategy/score` ni la forme dottée
> `--cov=trader_bot.strategy.score`.

> ⚠️ **DEC-003 RUF002 acquis** — utiliser ` * ` ASCII (pas `×` U+00D7)
> dans docstrings/commentaires des nouveaux tests.

> ⚠️ **DEC-004 I001 acquis** — respecter l'ordre stdlib → third-party
> → local pour les imports des nouveaux tests.

Commandes attendues :

```bash
pytest --cov=src --cov-branch --cov-report=term-missing \
       tests/strategy/test_score.py

# Optionnel HTML
pytest --cov=src --cov-branch \
       --cov-report=html:.coverage_html_score \
       tests/strategy/test_score.py
```

Filtrer la sortie sur la ligne `src\trader_bot\strategy\score.py`.
`.coverage` et `.coverage_html_score/` sont gitignored — ne PAS les
committer.

Si régression IDEA-020 / hang / `ImportError numpy` : **STOP escalation**.

---

## 4. Méthodologie en 6 étapes

Identique aux audits précédents. Renvois aux briefs précédents pour
la définition complète des Buckets A/B/C/D.

### Étape 4.1 — Mesure baseline

Exécuter §3, consigner dans **§5** : statement %, branch %, total
stmt/branch couverts vs total, sortie brute `--cov-report=term-missing`.

### Étape 4.2 — Cartographie des branches manquantes

Régions du module :

- API publique : `compute_score` (fonction unique).
- Dataclass : `StrategyScore` (frozen+slots, getter-only).
- Helpers privés : `_linear_clamp`, `_inverse_linear_clamp`,
  `_normalise_weights`.

Consigner dans **§6** :

| Ligne(s) | Fonction | Sous-zone | Description courte de la branche |

### Étape 4.3 — Classification par bucket

Mêmes définitions que briefs précédents.

⚠️ **Spécificité `score.py`** :
- **Pure compute**, pas de chaîne d'appels externe — Bucket D est
  donc **rare** (les guards défensifs ici protègent surtout contre
  des inputs OHLCV pathologiques, pas contre des invariants caller).
- **Beaucoup de fallback à 0.0 / ceiling** (composantes dégradées
  quand la fenêtre historique est insuffisante) — ces fallbacks
  sont **réalisables** (un OHLCV à 10 bars pour un module qui
  attend 27) ⇒ candidats Bucket B/C.
- **3 raises `_normalise_weights`** : trivialement testables
  Bucket B (déjà couvert par `test_invalid_weights_raise` ?).
- **Helpers `_linear_clamp` / `_inverse_linear_clamp`** : 4 branches
  chacun (3 sortie short-circuit + 1 calcul linéaire). Le test
  `TestComponentClamping::test_all_components_in_unit_interval`
  pourrait déjà couvrir certaines branches via `compute_score`,
  mais probablement pas toutes (notamment `high <= low` /
  `worst <= best` — défensifs contre config dégénérée).

⚠️ **Cohérence brief↔code (DEC-002)** : §11 ci-dessous décrit les
zones structurelles **sans attribuer de couverture présumée**.
Trader vérifie sur la sortie coverage brute Étape 4.1.

Consigner dans **§7** :

| Ligne(s) | Bucket | Justification | Action prévue |

### Étape 4.4 — Plan d'action Bucket B + C

Lister dans **§8** les tests à ajouter. Engagement #1 :
**symbolique** uniquement.

Convention de nommage existante : 4 classes
`Test<Concept>` (`TestComponentClamping`, `TestComponentMonotonicity`,
`TestCompositeAndWeights`, `TestEdgeCases`). Pour cet audit :
- **Étendre une classe existante** si scénario s'inscrit dans le
  concept (e.g. `TestEdgeCases::test_volume_score_zero_when_volume_avg_zero`).
- **Créer une nouvelle classe `Test<Concept>AuditN3`** si scénario
  isolé sur un helper privé (e.g. `TestLinearClampDefensiveAuditN3`
  pour les branches `high <= low` / `worst <= best`).

### Étape 4.5 — Implémentation tests Bucket B + C

Sous **réserve d'accord Jean-Yves** sur §8, écrire dans
`tests/strategy/test_score.py`. Conventions :
- Nom : `test_<scénario_symbolique>` à l'intérieur d'une classe.
- Fixtures : DataFrame in-memory + `StrategyConfig` réel
  (probablement déjà fourni via conftest comme dans tests filters).
- Si test sollicite directement un helper privé, l'importer en haut
  du test file.
- **Aucune modification de `src/trader_bot/strategy/score.py`**
  (interdit §13).

### Étape 4.6 — Validation finale

Re-run §3. Consigner dans **§10**.

---

## 5. Mesure baseline (Étape 4.1)

### 5.0 Acquittements pre-code review #4-bis

- Source `score.py` = **249 lignes** ✅ (conforme brief §2).
- Tests `test_score.py` = **10 tests collectés** via `pytest --collect-only -q` (vs « 4 classes / 8 méthodes » brief §2 — 8 `def test_*` + 2 expansions parametrize sur `test_invalid_weights_raise` et `test_default_weights_sum_to_one` parametrize implicite ; voir §5.1).
- HEAD pré-audit : `cbf08f1` (commit Strategist du brief).
- Tooling : `pytest-cov` 7.1.0 + `coverage` 7.13.5, conforme.

### 5.1 Écart brief↔code signalé (engagement #4-bis, application DEC-002)

Brief §2 dit « 4 classes / 8 méthodes top-level visibles via grep ». Count
effectif `pytest --collect-only -q` = **10 tests collectés** : 8 méthodes
`def test_*` + parametrize × 3 motifs sur `test_invalid_weights_raise` (au
lieu de 1 méthode = 3 collectés) — total 8 - 1 + 3 = 10. Match attendu pour
la convention de comptage DEC-002. Aucun écart matériel / métier.

### 5.2 Sortie brute baseline

```
collected 10 items
tests\strategy\test_score.py ..........                                  [100%]

Name                                  Stmts   Miss Branch BrPart  Cover   Missing
--------------------------------------------------------------------------------
src\trader_bot\strategy\score.py        93      8     26      5  89.1%   143-149, 160, 204, 218, 220
============================= 10 passed in 1.26s ==============================
```

### 5.3 Synthèse baseline

- Statement coverage : **91.4 %** (85 / 93 stmt couverts)
- Branch + Stmt combiné : **89.1 %** (≡ probe IDEA-020)
- Stmt manquants : **8 / 93**
- Branches partielles (BrPart) : **5 / 26**

Lignes IF partielles (extraites du HTML `class="par"`) : 139, 159, 203, 217,
219 — appariement 1↔1 entre chaque IF partiel et le corps de la branche non
prise (l. 143-149, 160, 204, 218, 220).

---

---

## 6. Cartographie branches manquantes (Étape 4.2)

| Ligne(s) | Fonction | Sous-zone | Description courte de la branche |
|---|---|---|---|
| 143-149 | `compute_score` | tightness else (sufficient history) | Else branch de `if len(bb_widths) < ind.bb_width_lookback_weeks:` ⇒ calcul BB-width percentile rank et tightness = `1 - rank`. Reachable quand bb_widths ≥ 60 entries (= weekly avec ≥ ~80 bars valides post-dropna). |
| 160 | `compute_score` | mm_align truncated daily | Body de `if len(last_5_daily) < 5:` ⇒ `micro_range_pct = mm_ceiling`. Reachable quand `daily.loc[index <= breakout_date]` < 5 bars. |
| 204 | `_linear_clamp` | degenerate config | Body de `if high <= low: return 0.0` — branche défensive contre config dégénérée. |
| 218 | `_inverse_linear_clamp` | degenerate config | Body de `if worst <= best: return 0.0` — branche défensive contre config dégénérée. |
| 220 | `_inverse_linear_clamp` | value ≤ best (out-of-range bas) | Body de `if value <= best: return 1.0` — chemin optimal (mm_align micro_range = 0 OU r_quality r_pct ≤ d3.min_pct). |

---

---

## 7. Classification par bucket (Étape 4.3)

| Ligne(s) | Bucket | Justification | Action prévue |
|---|---|---|---|
| 143-149 | **B** | Chemin sufficient-history (bb_widths ≥ 60). Réalisable trivialement avec un weekly de 100+ bars (les fixtures existantes plafonnent à 80 et la troncature `weekly.loc[index <= breakout_date]` réduit encore le compte effectif). Engagement #2 : exercer le côté False de `len < lookback_weeks`. | Test Bucket B — voir §8 (B-1). |
| 160 | **B** | Chemin truncated-daily (< 5 bars). Réalisable trivialement avec un daily de 4 bars. | Test Bucket B — voir §8 (B-2). |
| 204 | **C** | Guard défensif `_linear_clamp` config dégénérée (`high <= low`). Testable directement via appel privé au helper avec args `(value, low=10, high=5)`. Convention déjà admise (cf. audits précédents — `_scalar_to_json`, `_extract_actions`, `_normalise_yf_frame`). Engagement #2 : exercer la branche défensive du helper. | Test Bucket C — voir §8 (C-1). |
| 218 | **C** | Symétrique `_inverse_linear_clamp` config dégénérée (`worst <= best`). Test direct comme C-1. | Test Bucket C — voir §8 (C-2). |
| 220 | **B** | Chemin optimal `_inverse_linear_clamp` (`value <= best`). Réalisable via `compute_score` avec `r_quality` où `r_pct <= d3.min_pct=0.02` (stop très près de l'entrée), OU via appel direct au helper. Engagement #2 : exercer 4 branches du helper symétrique à `_linear_clamp`. | Test Bucket B — voir §8 (B-3). |

### Récap

- **Bucket A : 0 entrée** ✅ — aucune branche n'est inatteignable contractuellement avec un signal de bug latent. Lecture ligne par ligne du source ne révèle aucune comparaison inversée, aucun fallback inversé, aucune divergence docstring↔corps. Le composite clamping `max(0.0, min(1.0, composite))` (l. 176) est défensif mais reste exécuté à chaque appel — il n'apparaît pas dans le `term-missing` (donc déjà couvert par les tests existants). **PAS de STOP escalation déclenchée**.
- **Bucket B : 3 entrées logiques** (lignes 143-149, 160, 220) ⇒ **3 tests** à ajouter §8.
- **Bucket C : 2 entrées logiques** (lignes 204, 218 — `_linear_clamp` / `_inverse_linear_clamp` defensives via appels directs aux helpers privés) ⇒ **2 tests** à ajouter §8.
- **Bucket D : 0 entrée** — aucun guard doublement protégé par invariant amont strict. Les 5 entrées manquantes sont toutes réalisables via fixtures synthétiques ou appels directs aux helpers.

### Engagement #2 — couverture explicite des branches du helper

Brief §14 #2 demande d'exercer les 4 branches de `_linear_clamp` et 4 de
`_inverse_linear_clamp`, et les 3 raises de `_normalise_weights` :

| Helper | Branche | Couverture après audit |
|---|---|---|
| `_linear_clamp` | `high <= low` (l. 203 True) | C-1 ✅ |
| `_linear_clamp` | `value <= low` (l. 205 True) | Déjà couvert (existing tests, momentum/volume bas) |
| `_linear_clamp` | `value >= high` (l. 207 True) | Déjà couvert (existing tests, momentum/volume haut) |
| `_linear_clamp` | linéaire (l. 209) | Déjà couvert (existing TestComponentMonotonicity) |
| `_inverse_linear_clamp` | `worst <= best` (l. 217 True) | C-2 ✅ |
| `_inverse_linear_clamp` | `value <= best` (l. 219 True) | B-3 ✅ |
| `_inverse_linear_clamp` | `value >= worst` (l. 221 True) | Déjà couvert (existing tests, r_quality avec r_pct >= d3.max_pct, mm_align) |
| `_inverse_linear_clamp` | linéaire (l. 223) | Déjà couvert |
| `_normalise_weights` | keys invalid (l. 229-234) | Déjà couvert (`test_invalid_weights_raise[bad_weights0]`) |
| `_normalise_weights` | négatifs (l. 235-237) | Déjà couvert (`test_invalid_weights_raise[bad_weights1]`) |
| `_normalise_weights` | sum ≤ 0 (l. 239-241) | Déjà couvert (`test_invalid_weights_raise[bad_weights2]`) |

Les 3 raises de `_normalise_weights` sont **déjà** couverts par
`test_invalid_weights_raise` parametrize (3 motifs) — engagement #2 satisfait
par les tests existants pour cet helper.

### Justification §7-D (plateau résiduel défensif)

**Aucune entrée Bucket D** — `score.py` est un module pure-compute sans chaîne
d'appels externe stricte ; tous les guards défensifs sont soit testables
directement (Bucket C), soit réalisables via fixtures synthétiques (Bucket B).

Plateau résiduel théorique combiné = **0 stmt + 0 BrPart manquants** ⇒
**100 %** atteignable post-audit (ou très proche, à validation §10).

---

---

## 8. Plan d'action Bucket B + C (Étape 4.4)

> Engagement #1 — descriptions **symboliques** uniquement à ce stade.
> DataFrame in-memory uniquement, fixtures `_build_realistic_inputs` /
> `_pivot` factories existantes du test file. Imports privés
> `_linear_clamp` / `_inverse_linear_clamp` ajoutés (DEC-004 import order).

### 8.1 Convention de nommage

Tests existants : 4 classes `Test<Concept>` (ComponentClamping,
ComponentMonotonicity, CompositeAndWeights, EdgeCases) + helpers top-level.

- B-1 (sufficient history tightness) → étendre `TestEdgeCases` (au-delà des
  cas insufficient déjà couverts) OU créer `TestSufficientHistoryAuditN3`.
  Choix : nouvelle classe `TestSufficientHistoryAuditN3` pour clarté.
- B-2 (truncated daily mm_align) → nouvelle classe
  `TestSufficientHistoryAuditN3` (même thème edge-case sur la 5-bar window).
- B-3 (value ≤ best inverse) → étendre `TestComponentMonotonicity` (chemin
  optimal du clamp) OU classe dédiée. Choix : tests top-level direct sur le
  helper privé pour isolation maximale.
- C-1, C-2 (helpers degenerate config) → tests top-level direct sur les
  helpers privés (convention déjà admise dans les audits précédents).

### 8.2 Tests Bucket B

| ID | Test name | Branche ciblée | Fixture symbolique | Assertion |
|---|---|---|---|---|
| B-1 | `TestSufficientHistoryAuditN3.test_tightness_else_path_with_long_weekly_history` | l. 143-149 (sufficient bb_widths) | `_build_realistic_inputs(weekly_n=100)` ; breakout_date positionné en fin de série pour que `weekly_close` ait ≥ ~80 bars (post `len <= breakout_date`) ⇒ ≥ 60 valid bb_widths. | `score.tightness > 0.0` ET `score.details["bb_width_percentile_rank"] is not None`. |
| B-2 | `TestSufficientHistoryAuditN3.test_mm_align_uses_ceiling_when_daily_truncated_below_5` | l. 159-160 (truncated daily) | `_build_realistic_inputs(daily_n=30)` pour calculer levels via compute_trade_levels (qui a besoin ≥ 21 bars). Puis `compute_score` appelé avec `daily_short = daily_full.iloc[-4:]` et `breakout_date = daily_short.index[-1]`. | `score.details["micro_range_pct"] == mm_ceiling` ET `score.mm_align == 0.0` (car `_inverse_linear_clamp(mm_ceiling, 0, mm_ceiling)` ⇒ value ≥ worst → 0.0). |
| B-3 | `test_inverse_linear_clamp_value_at_or_below_best_returns_one` (top-level) | l. 219-220 (value ≤ best) | Appel direct `_inverse_linear_clamp(value=0.01, best=0.02, worst=0.08)`. | `result == 1.0`. |

### 8.3 Tests Bucket C

| ID | Test name | Branche ciblée | Fixture symbolique | Assertion |
|---|---|---|---|---|
| C-1 | `test_linear_clamp_returns_zero_when_high_le_low` (top-level) | l. 203-204 (degenerate config) | Appel direct `_linear_clamp(value=0.5, low=10.0, high=5.0)`. | `result == 0.0`. |
| C-2 | `test_inverse_linear_clamp_returns_zero_when_worst_le_best` (top-level) | l. 217-218 (degenerate config) | Appel direct `_inverse_linear_clamp(value=0.5, best=10.0, worst=5.0)`. | `result == 0.0`. |

### 8.4 Engagements vérifiés sur le plan

- **#1 symbolique** : 0 ticker / date / valeur numérique inventés hors fixtures `_build_realistic_inputs` + factories existantes ; helpers privés appelés avec valeurs synthétiques minimalistes (5, 10, 0.01, 0.02, 0.08) qui ne représentent aucun ticker/date.
- **#2 anti-monotonicité** : 4 branches `_linear_clamp` + 4 branches `_inverse_linear_clamp` couvertes intégralement (cf. §7 récap). 3 raises `_normalise_weights` déjà couverts par tests existants.
- **#3 types exhaustifs** : aucun Optional sous-spécifié dans les nouveaux paths.
- **#4-bis cohérence brief↔code** : 0 écart matériel signalé §5.1 (count tests = 10 = 8 def + 2 parametrize, conforme convention DEC-002). 0 divergence métier.

---

---

## 9. Signaux Bucket A — STOP escalation

> **N/A — aucun Bucket A identifié à l'Étape 4.3.**

Lecture ligne par ligne du source `score.py` (249 l.) effectuée sans détection
des symptômes typiques :

- ❌ Aucune comparaison inversée détectée. Les helpers `_linear_clamp` et
  `_inverse_linear_clamp` sont symétriques par construction (l. 201-209 vs
  l. 212-223), avec sémantique inverse documentée.
- ❌ Aucun fallback retournant un default contradictoire avec la docstring.
  Les fallbacks à `0.0` (insufficient history) et à `mm_ceiling` (truncated
  micro-base) sont alignés avec la docstring du module qui décrit la stratégie
  de dégradation gracieuse.
- ❌ Aucun oubli de `bool(...)` pertinent.
- ❌ Aucune incohérence entre les docstrings (5 composantes, weighted mean
  composite, weights re-normalisation) et le corps du code.
- ❌ Aucune branche structurellement inatteignable contractuellement avec
  symptôme de bug — Bucket D = 0 (aucun guard doublement protégé identifié).

Étapes 4.4 / 4.5 / 4.6 poursuivies normalement.

---

---

## 10. Validation finale (Étape 4.6)

### 10.1 Coverage post-audit (score.py ciblé)

```
collected 15 items
tests\strategy\test_score.py ...............                             [100%]

Name                                  Stmts   Miss Branch BrPart  Cover   Missing
--------------------------------------------------------------------------------
src\trader_bot\strategy\score.py        93      0     26      0 100.0%
============================= 15 passed in 0.10s ==============================
```

### 10.2 Cumul Phase 3b post-audit

```
TOTAL                                           2499     56    650     37  97.0%
============================ 577 passed in 10.89s =============================
```

(Suite complète `tests/` — 577 tests, +5 nouveaux pour cet audit, 0 régression.)

### 10.3 Synthèse

- Statement coverage final score.py : **100.0 %** (93 / 93 stmt couverts)
- Branch coverage final score.py : **100.0 %** (26 / 26 branches couvertes)
- Statement + branch combiné : **100.0 %** (vs baseline 89.1 % ⇒ **+10.9 pp**)
- Suite : **15 passed / 0 failed / 15 total** sur `tests/strategy/test_score.py`
- Suite cumulée : **577 passed** (était 572 — +5 tests audit, 0 régression)
- Lint : **`ruff check` All checks passed**
- Cumul Phase 3b : **97.0 %** (vs 96.6 % post-providers audit ⇒ **+0.4 pp**)
- **Cible 90 % atteinte : OUI** ✅ (100.0 % >> 90 %)
- **Plateau résiduel justifié Bucket D : 0 entrée** — coverage max théorique atteint exactement à 100.0 %.
- **Engagement #6 acquitté : OUI** — ce rapport tient lieu de coverage report par fichier.

### 10.4 Mapping branches manquantes baseline → résolution

| Ligne baseline | Bucket | Résolu par | État final |
|---|---|---|---|
| 143-149 | B | `TestSufficientHistoryAuditN3.test_tightness_else_path_with_long_weekly_history` | ✅ couvert |
| 160 | B | `TestSufficientHistoryAuditN3.test_mm_align_uses_ceiling_when_daily_truncated_below_5` | ✅ couvert |
| 204 | C | `test_linear_clamp_returns_zero_when_high_le_low` (top-level) | ✅ couvert |
| 218 | C | `test_inverse_linear_clamp_returns_zero_when_worst_le_best` (top-level) | ✅ couvert |
| 220 | B | `test_inverse_linear_clamp_value_at_or_below_best_returns_one` (top-level) | ✅ couvert |

### 10.5 Note méta — premier module 100 %

`score.py` est **le premier module Phase 3b à atteindre 100.0 % coverage**
(stmt + branch combiné) après audit N+3. Cumul Phase 3b atteint 97.0 %, ce
qui constitue le record post-modularisation. Tous les helpers privés
(`_linear_clamp`, `_inverse_linear_clamp`, `_normalise_weights`) sont
intégralement testés ; les 4 branches `_linear_clamp` et 4 branches
`_inverse_linear_clamp` sont exercées (engagement #2 strict).

---

---

## 11. Zones structurellement candidates (orientation, non normatif)

> **Orientation Strategist** — pas une liste exhaustive. Engagement
> #1 : la lecture brute `--cov-report=term-missing` reste l'autorité.
>
> ⚠️ **Cohérence #4-bis (DEC-002)** : zones structurelles **sans
> attribution de couverture présumée**.

### 11.1 `compute_score` — guards par composante (l. 115-167)

- **momentum** :
  - `if len(weekly_close) < 27: gain_26w = 0.0` (l. 117-118).
    Candidat Bucket B/C (testable via weekly tronqué).
  - `gain_26w = (last/prior) - 1 if prior > 0 else 0.0` (l. 122).
    Branche `prior <= 0` candidat Bucket D (invariant prix > 0
    OHLCV) ou Bucket C selon la couverture existante.
- **volume** :
  - `if len(sub_daily) < 21: vol_ratio = 0.0` (l. 127-128).
    Candidat Bucket B/C.
  - `vol_ratio = ... if vol_avg > 0 else 0.0` (l. 133).
    Branche `vol_avg <= 0` candidat Bucket D (invariant volume > 0)
    ou Bucket C.
- **tightness** :
  - `if len(bb_widths) < lookback_weeks: tightness = 0.0,
    bb_width_percentile_rank = None` (l. 139-141). Candidat
    Bucket B/C (probable couvert par `test_insufficient_history…`).
- **mm_align** :
  - `if len(last_5_daily) < 5: micro_range_pct = mm_ceiling`
    (l. 159-160). Candidat Bucket B/C.
  - `micro_range_pct = ... if mean_price_5d > 0 else mm_ceiling`
    (l. 164-166). Branche `mean_price_5d <= 0` candidat Bucket D.

### 11.2 Composite clamping (l. 176)

- `composite = max(0.0, min(1.0, composite))` — défensif. Un test
  pourrait montrer que cette ligne ne change jamais la valeur
  (composantes ∈ [0, 1] et weights normalisés ⇒ composite ∈ [0, 1]
  par construction). Bucket D si invariant garanti par les helpers,
  Bucket C sinon.

### 11.3 `_linear_clamp` (l. 201-209)

4 branches :
- `if high <= low: return 0.0` (l. 203-204) — défensive contre
  config dégénérée. Candidat Bucket C/D selon usage du helper en
  pratique (les ceilings YAML garantissent `high > low`).
- `if value <= low: return 0.0` (l. 205-206). Candidat Bucket B
  (chemin out-of-range bas).
- `if value >= high: return 1.0` (l. 207-208). Candidat Bucket B
  (chemin out-of-range haut).
- Calcul linéaire final (l. 209). Candidat Bucket B (chemin in-range).

### 11.4 `_inverse_linear_clamp` (l. 212-223)

4 branches symétriques :
- `if worst <= best: return 0.0` (l. 217-218) — défensif. Idem
  `_linear_clamp`.
- `if value <= best: return 1.0` (l. 219-220).
- `if value >= worst: return 0.0` (l. 221-222).
- Calcul linéaire final (l. 223).

### 11.5 `_normalise_weights` (l. 226-242)

3 raises :
- `if set(weights.keys()) != expected_keys: raise` (l. 229-234).
  Probable couvert par `test_invalid_weights_raise`.
- `if any(w < 0 ...): raise` (l. 235-237). Couvert ?
- `if total <= 0: raise` (l. 239-241). Edge case (tous les
  weights = 0). Couvert ?

3 sous-cas à exercer pour conformité engagement #2 (les 3 raises
sont mutuellement exclusifs en termes de pré-condition violée, mais
chacun doit être atteint au moins une fois).

### 11.6 Points d'attention #4-bis

- 4 classes existantes `Test<Concept>` — respecter ou justifier
  dérogation §8.
- StrategyConfig vraisemblablement fourni via conftest pytest. Si
  pas le cas, utiliser `StrategyConfig.model_copy(update=...)` à
  partir d'une instance baseline (cf. pattern observé dans
  `audit_trade_log.md` Bucket B-8).
- Pivot et TradeLevels : objets de domaine fournis par les tests
  existants — probablement via factories ; ne pas les inventer.
- ⚠️ Cette section est purement exploratoire.

---

## 12. Livrable attendu de l'agent Trader

À l'issue de l'audit, dans cet ordre :

1. Ce fichier `docs/audits/audit_score.md` complété sections §5 à
   §10 (et §9 si Bucket A).
2. Si Étape 4.5 effectuée : commit séparé sur
   `tests/strategy/test_score.py` avec message
   `test(score): cover bucket B+C branches — audit N+3`.
   Ne pas modifier `src/trader_bot/strategy/score.py` (interdit §13).
3. Append message court dans `bridge/inbox-strategist.md` pointant
   vers le rapport, indiquant verdict : `ACCEPTANCE READY` /
   `WORK REQUIRED` / `BLOQUÉ`.
4. Hash du commit produit (s'il y a lieu) reporté.
5. État working tree final propre.

---

## 13. Interdits stricts

- ❌ Modifier `src/trader_bot/strategy/score.py` (logique métier
  protégée, signal Bucket A → STOP escalation).
- ❌ Modifier `src/trader_bot/strategy/levels.py` ni
  `src/trader_bot/strategy/types.py` (importés pour `TradeLevels` /
  `Pivot`, hors scope).
- ❌ Modifier `src/trader_bot/data/indicators.py` (importé pour
  `bollinger_bands`, hors scope).
- ❌ Modifier `src/trader_bot/strategy/config.py` (importé pour
  `StrategyConfig`, hors scope).
- ❌ Modifier `configs/strategy_shl_us_v1.1.yaml` (paramètres
  verrouillés, en particulier `score:`, `filter_b_pattern:`,
  `filter_d_exclusions:`, `indicators:`).
- ❌ Modifier `DEFAULT_WEIGHTS` constante module-level. Pour les
  tests qui ont besoin d'autres weights : passer un dict via
  l'argument `weights=` de `compute_score`.
- ❌ Inventer un cas-test ne reposant pas sur fixtures existantes
  ou DataFrame symbolique compact (engagement #1).
- ❌ Reclasser un Bucket A en Bucket B/C/D pour "débloquer" l'audit.
- ❌ Skip / xfail / pragma `no cover` sans justification écrite §7
  acceptée par Strategist en review #4-bis.
- ❌ Utiliser la commande coverage `--cov=src/trader_bot/...` ou
  dottée (cf. **DEC-001**, forme imposée `--cov=src`).
- ❌ Utiliser `×` U+00D7 dans docstrings/commentaires (cf. **DEC-003**).
- ❌ I001 import order — respecter stdlib → third-party → local
  (cf. **DEC-004**).
- ❌ `git push` sans validation Jean-Yves (réservée Strategist
  terminal local — GF-1).
- ❌ Toute opération destructive Git (cf. **GF-1**).

---

## 14. Engagements applicables

- **#1** Briefs symboliques — pas d'invention de fixtures.
- **#2** Anti-monotonicité —
  - `_linear_clamp` 4 branches → exercer les 4 (out-of-range bas,
    out-of-range haut, in-range, défensive `high <= low`).
  - `_inverse_linear_clamp` symétrique.
  - `_normalise_weights` 3 raises mutuellement exclusifs → exercer
    les 3.
  - Composantes `compute_score` avec sub-conditions `prior > 0`,
    `vol_avg > 0`, `mean_price > 0` : exercer les deux côtés si
    réalisable, sinon classer Bucket D avec invariant amont.
- **#3** Types exhaustifs — `weights: dict[str, float] | None` ;
  les raises de `_normalise_weights` testent la complétude des keys.
- **#4** Cohérence interne du brief — relue avant exécution.
- **#4-bis** Cohérence brief↔code — tout écart signalé en début de
  rapport. **Application DEC-002** : ce brief n'attribue pas de
  couverture présumée.
- **#6** Coverage report par fichier au handoff — ce rapport remplit
  l'engagement #6 pour `score.py`.

---

## 15. Verdict final

```
=== Audit score.py — verdict session N+3 ===
Coverage initial : 89.1 % (probe IDEA-020 du 4 mai 2026)
Coverage final   : 100.0 % (statement + branch combiné — premier module 100 %)
Buckets : A=0 B=3 C=2 D=0
Tests ajoutés    : 5 (Bucket B=3 sufficient-history / mm_ceiling / value≤best,
                  Bucket C=2 helper degenerate config)
Cible 90 %       : ATTEINTE LARGEMENT (100.0 % >> 90 %)
Plateau résiduel : 0 % (aucune entrée Bucket D — coverage max atteint)
Engagement #6    : OK (rapport coverage par fichier, plateau résiduel = 0)
Suite            : 577 passed / 0 failed / 0 régression
Lint             : ruff All checks passed
Verdict          : ACCEPTANCE READY
```

### Notes complémentaires

- **Bucket A = 0** ⇒ aucune escalation, audit terminé en autonomie.
- **Bucket D = 0** — premier audit de la session sans plateau résiduel défensif. `score.py` est pure-compute sans chaîne d'appels externe stricte ⇒ tous les guards défensifs sont testables directement (Bucket C) ou réalisables via fixtures synthétiques (Bucket B).
- **Engagement #4-bis** : 0 écart matériel (count tests = 10 = 8 def + 2 parametrize, conforme convention DEC-002). 0 divergence métier.
- **Engagement #1** : 0 ticker / date / valeur numérique inventés hors fixtures `_build_realistic_inputs` + factories existantes ; helpers privés appelés avec valeurs synthétiques minimalistes (5, 10, 0.01, 0.02, 0.08).
- **Engagement #2** : 4 branches de `_linear_clamp` + 4 branches de `_inverse_linear_clamp` couvertes intégralement après audit. 3 raises de `_normalise_weights` déjà couverts par `test_invalid_weights_raise` parametrize.
- **DEC-001 / DEC-002 / DEC-003 / DEC-004** acquittés : `--cov=src` exclusivement, count via `pytest --collect-only -q`, pas de `×` U+00D7, import order stdlib → third-party → local respecté.
- **Cumul Phase 3b** : 96.6 % → **97.0 %** (+0.4 pp) — record post-modularisation.

---

*Brief audit `score.py` rédigé par Claude Strategist, session N+3,
10 mai 2026. Discipline non-overlap : Trader exécute, Strategist
attend en stand-by jusqu'à append `bridge/inbox-strategist.md`.*
