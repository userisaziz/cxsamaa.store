"""Voiceprint enrollment for mobile users, and admin control of consent."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.deps import get_current_user, require_operator_up
from src.database import get_db
from src.models.enrollment import VoiceprintConsent
from src.models.salesperson import Salesperson
from src.models.transcript import SpeakerVoiceprint
from src.models.user import User, UserRole
from src.schemas.enrollment import (
    CompleteIn,
    ConsentAdminOut,
    EnrollmentStatusOut,
    SalespersonIn,
    UploadUrlIn,
    UploadUrlOut,
    VoiceprintAdminOut,
)
from src.services import enrollment as svc
from src.services.enrollment import EnrollmentError

router = APIRouter(prefix="/enrollment", tags=["Voiceprint enrollment"])
admin = APIRouter(prefix="/admin/enrollment", tags=["Admin enrollment"])

UPLOAD_EXPIRES = 900


def _bad(detail: str, code: int = status.HTTP_400_BAD_REQUEST) -> HTTPException:
    return HTTPException(status_code=code, detail=detail)


async def _authorize(db: AsyncSession, user: User, salesperson_id: uuid.UUID) -> None:
    """Salespeople act on themselves. Store managers act inside their store."""
    if user.role == UserRole.SALESPERSON:
        if user.salesperson_id != salesperson_id:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Not your voiceprint")
        return
    if user.role == UserRole.STORE_MANAGER:
        sp = (
            await db.execute(
                select(Salesperson).where(Salesperson.id == salesperson_id)
            )
        ).scalar_one_or_none()
        if sp is None or sp.store_id != user.store_id:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN, "Salesperson is outside your store"
            )
        return
    if user.role in (UserRole.BRAND_ADMIN, UserRole.SUPER_ADMIN):
        return
    raise HTTPException(status.HTTP_403_FORBIDDEN, "Role cannot manage enrollment")


@router.post("/consent", response_model=EnrollmentStatusOut)
async def grant(
    body: SalespersonIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _authorize(db, user, body.salesperson_id)
    try:
        await svc.grant_consent(db, body.salesperson_id, user.id)
    except EnrollmentError as exc:
        raise _bad(str(exc), status.HTTP_409_CONFLICT) from exc
    return await _status(db, body.salesperson_id)


@router.post("/withdraw", response_model=EnrollmentStatusOut)
async def withdraw(
    body: SalespersonIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Withdraw consent: delete voiceprints and their sample audio."""
    await _authorize(db, user, body.salesperson_id)
    keys = await _sample_keys_for(db, body.salesperson_id)
    try:
        await svc.withdraw_consent(db, body.salesperson_id, user.id)
    except EnrollmentError as exc:
        raise _bad(str(exc), status.HTTP_409_CONFLICT) from exc
    await _delete_objects(keys)
    return await _status(db, body.salesperson_id)


