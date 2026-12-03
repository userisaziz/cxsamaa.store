"""Guarded edits and deletes for brands, stores and salespeople.

Deletes refuse when records depend on the row. Recordings and transcripts
cascade in the ORM, so removing a store or salesperson that has data would
destroy evidence. The admin is told what to move or archive first.
"""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.pipeline_settings import AdminAuditLog
from src.models.recording import Recording
from src.models.salesperson import Salesperson
from src.models.store import Store
from src.models.user import User, UserRole


class OrgError(Exception):
    """A change that is not allowed; the message says why."""


class ScopeError(PermissionError):
    """The actor may not touch this record."""


def assert_brand_scope(actor: User, brand_id: uuid.UUID) -> None:
    if actor.role == UserRole.BRAND_ADMIN and actor.brand_id != brand_id:
        raise ScopeError("Brand admins can only change their own brand")


async def audit(
    db: AsyncSession,
    actor: User,
    action: str,
    entity: str,
    entity_id: str,
    payload: dict,
) -> None:
    db.add(
        AdminAuditLog(
            id=uuid.uuid4(),
            actor_id=actor.id,
            action=action,
            entity=entity,
            entity_id=entity_id,
            payload=payload,
        )
    )


async def _count(db: AsyncSession, stmt) -> int:
    return int(
        (
            await db.execute(select(func.count()).select_from(stmt.subquery()))
        ).scalar_one()
    )


async def load_store(db: AsyncSession, store_id: uuid.UUID) -> Store:
    store = (
        await db.execute(select(Store).where(Store.id == store_id))
    ).scalar_one_or_none()
    if store is None:
        raise LookupError("Store not found")
    return store


async def load_salesperson(db: AsyncSession, salesperson_id: uuid.UUID) -> Salesperson:
    sp = (
        await db.execute(select(Salesperson).where(Salesperson.id == salesperson_id))
    ).scalar_one_or_none()
    if sp is None:
        raise LookupError("Salesperson not found")
    return sp


async def delete_store(db: AsyncSession, actor: User, store_id: uuid.UUID) -> None:
    store = await load_store(db, store_id)
    assert_brand_scope(actor, store.brand_id)
    people = await _count(
        db, select(Salesperson.id).where(Salesperson.store_id == store_id)
    )
    if people:
        raise OrgError(
            f"This store has {people} salesperson(s). "
            "Move or remove them before deleting the store."
        )
    await audit(db, actor, "delete", "store", str(store_id), {"name": store.name})
    await db.delete(store)
    await db.flush()


async def delete_salesperson(
    db: AsyncSession, actor: User, salesperson_id: uuid.UUID
) -> None:
    sp = await load_salesperson(db, salesperson_id)
    store = await load_store(db, sp.store_id)
    assert_brand_scope(actor, store.brand_id)
    from src.models.enrollment import VoiceprintConsent
    from src.models.transcript import SpeakerVoiceprint

    consents = await _count(
        db,
        select(VoiceprintConsent.id).where(
            VoiceprintConsent.salesperson_id == salesperson_id
        ),
    )
    if consents:
        raise OrgError(
            "This salesperson has consent records. They are kept for audit, so the "
            "salesperson cannot be deleted. Withdraw consent to remove the voiceprint."
        )
    prints = await _count(
        db,
        select(SpeakerVoiceprint.id).where(
            SpeakerVoiceprint.salesperson_id == salesperson_id
        ),
    )
    if prints:
        raise OrgError(
            "This salesperson has voiceprints. Withdraw consent first, then try again."
        )
    recs = await _count(
        db, select(Recording.id).where(Recording.salesperson_id == salesperson_id)
    )
    if recs:
        raise OrgError(
            f"This salesperson has {recs} recording(s). "
            "Their history must be kept, so they cannot be deleted."
        )
    await audit(
        db, actor, "delete", "salesperson", str(salesperson_id), {"name": sp.name}
    )
    await db.delete(sp)
    await db.flush()


async def delete_brand(
    db: AsyncSession, actor: User, brand_id: uuid.UUID, brand_name: str
) -> None:
    assert_brand_scope(actor, brand_id)
    stores = await _count(db, select(Store.id).where(Store.brand_id == brand_id))
    if stores:
        raise OrgError(f"This brand has {stores} store(s). Delete or move them first.")
    users = await _count(db, select(User.id).where(User.brand_id == brand_id))
    if users:
        raise OrgError(
            f"This brand has {users} user account(s). "
            "Reassign them before deleting the brand."
        )
    from src.models.brand import Brand

    brand = (
        await db.execute(select(Brand).where(Brand.id == brand_id))
    ).scalar_one_or_none()
    if brand is None:
        raise LookupError("Brand not found")
    await audit(db, actor, "delete", "brand", str(brand_id), {"name": brand_name})
    await db.delete(brand)
    await db.flush()
