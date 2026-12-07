"""Chunk timestamps are offset by where the chunk's audio actually starts."""

from src.workers.preprocessing import chunk_offsets_seconds


def test_offset_uses_audio_start_including_overlap():
    manifest = {
        "chunks": [
            {"index": 0, "start_ms": 0, "audio_start_ms": 0},
            # Forced split at 600 s with 2 s overlap: the file starts at 598 s.
            {"index": 1, "start_ms": 600_000, "audio_start_ms": 598_000},
        ]
    }
    offsets = chunk_offsets_seconds(manifest)
    assert offsets == {0: 0.0, 1: 598.0}
    # A word 2.5 s into chunk 1's file was spoken at 600.5 s, not 602.5 s.
    assert 2.5 + offsets[1] == 600.5


def test_old_manifests_without_audio_start_fall_back_to_start():
    assert chunk_offsets_seconds({"chunks": [{"index": 0, "start_ms": 1000}]}) == {0: 1.0}
