"""Customer bookings (API-039…043, FR-CUS-13…16, 24).

A trip is created from one of the customer's own unexpired, unused quotes: the route, goods,
helpers, floors and price come from the quote and cannot change (DOC-10 §10.3). The trip
starts in ``SEARCHING``; the dispatcher then offers it to drivers (DOC-15 §6).
"""

import base64
import datetime as dt
import json
import uuid
from collections.abc import Awaitable, Callable
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core import idempotency
from telalaki.core.ids import uuid7
from telalaki.core.outbox import OutboxEvent
from telalaki.modules.bookings import errors
from telalaki.modules.bookings.cancellation import CUSTOMER_CANCELLABLE, assess, charge_fee
from telalaki.modules.bookings.codes import TripSecrets
from telalaki.modules.bookings.models import (
    ACTIVE_STATUSES,
    Trip,
    TripCargo,
    TripCargoPhoto,
    TripItem,
    TripProof,
    TripStatusHistory,
    TripStop,
)
from telalaki.modules.bookings.progress import DRIVER_EVENTS
from telalaki.modules.bookings.schemas import (
    CancelIn,
    CancellationOut,
    CancellationPreviewOut,
    CargoOut,
    CustomerContactOut,
    DriverOut,
    DriverTripOut,
    ItemOut,
    MoneyOut,
    PaymentOut,
    PhotoOut,
    PlaceOut,
    ProofOut,
    RatingIn,
    RatingOut,
    ReceiverOut,
    RefOut,
    TimelineOut,
    TripCreate,
    TripOut,
    TripsOut,
    TripSummaryOut,
    VehicleOut,
)
from telalaki.modules.bookings.state import Actor, transition
from telalaki.modules.catalog.api import (
    cargo_category_names,
    city_timezone,
    photo_required_categories,
    service_type_names,
)
from telalaki.modules.customers.api import customer_profile_state, ensure_can_book
from telalaki.modules.drivers.api import driver_rating
from telalaki.modules.fleet.api import vehicle_card, vehicle_category_names
from telalaki.modules.identity.api import users_by_id
from telalaki.modules.ledger.api import receivable_balance
from telalaki.modules.media.api import MediaStatic, attach_file, review_urls
from telalaki.modules.pricing.api import mark_quote_used, quote_for_booking, quoted_driver_earning
from telalaki.modules.ratings.api import RatingView, rating_of, record

ENDPOINT_CREATE = "POST /v1/trips"
ENDPOINT_CANCEL = "POST /v1/trips/{id}/cancel"
# The customer sees the delivery code once a driver is on the way (DOC-15 §7).
CODE_VISIBLE = frozenset(
    {"DRIVER_ASSIGNED", "ARRIVED_AT_PICKUP", "LOADING", "IN_TRANSIT", "ARRIVED_AT_DROPOFF",
     "DELIVERY_FAILED"}
)  # fmt: skip
DRIVER_VISIBLE = CODE_VISIBLE | {"DELIVERED", "RETURNING"}
PAGE_SIZE = 20


def _point(lat: float, lng: float) -> Any:
    return func.ST_GeogFromText(f"SRID=4326;POINT({lng!r} {lat!r})")


async def _reference(session: AsyncSession, city_id: uuid.UUID, now: dt.datetime) -> str:
    seq = await session.scalar(text("SELECT nextval('trip_reference_seq')"))
    local = now.astimezone(ZoneInfo(await city_timezone(session, city_id)))
    return f"TL-{local:%y%m%d}-{seq:05d}"


async def _check_can_book(session: AsyncSession, customer_id: uuid.UUID) -> None:
    rows = await session.scalars(
        select(Trip.status).where(
            Trip.customer_id == customer_id,
            or_(Trip.status.in_(ACTIVE_STATUSES), Trip.status == "DELIVERED"),
        )
    )
    statuses = set(rows)
    if statuses & set(ACTIVE_STATUSES):
        raise errors.active_trip_exists()
    if "DELIVERED" in statuses:  # delivered but not yet paid (FR-CUS-14)
        raise errors.unpaid_trip_exists()


