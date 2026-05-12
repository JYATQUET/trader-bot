# Brief implémentation — `broker/orders.py` (v1.0)

**Module** : 16 — StrategyOrder → IB Order conversion (business logic broker)
**Phase** : 4 — IBKR paper trader + pipeline live (troisième module Phase 4)
**Source spec** : `docs/phase_4_plan.md` §3 + CLAUDE.md décision 7 (adjusted → non-adjusted)
**Tests cibles** : `tests/broker/test_orders.py`
**Coverage cible** : ≥ 95 % (pattern Phase 4 façade I/O — DEC-016/017 confirment à 97.2 % et 100 %)
**Dépendances code** :
- `broker/ib_paper.py` (DEC-016) — `IBPaperClient`, `IBPlacementResult`, `OrderStatus` Literal 6 valeurs
- `strategy/types.py` (verrouillé Phase 3a) — `PendingOrder` (9 fields), `CancellationReason`
- `state/persistence.py` (DEC-017) — `OrderLedgerEntry`, `PersistenceStore` (pour idempotency lookup et audit)
- `data/corporate_actions.py` (Phase 1) — split detection helpers (pour adjusted → non-adjusted)
- `utils/logging.py` (DEC-006) — `logger`
- `ib_insync` (déjà installé via module 15) — `Stock`, `LimitOrder`, `StopOrder`, `MarketOrder`, `Contract`, `Order`

**Pas de dépendance sur** : `strategy/runner.py`, `strategy/exit_engine.py`, `reporting/*`, `scheduler/*` (module 17 plus tard), `pipeline/*` (module 19 final).
**Auteurs spec** : Claude Strategist + Jean-Yves
**Date Round 1** : 2026-05-12 (post-DEC-017 module 18)
**HEAD agent attendu** : `<commit ce brief>` ou plus récent

---

## 1. Objectif

Implémenter la **couche business logic broker** : conversion d'un
`PendingOrder` (signal validé Friday-close-frozen par strategy
Phase 3a) en **bracket d'ordres IB** prêts à être placés via le module
15 `IBPaperClient.place_order`. Le module 16 abstrait :

1. **Mapping ticker → IB Contract** (`Stock("AAPL", "SMART", "USD")`).
2. **Conversion adjusted → non-adjusted prices** (CLAUDE.md décision 7
   immuable — l'OHLCV cache est en prix ajustés, IB place sur les
   prix non-ajustés réels du marché).
3. **Bracket construction** : entry LMT + stop-loss STP + R1 LMT half-
   position + R2 LMT remaining position. Stop et targets attachés via
   OCA group côté IB (One-Cancels-All).
4. **Quantity computation** : conversion `risk_budget_eur` × FX EUR/USD
   → quantité d'actions entière, ronde au lot minimum IB.
5. **Idempotency** : génération `client_order_id` stable (hash
   `trade_id + leg`) pour permettre retry sans double-placement
   (cohérent module 15 + module 18 `orders_ledger.client_order_id`
   UNIQUE NOT NULL).
6. **Audit trail** : émission events `ORDER_PLACED` dans
   `events_ledger` via `PersistenceStore` (module 18).

**Contrats fondamentaux** :

1. **Business logic broker, pas exécution** : module 16 construit les
   ordres mais NE PAS appeler `IBPaperClient.place_order`. Le module 19
   (pipeline/live.py) orchestre la séquence build → place → persist.
2. **Pure compute + I/O lecture** : pas de connexion IB sortante depuis
   le module 16. Les contracts et orders sont construits puis remontés
   à l'appelant.
3. **Stateless** : pas de classe avec état. Fonctions pures uniquement.
4. **Failure mode FAIL-CLOSED** : si conversion adjusted→non-adjusted
   échoue (split-data missing, FX missing), raise `OrderBuildError`
   et caller décide (probablement skip ce signal cycle). Pas de
   placement partiel.
5. **Mode-safety implicite** : ne s'instancie pas directement
   (fonctions), mais consomme `IBPaperClient` instancié en mode
   `PAPER_TRADING` (GF-2 délégué module 15).

---

## 2. Décisions verrouillées (rappel design Phase 4)

