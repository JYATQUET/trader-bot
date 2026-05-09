# Brief implémentation — `strategy/corporate_actions.py` (v1.1)

**Module** : `strategy/corporate_actions.py`
**Phase** : 3b — module 7 (corporate actions : earnings forced exit, splits, dividends, delisting)
**Source spec** : `phase_3b_module_7_round_1.md` + `phase_3b_module_7_round_2.md` + `phase_3b_module_7_round_3.md` + ce brief
**Source design** : `state_machine_design.md` §6.2 (cas D5/D6 earnings forced exit), §6.3 (splits)
**Tests cibles** : `tests/strategy/test_corporate_actions.py`
**Coverage cible** : ≥ 90 %
**Dépendances code** :
- `strategy/types.py` (extension : `CorporateActionResult`, `Clock` Protocol, +4 `StateMachineEventType`, +2 `ExitActionReason`)
- `data/earnings.py` (work-item amont, brief v1.1 livré conjointement)
- `pandas` (consommation `OHLCVBundle.actions` slice ticker)
- `fractions.Fraction` (stdlib, arithmétique split CA-Q10)
**Pas de dépendance sur** : `state_machine.py`, `exit_engine.py` (Q3-bis), `order_engine.py`, `trade_log.py`, `portfolio_engine.py`, `backtest/runner.py`
**Auteurs spec** : Claude Strategist + Jean-Yves
**Date lock v1.0** : 4 mai 2026
**Date amendement v1.1** : 4 mai 2026 (corrections post-livraison code)
**Statut implémentation** : ✅ Livré commit `aeb5213`, 39 tests verts, ruff propre

---

## Changelog v1.0 → v1.1

Correction éditoriale appliquée suite à conflit brief ↔ code surfacé par l'agent en pre-code (procédure `workflow_phase_3b.md`). Aucune décision CA-Q modifiée. Le code livré (`aeb5213`) suit la v1.1.

1. **C-1 ExitAction signature** : le brief v1.0 §4.3 / §4.4 construisait `ExitAction(reason=..., price=..., qty=..., date=...)`. Code livré (`types.py:405-421`) post-`157185a` : `ExitAction(qty: int, execution_price: float, reason: ExitActionReason)` — **pas de field `date`**, et **`price` se nomme `execution_price`**. Famille de conflit identique au précédent module 6 (`r1/r2 → target_r1/target_r2`, `date= → payload["ohlcv_date"]`).

   **Arbitrage Option A** (fidélité au code, politique systématique Phase 3b) :
   - Construire `ExitAction(qty=qty_exited, execution_price=exit_price, reason="FORCED_EARNINGS")` — pas de `date` field, pas de `price` keyword.
   - La `date` du forced exit reste **uniquement** dans `event.payload["ohlcv_date"]` (CA-Q18 déjà prévu §3.4 brief v1.0).
   - Idem pour `_forced_exit_delisted` : `ExitAction(qty=..., execution_price=last_close, reason="FORCED_DELISTED")`.

Cette correction est **éditoriale uniquement** : aucune décision CA-Q1..Q19 ou DEC-A/B modifiée, aucun changement sémantique. Le brief v1.1 est le source design de référence.

**Note méta** : la v1.0 avait été rédigée en assumant une signature `ExitAction(reason, price, qty, date)` standard. Failure du grep ligne par ligne de `strategy/types.py` à la rédaction du brief Round 3. L'engagement #4-bis a permis de surfacer la divergence en pre-code, conformément à son intent. Le brief v1.0 §10 demandait explicitement à l'agent de « Vérifier signature `ExitAction(reason, price, qty, date)` exacte avant utilisation » — cette vérification a marché et a évité la dérive.

---

## 1. Objectif

Implémenter la couche **corporate actions** consommée par le runner backtest (module 11) AVANT chaque appel `update_position_daily(ctx, state, J)`. Le module détecte et applique les événements corporate qui mutent une position ouverte (`state.phase != Phase.CLOSED`).

