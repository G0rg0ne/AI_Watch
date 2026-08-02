"""Tests for IPv4-only SMTP email delivery."""

from __future__ import annotations

import socket
from unittest.mock import MagicMock, patch

import pytest

from backend.app.core.config import Settings
from backend.app.services.alphasignal.email_sender import IPv4SMTP, SmtpEmailSender


def _settings(**overrides: object) -> Settings:
    defaults = {
        "openai_api_key": "test-key",
        "smtp_host": "smtp.example.com",
        "smtp_port": 587,
        "smtp_user": "user",
        "smtp_password": "pass",
        "smtp_use_tls": True,
        "email_from": "from@example.com",
        "email_to": "to@example.com",
    }
    defaults.update(overrides)
    return Settings(**defaults)


def test_ipv4_smtp_get_socket_requests_af_inet_only() -> None:
    mock_sock = MagicMock()
    sockaddr = ("1.2.3.4", 587)

    with (
        patch(
            "backend.app.services.alphasignal.email_sender.socket.getaddrinfo",
            return_value=[(socket.AF_INET, socket.SOCK_STREAM, 6, "", sockaddr)],
        ) as mock_getaddrinfo,
        patch(
            "backend.app.services.alphasignal.email_sender.socket.socket",
            return_value=mock_sock,
        ) as mock_socket_cls,
    ):
        smtp = IPv4SMTP()
        result = smtp._get_socket("smtp.example.com", 587, 30)

    mock_getaddrinfo.assert_called_once_with(
        "smtp.example.com",
        587,
        socket.AF_INET,
        socket.SOCK_STREAM,
    )
    mock_socket_cls.assert_called_once_with(socket.AF_INET, socket.SOCK_STREAM, 6)
    mock_sock.settimeout.assert_called_once_with(30)
    mock_sock.connect.assert_called_once_with(sockaddr)
    assert result is mock_sock


def test_ipv4_smtp_get_socket_raises_when_no_ipv4() -> None:
    with patch(
        "backend.app.services.alphasignal.email_sender.socket.getaddrinfo",
        return_value=[],
    ):
        smtp = IPv4SMTP()
        with pytest.raises(OSError, match="no IPv4 addresses"):
            smtp._get_socket("smtp.example.com", 587, 30)


@patch("backend.app.services.alphasignal.email_sender.IPv4SMTP")
def test_smtp_email_sender_uses_ipv4_smtp(mock_ipv4_smtp_cls: MagicMock) -> None:
    server = MagicMock()
    mock_ipv4_smtp_cls.return_value.__enter__.return_value = server

    sender = SmtpEmailSender(settings=_settings())
    sender.send(subject="Test", body="Hello")

    mock_ipv4_smtp_cls.assert_called_once_with("smtp.example.com", 587, timeout=30)
    server.starttls.assert_called_once()
    server.login.assert_called_once_with("user", "pass")
    server.sendmail.assert_called_once()
