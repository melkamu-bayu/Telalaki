"""SMS one-time codes (FR-AUTH-01/02, DOC-18 §3).

Codes are 6 digits from a CSPRNG. Only HMAC-SHA256(pepper, challenge_id || code) is
stored; binding the challenge id means a hash cannot be replayed for another challenge.
Comparison is constant-time.
"""

import hashlib
import hmac
import secrets
import uuid

CODE_LENGTH = 6
MIN_PEPPER_BYTES = 32


class OtpHasher:
    def __init__(self, pepper: bytes) -> None:
        if len(pepper) < MIN_PEPPER_BYTES:
            raise ValueError(f"OTP pepper must be at least {MIN_PEPPER_BYTES} bytes")
        self._pepper = pepper

    @staticmethod
    def generate_code() -> str:
        return f"{secrets.randbelow(10**CODE_LENGTH):0{CODE_LENGTH}d}"

    def hash(self, challenge_id: uuid.UUID, code: str) -> str:
        message = challenge_id.bytes + code.encode("ascii")
        return hmac.new(self._pepper, message, hashlib.sha256).hexdigest()

    def verify(self, challenge_id: uuid.UUID, code: str, stored_hash: str) -> bool:
        if len(code) != CODE_LENGTH or not code.isdigit():
            # Still compute a hash so timing does not reveal the format check.
            self.hash(challenge_id, "0" * CODE_LENGTH)
            return False
        return hmac.compare_digest(self.hash(challenge_id, code), stored_hash)
