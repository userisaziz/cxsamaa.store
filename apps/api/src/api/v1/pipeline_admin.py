"""Pipeline admin endpoints: provider catalog and admin-controlled settings."""

import asyncio
import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.deps import require_operator_up, require_super_admin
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
from src.services import stt_models
from src.services.pipeline_settings import (
    SettingsError,
    delete_version,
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
    # Every catalog model the version names must be ready and be for that step.
    wanted = body.catalog_models_in_use()
    if wanted:
        from sqlalchemy import select

        from src.models.model_catalog import SpeechModel

        found = await db.execute(
            select(SpeechModel).where(SpeechModel.name.in_(list(wanted)))
        )
        rows = {r.name: r for r in found.scalars().all()}
        for model_name, kind in wanted.items():
            row = rows.get(model_name)
            if row is None or row.kind != kind:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        f"There is no {kind} model called '{model_name}' "
                        "in the catalog."
                    ),
                )
            if row.status != "ready":
                raise HTTPException(
                    status_code=409,
                    detail=(
                        f"'{model_name}' is not ready ({row.status}). "
                        "Wait for the download."
                    ),
                )
    if body.stt_provider in stt_models.ENGINE_LABEL:
        try:
            downloaded = stt_models.is_downloaded(body.stt_provider, body.stt_model)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        if not downloaded:
            raise HTTPException(
                status_code=409,
                detail=f"Download the {body.stt_model} model before using it.",
            )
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


@router.delete("/settings/history/{version}", status_code=204)
async def remove_settings_version(
    version: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_super_admin),
):
    """Delete an old settings version. Refused if it is active or a run used it."""
    try:
        await delete_version(db, version, actor_id=user.id)
        await db.commit()
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except SettingsError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/stt-models")
async def list_stt_models(_user: User = Depends(require_operator_up)):
    """Local speech-to-text models: downloaded or not, size and download progress."""
    return stt_models.list_status()


@router.post("/stt-models/{engine}/{size}/download", status_code=202)
async def download_stt_model(
    engine: str,
    size: str,
    _user: User = Depends(require_operator_up),
):
    """Start a background download. Poll GET /stt-models for progress."""
    try:
        return stt_models.start_download(engine, size)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/stt-models/{engine}/{size}", status_code=204)
async def delete_stt_model(
    engine: str,
    size: str,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_super_admin),
):
    """Remove a model's weights from disk. The active model cannot be removed."""
    active = await get_active_settings(db)
    if active.settings.stt_provider == engine and active.settings.stt_model == size:
        raise HTTPException(
            status_code=409,
            detail="This is the active speech-to-text model. Select another first.",
        )
    try:
        stt_models.delete_model(engine, size)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


class LlmTestIn(BaseModel):
    base_url: str = Field(min_length=8, max_length=500)
    model: str = Field(min_length=1, max_length=200)
    temperature: float = Field(default=0.1, ge=0.0, le=1.0)
    max_tokens: int = Field(default=64, ge=8, le=512)
    timeout_seconds: int = Field(default=60, ge=5, le=300)


class LlmTestOut(BaseModel):
    ok: bool
    reply: str | None = None
    latency_ms: int
    error: str | None = None


def _saved_endpoint_key(base_url: str, model: str) -> str | None:
    """The server-held key for an endpoint already saved in the catalog, else None.

    A draft URL typed into the test form never receives a server secret: an
    operator could otherwise point it at any host and capture the key.
    """
    from sqlalchemy import select

    from src.models.model_catalog import LlmEndpoint
    from src.services.llm_catalog import resolve_api_key
    from src.services.pipeline_settings import _sync_session_factory

    with _sync_session_factory()() as session:
        saved = session.execute(
            select(LlmEndpoint.id).where(
                LlmEndpoint.base_url == base_url, LlmEndpoint.model == model
            )
        ).first()
    if saved is None:
        return None
    return resolve_api_key(base_url, model) or None


def _probe_llm(body: LlmTestIn, api_key: str | None = None) -> LlmTestOut:
    """Probe an endpoint. ``api_key`` is sent as given; None sends no key."""
    from src.ai.llm_openai_compatible import LLMError, OpenAICompatibleLLM

    started = time.monotonic()
    try:
        client = OpenAICompatibleLLM(
            body.base_url,
            body.model,
            api_key=api_key or "",
            timeout=float(body.timeout_seconds),
        )
        try:
            reply = client.chat(
                [{"role": "user", "content": "Reply with the single word OK."}],
                temperature=body.temperature,
                max_tokens=body.max_tokens,
            )
        finally:
            client.close()
    except (LLMError, ValueError) as exc:
        message = str(exc)
        if "unreachable" in message:
            message = (
                f"Nothing answered at {body.base_url}. Check that the server is "
                "running. For the Claude Code brain, start the bridge: "
                "CLI_BRAIN_COMMAND='claude -p' python tools/cli_brain.py"
            )
        return LlmTestOut(
            ok=False,
            latency_ms=int((time.monotonic() - started) * 1000),
            error=message,
        )
    return LlmTestOut(
        ok=True,
        reply=reply.strip()[:300],
        latency_ms=int((time.monotonic() - started) * 1000),
    )


@router.post("/llm/test", response_model=LlmTestOut)
async def test_llm_connection(
    body: LlmTestIn,
    _user: User = Depends(require_operator_up),
):
    """Send a one-word prompt to a brain endpoint, using draft (unsaved) settings.

    The server's API key is attached only when this exact endpoint is already
    saved in the catalog.
    """

    def run() -> LlmTestOut:
        return _probe_llm(body, _saved_endpoint_key(body.base_url, body.model))

    return await asyncio.to_thread(run)
