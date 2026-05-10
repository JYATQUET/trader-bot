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

## 5. Mesure baseline (à remplir Étape 4.1)

> *À remplir par l'agent Trader. Coller la sortie brute
> `--cov-report=term-missing` ci-dessous (filtrée sur la ligne
> `providers.py`).*

```
<sortie pytest --cov à coller>
```

Synthèse :
- Statement coverage : __ %
- Branch coverage : __ %
- Stmt couverts : __ / __
- Branch couverts : __ / __
- Tests réseau : __ passed / __ skipped / __ xfail (notamment
  `test_aapl_2020_split_event_present`,
  `test_back_adjustment_matches_yfinance_*`).

Acquittements pre-code review #4-bis (avant audit) :
- Source `providers.py` = __ lignes (attendu 373) ✅/❌
- Tests `test_providers.py` = __ tests collectés via
  `pytest --collect-only -q` ✅/❌
- HEAD pré-audit : `<hash>`

### Écart brief↔code signalé (engagement #4-bis, si applicable)

> Section à remplir si écart procédural ou divergence de forme entre
> ce brief et la mesure observée.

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
- Suite : __ passed / __ failed / __ skipped / __ total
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

## 15. Format du verdict final (template)

À reporter en §10 et résumer dans le message inbox-strategist :

```
=== Audit data/providers.py — verdict session N+3 ===
Coverage initial : 88.0 % (probe IDEA-020)
Coverage final   : __ %
Buckets : A=__ B=__ C=__ D=__
Tests ajoutés    : __
Cible 90 %       : ATTEINTE / NON-ATTEINTE
Plateau résiduel : __ % (Bucket D justifié)
Engagement #6    : OK
Suite            : __ passed / __ failed / __ skipped / __ total
Lint             : ruff All checks passed / ECHEC
Verdict          : ACCEPTANCE READY / WORK REQUIRED / BLOQUÉ
```

---

*Brief audit `data/providers.py` rédigé par Claude Strategist, session
N+3, 10 mai 2026. Discipline non-overlap : Trader exécute, Strategist
attend en stand-by jusqu'à append `bridge/inbox-strategist.md`.*