| ID | Décision | Source |
|---|---|---|
| **PH4-D1** | Stack `ib_insync` re-export `Contract/Order/Stock/LimitOrder/StopOrder/MarketOrder` | DEC-016 §6.4 |
| **PH4-D2** | Mode `PAPER_TRADING` héritage via `IBPaperClient` consommé | GF-2 module 15 |
| **PH4-D7** | Adjusted prices en cache, conversion adjusted → non-adjusted pour exécution live | CLAUDE.md décision 7 immuable |
| **PH4-D8** | Bracket entry + stop + R1 + R2 via OCA groups IB | Plan Phase 4 §3 + CLAUDE.md strategy lock |
| **PH4-D9** | Quantity computation : risk_budget_eur × fx_rate / R_per_share, round to int >= 1 | strategy/types.py PendingOrder fields |
| **PH4-D10** | Idempotency client_order_id stable hash(trade_id + leg) | Lock module 15 + module 18 `orders_ledger` PRIMARY KEY |
| **PH4-D11** | FAIL-CLOSED sur missing data (split, FX) | Cohérent CLAUDE.md décisions Q3/Q4 |

---

## 3. API publique

### 3.1 `broker/__init__.py` (extension)

Ajouter dans les re-exports :

```python
from trader_bot.broker.orders import (
    IBBracketRequest,
    OrderBuildError,
    OrderLeg,
    build_ib_bracket,
    compute_quantity_for_budget,
    adjusted_to_raw_price,
)
```

### 3.2 `broker/orders.py` — types + fonctions

