"""Staff review of driver applications and driver account actions (FR-ADM-DRV-01…03,
DOC-15 §2, DOC-25 §4-5; API-230…238).

Object-level rules: staff see and act on drivers of the cities their grant covers (a
city-scoped role); anything else answers 404, so ids of other cities' drivers are not
confirmed. Identity document images are shown only with ``pii.view_restricted``, and each
such view is audited (DOC-18 §10).
"""

import datetime as dt
import uuid
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.errors import AppError
from telalaki.core.outbox import OutboxEvent
from telalaki.core.phone import mask_phone
from telalaki.modules.admin.api import AdminPrincipal
from telalaki.modules.audit.api import AuditEntry, record
from telalaki.modules.drivers.models import Driver, DriverDocument, DriverStatusHistory
from telalaki.modules.drivers.onboarding import IDENTITY, onboarding
from telalaki.modules.drivers.review_schemas import (
    DriverDetailOut,
    DriverDocumentReviewIn,
    DriverRow,
    DriversOut,
    HistoryOut,
    RejectApplicationIn,
    RequestChangesIn,
    SuspendIn,
)
from telalaki.modules.fleet import api as fleet
from telalaki.modules.identity.api import get_user, user_search, users_by_id
from telalaki.modules.media.api import DownloadUrlOut, MediaStatic, review_urls

REVIEW_SLA = dt.timedelta(hours=48)  # OBJ-7
REVIEWABLE = ("PENDING_REVIEW", "CHANGES_REQUESTED", "ACTIVE", "SUSPENDED")
RESTRICTED_DOCS = frozenset(IDENTITY)  # national ID and passport images


def _conflict(code: str, title: str) -> AppError:
    return AppError(409, code, title)


def _not_found() -> AppError:
    return AppError(404, "NOT_FOUND", "Driver not found")


def driver_scope(principal: AdminPrincipal, permission: str) -> Select[Any] | None:
    """Drivers in the cities the grant covers; None when it covers every city."""
    cities = principal.permissions.get(permission)
    if cities is None:
        return None
    return select(Driver.user_id).where(Driver.city_id.in_(cities))


async def scoped_driver(
    session: AsyncSession,
    principal: AdminPrincipal,
    permission: str,
    driver_id: uuid.UUID,
    *,
    lock: bool = False,
) -> Driver:
    driver = await session.get(Driver, driver_id, with_for_update=lock)
    if driver is None or not principal.allows(permission, driver.city_id):
        raise _not_found()
    return driver


async def scoped_vehicle(
    session: AsyncSession,
    principal: AdminPrincipal,
    permission: str,
    vehicle_id: uuid.UUID,
    *,
    reviewing: bool = False,
) -> Driver:
    """The vehicle's driver after the scope check; with ``reviewing`` the driver must be under
    review or active (renewals)."""
    driver_id = await fleet.vehicle_owner(session, vehicle_id)
    driver = await session.get(Driver, driver_id) if driver_id else None
    if driver is None or not principal.allows(permission, driver.city_id):
        raise fleet_not_found()
    if reviewing and driver.status not in REVIEWABLE:
        raise _conflict("NOT_UNDER_REVIEW", "This driver has nothing to review")
    return driver


def fleet_not_found() -> AppError:
    return AppError(404, "NOT_FOUND", "Vehicle not found")


def _submitted_at() -> Any:
    return (
        select(func.max(DriverStatusHistory.created_at))
        .where(
            DriverStatusHistory.driver_id == Driver.user_id,
            DriverStatusHistory.to_status == "PENDING_REVIEW",
        )
        .correlate(Driver)
        .scalar_subquery()
    )


def _row(driver: Driver, name: str | None, phone: str, submitted: dt.datetime | None) -> DriverRow:
    return DriverRow(
        id=driver.user_id,
        full_name=name,
        phone_masked=mask_phone(phone),
        city_id=driver.city_id,
        status=driver.status,
        is_online=driver.is_online,
        submitted_at=submitted,
        sla_due_at=submitted + REVIEW_SLA
        if submitted and driver.status == "PENDING_REVIEW"
        else None,
        suspended_until=driver.suspended_until,
        created_at=driver.created_at,
    )