**Contrats** :
1. **Splits** : ajustement `state.qty` (multiplication par ratio, floor pour fractions). `TradeContext` JAMAIS muté (DEC-B).
2. **Earnings** : sortie forcée P0/P1 au close J-1 si earnings J détecté. FAIL-CLOSED sur calendrier `STALE` ou `UNKNOWN` (CA-Q8). P2/P3/P4 : aucune action (CA-Q9).
3. **Delisting** : sortie forcée at last_close si N=5 trading days consécutifs sans bar OHLCV (CA-Q12).
4. **Dividends** : event `DIVIDEND_RECORDED` traçable, **aucune mutation** state ni ctx.
5. **Séquençage D14** : ordre verrouillé split → delisting → earnings → dividend tracing. Au plus 1 forced exit par appel.
6. **Module pur** (no I/O, no logging, events dans le résultat). Sans mémoire entre appels.
7. **Module appelable en P4** (Q3-bis) : splits/dividends/delisting OK, earnings skip.

**Out-of-scope V1** : Merger (IDEA-010 P3), Spinoff (IDEA-011 P3), PEAD trading, sourcing calendar earnings (DEC-A → `data/earnings.py`).

---

## 2. Décisions verrouillées (CA-Q1 → CA-Q19 + DEC-A + DEC-B)

(inchangées v1.0 — voir brief v1.0 §2 pour le détail intégral)

### Récap rapide

- **Architecture** : CA-Q1 (orchestration runner avant update_position_daily), CA-Q2 (CorporateActionResult frozen+slots), CA-Q3 (SCREAMING_SNAKE_CASE), CA-Q4 amendé (INV-1 strict), CA-Q15 (calendar snapshot freeze).
- **Earnings** : CA-Q6 (close J-1), CA-Q7 (BMO/AMC ignoré V1), CA-Q8 (7 jours), CA-Q9 (P0/P1 only), DEC-A (module séparé `data/earnings.py`).
- **Splits/Dividendes** : CA-Q5 (floor + cash_in_lieu), CA-Q10 (Fraction interne, float API), CA-Q11 (DIVIDEND_RECORDED, no mutation), DEC-B (no mutation TradeContext, mute state.qty seul).
- **Cas extrêmes** : CA-Q12 (N=5 delisting, last_close), CA-Q13 (Merger OUT_OF_SCOPE), CA-Q14 (Spinoff OUT_OF_SCOPE).
- **Q3-bis et D14** : module callable en P4 sauf earnings, séquençage split→delisting→earnings→dividend.
- **Round 3** : CA-Q16 (DataFrame format), CA-Q17 (Clock Protocol minimal), CA-Q18 (clé `ohlcv_date`), CA-Q19 (qty=0 split → event émis).

---

## 3. Surface API

### 3.1 Type `CorporateActionResult` (NOUVEAU)

```python
@dataclass(frozen=True, slots=True)
class CorporateActionResult:
    """Result of evaluate_corporate_actions for one (ctx, state) tuple at date `today`.

    Invariants :
    - new_context is ctx_input (DEC-B : INV-1 strict, no mutation)
    - new_state is either state_input (no events), or replace(state_input, qty=...)
      (split applied), or replace(state_input, phase=CLOSED, qty=0) (forced exit)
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
    # NEW module 7 (4 values, SCREAMING_SNAKE_CASE)
    "SPLIT_APPLIED",
    "FORCED_EXIT_EARNINGS",
    "FORCED_EXIT_DELISTED",
    "DIVIDEND_RECORDED",
]

ExitActionReason = Literal[
    # ... existing 5 values ("STOP_PHYSICAL", "GAP_DOWN", "GAP_UP", "TARGET", "DORMANT") ...
    # NEW module 7 (2 values)
    "FORCED_EARNINGS",
    "FORCED_DELISTED",
]
```

### 3.4 Payloads events (clé `ohlcv_date`, CA-Q18)

**Payload `SPLIT_APPLIED`** (inchangé v1.0) :
```python
{
    "ohlcv_date": date,
    "ticker": str,
    "ratio": float,
    "qty_old": int,
    "qty_new": int,
    "cash_in_lieu_shares": float,
}
```

