# Brief implémentation — `strategy/corporate_actions.py` (v1.0)

**Module** : `strategy/corporate_actions.py`
**Phase** : 3b — module 7 (corporate actions : earnings forced exit, splits, dividends, delisting)
**Source spec** : `phase_3b_module_7_round_1.md` (architecture CA-Q1..Q15) + `phase_3b_module_7_round_2.md` (DEC-A, DEC-B, algo D14, plan tests) + ce brief
**Source design** : `state_machine_design.md` §6.2 (cas D5/D6 earnings forced exit), §6.3 (splits)
**Source formation** : N/A (logique infrastructure trade lifecycle, pas de règle de trading directe)
**Tests cibles** : `tests/strategy/test_corporate_actions.py`
**Coverage cible** : ≥ 90 %
**Dépendances code** :
- `strategy/types.py` (extension : `CorporateActionResult`, `Clock` Protocol, +4 valeurs `StateMachineEventType`, +2 valeurs `ExitActionReason`)
- `data/earnings.py` (work-item amont, brief séparé v1.0 livré conjointement)
- `pandas` (consommation `OHLCVBundle.actions` slice ticker)
- `fractions.Fraction` (stdlib, arithmétique split CA-Q10)
**Pas de dépendance sur** : `state_machine.py` (state_machine reste agnostique du module 7, CA-Q1), `exit_engine.py` (Q3-bis : pas de coupling), `order_engine.py`, `trade_log.py`, `portfolio_engine.py`, `backtest/runner.py`
**Auteurs spec** : Claude Strategist + Jean-Yves
**Date lock v1.0** : 4 mai 2026

---

## 1. Objectif

Implémenter la couche **corporate actions** consommée par le runner backtest (module 11) AVANT chaque appel `update_position_daily(ctx, state, J)`. Le module détecte et applique les événements corporate qui mutent une position ouverte (`state.phase != Phase.CLOSED`).

**Contrats** :
1. **Splits** : ajustement `state.qty` (multiplication par ratio, floor pour fractions). `TradeContext` JAMAIS muté (DEC-B). Bundle adjusted (Q7) garantit l'équivalence économique par construction au fetch — pas de mutation runtime.
2. **Earnings** : sortie forcée P0/P1 au close J-1 si earnings J détecté (cas D5/D6 design §6.2). FAIL-CLOSED sur calendrier `STALE` ou `UNKNOWN` (CA-Q8). P2/P3/P4 : aucune action (CA-Q9).
3. **Delisting** : sortie forcée at last_close si N=5 trading days consécutifs sans bar OHLCV (CA-Q12). Toutes phases concernées.
4. **Dividends** : event `DIVIDEND_RECORDED` traçable pour module 8, **aucune mutation** state ni ctx (Q7 prix ajustés gère la baisse comptable). Toutes phases concernées.
5. **Séquençage D14 multi-events** : ordre verrouillé split → delisting → earnings → dividend tracing. Au plus 1 forced exit par appel (early-return).
6. **Module pur** (no I/O, no logging, events dans le résultat). Sans mémoire entre appels (compteurs maintenus par runner module 11).
7. **Module appelable en P4** (Q3-bis) : splits/dividends/delisting OK, earnings skip (gating P0/P1).

**Out-of-scope V1** :
- Merger/Acquisition (IDEA-010, P3)
- Spinoff (IDEA-011, P3)
- PEAD trading (stratégie en soi, hors SHL-US v1.1)
- Sourcing du calendrier earnings (délégué à `data/earnings.py`, brief séparé v1.0)
- Décision d'orchestration (délégué au runner module 11)

---

## 2. Décisions verrouillées (CA-Q1 → CA-Q19 + DEC-A + DEC-B)

### Architecture (Round 1)

| ID | Décision | Justification |
|---|---|---|
| **CA-Q1** | Runner appelle `evaluate_corporate_actions(...)` AVANT `update_position_daily(...)`. State_machine reste agnostique. | Frontière propre. Ordre déterministe. State_machine ne connaît pas les corporate events. |
| **CA-Q2** | Type retour : nouveau `CorporateActionResult` (frozen+slots), distinct de `UpdateResult`. | Sémantique différente. `new_context` gardé pour symétrie API mais `is ctx_input` toujours (DEC-B). |
| **CA-Q3** | Naming events : SCREAMING_SNAKE_CASE pour module 7. | Cohérent modules 4-5. IDEA-012 ouverte pour relooker module 6 plus tard. |
| **CA-Q4 (amendé Round 2)** | INV-1 strict : `TradeContext` figé à l'entrée, JAMAIS muté pendant la vie du trade. | DEC-B clarifie : pas d'exception corporate-actions. Bundle adjusted (Q7) suffit. |
| **CA-Q15** | `EarningsCalendar` snapshot freeze début backtest, immutable durant le run. | Reproductibilité = critère d'acceptation. Pas de re-fetch in-flight. |

### Earnings (Round 1 + Round 2)

| ID | Décision | Justification |
|---|---|---|
| **CA-Q6** | Évaluation au close J-1, sortie immédiate at close J-1 si earnings J détecté (eve_of_earnings). | Cohérent design §6.2 D5/D6. Évite gap risk au-dessus du report. |
| **CA-Q7** | V1 traite `earnings_date` tel que livré (yfinance), sans distinction BMO/AMC. | IDEA-013 V2 si edge backtest. Simplicité V1. |
| **CA-Q8** | 7 jours pour earnings (vs 60j macro). | Earnings très volatils, exigence quasi-temps réel. |
| **CA-Q9** | Strict respect du design §6.2 : aucune action automatique en P2-P4. | IDEA-014 si edge backtest 5 ans. P2-P4 = stops déjà placés, exposition résiduelle réduite. |
| **DEC-A** | Module séparé `data/earnings.py` (brief amont v1.0), FAIL-CLOSED. | Politique earnings ≠ macro. Pattern macro transposé sauf must_block. |

