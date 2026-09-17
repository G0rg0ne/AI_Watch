"""Tests for archive parsing."""

import json
from datetime import datetime

from backend.app.services.alphasignal.archive_parser import (
    build_dedup_key,
    build_news_article_slug,
    build_news_article_url,
    extract_article_html_from_detail_api,
    extract_article_html_from_page,
    extract_news_slug_from_url,
    parse_archive_entries,
    sanitize_json_payload,
)

SAMPLE_OFFICIAL_NEWS_API_JSON = """
{
  "metadata": {"total_records": 2, "total_pages": 1, "current_page": 1, "limit": 10},
  "data": [
    {
      "news_id": "eb246d3a-921a-4a55-9e5b-dd318647604d",
      "title": "Anthropic's Claude Beats ChemDraw at Reading Molecular Spectra Without Chemistry Training",
      "slug": "anthropic-s-claude-beats-chemdraw-at-reading-molecular-spectra-without",
      "publish_time": "2026-06-05T19:27:21.000Z"
    },
    {
      "news_id": "a6913e64-22c0-4f7a-a249-d3b18c8beb85",
      "title": "OpenAI's Codex Gains a Personal Dashboard Tracking Your Token Usage",
      "slug": "openai-s-codex-gains-a-personal-dashboard-tracking-your-token-usage",
      "publish_time": "2026-06-04T23:16:03.000Z"
    }
  ]
}
"""

SAMPLE_ARTICLE_PAGE_HTML = (
    '<script>"articleDetails":{"html_text":"\\u003cp\\u003eArticle body\\u003c/p\\u003e",'
    '"summary_html":"\\u003cul\\u003e\\u003cli\\u003eTakeaway one\\u003c/li\\u003e\\u003c/ul\\u003e"}'
    "</script>"
)


def test_parse_official_news_api_json_builds_news_urls() -> None:
    entries = parse_archive_entries(SAMPLE_OFFICIAL_NEWS_API_JSON)
    assert len(entries) == 2
    assert entries[0].url == (
        "https://alphasignal.ai/news/"
        "anthropic-s-claude-beats-chemdraw-at-reading-molecular-spectra-without"
    )
    assert entries[0].published_at > entries[1].published_at
    assert "Anthropic's Claude" in entries[0].title


def test_parse_official_news_api_prefers_api_slug_over_title_truncation() -> None:
    """Long titles must use the official API slug, not a mid-word 70-char cut."""
    payload = """
    {
      "metadata": {"total_records": 1, "total_pages": 1, "current_page": 1, "limit": 1},
      "data": [
        {
          "news_id": "6857db7a-4505-44e6-9575-1e4807c1cae0",
          "title": "Google's Gemini Enterprise Agent Platform Now Catches Silent AI Failures in Production",
          "slug": "google-s-gemini-enterprise-agent-platform-now-catches-silent-ai-failures-in",
          "publish_time": "2026-07-31T17:15:02.000Z"
        }
      ]
    }
    """
    entries = parse_archive_entries(payload)
    assert len(entries) == 1
    assert entries[0].url == (
        "https://alphasignal.ai/news/"
        "google-s-gemini-enterprise-agent-platform-now-catches-silent-ai-failures-in"
    )
    # Title-derived truncation would wrongly end mid-word at "...failur"
    assert "failur/" not in entries[0].url + "/"
    assert entries[0].url.endswith("failures-in")


def test_parse_official_news_api_falls_back_to_title_slug_when_missing() -> None:
    payload = """
    {
      "metadata": {"total_records": 1, "total_pages": 1, "current_page": 1, "limit": 1},
      "data": [
        {
          "news_id": "a6913e64-22c0-4f7a-a249-d3b18c8beb85",
          "title": "OpenAI's Codex Gains a Personal Dashboard",
          "publish_time": "2026-06-04T23:16:03.000Z"
        }
      ]
    }
    """
    entries = parse_archive_entries(payload)
    assert len(entries) == 1
    assert entries[0].url == (
        "https://alphasignal.ai/news/openai-s-codex-gains-a-personal-dashboard"
    )


