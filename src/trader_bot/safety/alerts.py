"""Alerts routing — Phase 5 module 22.

Per ``docs/briefs/brief_alerts_v1_0.md`` v1.0 + 10 AL-Q AGREE strict.
Consume :class:`KillSwitchTrigger` (DEC-017 type, module 21 producer
DEC-022) + route to 3 backends (Email/Slack/Telegram) via stateless
function.

**Contrats** (PH5-D7..D11) :

* 3 backends pluggables stdlib (smtplib + urllib.request + email.message)
  — **PAS de dépendance externe**.
* Credentials **ENV vars uniquement** (PH5-D8 sec-by-design).
* Stateless function ``route_alert(...) → AlertOutcome``.
* Tolérance failure (PH5-D11) : backend raise → log ERROR + record
  in ``AlertOutcome.failures``, **PAS de raise** (autres backends
  continuent).
* Timeout HTTP explicite **5.0s** (CLAUDE.md « tout appel réseau
  timeout »).

**Severity → channels default mapping** (AL-Q1) :

* ``WARN`` → ``()`` (log only — pas de spam PAPER trivial).
* ``HIGH`` → ``("EMAIL",)``.
* ``CRITICAL`` → ``("EMAIL", "SLACK", "TELEGRAM")``.

Override per-switch via ``AlertsConfig.per_switch_overrides`` (AL-Q6).
"""

from __future__ import annotations

import json
import os
import smtplib
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from email.message import EmailMessage
from pathlib import Path
from typing import Literal, Protocol

import yaml

from trader_bot.state.persistence import KillSwitchTrigger
from trader_bot.utils.logging import logger

# ---------------------------------------------------------------------------
# Public type aliases.
# ---------------------------------------------------------------------------
AlertChannel = Literal["EMAIL", "SLACK", "TELEGRAM"]

# Timeout HTTP explicite (AL-Q5 lock — CLAUDE.md conventions code).
_HTTP_TIMEOUT_S: float = 5.0


# ---------------------------------------------------------------------------
# Configuration.
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class AlertsConfig:
    """Severity → channels routing config + per-switch overrides.

    Per AL-Q1 + AL-Q6 locks. Loaded from YAML via
    :meth:`from_yaml`. **NO credentials** in this config (PH5-D8 —
    credentials via ENV vars).
    """

    warn_channels: tuple[AlertChannel, ...] = ()
    high_channels: tuple[AlertChannel, ...] = ("EMAIL",)
    critical_channels: tuple[AlertChannel, ...] = (
        "EMAIL", "SLACK", "TELEGRAM",
    )
    per_switch_overrides: dict[str, tuple[AlertChannel, ...]] = field(
        default_factory=dict,
    )

    @classmethod
    def from_yaml(cls, path: str | Path) -> AlertsConfig:
        """Load routing config from YAML.

        Expected structure (see ``configs/alerts.yaml``)::

            severity_channels:
              warn: []
              high: ["EMAIL"]
              critical: ["EMAIL", "SLACK", "TELEGRAM"]
            per_switch_overrides: {}
        """
        payload = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        sev = payload.get("severity_channels", {}) or {}
        overrides_raw = payload.get("per_switch_overrides", {}) or {}
        defaults = cls()
        return cls(
            warn_channels=tuple(sev.get("warn", list(defaults.warn_channels))),
            high_channels=tuple(sev.get("high", list(defaults.high_channels))),
            critical_channels=tuple(
                sev.get("critical", list(defaults.critical_channels)),
            ),
            per_switch_overrides={
                str(k): tuple(v) for k, v in overrides_raw.items()
            },
        )


@dataclass(frozen=True, slots=True)
class AlertOutcome:
    """Result of :func:`route_alert` — dispatch attempts per backend."""

    trigger_id: str
    channels_attempted: tuple[AlertChannel, ...]
    channels_succeeded: tuple[AlertChannel, ...]
    failures: dict[AlertChannel, str]


