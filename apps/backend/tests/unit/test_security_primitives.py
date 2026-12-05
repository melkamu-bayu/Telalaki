import base64
import json
import secrets
import uuid

import jwt as pyjwt
import pytest

from telalaki.core.config import Environment
from telalaki.core.security.field_encryption import (
    FieldEncryptionConfigError,
    FieldEncryptionError,
    LocalAesGcmEncryptor,
    aad_for,
    field_encryptor_from_settings,
)
from telalaki.core.security.jwt import (
    ACCESS_TOKEN_TTL_S,
    AccessTokenService,
    App,
    KeyConfigError,
    TokenError,
    TokenExpiredError,
)
from telalaki.core.security.otp import OtpHasher
from telalaki.core.security.tokens import hash_token, new_token, token_matches
from tests.conftest import make_settings

P256_ORDER = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551


def _d() -> str:
    d = secrets.randbelow(P256_ORDER - 1) + 1
    return base64.urlsafe_b64encode(d.to_bytes(32, "big")).rstrip(b"=").decode()


def _keys(current: str = "k1", **keys: str) -> str:
    return json.dumps({"current": current, "keys": keys or {"k1": _d()}})


# ---------------- opaque tokens ----------------
def test_tokens_are_random_and_only_hash_is_comparable() -> None:
    a, b = new_token(), new_token()
    assert a != b
    assert len(a) >= 43
    assert token_matches(a, hash_token(a))
    assert not token_matches(b, hash_token(a))
    assert a not in hash_token(a)


# ---------------- OTP ----------------
def test_otp_codes_are_six_digits() -> None:
    codes = {OtpHasher.generate_code() for _ in range(2000)}
    assert all(len(c) == 6 and c.isdigit() for c in codes)
    assert len(codes) > 1900  # not a constant or small set


def test_otp_verify_and_binding_to_challenge() -> None:
    hasher = OtpHasher(secrets.token_bytes(32))
    challenge, other = uuid.uuid4(), uuid.uuid4()
    stored = hasher.hash(challenge, "482913")
    assert hasher.verify(challenge, "482913", stored)
    assert not hasher.verify(challenge, "482914", stored)
    assert not hasher.verify(other, "482913", stored)  # hash cannot be replayed elsewhere
    assert not hasher.verify(challenge, "48291", stored)
    assert not hasher.verify(challenge, "abcdef", stored)


def test_otp_hash_depends_on_pepper() -> None:
    c = uuid.uuid4()
    assert OtpHasher(b"a" * 32).hash(c, "123456") != OtpHasher(b"b" * 32).hash(c, "123456")


def test_short_pepper_rejected() -> None:
    with pytest.raises(ValueError, match="at least 32"):
        OtpHasher(b"short")


# ---------------- field encryption ----------------
def test_field_encryption_roundtrip_and_aad_binding() -> None:
    enc = LocalAesGcmEncryptor(secrets.token_bytes(32))
    aad = aad_for("admin_users", "mfa_secret_enc", "row-1")
    blob = enc.encrypt(b"JBSWY3DPEHPK3PXP", aad)
    assert b"JBSWY3DPEHPK3PXP" not in blob
    assert enc.decrypt(blob, aad) == b"JBSWY3DPEHPK3PXP"
    with pytest.raises(FieldEncryptionError):
        enc.decrypt(blob, aad_for("admin_users", "mfa_secret_enc", "row-2"))  # copied row


def test_field_encryption_detects_tampering_and_wrong_key() -> None:
    key = secrets.token_bytes(32)
    aad = b"t.c:1"
    blob = bytearray(LocalAesGcmEncryptor(key).encrypt(b"secret", aad))
    blob[-1] ^= 1
    with pytest.raises(FieldEncryptionError):
        LocalAesGcmEncryptor(key).decrypt(bytes(blob), aad)
    good = LocalAesGcmEncryptor(key).encrypt(b"secret", aad)
    with pytest.raises(FieldEncryptionError):
        LocalAesGcmEncryptor(secrets.token_bytes(32)).decrypt(good, aad)
    with pytest.raises(FieldEncryptionError):
        LocalAesGcmEncryptor(key).decrypt(b"\x01", aad)


@pytest.mark.parametrize("env", [Environment.STAGING, Environment.PRODUCTION])
def test_local_key_refused_outside_local_and_test(env: Environment) -> None:
    key = base64.b64encode(secrets.token_bytes(32)).decode()
    with pytest.raises(FieldEncryptionConfigError, match="pending a decision"):
        field_encryptor_from_settings(make_settings(env, field_encryption_local_key=key))