```python
class OrderBuildError(RuntimeError):
    """Raised when a PendingOrder cannot be converted into an IB
    bracket (missing split data, missing FX, qty < 1 share, etc.).
    Caller (module 19) handles by skipping this signal this cycle
    and logging a CANCELLED_* reason."""


OrderLegKind = Literal["LMT_ENTRY", "STP_LOSS", "LMT_R1", "LMT_R2"]


@dataclass(frozen=True, slots=True)
class OrderLeg:
    """One leg of a bracket — built but not yet placed.

    Attributes:
        kind: Which leg of the bracket this is.
        contract: ib_insync Contract (Stock for SHL-US v1.1).
        order: ib_insync Order (LMT or STP) ready for placeOrder.
        client_order_id: Stable hash for idempotency (used as orderRef).
        quantity: Share count (positive integer).
        limit_price: For LMT legs (None for STP).
        stop_price: For STP legs (None for LMT).
        leg_oca_group: OCA group id (shared across stop + R1 + R2 —
            empty string for LMT_ENTRY which is standalone).
    """

    kind: OrderLegKind
    contract: Contract
    order: Order
    client_order_id: str
    quantity: int
    limit_price: float | None
    stop_price: float | None
    leg_oca_group: str


@dataclass(frozen=True, slots=True)
class IBBracketRequest:
    """A complete bracket ready to place: 1 entry + 1 stop + 1 or 2 targets.

    The targets share an OCA group with the stop (one-cancels-all) so
    a target fill cancels the stop and vice versa. Entry is standalone
    (not in OCA) because it must execute first.

    Attributes:
        trade_id: Strategist-generated UUID (PendingOrder context).
        ticker: Symbol.
        entry: LMT_ENTRY leg (always present).
        stop: STP_LOSS leg (always present).
        target_r1: LMT_R1 leg for R1 half-position exit (always present
            for SHL-US v1.1 — see ORD-Q4 lock strategy).
        target_r2: LMT_R2 leg for R2 remaining-position exit (always
            present for SHL-US v1.1).
        oca_group: Shared id across stop + R1 + R2 (e.g. ``"OCA-<trade_id>"``).
    """

    trade_id: str
    ticker: str
    entry: OrderLeg
    stop: OrderLeg
    target_r1: OrderLeg
    target_r2: OrderLeg
    oca_group: str


def build_ib_bracket(
    pending: PendingOrder,
    *,
    trade_id: str,
    splits_since_signal: tuple[SplitEvent, ...] = (),
    lot_size: int = 1,
) -> IBBracketRequest:
    """Convert a Friday-frozen PendingOrder into an IB bracket request.

    Steps (high level):
    1. Resolve raw (non-adjusted) prices for entry / stop / R1 / R2
       using ``splits_since_signal`` (cf. ``adjusted_to_raw_price``).
       If any required price cannot be resolved → raise OrderBuildError.
    2. Compute quantity = floor(risk_budget_eur × fx_rate /
       R_per_share_USD) rounded down to ``lot_size`` multiple.
       If qty < 1 → raise OrderBuildError("qty_zero").
    3. Build Contract = Stock(ticker, "SMART", "USD").
    4. Build entry LMT order (qty, limit_price=entry_max if not NaN
       else pivot+offset).
    5. Build stop STP order (qty, stop_price=stop_initial) in OCA group.
    6. Build R1 LMT order (qty // 2, limit_price=pivot + R) in OCA group.
    7. Build R2 LMT order (qty - qty // 2, limit_price=pivot + 2R)
       in OCA group.
    8. Stamp ``client_order_id = hash(trade_id + leg_kind)`` on every leg.

    Args:
        pending: Frozen Friday-close signal.
        trade_id: UUID generated by caller (typically pipeline/live.py
            module 19) for trades_state row.
        splits_since_signal: Stock splits that occurred between
            ``pending.signal_date`` and today's execution. Empty if
            no splits.
        lot_size: Minimum shares quantum (default 1 — US equities).

    Returns:
        IBBracketRequest ready to feed to module 19's place loop.

    Raises:
        OrderBuildError: On any failure (missing data, qty<1, NaN where
            arithmetic required, etc.).
    """
    ...


def compute_quantity_for_budget(
    *,
    risk_budget_eur: float,
    fx_rate_usd_per_eur: float,
    r_per_share_usd: float,
    lot_size: int = 1,
) -> int:
    """Compute share count for the given risk budget.

    Formula: qty = floor((risk_budget_eur × fx_rate) / r_per_share_usd)
    then round down to multiple of ``lot_size``.

    Args:
        risk_budget_eur: Euro budget for this trade (B3.5 portfolio).
        fx_rate_usd_per_eur: USD per EUR rate frozen Friday (Q4 lock).
        r_per_share_usd: ``entry_price - stop_initial`` in USD.
        lot_size: Minimum shares quantum.

    Returns:
        Integer share count (>= 0). Caller should raise
        OrderBuildError("qty_zero") if 0.
    """
    ...


def adjusted_to_raw_price(
    adjusted_price: float,
    splits_since: tuple[SplitEvent, ...],
) -> float:
    """Reverse the adjustment for splits that occurred since the price
    was emitted.

    The cache stores adjusted close prices (yfinance default). When
    placing a real order, IB expects the raw (non-adjusted) price.

    Formula : raw = adjusted × ∏(split_ratio for split in splits_since).

    Example : an AAPL signal at $182 adjusted, 4-for-1 split on
    2020-08-31 since signal, would place at raw = 182 × 4 = $728 if
    the signal predated the split. But for SHL-US v1.1 we re-freeze
    on Friday so this case is rare; still handled defensively.

    Args:
        adjusted_price: Price as in cache (adjusted).
        splits_since: SplitEvent tuples between signal_date and exec.

    Returns:
        Raw (non-adjusted) price suitable for IB placement.
    """
    ...
```

### 3.3 Helpers privés

```python
def _make_client_order_id(trade_id: str, leg: OrderLegKind) -> str:
    """Stable hash for idempotency. Format: ``"{trade_id}-{leg}"``."""

def _build_entry_order(qty: int, limit_price: float) -> Order: ...
def _build_stop_order(qty: int, stop_price: float, oca_group: str) -> Order: ...
def _build_target_order(qty: int, limit_price: float, oca_group: str) -> Order: ...
def _build_oca_group_id(trade_id: str) -> str: ...
```

---

## 4. Localisation fichiers

### 4.1 Fichiers créés

```
src/trader_bot/broker/orders.py                 (NEW, ~350-450 lignes)
tests/broker/test_orders.py                     (NEW, ~350-450 lignes, ~25-30 tests)
```

### 4.2 Fichiers modifiés

```
src/trader_bot/broker/__init__.py               (extension : re-exports orders.*)
tests/broker/_factories.py                      (extension : helpers PendingOrder + SplitEvent builders, ~30-50 lignes)
```

