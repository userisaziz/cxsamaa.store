"""Stage names and the D24 order used by the LangGraph pipeline."""

from src.orchestration.stages import ALL_STAGE_NAMES, GRAPH_ORDER, graph_stage_names


def test_graph_order_uses_the_same_stage_names():
    assert sorted(GRAPH_ORDER) == sorted(ALL_STAGE_NAMES)


def test_segmentation_runs_before_diarization_and_stitching():
    names = graph_stage_names(True)
    assert (
        names.index("segmentation")
        < names.index("extract-audio")
        < names.index("diarization")
    )


def test_turns_and_roles_follow_diarization():
    names = graph_stage_names(True)
    assert names.index("diarization") < names.index("turns") < names.index("roles")


def test_disabled_diarization_is_removed_without_reordering_the_rest():
    names = graph_stage_names(False)
    assert "diarization" not in names
    assert names == [n for n in GRAPH_ORDER if n != "diarization"]


def test_langgraph_stage_tuples_follow_the_graph_order():
    from src.config import settings
    from src.workers.pipeline import langgraph_stages

    names = [path.rsplit("/", 1)[-1] for path, _, _ in langgraph_stages()]
    assert names == graph_stage_names(settings.enable_diarization)
