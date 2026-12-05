r"""Ethiopian mobile numbers (DOC-05 §7: E.164, ``^\+251[79]\d{8}$``).

Apps accept ``09…``, ``07…``, ``9…``, ``7…`` and ``+251…``; the API accepts the same and
stores E.164. Only Ethiopian mobile ranges are allowed, which also limits SMS pumping
to premium or international numbers (DOC-18 §3).
"""

import re

ET_MOBILE = re.compile(r"^\+251[79]\d{8}$")
_SEPARATORS = re.compile(r"[\s\-().]")


class InvalidPhoneError(ValueError):
    pass


def normalize_et_mobile(raw: str) -> str:
    value = _SEPARATORS.sub("", raw or "")
    if value.startswith("00251"):
        value = "+" + value[2:]
    elif value.startswith("251"):
        value = "+" + value
    elif value.startswith("0") and len(value) == 10:
        value = "+251" + value[1:]
    elif len(value) == 9 and value[:1] in ("7", "9"):
        value = "+251" + value
    if not ET_MOBILE.fullmatch(value):
        raise InvalidPhoneError("not an Ethiopian mobile number")
    return value


def mask_phone(e164: str) -> str:
    """For logs: +251911234567 -> +2519*****567."""
    return e164[:5] + "*" * (len(e164) - 8) + e164[-3:] if len(e164) > 8 else "***"
