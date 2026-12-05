import datetime as dt

import pytest

from telalaki.core.config import Environment
from telalaki.core.names import clean_person_name
from telalaki.core.phone import InvalidPhoneError, mask_phone, normalize_et_mobile
from telalaki.entrypoints.api import create_app
from telalaki.integrations.sms import SmsConfigError, sms_sender_from_settings
from telalaki.modules.drivers.service import age_on
from telalaki.modules.identity.deps import IdentityConfigError
from tests.conftest import make_settings


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("0911234567", "+251911234567"),
        ("0711234567", "+251711234567"),
        ("911234567", "+251911234567"),
        ("+251911234567", "+251911234567"),
        ("251911234567", "+251911234567"),
        ("00251911234567", "+251911234567"),
        ("091 123 4567", "+251911234567"),
        ("+251-91-123-4567", "+251911234567"),
    ],
)
def test_phone_normalization(raw: str, expected: str) -> None:
    assert normalize_et_mobile(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "0811234567",
        "+251811234567",
        "+44791112345",
        "09112345",
        "09112345678",
        "",
        "abc",
        "+2519112345678",
    ],
)
def test_phone_rejects_non_ethiopian_mobile(raw: str) -> None:
    with pytest.raises(InvalidPhoneError):
        normalize_et_mobile(raw)


def test_phone_mask_hides_digits() -> None:
    assert mask_phone("+251911234567") == "+2519*****567"


@pytest.mark.parametrize("name", ["Abebe Kebede", "ሰላም ተስፋዬ", "O'Neil Ayele-Tesfaye", "Dr. Almaz"])
def test_valid_names(name: str) -> None:
    assert clean_person_name(name) == name


@pytest.mark.parametrize("name", ["A", "1234", "<script>", "  ", "Abebe@Kebede", "x" * 101])
def test_invalid_names(name: str) -> None:
    with pytest.raises(ValueError, match="letters"):
        clean_person_name(name)


def test_name_whitespace_collapsed() -> None:
    assert clean_person_name("  Abebe    Kebede ") == "Abebe Kebede"


def test_driver_age_boundary() -> None:
    today = dt.date(2026, 12, 5)
    assert age_on(dt.date(2005, 12, 5), today) == 21
    assert age_on(dt.date(2005, 12, 6), today) == 20


@pytest.mark.parametrize("env", [Environment.STAGING, Environment.PRODUCTION])
def test_local_sms_refused_outside_local(env: Environment) -> None:
    with pytest.raises(SmsConfigError, match="only in local/test"):
        sms_sender_from_settings(make_settings(env, sms_provider="local_mailpit"))


def test_unconfigured_sms_provider_refused() -> None:
    with pytest.raises(SmsConfigError, match="Phase 6"):
        sms_sender_from_settings(make_settings(sms_provider="afromessage"))


def test_api_refuses_to_start_without_secrets() -> None:
    with pytest.raises(IdentityConfigError, match="OTP_PEPPER"):
        create_app(make_settings(sms_provider="local_mailpit"))