async def create_trip(
    session: AsyncSession,
    secrets: TripSecrets,
    customer_id: uuid.UUID,
    body: TripCreate,
    key: str,
    now: dt.datetime | None = None,
) -> tuple[int, dict[str, Any]]:
    """Create the booking (idempotent on ``key``); returns (status, body)."""
    now = now or dt.datetime.now(dt.UTC)
    body_hash = idempotency.request_hash(body.model_dump(mode="json"))
    replay = await idempotency.claim(
        session, user_id=customer_id, endpoint=ENDPOINT_CREATE, key=key, body_hash=body_hash
    )
    if replay is not None:
        await session.rollback()
        return replay.status, replay.body

    state = await customer_profile_state(session, customer_id)
    if state.profile_status != "COMPLETE":
        raise errors.profile_required()
    await ensure_can_book(session, customer_id)
    quote = await quote_for_booking(session, body.quote_id, customer_id)
    if quote is None:
        raise errors.validation("quote_id", "not_found", "Refresh the price.")
    if quote.used_by_trip_id is not None:
        raise errors.quote_used()
    if quote.expires_at <= now:
        raise errors.quote_expired()
    await _check_can_book(session, customer_id)
    if not body.cargo.photo_file_ids and await photo_required_categories(
        session, {uuid.UUID(i["cargo_category_id"]) for i in quote.items}
    ):
        raise errors.photo_required()
    # DOC-16 §7: an unpaid cancellation fee is collected with the next cash trip.
    owed = max(0, await receivable_balance(session, customer_id))
    if owed and body.payment_method != "CASH":
        raise errors.outstanding_balance(owed)

    trip_id = uuid7()
    code = secrets.new_delivery_code(trip_id)
    _, tracking_hash = secrets.new_tracking_token()  # replaced and sent on assignment
    trip = Trip(
        id=trip_id,
        reference=await _reference(session, quote.city_id, now),
        customer_id=customer_id,
        city_id=quote.city_id,
        vehicle_category_id=quote.vehicle_category_id,
        service_type_id=quote.service_type_id,
        quote_id=quote.id,
        customer_order_reference=body.customer_order_reference,
        status="SEARCHING",
        payment_method=body.payment_method,
        receiver_name=body.receiver.name,
        receiver_phone=body.receiver.phone,
        delivery_code_hash=code.hash,
        delivery_code_encrypted=code.encrypted,
        tracking_token_hash=tracking_hash,
        helpers_count=quote.helpers_count,
        floors_pickup=quote.floors_pickup,
        floors_dropoff=quote.floors_dropoff,
        promotion_id=quote.promotion_id,
        quoted_total_santim=quote.total_santim,
        prior_balance_santim=owed,
        requested_at=now,
    )
    session.add(trip)
    for seq, (kind, place) in enumerate((("PICKUP", quote.pickup), ("DROPOFF", quote.dropoff)), 1):
        session.add(
            TripStop(
                trip_id=trip_id,
                stop_type=kind,
                sequence=seq,
                location=_point(place.lat, place.lng),
                address_text=place.address_text,
                landmark_note=place.landmark_note,
                google_place_id=place.google_place_id,
                contact_name=body.receiver.name if kind == "DROPOFF" else None,
                contact_phone=body.receiver.phone if kind == "DROPOFF" else None,
            )
        )
    declared = body.cargo.declared_value
    session.add(
        TripCargo(
            trip_id=trip_id,
            description=body.cargo.description,
            total_weight_g=quote.total_weight_g,
            total_pieces=quote.total_pieces,
            declared_value_santim=declared.amount if declared else None,
            prohibited_goods_declared=body.cargo.prohibited_goods_declared,
        )
    )
    for item in quote.items:
        length, width, height = item["dimensions_cm"]
        handling = set(item["handling"])
        session.add(
            TripItem(
                trip_id=trip_id,
                line_no=item["line_no"],
                cargo_category_id=uuid.UUID(item["cargo_category_id"]),
                description=item["description"],
                quantity=item["quantity"],
                weight_per_piece_g=item["weight_per_piece_g"],
                size_preset=item["size_preset"],
                length_cm=length,
                width_cm=width,
                height_cm=height,
                is_fragile="FRAGILE" in handling,
                keep_upright="KEEP_UPRIGHT" in handling,
                keep_dry="KEEP_DRY" in handling,
                two_person_lift="TWO_PERSON_LIFT" in handling,
            )
        )
    session.add(
        TripStatusHistory(
            trip_id=trip_id,
            from_status=None,
            to_status="SEARCHING",
            actor_type="CUSTOMER",
            actor_id=customer_id,
            idempotency_key=key,
            created_at=now,
        )
    )
    session.add(
        OutboxEvent(
            aggregate_type="trip",
            aggregate_id=trip_id,
            event_type="trip.searching",
            payload={"from_status": None, "to_status": "SEARCHING"},
        )
    )
    try:
        await session.flush()  # the trip row must exist before photos and the quote refer to it
    except IntegrityError as exc:
        if "uq_trips_one_active_per_customer" in str(exc.orig):
            raise errors.active_trip_exists() from exc
        raise
    for i, file_id in enumerate(body.cargo.photo_file_ids):
        await attach_file(
            session,
            file_id=file_id,
            owner_id=customer_id,
            purposes=frozenset({"CARGO_PHOTO"}),
            field=f"cargo.photo_file_ids[{i}]",
        )
        session.add(
            TripCargoPhoto(
                trip_id=trip_id, file_id=file_id, stage="BOOKING", uploaded_by=customer_id
            )
        )
    await mark_quote_used(session, quote.id, trip_id)
    await session.flush()
    out = (await trip_view(session, secrets, trip)).model_dump(mode="json")
    await idempotency.store(
        session, user_id=customer_id, endpoint=ENDPOINT_CREATE, key=key, status=201, body=out
    )
    await session.commit()
    return 201, out


