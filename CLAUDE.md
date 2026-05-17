# CLAUDE.md — Trader-Bot v1 brief

Ce document est la **source de vérité** du projet pour toute conversation
future avec Claude Code. Il consolide la mission, les contraintes immuables
et les décisions techniques verrouillées par le propriétaire.

## Mission

Construire un agent Python autonome qui exécute la stratégie de swing
trading **SHL-US v1.1** (Long uniquement, actions US, signal hebdo /
exécution daily) sur Interactive Brokers via `ib_insync`.

## Propriétaire

- Consultant IT (société personnelle existante).
- Capital initial paper trading : [confidentiel, défini hors-repo].
- Compte futur : Interactive Brokers (perso pour paper, société à terme).
- Disponibilité limitée (engagement ~1h/jour).
- Préfère du code commenté, propre, type-hinté.

## Contraintes STRICTES (ne jamais transgresser)

- ✅ Stratégie **LONG uniquement** (pas de short pour l'instant).
- ✅ Modes initiaux : `BACKTEST` puis `PAPER_TRADING` uniquement.
- ❌ Pas de mode `AUTONOMOUS` sans validation explicite documentée.
- ❌ Pas d'argent réel engagé tant que le propriétaire n'a pas
     explicitement basculé en mode `PILOT`.
- ❌ Pas de modification des paramètres de la stratégie (seuils,
     pourcentages) sans approbation. Toute idée d'optimisation →
     [`IDEAS.md`](./IDEAS.md).
- ❌ Pas de bibliothèque de "machine learning auto-optimisant".
- ❌ Pas de code qui contourne un kill switch.
- ❌ Pas de connexion à un compte IBKR live (uniquement paper).
- ❌ Pas d'invention de paramètres manquants → demander.

## Plan en 5 phases (GO obligatoire entre chaque)

1. **Squelette + data layer** ← _en cours_
2. Filtres A/B/C/D + levels + pivot + score
3. Backtest engine + métriques + rapport (5 ans)
4. Connexion broker paper + pipeline live + scheduler
5. Kill switches + alertes + dashboard + audit

## Décisions verrouillées par le propriétaire

| # | Sujet                | Décision                                                                                                                                                  |
|---|----------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------|
| 1 | Univers              | S&P 500 + Nasdaq 100 via **scraping Wikipedia versionné**. Biais de survie documenté pour Phase 3, à améliorer Phase 2 avec Polygon.                       |
| 2 | Pivot detection      | **Design détaillé validé avant tout code** (cf. `docs/pivot_detection_design.md` v4 + Q-pivot-tf ci-dessous).                                              |
| 3 | Calendars            | Earnings via `yfinance` avec **FAIL-CLOSED par défaut** (pas d'earnings = pas de trade). Macro via YAML statique avec **freshness check < 60 j** (voir section dédiée). |
| 4 | EUR/USD              | `yfinance` OK Phase 1. Logger le taux utilisé. **Pas de fallback en cas d'échec → no trade.**                                                              |
| 5 | Weekly stairs        | **Design détaillé attendu en début de Phase 3.** Questions à clarifier seront listées.                                                                    |
| 6 | Belle au bois dormant| Évaluation **vendredi en clôture uniquement**.                                                                                                            |
| 7 | Adjusted prices      | Travail sur prix ajustés. **OHLCV brut conservé en cache.** Test split AAPL 2020 (4-for-1 le 2020-08-31) requis en Phase 1. Conversion ajusté→non-ajusté à coder pour exécution live (Phase 4). |
| Q-pivot-tf | Pivot detection — timeframe | **Détection hebdomadaire uniquement** (voir bloc dédié ci-dessous).                                                                                |

### Pivot detection — timeframe (locked Q-pivot-tf)

La détection de pivot horizontal (`FILTER B3` bullish, `FILTER A3`
bearish) opère **EXCLUSIVEMENT sur timeframe HEBDOMADAIRE**. Un pivot
visible seulement en daily est **intentionnellement non-détecté** pour
SHL-US v1.1 — exemple ancré dans le cas-test n°2 du design (NVDA
2024-02-09 : pivot daily ~$72 clair, mais touches < 5 semaines en
hebdo donc rejeté).

Cette décision est tracée dans [IDEAS.md](./IDEAS.md) IDEA-004
(multi-timeframe pivot detection) et **sera ré-évaluée après Phase 3
backtest, pas avant**. Si le backtest montre que > 30 % des
opportunités du chartiste humain sont manquées, on ajoutera un
détecteur daily comme fallback ou complément ; sinon, on garde
hebdo-seul.

**Aucun futur agent ne doit ajouter silencieusement de la détection
daily sous prétexte d'« améliorer » le pipeline.** Toute proposition
en ce sens doit ouvrir une discussion explicite avec le propriétaire
et atterrir dans IDEA-004, pas dans le code.

## Stack technique imposée

- Python 3.11+
- Data : `pandas`, `numpy`, `yfinance` (Phase 1) → `polygon-api-client` (Phase 2)
- Broker : `ib_insync` (Phase 4)
- Tests : `pytest`, `pytest-cov`
- Validation : `pydantic` v2
- Scheduling : `apscheduler` (Phase 4)
- Logging : `loguru`
- Dashboard : `fastapi` + `jinja2` (Phase 5)
- CLI : `typer`
- Storage : parquet (cache OHLCV), SQLite (state, audit Phase 4+), JSON rotatif (logs)
- Infra : Docker + docker-compose, Ubuntu 24.04 LTS

## Conventions de code

- Type hints partout (non négociable).
- Docstrings (style Google ou numpy) sur toutes fonctions publiques.
- Fonctions ≤ 50 lignes ; fichiers ≤ 500 lignes ; sinon refactor.
- Anglais pour les identifiants (cohérence).
- **Pas de magic numbers** : tout en YAML.
- Logs structurés JSON, niveaux explicites.
- Tout appel réseau a un timeout explicite et une retry policy.
- Coverage ≥ 90 % sur logique métier, ≥ 70 % ailleurs.

## Format de réponse de fin de phase

```
## ✅ Phase X terminée

### Ce qui a été fait
- ...
- Tests passants : X/Y, coverage : Z%

### Comment tester
```bash
...
```

### Décisions prises (autonomie)
- ...

### Questions pour le propriétaire
- ...

### Prochaine étape proposée
- ...

⏸️ J'attends ton GO pour démarrer Phase X+1.
```

## Macro calendar — responsabilité du propriétaire

Le fichier `configs/macro_calendar.yaml` (FOMC, NFP, élections US) est
**maintenu manuellement par le propriétaire**. Le bot ne le rafraîchit pas seul.

| Mode               | `EXPIRING_SOON`            | `STALE` ou `MISSING`        |
|--------------------|----------------------------|-----------------------------|
| `BACKTEST`         | WARN log (FAIL-OPEN)       | WARN log (FAIL-OPEN)        |
| `PAPER_TRADING`    | WARN log + HIGH alert (P5) | WARN log + HIGH alert (P5)  |
| `PILOT` / `AUTONOMOUS` | HIGH alert             | **KILL switch au démarrage** |

Indépendamment du `status`, un flag `expires_at_imminent` s'active quand
`snapshot.expires_at - today < 60 j` et déclenche une alerte HIGH en
PAPER+ (Phase 5).

Le module `trader_bot.data.calendars` expose :

- `load_macro_calendar(path)` → `MacroCalendar | None`
- `check_macro_freshness(cal, today, warn_days=60)` → `MacroFreshnessReport`
  avec `status ∈ {FRESH, EXPIRING_SOON, STALE, MISSING}`,
  `days_until_empty`, `expires_at_imminent`, et la propriété calculée
  `must_block_in_pilot` (True quand `STALE` ou `MISSING`).

Le câblage des alertes / KILL switch côté agent est de la responsabilité
de la Phase 5 (`safety/kill_switches.py`) ; l'API du module est conçue
pour rendre le routage trivial : `if report.must_block_in_pilot and mode in {PILOT, AUTONOMOUS}: trigger_kill_switch(...)`.

Pour rafraîchir le YAML :

```bash
python scripts/refresh_macro_calendar.py --years 2026,2027
```

Le script combine FOMC (scrape Fed + fallback hardcodé), NFP (calcul
"premier vendredi du mois", DST-aware, jours fériés US shiftés) et
élections (manuelles).

### Single source of truth — invariant architectural

Le statut de fraîcheur du calendar (et tous les flags associés) est
**calculé une seule fois par cycle** dans `data.calendars.check_macro_freshness`.

- ❌ `strategy/filters.py` (FILTER D6) ne **recalcule pas** la fraîcheur
  ; il accepte un `MacroFreshnessReport` en argument et lit ses champs.
- ❌ `safety/kill_switches.py` (Phase 5) ne **recalcule pas** non plus
  ; il consomme le même rapport.
- ✅ Le rapport est produit dans le pipeline agent (Phase 4), au plus
  haut niveau, puis injecté en aval. Les tests vérifient le contrat
  en injectant une seule instance dans les deux couches.

Cette discipline évite que le filtre et le KILL switch divergent sur
des cas limites (e.g. expires_at à minuit UTC, ticker fetch précédant
une fenêtre de minuit, etc.).

Les earnings restent **FAIL-CLOSED** : pas de donnée d'earnings sur un
ticker ⇒ pas de trade sur ce ticker (Q3 verrouillé).

## Documents source

La spécification complète de la stratégie (`SHL-US v1.1`), du cahier des
charges agent (modes, kill switches, alertes, audit, réconciliation,
idempotence, sécurité, tests) et des décisions techniques actées est dans
le brief initial du propriétaire. Les paramètres chiffrés sont matérialisés
dans [`configs/strategy_shl_us_v1.1.yaml`](./configs/strategy_shl_us_v1.1.yaml).

## Engagements stratège — discipline brief↔code (Phase 3b+)

Les engagements #1 à #4-bis ont été cristallisés en cours de Phase 3b
modules 1-10 (briefs et handoffs documentés dans `docs/briefs/` et
`docs/phase_3b_*.md`). Synthèse : #1 briefs symboliques, #2 anti-monotonicité
sur conditions composées, #3 glossaire types exhaustif au brief, #4
cohérence interne brief, #4-bis cohérence brief ↔ code livré
(pre-code review agent obligatoire AVANT toute écriture).

### Engagement #6 — Coverage report par fichier au handoff (depuis module 11)

À chaque livraison agent module 11+, joindre au handoff de livraison
un rapport coverage par fichier livré (statement + branch).

- Si module < 90 % : justification écrite des branches non couvertes,
  catégorisation (défensive `# pragma: no cover` documenté, ou vraie
  lacune à fixer dans la session courante).
- Acceptance bloquée si rapport absent ou si lacune non-défensive avec
  coverage < 90 %.

**Origine** : ferme la faille de procédure révélée par la probe
IDEA-020 (cf. `docs/probes/idea_020_probe_report.md`). 5 modules sous
cible avaient échappé à la pre-code review #4-bis sur 5 cycles
consécutifs (modules 6-10) — invisibles par inspection manuelle.
