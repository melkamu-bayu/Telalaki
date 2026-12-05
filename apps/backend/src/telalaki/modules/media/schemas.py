"""File API bodies (API-021…023, DOC-10 §10.7)."""

import datetime as dt
import uuid

from pydantic import BaseModel, ConfigDict, Field

from telalaki.modules.media.rules import MAX_BYTES


class Location(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class UploadUrlIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    purpose: str = Field(max_length=32)
    content_type: str = Field(max_length=64)
    size_bytes: int = Field(gt=0, le=MAX_BYTES)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")  # hex of the exact bytes to upload
    captured_at: dt.datetime | None = None  # device capture time (kept server side)
    captured_location: Location | None = None


class UploadUrlOut(BaseModel):
    file_id: uuid.UUID
    upload_url: str
    method: str = "PUT"
    headers: dict[str, str]  # send exactly these with the PUT
    expires_at: dt.datetime


class FileOut(BaseModel):
    id: uuid.UUID
    purpose: str
    status: str
    scan_status: str
    content_type: str
    size_bytes: int


class DownloadUrlOut(BaseModel):
    url: str
    expires_at: dt.datetime
