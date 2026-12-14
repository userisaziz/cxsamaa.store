from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.deps import (
    require_brand_admin_up,
    require_salesperson_up,
    require_store_manager_up,
)
from src.api.scope import ensure_salesperson, ensure_store, scope_for
from src.database import get_db
from src.models.user import User
from src.schemas.salesperson import (
    SalespersonCreate,
    SalespersonPerformanceResponse,
    SalespersonResponse,
    SalespersonUpdate,
)
from src.services import org_admin
from src.services.salesperson import (
    create_salesperson,
    get_salesperson,
    get_salesperson_performance,
    list_salespeople,
    update_salesperson,
)

router = APIRouter(prefix="/salespeople", tags=["Salespeople"])


@router.get("", response_model=list[SalespersonResponse])
async def get_salespeople(
    store_id: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_store_manager_up),
):
    if store_id:
        await ensure_store(db, _user, store_id)
    scope = scope_for(_user)
    if scope.unrestricted:
        return await list_salespeople(db, store_id=store_id)
    from src.api.scope import salesperson_ids

    allowed = set((await db.execute(salesperson_ids(scope))).scalars().all())
    people = await list_salespeople(db, store_id=store_id)
    return [sp for sp in people if sp.id in allowed]


@router.post(
    "", response_model=SalespersonResponse, status_code=status.HTTP_201_CREATED
)
async def create_new_salesperson(
    data: SalespersonCreate,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_store_manager_up),
):
    await ensure_store(db, _user, data.store_id)
    return await create_salesperson(db, data)


@router.get("/{salesperson_id}", response_model=SalespersonResponse)
async def get_salesperson_detail(
    salesperson_id: str,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_store_manager_up),
):
    await ensure_salesperson(db, _user, salesperson_id)
    salesperson = await get_salesperson(db, salesperson_id)
    if not salesperson:
        raise HTTPException(status_code=404, detail="Salesperson not found")
    return salesperson


@router.get(
    "/{salesperson_id}/performance", response_model=SalespersonPerformanceResponse
)
async def get_salesperson_performance_endpoint(
    salesperson_id: str,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_salesperson_up),
):
    await ensure_salesperson(db, _user, salesperson_id)
    performance = await get_salesperson_performance(db, salesperson_id)
    if not performance:
        raise HTTPException(status_code=404, detail="Salesperson not found")
    return performance


@router.put("/{salesperson_id}", response_model=SalespersonResponse)
async def put_salesperson(
    salesperson_id: str,
    body: SalespersonUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_brand_admin_up),
):
    import uuid as _uuid

    try:
        sp = await org_admin.load_salesperson(db, _uuid.UUID(salesperson_id))
        store = await org_admin.load_store(db, sp.store_id)
        org_admin.assert_brand_scope(user, store.brand_id)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except org_admin.ScopeError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
    updated = await update_salesperson(db, salesperson_id, body)
    await org_admin.audit(
        db,
        user,
        "update",
        "salesperson",
        salesperson_id,
        body.model_dump(exclude_unset=True, mode="json"),
    )
    return updated


@router.delete("/{salesperson_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_salesperson(
    salesperson_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_brand_admin_up),
):
    import uuid as _uuid

    try:
        await org_admin.delete_salesperson(db, user, _uuid.UUID(salesperson_id))
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except org_admin.ScopeError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
    except org_admin.OrgError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
