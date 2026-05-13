"""Unit tests for trader_bot.safety.alerts.

Per ``brief_alerts_v1_0.md`` §6-§7 + 10 AL-Q AGREE strict.

Covers AL1-AL8 cas extrêmes + helpers + backends.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.safety._factories import (
    MockEmailBackend,
    MockSlackBackend,
    MockTelegramBackend,
    make_alerts_config,
    make_kill_switch_trigger,
)
from trader_bot.safety.alerts import (
    AlertOutcome,
    AlertsConfig,
    EmailBackend,
    SlackBackend,
    TelegramBackend,
    _build_body,
    _build_title,
    _get_env,
    _http_post_json,
    _require_env,
    _resolve_channels,
    build_default_backends,
    route_alert,
)


# ===========================================================================
# AlertsConfig.
# ===========================================================================
class TestAlertsConfig:
    def test_defaults_match_brief(self) -> None:
        cfg = AlertsConfig()
        assert cfg.warn_channels == ()
        assert cfg.high_channels == ("EMAIL",)
        assert cfg.critical_channels == ("EMAIL", "SLACK", "TELEGRAM")
        assert cfg.per_switch_overrides == {}

    def test_from_yaml_full_override(self, tmp_path: Path) -> None:
        yaml_path = tmp_path / "alerts.yaml"
        yaml_path.write_text(
            "severity_channels:\n"
            "  warn: ['EMAIL']\n"
            "  high: ['EMAIL', 'SLACK']\n"
            "  critical: ['EMAIL', 'SLACK', 'TELEGRAM']\n"
            "per_switch_overrides:\n"
            "  MACRO_STALE: ['EMAIL', 'SLACK', 'TELEGRAM']\n",
            encoding="utf-8",
        )
        cfg = AlertsConfig.from_yaml(yaml_path)
        assert cfg.warn_channels == ("EMAIL",)
        assert cfg.high_channels == ("EMAIL", "SLACK")
        assert cfg.per_switch_overrides == {
            "MACRO_STALE": ("EMAIL", "SLACK", "TELEGRAM"),
        }

    def test_from_yaml_empty_uses_defaults(self, tmp_path: Path) -> None:
        yaml_path = tmp_path / "empty.yaml"
        yaml_path.write_text("", encoding="utf-8")
        cfg = AlertsConfig.from_yaml(yaml_path)
        assert cfg.high_channels == ("EMAIL",)

    def test_shipped_yaml_loadable(self) -> None:
        cfg = AlertsConfig.from_yaml("configs/alerts.yaml")
        assert cfg.high_channels == ("EMAIL",)
        assert cfg.critical_channels == ("EMAIL", "SLACK", "TELEGRAM")


# ===========================================================================
# Helpers — title + body templates (AL-Q8).
# ===========================================================================
class TestTemplates:
    def test_build_title_format(self) -> None:
        trigger = make_kill_switch_trigger(
            severity="CRITICAL", switch_name="MACRO_STALE",
        )
        assert _build_title(trigger) == "[CRITICAL] MACRO_STALE"

    def test_build_body_includes_required_fields(self) -> None:
        trigger = make_kill_switch_trigger()
        body = _build_body(trigger)
        assert "Triggered at:" in body
        assert "Trigger ID:" in body
        assert trigger.trigger_id in body
        assert trigger.reason in body
        assert "Resolution: <pending>" in body

    def test_build_body_with_resolution_note(self) -> None:
        from datetime import UTC, datetime

        from trader_bot.state.persistence import KillSwitchTrigger

        trigger = KillSwitchTrigger(
            trigger_id="t1",
            triggered_at=datetime(2026, 5, 13, tzinfo=UTC),
            switch_name="MACRO_STALE", severity="WARN",
            reason="...", resolved_at=datetime(2026, 5, 14, tzinfo=UTC),
            resolution_note="Manual ack by Jean-Yves",
        )
        body = _build_body(trigger)
        assert "Manual ack by Jean-Yves" in body
        assert "Resolved at:" in body


# ===========================================================================
# _get_env / _require_env helpers.
# ===========================================================================
class TestEnvHelpers:
    def test_get_env_returns_value(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setenv("TEST_KEY", "value123")
        assert _get_env("TEST_KEY") == "value123"

    def test_get_env_returns_default_when_missing(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.delenv("TEST_MISSING", raising=False)
        assert _get_env("TEST_MISSING", "fallback") == "fallback"

    def test_require_env_returns_value(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setenv("REQUIRED_KEY", "v")
        assert _require_env("REQUIRED_KEY") == "v"

    def test_require_env_raises_when_missing(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.delenv("REQUIRED_MISSING", raising=False)
        with pytest.raises(KeyError, match="not set"):
            _require_env("REQUIRED_MISSING")

    def test_require_env_raises_when_empty(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setenv("EMPTY_KEY", "")
        with pytest.raises(KeyError):
            _require_env("EMPTY_KEY")


# ===========================================================================
# _resolve_channels.
# ===========================================================================
class TestResolveChannels:
    def test_warn_default_empty(self) -> None:
        trigger = make_kill_switch_trigger(severity="WARN")
        cfg = make_alerts_config()
        assert _resolve_channels(trigger, cfg) == ()

    def test_high_default_email(self) -> None:
        trigger = make_kill_switch_trigger(severity="HIGH")
        cfg = make_alerts_config()
        assert _resolve_channels(trigger, cfg) == ("EMAIL",)

    def test_critical_default_three_channels(self) -> None:
        trigger = make_kill_switch_trigger(severity="CRITICAL")
        cfg = make_alerts_config()
        assert _resolve_channels(trigger, cfg) == (
            "EMAIL", "SLACK", "TELEGRAM",
        )

    def test_per_switch_override_takes_precedence(self) -> None:
        """AL-Q6 lock — override beats severity default."""
        trigger = make_kill_switch_trigger(
            severity="WARN", switch_name="MACRO_STALE",
        )
        cfg = make_alerts_config(
            overrides={"MACRO_STALE": ("EMAIL", "SLACK", "TELEGRAM")},
        )
        assert _resolve_channels(trigger, cfg) == (
            "EMAIL", "SLACK", "TELEGRAM",
        )


# ===========================================================================
# AL1 — WARN log-only.
# ===========================================================================
class TestAL1WarnLogOnly:
    def test_al1_warn_default_log_only_no_dispatch(self) -> None:
        trigger = make_kill_switch_trigger(severity="WARN")
        email_mock = MockEmailBackend()
        result = route_alert(
            trigger,
            config=make_alerts_config(),
            backends={"EMAIL": email_mock},
        )
        assert isinstance(result, AlertOutcome)
        assert result.channels_attempted == ()
        assert result.channels_succeeded == ()
        assert result.failures == {}
        # EMAIL backend never called.
        assert email_mock.sends == []


# ===========================================================================
# AL2 — HIGH → EMAIL only.
# ===========================================================================
class TestAL2HighEmailOnly:
    def test_al2_high_routes_to_email_only(self) -> None:
        trigger = make_kill_switch_trigger(severity="HIGH")
        email_mock = MockEmailBackend()
        slack_mock = MockSlackBackend()
        result = route_alert(
            trigger,
            config=make_alerts_config(),
            backends={"EMAIL": email_mock, "SLACK": slack_mock},
        )
        assert result.channels_attempted == ("EMAIL",)
        assert result.channels_succeeded == ("EMAIL",)
        assert len(email_mock.sends) == 1
        assert slack_mock.sends == []


# ===========================================================================
# AL3 — CRITICAL → 3 backends all success.
# ===========================================================================
class TestAL3CriticalAllSuccess:
    def test_al3_critical_routes_to_all_success(self) -> None:
        trigger = make_kill_switch_trigger(severity="CRITICAL")
        email_mock = MockEmailBackend()
        slack_mock = MockSlackBackend()
        telegram_mock = MockTelegramBackend()
        result = route_alert(
            trigger,
            config=make_alerts_config(),
            backends={
                "EMAIL": email_mock,
                "SLACK": slack_mock,
                "TELEGRAM": telegram_mock,
            },
        )
        assert result.channels_attempted == ("EMAIL", "SLACK", "TELEGRAM")
        assert result.channels_succeeded == ("EMAIL", "SLACK", "TELEGRAM")
        assert result.failures == {}
        assert len(email_mock.sends) == 1
        assert len(slack_mock.sends) == 1
        assert len(telegram_mock.sends) == 1


# ===========================================================================
# AL4 — EMAIL failure doesn't block other backends.
# ===========================================================================
class TestAL4EmailFailureContinues:
    def test_al4_email_failure_does_not_block_others(self) -> None:
        trigger = make_kill_switch_trigger(severity="CRITICAL")
        email_mock = MockEmailBackend(
            raise_on_send=RuntimeError("SMTP server down"),
        )
        slack_mock = MockSlackBackend()
        telegram_mock = MockTelegramBackend()
        result = route_alert(
            trigger,
            config=make_alerts_config(),
            backends={
                "EMAIL": email_mock,
                "SLACK": slack_mock,
                "TELEGRAM": telegram_mock,
            },
        )
        # EMAIL failed but SLACK + TELEGRAM succeed.
        assert "EMAIL" in result.failures
        assert "SMTP server down" in result.failures["EMAIL"]
        assert "SLACK" in result.channels_succeeded
        assert "TELEGRAM" in result.channels_succeeded
        assert len(slack_mock.sends) == 1
        assert len(telegram_mock.sends) == 1


# ===========================================================================
# AL5 — Per-switch override.
# ===========================================================================
class TestAL5PerSwitchOverride:
    def test_al5_per_switch_override_applies(self) -> None:
        """WARN severity normally log-only, but MACRO_STALE override
        forces 3 channels (cohérent CLAUDE.md macro_calendar table)."""
        trigger = make_kill_switch_trigger(
            severity="WARN", switch_name="MACRO_STALE",
        )
        email_mock = MockEmailBackend()
        slack_mock = MockSlackBackend()
        telegram_mock = MockTelegramBackend()
        result = route_alert(
            trigger,
            config=make_alerts_config(
                overrides={
                    "MACRO_STALE": ("EMAIL", "SLACK", "TELEGRAM"),
                },
            ),
            backends={
                "EMAIL": email_mock,
                "SLACK": slack_mock,
                "TELEGRAM": telegram_mock,
            },
        )
        assert result.channels_attempted == ("EMAIL", "SLACK", "TELEGRAM")
        assert len(email_mock.sends) == 1


# ===========================================================================
# AL6 — Missing backend in dict.
# ===========================================================================
class TestAL6MissingBackend:
    def test_al6_missing_backend_logs_warn_skip(self) -> None:
        """CRITICAL requires 3 channels but only EMAIL provided →
        SLACK + TELEGRAM skipped with WARN, EMAIL still sent."""
        trigger = make_kill_switch_trigger(severity="CRITICAL")
        email_mock = MockEmailBackend()
        result = route_alert(
            trigger,
            config=make_alerts_config(),
            backends={"EMAIL": email_mock},  # SLACK + TELEGRAM absent
        )
        # Attempted is the full config list but only EMAIL has backend.
        assert result.channels_attempted == ("EMAIL", "SLACK", "TELEGRAM")
        assert result.channels_succeeded == ("EMAIL",)
        # No failures (skipped, not failed).
        assert result.failures == {}
        assert len(email_mock.sends) == 1


# ===========================================================================
# AL7 — build_default_backends ENV variations.
# ===========================================================================
class TestAL7BuildDefaultBackends:
    def test_al7_all_env_set_returns_three(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setenv("TRADER_BOT_SMTP_HOST", "smtp.gmail.com")
        monkeypatch.setenv("TRADER_BOT_SMTP_USER", "u")
        monkeypatch.setenv("TRADER_BOT_SMTP_PASSWORD", "p")
        monkeypatch.setenv("TRADER_BOT_SMTP_FROM", "f@x.com")
        monkeypatch.setenv("TRADER_BOT_SMTP_TO", "t@x.com")
        monkeypatch.setenv(
            "TRADER_BOT_SLACK_WEBHOOK_URL", "https://hooks.slack.com/x",
        )
        monkeypatch.setenv("TRADER_BOT_TELEGRAM_BOT_TOKEN", "tok")
        monkeypatch.setenv("TRADER_BOT_TELEGRAM_CHAT_ID", "12345")

        backends = build_default_backends()
        assert set(backends.keys()) == {"EMAIL", "SLACK", "TELEGRAM"}
        assert isinstance(backends["EMAIL"], EmailBackend)
        assert isinstance(backends["SLACK"], SlackBackend)
        assert isinstance(backends["TELEGRAM"], TelegramBackend)

    def test_al7_no_env_returns_empty(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """No ENV vars set → empty dict (caller decides what to do)."""
        for key in (
            "TRADER_BOT_SMTP_HOST", "TRADER_BOT_SMTP_USER",
            "TRADER_BOT_SMTP_PASSWORD", "TRADER_BOT_SMTP_FROM",
            "TRADER_BOT_SMTP_TO", "TRADER_BOT_SLACK_WEBHOOK_URL",
            "TRADER_BOT_TELEGRAM_BOT_TOKEN", "TRADER_BOT_TELEGRAM_CHAT_ID",
        ):
            monkeypatch.delenv(key, raising=False)
        backends = build_default_backends()
        assert backends == {}

    def test_al7_partial_env_returns_subset(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Only SLACK ENV set → only SLACK in dict."""
        for key in (
            "TRADER_BOT_SMTP_HOST", "TRADER_BOT_TELEGRAM_BOT_TOKEN",
            "TRADER_BOT_TELEGRAM_CHAT_ID",
        ):
            monkeypatch.delenv(key, raising=False)
        monkeypatch.setenv(
            "TRADER_BOT_SLACK_WEBHOOK_URL", "https://hooks.slack.com/x",
        )
        backends = build_default_backends()
        assert set(backends.keys()) == {"SLACK"}