# ------------------------------------------------------------------------- reads
async def list_drivers(
    session: AsyncSession,
    principal: AdminPrincipal,
    *,
    status: str | None,
    city_id: uuid.UUID | None,
    q: str | None,
    limit: int,
    offset: int,
) -> DriversOut:
    """API-230. The application queue is ``status=PENDING_REVIEW``: oldest submission first
    (DOC-25 §4); other lists newest first."""
    submitted = _submitted_at().label("submitted_at")
    query = select(Driver, submitted)
    scope = driver_scope(principal, "drivers.view")
    if scope is not None:
        query = query.where(Driver.user_id.in_(scope))
    if status is not None:
        query = query.where(Driver.status == status)
    if city_id is not None:
        query = query.where(Driver.city_id == city_id)
    if q:
        query = query.where(Driver.user_id.in_(user_search(q)))
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    order = (
        (submitted.asc().nulls_last(), Driver.user_id)
        if status == "PENDING_REVIEW"
        else (Driver.created_at.desc(), Driver.user_id)
    )
    rows = (await session.execute(query.order_by(*order).limit(limit).offset(offset))).all()
    users = await users_by_id(session, [d.user_id for d, _ in rows])
    return DriversOut(
        items=[
            _row(d, users[d.user_id].full_name, users[d.user_id].phone_e164, at) for d, at in rows
        ],
        total=total,
    )


async def _documents(session: AsyncSession, driver_id: uuid.UUID) -> list[DriverDocument]:
    rows = await session.scalars(
        select(DriverDocument)
        .where(DriverDocument.driver_id == driver_id)
        .order_by(DriverDocument.created_at.desc(), DriverDocument.id.desc())
    )
    return list(rows)


def _document_out(
    d: DriverDocument, urls: dict[uuid.UUID, DownloadUrlOut]
) -> fleet.ReviewDocumentOut:
    files = {"FRONT": urls.get(d.front_file_id)}
    if d.back_file_id is not None:
        files["BACK"] = urls.get(d.back_file_id)
    return fleet.ReviewDocumentOut(
        id=d.id,
        doc_type=d.doc_type,
        status=d.status,
        document_number=d.document_number,
        issued_on=d.issued_on,
        expires_on=d.expires_on,
        rejection_code=d.rejection_code,
        rejection_note=d.rejection_note,
        reviewed_by=d.reviewed_by,
        reviewed_at=d.reviewed_at,
        created_at=d.created_at,
        files=files,
    )


async def approval_gaps(session: AsyncSession, driver: Driver, today: dt.date) -> list[str]:
    """FR-ADM-DRV-02: selfie, approved identity and licence documents (valid), an approved
    vehicle, and a licence class valid for its category when the category lists classes."""
    current = [d for d in await _documents(session, driver.user_id) if d.status == "APPROVED"]

    def valid(*types: str) -> bool:
        return any(
            d.doc_type in types and (d.expires_on is None or d.expires_on > today) for d in current
        )

    gaps = []
    if driver.selfie_file_id is None:
        gaps.append("SELFIE")
    if not valid(*IDENTITY):
        gaps.append("IDENTITY")
    if not valid("DRIVING_LICENCE"):
        gaps.append("DRIVING_LICENCE")
    vehicle = await fleet.approved_vehicle(session, driver.user_id)
    if vehicle is None:
        gaps.append("VEHICLE")
    else:
        classes = (await fleet.category_of(session, vehicle)).required_licence_classes
        if classes and driver.licence_class not in classes:
            gaps.append("DRIVING_LICENCE:CLASS")
    return gaps


