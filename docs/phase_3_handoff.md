# Phase 3 — Handoff document (mémoire institutionnelle)

**Auteur** : Claude Strategist + Jean-Yves
**Date de clôture (design)** : 3 mai 2026
**Statut** : Phase 3 **design** fermée. Phase 3 **implémentation** prête à démarrer.
**À uploader dans** : Project knowledge du projet "Trading Agent"

---

## 🎯 Pourquoi ce document existe

Ce document remplace la mémoire d'une longue conversation Claude par un résumé institutionnel structuré. Il est conçu pour qu'une nouvelle conversation Claude (Phase 3 implementation review, Phase 4, etc.) démarre avec **toute la mémoire stratégique** sans avoir à relire les centaines de messages précédents.

**Convention** : à chaque fin de phase, on co-rédige un nouveau `phase_X_handoff.md`. Les anciens restent en référence.

**Particularité Phase 3** : la phase a été tronçonnée en deux étapes :
- **Phase 3a — Design** (cette session, mai 2026) : conception détaillée de tous les modules. **Aucun code écrit.**
- **Phase 3b — Implementation** (à venir) : agent Trader (Claude Code) implémente les modules conçus, supervisé par stratège Claude pour revue.

Ce handoff clôt la Phase 3a et brieffe la Phase 3b.

---

## 📊 État du projet — ce qui est livré Phase 3 design

### Sept documents de spec déterministe

| # | Bloc | Document | Décisions locked | Lignes |
|---|---|---|---|---|
| 1 | Q5 weekly stairs (sortie progressive) | `q5_weekly_stairs_design.md` | 13 (Q5.1 → Q5.13) | ~600 |
| 2 | State machine étendue + corporate actions + logging | `state_machine_design.md` | 7 (B2.1 → B2.7) | ~450 |
| 3 | Portfolio engine | `portfolio_engine_design.md` | 7 + 5 invariants | ~430 |
| 4 | Backtest engine | `backtest_engine_design.md` | 7 (B4.1 → B4.7) | ~350 |
| 5 | Reporting & metrics | `reporting_design.md` | 7 (B5.1 → B5.7) | ~340 |
| 6 | Go/No-Go Phase 4 framework | `go_nogo_phase4.md` | 3 + grille décisionnelle | ~250 |
| 7 | Validation IDEAs (007, 002) | `idea_validation_plan.md` | 1 (B7.1) + méthodologie | ~220 |

**Total** : ~2640 lignes, 45 décisions locked, 17 invariants explicites.

### Ce qui n'est PAS livré

- ❌ Aucun code de production (Phase 3b)
- ❌ Aucun test (Phase 3b)
- ❌ Aucun backtest tourné (Phase 3b)
- ❌ Aucun rapport généré (Phase 3b)

---

## 🏗️ Architecture des modules à implémenter

```
strategy/
├── filters.py             [Phase 2 ✅ locked]
├── pivot.py               [Phase 2 ✅ locked, extension flags via YAML pour IDEA-007/002]
├── score.py               [Phase 2 ✅ locked]
├── levels.py              [Phase 2 ✅ + EXTENSION entry_max — Bloc 2]
├── swing_lows.py          [NOUVEAU — Q5 §5]
├── regimes.py             [NOUVEAU — Q5 §6]
├── state_machine.py       [NOUVEAU — Q5 §3]
├── exit_engine.py         [NOUVEAU — Q5 orchestrateur]
├── order_engine.py        [NOUVEAU — Bloc 2 §2.3]
├── corporate_actions.py   [NOUVEAU — Bloc 2 §3]
├── portfolio_engine.py    [NOUVEAU — Bloc 3]
└── trade_log.py           [NOUVEAU — Bloc 2 §4]

backtest/
├── runner.py              [NOUVEAU — Bloc 4 §3]
├── clock.py               [NOUVEAU — Bloc 4 §5.1]
├── data_feeder.py         [NOUVEAU — Bloc 4 §5.2]
└── output.py              [NOUVEAU — Bloc 4 §8.4]

reporting/
├── metrics.py             [NOUVEAU — Bloc 5 §2]
├── regimes.py             [NOUVEAU — Bloc 5 §4]
├── equity_curve.py        [NOUVEAU — Bloc 5 §2.5]
├── html_report.py         [NOUVEAU — Bloc 5 §6]
├── pdf_report.py          [NOUVEAU — Bloc 5 §7]
└── json_export.py         [NOUVEAU — Bloc 5 §5]

configs/strategy_shl_us_v1.1.yaml   [EXTENSION — paramètres exit_engine, portfolio, backtest, reporting]
```

