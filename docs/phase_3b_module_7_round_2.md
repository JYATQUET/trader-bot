# Phase 3b — Module 7 (`corporate_actions.py`) — Round 2 lock

**Date** : 4 mai 2026
**Statut** : Round 2 (détails) lockée. Round 3 à venir dans nouvelle conversation : rédaction de DEUX briefs v1.0 (data/earnings.py + strategy/corporate_actions.py).
**Prérequis Round 3** : ce document + `phase_3b_module_7_round_1.md` + `phase_3b_handoff_intermediate_modules_1_5.md` + `state_machine_design.md` + `brief_order_engine.md` (template).
**Engagement #4-bis** : appliqué — grep data layer Phase 1 (`data/calendars.py` 276 lignes intégral, `data/providers.py` extraits corporate actions) + types figés (`strategy/types.py` post-157185a) consultés AVANT toute proposition de schémas ou signatures.
**HEAD agent attendu** : 3456d0e (squelette doc IDEA-009). Stand-by jusqu'aux deux briefs v1.0.

---

## Périmètre Round 2

Round 2 a couvert les 6 open questions Round 1 + 2 décisions structurantes émergées du grep data layer.

**Open questions traitées** :
1. ✅ Q1 — Seuil N pour détection delisting (CA-Q12)
2. ✅ Q2 — Schémas exacts EarningsCalendar / SplitsHistory / DividendsHistory
3. ✅ Q3 — Algo séquençage D14 (split + earnings même date)
4. ✅ Q4 — Périmètre test integration mod7 ↔ mod4 ↔ mod11
5. ✅ Q5 — Earnings J = vendredi férié → décalage à lundi
6. ✅ Q6 — Plan de tests détaillé

**Décisions structurantes émergées** :
- ✅ DEC-A — Earnings : module séparé `data/earnings.py` (pattern macro-like, FAIL-CLOSED)
- ✅ DEC-B — Splits : no-mutation TradeContext (Q7 bundle adjusted suffit, INV-1 strict restauré)

---

## Décisions lockées Round 2

### DEC-A — Earnings calendar dans module séparé `data/earnings.py`

**Contexte (grep)** : `data/calendars.py` ne contient AUCUNE API earnings (vérifié intégralement). La docstring annonce explicitement : *« Earnings calendar uses a different policy (FAIL-CLOSED) and lives in a later module. »* Aucune référence à `yf.Ticker.earnings_dates` dans `data/providers.py`.

**Décision** : créer un module Phase 1 retardé `data/earnings.py`, jumeau structurel de `data/calendars.py` mais avec politique FAIL-CLOSED.

**Justification** :
1. Suit la roadmap déjà documentée dans la docstring `calendars.py`
2. Politique FAIL-CLOSED earnings ≠ politique FAIL-OPEN macro → mélanger dans un seul fichier forcerait des branches conditionnelles partout (anti-pattern)
3. Pattern `MacroCalendar` + `MacroFreshnessReport` + `check_macro_freshness` directement transposable

**Surface API attendue (squelette à locker Round 3)** :

```python
# data/earnings.py — squelette pré-spec

@dataclass(frozen=True, slots=True)
class EarningsEntry:
    """Single earnings event for one ticker."""
    ticker: str
    earnings_date: date          # Already snapped to next_trading_day (Q5)
    raw_date: date               # Original yfinance date (for diagnostics)
    fetched_at: datetime         # Cache provenance


@dataclass(frozen=True, slots=True)
class EarningsCalendar:
    """Per-ticker earnings calendar, frozen for the run (CA-Q15)."""
    entries: dict[str, tuple[EarningsEntry, ...]]  # ticker → sorted by date
    fetched_at: datetime

    def next_earnings_after(self, ticker: str, ref: date) -> EarningsEntry | None: ...
    def is_known(self, ticker: str) -> bool: ...
    def latest_fetch_age_days(self, today: date) -> int: ...


@dataclass(frozen=True, slots=True)
class EarningsFreshnessReport:
    """Per-ticker freshness — FAIL-CLOSED on UNKNOWN or STALE."""
    ticker: str
    status: Literal["FRESH", "STALE", "UNKNOWN"]
    age_days: int | None
    message: str

    @property
    def must_block(self) -> bool:
        return self.status in {"STALE", "UNKNOWN"}


def fetch_earnings_calendar(
    tickers: Iterable[str], today: date | None = None,
) -> EarningsCalendar: ...

def check_earnings_freshness(
    calendar: EarningsCalendar, ticker: str, today: date,
    max_age_days: int = 7,         # CA-Q8 lock
) -> EarningsFreshnessReport: ...
```

