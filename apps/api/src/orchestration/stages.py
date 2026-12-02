"""Stage names for the pipeline graph.

Names are taken from the endpoint paths in ``workers.pipeline.STAGES``
(``/stage/<name>``). They are the keys in LangGraph checkpoints, so renaming
one breaks in-flight runs. ``tests/test_orchestration_stages.py`` checks this
list against ``pipeline.STAGES``.
"""

from __future__ import annotations

ALL_STAGE_NAMES: tuple[str, ...] = (
    "preprocess",
    "stt",
    "diarization",
    "turns",
    "roles",
    "segmentation",
    "extract-audio",
    "analyze",
    "scoring",
)

DIARIZATION_STAGE = "diarization"


def active_stage_names(enable_diarization: bool) -> list[str]:
    """Stage names in run order. Diarization is dropped when disabled."""
    return [
        name
        for name in ALL_STAGE_NAMES
        if enable_diarization or name != DIARIZATION_STAGE
    ]