### 4.3 Aucune nouvelle dépendance

`ib_insync` déjà installé via module 15. sqlite3 stdlib via module 18.
Pas de nouveau pyproject.toml change.

---

## 5. Open questions Round 1 (ORD-Q1..10)

### ORD-Q1 — Type d'entry order : LMT vs MKT

**Question** : entry = `LimitOrder("BUY", qty, entry_max)` ou
`MarketOrder("BUY", qty)` ?

**Reco Strategist** : **LMT** strict, limit_price = `pivot + offset`
ou `entry_max` si fini. Justification : SHL-US v1.1 stop_initial est
frozen Friday — placer MKT à l'open lundi peut gaper et casser le
R/R prévu. LMT protège contre slippage.

Si LMT not filled à la close lundi → cancellation_reason
`CANCELLED_GAP` (cohérent `strategy/types.py:CancellationReason`).

### ORD-Q2 — Stop type : STP vs STP_LMT

**Question** : stop = `StopOrder("SELL", qty, stop_initial)` ou
`StopLimitOrder` (limit slightly below stop) ?

**Reco Strategist** : **STP simple** v1.0. StopLimit risque non-fill
catastrophique en cas de gap. Phase 5+ on re-évalue si on a constaté
trop de slippage en paper trading.

### ORD-Q3 — Target placement strategy

**Question** : R1 et R2 placed en même temps que stop (full bracket),
ou seulement R1 puis ajouter R2 après R1 fill ?

**Reco Strategist** : **full bracket placé d'un coup**. R1 + R2 + stop
partagent le même OCA group. Quand R1 fill, IB ne cancel pas
automatiquement R2 (R2 reste actif). Quand stop hit, IB cancel R1 +
R2 simultanément (OCA semantic). Quand R2 hit, IB cancel stop.

**Note** : ib_insync OCA semantic doit être vérifié Round 2 — il
existe plusieurs modes OCA chez IB (Cancel With Block, Reduce With
Block, Reduce Non-Block). On veut **Cancel With Block** (le plus
strict).

### ORD-Q4 — OCA group id format

**Question** : format `"OCA-{trade_id}"` ou `"{trade_id}"` ?

**Reco Strategist** : **`"OCA-{trade_id}"`** explicite. Permet de
distinguer dans les logs IB si un trade a un OCA actif. Trade_id =
UUID → "OCA-3f7a8b..." facilement greppable.

### ORD-Q5 — `client_order_id` format

**Question** : `"{trade_id}-{leg_kind}"` ou hash SHA256 plus court ?

**Reco Strategist** : **`"{trade_id}-{leg_kind}"`** plain. UUID + "-LMT_ENTRY"
fait ~50 chars, OK pour IB orderRef (limite typique 80 chars).
Idempotency garantie tant que trade_id est UUID stable. Pas besoin
de hash supplémentaire.

### ORD-Q6 — Lot size US equities

**Question** : `lot_size=1` par défaut. Cas exotiques (penny stocks,
ETFs) à 100 ?

**Reco Strategist** : **1 par défaut**, override via kwarg. US
equities trades en shares unitaires majoritairement. Si on étend
univers à des produits exotiques (Phase 5+), on ajustera.

### ORD-Q7 — Comportement si `pending.entry_max` est NaN

**Question** : LEV.5/LEV.6 cases (PendingOrder.entry_max may be NaN
selon strategy/types.py:486-488). Skip ? Fallback à `pivot + offset` ?

**Reco Strategist** : **fallback à `pivot * (1 + EPS)`** où EPS = 0.001
(0.1 % au-dessus du pivot). Documenté constante module top-level.
Si pivot=0.0 → raise `OrderBuildError("invalid_pivot")`. Cohérent
strategy/order_engine Phase 3a fallback comportement.

### ORD-Q8 — Splits adjustment direction

**Question** : `adjusted_to_raw_price` multiplie ou divise par split_ratio ?

**Reco Strategist** : **multiplie**. yfinance adjusted = prix tels
que recalculés pour donner la même valeur de portefeuille
historique compte tenu des splits. AAPL avant 4-for-1 août 2020
était à ~$500 vrai, yfinance affiche ~$125 adjusted = $500/4. Pour
revenir au raw : 125 × 4 = $500.

