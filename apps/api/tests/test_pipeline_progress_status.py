"""A stage completing must never mark the recording COMPLETED."""

from unittest.mock import patch

import pytest

from src.models.recording import RecordingStatus
from src.services import pipeline_progress as pp


@pytest.mark.parametrize(
    "stage,expected",
    [
        ("preprocess", RecordingStatus.PREPROCESSING),
        ("stt", RecordingStatus.TRANSCRIBING),
        ("diarization", RecordingStatus.DIARIZING),
        ("turns", RecordingStatus.RECONCILING),
        ("roles", RecordingStatus.SEGMENTING),
        ("extract-audio", RecordingStatus.STITCHING),
        ("analyze", RecordingStatus.ANALYZING),
        ("scoring", RecordingStatus.SCORING),
    ],
)
def test_stage_completion_keeps_an_in_progress_status(stage, expected):
    with patch("src.workers.preprocessing._update_recording_status_sync") as upd:
        pp.log_stage_complete("r1", stage, total_stages=9, current_index=3)
    status, error = upd.call_args.args[1], upd.call_args.args[2]
    assert status == expected
    assert status != RecordingStatus.COMPLETED
    assert error is None  # progress text is not an error


def test_stage_error_marks_failed_with_message():
    with patch("src.workers.preprocessing._update_recording_status_sync") as upd:
        pp.log_stage_error("r1", "stt", "boom", total_stages=9, current_index=1)
    assert upd.call_args.args[1] == RecordingStatus.FAILED
    assert "boom" in upd.call_args.args[2]


def test_only_pipeline_complete_sets_completed():
    with patch("src.workers.preprocessing._update_recording_status_sync") as upd:
        pp.log_pipeline_complete("r1", total_stages=9)
    assert upd.call_args.args[1] == RecordingStatus.COMPLETED