### Ordre d'implémentation recommandé

L'ordre minimise les dépendances inter-modules :

```
1. levels.py extension (entry_max)         [petit, isole un seul ajout]
2. swing_lows.py                            [autonome, testable seul]
3. regimes.py                               [autonome, testable seul]
4. state_machine.py                         [dépend de Q5 phases]
5. exit_engine.py                           [orchestre 2-4]
6. order_engine.py                          [autonome PENDING/CANCELLED]
7. corporate_actions.py                     [autonome corporate events]
8. trade_log.py                             [autonome events + records]
9. portfolio_engine.py                      [dépend des records]
10. backtest/clock.py + data_feeder.py      [autonomes]
11. backtest/runner.py                      [orchestre tout]
12. backtest/output.py                      [sérialisation]
13. reporting/metrics.py + regimes.py + equity_curve.py
14. reporting/html_report.py + pdf_report.py + json_export.py
```

Cycle de revue habituel : implémentation → revue stratège → corrections → GO module suivant.

---

## 🔒 Décisions verrouillées Phase 3 (récap consolidé)

### Q5 — Sortie progressive (13 décisions)

| ID | Décision |
|---|---|
| Q5.1 | Pas de pyramidage entrée Phase 3 |
| Q5.2 | Pas de pyramidage tendance Phase 3 |
| Q5.3 | Pas de stratégie de coupe Phase 3 |
| Q5.4 | Exécution sortie market au close suivant le touch |
| Q5.4-bis | Gap > 0.5R défavorable/favorable → exécution at open ; sinon close |
| Q5.5 | Stop physique uniformément à 1/4 R sur l'univers SHL-US |
| Q5.6 | Nouveau module `swing_lows.py` séparé de `pivot.py` |
| Q5.7 | Belle au bois dormant : implémentée Phase 3 |
| Q5.8 | Stop physique 0.25R utilise R_initial figé à l'entrée |
| Q5.9 | Slippage Phase 3 : Bloc 4 (default 0) |
| Q5.10 | Définition creux validé : k_max=5 + close > high post-creux + close > close creux |
| Q5.11 | Stop mental CLIMAX = max(low dernier creux validé, low dernière barre hebdo close) |
| Q5.12 | Belle au bois dormant active à partir de P3, fenêtres 12/12, seuil 0.5R, paramètres YAML |
| Q5.13 | Sortie HYPER → autre régime : conservation physical_stop courant |

### Bloc 2 — State machine étendue (7 décisions)

| ID | Décision |
|---|---|
| B2.1 | Modèle exécution PENDING→OPEN_RISK : règle 1/1 à l'open lundi |
| B2.2 | Earnings avoidance : sortie forcée si P0/P1, rien si P2-P4 |
| B2.3 | Splits : ajustement niveaux + qty au ratio split |
| B2.4 | Dividendes : aucune action, tout en ajusté |
| B2.5 | Logging MEDIUM standard, DEBUG optionnel |
| B2.6 | TradeRecord dataclass riche (cf doc §5.1) |
| B2.7 | Granularité `date` Phase 3 |

### Bloc 3 — Portfolio engine (7 décisions + 5 invariants)