async def _own_trip(
    session: AsyncSession, customer_id: uuid.UUID, trip_id: uuid.UUID, *, lock: bool = False
) -> Trip:
    query = select(Trip).where(Trip.id == trip_id, Trip.customer_id == customer_id)
    if lock:
        query = query.with_for_update()
    trip = await session.scalar(query)
    if trip is None:
        raise errors.not_found()
    return trip


def _money(amount: int | None) -> MoneyOut | None:
    return None if amount is None else MoneyOut(amount=amount)


def allowed_actions(trip: Trip) -> list[str]:
    """Computed on the server so the apps do not re-implement the rules (DOC-10 §10.4)."""
    actions = []
    if trip.status in CUSTOMER_CANCELLABLE:
        actions.append("CANCEL")
    if trip.status in CODE_VISIBLE and trip.driver_id is not None:
        actions.append("CALL_DRIVER")
    return actions


RATING_WINDOW = dt.timedelta(days=7)  # FR-CUS-23


def rating_open(trip: Trip, now: dt.datetime) -> bool:
    return (
        trip.status == "COMPLETED"
        and trip.completed_at is not None
        and now - trip.completed_at <= RATING_WINDOW
    )


def _rating_out(view: RatingView | None) -> RatingOut | None:
    return (
        None if view is None else RatingOut(stars=view.stars, tags=view.tags, comment=view.comment)
    )


