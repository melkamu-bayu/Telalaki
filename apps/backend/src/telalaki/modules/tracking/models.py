"""Tracking (DOC-09 §3): the latest known driver position, the durable copy of Redis GEO."""

import datetime as dt
import decimal
import uuid
from typing import Any

from geoalchemy2 import Geography
from sqlalchemy import DateTime, ForeignKey, Index, Numeric, SmallInteger
from sqlalchemy.orm import Mapped, mapped_column

from telalaki.core.db import Base
from telalaki.core.models_base import UpdatedAt


class DriverLocation(Base):
    __tablename__ = "driver_locations"
    # Candidate search: fresh positions within the round radius (DOC-15 §6).
    __table_args__ = (Index("ix_driver_locations_location", "location", postgresql_using="gist"),)
    driver_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("drivers.user_id"), primary_key=True)
    location: Mapped[Any] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=False)
    )
    heading_deg: Mapped[int | None] = mapped_column(SmallInteger)
    speed_mps: Mapped[decimal.Decimal | None] = mapped_column(Numeric(5, 2))
    accuracy_m: Mapped[decimal.Decimal | None] = mapped_column(Numeric(6, 1))
    recorded_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[UpdatedAt]