| ID | Décision |
|---|---|
| B3.1 | Sélection par score décroissant + tie-break aléatoire seed-fixé |
| B3.2 | Hard rejet `EXPOSURE_LIMIT`, no partial sizing |
| B3.3 | Pas d'éviction de positions ouvertes Phase 3 |
| B3.4 | Pas de cooldown ticker post-exit Phase 3 |
| B3.5 | Capital fixe 10k€ pendant tout le backtest |
| B3.6 | Pas de couverture FX, on subit |
| B3.7 | Exécutions lundi indépendantes par ticker |
| INV-P1 | risk × max_positions ≤ 6 % |
| INV-P2 | Capital de référence figé |
| INV-P3 | Exposition courante = positions OPEN seulement |
| INV-P4 | Décisions déterministes sous seed |
| INV-P5 | Pas de boucle de re-allocation |

### Bloc 4 — Backtest engine (7 décisions)

| ID | Décision |
|---|---|
| B4.1 | Mode hybride event-driven + vectorisation interne |
| B4.2 | Step = 1 jour de bourse |
| B4.3 | Warm-up 1 an strict (signal effectif 2021-01-01) |
| B4.4 | Tickers incomplets : skip avec log warning |
| B4.5 | Calendrier inferred from yfinance data |
| B4.6 | Cible perf < 30 min pour 5 ans × 600 tickers |
| B4.7 | Outputs en mémoire + sérialisation finale |

### Bloc 5 — Reporting (7 décisions)

| ID | Décision |
|---|---|
| B5.1 | Métriques standard (Sharpe rf=0, equity curve réalisée, etc.) |
| B5.2 | Découpages : global + année + régime |
| B5.3 | Régimes : SPY vs SMA200 |
| B5.4 | Stack HTML : jinja2 + Plotly statique single-file |
| B5.5 | Stack PDF : HTML → weasyprint |
| B5.6 | JSON : JSONL un record par ligne |
| B5.7 | Visuels HTML obligatoires (cf doc §6.2) |

### Bloc 6 — Go/No-Go Phase 4 (3 décisions + grille)

| ID | Décision |
|---|---|
| B6.1 | Grille à 3 niveaux : GO / GO conditional / NO-GO |
| B6.2 | Checklist qualitative en plus du quantitatif (3 questions) |
| B6.3 | GO conditional : périmètre normal mais durée paper allongée 10-12 sem |

### Bloc 7 — Validation IDEAs (1 décision)

| ID | Décision |
|---|---|
| B7.1 | IDEA-007 obligatoire seulement si Bloc 6 conditional/NO-GO ; IDEA-002 toujours optionnelle |

---

## 🔍 Découvertes design Phase 3

Sept découvertes structurantes de cette session, toutes documentées dans les docs respectifs :

1. **Séparation entrée/sortie** — Phase 2 a livré la couche **entrée du trade** (filtres, pivot, score, levels). Q5 livre la couche **sortie**. Cette dualité a été clarifiée en début de Phase 3 et structure tout le reste.

2. **Cinq phases d'exit + trois régimes en P4** — La sortie progressive de la formation E-Devenir Trader se modélise en 5 phases atomiques (P0-P4) avec 3 sous-régimes en P4 (STAIRS, CLIMAX, HYPER_CLIMAX). Cette modélisation rend la sortie déterministe et testable.

3. **Monotonicité des stops physiques (INV-3)** — Un stop physique ne descend jamais. Cette règle écrase tout le reste, y compris les transitions de régime baissière (HYPER→STAIRS conserve le stop placé en HYPER).

4. **Séparation `pivot.py` vs `swing_lows.py`** — Deux détecteurs distincts pour deux usages distincts : pivot pour les filtres d'entrée (résistances multi-touches), swing_lows pour le trailing en P4 (creux séquentiels en tendance). Pas de redondance.

5. **Trois horloges du moteur** — Les 3 horloges (intra-day pour touches R/stops, daily close pour conversions et HYPER, weekly close pour trailing escalier/climax + portfolio) structurent la boucle du backtest engine.

6. **Distinction quanti × quali pour Go/No-Go** — Les métriques chiffrées (Sharpe, PF, DD) ne suffisent pas. Une checklist qualitative (concentration, diversification, confort) complète la décision et empêche le biais "ça passe mathématiquement, on y va".

