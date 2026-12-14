import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.scope import ensure_brand, scope_for
from src.api.deps import require_brand_admin_up, require_super_admin
from src.database import get_db
from src.models.user import User
from src.schemas.brand import BrandCreate, BrandResponse, BrandUpdate
from src.services.brand import create_brand, get_brand, list_brands, update_brand

router = APIRouter(prefix="/brands", tags=["Brands"])


@router.get("", response_model=list[BrandResponse])
async def get_brands(
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_brand_admin_up),
):
    brands = await list_brands(db)
    scope = scope_for(_user)
    if scope.unrestricted:
        return brands
    return [b for b in brands if b.id == scope.brand_id]


@router.post("", response_model=BrandResponse, status_code=status.HTTP_201_CREATED)
async def create_new_brand(
    data: BrandCreate,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_super_admin),
):
    return await create_brand(db, data)


@router.get("/{brand_id}", response_model=BrandResponse)
async def get_brand_detail(
    brand_id: str,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_brand_admin_up),
):
    ensure_brand(_user, brand_id)
    brand = await get_brand(db, brand_id)
    if not brand:
        raise HTTPException(status_code=404, detail="Brand not found")
    return brand


@router.put("/{brand_id}", response_model=BrandResponse)
async def update_brand_detail(
    brand_id: str,
    data: BrandUpdate,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_super_admin),
):
    brand = await update_brand(db, brand_id, data)
    if not brand:
        raise HTTPException(status_code=404, detail="Brand not found")
    return brand


@router.delete("/{brand_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_brand(
    brand_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_super_admin),
):
    from src.services import org_admin
    from src.services.brand import get_brand

    brand = await get_brand(db, str(brand_id))
    if brand is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Brand not found")
    try:
        await org_admin.delete_brand(db, user, brand_id, brand.name)
    except org_admin.OrgError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
