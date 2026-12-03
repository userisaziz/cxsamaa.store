"""Find the API key for a language-model endpoint.

An endpoint names the server environment variable that holds its key, and only
names starting with ``LLM_KEY_`` are used. The key itself is never stored in the
database or sent to the admin app. An endpoint with no variable falls back to the
shared ``LLM_OPEN_API_KEY`` setting.
"""

from __future__ import annotations

import os

from sqlalchemy import select

from src.models.model_catalog import LlmEndpoint

ALLOWED_PREFIX = "LLM_KEY_"


def key_from_variable(variable: str) -> str:
    """The value of an allowed environment variable, or an empty string."""
    if not variable.startswith(ALLOWED_PREFIX):
        return ""
    return os.environ.get(variable, "")


def resolve_api_key(base_url: str, model: str) -> str:
    """The key for the endpoint with this address and model, if it is in the catalog."""
    from src.config import settings
    from src.services.pipeline_settings import _sync_session_factory

    with _sync_session_factory()() as session:
        row = session.execute(
            select(LlmEndpoint).where(
                LlmEndpoint.base_url == base_url, LlmEndpoint.model == model
            )
        ).scalar_one_or_none()
    if row is not None and row.api_key_env:
        return key_from_variable(row.api_key_env)
    return settings.llm_open_api_key
