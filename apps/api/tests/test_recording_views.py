"""Waveform peaks and chunk rows for the admin recording views."""

import struct

from src.services.recording_views import (
    DEFAULT_BINS,
    chunk_rows,
    clamp_bins,
    peaks_from_pcm,
)


def _pcm(values):
    return struct.pack(f"<{len(values)}h", *values)


def test_peaks_have_requested_bins_and_are_normalised():
    peaks = peaks_from_pcm(_pcm([0, 16384, -32768, 0, 8192, 0, 0, 0]), 10)
    assert len(peaks) == 10
    assert max(peaks) == 1.0
    assert all(0.0 <= p <= 1.0 for p in peaks)


def test_silence_gives_flat_zero_peaks():
    assert peaks_from_pcm(_pcm([0] * 100), 10) == [0.0] * 10


def test_empty_audio_is_safe():
    assert peaks_from_pcm(b"", 5) == [0.0] * 10


def test_bins_are_clamped():
    assert clamp_bins(1) == 10
    assert clamp_bins(10**6) == 2000
    assert clamp_bins(DEFAULT_BINS) == DEFAULT_BINS


def test_chunk_rows_convert_milliseconds_and_count_speech():
    manifest = {
        "needs_chunking": True,
        "chunks": [
            {
                "index": 0,
                "file": "c0.wav",
                "start_ms": 0,
                "end_ms": 1500,
                "vad_segments": [{"a": 1}, {"a": 2}],
            },
            {"index": 1, "file": "c1.wav", "start_ms": 1500, "end_ms": 4000},
        ],
    }
    rows = chunk_rows(manifest)
    assert rows[0] == {
        "index": 0,
        "file": "c0.wav",
        "start_seconds": 0.0,
        "end_seconds": 1.5,
        "duration_seconds": 1.5,
        "speech_segments": 2,
    }
    assert rows[1]["duration_seconds"] == 2.5
    assert rows[1]["speech_segments"] == 0


def test_chunk_rows_empty_when_no_manifest():
    assert chunk_rows(None) == []
    assert chunk_rows({}) == []