# ---------------------------------------------------------------------------
# Backend Protocol.
# ---------------------------------------------------------------------------
class AlertBackend(Protocol):
    """Backend interface — implement ``send()``."""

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


# ---------------------------------------------------------------------------
# Concrete backends.
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class EmailBackend:
    """SMTP email backend via smtplib stdlib.

    Connection params from ENV vars (PH5-D8 lock + AL-Q2 starttls
    port 587 default) :

    * ``TRADER_BOT_SMTP_HOST`` (e.g. ``smtp.gmail.com``).
    * ``TRADER_BOT_SMTP_PORT`` (default ``587``).
    * ``TRADER_BOT_SMTP_USER``, ``TRADER_BOT_SMTP_PASSWORD``.
    * ``TRADER_BOT_SMTP_FROM`` (sender address).
    * ``TRADER_BOT_SMTP_TO`` (recipient — single address v1.0).
    """

    channel: AlertChannel = "EMAIL"

    def send(
        self,
        *,
        title: str,
        body: str,
        trigger: KillSwitchTrigger,  # noqa: ARG002 — kept for Protocol API uniformity
    ) -> None:
        host = _require_env("TRADER_BOT_SMTP_HOST")
        port = int(_get_env("TRADER_BOT_SMTP_PORT", "587"))
        user = _require_env("TRADER_BOT_SMTP_USER")
        password = _require_env("TRADER_BOT_SMTP_PASSWORD")
        from_addr = _require_env("TRADER_BOT_SMTP_FROM")
        to_addr = _require_env("TRADER_BOT_SMTP_TO")

        msg = EmailMessage()
        msg["Subject"] = title
        msg["From"] = from_addr
        msg["To"] = to_addr
        msg.set_content(body)

        with smtplib.SMTP(host, port, timeout=_HTTP_TIMEOUT_S) as smtp:
            smtp.starttls()
            smtp.login(user, password)
            smtp.send_message(msg)


@dataclass(frozen=True, slots=True)
class SlackBackend:
    """Slack incoming webhook backend via urllib.request POST.

    ENV: ``TRADER_BOT_SLACK_WEBHOOK_URL``
    (``https://hooks.slack.com/services/...``).
    """

    channel: AlertChannel = "SLACK"

    def send(
        self,
        *,
        title: str,
        body: str,
        trigger: KillSwitchTrigger,  # noqa: ARG002
    ) -> None:
        webhook_url = _require_env("TRADER_BOT_SLACK_WEBHOOK_URL")
        # AL-Q3 lock — simple text payload v1.0.
        payload = {"text": f"{title}\n\n{body}"}
        _http_post_json(webhook_url, payload, _HTTP_TIMEOUT_S)


@dataclass(frozen=True, slots=True)
class TelegramBackend:
    """Telegram bot API webhook backend via urllib.request POST.

    ENV: ``TRADER_BOT_TELEGRAM_BOT_TOKEN`` + ``TRADER_BOT_TELEGRAM_
    CHAT_ID``. POST to ``https://api.telegram.org/bot{token}/sendMessage``
    (AL-Q4 lock).
    """

    channel: AlertChannel = "TELEGRAM"

    def send(
        self,
        *,
        title: str,
        body: str,
        trigger: KillSwitchTrigger,  # noqa: ARG002
    ) -> None:
        token = _require_env("TRADER_BOT_TELEGRAM_BOT_TOKEN")
        chat_id = _require_env("TRADER_BOT_TELEGRAM_CHAT_ID")
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        payload = {"chat_id": chat_id, "text": f"{title}\n\n{body}"}
        _http_post_json(url, payload, _HTTP_TIMEOUT_S)


# ---------------------------------------------------------------------------
# Private helpers.
# ---------------------------------------------------------------------------
def _build_title(trigger: KillSwitchTrigger) -> str:
    """Title format: ``[{severity}] {switch_name}`` (AL-Q8 lock)."""
    return f"[{trigger.severity}] {trigger.switch_name}"


