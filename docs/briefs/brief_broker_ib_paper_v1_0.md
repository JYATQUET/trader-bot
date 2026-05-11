# Brief implémentation — `broker/ib_paper.py` (v1.0)

**Module** : 15 — IBKR paper client (premier module Phase 4)
**Phase** : 4 — IBKR paper trader + pipeline live (mai-juillet 2026)
**Source spec** : `docs/phase_4_plan.md` §3 + CLAUDE.md stack technique
**Tests cibles** : `tests/broker/test_ib_paper.py`
**Coverage cible** : ≥ 90 % (module à I/O frontière externe — plateau
Bucket D acceptable sur erreurs réseau IB hors mock surface)
**Dépendances code** :
- `pyproject.toml` : **NOUVELLE dep** `ib_insync>=0.9.86` (sync API
  stable, version pinnée mineure pour CI stable). Vérifier en pre-code
  review Round 2 (cohérent pattern Phase 3b module 14 REPRT-Q3).
- `utils/logging.py` (DEC-006, 100 %) — réutilisation logger JSON loguru.
- stdlib : `dataclasses`, `pathlib`, `typing`, `contextlib`, `time`.
- Pas de dépendance sur `strategy/*` ni `backtest/*` (module isolé,
  primitives broker uniquement).

**Pas de dépendance sur** : `strategy/`, `backtest/`, `reporting/`,
`data/`. Module 15 = façade thin, business logic dans module 16.
**Auteurs spec** : Claude Strategist + Jean-Yves
**Date Round 1** : 2026-05-11 (post-tag `v1.0.0-phase-3-complete`)
**HEAD agent attendu** : `<commit ce brief>` ou plus récent

---

## 1. Objectif

Implémenter la **façade thin** entre le bot et IBKR paper account via
`ib_insync`. Le module 15 expose des primitives broker simples
(connexion + ordres + positions + account summary) sans business logic.
Toute la conversion stratégie → IB orders (bracket OCA, adjusted →
non-adjusted, etc.) vit dans le **module 16** (`broker/orders.py`).

**Contrats fondamentaux** :
1. **Mode paper UNIQUEMENT** : refus dur du démarrage si `MODE !=
   PAPER_TRADING` chargé depuis la config (kill switch GF-2 trigger).
2. **Aucun appel IBKR réel dans la suite pytest** — tous les tests
   mockent `IB()` via une interface adapter. Tests d'intégration manuels
   acceptables en local avec TWS paper ouvert mais hors CI.
3. **Timeout réseau explicite** sur connect + chaque appel API
   (cohérent CLAUDE.md « Tout appel réseau a un timeout explicite »).
4. **Logging structured loguru JSON** pour chaque appel + chaque event
   reçu (cohérent DEC-006 pattern).
5. **Idempotency client-side** : `clientOrderId` accepté en argument
   de `place_order` (généré par module 16 plus tard). Module 15 le
   transmet à IB tel quel.
6. **State reconcile primitives** : `get_positions` + `get_open_orders`
   exposés pour que `pipeline/live.py` (module 19) puisse rebuilder
   l'état au démarrage.
7. **Façade thin** : pas de business logic dans module 15. Si une logique
   métier émerge in-situ, elle remonte au module 16.

---

## 2. Décisions verrouillées (rappel design Phase 4)

| ID | Décision | Source |
|---|---|---|
| **PH4-D1** | Stack `ib_insync` (pas `ibapi` raw) | CLAUDE.md stack |
| **PH4-D2** | Mode `PAPER_TRADING` uniquement, refus dur au démarrage | CLAUDE.md contraintes strictes |
| **PH4-D3** | Façade thin module 15, business logic module 16 | Plan Phase 4 §4 |
| **PH4-D4** | Tests via mocks `IB()` exclusivement (CI/CD), pas de connexion réelle | Plan Phase 4 §6 |
| **PH4-D5** | Loguru JSON logging pour audit broker | Cohérent Phase 3b |
| **PH4-D6** | Timeout explicite + retry policy sur appels réseau | CLAUDE.md conventions code |

---

## 3. API publique

### 3.1 `broker/__init__.py`