### Splits / Dividendes (Round 1 + Round 2)

| ID | Décision | Justification |
|---|---|---|
| **CA-Q5** | `floor(qty * ratio)` + `cash_in_lieu_shares` traqué dans payload event. | Pas de fractional shares chez IBKR retail. Cash-in-lieu = résidu fractionnaire converti en cash par le broker. |
| **CA-Q10** | API publique `float`, arithmétique interne `fractions.Fraction`. | Précision exacte sur split ratios fractionnaires (ex 7-for-3 = 2.333…). Conversion finale après tous calculs. |
| **CA-Q11** | Event `DIVIDEND_RECORDED` (renommé Round 2 vs RECEIVED) traqué pour module 8, pas de mutation state/ctx. | Q7 (prix ajustés) gère la baisse comptable. L'event est une trace audit. |
| **DEC-B** | Splits no-mutation `TradeContext`, mute uniquement `state.qty`. | Bundle adjusted (Q7) suffit par construction au fetch. INV-1 strict restauré. Élimine risque double-adjustment. |

### Cas extrêmes (Round 1 + Round 2)

| ID | Décision | Justification |
|---|---|---|
| **CA-Q12** | Sortie forcée at `last_close`, reason `FORCED_DELISTED`. Seuil N=5 trading days consécutifs sans data. | N=5 ≈ 1 semaine bourse. Aligne avec DB3 backtest_engine_design §7. N=1/3 trop sensible glitches yfinance ; N=10 trop laxiste vs IBKR force-close réel. |
| **CA-Q13** | Merger OUT_OF_SCOPE V1, IDEA-010 P3. | Logique de remplacement de ticker complexe, hors périmètre V1. |
| **CA-Q14** | Spinoff OUT_OF_SCOPE V1, IDEA-011 P3. | Création de nouvelle position dérivée, hors périmètre V1. |

### Q3-bis et séquençage D14 (Round 2)

| ID | Décision | Justification |
|---|---|---|
| **Q3-bis** | Module 7 callable en P4 (TRAILING) : splits/dividends/delisting OK, earnings skip. | Pas de coupling avec module 5 (exit_engine). Splits en P4 rares mais possibles. |
| **D14 ordre** | split (Step 2) → delisting (Step 3) → earnings (Step 4) → dividend tracing (Step 5). Early-return sur tout forced exit. | Split d'abord = ajuste qty pour les steps suivants. Delisting prioritaire (data corrompue invalidait le reste). Earnings au close J-1 = avant la transition daily. Dividend = trace seule, dernier. |

### Round 3 (cohérence implémentation)

| ID | Décision | Justification |
|---|---|---|
| **CA-Q16** | Format `actions_window: pd.DataFrame` indexé `date`, colonnes `"Stock Splits"` et `"Dividends"`. | Convention yfinance native, confirmée grep `data/providers.py` Round 2. Helpers privés `_read_split_ratio` / `_read_dividend_amount` retournent `float | None`. |
| **CA-Q17** | Module 7 consomme un `Clock` Protocol minimal (`previous_trading_day`, `next_trading_day`). | Module 11 fournit l'implémentation concrète. Tests fournissent fixture `make_clock(holidays)`. |
| **CA-Q18** | Convention payload events : clé `ohlcv_date` (cohérent module 6). | Single source of truth pour module 8 sérialisation. |
| **CA-Q19** | Edge case `state.qty == 0` au moment d'un split : event SPLIT_APPLIED émis quand même (audit trail), `qty_old = qty_new = 0`, `cash_in_lieu_shares = 0.0`. Pas de raise (pureté). | Théoriquement impossible si phase != CLOSED, mais défensif. |

---

## 3. Surface API

### 3.1 Type `CorporateActionResult` (NOUVEAU)

```python
@dataclass(frozen=True, slots=True)
class CorporateActionResult:
    """Result of evaluate_corporate_actions for one (ctx, state) tuple at date `today`.

    Invariants :
    - new_context is ctx_input (DEC-B : INV-1 strict, no mutation)
    - new_state is either state_input (no events) or replace(state_input, qty=...)
      (split applied) or replace(state_input, phase=CLOSED, qty=0) (forced exit)
    - exit_action is not None iff a forced exit occurred (earnings or delisting)
    - len(events) ≤ 4 in practice (split + dividend + 1 forced exit MAX)
    - Module emits AT MOST one forced exit per call (early-return on Step 3 or Step 4)
    """
    new_context: TradeContext       # Always == input (DEC-B). API symmetry.
    new_state: TradeState           # qty mutated if split, phase=CLOSED if forced exit
    events: tuple[StateMachineEvent, ...]
    exit_action: ExitAction | None  # populated for forced exits only
```

### 3.2 Protocol `Clock` (NOUVEAU)

```python
class Clock(Protocol):
    """Minimal trading-day calendar interface required by module 7.

    The runner (module 11) provides the concrete implementation.
    Tests provide `make_clock(holidays)` fixture (see §6.2).
    """
    def previous_trading_day(self, day: date) -> date: ...
    def next_trading_day(self, day: date) -> date: ...
```

### 3.3 Extensions `strategy/types.py`