def _build_body(trigger: KillSwitchTrigger) -> str:
    """Body format per AL-Q8 lock — 7 fields KillSwitchTrigger DEC-017."""
    lines = [
        f"Triggered at: {trigger.triggered_at.isoformat()}",
        f"Trigger ID:   {trigger.trigger_id}",
        "",
        f"Reason: {trigger.reason}",
        "",
        "Resolution: " + (
            trigger.resolution_note or "<pending>"
        ),
    ]
    if trigger.resolved_at is not None:
        lines.append(f"Resolved at: {trigger.resolved_at.isoformat()}")
    return "\n".join(lines)


def _get_env(key: str, default: str | None = None) -> str | None:
    """Read ENV var (PH5-D8 — caller responsibility for required-ness)."""
    return os.environ.get(key, default)


def _require_env(key: str) -> str:
    """Read ENV var ; raise ``KeyError`` if missing (caller catches +
    records failure per PH5-D11)."""
    value = os.environ.get(key)
    if not value:
        msg = (
            f"required ENV var {key} not set "
            f"(PH5-D8 — credentials via ENV vars only)"
        )
        raise KeyError(msg)
    return value


def _http_post_json(
    url: str, payload: dict, timeout_s: float,
) -> None:
    """POST JSON to webhook via urllib.request (AL-Q5 timeout=5.0s)."""
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url, data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        status = resp.status
        if not 200 <= status < 300:
            msg = f"webhook POST failed: HTTP {status} {resp.reason}"
            raise urllib.error.HTTPError(
                url, status, msg, resp.headers, None,  # type: ignore[arg-type]
            )


# ---------------------------------------------------------------------------
# Channel resolution + orchestration.
# ---------------------------------------------------------------------------
def _resolve_channels(
    trigger: KillSwitchTrigger,
    config: AlertsConfig,
) -> tuple[AlertChannel, ...]:
    """Determine channels for this trigger per AL-Q6 override + severity."""
    # AL-Q6 — per-switch override takes precedence.
    override = config.per_switch_overrides.get(trigger.switch_name)
    if override is not None:
        return override
    # Default severity-based routing.
    if trigger.severity == "CRITICAL":
        return config.critical_channels
    if trigger.severity == "HIGH":
        return config.high_channels
    return config.warn_channels


def route_alert(
    trigger: KillSwitchTrigger,
    *,
    config: AlertsConfig,
    backends: dict[AlertChannel, AlertBackend],
) -> AlertOutcome:
    """Route a kill switch trigger to configured channels.

    Per PH5-D9 stateless + PH5-D11 tolerant failure.

    Steps :

    1. Determine channels via :func:`_resolve_channels`
       (per_switch_overrides OR severity default).
    2. Build title + body via templates.
    3. For each channel : lookup backend (skip+WARN if missing —
       AL-Q7), try ``backend.send(...)`` ; catch any Exception →
       log ERROR + record in ``failures`` (PH5-D11 — pas de raise).
    4. Return :class:`AlertOutcome` with attempted/succeeded/failures.

    Args:
        trigger: :class:`KillSwitchTrigger` (DEC-017, 7 fields).
        config: Routing config (severity → channels + overrides).
        backends: Dict ``{channel: backend instance}``. Channels
            present in routing but absent from this dict are skipped
            with WARN log (no crash — Jean-Yves may start with
            EMAIL only configured per AL-Q7).

    Returns:
        :class:`AlertOutcome` with attempt/success/failure stats.
    """
    channels = _resolve_channels(trigger, config)
    title = _build_title(trigger)
    body = _build_body(trigger)

    logger.bind(
        event="route_alert",
        trigger_id=trigger.trigger_id,
        severity=trigger.severity,
        switch_name=trigger.switch_name,
        n_channels=len(channels),
    ).info(
        "route_alert trigger_id={} severity={} channels={}",
        trigger.trigger_id, trigger.severity, channels,
    )

    succeeded: list[AlertChannel] = []
    failures: dict[AlertChannel, str] = {}

    for channel in channels:
        backend = backends.get(channel)
        if backend is None:
            logger.bind(
                event="alert_skip_no_backend",
                trigger_id=trigger.trigger_id, channel=channel,
            ).warning(
                "route_alert skip channel {} : no backend configured",
                channel,
            )
            continue
        try:
            backend.send(title=title, body=body, trigger=trigger)
            succeeded.append(channel)
            logger.bind(
                event="alert_sent",
                trigger_id=trigger.trigger_id, channel=channel,
            ).info("route_alert channel={} sent OK", channel)
        except Exception as err:
            failures[channel] = str(err)
            logger.bind(
                event="alert_send_failed",
                trigger_id=trigger.trigger_id, channel=channel,
                error=str(err),
            ).error(
                "route_alert channel={} FAILED: {}",
                channel, err,
            )

    return AlertOutcome(
        trigger_id=trigger.trigger_id,
        channels_attempted=tuple(channels),
        channels_succeeded=tuple(succeeded),
        failures=failures,
    )