async def driver_detail(
    session: AsyncSession,
    principal: AdminPrincipal,
    static: MediaStatic,
    driver_id: uuid.UUID,
    today: dt.date,
    ip: str | None,
) -> DriverDetailOut:
    """API-231 (DOC-13 AS-09/AS-10)."""
    driver = await scoped_driver(session, principal, "drivers.view", driver_id)
    user = await get_user(session, driver_id)
    assert user is not None
    docs = await _documents(session, driver_id)
    may_see_restricted = principal.allows("pii.view_restricted", driver.city_id)
    shown = [d for d in docs if may_see_restricted or d.doc_type not in RESTRICTED_DOCS]
    file_ids = [f for d in shown for f in (d.front_file_id, d.back_file_id) if f is not None]
    if driver.selfie_file_id is not None:
        file_ids.append(driver.selfie_file_id)
    urls = await review_urls(session, static, file_ids)
    restricted_shown = [d.id for d in shown if d.doc_type in RESTRICTED_DOCS]
    if restricted_shown:
        await record(
            session,
            AuditEntry(
                actor_type="ADMIN",
                actor_id=principal.admin_id,
                action="driver.restricted_data_viewed",
                entity_type="driver",
                entity_id=str(driver_id),
                after_state={"documents": [str(i) for i in restricted_shown]},
                ip_address=ip,
            ),
        )
        await session.commit()
    history = await session.scalars(
        select(DriverStatusHistory)
        .where(DriverStatusHistory.driver_id == driver_id)
        .order_by(DriverStatusHistory.created_at.desc())
    )
    submitted = await session.scalar(
        select(_submitted_at()).select_from(Driver).where(Driver.user_id == driver_id)
    )
    code, note = fleet.split_reason(driver.status_reason)
    checklist = await onboarding(session, driver_id, today)
    gaps = await approval_gaps(session, driver, today)
    return DriverDetailOut(
        **_row(driver, user.full_name, user.phone_e164, submitted).model_dump(),
        date_of_birth=driver.date_of_birth,
        gender=driver.gender,
        emergency_contact_name=driver.emergency_contact_name,
        emergency_contact_phone_masked=mask_phone(driver.emergency_contact_phone)
        if driver.emergency_contact_phone
        else None,
        licence_number=driver.licence_number,
        licence_class=driver.licence_class,
        licence_expiry=driver.licence_expiry,
        reason_code=code,
        reason_note=note,
        approved_at=driver.approved_at,
        active_vehicle_id=driver.active_vehicle_id,
        selfie=urls.get(driver.selfie_file_id) if driver.selfie_file_id else None,
        restricted_hidden=not may_see_restricted
        and any(d.doc_type in RESTRICTED_DOCS for d in docs),
        documents=[_document_out(d, urls) for d in docs],
        vehicles=[
            await fleet.vehicle_detail(session, static, v.id)
            for v in await fleet.vehicles_of(session, driver_id)
        ],
        checklist=checklist.items,
        can_approve=driver.status == "PENDING_REVIEW" and not gaps,
        history=[
            HistoryOut(
                from_status=h.from_status,
                to_status=h.to_status,
                reason=h.reason,
                actor_type=h.actor_type,
                actor_id=h.actor_id,
                created_at=h.created_at,
            )
            for h in history
        ],
    )


# ------------------------------------------------------------------- document review
async def review_document(
    session: AsyncSession,
    principal: AdminPrincipal,
    driver_id: uuid.UUID,
    document_id: uuid.UUID,
    body: DriverDocumentReviewIn,
    today: dt.date,
    ip: str | None,
) -> fleet.ReviewDocumentOut:
    """API-232 (TC-ADM-011). Approving a renewal supersedes the older approved document."""
    driver = await scoped_driver(session, principal, "drivers.verify", driver_id, lock=True)
    if driver.status not in REVIEWABLE:
        raise _conflict("NOT_UNDER_REVIEW", "This driver has nothing to review")
    doc = await session.scalar(
        select(DriverDocument)
        .where(DriverDocument.id == document_id, DriverDocument.driver_id == driver_id)
        .with_for_update()
    )
    if doc is None:
        raise AppError(404, "NOT_FOUND", "Document not found")
    if doc.status != "PENDING":
        raise _conflict("ALREADY_REVIEWED", "This document has already been reviewed")
    licence = doc.doc_type == "DRIVING_LICENCE"
    if not licence and (body.document_number or body.licence_class):
        raise AppError(422, "VALIDATION_ERROR", "Only the driving licence takes these fields")
    before = {"status": doc.status}
    if body.decision == "APPROVE":
        expires_on = body.expires_on or doc.expires_on
        if licence and expires_on is None:
            raise AppError(422, "VALIDATION_ERROR", "Enter the licence expiry date")
        if expires_on is not None and expires_on <= today:
            raise _conflict("DOCUMENT_EXPIRED", "The document has expired")
        group = set(IDENTITY) if doc.doc_type in IDENTITY else {doc.doc_type}
        for old in await _documents(session, driver_id):
            if old.id != doc.id and old.doc_type in group and old.status in ("APPROVED", "EXPIRED"):
                old.status = "SUPERSEDED"
        doc.status = "APPROVED"
        doc.expires_on = expires_on
        doc.rejection_code = doc.rejection_note = None
        if licence:
            doc.document_number = body.document_number or doc.document_number
            driver.licence_number = doc.document_number
            driver.licence_class = body.licence_class or driver.licence_class
            driver.licence_expiry = expires_on
    else:
        doc.status = "REJECTED"
        doc.rejection_code = body.reason_code
        doc.rejection_note = body.note
    doc.reviewed_by = principal.admin_id
    doc.reviewed_at = dt.datetime.now(dt.UTC)
    await record(
        session,
        AuditEntry(
            actor_type="ADMIN",
            actor_id=principal.admin_id,
            action="driver.document_reviewed",
            entity_type="driver_document",
            entity_id=str(doc.id),
            before_state=before,
            after_state={
                "status": doc.status,
                "doc_type": doc.doc_type,
                "driver_id": str(driver_id),
                "expires_on": str(doc.expires_on) if doc.expires_on else None,
            },
            reason=doc.rejection_code,
            ip_address=ip,
        ),
    )
    await session.commit()
    return _document_out(doc, {})


