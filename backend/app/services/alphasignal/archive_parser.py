"""Parse AlphaSignal archive page entries."""

from __future__ import annotations

import hashlib
import logging
import re
from datetime import datetime
from html.parser import HTMLParser
from urllib.parse import urljoin

from shared.schemas.alphasignal import ArchiveEntry

logger = logging.getLogger(__name__)

ARCHIVE_BASE_URL = "https://alphasignal.ai"

_MONTH_NAMES = {
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}

_MONTH_HEADING_RE = re.compile(
    r"\b(" + "|".join(_MONTH_NAMES.keys()) + r")\s+(\d{4})\b",
    re.IGNORECASE,
)
_DAY_RE = re.compile(
    r"\b(" + "|".join(_MONTH_NAMES.keys()) + r")\s+(\d{1,2})\b",
    re.IGNORECASE,
)


def build_dedup_key(url: str, title: str, published_at: datetime) -> str:
    """Build a stable deduplication key for a publication."""
    normalized = f"{url}|{title.strip().lower()}|{published_at.isoformat()}"
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def is_email_issue_url(url: str) -> bool:
    """Return whether a URL points to an AlphaSignal /email/<id> edition."""
    return "/email/" in url


def extract_email_id_from_url(url: str) -> str | None:
    """Extract the edition id from an AlphaSignal /email/<id> URL."""
    match = re.search(r"/email/([^/?#]+)", url)
    if not match:
        return None
    email_id = match.group(1).strip()
    return email_id or None


class _ArchiveHTMLParser(HTMLParser):
    """Extract newsletter edition cards from the public archive HTML."""

    def __init__(self) -> None:
        super().__init__()
        self.entries: list[ArchiveEntry] = []
        self._current_year: int | None = None
        self._current_month: int | None = None
        self._in_month_heading = False
        self._month_heading_parts: list[str] = []
        self._in_link = False
        self._link_href: str | None = None
        self._link_depth = 0
        self._in_date = False
        self._date_parts: list[str] = []
        self._in_title = False
        self._title_parts: list[str] = []
        self._skip_nested_date_text = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        classes = (attr_map.get("class") or "").split()

        if tag == "h2" and "type-archive-month" in classes:
            self._in_month_heading = True
            self._month_heading_parts = []
            return

        if tag == "a" and not self._in_link:
            href = attr_map.get("href")
            if href and "/email/" in href:
                self._in_link = True
                self._link_href = href
                self._link_depth = 1
                self._in_date = False
                self._date_parts = []
                self._in_title = False
                self._title_parts = []
                return

        if self._in_link:
            if tag == "a":
                self._link_depth += 1
            if "type-archive-date" in classes:
                self._in_date = True
                self._date_parts = []
                self._skip_nested_date_text = False
            elif self._in_date and tag == "span":
                # Nested weekday span such as <span>Fri</span>
                self._skip_nested_date_text = True
            if "type-newsletter-card-title" in classes:
                self._in_title = True
                self._title_parts = []

    def handle_endtag(self, tag: str) -> None:
        if self._in_month_heading and tag == "h2":
            heading = " ".join(self._month_heading_parts)
            match = _MONTH_HEADING_RE.search(heading)
            if match:
                self._current_month = _MONTH_NAMES[match.group(1).lower()]
                self._current_year = int(match.group(2))
            self._in_month_heading = False
            self._month_heading_parts = []
            return

        if not self._in_link:
            return

        if self._in_date and tag == "span":
            if self._skip_nested_date_text:
                self._skip_nested_date_text = False
            else:
                self._in_date = False

        if self._in_title and tag == "span":
            self._in_title = False

        if tag == "a":
            self._link_depth -= 1
            if self._link_depth <= 0:
                self._flush_link()

    def handle_data(self, data: str) -> None:
        text = data.strip()
        if not text:
            return
        if self._in_month_heading:
            self._month_heading_parts.append(text)
            return
        if self._in_link and self._in_date and not self._skip_nested_date_text:
            self._date_parts.append(text)
            return
        if self._in_link and self._in_title:
            self._title_parts.append(text)

    def _flush_link(self) -> None:
        href = self._link_href
        title = " ".join(self._title_parts).strip()
        date_text = " ".join(self._date_parts).strip()
        self._in_link = False
        self._link_href = None
        self._link_depth = 0
        self._in_date = False
        self._in_title = False
        self._date_parts = []
        self._title_parts = []
        self._skip_nested_date_text = False

        if not href or not title or not date_text:
            return
        if self._current_year is None or self._current_month is None:
            logger.debug("Skipping archive row without month heading context: %s", title)
            return

        day_match = _DAY_RE.search(date_text)
        if not day_match:
            logger.debug("Skipping archive row with unparseable date %r: %s", date_text, title)
            return

        day = int(day_match.group(2))
        try:
            published_at = datetime(self._current_year, self._current_month, day)
        except ValueError:
            logger.debug("Skipping archive row with invalid calendar date: %s", date_text)
            return

        self.entries.append(
            ArchiveEntry(
                title=title,
                url=urljoin(ARCHIVE_BASE_URL + "/", href.lstrip("/")),
                published_at=published_at,
                raw_text=title,
            )
        )


