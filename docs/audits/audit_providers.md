# Audit coverage — `src/trader_bot/data/providers.py`

> **Brief Strategist → Trader, session Phase 3b N+3, 10 mai 2026.**
> Module priorité 3 : data layer Phase 1 — `YFinanceProvider` +
> `OHLCVBundle` + helpers normalisation/scaling/resampling.
> Coverage de référence (probe IDEA-020, 4 mai 2026) : **88.0 %** (statement + branch).
> Cible : **≥ 90 %** OU plateau résiduel intégralement classé Bucket D justifié.

---

## 1. Contexte

Quatrième des 6 audits coverage de la session N+3, après `filters.py`
(DEC-001), `trade_log.py` (DEC-002), `pivot.py` (DEC-003) — tous trois
ACCEPTANCE READY. Le module `data/providers.py` est à 88.0 % combiné
stmt+branch — coverage la plus haute des 5 modules pré-recensés —
mais **frontière externe** : il encapsule les appels yfinance, le
cache parquet et le mapping yfinance schema → schema interne.

Spécificités du module vs `pivot.py` :

- **I/O réseau** : `_fetch_daily_with_retry` appelle `yf.download`
  avec retry + backoff. Tests existants mockent `yfinance.download`
  via monkeypatch très probablement.
- **Cache pass-through** : `_from_cache` dispatch sur 4 sous-cas
  (cache None, cache miss, cache empty, cache range insufficient,
  cache hit + slice).
- **Legacy cache compatibility** : `_from_cache` fallback quand le
  cache n'a pas de colonne `adj_close` (l. 217-222) ; deux sous-cas
  selon présence/absence de `close`.
- **Frame normalisation** : `_normalise_yf_frame` gère MultiIndex
  flatten, rename `stock_splits` → `splits`, coercion DatetimeIndex,
  `tz_localize(None)`, fallback `adj_close` ← `close`.
- **Adj scaling** : `_scale_to_adjusted` sur `raw.empty` → return
  copy ; sinon `ratio = aligned / raw["close"]`.
- **Resampling** : daily → weekly via `resample_to_weekly` (importé)
  + `_resample_adj_close_to_weekly` last-bucket + `_resample_actions_to_weekly`
  splits compound × dividends sum.
- **Action extraction** : `_extract_actions` 4 sous-cas (no cols,
  one col missing, all-zero events filtered).
- **Tests existants** : 1 classe `TestYFinanceProviderUnit` avec 11
  méthodes unit-test (mockées) + 4 fonctions top-level tests
  d'intégration sur données réelles (AAPL/MSFT/NVDA, marqués likely
  `network` ou skip-if-offline).

Méthodologie identique aux audits précédents (6 étapes / 4 buckets).
**Bucket A = STOP escalation immédiate**.

---

## 2. Pre-flight 4 checks

À faire en début de session Trader, avant toute commande pytest :

1. `git branch --show-current` → attendu `main`
2. `git status --short` → attendu working tree clean (sauf untracked
   `docs/probes/migration_github_push.md` toléré)
3. `git rev-parse HEAD` → attendu `<DEC-003 commit hash>` ou plus
   récent si Strategist a déjà committé ce brief.
4. Présence du fichier source : `src/trader_bot/data/providers.py`
   (373 lignes attendues), tests : `tests/data/test_providers.py`
   (11 méthodes dans `TestYFinanceProviderUnit` + 4 top-level
   `test_aapl_2020_*`, `test_back_adjustment_matches_yfinance_*`).
   Compter via `pytest --collect-only -q tests/data/test_providers.py::`
   pour count réel (DEC-002 correction procédurale).

Si déviation sur un check : **STOP escalation** (ne pas continuer).

---

## 3. Pré-requis tooling

`pytest-cov` opérationnel sur stack courante (Python 3.12.3 / Windows
11 / `pytest-cov` 7.1.0 / `coverage` 7.13.5 / `numpy` 2.4.4) depuis
clôture **IDEA-020** (4 mai 2026).

> ⚠️ **DEC-001 dette procédurale acquittée** — forme imposée
> `--cov=src` + lecture filtrée du rapport. Ne PAS utiliser
> `--cov=src/trader_bot/data/providers` ni la forme dottée
> `--cov=trader_bot.data.providers`.

> ⚠️ **DEC-003 RUF002 acquis** — pour les multiplications dans les
> docstrings/commentaires des nouveaux tests, utiliser ` * ` ASCII et
> non `×` U+00D7.

Commandes attendues :

```bash
pytest --cov=src --cov-branch --cov-report=term-missing \
       tests/data/test_providers.py

# Optionnel HTML
pytest --cov=src --cov-branch \
       --cov-report=html:.coverage_html_providers \
       tests/data/test_providers.py
```

> ⚠️ **Tests d'intégration réseau** — `test_aapl_2020_split_event_present`,
> `test_back_adjustment_matches_yfinance_*` peuvent solliciter
> yfinance. Si l'environnement a un marker pytest pour skip-if-offline
> (e.g. `@pytest.mark.network`) ou si les tests sont gardés derrière
> un `pytest.importorskip("yfinance")`, en **prendre note dans le
> rapport §5** mais ne PAS les désactiver.
> Si yfinance échoue silencieusement (rate-limit / API down) en cours
> d'audit, **STOP escalation** : alerter Jean-Yves, ne pas tenter de
> mock-substituer ces tests.

Filtrer la sortie sur la ligne `src\trader_bot\data\providers.py`.
`.coverage` et `.coverage_html_providers/` sont gitignored — ne PAS
les committer (cf. **GF-6**).

