# Brief implémentation — `safety/kill_switches.py` (v1.0)

**Module** : 21 — Kill switches automated (premier module Phase 5)
**Phase** : 5 — Safety + Dashboard FastAPI (mai-juin 2026)
**Source spec** : `docs/phase_5_plan.md` §3 + CLAUDE.md macro calendar table + DEC-017 `KillSwitchTrigger` type existant
**Tests cibles** : `tests/safety/test_kill_switches.py`
**Coverage cible** : ≥ 95 % (pattern Phase 4 façade I/O confirmé DEC-016/017/019)
**Dépendances code** :
- `state/persistence.py` (DEC-017) — `PersistenceStore`, `KillSwitchTrigger` type, `TradeStateSnapshot`, `EventRecord`
- `data/calendars.py` (Phase 1) — `MacroFreshnessReport` (single source of truth — CLAUDE.md)
- `broker/ib_paper.py` (DEC-016) — `IBPaperClient` (pour disconnect detection check)
- `utils/logging.py` (DEC-006) — `logger`

**Pas de dépendance sur** : `pipeline/*`, `scheduler/*`, `reporting/*` (consommateurs sont module 22 alerts + module 23 dashboard + pipeline/live.py existant).

**Auteurs spec** : Claude Strategist + Jean-Yves
**Date Round 1** : 2026-05-13 (post-tag `v1.1.1-phase-4bis-paper-trading-ready`, post-GO Jean-Yves Option E)
**HEAD agent attendu** : `<commit ce brief>` ou plus récent

---

## 1. Objectif

Implémenter la **couche kill switches automated** Phase 5 : évaluation
périodique de conditions critiques + production de `KillSwitchTrigger`
events (DEC-017 type existant) consommés par les modules 22 alerts +
23 dashboard + `pipeline/live.py` (DEC-020 — déjà wired indirectement
via `events_ledger`).

**Contrats fondamentaux** :

1. **Mode-aware behavior** (cohérent CLAUDE.md macro calendar table) :
   - `PAPER_TRADING` mode → **WARN log only** + `KillSwitchTrigger`
     persisted (severity selon trigger) **mais pas de stop pipeline
     déclenché**.
   - `PILOT` / `AUTONOMOUS` mode → **HIGH/CRITICAL alert** + trigger
     stop pipeline live (via flag boolean in-memory consumé par
     `LivePipeline.run_daily_cycle` au prochain cycle).
   - `BACKTEST` mode → kill switches **désactivés** (les triggers ne
     sont jamais évalués en backtest).
2. **Single source of truth `MacroFreshnessReport`** (CLAUDE.md
   invariant architectural) — kill_switches consume ce report produit
   top-level par pipeline/live.py (DEC-020), **ne le recalcule pas**.
3. **Stateless fonctions** (cohérent pattern modules 16/18/Phase 4-bis).
4. **Multiple triggers évalués en séquence**, retournent une liste de
   `KillSwitchTrigger` (peut être vide si aucun déclenché).
5. **Idempotence** : `trigger_id` stable (`UUID4` généré côté caller
   ou `hash(switch_name + triggered_at + run_id)`). Réévaluation au
   prochain cycle est OK — l'event est ré-émis si la condition reste
   vraie (mais le caller filtre les doublons via timestamp).
6. **Pas de side effects** côté kill_switches v1.0 : la fonction
   évalue + retourne `KillSwitchTrigger`. Le caller (pipeline/live.py
   ou scheduler/jobs.py) persiste via `PersistenceStore.record_kill_trigger`
   + route vers module 22 alerts.

---

## 2. Décisions verrouillées (rappel design Phase 5)

| ID | Décision | Source |
|---|---|---|
| **PH5-D1** | Mode-aware behavior (PAPER WARN / PILOT HIGH+stop / BACKTEST disabled) | CLAUDE.md macro calendar table |
| **PH5-D2** | Single source of truth `MacroFreshnessReport` consume (PAS recalcul) | CLAUDE.md invariant architectural |
| **PH5-D3** | Stateless fonctions (pas de classe avec état) | Cohérent modules 16/18/Phase 4-bis |
| **PH5-D4** | Multiple triggers évalués en séquence | Plan Phase 5 §3 |
| **PH5-D5** | Pas de side effects (caller persiste + route) | Cohérent module 22 séparation |
| **PH5-D6** | KillSwitchTrigger DEC-017 type existant (severity WARN/HIGH/CRITICAL) | Module 18 |

