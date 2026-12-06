"""Access tokens for the customer and driver apps (FR-AUTH-03, DOC-10 §3, DOC-18 §3).

ES256 JWTs, 15 minutes. Claims: iss, aud (per app), sub (user id), sid (session id),
app, roles, iat, exp, jti. A token for one app is rejected by the other (``aud``).

Keys (JWT_SIGNING_KEYS, secret): JSON ``{"current": "<kid>", "keys": {"<kid>": "<d>"}}``
where ``d`` is the base64url P-256 private scalar (the JWK ``d`` member). The current key
signs; all listed keys verify, so a previous key stays valid during rotation (90 days,
previous key kept 24 h).
"""

import base64
import json
import time
import uuid
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

import jwt
from cryptography.hazmat.primitives.asymmetric import ec

from telalaki.core.ids import uuid7

ALGORITHM = "ES256"
ISSUER = "telalaki"
ACCESS_TOKEN_TTL_S = 15 * 60
LEEWAY_S = 30


class App(StrEnum):
    CUSTOMER = "CUSTOMER"
    DRIVER = "DRIVER"


def audience(app: App) -> str:
    return f"telalaki-{app.value.lower()}"


class TokenError(Exception):
    """Invalid, expired or wrong-audience token. Message is safe to log, not to return."""


class TokenExpiredError(TokenError):
    """Valid signature, but the token has expired (clients should refresh)."""


class KeyConfigError(RuntimeError):
    pass


@dataclass(frozen=True)
class AccessClaims:
    user_id: uuid.UUID
    session_id: uuid.UUID
    app: App
    roles: tuple[str, ...]
    jti: str
    expires_at: int


def _b64url_to_int(value: str) -> int:
    padded = value + "=" * (-len(value) % 4)
    return int.from_bytes(base64.urlsafe_b64decode(padded), "big")


def _load_private_key(d: str) -> ec.EllipticCurvePrivateKey:
    try:
        scalar = _b64url_to_int(d)
        return ec.derive_private_key(scalar, ec.SECP256R1())
    except (ValueError, TypeError) as exc:
        raise KeyConfigError("invalid P-256 private key") from exc


class AccessTokenService:
    def __init__(self, keys_json: str, ttl_s: int = ACCESS_TOKEN_TTL_S) -> None:
        try:
            config = json.loads(keys_json)
            current = config["current"]
            raw_keys: dict[str, str] = config["keys"]
        except (ValueError, KeyError, TypeError) as exc:
            raise KeyConfigError("JWT_SIGNING_KEYS must be {current, keys}") from exc
        if not raw_keys or current not in raw_keys:
            raise KeyConfigError("JWT_SIGNING_KEYS: current kid missing from keys")
        self._private = {kid: _load_private_key(d) for kid, d in raw_keys.items()}
        self._public = {kid: key.public_key() for kid, key in self._private.items()}
        self._current = current
        self._ttl_s = ttl_s

    def issue(
        self,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        app: App,
        roles: tuple[str, ...] = (),
        now: int | None = None,
    ) -> tuple[str, AccessClaims]:
        iat = int(time.time()) if now is None else now
        jti = str(uuid7())
        payload: dict[str, Any] = {
            "iss": ISSUER,
            "aud": audience(app),
            "sub": str(user_id),
            "sid": str(session_id),
            "app": app.value,
            "roles": list(roles),
            "iat": iat,
            "exp": iat + self._ttl_s,
            "jti": jti,
        }
        token = jwt.encode(
            payload,
            self._private[self._current],
            algorithm=ALGORITHM,
            headers={"kid": self._current},
        )
        claims = AccessClaims(user_id, session_id, app, roles, jti, iat + self._ttl_s)
        return token, claims

    def verify(self, token: str, app: App) -> AccessClaims:
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as exc:
            raise TokenError("malformed token") from exc
        if header.get("alg") != ALGORITHM:
            raise TokenError("unexpected algorithm")
        key = self._public.get(str(header.get("kid")))
        if key is None:
            raise TokenError("unknown key id")
        try:
            payload = jwt.decode(
                token,
                key,
                algorithms=[ALGORITHM],
                audience=audience(app),
                issuer=ISSUER,
                leeway=LEEWAY_S,
                options={"require": ["iss", "aud", "sub", "sid", "app", "iat", "exp", "jti"]},
            )
            if payload["app"] != app.value:
                raise TokenError("app claim mismatch")
            return AccessClaims(
                user_id=uuid.UUID(payload["sub"]),
                session_id=uuid.UUID(payload["sid"]),
                app=App(payload["app"]),
                roles=tuple(str(r) for r in payload.get("roles", [])),
                jti=str(payload["jti"]),
                expires_at=int(payload["exp"]),
            )
        except jwt.ExpiredSignatureError as exc:
            raise TokenExpiredError("token expired") from exc
        except (jwt.PyJWTError, ValueError, KeyError) as exc:
            raise TokenError(type(exc).__name__) from exc

    @staticmethod
    def unverified_app(token: str) -> App:
        """The ``app`` claim before verification, only to choose the audience to verify
        against; :meth:`verify` then checks that audience and claim agree."""
        try:
            return App(jwt.decode(token, options={"verify_signature": False})["app"])
        except (jwt.PyJWTError, KeyError, ValueError, TypeError) as exc:
            raise TokenError("malformed token") from exc
