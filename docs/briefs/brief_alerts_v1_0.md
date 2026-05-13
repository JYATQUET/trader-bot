# Brief implémentation — `safety/alerts.py` (v1.0)

**Module** : 22 — Alerts routing (2ème module Phase 5)
**Phase** : 5 — Safety + Dashboard FastAPI
**Source spec** : `docs/phase_5_plan.md` §3 module 22 + DEC-022 KillSwitchTrigger consumer
**Tests cibles** : `tests/safety/test_alerts.py`
**Coverage cible** : ≥ 95 % (pattern Phase 5 façade I/O — DEC-022 100 %)
**Dépendances code** :
- `safety/kill_switches.py` (DEC-022) — `KillSwitchTrigger` consumed
- `state/persistence.py` (DEC-017) — `KillSwitchTrigger` type
- `utils/logging.py` (DEC-006) — `logger`
- stdlib : `smtplib`, `email.message`, `urllib.request`, `os`, `dataclasses`, `pathlib`, `typing`

**Pas de dépendance externe** : email via stdlib `smtplib`, Slack/Telegram via `urllib.request` POST webhooks (pas de SDK).

**Auteurs spec** : Claude Strategist + Jean-Yves
**Date Round 1** : 2026-05-13 (post-DEC-022 module 21)
**HEAD agent attendu** : `<commit ce brief>` ou plus récent

---

## 1. Objectif

Implémenter le **routage `KillSwitchTrigger` → channels de notification**
(Email + Slack + Telegram). Stateless fonction qui consume un trigger
(produit par module 21 `evaluate_kill_switches`) + retourne
`AlertOutcome` (dispatch attempts per backend).

**Contrats fondamentaux** :

1. **Stateless function** (cohérent pattern modules 16/18/21/Phase 4-bis).
2. **Backends pluggables** via factory pattern : `EmailBackend`,
   `SlackBackend`, `TelegramBackend`. Caller (pipeline/live.py futur)
   instancie via config + ENV vars.
3. **Credentials via ENV vars uniquement** (PH5-Q5 lock) — JAMAIS
   dans configs versionnés ou code. Variables :
   - `TRADER_BOT_SMTP_HOST`, `TRADER_BOT_SMTP_PORT`, `TRADER_BOT_SMTP_USER`,
     `TRADER_BOT_SMTP_PASSWORD`, `TRADER_BOT_SMTP_FROM`, `TRADER_BOT_SMTP_TO`.
   - `TRADER_BOT_SLACK_WEBHOOK_URL`.
   - `TRADER_BOT_TELEGRAM_BOT_TOKEN`, `TRADER_BOT_TELEGRAM_CHAT_ID`.
