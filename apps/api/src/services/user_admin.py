"""Create users for onboarding, with role-appropriate scope and an audit entry."""

from __future__ import annotations

import secrets
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.pipeline_settings import AdminAuditLog
from src.models.salesperson import Salesperson
from src.models.store import Store
from src.models.user import User, UserRole
from src.services.auth import hash_password

# Who may create whom. Brand admins only manage their own brand. OPERATOR is a
# platform-wide role (pipeline control across every brand), so only a super
# admin may create one.
CREATABLE_ROLES = {
    UserRole.BRAND_ADMIN: {
        UserRole.STORE_MANAGER,
        UserRole.SALESPERSON,
    },
    UserRole.SUPER_ADMIN: set(UserRole),
}


class InviteError(Exception):
    pass


def _scope_ok(role: UserRole, brand_id, store_id, salesperson_id) -> None:
    if role == UserRole.SUPER_ADMIN:
        return
    if role in (UserRole.STORE_MANAGER, UserRole.OPERATOR) and brand_id is None:
        raise InviteError("A brand is required for this role")
    if role == UserRole.STORE_MANAGER and store_id is None:
        raise InviteError("A store is required for a store manager")
    if role == UserRole.SALESPERSON and (salesperson_id is None or store_id is None):
        raise InviteError("A salesperson account needs a salesperson and a store")


async def invite_user(
    db: AsyncSession,
    actor: User,
    *,
    email: str,
    full_name: str,
    role: UserRole,
    brand_id: uuid.UUID | None,
    store_id: uuid.UUID | None,
    salesperson_id: uuid.UUID | None,
) -> tuple[User, str]:
    allowed = CREATABLE_ROLES.get(actor.role, set())
    if role not in allowed:
        raise PermissionError(f"{actor.role.value} cannot create {role.value} users")
    if actor.role == UserRole.BRAND_ADMIN:
        brand_id = actor.brand_id  # brand admins cannot place users in other brands
        if brand_id is None:
            raise PermissionError("Brand admin has no brand")

    _scope_ok(role, brand_id, store_id, salesperson_id)

    if store_id is not None:
        store = (
            await db.execute(select(Store).where(Store.id == store_id))
        ).scalar_one_or_none()
        if store is None:
            raise InviteError("Store not found")
        if brand_id is not None and store.brand_id != brand_id:
            raise InviteError("Store does not belong to the brand")
    if salesperson_id is not None:
        sp = (
            await db.execute(
                select(Salesperson).where(Salesperson.id == salesperson_id)
            )
        ).scalar_one_or_none()
        if sp is None:
            raise InviteError("Salesperson not found")
        if store_id is not None and sp.store_id != store_id:
            raise InviteError("Salesperson does not work in that store")

    existing = (
        await db.execute(select(User).where(User.email == email))
    ).scalar_one_or_none()
    if existing is not None:
        raise InviteError("A user with this email already exists")

    temporary = secrets.token_urlsafe(12)
    user = User(
        id=uuid.uuid4(),
        email=email,
        password_hash=hash_password(temporary),
        full_name=full_name,
        role=role,
        brand_id=brand_id,
        store_id=store_id,
        salesperson_id=salesperson_id,
        is_active=True,
    )
    db.add(user)
    db.add(
        AdminAuditLog(
            id=uuid.uuid4(),
            actor_id=actor.id,
            action="invite_user",
            entity="user",
            entity_id=str(user.id),
            payload={
                "email": email,
                "role": role.value,
                "brand_id": str(brand_id) if brand_id else None,
                "store_id": str(store_id) if store_id else None,
                "salesperson_id": str(salesperson_id) if salesperson_id else None,
            },
        )
    )
    await db.flush()
    return user, temporary


async def list_users(db: AsyncSession, actor: User) -> list[User]:
    stmt = select(User).order_by(User.created_at.desc()).limit(200)
    if actor.role == UserRole.BRAND_ADMIN:
        stmt = stmt.where(User.brand_id == actor.brand_id)
    return list((await db.execute(stmt)).scalars().all())
