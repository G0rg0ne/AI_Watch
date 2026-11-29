"""Resend HTTP API email delivery for AlphaSignal digests."""

from __future__ import annotations

import logging

import httpx

from backend.app.core.config import Settings, get_settings
from backend.app.services.tracing import traceable_step

logger = logging.getLogger(__name__)

_RESEND_API_URL = "https://api.resend.com/emails"
_RESEND_TIMEOUT_SECONDS = 30.0


class ResendEmailSender:
    """Send summary emails through the Resend HTTPS API."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    @traceable_step("resend_send_email")
    def send(self, subject: str, body: str) -> None:
        """Send a plain-text email to the configured recipient."""
        env = self.settings.app_env
        tagged_subject = subject if env == "prod" else f"[{env.upper()}] {subject}"
        logger.info("Sending email to %s with subject: %s", self.settings.email_to, tagged_subject)
        response = httpx.post(
            _RESEND_API_URL,
            headers={
                "Authorization": f"Bearer {self.settings.resend_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "from": self.settings.email_from,
                "to": [self.settings.email_to],
                "subject": tagged_subject,
                "text": body,
                "tags": [
                    {"name": "env", "value": env},
                    {"name": "app", "value": "ai_watch"},
                ],
            },
            timeout=_RESEND_TIMEOUT_SECONDS,
        )
        if response.is_error:
            raise RuntimeError(
                f"Resend API error {response.status_code}: {response.text}"
            )
        logger.info("Email sent successfully")
