"""Object storage over the plain S3 API (DOC-17 §8). Works with any S3-compatible store;
the production store is still to be chosen (open decision)."""

from telalaki.integrations.storage.s3 import (
    ObjectStorage,
    StorageConfigError,
    StorageError,
    storage_from_settings,
)

__all__ = ["ObjectStorage", "StorageConfigError", "StorageError", "storage_from_settings"]
