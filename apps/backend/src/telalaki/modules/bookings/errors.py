"""Booking errors (DOC-10 §6 catalogue)."""

from telalaki.core.errors import AppError


def validation(field: str, code: str, message: str) -> AppError:
    return AppError(
        422,
        "VALIDATION_ERROR",
        "Validation error",
        errors=[{"field": field, "code": code, "message": message}],
    )


def not_found() -> AppError:
    return AppError(404, "NOT_FOUND", "Not found")


def quote_expired() -> AppError:
    return AppError(
        409,
        "QUOTE_EXPIRED",
        "Quote expired",
        detail="The price quote has expired. Please refresh the price.",
        errors=[{"field": "quote_id", "code": "expired", "message": "Refresh the price."}],
    )


def quote_used() -> AppError:
    return AppError(
        409,
        "QUOTE_EXPIRED",
        "Quote already used",
        detail="This price was already used for a booking. Please refresh the price.",
        errors=[{"field": "quote_id", "code": "used", "message": "Refresh the price."}],
    )


def active_trip_exists() -> AppError:
    return AppError(409, "ACTIVE_TRIP_EXISTS", "You already have an active booking")


def unpaid_trip_exists() -> AppError:
    return AppError(409, "UNPAID_TRIP_EXISTS", "Please pay for your last delivery first")


def invalid_transition() -> AppError:
    return AppError(409, "INVALID_STATE_TRANSITION", "This is not possible at this stage")


def profile_required() -> AppError:
    return AppError(409, "PROFILE_REQUIRED", "Complete your profile first")


def service_unavailable() -> AppError:
    return AppError(503, "SERVICE_UNAVAILABLE", "Service temporarily unavailable")


def rating_closed() -> AppError:
    return AppError(
        409,
        "RATING_CLOSED",
        "This trip cannot be rated",
        detail="Trips can be rated within 7 days of completion.",
    )
