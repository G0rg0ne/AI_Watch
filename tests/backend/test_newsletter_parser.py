"""Tests for newsletter parsing."""

from datetime import datetime

from backend.app.services.alphasignal.newsletter_parser import parse_newsletter
from shared.schemas.alphasignal import ArchiveEntry


def _entry() -> ArchiveEntry:
    return ArchiveEntry(
        title="🤖 Sample Newsletter",
        url="https://alphasignal.ai/newsletter/sample",
        published_at=datetime(2026, 5, 29, 19, 59, 48),
    )


SAMPLE_NEWSLETTER_TEXT = """
# In Today's Signal
OpenAI launches new model
Anthropic releases Claude update

# The Rest of Today's Signal
## Google DeepMind breakthrough
Researchers achieved a major benchmark improvement in reasoning tasks.
https://example.com/deepmind-story

## Meta open-sources new framework
Meta released a lightweight training framework for edge deployment.
Read more: https://example.com/meta-framework
"""


def test_parse_newsletter_plaintext_sections() -> None:
    digest = parse_newsletter(_entry(), SAMPLE_NEWSLETTER_TEXT)
    assert len(digest.highlights) >= 2
    assert len(digest.detailed_items) >= 2
    assert any("DeepMind" in item.title for item in digest.detailed_items)
    assert any(item.detail_url for item in digest.detailed_items)


SAMPLE_NEWSLETTER_HTML = """
<html>
<body>
<h2>In Today's Signal</h2>
<h3>OpenAI launches new model</h3>
<h3>Anthropic releases Claude update</h3>
<h2>The Rest of Today's Signal</h2>
<h3>Google DeepMind breakthrough</h3>
<p>Researchers achieved a major benchmark improvement in reasoning tasks.</p>
<a href="https://example.com/deepmind-story">Read more</a>
</body>
</html>
"""


def test_parse_newsletter_html() -> None:
    digest = parse_newsletter(_entry(), SAMPLE_NEWSLETTER_HTML)
    assert digest.highlights
    assert digest.detailed_items
    detailed = digest.detailed_items[0]
    assert "DeepMind" in detailed.title
    assert detailed.summary is not None


SAMPLE_EMAIL_TABLE_HTML = """
<table>
  <tr><td data-type="label">In Today's Signal</td></tr>
  <tr>
    <td data-type="title">
      <a href="https://example.com/qwen">LM Studio Brings Qwen3.5-9B</a>
    </td>
  </tr>
  <tr><td data-type="subtitle">TOP MODEL</td></tr>
  <tr><td data-type="label">The Rest of Today's Signal</td></tr>
  <tr>
    <td data-type="title">
      <a href="https://example.com/dfly2">Tencent open-sources DFly2</a>
    </td>
  </tr>
  <tr>
    <td data-type="body">DFly2 reuses memory for 4.2x speed gains.</td>
  </tr>
  <tr><td data-type="title">You are not getting all of AlphaSignal.</td></tr>
  <tr><td data-type="body">Upgrade to PRO for personalized picks.</td></tr>
  <tr><td data-type="button"><a href="https://alphasignal.ai/pro">Unlock everything</a></td></tr>
  <tr><td data-type="title">PRO can be expensed</td></tr>
</table>
"""


def test_parse_newsletter_email_table_data_types_skips_upsell() -> None:
    digest = parse_newsletter(_entry(), SAMPLE_EMAIL_TABLE_HTML)
    assert any("Qwen3.5-9B" in item.title for item in digest.highlights)
    assert any("DFly2" in item.title for item in digest.detailed_items)
    detailed = next(item for item in digest.detailed_items if "DFly2" in item.title)
    assert detailed.summary is not None
    assert "4.2x" in detailed.summary
    assert detailed.detail_url == "https://example.com/dfly2"
    all_titles = [item.title for item in digest.highlights + digest.detailed_items]
    assert not any("not getting all" in title.lower() for title in all_titles)
    assert not any("expensed" in title.lower() for title in all_titles)
