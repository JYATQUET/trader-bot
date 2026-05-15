# Brief module 37quinquies — Charter v2.0 calibration empirique « high recall » + univers européen complet v1.0

**Phase** : 12quinquies
**Module** : 37quinquies (`strategy/filters_v2_lsl.py` calibration + `configs/strategy_shl_us_v2.0.yaml` ajustement + `configs/universe_european_full.yaml` NEW + re-run validation 11 exemples Jean-Yves)
**Auteur** : Claude Strategist
**Date** : 2026-05-15
**Statut** : Round 1 brief posé — attente Trader Agent #2

---

## §1. Contexte mandat Jean-Yves

Post-DEC-041bis (1/23 DETECTED daily-aware), Jean-Yves clarifie 2 points critiques 2026-05-15 :

> *« Peux-tu étendre les marchés scannés à l'ensemble des bourses européennes stp? »*
>
> *« Faire en sorte que ces cas d'école soit détectés par notre moteur de calcul »*
>
> *« J'aimerais que notre modèle soit capable de valider ces deux patterns et de trouver les mêmes trades que mes exemples mais qu'il soit évidemment capable d'en détecter d'autres. Je les validerai manuellement. Parfois les périodes sont très longues avant qu'une TB ne se dessine, il faut s'assurer que le modèle soit assez souple. »*
>
> *« J'ai jamais dit qu'il fallait 2 trades par an! On peut en avoir détectés plusieurs sur une journée! Et puis plus rien pendant 1 semaine. C'est tout à fait possible. Ne mets pas de limite aux nombres de trades possibles. Le plus important, c'est que notre moteur de détection ne loupent pas une bonne opportunité. Ensuite, ce sera une question de money management. Je me charge de ce point là. »*

### Pivot stratégique fondamental — bot screener permissif

| Aspect | Avant (mauvaise interprétation Strategist) | Maintenant (clarification Jean-Yves) |
|---|---|---|
| Rôle bot | Strategy ultra-selective trader autonome | **Screener permissif** — détection maximale |
| Trades/an | Limite 0-2 réaliste | **Aucune limite** (plusieurs/jour OU zéro pendant semaines) |
| Priorité | Precision (zéro faux positif) | **Recall maximal** (ne louper aucune bonne opportunité) |
| Faux positifs | Contrainte stricte | **Acceptables** — validation humaine post-signal |
| Money management | Bot autonome (Filter D, sizing R) | **Jean-Yves gère manuellement** |

→ Le bot identifie toutes les Miss Monde candidates ; Jean-Yves arbitre quoi trader effectivement.

---

## §2. Mission

### §2.1. Item 1 — Extension univers européen complet

**Nouveau fichier** `configs/universe_european_full.yaml` couvrant toutes les bourses européennes majeures :

| Marché | Suffixe yfinance | Indices |
|---|---|---|
| 🇫🇷 Euronext Paris | `.PA` | CAC 40 + SBF 120 |
| 🇧🇪 Euronext Bruxelles | `.BR` | BEL 20 + small caps BE |
| 🇳🇱 Euronext Amsterdam | `.AS` | AEX + small caps NL |
| 🇵🇹 Euronext Lisbonne | `.LS` | PSI 20 |
| 🇮🇪 Euronext Dublin | `.IR` | ISEQ |
| 🇩🇪 Xetra (Allemagne) | `.DE` | DAX + MDAX + SDAX |
| 🇮🇹 Borsa Milano | `.MI` | FTSE MIB + small caps IT |
| 🇪🇸 BME Madrid | `.MC` | IBEX 35 + small caps ES |
| 🇨🇭 SIX Swiss | `.SW` | SMI |
| 🇬🇧 LSE London | `.L` | FTSE 100 + 250 |
| 🇸🇪 Stockholm | `.ST` | OMXS + small caps SE |
| 🇳🇴 Oslo | `.OL` | OBX |
| 🇩🇰 Copenhague | `.CO` | OMXC |
| 🇫🇮 Helsinki | `.HE` | OMXH |
| 🇦🇹 Vienne | `.VI` | ATX |
| 🇱🇺 Luxembourg | `.LU` | LuxX |

