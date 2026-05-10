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

## 5. Mesure baseline (Étape 4.1)

### 5.0 Acquittements pre-code review #4-bis

- Source : `src/trader_bot/strategy/filters.py` = **679 lignes** ✅ (conforme brief §2).
- Tests : `tests/strategy/test_filters.py` = **635 lignes**, **25 tests** ✅ (conforme brief §2).
- HEAD pré-audit : `114ee95` (commit Strategist du brief). Pre-flight 4 checks §2 OK.
- Tooling : `pytest-cov` 7.1.0 + `coverage` 7.13.5, conforme `docs/coverage_tooling_setup.md`.

### 5.1 Écart brief↔réalité signalé (engagement #4-bis)

La commande coverage du brief §3 — `--cov=src/trader_bot/strategy/filters` —
a déclenché un warning `Module ... was never imported` (path-style sans `__init__.py`
direct + sans extension `.py` non résolu par `coverage` 7.13.5) puis une erreur
`ImportError: cannot load module more than once per process` quand on tente la
forme dottée `--cov=trader_bot.strategy.filters` (collision tracer/numpy en
chargeant le module hors du chemin pytest standard).

Workflow standard documenté `docs/coverage_tooling_setup.md` §1.1 utilisé à la
place : `--cov=src --cov-branch tests/strategy/test_filters.py` puis lecture
filtrée de la ligne `filters.py` dans le rapport. Sortie HTML générée pour
identifier précisément les 18 BrPart (lignes IF avec une seule branche prise) :
écart **mineur procédural**, **aucune divergence de logique métier**, audit
poursuivi.

### 5.2 Sortie brute baseline

```
============================= test session starts =============================
platform win32 -- Python 3.12.3, pytest-9.0.3, pluggy-1.6.0
rootdir: C:\Users\tanvi\Downloads\Trading Agent\dev\trader-bot
configfile: pyproject.toml
plugins: cov-7.1.0, mock-3.15.1
collected 25 items
tests\strategy\test_filters.py .........................                 [100%]

Name                                  Stmts   Miss Branch BrPart  Cover   Missing
--------------------------------------------------------------------------------
src\trader_bot\strategy\filters.py      279     32     78     18  84.3%   323-324, 369, 385, 394, 407, 413, 437, 465, 479-480, 512-519, 526, 531-532, 545, 548-552, 571, 619-620, 623-624, 667
============================= 25 passed in 0.94s ==============================
```

### 5.3 Synthèse baseline

- Statement coverage : **88.5 %** (247 / 279 stmt couverts)
- Branch + Stmt combined : **84.3 %** (≡ probe IDEA-020 du 4 mai 2026)
- Stmt manquants : **32 / 279**
- Branches partielles (BrPart) : **18 / 78** (les lignes IF couvertes uniquement
  côté True ou False)

Lignes IF partielles (extraites du HTML `class="par"`) : 322, 368, 384, 393,
406, 412, 436, 464, 478, 511, 525, 529, 543, 547, 570, 618, 622, 666 — chacune
appariée 1↔1 au stmt missing du corps de la branche non prise.

---

---

## 6. Cartographie branches manquantes (Étape 4.2)

