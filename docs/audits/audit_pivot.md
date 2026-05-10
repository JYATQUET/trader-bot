# Audit coverage — `src/trader_bot/strategy/pivot.py`

> **Brief Strategist → Trader, session Phase 3b N+3, 10 mai 2026.**
> Module priorité 2 : détection horizontale de pivots hebdomadaire,
> cœur stratégie SHL-US v1.1 (FILTER B3 bullish / A3 bearish).
> Coverage de référence (probe IDEA-020, 4 mai 2026) : **87.4 %** (statement + branch).
> Cible : **≥ 90 %** OU plateau résiduel intégralement classé Bucket D justifié.

---

## 1. Contexte

Troisième des 6 audits coverage de la session N+3, après `filters.py`
(DEC-001, ACCEPTANCE READY 97.8 %) et `trade_log.py` (DEC-002,
ACCEPTANCE READY 91.7 %). Le module `pivot.py` est à 87.4 % combiné
stmt+branch — mi-chemin entre les deux audits précédents — et
**critique stratégiquement** : il matérialise la décision verrouillée
**Q-pivot-tf** (détection hebdomadaire seule, cf. `CLAUDE.md`).

Spécificités du module vs `trade_log.py` :

- **Algorithme 4-step** : `_detect_swings` (avec gestion right-edge
  v5 §1) → `_greedy_cluster` (Pass 1 ascending + Pass 2 descending) →
  `_build_candidates` (collapse + filtres structurels) → tri tie-break
  4-clés. Chaque step a ses guards défensifs.
- **5 raises de validation d'entrée** : `min_touches < 1`,
  `0 < max_spread_pct < 1`, `swing_order_k < 1`, `side` invalide,
  `price_col` absent du DataFrame.
- **3 logs branchés** : outlier swing (ratio > 3.0 médiane), divergence
  clustering Pass1↔Pass2 (ordre-dépendant, IDEA-002), stale pivot
  (last touch > 20 weeks).
- **Tie-break v5 §4 4 branches** : `current_close is None` /
  `pivot >= current_close` / `bullish below close` (déjà-cassé) /
  `bearish below close` (intact support — cf. IDEA-006).
- **Branch v5 §1** : status inheritance dans `_collapse_close_in_time`
  (`bucket_status != kept.status` → wrap dans nouveau `_Swing`).
- **Tests existants** : 18 méthodes top-level dans 12 classes
  (case-based : 7 cas-tests réels du design doc + sort-key + input
  validation + tiebreak + déterminisme), avec **fixtures parquet
  réelles** dans `tests/fixtures/pivot/` (AAPL, NVDA, MSFT, TSLA, GSPC).

Méthodologie identique aux audits précédents (6 étapes / 4 buckets).
**Bucket A = STOP escalation immédiate**.

---

## 2. Pre-flight 4 checks

À faire en début de session Trader, avant toute commande pytest :

1. `git branch --show-current` → attendu `main`
2. `git status --short` → attendu working tree clean (sauf untracked
   `docs/probes/migration_github_push.md` toléré)
3. `git rev-parse HEAD` → attendu `<DEC-002 commit hash>` ou plus
   récent si Strategist a déjà committé ce brief.
4. Présence du fichier source : `src/trader_bot/strategy/pivot.py`
   (419 lignes attendues), tests : `tests/strategy/test_pivot.py`
   (18 méthodes `def test_*` réparties dans 12 classes
   `TestCaseN…` / `TestSortKeyAndConfirmedRequirement` /
   `TestInputValidation` / `TestTiebreakWithCurrentClose` /
   `TestDeterminism`). Fixtures parquet : `tests/fixtures/pivot/`
   (8 cas-tests + README).

Si déviation sur un check : **STOP escalation** (ne pas continuer).

---

## 3. Pré-requis tooling

`pytest-cov` opérationnel sur stack courante (Python 3.12.3 / Windows
11 / `pytest-cov` 7.1.0 / `coverage` 7.13.5 / `numpy` 2.4.4) depuis
clôture **IDEA-020** (4 mai 2026).

> ⚠️ **DEC-001 dette procédurale acquittée** — forme imposée
> `--cov=src` + lecture filtrée du rapport. Ne PAS utiliser
> `--cov=src/trader_bot/strategy/pivot` ni la forme dottée
> `--cov=trader_bot.strategy.pivot`.