```python
"""Broker layer — Phase 4 IBKR paper trader.

Module 15 (this file's neighbours): primitives client (connect, place_order,
get_positions, ...). Module 16 (orders.py, next brief): business logic
conversion StrategyOrder → IB Order. Module 17 (scheduler/jobs.py):
apscheduler cron jobs orchestrating broker calls.
"""

from trader_bot.broker.ib_paper import (
    IBPaperClient,
    IBPaperConfig,
    IBConnectionError,
    IBPlacementResult,
    IBPositionSnapshot,
    IBAccountSummary,
)

__all__ = [
    "IBPaperClient",
    "IBPaperConfig",
    "IBConnectionError",
    "IBPlacementResult",
    "IBPositionSnapshot",
    "IBAccountSummary",
]
```

### 3.2 `broker/ib_paper.py`

```python
@dataclass(frozen=True, slots=True)
class IBPaperConfig:
    """Connection parameters for IBKR paper account.

    Loaded from configs/broker_ib_paper.yaml (NEW yaml, see §4.3).
    """

    host: str = "127.0.0.1"
    port: int = 7497                 # TWS paper default (cf. IB-Q1)
    client_id: int = 42              # arbitrary unique slot (cf. IB-Q2)
    connect_timeout_s: float = 10.0  # hard cap for IB().connect()
    request_timeout_s: float = 5.0   # per-request timeout
    max_reconnect_attempts: int = 3  # before raising IBConnectionError
    reconnect_backoff_s: float = 2.0 # exponential backoff base


class IBConnectionError(RuntimeError):
    """Raised when IB connection cannot be established within
    ``connect_timeout_s`` after ``max_reconnect_attempts``."""


@dataclass(frozen=True, slots=True)
class IBPlacementResult:
    """Outcome of a place_order call. Always returned (raise only
    on connection failure)."""

    client_order_id: str
    ib_order_id: int                 # IB-assigned permId
    status: Literal["SUBMITTED", "PENDING_SUBMIT", "REJECTED"]
    avg_fill_price: float | None     # None until at least 1 partial fill
    filled_quantity: int             # 0 until first partial fill
    remaining_quantity: int
    reject_reason: str | None        # IB error message if status=REJECTED


@dataclass(frozen=True, slots=True)
class IBPositionSnapshot:
    """One open position as seen by IB at fetch time."""

    ticker: str
    quantity: int                    # signed; LONG only -> always >= 0
    avg_cost: float                  # weighted avg buy price (USD)
    market_value: float              # current MTM (USD)
    realized_pnl: float
    unrealized_pnl: float


@dataclass(frozen=True, slots=True)
class IBAccountSummary:
    """Account-level metrics fetched on demand."""

    account_id: str
    net_liquidation_usd: float
    available_funds_usd: float
    buying_power_usd: float
    cash_balance_usd: float
    timestamp: datetime              # at fetch time


class IBPaperClient:
    """Façade thin around ``ib_insync.IB`` for paper trading.

    All public methods raise ``IBConnectionError`` if the connection
    is dropped and reconnect fails. Other IB errors (rejected orders,
    invalid contracts, etc.) are returned in the response dataclass —
    NOT raised — so callers always get a structured outcome.

    Mode validation: ``__init__`` refuses to instantiate if
    ``operating_mode != "PAPER_TRADING"`` (kill switch GF-2 trigger).
    The mode is passed explicitly, not read from a global.
    """

    def __init__(
        self,
        config: IBPaperConfig,
        operating_mode: Literal["PAPER_TRADING", "BACKTEST"],
        ib_factory: Callable[[], IBLike] | None = None,
    ) -> None:
        """Build a client.

        Args:
            config: Connection params.
            operating_mode: Must be ``"PAPER_TRADING"``. Anything else
                raises ``ValueError`` immediately (refuse to instantiate
                in LIVE/PILOT/AUTONOMOUS — kill switch GF-2 trigger).
                ``"BACKTEST"`` is accepted but ``connect()`` will refuse
                (defensive — backtest mode should not be calling the
                broker layer at all).
            ib_factory: Optional injection of the underlying IB client
                (typically ``lambda: ib_insync.IB()``). If ``None``,
                uses ``ib_insync.IB`` directly. Tests inject a mock.
        """

    def connect(self) -> None:
        """Open connection to TWS/IB Gateway (host, port, clientId).

        Raises ``IBConnectionError`` after ``max_reconnect_attempts``.
        Logs each attempt + final outcome via loguru JSON.

        Refuses to connect if ``operating_mode != "PAPER_TRADING"``
        (defensive double-check; init already raises ValueError but
        this is the second line of defence).
        """

    def disconnect(self) -> None:
        """Close connection cleanly. Idempotent — safe to call multiple
        times. Logs outcome."""

    def is_connected(self) -> bool:
        """True if the underlying IB instance reports an active connection."""

    def place_order(
        self,
        contract: Contract,            # ib_insync.Contract (re-exported)
        order: Order,                  # ib_insync.Order
        *,
        client_order_id: str,          # for idempotency, passed to IB
    ) -> IBPlacementResult:
        """Submit one order to IB. Returns structured outcome.

        On connection drop mid-call: try reconnect once, replay. If still
        fails, raise ``IBConnectionError``. Logs full request + response.

        Args:
            contract: Pre-built IB Contract (module 16 builds these).
            order: Pre-built IB Order (module 16).
            client_order_id: Stable string for idempotency across retries.

        Returns:
            ``IBPlacementResult`` with status / fills / reject_reason.
        """

    def cancel_order(self, ib_order_id: int) -> bool:
        """Cancel an open order by IB permId. Returns ``True`` if IB
        acknowledged the cancel, ``False`` if the order was already in
        a terminal state (filled/cancelled). Raises on connection drop."""

    def get_positions(self) -> tuple[IBPositionSnapshot, ...]:
        """Fetch all open positions for the account. Returns empty
        tuple if no positions. Logs count + tickers."""

    def get_open_orders(self) -> tuple[IBPlacementResult, ...]:
        """Fetch all open (non-terminal) orders. Used by
        ``pipeline/live.py`` for state reconcile at startup."""

    def get_account_summary(self) -> IBAccountSummary:
        """Fetch account-level metrics (NLV, buying power, cash).
        Logs all fields."""

    def __enter__(self) -> IBPaperClient: ...
    def __exit__(self, *exc) -> None: ...
```