```python
StateMachineEventType = Literal[
    # ... existing 12 values (modules 4-5-6) ...
    # NEW module 7 (4 values, SCREAMING_SNAKE_CASE — cohérent modules 4-5)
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

### 3.4 Payloads events (convention `ohlcv_date` clé, CA-Q18)

**Payload `SPLIT_APPLIED`** :
```python
{
    "ohlcv_date": date,                 # date du bar évalué (= today)
    "ticker": str,
    "ratio": float,                     # API publique float (CA-Q10)
    "qty_old": int,
    "qty_new": int,
    "cash_in_lieu_shares": float,       # résidu fractionnaire post-floor (CA-Q5)
}
```

**Payload `FORCED_EXIT_EARNINGS`** :
```python
{
    "ohlcv_date": date,                 # date du bar évalué (= today, eve of earnings)
    "ticker": str,
    "exit_price": float,                # bar.close ou last_known_close si bar None
    "qty_exited": int,
    "phase_at_exit": str,               # "OPEN_RISK" ou "OPEN_HALF_BE"
    "eve_reason": str,                  # "detected" ou "stale_calendar"
    "earnings_date": date | None,       # next_e.earnings_date si "detected", None si stale
    "stale_status": str | None,         # "STALE" ou "UNKNOWN" si stale, None si "detected"
}
```

**Payload `FORCED_EXIT_DELISTED`** :
```python
{
    "ohlcv_date": date,                 # date du bar évalué (= today)
    "ticker": str,
    "exit_price": float,                # last_known_close
    "last_known_close_date": date,      # date de la dernière bar connue
    "qty_exited": int,
    "phase_at_exit": str,               # toute phase non-CLOSED
    "consecutive_no_data_days": int,    # ≥ 5
}
```

**Payload `DIVIDEND_RECORDED`** :
```python
{
    "ohlcv_date": date,                 # date du bar évalué (= today, ex-date)
    "ticker": str,
    "dividend_per_share": float,
    "qty_at_ex_date": int,              # state.qty post-split éventuel (Step 5 après Step 2)
    "gross_amount_usd": float,          # dividend_per_share * qty_at_ex_date
}
```

### 3.5 Signature publique

```python
def evaluate_corporate_actions(
    ctx: TradeContext,
    state: TradeState,
    today: date,
    bar: DailyBar | None,
    earnings_calendar: EarningsCalendar,
    actions_window: pd.DataFrame,
    consecutive_no_data_days: int,
    last_known_close: float,
    last_known_close_date: date,
    clock: Clock,
) -> CorporateActionResult:
    """Evaluate corporate actions for one open trade at date `today`.

    Pre-conditions :
    - state.phase != Phase.CLOSED (caller must filter)
    - today is a trading day
    - actions_window may be empty for `today` (no event)
    - bar may be None if consecutive_no_data_days >= 5 (delisting case)

    Post-conditions :
    - Returns CorporateActionResult with at most ONE forced exit (early-return)
    - new_context is ctx (DEC-B, identity guarantee)
    - Pure : no I/O, no logging, no side effects

    Sequence (D14 ordre verrouillé) :
    1. Detect events at `today` (split ratio, dividend amount)
    2. Apply split → mutate state.qty only (DEC-B)
    3. Delisting check (highest priority) → forced exit early-return
    4. Earnings avoidance (P0/P1 only, CA-Q9) → forced exit early-return
    5. Dividend tracing (no mutation, all phases)

    Args : see §3.5 explanations below.

    Returns : CorporateActionResult immutable.
    """
    ...
```

**Notes sur les arguments** :
- `ctx`, `state` : trade ouvert au début du jour `today`
- `today` : trading day en cours
- `bar` : DailyBar du jour (nullable si delisting détecté)
- `earnings_calendar` : snapshot run-frozen (CA-Q15) issu de `data/earnings.py`
- `actions_window` : slice de `OHLCVBundle.actions` pour le ticker, indexé date, colonnes `"Stock Splits"` et `"Dividends"` (CA-Q16)
- `consecutive_no_data_days` : compteur maintenu par runner (P1 Round 2)
- `last_known_close`, `last_known_close_date` : maintenus par runner (P2 Round 2)
- `clock` : Protocol Clock du runner (CA-Q17)

### 3.6 Helpers privés (non exportés)

```python
def _read_split_ratio(actions: pd.DataFrame, day: date) -> float | None:
    """Return split ratio if a split happened on `day`, else None.

    Reads actions.loc[day, "Stock Splits"]. Convention yfinance :
    - 4-for-1 split → ratio = 4.0
    - 1-for-10 reverse split → ratio = 0.1
    - 3-for-2 split → ratio = 1.5
    - No split → 0.0 (or row absent)
    """
    ...

def _read_dividend_amount(actions: pd.DataFrame, day: date) -> float | None:
    """Return dividend per share if ex-date on `day`, else None.

    Reads actions.loc[day, "Dividends"]. Convention yfinance :
    - Cash dividend $0.42 → 0.42
    - No dividend → 0.0 (or row absent)
    """
    ...

def _apply_split(
    state: TradeState,
    ticker: str,
    ratio: float,
    day: date,
) -> tuple[TradeState, StateMachineEvent]:
    """Mutates state.qty only (DEC-B). ctx unchanged.

    Algorithm (CA-Q10 : Fraction interne, float API) :
    - f_ratio = Fraction(ratio).limit_denominator(10_000)
    - new_qty_frac = Fraction(state.qty) * f_ratio
    - new_qty = int(new_qty_frac)                # floor for positives
    - cash_in_lieu_shares = float(new_qty_frac - new_qty)

    Edge case CA-Q19 : if state.qty == 0 → event emitted with
    qty_old=qty_new=0, cash_in_lieu_shares=0.0. No raise.
    """
    ...

