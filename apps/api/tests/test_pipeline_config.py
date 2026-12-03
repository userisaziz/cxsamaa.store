"""Tests for the provider registry and admin-controlled pipeline settings."""

import pytest
from pydantic import ValidationError

from src.pipeline_config.registry import Component, get_provider, list_providers
from src.pipeline_config.settings import PROVIDER_FIELDS, PipelineSettings


def test_defaults_are_implemented_providers():
    settings = PipelineSettings()
    for field_name, component in PROVIDER_FIELDS.items():
        provider = get_provider(component, getattr(settings, field_name))
        assert provider.implemented, field_name


def test_seed_matches_what_the_code_runs_today():
    settings = PipelineSettings()
    assert settings.stt_provider == "deepgram"
    assert settings.llm_provider == "deepseek"
    assert settings.diarization_provider == "none"
    assert settings.allow_hosted_closed_providers is True


@pytest.fixture
def planned_provider(monkeypatch):
    """A listed-but-not-built provider. Every real one is built now, so fake one."""
    from src.pipeline_config import registry

    key = (registry.Component.DIARIZATION, "planned_engine")
    monkeypatch.setitem(
        registry._BY_KEY, key,
        registry.Provider(key[0], "planned_engine", "Planned", True, "n/a", False),
    )


def test_not_implemented_provider_rejected(planned_provider):
    with pytest.raises(ValidationError, match="not implemented yet"):
        PipelineSettings(diarization_provider="planned_engine")


def test_hosted_closed_provider_rejected_when_not_allowed():
    with pytest.raises(ValidationError, match="hosted closed provider"):
        PipelineSettings(allow_hosted_closed_providers=False)


def test_unknown_provider_rejected():
    with pytest.raises(ValidationError, match="Unknown stt provider"):
        PipelineSettings(stt_provider="does_not_exist")


def test_sample_rate_and_loudness_bounds():
    with pytest.raises(ValidationError):
        PipelineSettings(target_sample_rate=1000)
    with pytest.raises(ValidationError):
        PipelineSettings(target_lufs=0.0)


def test_stage_order_is_not_a_setting():
    assert "diarize_after_stitching" not in PipelineSettings.model_fields


def test_every_component_has_a_provider():
    for component in Component:
        assert list_providers(component), component


def test_no_non_commercial_model_is_registered():
    for component in Component:
        for provider in list_providers(component):
            assert "NC" not in provider.license, provider.key