---

## 3. API publique

### 3.1 `safety/__init__.py`

```python
"""Safety layer — Phase 5 modules 21 + 22.

Module 21 : kill switches automated.
Module 22 (next) : alerts routing (Email/Slack/Telegram).
"""

from trader_bot.safety.kill_switches import (
    KillSwitchEvaluator,
    KillSwitchConfig,
    SwitchName,
    evaluate_kill_switches,
)

__all__ = [
    "KillSwitchEvaluator",
    "KillSwitchConfig",
    "SwitchName",
    "evaluate_kill_switches",
]
```

### 3.2 `safety/kill_switches.py`

```python
SwitchName = Literal[
    "MACRO_STALE",                 # MacroFreshnessReport STALE/MISSING
    "MACRO_EXPIRING_SOON",         # MacroFreshnessReport EXPIRING_SOON + expires_at_imminent
    "DAILY_LOSS_LIMIT",            # cumul pnl_eur du jour < -daily_loss_limit_eur
    "MAX_CONSECUTIVE_LOSSES",      # N trades consécutifs avec pnl_r < 0
    "IB_DISCONNECTED",             # IBPaperClient.is_connected() False depuis > N secondes
    "EARNINGS_FAIL_CLOSED",        # earnings_lookup retourne None pour > X tickers actifs
]


@dataclass(frozen=True, slots=True)
class KillSwitchConfig:
    """Thresholds for each kill switch. Loaded from YAML."""

    # MACRO_STALE — pas de seuil (binaire on/off selon MacroFreshnessReport)
    enabled_macro_stale: bool = True

    # MACRO_EXPIRING_SOON
    enabled_macro_expiring_soon: bool = True

    # DAILY_LOSS_LIMIT
    enabled_daily_loss_limit: bool = True
    daily_loss_limit_eur: float = 500.0     # PH5-Q1 (default 5% of 10k EUR)

    # MAX_CONSECUTIVE_LOSSES
    enabled_max_consecutive_losses: bool = True
    max_consecutive_losses: int = 5         # PH5-Q2

    # IB_DISCONNECTED
    enabled_ib_disconnected: bool = True
    ib_disconnected_threshold_s: float = 300.0   # PH5-Q3 (5 min)

    # EARNINGS_FAIL_CLOSED
    enabled_earnings_fail_closed: bool = True
    earnings_missing_tickers_threshold: int = 3   # >N actifs sans earnings → trigger

    @classmethod
    def from_yaml(cls, path: Path) -> KillSwitchConfig: ...


@dataclass(frozen=True, slots=True)
class KillSwitchEvaluator:
    """Stateless evaluator. Hold config + mode but no mutable state.

    Mode safety per PH5-D1:
    - PAPER_TRADING: evaluators return KillSwitchTrigger but mark
      severity=WARN (no actual stop).
    - PILOT / AUTONOMOUS: severity HIGH/CRITICAL + caller must stop
      pipeline.
    - BACKTEST: evaluators bypass entirely (return ()).
    """

    config: KillSwitchConfig
    operating_mode: Literal["PAPER_TRADING", "BACKTEST", "PILOT", "AUTONOMOUS"]


def evaluate_kill_switches(
    evaluator: KillSwitchEvaluator,
    *,
    macro_report: MacroFreshnessReport,
    active_trades: tuple[TradeStateSnapshot, ...],
    daily_pnl_eur: float,
    consecutive_losses: int,
    ib_client_connected: bool,
    ib_disconnected_since: datetime | None,
    earnings_missing_count: int,
    now: datetime,
    run_id: str | None = None,
) -> tuple[KillSwitchTrigger, ...]:
    """Run all enabled kill switches against current state. Returns
    tuple of triggers (empty if none fired).

    Per Phase 5 module 21 contract. Mode-aware (PAPER WARN / PILOT
    HIGH / BACKTEST bypass).

    Args:
        evaluator: Config + mode.
        macro_report: Single source of truth (CLAUDE.md invariant).
        active_trades: From persistence.get_active_trades() (caller
            pre-fetched).
        daily_pnl_eur: Sum of today's exit pnl_eur (caller computed
            from events_ledger or live tracking).
        consecutive_losses: Caller-tracked count.
        ib_client_connected: Current connection state.
        ib_disconnected_since: Timestamp of last disconnect (None if
            connected).
        earnings_missing_count: Tickers actifs sans earnings data.
        now: Current UTC datetime (injectable for tests).
        run_id: Current pipeline run_id (optional, for trigger payload).

    Returns:
        Tuple of KillSwitchTrigger (frozen dataclass DEC-017). Empty
        if no switch fires. Severity set per mode (WARN paper / HIGH
        pilot / etc.). caller persists via
        ``PersistenceStore.record_kill_trigger`` and routes to alerts
        module 22.
    """
```

