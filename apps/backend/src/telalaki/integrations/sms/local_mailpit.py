"""LOCAL DEVELOPMENT ONLY: delivers SMS text as an email to the local Mailpit inbox
(http://localhost:8025) so developers can read OTP codes. Nothing reaches a phone.
Refused outside local/test by :func:`telalaki.integrations.sms.sms_sender_from_settings`.
"""

import asyncio
import smtplib
from email.message import EmailMessage

from telalaki.core.ids import uuid7
from telalaki.integrations.sms.base import SmsDeliveryError


class LocalMailpitSms:
    def __init__(self, host: str, port: int) -> None:
        self._host = host
        self._port = port

    def _send_sync(self, phone_e164: str, text: str, message_id: str) -> None:
        msg = EmailMessage()
        msg["From"] = "sms-gateway@telalaki.local"
        msg["To"] = f"{phone_e164.lstrip('+')}@sms.telalaki.local"
        msg["Subject"] = f"[LOCAL SMS] to {phone_e164}"
        msg["X-Telalaki-Message-Id"] = message_id
        msg.set_content(text)
        with smtplib.SMTP(self._host, self._port, timeout=5) as smtp:
            smtp.send_message(msg)

    async def send(self, phone_e164: str, text: str) -> str:
        message_id = f"local-{uuid7()}"
        try:
            await asyncio.to_thread(self._send_sync, phone_e164, text, message_id)
        except OSError as exc:
            raise SmsDeliveryError("local Mailpit SMTP unavailable") from exc
        return message_id
