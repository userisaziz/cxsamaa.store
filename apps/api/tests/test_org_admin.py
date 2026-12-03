"""Guarded deletes and scope checks for brands, stores and salespeople."""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.models.user import UserRole
from src.services import org_admin as oa


def _actor(role, brand=None):
    return MagicMock(id=uuid.uuid4(), role=role, brand_id=brand)


def _db():
    db = AsyncMock()
    db.add = MagicMock()
    return db


@pytest.mark.asyncio
async def test_store_with_salespeople_cannot_be_deleted():
    brand = uuid.uuid4()
    store = MagicMock(brand_id=brand, name="Indiranagar")
    with (
        patch.object(oa, "load_store", new=AsyncMock(return_value=store)),
        patch.object(oa, "_count", new=AsyncMock(return_value=3)),
    ):
        with pytest.raises(oa.OrgError, match="3 salesperson"):
            await oa.delete_store(_db(), _actor(UserRole.SUPER_ADMIN), uuid.uuid4())


@pytest.mark.asyncio
async def test_empty_store_is_deleted_and_audited():
    brand = uuid.uuid4()
    store = MagicMock(brand_id=brand, name="Indiranagar")
    db = _db()
    with (
        patch.object(oa, "load_store", new=AsyncMock(return_value=store)),
        patch.object(oa, "_count", new=AsyncMock(return_value=0)),
    ):
        await oa.delete_store(db, _actor(UserRole.SUPER_ADMIN), uuid.uuid4())
    db.delete.assert_awaited_once_with(store)
    assert db.add.call_args.args[0].action == "delete"


@pytest.mark.asyncio
async def test_salesperson_with_recordings_cannot_be_deleted():
    sp = MagicMock(name="Priya", store_id=uuid.uuid4())
    sp.name = "Priya"
    store = MagicMock(brand_id=uuid.uuid4())
    with (
        patch.object(oa, "load_salesperson", new=AsyncMock(return_value=sp)),
        patch.object(oa, "load_store", new=AsyncMock(return_value=store)),
        patch.object(oa, "_count", new=AsyncMock(side_effect=[0, 0, 12])),
    ):
        with pytest.raises(oa.OrgError, match="history must be kept"):
            await oa.delete_salesperson(
                _db(), _actor(UserRole.SUPER_ADMIN), uuid.uuid4()
            )


@pytest.mark.asyncio
async def test_brand_admin_cannot_touch_another_brand():
    store = MagicMock(brand_id=uuid.uuid4(), name="Other")
    with patch.object(oa, "load_store", new=AsyncMock(return_value=store)):
        with pytest.raises(oa.ScopeError):
            await oa.delete_store(
                _db(), _actor(UserRole.BRAND_ADMIN, uuid.uuid4()), uuid.uuid4()
            )


@pytest.mark.asyncio
async def test_brand_with_stores_cannot_be_deleted():
    with patch.object(oa, "_count", new=AsyncMock(return_value=2)):
        with pytest.raises(oa.OrgError, match="2 store"):
            await oa.delete_brand(
                _db(), _actor(UserRole.SUPER_ADMIN), uuid.uuid4(), "Brand X"
            )


def test_scope_helper_allows_super_admin_everywhere():
    oa.assert_brand_scope(_actor(UserRole.SUPER_ADMIN), uuid.uuid4())  # no raise


def test_scope_helper_allows_own_brand():
    brand = uuid.uuid4()
    oa.assert_brand_scope(_actor(UserRole.BRAND_ADMIN, brand), brand)  # no raise


@pytest.mark.asyncio
async def test_salesperson_with_consent_history_cannot_be_deleted():
    sp = MagicMock(store_id=uuid.uuid4())
    sp.name = "Priya"
    store = MagicMock(brand_id=uuid.uuid4())
    with (
        patch.object(oa, "load_salesperson", new=AsyncMock(return_value=sp)),
        patch.object(oa, "load_store", new=AsyncMock(return_value=store)),
        patch.object(oa, "_count", new=AsyncMock(return_value=1)),
    ):
        with pytest.raises(oa.OrgError, match="consent records"):
            await oa.delete_salesperson(
                _db(), _actor(UserRole.SUPER_ADMIN), uuid.uuid4()
            )