@router.post("/upload-url", response_model=UploadUrlOut)
async def upload_url(
    body: UploadUrlIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Presigned PUT into enrollment/<salesperson>/. Needs a granted consent."""
    from src.storage.local import get_storage

    await _authorize(db, user, body.salesperson_id)
    if await svc.current_consent(db, body.salesperson_id) != "granted":
        raise _bad(
            "Consent must be granted before uploading samples", status.HTTP_409_CONFLICT
        )
    key = svc.sample_key(body.salesperson_id)
    url = await run_in_threadpool(
        get_storage().generate_presigned_upload_url_sync,
        key,
        body.content_type,
        UPLOAD_EXPIRES,
    )
    return UploadUrlOut(key=key, upload_url=url, expires_in=UPLOAD_EXPIRES)


@router.post("/complete", response_model=EnrollmentStatusOut, status_code=202)
async def complete(
    body: CompleteIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Record the uploaded samples and queue the voiceprint computation."""
    await _authorize(db, user, body.salesperson_id)
    try:
        row = await svc.create_pending_voiceprint(db, body.salesperson_id, body.keys)
    except EnrollmentError as exc:
        raise _bad(str(exc), status.HTTP_409_CONFLICT) from exc
    await db.flush()
    await run_in_threadpool(_queue_enrollment, str(row.id))
    return await _status(db, body.salesperson_id)


@router.get("/status/{salesperson_id}", response_model=EnrollmentStatusOut)
async def get_status(
    salesperson_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _authorize(db, user, salesperson_id)
    return await _status(db, salesperson_id)


# ----- admin ---------------------------------------------------------------


@admin.get("/consents", response_model=list[ConsentAdminOut])
async def list_consents(
    salesperson_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_operator_up),
):
    stmt = (
        select(VoiceprintConsent)
        .order_by(VoiceprintConsent.created_at.desc())
        .limit(200)
    )
    if salesperson_id:
        stmt = stmt.where(VoiceprintConsent.salesperson_id == salesperson_id)
    rows = (await db.execute(stmt)).scalars().all()
    return [ConsentAdminOut.model_validate(r, from_attributes=True) for r in rows]


@admin.get("/voiceprints", response_model=list[VoiceprintAdminOut])
async def list_voiceprints(
    status_filter: str | None = None,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_operator_up),
):
    stmt = select(SpeakerVoiceprint).limit(200)
    if status_filter:
        stmt = stmt.where(SpeakerVoiceprint.status == status_filter)
    rows = (await db.execute(stmt)).scalars().all()
    return [VoiceprintAdminOut.model_validate(r, from_attributes=True) for r in rows]


@admin.post("/voiceprints/{voiceprint_id}/reject", response_model=VoiceprintAdminOut)
async def reject_voiceprint(
    voiceprint_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_operator_up),
):
    vp = (
        await db.execute(
            select(SpeakerVoiceprint).where(SpeakerVoiceprint.id == voiceprint_id)
        )
    ).scalar_one_or_none()
    if vp is None:
        raise _bad("Voiceprint not found", status.HTTP_404_NOT_FOUND)
    vp.status = "failed"
    vp.notes = "rejected by admin"
    await db.flush()
    return VoiceprintAdminOut.model_validate(vp, from_attributes=True)


@admin.delete("/voiceprints/{voiceprint_id}", status_code=204)
async def delete_voiceprint(
    voiceprint_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_operator_up),
):
    vp = (
        await db.execute(
            select(SpeakerVoiceprint).where(SpeakerVoiceprint.id == voiceprint_id)
        )
    ).scalar_one_or_none()
    if vp is None:
        raise _bad("Voiceprint not found", status.HTTP_404_NOT_FOUND)
    keys = svc.sample_keys_of(vp)
    await db.delete(vp)
    await db.flush()
    await _delete_objects(keys)


# ----- helpers -------------------------------------------------------------


async def _status(db: AsyncSession, salesperson_id: uuid.UUID) -> EnrollmentStatusOut:
    consent = await svc.current_consent(db, salesperson_id)
    vp = (
        await db.execute(
            select(SpeakerVoiceprint)
            .where(SpeakerVoiceprint.salesperson_id == salesperson_id)
            .order_by(SpeakerVoiceprint.id)
            .limit(1)
        )
    ).scalar_one_or_none()
    return EnrollmentStatusOut(
        salesperson_id=salesperson_id,
        consent=consent,
        voiceprint_id=vp.id if vp else None,
        voiceprint_status=vp.status if vp else None,
    )


async def _sample_keys_for(db: AsyncSession, salesperson_id: uuid.UUID) -> list[str]:
    rows = (
        (
            await db.execute(
                select(SpeakerVoiceprint).where(
                    SpeakerVoiceprint.salesperson_id == salesperson_id
                )
            )
        )
        .scalars()
        .all()
    )
    return [k for r in rows for k in svc.sample_keys_of(r)]


async def _delete_objects(keys: list[str]) -> None:
    from src.storage.local import get_storage

    storage = get_storage()
    for key in keys:
        try:
            await run_in_threadpool(storage.delete_sync, key)
        except Exception:  # noqa: BLE001 - a missing sample must not block withdrawal
            continue


def _queue_enrollment(voiceprint_id: str) -> None:
    from src.workers.enrollment_worker import enroll_voiceprint

    enroll_voiceprint.delay(voiceprint_id)