### 3.3 Adapter protocol `IBLike`

Pour permettre l'injection mock dans les tests :

```python
class IBLike(Protocol):
    """Minimal subset of ib_insync.IB that IBPaperClient consumes."""

    def connect(self, host: str, port: int, clientId: int, timeout: float) -> None: ...
    def disconnect(self) -> None: ...
    def isConnected(self) -> bool: ...
    def placeOrder(self, contract: Any, order: Any) -> Any: ...
    def cancelOrder(self, order: Any) -> Any: ...
    def positions(self) -> list[Any]: ...
    def openOrders(self) -> list[Any]: ...
    def accountSummary(self, account: str = "") -> list[Any]: ...
```

Cohérent pattern adapter Phase 3b (cf. injection `_PivotDetector` dans
`strategy/filters.py`). Tests injectent un `MockIB()` qui implémente
`IBLike`. Production injecte `lambda: ib_insync.IB()`.

---

## 4. Localisation fichiers + dépendances

### 4.1 Fichiers créés

```
src/trader_bot/broker/__init__.py                (NEW, ~30 lignes — re-exports)
src/trader_bot/broker/ib_paper.py                (NEW, ~350-450 lignes)
configs/broker_ib_paper.yaml                     (NEW, ~25 lignes)
tests/broker/__init__.py                         (NEW, 0 lignes)
tests/broker/_factories.py                       (NEW, ~80-120 lignes — MockIB + Contract/Order builders)
tests/broker/test_ib_paper.py                    (NEW, ~250-350 lignes, ~20-25 tests)
```

### 4.2 Fichiers modifiés

```
pyproject.toml                                   (+1 dep ib_insync>=0.9.86)
```

### 4.3 `configs/broker_ib_paper.yaml` (template)

```yaml
# Broker IBKR paper account connection config.
# Module 15 broker/ib_paper.py reads this. NOT for live trading.

connection:
  host: "127.0.0.1"
  port: 7497                # TWS paper default. IB Gateway paper = 4002.
  client_id: 42             # arbitrary slot, must be unique per concurrent client
  connect_timeout_s: 10.0
  request_timeout_s: 5.0

retry:
  max_reconnect_attempts: 3
  reconnect_backoff_s: 2.0
```

**Pas de credentials** dans ce fichier — `ib_insync` se connecte au
TWS/Gateway local déjà authentifié manuellement par Jean-Yves au
démarrage de la session.

---

## 5. Open questions Round 1 (IB-Q1..10)

