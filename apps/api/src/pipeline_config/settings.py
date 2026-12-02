"""Admin-controlled pipeline settings (decisions D25, D27).

``PipelineSettings`` is the validated shape stored in the database and edited
from the admin app. Validation rejects unknown and not-yet-implemented
providers, and rejects hosted closed-source providers unless the admin allows
them.

Stage order is not a setting. It is fixed in the graph (decision D24).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

from src.pipeline_config.registry import Component, get_provider

# Fields that map to a provider component, in a stable order.
PROVIDER_FIELDS: dict[str, Component] = {
    "denoise_provider": Component.PREPROCESS_DENOISE,
    "vad_provider": Component.PREPROCESS_VAD,
    "stt_provider": Component.STT,
    "diarization_provider": Component.DIARIZATION,
    "voiceprint_provider": Component.VOICEPRINT,
    "segmentation_signal_provider": Component.SEGMENTATION_SIGNAL,
    "llm_provider": Component.LLM,
}


class PipelineSettings(BaseModel):
    # Preprocessing
    denoise_provider: str = "none"
    vad_provider: str = "silero_v5"
    target_sample_rate: int = Field(default=16000, ge=8000, le=48000)
    target_lufs: float = Field(default=-23.0, ge=-40.0, le=-10.0)

    # Core AI
    stt_provider: str = "deepgram"
    # faster-whisper options (used when stt_provider == "faster_whisper")
    stt_model: Literal["tiny", "base", "small", "medium", "large-v3"] = "base"
    stt_device: Literal["cpu", "cuda", "auto"] = "cpu"
    stt_compute_type: Literal["int8", "int8_float16", "float16", "float32"] = "int8"
    stt_language: str | None = None  # None = auto-detect
    diarization_provider: str = "none"
    voiceprint_provider: str = "pyannote_embedding"
    segmentation_signal_provider: str = "none"
    llm_provider: str = "deepseek"
    # Used when llm_provider == "openai_compatible_open_weights".
    llm_base_url: str = ""
    llm_model: str = ""

    # Hosted closed-source providers are allowed while no open-source
    # provider is implemented (see D27). Set to False once they are.
    allow_hosted_closed_providers: bool = True

    @model_validator(mode="after")
    def _validate_providers(self) -> "PipelineSettings":
        for field_name, component in PROVIDER_FIELDS.items():
            key = getattr(self, field_name)
            try:
                provider = get_provider(component, key)
            except KeyError as exc:
                raise ValueError(str(exc.args[0])) from exc
            if not provider.implemented:
                raise ValueError(f"{field_name}='{key}' is not implemented yet.")
            if provider.hosted_closed and not self.allow_hosted_closed_providers:
                raise ValueError(
                    f"{field_name}='{key}' is a hosted closed provider. "
                    "Enable allow_hosted_closed_providers to use it."
                )
        if self.llm_provider == "openai_compatible_open_weights":
            if not self.llm_base_url.startswith(("http://", "https://")):
                raise ValueError(
                    "llm_base_url must be an http(s) URL for the open-weight LLM"
                )
            if not self.llm_model.strip():
                raise ValueError("llm_model is required for the open-weight LLM")
        return self
