"""Breached-password check (DOC-18 §3), offline option: SHA-1 hashes from a file, so no
password data leaves the country. File format: one uppercase SHA-1 per line, optionally
followed by ":count" (the HIBP "Pwned Passwords" download format).

Without BREACHED_PASSWORDS_FILE, local/test use a small built-in list of common passwords
(a stand-in, NOT a real breach corpus); staging and production refuse to start.
"""

import hashlib
import pathlib
from typing import Protocol

from telalaki.core.config import Environment, Settings

# Common passwords of 12+ characters. LOCAL STAND-IN ONLY.
_LOCAL_COMMON = (
    "123456789012", "1234567890123", "password1234", "password12345", "qwertyuiop12",
    "qwerty123456", "123456123456", "iloveyou1234", "admin1234567", "administrator",
    "welcome12345", "letmein12345", "passw0rd1234", "abc123456789", "111111111111",
    "000000000000", "aaaaaaaaaaaa", "qwertyuiopas", "1q2w3e4r5t6y", "telalaki1234",
)  # fmt: skip


class BreachedListConfigError(RuntimeError):
    pass


class BreachedPasswordChecker(Protocol):
    def is_breached(self, password: str) -> bool: ...


def _sha1(password: str) -> str:
    return hashlib.sha1(password.encode("utf-8"), usedforsecurity=False).hexdigest().upper()


class Sha1SetChecker:
    def __init__(self, hashes: frozenset[str], source: str) -> None:
        self._hashes = hashes
        self.source = source

    def is_breached(self, password: str) -> bool:
        return _sha1(password) in self._hashes

    @classmethod
    def from_file(cls, path: pathlib.Path) -> "Sha1SetChecker":
        hashes = set()
        with path.open(encoding="ascii") as fh:
            for line in fh:
                value = line.split(":", 1)[0].strip().upper()
                if len(value) == 40:
                    hashes.add(value)
        if not hashes:
            raise BreachedListConfigError(f"no SHA-1 hashes in {path}")
        return cls(frozenset(hashes), str(path))

    @classmethod
    def local_stand_in(cls) -> "Sha1SetChecker":
        return cls(frozenset(_sha1(p) for p in _LOCAL_COMMON), "built-in local stand-in")


def breached_checker_from_settings(settings: Settings) -> Sha1SetChecker:
    if settings.breached_passwords_file:
        return Sha1SetChecker.from_file(pathlib.Path(settings.breached_passwords_file))
    if settings.telalaki_env in (Environment.LOCAL, Environment.TEST):
        return Sha1SetChecker.local_stand_in()
    raise BreachedListConfigError(
        "BREACHED_PASSWORDS_FILE is required outside local/test (DOC-18 §3); the choice "
        "between an offline list and the HIBP API awaits the data-residency review."
    )
