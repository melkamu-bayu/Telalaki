"""Trip secrets: the 4-digit delivery code and the public tracking token (DOC-18 §6).

The delivery code is stored twice: an HMAC to verify what the driver enters, and an
envelope-encrypted copy so the customer app can show it. The HMAC is keyed with the OTP
pepper under its own domain label and bound to the trip id. Only a hash of the tracking
token is stored; the token is sent once, in the receiver's SMS on assignment.
"""

import base64
import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends

from telalaki.core.config import Settings
from telalaki.core.deps import SettingsDep
from telalaki.core.security.field_encryption import FieldEncryptor, aad_for
from telalaki.core.security.field_encryption import (
    field_encryptor_from_settings as _encryptor,
)
from telalaki.core.security.tokens import hash_token, new_token

CODE_DIGITS = 4
_DOMAIN = b"telalaki.delivery-code.v1:"


@dataclass(frozen=True)
class DeliveryCode:
    hash: str
    encrypted: str


class TripSecrets:
    def __init__(self, pepper: bytes, encryptor: FieldEncryptor) -> None:
        if len(pepper) < 32:
            raise ValueError("pepper must be at least 32 bytes")
        self._pepper = pepper
        self._encryptor = encryptor

    def _hash(self, trip_id: uuid.UUID, code: str) -> str:
        message = _DOMAIN + trip_id.bytes + code.encode("ascii")
        return hmac.new(self._pepper, message, hashlib.sha256).hexdigest()

    def new_delivery_code(self, trip_id: uuid.UUID) -> DeliveryCode:
        code = f"{secrets.randbelow(10**CODE_DIGITS):0{CODE_DIGITS}d}"
        ciphertext = self._encryptor.encrypt(
            code.encode("ascii"), aad_for("trips", "delivery_code_encrypted", str(trip_id))
        )
        return DeliveryCode(self._hash(trip_id, code), base64.b64encode(ciphertext).decode())

    def verify_delivery_code(self, trip_id: uuid.UUID, code: str, stored_hash: str) -> bool:
        candidate = code if len(code) == CODE_DIGITS and code.isdigit() else "0" * CODE_DIGITS
        ok = hmac.compare_digest(self._hash(trip_id, candidate), stored_hash)
        return ok and candidate == code

    def reveal_delivery_code(self, trip_id: uuid.UUID, encrypted: str) -> str:
        plaintext = self._encryptor.decrypt(
            base64.b64decode(encrypted), aad_for("trips", "delivery_code_encrypted", str(trip_id))
        )
        return plaintext.decode("ascii")

    def seal_tracking_token(self, trip_id: uuid.UUID, token: str) -> str:
        """The token encrypted for the notification worker, which puts it in the receiver's
        SMS; it never appears in clear text in the database."""
        ciphertext = self._encryptor.encrypt(
            token.encode("ascii"), aad_for("outbox", "tracking_token", str(trip_id))
        )
        return base64.b64encode(ciphertext).decode()

    def open_tracking_token(self, trip_id: uuid.UUID, sealed: str) -> str:
        plaintext = self._encryptor.decrypt(
            base64.b64decode(sealed), aad_for("outbox", "tracking_token", str(trip_id))
        )
        return plaintext.decode("ascii")

    @staticmethod
    def new_tracking_token() -> tuple[str, str]:
        """(token, hash). The token is given out once; only the hash is stored."""
        token = new_token()
        return token, hash_token(token)


def trip_secrets_from_settings(settings: Settings) -> TripSecrets:
    if settings.otp_pepper is None:
        raise RuntimeError("OTP_PEPPER is not set")
    return TripSecrets(settings.otp_pepper.get_secret_value().encode("utf-8"), _encryptor(settings))


def trip_secrets(settings: SettingsDep) -> TripSecrets:
    return trip_secrets_from_settings(settings)


TripSecretsDep = Annotated[TripSecrets, Depends(trip_secrets)]
