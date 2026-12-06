"""Driver onboarding (FR-DRV-01…04, FR-DRV-21; DOC-15 §2; API-062…071).

Statuses: ``REGISTERED`` and ``CHANGES_REQUESTED`` may edit the application; submitting moves
it to ``PENDING_REVIEW`` (read-only). ``ACTIVE`` and ``SUSPENDED`` drivers may upload renewed
documents. Review decisions (approve, reject, request changes) come with the admin API (M3.4).
"""

import datetime as dt
import uuid
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.errors import AppError
from telalaki.core.outbox import OutboxEvent
from telalaki.modules.audit.api import AuditEntry, record
from telalaki.modules.drivers.models import Driver, DriverDocument, DriverStatusHistory
from telalaki.modules.drivers.onboarding_schemas import (
    ChecklistItem,
    DriverDocumentIn,
    DriverDocumentOut,
    DriverDocumentsOut,
    DriverProfilePatch,
    OnboardingOut,
)
from telalaki.modules.fleet import api as fleet
from telalaki.modules.identity.api import get_user
from telalaki.modules.media.api import attach_file, release_file

EDITABLE = ("REGISTERED", "CHANGES_REQUESTED")
RENEWAL = ("ACTIVE", "SUSPENDED")
TWO_SIDED = frozenset({"NATIONAL_ID", "DRIVING_LICENCE"})  # FR-DRV-02 front and back
IDENTITY = ("NATIONAL_ID", "PASSPORT")
NO_NUMBER = frozenset({"NATIONAL_ID", "PASSPORT"})  # never stored in plain text
OPTIONAL = ("TIN_CERTIFICATE", "POLICE_CLEARANCE")  # Q-04, Q-12: optional at MVP
BLOCKING = frozenset({"MISSING", "REJECTED", "EXPIRED"})


def _validation(field: str, code: str, message: str) -> AppError:
    return AppError(
        422,
        "VALIDATION_ERROR",
        "Validation error",
        errors=[{"field": field, "code": code, "message": message}],
    )


def _locked() -> AppError:
    return AppError(409, "APPLICATION_LOCKED", "The application cannot be changed now")


async def _driver(session: AsyncSession, user_id: uuid.UUID, *, lock: bool = False) -> Driver:
    driver = await session.get(Driver, user_id, with_for_update=lock)
    if driver is None:
        raise AppError(409, "PROFILE_REQUIRED", "Create the driver profile first")
    return driver


async def driver_context(session: AsyncSession, user_id: uuid.UUID) -> fleet.DriverContext:
    driver = await _driver(session, user_id)
    user = await get_user(session, user_id)
    return fleet.DriverContext(
        user_id=user_id,
        city_id=driver.city_id,
        full_name=(user.full_name if user else None) or "",
        can_edit_application=driver.status in EDITABLE,
        can_renew=driver.status in RENEWAL,
    )


# ------------------------------------------------------------------- profile (API-062)
async def update_profile(
    session: AsyncSession, user_id: uuid.UUID, body: DriverProfilePatch
) -> None:
    driver = await _driver(session, user_id, lock=True)
    changes = body.model_dump(exclude_unset=True)
    if "selfie_file_id" in changes:
        if driver.status not in EDITABLE:
            raise _locked()  # a new selfie after approval needs re-verification via support
        if body.selfie_file_id is None:
            raise _validation("selfie_file_id", "required", "Take a selfie.")
        await attach_file(
            session,
            file_id=body.selfie_file_id,
            owner_id=user_id,
            purposes=frozenset({"DRIVER_SELFIE"}),
            field="selfie_file_id",
        )
        if driver.selfie_file_id is not None:
            await release_file(session, driver.selfie_file_id)
        driver.selfie_file_id = body.selfie_file_id
    for key in ("gender", "emergency_contact_name", "emergency_contact_phone"):
        if key in changes:
            if changes[key] is None and key != "gender":
                raise _validation(key, "required", "This field cannot be empty.")
            setattr(driver, key, changes[key])
    user = await get_user(session, user_id)
    if user is not None and driver.emergency_contact_phone == user.phone_e164:
        raise _validation("emergency_contact_phone", "own_number", "Use someone else's number.")
    await session.commit()