def test_parse_archive_entries_returns_empty_for_non_json() -> None:
    assert parse_archive_entries("<html></html>") == []


def test_build_dedup_key_is_stable() -> None:
    published_at = datetime(2026, 5, 29, 19, 59, 48)
    key_a = build_dedup_key("https://alphasignal.ai/a", "Title", published_at)
    key_b = build_dedup_key("https://alphasignal.ai/a", "Title", published_at)
    key_c = build_dedup_key("https://alphasignal.ai/b", "Title", published_at)
    assert key_a == key_b
    assert key_a != key_c


def test_build_news_article_slug_truncates_to_70_chars() -> None:
    title = (
        "Anthropic's Claude Beats ChemDraw at Reading Molecular Spectra "
        "Without Chemistry Training"
    )
    slug = build_news_article_slug(title)
    assert len(slug) == 70
    assert slug == "anthropic-s-claude-beats-chemdraw-at-reading-molecular-spectra-without"


def test_build_news_article_url_uses_official_news_path() -> None:
    url = build_news_article_url("OpenAI's Codex Gains a Personal Dashboard")
    assert url == (
        "https://alphasignal.ai/news/openai-s-codex-gains-a-personal-dashboard"
    )


def test_extract_news_slug_from_url() -> None:
    url = (
        "https://alphasignal.ai/news/cursor-s-design-mode-lets-you-point-draw-and-talk-ui-edits-into-code"
    )
    assert extract_news_slug_from_url(url) == (
        "cursor-s-design-mode-lets-you-point-draw-and-talk-ui-edits-into-code"
    )


def test_extract_article_html_from_detail_api() -> None:
    payload = {
        "success": True,
        "data": {
            "articleDetails": {
                "summary_html": "<ul><li>Takeaway one</li></ul>",
                "html_text": "<p>Article body</p>",
            }
        },
    }
    html = extract_article_html_from_detail_api(payload)
    assert html is not None
    assert "<li>Takeaway one</li>" in html
    assert "<p>Article body</p>" in html


def test_extract_article_html_from_detail_api_content_shape() -> None:
    """Current detail API puts HTML under data.content, not articleDetails."""
    payload = {
        "success": True,
        "data": {
            "content": {
                "summary_html": "<ul><li>Takeaway one</li></ul>",
                "html": "<p>Article body</p>",
                "markdown": "# ignored",
            }
        },
    }
    html = extract_article_html_from_detail_api(payload)
    assert html is not None
    assert "<li>Takeaway one</li>" in html
    assert "<p>Article body</p>" in html


def test_sanitize_json_payload_preserves_valid_double_backslash_underscore() -> None:
    """Valid JSON ``\\\\_`` (escaped backslash + underscore) must still parse."""
    # In a Python string, '\\\\_' is the JSON source characters \\_
    raw = '{"cell":"INVALID\\\\_REQUEST"}'
    sanitized = sanitize_json_payload(raw)
    payload = json.loads(sanitized)
    assert payload["cell"] == "INVALID\\_REQUEST"


def test_sanitize_json_payload_fixes_invalid_single_backslash_underscore() -> None:
    """Invalid markdown-style ``\\_`` alone should be repaired to ``_``."""
    # Build a string that contains the two characters \ and _ (invalid JSON escape)
    raw = '{"title":"foo\\_bar"}'
    assert "\\_" in raw
    sanitized = sanitize_json_payload(raw)
    payload = json.loads(sanitized)
    assert payload["title"] == "foo_bar"


def test_extract_article_html_from_page_decodes_nextjs_payload() -> None:
    html = extract_article_html_from_page(SAMPLE_ARTICLE_PAGE_HTML)
    assert html is not None
    assert "<li>Takeaway one</li>" in html
    assert "<p>Article body</p>" in html
