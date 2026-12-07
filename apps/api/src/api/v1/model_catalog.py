"""Admin routes for the speech-model and language-model catalogs.

Speech models are added from a Hugging Face repository, downloaded in the
background, and removed here. Language-model endpoints are added with their
address and model name, tested, and removed here. Nothing is built into the code.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.deps import require_operator_up, require_super_admin
from src.database import get_db
from src.models.model_catalog import LlmEndpoint, SpeechModel
from src.models.user import User
from src.services import speaker_models, speech_catalog
from src.services.pipeline_settings import get_active_settings

router = APIRouter(prefix="/admin/models", tags=["Model catalog"])


class SpeechModelIn(BaseModel):
    name: str = Field(min_length=3, max_length=80)
    source_repo: str = Field(min_length=3, max_length=200)
    family: str = Field(max_length=20)
    # Which pipeline step the model is for. See speech_catalog.KINDS.
    kind: str = Field(default="stt", max_length=20)
    # One file inside a repository that holds several models.
    file: str | None = Field(default=None, max_length=200)


class SpeechModelOut(BaseModel):
    id: uuid.UUID
    name: str
    source_repo: str
    family: str
    status: str
    error: str | None
    size_bytes: int | None
    kind: str = "stt"
    file: str | None = None
    revision: str | None = None
    verified: bool = False
    bench_rtf: float | None = None
    bench_wer: float | None = None
    bench_note: str | None = None
    kinds_supported: dict[str, list[str]] = {
        k: list(v) for k, v in speech_catalog.KINDS.items()
    }


class LlmEndpointIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    base_url: str = Field(min_length=8, max_length=500)
    model: str = Field(min_length=1, max_length=200)
    # Only names starting LLM_KEY_ are allowed, so an endpoint cannot make the server
    # send JWT_SECRET, database or storage credentials to an address an admin typed.
    api_key_env: str = Field(
        default="", max_length=80, pattern=r"^(LLM_KEY_[A-Z0-9_]{1,60})?$"
    )
    temperature: float = Field(default=0.1, ge=0.0, le=1.0)
    max_tokens: int = Field(default=1024, ge=64, le=16384)
    timeout_seconds: int = Field(default=120, ge=5, le=900)


class LlmEndpointOut(LlmEndpointIn):
    id: uuid.UUID
    last_test_ok: bool | None
    last_test_ms: int | None


def _speech_out(row: SpeechModel) -> SpeechModelOut:
    return SpeechModelOut(
        id=row.id,
        name=row.name,
        source_repo=row.source_repo,
        family=row.family,
        status=row.status,
        error=row.error,
        size_bytes=row.size_bytes,
        kind=row.kind,
        file=row.file,
        revision=row.revision,
        verified=bool(row.verified),
        bench_rtf=row.bench_rtf,
        bench_wer=row.bench_wer,
        bench_note=row.bench_note,
    )


def _llm_out(row: LlmEndpoint) -> LlmEndpointOut:
    return LlmEndpointOut(
        id=row.id,
        name=row.name,
        base_url=row.base_url,
        model=row.model,
        api_key_env=row.api_key_env,
        temperature=row.temperature,
        max_tokens=row.max_tokens,
        timeout_seconds=row.timeout_seconds,
        last_test_ok=row.last_test_ok,
        last_test_ms=row.last_test_ms,
    )


# ----- speech models ---------------------------------------------------------


@router.get("/speech", response_model=list[SpeechModelOut])
async def list_speech_models(
    kind: str = "stt",
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_operator_up),
):
    """Catalog models of one kind (default speech-to-text), or all kinds."""
    query = select(SpeechModel).order_by(SpeechModel.name)
    if kind != "all":
        query = query.where(SpeechModel.kind == kind)
    rows = (await db.execute(query)).scalars().all()
    return [_speech_out(r) for r in rows]


@router.post("/speech", response_model=SpeechModelOut, status_code=202)
async def add_speech_model(
    body: SpeechModelIn, _user: User = Depends(require_operator_up)
):
    """Start a download from a Hugging Face repository. Poll the list for status."""
    try:
        row = await run_in_threadpool(
            speech_catalog.add_model,
            body.name,
            body.source_repo,
            body.family,
            body.kind,
            body.file,
        )
    except speech_catalog.CatalogError as exc:
        raise HTTPException(
            status_code=409 if "already" in str(exc) else 400, detail=str(exc)
        ) from exc
    return _speech_out(row)


@router.post(
    "/speech/{model_id}/recheck", response_model=SpeechModelOut, status_code=202
)
async def recheck_speech_model(
    model_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_operator_up),
):
    """Verify and measure a model again without deleting it."""
    row = (
        await db.execute(select(SpeechModel).where(SpeechModel.id == model_id))
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Model not found")
    if row.status == "downloading":
        raise HTTPException(
            status_code=409, detail="This model is already being checked"
        )
    row.status = "downloading"
    row.error = None
    await db.commit()
    await db.refresh(row)
    try:
        from src.workers.model_download import download_speech_model

        await run_in_threadpool(download_speech_model.delay, str(row.id))
    except Exception as exc:
        row.status = "error"
        row.error = f"Could not queue the check: {str(exc)[:120]}"
        await db.commit()
        await db.refresh(row)
    return _speech_out(row)


@router.delete("/speech/{model_id}", status_code=204)
async def remove_speech_model(
    model_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_super_admin),
):
    active = await get_active_settings(db)
    in_use = set(active.settings.catalog_models_in_use())
    try:
        await run_in_threadpool(speech_catalog.delete_model, model_id, in_use)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except speech_catalog.CatalogError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


# ----- speaker models (diarization and voiceprint) ---------------------------


class SpeakerModelOut(BaseModel):
    key: str
    setting: str
    group: str = "speaker"
    label: str
    note: str
    state: str
    approx_mb: int
    size_mb: float
    error: str | None = None


@router.get("/speaker", response_model=list[SpeakerModelOut])
async def list_speaker_models(
    group: str = "speaker", _user: User = Depends(require_operator_up)
):
    """Local models by group (speaker, preprocess or segmentation), with size."""
    return await run_in_threadpool(speaker_models.list_status, group)


@router.post("/speaker/{key}/download", response_model=SpeakerModelOut, status_code=202)
async def download_speaker_model(key: str, _user: User = Depends(require_operator_up)):
    """Start a background download. Poll GET /speaker for the state."""
    try:
        return speaker_models.start_download(key)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/speaker/{key}", status_code=204)
async def remove_speaker_model(
    key: str,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_super_admin),
):
    active = (await get_active_settings(db)).settings
    try:
        setting = speaker_models.entry(key).setting
        await run_in_threadpool(
            speaker_models.delete_model, key, getattr(active, setting), active
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


# ----- language-model endpoints ----------------------------------------------


@router.get("/llm", response_model=list[LlmEndpointOut])
async def list_llm_endpoints(
    db: AsyncSession = Depends(get_db), _user: User = Depends(require_operator_up)
):
    rows = (
        (await db.execute(select(LlmEndpoint).order_by(LlmEndpoint.name)))
        .scalars()
        .all()
    )
    return [_llm_out(r) for r in rows]


@router.post("/llm", response_model=LlmEndpointOut, status_code=201)
async def add_llm_endpoint(
    body: LlmEndpointIn,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_operator_up),
):
    if not body.base_url.startswith(("http://", "https://")):
        raise HTTPException(
            status_code=400, detail="The address must start with http:// or https://"
        )
    row = LlmEndpoint(id=uuid.uuid4(), **body.model_dump())
    db.add(row)
    try:
        await db.commit()
    except Exception as exc:  # duplicate name
        await db.rollback()
        raise HTTPException(
            status_code=409, detail="An endpoint with this name already exists"
        ) from exc
    await db.refresh(row)
    return _llm_out(row)


@router.post("/llm/{endpoint_id}/test", response_model=LlmEndpointOut)
async def test_llm_endpoint(
    endpoint_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_operator_up),
):
    """Send a one-word prompt to the endpoint and record the result on the row."""
    from src.api.v1.pipeline_admin import LlmTestIn, _probe_llm
    from src.services.llm_catalog import key_from_variable

    row = (
        await db.execute(select(LlmEndpoint).where(LlmEndpoint.id == endpoint_id))
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Endpoint not found")
    probe = await run_in_threadpool(
        _probe_llm,
        LlmTestIn(
            base_url=row.base_url,
            model=row.model,
            temperature=row.temperature,
            max_tokens=64,
            timeout_seconds=min(row.timeout_seconds, 300),
        ),
        key_from_variable(row.api_key_env) if row.api_key_env else None,
    )
    row.last_test_ok = probe.ok
    row.last_test_ms = probe.latency_ms
    await db.commit()
    await db.refresh(row)
    return _llm_out(row)


@router.delete("/llm/{endpoint_id}", status_code=204)
async def remove_llm_endpoint(
    endpoint_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_super_admin),
):
    row = (
        await db.execute(select(LlmEndpoint).where(LlmEndpoint.id == endpoint_id))
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Endpoint not found")
    active = (await get_active_settings(db)).settings
    if active.llm_base_url == row.base_url and active.llm_model == row.model:
        raise HTTPException(
            status_code=409,
            detail="This endpoint is the active language model. Select another first.",
        )
    await db.delete(row)
    await db.commit()