# ------------------------------------------------------------- documents (API-064/065)
def _doc_out(d: DriverDocument) -> DriverDocumentOut:
    return DriverDocumentOut(
        id=d.id,
        doc_type=d.doc_type,
        status=d.status,
        has_back=d.back_file_id is not None,
        expires_on=d.expires_on,
        rejection_code=d.rejection_code,
        rejection_note=d.rejection_note,
        created_at=d.created_at,
    )


async def _current_documents(session: AsyncSession, driver_id: uuid.UUID) -> list[DriverDocument]:
    rows = await session.scalars(
        select(DriverDocument)
        .where(DriverDocument.driver_id == driver_id, DriverDocument.status != "SUPERSEDED")
        .order_by(DriverDocument.created_at.desc(), DriverDocument.id.desc())
    )
    return list(rows)


async def list_documents(session: AsyncSession, user_id: uuid.UUID) -> DriverDocumentsOut:
    await _driver(session, user_id)
    return DriverDocumentsOut(
        items=[_doc_out(d) for d in await _current_documents(session, user_id)]
    )


async def add_document(
    session: AsyncSession, user_id: uuid.UUID, body: DriverDocumentIn, today: dt.date
) -> DriverDocumentOut:
    driver = await _driver(session, user_id, lock=True)
    if driver.status not in EDITABLE + RENEWAL:
        raise _locked()
    if body.doc_type in TWO_SIDED and body.back_file_id is None:
        raise _validation("back_file_id", "required", "Add a photo of the back.")
    if body.doc_type in NO_NUMBER and body.document_number is not None:
        raise _validation("document_number", "not_allowed", "Do not enter the ID number.")
    if body.doc_type == "DRIVING_LICENCE":
        for field, value in (
            ("document_number", body.document_number),
            ("licence_class", body.licence_class),
            ("expires_on", body.expires_on),
        ):
            if value is None:
                raise _validation(field, "required", "Required for the driving licence.")
    elif body.licence_class is not None:
        raise _validation("licence_class", "not_allowed", "Only for the driving licence.")
    if body.expires_on is not None and body.expires_on <= today:
        raise _validation("expires_on", "expired", "The document has expired.")
    if body.issued_on is not None and body.issued_on > today:
        raise _validation("issued_on", "in_future", "Check the issue date.")
    if body.back_file_id is not None and body.back_file_id == body.front_file_id:
        raise _validation("back_file_id", "same_file", "Use separate photos.")
    for field, file_id in (
        ("front_file_id", body.front_file_id),
        ("back_file_id", body.back_file_id),
    ):
        if file_id is not None:
            await attach_file(
                session,
                file_id=file_id,
                owner_id=user_id,
                purposes=frozenset({"DRIVER_DOCUMENT"}),
                field=field,
            )
    replaced = {body.doc_type, *(IDENTITY if body.doc_type in IDENTITY else ())}
    for old in await _current_documents(session, user_id):
        # Pending or rejected uploads are replaced; an approved one stays valid until the new
        # one is reviewed (FR-DRV-21). A passport replaces a pending national ID and back.
        if old.doc_type in replaced and old.status in ("PENDING", "REJECTED"):
            old.status = "SUPERSEDED"
    document = DriverDocument(
        driver_id=user_id,
        doc_type=body.doc_type,
        front_file_id=body.front_file_id,
        back_file_id=body.back_file_id,
        document_number=body.document_number,
        issued_on=body.issued_on,
        expires_on=body.expires_on,
    )
    session.add(document)
    if body.doc_type == "DRIVING_LICENCE":
        # Declared values; the officer confirms them against the licence image.
        driver.licence_number = body.document_number
        driver.licence_class = body.licence_class
        driver.licence_expiry = body.expires_on
    await session.commit()
    await session.refresh(document)
    return _doc_out(document)


# -------------------------------------------------------------- checklist (API-063)
class _Reviewed(Protocol):
    """Driver and vehicle documents share these columns."""

    status: str
    expires_on: dt.date | None
    rejection_code: str | None
    rejection_note: str | None


def _doc_item(key: str, doc: _Reviewed | None, today: dt.date, *, required: bool) -> ChecklistItem:
    if doc is None:
        return ChecklistItem(key=key, required=required, status="MISSING")
    status = doc.status
    if status == "APPROVED" and doc.expires_on is not None and doc.expires_on < today:
        status = "EXPIRED"
    return ChecklistItem(
        key=key,
        required=required,
        status=status,
        rejection_code=doc.rejection_code,
        rejection_note=doc.rejection_note,
        expires_on=doc.expires_on,
    )