Si régression IDEA-020 / hang / `ImportError numpy` : **STOP escalation**.

---

## 4. Méthodologie en 6 étapes

Identique aux audits précédents. Renvois aux briefs `filters.py` /
`trade_log.py` / `pivot.py` pour la définition complète des Buckets
A/B/C/D.

### Étape 4.1 — Mesure baseline

Exécuter §3, consigner dans **§5** : statement %, branch %, total
stmt/branch couverts vs total, sortie brute `--cov-report=term-missing`
copier-coller pour le module audité. Noter aussi le statut des 4
tests d'intégration réseau (passed / skipped / xfail).

### Étape 4.2 — Cartographie des branches manquantes

Pour chaque ligne / branche manquante, identifier la fonction et la
sous-zone logique. Régions du module :

- API publique : `OHLCVBundle` (dataclass), `YFinanceProvider`
  (`fetch_ohlcv`).
- Internals : `_from_cache`, `_fetch_daily_with_retry`.
- Helpers privés : `_normalise_yf_frame`, `_scale_to_adjusted`,
  `_resample_adj_close_to_weekly`, `_extract_actions`,
  `_resample_actions_to_weekly`.

Consigner dans **§6** :

| Ligne(s) | Fonction | Sous-zone | Description courte de la branche |

### Étape 4.3 — Classification par bucket

Mêmes définitions que briefs précédents.

⚠️ **Spécificité `data/providers.py`** :
- **Beaucoup de fallback compatibility** (`_from_cache` legacy,
  `_normalise_yf_frame` fallback, `_extract_actions` columns
  missing). Ces fallbacks sont des **codes vivants** (ils protègent
  contre des caches anciens ou un schéma yfinance modifié), donc
  **candidats Bucket B/C** (testables avec un fixture cache legacy ou
  un DataFrame mock sans la colonne attendue).
- **Pas Bucket D contractuel** sur ces fallbacks : contrairement à
  `trade_log.py` où les guards défensifs étaient doublement protégés
  par des raises amont, ici les fallbacks sont des chemins
  **réalisables** par construction (caches legacy, schéma yfinance
  futur).
- **Réseau** : `_fetch_daily_with_retry` retry exhausté est testable
  via mock raising `Exception` 3× (test `test_retries_exhausted_raises`
  existe déjà). Couverture probable.

⚠️ **Cohérence brief↔code (DEC-002)** : §11 ci-dessous décrit les
zones structurelles **sans attribuer de couverture présumée à un
test existant**. Trader vérifie sur la sortie coverage brute Étape 4.1.

Consigner dans **§7** :

| Ligne(s) | Bucket | Justification (1 ligne) | Action prévue |

### Étape 4.4 — Plan d'action Bucket B + C

Lister dans **§8** les tests à ajouter (nom, fixture symbolique,
sous-zone, branche déclenchée, assertion). Engagement #1 :
**symbolique** uniquement.

Convention de nommage existante : 1 classe `TestYFinanceProviderUnit`
+ 4 fonctions top-level pour intégration. Les nouveaux tests
synthétiques (legacy cache, MultiIndex flatten, etc.) peuvent :
- Soit étendre `TestYFinanceProviderUnit` si scénario provider
  end-to-end.
- Soit créer une classe `Test<Concept>AuditN3` si scénario isolé sur
  un helper privé (`_normalise_yf_frame`, `_scale_to_adjusted`,
  `_extract_actions`, etc.) — convention déjà utilisée dans audits
  `pivot.py`.

### Étape 4.5 — Implémentation tests Bucket B + C

Sous **réserve d'accord Jean-Yves** sur §8, écrire dans
`tests/data/test_providers.py`. Conventions :
- Nom : `test_<scénario_symbolique>` à l'intérieur d'une classe ou
  top-level si helper privé en isolation.
- Fixtures : DataFrame in-memory uniquement (pas de fichier parquet
  généré dans `tests/fixtures/` sans validation Jean-Yves).
- **Aucune modification de `src/trader_bot/data/providers.py`**
  (interdit §13).
- Mock yfinance via `monkeypatch.setattr(providers, "yf", mock_yf)`
  ou `monkeypatch.setattr("yfinance.download", mock_fn)` (vérifier
  la convention déjà utilisée par les tests existants).
