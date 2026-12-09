"""Email delivery (DOC-17 §7). Bodies carry links to authenticated pages, never sensitive
data. The production provider is chosen in Phase 6; no adapter fakes success."""

import asyncio
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Protocol

from telalaki.core.config import Environment, Settings
from telalaki.core.ids import uuid7


class EmailDeliveryError(Exception):
    pass


class EmailConfigError(RuntimeError):
    pass


class EmailSender(Protocol):
    async def send(self, to: str, subject: str, text: str) -> str: ...


@dataclass(frozen=True)
class LocalMailpitEmail:
    """LOCAL DEVELOPMENT ONLY: delivers to the local Mailpit inbox."""

    host: str
    port: int
    sender: str

    def _send_sync(self, to: str, subject: str, text: str, message_id: str) -> None:
        msg = EmailMessage()
        msg["From"] = self.sender
        msg["To"] = to
        msg["Subject"] = subject
        msg["X-Telalaki-Message-Id"] = message_id
        msg.set_content(text)
        with smtplib.SMTP(self.host, self.port, timeout=5) as smtp:
            smtp.send_message(msg)

    async def send(self, to: str, subject: str, text: str) -> str:
        message_id = f"local-{uuid7()}"
        try:
            await asyncio.to_thread(self._send_sync, to, subject, text, message_id)
        except OSError as exc:
            raise EmailDeliveryError("local Mailpit SMTP unavailable") from exc
        return message_id


def email_sender_from_settings(settings: Settings) -> EmailSender:
    if settings.email_provider == "local_mailpit":
        if settings.telalaki_env not in (Environment.LOCAL, Environment.TEST):
            raise EmailConfigError("local_mailpit email is allowed only in local/test")
        return LocalMailpitEmail(
            settings.local_smtp_host, settings.local_smtp_port, settings.email_from
        )
    raise EmailConfigError(
        f"Email provider {settings.email_provider!r} is not available: the production provider "
        "(DOC-17 §7) is chosen in Phase 6. Set EMAIL_PROVIDER=local_mailpit for local use."
    )


__all__ = [
    "EmailConfigError",
    "EmailDeliveryError",
    "EmailSender",
    "LocalMailpitEmail",
    "email_sender_from_settings",
]
