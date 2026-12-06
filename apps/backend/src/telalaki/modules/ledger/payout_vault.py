"""Encryption of payout account numbers (DOC-18 §6: sensitive fields are envelope-encrypted).

The full number is decrypted only to build the transfer file for an executed batch; every
other view shows the last four digits.
"""

import uuid
from typing import Annotated

from fastapi import Depends

from telalaki.core.config import Settings
from telalaki.core.deps import SettingsDep
from telalaki.core.security.field_encryption import FieldEncryptor, aad_for
from telalaki.core.security.field_encryption import (
    field_encryptor_from_settings as _encryptor,
)


class PayoutVault:
    def __init__(self, encryptor: FieldEncryptor) -> None:
        self._encryptor = encryptor

    def seal(self, method_id: uuid.UUID, account_number: str) -> bytes:
        return self._encryptor.encrypt(
            account_number.encode("ascii"),
            aad_for("payout_methods", "account_number_enc", str(method_id)),
        )

    def open(self, method_id: uuid.UUID, sealed: bytes) -> str:
        return self._encryptor.decrypt(
            sealed, aad_for("payout_methods", "account_number_enc", str(method_id))
        ).decode("ascii")


def payout_vault_from_settings(settings: Settings) -> PayoutVault:
    return PayoutVault(_encryptor(settings))


def payout_vault(settings: SettingsDep) -> PayoutVault:
    return payout_vault_from_settings(settings)


PayoutVaultDep = Annotated[PayoutVault, Depends(payout_vault)]