- Si test sollicite `OHLCVCache`, instancier avec `tmp_path` pytest
  (convention déjà utilisée par les tests d'intégration top-level).

### Étape 4.6 — Validation finale

Re-run §3. Consigner dans **§10** : coverage final stmt+branch, suite
passed/failed/total (en **excluant** les tests réseau si skipped),
cible 90 % atteinte ?, plateau résiduel = lignes Bucket D, engagement
#6 acquitté.

---

## 5. Mesure baseline (Étape 4.1)

### 5.0 Acquittements pre-code review #4-bis

- Source `providers.py` = **373 lignes** ✅ (conforme brief §2).
- Tests `test_providers.py` = **15 tests collectés** via `pytest --collect-only -q` (DEC-002 application).
- HEAD pré-audit : `9de514f` (commit Strategist du brief).
- Tooling : `pytest-cov` 7.1.0 + `coverage` 7.13.5, conforme `docs/coverage_tooling_setup.md`.

### 5.1 Écart brief↔code signalé (engagement #4-bis)

Aucun écart matériel détecté. Le brief §2 dit « 11 méthodes unit + 4 fonctions
top-level intégration », count effectif `pytest --collect-only -q` = **15 tests
collectés** — match. Tous les 15 tests passent en local sur cette session
(yfinance accessible). Section §5.4 ci-dessous note le statut des 4 tests
d'intégration réseau.

### 5.2 Sortie brute baseline

```
collected 15 items
tests\data\test_providers.py ...............                            [100%]

Name                                  Stmts   Miss Branch BrPart  Cover   Missing
--------------------------------------------------------------------------------
src\trader_bot\data\providers.py        145     12     46     11  88.0%   192, 198, 214-216, 292->294, 295, 299, 318, 332, 341, 344, 346
============================= 15 passed in 3.96s ==============================
```

### 5.3 Synthèse baseline

- Statement coverage : **91.7 %** (133 / 145 stmt couverts)
- Branch + Stmt combiné : **88.0 %** (≡ probe IDEA-020)
- Stmt manquants : **12 / 145**
- Branches partielles (BrPart) : **11 / 46**

Lignes IF partielles (extraites du HTML `class="par"`) : 191, 197, 213, 292,
294, 298, 317, 331, 340, 343, 345 — appariement 1↔1 entre chaque IF partiel
et le corps de la branche non prise (`192`, `198`, `214-216`, `295`, `299`,
`318`, `332`, `341`, `344`, `346`) + le branch instruction `292->294` (False
side du compound `stock_splits AND splits not in cols`).

### 5.4 Statut tests réseau

Les 4 tests d'intégration ne sont PAS marqués `@pytest.mark.network` (3 sont
marqués `@pytest.mark.integration`, `test_back_adjustment_matches_yfinance_aapl_2020`
sans marker explicite mais identique dans le `_assert_back_adjustment_matches_yfinance`
helper). Ils ont **tous passé** lors de la baseline (yfinance accessible
durant la session), aucun skip / xfail / failure. **Pas d'escalation §3
warning déclenchée**.

Pour les nouveaux tests Bucket B/C, **mock impératif** de yfinance (interdit
§13).

---

---

## 6. Cartographie branches manquantes (Étape 4.2)

| Ligne(s) | Fonction | Sous-zone | Description courte de la branche |
|---|---|---|---|
| 192 | `_from_cache` | guard cache None | `if self.cache is None: return None` body. |
| 198 | `_from_cache` | guard ohlcv vide | `if ohlcv.empty: return None` body. |
| 214-216 | `_from_cache` | modern cache (adj_close) | True branch de `if "adj_close" in sliced.columns:` (3 lignes : copy adj_close, slice raw, _scale_to_adjusted). |
| 292→294 | `_normalise_yf_frame` | rename branch False | False side du compound `if "stock_splits" in cols AND "splits" not in cols:` ⇒ pas de rename. |
| 295 | `_normalise_yf_frame` | DatetimeIndex coerce | Body de `if not isinstance(out.index, pd.DatetimeIndex):` ⇒ `pd.to_datetime`. |
| 299 | `_normalise_yf_frame` | adj_close fallback | Body de `if "adj_close" not in cols AND "close" in cols:` ⇒ `out["adj_close"] = out["close"]`. |
| 318 | `_scale_to_adjusted` | empty raw guard | Body de `if raw.empty: return raw.copy()`. |
| 332 | `_resample_adj_close_to_weekly` | empty adj_close guard | Body de `if adj_close.empty: return adj_close.copy()`. |
| 341 | `_extract_actions` | no cols guard | Body de `if not cols: return pd.DataFrame(columns=["dividends","splits"])`. |
| 344 | `_extract_actions` | dividends fallback | Body de `if "dividends" not in actions.columns:` ⇒ `actions["dividends"] = 0.0`. |
| 346 | `_extract_actions` | splits fallback | Body de `if "splits" not in actions.columns:` ⇒ `actions["splits"] = 0.0`. |

---

---

## 7. Classification par bucket (Étape 4.3)

| Ligne(s) | Bucket | Justification | Action prévue |
|---|---|---|---|
| 192 | **D** | `_from_cache` n'est appelé qu'au l. 134-135 dans `fetch_ohlcv`, **après** le check `if use_cache and not refresh and self.cache is not None:` ⇒ caller garantit `self.cache is not None` au moment de l'appel. Branche défensive doublement protégée (mêmes pattern que Bucket D plateau de `trade_log.py`). | Justification §7-D, conservé comme filet. |
| 198 | **C** | Cache vide testable via mock cache returning empty DataFrame (utilisation `cache.put(...)` qui peut accepter un frame vide, OU directement appel `provider._from_cache(...)` avec mock cache). | Test Bucket C — voir §8 (C-1). |
| 214-216 | **B** | Modern cache path (avec `adj_close` colonne présente) — **chemin happy-path normal** non testé car les fixtures existantes (`synthetic_daily`) n'incluent pas la colonne `adj_close`. Construction triviale : ajouter `adj_close` à la frame puis `cache.put`. | Test Bucket B — voir §8 (B-1). |
| 292→294 | **C** | False branch du compound `if "stock_splits" in cols AND "splits" not in cols:` — testable via frame déjà avec colonne `splits` (pas `stock_splits`). Engagement #2 : exercice de la branche False du AND. | Test Bucket C — voir §8 (C-2). |
| 295 | **C** | DatetimeIndex coerce branch testable via frame avec un index non-`DatetimeIndex` (e.g. `RangeIndex` puis labels date strings, OU `Index` plain). | Test Bucket C — voir §8 (C-3). |
| 299 | **C** | adj_close fallback (← close) testable via frame sans `adj_close` mais avec `close`. Engagement #2 : exercice de la branche True du AND. | Test Bucket C — voir §8 (C-4). |
| 318 | **C** | `_scale_to_adjusted` empty raw testable via appel direct au helper privé avec un DataFrame vide. | Test Bucket C — voir §8 (C-5). |
| 332 | **C** | `_resample_adj_close_to_weekly` empty adj_close testable via appel direct au helper avec une `Series` vide. | Test Bucket C — voir §8 (C-6). |
| 341 | **C** | `_extract_actions` no cols testable via frame sans `dividends` ni `splits`. | Test Bucket C — voir §8 (C-7). |
| 344 | **C** | `_extract_actions` dividends fallback testable via frame avec uniquement `splits`. | Test Bucket C — voir §8 (C-8). |
| 346 | **C** | `_extract_actions` splits fallback testable via frame avec uniquement `dividends`. | Test Bucket C — voir §8 (C-9). |

