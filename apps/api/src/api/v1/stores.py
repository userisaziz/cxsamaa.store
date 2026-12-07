import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.deps import require_brand_admin_up, require_store_manager_up
from src.api.scope import ensure_brand, ensure_store, scope_for
from src.database import get_db
from src.models.user import User
from src.schemas.store import (
    StoreCreate,
    StoreMetricsResponse,
    StoreResponse,
    StoreUpdate,
)
from src.services import org_admin
from src.services.store import (
    create_store,
    get_store,
    get_store_metrics,
    list_stores,
    update_store,
)

router = APIRouter(prefix="/stores", tags=["Stores"])


@router.get("", response_model=list[StoreResponse])
async def get_stores(
    brand_id: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_brand_admin_up),
):
    if brand_id:
        ensure_brand(_user, brand_id)
    stores = await list_stores(db, brand_id=brand_id)
    scope = scope_for(_user)
    return [s for s in stores if scope.allows(brand_id=s.brand_id, store_id=s.id)]


@router.post("", response_model=StoreResponse, status_code=status.HTTP_201_CREATED)
async def create_new_store(
    data: StoreCreate,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_brand_admin_up),
):
    ensure_brand(_user, data.brand_id)
    return await create_store(db, data)


@router.get("/{store_id}", response_model=StoreResponse)
async def get_store_detail(
    store_id: str,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_brand_admin_up),
):
    await ensure_store(db, _user, store_id)
    store = await get_store(db, store_id)
    if not store:
        raise HTTPException(status_code=404, detail="Store not found")
    return store


@router.get("/{store_id}/metrics", response_model=StoreMetricsResponse)
async def get_store_metrics_endpoint(
    store_id: str,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_store_manager_up),
):
    await ensure_store(db, _user, store_id)
    metrics = await get_store_metrics(db, store_id)
    if not metrics:
        raise HTTPException(status_code=404, detail="Store not found")
    return metrics


@router.put("/{store_id}", response_model=StoreResponse)
async def put_store(
    store_id: str,
    body: StoreUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_brand_admin_up),
):
    try:
        store = await get_store(db, store_id)
        if store is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Store not found")
        org_admin.assert_brand_scope(user, store.brand_id)
    except org_admin.ScopeError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
    updated = await update_store(db, store_id, body)
    await org_admin.audit(
        db,
        user,
        "update",
        "store",
        store_id,
        body.model_dump(exclude_unset=True, mode="json"),
    )
    return updated


@router.delete("/{store_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_store(
    store_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_brand_admin_up),
):
    try:
        await org_admin.delete_store(db, user, store_id)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except org_admin.ScopeError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
    except org_admin.OrgError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
