"""Location upload bodies (API-073)."""

import datetime as dt
import uuid

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class LocationPointIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    recorded_at: AwareDatetime
    accuracy_m: float | None = Field(default=None, ge=0, le=10_000)
    heading_deg: int | None = Field(default=None, ge=0, le=359)
    speed_mps: float | None = Field(default=None, ge=0, le=100)
    is_mock: bool = False  # Android mock-location flag (kept on the trip track)


class LocationsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    points: list[LocationPointIn] = Field(min_length=1, max_length=100)


class LocationsOut(BaseModel):
    accepted: int
    received_at: dt.datetime


class LiveLocationOut(BaseModel):
    lat: float
    lng: float
    heading_deg: int | None
    recorded_at: dt.datetime
    stale: bool  # older than 2 minutes


class TripLocationOut(BaseModel):
    """API-045: REST fallback for the customer's live map (FR-CUS-18)."""

    trip_id: uuid.UUID
    status: str
    location: LiveLocationOut | None
    eta_s: int | None  # straight-line estimate, not a routed ETA


class PublicVehicleOut(BaseModel):
    category: str
    plate: str


class PublicTrackOut(BaseModel):
    """API-055: what the receiver's tracking page shows (FR-CUS-30); no customer data."""

    reference: str
    status: str
    vehicle: PublicVehicleOut | None
    location: LiveLocationOut | None
    eta_s: int | None


class TrackPointOut(BaseModel):
    lat: float
    lng: float
    recorded_at: dt.datetime
    speed_mps: float | None
    accuracy_m: float | None
    is_mock: bool


class TripTrackOut(BaseModel):
    """API-252: the GPS track for replay."""

    trip_id: uuid.UUID
    points: list[TrackPointOut]
    sampled: bool  # True when points were thinned to the limit
