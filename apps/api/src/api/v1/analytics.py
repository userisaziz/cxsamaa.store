"""Analytics aggregation endpoints."""
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.deps import require_salesperson_up
from src.api.scope import constrain_filters, ensure_salesperson, ensure_store, scope_for
from src.database import get_db
from src.models.user import User
from src.schemas.analytics import (
    AnalyticsOverviewResponse,
    AnalyticsSalespeopleResponse,
)
from src.services.analytics import (
    get_analytics_overview,
    get_salespeople_comparison,
)

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/overview", response_model=AnalyticsOverviewResponse)
async def analytics_overview(
    brand_id: str | None = Query(None),
    store_id: str | None = Query(None),
    salesperson_id: str | None = Query(None),
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_salesperson_up),
):
    scope = scope_for(_user)
    brand_id, store_id, salesperson_id = constrain_filters(
        scope, brand_id, store_id, salesperson_id
    )
    # Trend lookups (DailyMetrics) key on the most specific id alone, so an id
    # the client chose (not one pinned by the scope) must itself be in scope.
    if salesperson_id and scope.salesperson_id is None:
        await ensure_salesperson(db, _user, salesperson_id)
    if store_id and scope.store_id is None:
        await ensure_store(db, _user, store_id)
    return await get_analytics_overview(
        db, brand_id=brand_id, store_id=store_id,
        salesperson_id=salesperson_id,
        date_from=date_from, date_to=date_to,
    )


@router.get("/salespeople-comparison", response_model=AnalyticsSalespeopleResponse)
async def analytics_salespeople_comparison(
    brand_id: str | None = Query(None),
    store_id: str | None = Query(None),
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_salesperson_up),
):
    scope = scope_for(_user)
    brand_id, store_id, _ = constrain_filters(scope, brand_id, store_id)
    if store_id and scope.store_id is None:
        await ensure_store(db, _user, store_id)
    return await get_salespeople_comparison(
        db, brand_id=brand_id, store_id=store_id,
        date_from=date_from, date_to=date_to,
    )