def build_default_backends() -> dict[AlertChannel, AlertBackend]:
    """Construct default backends from ENV (PH5-D8 lock + AL-Q7).

    Backends with missing ENV vars are **OMITTED** from the returned
    dict (logged WARN). Permits Jean-Yves to start with a partial
    configuration (e.g. EMAIL only) without crash.

    Returns:
        Dict ``{channel: backend}`` with only channels having
        complete ENV setup.
    """
    backends: dict[AlertChannel, AlertBackend] = {}

    # EMAIL — needs 6 ENV vars.
    smtp_required = (
        "TRADER_BOT_SMTP_HOST", "TRADER_BOT_SMTP_USER",
        "TRADER_BOT_SMTP_PASSWORD", "TRADER_BOT_SMTP_FROM",
        "TRADER_BOT_SMTP_TO",
    )
    missing_smtp = [k for k in smtp_required if not os.environ.get(k)]
    if missing_smtp:
        logger.bind(
            event="build_backends_skip_email",
            missing=tuple(missing_smtp),
        ).warning(
            "build_default_backends: EMAIL omitted (missing ENV: {})",
            missing_smtp,
        )
    else:
        backends["EMAIL"] = EmailBackend()

    # SLACK — needs 1 ENV var.
    if os.environ.get("TRADER_BOT_SLACK_WEBHOOK_URL"):
        backends["SLACK"] = SlackBackend()
    else:
        logger.bind(event="build_backends_skip_slack").warning(
            "build_default_backends: SLACK omitted "
            "(TRADER_BOT_SLACK_WEBHOOK_URL not set)",
        )

    # TELEGRAM — needs 2 ENV vars.
    tg_required = (
        "TRADER_BOT_TELEGRAM_BOT_TOKEN", "TRADER_BOT_TELEGRAM_CHAT_ID",
    )
    missing_tg = [k for k in tg_required if not os.environ.get(k)]
    if missing_tg:
        logger.bind(
            event="build_backends_skip_telegram",
            missing=tuple(missing_tg),
        ).warning(
            "build_default_backends: TELEGRAM omitted (missing ENV: {})",
            missing_tg,
        )
    else:
        backends["TELEGRAM"] = TelegramBackend()

    logger.bind(
        event="build_backends_done",
        channels=tuple(backends.keys()),
    ).info(
        "build_default_backends: {} backend(s) ready: {}",
        len(backends), tuple(backends.keys()),
    )
    return backends


__all__ = [
    "AlertBackend",
    "AlertChannel",
    "AlertOutcome",
    "AlertsConfig",
    "EmailBackend",
    "SlackBackend",
    "TelegramBackend",
    "build_default_backends",
    "route_alert",
]
