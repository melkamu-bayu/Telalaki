"""Gauges read the real schema (DOC-20 §14). Needs the local stack or CI services."""

import os

import pytest
from sqlalchemy import text

from telalaki.core import db, metrics
from telalaki.entrypoints.gauges import collector

pytestmark = pytest.mark.integration


async def test_gauges_match_the_database() -> None:
    engine = db.create_engine(os.environ["DATABASE_URL"])
    try:
        factory = db.create_session_factory(engine)
        values = await collector(factory)()
        async with factory() as s:
            active = await s.scalar(
                text(
                    "select count(*) from trips where status in ('SEARCHING','DRIVER_ASSIGNED',"
                    "'ARRIVED_AT_PICKUP','LOADING','IN_TRANSIT','ARRIVED_AT_DROPOFF',"
                    "'DELIVERY_FAILED','RETURNING')"
                )
            )
            online = await s.scalar(text("select count(*) from drivers where is_online"))
            backlog = await s.scalar(
                text("select count(*) from outbox_events where processed_at is null")
            )
    finally:
        await engine.dispose()
    assert values["trips_active"] == active
    assert values["drivers_online"] == online
    assert values["outbox_backlog"] == backlog
    assert values["outbox_oldest_age_seconds"] >= 0
    assert set(values) <= set(metrics.GAUGES)
