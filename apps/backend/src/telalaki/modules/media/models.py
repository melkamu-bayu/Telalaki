"""File metadata (DOC-09 §3). Uploads are implemented with the media module; the table
exists from M2 because users.profile_photo_id and drivers.selfie_file_id reference it."""

import datetime as dt
import uuid

from geoalchemy2 import Geography
from sqlalchemy import CHAR, BigInteger, CheckConstraint, DateTime, Index, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from telalaki.core.db import Base
from telalaki.core.models_base import CreatedAt, UuidPk, one_of

FILE_PURPOSES = (
    "PROFILE_PHOTO", "DRIVER_SELFIE", "DRIVER_DOCUMENT", "VEHICLE_DOCUMENT", "VEHICLE_PHOTO",
    "CARGO_PHOTO", "PICKUP_PHOTO", "DELIVERY_PHOTO", "SIGNATURE", "TICKET_ATTACHMENT",
    "RECEIPT", "REPORT_EXPORT",
)  # fmt: skip


class File(Base):
    __tablename__ = "files"
    __table_args__ = (
        CheckConstraint(one_of("purpose", FILE_PURPOSES), name="purpose"),
        CheckConstraint("size_bytes > 0 AND size_bytes <= 10485760", name="size_bytes"),
        CheckConstraint(
            one_of("scan_status", ("PENDING", "CLEAN", "INFECTED", "FAILED")), name="scan_status"
        ),
        CheckConstraint(
            one_of("status", ("PENDING_UPLOAD", "UPLOADED", "ATTACHED", "DELETED")), name="status"
        ),
        Index("ix_files_owner", "owner_user_id"),
    )
    id: Mapped[UuidPk]
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    purpose: Mapped[str] = mapped_column(Text)
    storage_key: Mapped[str] = mapped_column(Text, unique=True)
    content_type: Mapped[str] = mapped_column(Text)
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str | None] = mapped_column(CHAR(64))
    scan_status: Mapped[str] = mapped_column(Text, server_default=text("'PENDING'"))
    status: Mapped[str] = mapped_column(Text, server_default=text("'PENDING_UPLOAD'"))
    captured_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    captured_location: Mapped[object | None] = mapped_column(
        Geography("POINT", srid=4326, spatial_index=False)
    )
    created_at: Mapped[CreatedAt]