def test_local_key_used_in_test_env() -> None:
    key = base64.b64encode(secrets.token_bytes(32)).decode()
    enc = field_encryptor_from_settings(make_settings(field_encryption_local_key=key))
    assert enc.decrypt(enc.encrypt(b"x", b"a"), b"a") == b"x"


def test_missing_local_key_is_a_clear_error() -> None:
    with pytest.raises(FieldEncryptionConfigError, match="make env"):
        field_encryptor_from_settings(make_settings())


# ---------------- access tokens ----------------
def test_issue_and_verify_access_token() -> None:
    svc = AccessTokenService(_keys())
    user, session = uuid.uuid4(), uuid.uuid4()
    token, claims = svc.issue(user, session, App.CUSTOMER, roles=("customer",))
    verified = svc.verify(token, App.CUSTOMER)
    assert verified.user_id == user
    assert verified.session_id == session
    assert verified.roles == ("customer",)
    assert claims.expires_at - pyjwt.decode(token, options={"verify_signature": False})["iat"] == (
        ACCESS_TOKEN_TTL_S
    )


def test_customer_token_rejected_for_driver_app() -> None:
    svc = AccessTokenService(_keys())
    token, _ = svc.issue(uuid.uuid4(), uuid.uuid4(), App.CUSTOMER)
    with pytest.raises(TokenError):
        svc.verify(token, App.DRIVER)


def test_expired_token_rejected() -> None:
    svc = AccessTokenService(_keys())
    token, _ = svc.issue(uuid.uuid4(), uuid.uuid4(), App.DRIVER, now=1_000_000)
    with pytest.raises(TokenExpiredError):
        svc.verify(token, App.DRIVER)


def test_token_signed_with_other_key_rejected() -> None:
    attacker = AccessTokenService(_keys())  # same kid "k1", different key
    token, _ = attacker.issue(uuid.uuid4(), uuid.uuid4(), App.CUSTOMER)
    with pytest.raises(TokenError):
        AccessTokenService(_keys()).verify(token, App.CUSTOMER)


def test_unsigned_and_hs256_tokens_rejected() -> None:
    svc = AccessTokenService(_keys())
    claims = {
        "iss": "telalaki",
        "aud": "telalaki-customer",
        "sub": str(uuid.uuid4()),
        "sid": str(uuid.uuid4()),
        "app": "CUSTOMER",
        "iat": 1,
        "exp": 2**31,
        "jti": "x",
    }
    none_token = pyjwt.encode(claims, key="", algorithm="none", headers={"kid": "k1"})
    hs_token = pyjwt.encode(claims, key="k" * 32, algorithm="HS256", headers={"kid": "k1"})
    for token in (none_token, hs_token, "not.a.jwt", ""):
        with pytest.raises(TokenError):
            svc.verify(token, App.CUSTOMER)


def test_tampered_payload_rejected() -> None:
    svc = AccessTokenService(_keys())
    token, _ = svc.issue(uuid.uuid4(), uuid.uuid4(), App.CUSTOMER)
    header, payload, sig = token.split(".")
    data = json.loads(base64.urlsafe_b64decode(payload + "=="))
    data["sub"] = str(uuid.uuid4())
    forged = base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()
    with pytest.raises(TokenError):
        svc.verify(f"{header}.{forged}.{sig}", App.CUSTOMER)


def test_previous_key_still_verifies_during_rotation() -> None:
    old, new = _d(), _d()
    before = AccessTokenService(_keys("old", old=old))
    token, _ = before.issue(uuid.uuid4(), uuid.uuid4(), App.DRIVER)
    after = AccessTokenService(_keys("new", old=old, new=new))
    assert after.verify(token, App.DRIVER)
    new_token_, _ = after.issue(uuid.uuid4(), uuid.uuid4(), App.DRIVER)
    assert pyjwt.get_unverified_header(new_token_)["kid"] == "new"
    with pytest.raises(TokenError):  # once the old key is removed
        AccessTokenService(_keys("new", new=new)).verify(token, App.DRIVER)


@pytest.mark.parametrize(
    "config",
    [
        "",
        "{}",
        '{"current": "a", "keys": {}}',
        '{"current": "a", "keys": {"b": "x"}}',
        '{"current": "a", "keys": {"a": "!!"}}',
    ],
)
def test_bad_key_config_rejected(config: str) -> None:
    with pytest.raises(KeyConfigError):
        AccessTokenService(config)


def test_tokens_use_es256() -> None:
    svc = AccessTokenService(_keys())
    token, _ = svc.issue(uuid.uuid4(), uuid.uuid4(), App.CUSTOMER)
    assert pyjwt.get_unverified_header(token)["alg"] == "ES256"
