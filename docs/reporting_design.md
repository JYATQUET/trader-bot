# Reporting & Metrics — Design Document v1.0

**Auteurs** : Claude Strategist + Jean-Yves
**Date** : mai 2026
**Statut** : Locked — ready for implementation
**Phase** : 3
**Localisation cible** : `docs/reporting_design.md`
**Modules impactés** :
- `reporting/metrics.py` (nouveau)
- `reporting/regimes.py` (nouveau)
- `reporting/html_report.py` (nouveau)
- `reporting/pdf_report.py` (nouveau)
- `reporting/json_export.py` (nouveau)

**Documents liés** :
- `docs/backtest_engine_design.md` (BacktestResult source des données)
- `docs/state_machine_design.md` (TradeRecord et exit_reason)

---

## 1. Contexte et périmètre

Le module reporting consomme `BacktestResult` (records + events + metadata) et produit trois sorties :
- **HTML interactif** : analyse exploratoire, tri, drill-down par trade
- **PDF synthèse** : one-pager exécutif imprimable
- **JSON raw** : format JSONL pour analyses custom externes

**En périmètre** :
- Calcul des métriques agrégées (PnL, winrate, Sharpe, DD, etc.)
- Découpages par année et par régime de marché
- Génération des 3 formats de rapport
- Visualisations standard (equity curve, distrib, heatmap, scatter)

**Hors périmètre** :
- Critères de Go/No-Go Phase 4 (Bloc 6)
- Validation IDEA-007 / 002 (Bloc 7)
- Comparaison entre runs (Phase 4+)
- Live monitoring dashboard (Phase 5)

---

## 2. Métriques agrégées

### 2.1 Métriques de performance

```python
@dataclass(frozen=True)
class PerformanceMetrics:
    # Counts
    n_trades_executed: int                # exclut CANCELLED
    n_trades_cancelled: int
    n_wins: int                            # pnl_R > 0
    n_losses: int                          # pnl_R < 0
    n_breakeven: int                       # pnl_R == 0

    # Win/Loss
    winrate: float                         # n_wins / n_trades_executed
    expectancy_R: float                    # mean(pnl_R) sur exécutés
    expectancy_eur: float                  # mean(pnl_eur) sur exécutés
    profit_factor: float                   # sum(positive_R) / |sum(negative_R)|

    # Magnitude
    avg_win_R: float
    avg_loss_R: float
    largest_win_R: float
    largest_loss_R: float

    # Risk-adjusted
    sharpe_annualized: float               # cf §2.3
    max_drawdown_eur: float
    max_drawdown_pct: float
    max_drawdown_duration_days: int

    # Duration
    avg_duration_days: float
    median_duration_days: float
```

### 2.2 Phase reach rates

Pourcentage des trades exécutés qui ont atteint chaque jalon :

```python
@dataclass(frozen=True)
class PhaseReachRates:
    pct_reached_R1: float                  # max_phase_reached >= P1
    pct_reached_BE_traversed: float        # max_phase_reached >= P2
    pct_reached_R2: float                  # max_phase_reached >= P3
    pct_reached_P4: float                  # max_phase_reached >= TRAILING
    pct_p4_stairs: float                   # final_regime == STAIRS
    pct_p4_climax: float                   # final_regime == CLIMAX
    pct_p4_hyper: float                    # final_regime == HYPER_CLIMAX
```

Important pour comprendre où la stratégie performe : si 60 % des trades n'atteignent même pas R1, la sortie progressive Q5 ne fait pas son travail (ou les filtres laissent passer trop de candidats faibles).

### 2.3 Sharpe annualisé

Calcul sur returns mensuels EUR, avec rf=0 par défaut :

```python
def sharpe_annualized(monthly_returns_eur: pd.Series, rf: float = 0.0) -> float:
    """
    monthly_returns_eur : returns mensuels en EUR (PnL mensuel / capital_reference)
    """
    excess = monthly_returns_eur - rf / 12
    if excess.std() == 0:
        return float('nan')
    return (excess.mean() / excess.std()) * np.sqrt(12)
```

**Convention rf = 0** : simplification Phase 3. À ré-instruire si le backtest s'étend sur des périodes à taux haut (2022-2024 où Fed > 4 %).

### 2.4 Max drawdown