_VOID_TAGS = frozenset(
    {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    }
)


class _IssueMailExtractor(HTMLParser):
    """Extract the inner HTML of the first div.issue-mail block."""

    def __init__(self) -> None:
        super().__init__()
        self._capturing = False
        self._depth = 0
        self._parts: list[str] = []
        self.html: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        classes = ((dict(attrs).get("class") or "").split())
        if not self._capturing and tag == "div" and "issue-mail" in classes:
            self._capturing = True
            self._depth = 1
            return

        if not self._capturing:
            return

        attr_text = "".join(
            f" {name}" if value is None else f' {name}="{value}"' for name, value in attrs
        )
        self._parts.append(f"<{tag}{attr_text}>")
        # Void elements have no end tag; do not deepen the stack for them.
        if tag.lower() not in _VOID_TAGS:
            self._depth += 1

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if not self._capturing:
            return
        attr_text = "".join(
            f" {name}" if value is None else f' {name}="{value}"' for name, value in attrs
        )
        self._parts.append(f"<{tag}{attr_text} />")

    def handle_endtag(self, tag: str) -> None:
        if not self._capturing:
            return
        if tag.lower() in _VOID_TAGS:
            return
        self._depth -= 1
        if self._depth == 0:
            self._capturing = False
            self.html = "".join(self._parts).strip() or None
            return
        self._parts.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        if self._capturing and self._depth > 0:
            self._parts.append(data)

    def handle_entityref(self, name: str) -> None:
        if self._capturing and self._depth > 0:
            self._parts.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        if self._capturing and self._depth > 0:
            self._parts.append(f"&#{name};")


def parse_archive_html(
    content: str,
    base_url: str = ARCHIVE_BASE_URL,
) -> list[ArchiveEntry]:
    """Parse archive entries from public AlphaSignal archive HTML."""
    parser = _ArchiveHTMLParser()
    parser.feed(content)
    parser.close()

    entries = parser.entries
    if base_url.rstrip("/") != ARCHIVE_BASE_URL.rstrip("/"):
        rewritten: list[ArchiveEntry] = []
        for entry in entries:
            path = entry.url.split("alphasignal.ai", 1)[-1]
            rewritten.append(
                ArchiveEntry(
                    title=entry.title,
                    url=urljoin(base_url.rstrip("/") + "/", path.lstrip("/")),
                    published_at=entry.published_at,
                    raw_text=entry.raw_text,
                )
            )
        entries = rewritten

    sorted_entries = sorted(entries, key=lambda item: item.published_at, reverse=True)
    logger.info("Parsed %d archive entries from HTML", len(sorted_entries))
    return sorted_entries


def extract_issue_html_from_page(content: str) -> str | None:
    """Extract the newsletter email HTML from a rendered /email/<id> page."""
    parser = _IssueMailExtractor()
    parser.feed(content)
    parser.close()
    return parser.html


def parse_archive_entries(content: str, base_url: str = ARCHIVE_BASE_URL) -> list[ArchiveEntry]:
    """Parse archive entries from AlphaSignal archive HTML."""
    stripped = content.strip()
    if "<" not in stripped or ">" not in stripped:
        logger.warning("Expected HTML archive listing from AlphaSignal archive page")
        return []

    return parse_archive_html(stripped, base_url=base_url)
