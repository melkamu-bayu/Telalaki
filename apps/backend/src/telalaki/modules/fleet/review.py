"""Staff review of vehicles (FR-ADM-VEH-01, DOC-15 §4; API-240…244).

The drivers module checks the staff member's permission and city scope (a vehicle's city is
its driver's city) before calling these functions.
"""

import datetime as dt
import uuid
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.errors import AppError
from telalaki.modules.audit.api import AuditEntry, record
from telalaki.modules.fleet.models import Vehicle, VehicleCategory, VehicleDocument
from telalaki.modules.fleet.onboarding import (
    ACTIVE_VEHICLE,
    EXPIRY_REQUIRED,
    check_limits,
    current_documents,
    photos,
    required_documents,
    vehicle_out,
)
from telalaki.modules.fleet.review_schemas import (
    AdminVehicleDetailOut,
    AdminVehicleOut,
    AdminVehiclesOut,
    DocumentReviewIn,
    ReasonIn,
    ReviewDocumentOut,
    ReviewPhotoOut,
    VehicleReviewIn,
    format_reason,
    split_reason,
)
from telalaki.modules.media.api import DownloadUrlOut, MediaStatic, review_urls

MIN_VALIDITY_DAYS = 30  # DOC-15 §4: insurance and inspection valid for at least 30 days


def _conflict(code: str, title: str) -> AppError:
    return AppError(409, code, title)


def not_found() -> AppError:
    return AppError(404, "NOT_FOUND", "Vehicle not found")


async def vehicle_owner(session: AsyncSession, vehicle_id: uuid.UUID) -> uuid.UUID | None:
    """The driver of a vehicle, for the caller's scope check."""
    return await session.scalar(select(Vehicle.driver_id).where(Vehicle.id == vehicle_id))


async def _locked(session: AsyncSession, vehicle_id: uuid.UUID) -> Vehicle:
    vehicle = await session.get(Vehicle, vehicle_id, with_for_update=True)
    if vehicle is None:
        raise not_found()
    return vehicle


async def _next_expiry(session: AsyncSession, vehicle_id: uuid.UUID) -> dt.date | None:
    return await session.scalar(
        select(func.min(VehicleDocument.expires_on)).where(
            VehicleDocument.vehicle_id == vehicle_id, VehicleDocument.status == "APPROVED"
        )
    )


async def _admin_out(session: AsyncSession, vehicle: Vehicle) -> AdminVehicleOut:
    base = await vehicle_out(session, vehicle)
    code, note = split_reason(vehicle.status_reason)
    return AdminVehicleOut(
        **base.model_dump(),
        driver_id=vehicle.driver_id,
        reason_code=code,
        reason_note=note,
        approved_at=vehicle.approved_at,
        created_at=vehicle.created_at,
        next_expiry=await _next_expiry(session, vehicle.id),
    )


# ------------------------------------------------------------------------- reads
async def list_vehicles(
    session: AsyncSession,
    *,
    driver_scope: Select[Any] | None,
    status: str | None,
    category_code: str | None,
    plate: str | None,
    expiring_before: dt.date | None,
    driver_id: uuid.UUID | None,
    limit: int,
    offset: int,
) -> AdminVehiclesOut:
    """API-240. ``driver_scope`` selects the drivers the staff member may see (None: all)."""
    query = select(Vehicle)
    if driver_scope is not None:
        query = query.where(Vehicle.driver_id.in_(driver_scope))
    if driver_id is not None:
        query = query.where(Vehicle.driver_id == driver_id)
    if status is not None:
        query = query.where(Vehicle.status == status)
    if category_code is not None:
        query = query.join(VehicleCategory, VehicleCategory.id == Vehicle.category_id).where(
            VehicleCategory.code == category_code
        )
    if plate:
        needle = "".join(plate.split()).replace("-", "").upper()
        query = query.where(
            func.concat(Vehicle.plate_region, Vehicle.plate_code, Vehicle.plate_number).contains(
                needle, autoescape=True
            )
        )
    if expiring_before is not None:
        query = query.where(
            select(VehicleDocument.id)
            .where(
                VehicleDocument.vehicle_id == Vehicle.id,
                VehicleDocument.status == "APPROVED",
                VehicleDocument.expires_on <= expiring_before,
            )
            .exists()
        )
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = await session.scalars(
        query.order_by(Vehicle.created_at.desc(), Vehicle.id.desc()).limit(limit).offset(offset)
    )
    return AdminVehiclesOut(items=[await _admin_out(session, v) for v in rows], total=total)


async def review_documents(
    session: AsyncSession, static: MediaStatic, vehicle_id: uuid.UUID
) -> list[ReviewDocumentOut]:
    docs = list(
        await session.scalars(
            select(VehicleDocument)
            .where(VehicleDocument.vehicle_id == vehicle_id)
            .order_by(VehicleDocument.created_at.desc(), VehicleDocument.id.desc())
        )
    )
    urls = await review_urls(session, static, [d.file_id for d in docs])
    return [_document_out(d, urls) for d in docs]