```python
def compute_max_drawdown(equity_curve: pd.Series) -> tuple[float, float, int]:
    """
    Returns (max_dd_eur, max_dd_pct, max_dd_duration_days)
    """
    running_max = equity_curve.cummax()
    drawdown = equity_curve - running_max
    drawdown_pct = drawdown / running_max

    max_dd_eur = drawdown.min()
    max_dd_pct = drawdown_pct.min() * 100

    # Duration : jours entre dernier high avant DD et next high
    ...

    return max_dd_eur, max_dd_pct, max_dd_duration_days
```

### 2.5 Equity curve

Construite par accumulation chronologique des `pnl_eur` à la date d'exit de chaque trade, partant de `capital_reference_eur`.

**Important** : c'est une equity curve "réalisée" (mark-to-market sur les exits seulement, pas les positions ouvertes). Phase 3 first-pass. Une variante "fully marked" inclurait les MTM des positions ouvertes ; à instruire si nécessaire.

---

## 3. Découpages d'analyse

### 3.1 Trois découpages standard

```python
@dataclass(frozen=True)
class ReportSection:
    name: str                              # "Global", "2021", "BULL", etc.
    metrics: PerformanceMetrics
    phase_reaches: PhaseReachRates
    n_trades: int
    period_start: date | None
    period_end: date | None
```

**Rapport contient** :
1. Une `ReportSection` "Global" sur tous les trades exécutés
2. N `ReportSection` "Year-2021", "Year-2022", ..., "Year-2025"
3. M `ReportSection` "BULL", "BEAR" selon régime au moment de l'entrée

### 3.2 Bucketing par régime

Chaque trade est assigné à un seul régime, selon le régime SPY le **jour de l'entrée** (`entry_date`). Pas de re-bucketing si le régime change pendant la vie du trade. Justification : on veut savoir "quand on entre en bull, comment ça se passe".

**Trades CANCELLED** : assigné au régime du `signal_date` pour stats de rejet par contexte. PnL = 0.

---

## 4. Régimes de marché (SPY vs SMA200)

### 4.1 Calcul

```python
def compute_market_regimes(spy_history: pd.DataFrame) -> pd.Series:
    """
    Retourne une Series indexée par date, valeurs ∈ {'BULL', 'BEAR', 'UNKNOWN'}.

    BULL : SPY close > SMA200 du SPY
    BEAR : SPY close <= SMA200 du SPY
    UNKNOWN : avant warm-up SMA200 (premiers ~9 mois) ou data manquante
    """
    spy_history['sma200'] = spy_history['close'].rolling(200).mean()
    regime = pd.Series(index=spy_history.index, dtype=str)
    regime[spy_history['close'] > spy_history['sma200']] = 'BULL'
    regime[spy_history['close'] <= spy_history['sma200']] = 'BEAR'
    regime[spy_history['sma200'].isna()] = 'UNKNOWN'
    return regime
```

### 4.2 Convention SPY data manquante

Si SPY data manquante un jour donné (rare) : utiliser le dernier régime connu. C'est plus stable que `UNKNOWN` qui pollue les buckets.

### 4.3 Régimes affichés

Le rapport affiche les buckets `BULL` et `BEAR` séparément. Le bucket `UNKNOWN` est agrégé dans une note ("X trades sur période non-classifiable") sans détail.

---

## 5. Format JSON raw

### 5.1 Structure de sortie

Dossier `output/backtest_<run_id>/` contenant :

```
metadata.json          # BacktestMetadata complet
config.yaml            # copie config utilisée
records.jsonl          # un TradeRecord par ligne (toutes les phases : exécutés + cancelled)
events.jsonl           # un TradeEvent par ligne (niveau MEDIUM)
events_debug.jsonl     # niveau DEBUG, présent si log_level=DEBUG
metrics.json           # toutes les ReportSection sérialisées
equity_curve.csv       # date, capital_eur, drawdown_pct
regimes.csv            # date, regime
```

### 5.2 Format record (jsonl)

```json
{"trade_id": "abc-123", "ticker": "AAPL", "signal_date": "2021-03-15", "entry_date": "2021-03-22", "exit_date": "2021-05-10", "duration_days": 49, "duration_weeks": 7, "entry_price": 124.5, "stop_initial": 119.0, "R_initial": 5.5, "qty_initial": 18, "exit_price": 138.5, "exits": [{"date": "2021-04-05", "price": 130.0, "qty": 9, "reason": "R1_HALF"}, {"date": "2021-05-10", "price": 138.5, "qty": 9, "reason": "STOP_PHYSICAL_TRAILING"}], "pnl_R": 1.5, "pnl_dollars": 252.0, "pnl_pct": 11.2, "max_phase_reached": "P4_STAIRS", "final_regime": "STAIRS", "exit_reason": "STOP_PHYSICAL_TRAILING", "n_pyramidings": 0, "score_at_signal": 0.78, "splits_applied": []}
```