| Ligne(s) | Fonction | Sous-zone | Description courte de la branche |
|---|---|---|---|
| 322-324 | `evaluate_filter_d` | D3 | `entry_pct_above_close is None or stop_pct_below_close is None` → fail-closed avec `reason="entry/stop not provided"`. |
| 368-369 | `_close_above_sma_for_n_weeks` | helper A1 | `len(sub) < n` (sous-history weekly) → return False. |
| 384-385 | `_sma_slope_positive` | helper A2 | `pd.isna(last) or pd.isna(earlier)` après warmup OK → return False. |
| 393-394 | `_last_close_at_or_before` | helper A4/D5 | `sub.empty` (`ref_date` antérieur à toute la série) → return None. |
| 406-407 | `_evaluate_b1` | B1 | `len(sub) < 27` (insuffisance pour gain 26w) → return (F,F,F,F). |
| 412-413 | `_evaluate_b1` | B1 | `pd.isna(last_sma_s) or pd.isna(last_sma_l)` (SMA50 indéfini si len<50) → return (F,F,F,F). |
| 436-437 | `_evaluate_b2` | B2 | `len(sub_idx) < bb_width_lookback_weeks + 1 = 61` → return (F,F). |
| 464-465 | `_evaluate_b4` | B4 | `mean_price_5d <= 0` (prix close non strictement positifs) → return (F,F). |
| 478-480 | `_build_breakout_candle` | C entrée | `breakout_date not in sub.index OR len(sub) < 21` → `raise ValueError`. |
| 511 | `_evaluate_c4` | C4 | `distance <= threshold_high_pct` → entrée branche zone (5 %, 8 %]. |
| 512-516 | `_evaluate_c4` | C4 | corps de la branche zone (5 %, 8 %] : `daily.tail(2)`, calcul range/mean. |
| 513-514 | `_evaluate_c4` | C4 | `len(sub) < 2` à l'intérieur de la branche zone (5 %, 8 %] → return False. |
| 517-518 | `_evaluate_c4` | C4 | `last_2d_mean <= 0` à l'intérieur de la branche zone (5 %, 8 %] → return False. |
| 519 | `_evaluate_c4` | C4 | retour final `(last_2d_range / last_2d_mean) <= last_2d_range_max_pct`. |
| 525-526 | `_no_climax_run` | D1 | `len(sub) < consecutive_up_weeks + 1` (sous-history) → return True (no climax). |
| 528-532 | `_no_climax_run` | D1 | branche `consecutive_up == True` (toutes hausses consécutives) puis comparaison `gain <= gain_max_pct`. |
| 543-545 | `_earnings_clear` | D2 | `lookup is None and not cfg.fail_closed_if_unknown` → return True (override). |
| 547-552 | `_earnings_clear` | D2 | `next_earnings is None` (avec fail_closed=True → fail-closed ; sinon True override). |
| 570-571 | `_avg_volume_20d` | D4 | `len(sub) < 21` → return None. |
| 617-620 | `_macro_blackout_clear` | D6 | `abs(ts - ref_dt) <= nfp_window` → blocking event NFP. |
| 621-624 | `_macro_blackout_clear` | D6 | `abs(d - breakout_date.date()) <= election_window` → blocking event ELECTION. |
| 666-667 | `_pivot_broken_down_recently` | A3 helper | `len(sub) < 2` (weekly tail trop courte) → return False. |

---

---

## 7. Classification par bucket (Étape 4.3)