### Récap

- **Bucket A : 0 entrée** ✅ — aucune branche n'est inatteignable contractuellement avec un signal de bug latent. Lecture ligne par ligne du source ne révèle aucune comparaison inversée, aucun fallback inversé, aucune divergence docstring↔corps. Les fallbacks de compatibilité (legacy cache l. 217-222, frame normalisation, missing action cols) sont des **codes vivants** documentés explicitement dans les docstrings/commentaires inline. **PAS de STOP escalation déclenchée**.
- **Bucket B : 1 entrée logique** (lignes 213-216) ⇒ **1 test** à ajouter §8.
- **Bucket C : 9 entrées logiques** (lignes 197-198, 292, 294-295, 298-299, 317-318, 331-332, 340-341, 343-344, 345-346) ⇒ **9 tests** à ajouter §8.
- **Bucket D : 1 entrée logique** (ligne 192 — guard `cache is None` doublement protégé par caller `fetch_ohlcv`).

### Engagement #2 — couverture explicite des deux côtés des 4 conditions composées

Brief §14 #2 demande d'exercer les deux côtés de chaque condition composée :

| Compound | True side | False side | Couverture après audit |
|---|---|---|---|
| `df is None or df.empty` (l. 258) | `df.empty=True` (test_empty_yfinance_response_raises) | `df is not None and not df.empty` (chemin happy-path) | Couvert ✅. **Ajout E2-1 pour `df is None` half** explicit (engagement #2 strict). |
| `idx_min > start or idx_max < end` (l. 202) | `idx_max < end` (test_partial_cache_falls_back_to_network) | range suffisant (test_cache_hit_avoids_network) | Couvert ✅. **Ajout E2-2 pour `idx_min > start` half** explicit. |
| `"stock_splits" in cols and "splits" not in cols` (l. 292) | rename happens (existing tests) | no rename needed | C-2 cible cette False side. |
| `"adj_close" not in cols and "close" in cols` (l. 298) | fallback applies | no fallback needed (existing tests) | C-4 cible cette True side. |

Lignes 258 et 202 ne sont **pas** dans la liste des branches manquantes
(coverage tool considère les deux branches IF couvertes). Cependant
l'engagement #2 demande l'exercice explicite des deux **moitiés** de chaque OR
composé. **2 tests additionnels (E2-1, E2-2)** ajoutés au-delà des Bucket
B/C/D pour conformité stricte engagement #2.

### Justification §7-D (plateau résiduel défensif)

| Ligne | Invariant amont qui rend la branche inatteignable en pipeline |
|---|---|
| 192 | `_from_cache` est appelé seulement par `fetch_ohlcv` au l. 134-135, gardé par `if use_cache and not refresh and self.cache is not None:` ⇒ `self.cache` non-None garanti. Le guard `if self.cache is None: return None` à l'entrée de `_from_cache` est un filet contre une éventuelle régression future si un nouveau caller invoque le helper directement sans vérifier `self.cache`. |

Conformément au brief §4.3, ce guard reste dans le code source sans test ni
`# pragma: no cover`. Plateau résiduel théorique combiné ≈
**(145-1 stmt + 46-1 branch) / (145+46) ≈ 144/145 + 45/46 ≈ 99.5 %** (combiné).
Excellent au-dessus de la cible 90 %.

---

---

## 8. Plan d'action Bucket B + C (Étape 4.4)

> Engagement #1 — descriptions **symboliques** uniquement à ce stade.
> DataFrame in-memory + `tmp_path` pour caches synthétiques uniquement
> (interdit §13 nouveau parquet). Mock yfinance via `monkeypatch`
> (interdit §13 appel réseau).

### 8.1 Convention de nommage

Tests existants : 1 classe `TestYFinanceProviderUnit` (11 méthodes mockées) +
4 fonctions top-level intégration. Convention pour cet audit :

- **Classe `TestProvidersAuditN3`** pour les nouveaux tests synthétiques
  end-to-end via `fetch_ohlcv` (B-1, C-1, C-2, C-3, C-4, E2-1, E2-2).
- **Top-level functions `test_<helper>_<scenario>`** pour les helpers privés
  isolés (C-5, C-6, C-7, C-8, C-9 — appels directs à `_scale_to_adjusted`,
  `_resample_adj_close_to_weekly`, `_extract_actions`).

Imports à ajouter au fichier de tests :

```python
from trader_bot.data.providers import (
    OHLCVBundle,
    YFinanceProvider,
    _extract_actions,                 # NEW for C-7, C-8, C-9
    _resample_adj_close_to_weekly,    # NEW for C-6
    _scale_to_adjusted,               # NEW for C-5
)
```

### 8.2 Tests Bucket B

| ID | Test name | Branche ciblée | Fixture symbolique | Assertion |
|---|---|---|---|---|
| B-1 | `test_from_cache_modern_path_with_adj_close_column` | l. 213-216 (modern cache, adj_close colonne présente) | `OHLCVCache` réel + `cache.put(...)` avec `synthetic_daily.copy()` augmenté de la colonne `adj_close = synthetic_daily["close"] * 0.95` (simule un cache moderne post-écriture provider). `fetch_ohlcv(...)` ⇒ cache hit ⇒ chemin modern. | `bundle.adj_close` non vide ; `bundle.adjusted["close"] != bundle.raw["close"]` (preuve que `_scale_to_adjusted` a été appelé avec `adj_close ≠ close`). |

### 8.3 Tests Bucket C

| ID | Test name | Branche ciblée | Fixture symbolique | Assertion |
|---|---|---|---|---|
| C-1 | `test_from_cache_returns_none_when_cached_ohlcv_is_empty` | l. 197-198 | `OHLCVCache` avec entry pré-écrite contenant DataFrame vide (via `cache.put` ou écriture directe). `fetch_ohlcv` détecte cache empty ⇒ `_from_cache` retourne None ⇒ fall-back réseau. | Mock yfinance hit (preuve du fall-back). |
| C-2 | `test_normalise_yf_frame_no_rename_when_splits_already_present` | l. 292 False side | yfinance mock returnant frame avec colonne `Splits` (pas `Stock Splits`). | `bundle.actions` correctly populated avec `splits` colonne. |
| C-3 | `test_normalise_yf_frame_coerces_non_datetime_index` | l. 295 | yfinance mock returnant frame avec index non-`DatetimeIndex` (e.g. `Index` plain de date strings). | `bundle.raw.index` est `DatetimeIndex` après normalisation. |
| C-4 | `test_normalise_yf_frame_falls_back_adj_close_to_close_when_missing` | l. 299 | yfinance mock returnant frame sans `Adj Close` mais avec `Close`. | `bundle.adj_close.equals(bundle.raw["close"])` (fallback). |
| C-5 | `test_scale_to_adjusted_returns_copy_when_raw_empty` | l. 318 | Appel direct `_scale_to_adjusted(empty_df, empty_series)`. | `result.empty` ; `result is not raw` (copy). |
| C-6 | `test_resample_adj_close_to_weekly_returns_copy_when_empty` | l. 332 | Appel direct `_resample_adj_close_to_weekly(empty_series, empty_index)`. | `result.empty`. |
| C-7 | `test_extract_actions_no_cols_returns_empty_frame` | l. 340-341 | Appel direct `_extract_actions(df_without_dividends_or_splits)`. | `result.empty` ; columns == `["dividends", "splits"]`. |
| C-8 | `test_extract_actions_fills_missing_dividends` | l. 343-344 | Appel direct `_extract_actions(df_with_only_splits_col)`. | `result["dividends"]` toutes valeurs `0.0`. |
| C-9 | `test_extract_actions_fills_missing_splits` | l. 345-346 | Appel direct `_extract_actions(df_with_only_dividends_col)`. | `result["splits"]` toutes valeurs `0.0`. |

### 8.4 Tests engagement #2 — exercice deux moitiés OR

| ID | Test name | Branche ciblée | Fixture symbolique | Assertion |
|---|---|---|---|---|
| E2-1 | `test_yfinance_returning_none_raises_after_retries` | l. 258 OR half `df is None` | yfinance mock returnant `None`. | `pytest.raises(RuntimeError, match="exhausted retries")`. |
| E2-2 | `test_from_cache_returns_none_when_cache_starts_after_request_start` | l. 202 OR half `idx_min > start` | `OHLCVCache` avec data couvrant `[T+5, T+30]`, `fetch_ohlcv` request `[T, T+30]` ⇒ `idx_min > start` ⇒ cache miss. | yfinance mock hit (fall-back réseau). |

### 8.5 Engagements vérifiés sur le plan

- **#1 symbolique** : 0 ticker / date / valeur numérique inventés hors fixtures `synthetic_daily` + factories existantes.
- **#2 anti-monotonicité** : 4 conditions composées exercées des deux côtés (cf. §7 récap).
- **#3 types exhaustifs** : `OHLCVBundle.metadata`, `frequency` Literal — aucun type Optional sous-spécifié dans les nouveaux paths.
- **#4-bis cohérence brief↔code** : 0 écart détecté pour cet audit (count tests match, source line count match).

---

---

## 9. Signaux Bucket A — STOP escalation

> **N/A — aucun Bucket A identifié à l'Étape 4.3.**

Lecture ligne par ligne du source `data/providers.py` (373 l.) effectuée sans
détection des symptômes typiques :

- ❌ Aucune comparaison inversée détectée.
- ❌ Aucun fallback retournant un default contradictoire avec la docstring (les fallbacks de `_from_cache` legacy l. 217-222, `_normalise_yf_frame` adj_close ← close l. 298-299, et `_extract_actions` columns missing l. 343-346 sont alignés avec la docstring du module qui décrit explicitement la stratégie de compatibility).
- ❌ Aucun oubli de `bool(...)` pertinent.
- ❌ Aucune incohérence entre les docstrings (Q7, adjustment strategy lock) et le corps du code.
- ❌ Aucune branche structurellement inatteignable contractuellement avec symptôme de bug — la seule entrée Bucket D (l. 192) est défensive vs caller, **explicitement documentée** comme guard double-protection.

Étapes 4.4 / 4.5 / 4.6 poursuivies normalement.

---

---

## 10. Validation finale (Étape 4.6)

### 10.1 Coverage post-audit (providers.py ciblé)

```
collected 27 items
tests\data\test_providers.py ...........................                 [100%]

Name                                  Stmts   Miss Branch BrPart  Cover   Missing
--------------------------------------------------------------------------------
src\trader_bot\data\providers.py        145      1     46      1  99.0%   192
============================= 27 passed in 2.27s ==============================
```

### 10.2 Cumul Phase 3b post-audit

```
TOTAL                                           2499     64    650     42  96.6%
============================ 572 passed in 11.99s =============================
```

(Suite complète `tests/` — 572 tests, +12 nouveaux pour cet audit, 0 régression.)

### 10.3 Synthèse

- Statement coverage final providers.py : **99.3 %** (144 / 145 stmt couverts)
- Branch coverage final providers.py : **97.8 %** (45 / 46 branches couvertes)
- Statement + branch combiné : **99.0 %** (vs baseline 88.0 % ⇒ **+11.0 pp**)
- Suite : **27 passed / 0 failed / 27 total** sur `tests/data/test_providers.py`
- Suite cumulée : **572 passed** (était 560 — +12 tests audit, 0 régression)
- Lint : **`ruff check` All checks passed** (1 I001 import order corrigé pendant l'audit)
- Cumul Phase 3b : **96.6 %** (vs 95.9 % post-pivot audit ⇒ **+0.7 pp**)
- **Cible 90 % atteinte : OUI** ✅ (99.0 % >> 90 %)
- **Plateau résiduel justifié Bucket D : 1 entrée** (ligne 192 — match parfait avec §7-D).
- **Engagement #6 acquitté : OUI** — ce rapport tient lieu de coverage report par fichier + justification écrite §7-D.

### 10.4 Mapping branches manquantes baseline → résolution

| Ligne baseline | Bucket | Résolu par | État final |
|---|---|---|---|
| 192 | **D** | (intentionnellement non testé — guard cache None doublement protégé par caller `fetch_ohlcv`) | ⚠️ plateau |
| 198 | C | `TestProvidersAuditN3.test_from_cache_returns_none_when_cached_ohlcv_is_empty` | ✅ couvert |
| 214-216 | B | `TestProvidersAuditN3.test_from_cache_modern_path_with_adj_close_column` | ✅ couvert |
| 292→294 | C | `TestProvidersAuditN3.test_normalise_yf_frame_no_rename_when_splits_already_present` | ✅ couvert |
| 295 | C | `TestProvidersAuditN3.test_normalise_yf_frame_coerces_non_datetime_index` | ✅ couvert |
| 299 | C | `TestProvidersAuditN3.test_normalise_yf_frame_falls_back_adj_close_to_close_when_missing` | ✅ couvert |
| 318 | C | `test_scale_to_adjusted_returns_copy_when_raw_empty` (top-level) | ✅ couvert |
| 332 | C | `test_resample_adj_close_to_weekly_returns_copy_when_empty` (top-level) | ✅ couvert |
| 341 | C | `test_extract_actions_no_cols_returns_empty_frame` (top-level) | ✅ couvert |
| 344 | C | `test_extract_actions_fills_missing_dividends` (top-level) | ✅ couvert |
| 346 | C | `test_extract_actions_fills_missing_splits` (top-level) | ✅ couvert |

**Engagement #2 — exercice deux moitiés des OR composés** :

| Test | OR half couvert |
|---|---|
| `TestProvidersAuditN3.test_yfinance_returning_none_raises_after_retries` | l. 258 first half `df is None` |
| `TestProvidersAuditN3.test_from_cache_returns_none_when_cache_starts_after_request_start` | l. 202 first half `idx_min > start` |

### 10.5 Note méta — I001 import order corrigé

Pendant l'écriture de `test_from_cache_returns_none_when_cached_ohlcv_is_empty`,
j'ai initialement placé `from unittest.mock import MagicMock` après le bloc
des imports `trader_bot`, ce qui violait la convention isort/ruff (stdlib
avant local). Ruff a relevé I001 et l'ordre a été rectifié (`unittest.mock`
en premier). Aucun impact métier.

### 10.6 Tests réseau intégration — statut conservé

Les 4 tests d'intégration yfinance (`test_aapl_2020_split_event_present`,
`test_back_adjustment_matches_yfinance_*`) **passent toujours** post-audit (0
modification, 0 régression). Aucun ajout de mock substituant ces tests
(interdit §13).

