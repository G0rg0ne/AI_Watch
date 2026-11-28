"""HTTP client for fetching AlphaSignal archive and newsletter content."""

from __future__ import annotations

import logging
from calendar import monthrange
from datetime import date

import httpx

from backend.app.core.config import Settings, get_settings
from backend.app.services.alphasignal.archive_parser import (
    extract_issue_html_from_page,
    is_email_issue_url,
)
from backend.app.services.tracing import traceable_step

logger = logging.getLogger(__name__)

_DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Origin": "https://alphasignal.ai",
    "Referer": "https://alphasignal.ai/",
}


class AlphaSignalClient:
    """Fetch archive listings and edition content from AlphaSignal."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def _fetch_url(self, url: str) -> str:
        """Fetch a URL directly via httpx GET."""
        logger.info("Fetching AlphaSignal: %s", url)
        try:
            response = httpx.get(
                url,
                timeout=30.0,
                follow_redirects=True,
                headers=_DEFAULT_HEADERS,
            )
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code if exc.response is not None else "unknown"
            raise RuntimeError(
                f"AlphaSignal request failed with HTTP {status} for {url}"
            ) from exc
        except httpx.HTTPError as exc:
            raise RuntimeError(f"AlphaSignal request failed for {url}: {exc}") from exc
        return response.text.strip()

    def _archive_month_url(self, year: int, month: int) -> str:
        """Build the archive URL for one calendar month."""
        base = self.settings.alphasignal_archive_url.rstrip("/")
        return f"{base}?year={year}&month={month}"

    @staticmethod
    def _iter_months(start: date, end: date) -> list[tuple[int, int]]:
        """Return (year, month) pairs from start month through end month inclusive."""
        months: list[tuple[int, int]] = []
        year, month = start.year, start.month
        while (year, month) <= (end.year, end.month):
            months.append((year, month))
            if month == 12:
                year += 1
                month = 1
            else:
                month += 1
        return months

    @traceable_step("alphasignal_fetch_archive_html")
    def fetch_archive_listing(self, start_date: date | None = None) -> str:
        """Fetch archive listing HTML, paginating by month when needed for backfill."""
        today = date.today()
        if start_date is None:
            months = [(today.year, today.month)]
        else:
            # Walk from the start-date month through the current month.
            months = self._iter_months(date(start_date.year, start_date.month, 1), today)

        pages: list[str] = []
        # Fetch newest months first so recent editions appear earlier in the payload.
        for year, month in reversed(months):
            url = self._archive_month_url(year, month)
            pages.append(self._fetch_url(url))
            # Stop early once we have reached months before the cutoff window.
            if start_date is not None:
                last_day = monthrange(year, month)[1]
                month_end = date(year, month, last_day)
                if month_end < start_date:
                    break

        logger.info("Fetched %d AlphaSignal archive month page(s)", len(pages))
        return "\n".join(pages)

    @traceable_step("alphasignal_fetch_newsletter_html")
    def fetch_newsletter_content(self, newsletter_url: str) -> str:
        """Fetch edition HTML from a public AlphaSignal /email/<id> page."""
        if not is_email_issue_url(newsletter_url):
            raise ValueError(
                f"Unsupported AlphaSignal URL (expected /email/...): {newsletter_url}"
            )

        page_html = self._fetch_url(newsletter_url)
        issue_html = extract_issue_html_from_page(page_html)
        if not issue_html:
            raise RuntimeError(
                f"No issue-mail HTML found on AlphaSignal edition page: {newsletter_url}"
            )
        return issue_html
