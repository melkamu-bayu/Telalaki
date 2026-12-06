"""Dispatch settings (DOC-13 §11), read from ``system_settings`` on every tick so admins'
changes apply without a restart."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.modules.catalog.api import decimal_setting, setting_value

FILL_FACTOR_KEY = "fit.volume_fill_factor"


@dataclass(frozen=True)
class Weights:
    distance: float
    rating: float
    acceptance: float
    idle: float


@dataclass(frozen=True)
class DispatchConfig:
    offer_timeout_s: int
    radii_m: tuple[int, ...]
    max_offers_per_round: int
    max_search_s: int
    weights: Weights
    missed_offers_auto_offline: int
    fill_factor: Decimal


def _int(value: Any, key: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise LookupError(f"setting {key} must be an integer")
    return value


async def load_config(session: AsyncSession) -> DispatchConfig:
    radii = await setting_value(session, "dispatch.radii_km")
    if (
        not isinstance(radii, list)
        or not radii
        or not all(isinstance(r, int | float) and 0 < r <= 30 for r in radii)
    ):
        raise LookupError("setting dispatch.radii_km must be a list of 1-30 km")
    w = await setting_value(session, "dispatch.score_weights")
    if not isinstance(w, dict):
        raise LookupError("setting dispatch.score_weights must be an object")
    keys = (
        "dispatch.offer_timeout_seconds",
        "dispatch.max_offers_per_round",
        "dispatch.max_search_seconds",
        "dispatch.missed_offers_auto_offline",
    )
    ints = {k: _int(await setting_value(session, k), k) for k in keys}
    return DispatchConfig(
        offer_timeout_s=ints["dispatch.offer_timeout_seconds"],
        radii_m=tuple(int(r * 1000) for r in radii),
        max_offers_per_round=ints["dispatch.max_offers_per_round"],
        max_search_s=ints["dispatch.max_search_seconds"],
        weights=Weights(
            float(w["distance"]), float(w["rating"]), float(w["acceptance"]), float(w["idle"])
        ),
        missed_offers_auto_offline=ints["dispatch.missed_offers_auto_offline"],
        fill_factor=await decimal_setting(session, FILL_FACTOR_KEY),
    )