async def trip_view(session: AsyncSession, secrets: TripSecrets, trip: Trip) -> TripOut:
    mine = await rating_of(session, trip.id, "CUSTOMER")
    cancel = await assess(session, trip, dt.datetime.now(dt.UTC))
    stops = {
        s.stop_type: (s, lat, lng)
        for s, lat, lng in (
            await session.execute(
                select(
                    TripStop,
                    func.ST_Y(func.geometry(TripStop.location)),
                    func.ST_X(func.geometry(TripStop.location)),
                ).where(TripStop.trip_id == trip.id)
            )
        ).all()
    }
    cargo = await session.get(TripCargo, trip.id)
    assert cargo is not None
    items = list(
        await session.scalars(
            select(TripItem).where(TripItem.trip_id == trip.id).order_by(TripItem.line_no)
        )
    )
    photo_count = await session.scalar(
        select(func.count()).select_from(TripCargoPhoto).where(TripCargoPhoto.trip_id == trip.id)
    )
    timeline = (
        await session.execute(
            select(TripStatusHistory.to_status, TripStatusHistory.created_at)
            .where(TripStatusHistory.trip_id == trip.id)
            .order_by(TripStatusHistory.created_at, TripStatusHistory.id)
        )
    ).all()
    services = await service_type_names(session)
    cargo_names = await cargo_category_names(session)
    categories = await vehicle_category_names(session)

    def place(kind: str) -> PlaceOut:
        stop, lat, lng = stops[kind]
        return PlaceOut(
            lat=lat, lng=lng, address_text=stop.address_text, landmark_note=stop.landmark_note
        )

    driver = vehicle = None
    if trip.driver_id is not None and trip.status in DRIVER_VISIBLE:
        user = (await users_by_id(session, [trip.driver_id]))[trip.driver_id]
        driver = DriverOut(
            id=trip.driver_id,
            first_name=(user.full_name or "").split(" ")[0],
            rating=await driver_rating(session, trip.driver_id),
            phone=user.phone_e164,
        )
        if trip.vehicle_id is not None and (card := await vehicle_card(session, trip.vehicle_id)):
            vehicle = VehicleOut(
                make=card.make, model=card.model, colour=card.colour, plate=card.plate
            )
    service = services[trip.service_type_id]
    code, en, am = categories[trip.vehicle_category_id]
    return TripOut(
        id=trip.id,
        reference=trip.reference,
        status=trip.status,
        status_timeline=[TimelineOut(status=s, at=at) for s, at in timeline],
        pickup=place("PICKUP"),
        dropoff=place("DROPOFF"),
        service_type=RefOut(code=service.code, name_en=service.name_en, name_am=service.name_am),
        vehicle_category=RefOut(code=code, name_en=en, name_am=am),
        customer_order_reference=trip.customer_order_reference,
        cargo=CargoOut(
            description=cargo.description,
            total_weight_g=cargo.total_weight_g,
            total_pieces=cargo.total_pieces,
            declared_value=_money(cargo.declared_value_santim),
            items=[
                ItemOut(
                    line_no=i.line_no,
                    category=RefOut(
                        code=cargo_names[i.cargo_category_id].code,
                        name_en=cargo_names[i.cargo_category_id].name_en,
                        name_am=cargo_names[i.cargo_category_id].name_am,
                    ),
                    description=i.description,
                    quantity=i.quantity,
                    weight_per_piece_g=i.weight_per_piece_g,
                    size_preset=i.size_preset,
                    dimensions_cm=(
                        [i.length_cm, i.width_cm, i.height_cm]
                        if i.length_cm and i.width_cm and i.height_cm
                        else None
                    ),
                    handling=[
                        flag
                        for flag, on in (
                            ("FRAGILE", i.is_fragile),
                            ("KEEP_UPRIGHT", i.keep_upright),
                            ("KEEP_DRY", i.keep_dry),
                            ("TWO_PERSON_LIFT", i.two_person_lift),
                        )
                        if on
                    ],
                )
                for i in items
            ],
            photo_count=photo_count or 0,
        ),
        helpers_count=trip.helpers_count,
        floors={"pickup": trip.floors_pickup, "dropoff": trip.floors_dropoff},
        driver=driver,
        vehicle=vehicle,
        receiver=ReceiverOut(name=trip.receiver_name, phone=trip.receiver_phone),
        delivery_code=(
            secrets.reveal_delivery_code(trip.id, trip.delivery_code_encrypted)
            if trip.status in CODE_VISIBLE
            else None
        ),
        payment=PaymentOut(
            method=trip.payment_method,
            status=trip.payment_status,
            quoted_total=MoneyOut(amount=trip.quoted_total_santim),
            final_total=_money(trip.final_total_santim),
            previous_balance=_money(trip.prior_balance_santim or None),
            cancellation_fee=_money(trip.cancellation_fee_santim or None),
        ),
        cancellation=CancellationOut(
            allowed=cancel.allowed, fee=MoneyOut(amount=cancel.fee.amount)
        ),
        allowed_actions=allowed_actions(trip)
        + (["RATE"] if rating_open(trip, dt.datetime.now(dt.UTC)) and mine is None else []),
        my_rating=_rating_out(mine),
        proof_of_delivery=await _proof(session, trip),
        created_at=trip.created_at,
    )


