"""Admin password hashing and policy (DOC-18 §3).

Argon2id, memory 64 MiB, 3 iterations, parallelism 1. Hashing runs in a worker thread so
the event loop is not blocked. Policy: 12-128 characters, not based on the email, and
not in the breached-password list.
"""

import asyncio
import functools

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from telalaki.core.security.breached_passwords import BreachedPasswordChecker

HASHER = PasswordHasher(time_cost=3, memory_cost=64 * 1024, parallelism=1, hash_len=32, salt_len=16)
# Stored for accounts that must not log in with a password (e.g. invited, not enrolled).
UNUSABLE_PASSWORD = "!unusable"  # noqa: S105 - marker that never verifies, not a password
MIN_LENGTH = 12
MAX_LENGTH = 128


@functools.cache
def _dummy_hash() -> str:
    return HASHER.hash("timing-equaliser-not-a-password")


async def hash_password(password: str) -> str:
    return await asyncio.to_thread(HASHER.hash, password)


async def verify_password(stored_hash: str | None, password: str) -> tuple[bool, bool]:
    """(matches, needs_rehash). Unknown or unusable hashes still cost one Argon2 run, so
    response time does not reveal whether an account exists."""

    def _verify() -> tuple[bool, bool]:
        target = stored_hash if stored_hash and stored_hash.startswith("$argon2") else None
        try:
            HASHER.verify(target or _dummy_hash(), password)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False, False
        if target is None:
            return False, False
        return True, HASHER.check_needs_rehash(target)

    return await asyncio.to_thread(_verify)


def password_problems(password: str, email: str, breached: BreachedPasswordChecker) -> list[str]:
    problems = []
    if len(password) < MIN_LENGTH:
        problems.append(f"at least {MIN_LENGTH} characters")
    if len(password) > MAX_LENGTH:
        problems.append(f"at most {MAX_LENGTH} characters")
    local_part = email.split("@", 1)[0].lower()
    if len(local_part) >= 4 and local_part in password.lower():
        problems.append("must not contain your email name")
    if not problems and breached.is_breached(password):
        problems.append("appears in a list of breached passwords; choose another")
    return problems