Formule : `raw = adjusted × ∏(split.ratio for split in splits_since)`.

`SplitEvent.ratio` est défini comme `qty_new / qty_old` (cf.
`strategy/types.py:670-673`) — pour AAPL 4-for-1, ratio=4.

### ORD-Q9 — Tests : mocker IB Contract / Order ou les construire vraiment ?

**Question** : ib_insync `Contract` / `Order` peuvent être instanciés
sans connexion. Tests construisent-ils de vraies instances ?

**Reco Strategist** : **vraies instances ib_insync**. Pas de mocking
ces classes. ib_insync `Stock`, `LimitOrder`, `StopOrder` sont des
dataclasses pures qu'on peut construire en mémoire. Assert sur leurs
attributs (`.action`, `.totalQuantity`, `.lmtPrice`, etc.).

### ORD-Q10 — Persistance des orders construits

**Question** : module 16 fait-il `PersistenceStore.upsert_order` lui-
même, ou retourne `IBBracketRequest` et c'est le module 19 qui persiste ?

**Reco Strategist** : **module 19 persiste**, module 16 retourne seul.
Cohérent §1.1 contrat "Business logic broker, pas exécution". Module
16 = stateless pur compute + lookup splits. Module 19 = orchestrateur
qui appelle `build_ib_bracket()` → `IBPaperClient.place_order()` →
`PersistenceStore.upsert_order()` → `append_event(ORDER_PLACED)`
dans la séquence atomique.

---

## 6. Cas extrêmes (OB1-OB8) → mapping tests

| ID | Cas | Test attendu |
|---|---|---|
| **OB1** | `PendingOrder.entry_max = NaN` (LEV.5/LEV.6) | `test_ob1_entry_max_nan_falls_back_to_pivot_offset` |
| **OB2** | `pending.pivot = 0.0` (invalid) | `test_ob2_invalid_pivot_raises_order_build_error` |
| **OB3** | Quantity computation → 0 (budget trop petit) | `test_ob3_qty_zero_raises_order_build_error` |
| **OB4** | Split 4-for-1 entre signal et exec | `test_ob4_adjusted_to_raw_multiplies_by_ratio` |
| **OB5** | Pas de splits depuis signal | `test_ob5_no_splits_returns_adjusted_unchanged` |
| **OB6** | FX rate = 0 (impossible mais defensive) | `test_ob6_zero_fx_raises_order_build_error` |
| **OB7** | OCA group id stable across builds for same trade_id | `test_ob7_oca_group_id_deterministic` |
| **OB8** | client_order_id format `{trade_id}-{leg_kind}` | `test_ob8_client_order_id_format_stable` |

---

## 7. Tests attendus

### 7.1 Fichiers

```
tests/broker/test_orders.py        (~350-450 lignes, ~25-30 tests)
tests/broker/_factories.py         (extension +30-50 lignes : make_pending_order, make_split_event)
```

### 7.2 Catégories tests

- **TestComputeQuantity** (5 tests) : happy 100 shares, lot_size>1, fx
  variations, OB3 zero, OB6 fx_zero.
- **TestAdjustedToRaw** (3 tests) : OB4 split 4-for-1, OB5 no splits,
  multiple splits cumulative.
- **TestBuildIBBracket** (10-12 tests) : happy bracket (4 legs), OB1
  entry_max NaN fallback, OB2 invalid pivot, OCA group attached on
  stop+R1+R2 not on entry, OCA group id format (OB7), client_order_id
  format (OB8), Contract = Stock("AAPL","SMART","USD"), entry LMT
  action=BUY, stop STP action=SELL, R1 R2 LMT action=SELL,
  R1 qty = qty//2, R2 qty = qty - R1 qty.
- **TestSplitsApplication** (2-3 tests) : `pending.entry_price`
  adjusted vs raw via splits_since_signal cohérent OB4.
- **TestOrderLegConstruction** (3-5 tests) : helpers _build_entry_order,
  _build_stop_order, _build_target_order each tested separately.

### 7.3 Coverage cible

