"""Problem responses of the file API (DOC-10 §5)."""

from telalaki.core.errors import AppError


def not_found() -> AppError:
    # Also for other users' files: 404, not 403, to avoid enumeration (TC-API-003).
    return AppError(404, "NOT_FOUND", "File not found")


def validation(field: str, code: str, message: str) -> AppError:
    return AppError(
        422, "VALIDATION_ERROR", "Validation error",
        errors=[{"field": field, "code": code, "message": message}],
    )  # fmt: skip


def not_uploaded() -> AppError:
    return AppError(409, "FILE_NOT_UPLOADED", "Upload the file before completing")


def rejected(code: str, detail: str) -> AppError:
    """The upload was refused and discarded; request a new upload URL."""
    return AppError(422, code, "File rejected", detail=detail)


def storage_unavailable() -> AppError:
    return AppError(503, "FILE_STORAGE_UNAVAILABLE", "File storage is not available")


def scan_unavailable() -> AppError:
    return AppError(503, "SCAN_UNAVAILABLE", "The file could not be checked; try again shortly")


def rate_limited(retry_after_s: int) -> AppError:
    return AppError(
        429, "RATE_LIMITED", "Too many uploads",
        extra={"retry_after": retry_after_s}, headers={"Retry-After": str(retry_after_s)},
    )  # fmt: skip