def _forced_exit_earnings(
    ctx: TradeContext,
    state: TradeState,
    day: date,
    exit_price: float,
    eve_reason: Literal["detected", "stale_calendar"],
    earnings_date: date | None = None,
    stale_status: Literal["STALE", "UNKNOWN"] | None = None,
) -> tuple[TradeState, ExitAction, StateMachineEvent]:
    """Build forced exit triple on eve of earnings (CA-Q6) or stale calendar (CA-Q8).

    Returns :
    - new_state : replace(state, phase=Phase.CLOSED, qty=0)
    - exit_action : ExitAction(reason="FORCED_EARNINGS", price=exit_price, ...)
    - event : StateMachineEvent(event_type="FORCED_EXIT_EARNINGS", payload={...})
    """
    ...

def _forced_exit_delisted(
    ctx: TradeContext,
    state: TradeState,
    day: date,
    last_close: float,
    last_close_date: date,
    no_data_days: int,
) -> tuple[TradeState, ExitAction, StateMachineEvent]:
    """Build forced exit triple after N=5 trading days no data (CA-Q12).

    Returns :
    - new_state : replace(state, phase=Phase.CLOSED, qty=0)
    - exit_action : ExitAction(reason="FORCED_DELISTED", price=last_close, ...)
    - event : StateMachineEvent(event_type="FORCED_EXIT_DELISTED", payload={...})
    """
    ...
