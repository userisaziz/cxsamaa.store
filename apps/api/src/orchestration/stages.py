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


# Order for the LangGraph pipeline (decision D24). Segmentation uses STT
# speaker labels and silence gaps, not diarization, so it runs first. The
# audio is stitched into conversations, then diarized, then turns and roles
# are built from the diarized labels. The legacy chain keeps its own order
# until cutover.
GRAPH_ORDER: tuple[str, ...] = (
    "preprocess",
    "stt",
    "segmentation",
    "extract-audio",
    "diarization",
    "turns",
    "roles",
    "analyze",
    "scoring",
)


def graph_stage_names(enable_diarization: bool) -> list[str]:
    """Stage names in LangGraph run order. Diarization is dropped when disabled."""
    return [
        name for name in GRAPH_ORDER if enable_diarization or name != DIARIZATION_STAGE
    ]
