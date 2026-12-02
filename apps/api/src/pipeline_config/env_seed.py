"""Map the legacy environment configuration to the first saved pipeline settings.

The first migration seeds version 1 from the environment that production
already runs with. This keeps a deploy from silently switching providers.
Unknown values fail loudly instead of falling back to a default.
"""

from __future__ import annotations

from src.pipeline_config.registry import Component, get_provider

# Environment value -> pipeline registry key.
ENV_STT_TO_PIPELINE: dict[str, str] = {
    "deepgram": "deepgram",
    "riva": "nvidia_riva",
}
ENV_LLM_TO_PIPELINE: dict[str, str] = {
    "deepseek": "deepseek",
    "nvidia": "nvidia_nim_llm",
}


def _map(value: str, table: dict[str, str], env_name: str) -> str:
    try:
        return table[value]
    except KeyError as exc:
        raise ValueError(
            f"{env_name}='{value}' has no pipeline provider mapping. "
            f"Known values: {sorted(table)}. Set it to a known value before migrating."
        ) from exc


def seed_settings_from_env(cfg) -> dict:
    """Build the seed settings dict from an object with the legacy config fields."""
    stt = _map(cfg.stt_provider, ENV_STT_TO_PIPELINE, "STT_PROVIDER")
    llm = _map(cfg.llm_provider, ENV_LLM_TO_PIPELINE, "LLM_PROVIDER")
    diarization = "pyannote_community_1" if cfg.enable_diarization else "none"

    chosen = [stt, llm, diarization]
    hosted = any(
        get_provider(_component_of(key), key).hosted_closed
        for key in chosen
        if key != "none"
    )

    return {
        "denoise_provider": "none",
        "vad_provider": "silero_v5",
        "target_sample_rate": 16000,
        "target_lufs": -23.0,
        "stt_provider": stt,
        "diarization_provider": diarization,
        "voiceprint_provider": "pyannote_embedding",
        "segmentation_signal_provider": "none",
        "llm_provider": llm,
        "allow_hosted_closed_providers": hosted,
    }


def _component_of(key: str) -> Component:
    """Return the component a provider key belongs to."""
    from src.pipeline_config.registry import list_providers

    for component in Component:
        if any(p.key == key for p in list_providers(component)):
            return component
    raise KeyError(key)