7. **Bucketing par régime de marché à l'entrée** — Tag chaque trade par régime SPY (BULL/BEAR via SMA200) au moment de l'entrée. Permet d'analyser "quand on entre en bull, comment ça se passe" sans re-bucketing si le régime change pendant le trade.

---

## 💡 Open Questions reportées (IDEAs)

| ID | Sujet | Status | Phase de validation |
|---|---|---|---|
| IDEA-001 | Universe survival bias | Open | Phase 4 (Polygon) |
| IDEA-002 | Pivot pairwise/hierarchical clustering | Open optionnelle | Phase 3b si conditional/NO-GO et temps |
| IDEA-004 | Multi-timeframe pivot detection | Open | Reévaluer Phase 3 si > 30 % missed opportunities |
| IDEA-005 | TSLA bearish A3 test case | Open | À ajouter quand bullish locked |
| IDEA-007 | Recency #2 asymétrie pro-bullish | Open conditional | Phase 3b si Bloc 6 conditional/NO-GO |

### Questions restées ouvertes en cours de Phase 3 design

| Q | Sujet | Status |
|---|---|---|
| Q5.7 dormant params | Tuning fenêtres 12/12 et seuil 0.5R | À tester Phase 3b backtest, exposés YAML |
| Earnings stale + P0/P1 | Generalisation de Q3 FAIL-CLOSED pendant trade ouvert | Proposition Bloc 2 §3.1 — implicitement validée mais souligner pour confirmation |
| `exposure_buffer_pct` | Marge de sécurité contre dépassements 30 % | Default 0 Phase 3, à ré-instruire si > 35 % observés |
| Vendredi férié US | Pas de génération signal cette semaine | Phase 3 first-pass acceptable, raffiner si biais détecté |

---

## 🛡️ Garde-fous projet (NON-NÉGOCIABLES)

### Périmètre (inchangés vs Phase 2)

- ✅ **Stratégie LONG uniquement, hebdo only**
- ✅ **Modes BACKTEST / PAPER initiaux**
- ❌ **Pas d'argent réel avant** : validation fiscaliste belge + 6-8 semaines paper trading minimum
- ❌ **Pas de modification silencieuse des paramètres stratégie**
- ❌ **Pas d'AUTONOMOUS** sans validation explicite

### Discipline ajoutée Phase 3

- ✅ **Tous les nouveaux paramètres Phase 3 exposés en YAML** (cf §12 de chaque doc)
- ✅ **Determinisme requis** : même config + même seed → mêmes outputs (Bloc 3 INV-P4, Bloc 4)
- ✅ **Coverage ≥ 90 %** maintenue sur les nouveaux modules
- ✅ **Design avant code** sur les 7 modules nouveaux (fait : 7 docs Phase 3a)

---

## 👤 Profil propriétaire et contraintes

(Inchangés vs Phase 2 — rappel court)

- **Jean-Yves**, Belgique, SRL existante
- **Capital trading** : 10k€ initial, cible 100k€
- **Disponibilité dev** : plusieurs heures/jour
- **Disponibilité opérationnelle cible** : ~1h/jour pendant paper et réel
- **Marchés** : Actions US, swing hebdo
- **Broker prévu** : Interactive Brokers paper d'abord

### Action fiscaliste (rappel — toujours PENDING)

- Consultation fiscaliste belge spécialisé (200-400€)
- Modification statuts SRL probable (acte notarié ~1000€)
- À planifier juin-juillet 2026

---

## 📅 Calendrier projet (révisé 3 mai 2026)

