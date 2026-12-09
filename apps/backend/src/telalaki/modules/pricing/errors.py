"""Pricing errors (DOC-10 §8 catalogue)."""

from typing import Any

from telalaki.core.errors import AppError


def validation(field: str, code: str, message: str) -> AppError:
    return AppError(
        422,
        "VALIDATION_ERROR",
        "Validation error",
        errors=[{"field": field, "code": code, "message": message}],
    )


def outside_service_area(field: str) -> AppError:
    return AppError(
        422,
        "OUTSIDE_SERVICE_AREA",
        "Outside the service area",
        errors=[{"field": field, "code": "outside", "message": "We do not serve this place yet."}],
    )


def service_type_not_available() -> AppError:
    return AppError(422, "SERVICE_TYPE_NOT_AVAILABLE", "This service is not available here")


def promo_invalid(detail: str) -> AppError:
    return AppError(422, "PROMO_INVALID", "Promo code not accepted", detail=detail)


def no_suitable_vehicle(options: list[dict[str, Any]]) -> AppError:
    return AppError(
        422,
        "NO_SUITABLE_VEHICLE",
        "No vehicle can carry these goods",
        extra={"options": options},
    )


def pricing_not_approved() -> AppError:
    """DOC-16 §17 / ADR-017: production refuses quotes without approved prices."""
    return AppError(503, "PRICING_NOT_APPROVED", "Booking is not yet available in this city")


def service_unavailable() -> AppError:
    return AppError(503, "SERVICE_UNAVAILABLE", "Service temporarily unavailable")


def rate_limited(retry_after_s: int) -> AppError:
    return AppError(
        429, "RATE_LIMITED", "Too many quote requests",
        extra={"retry_after": retry_after_s}, headers={"Retry-After": str(retry_after_s)},
    )  # fmt: skip


def profile_required() -> AppError:
    return AppError(409, "PROFILE_REQUIRED", "Complete your profile first")
