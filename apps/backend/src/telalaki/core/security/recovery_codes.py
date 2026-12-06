"""Admin MFA recovery codes (DOC-18 §3): 10 per enrolment, shown once, stored as
HMAC-SHA256(pepper, admin_id || normalized code). Each code has 50 random bits."""

import hashlib
import hmac
import secrets
import uuid

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I
COUNT = 10


def generate() -> list[str]:
    codes = []
    for _ in range(COUNT):
        raw = "".join(secrets.choice(ALPHABET) for _ in range(10))
        codes.append(f"{raw[:5]}-{raw[5:]}")
    return codes


def normalize(code: str) -> str:
    return code.replace("-", "").replace(" ", "").upper()


def code_hash(pepper: bytes, admin_id: uuid.UUID, code: str) -> str:
    message = admin_id.bytes + normalize(code).encode("ascii", "ignore")
    return hmac.new(pepper, message, hashlib.sha256).hexdigest()