| Phase | Période cible révisée | Livrable | Statut |
|---|---|---|---|
| Phase 1 | Avril 2026 | Squelette + data layer | ✅ Terminée |
| Phase 2 | Avril-Mai 2026 | Filtres + levels + score + pivot | ✅ Fermée |
| **Phase 3a — Design** | **Mai 2026 (3 jours)** | **7 docs design** | **✅ Fermée 3 mai** |
| Phase 3b — Implementation | Mai-Juin 2026 (3-4 semaines) | Modules + tests + backtest tournant | À démarrer |
| Phase 3 — Décision Go/No-Go | Mi-Juin 2026 | Application grille Bloc 6 | À planifier |
| Phase 4 | Juin-Juillet 2026 | Connexion IBKR paper + pipeline live | À planifier |
| Phase 5 | Juillet-Août 2026 | Safety + dashboard + manuel opérationnel | À planifier |
| Paper "validation pipeline" | Août 2026 | 2 semaines | À planifier |
| Paper "validation opérationnelle" | Août-Septembre 2026 | 4 semaines (10-12 si conditional) | À planifier |
| Paper "stress test" | Septembre 2026 | 2 semaines | À planifier |
| Réel possible (capital réduit 1-2k€) | Octobre-Novembre 2026 | Si critères OK | Conditionnel |
| Capital cible 10k€ | Décembre 2026-Janvier 2027 | Si trajectoire validée | Conditionnel |

**Décalage vs handoff Phase 2** : ~1 mois de décalage global, dû au fait que la Phase 3 a été tronçonnée en design + implementation alors que le handoff Phase 2 anticipait une Phase 3 plus directe.

**Critères Go-Live argent réel** (rappel inchangé) : Sharpe ≥ 0.5, max DD ≤ 20 %, profit factor ≥ 1.5, 0 crash technique, 5+ trades complets paper, validation fiscaliste, confort subjectif.

---

## 🏗️ Architecture mémoire — comment Phase 3b démarre proprement

### Trois sources de vérité, complémentaires

| Source | Contenu | Localisation | Pour qui |
|---|---|---|---|
| **Repo Git** | Code Phase 1+2 + 7 docs design Phase 3 | `dev/trader-bot/` | Agent Trader (Claude Code) |
| **`docs/phase_2_close.md`** | État technique fin Phase 2 | Repo | Agent Trader |
| **`phase_2_handoff.md`** | Mémoire stratégique Phase 2 | Project knowledge | Stratège Claude |
| **7 docs design Phase 3** | Specs déterministes des modules | Repo + Project knowledge | Stratège Claude + Agent Trader |
| **`phase_3_handoff.md`** (ce document) | Mémoire stratégique Phase 3 | Project knowledge | Stratège Claude (Phase 4+) |

### Workflow de démarrage Phase 3b

1. Le propriétaire ouvre une **nouvelle session Claude Code** dans `dev/trader-bot/`
2. L'agent Trader relit automatiquement `CLAUDE.md` + `docs/phase_2_close.md` + les 7 docs design Phase 3
3. Le propriétaire transmet le brief Phase 3b à l'agent (ordre d'implémentation §3 ci-dessus)
4. L'agent commence par `levels.py` extension `entry_max` (le plus petit, le plus isolé)
5. Cycle de revue : livrable agent → revue stratège (nouvelle conversation claude.ai) → corrections → GO module suivant
6. Après ~10-13 modules implémentés et le backtest tourne → application grille Bloc 6
7. Décision Go/No-Go Phase 4

---

## 🎬 Style de collaboration — ce qui a marché Phase 3 design

### Avec le stratège Claude (claude.ai)

- **Cadrage par bloc + questions de validation** : pour chaque bloc (1 à 7), propositions de défauts soumises pour validation rapide. Permet d'avancer vite tout en gardant une trace claire des choix.
- **Documents séparés par bloc** : pas un seul "design Phase 3 monolithique", mais 7 docs spécialisés. Chacun reste sous 600 lignes, lisible indépendamment.
- **Décisions explicitement numérotées** : Q5.X, B2.X, B3.X, etc. Permet la traçabilité et le retour rapide sur une décision spécifique.
- **Récap de session à chaque livraison** : tableau status, prochaines actions. Limite la friction quand on reprend après pause.

### Pièges évités Phase 3a

