"""Tenant scope: which brand, store or salesperson a user may see.

Every read or write of tenant data goes through here so that a user of one
brand can never reach another brand's recordings, conversations or metrics.

* SUPER_ADMIN and OPERATOR are platform staff and see everything.
* BRAND_ADMIN sees their brand.
* STORE_MANAGER sees their store.
* SALESPERSON sees only their own salesperson record.

A scope miss on a single resource is reported as 404, not 403, so ids of other
tenants cannot be probed.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from fastapi import HTTPException, status
from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.conversation import Conversation
from src.models.recording import Recording
from src.models.salesperson import Salesperson
from src.models.store import Store
from src.models.user import User, UserRole

UNRESTRICTED_ROLES = {UserRole.SUPER_ADMIN, UserRole.OPERATOR}


@dataclass(frozen=True)
class Scope:
    unrestricted: bool = False
    brand_id: uuid.UUID | None = None
    store_id: uuid.UUID | None = None
    salesperson_id: uuid.UUID | None = None
    # A scoped role with no brand/store/salesperson assigned sees nothing.
    empty: bool = False

    def allows(
        self,
        *,
        brand_id: uuid.UUID | None,
        store_id: uuid.UUID | None = None,
        salesperson_id: uuid.UUID | None = None,
    ) -> bool:
        if self.unrestricted:
            return True
        if self.empty:
            return False
        if self.brand_id is not None and _uuid(brand_id) != self.brand_id:
            return False
        if self.store_id is not None and _uuid(store_id) != self.store_id:
            return False
        if self.salesperson_id is not None and _uuid(salesperson_id) != self.salesperson_id:
            return False
        return True


def _uuid(value) -> uuid.UUID | None:
    if value is None or isinstance(value, uuid.UUID):
        return value
    try:
        return uuid.UUID(str(value))
    except (ValueError, TypeError):
        return None


def scope_for(user: User) -> Scope:
    role = user.role
    if role in UNRESTRICTED_ROLES:
        return Scope(unrestricted=True)
    if role == UserRole.BRAND_ADMIN:
        if user.brand_id is None:
            return Scope(empty=True)
        return Scope(brand_id=_uuid(user.brand_id))
    if role == UserRole.STORE_MANAGER:
        if user.store_id is None:
            return Scope(empty=True)
        return Scope(brand_id=_uuid(user.brand_id), store_id=_uuid(user.store_id))
    if role == UserRole.SALESPERSON:
        if user.salesperson_id is None:
            return Scope(empty=True)
        return Scope(
            brand_id=_uuid(user.brand_id),
            store_id=_uuid(user.store_id),
            salesperson_id=_uuid(user.salesperson_id),
        )
    return Scope(empty=True)


def not_found(what: str = "Resource") -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{what} not found")


# ── SQL filters ──────────────────────────────────────────────────────────────


def salesperson_ids(scope: Scope) -> Select:
    """Subquery of salesperson ids inside the scope."""
    stmt = select(Salesperson.id)
    if scope.empty:
        return stmt.where(Salesperson.id.is_(None))
    if scope.brand_id is not None:
        stmt = stmt.where(
            Salesperson.store_id.in_(select(Store.id).where(Store.brand_id == scope.brand_id))
        )
    if scope.store_id is not None:
        stmt = stmt.where(Salesperson.store_id == scope.store_id)
    if scope.salesperson_id is not None:
        stmt = stmt.where(Salesperson.id == scope.salesperson_id)
    return stmt


def recording_ids(scope: Scope) -> Select:
    return select(Recording.id).where(Recording.salesperson_id.in_(salesperson_ids(scope)))


def filter_recordings(stmt, scope: Scope | None):
    if scope is None or scope.unrestricted:
        return stmt
    return stmt.where(Recording.salesperson_id.in_(salesperson_ids(scope)))


def filter_conversations(stmt, scope: Scope | None):
    """Conversations are scoped through their recording (salesperson may be null)."""
    if scope is None or scope.unrestricted:
        return stmt
    return stmt.where(Conversation.recording_id.in_(recording_ids(scope)))


def filter_salespeople(stmt, scope: Scope | None):
    if scope is None or scope.unrestricted:
        return stmt
    return stmt.where(Salesperson.id.in_(salesperson_ids(scope)))


def filter_stores(stmt, scope: Scope | None):
    if scope is None or scope.unrestricted:
        return stmt
    if scope.empty:
        return stmt.where(Store.id.is_(None))
    if scope.store_id is not None:
        return stmt.where(Store.id == scope.store_id)
    return stmt.where(Store.brand_id == scope.brand_id)


def constrain_filters(
    scope: Scope,
    brand_id: str | None = None,
    store_id: str | None = None,
    salesperson_id: str | None = None,
) -> tuple[str | None, str | None, str | None]:
    """Force query-string filters inside the caller's scope.

    A filter that points outside the scope is refused with 403 (it is a list
    filter, so there is no id to hide). Missing filters are filled in from the
    scope so that services which only AND the filters they get stay isolated.
    """
    if scope.unrestricted:
        return brand_id, store_id, salesperson_id
    if scope.empty:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your account has no brand or store assigned")

    def pick(requested: str | None, forced: uuid.UUID | None, label: str) -> str | None:
        if forced is None:
            return requested
        if requested and _uuid(requested) != forced:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"{label} is outside your access")
        return str(forced)

    return (
        pick(brand_id, scope.brand_id, "Brand"),
        pick(store_id, scope.store_id, "Store"),
        pick(salesperson_id, scope.salesperson_id, "Salesperson"),
    )


# ── Single-resource loaders ──────────────────────────────────────────────────


async def _salesperson_in_scope(db: AsyncSession, scope: Scope, salesperson_id) -> bool:
    if scope.unrestricted:
        return True
    sp_id = _uuid(salesperson_id)
    if sp_id is None or scope.empty:
        return False
    row = (
        await db.execute(
            select(Salesperson.id, Salesperson.store_id, Store.brand_id)
            .join(Store, Store.id == Salesperson.store_id)
            .where(Salesperson.id == sp_id)
        )
    ).one_or_none()
    if row is None:
        return False
    sid, store_id, brand_id = row
    return scope.allows(brand_id=brand_id, store_id=store_id, salesperson_id=sid)


async def salesperson_brand(db: AsyncSession, salesperson_id) -> uuid.UUID | None:
    sp_id = _uuid(salesperson_id)
    if sp_id is None:
        return None
    return (
        await db.execute(
            select(Store.brand_id)
            .join(Salesperson, Salesperson.store_id == Store.id)
            .where(Salesperson.id == sp_id)
        )
    ).scalar_one_or_none()


async def ensure_salesperson(db: AsyncSession, user: User, salesperson_id) -> None:
    if not await _salesperson_in_scope(db, scope_for(user), salesperson_id):
        raise not_found("Salesperson")


async def ensure_store(db: AsyncSession, user: User, store_id) -> None:
    scope = scope_for(user)
    if scope.unrestricted:
        return
    sid = _uuid(store_id)
    store = (
        (await db.execute(select(Store).where(Store.id == sid))).scalar_one_or_none()
        if sid
        else None
    )
    if store is None or scope.empty:
        raise not_found("Store")
    # Compare brand and store only: a salesperson's own store is in scope (role
    # checks on the store routes decide what a salesperson may do there).
    if scope.brand_id is not None and store.brand_id != scope.brand_id:
        raise not_found("Store")
    if scope.store_id is not None and store.id != scope.store_id:
        raise not_found("Store")


def ensure_brand(user: User, brand_id) -> None:
    scope = scope_for(user)
    if scope.unrestricted:
        return
    if scope.empty or scope.brand_id is None or _uuid(brand_id) != scope.brand_id:
        raise not_found("Brand")


async def load_recording(db: AsyncSession, user: User, recording_id) -> Recording:
    """Fetch a recording the user may see, else 404."""
    rid = _uuid(recording_id)
    if rid is None:
        raise not_found("Recording")
    recording = (
        await db.execute(select(Recording).where(Recording.id == rid))
    ).scalar_one_or_none()
    if recording is None:
        raise not_found("Recording")
    if not await _salesperson_in_scope(db, scope_for(user), recording.salesperson_id):
        raise not_found("Recording")
    return recording


async def ensure_recording(db: AsyncSession, user: User, recording_id) -> None:
    await load_recording(db, user, recording_id)


async def ensure_conversation(db: AsyncSession, user: User, conversation_id) -> Conversation:
    cid = _uuid(conversation_id)
    if cid is None:
        raise not_found("Conversation")
    conv = (
        await db.execute(select(Conversation).where(Conversation.id == cid))
    ).scalar_one_or_none()
    if conv is None:
        raise not_found("Conversation")
    scope = scope_for(user)
    if not scope.unrestricted:
        rec_sp = (
            await db.execute(
                select(Recording.salesperson_id).where(Recording.id == conv.recording_id)
            )
        ).scalar_one_or_none()
        if not await _salesperson_in_scope(db, scope, rec_sp):
            raise not_found("Conversation")
    return conv