Commandes attendues :

```bash
pytest --cov=src --cov-branch --cov-report=term-missing \
       tests/strategy/test_pivot.py

# Optionnel HTML
pytest --cov=src --cov-branch \
       --cov-report=html:.coverage_html_pivot \
       tests/strategy/test_pivot.py
```

Filtrer la sortie sur la ligne `src\trader_bot\strategy\pivot.py`.
`.coverage` et `.coverage_html_pivot/` sont gitignored — ne PAS les
committer (cf. **GF-6**).

Si régression IDEA-020 / hang / `ImportError numpy` : **STOP
escalation**.

---

## 4. Méthodologie en 6 étapes

Identique aux audits précédents. Renvois aux briefs `filters.py` /
`trade_log.py` pour la définition complète des Buckets A/B/C/D.

### Étape 4.1 — Mesure baseline

Exécuter §3, consigner dans **§5** : statement %, branch %, total
stmt/branch couverts vs total, sortie brute `--cov-report=term-missing`
copier-coller pour le module audité.

### Étape 4.2 — Cartographie des branches manquantes

Pour chaque ligne / branche manquante, identifier la fonction et la
sous-zone logique. Régions du module :

- API publique : `detect_pivot_horizontal` (validations d'entrée +
  orchestration 4-step + tri tie-break).
- Helpers privés : `_detect_swings`, `_greedy_cluster`,
  `_cluster_membership`, `_build_candidates`, `_collapse_close_in_time`,
  `_tiebreak_distance`.
- Dataclass interne : `_Swing` (frozen+slots).

Consigner dans **§6** :

| Ligne(s) | Fonction | Sous-zone | Description courte de la branche |

### Étape 4.3 — Classification par bucket

