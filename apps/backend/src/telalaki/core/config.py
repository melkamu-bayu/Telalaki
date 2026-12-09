"""Process configuration from environment variables (DOC-20 §7).

Business configuration lives in the ``system_settings`` table, not here.
Secret values use ``SecretStr`` so they never appear in logs or reprs.
"""

import re
from enum import StrEnum
from functools import lru_cache
from typing import Annotated

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Environment(StrEnum):
    LOCAL = "local"
    TEST = "test"
    STAGING = "staging"
    PRODUCTION = "production"


class Process(StrEnum):
    API = "api"
    REALTIME = "realtime"
    WORKER = "worker"
    SCHEDULER = "scheduler"
    MIGRATE = "migrate"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", frozen=True)

    telalaki_env: Environment
    telalaki_process: Process = Process.API
    database_url: SecretStr
    redis_url: SecretStr | None = None
    cors_allowed_origins: Annotated[list[str], NoDecode] = Field(default_factory=list)
    log_level: str = "INFO"
    # Prometheus scrape port, internal to the cluster (DOC-20 §14); off when unset.
    metrics_port: int | None = None
    readiness_timeout_s: float = 2.0
    # Secrets (DOC-20 §7). Optional here; each service that needs one fails clearly if absent.
    otp_pepper: SecretStr | None = None
    jwt_signing_keys: SecretStr | None = None
    field_encryption_local_key: SecretStr | None = None  # local/test only (see field_encryption)
    # SMS (DOC-17 §5). "local_mailpit" delivers to the local Mailpit inbox and is refused
    # outside local/test; the production provider (AfroMessage) is integrated in Phase 6.
    sms_provider: str = "none"
    local_smtp_host: str = "mailpit"
    local_smtp_port: int = 1025
    # Global SMS circuit breaker (DOC-18 §3) [BASELINE: tune from real traffic].
    sms_global_hourly_cap: int = 2000
    # Email (DOC-17 §7). "local_mailpit" is refused outside local/test.
    email_provider: str = "none"
    email_from: str = "Telalaki <no-reply@telalaki.local>"
    # Admin web base URL for invite and password-reset links (FR-AUTH-06/07).
    admin_web_base_url: str = "http://localhost:3000"
    # Receiver tracking links in SMS (FR-CUS-29): <base>/<token>. The public website serves
    # the page; HTTPS is required outside local/test.
    public_tracking_base_url: str = "http://localhost:3001/t"
    # Where apps open the WebSocket (DOC-10 §11); WSS outside local/test.
    realtime_public_url: str = "ws://localhost:8001/v1/ws"
    # Offline breached-password list (DOC-18 §3); required outside local/test.
    breached_passwords_file: str | None = None
    # Object storage (DOC-17 §8): any S3-compatible store. The production store is an open
    # decision; "none" is refused in staging and production.
    storage_provider: str = "none"  # "s3"
    s3_endpoint: str | None = None  # used by the servers
    s3_public_endpoint: str | None = None  # host in signed URLs for apps and browsers
    s3_region: str = "us-east-1"
    s3_access_key: SecretStr | None = None
    s3_secret_key: SecretStr | None = None
    s3_bucket_private: str | None = None  # telalaki-{env}-private
    s3_server_side_encryption: bool = False  # required in staging and production
    # Malware scanning (DOC-18 §7): ClamAV (clamd). "none" is refused in staging/production.
    malware_scanner: str = "none"  # "clamav"
    clamav_host: str = "clamav"
    clamav_port: int = 3310
    # Database role names (DOC-09 §9). Migrations run only as the migrator role.
    database_app_role: str = "telalaki_app"
    database_migrator_role: str = "telalaki_migrator"

    @field_validator("cors_allowed_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [o.strip() for o in value.split(",") if o.strip()]
        return value

    @field_validator("cors_allowed_origins")
    @classmethod
    def _no_wildcard(cls, value: list[str]) -> list[str]:
        if "*" in value:
            raise ValueError("CORS wildcard is not allowed (DOC-18 §5)")
        return value

    @field_validator("database_app_role", "database_migrator_role")
    @classmethod
    def _role_name(cls, value: str) -> str:
        if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", value):
            raise ValueError("invalid PostgreSQL role name")
        return value

    @property
    def is_production(self) -> bool:
        """True only in production. Enables production-only guards such as the
        placeholder price guard (ADR-017); no other setting can disable them."""
        return self.telalaki_env is Environment.PRODUCTION


def check_public_urls(settings: Settings) -> None:
    """Links sent to receivers and the WebSocket URL must be secure outside local/test;
    checked when the API and worker start."""
    if settings.telalaki_env in (Environment.LOCAL, Environment.TEST):
        return
    if not settings.public_tracking_base_url.startswith("https://"):
        raise RuntimeError("PUBLIC_TRACKING_BASE_URL must use https")
    if not settings.realtime_public_url.startswith("wss://"):
        raise RuntimeError("REALTIME_PUBLIC_URL must use wss")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()  # values come from the environment