Format JSONL pour streamabilité et parsing pandas trivial (`pd.read_json('records.jsonl', lines=True)`).

---

## 6. Format HTML

### 6.1 Stack technique

- **Templating** : `jinja2`
- **Charting** : `plotly` (CDN inclus dans le HTML, pas de dépendance)
- **CSS** : minimal inline, palette sobre (gris, navy, accents red/green)
- **Single-file** : un seul `report.html` ouvrable sans serveur

### 6.2 Structure du document

```
report.html
├── Header
│   ├── Run ID, dates, durée d'exécution
│   ├── Hash config, lien vers config.yaml
│   └── 3-4 KPI clés (n_trades, winrate, Sharpe, max DD)
│
├── Section "Global"
│   ├── Equity curve (Plotly, zoom + hover)
│   ├── Drawdown underwater (Plotly)
│   ├── Distribution PnL_R (histogramme Plotly)
│   ├── Tableau métriques (PerformanceMetrics + PhaseReachRates)
│   ├── Heatmap monthly returns
│   └── Scatter R_initial × duration colored by PnL_R
│
├── Section "Par année"
│   └── Pour chaque année : sous-section avec equity curve restreinte + métriques
│
├── Section "Par régime de marché"
│   ├── BULL : métriques + distrib
│   └── BEAR : métriques + distrib
│
├── Section "Top trades"
│   ├── Top 10 winners (table avec lien vers détail)
│   └── Bottom 10 losers
│
└── Section "Tableau complet"
    ├── DataTable filtrable (n_trades lignes)
    └── Colonnes : ticker, dates, pnl_R, exit_reason, regime, max_phase
```

### 6.3 Visuels Plotly

Tous les visuels Plotly sont générés via `plotly.graph_objects` et embeddés via `plotly.offline.plot(..., output_type='div')` dans le template jinja2. Un seul JS file (CDN) référencé en haut.

---

## 7. Format PDF

### 7.1 Stack technique

`weasyprint` : conversion HTML → PDF avec support CSS print.

### 7.2 Contenu (one-pager + annexes)

```
Page 1 : Synthèse exécutive
├── KPIs principaux (winrate, expectancy, Sharpe, max DD)
├── Equity curve compacte
├── 3-5 lignes de "verdict" (Go/No-Go indicators sans la décision)
└── Lien vers report.html pour drill-down

Pages suivantes (annexes optionnelles) :
├── Métriques par année (1 page)
├── Métriques par régime (1 page)
└── Top 5 / Bottom 5 trades (1 page)
```

PDF généré depuis le HTML existant via une feuille CSS print spécifique qui masque les éléments interactifs.

---

## 8. Architecture des modules

### 8.1 Structure

```
reporting/
├── __init__.py            # entry point: generate_report(BacktestResult, output_dir)
├── metrics.py             # PerformanceMetrics, PhaseReachRates, calculs
├── regimes.py             # compute_market_regimes
├── equity_curve.py        # construction equity curve, drawdown
├── html_report.py         # génération HTML via jinja2 + plotly
├── pdf_report.py          # conversion HTML → PDF via weasyprint
├── json_export.py         # sérialisation JSONL
└── templates/
    ├── report.html.j2     # template principal HTML
    └── report_print.css   # CSS print pour PDF
```

### 8.2 API publique

```python
def generate_report(
    result: BacktestResult,
    output_dir: Path,
    formats: list[Literal["html", "pdf", "json"]] = ["html", "pdf", "json"],
) -> ReportArtifacts:
    """
    Génère les 3 formats demandés et écrit dans output_dir.
    Retourne les chemins des artefacts produits.
    """
```

### 8.3 Configuration YAML

```yaml
reporting:
  formats: [html, pdf, json]
  rf_annual: 0.0           # risk-free rate pour Sharpe
  spy_ticker: "SPY"        # pour régimes
  top_n_trades: 10         # top/bottom à afficher
```

---

## 9. Cas extrêmes documentés

