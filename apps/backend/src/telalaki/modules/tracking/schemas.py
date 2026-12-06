"""Location upload bodies (API-073)."""

import datetime as dt

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class LocationPointIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    recorded_at: AwareDatetime
    accuracy_m: float | None = Field(default=None, ge=0, le=10_000)
    heading_deg: int | None = Field(default=None, ge=0, le=359)
    speed_mps: float | None = Field(default=None, ge=0, le=100)


class LocationsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    points: list[LocationPointIn] = Field(min_length=1, max_length=100)


class LocationsOut(BaseModel):
    accepted: int
    received_at: dt.datetime
