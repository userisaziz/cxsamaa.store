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


WHISPER_SIZES = ("tiny", "base", "small", "medium", "large-v3")


class PipelineSettings(BaseModel):
    # Preprocessing
    denoise_provider: str = "none"
    vad_provider: str = "silero_v5"
    # Silero VAD tuning. Defaults match the environment values in config.py.
    # Lower threshold catches quieter speech. Padding keeps word edges.
    vad_threshold: float = Field(default=0.5, ge=0.1, le=0.95)
    vad_min_speech_duration_ms: int = Field(default=250, ge=50, le=2000)
    vad_min_silence_duration_ms: int = Field(default=500, ge=50, le=5000)
    vad_speech_pad_ms: int = Field(default=30, ge=0, le=500)
    target_sample_rate: int = Field(default=16000, ge=8000, le=48000)
    target_lufs: float = Field(default=-23.0, ge=-40.0, le=-10.0)

    # Core AI
    stt_provider: str = "deepgram"
    # faster-whisper options (used when stt_provider == "faster_whisper")
    # Built-in sizes for faster-whisper / MLX, or the name of a catalog speech model
    # when stt_provider is "local_model".
    stt_model: str = Field(default="base", min_length=1, max_length=80)
    stt_device: Literal["cpu", "cuda", "auto"] = "cpu"
    stt_compute_type: Literal["int8", "int8_float16", "float16", "float32"] = "int8"
    stt_language: str | None = None  # None = auto-detect
    # Beam search width. Wider is slower and can be more accurate.
    stt_beam_size: int = Field(default=5, ge=1, le=10)
    # Words and names the speaker is likely to use (store brands, product names).
    stt_initial_prompt: str | None = Field(default=None, max_length=500)
    diarization_provider: str = "none"
    voiceprint_provider: str = "pyannote_embedding"
    segmentation_signal_provider: str = "none"
    # Names of catalog models, used when the matching provider is a catalog one.
    # The catalog is managed in the admin app, so a new model needs no code change.
    vad_model: str = Field(default="", max_length=80)
    diarization_model: str = Field(default="", max_length=80)
    voiceprint_model: str = Field(default="", max_length=80)
    # Voiceprint scores depend on the embedding model, so these are settings, not
    # constants. The defaults were measured on Resemblyzer; check them when you
    # switch to another model.
    voiceprint_match_threshold: float = Field(default=0.60, ge=0.2, le=0.99)
    voiceprint_min_consistency: float = Field(default=0.85, ge=0.3, le=0.99)
    # Optional for the text segmentation signal; empty uses the built-in default.
    segmentation_text_model: str = Field(default="", max_length=80)
    # Pause length that counts as the end of a conversation, for the audio signal.
    segmentation_min_pause_seconds: float = Field(default=20.0, ge=3.0, le=300.0)
    # Meaning-similarity below which a gap counts as a topic change (text signal).
    segmentation_topic_threshold: float = Field(default=0.30, ge=0.0, le=1.0)
    llm_provider: str = "deepseek"
    # Used when llm_provider == "openai_compatible_open_weights".
    llm_base_url: str = ""
    llm_model: str = ""
    # Sampling and limits for the language model (the "brain"). Applied to
    # every stage that calls the open-weight model in a run.
    llm_temperature: float = Field(default=0.1, ge=0.0, le=1.0)
    llm_max_tokens: int = Field(default=1024, ge=64, le=16384)
    llm_timeout_seconds: int = Field(default=120, ge=5, le=900)
    # Results the model rates below this are discarded, not stored.
    analysis_min_confidence: int = Field(default=50, ge=0, le=100)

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
        if self.stt_provider in ("faster_whisper", "mlx_whisper"):
            if self.stt_model not in WHISPER_SIZES:
                raise ValueError(
                    f"stt_model must be one of {list(WHISPER_SIZES)} for "
                    f"{self.stt_provider}"
                )
        for provider, model, label in (
            (self.vad_provider, self.vad_model, "vad_model"),
            (self.diarization_provider, self.diarization_model, "diarization_model"),
            (self.voiceprint_provider, self.voiceprint_model, "voiceprint_model"),
        ):
            if provider.startswith("catalog_") and not model.strip():
                raise ValueError(
                    f"{label} is required for the catalog provider {provider}"
                )
        if self.llm_provider == "openai_compatible_open_weights":
            if not self.llm_base_url.startswith(("http://", "https://")):
                raise ValueError(
                    "llm_base_url must be an http(s) URL for the open-weight LLM"
                )
            if not self.llm_model.strip():
                raise ValueError("llm_model is required for the open-weight LLM")
        return self

    def catalog_models_in_use(self) -> dict[str, str]:
        """Catalog model names this version uses, mapped to the kind each must be."""
        used: dict[str, str] = {}
        if self.stt_provider == "local_model" and self.stt_model:
            used[self.stt_model] = "stt"
        if self.diarization_provider == "catalog_diarizer" and self.diarization_model:
            used[self.diarization_model] = "diarizer"
        if self.vad_provider == "catalog_vad" and self.vad_model:
            used[self.vad_model] = "vad"
        if self.voiceprint_provider == "catalog_embedding" and self.voiceprint_model:
            used[self.voiceprint_model] = "voiceprint"
        if (
            self.segmentation_signal_provider == "sentence_transformers_multilingual"
            and self.segmentation_text_model
        ):
            used[self.segmentation_text_model] = "text-embedding"
        return used
