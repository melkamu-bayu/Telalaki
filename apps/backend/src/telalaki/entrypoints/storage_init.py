"""Create the private bucket in local development and tests.

Run: ``python -m telalaki.entrypoints.storage_init``. Staging and production buckets are
provisioned with infrastructure (DOC-20), with encryption, versioning and no public access;
this command refuses to run there.
"""

import asyncio

from telalaki.core.config import Environment, get_settings
from telalaki.integrations.storage import storage_from_settings


def main() -> None:
    settings = get_settings()
    if settings.telalaki_env not in (Environment.LOCAL, Environment.TEST):
        raise SystemExit("storage_init is for local and test only")
    storage = storage_from_settings(settings)
    if storage is None:
        raise SystemExit("STORAGE_PROVIDER is none; nothing to create")
    asyncio.run(storage.ensure_bucket())
    print(f"bucket ready: {storage.bucket}")


if __name__ == "__main__":
    main()