def _document_out(d: VehicleDocument, urls: dict[uuid.UUID, DownloadUrlOut]) -> ReviewDocumentOut:
    return ReviewDocumentOut(
        id=d.id,
        doc_type=d.doc_type,
        status=d.status,
        document_number=d.document_number,
        expires_on=d.expires_on,
        rejection_code=d.rejection_code,
        rejection_note=d.rejection_note,
        reviewed_by=d.reviewed_by,
        reviewed_at=d.reviewed_at,
        created_at=d.created_at,
        files={"FRONT": urls.get(d.file_id)},
    )


async def vehicle_detail(
    session: AsyncSession, static: MediaStatic, vehicle_id: uuid.UUID
) -> AdminVehicleDetailOut:
    """API-241: everything the officer compares (DOC-13 AS-12)."""
    vehicle = await session.get(Vehicle, vehicle_id)
    if vehicle is None:
        raise not_found()
    shots = await photos(session, vehicle.id)
    urls = await review_urls(session, static, [p.file_id for p in shots])
    return AdminVehicleDetailOut(
        **(await _admin_out(session, vehicle)).model_dump(),
        review_documents=await review_documents(session, static, vehicle.id),
        review_photos=[ReviewPhotoOut(angle=p.angle, file=urls.get(p.file_id)) for p in shots],
    )


async def vehicles_of(session: AsyncSession, driver_id: uuid.UUID) -> list[Vehicle]:
    rows = await session.scalars(
        select(Vehicle)
        .where(Vehicle.driver_id == driver_id, Vehicle.status != "RETIRED")
        .order_by(Vehicle.created_at.desc())
    )
    return list(rows)


# ------------------------------------------------------------------------ writes
def _audit(
    admin_id: uuid.UUID,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID,
    before: dict[str, Any],
    after: dict[str, Any],
    reason: str | None,
    ip: str | None,
) -> AuditEntry:
    return AuditEntry(
        actor_type="ADMIN",
        actor_id=admin_id,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        before_state=before,
        after_state=after,
        reason=reason,
        ip_address=ip,
    )


async def review_document(
    session: AsyncSession,
    *,
    admin_id: uuid.UUID,
    vehicle_id: uuid.UUID,
    document_id: uuid.UUID,
    body: DocumentReviewIn,
    today: dt.date,
    ip: str | None,
) -> ReviewDocumentOut:
    """API-243. Approving a renewal supersedes the older approved document (FR-DRV-21)."""
    vehicle = await _locked(session, vehicle_id)
    doc = await session.scalar(
        select(VehicleDocument)
        .where(VehicleDocument.id == document_id, VehicleDocument.vehicle_id == vehicle.id)
        .with_for_update()
    )
    if doc is None:
        raise AppError(404, "NOT_FOUND", "Document not found")
    if doc.status != "PENDING":
        raise _conflict("ALREADY_REVIEWED", "This document has already been reviewed")
    before = {"status": doc.status, "expires_on": doc.expires_on}
    if body.decision == "APPROVE":
        expires_on = body.expires_on or doc.expires_on
        if doc.doc_type in EXPIRY_REQUIRED and expires_on is None:
            raise AppError(
                422,
                "VALIDATION_ERROR",
                "Validation error",
                errors=[
                    {"field": "expires_on", "code": "required", "message": "Enter the expiry."}
                ],
            )
        if expires_on is not None and expires_on <= today:
            raise _conflict("DOCUMENT_EXPIRED", "The document has expired")
        for old in await current_documents(session, vehicle.id):
            if old.doc_type == doc.doc_type and old.status in ("APPROVED", "EXPIRED"):
                old.status = "SUPERSEDED"
        doc.status = "APPROVED"
        doc.expires_on = expires_on
        doc.rejection_code = doc.rejection_note = None
    else:
        doc.status = "REJECTED"
        doc.rejection_code = body.reason_code
        doc.rejection_note = body.note
    doc.reviewed_by = admin_id
    doc.reviewed_at = dt.datetime.now(dt.UTC)
    await record(
        session,
        _audit(
            admin_id,
            "vehicle.document_reviewed",
            "vehicle_document",
            doc.id,
            {k: str(v) if v else None for k, v in before.items()},
            {
                "status": doc.status,
                "doc_type": doc.doc_type,
                "vehicle_id": str(vehicle.id),
                "expires_on": str(doc.expires_on) if doc.expires_on else None,
            },
            doc.rejection_code,
            ip,
        ),
    )
    await session.commit()
    return _document_out(doc, {})  # decision answers carry no file links


