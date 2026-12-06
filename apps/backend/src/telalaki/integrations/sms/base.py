from typing import Protocol


class SmsDeliveryError(Exception):
    """The provider did not accept the message."""


class SmsConfigError(RuntimeError):
    """No usable SMS provider is configured for this environment."""


class SmsSender(Protocol):
    async def send(self, phone_e164: str, text: str) -> str:
        """Send ``text``; return the provider message id. Raise SmsDeliveryError on failure."""
        ...