# ===========================================================================
# AL8 — Multiple failures cumulated.
# ===========================================================================
class TestAL8MultipleFailures:
    def test_al8_multiple_failures_recorded(self) -> None:
        trigger = make_kill_switch_trigger(severity="CRITICAL")
        email_mock = MockEmailBackend(raise_on_send=OSError("conn refused"))
        slack_mock = MockSlackBackend(raise_on_send=RuntimeError("HTTP 500"))
        telegram_mock = MockTelegramBackend()
        result = route_alert(
            trigger,
            config=make_alerts_config(),
            backends={
                "EMAIL": email_mock,
                "SLACK": slack_mock,
                "TELEGRAM": telegram_mock,
            },
        )
        assert "EMAIL" in result.failures
        assert "SLACK" in result.failures
        assert "TELEGRAM" not in result.failures
        assert result.channels_succeeded == ("TELEGRAM",)


# ===========================================================================
# EmailBackend integration with mocked smtplib.
# ===========================================================================
class TestEmailBackendSMTPMocked:
    def test_email_backend_send_success_mock_smtp(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Mock smtplib.SMTP to verify EmailBackend.send wiring."""
        monkeypatch.setenv("TRADER_BOT_SMTP_HOST", "smtp.gmail.com")
        monkeypatch.setenv("TRADER_BOT_SMTP_PORT", "587")
        monkeypatch.setenv("TRADER_BOT_SMTP_USER", "user")
        monkeypatch.setenv("TRADER_BOT_SMTP_PASSWORD", "pwd")
        monkeypatch.setenv("TRADER_BOT_SMTP_FROM", "f@x.com")
        monkeypatch.setenv("TRADER_BOT_SMTP_TO", "t@x.com")

        sent_messages = []

        class _FakeSMTP:
            def __init__(self, host, port, timeout):
                self.host = host
                self.port = port

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return None

            def starttls(self):
                pass

            def login(self, user, pwd):
                pass

            def send_message(self, msg):
                sent_messages.append(msg)

        monkeypatch.setattr(
            "trader_bot.safety.alerts.smtplib.SMTP", _FakeSMTP,
        )
        backend = EmailBackend()
        trigger = make_kill_switch_trigger()
        backend.send(
            title=_build_title(trigger),
            body=_build_body(trigger),
            trigger=trigger,
        )
        assert len(sent_messages) == 1
        assert sent_messages[0]["Subject"] == "[CRITICAL] MACRO_STALE"

    def test_email_backend_raises_when_env_missing(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.delenv("TRADER_BOT_SMTP_HOST", raising=False)
        backend = EmailBackend()
        trigger = make_kill_switch_trigger()
        with pytest.raises(KeyError):
            backend.send(title="t", body="b", trigger=trigger)


# ===========================================================================
# SlackBackend integration with mocked urllib.
# ===========================================================================
class TestSlackBackendHTTPMocked:
    def test_slack_backend_send_success(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setenv(
            "TRADER_BOT_SLACK_WEBHOOK_URL", "https://hooks.slack.com/x",
        )
        posted = []

        def _fake_urlopen(req, timeout):
            posted.append(req)
            return _FakeResponse(200, "OK")

        monkeypatch.setattr(
            "trader_bot.safety.alerts.urllib.request.urlopen",
            _fake_urlopen,
        )
        backend = SlackBackend()
        trigger = make_kill_switch_trigger()
        backend.send(title="t", body="b", trigger=trigger)
        assert len(posted) == 1

    def test_slack_backend_raises_when_env_missing(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.delenv("TRADER_BOT_SLACK_WEBHOOK_URL", raising=False)
        backend = SlackBackend()
        with pytest.raises(KeyError):
            backend.send(
                title="t", body="b",
                trigger=make_kill_switch_trigger(),
            )


# ===========================================================================
# TelegramBackend integration with mocked urllib.
# ===========================================================================
class TestTelegramBackendHTTPMocked:
    def test_telegram_backend_send_success(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setenv("TRADER_BOT_TELEGRAM_BOT_TOKEN", "tok")
        monkeypatch.setenv("TRADER_BOT_TELEGRAM_CHAT_ID", "12345")
        posted = []

        def _fake_urlopen(req, timeout):
            posted.append(req)
            return _FakeResponse(200, "OK")

        monkeypatch.setattr(
            "trader_bot.safety.alerts.urllib.request.urlopen",
            _fake_urlopen,
        )
        backend = TelegramBackend()
        trigger = make_kill_switch_trigger()
        backend.send(title="t", body="b", trigger=trigger)
        assert len(posted) == 1
        # URL contains the token.
        assert "tok" in posted[0].full_url

    def test_telegram_backend_raises_on_http_500(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setenv("TRADER_BOT_TELEGRAM_BOT_TOKEN", "tok")
        monkeypatch.setenv("TRADER_BOT_TELEGRAM_CHAT_ID", "12345")

        def _fake_urlopen(req, timeout):
            return _FakeResponse(500, "Internal Error")

        monkeypatch.setattr(
            "trader_bot.safety.alerts.urllib.request.urlopen",
            _fake_urlopen,
        )
        backend = TelegramBackend()
        from urllib.error import HTTPError

        with pytest.raises(HTTPError):
            backend.send(
                title="t", body="b",
                trigger=make_kill_switch_trigger(),
            )


# ===========================================================================
# _http_post_json direct test.
# ===========================================================================
class TestHttpPostJson:
    def test_http_post_2xx_success(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        captured = []

        def _fake_urlopen(req, timeout):
            captured.append(req)
            return _FakeResponse(204, "No Content")

        monkeypatch.setattr(
            "trader_bot.safety.alerts.urllib.request.urlopen",
            _fake_urlopen,
        )
        _http_post_json("https://x.com", {"a": 1}, 5.0)
        assert len(captured) == 1


# ===========================================================================
# Fake response helper.
# ===========================================================================
class _FakeResponse:
    def __init__(self, status: int, reason: str) -> None:
        self.status = status
        self.reason = reason
        self.headers = {}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None
