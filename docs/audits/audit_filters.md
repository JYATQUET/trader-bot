# Audit coverage — `src/trader_bot/strategy/filters.py`

> **Brief Strategist → Trader, session Phase 3b N+3, 10 mai 2026.**
> Module priorité 1 : cœur stratégique sélection candidats SHL-US v1.1
> (FILTRES A / B / C / D et leurs sous-critères).
> Coverage de référence (probe IDEA-020, 4 mai 2026) : **84.3 %** (statement + branch).
> Cible : **≥ 90 %** OU plateau résiduel intégralement classé Bucket D justifié.

---

## 1. Contexte

Premier des 6 audits coverage de la session N+3. La probe IDEA-020 a
révélé `filters.py` à 84.3 % et l'a identifié comme le module le plus
en retrait des 5 modules production sous-cible (la découverte
`utils/logging.py` 46.7 % a été ajoutée au scope post-probe, séparément
priorité 4).

Audit méthodique exigé : on ne corrige pas la lacune en ajoutant des
tests aveuglément. On classe d'abord chaque branche manquante dans un
des 4 buckets, puis on agit selon le bucket. Le but est autant de
**garantir 90 %** que de **valider que la logique métier est saine**
(repérer un éventuel bug latent qui aurait échappé aux modules 1-10).

---

## 2. Pre-flight 4 checks

À faire en début de session Trader, avant toute commande pytest :

1. `git branch --show-current` → attendu `main`
2. `git status --short` → attendu working tree clean (sauf untracked
   `docs/probes/migration_github_push.md` toléré)
3. `git rev-parse HEAD` → attendu `82d0669…` (commit Étape 8 N+2)
   ou plus récent si Strategist a déjà committé ce brief (voir §11).
4. Présence du fichier source : `src/trader_bot/strategy/filters.py`
   (679 lignes attendues), tests : `tests/strategy/test_filters.py`
   (~25 tests).

Si déviation sur un check : **STOP escalation** (ne pas continuer).

---

## 3. Pré-requis tooling

`pytest-cov` est **opérationnel sur la stack courante** depuis la
clôture **IDEA-020** (4 mai 2026, probe non-reproductible). Stack
validée : Python 3.12.3 / Windows 11 / `pytest-cov` 7.1.0 / `coverage`
7.13.5 / `numpy` 2.4.4. Workflow standard documenté dans
`docs/coverage_tooling_setup.md`.

Si l'environnement réagit différemment (erreur d'import numpy,
`sys.gettrace()` warning, hang) : **STOP escalation** — ne pas tenter
WSL2 / Docker / Slipcover en autonomie. Documenter le symptôme dans le
rapport et alerter Jean-Yves.

Commandes attendues :

```bash
# Suite ciblée + coverage statement+branch + lignes manquantes
pytest --cov=src/trader_bot/strategy/filters --cov-branch \
       --cov-report=term-missing tests/strategy/test_filters.py

# Optionnel : rapport HTML local pour navigation interactive
pytest --cov=src/trader_bot/strategy/filters --cov-branch \
       --cov-report=html:.coverage_html_filters \
       tests/strategy/test_filters.py
```

`.coverage` et `.coverage_html_filters/` sont gitignored — ne PAS les
committer (cf. **GF-6**).

---

## 4. Méthodologie en 6 étapes

À exécuter linéairement. Chaque étape produit un livrable consigné dans
ce même fichier (sections §5 à §10 ci-dessous).

### Étape 4.1 — Mesure baseline

Exécuter la commande coverage §3. Consigner dans **§5** :
- Statement coverage % observé
- Branch coverage % observé
- Total stmt/branch couverts vs. total
- Liste **brute** des lignes/branches manquantes telles que rapportées
  par `--cov-report=term-missing` (copier-coller, ne pas paraphraser).

### Étape 4.2 — Cartographie des branches manquantes

Pour chaque ligne / branche manquante, identifier la fonction et la
sous-zone logique (sous-critère filtre A1/A2/A3/A4, B1/B2/B3/B4,
C1/C2/C3/C4, D1/D2/D3/D4/D5/D6, ou helper privé `_xxx`).

Consigner dans **§6** sous forme de tableau :

| Ligne(s) | Fonction | Sous-zone | Description courte de la branche |

### Étape 4.3 — Classification par bucket

Pour chaque branche manquante, choisir UN bucket parmi :

- **Bucket A — bug latent** : la branche est inatteignable mais elle
  *devrait* l'être au vu du contrat documenté ; OU la branche couvre
  un cas symptomatique d'un bug logique (e.g. comparaison inversée,
  fallback qui retourne `True` là où l'invariant attend `False`,
  oubli de `bool(...)`, etc.). **STOP escalation immédiate** dès le
  premier signal Bucket A : ne pas tenter de corriger, ne pas écrire
  de test, ne pas continuer le bucket-walk. Documenter dans **§9** et
  attendre arbitrage Jean-Yves + Strategist.