≥ 95 % combiné `broker/orders.py` (pattern Phase 4 façade — DEC-016
97.1 %, DEC-017 100 %). Plateau Bucket D acceptable sur :
- Defensive `except Exception` génériques wrapping ib_insync
  construction.

---

## 8. Conventions Phase 4 (héritage + spécifiques)

- **#1 symbolique** : factories `tests/broker/_factories.py` extension
  (déjà MockIB DEC-016, ajout make_pending_order + make_split_event).
- **#2 anti-monotonicité** : 4 OrderLegKind exercés ; multiple splits
  cumulative exercés ; lot_size 1 / 100 exercés ; entry_max NaN /
  finite exercés.
- **#3 types exhaustifs** : `OrderLegKind` Literal 4 valeurs,
  `Optional[float]` pour limit_price/stop_price, frozen+slots
  dataclasses.
- **#4 cohérence brief↔code** :
  - **GREP impératif Round 2** :
    - `PendingOrder` fields exact (`strategy/types.py:472-516`).
    - `SplitEvent` fields exact (`strategy/types.py:663-673` — ratio,
      split_date, qty_old, qty_new).
    - `CancellationReason` Literal 5 valeurs (`strategy/types.py:461-468`).
    - `OrderStatus` DEC-016 6 valeurs cohérent if used in tests.
    - `ib_insync.Stock`/`LimitOrder`/`StopOrder`/`MarketOrder` signatures
      (Round 2 grep authoritative).
    - `IBBracketRequest` cohérent `orders_ledger.order_type` CHECK 5
      valeurs DEC-017 (LMT_ENTRY / STP_LOSS / LMT_R1 / LMT_R2 / MKT_EXIT —
      ce dernier non utilisé module 16 mais réservé module 19 forced exits).
- **#6 coverage report par fichier au handoff** : 1 fichier livré +
  1 coverage % rapporté.
- **GF-2 héritage indirect** : module 16 ne s'instancie pas (fonctions
  pures) mais le caller (module 19) utilisera `IBPaperClient` mode
  PAPER_TRADING.
- **GF-7 + GF-8** : architecture + git status clean.

---

## 9. Interdits stricts

- ❌ Modifier `src/trader_bot/strategy/*.py` / `backtest/*.py` /
  `reporting/*.py` / `data/*.py` / `utils/*.py` / `broker/ib_paper.py`
  / `state/*.py` (tous verrouillés DEC-001 → DEC-017).
- ❌ Modifier `configs/strategy_*.yaml` / `configs/broker_ib_paper.yaml`.
- ❌ Connexion IB réelle dans tests (mocks Contract/Order suffisent —
  ils sont instanciables sans connexion).
- ❌ Stocker des credentials IBKR.
- ❌ Appeler `IBPaperClient.place_order` depuis module 16 (réservé
  module 19 orchestrateur).
- ❌ Appeler `PersistenceStore.upsert_order` depuis module 16 (réservé
  module 19 orchestrateur).
- ❌ Inventer fixtures hors `tests/broker/_factories.py` + factories
  existantes.
- ❌ Utiliser `×` U+00D7 (DEC-003).
- ❌ I001 import order (DEC-004).
- ❌ `git push` sans validation Jean-Yves (GF-1).

---

## 10. Pre-flight Round 2 (avant écriture code)

Trader doit en Round 2 :

1. Confirmer HEAD = `<commit ce brief>`.
2. **Grep #4-bis impératif** sur :
   - `PendingOrder` fields exact (9 fields strategy/types.py:472-516).
   - `SplitEvent` fields exact + sémantique ratio
     (strategy/types.py:663-673).
   - `CancellationReason` Literal 5 valeurs.
   - `ib_insync.Stock`, `LimitOrder`, `StopOrder`, `MarketOrder`
     signatures réelles (constructeurs).
   - `ib_insync` OCA semantic — quels champs `Order.ocaGroup`,
     `Order.ocaType` (1=Cancel With Block, 2=Reduce With Block,
     3=Reduce Non-Block) et comportement attendu.
   - `orders_ledger.order_type` CHECK constraint DEC-017 (5 valeurs)
     cohérent avec `OrderLegKind` Literal (4 valeurs ici, MKT_EXIT
     réservé module 19).
