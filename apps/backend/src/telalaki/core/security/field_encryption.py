"""Field-level encryption for secrets stored in the database (DOC-18 §6), e.g. admin TOTP
secrets and the trip delivery code.

AES-256-GCM with associated data (AAD) that binds a ciphertext to its column and row, so a
value cannot be copied to another row. Ciphertext format: version(1) | key_id_len(1) |
key_id | nonce(12) | ciphertext+tag.

Key provider: only the LOCAL provider exists, and it is refused outside local/test.
The staging/production provider (Vault transit or the hosting secret manager) depends on a
pending Owner decision; until it exists those environments fail to start instead of using
a weaker fallback.
"""

import base64
import os
from typing import Protocol

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from telalaki.core.config import Environment, Settings

FORMAT_VERSION = 1
NONCE_BYTES = 12


class FieldEncryptionError(Exception):
    pass


class FieldEncryptionConfigError(RuntimeError):
    pass


class FieldEncryptor(Protocol):
    def encrypt(self, plaintext: bytes, aad: bytes) -> bytes: ...

    def decrypt(self, ciphertext: bytes, aad: bytes) -> bytes: ...


class LocalAesGcmEncryptor:
    """Key from FIELD_ENCRYPTION_LOCAL_KEY. Local development and tests only."""

    def __init__(self, key: bytes, key_id: str = "local-1") -> None:
        if len(key) != 32:
            raise FieldEncryptionConfigError("local field-encryption key must be 32 bytes")
        if not key_id or len(key_id.encode()) > 255:
            raise FieldEncryptionConfigError("invalid key id")
        self._aead = AESGCM(key)
        self._key_id = key_id.encode("ascii")

    def encrypt(self, plaintext: bytes, aad: bytes) -> bytes:
        nonce = os.urandom(NONCE_BYTES)
        header = bytes([FORMAT_VERSION, len(self._key_id)]) + self._key_id
        return header + nonce + self._aead.encrypt(nonce, plaintext, header + aad)

    def decrypt(self, ciphertext: bytes, aad: bytes) -> bytes:
        try:
            version, key_len = ciphertext[0], ciphertext[1]
            header = ciphertext[: 2 + key_len]
            key_id = header[2:]
            nonce = ciphertext[2 + key_len : 2 + key_len + NONCE_BYTES]
            body = ciphertext[2 + key_len + NONCE_BYTES :]
        except IndexError as exc:
            raise FieldEncryptionError("malformed ciphertext") from exc
        if version != FORMAT_VERSION or key_id != self._key_id or len(nonce) != NONCE_BYTES:
            raise FieldEncryptionError("unsupported ciphertext version or key")
        try:
            return self._aead.decrypt(nonce, body, header + aad)
        except Exception as exc:  # InvalidTag: tampered data or wrong AAD
            raise FieldEncryptionError("decryption failed") from exc


def aad_for(table: str, column: str, row_id: str) -> bytes:
    return f"{table}.{column}:{row_id}".encode()


def field_encryptor_from_settings(settings: Settings) -> FieldEncryptor:
    if settings.telalaki_env not in (Environment.LOCAL, Environment.TEST):
        raise FieldEncryptionConfigError(
            "No field-encryption key provider is configured for "
            f"{settings.telalaki_env.value}: the local key is allowed only in local/test, and "
            "the production provider (Vault transit or secret manager) is pending a decision."
        )
    if settings.field_encryption_local_key is None:
        raise FieldEncryptionConfigError("FIELD_ENCRYPTION_LOCAL_KEY is not set (run `make env`)")
    raw = settings.field_encryption_local_key.get_secret_value()
    try:
        key = base64.b64decode(raw, validate=True)
    except ValueError as exc:
        raise FieldEncryptionConfigError("FIELD_ENCRYPTION_LOCAL_KEY must be base64") from exc
    return LocalAesGcmEncryptor(key)