### 3.3 Helpers privés

```python
def _eval_macro_stale(
    cfg: KillSwitchConfig, mode: str, macro: MacroFreshnessReport, now: datetime,
) -> KillSwitchTrigger | None: ...

def _eval_macro_expiring_soon(
    cfg: KillSwitchConfig, mode: str, macro: MacroFreshnessReport, now: datetime,
) -> KillSwitchTrigger | None: ...

def _eval_daily_loss_limit(
    cfg: KillSwitchConfig, mode: str, pnl: float, now: datetime, run_id: str | None,
) -> KillSwitchTrigger | None: ...

def _eval_max_consecutive_losses(
    cfg: KillSwitchConfig, mode: str, count: int, now: datetime, run_id: str | None,
) -> KillSwitchTrigger | None: ...

def _eval_ib_disconnected(
    cfg: KillSwitchConfig, mode: str, connected: bool,
    since: datetime | None, now: datetime, run_id: str | None,
) -> KillSwitchTrigger | None: ...

def _eval_earnings_fail_closed(
    cfg: KillSwitchConfig, mode: str, missing_count: int, now: datetime, run_id: str | None,
) -> KillSwitchTrigger | None: ...

def _severity_for_mode(
    mode: str, base_severity: Literal["WARN", "HIGH", "CRITICAL"],
) -> Literal["WARN", "HIGH", "CRITICAL"]:
    """Map base severity to mode-adjusted: PAPER tone-down to WARN,
    PILOT keep base, BACKTEST should never reach here (caller bypasses)."""
```

---

## 4. Localisation fichiers

### 4.1 Fichiers créés

```
src/trader_bot/safety/__init__.py                (NEW, ~30 lignes re-exports)
src/trader_bot/safety/kill_switches.py           (NEW, ~300-400 lignes)
configs/kill_switches.yaml                       (NEW, ~25 lignes — thresholds)
tests/safety/__init__.py                         (NEW, 0 lignes)
tests/safety/_factories.py                       (NEW, ~60-100 lignes — KillSwitchEvaluator + state builders)
tests/safety/test_kill_switches.py               (NEW, ~350-450 lignes, ~25-30 tests)
```

### 4.2 Fichiers modifiés

```
pyproject.toml                                   (aucune nouvelle dep — sqlite/yaml/dataclasses stdlib + DEC-017 types)
```

### 4.3 `configs/kill_switches.yaml` (template)

```yaml
# Phase 5 module 21 kill switches thresholds.
# Override defaults per environment. Loaded via KillSwitchConfig.from_yaml().

macro:
  enabled_macro_stale: true
  enabled_macro_expiring_soon: true

financial:
  enabled_daily_loss_limit: true
  daily_loss_limit_eur: 500.0      # 5% of 10k EUR initial capital

  enabled_max_consecutive_losses: true
  max_consecutive_losses: 5

operational:
  enabled_ib_disconnected: true
  ib_disconnected_threshold_s: 300.0   # 5 min

  enabled_earnings_fail_closed: true
  earnings_missing_tickers_threshold: 3
```

---

## 5. Open questions Round 1 (KS-Q1..10)

### KS-Q1 — `daily_loss_limit_eur` default value

**Question** : 500 EUR (5 % de 10k) ou autre ?

**Reco Strategist** : **500 EUR** (5 % du capital initial 10k). Override
YAML per environnement. Strict cap quotidien — empêche cascade losses.

### KS-Q2 — `max_consecutive_losses` default

**Question** : 5 trades consécutifs perdants ou autre ?

**Reco Strategist** : **5**. Plus que 5 perdants d'affilée = problème
systémique (regime change / signal cassé). Réajustable post-paper trading
observation.