**Conséquences cascade** :
- Round 3 stratège livre **DEUX briefs v1.0**, pas un :
  1. Brief amont `data/earnings.py` (work-item Phase 1 retardé)
  2. Brief module 7 `strategy/corporate_actions.py`
- L'agent reste en stand-by sur 3456d0e jusqu'aux **deux** briefs consolidés
- Snapshot earnings = freeze début backtest (CA-Q15), `EarningsCalendar` immutable durant le run

**Q5 résolution** : la normalisation `earnings_date_effective = next_trading_day(earnings_date_raw)` se fait côté `fetch_earnings_calendar` (data layer), pas côté module 7. Module 7 reçoit toujours des trading days propres dans `EarningsEntry.earnings_date` ; `raw_date` conservé pour diagnostics. Cas de bord traités : earnings date sur week-end, sur férié US (Memorial Day, Independence Day, Thanksgiving, MLK Day, etc.), sur Black Friday early-close (= trading day, pas d'impact).

---

### DEC-B — Splits : no-mutation TradeContext (INV-1 strict restauré)

**Contexte (grep)** : la docstring `data/providers.py` documente que `OHLCVBundle.adjusted = raw OHLC * Adj Close / Close` produit la grille post-tous-splits-et-dividends. yfinance `Close` est déjà split-adjusted upstream. `OHLCVBundle` est build une fois sur la fenêtre `[start, end]` du backtest.

**Conséquence** : toutes les bars consommées par le runner sont sur la **grille finale** (post tous les splits dans la fenêtre). `TradeContext` figé en J0 utilise des `entry_price`, `target_r1`, `target_r2`, `stop_initial` qui sont **déjà cohérents** avec la grille post-split observée en J100 si un split intervient à J50.

**Décision** : `apply_split` ne mute QUE `state.qty`. `TradeContext` reste strictement immutable. INV-1 redevient strict ("Every field is fixed for the trade's economic lifetime, period.").

**Pseudo-code helper** :

```python
def _apply_split(
    state: TradeState, ticker: str, ratio: float, day: date,
) -> tuple[TradeState, StateMachineEvent]:
    """Mutates state.qty only (DEC-B). ctx unchanged."""
    f_ratio = Fraction(ratio).limit_denominator(10_000)
    new_qty_frac = Fraction(state.qty) * f_ratio
    new_qty = int(new_qty_frac)                        # floor
    cash_in_lieu = float(new_qty_frac - new_qty)
    new_state = replace(state, qty=new_qty)
    event = StateMachineEvent(
        event_type="SPLIT_APPLIED",
        payload={
            "ohlcv_date": day,
            "ticker": ticker,
            "ratio": ratio,
            "qty_old": state.qty,
            "qty_new": new_qty,
            "cash_in_lieu_shares": cash_in_lieu,
        },
    )
    return new_state, event
```

**Justification** :
1. Bundle adjusted (Q7) garantit l'équivalence économique par construction au moment du fetch — pas besoin de la rejouer au runtime
2. Restaure INV-1 strict (CA-Q4 amendé : « INV-1 is strict, period. The bundle adjusted (Q7) handles split arithmetic at fetch time, not at runtime. Splits update only `state.qty`. »)
3. Élimine le risque de double-adjustment (mutation runtime appliquée sur des prix déjà adjusted = bug)
4. Réduit la surface tests : pas besoin de tester équivalence économique post-split, garantie par construction
5. Aligné avec philosophie data layer (Q7 fait le travail au fetch, pas au runtime)

**Caveat documenté** : si Phase 4 bascule vers Polygon (IDEA-001) avec données pré-ajustement-only, lire à nouveau ce brief avant adaptation. Pour Phase 3 (yfinance), no-mutation est correct.

**Conséquences cascade sur décisions Round 1** :
- **CA-Q4 amendé** : « INV-1 is strict, period. »
- **CA-Q2** (`CorporateActionResult`) : champ `new_context` gardé pour symétrie API mais en pratique `result.new_context is ctx_input` toujours
- **CA-Q5** (qty truncation `floor(qty / ratio)`) : appliquée uniquement sur `state.qty`
- **CA-Q10** (Fraction interne, float API) : appliquée à l'arithmétique qty seule
- **`state_machine_design.md` §3.2** : pseudocode `apply_split` y figurant (mute entry_price, stop_initial, R_initial, etc.) est **invalidé**. Pas de modification du source design ; ce handoff Round 2 documente la révision.

---

### CA-Q12 — Seuil N delisting

**Décision** : N = 5 trading days consécutifs sans bar OHLCV → FORCED_EXIT_DELISTED at last_close.

**Justification** :
- N=1 ou 3 : trop sensible aux glitches yfinance transient (faux positifs)
- N=5 : ≈ 1 semaine bourse complète, aligne avec **DB3** documenté `backtest_engine_design.md` §7
- N=10 : trop laxiste, IBKR force-close typiquement < 7 jours sur vrai delisting

**Spécification** :
- Unité : 5 trading days consécutifs (pas calendar days), cohérent `clock.trading_dates` module 11
- Compteur maintenu par le **runner module 11**, passé en argument à `evaluate_corporate_actions`
- Module 7 reçoit `consecutive_no_data_days: int` et `last_known_close, last_known_close_date` du runner
- Trigger : `consecutive_no_data_days >= 5` → forced exit at `last_close`
- Pas de rollback si data revient après FORCED_DELISTED (faux-positifs très rares)
- Pas d'event intermédiaire DATA_GAP_WARNING (bruit dans les events) — re-traçable depuis data feeder si besoin diagnostic

---

### Q4 — Test intégration mod7 ↔ mod4

**Décision** : 1 test intégration obligatoire mod7→mod4 sur scénario split (post-DEC-B).

**Mod7↔mod11** : reporté à module 11 (test_runner). Pas dans périmètre tests module 7.

**Mod7→mod4 forced exit** : couvert par tests unitaires module 7 (assertion `phase == CLOSED`), pas besoin d'intégration.

**Scénario test (post-DEC-B)** :

```
Setup:
  ctx : entry=25.0, stop=22.5, r=2.5, qty_initial=10, R1=27.5, R2=30.0
        (déjà sur grille post-split du bundle adjusted)
  state pre-split : phase=OPEN_RISK, qty=10, mental_stop=22.5
  splits_calendar : split 4-for-1 le J  (ratio = 4)
  bar(J) : open=26, close=27 (post-split via bundle adjusted)

Acte:
  result = evaluate_corporate_actions(ctx, state, J, ...)
  → result.new_context : IDENTIQUE à ctx (assertion : result.new_context is ctx)
  → result.new_state : qty=40, mental_stop=22.5 (unchanged)
  → events: (SPLIT_APPLIED with qty_old=10, qty_new=40,)
  → exit_action: None

  update = update_position_daily(result.new_context, result.new_state, J, bar_J)
  → close=27 < target_r1=27.5 → reste OPEN_RISK, pas de transition R1_HIT

Assertions critiques:
  - result.new_context is ctx (identité, pas juste équivalence)
  - state.qty *= ratio (40 = 10 * 4)
  - INV-1 strict respecté
  - update_position_daily n'est pas perturbé par new_state.qty=40
```

---

### Q3-bis — Module 7 callable en P4 (TRAILING)

**Décision** : option (a) — module 7 traite splits/dividends/delisting en P4 normalement, earnings skip (gating P0/P1 conservé).

**Justification** : plus simple, pas de coupling avec module 5 (exit_engine), splits en P4 sont rares mais possibles, pas de fragmentation des responsabilités. Module 7 et module 5 (exit_engine) restent indépendants.

---

## Algo séquençage D14 finalisé

Pseudo-code complet de `evaluate_corporate_actions` (ordre verrouillé : split → delisting → earnings → dividend tracing, early-return sur exit forcé) :

```python
def evaluate_corporate_actions(
    ctx: TradeContext,
    state: TradeState,
    today: date,
    bar: DailyBar | None,
    earnings_calendar: EarningsCalendar,
    actions_window: pd.DataFrame,            # OHLCVBundle.actions slice ticker
    consecutive_no_data_days: int,           # maintenu par runner
    last_known_close: float,                 # passé par runner
    last_known_close_date: date,             # passé par runner
    clock: Clock,                            # next/previous trading day
) -> CorporateActionResult:
    """
    Pre: state.phase != Phase.CLOSED.
    Pre: today est un trading day.
    Post: Au plus un FORCED_EXIT par appel (early-return).
    """
    events: list[StateMachineEvent] = []

    # ── Step 1: Detect events at date `today` ─────────────────────
    split_ratio = _read_split_ratio(actions_window, today)
    dividend_amt = _read_dividend_amount(actions_window, today)

    # ── Step 2: Apply split FIRST (mutates state.qty only — DEC-B) ─
    if split_ratio is not None:
        state, split_event = _apply_split(state, ctx.ticker, split_ratio, today)
        events.append(split_event)

    # ── Step 3: Delisting check (highest-priority) ────────────────
    if consecutive_no_data_days >= 5:
        state, exit_action, delist_event = _forced_exit_delisted(
            ctx, state, today, last_known_close, last_known_close_date,
            consecutive_no_data_days,
        )
        events.append(delist_event)
        return CorporateActionResult(
            new_context=ctx, new_state=state,
            events=tuple(events), exit_action=exit_action,
        )

    # ── Step 4: Earnings avoidance (P0/P1 only — CA-Q9) ───────────
    if state.phase in {Phase.OPEN_RISK, Phase.OPEN_HALF_BE}:
        freshness = check_earnings_freshness(
            earnings_calendar, ctx.ticker, today, max_age_days=7,
        )

        if freshness.must_block:
            # FAIL-CLOSED on STALE/UNKNOWN
            exit_price = bar.close if bar is not None else last_known_close
            state, exit_action, earn_event = _forced_exit_earnings(
                ctx, state, today, exit_price,
                eve_reason="stale_calendar",
                stale_status=freshness.status,
            )
            events.append(earn_event)
            return CorporateActionResult(
                new_context=ctx, new_state=state,
                events=tuple(events), exit_action=exit_action,
            )

        # Calendar fresh: check next earnings
        next_e = earnings_calendar.next_earnings_after(ctx.ticker, today)
        if next_e is not None:
            eve = clock.previous_trading_day(next_e.earnings_date)
            if today == eve:
                exit_price = bar.close if bar is not None else last_known_close
                state, exit_action, earn_event = _forced_exit_earnings(
                    ctx, state, today, exit_price,
                    eve_reason="detected",
                    earnings_date=next_e.earnings_date,
                )
                events.append(earn_event)
                return CorporateActionResult(
                    new_context=ctx, new_state=state,
                    events=tuple(events), exit_action=exit_action,
                )

    # ── Step 5: Dividend tracing (no mutation, all phases) ────────
    if dividend_amt is not None:
        div_event = StateMachineEvent(
            event_type="DIVIDEND_RECORDED",
            payload={
                "ohlcv_date": today,
                "ticker": ctx.ticker,
                "dividend_per_share": dividend_amt,
                "qty_at_ex_date": state.qty,
                "gross_amount_usd": dividend_amt * state.qty,
            },
        )
        events.append(div_event)

    # ── Step 6: Return (no forced exit path) ──────────────────────
    return CorporateActionResult(
        new_context=ctx, new_state=state,
        events=tuple(events), exit_action=None,
    )
```

### Helpers privés à implémenter

- `_read_split_ratio(actions: pd.DataFrame, day: date) -> float | None`
- `_read_dividend_amount(actions: pd.DataFrame, day: date) -> float | None`
- `_apply_split(state, ticker, ratio, day) -> tuple[TradeState, StateMachineEvent]` (DEC-B implementation)
- `_forced_exit_earnings(ctx, state, day, exit_price, eve_reason, **payload_extras) -> tuple[TradeState, ExitAction, StateMachineEvent]`
- `_forced_exit_delisted(ctx, state, day, last_close, last_close_date, no_data_days) -> tuple[TradeState, ExitAction, StateMachineEvent]`

### Points subtils lockés Round 2

- **P1** : `consecutive_no_data_days` maintenu par runner module 11, passé en argument. Module 7 sans mémoire entre appels (principe pureté).
- **P2** : `last_known_close, last_known_close_date` maintenus par runner également. Module 7 ne fait pas de lookup historique.
- **P3** : `bar` peut être `None` si `consecutive_no_data_days >= 5` (delisting). Step 4 (earnings) avec `bar=None` → utilise `last_known_close` pour `exit_price`. Edge-case rare mais cohérent.
- **P4** : Trade en P2/P3/P4 + split → step 2 mute qty seul, ctx inchangé, return sans early-exit. `physical_stop` numériquement inchangé (cohérent avec bundle adjusted).
- **P5** : D14b (split J + earnings J+1) : step 2 mute qty (ex 10→40), step 4 forced exit at `bar.close` ce jour J (post-split). `qty=40` exitée. PnL_R cohérent économiquement par construction bundle.
- **P6** : Module 7 callable en P4 (Q3-bis option a).

---

## Surface types finale (post-Round 2)

### Nouveaux types `strategy/types.py`

```python
@dataclass(frozen=True, slots=True)
class CorporateActionResult:
    new_context: TradeContext       # Always == input (DEC-B). Symétrie API conservée.
    new_state: TradeState           # qty muté si split, phase=CLOSED si forced exit
    events: tuple[StateMachineEvent, ...]
    exit_action: ExitAction | None  # populated for forced exits only
```

### Extensions `strategy/types.py`

```python
StateMachineEventType = Literal[
    # ... existing 12 values (modules 4-5-6) ...
    # NEW module 7 (4 values, UPPER_SNAKE_CASE — cohérent modules 4-5)
    "SPLIT_APPLIED",
    "FORCED_EXIT_EARNINGS",
    "FORCED_EXIT_DELISTED",
    "DIVIDEND_RECORDED",
]

ExitActionReason = Literal[
    # ... existing 5 values ("STOP_PHYSICAL", "GAP_DOWN", "GAP_UP", "TARGET", "DORMANT") ...
    # NEW module 7 (2 values)
    "FORCED_EARNINGS",     # eve_of_earnings detected, P0/P1 only
    "FORCED_DELISTED",     # 5+ trading days no-data
]
```

### Naming convention notes

- Module 7 : SCREAMING_SNAKE_CASE (cohérent modules 4-5). IDEA-012 ouverte pour relooker module 6 (`order_executed` → `ORDER_EXECUTED`) plus tard.
- `DIVIDEND_RECORDED` retenu (vs `DIVIDEND_RECEIVED` Round 1) : « received » suggère cash flow encaissé, alors que Q7 (prix ajustés) n'encaisse pas explicitement le dividende — il est implicite dans la baisse de close. L'event est un log/trace pour module 8 (trade_log), pas une opération financière. Naming plus précis sur le rôle réel.

### Réutilisations (inchangées)

- `TradeContext` : **jamais muté** (DEC-B), passé en argument et retourné identique
- `TradeState` : muté via `replace()` post-split (qty), `phase=CLOSED` post-forced-exit
- `Phase.CLOSED` : terminal pour sorties forcées
- `ExitAction` : réutilisé tel quel
- `create_initial_state` (state_machine module 4) : pas appelé par module 7 (pas de création de trade)

### Pas de modification

- `Phase` enum : phases existantes suffisent
- `OHLCVBundle.actions` : consommé directement, pas de wrapper côté `strategy/types.py`

---

## Plan de tests (34 tests cibles)

Cible : ≥ 90 % coverage. Fichier : `tests/strategy/test_corporate_actions.py`.

### Catégorie 1 — Splits (9 tests)

| # | Test | Vérifie |
|---|---|---|
| 1 | Split forward 4-for-1 nominal | `qty_old=10 → qty_new=40`, ratio=4.0, ctx INCHANGÉ (`is`), event SPLIT_APPLIED payload complet |
| 2 | Split reverse 1-for-10 (ratio=0.1) | `qty_old=53 → qty_new=5`, `cash_in_lieu=0.3`, type Fraction interne |
| 3 | Split 3-for-2 (ratio=1.5) | `qty_old=10 → qty_new=15`, `cash_in_lieu=0.0` |
| 4 | Split 7-for-3 (ratio fractionnaire) | `qty_old=10 → qty_new=23`, `cash_in_lieu=0.333…`, vérifier précision Fraction |
| 5 | Split sur trade en P0 | Phase préservée (OPEN_RISK), pas de transition state machine |
| 6 | Split sur trade en P1 | Phase préservée (OPEN_HALF_BE) |
| 7 | Split sur trade en P2 | Phase préservée (OPEN_HALF_BE_PHYSICAL), `physical_stop` numériquement inchangé |
| 8 | Split sur trade en P3 | Phase préservée (OPEN_FREE) |
| 9 | Split sur trade en P4 | Q3-bis (a) : split appliqué, qty muté, phase TRAILING préservée |

### Catégorie 2 — Earnings forced exit (10 tests)

| # | Test | Vérifie |
|---|---|---|
| 10 | Eve of earnings détecté en P0 | `exit_action.reason="FORCED_EARNINGS"`, exit_price=bar.close, event FORCED_EXIT_EARNINGS payload `eve_reason="detected"` |
| 11 | Eve of earnings détecté en P1 | Idem, phase finale = CLOSED, qty=0 |
| 12 | Earnings J détectée en P2 | **Pas de forced exit** (gating phase P0/P1) |
| 13 | Earnings J détectée en P3 | **Pas de forced exit** |
| 14 | Earnings J détectée en P4 | **Pas de forced exit** |
| 15 | Calendar STALE en P0 | FAIL-CLOSED forced exit, `eve_reason="stale_calendar"`, `stale_status="STALE"` |
| 16 | Calendar UNKNOWN (ticker absent) en P0 | FAIL-CLOSED forced exit, `stale_status="UNKNOWN"` |
| 17 | Calendar FRESH, pas d'earnings à venir | Pas de forced exit, return normal |
| 18 | Earnings J+2 (pas eve) en P0 | Pas de forced exit, `today != eve` |
| 19 | Earnings J = vendredi férié (snap to lundi suivant côté data layer) | eve=jeudi → exit at close jeudi |

### Catégorie 3 — Delisting (5 tests)

| # | Test | Vérifie |
|---|---|---|
| 20 | `consecutive_no_data_days=5`, P0 | FORCED_EXIT_DELISTED at last_close, `exit_action.reason="FORCED_DELISTED"`, payload `consecutive_no_data_days=5` |
| 21 | `consecutive_no_data_days=4` | Pas de forced exit, return normal |
| 22 | `consecutive_no_data_days=10` | Forced exit (compteur dépasse seuil) |
| 23 | Delisting en P3 | Forced exit appliqué (toutes phases) |
| 24 | Delisting + earnings simultané | Step 3 prioritaire : DELISTED gagne (early-return), earnings non-évalué |

### Catégorie 4 — Dividends (3 tests)

| # | Test | Vérifie |
|---|---|---|
| 25 | Dividend ex-date détecté | Event DIVIDEND_RECORDED, payload complet, **state inchangé** (qty, phase, stops) |
| 26 | Dividend en P4 | Event émis, pas de forced exit (P4 OK pour dividend tracing) |
| 27 | Dividend de 0.0 (edge mask) | Pas d'event (DataFrame action déjà filtré non-zero, mais guard explicite) |

### Catégorie 5 — Séquençage D14 (4 tests)

| # | Test | Vérifie |
|---|---|---|
| 28 | D14a : earnings J détectée au close J-1 (split irrelevant) | Forced exit J-1, split J jamais appliqué (état terminal) |
| 29 | D14b : split J + earnings J+1 (eve = J) en P0 | Step 2 mute qty (10→40), Step 4 forced exit at close J avec `qty=40` exitée |
| 30 | D14c : split J + dividend J | Step 2 split appliqué, Step 5 dividend recorded avec `qty_at_ex_date=qty_new` |
| 31 | D14d : split J + earnings J+1 + dividend J | Steps 2 (split), 4 (forced exit), 5 jamais atteint (early-return). Dividend J **non recordé** (le forced exit prend le dessus) |

### Catégorie 6 — Edge cases & invariants (2 tests)

| # | Test | Vérifie |
|---|---|---|
| 32 | Aucun event ce jour | Return `CorporateActionResult(new_context=ctx, new_state=state, events=(), exit_action=None)`, `result.new_context is ctx`, `result.new_state == state` |
| 33 | INV-1 strict respecté sur 100 trading days simulés (bundle adjusted) | Boucle 100 jours avec splits + dividends, assertion finale : `ctx_initial is ctx_final` (jamais re-créé) |

### Test intégration mod7→mod4 (1 test)

| # | Test | Vérifie |
|---|---|---|
| 34 | Scénario split B1 + update_position_daily next day | `result.new_context is ctx`, qty=40 propagée, `update_position_daily(ctx, new_state, J+1, bar)` ne crashe pas, transitions cohérentes |

### Total : 34 tests

Au-delà de l'estimation Round 1 (30-40 tests). Bien aligné. Coverage cible ≥ 90 % atteinte par construction (toutes les branches du pseudo-algo §Q3 ont au moins 1 test direct).

### Fixtures factories à fournir (extension `tests/strategy/conftest.py`)

```python
def make_trade_context(ticker="AAPL", entry=100.0, stop=90.0, qty=10, **overrides) -> TradeContext: ...

def make_trade_state(phase=Phase.OPEN_RISK, qty=10, mental_stop=90.0, **overrides) -> TradeState: ...

def make_actions_df(
    splits: dict[date, float] = None,
    dividends: dict[date, float] = None,
) -> pd.DataFrame:
    """Build OHLCVBundle.actions-shaped DataFrame for tests."""

def make_earnings_calendar(
    entries: dict[str, list[date]],
    fetched_at: datetime = None,
    snap_to_trading_day: bool = True,
) -> EarningsCalendar: ...

def make_clock(holidays: list[date] = None) -> Clock: ...
```

---

## Récap consolidé décisions Round 1 + Round 2

### Architecture (Round 1)

- **CA-Q1** : runner appelle `evaluate_corporate_actions(ctx, state, J, ...)` AVANT `update_position_daily(ctx_new, state_new, J)`. State_machine reste agnostique.
- **CA-Q2** : type `CorporateActionResult` (frozen+slots) ; champ `new_context` gardé pour symétrie API mais en pratique toujours == input (DEC-B).
- **CA-Q3** : SCREAMING_SNAKE_CASE pour module 7. IDEA-012 ouverte pour relooker module 6.
- **CA-Q4 (amendé Round 2)** : INV-1 strict, period. Pas d'exception corporate-actions sur ctx (DEC-B).
- **CA-Q15** : calendar earnings snapshot freeze début backtest, immutable durant le run.

### Earnings (Round 1 + Round 2)

- **CA-Q6** : évaluation au close J-1, sortie immédiate at close J-1 si earnings J détecté (eve_of_earnings).
- **CA-Q7** : V1 traite `earnings_date` tel que livré (yfinance), sans distinction BMO/AMC. IDEA-013 V2.
- **CA-Q8** : 7 jours pour earnings, 60 jours pour macro.
- **CA-Q9** : strict respect du design §6.2 — aucune action automatique en P2-P4. IDEA-014 si edge backtest.
- **DEC-A (Round 2)** : module séparé `data/earnings.py`, FAIL-CLOSED.
- **Q5 (Round 2)** : normalisation `next_trading_day` côté data layer, module 7 reçoit trading days propres.

### Splits / Dividendes (Round 1 + Round 2)

- **CA-Q5** : `floor(qty / ratio)` + `cash_in_lieu_shares` traqué dans payload event.
- **CA-Q10** : API publique `float`, arithmétique interne `fractions.Fraction`.
- **CA-Q11** : event `DIVIDEND_RECORDED` (renommé Round 2 vs RECEIVED) traqué pour module 8, pas de mutation state/ctx.
- **DEC-B (Round 2)** : splits no-mutation TradeContext, mute uniquement state.qty. Bundle adjusted (Q7) suffit.

### Cas extrêmes (Round 1 + Round 2)

- **CA-Q12** : sortie forcée at last_close, reason `FORCED_DELISTED`. Seuil N=5 trading days consécutifs sans data (locked Round 2).
- **CA-Q13** : Merger OUT_OF_SCOPE V1, IDEA-010 P3.
- **CA-Q14** : Spinoff OUT_OF_SCOPE V1, IDEA-011 P3.

### Séquençage D14 (Round 2)

- Ordre : split (Step 2) → delisting (Step 3) → earnings (Step 4) → dividend tracing (Step 5)
- Early-return sur tout forced exit (delisting, earnings)
- Au plus 1 forced exit par appel
- Module 7 sans mémoire entre appels (compteurs maintenus par runner)

### Q3-bis (Round 2)

- Module 7 callable en P4 (TRAILING) : splits/dividends/delisting OK, earnings skip (gating P0/P1)
- Pas de coupling avec module 5 (exit_engine)

---

## IDEAs ouvertes (Round 1 + Round 2)

- **IDEA-010** : Merger/Acquisition support (P3, post-V1)
- **IDEA-011** : Spinoff support (P3, post-V1)
- **IDEA-012** : Relooking events module 6 en SCREAMING_SNAKE (cohérence)
- **IDEA-013** : Earnings BMO/AMC distinction (P2, V2)
- **IDEA-014** : Earnings P3/P4 paranoid exit configurable (P3, post-backtest 5 ans)

À ajouter dans `IDEAS.md` au démarrage Round 3.

---

## Prochaine étape — Round 3

### Contenu Round 3 (nouvelle conversation)

**Deux briefs v1.0 à rédiger** (DEC-A oblige) :

1. **Brief amont `data/earnings.py`** — work-item Phase 1 retardé
   - Surface API : `EarningsEntry`, `EarningsCalendar`, `EarningsFreshnessReport`, `fetch_earnings_calendar`, `check_earnings_freshness`
   - Politique FAIL-CLOSED + freshness 7j (CA-Q8)
   - Snapshot CA-Q15 (immutable run)
   - Normalisation next_trading_day (Q5)
   - Cache + provenance (`fetched_at`, `raw_date`)
   - Tests : ~15-20 tests (similaire `tests/data/test_calendars.py`)
   - Estimation : 5-8 échanges agent

2. **Brief module 7 `strategy/corporate_actions.py`**
   - Surface API : `evaluate_corporate_actions`, `CorporateActionResult`, helpers privés
   - Algo séquençage finalisé (§Algo D14 ci-dessus)
   - Extensions types (`StateMachineEventType` +4, `ExitActionReason` +2)
   - Plan tests 34 cas (§Plan de tests ci-dessus)
   - Estimation : 8-12 échanges agent

### Round implémentation agent

- Agent reste en stand-by sur 3456d0e jusqu'aux **deux** briefs v1.0
- Ordre d'implémentation conseillé : `data/earnings.py` AVANT `strategy/corporate_actions.py` (dépendance forte)
- Régression : 314 tests modules 1-6 doivent rester verts

### Estimation cycle restant

- Round 3 stratège (rédaction 2 briefs v1.0) : ~10-15 échanges
- Round implémentation agent (`data/earnings.py` + `corporate_actions.py`) : ~25-30 échanges
- Total avant module 7 livré : ~35-45 échanges

---

## Message d'ouverture suggéré pour nouvelle conversation Round 3

```
Phase 3b — Module 7 corporate_actions.py — Round 3 design.

Round 1 + Round 2 lockés. Cf documents project knowledge :
- phase_3b_module_7_round_1.md (architecture CA-Q1..Q15)
- phase_3b_module_7_round_2.md (DEC-A, DEC-B, algo D14, plan tests 34 cas)
- phase_3b_handoff_intermediate_modules_1_5.md (conventions)

Périmètre Round 3 : rédaction de DEUX briefs v1.0 :
1. Brief amont data/earnings.py (work-item Phase 1 retardé, FAIL-CLOSED)
2. Brief module 7 strategy/corporate_actions.py

Engagements actifs :
- #4 (cohérence interne brief)
- #4-bis (vérification brief ↔ types existants src/trader_bot/strategy/* post-157185a)

Pas de code agent attendu pendant Round 3. Agent stand-by sur 3456d0e
jusqu'aux deux briefs consolidés v1.0.

Démarrer par le brief data/earnings.py (dépendance amont), puis brief
module 7. Format template : brief_order_engine.md.
```

---

## Engagements stratège acquis Round 1+2 — actifs Round 3

- **#1** : Distinguer décisions architecturales lockées vs détails à instruire
- **#2** : Vérification anti-monotonicité sur conditions composées (N/A pour module 7 mais à garder)
- **#3** : Distinguer source design (immutable) vs handoff round (révision documentée)
- **#4** : Relecture cohérence interne brief
- **#4-bis** : **Vérification brief ↔ code livré post-157185a AVANT publication**. Acquis Round 1, renforcé Round 2 (grep complet data layer). À maintenir Round 3 sur les types `EarningsCalendar`, `OHLCVBundle`, signatures helpers.

---

*Mini-handoff Round 2 généré conjointement par Claude Strategist et Jean-Yves le 4 mai 2026.*
*Round 1 → 14 décisions architecturales. Round 2 → 6 open questions résolues + 2 décisions structurantes (DEC-A, DEC-B). Round 3 → rédaction 2 briefs v1.0.*
