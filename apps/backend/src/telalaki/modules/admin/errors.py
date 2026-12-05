"""Stable error codes for admin authentication (DOC-10 §6)."""

from telalaki.core.errors import AppError


def invalid_credentials() -> AppError:
    return AppError(401, "INVALID_CREDENTIALS", "Invalid email or password")


def unauthenticated() -> AppError:
    return AppError(401, "UNAUTHENTICATED", "Authentication required")


def mfa_invalid() -> AppError:
    return AppError(401, "MFA_INVALID", "Invalid authentication code")


def link_invalid() -> AppError:
    return AppError(400, "LINK_INVALID", "This link is invalid or has expired")


def forbidden() -> AppError:
    return AppError(403, "FORBIDDEN", "Forbidden")


def reauth_required() -> AppError:
    return AppError(
        403,
        "REAUTH_REQUIRED",
        "Confirm with your authentication code",
        detail="Sensitive action: confirm your identity with a current TOTP code first.",
    )


def weak_password(problems: list[str]) -> AppError:
    return AppError(
        422,
        "VALIDATION_ERROR",
        "Validation error",
        errors=[{"field": "password", "code": "weak_password", "message": p} for p in problems],
    )


def rate_limited(retry_after_s: int) -> AppError:
    return AppError(
        429,
        "RATE_LIMITED",
        "Too many attempts",
        extra={"retry_after": retry_after_s},
        headers={"Retry-After": str(retry_after_s)},
    )


def service_unavailable() -> AppError:
    return AppError(503, "SERVICE_UNAVAILABLE", "Service unavailable")