### KS-Q3 — `ib_disconnected_threshold_s` default

**Question** : 300s (5 min) ?

**Reco Strategist** : **300s**. IB peut avoir des courts disconnects
< 1 min réguliers (TWS restart, network blip). 5 min = vraie panne.
Trigger en PAPER = WARN log, en PILOT = HIGH alert + pause cycle.

### KS-Q4 — `earnings_missing_tickers_threshold`

**Question** : Combien de tickers actifs sans earnings avant kill ?

**Reco Strategist** : **3**. Quelques tickers manquants OK (delisted,
new IPO). >3 actifs = problème data layer. Trigger HIGH.

### KS-Q5 — Severity mapping mode-aware

**Question** : `MACRO_STALE` PAPER = WARN, PILOT = HIGH ou CRITICAL ?

**Reco Strategist** :
- MACRO_STALE : PAPER = WARN, PILOT = **CRITICAL** (CLAUDE.md macro
  calendar table dit "KILL switch au démarrage" PILOT).
- MACRO_EXPIRING_SOON : PAPER = WARN, PILOT = **HIGH** (not yet critical).
- DAILY_LOSS_LIMIT : PAPER = WARN, PILOT = **CRITICAL** (hard cap).
- MAX_CONSECUTIVE_LOSSES : PAPER = WARN, PILOT = **HIGH** (alert but
  human can review before pause).
- IB_DISCONNECTED : PAPER = WARN, PILOT = **HIGH** (auto-reconnect IB
  client gère < 5 min).
- EARNINGS_FAIL_CLOSED : PAPER = WARN, PILOT = **HIGH**.

### KS-Q6 — `trigger_id` génération

**Question** : caller-side UUID4 ou helper module 21 ?

**Reco Strategist** : **caller-side** (cohérent ST-Q7 module 18 lock —
PersistenceStore accepte UUID en arg, ne génère pas). Module 21 retourne
`KillSwitchTrigger` avec `trigger_id` à `""` placeholder ; caller
remplace avant persist. OU mieux, signature évaluator accepte un
`trigger_id_factory: Callable[[], str]` injecté.

**Décision** : `trigger_id_factory` kwarg injecté avec default
`lambda: str(uuid.uuid4())`. Tests injectent factory déterministe.

### KS-Q7 — `KillSwitchTrigger.resolved_at` initial

**Question** : `resolved_at=None` à la création (DEC-017 type) ?

**Reco Strategist** : **OUI**. Resolution se fait via
`PersistenceStore.resolve_kill_trigger` (DEC-017 API) explicitement
par caller / opérateur Jean-Yves via dashboard plus tard.

### KS-Q8 — Ordre évaluation switches

**Question** : ordre déterministe ou config-driven ?

**Reco Strategist** : **déterministe hardcoded** v1.0 (cohérent
SwitchName Literal order) : macro_stale → macro_expiring_soon →
daily_loss → max_consecutive_losses → ib_disconnected → earnings.
Si plusieurs déclenchent, **tous** sont retournés (caller décide
priorité routing alerts). Pas de short-circuit.

### KS-Q9 — Désactivation switches individuelle

**Question** : flags `enabled_*` par switch dans config — utile ?

**Reco Strategist** : **OUI**. Permet Jean-Yves de désactiver un switch
ad-hoc (e.g. `enabled_earnings_fail_closed: false` temporairement
pendant un audit data). Tests vérifient désactivation. Default
`true` pour tous v1.0.

### KS-Q10 — Tests : MockMacroReport ou fixtures réelles ?

**Question** : tests utilisent MockMacroReport (frozen=True dataclass
already) ou fixtures YAML réelles ?

**Reco Strategist** : **MockMacroReport via factories**
`tests/safety/_factories.py` (cohérent pattern Phase 3b/4 factories).
1-2 tests integration avec `configs/macro_calendar.yaml` réel pour
valider chargement YAML.

---

## 6. Cas extrêmes (KS1-KS8) → mapping tests