Mêmes définitions que briefs précédents. **Bucket A** = bug latent ⇒
STOP escalation. **Bucket B** = test manquant chemin réalisable.
**Bucket C** = défensive testable. **Bucket D** = défensive non
testable raisonnablement (justifier en remontant la chaîne d'appels).

⚠️ **Spécificité `pivot.py`** : plusieurs branches sont **logguées
seulement** (warning/info) sans changer le flux de contrôle —
clustering divergence (l. 140-146), outlier swing (l. 237-244), stale
pivot (l. 319-324). Ces logs sont des points d'observabilité, pas des
guards. Pour la classification :
- Si la branche du `if` qui déclenche le log n'est pas exercée par les
  tests existants → Bucket B (chemin réalisable, ajouter test) ou C
  (défensif `if median_price > 0 and center > 0:`).
- Pas Bucket D sauf invariant amont strict (rare ici car les fixtures
  sont des OHLCV réels avec NaN possibles).

⚠️ **Cohérence brief↔code (engagement #4-bis Strategist post DEC-002)** :
le rapport `audit_trade_log.md` §5.1 a relevé 2 attributions de
couverture incorrectes dans le brief `trade_log.py`. **Pour ce brief,
je n'attribue pas de couverture présumée par test existant.** La
section §11 ci-dessous décrit uniquement les zones structurelles ; la
classification se fait sur la lecture brute coverage Étape 4.1 + 4.2,
pas sur des présomptions.

### Étape 4.4 — Plan d'action Bucket B + C

Lister dans **§8** les tests à ajouter (nom, fixture symbolique,
sous-zone, branche déclenchée, assertion). Engagement #1 :
**symbolique** uniquement.

Spécificités fixtures pivot :
- Tests existants utilisent **parquets réels** dans
  `tests/fixtures/pivot/`. Pour les nouveaux tests, **réutiliser** les
  parquets existants si possible. Si un cas synthétique est requis
  (e.g. clustering divergence Pass1↔Pass2, prix == 0, NaN guard),
  construire un DataFrame in-memory via `pd.DataFrame(...)` + index
  `pd.date_range(..., freq="W-FRI")`.
- Convention de nommage existante : test classes en `TestCaseN…`
  (cas réels) ou `Test<Concept>` (synthétiques). Continuer cette
  convention si nouveaux tests synthétiques (p.ex. `TestClusteringDivergence`,
  `TestOutlierLogging`).

### Étape 4.5 — Implémentation tests Bucket B + C

Sous **réserve d'accord Jean-Yves** sur §8, écrire dans
`tests/strategy/test_pivot.py`. Conventions :
- Nom : `test_<scénario_symbolique>` à l'intérieur d'une classe
  (existant) ou nouvelle classe `Test<Concept>`.
- **Aucune modification de `src/trader_bot/strategy/pivot.py`**.
  Si une branche Bucket B/C s'avère intestable sans modif source :
  reclasser Bucket D ET signaler comme suspect Strategist.
- Si une branche est exercée par un fichier fixture parquet
  spécifique, vérifier que le parquet existe dans
  `tests/fixtures/pivot/` ; ne PAS générer de nouveau parquet sans
  validation Strategist (engagement #1).

### Étape 4.6 — Validation finale

Re-run §3. Consigner dans **§10** : coverage final stmt+branch, suite
passed/failed/total, cible 90 % atteinte ?, plateau résiduel = lignes
Bucket D, engagement #6 acquitté.

---

## 5. Mesure baseline (à remplir Étape 4.1)

> *À remplir par l'agent Trader. Coller la sortie brute
> `--cov-report=term-missing` ci-dessous (filtrée sur la ligne
> `pivot.py`).*

```
<sortie pytest --cov à coller>
```

Synthèse :
- Statement coverage : __ %
- Branch coverage : __ %
- Stmt couverts : __ / __
- Branch couverts : __ / __

Acquittements pre-code review #4-bis (avant audit) :
- Source `pivot.py` = __ lignes (attendu 419) ✅/❌
- Tests `test_pivot.py` = __ tests collectés via pytest (attendu ~18
  méthodes dans 12 classes — vérifier via
  `pytest --collect-only -q tests/strategy/test_pivot.py::`) ✅/❌
- HEAD pré-audit : `<hash>`
- Tooling : `pytest-cov` `<version>` + `coverage` `<version>`

> Note : convention de comptage **count pytest collecté** (DEC-002
> correction procédurale), pas grep `^def test_`.

### Écart brief↔réalité (engagement #4-bis, si applicable)

> Section à remplir si écart procédural ou divergence de forme entre
> ce brief et la mesure observée. Aucune divergence métier acceptée
> sans signalement.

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

| ID test (proposé) | Classe / fonction | Branche ciblée | Fixture symbolique | Assertion |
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
>
> ⚠️ **Cohérence #4-bis (DEC-002 correction procédurale)** : cette
> section décrit des **zones structurelles**, sans attribuer de
> couverture présumée à un test existant. La classification définitive
> vient de la lecture coverage Étape 4.1 + 4.2.

### 11.1 Validations d'entrée `detect_pivot_horizontal` (l. 104-115)

4 raises `ValueError` séquentiels :
- `min_touches < 1` (l. 104-106)
- `not 0 < max_spread_pct < 1` (l. 107-109) — composé : à la fois
  `<= 0` et `>= 1` à exercer (engagement #2 anti-monotonicité).
- `swing_order_k < 1` (l. 110-112)
- `side not in ("bullish", "bearish")` (l. 113-115)

Chacun candidat Bucket B (raise testable trivialement). Vérifier
l'existence de tests dans `TestInputValidation`.

### 11.2 Pré-conditions sur `weekly_ohlcv` (l. 117-129)

- `len(weekly_ohlcv) < lookback_weeks` → return None + log info
  (l. 117-123). Candidat Bucket B/C.
- `price_col not in window.columns` → raise `ValueError` (l. 127-129).
  Candidat Bucket B (raise testable via DataFrame missing 'high' /
  'low').

### 11.3 `_detect_swings` (l. 199-250)

- `left.isna().any()` → continue (l. 202-203). Bucket C
  (testable via OHLCV avec NaN injecté).
- `pd.isna(center_val)` → continue (l. 205-206). Bucket C.
- `not left_ok` → continue (l. 213-214). Probablement déjà couvert.
- `right.isna().any()` → continue (l. 220-221). Bucket C.
- `not right_ok` → continue (l. 227-228). Probablement déjà couvert.
- Right-edge sans full neighbours → status `"tentative_right_edge"`
  (l. 230-232). Couvert vraisemblablement par cas réels (1bis, 2, etc.).
- Outlier guard `if median_price > 0 and center > 0:` (l. 235-244).
  Branche `ratio > OUTLIER_RATIO` → log warning. Candidat Bucket B
  (test avec un swing artificiellement extrême ≥ 3× la médiane).
- Branche `median_price <= 0 or center <= 0` (l. 235 False) :
  candidat Bucket D si invariant OHLCV amont garantit prix > 0,
  sinon Bucket C.

### 11.4 `_greedy_cluster` (l. 256-278)

- `if not swings: return []` (l. 263-264). Candidat Bucket B/D selon
  callers (`_build_candidates` boucle sur `clusters`, mais
  `detect_pivot_horizontal` court-circuite déjà l. 134 si
  `len(swings) < min_touches`).
- `if ref == 0: clusters[-1].append(s); continue` (l. 270-272).
  Branche défensive contre prix nuls. Candidat Bucket D probable
  (invariant prix > 0).

### 11.5 Logs branche divergence clustering Pass1↔Pass2 (l. 140-146)

- `_cluster_membership(asc) != _cluster_membership(desc)` → warning
  (IDEA-002). Branche **rare** : nécessite un fixture adversarial où
  l'ordre de clustering greedy diverge. Candidat Bucket B si
  constructible, sinon Bucket D (invariant pratique : sur OHLCV
  réels, divergence rare).

### 11.6 `_build_candidates` (l. 291-338)

- `len(merged) < min_touches: continue` (l. 305-306). Candidat
  Bucket B/C (cas où collapse réduit la taille sous le seuil).
- `not any(s.status == "confirmed" for s in merged): continue`
  (l. 308-309) — locked v5 §1, plein-prospective rejected. Probable
  candidat Bucket B/C (cas où tous les swings du cluster sont
  `tentative_right_edge`).
- `if median_value == 0: continue` (l. 312-313). Candidat Bucket D
  (invariant prix > 0).
- `spread > max_spread_pct: continue` (l. 315-316). Probablement
  déjà couvert (cas 4 TSLA test).
- `weeks_since_last_touch > 20` → log info (l. 319-324). Candidat
  Bucket B si constructible, sinon Bucket C.

### 11.7 `_collapse_close_in_time` (l. 341-374)

- `if not cluster: return []` (l. 349-350). Candidat Bucket D (caller
  `_build_candidates` boucle sur `clusters` non vide).
- `if (s.ts - last_in_bucket.ts).days < 7 * min_separation_weeks:`
  → buckets[-1].append (l. 355-356). Probablement couvert (collapse
  est central dans plusieurs cas-tests).
- `bucket_status != kept.status` → wrap dans nouveau `_Swing`
  (l. 371-372). Branche **status inheritance** v5 §1. Candidat
  Bucket B/C (cas où le bucket contient mix `confirmed` +
  `tentative_right_edge` et le `kept` est le tentative).

### 11.8 `_tiebreak_distance` (l. 380-416)

4 branches :
- `current_close is None: return (0, 0.0)` (l. 404-405). Probablement
  couvert.
- `pivot.value >= current_close: return (0, pivot.value - close)`
  (l. 406-408). Probablement couvert (`TestTiebreakWithCurrentClose`).
- `side == "bullish"` (pivot below close, broken resistance) :
  `return (1, -pivot.value)` (l. 410-413). Candidat Bucket B selon
  couverture existante.
- Bearish below close (intact support) : `return (1, pivot.value)`
  (l. 414-416). Candidat Bucket B (commentaire mentionne IDEA-006 —
  branche moins exercée que sa symétrique bullish).

### 11.9 Points d'attention #4-bis

- Convention test classes `TestCaseN<NAME>` pour cas réels parquet,
  `Test<Concept>` pour synthétiques. Respecter ou justifier dérogation §8.
- Fixtures parquet réelles : ne PAS en générer de nouvelles sans
  validation Jean-Yves. Pour les cas synthétiques (NaN, outlier,
  divergence clustering, prix nul), construire DataFrame in-memory.
- Si un test nécessite une modification de `OUTLIER_RATIO` (constante
  module-level) : utiliser `monkeypatch` pytest, ne PAS modifier la
  constante en source.
- ⚠️ Cette section est purement exploratoire. Classification
  définitive vient du `term-missing` Étape 4.1 + 4.2.

---

## 12. Livrable attendu de l'agent Trader

À l'issue de l'audit, dans cet ordre :

1. Ce fichier `docs/audits/audit_pivot.md` complété sections §5
   à §10 (et §9 si Bucket A).
2. Si Étape 4.5 effectuée : commit séparé sur
   `tests/strategy/test_pivot.py` (et nouveaux fixtures parquet
   synthétiques `tests/fixtures/pivot/` si pertinents et validés)
   avec message `test(pivot): cover bucket B+C branches — audit N+3`.
   Ne pas modifier `src/trader_bot/strategy/pivot.py` (interdit
   strict, voir §13).
3. Append message court dans `bridge/inbox-strategist.md` pointant
   vers le rapport, indiquant verdict : `ACCEPTANCE READY` /
   `WORK REQUIRED` / `BLOQUÉ`.
4. Hash du commit produit (s'il y a lieu) reporté dans le message.
5. État working tree final propre.

---

## 13. Interdits stricts

- ❌ Modifier `src/trader_bot/strategy/pivot.py` (logique métier
  protégée, signal Bucket A → STOP escalation).
- ❌ Modifier `src/trader_bot/strategy/types.py` (les dataclasses
  `Pivot`, `PivotSide`, `PivotTouchStatus` sont stables).
- ❌ Modifier `configs/strategy_shl_us_v1.1.yaml` (paramètres
  verrouillés, en particulier `pivot.lookback_weeks`,
  `pivot.min_touches`, `pivot.max_spread_pct`,
  `pivot.min_separation_weeks`, `swing_order_k`).
- ❌ Modifier la valeur de `OUTLIER_RATIO` (constante module-level
  `pivot.py` l. 52). Pour les tests qui en ont besoin : utiliser
  `monkeypatch.setattr`.
- ❌ Générer de nouveaux fichiers parquet dans `tests/fixtures/pivot/`
  sans validation explicite Jean-Yves (engagement #1). Préférer un
  DataFrame in-memory pour les cas synthétiques.
- ❌ Inventer un cas-test ne reposant pas sur un fixture existant ou
  un DataFrame symbolique compact (engagement #1).
- ❌ Reclasser un Bucket A en Bucket B/C/D pour "débloquer" l'audit.
- ❌ Skip / xfail / pragma `no cover` sans justification écrite §7
  acceptée par Strategist en review #4-bis.
- ❌ Utiliser la commande coverage `--cov=src/trader_bot/...` ou
  `--cov=trader_bot.strategy.pivot` (cf. **DEC-001**, forme imposée
  `--cov=src`).
- ❌ `git push` sans validation Jean-Yves (réservée Strategist
  terminal local — GF-1).
- ❌ Toute opération destructive Git (cf. **GF-1**).

---

## 14. Engagements applicables

- **#1** Briefs symboliques — pas d'invention de fixtures à ce stade ;
  préférer DataFrame in-memory aux nouveaux parquets.
- **#2** Anti-monotonicité — la condition composée
  `not 0 < max_spread_pct < 1` (l. 107) doit être exercée des deux
  côtés (`<= 0` ET `>= 1`) ; la séquence tie-break 4-clés
  `(-len(touches), -recency, spread, _tiebreak_distance)` ne doit pas
  voir une clé devenir redondante avec les nouveaux tests.
- **#3** Types exhaustifs — `PivotSide` Literal `"bullish" | "bearish"` :
  branche raise (l. 113-115) couvre l'invariant.
- **#4** Cohérence interne du brief — relue avant exécution.
- **#4-bis** Cohérence brief↔code — tout écart entre ce brief et
  l'observation concrète signalé en début de rapport. **Application
  DEC-002** : ce brief n'attribue pas de couverture présumée par test
  existant — Trader vérifie sur la sortie coverage brute.
- **#6** Coverage report par fichier au handoff — ce rapport remplit
  l'engagement #6 pour `pivot.py`.

---

## 15. Format du verdict final (template)

À reporter en §10 et résumer dans le message inbox-strategist :

```
=== Audit pivot.py — verdict session N+3 ===
Coverage initial : 87.4 % (probe IDEA-020)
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

*Brief audit `pivot.py` rédigé par Claude Strategist, session N+3,
10 mai 2026. Discipline non-overlap : Trader exécute, Strategist
attend en stand-by jusqu'à append `bridge/inbox-strategist.md`.*