| ID | Description | Résultat attendu |
|---|---|---|
| **DR1** | 0 trades exécutés (tout CANCELLED) | Rapport produit avec section "No executed trades" + stats CANCELLED |
| **DR2** | 1 trade unique exécuté | Stats produites, Sharpe = NaN affiché comme "N/A" |
| **DR3** | SPY data manquante intégralement | Tous trades bucket "UNKNOWN", section régimes affiche warning |
| **DR4** | Tous trades en BULL (aucun en BEAR) | Section BEAR affichée avec "No trades in this regime" |
| **DR5** | Mois sans trade exécuté | monthly_return = 0 % pour ce mois, heatmap affiche cellule grise |
| **DR6** | FX move 30 % pendant backtest | PnL_eur reflète le mix gain stock + variation FX, traçable dans events |
| **DR7** | Trade sur ticker delisted dans top 10 | Affiché avec annotation "ticker delisted on YYYY-MM-DD" |
| **DR8** | Equity curve traverse 0 (faillite théorique) | Affiché tel quel, le rapport ne masque pas |
| **DR9** | Run avec n_trades > 1000 | Tableau complet pagine, performance HTML pas dégradée |
| **DR10** | output_dir n'existe pas | Créé automatiquement |

---

## 10. Tests

Coverage cible : ≥ 90 %.

- `tests/reporting/test_metrics.py` — formules sur fixtures, edge cases (DR1, DR2)
- `tests/reporting/test_regimes.py` — bucketing, gestion data manquante
- `tests/reporting/test_equity_curve.py` — construction, drawdown
- `tests/reporting/test_html_report.py` — rendering complet sur fixture mini
- `tests/reporting/test_pdf_report.py` — conversion HTML → PDF
- `tests/reporting/test_json_export.py` — sérialisation/désérialisation roundtrip

**Test integration** : pipeline complet `BacktestResult fixture → generate_report → 3 fichiers produits` valides.

---

## 11. Décisions verrouillées (récap)

| ID | Décision | Justification |
|---|---|---|
| B5.1 | Métriques standard cf §2 | Couvre besoin Go/No-Go Phase 4 |
| B5.2 | Découpages : global + année + régime | Régime essentiel pour comprendre où ça performe |
| B5.3 | Régimes : SPY vs SMA200 | Simple, déterministe, traçable |
| B5.4 | Stack HTML : jinja2 + Plotly statique | Single-file portable |
| B5.5 | Stack PDF : HTML → weasyprint | Réutilise HTML, simple à maintenir |
| B5.6 | JSON : JSONL un record par ligne | Streamable, pandas-friendly |
| B5.7 | Visuels HTML : equity, distrib, heatmap, scatter, top/bot, table | Couverture analyse exploratoire |
| Sharpe | rf = 0 par défaut Phase 3 | Simplification, à ré-instruire Phase 4 |
| Equity curve | Réalisée (sur exits seulement) Phase 3 | Plus simple, à étendre si besoin |
| Bucketing régime | Au moment de l'entry_date | Cohérent avec "quand on entre en bull..." |

---

## 12. Glossaire

| Terme | Définition |
|---|---|
| **Equity curve** | Capital cumulé réalisé en EUR au fil du temps |
| **Drawdown** | Écart entre running max et valeur courante de l'equity |
| **Underwater curve** | Drawdown affiché en % au fil du temps |
| **Profit factor** | Somme des gains / valeur absolue somme des pertes |
| **Sharpe annualisé** | Mesure risk-adjusted, mean/std des returns mensuels × √12 |
| **Phase reach rate** | % de trades atteignant chaque jalon (R1, R2, P4) |
| **Régime BULL/BEAR** | Selon SPY > ou ≤ SMA200 du SPY |
| **JSONL** | JSON Lines, format un objet par ligne |
| **Bucket** | Regroupement de trades par critère (année, régime) |

---

## 13. Mot final

Avec ce module, le backtest produit des outputs **immédiatement actionnables** pour décision Go/No-Go (Bloc 6). Les métriques sont calculées automatiquement, les visuels racontent l'histoire, et le JSON raw permet toute analyse custom future.

**Anchor pour Bloc 6** : les seuils Go/No-Go vont s'appuyer sur les métriques §2 calculées par ce module. Le doc Bloc 6 figera les valeurs cibles (Sharpe ≥ 0.5, etc.) et la procédure de décision.

---

*Document généré conjointement par Claude Strategist et Jean-Yves le 3 mai 2026. Version 1.0, locked.*