3. Répondre aux 10 ORD-Q1..10 avec accept / contre-proposition / RFC.
4. Estimer effort (S/M/L + heures).
5. Signaler tout écart design v1.0 ↔ réalité.

### Format Round 2 attendu

```
=== Round 2 — Pre-code review brief_broker_orders_v1_0.md ===

§1 HEAD pré-code : <hash>
§2 Pre-flight grep #4-bis :
   - PendingOrder fields : <vérifié 9 fields>
   - SplitEvent fields + ratio sémantique : <vérifié>
   - CancellationReason 5 valeurs : <vérifié>
   - ib_insync Stock/LimitOrder/StopOrder/MarketOrder : <vérifié>
   - ib_insync OCA semantic (ocaGroup/ocaType) : <vérifié>
   - orders_ledger.order_type CHECK 5 valeurs : <vérifié cohérent>
§3 Réponses ORD-Q1..10 : <agree / contre-prop / RFC>
§4 API à étendre : <liste>
§5 Effort estimé : <S/M/L + heures>
§6 Écarts design↔réalité : <0 ou liste>
§7 Verdict : READY / BLOQUÉ / RFC
```

---

## 11. Livrable Round 3

### Code

- `src/trader_bot/broker/orders.py` (~350-450 lignes).
- `src/trader_bot/broker/__init__.py` extension (re-exports).

### Tests

- `tests/broker/_factories.py` extension (+30-50 lignes pour
  `make_pending_order` + `make_split_event` builders).
- `tests/broker/test_orders.py` (~350-450 lignes, ~25-30 tests).
- Coverage ≥ 95 % (pattern Phase 4 confirmé).

### Bridge

Append `bridge/inbox-strategist.md` avec verdict + coverage par fichier.

### Commits (3-4 séparés)

```
feat(broker): add OrderBuildError + OrderLeg + IBBracketRequest dataclasses
feat(broker): implement adjusted_to_raw_price + compute_quantity_for_budget
feat(broker): implement build_ib_bracket (entry + stop + R1 + R2 with OCA)
test(broker): cover OB1-OB8 + 25-30 tests + factory extensions
trader: report module 16 broker/orders ACCEPTANCE READY
```

---

## 12. Effort estimé

**M (medium, 8-12h)** :

- Dataclasses + Literals + OrderBuildError : 0.5-1h
- `compute_quantity_for_budget` + `adjusted_to_raw_price` helpers : 1h
- `build_ib_bracket` core logic (entry + stop + R1 + R2 + OCA wiring) : 3-5h
- Helpers `_build_*_order` + `_make_client_order_id` + `_build_oca_group_id` : 1h
- Factories extension : 0.5h
- Tests OB1-OB8 + 25-30 tests : 2-3h
- Lint + handoff : 0.5h

Cohérent module 15 (~5h réel) + module 18 (~3.5h réel) — pattern
Phase 4 rodé. Estimation conservative.

---

## 13. Note méta — module 16 = troisième module Phase 4

Module 16 livraison + DEC-018 acceptance → GO module 17
(`scheduler/jobs.py`) brief Round 1.

Path critique Phase 4 restant :

1. ✅ Module 15 broker/ib_paper.py (DEC-016)
2. ✅ Module 18 state/persistence.py (DEC-017)
3. ⏳ Module 16 broker/orders.py (**ce brief**)
4. Module 17 scheduler/jobs.py
5. Module 19 pipeline/live.py (**orchestrateur final + audit follow-up obligatoire**)
6. Module 20 reporting/daily_summary.py (optionnel)
7. Mini-handoff Phase 4 close + tag `v1.1.0-phase-4-paper-trader`
8. GO Phase 5 (kill switches + alertes + dashboard FastAPI)

---

*Brief implémentation module 16 (`broker/orders.py`) v1.0 rédigé par
Claude Strategist le 12 mai 2026. **Troisième brief implémentation
Phase 4.** Discipline non-overlap : Trader Round 2 pre-code review puis
Strategist lock v1.1 si besoin puis Round 3 implémentation. Pattern
Phase 3b modules 12-14 + Phase 4 modules 15+18 reproduit (5 cycles
successifs sans dérive — un lock v1.1 requis sur module 18 §6.1
catché par engagement #4-bis bidirectionnel).*
