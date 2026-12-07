"""Provider registry for the pipeline (decisions D25, D27).

Every pipeline component is a named provider. The admin app picks one provider
per component and the choice is stored in the database.

``implemented`` is True only when code exists that runs the provider. The
settings validator rejects anything else, so an admin cannot select a provider
that would crash a run.
"""

from __future__ import annotations

import dataclasses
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
    # Accelerator need: "none", "optional" (faster with one), "recommended"
    # (practical speed needs one) or "required".
    gpu: str = "none"
    gpu_note: str = ""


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
        implemented=True,
    ),
    _p(
        Component.PREPROCESS_VAD,
        "silero_v5",
        "Silero VAD v5",
        open_source=True,
        license="MIT",
        implemented=True,
    ),
    _p(
        Component.PREPROCESS_VAD,
        "catalog_vad",
        "Voice detection model from the catalog (added in the admin app)",
        open_source=True,
        license="depends on the model added",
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
        "mlx_whisper",
        "MLX Whisper (Apple GPU, open source)",
        open_source=True,
        license="MIT",
        implemented=True,
    ),
    _p(
        Component.STT,
        "local_model",
        "Speech model from the catalog (added in the admin app)",
        open_source=True,
        license="depends on the model added",
        implemented=True,
    ),
    _p(
        Component.STT,
        "parakeet",
        "NVIDIA Parakeet TDT 0.6B v2 (English, sherpa-onnx)",
        open_source=True,
        license="CC-BY-4.0 weights",
        implemented=True,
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
        "NVIDIA Sortformer 4spk v2 (ONNX, CPU, up to 4 speakers per window)",
        open_source=True,
        license="CC-BY-4.0 (ONNX export of NVIDIA's weights)",
        implemented=True,
    ),
    _p(
        Component.DIARIZATION,
        "catalog_diarizer",
        "Diarization model from the catalog (added in the admin app)",
        open_source=True,
        license="depends on the model added",
        implemented=True,
    ),
    _p(
        Component.DIARIZATION,
        "3dspeaker_cam",
        "3D-Speaker CAM++ (CPU, no token)",
        open_source=True,
        license="Apache-2.0 (CAM++), MIT (pyannote segmentation 3.0)",
        implemented=True,
    ),
    # Voiceprint
    _p(
        Component.VOICEPRINT,
        "catalog_embedding",
        "Speaker model from the catalog (added in the admin app)",
        open_source=True,
        license="depends on the model added",
        implemented=True,
    ),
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
        implemented=True,
    ),
    _p(
        Component.VOICEPRINT,
        "wespeaker_resnet293",
        "WeSpeaker ResNet293",
        open_source=True,
        license="Apache-2.0",
        implemented=True,
    ),
    # Segmentation signals (run after transcription and before diarization, D24)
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
        "pyannote segmentation-3.0 (audio: pauses and new voices)",
        open_source=True,
        license="MIT code; check weights",
        implemented=True,
    ),
    _p(
        Component.SEGMENTATION_SIGNAL,
        "sentence_transformers_multilingual",
        "Multilingual sentence-transformers (text: topic changes)",
        open_source=True,
        license="Apache-2.0",
        implemented=True,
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
        implemented=True,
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


# Accelerator guidance shown in the admin catalog, per provider key.
# On an Apple M2 the "Apple GPU" notes refer to Metal via MLX.
_GPU_INFO: dict[str, tuple[str, str]] = {
    "deepgram": ("none", "Hosted API. No local accelerator."),
    "nvidia_riva": (
        "none",
        "Hosted or self-hosted server. Needs a GPU only if self-hosted.",
    ),
    "faster_whisper": (
        "optional",
        "Runs on CPU on Apple M2 (CTranslate2 has no Metal backend). "
        "CUDA GPU speeds it up on Linux.",
    ),
    "mlx_whisper": (
        "recommended",
        "Uses the Apple M2 GPU through Metal (MLX). macOS only.",
    ),
    "pyannote_community_1": (
        "recommended",
        "PyTorch model. Runs on CPU, faster on Apple GPU (MPS) or CUDA.",
    ),
    "pyannote_embedding": (
        "optional",
        "Small embedding model. CPU is enough for enrollment and matching.",
    ),
    "resemblyzer": ("none", "Small model, CPU only."),
    "silero_v5": ("none", "Tiny VAD model, CPU only."),
    "pyannote_segmentation_3": (
        "none",
        "Open ONNX models through sherpa-onnx. CPU only, about 1 second per 18 seconds of audio.",
    ),
    "sentence_transformers_multilingual": (
        "none",
        "About 120M parameters, CPU only. Downloads about 470 MB on first use.",
    ),
    "parakeet": (
        "optional",
        "Runs on CPU through sherpa-onnx, about 1 second for 18 seconds of speech.",
    ),
    "deepfilternet3": (
        "optional",
        "Runs on CPU. Runs in its own environment (numpy<2), see apps/denoiser.",
    ),
    "deepseek": ("none", "Hosted API. No local accelerator."),
    "nemo_sortformer": (
        "none",
        "Runs on CPU through ONNX Runtime, about 20 seconds for 5 minutes of audio. 470 MB download.",
    ),
    "nvidia_nim_llm": ("none", "Hosted API. No local accelerator."),
    "nvidia_nim_diarization": ("none", "Hosted API. No local accelerator."),
    "openai_compatible_open_weights": (
        "required",
        "Local LLM server. A 7B+ model needs a GPU for usable speed.",
    ),
}

_PROVIDERS = tuple(
    dataclasses.replace(
        p,
        gpu=_GPU_INFO.get(p.key, ("none", ""))[0],
        gpu_note=_GPU_INFO.get(p.key, ("none", ""))[1],
    )
    for p in _PROVIDERS
)
_BY_KEY = {(p.component, p.key): p for p in _PROVIDERS}

