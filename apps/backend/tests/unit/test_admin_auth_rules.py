"""Unit rules for admin authentication primitives (M2.3, DOC-18 §3)."""

import pathlib
import uuid

import pyotp
import pytest

from telalaki.core.config import Environment
from telalaki.core.security import recovery_codes, totp
from telalaki.core.security.breached_passwords import (
    BreachedListConfigError,
    Sha1SetChecker,
    breached_checker_from_settings,
)
from telalaki.core.security.passwords import (
    UNUSABLE_PASSWORD,
    hash_password,
    password_problems,
    verify_password,
)
from telalaki.integrations.email import EmailConfigError, email_sender_from_settings
from telalaki.modules.admin.deps import require
from telalaki.modules.admin.rbac import PERMISSIONS, ROLES, SUPER_ADMIN
from telalaki.modules.admin.service import AdminPrincipal
from tests.conftest import make_settings

CHECKER = Sha1SetChecker.local_stand_in()


# ------------------------------------------------------------------ passwords
async def test_argon2id_hash_and_verify() -> None:
    stored = await hash_password("Correct-Horse-Battery-9")
    assert stored.startswith("$argon2id$v=19$m=65536,t=3,p=1$")
    assert await verify_password(stored, "Correct-Horse-Battery-9") == (True, False)
    assert (await verify_password(stored, "wrong"))[0] is False


async def test_unknown_or_unusable_hash_never_verifies() -> None:
    assert (await verify_password(None, "anything-at-all"))[0] is False
    assert (await verify_password(UNUSABLE_PASSWORD, UNUSABLE_PASSWORD))[0] is False


@pytest.mark.parametrize(
    ("password", "fragment"),
    [
        ("short-1", "at least 12"),
        ("x" * 129, "at most 128"),
        ("password1234", "breached"),
        ("abebe.kebede-Strong-1", "email name"),
    ],
)
def test_password_policy(password: str, fragment: str) -> None:
    problems = password_problems(password, "Abebe.Kebede@example.et", CHECKER)
    assert any(fragment in p for p in problems), problems


def test_good_password_passes() -> None:
    assert password_problems("Correct-Horse-Battery-9", "ops@example.et", CHECKER) == []


def test_breached_list_file(tmp_path: pathlib.Path) -> None:
    listing = tmp_path / "pwned.txt"
    # SHA-1 of "hunter2hunter2" in HIBP "HASH:COUNT" format.
    listing.write_text("7C2E6B4B2D0B2E8F3B0F1A2E7A5D9E0B1F0C3A11:3\nnot-a-hash\n", encoding="ascii")
    checker = Sha1SetChecker.from_file(listing)
    assert not checker.is_breached("Correct-Horse-Battery-9")
    empty = tmp_path / "empty.txt"
    empty.write_text("", encoding="ascii")
    with pytest.raises(BreachedListConfigError):
        Sha1SetChecker.from_file(empty)


@pytest.mark.parametrize("env", [Environment.STAGING, Environment.PRODUCTION])
def test_stand_ins_refused_outside_local(env: Environment) -> None:
    settings = make_settings(env, email_provider="local_mailpit")
    with pytest.raises(BreachedListConfigError):
        breached_checker_from_settings(settings)
    with pytest.raises(EmailConfigError):
        email_sender_from_settings(settings)


def test_email_provider_must_be_chosen() -> None:
    with pytest.raises(EmailConfigError):
        email_sender_from_settings(make_settings(Environment.LOCAL, email_provider="none"))


# ------------------------------------------------------------------ TOTP
def test_totp_accepts_one_step_either_side() -> None:
    secret = totp.new_secret()
    at = 1_800_000_000.0
    step = int(at // 30)
    gen = pyotp.TOTP(secret)
    for offset in (-1, 0, 1):
        assert totp.matching_step(secret, gen.at((step + offset) * 30), at) == step + offset
    for offset in (-3, 3):
        assert totp.matching_step(secret, gen.at((step + offset) * 30), at) is None


@pytest.mark.parametrize("code", ["", "12345", "1234567", "12a456"])
def test_totp_rejects_malformed(code: str) -> None:
    assert totp.matching_step(totp.new_secret(), code) is None


def test_provisioning_uri() -> None:
    uri = totp.provisioning_uri(totp.new_secret(), "ops@example.et")
    assert uri.startswith("otpauth://totp/Telalaki%20Admin:ops%40example.et?secret=")


# ------------------------------------------------------------------ recovery codes
def test_recovery_codes_shape_and_hash() -> None:
    codes = recovery_codes.generate()
    assert len(codes) == 10
    assert len(set(codes)) == 10
    assert all(len(c) == 11 and c[5] == "-" for c in codes)
    pepper, admin = b"p" * 32, uuid.uuid4()
    digest = recovery_codes.code_hash(pepper, admin, codes[0])
    assert recovery_codes.code_hash(pepper, admin, codes[0].lower().replace("-", " ")) == digest
    assert recovery_codes.code_hash(pepper, uuid.uuid4(), codes[0]) != digest
    assert codes[0] not in digest


# ------------------------------------------------------------------ RBAC
def test_role_catalog_uses_known_permissions() -> None:
    assert ROLES[SUPER_ADMIN][1] == frozenset(PERMISSIONS)
    for _, (_, perms) in ROLES.items():
        assert perms <= set(PERMISSIONS)
    assert "admins.manage" not in ROLES["OPERATIONS_MANAGER"][1]


def test_require_rejects_unknown_permission() -> None:
    with pytest.raises(ValueError, match="unknown permission"):
        require("does.not.exist")


def test_principal_city_scope() -> None:
    city, other = uuid.uuid4(), uuid.uuid4()
    p = AdminPrincipal(
        admin_id=uuid.uuid4(),
        session_id=uuid.uuid4(),
        email="a@example.et",
        full_name="A",
        session_expires_at=None,  # type: ignore[arg-type]
        permissions={"orders.view": frozenset({city}), "reports.view": None},
    )
    assert p.allows("orders.view", city)
    assert not p.allows("orders.view", other)
    assert not p.allows("orders.view")
    assert p.allows("reports.view", other)
    assert not p.allows("finance.payouts", city)
