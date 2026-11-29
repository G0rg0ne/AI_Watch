"""Tests for LangSmith tracing helpers."""

from __future__ import annotations

from contextlib import nullcontext
import sys
from types import ModuleType
from unittest.mock import MagicMock

from backend.app.core.config import Settings
from backend.app.services import tracing


def _settings(**overrides: object) -> Settings:
    defaults = {
        "openai_api_key": "test-key",
        "resend_api_key": "re_test_key",
        "email_from": "from@example.com",
        "email_to": "to@example.com",
    }
    defaults.update(overrides)
    return Settings(**defaults)


def test_langsmith_run_context_sets_tags_and_metadata(monkeypatch) -> None:
    mock_context = nullcontext()
    mock_tracing_context = MagicMock(return_value=mock_context)
    fake_langsmith = ModuleType("langsmith")
    fake_langsmith.tracing_context = mock_tracing_context
    monkeypatch.setitem(sys.modules, "langsmith", fake_langsmith)

    ctx = tracing.langsmith_run_context(_settings(app_env="dev"), trigger="cronjob")

    assert ctx is mock_context
    mock_tracing_context.assert_called_once_with(
        tags=["env:dev", "dev"],
        metadata={"env": "dev", "trigger": "cronjob"},
    )