- **Bucket B — test manquant chemin réalisable** : la branche est
  réalisable avec un fixture pandas plausible (DataFrame OHLCV / poids
  d'indices / pivot mock) compatible des conventions établies, et
  l'auteur des tests existants n'a pas couvert ce chemin par
  oubli/temps. À ajouter par l'agent Trader.
- **Bucket C — défensive testable** : guard défensif (NaN, dtype,
  longueur, division par zéro, exception remontée du détecteur de
  pivot, etc.) dont le déclenchement EST testable via un fixture
  artificiel mais sain. À tester par l'agent Trader.
- **Bucket D — défensive non testable raisonnablement** : guard pour
  un état que les invariants amont garantissent impossible (e.g.
  index vide alors que le caller construit toujours un index daté
  monotone, type `float` alors que pydantic v2 valide en amont).
  Justifier dans **§7** ; si justification jugée acceptable par
  Strategist en review #4-bis, elle reste découverte mais ne bloque
  pas l'acceptance.

Consigner dans **§7** sous forme de tableau :

| Ligne(s) | Bucket | Justification (1 ligne) | Action prévue |

### Étape 4.4 — Plan d'action Bucket B + C

Pour chaque entrée Bucket B et C, lister dans **§8** les tests à
ajouter (nom de test descriptif, fixture pandas symbolique de
référence, sous-critère ciblé, branche déclenchée, assertion
attendue). Engagement #1 : description **symbolique** uniquement. Ne
pas inventer de tickers, dates, valeurs numériques précises tant que
Jean-Yves n'a pas validé le plan d'action. La construction effective
des fixtures est l'étape suivante.

### Étape 4.5 — Implémentation tests Bucket B + C

Sous **réserve d'accord Jean-Yves** sur §8, écrire les tests dans
`tests/strategy/test_filters.py`. Conventions :
- Nom : `test_filter_<x>_<sous-critère>_<scénario_symbolique>`
- Fixture : DataFrame OHLCV minimal nécessaire, idéalement réutiliser
  helpers existants du fichier de tests si présents.
- Aucune modification de la logique métier dans `filters.py`. Si une
  branche identifiée comme Bucket B/C s'avère intestable sans
  modification du code source : la reclasser en Bucket D ET signaler
  comme suspect à Strategist (proche du Bucket A).

### Étape 4.6 — Validation finale

Re-run `pytest --cov=src/trader_bot/strategy/filters --cov-branch …`.
Consigner dans **§10** :
- Coverage final statement + branch
- Suite tests : passed / failed / total
- Cible 90 % atteinte ? OUI / NON
- Si NON : plateau résiduel = somme Bucket D, avec coverage théorique
  maximale atteignable (= 1 - lignes_D / lignes_total).
- Acquittement engagement #6 (rapport coverage par module au handoff).

---

## 5. Mesure baseline (à remplir Étape 4.1)

> *À remplir par l'agent Trader. Coller la sortie brute
> `--cov-report=term-missing` ci-dessous.*

```
<sortie pytest --cov à coller>
```

Synthèse :
- Statement coverage : __ %
- Branch coverage : __ %
- Stmt couverts : __ / __
- Branch couverts : __ / __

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

---

## 8. Plan d'action Bucket B + C (à remplir Étape 4.4)

> Engagement #1 — descriptions **symboliques** uniquement à ce stade.

| ID test (proposé) | Sous-critère | Branche ciblée | Fixture symbolique | Assertion |
|---|---|---|---|---|
| | | | | |

---

## 9. Signaux Bucket A — STOP escalation (si applicable)

> Ne remplir que si au moins un Bucket A a été identifié à l'Étape 4.3.
> Dans ce cas, NE PAS continuer Étapes 4.4/4.5/4.6. Documenter ici puis
> attendre arbitrage Jean-Yves + Strategist.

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

Le code de `filters.py` contient plusieurs régions où des branches
défensives sont structurellement présentes et historiquement difficiles
à atteindre par tests "happy-path". Sans préjuger de la sortie
coverage, voici les zones candidates :

- **A3 sans détecteur** (`evaluate_filter_a` branche `if a3_pivot_detector is None`) :
  fail-closed documenté, branche probablement Bucket B/C.
- **B3 détecteur en exception** (`evaluate_filter_b` branche
  `try/except` autour de `pivot_detector(weekly)`) : dégradation
  défensive, candidat Bucket C si fixture mock injectable raise.
- **B4 sans pivot** : branche `if pivot is None` court-circuit B4 —
  candidat Bucket B/C selon la couverture B3 préexistante.
- **Helpers `_evaluate_b1` / `_evaluate_b2`** : guards `if pd.isna(...)`,
  `if len(sub) < 27` / `< bb_width_lookback_weeks + 1` — typiquement
  Bucket C voire D selon les fixtures utilisés.
- **`_evaluate_c4`** : trois embranchements (`distance < 0`,
  `distance ≤ low_pct`, `distance ≤ high_pct` avec sous-condition
  range 2j) — candidat Bucket B si les tests existants ne couvrent
  pas les trois.
- **`_build_breakout_candle` raise** (`ValueError` si `breakout_date`
  pas dans index ou < 21 bars) : Bucket B (raise testable) ou D si
  caller-validated par contrat documenté.
- **`_no_climax_run`** : branches `len(sub) < consecutive_up_weeks + 1`
  (early return True) et `not consecutive_up` — candidat Bucket B/C.
- **`_earnings_clear`** : 4 branches selon `lookup is None` × `cfg.fail_closed_if_unknown`
  + branche `next_earnings is None`. Probable Bucket B (tests
  symétriques à compléter).
- **`_macro_blackout_clear` D6 fail-open** : branche
  `calendar is None or report.status in {"MISSING", "STALE"}`,
  candidat Bucket C (fixture report MISSING/STALE testable).
- **`_pivot_broken_down_recently`** : `pivot is None` early-return,
  `len(sub) < 2` early-return, double-close-below confirmation —
  candidat Bucket B/C.
- **Guards `total_range == 0` / `mean_body_20d == 0`** dans
  `evaluate_filter_c` : candidat Bucket D si invariants OHLCV amont
  empêchent ces cas, sinon Bucket C.

⚠️ **Cette section est purement exploratoire**. La classification
définitive vient de la lecture brute coverage Étape 4.1 + 4.2.

---

## 12. Livrable attendu de l'agent Trader

À l'issue de l'audit, dans cet ordre :

1. Ce fichier `docs/audits/audit_filters.md` complété sections §5 à §10
   (et §9 si Bucket A).
2. Si Étape 4.5 effectuée : commit séparé sur `tests/strategy/test_filters.py`
   avec message `test(filters): cover bucket B+C branches — audit N+3`.
   Ne pas modifier `src/trader_bot/strategy/filters.py` (interdit
   strict, voir §13).
3. Append message court dans `bridge/inbox-strategist.md` pointant vers
   le rapport, indiquant verdict synthétique : `ACCEPTANCE READY`
   (cible atteinte ou plateau D justifié) / `WORK REQUIRED` (Bucket A
   ou bloqueur tooling) / `BLOQUÉ` (signal Bucket A en attente
   d'arbitrage).
4. Hash du commit produit (s'il y a lieu) reporté dans le message.
5. État working tree final propre.

---

## 13. Interdits stricts

- ❌ Modifier `src/trader_bot/strategy/filters.py` (logique métier
  protégée, signal Bucket A → STOP escalation).
- ❌ Modifier `configs/strategy_shl_us_v1.1.yaml` (paramètres
  verrouillés).
- ❌ Inventer un fixture / ticker / cas-test non documenté ailleurs
  (engagement #1).
- ❌ Reclasser un Bucket A en Bucket B/C/D pour "débloquer" l'audit.
- ❌ Skip / xfail / pragma `no cover` sans justification écrite §7
  acceptée par Strategist en review #4-bis.
- ❌ `git push` sans validation Jean-Yves (réservée Strategist
  terminal local — GF-1).
- ❌ Toute opération destructive Git (cf. **GF-1**).

---

## 14. Engagements applicables

- **#1** Briefs symboliques — pas d'invention de fixtures à ce stade.
- **#2** Anti-monotonicité — vérifier que les conditions composées
  AND/OR (e.g. C1 = c1a ∧ c1b ∧ c1c) ne dégénèrent pas en
  sous-condition redondante quand un nouveau test est ajouté.
- **#3** Types exhaustifs — si une branche `Optional[...]` est non
  couverte, vérifier la complétude du type.
- **#4** Cohérence interne du brief — relue avant exécution.
- **#4-bis** Cohérence brief↔code — tout écart entre ce brief et
  l'observation concrète (e.g. nombre de lignes, nom de fonction,
  chemin de coverage) signalé en début de rapport.
- **#6** Coverage report par fichier au handoff — ce rapport remplit
  l'engagement #6 pour `filters.py`.

---

## 15. Format du verdict final (template)

À reporter en §10 et résumer dans le message inbox-strategist :

```
=== Audit filters.py — verdict session N+3 ===
Coverage initial : 84.3 % (probe IDEA-020)
Coverage final   : __ %
Buckets : A=__ B=__ C=__ D=__
Tests ajoutés    : __
Cible 90 %       : ATTEINTE / NON-ATTEINTE
Plateau résiduel : __ % (Bucket D justifié)
Engagement #6    : OK
Verdict          : ACCEPTANCE READY / WORK REQUIRED / BLOQUÉ
```

---

*Brief audit `filters.py` rédigé par Claude Strategist, session N+3,
10 mai 2026. Discipline non-overlap : Trader exécute, Strategist
attend en stand-by jusqu'à append `bridge/inbox-strategist.md`.*
