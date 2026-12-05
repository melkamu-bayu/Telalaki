"""Stable error codes for customer/driver authentication (DOC-10 §6)."""

from typing import Any

from telalaki.core.errors import AppError


def unauthenticated() -> AppError:
    return AppError(401, "UNAUTHENTICATED", "Authentication required")


def token_expired() -> AppError:
    return AppError(401, "TOKEN_EXPIRED", "Access token expired")


def otp_invalid(remaining_attempts: int) -> AppError:
    return AppError(
        401,
        "OTP_INVALID",
        "Invalid code",
        extra={"remaining_attempts": remaining_attempts},
    )


def otp_expired() -> AppError:
    return AppError(401, "OTP_EXPIRED", "Code expired", detail="Request a new code.")


def forbidden() -> AppError:
    return AppError(403, "FORBIDDEN", "Forbidden")


def account_suspended() -> AppError:
    return AppError(
        403,
        "ACCOUNT_SUSPENDED",
        "Account suspended",
        detail="This account is suspended. Please contact support.",
    )


def rate_limited(retry_after_s: int) -> AppError:
    extra: dict[str, Any] = {"retry_after": retry_after_s}
    return AppError(
        429,
        "RATE_LIMITED",
        "Too many requests",
        extra=extra,
        headers={"Retry-After": str(retry_after_s)},
    )


def service_unavailable() -> AppError:
    return AppError(503, "SERVICE_UNAVAILABLE", "Service unavailable")


def provider_unavailable() -> AppError:
    return AppError(503, "PROVIDER_UNAVAILABLE", "SMS could not be sent. Please try again.")
