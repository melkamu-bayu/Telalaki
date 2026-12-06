"""Which outbox events notify whom (DOC-11 §6 customer, DOC-12 §9 driver).

Each rule turns one event into messages for users; the channels come from the event's
active templates. Events without a rule are acknowledged and produce nothing.
"""

import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.outbox import OutboxEvent
from telalaki.modules.bookings.api import trip_parties

TRIP_STATUS_EVENTS = {
    "trip.driver_assigned": "trip.driver_assigned",
    "trip.arrived_at_pickup": "trip.driver_arrived",
    "trip.in_transit": "trip.picked_up",
    "trip.arrived_at_dropoff": "trip.arrived_dropoff",
    "trip.delivered": "trip.delivered",
    "trip.delivery_failed": "trip.delivery_failed",
    "trip.no_driver_found": "trip.no_driver_found",
}
DRIVER_STATUS_EVENTS = {
    "driver.approved": "application.approved",
    "driver.changes_requested": "application.changes_requested",
    "driver.rejected": "application.rejected",
    "driver.suspended": "account.suspended",
    "driver.reactivated": "account.reactivated",
}


@dataclass(frozen=True)
class Message:
    user_id: uuid.UUID
    app: str  # CUSTOMER | DRIVER: whose inbox shows it
    event_code: str
    variables: dict[str, str] = field(default_factory=dict)
    data: dict[str, Any] = field(default_factory=dict)


def birr(santim: int) -> str:
    return f"{santim / 100:,.2f}"


async def messages_for(session: AsyncSession, event: OutboxEvent) -> list[Message]:
    kind, payload = event.event_type, event.payload
    if kind.startswith("trip."):
        return await _trip_messages(session, event.aggregate_id, kind, payload)
    if kind in DRIVER_STATUS_EVENTS:
        return [Message(event.aggregate_id, "DRIVER", DRIVER_STATUS_EVENTS[kind])]
    if kind == "ticket.replied":
        return [
            Message(
                uuid.UUID(payload["requester_id"]),
                payload["requester_role"],
                "ticket.replied",
                {"reference": payload["reference"]},
                {"ticket_id": str(event.aggregate_id)},
            )
        ]
    if kind in ("wallet.below_warning", "wallet.blocked"):
        owed = birr(int(payload["owed_santim"]))
        return [Message(event.aggregate_id, "DRIVER", kind, {"amount": owed})]
    return []


async def _trip_messages(
    session: AsyncSession, trip_id: uuid.UUID, kind: str, payload: dict[str, Any]
) -> list[Message]:
    trip = await trip_parties(session, trip_id)
    if trip is None:
        return []
    base = {"reference": trip.reference}
    data = {"trip_id": str(trip.id)}

    def to_customer(code: str, **extra: str) -> Message:
        return Message(trip.customer_id, "CUSTOMER", code, base | extra, data)

    if kind in TRIP_STATUS_EVENTS:
        extra = {"driver_name": trip.driver_name, "plate": trip.plate}
        return [to_customer(TRIP_STATUS_EVENTS[kind], **extra)]
    if kind == "trip.searching" and payload.get("event") == "DRIVER_CANCEL":
        return [to_customer("trip.cancelled_by_driver")]
    if kind == "trip.completed" and trip.final_total_santim:
        return [to_customer("payment.succeeded", amount=birr(trip.final_total_santim))]
    if kind == "trip.cancelled" and payload.get("event") == "CUSTOMER_NO_SHOW":
        return [to_customer("trip.cancelled_no_show", amount=birr(int(payload["fee_santim"])))]
    if kind == "trip.cancelled" and payload.get("actor_type") == "CUSTOMER":
        driver = payload.get("driver_id")
        if driver:
            return [Message(uuid.UUID(driver), "DRIVER", "trip.cancelled_by_customer", base, data)]
    return []
