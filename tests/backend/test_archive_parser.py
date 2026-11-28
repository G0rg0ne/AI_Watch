"""Tests for archive HTML parsing."""

from datetime import datetime
from pathlib import Path

from backend.app.services.alphasignal.archive_parser import (
    build_dedup_key,
    extract_issue_html_from_page,
    is_email_issue_url,
    parse_archive_entries,
)

FIXTURES = Path(__file__).parent / "fixtures"


def _load_fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_parse_archive_html_extracts_email_editions() -> None:
    entries = parse_archive_entries(_load_fixture("archive_month.html"))
    assert len(entries) == 3
    assert entries[0].url == "https://alphasignal.ai/email/ea54a22ef2221013"
    assert "Qwen3.5-9B" in entries[0].title
    assert entries[0].published_at == datetime(2026, 11, 27)
    assert entries[0].published_at > entries[1].published_at > entries[2].published_at
    assert entries[2].url == "https://alphasignal.ai/email/cfd1f7543ce02e1b"


def test_parse_archive_entries_returns_empty_for_non_html() -> None:
    assert parse_archive_entries('{"data": []}') == []


def test_build_dedup_key_is_stable() -> None:
    published_at = datetime(2026, 5, 29, 19, 59, 48)
    key_a = build_dedup_key("https://alphasignal.ai/a", "Title", published_at)
    key_b = build_dedup_key("https://alphasignal.ai/a", "Title", published_at)
    key_c = build_dedup_key("https://alphasignal.ai/b", "Title", published_at)
    assert key_a == key_b
    assert key_a != key_c


def test_is_email_issue_url() -> None:
    assert is_email_issue_url("https://alphasignal.ai/email/ea54a22ef2221013") is True
    assert is_email_issue_url("https://alphasignal.ai/news/old-article") is False


def test_extract_issue_html_from_page() -> None:
    html = extract_issue_html_from_page(_load_fixture("email_issue.html"))
    assert html is not None
    assert 'data-type="title"' in html
    assert "Qwen3.5-9B" in html or "doing more with less" in html
    assert "issue-mail" not in html or "data-type" in html