**Payload `FORCED_EXIT_EARNINGS`** (inchangé v1.0) :
```python
{
    "ohlcv_date": date,                 # date du bar évalué (= today, eve of earnings)
    "ticker": str,
    "exit_price": float,                # bar.close ou last_known_close si bar None
    "qty_exited": int,
    "phase_at_exit": str,
    "eve_reason": str,                  # "detected" ou "stale_calendar"
    "earnings_date": date | None,
    "stale_status": str | None,
}
```

**Payload `FORCED_EXIT_DELISTED`** (inchangé v1.0) :
```python
{
    "ohlcv_date": date,
    "ticker": str,
    "exit_price": float,                # last_known_close
    "last_known_close_date": date,
    "qty_exited": int,
    "phase_at_exit": str,
    "consecutive_no_data_days": int,
}
```

**Payload `DIVIDEND_RECORDED`** (inchangé v1.0) :
```python
{
    "ohlcv_date": date,
    "ticker": str,
    "dividend_per_share": float,
    "qty_at_ex_date": int,
    "gross_amount_usd": float,
}
```

**Note importante v1.1** : la `date` du forced exit est conservée **uniquement** dans le payload event (clé `ohlcv_date`), **pas** dans l'objet `ExitAction`. Les downstream consumers (module 8 trade_log) doivent lire `event.payload["ohlcv_date"]` pour récupérer le timestamp d'exit, pas `exit_action.date` (qui n'existe pas).

### 3.5 Signature publique

(inchangée v1.0)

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
    ...
```

### 3.6 Helpers privés (amendés v1.1 sur `_forced_exit_*`)

```python
def _read_split_ratio(actions: pd.DataFrame, day: date) -> float | None: ...
def _read_dividend_amount(actions: pd.DataFrame, day: date) -> float | None: ...
def _apply_split(state, ticker, ratio, day) -> tuple[TradeState, StateMachineEvent]: ...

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
    - exit_action : ExitAction(qty=qty_exited, execution_price=exit_price,
                               reason="FORCED_EARNINGS")     ← C-1 amendé v1.1
    - event : StateMachineEvent(event_type="FORCED_EXIT_EARNINGS", payload={...})
              with day stored in payload["ohlcv_date"] (CA-Q18)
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
    - exit_action : ExitAction(qty=qty_exited, execution_price=last_close,
                               reason="FORCED_DELISTED")     ← C-1 amendé v1.1
    - event : StateMachineEvent(event_type="FORCED_EXIT_DELISTED", payload={...})
              with day stored in payload["ohlcv_date"] (CA-Q18)
    """
    ...
```

---

## 4. Pseudo-code

### 4.1 `evaluate_corporate_actions` (algo D14, inchangé v1.0)

(voir brief v1.0 §4.1 pour pseudo-code intégral, ou code livré commit `aeb5213`)

### 4.2 `_apply_split` (DEC-B, inchangé v1.0)

(voir brief v1.0 §4.2)

### 4.3 `_forced_exit_earnings` (amendé v1.1)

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

    # ⬇ C-1 amendé v1.1 : pas de field `date`, `price` → `execution_price`
    exit_action = ExitAction(
        qty=qty_exited,
        execution_price=exit_price,
        reason="FORCED_EARNINGS",
    )

    event = StateMachineEvent(
        event_type="FORCED_EXIT_EARNINGS",
        payload={
            "ohlcv_date": day,                    # CA-Q18 : day vit ici, pas dans ExitAction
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

### 4.4 `_forced_exit_delisted` (amendé v1.1)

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

    # ⬇ C-1 amendé v1.1 : pas de field `date`, `price` → `execution_price`
    exit_action = ExitAction(
        qty=qty_exited,
        execution_price=last_close,
        reason="FORCED_DELISTED",
    )

    event = StateMachineEvent(
        event_type="FORCED_EXIT_DELISTED",
        payload={
            "ohlcv_date": day,                    # CA-Q18 : day vit ici, pas dans ExitAction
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

### 4.5 Helpers de lecture (inchangés v1.0)

(voir brief v1.0 §4.5)

---

## 5. Cas extrêmes documentés

(inchangés v1.0 — voir §5 brief v1.0)

---

## 6. Tests requis

### 6.1 Plan de tests (34 tests cibles)

(inchangé v1.0 — voir brief v1.0 §6.3 pour catégories 1-6 + intégration)

**Statut livré commit `aeb5213` : 39 tests verts** (34 cibles + 5 bonus structuraux).

### 6.2 Tests amendés v1.1 sur ExitAction

Les tests 10, 11, 15, 16, 19, 20, 22, 23, 24, 28, 29, 31 (catégories 2 earnings + 3 delisting + 5 séquençage avec forced exits) doivent vérifier :
- `exit_action.execution_price == expected_price` (pas `exit_action.price`)
- `exit_action.qty == qty_exited`
- `exit_action.reason in {"FORCED_EARNINGS", "FORCED_DELISTED"}`
- **Aucune assertion** sur `exit_action.date` (n'existe pas)
- La `day` est vérifiée via `event.payload["ohlcv_date"] == day`

### 6.3 Bonus structuraux livrés (agent fix-and-report)

5 tests bonus ajoutés au-delà des 34 cibles :
1. `CorporateActionResult` est frozen+slots (régression structurelle)
2. Module callable en P4 (Q3-bis vérifié explicitement)
3. `replace(state, phase=Phase.CLOSED, qty=0)` accepté sans erreur
4. Convention `ohlcv_date` partout dans payloads (régression structurelle)
5. CA-Q19 : split sur `state.qty == 0` → event émis avec qty_old=qty_new=0

---

## 7. YAML / Config Pydantic

**Aucun.** (inchangé v1.0)

---

## 8. Critères d'acceptation revue stratège (amendés v1.1)

- [x] CA-Q1 à CA-Q19 implémentés conformément
- [x] DEC-A, DEC-B respectés
- [x] `CorporateActionResult` ajouté à `strategy/types.py` avec `frozen=True, slots=True`
- [x] Protocol `Clock` ajouté à `strategy/types.py`
- [x] `StateMachineEventType` étendu avec 4 valeurs SCREAMING_SNAKE_CASE
- [x] `ExitActionReason` étendu avec 2 valeurs (`FORCED_EARNINGS`, `FORCED_DELISTED`)
- [x] Signature `evaluate_corporate_actions(...)` strictement conforme §3.5 (10 paramètres)
- [x] Module pur : aucun import de `logging`, aucun I/O, aucune side effect
- [x] **DEC-B strict** : `result.new_context is ctx_input` testé par identité (`is`), test 33 boucle 100 jours
- [x] Helpers privés `_read_split_ratio`, `_read_dividend_amount`, `_apply_split`, `_forced_exit_earnings`, `_forced_exit_delisted` implémentés conformément
- [x] **C-1 amendé v1.1** : `ExitAction(qty, execution_price, reason)` — pas de `date`, pas de `price` keyword
- [x] **C-1 amendé v1.1** : la `day` du forced exit vit dans `event.payload["ohlcv_date"]` uniquement (CA-Q18)
- [x] Arithmétique split via `fractions.Fraction.limit_denominator(10_000)`, conversion finale `int` (floor) + `float` cash_in_lieu
- [x] 39 tests présents et verts (cible 34 + 5 bonus)
- [x] 314 tests Phase 3b modules 1-6 + suite Phase 1 + 21 tests earnings = 374 tests total verts (zéro régression)
- [x] Coverage `corporate_actions.py` ≥ 90 %
- [x] `ruff check` propre
- [x] Naming Python lowercase strict
- [x] Convention payload events : clé `ohlcv_date` partout (CA-Q18)
- [x] Ordre Steps 1→6 strict (split → delisting → earnings → dividend), early-return sur Step 3 ou Step 4 forced exit
- [x] Au plus 1 forced exit par appel (testé via cas D14d test 31)
- [x] Aucune mutation de `TradeContext` détectable par identité (test 33)

---

## 9. Glossaire types (amendé v1.1)

| Type | Origine | Rôle dans corporate_actions |
|---|---|---|
| `TradeContext` | Existant (modules 1-5) | Input principal. JAMAIS muté (DEC-B). |
| `TradeState` | Existant (modules 1-5) | Muté via `replace()` post-split, ou `replace(state, phase=Phase.CLOSED, qty=0)` post-forced exit |
| `Phase` | Existant (modules 1-5) StrEnum | Lu pour gating earnings (P0/P1 only, CA-Q9) |
| `DailyBar` | Existant (modules 1-5) | Bar du jour. Nullable (delisting case). |
| `ExitAction` | Existant (modules 1-5) | Émis pour forced exits. **Champs C-1 amendés v1.1 : `qty: int`, `execution_price: float`, `reason: ExitActionReason`. Pas de field `date`** |
| `ExitActionReason` | Existant (Literal, étendu §3.3) | +2 valeurs : `FORCED_EARNINGS`, `FORCED_DELISTED` |
| `StateMachineEvent` | Existant (modules 1-5) | Émis (1 à 4 events par appel). Convention `ohlcv_date` dans payload |
| `StateMachineEventType` | Existant (Literal, étendu §3.3) | +4 valeurs SCREAMING_SNAKE_CASE |
| `CorporateActionResult` | NOUVEAU (§3.1) | Output principal, frozen+slots |
| `Clock` | NOUVEAU (§3.2) Protocol | Interface minimale fournie par module 11 |
| `EarningsCalendar` | Existant (`data/earnings.py` v1.1) | Snapshot run-frozen |
| `EarningsFreshnessReport` | Existant (`data/earnings.py` v1.1) | Output via `must_block` |
| `pd.DataFrame` | pandas | `actions_window` slice (CA-Q16) |
| `Fraction` | stdlib `fractions` | Arithmétique split interne (CA-Q10) |
| `date` | stdlib | `today`, payload events |

---

## 10. Notes de relecture (engagements #4, #4-bis)

### Engagement #4 — Cohérence interne brief v1.1

**Vérification signature `_forced_exit_*` ↔ pseudo-code §4** :
- `_forced_exit_earnings` : 7 args, retourne `tuple[TradeState, ExitAction, StateMachineEvent]`. Cohérent.
- `_forced_exit_delisted` : 6 args, idem. Cohérent.
- Construction `ExitAction(qty, execution_price, reason)` (3 keyword args nommés) — **plus de `price=` ou `date=`**.

**Vérification cohérence payload events §3.4 ↔ pseudo-code §4.3/§4.4** :
- `FORCED_EXIT_EARNINGS` payload : 8 clés. ✓
- `FORCED_EXIT_DELISTED` payload : 7 clés. ✓
- `ohlcv_date` présent dans tous les payloads. ✓
- `day` du forced exit n'est plus dans `ExitAction` (C-1 amendé) mais reste accessible via `event.payload["ohlcv_date"]`. ✓

### Engagement #4-bis renforcée v1.1

**Conflit C-1 ExitAction surfacé en pre-code, arbitré par le propriétaire (Option A)** :
- L'agent a comparé brief v1.0 §4.3/§4.4 avec `types.py:405-421` (`@dataclass(frozen=True, slots=True) class ExitAction: qty: int; execution_price: float; reason: ExitActionReason`).
- Divergence détectée : brief assumait `(reason, price, qty, date)`, code a `(qty, execution_price, reason)` sans `date`.
- Procédure `workflow_phase_3b.md` appliquée : agent en stand-by, surface du conflit, arbitrage stratège, brief amendé v1.1.
- Politique systématique Phase 3b confirmée : **fidélité au code livré, jamais l'inverse**. Identique précédent module 6 (`r1/r2 → target_r1/target_r2`).

**Procédure d'archive** :
- Brief v1.0 archivé pour traçabilité de la session de design.
- Brief v1.1 = source design de référence pour toute revue future.
- Différence v1.0/v1.1 documentée explicitement dans le changelog.

### Engagement #2 — Anti-monotonicité

(inchangée v1.0 — N/A pour module 7, branches mutuellement exclusives par construction early-return)

---

## 11. Estimation et ressources

**Estimation v1.0** : 8-12 échanges agent.
**Réel livraison** : 2 cycles propres :
1. earnings amont (commit `1ec7da3`, 21 tests verts)
2. types.py extensions + corporate_actions.py + tests (commit `aeb5213`, 39 tests verts)

Total : **5 conflits brief↔code surfacés AVANT code, tous arbitrés par le propriétaire, 0 régression sur 374 tests, ruff propre, coverage 100% par inspection manuelle**.

**Modules consommés (lecture seule)** :
- `strategy/types.py` : `TradeContext`, `TradeState`, `Phase`, `DailyBar`, `ExitAction` (signature C-1 confirmée), `StateMachineEvent`, `StateMachineEventType`, `ExitActionReason`
- `data/earnings.py` v1.1 (commit `1ec7da3`) : `EarningsCalendar`, `EarningsFreshnessReport`, `check_earnings_freshness`

**Modules étendus** :
- `strategy/types.py` : ajout `CorporateActionResult`, `Clock` Protocol, +4 `StateMachineEventType`, +2 `ExitActionReason`

**Modules créés** :
- `strategy/corporate_actions.py` : `evaluate_corporate_actions` (public), 5 helpers privés
- `tests/strategy/test_corporate_actions.py` : 39 tests

**Régression maintenue** :
- 285 tests modules 1-5 verts
- 29 tests module 6 verts
- 21 tests `data/earnings.py` verts
- **Suite totale : 374 / 374 verts** (= 314 baseline modules 1-6 + 21 earnings + 39 corporate_actions)

---

## 12. Statut post-livraison

- **Commit livrable** : `aeb5213` sur branche `claude/`
- **Commit dépendance amont** : `1ec7da3` (earnings)
- **Tests** : 374 / 374 verts, zéro régression
- **Coverage** : 100 % statement & branch par inspection manuelle (IDEA-009 toujours active — coverage tracer KO numpy/Py3.12/Win)
- **ruff** : propre (projet entier)
- **Décisions autonomes agent** :
  1. Conflits brief↔code surfacés AVANT code (5 détectés, procédure `workflow_phase_3b.md` validée)
  2. Test 33 INV-1 100 jours déplacé en P3 plutôt qu'en P0 (sinon STALE après 7j déclencherait FAIL-CLOSED, masquant le test d'identité ctx — déplacement justifié, conforme à l'intent du brief)
  3. 5 tests bonus structuraux ajoutés (frozen+slots, P4 callable, replace Phase.CLOSED, ohlcv_date partout, qty=0 split CA-Q19) — procédure `fix-and-report` validée
  4. Test 19 Good Friday : utilisé un vendredi férié fictif 2026-05-08 dans test stratégie (pas mcal réel — la version data layer NYSE calendar est couverte par test E7 dans `test_earnings.py`)
- **IDEAs ouvertes / restées ouvertes** :
  - IDEA-010 : Merger/Acquisition support (P3, post-V1)
  - IDEA-011 : Spinoff support (P3, post-V1)
  - IDEA-012 : Relooking events module 6 SCREAMING_SNAKE (asymétrie module 6 lower_snake vs modules 4-5-7 SCREAMING_SNAKE — confirmée future, pas de renommage immédiat)
  - IDEA-013 : Earnings BMO/AMC distinction (P2, V2)
  - IDEA-014 : Earnings P3/P4 paranoid exit configurable (P3, post-backtest 5 ans)
  - IDEA-009 : Coverage tooling (numpy import broken Py3.12/Win, fix avant module 11)

---

*Brief généré conjointement par Claude Strategist et Jean-Yves le 4 mai 2026. v1.0 lock après 3 rounds de design (Round 1 architecture CA-Q1..Q15, Round 2 détails DEC-A/DEC-B/algo D14/plan tests 34 cas, Round 3 questions cohérence ED-Q1..Q5 + CA-Q16..Q19). v1.1 amendée le 4 mai 2026 après surfaçage 1 conflit brief ↔ code par l'agent en pre-code (C-1 ExitAction signature). Correction éditoriale uniquement, aucune décision CA-Q ou DEC-A/B modifiée. Code livré commit `aeb5213`, 39 tests verts, 374 tests total non-régression.*
