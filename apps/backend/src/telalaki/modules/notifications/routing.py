"""Which outbox events notify whom (DOC-11 §6 customer, DOC-12 §9 driver).

Each rule turns one event into messages for users; the channels come from the event's
active templates. Events without a rule are acknowledged and produce nothing.
"""

import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.outbox import OutboxEvent
from telalaki.modules.bookings.api import TripSecrets, delivery_code_of, trip_parties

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
CUSTOMER_STATUS_EVENTS = {
    "customer.suspended": "account.suspended",
    "customer.reactivated": "account.reactivated",
}


@dataclass(frozen=True)
class Message:
    user_id: uuid.UUID | None  # None: the receiver, who has no account (SMS only)
    app: str  # CUSTOMER | DRIVER | RECEIVER: whose inbox shows it
    event_code: str
    variables: dict[str, str] = field(default_factory=dict)
    data: dict[str, Any] = field(default_factory=dict)
    phone: str | None = None  # the receiver's phone
    language: str | None = None  # the receiver's SMS language (the customer's)


@dataclass(frozen=True)
class ReceiverLinks:
    """What the receiver's SMS needs: the trip secrets (delivery code, sealed tracking
    token) and the public tracking page's base URL (FR-CUS-29)."""

    secrets: TripSecrets
    tracking_base_url: str


async def _receiver_messages(
    session: AsyncSession, event: OutboxEvent, links: ReceiverLinks
) -> list[Message]:
    """FR-CUS-29: SMS to the receiver on assignment (tracking link and delivery code) and
    when the driver reaches the drop-off."""
    kind, payload = event.event_type, event.payload
    if kind not in ("trip.driver_assigned", "trip.arrived_at_dropoff"):
        return []
    trip = await trip_parties(session, event.aggregate_id)
    if trip is None or not trip.receiver_phone:
        return []
    variables = {"reference": trip.reference}
    if kind == "trip.driver_assigned":
        sealed = payload.get("tracking_token_sealed")
        if not sealed:
            return []  # assigned before tracking links existed
        token = links.secrets.open_tracking_token(trip.id, sealed)
        variables |= {
            "link": f"{links.tracking_base_url.rstrip('/')}/{token}",
            "code": await delivery_code_of(session, links.secrets, trip.id),
            "driver_name": trip.driver_name.split(" ")[0],
            "plate": trip.plate,
        }
        code = "receiver.trip_assigned"
    else:
        code = "receiver.driver_arrived"
    return [
        Message(
            None, "RECEIVER", code, variables, {"trip_id": str(trip.id)},
            phone=trip.receiver_phone, language=trip.language_code,
        )
    ]  # fmt: skip


def birr(santim: int) -> str:
    return f"{santim / 100:,.2f}"


async def messages_for(
    session: AsyncSession, event: OutboxEvent, receiver: ReceiverLinks | None = None
) -> list[Message]:
    kind, payload = event.event_type, event.payload
    if kind.startswith("trip."):
        messages = await _trip_messages(session, event.aggregate_id, kind, payload)
        if receiver is not None:
            messages += await _receiver_messages(session, event, receiver)
        return messages
    if kind in DRIVER_STATUS_EVENTS:
        return [Message(event.aggregate_id, "DRIVER", DRIVER_STATUS_EVENTS[kind])]
    if kind in CUSTOMER_STATUS_EVENTS:
        return [Message(event.aggregate_id, "CUSTOMER", CUSTOMER_STATUS_EVENTS[kind])]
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
    if kind in ("payout.succeeded", "payout.failed"):
        variables = {"amount": birr(int(payload["amount_santim"])), "last4": payload["last4"]}
        data = {"payout_id": payload["payout_id"]}
        return [Message(event.aggregate_id, "DRIVER", kind, variables, data)]
    if kind == "payout_method.added":
        variables = {"last4": payload["last4"], "usable_from": payload["usable_from"]}
        return [Message(event.aggregate_id, "DRIVER", kind, variables)]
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
    if kind == "trip.searching" and payload.get("event") == "ADMIN_REASSIGN":
        driver = payload.get("driver_id")
        if driver:
            return [Message(uuid.UUID(driver), "DRIVER", "trip.reassigned_by_admin", base, data)]
    if kind == "trip.completed" and trip.final_total_santim:
        return [to_customer("payment.succeeded", amount=birr(trip.final_total_santim))]
    if kind == "trip.cancelled" and payload.get("event") == "CUSTOMER_NO_SHOW":
        return [to_customer("trip.cancelled_no_show", amount=birr(int(payload["fee_santim"])))]
    if kind == "trip.cancelled" and payload.get("actor_type") == "ADMIN":
        messages = [to_customer("trip.cancelled_by_admin")]
        driver = payload.get("driver_id")
        if driver:
            messages.append(
                Message(uuid.UUID(driver), "DRIVER", "trip.cancelled_by_admin", base, data)
            )
        return messages
    if kind == "trip.cancelled" and payload.get("actor_type") == "CUSTOMER":
        driver = payload.get("driver_id")
        if driver:
            return [Message(uuid.UUID(driver), "DRIVER", "trip.cancelled_by_customer", base, data)]
    return []
