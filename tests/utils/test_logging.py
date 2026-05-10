"""Tests for trader_bot.utils.logging.configure_logging.

Audit N+3 (DEC-006 candidate) — file created from scratch per brief
§4.4 explicit derogation. Covers the idempotency check, the 3-way
level cascade (engagement #2 anti-monotonicity), and the loguru side
effects (`logger.remove` + `logger.add`) without polluting the global
loguru sink.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

import trader_bot.utils.logging as log_mod


@pytest.fixture
def reset_logging_state(monkeypatch: pytest.MonkeyPatch) -> None:
    """Reset `_CONFIGURED` to False and mock loguru side effects.

    Function-scoped: each test starts with a clean slate so the order
    of execution is irrelevant. Mocks `logger.remove` / `logger.add`
    to capture kwargs without altering the real loguru handlers used
    by the rest of the test suite.
    """
    monkeypatch.setattr(log_mod, "_CONFIGURED", False)
    monkeypatch.setattr(log_mod.logger, "remove", MagicMock())
    monkeypatch.setattr(log_mod.logger, "add", MagicMock())


class TestConfigureLogging:
    """Bucket B — full coverage of `configure_logging` (l. 25-43)."""

    def test_first_call_configures_logger_and_sets_flag(
        self,
        reset_logging_state: None,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """l. 25-43 first-call path: enters body, configures via
        `logger.remove` + `logger.add`, sets `_CONFIGURED=True`."""
        monkeypatch.delenv("LOG_LEVEL", raising=False)

        log_mod.configure_logging()

        assert log_mod.logger.remove.call_count == 1
        assert log_mod.logger.add.call_count == 1
        # Default level (no argument, no env) ⇒ "INFO"
        kwargs = log_mod.logger.add.call_args.kwargs
        assert kwargs["level"] == "INFO"
        # Idempotency flag set
        assert log_mod._CONFIGURED is True

    def test_second_call_short_circuits(
        self,
        reset_logging_state: None,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """l. 26-27 short-circuit: a second invocation with
        `_CONFIGURED=True` returns immediately without re-invoking
        `logger.remove` / `logger.add`."""
        monkeypatch.delenv("LOG_LEVEL", raising=False)

        log_mod.configure_logging()
        log_mod.configure_logging()  # second call must short-circuit

        # The remove/add side effects only happened once (proof of l. 27).
        assert log_mod.logger.remove.call_count == 1
        assert log_mod.logger.add.call_count == 1

    def test_explicit_level_argument_overrides_env(
        self,
        reset_logging_state: None,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """l. 29 OR-chain first half: explicit `level=` argument wins
        over `LOG_LEVEL` env var (engagement #2 — first chemin)."""
        monkeypatch.setenv("LOG_LEVEL", "ERROR")

        log_mod.configure_logging(level="DEBUG")

        kwargs = log_mod.logger.add.call_args.kwargs
        assert kwargs["level"] == "DEBUG"  # argument wins, env ignored

    def test_env_log_level_used_when_no_argument(
        self,
        reset_logging_state: None,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """l. 29 OR-chain second half: `level=None` falls through to
        `os.getenv("LOG_LEVEL")` (engagement #2 — second chemin)."""
        monkeypatch.setenv("LOG_LEVEL", "ERROR")

        log_mod.configure_logging()  # level=None default

        kwargs = log_mod.logger.add.call_args.kwargs
        assert kwargs["level"] == "ERROR"  # env wins, default skipped

    def test_default_info_when_neither_argument_nor_env(
        self,
        reset_logging_state: None,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """l. 29 OR-chain third half: argument None + env unset ⇒
        default `"INFO"` (engagement #2 — third chemin)."""
        monkeypatch.delenv("LOG_LEVEL", raising=False)

        log_mod.configure_logging()

        kwargs = log_mod.logger.add.call_args.kwargs
        assert kwargs["level"] == "INFO"
