"""Opaque secret tokens (refresh tokens, admin sessions, invite/reset links).

Tokens are 256-bit random values sent to the client once; only their SHA-256 hash is
stored (DOC-18 §3), so a database leak does not reveal usable tokens.
"""

import hashlib
import hmac
import secrets

TOKEN_BYTES = 32


def new_token() -> str:
    """URL-safe random token with 256 bits of entropy."""
    return secrets.token_urlsafe(TOKEN_BYTES)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def token_matches(token: str, stored_hash: str) -> bool:
    return hmac.compare_digest(hash_token(token), stored_hash)
