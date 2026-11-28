"""Tests for AlphaSignalClient helpers."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest

from backend.app.core.config import Settings
from backend.app.services.alphasignal.alphasignal_client import AlphaSignalClient

FIXTURES = Path(__file__).parent / "fixtures"


def _load_fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def _client(**overrides: object) -> AlphaSignalClient:
    settings = Settings(
        openai_api_key="test-key",
        resend_api_key="re_test_key",
        email_from="from@example.com",
        email_to="to@example.com",
        **overrides,
    )
    return AlphaSignalClient(settings=settings)


def test_archive_month_url_includes_year_and_month() -> None:
    client = _client(alphasignal_archive_url="https://alphasignal.ai/archive")
    assert client._archive_month_url(2026, 11) == (
        "https://alphasignal.ai/archive?year=2026&month=11"
    )


def test_fetch_archive_listing_fetches_current_month_html() -> None:
    client = _client()
    archive_html = _load_fixture("archive_month.html")
    today = date(2026, 11, 28)

    with (
        patch(
            "backend.app.services.alphasignal.alphasignal_client.date",
            wraps=date,
        ) as mock_date,
        patch.object(client, "_fetch_url", return_value=archive_html) as mock_fetch,
    ):
        mock_date.today.return_value = today
        content = client.fetch_archive_listing()

    assert "Qwen3.5-9B" in content
    mock_fetch.assert_called_once_with(
        "https://alphasignal.ai/archive?year=2026&month=11"
    )


def test_fetch_archive_listing_paginates_months_for_start_date() -> None:
    client = _client()
    today = date(2026, 11, 28)

    with (
        patch(
            "backend.app.services.alphasignal.alphasignal_client.date",
            wraps=date,
        ) as mock_date,
        patch.object(client, "_fetch_url", side_effect=["nov", "oct"]) as mock_fetch,
    ):
        mock_date.today.return_value = today
        content = client.fetch_archive_listing(start_date=date(2026, 10, 15))

    assert content == "nov\noct"
    assert mock_fetch.call_args_list[0].args[0].endswith("year=2026&month=11")
    assert mock_fetch.call_args_list[1].args[0].endswith("year=2026&month=10")


def test_fetch_newsletter_content_rejects_non_email_urls() -> None:
    client = _client()
    with pytest.raises(ValueError, match="expected /email/"):
        client.fetch_newsletter_content("https://alphasignal.ai/news/old-article")


def test_fetch_newsletter_content_extracts_issue_mail_html() -> None:
    client = _client()
    issue_url = "https://alphasignal.ai/email/ea54a22ef2221013"

    with patch.object(client, "_fetch_url", return_value=_load_fixture("email_issue.html")):
        content = client.fetch_newsletter_content(issue_url)

    assert 'data-type="title"' in content
    assert "doing more with less" in content
    assert "<h1" not in content


def test_fetch_url_wraps_http_status_errors() -> None:
    client = _client()
    response = httpx.Response(404, request=httpx.Request("GET", "https://alphasignal.ai/archive"))

    with patch(
        "backend.app.services.alphasignal.alphasignal_client.httpx.get",
        side_effect=httpx.HTTPStatusError("gone", request=response.request, response=response),
    ):
        with pytest.raises(RuntimeError, match="HTTP 404"):
            client._fetch_url("https://alphasignal.ai/archive")