---

---

## 11. Zones structurellement candidates (orientation, non normatif)

> **Orientation Strategist pour faciliter Étape 4.2** — pas une liste
> exhaustive, pas une liste à cocher. Engagement #1 : la lecture brute
> de `--cov-report=term-missing` reste l'autorité.
>
> ⚠️ **Cohérence #4-bis (DEC-002)** : cette section décrit des zones
> structurelles **sans attribuer de couverture présumée**. Trader
> vérifie sur la sortie coverage brute.

### 11.1 `YFinanceProvider.fetch_ohlcv` (l. 107-179)

- Branche `use_cache and not refresh and self.cache is not None`
  (l. 134) — 3 sous-conditions, à exercer indépendamment.
- Cache hit → return cached + log debug (l. 137-138).
- Branche `freq == "weekly"` (l. 146-149) vs daily (l. 150-153).
- Branche `if self.cache is not None` (l. 165) — cache write side.

### 11.2 `_from_cache` (l. 184-232)

- `if self.cache is None: return None` (l. 191-192). Probable Bucket D
  (caller `fetch_ohlcv` court-circuite déjà l. 134 si cache None).
- `if cached is None: return None` (l. 194-195). Bucket B/C.
- `if ohlcv.empty: return None` (l. 197-198). Bucket B/C (cache vide).
- `if idx_min > start or idx_max < end: return None` (l. 202-203).
  Bucket B (cache range insuffisant — testable). Compound : à
  exercer des deux côtés (idx_min > start ET idx_max < end).