**Format suggéré** :
```yaml
# configs/universe_european_full.yaml
# source: Jean-Yves mandat 2026-05-15 « étendre les marchés scannés à
# l'ensemble des bourses européennes »
name: "European complete + US"
markets:
  - country: France
    suffix: .PA
    primary_indices: [CAC40, SBF120]
  - country: Belgium
    suffix: .BR
    primary_indices: [BEL20]
  # ... etc
```

**Note Trader** : pour chaque marché, possibilité d'inclure les indices populaires (DAX, MDAX, etc.) ou de laisser libre / liste explicite tickers selon faisabilité.

### §2.2. Item 2 — Calibration empirique fact-based sur 11 exemples Jean-Yves

**Source** : `C:\Users\tanvi\Downloads\Trading Agent\Exemples de Miss Mondes` (11 charts PNG nommés)

| # | Société | Pattern | Période | Bourse | Ticker yfinance |
|---|---|---|---|---|---|
| 1 | ADOCIA | TA | Fév-Sept 2014 | EuroNext Paris | `ADOC.PA` |
| 2 | ATOSS | TA | Avr 2013-Dec 2014 | XETR | `AOF.DE` (ou `ATO.DE` selon yfinance) |
| 3 | DBV | TA | ~2014 (auto-fenêtre) | EuroNext Paris | `DBV.PA` |
| 4 | Digital Bros | TA | Mars 2014-Fév 2015 | MIL | `DIB.MI` |
| 5 | Hypoport | TA | Juillet 2014-Fév 2015 | XETR | `HYQ.DE` |
| 6 | Jensen Group | TA | Mai 2013-Nov 2013 | Euronext Bruxelles | `JEN.BR` |
| 7 | Lotus Bakeries | TB | Juin 2014-Jan 2015 | Euronext Brussels | `LOTB.BR` |
| 8 | Mondo TV | TB | Dec 2015 | MIL | `MTV.MI` |
| 9 | Parke Bancorp | TB | Aout 2013-Jan 2014 | NASDAQ | `PKBK` |
| 10 | Pilgrim's Pride | TA | Aout 2013-Mars 2014 | NASDAQ | `PPC` |
| 11 | Value 8 | TB | 2013 | Euronext Amsterdam | `VAL8.AS` (ou format alternatif) |

**Note Trader** : pour chaque ticker, **sanity check yfinance** au démarrage. Si format `XYZ.SS` indisponible, tester variantes (`XYZ`, `XYZS.SS`, etc.).

**Méthode calibration** :

1. **Pour chaque exemple**, identifier la **semaine BO précise** (chart PNG + chart PDF Miss_Monde correspondant)

2. **Mesurer valeurs réelles** sur la candle daily BO formateur :
   - `vol_ratio_real` = volume_BO / volume_MA20_daily
   - `body_to_range_real` = body / total_range
   - `body_to_mean_real` = body / mean_body_20d
   - `distance_above_pivot_pct` = (close_BO - pivot) / pivot
   - `regle_1_1_ratio` = (close_BO - pivot) / amplitude_micro_base (devrait être ≤ 1 selon LSL strict)

3. **Identifier seuils empiriques** capturant les 11 exemples :
   - Choisir le seuil minimal observé dans les 11 (avec marge de sécurité 10-20%)
   - Annoter chaque seuil : `# source: empirical min observé sur 11 exemples Jean-Yves (module 37quinquies)`

