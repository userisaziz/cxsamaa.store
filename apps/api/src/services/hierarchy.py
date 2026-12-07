"""Hierarchy service for fetching brand-store-salesperson tree."""
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.models.brand import Brand
from src.models.store import Store
from src.models.salesperson import Salesperson
from src.schemas.hierarchy import (
    BrandHierarchyItem,
    HierarchyResponse,
    SalespersonHierarchyItem,
    StoreHierarchyItem,
)


async def get_full_hierarchy(db: AsyncSession, scope=None) -> HierarchyResponse:
    """Fetch complete brand → store → salesperson hierarchy in one query.
    
    Uses eager loading to avoid N+1 query problem.
    Returns nested structure optimized for cascading dropdowns.
    """
    # Single query with eager loading of relationships
    # Note: Can only order by Brand fields in main query; stores/salespeople
    # are loaded via separate queries by selectinload
    query = (
        select(Brand)
        .options(
            selectinload(Brand.stores).selectinload(Store.salespeople)
        )
        .order_by(Brand.name.asc())
    )
    
    result = await db.execute(query)
    brands = result.scalars().all()
    
    # Build hierarchical response
    brand_items = []
    def visible(brand_id, store_id=None, salesperson_id=None) -> bool:
        if scope is None or scope.unrestricted:
            return True
        if scope.empty or (scope.brand_id is not None and brand_id != scope.brand_id):
            return False
        if store_id is not None and scope.store_id is not None and store_id != scope.store_id:
            return False
        if salesperson_id is not None and scope.salesperson_id is not None:
            return salesperson_id == scope.salesperson_id
        return True

    for brand in brands:
        if not visible(brand.id):
            continue
        store_items = []
        # Sort stores by name
        sorted_stores = sorted(brand.stores, key=lambda s: s.name)
        for store in sorted_stores:
            if not visible(brand.id, store.id):
                continue
            # Sort salespeople by name
            sorted_salespeople = sorted(store.salespeople, key=lambda sp: sp.name)
            salesperson_items = [
                SalespersonHierarchyItem(
                    id=salesperson.id,
                    name=salesperson.name,
                    device_number=salesperson.device_number,
                )
                for salesperson in sorted_salespeople
                if visible(brand.id, store.id, salesperson.id)
            ]
            store_items.append(
                StoreHierarchyItem(
                    id=store.id,
                    name=store.name,
                    location=store.location,
                    salespeople=salesperson_items,
                )
            )
        
        brand_items.append(
            BrandHierarchyItem(
                id=brand.id,
                name=brand.name,
                description=brand.description,
                stores=store_items,
            )
        )
    
    return HierarchyResponse(brands=brand_items)
