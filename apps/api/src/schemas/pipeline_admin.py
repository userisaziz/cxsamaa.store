"""Request and response schemas for the pipeline admin API."""

from datetime import datetime

from pydantic import BaseModel

from src.pipeline_config.settings import PipelineSettings


class ProviderOut(BaseModel):
    key: str
    label: str
    open_source: bool
    license: str
    implemented: bool
    hosted_closed: bool


class CatalogOut(BaseModel):
    components: dict[str, list[ProviderOut]]


class ActiveSettingsOut(BaseModel):
    version: int
    settings: PipelineSettings


class SettingsVersionOut(BaseModel):
    version: int
    settings: dict
    is_active: bool
    created_at: datetime