**Exemple calibration cible (à valider Trader sur valeurs réelles)** :
- `c2.vol_ratio_min` : 1.5 → ~1.0-1.3 (selon valeurs observées)
- `c3.body_to_range_min` : 0.40 → ~0.20-0.30 (selon valeurs observées)
- `c3.body_to_mean_min_ratio` : 1.2 → ~0.8 (selon valeurs observées)
- `c4.regle_1_1.tolerance_pct` : 0.0 → ~0.20-0.50 (selon valeurs observées)
- Ou même : `c4.use_relative_1_1_rule: false` si parabolic acceptable

**Décision si exemple individuel ne fit pas calibration globale** : annoter outlier explicit, possible règles spéciales OU acceptation outlier (e.g. ADOCIA parabolic).

### §2.3. Item 3 — Souplesse TB longues périodes

Jean-Yves : *« Parfois les périodes sont très longues avant qu'une TB ne se dessine, il faut s'assurer que le modèle soit assez souple »*

Ajustements YAML v2.0 :
- `b4_pivot_horizontal_haussier.lookback_weeks` : 35 → 78 (max 18 mois)
  - `# source: Jean-Yves 2026-05-15 « TB longues périodes »`
- `b5.bb_width_stability_window_weeks` : 6 → 12 (ou adaptatif TA vs TB)
- `b6.amplitude_micro_base_max_pct` : 0.05 → 0.10 (selon valeurs observées)
- TB-spécifique : si pattern TB et drawdown < 5% sur 26+ semaines → eligible

### §2.4. Item 4 — Filter A + Filter D — reconsidération « screening permissif »

**Filter A macro automatique** :
- Déjà OFF par défaut v2.0 (cohérent LSL pédagogie)
- **Conserver OFF** (cohérent screening permissif Jean-Yves)

**Filter D defensive** :
- Réviser pour mode « screening » :
  - `d1 no climax run` (entry-filter) : **OFF** (LSL = climax = règle SORTIE, pas entrée)
  - `d2 no earnings imminent` : **OFF** (LSL accepte earnings comme catalyseur BO)
  - `d3 R% distance check` : **OFF** ou très permissif (Jean-Yves gère position sizing manuellement)
  - `d4-d6` : à reconsidérer cas par cas (liquidité minimum probablement conserver)

**Annotation YAML obligatoire** : chaque OFF documenté `# source: Jean-Yves screening permissif mandat 2026-05-15`

### §2.5. Item 5 — Re-run validation + tableau récapitulatif final

Re-run `scripts/validation_chartiste_lsl_corpus.py` avec :
- Charter v2.0 calibré empiriquement
- 11 exemples Jean-Yves (codes yfinance corrects)
- Fenêtres précises (depuis périodes nommées fichiers PNG)

Output : tableau récapitulatif `docs/audits/validation_lsl_corpus_11_exemples_calibre.md` format clair :

```markdown
# Validation 11 exemples Jean-Yves — charter v2.0 calibré empiriquement

## Résumé exécutif

- **DETECTED** : N/11
- **NOT_DETECTED** : (11-N)/11
- **Calibration source** : empirique sur valeurs réelles des 11 exemples

## Tableau détaillé

| # | Société | Pattern | Période | Bourse | Verdict | Semaine BO v2.0 | Vol ratio | Body/range | Distance pivot | Règle 1/1 | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | ADOCIA | TA | Fév-Sept 2014 | EuroNext Paris | DETECTED ✅ | 2014-09-12 | 2.1× | 0.65 | +3.2% | OK | concordance pédagogique |
| ... |
```

---

## §3. Conditions DEC-042 acceptance

1. ✅ `configs/universe_european_full.yaml` NEW avec 16 bourses européennes + US existant
2. ✅ Calibration empirique seuils v2.0 sur valeurs réelles 11 exemples
3. ✅ Filter A OFF + Filter D reconsidéré (mode screening permissif)
4. ✅ Souplesse TB longues périodes (b3 lookback étendu)
5. ✅ Re-run validation 11 exemples → **≥ 11/11 DETECTED** (cible idéale)
   - Acceptable 9-10/11 si outliers documentés (e.g. ADOCIA parabolic atypique)
   - Inacceptable < 9/11