async def _proof(session: AsyncSession, trip: Trip) -> ProofOut | None:
    proof = await session.scalar(
        select(TripProof).where(TripProof.trip_id == trip.id, TripProof.proof_type == "DELIVERY")
    )
    if proof is None:
        return None
    return ProofOut(
        delivered_at=trip.delivered_at or proof.created_at,
        method=proof.method,
        receiver_name=proof.receiver_name,
        has_signature=proof.signature_file_id is not None,
        distance_to_dropoff_m=proof.distance_to_stop_m,
    )


POD_VISIBLE = dt.timedelta(days=7)  # DOC-15 §10: POD photos viewable for 7 days


async def _photos(
    session: AsyncSession, static: MediaStatic, trip: Trip, now: dt.datetime
) -> list[PhotoOut]:
    """Signed links to the trip's booking, pickup and delivery photos (FR-CUS-20)."""
    rows = (
        await session.execute(
            select(TripCargoPhoto.file_id, TripCargoPhoto.stage)
            .where(TripCargoPhoto.trip_id == trip.id, TripCargoPhoto.stage != "INCIDENT")
            .order_by(TripCargoPhoto.created_at)
        )
    ).all()
    if trip.delivered_at is not None and now - trip.delivered_at > POD_VISIBLE:
        rows = [r for r in rows if r.stage == "BOOKING"]
    urls = await review_urls(session, static, [r.file_id for r in rows])
    return [
        PhotoOut(stage=stage, url=urls[fid].url, expires_at=urls[fid].expires_at)
        for fid, stage in rows
        if fid in urls
    ]


async def get_trip(
    session: AsyncSession,
    secrets: TripSecrets,
    static: MediaStatic,
    customer_id: uuid.UUID,
    trip_id: uuid.UUID,
) -> TripOut:
    trip = await _own_trip(session, customer_id, trip_id)
    view = await trip_view(session, secrets, trip)
    view.photos = await _photos(session, static, trip, dt.datetime.now(dt.UTC))
    return view


def _cursor(at: dt.datetime, trip_id: uuid.UUID) -> str:
    raw = json.dumps([at.isoformat(), str(trip_id)]).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _decode_cursor(cursor: str) -> tuple[dt.datetime, uuid.UUID]:
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4))
        at, tid = json.loads(raw)
        return dt.datetime.fromisoformat(at), uuid.UUID(tid)
    except (ValueError, TypeError) as exc:
        raise errors.validation("cursor", "invalid", "Start again from the first page.") from exc


HISTORY_FILTERS: dict[str, tuple[str, ...]] = {
    "active": (*ACTIVE_STATUSES, "DELIVERED"),
    "completed": ("COMPLETED", "RETURNED"),
    "cancelled": ("CANCELLED", "NO_DRIVER_FOUND"),
}


