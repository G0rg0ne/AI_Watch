"""Tests for Resend HTTP API email delivery."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from backend.app.core.config import Settings
from backend.app.services.alphasignal.email_sender import ResendEmailSender


def _settings(**overrides: object) -> Settings:
    defaults = {
        "openai_api_key": "test-key",
        "resend_api_key": "re_test_key",
        "email_from": "from@example.com",
        "email_to": "to@example.com",
    }
    defaults.update(overrides)
    return Settings(**defaults)


@patch("backend.app.services.alphasignal.email_sender.httpx.post")
def test_resend_email_sender_posts_payload(mock_post: MagicMock) -> None:
    mock_response = MagicMock()
    mock_response.is_error = False
    mock_post.return_value = mock_response

    sender = ResendEmailSender(settings=_settings())
    sender.send(subject="Test", body="Hello")

    mock_post.assert_called_once_with(
        "https://api.resend.com/emails",
        headers={
            "Authorization": "Bearer re_test_key",
            "Content-Type": "application/json",
        },
        json={
            "from": "from@example.com",
            "to": ["to@example.com"],
            "subject": "Test",
            "text": "Hello",
            "tags": [
                {"name": "env", "value": "prod"},
                {"name": "app", "value": "ai_watch"},
            ],
        },
        timeout=30.0,
    )


@patch("backend.app.services.alphasignal.email_sender.httpx.post")
def test_resend_email_sender_raises_on_http_error(mock_post: MagicMock) -> None:
    mock_response = MagicMock()
    mock_response.is_error = True
    mock_response.status_code = 401
    mock_response.text = '{"message":"Invalid API key"}'
    mock_post.return_value = mock_response

    sender = ResendEmailSender(settings=_settings())
    with pytest.raises(RuntimeError, match="Resend API error 401"):
        sender.send(subject="Test", body="Hello")


@patch("backend.app.services.alphasignal.email_sender.httpx.post")
def test_resend_email_sender_adds_dev_subject_prefix(mock_post: MagicMock) -> None:
    mock_response = MagicMock()
    mock_response.is_error = False
    mock_post.return_value = mock_response

    sender = ResendEmailSender(settings=_settings(app_env="dev"))
    sender.send(subject="Digest", body="Hello")

    payload = mock_post.call_args.kwargs["json"]
    assert payload["subject"] == "[DEV] Digest"
    assert payload["tags"] == [
        {"name": "env", "value": "dev"},
        {"name": "app", "value": "ai_watch"},
    ]