6. ✅ Source-traceability stricte : chaque seuil calibré annoté empirical Jean-Yves
7. ✅ 0 régression Phase 2-3 (charter v1.1 default préservé via `charter_version` param)
8. ✅ Coverage `filters_v2_lsl.py` ≥ 90%
9. ✅ Tableau récapitulatif final clair `docs/audits/validation_lsl_corpus_11_exemples_calibre.md`
10. ✅ Ruff + mypy clean

### Decision tree post-Round 3

**Si 11/11 DETECTED** :
→ DEC-042 « calibration empirique fact-based VALIDÉE » → tag `v2.1.0-charter-v2-calibrated` → GO module 38 exits LSL (Phase 12sexies) + plan paper trading univers européen complet

**Si 9-10/11 DETECTED (1-2 outliers documentés)** :
→ DEC-042 ACCEPTANCE avec outliers documentés (e.g. ADOCIA parabolic atypique) → GO module 38

**Si < 9/11** :
→ Re-évaluation : peut nécessiter assouplissement supplémentaire seuils OU acceptation que certains exemples ne sont pas algorithmiquement capturables (LSL qualitatif pur)

---

## §4. Effort estimé

**M-L ~5-9h Trader** :
- Extension univers européen `configs/universe_european_full.yaml` : 1h
- Mesure valeurs réelles 11 exemples (fetch + script mesure) : 1-2h
- Calibration seuils c2/c3/c4 + souplesse TB + Filter A/D revue : 1-2h
- Re-run validation 11 exemples + tableau : 1h
- Tests régression + analyse outliers + handoff : 1-2h

---

## §5. Workflow Round 2 attendu

Brief court + scope clair → **GO Round 3 direct possible**.

Sinon Round 2 court :
1. Grep `configs/strategy_shl_us_v2.0.yaml` actuel (post-37quater)
2. Sanity check yfinance 11 tickers (formats corrects)
3. Verdict READY / RFC / BLOQUÉ

---

## §6. Rappels critiques

- **GF-1** : no push sans Jean-Yves — worktree only
- **GF-8 #4-bis** : grep authoritative + empirical observation
- **`charter_version` param préservé intégralement** (tests v1.1 verts, cascade callers préservés)
- **Discipline source-traceability stricte** : chaque calibration annotée `# source: empirical sur exemples Jean-Yves validés (module 37quinquies)`
- **AUCUNE limite trades/an** dans la calibration — high recall maximum
- **Faux positifs SP500 acceptables** — Jean-Yves filtre manuellement post-signal
- **Cible 11/11 DETECTED** (compromis 9-10/11 avec outliers documentés)
- **Univers européen complet + US** = configuration paper trading cible

---

## §7. Méta-contexte

**Module 37quinquies = pivot stratégique fondamental** : bot devient **screener high recall** (vs trader autonome low precision).

Conséquences post-DEC-042 :
- Paper trading IBKR : pas pour valider strategy precision (déjà calibrée empirique), mais pour valider **workflow technique + integration broker** sur univers européen + US
- Reporting : montrer **TOUS** les signals detected + scoring
- Jean-Yves arbitre manuellement quoi trader (validation post-signal)

**Sortie définitive cycle « bottleneck shift »** Phase 7-11 + cycle calibration empirique Phase 12-12quinquies. Module 38 (exits LSL) reste pre-condition Jean-Yves lock release DEC-019/020/024.

---

*Brief module 37quinquies émis par Claude Strategist le 2026-05-15 post-mandat Jean-Yves 2 messages clés (extension marchés européens + détection 11 exemples + aucune limite trades + Jean-Yves gère money management). Pivot stratégique fondamental : bot devient screener high recall. Effort M-L ~5-9h. Cible idéale 11/11 DETECTED post-calibration empirique fact-based.*