async def review_vehicle(
    session: AsyncSession,
    *,
    admin_id: uuid.UUID,
    vehicle_id: uuid.UUID,
    body: VehicleReviewIn,
    today: dt.date,
    ip: str | None,
) -> AdminVehicleOut:
    """API-242. Approve a pending vehicle (or lift a suspension) or reject it (TC-ADM-016).

    Approval needs every required document approved, insurance and inspection valid for at
    least 30 more days and every required photo; corrected values must stay within the
    category maximums.
    """
    vehicle = await _locked(session, vehicle_id)
    if vehicle.status not in ("PENDING", "SUSPENDED"):
        raise _conflict("VEHICLE_NOT_REVIEWABLE", "Only pending or suspended vehicles")
    before = {"status": vehicle.status}
    category = await session.get(VehicleCategory, vehicle.category_id)
    assert category is not None
    if body.decision == "APPROVE":
        corrections = body.model_dump(
            exclude_unset=True, exclude={"decision", "reason_code", "note"}
        )
        if any(v is None for v in corrections.values()):
            raise AppError(422, "VALIDATION_ERROR", "Corrections cannot be empty")
        before |= {k: getattr(vehicle, k) for k in corrections}
        for key, value in corrections.items():
            setattr(vehicle, key, value)
        check_limits(vehicle, category)
        docs = {d.doc_type: d for d in await current_documents(session, vehicle.id)}
        open_items = [
            f"VEHICLE_DOCUMENT:{t}"
            for t in required_documents(category, vehicle)
            if t not in docs or docs[t].status != "APPROVED"
        ]
        soon = today + dt.timedelta(days=MIN_VALIDITY_DAYS)
        open_items += [
            f"VEHICLE_DOCUMENT:{t}:EXPIRES_WITHIN_{MIN_VALIDITY_DAYS}_DAYS"
            for t in sorted(EXPIRY_REQUIRED)
            if t in docs and (expiry := docs[t].expires_on) is not None and expiry < soon
        ]
        taken = {p.angle for p in await photos(session, vehicle.id)}
        open_items += [f"VEHICLE_PHOTO:{a}" for a in category.required_photos if a not in taken]
        if open_items:
            raise AppError(
                409,
                "VEHICLE_NOT_READY",
                "Review every required document and photo first",
                errors=[
                    {"field": i, "code": "not_ready", "message": "Not approved."}
                    for i in open_items
                ],
            )
        vehicle.status = "APPROVED"
        vehicle.status_reason = None
        vehicle.approved_by = admin_id
        vehicle.approved_at = dt.datetime.now(dt.UTC)
        reason = None
    else:
        vehicle.status = "REJECTED"
        reason = format_reason(body.reason_code or "OTHER", body.note)
        vehicle.status_reason = reason
    await record(
        session,
        _audit(
            admin_id,
            "vehicle.reviewed",
            "vehicle",
            vehicle.id,
            before,
            {"status": vehicle.status} | {k: getattr(vehicle, k) for k in before if k != "status"},
            reason,
            ip,
        ),
    )
    await session.commit()
    return await _admin_out(session, vehicle)


async def suspend_vehicle(
    session: AsyncSession,
    *,
    admin_id: uuid.UUID,
    vehicle_id: uuid.UUID,
    body: ReasonIn,
    ip: str | None,
) -> AdminVehicleOut:
    """API-244. Lifted with an approving review (API-242)."""
    vehicle = await _locked(session, vehicle_id)
    if vehicle.status != "APPROVED":
        raise _conflict("VEHICLE_NOT_APPROVED", "Only approved vehicles can be suspended")
    vehicle.status = "SUSPENDED"
    vehicle.status_reason = body.reason
    await record(
        session,
        _audit(
            admin_id,
            "vehicle.suspended",
            "vehicle",
            vehicle.id,
            {"status": "APPROVED"},
            {"status": "SUSPENDED"},
            body.reason,
            ip,
        ),
    )
    await session.commit()
    return await _admin_out(session, vehicle)


async def close_vehicles(
    session: AsyncSession, driver_id: uuid.UUID, *, to_status: str, reason: str
) -> list[uuid.UUID]:
    """When an application is rejected (``REJECTED``) or a driver deactivated (``RETIRED``),
    their vehicles stop holding their plates. The caller commits and audits."""
    closed = []
    for vehicle in await vehicles_of(session, driver_id):
        if to_status == "RETIRED" or vehicle.status in ACTIVE_VEHICLE:
            vehicle.status = to_status
            vehicle.status_reason = reason
            closed.append(vehicle.id)
    return closed


async def approved_vehicle(session: AsyncSession, driver_id: uuid.UUID) -> Vehicle | None:
    return await session.scalar(
        select(Vehicle)
        .where(Vehicle.driver_id == driver_id, Vehicle.status == "APPROVED")
        .order_by(Vehicle.approved_at.desc())
        .limit(1)
    )


async def category_of(session: AsyncSession, vehicle: Vehicle) -> VehicleCategory:
    category = await session.get(VehicleCategory, vehicle.category_id)
    assert category is not None
    return category
