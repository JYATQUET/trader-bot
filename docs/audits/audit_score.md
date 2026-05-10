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

## 5. Mesure baseline (à remplir Étape 4.1)

> *À remplir par l'agent Trader. Coller la sortie brute
> `--cov-report=term-missing` filtrée sur `score.py`.*

```
<sortie pytest --cov à coller>
```

Synthèse :
- Statement coverage : __ %
- Branch coverage : __ %
- Stmt couverts : __ / __
- Branch couverts : __ / __

Acquittements pre-code review #4-bis (avant audit) :
- Source `score.py` = __ lignes (attendu 249) ✅/❌
- Tests `test_score.py` = __ tests collectés via
  `pytest --collect-only -q` ✅/❌
- HEAD pré-audit : `<hash>`

### Écart brief↔code signalé (engagement #4-bis, si applicable)

> Section à remplir si écart procédural ou divergence de forme.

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

### Justification §7-D (plateau résiduel défensif, si Bucket D > 0)

| Ligne | Invariant amont qui rend la branche inatteignable en pipeline |
|---|---|
| | |

---

## 8. Plan d'action Bucket B + C (à remplir Étape 4.4)

> Engagement #1 — descriptions **symboliques** uniquement à ce stade.

| ID test (proposé) | Classe / fonction | Branche ciblée | Fixture symbolique | Assertion |
|---|---|---|---|---|
| | | | | |

---

## 9. Signaux Bucket A — STOP escalation (si applicable)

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

## 15. Format du verdict final (template)

```
=== Audit score.py — verdict session N+3 ===
Coverage initial : 89.1 % (probe IDEA-020)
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

*Brief audit `score.py` rédigé par Claude Strategist, session N+3,
10 mai 2026. Discipline non-overlap : Trader exécute, Strategist
attend en stand-by jusqu'à append `bridge/inbox-strategist.md`.*
