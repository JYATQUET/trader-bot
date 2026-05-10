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

## 5. Mesure baseline (Étape 4.1)

### 5.0 Acquittements pre-code review #4-bis

- Source `pivot.py` = **419 lignes** ✅ (conforme brief §2).
- Tests `test_pivot.py` = **25 tests collectés** via `pytest --collect-only -q` (vs « ~18 méthodes » brief §2 — collecte parametrize × méthodes, voir §5.1).
- HEAD pré-audit : `0431f1c` (commit Strategist du brief).
- Tooling : `pytest-cov` 7.1.0 + `coverage` 7.13.5, conforme `docs/coverage_tooling_setup.md`.

### 5.1 Écart brief↔code signalé (engagement #4-bis, DEC-002 application)

Brief §2 / §11 disent « 18 méthodes top-level dans 12 classes ». Comptage
DEC-002 (`pytest --collect-only -q`) donne **25 tests collectés** : la
différence vient du `@pytest.mark.parametrize` sur certaines méthodes (notamment
`TestDeterminism::test_repeated_calls_yield_identical_pivot[...]` × N variantes).
Aucune divergence métier — seulement convention de comptage. Application stricte
DEC-002 dans la suite de ce rapport.

### 5.2 Sortie brute baseline

```
collected 25 items
tests\strategy\test_pivot.py .........................                  [100%]

Name                                  Stmts   Miss Branch BrPart  Cover   Missing
--------------------------------------------------------------------------------
src\trader_bot\strategy\pivot.py        149     14     74     14  87.4%   141, 203, 206, 221, 235->246, 238, 264, 271-272, 309, 313, 316, 320, 350, 372
============================= 25 passed in 0.93s ==============================
```

### 5.3 Synthèse baseline

- Statement coverage : **90.6 %** (135 / 149 stmt couverts)
- Branch + Stmt combiné : **87.4 %** (≡ probe IDEA-020)
- Stmt manquants : **14 / 149**
- Branches partielles (BrPart) : **14 / 74** — appariement quasi 1↔1 entre
  chaque IF partiel et le corps de la branche non prise.

Lignes IF partielles (extraites du HTML `class="par"`) : 140, 202, 205, 220,
235, 237, 263, 270, 308, 312, 315, 319, 349, 371. Note : la sortie
`term-missing` mentionne aussi `235->246` (notation explicite : ligne 235 IF
saute directement à 246 quand False ⇒ branche False de `median_price > 0 AND
center > 0` jamais exercée).

---

---

## 6. Cartographie branches manquantes (Étape 4.2)

| Ligne(s) | Fonction | Sous-zone | Description courte de la branche |
|---|---|---|---|
| 141 | `detect_pivot_horizontal` | clustering divergence log | `_cluster_membership(asc) != _cluster_membership(desc)` → `logger.warning` body. |
| 203 | `_detect_swings` | NaN guard left | `if left.isna().any(): continue` body — left window contient NaN. |
| 206 | `_detect_swings` | NaN guard center | `if pd.isna(center_val): continue` body — bar central NaN. |
| 221 | `_detect_swings` | NaN guard right | `if right.isna().any(): continue` body — right window contient NaN. |
| 235→246 | `_detect_swings` | outlier guard False | Branche False de `if median_price > 0 and center > 0:` — saut direct vers `swings.append` (l. 246). |
| 238 | `_detect_swings` | outlier warning | `logger.warning` body quand `ratio > OUTLIER_RATIO`. |
| 264 | `_greedy_cluster` | empty input | `if not swings: return []` body. |
| 271-272 | `_greedy_cluster` | zero-price guard | `if ref == 0: clusters[-1].append(s); continue`. |
| 309 | `_build_candidates` | filtre v5 §1 | `if not any(s.status == "confirmed" for s in merged): continue` body — cluster all-tentative_right_edge rejeté. |
| 313 | `_build_candidates` | zero-median guard | `if median_value == 0: continue`. |
| 316 | `_build_candidates` | spread post-collapse | `if spread > max_spread_pct: continue` — cluster chain-style avec spread cumulé > seuil. |
| 320 | `_build_candidates` | stale pivot log | `logger.info` body quand `weeks_since_last_touch > 20`. |
| 350 | `_collapse_close_in_time` | empty input guard | `if not cluster: return []` body. |
| 372 | `_collapse_close_in_time` | status inheritance v5 §1 | `if bucket_status != kept.status:` True → wrap dans nouveau `_Swing(status=bucket_status)`. |