- `if "adj_close" in sliced.columns:` True path (l. 213-216) — cache
  moderne. Probablement couvert.
- Else branch (l. 217-222) — **legacy cache compatibility**, deux
  sous-cas :
  - `"close" in sliced.columns` → `adj_close = sliced["close"].copy()`
  - sinon → `adj_close = pd.Series(dtype=float)` (vraisemblable
    Bucket C, edge case).
  Candidat Bucket B (cache legacy testable via fixture cache sans
  colonne `adj_close`).

### 11.3 `_fetch_daily_with_retry` (l. 234-274)

- Boucle retry `for attempt in range(1, self.retries + 1)` (l. 244).
- `if df is None or df.empty: raise RuntimeError` (l. 258-260).
  Compound `df is None OR df.empty` : à exercer des deux côtés
  (engagement #2 anti-monotonicité).
- `except Exception as err:` (l. 262) → log warning + sleep + retry.
- `if attempt < self.retries: time.sleep(...)` (l. 271-272).
- `raise RuntimeError(...) from last_err` (l. 273-274) — retries
  exhaustées. Probablement couvert par `test_retries_exhausted_raises`.

### 11.4 `_normalise_yf_frame` (l. 280-300)

- `if isinstance(df.columns, pd.MultiIndex):` (l. 287-289) —
  flatten MultiIndex. Probable Bucket B/C (testable via DataFrame
  mock avec MultiIndex).
- `if "stock_splits" in out.columns and "splits" not in out.columns:`
  (l. 292-293) — rename. Compound à exercer.
- `if not isinstance(out.index, pd.DatetimeIndex):` (l. 294-295) —
  coercion via `pd.to_datetime`. Bucket B/C.
- `out.index = out.index.tz_localize(None)` (l. 296) — pas de
  branche, mais peut lever si index déjà tz-naive (selon pandas
  version). À surveiller.
- `if "adj_close" not in out.columns and "close" in out.columns:`
  (l. 298-299) — fallback adj_close ← close. Compound à exercer.

### 11.5 `_scale_to_adjusted` (l. 303-324)

- `if raw.empty: return raw.copy()` (l. 317-318) — Bucket B/C
  (testable via DataFrame vide).
- Boucle `for col in ("open", "high", "low", "close"):` (l. 322-323).
  Pas de branche.

### 11.6 `_resample_adj_close_to_weekly` (l. 327-334)

- `if adj_close.empty: return adj_close.copy()` (l. 331-332).
  Bucket B/C.

### 11.7 `_extract_actions` (l. 337-349)

- `cols = [c for c in (...) if c in df.columns]` (l. 339).
- `if not cols: return pd.DataFrame(...)` (l. 340-341) — aucune des
  deux colonnes présente. Bucket B/C.
- `if "dividends" not in actions.columns:` (l. 343-344) —
  one-column-only fallback. Bucket B/C.
- `if "splits" not in actions.columns:` (l. 345-346) — symétrique.
  Bucket B/C.
- Filtrage final `mask = (dividends != 0) | (splits != 0)` (l. 348).
  Branche all-zero events filtered. Bucket B/C.

### 11.8 `_resample_actions_to_weekly` (l. 352-370)

- `if actions.empty: return actions.copy()` (l. 357-358). Bucket B/C.
- Compound resampling logic (compound product for splits, sum for
  dividends).

### 11.9 Points d'attention #4-bis

- 4 tests top-level `test_*` font appel réseau yfinance (AAPL/MSFT/NVDA
  cas-tests). Si l'environnement de session est offline ou
  rate-limited, ils peuvent échouer ou être skipped — **noter le
  statut §5 sans le considérer comme régression**.
- Mock `yfinance.download` : convention à observer dans les tests
  existants pour ne pas inventer une nouvelle approche.
- ⚠️ Cette section est purement exploratoire. Classification
  définitive vient du `term-missing` Étape 4.1 + 4.2.

---

## 12. Livrable attendu de l'agent Trader

À l'issue de l'audit, dans cet ordre :

1. Ce fichier `docs/audits/audit_providers.md` complété sections §5
   à §10 (et §9 si Bucket A).
2. Si Étape 4.5 effectuée : commit séparé sur
   `tests/data/test_providers.py` avec message
   `test(providers): cover bucket B+C branches — audit N+3`.
   Ne pas modifier `src/trader_bot/data/providers.py` (interdit
   strict, voir §13).
3. Append message court dans `bridge/inbox-strategist.md` pointant
   vers le rapport, indiquant verdict : `ACCEPTANCE READY` /
   `WORK REQUIRED` / `BLOQUÉ`.
4. Hash du commit produit (s'il y a lieu) reporté dans le message.
5. État working tree final propre.

---

## 13. Interdits stricts

- ❌ Modifier `src/trader_bot/data/providers.py` (logique métier
  protégée, signal Bucket A → STOP escalation).
- ❌ Modifier `src/trader_bot/data/cache.py` (helper de cache
  externe, hors scope).
- ❌ Modifier `src/trader_bot/data/indicators.py` (importé pour
  `OHLCV_COLUMNS` + `resample_to_weekly`, hors scope).
- ❌ Modifier `src/trader_bot/utils/timeframes.py` (importé pour
  `Frequency` + `validate_frequency`, hors scope).
- ❌ Modifier `configs/strategy_shl_us_v1.1.yaml`.
- ❌ Modifier `_DEFAULT_RETRIES` / `_DEFAULT_BACKOFF_S` /
  `_DEFAULT_TIMEOUT_S` constantes module-level. Pour les tests
  qui en ont besoin : passer les valeurs custom au constructeur
  `YFinanceProvider(retries=…, backoff_s=…, timeout_s=…)`.
- ❌ Générer de nouveaux fichiers parquet dans `tests/fixtures/`
  sans validation explicite Jean-Yves (engagement #1). Préférer
  DataFrame in-memory + `tmp_path` pytest pour les caches synthétiques.
- ❌ Faire des appels yfinance réels dans les nouveaux tests Bucket
  B/C : **mock impératif**. Les 4 tests top-level d'intégration
  existants restent inchangés.
- ❌ Reclasser un Bucket A en Bucket B/C/D pour "débloquer" l'audit.
- ❌ Skip / xfail / pragma `no cover` sans justification écrite §7
  acceptée par Strategist en review #4-bis.
- ❌ Utiliser la commande coverage `--cov=src/trader_bot/...` ou
  `--cov=trader_bot.data.providers` (cf. **DEC-001**, forme imposée
  `--cov=src`).
- ❌ Utiliser `×` U+00D7 dans docstrings/commentaires ; préférer
  ` * ` ASCII (cf. **DEC-003** RUF002).
- ❌ `git push` sans validation Jean-Yves (réservée Strategist
  terminal local — GF-1).
- ❌ Toute opération destructive Git (cf. **GF-1**).

---

## 14. Engagements applicables

- **#1** Briefs symboliques — pas d'invention de fixtures à ce stade ;
  préférer DataFrame in-memory + `tmp_path` pour caches synthétiques.
- **#2** Anti-monotonicité — conditions composées à exercer des deux
  côtés :
  - `df is None or df.empty` (l. 258).
  - `idx_min > start or idx_max < end` (l. 202).
  - `"stock_splits" in out.columns and "splits" not in out.columns`
    (l. 292).
  - `"adj_close" not in out.columns and "close" in out.columns`
    (l. 298).
- **#3** Types exhaustifs — `OHLCVBundle.metadata: dict[str, Any]`,
  `frequency: Frequency` Literal `"daily" | "weekly"` ; les fallbacks
  legacy doivent retourner des types cohérents avec la signature.
- **#4** Cohérence interne du brief — relue avant exécution.
- **#4-bis** Cohérence brief↔code — tout écart entre ce brief et
  l'observation concrète signalé en début de rapport. **Application
  DEC-002** : ce brief n'attribue pas de couverture présumée ;
  Trader vérifie sur sortie coverage brute.
- **#6** Coverage report par fichier au handoff — ce rapport remplit
  l'engagement #6 pour `data/providers.py`.

---

## 15. Verdict final

```
=== Audit data/providers.py — verdict session N+3 ===
Coverage initial : 88.0 % (probe IDEA-020 du 4 mai 2026)
Coverage final   : 99.0 % (statement + branch combiné)
Buckets : A=0 B=1 C=9 D=1
Tests ajoutés    : 12 (Bucket B=1 modern cache, Bucket C=9 fallback/empty
                  guards, +2 engagement #2 OR-half explicit)
Cible 90 %       : ATTEINTE LARGEMENT (99.0 % >> 90 %)
Plateau résiduel : 1.0 % (1 ligne Bucket D doublement protégée justifiée §7-D)
Engagement #6    : OK (rapport coverage par fichier + justification §7-D)
Suite            : 572 passed / 0 failed / 0 régression
Lint             : ruff All checks passed
Verdict          : ACCEPTANCE READY
```

### Notes complémentaires

- **Bucket A = 0** ⇒ aucune escalation, audit terminé en autonomie.
- **Engagement #4-bis** : 0 écart matériel signalé § 5.1 (count tests match brief, source line count match). 0 divergence métier.
- **Engagement #1** : 0 ticker / date / valeur numérique inventés ; tous les tests synthétiques utilisent `synthetic_daily` fixture conftest existante ou DataFrame in-memory minimal. **0 nouveau parquet** (interdit §13).
- **Engagement #2** : 4 conditions composées exercées des deux côtés (cf. §7 récap + 10.4 mapping). 2 tests additionnels (E2-1, E2-2) au-delà des Bucket B/C pour conformité stricte.
- **Engagement #3** : `OHLCVBundle` schema préservé ; `Frequency` Literal exhaustif ; aucun Optional sous-spécifié dans les nouveaux paths.
- **DEC-001 dette procédurale** : `--cov=src` utilisé exclusivement (forme imposée).
- **DEC-002 correction procédurale** : count tests via `pytest --collect-only -q`, brief §11 sans présomption de couverture.
- **DEC-003 RUF002** : 0 caractère `×` U+00D7 dans les nouveaux tests ; 1 I001 import order corrigé en aval (cf. §10.5) — pas RUF002.
- **Plateau Bucket D = 1 entrée** : ligne 192 (`_from_cache` cache None guard) — guard défensif doublement protégé par le caller `fetch_ohlcv`. Match parfait entre la classification théorique §7-D et la mesure observée §10.

---

*Brief audit `data/providers.py` rédigé par Claude Strategist, session
N+3, 10 mai 2026. Discipline non-overlap : Trader exécute, Strategist
attend en stand-by jusqu'à append `bridge/inbox-strategist.md`.*