| ID | Cas | Test attendu |
|---|---|---|
| **KS1** | Mode BACKTEST | `test_ks1_backtest_mode_returns_empty_no_evaluation` |
| **KS2** | Tous switches désactivés (config flags=False) | `test_ks2_all_disabled_returns_empty` |
| **KS3** | Macro STALE en mode PAPER | `test_ks3_macro_stale_paper_returns_warn_trigger` |
| **KS4** | Macro STALE en mode PILOT | `test_ks4_macro_stale_pilot_returns_critical_trigger` |
| **KS5** | Daily loss > limit | `test_ks5_daily_loss_exceeds_limit_triggers` |
| **KS6** | 6 consecutive losses (> 5 default) | `test_ks6_consecutive_losses_threshold_triggers` |
| **KS7** | IB disconnected since > 5 min | `test_ks7_ib_disconnected_long_triggers` |
| **KS8** | Multiple switches firing simultanés | `test_ks8_multiple_triggers_returns_all` |

---

## 7. Tests attendus

### 7.1 Fichiers

```
tests/safety/_factories.py             (~60-100 lignes — KillSwitchEvaluator + MacroFreshnessReport builders)
tests/safety/test_kill_switches.py     (~350-450 lignes, ~25-30 tests)
```

### 7.2 Catégories

- **TestKillSwitchConfig** (3-4 tests) : defaults, from_yaml.
- **TestModeAware** (KS1-KS2 + 3-4 tests) : BACKTEST bypass, all disabled,
  severity mode mapping.
- **TestMacroStaleSwitch** (KS3+KS4 + 2 tests) : PAPER WARN, PILOT
  CRITICAL, MISSING also triggers.
- **TestMacroExpiringSoonSwitch** (2-3 tests) : `expires_at_imminent`
  trigger.
- **TestDailyLossLimit** (KS5 + 2 tests) : exceeds limit, exact cap,
  positive pnl no-trigger.
- **TestMaxConsecutiveLosses** (KS6 + 2 tests) : exceeds, at-limit,
  reset after win.
- **TestIBDisconnected** (KS7 + 2 tests) : long disconnect, short OK,
  re-connect resets.
- **TestEarningsFailClosed** (2 tests) : threshold reached, OK count.
- **TestMultipleSwitches** (KS8 + 1 test) : all fire, deterministic
  order.

### 7.3 Coverage cible

≥ **95 %** combined `safety/*`. Plateau Bucket D acceptable sur :
- `_severity_for_mode` branches AUTONOMOUS / BACKTEST défensives.
- `from_yaml` IO error handling.

---

## 8. Conventions Phase 5 (héritées)

- **#1 symbolique** : factories `tests/safety/_factories.py`.
- **#2 anti-monotonicité** : 6 SwitchName exercés, 3 severity WARN/HIGH/
  CRITICAL exercées, 4 operating_mode (PAPER/BACKTEST/PILOT/AUTONOMOUS)
  exercés.
- **#3 types exhaustifs** : `SwitchName` Literal 6 valeurs, `OperatingMode`
  Literal 4 valeurs, frozen+slots dataclasses partout.
- **#4-bis cohérence brief↔code** :
  - GREP impératif Round 2 :
    - `KillSwitchTrigger` 6 fields DEC-017 (`state/persistence.py:328+`).
    - `MacroFreshnessReport` fields + `must_block_in_pilot` property
      (`data/calendars.py:100-117`).
    - `TradeStateSnapshot` fields (DEC-017).
- **#6 coverage report par fichier au handoff**.
- **GF-2 héritage** (sera consommé par caller qui instancie en mode
  PAPER/PILOT).
- **GF-7 + GF-8**.

---

## 9. Interdits stricts

- ❌ Modifier `src/trader_bot/strategy/*` / `backtest/*` / `reporting/*`
  / `data/*` / `utils/*` / `broker/*` / `state/*` / `scheduler/*` /
  `pipeline/*` (tous verrouillés DEC-001 → DEC-021).
- ❌ Recalculer `MacroFreshnessReport` (single source of truth — caller
  injecte).
- ❌ Side effects côté kill_switches (pas de DB write, pas d'alert
  envoi — caller persiste + route).
- ❌ Bypass mode safety (BACKTEST doit retourner `()` sans évaluation).
- ❌ Stocker credentials.
- ❌ Aucune nouvelle dep Python.
- ❌ `git push` sans validation Jean-Yves (GF-1).

---

## 10. Pre-flight Round 2 (avant écriture code)

Trader doit en Round 2 :