```

---

## 4. Pseudo-code

### 4.1 `evaluate_corporate_actions` (algo D14 finalisé Round 2)

```python
def evaluate_corporate_actions(
    ctx: TradeContext,
    state: TradeState,
    today: date,
    bar: DailyBar | None,
    earnings_calendar: EarningsCalendar,
    actions_window: pd.DataFrame,
    consecutive_no_data_days: int,
    last_known_close: float,
    last_known_close_date: date,
    clock: Clock,
) -> CorporateActionResult:
    """Pre: state.phase != Phase.CLOSED. Pre: today is a trading day.
    Post: At most one FORCED_EXIT per call (early-return).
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
                "qty_at_ex_date": state.qty,                  # post-split éventuel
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

### 4.2 `_apply_split` (DEC-B implémentation)

```python
def _apply_split(
    state: TradeState,
    ticker: str,
    ratio: float,
    day: date,
) -> tuple[TradeState, StateMachineEvent]:
    """Mutates state.qty only (DEC-B). ctx unchanged. CA-Q5 + CA-Q10."""
    f_ratio = Fraction(ratio).limit_denominator(10_000)
    new_qty_frac = Fraction(state.qty) * f_ratio
    new_qty = int(new_qty_frac)                            # floor for positives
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

### 4.3 `_forced_exit_earnings`

```python
def _forced_exit_earnings(
    ctx: TradeContext,
    state: TradeState,
    day: date,
    exit_price: float,
    eve_reason: Literal["detected", "stale_calendar"],
    earnings_date: date | None = None,
    stale_status: Literal["STALE", "UNKNOWN"] | None = None,
) -> tuple[TradeState, ExitAction, StateMachineEvent]:

    qty_exited = state.qty
    phase_at_exit = state.phase.name

    new_state = replace(state, phase=Phase.CLOSED, qty=0)
    exit_action = ExitAction(
        reason="FORCED_EARNINGS",
        price=exit_price,
        qty=qty_exited,
        date=day,
    )
    event = StateMachineEvent(
        event_type="FORCED_EXIT_EARNINGS",
        payload={
            "ohlcv_date": day,
            "ticker": ctx.ticker,
            "exit_price": exit_price,
            "qty_exited": qty_exited,
            "phase_at_exit": phase_at_exit,
            "eve_reason": eve_reason,
            "earnings_date": earnings_date,
            "stale_status": stale_status,
        },
    )
    return new_state, exit_action, event
```

### 4.4 `_forced_exit_delisted`

```python
def _forced_exit_delisted(
    ctx: TradeContext,
    state: TradeState,
    day: date,
    last_close: float,
    last_close_date: date,
    no_data_days: int,
) -> tuple[TradeState, ExitAction, StateMachineEvent]:

    qty_exited = state.qty
    phase_at_exit = state.phase.name

    new_state = replace(state, phase=Phase.CLOSED, qty=0)
    exit_action = ExitAction(
        reason="FORCED_DELISTED",
        price=last_close,
        qty=qty_exited,
        date=day,
    )
    event = StateMachineEvent(
        event_type="FORCED_EXIT_DELISTED",
        payload={
            "ohlcv_date": day,
            "ticker": ctx.ticker,
            "exit_price": last_close,
            "last_known_close_date": last_close_date,
            "qty_exited": qty_exited,
            "phase_at_exit": phase_at_exit,
            "consecutive_no_data_days": no_data_days,
        },
    )
    return new_state, exit_action, event
```

### 4.5 Helpers de lecture

```python
def _read_split_ratio(actions: pd.DataFrame, day: date) -> float | None:
    """Read 'Stock Splits' on `day`. Returns ratio if > 0, else None.

    Edge cases :
    - day not in index (week-end, no-data) → None
    - value == 0 (no split that day) → None
    - value > 0 → return as float
    """
    try:
        ratio = float(actions.loc[day, "Stock Splits"])
    except (KeyError, IndexError):
        return None
    if ratio <= 0.0:
        return None
    return ratio


def _read_dividend_amount(actions: pd.DataFrame, day: date) -> float | None:
    """Read 'Dividends' on `day`. Returns amount if > 0, else None.

    Edge cases : same as _read_split_ratio.
    """
    try:
        amt = float(actions.loc[day, "Dividends"])
    except (KeyError, IndexError):
        return None
    if amt <= 0.0:
        return None
    return amt
```

---

## 5. Cas extrêmes documentés (référence pour tests §6)

Les 34 cas du plan de tests Round 2 sont organisés en 6 catégories. Référence détaillée dans §6.3 ci-dessous. Quelques points subtils :

- **P1** : `consecutive_no_data_days` maintenu par runner module 11. Module 7 sans mémoire entre appels.
- **P2** : `last_known_close, last_known_close_date` maintenus par runner également. Module 7 ne fait pas de lookup historique.
- **P3** : `bar = None` possible si `consecutive_no_data_days >= 5` (delisting). Step 4 (earnings) avec `bar=None` → utilise `last_known_close` pour `exit_price`. Edge case rare mais cohérent.
- **P4** : Trade en P2/P3/P4 + split → step 2 mute qty seul, ctx inchangé, return sans early-exit. `physical_stop` numériquement inchangé (cohérent avec bundle adjusted).
- **P5** : D14b (split J + earnings J+1) : step 2 mute qty (ex 10→40), step 4 forced exit at `bar.close` ce jour J (post-split). `qty=40` exitée. PnL_R cohérent économiquement par construction bundle.
- **P6** : Module 7 callable en P4 (Q3-bis option a).

---

## 6. Tests requis

### 6.1 Fichier `tests/strategy/test_corporate_actions.py`

Coverage cible ≥ 90 %. Atteinte par construction (toutes les branches du pseudo-algo §4.1 ont au moins 1 test direct).

### 6.2 Fixtures factory à fournir (extension `tests/strategy/conftest.py`)

```python
def make_trade_context(
    ticker: str = "AAPL", entry: float = 100.0, stop: float = 90.0,
    qty: int = 10, **overrides,
) -> TradeContext:
    """Build a TradeContext with sensible defaults. Computes target_r1, target_r2."""
    ...

def make_trade_state(
    phase: Phase = Phase.OPEN_RISK, qty: int = 10, mental_stop: float = 90.0,
    **overrides,
) -> TradeState: ...

def make_actions_df(
    splits: dict[date, float] | None = None,
    dividends: dict[date, float] | None = None,
) -> pd.DataFrame:
    """Build OHLCVBundle.actions-shaped DataFrame for tests.

    Index : date (DatetimeIndex). Columns : ['Stock Splits', 'Dividends'].
    """
    ...

def make_earnings_calendar(
    entries: dict[str, list[date]],
    fetched_at: datetime | None = None,
    snap_to_trading_day: bool = True,
) -> EarningsCalendar: ...

def make_clock(holidays: list[date] | None = None) -> Clock:
    """Stub Clock with previous_trading_day / next_trading_day skipping holidays + weekends."""
    ...
```

### 6.3 Plan de tests (34 tests)

#### Catégorie 1 — Splits (9 tests)

| # | Cas | Vérifie |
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

#### Catégorie 2 — Earnings forced exit (10 tests)

| # | Cas | Vérifie |
|---|---|---|
| 10 | Eve of earnings détecté en P0 | `exit_action.reason="FORCED_EARNINGS"`, exit_price=bar.close, event payload `eve_reason="detected"` |
| 11 | Eve of earnings détecté en P1 | Idem, phase finale = CLOSED, qty=0 |
| 12 | Earnings J détectée en P2 | **Pas de forced exit** (gating phase P0/P1) |
| 13 | Earnings J détectée en P3 | **Pas de forced exit** |
| 14 | Earnings J détectée en P4 | **Pas de forced exit** |
| 15 | Calendar STALE en P0 | FAIL-CLOSED forced exit, `eve_reason="stale_calendar"`, `stale_status="STALE"` |
| 16 | Calendar UNKNOWN (ticker absent) en P0 | FAIL-CLOSED forced exit, `stale_status="UNKNOWN"` |
| 17 | Calendar FRESH, pas d'earnings à venir | Pas de forced exit, return normal |
| 18 | Earnings J+2 (pas eve) en P0 | Pas de forced exit, `today != eve` |
| 19 | Earnings J = vendredi férié (snap to lundi suivant côté data layer) | eve=jeudi → exit at close jeudi |

#### Catégorie 3 — Delisting (5 tests)

| # | Cas | Vérifie |
|---|---|---|
| 20 | `consecutive_no_data_days=5`, P0 | FORCED_EXIT_DELISTED at last_close, `exit_action.reason="FORCED_DELISTED"`, payload `consecutive_no_data_days=5` |
| 21 | `consecutive_no_data_days=4` | Pas de forced exit, return normal |
| 22 | `consecutive_no_data_days=10` | Forced exit (compteur dépasse seuil) |
| 23 | Delisting en P3 | Forced exit appliqué (toutes phases) |
| 24 | Delisting + earnings simultané | Step 3 prioritaire : DELISTED gagne (early-return), earnings non-évalué |

#### Catégorie 4 — Dividends (3 tests)

| # | Cas | Vérifie |
|---|---|---|
| 25 | Dividend ex-date détecté | Event DIVIDEND_RECORDED, payload complet, **state inchangé** (qty, phase, stops) |
| 26 | Dividend en P4 | Event émis, pas de forced exit (P4 OK pour dividend tracing) |
| 27 | Dividend de 0.0 (edge mask) | Pas d'event (DataFrame action déjà filtré non-zero, mais guard explicite) |

#### Catégorie 5 — Séquençage D14 (4 tests)

| # | Cas | Vérifie |
|---|---|---|
| 28 | D14a : earnings J détectée au close J-1 (split irrelevant) | Forced exit J-1, split J jamais appliqué (état terminal) |
| 29 | D14b : split J + earnings J+1 (eve = J) en P0 | Step 2 mute qty (10→40), Step 4 forced exit at close J avec `qty=40` exitée |
| 30 | D14c : split J + dividend J | Step 2 split appliqué, Step 5 dividend recorded avec `qty_at_ex_date=qty_new` |
| 31 | D14d : split J + earnings J+1 + dividend J | Steps 2 (split), 4 (forced exit), 5 jamais atteint (early-return). Dividend J **non recordé** (le forced exit prend le dessus) |

#### Catégorie 6 — Edge cases & invariants (2 tests)

| # | Cas | Vérifie |
|---|---|---|
| 32 | Aucun event ce jour | Return `CorporateActionResult(new_context=ctx, new_state=state, events=(), exit_action=None)`, `result.new_context is ctx`, `result.new_state == state` |
| 33 | INV-1 strict respecté sur 100 trading days simulés (bundle adjusted) | Boucle 100 jours avec splits + dividends, assertion finale : `ctx_initial is ctx_final` (jamais re-créé) |

#### Test intégration mod7 → mod4 (1 test)

| # | Cas | Vérifie |
|---|---|---|
| 34 | Scénario split B1 + update_position_daily next day | `result.new_context is ctx`, qty=40 propagée, `update_position_daily(ctx, new_state, J+1, bar)` ne crashe pas, transitions cohérentes |

**Scénario détaillé test 34** :

```
Setup:
  ctx : entry=25.0, stop=22.5, r=2.5, qty_initial=10, R1=27.5, R2=30.0
        (déjà sur grille post-split du bundle adjusted, DEC-B)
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

### 6.4 Tests structuraux/régression (recommandés bonus)

| # | Cas | Vérifie |
|---|---|---|
| bonus-A | `CorporateActionResult` est frozen+slots | dataclass.fields, hasattr `__slots__`, frozen via tentative mutation |
| bonus-B | Régression : 314 tests Phase 3b modules 1-6 toujours verts | Non-régression |
| bonus-C | Régression : `data/earnings.py` tests verts (dépendance amont) | Non-régression |

**Total : 34 tests cibles** (catégories 1-6 + intégration). Bonus structuraux à la discrétion de l'agent (procédure `fix-and-report` validée).

---

## 7. YAML / Config Pydantic

**Aucun.**

Tous les seuils sont hardcodés ou déduits :
- N=5 trading days delisting (CA-Q12) : hardcodé
- max_age_days=7 earnings freshness (CA-Q8) : default arg de `check_earnings_freshness`, pas configurable côté module 7
- Phases gating P0/P1 (CA-Q9) : hardcodé via `Phase.OPEN_RISK | Phase.OPEN_HALF_BE`

→ **Pas de modification de `configs/strategy_shl_us_v1.1.yaml`**.
→ **Pas de modification de `strategy/config.py`**.

C'est volontaire : module 7 = règle déterministe d'infrastructure, pas de tuning. Toute future configurabilité (IDEA-014) passera par un nouveau ConfigPydantic dédié, pas par modification du brief v1.0.

---

## 8. Critères d'acceptation revue stratège

- [ ] CA-Q1 à CA-Q19 implémentés conformément
- [ ] DEC-A, DEC-B respectés
- [ ] `CorporateActionResult` ajouté à `strategy/types.py` avec `frozen=True, slots=True`
- [ ] Protocol `Clock` ajouté à `strategy/types.py`
- [ ] `StateMachineEventType` étendu avec 4 valeurs SCREAMING_SNAKE_CASE : `SPLIT_APPLIED`, `FORCED_EXIT_EARNINGS`, `FORCED_EXIT_DELISTED`, `DIVIDEND_RECORDED`
- [ ] `ExitActionReason` étendu avec 2 valeurs : `FORCED_EARNINGS`, `FORCED_DELISTED`
- [ ] Signature `evaluate_corporate_actions(...)` strictement conforme §3.5 (10 paramètres)
- [ ] Module pur : aucun import de `logging`, aucun I/O, aucune side effect
- [ ] **DEC-B strict** : `result.new_context is ctx_input` testé par identité (`is`), pas par égalité
- [ ] Helpers privés `_read_split_ratio`, `_read_dividend_amount`, `_apply_split`, `_forced_exit_earnings`, `_forced_exit_delisted` implémentés conformément §3.6
- [ ] Arithmétique split via `fractions.Fraction.limit_denominator(10_000)`, conversion finale en `int` (floor) + `float` cash_in_lieu
- [ ] 34 tests présents et verts (catégories 1-6 + intégration)
- [ ] 314 tests Phase 3b modules 1-6 toujours verts (zéro régression)
- [ ] Tests `data/earnings.py` (dépendance amont) toujours verts
- [ ] Coverage `corporate_actions.py` ≥ 90 %
- [ ] `ruff check` propre
- [ ] Naming Python : `r_initial`, `qty_initial`, `target_r1`, `target_r2`, `consecutive_no_data_days`, `last_known_close` (lowercase strict)
- [ ] Convention payload events : clé `ohlcv_date` partout (cohérent module 6, CA-Q18)
- [ ] Ordre Steps 1→6 strict (split → delisting → earnings → dividend), early-return sur Step 3 ou Step 4 forced exit
- [ ] Au plus 1 forced exit par appel (testé via cas D14d test 31)
- [ ] Aucune mutation de `TradeContext` détectable par identité (test 33 — boucle 100 jours)

---

## 9. Glossaire types (engagement #3 — exhaustif)

Types **manipulés** par `corporate_actions.py`, exhaustivement :

| Type | Origine | Rôle dans corporate_actions |
|---|---|---|
| `TradeContext` | Existant (modules 1-5) | Input principal. JAMAIS muté (DEC-B). Identique en sortie. Champs : `ticker`, `entry_date`, `entry_price`, `stop_initial`, `r_initial`, `qty_initial`, `target_r1`, `target_r2` |
| `TradeState` | Existant (modules 1-5) | Muté via `replace(state, qty=...)` post-split, ou `replace(state, phase=Phase.CLOSED, qty=0)` post-forced exit |
| `Phase` | Existant (modules 1-5) StrEnum | Lu pour gating earnings (P0/P1 only, CA-Q9). Comparé via `state.phase in {Phase.OPEN_RISK, Phase.OPEN_HALF_BE}` |
| `DailyBar` | Existant (modules 1-5) | Bar du jour. Nullable (delisting case). Lu pour `bar.close` à l'exit price earnings |
| `ExitAction` | Existant (modules 1-5) | Émis pour forced exits. Réutilisé tel quel. |
| `ExitActionReason` | Existant (Literal, étendu §3.3) | Étendu avec 2 valeurs : `FORCED_EARNINGS`, `FORCED_DELISTED` |
| `StateMachineEvent` | Existant (modules 1-5) | Émis (1 à 4 events par appel). Construction `StateMachineEvent(event_type=..., payload={...})`, pas de champ `date` dédié (convention §3.4) |
| `StateMachineEventType` | Existant (Literal, étendu §3.3) | Étendu avec 4 valeurs SCREAMING_SNAKE_CASE |
| `CorporateActionResult` | NOUVEAU (§3.1) | Output principal, frozen+slots |
| `Clock` | NOUVEAU (§3.2) Protocol | Interface minimale `previous_trading_day`, `next_trading_day`. Implémentation concrète fournie par module 11 (runner) |
| `EarningsCalendar` | Existant (`data/earnings.py` v1.0 brief amont) | Snapshot run-frozen. Utilisé via `next_earnings_after`, `is_known`, `latest_fetch_age_days` |
| `EarningsFreshnessReport` | Existant (`data/earnings.py` v1.0 brief amont) | Output de `check_earnings_freshness`. Lu via `must_block` |
| `pd.DataFrame` | pandas | Format `actions_window` (slice `OHLCVBundle.actions`). Indexé date, colonnes `"Stock Splits"`, `"Dividends"` (CA-Q16) |
| `Fraction` | stdlib `fractions` | Arithmétique split interne (CA-Q10). Conversion finale `int` (floor) + `float` cash_in_lieu |
| `date` | stdlib | `today`, payload events |

Aucun type créé en plus.

---

## 10. Notes de relecture (engagements #4, #4-bis)

### Engagement #4 — Cohérence interne brief

**Vérification signature ↔ pseudo-code §4.1** :
- `evaluate_corporate_actions` signature §3.5 : 10 paramètres. Pseudo-code §4.1 utilise les 10 paramètres exactement. Pas de paramètre orphelin.
- `_apply_split(state, ticker, ratio, day)` : 4 args, 1 appel dans pseudo-code (Step 2). Cohérent.
- `_forced_exit_earnings(ctx, state, day, exit_price, eve_reason, earnings_date, stale_status)` : 7 args. Appelé 2 fois dans pseudo-code (Step 4 stale et Step 4 detected). Cohérent.
- `_forced_exit_delisted(ctx, state, day, last_close, last_close_date, no_data_days)` : 6 args. 1 appel (Step 3). Cohérent.

**Vérification cohérence payloads events §3.4 ↔ pseudo-code helpers §4** :
- `SPLIT_APPLIED` payload §3.4 : 6 clés. `_apply_split` §4.2 : émet 6 clés, tous nommés identiquement. ✓
- `FORCED_EXIT_EARNINGS` payload §3.4 : 8 clés. `_forced_exit_earnings` §4.3 : émet 8 clés. ✓
- `FORCED_EXIT_DELISTED` payload §3.4 : 7 clés. `_forced_exit_delisted` §4.4 : émet 7 clés. ✓
- `DIVIDEND_RECORDED` payload §3.4 : 5 clés. Pseudo-code Step 5 §4.1 : émet 5 clés. ✓
- Convention `ohlcv_date` (CA-Q18) appliquée à TOUS les payloads. ✓

**Vérification cohérence avec convention Phase 3b** :
- Frozen+slots : `CorporateActionResult` ✓
- Naming Python lowercase : `consecutive_no_data_days`, `last_known_close`, `last_known_close_date`, `qty_old`, `qty_new`, `cash_in_lieu_shares`, `dividend_per_share`, `qty_at_ex_date`, `gross_amount_usd`, `phase_at_exit`, `eve_reason`, `stale_status`, `earnings_date`, `exit_price`, `qty_exited` ✓
- Naming events SCREAMING_SNAKE_CASE (CA-Q3) : `SPLIT_APPLIED`, `FORCED_EXIT_EARNINGS`, `FORCED_EXIT_DELISTED`, `DIVIDEND_RECORDED` ✓
- `replace()` exclusivement pour mutations : `_apply_split` utilise `replace(state, qty=new_qty)`, `_forced_exit_*` utilisent `replace(state, phase=Phase.CLOSED, qty=0)` ✓
- Comparaisons strictes/inclusives : `consecutive_no_data_days >= 5` (inclusive sur seuil delisting) ; `today == eve` (strict equality earnings) ✓
- Module pur : aucun `logging`, aucun I/O, events tuple dans result ✓

### Engagement #4-bis — Cohérence brief ↔ code livré post-157185a

**Types `strategy/types.py`** (consultés Round 1 + Round 2, 573 lignes intégrales lus) :
- `TradeContext` : champs `ticker`, `entry_date`, `entry_price`, `stop_initial`, `r_initial`, `qty_initial`, `target_r1`, `target_r2` (post-amendement v1.1 brief order_engine, locké) ✓ — utilisés tels quels par module 7
- `TradeState` : possède au minimum `phase`, `qty`, `mental_stop` (cf brief order_engine `create_initial_state`) — module 7 mute `qty` et `phase` via `replace()`
- `Phase` enum : valeurs `OPEN_RISK`, `OPEN_HALF_BE`, `OPEN_HALF_BE_PHYSICAL`, `OPEN_FREE`, `TRAILING`, `CLOSED` (cf phase_3b_handoff modules 1-5) — module 7 utilise `OPEN_RISK`, `OPEN_HALF_BE`, `CLOSED`
- `StateMachineEvent` : pas de champ `date` dédié, payload sous clé `ohlcv_date` (convention modules 4-5-6) ✓ — appliqué partout
- `ExitAction` : réutilisé tel quel (champs `reason`, `price`, `qty`, `date` minimum)

**Pre-code review attendue de l'agent** :
1. Vérifier la liste exacte des valeurs existantes de `StateMachineEventType` Literal avant ajout des 4 nouvelles (éviter doublon)
2. Vérifier la liste exacte des valeurs existantes de `ExitActionReason` Literal avant ajout des 2 nouvelles
3. Vérifier signature `ExitAction(reason, price, qty, date)` exacte (champs et types) avant utilisation dans `_forced_exit_*`
4. Vérifier que `Phase.CLOSED` est bien un état terminal accepté par `replace(state, phase=Phase.CLOSED, qty=0)`
5. Vérifier signature `EarningsCalendar.next_earnings_after(ticker, ref) -> EarningsEntry | None` cohérente avec brief earnings v1.0 §3.2
6. Vérifier signature `check_earnings_freshness(calendar, ticker, today, max_age_days) -> EarningsFreshnessReport` cohérente avec brief earnings v1.0 §3.4

Si divergence détectée, **dérive bloquée à surfacer en pre-code** (procédure `workflow_phase_3b.md`). Pas de modification silencieuse du brief.

### Engagement #2 — Anti-monotonicité

**Conditions composées AND/OR partageant des arguments** :
- Step 4 earnings : `if state.phase in {OPEN_RISK, OPEN_HALF_BE}` puis `if freshness.must_block` puis `if next_e is not None and today == eve` — séquence de garde-fous indépendants, pas de condition composée multi-arg.
- Step 3 delisting : `if consecutive_no_data_days >= 5` — condition simple à 1 argument.
- Helpers `_read_split_ratio`, `_read_dividend_amount` : conditions séquentielles try/except + comparaison, pas composées.

**Conclusion** : N/A pour module 7. Les branches sont mutuellement exclusives par construction (early-return) ou indépendantes.

---

## 11. Estimation et ressources

**Estimation v1.0** : 8-12 échanges agent (cohérent estimation Round 2).

**Ordre d'implémentation conseillé Round implémentation** :
1. `data/earnings.py` (brief amont v1.0 livré conjointement, 5-8 échanges)
2. `strategy/types.py` extensions (`CorporateActionResult`, `Clock` Protocol, +4 EventType, +2 ExitReason)
3. `strategy/corporate_actions.py` + helpers privés
4. `tests/strategy/conftest.py` extensions (5 fixtures factory)
5. `tests/strategy/test_corporate_actions.py` (34 tests)

**Modules consommés (lecture seule)** :
- `strategy/types.py` : `TradeContext`, `TradeState`, `Phase`, `DailyBar`, `ExitAction`, `StateMachineEvent`, `StateMachineEventType`, `ExitActionReason`
- `data/earnings.py` (brief amont v1.0) : `EarningsCalendar`, `EarningsFreshnessReport`, `check_earnings_freshness`

**Modules à étendre** :
- `strategy/types.py` : ajout `CorporateActionResult`, `Clock` Protocol, +4 `StateMachineEventType` valeurs, +2 `ExitActionReason` valeurs

**Modules à créer** :
- `strategy/corporate_actions.py` : `evaluate_corporate_actions` (public), 5 helpers privés
- `tests/strategy/test_corporate_actions.py` : 34 tests minimum

**Dépendances déjà présentes** :
- `pandas` (consommation `OHLCVBundle.actions`)
- `fractions` (stdlib)

**Régression à maintenir** :
- 314 tests modules 1-6 verts (baseline post-livraison module 6)
- Tests `data/earnings.py` verts (dépendance amont, livré conjointement)

---

*Brief généré conjointement par Claude Strategist et Jean-Yves le 4 mai 2026. v1.0 lock après 3 rounds de design (Round 1 architecture CA-Q1..Q15 le 4 mai, Round 2 détails DEC-A/DEC-B/algo D14/plan tests 34 cas le 4 mai, Round 3 questions de cohérence ED-Q1..Q5 + CA-Q16..Q19 le 4 mai). Brief v1.0 prêt pour publication agent simultanément avec brief amont `data/earnings.py` v1.0 (DEC-A oblige).*
