"""Pipeline admin endpoints: provider catalog and admin-controlled settings."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.deps import require_operator_up
from src.database import get_db
from src.models.user import User
from src.pipeline_config.model_options import stt_model_options
from src.pipeline_config.registry import Component, list_providers
from src.pipeline_config.settings import PipelineSettings
from src.schemas.pipeline_admin import (
    ActiveSettingsOut,
    CatalogOut,
    ProviderOut,
    SettingsVersionOut,
)
from src.services.pipeline_settings import (
    get_active_settings,
    list_history,
    save_settings,
)

router = APIRouter(prefix="/admin/pipeline", tags=["Pipeline admin"])


@router.get("/catalog", response_model=CatalogOut)
async def get_catalog(_user: User = Depends(require_operator_up)):
    """Every component and its providers, with licence and implementation status."""
    return CatalogOut(
        components={
            component.value: [
                ProviderOut(
                    key=p.key,
                    label=p.label,
                    open_source=p.open_source,
                    license=p.license,
                    implemented=p.implemented,
                    hosted_closed=p.hosted_closed,
                    gpu=p.gpu,
                    gpu_note=p.gpu_note,
                )
                for p in list_providers(component)
            ]
            for component in Component
        },
        model_options={"stt_model": stt_model_options()},
    )


@router.get("/settings", response_model=ActiveSettingsOut)
async def read_active_settings(
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_operator_up),
):
    active = await get_active_settings(db)
    return ActiveSettingsOut(version=active.version, settings=active.settings)


@router.put("/settings", response_model=ActiveSettingsOut)
async def update_settings(
    body: PipelineSettings,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_operator_up),
):
    """Validate and save a new active version.

    Runs already started keep the version they began with.
    """
    saved = await save_settings(db, body, actor_id=user.id)
    return ActiveSettingsOut(version=saved.version, settings=saved.settings)


@router.get("/settings/history", response_model=list[SettingsVersionOut])
async def read_settings_history(
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_operator_up),
):
    rows = await list_history(db, limit=min(max(limit, 1), 200))
    return [
        SettingsVersionOut(
            version=r.version,
            settings=r.settings,
            is_active=r.is_active,
            created_at=r.created_at,
        )
        for r in rows
    ]