async def list_trips(
    session: AsyncSession,
    customer_id: uuid.UUID,
    *,
    filter_: str | None,
    order_reference: str | None,
    cursor: str | None,
    limit: int = PAGE_SIZE,
) -> TripsOut:
    """Booking history, newest first (FR-CUS-24, FR-CUS-33)."""
    query = select(Trip, TripStop.address_text).join(
        TripStop, and_(TripStop.trip_id == Trip.id, TripStop.stop_type == "PICKUP")
    )
    query = query.where(Trip.customer_id == customer_id)
    if filter_ is not None:
        query = query.where(Trip.status.in_(HISTORY_FILTERS[filter_]))
    if order_reference:
        query = query.where(Trip.customer_order_reference == order_reference)
    if cursor:
        at, tid = _decode_cursor(cursor)
        query = query.where(
            or_(Trip.requested_at < at, and_(Trip.requested_at == at, Trip.id < tid))
        )
    rows = (
        await session.execute(
            query.order_by(Trip.requested_at.desc(), Trip.id.desc()).limit(limit + 1)
        )
    ).all()
    page = rows[:limit]
    dropoffs = dict(
        (
            await session.execute(
                select(TripStop.trip_id, TripStop.address_text).where(
                    TripStop.trip_id.in_([t.id for t, _ in page]),
                    TripStop.stop_type == "DROPOFF",
                )
            )
        ).all()
    )
    categories = await vehicle_category_names(session)
    items = []
    for trip, pickup in page:
        code, en, am = categories[trip.vehicle_category_id]
        items.append(
            TripSummaryOut(
                id=trip.id,
                reference=trip.reference,
                status=trip.status,
                vehicle_category=RefOut(code=code, name_en=en, name_am=am),
                pickup_address=pickup,
                dropoff_address=dropoffs[trip.id],
                quoted_total=MoneyOut(amount=trip.quoted_total_santim),
                customer_order_reference=trip.customer_order_reference,
                created_at=trip.created_at,
            )
        )
    last = page[-1][0] if page else None
    next_cursor = _cursor(last.requested_at, last.id) if last and len(rows) > limit else None
    return TripsOut(items=items, next_cursor=next_cursor)


ReleaseDriver = Callable[[AsyncSession, uuid.UUID, uuid.UUID, dt.datetime], Awaitable[None]]


async def cancellation_preview(
    session: AsyncSession, customer_id: uuid.UUID, trip_id: uuid.UUID, now: dt.datetime
) -> CancellationPreviewOut:
    """API-042: the fee that cancelling now would cost (FR-CUS-19, DOC-16 §7)."""
    trip = await _own_trip(session, customer_id, trip_id)
    a = await assess(session, trip, now)
    return CancellationPreviewOut(
        allowed=a.allowed,
        scenario=a.scenario,
        fee=MoneyOut(amount=a.fee.amount),
        fee_waived_driver_late=a.waived,
        free_until=a.free_until,
    )


async def cancel_trip(
    session: AsyncSession,
    secrets: TripSecrets,
    customer_id: uuid.UUID,
    trip_id: uuid.UUID,
    body: CancelIn,
    key: str,
    release_driver: ReleaseDriver,
    now: dt.datetime | None = None,
) -> tuple[int, dict[str, Any]]:
    """Cancel until pickup (FR-CUS-15/19). Free while searching and within the grace period;
    otherwise the DOC-16 §7 fee is charged, but only if the customer accepted that amount
    (``accepted_fee`` from the preview). ``release_driver`` ends the driver's assignment."""
    now = now or dt.datetime.now(dt.UTC)
    endpoint = ENDPOINT_CANCEL.replace("{id}", str(trip_id))
    replay = await idempotency.claim(
        session,
        user_id=customer_id,
        endpoint=endpoint,
        key=key,
        body_hash=idempotency.request_hash(body.model_dump(mode="json")),
    )
    if replay is not None:
        await session.rollback()
        return replay.status, replay.body
    trip = await _own_trip(session, customer_id, trip_id, lock=True)
    a = await assess(session, trip, now)
    if not a.allowed:
        raise errors.invalid_transition()
    fee = a.fee.amount
    if fee and (body.accepted_fee is None or body.accepted_fee.amount < fee):
        raise errors.cancellation_fee_not_accepted(fee)
    driver_id = trip.driver_id if trip.status != "SEARCHING" else None
    await charge_fee(session, trip, a.fee, a.scenario)
    await transition(
        session,
        trip,
        "CANCELLED",
        Actor("CUSTOMER", customer_id),
        now=now,
        reason_code=body.reason_code,
        note=body.note,
        idempotency_key=key,
        event_payload={"fee_santim": fee} | ({"driver_id": str(driver_id)} if driver_id else {}),
    )
    trip.cancelled_by = "CUSTOMER"
    trip.cancel_reason_code = body.reason_code
    trip.cancel_reason_note = body.note
    if driver_id is not None:
        await release_driver(session, trip.id, driver_id, now)
    await session.flush()
    out = (await trip_view(session, secrets, trip)).model_dump(mode="json")
    await idempotency.store(
        session, user_id=customer_id, endpoint=endpoint, key=key, status=200, body=out
    )
    await session.commit()
    return 200, out


