"""Model size options for the STT admin control, with resource guidance.

Memory figures are rough working-set estimates for the model weights plus
decoding buffers, not measurements. Check them on your own audio before
choosing a size for production.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class ModelOption:
    value: str
    label: str
    approx_memory_gb: float
    gpu: str  # none | optional | recommended | required
    gpu_note: str


STT_MODEL_OPTIONS: tuple[ModelOption, ...] = (
    ModelOption("tiny", "Whisper tiny", 1.0, "none", "Fast on CPU. Lowest accuracy."),
    ModelOption(
        "base",
        "Whisper base",
        1.0,
        "none",
        "Good default on CPU. Fine for clear store audio.",
    ),
    ModelOption(
        "small",
        "Whisper small",
        2.0,
        "optional",
        "CPU works. Apple GPU (MLX) is faster.",
    ),
    ModelOption(
        "medium",
        "Whisper medium",
        5.0,
        "recommended",
        "Use the Apple GPU (MLX) or CUDA for practical speed.",
    ),
    ModelOption(
        "large-v3",
        "Whisper large-v3",
        10.0,
        "required",
        "Heavy GPU needed for practical speed. Needs about 10 GB of GPU memory.",
    ),
)


def stt_model_options() -> list[dict]:
    return [asdict(o) for o in STT_MODEL_OPTIONS]
