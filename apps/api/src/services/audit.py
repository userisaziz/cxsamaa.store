"""Read access to the admin audit log."""

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.pipeline_settings import AdminAuditLog


async def list_audit(
    db: AsyncSession,
    *,
    entity: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[AdminAuditLog]:
    stmt = select(AdminAuditLog).order_by(desc(AdminAuditLog.created_at))
    if entity:
        stmt = stmt.where(AdminAuditLog.entity == entity)
    result = await db.execute(stmt.limit(limit).offset(offset))
    return list(result.scalars().all())