async def onboarding(session: AsyncSession, user_id: uuid.UUID, today: dt.date) -> OnboardingOut:
    driver = await _driver(session, user_id)
    docs = await _current_documents(session, user_id)

    def newest(*types: str) -> DriverDocument | None:
        return next((d for d in docs if d.doc_type in types), None)

    items = [
        ChecklistItem(
            key="SELFIE",
            required=True,
            status="PROVIDED" if driver.selfie_file_id else "MISSING",
        ),
        _doc_item("IDENTITY", newest(*IDENTITY), today, required=True),
        _doc_item("DRIVING_LICENCE", newest("DRIVING_LICENCE"), today, required=True),
    ]
    vehicle = await fleet.onboarding_vehicle(session, user_id)
    if vehicle is None:
        items.append(ChecklistItem(key="VEHICLE", required=True, status="MISSING"))
    else:
        vehicle_reason = (
            fleet.split_reason(vehicle.status_reason)
            if vehicle.status == "REJECTED"
            else (None, None)
        )
        items.append(
            ChecklistItem(
                key="VEHICLE",
                required=True,
                status={"APPROVED": "APPROVED", "REJECTED": "REJECTED"}.get(
                    vehicle.status, "PENDING"
                ),
                rejection_code=vehicle_reason[0],
                rejection_note=vehicle_reason[1],
            )
        )
        category = await fleet.vehicle_category(session, vehicle)
        vehicle_docs = await fleet.current_documents(session, vehicle.id)
        for doc_type in fleet.required_documents(category, vehicle):
            doc = next((d for d in vehicle_docs if d.doc_type == doc_type), None)
            items.append(_doc_item(f"VEHICLE_DOCUMENT:{doc_type}", doc, today, required=True))
        taken = {p.angle for p in await fleet.photos(session, vehicle.id)}
        items.extend(
            ChecklistItem(
                key=f"VEHICLE_PHOTO:{angle}",
                required=True,
                status="PROVIDED" if angle in taken else "MISSING",
            )
            for angle in category.required_photos
        )
    items.extend(_doc_item(t, newest(t), today, required=False) for t in OPTIONAL)
    complete = all(i.status not in BLOCKING for i in items if i.required)
    return OnboardingOut(
        status=driver.status,
        status_reason=driver.status_reason,
        vehicle_id=vehicle.id if vehicle else None,
        items=items,
        can_submit=driver.status in EDITABLE and complete,
    )


# ----------------------------------------------------------------- submit (API-071)
async def submit(
    session: AsyncSession,
    user_id: uuid.UUID,
    today: dt.date,
    ip: str | None,
) -> OnboardingOut:
    driver = await _driver(session, user_id, lock=True)
    if driver.status not in EDITABLE:
        raise _locked()
    checklist = await onboarding(session, user_id, today)
    if not checklist.can_submit:
        open_items = [i.key for i in checklist.items if i.required and i.status in BLOCKING]
        raise AppError(
            422,
            "APPLICATION_INCOMPLETE",
            "Complete the checklist first",
            errors=[
                {"field": key, "code": "incomplete", "message": "Not done yet."}
                for key in open_items
            ],
        )
    before = driver.status
    driver.status = "PENDING_REVIEW"
    driver.status_reason = None
    session.add(
        DriverStatusHistory(
            driver_id=user_id,
            from_status=before,
            to_status="PENDING_REVIEW",
            actor_type="DRIVER",
            actor_id=user_id,
        )
    )
    # Notifications (TC-DRV-006: SMS and push) are sent from this event once the
    # notifications module exists; the event is stored with the change either way.
    session.add(
        OutboxEvent(
            aggregate_type="driver",
            aggregate_id=user_id,
            event_type="driver.application_submitted",
            payload={"from_status": before, "vehicle_id": str(checklist.vehicle_id)},
        )
    )
    await record(
        session,
        AuditEntry(
            actor_type="DRIVER",
            actor_id=user_id,
            action="driver.application_submitted",
            entity_type="driver",
            entity_id=str(user_id),
            before_state={"status": before},
            after_state={"status": "PENDING_REVIEW"},
            ip_address=ip,
        ),
    )
    await session.commit()
    return await onboarding(session, user_id, today)


async def name_locked(session: AsyncSession, user_id: uuid.UUID) -> bool:
    """A driver's name is verified against the ID: fixed once the application is submitted."""
    driver = await session.get(Driver, user_id)
    return driver is not None and driver.status not in EDITABLE
