"""Provider registry for the pipeline (decisions D25, D27).

Every pipeline component is a named provider. The admin app picks one provider
per component and the choice is stored in the database.

``implemented`` is True only when code exists that runs the provider. The
settings validator rejects anything else, so an admin cannot select a provider
that would crash a run.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Component(str, Enum):
    PREPROCESS_DENOISE = "preprocess_denoise"
    PREPROCESS_VAD = "preprocess_vad"
    STT = "stt"
    DIARIZATION = "diarization"
    VOICEPRINT = "voiceprint"
    SEGMENTATION_SIGNAL = "segmentation_signal"
    LLM = "llm"


@dataclass(frozen=True)
class Provider:
    component: Component
    key: str
    label: str
    open_source: bool
    license: str
    implemented: bool
    # True for hosted closed-source APIs. These need the admin to allow them.
    hosted_closed: bool = False


def _p(
    component,
    key,
    label,
    *,
    open_source,
    license,
    implemented,
    hosted_closed=False,
):
    return Provider(
        component, key, label, open_source, license, implemented, hosted_closed
    )


_PROVIDERS: tuple[Provider, ...] = (
    # Preprocessing
    _p(
        Component.PREPROCESS_DENOISE,
        "none",
        "No denoising",
        open_source=True,
        license="n/a",
        implemented=True,
    ),
    _p(
        Component.PREPROCESS_DENOISE,
        "deepfilternet3",
        "DeepFilterNet3",
        open_source=True,
        license="MIT/Apache-2.0",
        implemented=False,
    ),
    _p(
        Component.PREPROCESS_VAD,
        "silero_v5",
        "Silero VAD v5",
        open_source=True,
        license="MIT",
        implemented=True,
    ),
    # STT
    _p(
        Component.STT,
        "deepgram",
        "Deepgram (hosted)",
        open_source=False,
        license="proprietary",
        implemented=True,
        hosted_closed=True,
    ),
    _p(
        Component.STT,
        "nvidia_riva",
        "NVIDIA Riva STT",
        open_source=False,
        license="proprietary",
        implemented=True,
        hosted_closed=True,
    ),
    _p(
        Component.STT,
        "faster_whisper",
        "faster-whisper (local, open source)",
        open_source=True,
        license="MIT",
        implemented=True,
    ),
    _p(
        Component.STT,
        "parakeet",
        "NVIDIA Parakeet (NeMo)",
        open_source=True,
        license="CC-BY-4.0 weights",
        implemented=False,
    ),
    # Diarization
    _p(
        Component.DIARIZATION,
        "none",
        "No diarization",
        open_source=True,
        license="n/a",
        implemented=True,
    ),
    _p(
        Component.DIARIZATION,
        "pyannote_community_1",
        "pyannote speaker-diarization-community-1",
        open_source=True,
        license="MIT code; check weights on Hugging Face",
        implemented=True,
    ),
    _p(
        Component.DIARIZATION,
        "nvidia_nim_diarization",
        "NVIDIA NIM diarization (hosted)",
        open_source=False,
        license="proprietary",
        implemented=True,
        hosted_closed=True,
    ),
    _p(
        Component.DIARIZATION,
        "nemo_sortformer",
        "NeMo Sortformer",
        open_source=True,
        license="Apache-2.0",
        implemented=False,
    ),
    _p(
        Component.DIARIZATION,
        "3dspeaker_cam",
        "3D-Speaker CAM++",
        open_source=True,
        license="Apache-2.0",
        implemented=False,
    ),
    # Voiceprint
    _p(
        Component.VOICEPRINT,
        "pyannote_embedding",
        "pyannote embedding",
        open_source=True,
        license="MIT code; check weights on Hugging Face",
        implemented=True,
    ),
    _p(
        Component.VOICEPRINT,
        "resemblyzer",
        "Resemblyzer",
        open_source=True,
        license="MIT",
        implemented=True,
    ),
    _p(
        Component.VOICEPRINT,
        "3dspeaker_eres2netv2",
        "3D-Speaker ERes2NetV2",
        open_source=True,
        license="Apache-2.0",
        implemented=False,
    ),
    _p(
        Component.VOICEPRINT,
        "wespeaker_resnet293",
        "WeSpeaker ResNet293",
        open_source=True,
        license="Apache-2.0",
        implemented=False,
    ),
    # Segmentation signals (pre-diarization, D24)
    _p(
        Component.SEGMENTATION_SIGNAL,
        "none",
        "No extra signal",
        open_source=True,
        license="n/a",
        implemented=True,
    ),
    _p(
        Component.SEGMENTATION_SIGNAL,
        "pyannote_segmentation_3",
        "pyannote segmentation-3.0",
        open_source=True,
        license="MIT code; check weights",
        implemented=False,
    ),
    _p(
        Component.SEGMENTATION_SIGNAL,
        "sentence_transformers_multilingual",
        "Multilingual sentence-transformers",
        open_source=True,
        license="Apache-2.0",
        implemented=False,
    ),
    # LLM
    _p(
        Component.LLM,
        "deepseek",
        "DeepSeek (hosted)",
        open_source=False,
        license="proprietary API",
        implemented=True,
        hosted_closed=True,
    ),
    _p(
        Component.LLM,
        "nvidia_nim_llm",
        "NVIDIA NIM LLM (hosted)",
        open_source=False,
        license="proprietary",
        implemented=True,
        hosted_closed=True,
    ),
    _p(
        Component.LLM,
        "openai_compatible_open_weights",
        "Open-weight model via OpenAI-compatible endpoint",
        open_source=True,
        license="depends on model",
        implemented=False,
    ),
)

_BY_KEY: dict[tuple[Component, str], Provider] = {
    (p.component, p.key): p for p in _PROVIDERS
}


def list_providers(component: Component) -> list[Provider]:
    return [p for p in _PROVIDERS if p.component == component]


def get_provider(component: Component, key: str) -> Provider:
    """Return the provider or raise KeyError listing the known keys."""
    try:
        return _BY_KEY[(component, key)]
    except KeyError as exc:
        known = [p.key for p in list_providers(component)]
        raise KeyError(
            f"Unknown {component.value} provider '{key}'. Known: {known}"
        ) from exc