### IB-Q1 — Port TWS paper (7497) ou IB Gateway paper (4002) ?

**Question** : quel port par défaut dans `IBPaperConfig` ?

**Reco Strategist** : **7497** (TWS paper). IB Gateway plus léger mais
TWS plus user-friendly pour Jean-Yves (1h/j, lectures de graphiques
visuelles). Port surchargeable via YAML. Trader teste en pre-code review
Round 2 que sa machine répond bien sur 7497.

### IB-Q2 — `clientId` convention

**Question** : fixe (e.g. 42) ou variable ?

**Reco Strategist** : **fixe (42)** par défaut dans YAML. Permet
cohabitation future avec d'autres clients (e.g. TWS lui-même utilise
0 ou 1) sans collision. Variable seulement si on prévoit plusieurs
instances bot concurrentes — pas Phase 4. Documenter dans YAML que ce
slot doit être unique parmi tous les clients connectés à TWS.

### IB-Q3 — Sync vs async `ib_insync`

**Question** : API `ib_insync` supporte sync (`.run()`) et async (await).
Async natif matche `apscheduler` AsyncIOScheduler.

**Reco Strategist** : **sync** pour module 15. Plus simple à tester
(mocks ne nécessitent pas event loop), plus simple à orchestrer dans
`pipeline/live.py` (séquentiel par cycle daily/weekly, pas de
concurrence). `apscheduler` peut utiliser `BackgroundScheduler` (sync)
ou `AsyncIOScheduler` (async) — choix module 17 indépendant. Si Phase 5
besoin d'async (e.g. dashboard FastAPI servant des events live), on
migrera alors.

### IB-Q4 — `Contract` et `Order` types : re-export ou wrapper

**Question** : module 15 expose-t-il directement `ib_insync.Contract` /
`ib_insync.Order` (couplage léger) ou des wrappers dataclasses ?

**Reco Strategist** : **re-export direct** pour cette première
itération. Le module 16 (orders.py) construira des `Contract`/`Order`
via les builders `ib_insync` (e.g. `Stock("AAPL","SMART","USD")`,
`LimitOrder("BUY", 100, 195.50)`). Wrapper dataclasses ajouteraient
complexité sans bénéfice. Si on migre vers `ibapi` raw Phase 5+,
wrapping deviendra utile.

### IB-Q5 — `get_open_orders` retour : `IBPlacementResult` ou autre

**Question** : `IBPlacementResult` est défini pour le retour de
`place_order`. Pour `get_open_orders`, on retourne la même dataclass ?

**Reco Strategist** : **OUI, même dataclass**. `IBPlacementResult`
représente l'état d'un ordre. Polymorphisme via le champ `status`. Pour
les open orders, status sera typiquement `SUBMITTED` ou `PENDING_SUBMIT`.
Économise une dataclass et harmonise le contrat.

### IB-Q6 — Logging niveau

**Question** : tout en `INFO` ? Erreurs en `ERROR` ? Reconnect en `WARN` ?

**Reco Strategist** :
- `INFO` : connect/disconnect réussis, ordres placés/annulés, fetch
  positions/orders/summary réussi.
- `WARN` : reconnect attempts (n/max), order REJECTED par IB.
- `ERROR` : `IBConnectionError` raised (échec définitif après retries).
- `DEBUG` : raw IB events reçus (uniquement si DEBUG enabled, sinon
  bruyant).

Tous en format JSON loguru. Champs structurés : `event`,
`client_order_id`, `ib_order_id`, `ticker`, `status`, `error_msg`.

### IB-Q7 — Mock IB pour tests : custom MockIB vs `pytest-mock`

**Question** : implémenter une classe `MockIB` dédiée vs `mock.MagicMock` ?

**Reco Strategist** : **`MockIB` dédié** dans `tests/broker/_factories.py`.
Implémente `IBLike` Protocol, stateful (track placed orders, positions,
etc.). Permet tests réalistes du cycle place → fill → cancel.
`MagicMock` est trop générique et masque les bugs d'interface. Pattern
cohérent factories `tests/reporting/_factories.py` (DEC-014/015).

### IB-Q8 — Comportement `connect()` si déjà connecté

**Question** : raise, idempotent (no-op si connecté), ou disconnect+reconnect ?

**Reco Strategist** : **idempotent (no-op)** si `is_connected()`. Log
en DEBUG. Évite des disconnect/reconnect intempestifs. Si caller veut
fresh connection, il appelle explicitement `disconnect()` puis
`connect()`.