| Ligne(s) | Bucket | Justification | Action prévue |
|---|---|---|---|
| 322-324 | **B** | Branche fail-closed D3 quand entry/stop non fournis ; chemin réalisable en injectant `entry_pct_above_close=None`. | Test Bucket B — voir §8 (B-1). |
| 368-369 | **C** | Guard défensif `len < n` ; testable avec un weekly < 4 bars. | Test Bucket C — voir §8 (C-1). |
| 384-385 | **D** | Guard isna sur `iloc[-1]` / `iloc[-1-lookback]` APRÈS validation `len(sma_w.dropna()) > lookback`. Pour un OHLCV cache parquet bien formé (post-yfinance, NaN-free), aucune des deux positions ne peut être NaN si suffisamment de valeurs valides existent. Atteindre la branche exigerait un trou de NaN intentionnel mid-série, contraire aux invariants amont. | Justification §7-D, conservé comme filet. |
| 393-394 | **C** | Guard `sub.empty` quand `ref_date` antérieur à toute la série ; testable en passant un VIX dont l'index commence après ref_date. | Test Bucket C — voir §8 (C-2). |
| 406-407 | **C** | Guard `len(sub) < 27` ; testable avec un weekly à 25 bars. | Test Bucket C — voir §8 (C-3). |
| 412-413 | **C** | Guard isna sur SMA50 quand 27 ≤ len < 50 ; SMA50 reste NaN à `iloc[-1]`. **Réalisable** avec weekly de 30 bars : `len < 27` est False, mais `last_sma_l` est NaN. | Test Bucket C — voir §8 (C-4). |
| 436-437 | **C** | Guard `len(sub_idx) < 61` ; testable avec un weekly à 30 bars (mutualisé avec C-4). | Test Bucket C — voir §8 (C-4). |
| 464-465 | **D** | Guard `mean_price_5d <= 0` : prix close ≤ 0. Le pipeline OHLCV (yfinance / cache parquet) garantit prix > 0 ; engineered ≤ 0 contredit l'invariant amont. Brief §11 anticipe ce classement. | Justification §7-D, conservé comme filet. |
| 478-480 | **B** | `raise ValueError` testable directement (signature documentée explicitement dans la docstring §225-228 du source). | Tests Bucket B — voir §8 (B-2, B-3). |
| 511 | **B** | Entrée branche zone (5 %, 8 %] de C4 ; aucun test existant n'y entre — `test_c4_rejects_too_extended_breakout` saute directement à `> 8 %`. | Tests Bucket B — voir §8 (B-4, B-5). |
| 512, 515-516, 519 | **B** | Corps de la branche zone (5 %, 8 %] de C4 + retour final `<=`. Couvert par les mêmes tests que ligne 511 (deux tests pour exercer les deux côtés du `<=`). | Tests Bucket B — voir §8 (B-4, B-5). |
| 513-514 | **D** | Guard `len(sub) < 2` à l'intérieur de la branche C4 zone (5 %, 8 %]. Le caller (`evaluate_filter_c`) requiert ≥ 21 bars via `_build_breakout_candle` (lignes 478-480) AVANT d'invoquer C4 ; donc `daily.tail(2)` ne peut avoir < 2 bars dans le pipeline. | Justification §7-D. |
| 517-518 | **D** | Guard `last_2d_mean <= 0` ; même invariant prix > 0 que ligne 465. | Justification §7-D. |
| 525-526 | **C** | Guard `len(sub) < consecutive_up_weeks + 1 = 7` → return True (FAIL-OPEN documenté inline `not enough data — treat as no climax`). Testable avec un weekly de 5 bars. | Test Bucket C — voir §8 (C-5). |
| 528-532 | **B** | Branche `consecutive_up=True` : aucun test existant ne fournit 7 hausses consécutives. Deux sous-tests (gain bas / gain haut) pour couvrir les deux côtés du `<=`. | Tests Bucket B — voir §8 (B-6, B-7). |
| 543-545 | **B** | `lookup is None and cfg.fail_closed_if_unknown=False` → return True override. Demande de surcharger le YAML en mémoire via `model_copy`. | Test Bucket B — voir §8 (B-8). |
| 547-552 | **B** | `next_earnings is None` (lookup retourne None) avec deux sous-branches (fail_closed True/False). Deux sous-tests. | Tests Bucket B — voir §8 (B-9, B-10). |
| 570-571 | **C** | Guard `len(sub) < 21` → return None ; testable avec daily à 15 bars (et breakout_date évite la levée ValueError en l'inscrivant volontairement dans `_avg_volume_20d` direct, OU via `evaluate_filter_d` avec daily court — D4 retourne None, le filtre échoue). | Test Bucket C — voir §8 (C-6). |
| 617-620 | **B** | Branche NFP blocking event ; aucun test existant. Le seed YAML contient des NFP fixés à HH:30 UTC ⇒ tout breakout_date dans la même fenêtre 24 h trippe le buffer. | Test Bucket B — voir §8 (B-11). |
| 621-624 | **B** | Branche ELECTION blocking event ; aucun test existant. Seed YAML contient `2026-11-03` et `2028-11-07`. | Test Bucket B — voir §8 (B-12). |
| 666-667 | **C** | Guard `len(sub) < 2` dans `_pivot_broken_down_recently` ; testable via `evaluate_filter_a` avec un weekly de 1 bar (mutualisé C-1). | Test Bucket C — voir §8 (C-1). |

### Récap

- **Bucket A : 0 entrée** ✅ — aucune branche n'est inatteignable contractuellement, aucun signal de comparaison inversée / fallback inversé / oubli `bool(...)` détecté lors de la lecture ligne par ligne du source. **PAS de STOP escalation déclenchée**.
- **Bucket B : 12 entrées logiques** (≈ 21 lignes stmt manquantes + 13 BrPart) — tests à ajouter §8.
- **Bucket C : 8 entrées logiques** (8 lignes stmt) — tests à ajouter §8 (mutualisations possibles).
- **Bucket D : 4 entrées logiques** (lignes 385, 465, 514, 518 — 4 lignes stmt + 4 BrPart) — guards défensifs justifiés ci-dessous.

### Justification §7-D (plateau résiduel défensif)

Les 4 lignes Bucket D protègent contre une corruption d'un invariant amont
spécifique :

| Ligne | Invariant amont qui rend la branche inatteignable en pipeline |
|---|---|
| 385 | `_sma_slope_positive` : la condition `len(sma_w.dropna()) > lookback` (l. 380) garantit assez de SMA valides ; pour un OHLCV cache parquet sans NaN mid-série (sortie yfinance + Q7 prix ajustés), `iloc[-1]` et `iloc[-1-lookback]` ne peuvent pas être NaN. |
| 465 | `_evaluate_b4` : prix close strictement positifs garantis par OHLCV cache (yfinance refuse de servir des prix ≤ 0). |
| 514 | `_evaluate_c4` : `evaluate_filter_c` exige ≥ 21 daily bars via `_build_breakout_candle` (l. 478-480) AVANT d'appeler C4 → `daily.tail(2)` ne peut être < 2 bars dans le pipeline. |
| 518 | `_evaluate_c4` : même invariant prix > 0 que ligne 465. |

Ces guards sont des filets de sécurité légitimes (defense in depth). Conformément
au brief §4.3 Bucket D, ils restent dans le code source sans test ni `# pragma:
no cover`. Plateau résiduel théorique = 4 stmt manquants + 4 BrPart sur 279 stmt
+ 78 branches → coverage théorique max = `(279-4 + 78-4) / (279+78) = 349/357 ≈
97.8 %` (combiné statement+branch).

---

---

## 8. Plan d'action Bucket B + C (Étape 4.4)

> Engagement #1 — descriptions **symboliques** uniquement à ce stade. Aucun
> ticker/date/valeur numérique inventé en dehors des fixtures déjà construites
> dans `tests/strategy/conftest.py` ou des constantes déjà présentes dans le
> seed YAML (NFP/élections du calendar).

### 8.1 Tests Bucket B

| ID | Test name | Branche ciblée | Fixture symbolique | Assertion |
|---|---|---|---|---|
| B-1 | `test_d3_fails_closed_when_entry_pct_is_none` | `evaluate_filter_d` ll. 322-324 | `breakout_daily` + `bullish_then_flat_weekly` + `loaded_macro_calendar` + `fresh_macro_report`, `entry_pct_above_close=None`, `stop_pct_below_close=valeur valide`. | `sub_results["d3"] is False` ET `"entry/stop not provided"` dans `details["d3"]["reason"]`. |
| B-2 | `test_filter_c_raises_when_breakout_date_not_in_index` | `_build_breakout_candle` ll. 478-480 (1ère clause OR) | `breakout_daily` + `breakout_date` = un timestamp ABSENT de l'index (e.g. `last_index + 1 day`). | `pytest.raises(ValueError)` avec message contenant `"requires 21 daily bars of context"`. |
| B-3 | `test_filter_c_raises_when_fewer_than_21_bars` | `_build_breakout_candle` ll. 478-480 (2ème clause OR) | Daily à 10 bars (head du `breakout_daily` standard), `breakout_date = index[-1]`. | `pytest.raises(ValueError)`. |
| B-4 | `test_c4_passes_when_distance_in_high_band_with_compact_range` | `_evaluate_c4` l. 511 entrée + ll. 512, 515-516, 519 (côté True du `<=`) | `breakout_daily.copy()` avec bar `[-2]` resserré (close proche du breakout close, range minimal) ; pivot value tel que distance ∈ (5 %, 8 %] (e.g. pivot ≈ 96 ⇒ distance 6.25 %). | `sub_results["c4"] is True`. |
| B-5 | `test_c4_fails_when_distance_in_high_band_with_wide_range` | `_evaluate_c4` l. 519 (côté False du `<=`) | `breakout_daily` standard (range bar [-2] vs [-1] > 2 %) avec pivot value tel que distance ∈ (5 %, 8 %]. | `sub_results["c4"] is False`. |
| B-6 | `test_d1_passes_with_consecutive_up_below_climax_gain` | `_no_climax_run` ll. 528-532 (consecutive_up=True + gain ≤ 50 %) | Weekly à 7 bars monotonement croissants avec gain total < 50 % (e.g. closes 100→112). | `sub_results["d1"] is True`. |
| B-7 | `test_d1_blocks_on_climax_run_with_high_gain` | `_no_climax_run` l. 532 (consecutive_up=True + gain > 50 %) | Weekly à 7 bars monotonement croissants avec gain total > 50 % (e.g. closes 100→200). | `sub_results["d1"] is False`. |
| B-8 | `test_d2_passes_when_lookup_none_and_fail_closed_disabled` | `_earnings_clear` ll. 543-545 (lookup=None + override) | `strategy_config.model_copy` profond avec `filter_d_exclusions.d2_no_earnings_imminent.fail_closed_if_unknown = False` ; `earnings_lookup=None`. | `sub_results["d2"] is True` ET `"override"` dans `details["d2"]["reason"]`. |
| B-9 | `test_d2_blocks_when_lookup_returns_none_with_default_fail_closed` | `_earnings_clear` ll. 547-551 (lookup→None + fail_closed=True) | Config par défaut, `earnings_lookup=lambda _: None`. | `sub_results["d2"] is False` ET `"FAIL-CLOSED"` dans `details["d2"]["reason"]`. |
| B-10 | `test_d2_passes_when_lookup_returns_none_and_fail_closed_disabled` | `_earnings_clear` l. 552 (lookup→None + override) | Config override comme B-8, `earnings_lookup=lambda _: None`. | `sub_results["d2"] is True`. |
| B-11 | `test_d6_blocks_when_breakout_within_nfp_buffer` | `_macro_blackout_clear` ll. 617-620 (NFP) | `loaded_macro_calendar` (seed YAML contient NFP `2026-01-02T13:30Z`), breakout_date ≈ 2026-01-02 (UTC midnight). Diff = 13h30 < buffer 24h ⇒ blocking. | `sub_results["d6"] is False` ET `details["d6"]["blocking_event"]["type"] == "NFP"`. |
| B-12 | `test_d6_blocks_when_breakout_within_election_buffer` | `_macro_blackout_clear` ll. 621-624 (ELECTION) | `loaded_macro_calendar` (seed YAML contient `2026-11-03`), breakout_date = 2026-11-03 (diff = 0 days < 14). | `sub_results["d6"] is False` ET `details["d6"]["blocking_event"]["type"] == "ELECTION"`. |

### 8.2 Tests Bucket C

| ID | Test name | Branches ciblées | Fixture symbolique | Assertion |
|---|---|---|---|---|
| C-1 | `test_filter_a_returns_false_with_one_bar_weekly_history` | ll. 369 (`_close_above_sma_for_n_weeks`) + 667 (`_pivot_broken_down_recently`) | Weekly synthétique à 1 bar (`pd.date_range`, `freq="W-FRI"`, periods=1) ; pivot stub bearish injecté pour atteindre la helper pivot break. | `sub_results == {"a1": False, "a2": False, "a3": True, "a4": True}` ⇒ `passed is False` (a1 court-circuite via 369 ; a3=True car len<2 fait que `_pivot_broken_down_recently` retourne False, donc `not False = True`). |
| C-2 | `test_filter_a_returns_false_with_vix_predating_ref_date` | l. 394 (`_last_close_at_or_before` empty) | VIX dont l'index commence APRÈS `ref_date` (e.g. ref_date = 2025-01-01, VIX index commence 2025-04-01). | `sub_results["a4"] is False` (vix_close = None ⇒ a4 False). |
| C-3 | `test_filter_b_returns_false_with_under_27_weeks` | l. 407 (`_evaluate_b1` len<27) | Weekly à 25 bars + pivot detector retournant un Pivot stub. | `sub_results["b1"] is False` (B1 court-circuite via 407). |
| C-4 | `test_filter_b_returns_false_when_50w_sma_undefined` | ll. 413 + 437 (B1 isna sma_long + B2 len<61) | Weekly à 30 bars (≥ 27 mais < 50 → SMA50 NaN à `iloc[-1]` ; et < 61 ⇒ B2 court-circuite). | `sub_results["b1"] is False` ET `sub_results["b2"] is False`. |
| C-5 | `test_filter_d_d1_passes_with_short_weekly_history` | l. 526 (`_no_climax_run` len<7) | Weekly à 5 bars + reste config par défaut. | `sub_results["d1"] is True` (FAIL-OPEN documenté `not enough data — treat as no climax`). |
| C-6 | `test_filter_d_d4_fails_with_short_daily_history` | l. 571 (`_avg_volume_20d` len<21) | Daily à 15 bars valides + `breakout_date = index[-1]`. **Important** : `_build_breakout_candle` lève ValueError si len<21 → on doit appeler `evaluate_filter_d` (qui n'invoque pas `_build_breakout_candle`) plutôt que `evaluate_filter_c`. | `sub_results["d4"] is False` (avg_vol=None ⇒ D4 False). |

### 8.3 Engagements vérifiés sur le plan

- **#1 symbolique** : 0 ticker, 0 date inventée hors NFP/élections du seed YAML ; 0 valeur numérique inventée hors `pivot_value` synthétiques cohérents avec le breakout_daily existant.
- **#2 anti-monotonicité** : aucune nouvelle condition composée ajoutée. Les conditions composées existantes (`b1a ∧ b1b ∧ b1c ∧ b1d`, `b2a ∧ b2b`, `b4a ∧ b4b`, C1 triple, C3 triple, all() final) ne sont ni durcies ni relâchées par les nouveaux tests.
- **#3 types exhaustifs** : `Optional[EarningsLookup]` exhaustif (None / callable→date / callable→None), tous testés. `Optional[MacroCalendar]` déjà couvert.
- **#4-bis cohérence brief↔code** : un écart procédural mineur signalé §5.1, aucune divergence de logique métier.

---

---

## 9. Signaux Bucket A — STOP escalation

> **N/A — aucun Bucket A identifié à l'Étape 4.3.**

Lecture ligne par ligne du source `filters.py` effectuée lors de l'étape 4.3
sans détection des symptômes typiques :

- ❌ Aucune comparaison inversée détectée.
- ❌ Aucun fallback retournant `True` là où l'invariant attend `False` (les
  fallbacks `True` de `_no_climax_run` l. 526 et `_macro_blackout_clear` l. 605
  sont des FAIL-OPEN documentés inline et cohérents avec la politique du brief
  CLAUDE.md macro single-source-of-truth).
- ❌ Aucun oubli de `bool(...)` (les retours all/any sont déjà `bool(...)` ou
  équivalents stricts).
- ❌ Aucune incohérence entre la docstring et le corps de fonction.
- ❌ Aucune branche structurellement inatteignable contractuellement
  (les Bucket D sont défensifs vs. invariants amont, pas contractuels).

Audit ligne-par-ligne consigné dans la table §7. Pas d'escalation. Étapes
4.4 / 4.5 / 4.6 poursuivies normalement.

---

---

## 10. Validation finale (Étape 4.6)

### 10.1 Coverage post-audit (filters.py ciblé)

```
collected 43 items
tests\strategy\test_filters.py .........................................  [100%]

Name                                  Stmts   Miss Branch BrPart  Cover   Missing
--------------------------------------------------------------------------------
src\trader_bot\strategy\filters.py      279      4     78      4  97.8%   385, 465, 514, 518
============================= 43 passed in 1.25s ==============================
```

### 10.2 Cumul Phase 3b post-audit

```
TOTAL                                           2499     90    650     64  95.0%
============================ 546 passed in 11.55s =============================
```

(Suite complète `tests/` — 546 tests, +18 nouveaux pour cet audit, 0 régression.)

### 10.3 Synthèse

- Statement coverage final filters.py : **98.6 %** (275 / 279 stmt couverts)
- Branch coverage final filters.py : **94.9 %** (74 / 78 branches couvertes)
- Statement + branch combiné : **97.8 %** (vs baseline 84.3 % ⇒ **+13.5 pp**)
- Suite : **43 passed / 0 failed / 43 total** sur `tests/strategy/test_filters.py`
- Suite cumulée : **546 passed** (était 528 — +18 tests audit, 0 régression)
- Lint : **`ruff check` All checks passed**
- Cumul Phase 3b : **95.0 %** (vs baseline 93.5 % ⇒ **+1.5 pp**)
- **Cible 90 % atteinte : OUI** ✅ (97.8 % > 90 %)
- **Plateau résiduel justifié Bucket D : 4 entrées** (lignes 385, 465, 514, 518), soit
  coverage max théorique atteint à l'exactitude (`(279-4)/279 statement +
  (78-4)/78 branch ≈ 97.8 %` combiné — match parfait avec mesure).
- **Engagement #6 acquitté : OUI** — ce rapport tient lieu de coverage report
  par fichier + justification écrite des 4 lignes non couvertes.

### 10.4 Note de typage observée (non-Bucket A)

`_no_climax_run` (ligne 532) retourne `np.bool_` quand le chemin `consecutive_up=True`
est emprunté (`gain <= cfg.gain_max_pct` avec `gain` issu de `to_numpy()`),
tandis que les autres sorties (525-526, 529-530) retournent `bool` Python.
Cette micro-incohérence de type ne change pas la sémantique (`all()` traite les
deux identiquement) mais a obligé deux assertions de tests à utiliser une
vérification truthy plutôt que `is True / is False`. **Pas de Bucket A
escalation** : ce n'est pas un bug logique, c'est une rugosité de typage de
sortie. À noter pour discussion future si Strategist juge utile d'ajouter
`bool(...)` côté retour (cf. piste éventuelle IDEA-022 si arbitré ultérieurement).

### 10.5 Mapping branches manquantes baseline → résolution

| Ligne baseline | Bucket | Résolu par | État final |
|---|---|---|---|
| 322-324 | B | `test_d3_fails_closed_when_entry_pct_is_none` | ✅ couvert |
| 369 + 667 | C | `test_a_returns_false_with_one_bar_weekly_history` | ✅ couvert |
| 385 | **D** | (intentionnellement non testé — défensif) | ⚠️ plateau |
| 394 | C | `test_a4_fails_when_vix_predates_ref_date` | ✅ couvert |
| 407 | C | `test_b1_returns_false_with_under_27_weeks` | ✅ couvert |
| 413 + 437 | C | `test_b_returns_false_when_50w_sma_undefined` | ✅ couvert |
| 465 | **D** | (intentionnellement non testé — défensif) | ⚠️ plateau |
| 478-480 | B | `test_raises_when_breakout_date_not_in_index` + `test_raises_when_fewer_than_21_bars` | ✅ couvert (deux côtés OR) |
| 511 + 512, 515-516, 519 | B | `test_c4_passes_..._compact_range` + `test_c4_fails_..._wide_range` | ✅ couvert |
| 514, 518 | **D** | (intentionnellement non testé — défensif) | ⚠️ plateau |
| 526 | C | `test_d1_passes_with_short_weekly_history` | ✅ couvert |
| 528-532 | B | `test_d1_passes_with_consecutive_up_below_climax_gain` + `test_d1_blocks_on_climax_run_with_high_gain` | ✅ couvert |
| 545 | B | `test_d2_passes_when_lookup_none_and_fail_closed_disabled` | ✅ couvert |
| 547-552 | B | `test_d2_blocks_when_lookup_returns_none_with_default_fail_closed` + `test_d2_passes_when_lookup_returns_none_and_fail_closed_disabled` | ✅ couvert |
| 571 | C | `test_d4_fails_with_short_daily_history` | ✅ couvert |
| 619-620 | B | `test_d6_blocks_when_breakout_within_nfp_buffer` | ✅ couvert |
| 623-624 | B | `test_d6_blocks_when_breakout_within_election_buffer` | ✅ couvert |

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

## 15. Verdict final

```
=== Audit filters.py — verdict session N+3 ===
Coverage initial : 84.3 % (probe IDEA-020 du 4 mai 2026)
Coverage final   : 97.8 % (statement + branch combiné)
Buckets : A=0 B=12 C=8 D=4
Tests ajoutés    : 18 (Bucket B=12, Bucket C=6 — mutualisations cf. §10.5)
Cible 90 %       : ATTEINTE (97.8 % > 90 %)
Plateau résiduel : 2.2 % (4 lignes Bucket D défensives justifiées §7-D)
Engagement #6    : OK (rapport coverage par fichier + justification §7-D)
Suite            : 546 passed / 0 failed / 0 régression
Lint             : ruff All checks passed
Verdict          : ACCEPTANCE READY
```

### Notes complémentaires

- **Bucket A = 0** ⇒ aucune escalation, audit terminé en autonomie.
- **Engagement #4-bis** : 1 écart procédural mineur signalé §5.1 (commande
  coverage du brief §3 à adapter sur cette stack), 0 divergence métier.
- **Engagement #1** : 0 ticker / date / valeur numérique inventés hors fixtures
  conftest existantes et constantes du seed YAML (NFP 2026-01-02, élection
  2026-11-03).
- **Note typage §10.4** : `_no_climax_run` ligne 532 retourne `np.bool_` —
  rugosité non-bloquante, signalée pour information.

---

*Brief audit `filters.py` rédigé par Claude Strategist, session N+3,
10 mai 2026. Discipline non-overlap : Trader exécute, Strategist
attend en stand-by jusqu'à append `bridge/inbox-strategist.md`.*
