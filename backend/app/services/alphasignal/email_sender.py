"""SMTP email delivery for AlphaSignal digests."""

from __future__ import annotations

import logging
import socket
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from backend.app.core.config import Settings, get_settings
from backend.app.services.tracing import traceable_step

logger = logging.getLogger(__name__)

_SMTP_TIMEOUT_SECONDS = 30


class IPv4SMTP(smtplib.SMTP):
    """SMTP client that connects over IPv4 only.

    Avoids errno 101 (Network is unreachable) on hosts that resolve AAAA for
    the SMTP server but have no working IPv6 route (common in k3s pods).
    """

    def _get_socket(self, host: str, port: int, timeout: float | None):
        if timeout is not None and not timeout:
            raise ValueError("Non-blocking socket (timeout=0) is not supported")
        infos = socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_STREAM)
        last_error: OSError | None = None
        for family, socktype, proto, _, sockaddr in infos:
            sock: socket.socket | None = None
            try:
                sock = socket.socket(family, socktype, proto)
                if timeout is not socket._GLOBAL_DEFAULT_TIMEOUT:  # noqa: SLF001
                    sock.settimeout(timeout)
                if self.source_address:
                    sock.bind(self.source_address)
                sock.connect(sockaddr)
                return sock
            except OSError as exc:
                last_error = exc
                if sock is not None:
                    sock.close()
        if last_error is not None:
            raise last_error
        raise OSError(f"getaddrinfo returned no IPv4 addresses for {host}:{port}")


class SmtpEmailSender:
    """Send summary emails through generic SMTP."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    @traceable_step("smtp_send_email")
    def send(self, subject: str, body: str) -> None:
        """Send a plain-text email to the configured recipient."""
        message = MIMEMultipart()
        message["From"] = self.settings.email_from
        message["To"] = self.settings.email_to
        message["Subject"] = subject
        message.attach(MIMEText(body, "plain", "utf-8"))

        logger.info("Sending email to %s with subject: %s", self.settings.email_to, subject)
        with IPv4SMTP(
            self.settings.smtp_host,
            self.settings.smtp_port,
            timeout=_SMTP_TIMEOUT_SECONDS,
        ) as server:
            if self.settings.smtp_use_tls:
                server.starttls()
            server.login(self.settings.smtp_user, self.settings.smtp_password)
            server.sendmail(
                self.settings.email_from,
                [self.settings.email_to],
                message.as_string(),
            )
        logger.info("Email sent successfully")