1. Confirmer HEAD = `<commit ce brief>`.
2. **Grep #4-bis impératif** sur :
   - `KillSwitchTrigger` 6 fields DEC-017 (`state/persistence.py`).
   - `MacroFreshnessReport` fields + `must_block_in_pilot` property +
     `expires_at_imminent` (`data/calendars.py:100-117`).
   - `TradeStateSnapshot.pnl_r` field (pour MAX_CONSECUTIVE_LOSSES
     calc côté caller).
   - `OperatingMode` Literal 4 valeurs cohérent modules 15/17/18/19/20.
3. Répondre aux 10 KS-Q1..10 avec accept / contre-prop / RFC.
4. Estimer effort.
5. Signaler tout écart design v1.0 ↔ réalité.

### Format Round 2 attendu

```
=== Round 2 — Pre-code review brief_kill_switches_v1_0.md ===

§1 HEAD pré-code : <hash>
§2 Pre-flight grep #4-bis :
   - KillSwitchTrigger 6 fields DEC-017 : <vérifié>
   - MacroFreshnessReport fields + properties : <vérifié>
   - TradeStateSnapshot.pnl_r : <vérifié>
   - OperatingMode Literal 4 valeurs cohérence : <vérifié>
§3 Réponses KS-Q1..10 : <agree / contre-prop / RFC>
§4 API à étendre : <liste>
§5 Effort estimé : <S/M/L + heures>
§6 Écarts design↔réalité : <0 ou liste>
§7 Verdict : READY / BLOQUÉ / RFC
```

---

## 11. Livrable Round 3

### Code

- `src/trader_bot/safety/__init__.py` (~30 lignes).
- `src/trader_bot/safety/kill_switches.py` (~300-400 lignes).
- `configs/kill_switches.yaml` (~25 lignes).

### Tests

- `tests/safety/__init__.py` (0 lignes).
- `tests/safety/_factories.py` (~60-100 lignes).
- `tests/safety/test_kill_switches.py` (~350-450 lignes, ~25-30 tests).
- Coverage ≥ 95 % combined.

### Bridge

Append `bridge/inbox-strategist.md` avec verdict + coverage par fichier.

### Commits (4-5 séparés)

```
config: add kill_switches.yaml template
feat(safety): add SwitchName + KillSwitchConfig + KillSwitchEvaluator dataclasses
feat(safety): implement evaluate_kill_switches + 6 helpers
test(safety): cover KS1-KS8 + 25-30 tests + factories
trader: report module 21 kill_switches ACCEPTANCE READY
```

---

## 12. Effort estimé

**M (medium, 8-12h)** :
- Dataclasses + Config + SwitchName Literal + KillSwitchEvaluator : 1-2h
- 6 helpers privés évaluateurs : 3-4h
- `evaluate_kill_switches` orchestration : 1h
- Factories MockEvaluator + state builders : 1h
- Tests KS1-KS8 + 25-30 tests : 2-3h
- YAML + ruff + handoff : 0.5h

Cohérent module 17 scheduler (~3h) + module 18 (~3.5h) — pattern Phase
4 rodé peut converger plus vite si Trader trouve le pattern naturel.

---

## 13. Note méta — Module 21 = premier module Phase 5

Module 21 livraison + DEC-022 acceptance → GO module 22 (`safety/
alerts.py`) brief Round 1.

Path critique Phase 5 :

1. ⏳ Module 21 safety/kill_switches.py (**CE BRIEF**)
2. Module 22 safety/alerts.py (routage Email/Slack/Telegram)
3. Module 23 dashboard/app.py (FastAPI setup)
4. Module 24 dashboard/endpoints/audit.py (read-only API)
5. Module 25 dashboard/endpoints/web.py + templates (UI live)
6. Module 26 dashboard/main.py (CLI entry)
7. (Optionnel) Module 20 reporting/daily_summary.py
8. Mini-handoff Phase 5 close + tag `v1.2.0-phase-5-safety-dashboard`
9. **GO paper trading effectif 6-8 semaines** (août-septembre 2026)

---

*Brief implémentation module 21 (`safety/kill_switches.py`) v1.0
rédigé par Claude Strategist le 13 mai 2026. **Premier brief
implémentation Phase 5.** Discipline non-overlap : Trader Round 2
pre-code review puis Strategist lock v1.1 si besoin puis Round 3
implémentation. Pattern Phase 3b/4/4bis reproduit (35 cycles
bidirectionnels validés empiriquement).*