- ❌ Pas de **design monolithique** qui aurait été illisible
- ❌ Pas de **scope creep** vers Phase 4 (errors broker, persistance) explicitement reportés
- ❌ Pas de **réécriture de Q5** quand Bloc 2 nécessitait des extensions — préférence pour doc séparé

---

## ⚠️ Caveats opérationnels (inchangés vs Phase 2)

### OneDrive

(Statut inchangé : option A "Toujours conserver sur cet appareil" tient, plan C reporté Phase 4)

### Permissions Claude Code

(Configurées Phase 2, inchangées)

### Nouveau caveat Phase 3a

- **Volume de docs** : 7 docs design + ce handoff = 8 fichiers à uploader dans project knowledge claude.ai. Vérifier que la limite de tokens du project knowledge n'est pas atteinte. Si saturation : envisager de réduire `phase_2_handoff.md` à un résumé court (Phase 2 est terminée, le détail est dans le repo).

---

## 🚀 Prochaines actions immédiates

### Pour le propriétaire (Jean-Yves) — avant Phase 3b

1. ✅ Sauvegarder les 7 docs design dans `dev/trader-bot/docs/` (fait selon dernière info)
2. ✅ Uploader les 7 docs dans project knowledge claude.ai (fait selon dernière info)
3. **Uploader ce `phase_3_handoff.md`** dans project knowledge
4. **Fermer cette conversation Phase 3a** (mémoire saturée pour la suite)
5. **Pause si souhaité** — la session a été dense, 7 documents en une conversation
6. **Quand prêt** : ouvrir nouvelle session Claude Code et briefer l'agent Trader pour Phase 3b
7. **En parallèle** : prendre rendez-vous fiscaliste belge (juin-juillet 2026)

### Pour l'agent Trader — début Phase 3b

8. Au démarrage : relire `CLAUDE.md` + `docs/phase_2_close.md` + les 7 docs design Phase 3
9. Confirmer état Git propre (commits Phase 2 + ajout des 7 docs Phase 3)
10. Démarrer par `levels.py` extension `entry_max` (cf Bloc 2 §7.4)
11. Cycle revue habituel après chaque module

### Pour le stratège Claude — Phase 3b reviews

12. Nouvelle conversation par revue de module (ou par groupe de modules)
13. Référencer ce handoff + le doc design correspondant en début de session
14. Application des décisions verrouillées sans les rouvrir, sauf nouveaux découvertes documentées dans IDEAS.md

---

## 📝 Métriques de fin de Phase 3a

```
Documents produits      : 7 design docs + ce handoff = 8 fichiers
Lignes totales          : ~2900 lignes de spec déterministe
Décisions verrouillées  : 45
Invariants documentés   : 17
Cas extrêmes documentés : 60+ (DI, DR, DB, DGN, DP, D)
Modules à implémenter   : 22 (4 backtest + 6 reporting + 12 strategy)
Tests à écrire          : ~15-20 fichiers test
Coverage cible          : ≥ 90 % par module
Durée Phase 3a          : 1 session intensive (3 mai 2026)
```

---

## 🤝 Mot final

Phase 3a a été dense mais structurée. Sept blocs traités séquentiellement, chacun avec un cadrage clair (questions de validation), des défauts proposés, et un document de spec en sortie. Aucune ligne de code écrite — fidèle au garde-fou "stratège ≠ implémenteur".

Le résultat est solide : une couche stratégie + portefeuille + moteur + reporting **entièrement spécifiée**, prête pour implémentation par l'agent Trader. Les 45 décisions verrouillées rendent l'implémentation déterministe : peu de place pour la dérive ou le tuning silencieux.

**Phase 3b va prendre 3-4 semaines** d'implémentation supervisée. Le travail principal sera la traduction code des specs, plus quelques découvertes inévitables qui seront documentées dans IDEAS.md à mesure.

**Bonne Phase 3b.**

---

*Document généré conjointement par Claude Strategist et Jean-Yves le 3 mai 2026. Version 1.0.*