### IB-Q9 — `place_order` retour si timeout request

**Question** : si IB ne répond pas dans `request_timeout_s`, on raise
ou on retourne `IBPlacementResult(status="PENDING_SUBMIT", ...)` ?

**Reco Strategist** : **raise `IBConnectionError`** sur timeout total
(distinct du status REJECTED qui est une réponse IB). Le caller (module
16/19) peut catch et déclencher retry/alert. Évite la confusion entre
« IB n'a pas répondu » et « IB a répondu mais l'ordre est en attente
de submission ».

### IB-Q10 — Tests d'intégration IB

**Question** : container Docker + simulateur (ib-gateway-docker) ou
mocks uniquement ?

**Reco Strategist** : **mocks uniquement dans la suite pytest**.
Smoke-tests manuels acceptables côté Jean-Yves (TWS paper ouvert, run
1 script `scripts/smoke_test_ib_paper.py` qui place 1 ordre minimal et
vérifie l'audit). Container simulateur = trop d'overhead pour 1h/j de
disponibilité. Si CI/CD devient critique Phase 5, on revisitera.

---

## 6. Cas extrêmes (CE1-CE8) → mapping tests

| ID | Cas | Test attendu |
|---|---|---|
| **CE1** | `IBPaperClient(operating_mode="LIVE")` instanciation | `test_ce1_refuses_live_mode_at_init` |
| **CE2** | `IBPaperClient(operating_mode="PILOT")` instanciation | `test_ce2_refuses_pilot_mode_at_init` |
| **CE3** | `connect()` quand TWS port fermé (refused) | `test_ce3_connect_refused_after_retries_raises` |
| **CE4** | `connect()` réussit au 2e essai après backoff | `test_ce4_reconnect_succeeds_after_one_retry` |
| **CE5** | `place_order` quand IB renvoie REJECTED (insufficient buying power, invalid contract, etc.) | `test_ce5_place_order_rejected_returns_result_with_reason` |
| **CE6** | `place_order` mid-call disconnect : reconnect + replay | `test_ce6_place_order_replays_on_drop` |
| **CE7** | `cancel_order` sur ordre déjà fillé | `test_ce7_cancel_already_filled_returns_false` |
| **CE8** | `get_positions` retour vide (account neuf) | `test_ce8_no_positions_returns_empty_tuple` |

---

## 7. Tests attendus

### 7.1 Fichiers tests

```
tests/broker/test_ib_paper.py                    (~250-350 lignes, ~20-25 tests)
tests/broker/_factories.py                       (~80-120 lignes — MockIB + builders)
```

### 7.2 Catégories tests

**`TestIBPaperConfig`** (3-4 tests) :
- `test_defaults_match_yaml_template`
- `test_invalid_port_raises` (négatif, >65535) — note : si pas de
  validation Pydantic, peut être skip Round 3.
- `test_load_from_yaml_roundtrip` (si helper `load_config` fourni).

**`TestIBPaperClientInit`** (4-5 tests) :
- `test_init_paper_mode_accepted`
- `test_ce1_refuses_live_mode_at_init`
- `test_ce2_refuses_pilot_mode_at_init`
- `test_init_with_custom_ib_factory_injection`

**`TestConnect`** (4-5 tests) :
- `test_connect_success_first_attempt`
- `test_ce3_connect_refused_after_retries_raises`
- `test_ce4_reconnect_succeeds_after_one_retry`
- `test_connect_logs_mode_paper_trading`
- `test_connect_idempotent_if_already_connected` (IB-Q8)

**`TestDisconnect`** (2 tests) :
- `test_disconnect_idempotent`
- `test_disconnect_when_never_connected_no_raise`

**`TestPlaceOrder`** (4-5 tests) :
- `test_place_order_submitted_returns_result`
- `test_ce5_place_order_rejected_returns_result_with_reason`
- `test_ce6_place_order_replays_on_drop`
- `test_place_order_passes_client_order_id_to_ib`
- `test_place_order_logs_outcome`

**`TestCancelOrder`** (2-3 tests) :
- `test_cancel_pending_returns_true`
- `test_ce7_cancel_already_filled_returns_false`
- `test_cancel_logs_outcome`

**`TestGetters`** (4 tests) :
- `test_get_positions_returns_snapshots`
- `test_ce8_no_positions_returns_empty_tuple`
- `test_get_open_orders_returns_placement_results`
- `test_get_account_summary_returns_filled_dataclass`

**`TestContextManager`** (1 test) :
- `test_with_block_connects_and_disconnects`

### 7.3 Coverage cible

≥ 90 %. Plateau Bucket D acceptable sur :
- Branches « IB raises unknown exception during async event » — défensif
  network layer, hard to drive in mocks.
- `# pragma: no cover` autorisé sur `except Exception` génériques au
  dernier niveau du connect retry (filet de sécurité).

---

## 8. Conventions Phase 4 (engagements héritées Phase 3b + ajustements)

- **#1 symbolique** : factories `tests/broker/_factories.py` pour MockIB
  + Contract/Order builders. Pas de tickers/dates inventés hors AAPL/MSFT
  exemples Phase 3a.
- **#2 anti-monotonicité** : statuts `SUBMITTED` / `PENDING_SUBMIT` /
  `REJECTED` exercés ; reconnect attempts 1/2/3 exercés.
- **#3 types exhaustifs** : `Literal["SUBMITTED", "PENDING_SUBMIT", "REJECTED"]`
  exhaustif. `Optional[float]` pour `avg_fill_price`.
- **#4 cohérence interne brief** : relue avant rédaction.
- **#4-bis cohérence brief↔code** :
  - **GREP impératif Round 2** :
    - `ib_insync` package version sur PyPI ≥ 0.9.86.
    - Signatures `ib_insync.IB.connect(host, port, clientId, timeout)`,
      `placeOrder(contract, order)`, `cancelOrder(order)`.
    - `Contract` / `Order` / `Stock` / `LimitOrder` import paths.
    - `utils/logging.py` API actuelle (DEC-006) — réutiliser le logger
      configuré.
- **#6 coverage report par fichier au handoff** : 1 fichier livré, 1
  coverage % rapporté + branches missing si Bucket D.
- **GF-2 nouveau (Phase 4 trigger initial)** : kill switch refusal au
  démarrage si mode != PAPER_TRADING. Documenté + testé CE1/CE2.
- **GF-7** : confirmer architecture opérationnelle.
- **GF-8** : `git status --short` clean obligatoire avant ACCEPTANCE
  READY claim.

---

## 9. Interdits stricts

- ❌ Modifier `src/trader_bot/strategy/*.py` (verrouillés Phase 3a +
  audits N+3).
- ❌ Modifier `src/trader_bot/backtest/*.py` (verrouillés DEC-012/013).
- ❌ Modifier `src/trader_bot/reporting/*.py` (verrouillés DEC-014/015).
- ❌ Modifier `src/trader_bot/data/*.py` / `utils/*.py`.
- ❌ Modifier `configs/strategy_shl_us_v1.1.yaml`.
- ❌ Connexion **live** account IB (uniquement paper — CLAUDE.md).
- ❌ Stocker des credentials IBKR dans le code ou les configs versionnées.
- ❌ Inventer fixtures hors factories tests/broker/_factories.py.
- ❌ Appels IBKR réels dans la suite pytest (uniquement mocks).
- ❌ Utiliser `--cov=src/trader_bot/...` (DEC-001).
- ❌ Utiliser `×` U+00D7 (DEC-003).
- ❌ I001 import order (DEC-004).
- ❌ `git push` sans validation Jean-Yves (GF-1, charte §4.3).
- ❌ Modifier `pyproject.toml [project.dependencies]` autrement que pour
  ajouter `ib_insync>=0.9.86` (cohérent R3-D2 pattern Phase 3b module 14).

---

## 10. Pre-flight Round 2 (avant écriture code)

Trader doit en Round 2 :

1. Confirmer HEAD = `<commit ce brief>`.
2. **Grep #4-bis impératif** sur :
   - `pip show ib_insync` ou `pypi.org/project/ib-insync` pour version
     latest stable. Confirmer `>=0.9.86` est récente et maintenue.
   - Signatures `ib_insync.IB.connect`, `placeOrder`, `cancelOrder`,
     `positions`, `openOrders`, `accountSummary` (lecture source GitHub
     ou docstrings ib_insync).
   - Présence `Contract` / `Order` / `Stock` / `LimitOrder` /
     `StopOrder` / `MarketOrder` dans `ib_insync` namespace.
   - `pyproject.toml` actuelle (cohérent post-DEC-015 : jinja2 + plotly
     + weasyprint ajoutées Round 3 module 14).
3. Répondre aux 10 IB-Q1..10 avec accept / contre-proposition / RFC.
4. Estimer effort (S/M/L + heures).
5. Signaler tout écart design v1.0 ↔ réalité.

### Format Round 2 attendu

```
=== Round 2 — Pre-code review brief_broker_ib_paper_v1_0.md ===

§1 HEAD pré-code : <hash>
§2 Pre-flight grep #4-bis :
   - ib_insync version PyPI latest : <X.Y.Z>
   - IB.connect signature : <vérifié>
   - placeOrder/cancelOrder/positions/openOrders/accountSummary : <vérifié>
   - Contract/Order/Stock/LimitOrder/StopOrder import paths : <vérifié>
   - pyproject.toml post-DEC-015 état : <jinja2+plotly+weasyprint OK, ib_insync à ajouter>
§3 Réponses IB-Q1..10 : <agree / contre-prop / RFC>
§4 API à étendre : <liste>
§5 Effort estimé : <S/M/L + heures>
§6 Écarts design↔réalité : <0 ou liste>
§7 Verdict : READY / BLOQUÉ / RFC
```

---

## 11. Livrable Round 3

### Code

- `src/trader_bot/broker/__init__.py` (re-exports, ~30 lignes).
- `src/trader_bot/broker/ib_paper.py` (~350-450 lignes).
- `configs/broker_ib_paper.yaml` (~25 lignes).

### Tests

- `tests/broker/_factories.py` (~80-120 lignes — MockIB stateful + builders).
- `tests/broker/test_ib_paper.py` (~250-350 lignes, ~20-25 tests).
- Coverage ≥ 90 % (plateau Bucket D acceptable sur except generic
  reconnect dernier niveau).

### `pyproject.toml`

- Ajouter `ib_insync>=0.9.86` dans `[project.dependencies]`.

### Bridge

Append `bridge/inbox-strategist.md` avec verdict Round 3 + métriques
coverage par fichier + signaler tout écart.

### Commits (4-5 séparés, granularité review)

```
build(broker): add ib_insync dep
feat(broker): add IBPaperConfig + dataclasses (IBPlacementResult, IBPositionSnapshot, IBAccountSummary)
feat(broker): implement IBPaperClient (connect/disconnect/place_order/cancel_order/getters)
test(broker): cover MockIB factory + IBPaperClient lifecycle + CE1-CE8
config: add broker_ib_paper.yaml template
trader: report module 15 ib_paper ACCEPTANCE READY
```

---

## 12. Effort estimé

**M (medium, 10-14h)** :
- Dataclasses + Protocol IBLike + Config : 1-2h
- IBPaperClient implementation : 4-6h (connect retry logic + place_order
  replay-on-drop + getters mapping ib_insync types → dataclasses)
- MockIB factory + builders : 2-3h
- Tests CE1-CE8 + 20-25 tests : 3-4h
- yaml config + pyproject deps + ruff/typecheck cleanup : 0.5-1h

Cohérent plan Phase 4 §3.

---

## 13. Note méta — module 15 = premier module Phase 4

Module 15 livraison + DEC-016 acceptance → **GO module 18 brief**
(state persistence SQLite, avant module 16 orders pour des raisons de
contrat — cf. plan Phase 4 §4).

Path critique Phase 4 restant après ce brief :
1. Round 2 Trader (pre-code review) → Strategist v1.1 lock si besoin
2. Round 3 Trader (implémentation)
3. DEC-016 Strategist (acceptance module 15)
4. Brief module 18 state persistence
5. ... modules 16/17/19/20 ...
6. Mini-handoff Phase 4 close
7. Tag `v1.1.0-phase-4-paper-trader`
8. GO Phase 5 (kill switches + alertes + dashboard FastAPI)

---

*Brief implémentation module 15 (`broker/ib_paper.py`) v1.0 rédigé par
Claude Strategist le 11 mai 2026. **Premier brief implémentation Phase 4.**
Discipline non-overlap : Trader Round 2 pre-code review puis Strategist
lock v1.1 si besoin puis Round 3 implémentation. Pattern Phase 3b
modules 12-14 reproduit (3 cycles successifs sans dérive).*