4. **Severity → channels routing** (configurable via YAML) :
   - `WARN` → log only (pas d'envoi externe par défaut).
   - `HIGH` → Email.
   - `CRITICAL` → Email + Slack + Telegram (tous backends actifs).
   Override per-switch possible via config.
5. **Tolérance failure** : si un backend échoue (SMTP down, webhook
   404, etc.), log ERROR + `AlertOutcome.failures` append mais **PAS
   de raise** (les autres backends doivent être tentés).
6. **Idempotence** : pas de déduplication v1.0 — chaque trigger envoie
   un message (le caller filtre les triggers répétés via timestamp).
7. **Templates simples** : titre = `[{severity}] {switch_name}`, body
   = `reason` + `triggered_at` + `payload` JSON pretty.
8. **Tests sans envoi réel** : SMTP/HTTP mocked via `monkeypatch` ou
   injection backend factory. Pas de SMTP réel ni webhook réel dans
   pytest.

---

## 2. Décisions verrouillées (rappel)

| ID | Décision | Source |
|---|---|---|
| **PH5-D7** | Backends 3 v1.0 : Email (SMTP stdlib) + Slack (webhook HTTP) + Telegram (webhook HTTP) | PH5-Q4 reco Strategist |
| **PH5-D8** | Credentials ENV vars uniquement (PAS configs versionnés) | PH5-Q5 sec-by-design |
| **PH5-D9** | Stateless function pure + backends pluggables factory | Cohérent modules 16/18/21 |
| **PH5-D10** | Severity → channels mapping default + override config | PH5-Q4 |
| **PH5-D11** | Tolérance backend failure (log ERROR + continue, PAS de raise) | Robustesse alerts |

---

## 3. API publique

### 3.1 `safety/__init__.py` (extension)

```python
from trader_bot.safety.alerts import (
    AlertBackend,
    AlertOutcome,
    AlertChannel,
    AlertsConfig,
    EmailBackend,
    SlackBackend,
    TelegramBackend,
    route_alert,
    build_default_backends,
)

__all__ = [
    # existing DEC-022 ...
    "AlertBackend",
    "AlertOutcome",
    "AlertChannel",
    "AlertsConfig",
    "EmailBackend",
    "SlackBackend",
    "TelegramBackend",
    "route_alert",
    "build_default_backends",
]
```

### 3.2 `safety/alerts.py` — types

```python
AlertChannel = Literal["EMAIL", "SLACK", "TELEGRAM"]


@dataclass(frozen=True, slots=True)
class AlertsConfig:
    """Severity → channels routing config. Loadable from YAML.

    Per PH5-D10. Each severity maps to a tuple of channels.
    WARN default = () (log only).
    HIGH default = ("EMAIL",).
    CRITICAL default = ("EMAIL", "SLACK", "TELEGRAM").
    Override per-switch via per_switch_overrides dict.
    """

    warn_channels: tuple[AlertChannel, ...] = ()
    high_channels: tuple[AlertChannel, ...] = ("EMAIL",)
    critical_channels: tuple[AlertChannel, ...] = ("EMAIL", "SLACK", "TELEGRAM")

    # Override per SwitchName (rare cases — e.g. MACRO_STALE always CRITICAL channels).
    per_switch_overrides: dict[str, tuple[AlertChannel, ...]] = field(default_factory=dict)

    @classmethod
    def from_yaml(cls, path: Path) -> AlertsConfig: ...


@dataclass(frozen=True, slots=True)
class AlertOutcome:
    """Result of route_alert. Records dispatch attempts per backend.

    Attributes:
        trigger_id: From input trigger.
        channels_attempted: Channels tried (subset of config).
        channels_succeeded: Channels with successful send.
        failures: dict {channel: error_msg} for failed ones.
    """

    trigger_id: str
    channels_attempted: tuple[AlertChannel, ...]
    channels_succeeded: tuple[AlertChannel, ...]
    failures: dict[AlertChannel, str]


class AlertBackend(Protocol):
    """Backend interface — implement send() with type AlertChannel."""

    channel: AlertChannel

    def send(
        self,
        *,
        title: str,
        body: str,
        trigger: KillSwitchTrigger,
    ) -> None:
        """Send alert via this backend. Raises on failure."""
        ...
```

### 3.3 Backends concrets

```python
@dataclass(frozen=True, slots=True)
class EmailBackend:
    """SMTP email backend via smtplib stdlib.

    All connection params from ENV vars (PH5-D8):
    - TRADER_BOT_SMTP_HOST (e.g. "smtp.gmail.com")
    - TRADER_BOT_SMTP_PORT (e.g. "587")
    - TRADER_BOT_SMTP_USER, TRADER_BOT_SMTP_PASSWORD
    - TRADER_BOT_SMTP_FROM (sender address)
    - TRADER_BOT_SMTP_TO (recipient — single address v1.0)
    """

    channel: AlertChannel = "EMAIL"

    def send(self, *, title: str, body: str, trigger: KillSwitchTrigger) -> None: ...


@dataclass(frozen=True, slots=True)
class SlackBackend:
    """Slack incoming webhook backend via urllib.request POST.

    ENV: TRADER_BOT_SLACK_WEBHOOK_URL (https://hooks.slack.com/services/...)
    """

    channel: AlertChannel = "SLACK"

    def send(self, *, title: str, body: str, trigger: KillSwitchTrigger) -> None: ...


@dataclass(frozen=True, slots=True)
class TelegramBackend:
    """Telegram bot API webhook backend via urllib.request POST.

    ENV: TRADER_BOT_TELEGRAM_BOT_TOKEN + TRADER_BOT_TELEGRAM_CHAT_ID.
    POST to https://api.telegram.org/bot{token}/sendMessage.
    """

    channel: AlertChannel = "TELEGRAM"

    def send(self, *, title: str, body: str, trigger: KillSwitchTrigger) -> None: ...
```

### 3.4 Fonction publique principale

```python
def route_alert(
    trigger: KillSwitchTrigger,
    *,
    config: AlertsConfig,
    backends: dict[AlertChannel, AlertBackend],
) -> AlertOutcome:
    """Route a kill switch trigger to configured channels.

    Steps:
    1. Determine channels = config.per_switch_overrides.get(trigger.switch_name)
       OR config.{severity}_channels (default mapping).
    2. Build title + body from trigger.
    3. For each channel in determined channels:
       a. Lookup backend in `backends` dict (skip with WARN log if missing).
       b. Try backend.send(...) — catch any Exception, log ERROR + append
          to failures (PH5-D11 tolerance).
    4. Return AlertOutcome with attempted/succeeded/failures.

    Per PH5-D9 stateless + PH5-D11 tolerant.
    """


def build_default_backends() -> dict[AlertChannel, AlertBackend]:
    """Construct default 3 backends from ENV (PH5-D8).

    Returns dict {EMAIL/SLACK/TELEGRAM: backend instance}.
    Backends with missing ENV vars are OMITTED (caller logs WARN).
    """
```

### 3.5 Helpers privés

```python
def _build_title(trigger: KillSwitchTrigger) -> str:
    return f"[{trigger.severity}] {trigger.switch_name}"


def _build_body(trigger: KillSwitchTrigger) -> str:
    """Render reason + triggered_at + JSON payload (pretty)."""


def _get_env(key: str, default: str | None = None) -> str | None: ...


def _http_post_json(url: str, payload: dict, timeout_s: float) -> None:
    """urllib.request POST with explicit timeout. Raises on non-2xx."""
```

---

## 4. Localisation fichiers

### 4.1 Fichiers créés

```
src/trader_bot/safety/alerts.py            (NEW, ~400-500 lignes)
configs/alerts.yaml                        (NEW, ~25 lignes — severity routing only, PAS de credentials)
tests/safety/test_alerts.py                (NEW, ~350-450 lignes, ~25-30 tests)
```

### 4.2 Fichiers modifiés

```
src/trader_bot/safety/__init__.py          (+15 lignes — re-exports)
tests/safety/_factories.py                 (+30-50 lignes — make_alerts_config + mock backends)
```

### 4.3 `.gitignore` (déjà adéquat)

`.env` déjà dans `.gitignore` (vérifié — credentials ne seront jamais commitées).

### 4.4 `configs/alerts.yaml` (template SANS credentials)

```yaml
# Phase 5 module 22 alerts severity → channels routing.
# CREDENTIALS SET VIA ENV VARS — JAMAIS dans ce fichier.

severity_channels:
  warn: []                                # log only by default
  high: ["EMAIL"]
  critical: ["EMAIL", "SLACK", "TELEGRAM"]

per_switch_overrides:
  # Example: MACRO_STALE always escalated to all channels even if WARN mode
  # MACRO_STALE: ["EMAIL", "SLACK", "TELEGRAM"]
  {}
```

---

## 5. Open questions Round 1 (AL-Q1..10)

### AL-Q1 — Severity → channels default mapping

**Question** : valeurs défaut correctes ?

**Reco Strategist** :
- WARN → `()` (log only — pas spam Jean-Yves pour PAPER mode trivial)
- HIGH → `("EMAIL",)` (email asynchrone OK pour HIGH)
- CRITICAL → `("EMAIL", "SLACK", "TELEGRAM")` (tous channels — kill switch
  réel demande attention immédiate)

### AL-Q2 — Email backend : SMTP TLS ou SSL ?

**Question** : `starttls()` (port 587) ou `SMTP_SSL` (port 465) ?

**Reco Strategist** : **`starttls()` port 587** par défaut (Gmail
default). Configurable via ENV `TRADER_BOT_SMTP_PORT`. Si Jean-Yves
utilise un SMTP custom, il peut surcharger.

### AL-Q3 — Slack webhook format

**Question** : payload Slack — simple text ou Block Kit ?

**Reco Strategist** : **simple text** v1.0 (`{"text": "[CRITICAL] MACRO_STALE\n..."}`).
Block Kit ajoute complexité sans bénéfice pour alerts pures. Phase 6+
si Jean-Yves veut dashboards Slack richer.

### AL-Q4 — Telegram bot setup

**Question** : Jean-Yves doit créer un bot via @BotFather ?

**Reco Strategist** : **OUI** — Jean-Yves crée bot Telegram via
@BotFather (instructions doc), récupère `BOT_TOKEN` + identifie son
`CHAT_ID` via `https://api.telegram.org/bot{TOKEN}/getUpdates` puis
ENV vars. Documenté README ou `docs/setup_alerts.md` (Phase 5+
optionnel).

### AL-Q5 — Timeout HTTP

**Question** : timeout webhook Slack/Telegram ?

**Reco Strategist** : **`5.0s`** strict (cohérent CLAUDE.md « tout
appel réseau timeout explicite »). Si webhook hang, on log ERROR
+ skip + autres backends continuent (PH5-D11).

### AL-Q6 — Per-switch overrides

**Question** : utile v1.0 ?

**Reco Strategist** : **OUI mais default `{}`**. Permet à Jean-Yves
de forcer MACRO_STALE → CRITICAL channels même en mode PAPER (où
severity serait WARN). Cohérent CLAUDE.md macro calendar table « HIGH
alert (P5) » en PAPER+ pour `expires_at_imminent`.

### AL-Q7 — Backends manquants ENV

**Question** : si `TRADER_BOT_SLACK_WEBHOOK_URL` non set, `build_default_backends`
retourne dict sans Slack — comportement ?

**Reco Strategist** : **OMIS du dict** + log WARN au build time. Au
moment de `route_alert`, channel manquant = skip + WARN log « no
backend for SLACK ». Pas de crash. Permet Jean-Yves de démarrer avec
seul EMAIL configuré.

### AL-Q8 — Body template

**Question** : format body ?

**Reco Strategist** :
```
[{severity}] {switch_name}

Triggered at: {triggered_at ISO 8601}
Trigger ID: {trigger_id}

Reason: {reason}

Resolution: <pending>
```
+ payload pretty JSON dump si présent dans `trigger.payload_json`
(future field — DEC-017 type a `resolution_note` mais pas payload
dict ; ignorer pour v1.0 si non-applicable).

**Note** : `KillSwitchTrigger` DEC-017 a 7 fields : trigger_id,
triggered_at, switch_name, severity, reason, resolved_at,
resolution_note. Pas de payload dict — Round 2 grep confirmera.

### AL-Q9 — Tests mocking strategy

**Question** : `monkeypatch` smtplib/urllib ou inject mock backends ?

**Reco Strategist** : **inject mock backends** via `route_alert(...,
backends={"EMAIL": MockEmailBackend(...)})`. Plus propre, isole tests.
Tests integration séparés pour `build_default_backends()` qui mock
ENV vars + verify backend instantiation.

### AL-Q10 — Logging levels

**Question** : `route_alert` log INFO chaque succès / WARN chaque skip
/ ERROR chaque failure ?

**Reco Strategist** :
- INFO : `route_alert called for trigger_id={...} severity={...}`
- INFO : succès chaque channel
- WARN : skip channel (no backend / non-configured)
- ERROR : failure backend (avec exception détail)

Tous via `logger.bind(event="alert_*", trigger_id=..., channel=...)`.

---

## 6. Cas extrêmes (AL1-AL8) → mapping tests

| ID | Cas | Test attendu |
|---|---|---|
| **AL1** | Severity WARN avec default channels=() | `test_al1_warn_default_log_only_no_dispatch` |
| **AL2** | HIGH → EMAIL only | `test_al2_high_routes_to_email_only` |
| **AL3** | CRITICAL → 3 backends, tous succès | `test_al3_critical_routes_to_all_success` |
| **AL4** | EMAIL backend raise → continue Slack/Telegram | `test_al4_email_failure_does_not_block_others` |
| **AL5** | Per-switch override force CRITICAL channels en WARN | `test_al5_per_switch_override_applies` |
| **AL6** | Backend manquant dans dict | `test_al6_missing_backend_logs_warn_skip` |
| **AL7** | `build_default_backends` sans ENV | `test_al7_missing_env_omits_backend` |
| **AL8** | Multiple failures cumulés AlertOutcome.failures | `test_al8_multiple_failures_recorded` |

---

## 7. Tests attendus

### 7.1 Fichiers

```
tests/safety/test_alerts.py     (~350-450 lignes, ~25-30 tests)
tests/safety/_factories.py      (+30-50 lignes — make_alerts_config + MockEmailBackend / MockSlackBackend / MockTelegramBackend)
```

### 7.2 Catégories

- **TestAlertsConfig** (3-4 tests) : defaults, from_yaml, per_switch_overrides.
- **TestEmailBackend** (3-4 tests via mock smtplib) : success, SMTP failure raise, ENV missing.
- **TestSlackBackend** (3-4 tests via mock urllib) : success, HTTP 500, ENV missing.
- **TestTelegramBackend** (3-4 tests via mock urllib) : success, HTTP 404, ENV missing.
- **TestRouteAlert** (AL1-AL8 + 5-8 tests) : severity routing, per-switch override, failures continue, missing backend skip.
- **TestBuildDefaultBackends** (3 tests) : all ENV set returns 3, partial ENV omits, no ENV returns empty dict.
- **TestTemplates** (2-3 tests) : title format, body content.

### 7.3 Coverage cible

≥ **95 %** combined. Plateau Bucket D acceptable sur :
- `smtplib.SMTP` exceptions defensive (mocked OK in tests).
- `urllib.request.urlopen` defensive (mocked OK).

---

## 8. Conventions Phase 5 (héritées)

- **#1 symbolique** : factories `tests/safety/_factories.py` extension MockEmail/Slack/Telegram backends.
- **#2 anti-monotonicité** : 3 AlertChannel + 3 severity + 3 backends + success/failure paths.
- **#3 types exhaustifs** : `AlertChannel` Literal 3, frozen+slots dataclasses, Protocol `AlertBackend`.
- **#4-bis cohérence brief↔code** :
  - GREP impératif Round 2 : `KillSwitchTrigger` 7 fields DEC-017 (cohérent module 21 DEC-022). `os.environ` API stdlib. `smtplib.SMTP`/`smtplib.SMTP_SSL` constructors. `urllib.request.urlopen` signature.
- **#6 coverage report par fichier au handoff**.
- **GF-2 délégué** : caller décide quels backends instancier (mode-aware via PH5-D8 ENV vars).
- **GF-7 + GF-8**.

---

## 9. Interdits stricts

- ❌ Modifier `src/trader_bot/strategy/*` / `backtest/*` / `reporting/*`
  / `data/*` / `utils/*` / `broker/*` / `state/*` / `scheduler/*` /
  `pipeline/*` / `safety/kill_switches.py` (tous verrouillés DEC-001 → DEC-022).
- ❌ Stocker credentials dans configs versionnés ou code.
- ❌ Dépendance Python externe (smtplib/urllib stdlib OK).
- ❌ Envoi SMTP / HTTP réel dans tests (mocks exclusifs).
- ❌ Catch `Exception` non-loggé (pattern PH5-D11 = log ERROR + record failure).
- ❌ Bypass timeout HTTP (PH5-Q5 timeout 5.0s explicite).
- ❌ `git push` (GF-1).

---

## 10. Pre-flight Round 2 (avant écriture code)

Trader doit en Round 2 :

1. Confirmer HEAD = `<commit ce brief>`.
2. **Grep #4-bis impératif** sur :
   - `KillSwitchTrigger` 7 fields DEC-017 (`state/persistence.py:190-199`).
   - `smtplib.SMTP.__init__` + `.starttls()` + `.login()` + `.send_message()` signatures.
   - `urllib.request.Request` + `urlopen()` signatures + timeout kwarg.
   - `os.environ.get` API.
   - `email.message.EmailMessage` API.
3. Répondre aux 10 AL-Q1..10 avec accept / contre-prop / RFC.
4. Estimer effort.
5. Signaler tout écart design v1.0 ↔ réalité.

### Format Round 2 attendu

```
=== Round 2 — Pre-code review brief_alerts_v1_0.md ===

§1 HEAD pré-code : <hash>
§2 Pre-flight grep #4-bis :
   - KillSwitchTrigger 7 fields : <vérifié>
   - smtplib API : <vérifié>
   - urllib.request API + timeout : <vérifié>
   - os.environ : <vérifié>
   - email.message.EmailMessage : <vérifié>
§3 Réponses AL-Q1..10 : <agree / contre-prop / RFC>
§4 API à étendre : <liste>
§5 Effort estimé : <S/M/L + heures>
§6 Écarts design↔réalité : <0 ou liste>
§7 Verdict : READY / BLOQUÉ / RFC
```

---

## 11. Livrable Round 3

### Code

- `src/trader_bot/safety/alerts.py` (~400-500 lignes).
- `src/trader_bot/safety/__init__.py` extension (+15 lignes).
- `configs/alerts.yaml` (~25 lignes — routing seul, PAS credentials).

### Tests

- `tests/safety/_factories.py` extension (+30-50 lignes).
- `tests/safety/test_alerts.py` (~350-450 lignes, ~25-30 tests).
- Coverage ≥ 95 % combined.

### Bridge

Append `bridge/inbox-strategist.md` avec verdict + coverage par fichier.

### Commits (4-5 séparés)

```
config: add alerts.yaml severity-channels template (no credentials)
feat(safety): add AlertChannel + AlertsConfig + AlertOutcome dataclasses + AlertBackend Protocol
feat(safety): implement EmailBackend + SlackBackend + TelegramBackend
feat(safety): implement route_alert + build_default_backends
test(safety): cover AL1-AL8 + 25-30 tests + mock backends factories
trader: report module 22 safety/alerts ACCEPTANCE READY
```

---

## 12. Effort estimé

**M (medium, 6-10h)** :
- Dataclasses + Protocol + AlertsConfig + from_yaml : 1-2h
- 3 backends (Email + Slack + Telegram) : 2-3h
- `route_alert` orchestration + `build_default_backends` : 1-2h
- Mock backends factory : 0.5-1h
- Tests AL1-AL8 + 25-30 tests : 2-3h
- YAML + ruff + handoff : 0.5h

Cohérent module 21 kill_switches (~3h réel) — pattern Phase 5 rodé.

---

## 13. Note méta — Module 22 = 2ème module Phase 5

Module 22 livraison + DEC-023 acceptance → GO module 23 `dashboard/app.py`
brief Round 1 (FastAPI setup).

Path critique Phase 5 :
1. ✅ Module 21 safety/kill_switches.py (DEC-022)
2. ⏳ Module 22 safety/alerts.py (**ce brief**)
3. Module 23 dashboard/app.py
4. Module 24 dashboard/endpoints/audit.py
5. Module 25 dashboard/endpoints/web.py + templates (le plus gros)
6. Module 26 dashboard/main.py CLI
7. (Optionnel) Module 20 reporting/daily_summary.py
8. Mini-handoff Phase 5 close + tag `v1.2.0-phase-5-safety-dashboard`
9. GO paper trading effectif 6-8 sem (août-septembre 2026)

---

*Brief implémentation module 22 (`safety/alerts.py`) v1.0 rédigé par
Claude Strategist le 13 mai 2026. **2ème brief implémentation Phase 5.**
Discipline non-overlap : Trader Round 2 pre-code review puis Strategist
lock v1.1 si besoin puis Round 3 implémentation. Pattern Phase 3b/4/4bis/5
reproduit (37 cycles bidirectionnels cumulés).*