async def driver_trip_view(
    session: AsyncSession, secrets: TripSecrets, trip_id: uuid.UUID, driver_id: uuid.UUID
) -> DriverTripOut:
    """The assigned driver's view of the trip (API-077/079); other drivers get 404."""
    trip = await session.scalar(select(Trip).where(Trip.id == trip_id, Trip.driver_id == driver_id))
    if trip is None:
        raise errors.not_found()
    view = await trip_view(session, secrets, trip)
    customer = (await users_by_id(session, [trip.customer_id]))[trip.customer_id]
    driver_rating_given = await rating_of(session, trip.id, "DRIVER")
    return DriverTripOut(
        id=view.id,
        reference=view.reference,
        status=view.status,
        pickup=view.pickup,
        dropoff=view.dropoff,
        customer=CustomerContactOut(
            first_name=(customer.full_name or "").split(" ")[0], phone=customer.phone_e164
        ),
        receiver=view.receiver,
        service_type=view.service_type,
        vehicle_category=view.vehicle_category,
        customer_order_reference=view.customer_order_reference,
        cargo=view.cargo,
        helpers_count=view.helpers_count,
        floors=view.floors,
        payment_method=trip.payment_method,
        quoted_total=MoneyOut(amount=trip.quoted_total_santim),
        driver_earning=MoneyOut(amount=await quoted_driver_earning(session, trip.quote_id)),
        status_timeline=view.status_timeline,
        allowed_events=list(DRIVER_EVENTS.get(trip.status, ())),
        can_rate=rating_open(trip, dt.datetime.now(dt.UTC)) and driver_rating_given is None,
        my_rating=_rating_out(driver_rating_given),
        cash_to_collect=(
            MoneyOut(amount=trip.quoted_total_santim + trip.prior_balance_santim)
            if trip.status == "DELIVERED"
            and trip.payment_method == "CASH"
            and trip.payment_status == "PENDING"
            else None
        ),
    )


async def rate_trip(
    session: AsyncSession,
    *,
    rater_role: str,
    rater_id: uuid.UUID,
    trip_id: uuid.UUID,
    body: RatingIn,
    now: dt.datetime,
) -> RatingOut:
    """The trip's own customer rates its driver, or its driver the customer, within 7 days
    of completion (FR-CUS-23, FR-DRV-20)."""
    own = Trip.customer_id if rater_role == "CUSTOMER" else Trip.driver_id
    trip = await session.scalar(select(Trip).where(Trip.id == trip_id, own == rater_id))
    if trip is None:
        raise errors.not_found()
    if not rating_open(trip, now) or trip.driver_id is None:
        raise errors.rating_closed()
    await record(
        session,
        trip_id=trip.id,
        rater_role=rater_role,
        rater_id=rater_id,
        ratee_id=trip.driver_id if rater_role == "CUSTOMER" else trip.customer_id,
        stars=body.stars,
        tags=body.tags,
        comment=body.comment,
    )
    await session.commit()
    return RatingOut(stars=body.stars, tags=body.tags, comment=body.comment)