# ------------------------------------------------------------------- status changes
async def _transition(
    session: AsyncSession,
    driver: Driver,
    to_status: str,
    *,
    actor_type: str,
    actor_id: uuid.UUID | None,
    reason: str | None,
    event: str,
    ip: str | None,
    extra: dict[str, Any] | None = None,
) -> None:
    before = driver.status
    driver.status = to_status
    driver.status_reason = reason
    session.add(
        DriverStatusHistory(
            driver_id=driver.user_id,
            from_status=before,
            to_status=to_status,
            reason=reason,
            actor_type=actor_type,
            actor_id=actor_id,
        )
    )
    # Notifications (SMS and push, TC-ADM-013, TC-DRV-008) are sent from this event once the
    # notifications module exists.
    session.add(
        OutboxEvent(
            aggregate_type="driver",
            aggregate_id=driver.user_id,
            event_type=f"driver.{event}",
            payload={"from_status": before, "to_status": to_status, **(extra or {})},
        )
    )
    await record(
        session,
        AuditEntry(
            actor_type=actor_type,
            actor_id=actor_id,
            action=f"driver.{event}",
            entity_type="driver",
            entity_id=str(driver.user_id),
            before_state={"status": before},
            after_state={"status": to_status, **(extra or {})},
            reason=reason,
            ip_address=ip,
        ),
    )


def _require(driver: Driver, *statuses: str) -> None:
    if driver.status not in statuses:
        raise _conflict("INVALID_DRIVER_STATUS", f"Not allowed while the driver is {driver.status}")


def _not_on_trip(driver: Driver) -> None:
    if driver.current_trip_id is not None:  # TC-ADM-014
        raise _conflict("DRIVER_ON_TRIP", "Complete or reassign the active trip first")


async def approve(
    session: AsyncSession,
    principal: AdminPrincipal,
    driver_id: uuid.UUID,
    today: dt.date,
    ip: str | None,
) -> None:
    """API-233 (TC-ADM-012, TC-ADM-013)."""
    driver = await scoped_driver(session, principal, "drivers.approve", driver_id, lock=True)
    _require(driver, "PENDING_REVIEW")
    gaps = await approval_gaps(session, driver, today)
    if gaps:
        raise AppError(
            409,
            "APPLICATION_NOT_READY",
            "Approve every mandatory item and the vehicle first",
            errors=[{"field": g, "code": "not_approved", "message": "Not approved."} for g in gaps],
        )
    vehicle = await fleet.approved_vehicle(session, driver_id)
    assert vehicle is not None
    driver.active_vehicle_id = vehicle.id
    driver.approved_at = dt.datetime.now(dt.UTC)
    driver.approved_by = principal.admin_id
    await _transition(
        session,
        driver,
        "ACTIVE",
        actor_type="ADMIN",
        actor_id=principal.admin_id,
        reason=None,
        event="approved",
        ip=ip,
        extra={"vehicle_id": str(vehicle.id)},
    )
    await session.commit()


async def reject(
    session: AsyncSession,
    principal: AdminPrincipal,
    driver_id: uuid.UUID,
    body: RejectApplicationIn,
    ip: str | None,
) -> None:
    """API-234: ineligible or fraudulent applications. The vehicle stops holding its plate."""
    driver = await scoped_driver(session, principal, "drivers.approve", driver_id, lock=True)
    _require(driver, "PENDING_REVIEW", "CHANGES_REQUESTED")
    reason = fleet.format_reason(body.reason_code, body.note)
    closed = await fleet.close_vehicles(session, driver_id, to_status="REJECTED", reason=reason)
    await _transition(
        session,
        driver,
        "REJECTED",
        actor_type="ADMIN",
        actor_id=principal.admin_id,
        reason=reason,
        event="rejected",
        ip=ip,
        extra={"vehicles_closed": [str(v) for v in closed]},
    )
    await session.commit()


