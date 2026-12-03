"""Endpoint API keys come only from LLM_KEY_* environment variables."""

import pytest
from pydantic import ValidationError

from src.api.v1.model_catalog import LlmEndpointIn
from src.services.llm_catalog import key_from_variable


def test_allowed_variable_is_read(monkeypatch):
    monkeypatch.setenv("LLM_KEY_CLAUDE", "secret-value")
    assert key_from_variable("LLM_KEY_CLAUDE") == "secret-value"


def test_other_variables_are_never_read(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "do-not-leak")
    monkeypatch.setenv("DATABASE_URL", "postgres://x")
    assert key_from_variable("JWT_SECRET") == ""
    assert key_from_variable("DATABASE_URL") == ""


def test_missing_allowed_variable_is_empty():
    assert key_from_variable("LLM_KEY_NOT_SET_ANYWHERE") == ""


@pytest.mark.parametrize(
    "bad", ["JWT_SECRET", "llm_key_lower", "LLM_KEY_", "R2_SECRET_ACCESS_KEY"]
)
def test_endpoint_form_rejects_other_variable_names(bad):
    with pytest.raises(ValidationError):
        LlmEndpointIn(
            name="test-endpoint",
            base_url="http://localhost:1/v1",
            model="m",
            api_key_env=bad,
        )


def test_endpoint_form_accepts_an_allowed_name_or_none():
    ok = LlmEndpointIn(
        name="test-endpoint",
        base_url="http://localhost:1/v1",
        model="m",
        api_key_env="LLM_KEY_CLAUDE",
    )
    assert ok.api_key_env == "LLM_KEY_CLAUDE"
    none = LlmEndpointIn(
        name="plain-endpoint", base_url="http://localhost:1/v1", model="m"
    )
    assert none.api_key_env == ""