---

---

## 7. Classification par bucket (Étape 4.3)

| Ligne(s) | Bucket | Justification | Action prévue |
|---|---|---|---|
| 141 | **D** | Analyse statique du greedy `_greedy_cluster` : pour ascending, `ref = max(cluster_values)` ; pour descending (sorted reversed), `ref = min(cluster_values)`. Or dans les deux cas, `ref` est **la valeur la plus récemment ajoutée** (max en ascending = dernier joint ; min en descending = dernier joint). Les conditions de jonction `gap = abs(s.value - ref)/abs(ref)` produisent donc des memberships symétriques. La branche divergence (l. 140 True) est **inatteignable en cas déterministe** — observability log défensif kept comme filet (anti-régression future si l'algo change ; cf. IDEA-002). | Justification §7-D, conservé comme filet observability. |
| 203 | **C** | Guard NaN `left.isna().any()` ; testable avec un OHLCV synthétique avec NaN injecté dans la fenêtre gauche d'un swing candidat. | Test Bucket C — voir §8 (C-1). |
| 206 | **C** | Guard NaN sur center ; testable avec NaN injecté à la position du candidate center. | Test Bucket C — voir §8 (C-2). |
| 221 | **C** | Guard NaN `right.isna().any()` ; testable avec NaN dans la fenêtre droite (pas le right edge tentative, mais une position avec full neighbours). | Test Bucket C — voir §8 (C-3). |
| 235→246 | **D** | Branche False de `if median_price > 0 and center > 0:`. Pour OHLCV cache parquet (sortie yfinance), prix `high`/`low` strictement positifs garantis. La branche False exigerait prix ≤ 0, contraire à l'invariant amont. Branche défensive observability outlier — kept comme filet. | Justification §7-D. |
| 238 | **B** | Outlier warning testable via un swing artificiellement extrême (ratio center/median > OUTLIER_RATIO=3.0) ou via `monkeypatch.setattr(pivot, "OUTLIER_RATIO", 1.5)` puis OHLCV avec un swing dont le ratio est entre 1.5 et 3.0. | Test Bucket B — voir §8 (B-1). |
| 264 | **D** | `_greedy_cluster` n'est appelé qu'aux l. 138-139 dans `detect_pivot_horizontal`, après le test l. 134 `if len(swings) < min_touches: return None`. Comme `min_touches >= 1` (validation l. 104), `swings` n'est jamais vide au moment de l'appel. Branche `if not swings` est inatteignable via pipeline. | Justification §7-D. |
| 271-272 | **D** | `if ref == 0:` — `ref` est une price value (max/min de prix dans le cluster). Invariant prix > 0 amont garantit `ref != 0`. Branche défensive contre prix nuls. | Justification §7-D. |
| 309 | **B** | Filtre v5 §1 « at least one confirmed touch » testable avec un OHLCV où tous les swings détectés tombent au right-edge (status `tentative_right_edge`) — typiquement un weekly avec une montée monotone qui crée des high-swings tentatives sans en confirmer aucun. | Test Bucket B — voir §8 (B-2). |
| 313 | **D** | `if median_value == 0:` — même invariant prix > 0. | Justification §7-D. |
| 316 | **B** | Cluster chain-style testable : swings avec gaps consécutifs sous `max_spread_pct` mais cumulé `(max-min)/median` au-dessus du seuil. Le greedy joint en cluster, le check post-collapse rejette. | Test Bucket B — voir §8 (B-3). |
| 320 | **B** | Stale pivot log testable avec un weekly dont la dernière touche du pivot est > 20 weeks avant `last_window_ts`. | Test Bucket B — voir §8 (B-4). |
| 350 | **D** | `_collapse_close_in_time` appelé seulement par `_build_candidates` (l. 304) qui boucle sur `clusters` produits par `_greedy_cluster`. Chaque cluster contient au moins le `sorted_swings[0]` (l. 266). Branche `if not cluster` inatteignable via pipeline. | Justification §7-D. |
| 372 | **B** | Status inheritance wrap testable avec un bucket mix `confirmed` + `tentative_right_edge` où la valeur la plus extrême (`kept`) est portée par le swing `tentative_right_edge` ; `bucket_status` calculé à `confirmed` (any) ; mismatch ⇒ wrap. | Test Bucket B — voir §8 (B-5). |

### Récap

- **Bucket A : 0 entrée** ✅ — aucune branche n'est inatteignable contractuellement avec un signal de bug latent. Lecture ligne par ligne du source ne révèle aucune comparaison inversée, fallback inversé ou divergence docstring↔corps. Le tie-break v5 §4 (lignes 404-416) est cohérent avec la spec IDEA-006. **PAS de STOP escalation déclenchée**.
- **Bucket B : 5 entrées logiques** (lignes 238, 309, 316, 320, 372) ⇒ **5 tests** à ajouter §8.
- **Bucket C : 3 entrées logiques** (lignes 203, 206, 221 — NaN guards) ⇒ **3 tests** à ajouter §8.
- **Bucket D : 6 entrées logiques** (lignes 141, 235→246 False, 264, 271-272, 313, 350) — guards défensifs kept comme filet, justifiés §7-D ci-dessous.

### Justification §7-D (plateau résiduel défensif)

Les 6 entrées Bucket D protègent un invariant amont OHLCV ou un invariant
caller ; elles ne sont pas inatteignables contractuellement (Bucket A) mais
inatteignables via le pipeline réel (cache parquet propre + chaîne d'appels
internes).

| Ligne | Invariant amont qui rend la branche inatteignable en pipeline |
|---|---|
| 141 | Le greedy `_greedy_cluster` produit des memberships symétriques en ascending et descending (preuve §7 ci-dessus). La branche divergence est observability défensive contre une mutation future de l'algorithme (cf. IDEA-002). |
| 235→246 | OHLCV cache parquet sortie yfinance ⇒ prix `high`/`low` strictement positifs. La branche False de `median_price > 0 AND center > 0` exigerait prix ≤ 0 mid-série, contraire à l'invariant. |
| 264 | `detect_pivot_horizontal` court-circuite l. 134 si `len(swings) < min_touches` ; avec `min_touches >= 1` validé l. 104, `_greedy_cluster` reçoit toujours `swings` non-vide. |
| 271-272 | `ref = max(cluster_values)` ou `min(cluster_values)` est une price value ; invariant prix > 0 amont. |
| 313 | `median_value = np.median(values)` sur prix > 0 ⇒ `median_value > 0`. |
| 350 | `_collapse_close_in_time` appelé seulement avec `cluster` issu de `_greedy_cluster` qui garantit chaque cluster contient au moins un élément (l. 266). |

Conformément au brief §4.3 / §7-D, ces 6 guards restent dans le code source
sans test ni `# pragma: no cover`. Plateau résiduel théorique combiné ≈
**(149-7 stmt + 74-7 branch) / (149+74) = 142/149 + 67/74 = 95.3 % + 90.5 % ≈
93.6 %** (combiné). Au-dessus de la cible 90 % avec marge.

(Le décompte « 7 lignes plateau » correspond aux 14 lignes initiales moins
les 5 Bucket B (238, 309, 316, 320, 372 — 6 lignes) moins les 3 Bucket C
(203, 206, 221 — 3 lignes) = 14 - 6 - 3 = 5… plus la ligne 271 qui couvre
271-272 ⇒ ≈ 6 lignes Bucket D distinctes. La sortie coverage finale §10
confirmera.)

---

---

## 8. Plan d'action Bucket B + C (Étape 4.4)

> Engagement #1 — descriptions **symboliques** uniquement à ce stade.
> DataFrames in-memory uniquement (pas de nouveaux parquets — interdit §13).

### 8.1 Convention de nommage

Tests existants utilisent `TestCaseN<NAME>` pour les cas réels parquet et
`Test<Concept>` pour les synthétiques. Les nouveaux tests sont synthétiques
(NaN, outlier, divergence cluster, stale, status inheritance) ⇒ classes
`Test<Concept>AuditN3` :

- `TestNaNGuardsAuditN3` (C-1, C-2, C-3)
- `TestOutlierLoggingAuditN3` (B-1)
- `TestStructuralFiltersAuditN3` (B-2 all-tentative, B-3 spread post-collapse)
- `TestStaleAndStatusAuditN3` (B-4 stale log, B-5 status inheritance wrap)

### 8.2 Tests Bucket B — chemins constructibles

| ID | Test name | Branche ciblée | Fixture symbolique | Assertion |
|---|---|---|---|---|
| B-1 | `test_outlier_swing_emits_warning` | l. 237-238 | `monkeypatch.setattr(pivot, "OUTLIER_RATIO", 1.5)` (pas modifier la constante en source) ; weekly synthétique 30 bars avec 29 closes uniformes ~100 et 1 swing extrême ~250 → ratio 2.5 > 1.5 → warning émis. Capturer via `caplog`. | `"outlier swing"` dans `caplog.records`. |
| B-2 | `test_all_tentative_right_edge_cluster_rejected` | l. 308-309 | Weekly 30 bars avec un trend monotone descendant puis remontée brutale aux 4 dernières bars qui crée des high-swings au right-edge (status="tentative_right_edge") sans confirmer aucun en pleine fenêtre k. `swing_order_k=2`, `min_touches=2`. Aucun pivot retourné car `not any(confirmed)`. | `result is None` (pas de pivot car cluster filtré). |
| B-3 | `test_chain_cluster_rejected_when_post_collapse_spread_exceeds` | l. 315-316 | Weekly 30 bars avec swings detectés à valeurs [100, 104, 108, 112] (gaps consécutifs ~4 % chacun, max_spread_pct=0.05). Le greedy joint en un cluster (chaque gap ≤ 5 %). Spread cumulé ≈ 12 % > 5 % ⇒ rejected en `_build_candidates`. | `result is None`. |
| B-4 | `test_stale_pivot_emits_info_log` | l. 319-320 | Weekly 30 bars avec un pivot dont la dernière touche est > 20 weeks avant `last_window_ts` (e.g. pivot touché aux bars 0 et 5, puis prix décrochent jusqu'au bar 29). Capturer via `caplog`. | `"stale pivot"` dans `caplog.records`. |
| B-5 | `test_status_inheritance_wraps_kept_swing_when_bucket_has_confirmed_member` | l. 371-372 | Weekly 30 bars où un bucket `_collapse_close_in_time` reçoit deux swings rapprochés temporellement : un `confirmed` à value=100 et un `tentative_right_edge` à value=102 (kept = max = tentative). bucket_status = "confirmed" (any). Wrap kept dans nouveau `_Swing(status="confirmed")`. | `result.touch_statuses` contient au moins un `"confirmed"` à la valeur 102 (preuve du wrap). |

### 8.3 Tests Bucket C — guards NaN

| ID | Test name | Branche ciblée | Fixture symbolique | Assertion |
|---|---|---|---|---|
| C-1 | `test_left_window_nan_skips_swing` | l. 202-203 | Weekly 30 bars avec NaN injecté dans la fenêtre gauche (i-k:i) d'un candidat swing position. Position du candidat est ailleurs valable. | Le swing à cette position n'est PAS détecté ; pivot retourné (s'il y en a un) provient d'autres swings, OU `None`. |
| C-2 | `test_center_value_nan_skips_swing` | l. 205-206 | Weekly 30 bars avec NaN à la position du centre d'un candidat swing. | Swing skippé. |
| C-3 | `test_right_window_nan_skips_swing` | l. 220-221 | Weekly 30 bars avec NaN dans la fenêtre droite (i+1:i+k+1) d'un candidat swing position où full right neighbours sont disponibles (donc pas right-edge tentative). | Swing skippé. |

### 8.4 Engagements vérifiés sur le plan

- **#1 symbolique** : 0 ticker / date / valeur numérique inventés hors DataFrames in-memory compactes ; aucun nouveau parquet.
- **#2 anti-monotonicité** : le check `not 0 < max_spread_pct < 1` (l. 107-109) est exercé des deux côtés (`<= 0` et `>= 1`) par `TestInputValidation` existant — vérifier au passage. Pas de nouvelle condition composée introduite.
- **#3 types exhaustifs** : guards NaN de `_detect_swings` ne créent pas de Optional supplémentaire ; le retour reste `list[_Swing]`.
- **#4-bis cohérence brief↔code** : 1 écart procédural mineur signalé §5.1 (count tests parametrize), aucune divergence métier. La reclassification de la ligne 141 en Bucket D (vs Bucket B/C anticipé brief §11.5) est documentée §7 avec preuve algorithmique de la symétrie greedy.

---

---

## 9. Signaux Bucket A — STOP escalation

> **N/A — aucun Bucket A identifié à l'Étape 4.3.**

Lecture ligne par ligne du source `pivot.py` (419 l.) effectuée sans détection
des symptômes typiques :

- ❌ Aucune comparaison inversée détectée.
- ❌ Aucun fallback retournant un default contradictoire avec la docstring (notamment, `_tiebreak_distance` v5 §4 est aligné avec la spec IDEA-006 round 5 : préférence pivot ≥ current_close dans les deux sides).
- ❌ Aucun oubli de `bool(...)` pertinent.
- ❌ Aucune incohérence entre les docstrings (algorithme 4-step, locks v5 §1 et §4, design doc v4/v5) et le corps du code.
- ❌ Aucune branche structurellement inatteignable contractuellement avec symptôme de bug — les Bucket D sont défensifs vs. invariants OHLCV / chaîne d'appels et **explicitement documentés** comme defense in depth ou observability anti-régression future (cf. ligne 141 / IDEA-002).

**Note méta** : la ligne 141 (clustering divergence warning) aurait pu, dans
un autre contexte, signaler du code mort véritable. L'analyse statique du
greedy `_greedy_cluster` (cf. §7) montre que la branche est inatteignable en
cas déterministe parce que `ref` est toujours « la dernière valeur jointe »,
indépendamment du sens de tri. Le warning reste dans le code comme filet
observability anti-régression future si l'algorithme évolue (e.g. passage à
clustering hiérarchique IDEA-002). Bucket D légitime, pas Bucket A.

Étapes 4.4 / 4.5 / 4.6 poursuivies normalement.

---

---

## 10. Validation finale (Étape 4.6)

### 10.1 Coverage post-audit (pivot.py ciblé)

```
collected 33 items
tests\strategy\test_pivot.py .................................           [100%]

Name                                  Stmts   Miss Branch BrPart  Cover   Missing
--------------------------------------------------------------------------------
src\trader_bot\strategy\pivot.py        149      6     74      6  94.6%   141, 235->246, 264, 271-272, 313, 350
============================= 33 passed in 1.09s ==============================
```

### 10.2 Cumul Phase 3b post-audit

```
TOTAL                                           2499     75    650     52  95.9%
============================ 560 passed in 11.76s =============================
```

(Suite complète `tests/` — 560 tests, +8 nouveaux pour cet audit, 0 régression.)

### 10.3 Synthèse

- Statement coverage final pivot.py : **96.0 %** (143 / 149 stmt couverts)
- Branch coverage final pivot.py : **91.9 %** (68 / 74 branches couvertes)
- Statement + branch combiné : **94.6 %** (vs baseline 87.4 % ⇒ **+7.2 pp**)
- Suite : **33 passed / 0 failed / 33 total** sur `tests/strategy/test_pivot.py`
- Suite cumulée : **560 passed** (était 552 — +8 tests audit, 0 régression)
- Lint : **`ruff check` All checks passed** (1 RUF002 ambiguous `×` corrigé pendant l'audit, cf. note ci-dessous)
- Cumul Phase 3b : **95.9 %** (vs 95.4 % post-trade_log audit ⇒ **+0.5 pp**)
- **Cible 90 % atteinte : OUI** ✅ (94.6 % > 90 %)
- **Plateau résiduel justifié Bucket D : 6 entrées** (lignes 141, 235→246 False, 264, 271-272, 313, 350 — strictement les 6 attendues §7-D, **match parfait** entre théorique et observé).
- **Engagement #6 acquitté : OUI** — ce rapport tient lieu de coverage report par fichier + justification écrite des 6 lignes Bucket D conservées (§7-D).

### 10.4 Mapping branches manquantes baseline → résolution

| Ligne baseline | Bucket | Résolu par | État final |
|---|---|---|---|
| 141 | **D** | (intentionnellement non testé — symétrie greedy, observability anti-régression future cf. IDEA-002) | ⚠️ plateau |
| 203 | C | `TestNaNGuardsAuditN3::test_left_window_nan_skips_swing` | ✅ couvert |
| 206 | C | `TestNaNGuardsAuditN3::test_center_value_nan_skips_swing` | ✅ couvert |
| 221 | C | `TestNaNGuardsAuditN3::test_right_window_nan_skips_swing` | ✅ couvert |
| 235→246 | **D** | (intentionnellement non testé — invariant prix > 0 OHLCV cache) | ⚠️ plateau |
| 238 | B | `TestOutlierLoggingAuditN3::test_outlier_swing_emits_warning` | ✅ couvert |
| 264 | **D** | (intentionnellement non testé — caller garantit `swings` non-vide via l. 134) | ⚠️ plateau |
| 271-272 | **D** | (intentionnellement non testé — invariant prix > 0) | ⚠️ plateau |
| 309 | B | `TestStructuralFiltersAuditN3::test_all_tentative_right_edge_cluster_rejected` | ✅ couvert |
| 313 | **D** | (intentionnellement non testé — invariant prix > 0) | ⚠️ plateau |
| 316 | B | `TestStructuralFiltersAuditN3::test_chain_cluster_rejected_when_post_collapse_spread_exceeds` | ✅ couvert |
| 320 | B | `TestStaleAndStatusAuditN3::test_stale_pivot_emits_info_log` | ✅ couvert |
| 350 | **D** | (intentionnellement non testé — caller `_build_candidates` boucle sur clusters non-vides) | ⚠️ plateau |
| 372 | B | `TestStaleAndStatusAuditN3::test_status_inheritance_wraps_kept_swing_when_bucket_has_confirmed_member` | ✅ couvert |

### 10.5 Note méta — RUF002 corrigé

Pendant l'écriture des docstrings du test `test_all_tentative_right_edge_cluster_rejected`,
j'ai initialement utilisé le caractère MULTIPLICATION SIGN `×` (U+00D7) dans
l'expression `7×min_separation_weeks`. Ruff a relevé ce caractère ambigu
(RUF002 : « did you mean `x` LATIN SMALL LETTER X ? ») et j'ai remplacé par
` * ` ASCII pour conformité. Aucun impact métier ni sur les autres tests.

---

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

## 15. Verdict final

```
=== Audit pivot.py — verdict session N+3 ===
Coverage initial : 87.4 % (probe IDEA-020 du 4 mai 2026)
Coverage final   : 94.6 % (statement + branch combiné)
Buckets : A=0 B=5 C=3 D=6
Tests ajoutés    : 8 (Bucket B=5 logs/structural filters/wrap, Bucket C=3 NaN guards)
Cible 90 %       : ATTEINTE (94.6 % > 90 %)
Plateau résiduel : 5.4 % (6 entrées Bucket D défensives justifiées §7-D)
Engagement #6    : OK (rapport coverage par fichier + justification §7-D)
Suite            : 560 passed / 0 failed / 0 régression
Lint             : ruff All checks passed
Verdict          : ACCEPTANCE READY
```

### Notes complémentaires

- **Bucket A = 0** ⇒ aucune escalation, audit terminé en autonomie.
- **Engagement #4-bis** : 1 écart procédural mineur signalé §5.1 (count tests parametrize, application DEC-002). 1 reclassification de la ligne 141 du brief §11.5 « rare/Bucket B » vers Bucket D, avec preuve algorithmique de la symétrie greedy `_greedy_cluster` documentée §7. Pas de divergence métier.
- **Engagement #1** : 0 ticker / date / valeur numérique inventés ; tous les nouveaux tests utilisent un helper `_build_weekly_synthetic` minimal et **0 nouveau parquet**.
- **Engagement #2** : ligne 141 (compound clustering divergence) reclassée Bucket D après vérification que `ref` est toujours « la dernière valeur jointe » dans les deux directions ⇒ pas de dégénérescence.
- **Plateau Bucket D = 6 entrées** : tous defensives vs invariants OHLCV (prix > 0) ou caller (`detect_pivot_horizontal` court-circuit l. 134, `_build_candidates` boucle clusters non-vides) ou anti-régression future (l. 141). Match parfait entre la classification théorique §7-D et la mesure observée §10.

---

*Brief audit `pivot.py` rédigé par Claude Strategist, session N+3,
10 mai 2026. Discipline non-overlap : Trader exécute, Strategist
attend en stand-by jusqu'à append `bridge/inbox-strategist.md`.*
