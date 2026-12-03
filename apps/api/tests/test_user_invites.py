"""Onboarding invites: who can create whom, scope rules, duplicate emails, audit."""

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.models.user import UserRole
from src.services import user_admin as ua


def _actor(role, brand=None):
    return MagicMock(id=uuid.uuid4(), role=role, brand_id=brand)


def _ordered(store, salesperson, existing):
    out = []
    if store is not None or existing is None and salesperson is None:
        out.append(store)
    if salesperson is not None:
        out.append(salesperson)
    out.append(existing)
    return out


def _db(store=None, salesperson=None, existing=None):
    """Results in the order the service asks: store, salesperson, email check."""
    db = AsyncMock()
    results = iter(_ordered(store, salesperson, existing))

    def execute(*_a, **_k):
        r = MagicMock()
        r.scalar_one_or_none.return_value = next(results, None)
        return r

    db.execute.side_effect = execute
    db.add = MagicMock()
    return db


@pytest.mark.asyncio
async def test_operator_cannot_invite_anyone():
    with pytest.raises(PermissionError):
        await ua.invite_user(
            _db(),
            _actor(UserRole.OPERATOR),
            email="a@b.co",
            full_name="Asha R",
            role=UserRole.OPERATOR,
            brand_id=uuid.uuid4(),
            store_id=None,
            salesperson_id=None,
        )


@pytest.mark.asyncio
async def test_brand_admin_cannot_create_another_brand_admin():
    with pytest.raises(PermissionError):
        await ua.invite_user(
            _db(),
            _actor(UserRole.BRAND_ADMIN, uuid.uuid4()),
            email="a@b.co",
            full_name="Asha R",
            role=UserRole.BRAND_ADMIN,
            brand_id=None,
            store_id=None,
            salesperson_id=None,
        )


@pytest.mark.asyncio
async def test_brand_admin_is_pinned_to_their_own_brand():
    brand = uuid.uuid4()
    store = MagicMock(brand_id=brand)
    user, temp = await ua.invite_user(
        _db(store=store, existing=None),
        _actor(UserRole.BRAND_ADMIN, brand),
        email="m@store.in",
        full_name="Manager One",
        role=UserRole.STORE_MANAGER,
        brand_id=uuid.uuid4(),  # try another brand
        store_id=uuid.uuid4(),
        salesperson_id=None,
    )
    assert user.brand_id == brand
    assert len(temp) >= 12


@pytest.mark.asyncio
async def test_store_manager_needs_a_store():
    with pytest.raises(ua.InviteError, match="store is required"):
        await ua.invite_user(
            _db(),
            _actor(UserRole.SUPER_ADMIN),
            email="m@store.in",
            full_name="Manager One",
            role=UserRole.STORE_MANAGER,
            brand_id=uuid.uuid4(),
            store_id=None,
            salesperson_id=None,
        )


@pytest.mark.asyncio
async def test_store_must_belong_to_the_brand():
    brand = uuid.uuid4()
    store = MagicMock(brand_id=uuid.uuid4())  # a different brand
    with pytest.raises(ua.InviteError, match="does not belong"):
        await ua.invite_user(
            _db(store=store),
            _actor(UserRole.SUPER_ADMIN),
            email="m@store.in",
            full_name="Manager One",
            role=UserRole.STORE_MANAGER,
            brand_id=brand,
            store_id=uuid.uuid4(),
            salesperson_id=None,
        )


@pytest.mark.asyncio
async def test_salesperson_account_must_match_the_store():
    store_id = uuid.uuid4()
    sp = MagicMock(store_id=uuid.uuid4())  # works somewhere else
    with pytest.raises(ua.InviteError, match="does not work in that store"):
        await ua.invite_user(
            _db(store=MagicMock(brand_id=None), salesperson=sp),
            _actor(UserRole.SUPER_ADMIN),
            email="s@store.in",
            full_name="Sales Person",
            role=UserRole.SALESPERSON,
            brand_id=None,
            store_id=store_id,
            salesperson_id=uuid.uuid4(),
        )


@pytest.mark.asyncio
async def test_duplicate_email_is_refused():
    with pytest.raises(ua.InviteError, match="already exists"):
        await ua.invite_user(
            _db(existing=MagicMock()),
            _actor(UserRole.SUPER_ADMIN),
            email="m@store.in",
            full_name="Manager One",
            role=UserRole.OPERATOR,
            brand_id=uuid.uuid4(),
            store_id=None,
            salesperson_id=None,
        )


@pytest.mark.asyncio
async def test_successful_invite_writes_an_audit_row():
    db = _db(store=MagicMock(brand_id=uuid.uuid4()))
    brand = uuid.uuid4()
    store = MagicMock(brand_id=brand)
    db = _db(store=store, existing=None)
    await ua.invite_user(
        db,
        _actor(UserRole.SUPER_ADMIN),
        email="m@store.in",
        full_name="Manager One",
        role=UserRole.STORE_MANAGER,
        brand_id=brand,
        store_id=uuid.uuid4(),
        salesperson_id=None,
    )
    audit = [
        c.args[0]
        for c in db.add.call_args_list
        if type(c.args[0]).__name__ == "AdminAuditLog"
    ]
    assert len(audit) == 1 and audit[0].action == "invite_user"


def test_invite_schema_normalises_and_rejects_bad_email():
    from pydantic import ValidationError

    from src.schemas.admin_users import UserInviteIn

    body = UserInviteIn(
        email="  Asha@Store.IN ", full_name="Asha Rao", role="STORE_MANAGER"
    )
    assert body.email == "asha@store.in"
    with pytest.raises(ValidationError):
        UserInviteIn(email="not-an-email", full_name="Asha Rao", role="STORE_MANAGER")
