"""TOTP (RFC 6238: SHA-1, 6 digits, 30 s) for admin MFA, with ±1 step clock tolerance.

Replay protection is the caller's job: :func:`matching_step` returns the time step that
matched so the step can be marked as used.
"""

import hmac
import time

import pyotp

ISSUER = "Telalaki Admin"
STEP_S = 30


def new_secret() -> str:
    return pyotp.random_base32(length=32)  # 160 bits


def provisioning_uri(secret: str, account: str) -> str:
    return pyotp.TOTP(secret, interval=STEP_S).provisioning_uri(name=account, issuer_name=ISSUER)


def matching_step(secret: str, code: str, now: float | None = None) -> int | None:
    if len(code) != 6 or not code.isdigit():
        return None
    totp = pyotp.TOTP(secret, interval=STEP_S)
    at = time.time() if now is None else now
    current = int(at // STEP_S)
    for offset in (-1, 0, 1):
        step = current + offset
        if hmac.compare_digest(totp.at(step * STEP_S), code):
            return step
    return None