async def request_changes(
    session: AsyncSession,
    principal: AdminPrincipal,
    driver_id: uuid.UUID,
    body: RequestChangesIn,
    today: dt.date,
    ip: str | None,
) -> None:
    """API-235: back to the driver to fix the rejected items (DOC-15 §2)."""
    driver = await scoped_driver(session, principal, "drivers.verify", driver_id, lock=True)
    _require(driver, "PENDING_REVIEW")
    checklist = await onboarding(session, driver_id, today)
    rejected = [i.key for i in checklist.items if i.status == "REJECTED"]
    if not rejected:
        raise _conflict("NOTHING_REJECTED", "Reject the items the driver must fix first")
    await _transition(
        session,
        driver,
        "CHANGES_REQUESTED",
        actor_type="ADMIN",
        actor_id=principal.admin_id,
        reason=body.note,
        event="changes_requested",
        ip=ip,
        extra={"items": rejected},
    )
    await session.commit()


async def suspend(
    session: AsyncSession,
    principal: AdminPrincipal,
    driver_id: uuid.UUID,
    body: SuspendIn,
    ip: str | None,
) -> None:
    """API-236: temporary (``until``) or indefinite."""
    driver = await scoped_driver(session, principal, "drivers.suspend", driver_id, lock=True)
    _require(driver, "ACTIVE")
    _not_on_trip(driver)
    if body.until is not None and body.until <= dt.datetime.now(dt.UTC):
        raise AppError(422, "VALIDATION_ERROR", "The end of the suspension must be in the future")
    driver.suspended_until = body.until
    driver.is_online = False
    await _transition(
        session,
        driver,
        "SUSPENDED",
        actor_type="ADMIN",
        actor_id=principal.admin_id,
        reason=body.reason,
        event="suspended",
        ip=ip,
        extra={"until": body.until.isoformat() if body.until else None},
    )
    await session.commit()


async def reactivate(
    session: AsyncSession,
    principal: AdminPrincipal,
    driver_id: uuid.UUID,
    body: fleet.ReasonIn,
    ip: str | None,
) -> None:
    """API-237."""
    driver = await scoped_driver(session, principal, "drivers.suspend", driver_id, lock=True)
    _require(driver, "SUSPENDED")
    driver.suspended_until = None
    await _transition(
        session,
        driver,
        "ACTIVE",
        actor_type="ADMIN",
        actor_id=principal.admin_id,
        reason=body.reason,
        event="reactivated",
        ip=ip,
    )
    await session.commit()


async def deactivate(
    session: AsyncSession,
    principal: AdminPrincipal,
    driver_id: uuid.UUID,
    body: fleet.ReasonIn,
    ip: str | None,
) -> None:
    """API-238: permanent. The driver's vehicles are retired, which frees their plates."""
    driver = await scoped_driver(session, principal, "drivers.suspend", driver_id, lock=True)
    _require(driver, "ACTIVE", "SUSPENDED")
    _not_on_trip(driver)
    driver.is_online = False
    driver.suspended_until = None
    driver.active_vehicle_id = None
    retired = await fleet.close_vehicles(
        session, driver_id, to_status="RETIRED", reason=body.reason
    )
    await _transition(
        session,
        driver,
        "DEACTIVATED",
        actor_type="ADMIN",
        actor_id=principal.admin_id,
        reason=body.reason,
        event="deactivated",
        ip=ip,
        extra={"vehicles_retired": [str(v) for v in retired]},
    )
    await session.commit()


async def end_due_suspensions(session: AsyncSession, now: dt.datetime | None = None) -> int:
    """Temporary suspensions end by themselves (TC-ADM-015). Run by the scheduler."""
    now = now or dt.datetime.now(dt.UTC)
    due = list(
        await session.scalars(
            select(Driver)
            .where(Driver.status == "SUSPENDED", Driver.suspended_until <= now)
            .with_for_update(skip_locked=True)
            .limit(500)
        )
    )
    for driver in due:
        driver.suspended_until = None
        await _transition(
            session,
            driver,
            "ACTIVE",
            actor_type="SYSTEM",
            actor_id=None,
            reason="SUSPENSION_ENDED",
            event="reactivated",
            ip=None,
        )
    await session.commit()
    return len(due)
