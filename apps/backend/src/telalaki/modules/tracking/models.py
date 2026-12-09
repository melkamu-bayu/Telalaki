"""Tracking (DOC-09 §3): the latest known driver position and each trip's GPS track."""

import datetime as dt
import decimal
import uuid
from typing import Any

from geoalchemy2 import Geography
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Numeric, SmallInteger, text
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


class TripLocationPoint(Base):
    """The GPS track of a trip, partitioned by month (DOC-09 §5). Partitions are created
    ahead by ``ensure_trip_location_partitions`` (migration 0019)."""

    __tablename__ = "trip_location_points"
    __table_args__ = (
        Index("ix_tlp_driver_time", "driver_id", "recorded_at"),
        {"postgresql_partition_by": "RANGE (recorded_at)"},
    )
    trip_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    recorded_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    driver_id: Mapped[uuid.UUID]
    location: Mapped[Any] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=False)
    )
    speed_mps: Mapped[decimal.Decimal | None] = mapped_column(Numeric(5, 2))
    heading_deg: Mapped[int | None] = mapped_column(SmallInteger)
    accuracy_m: Mapped[decimal.Decimal | None] = mapped_column(Numeric(6, 1))
    is_mock: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    received_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
