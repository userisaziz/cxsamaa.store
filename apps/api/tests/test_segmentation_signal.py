"""Segmentation signal rules: pauses, new voices, topic shifts and hint use."""

import numpy as np

from src.ai.diarization_sherpa import Region
from src.ai.segmentation_signal import (
    Hint,
    _merge,
    new_speaker_hints,
    pause_hints,
    topic_hints,
    uncovered_seconds,
)
from src.ai.segmenter import _find_boundaries, _hint_block


def seg(start, end, text="x"):
    return {"start": start, "end": end, "text": text}


def test_uncovered_seconds_counts_only_quiet_time():
    regions = [Region(0, 3, 0), Region(5, 6, 1)]
    assert uncovered_seconds(0, 10, regions) == 6.0  # 3 to 5 and 6 to 10
    assert uncovered_seconds(1, 2, regions) == 0.0
    assert uncovered_seconds(3, 5, regions) == 2.0


def test_overlapping_regions_are_not_double_counted():
    regions = [Region(0, 4, 0), Region(2, 6, 1)]
    assert uncovered_seconds(0, 10, regions) == 4.0


def test_pause_hint_when_speech_stops_long_enough():
    segments = [seg(0, 5), seg(40, 45)]
    regions = [Region(0, 5, 0), Region(40, 45, 0)]
    hints = pause_hints(segments, regions, min_pause=20)
    assert [(h.after_index, h.reason) for h in hints] == [(0, "pause")]


def test_no_pause_hint_when_someone_keeps_talking():
    segments = [seg(0, 5), seg(40, 45)]
    regions = [Region(0, 45, 0)]  # speech activity fills the gap
    assert pause_hints(segments, regions, min_pause=20) == []


def test_new_voice_after_quiet_moment_is_a_boundary():
    segments = [seg(0, 5), seg(10, 15)]
    regions = [Region(0, 3, 0), Region(3.5, 5, 1), Region(10, 15, 2)]
    hints = new_speaker_hints(segments, regions)
    assert [(h.after_index, h.reason) for h in hints] == [(0, "new_speaker")]


def test_same_voices_after_a_pause_are_not_a_boundary():
    segments = [seg(0, 5), seg(10, 15)]
    regions = [Region(0, 3, 0), Region(3.5, 5, 1), Region(10, 12, 1), Region(12, 15, 0)]
    assert new_speaker_hints(segments, regions) == []


def test_topic_shift_when_meaning_changes_across_a_gap():
    segments = [seg(0, 2), seg(2.5, 4), seg(10, 12), seg(12.5, 14)]
    a, b = np.array([1.0, 0.0]), np.array([0.0, 1.0])
    embeddings = np.array([a, a, b, b])
    hints = topic_hints(segments, embeddings, threshold=0.3, window=2)
    assert [(h.after_index, h.reason) for h in hints] == [(1, "topic_shift")]


def test_no_topic_shift_when_meaning_is_the_same():
    segments = [seg(0, 2), seg(10, 12)]
    same = np.array([[1.0, 0.0], [1.0, 0.0]])
    assert topic_hints(segments, same, threshold=0.3) == []


def test_topic_shift_needs_a_quiet_gap():
    segments = [seg(0, 2), seg(2.1, 4)]
    different = np.array([[1.0, 0.0], [0.0, 1.0]])
    assert topic_hints(segments, different, threshold=0.5) == []


def test_merge_keeps_one_hint_per_position_in_order():
    merged = _merge(
        [Hint(3, "pause", 30), Hint(1, "new_speaker", 1), Hint(3, "topic_shift", 0.9)]
    )
    assert [(h.after_index, h.reason) for h in merged] == [
        (1, "new_speaker"),
        (3, "pause"),
    ]


def test_hints_become_boundaries_in_the_rule_fallback():
    segments = [seg(0, 5), seg(8, 12), seg(15, 20)]
    assert _find_boundaries(segments, [], None) == []
    assert _find_boundaries(segments, [], {1}) == [1]


def test_prompt_block_lists_hints_with_their_time_and_reason():
    segments = [seg(0, 5), seg(40, 45)]
    block = _hint_block(segments, [Hint(0, "new_speaker", 1)])
    assert "after 5.0s (new speaker)" in block
    assert _hint_block(segments, []) == ""


def test_rules_use_hints_when_the_language_model_fails(monkeypatch):
    from src.ai import nvidia_client as client_module
    from src.ai import segmenter

    def broken(*args, **kwargs):
        raise RuntimeError("model unreachable")

    monkeypatch.setattr(client_module.nvidia_client, "chat_completion", broken)
    # Each conversation must be at least 10 seconds and 2 segments long.
    segments = [
        seg(0, 6, "hi"),
        seg(7, 14, "buy"),
        seg(50, 56, "hello"),
        seg(57, 66, "plan"),
    ]
    hints = [Hint(1, "pause", 31)]
    with_hint = segmenter.segment_conversations(segments, boundary_hints=hints)
    without = segmenter.segment_conversations(segments)
    assert len(with_hint) == 2
    assert len(without) == 1
