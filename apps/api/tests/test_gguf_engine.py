"""GGUF engine: quantisation choice, estimated word times, and result handling."""

from pathlib import Path

import pytest

from src.ai import gguf_engine as engine


def test_q8_is_preferred_when_available():
    files = ["m-F32.gguf", "m-Q4_K_M.gguf", "m-Q8_0.gguf", "README.md"]
    assert engine.pick_quant_file(files) == "m-Q8_0.gguf"


def test_falls_back_down_the_preference_list():
    assert engine.pick_quant_file(["m-F32.gguf", "m-Q4_K_M.gguf"]) == "m-Q4_K_M.gguf"


def test_no_gguf_file_gives_none():
    assert engine.pick_quant_file(["README.md", "config.json"]) is None


def test_estimated_words_fill_the_segment_in_order():
    segments = [{"start": 10.0, "end": 14.0, "text": "good morning everyone"}]
    words = engine.estimate_words(segments)
    assert [w["word"] for w in words] == ["good", "morning", "everyone"]
    assert words[0]["start"] == pytest.approx(10.0)
    assert words[-1]["end"] == pytest.approx(14.0)
    assert all(w["confidence"] is None for w in words)
    assert all(a["end"] == pytest.approx(b["start"]) for a, b in zip(words, words[1:]))


def test_a_longer_word_gets_more_time():
    words = engine.estimate_words(
        [{"start": 0.0, "end": 10.0, "text": "a extraordinary"}]
    )
    assert (words[1]["end"] - words[1]["start"]) > (words[0]["end"] - words[0]["start"])


def test_empty_segment_text_makes_no_words():
    assert engine.estimate_words([{"start": 0.0, "end": 2.0, "text": "   "}]) == []


def _stub(monkeypatch, out):
    monkeypatch.setattr(engine, "find_gguf", lambda snap, file=None: Path("model.gguf"))
    monkeypatch.setattr(engine, "_run", lambda model, audio, extra: out)


def test_model_word_times_are_used_when_present(monkeypatch):
    _stub(
        monkeypatch,
        {
            "text": "hi there",
            "segments": [{"start": 0.0, "end": 1.0, "text": "hi there"}],
            "words": [
                {"word": "hi", "start": 0.0, "end": 0.4, "confidence": 0.9},
                {"word": "there", "start": 0.5, "end": 1.0, "confidence": None},
            ],
            "timings": {"audio_seconds": 1.0},
        },
    )
    out = engine.transcribe(b"x", Path("."))
    assert out["timing"] == "model"
    assert out["words"][1]["confidence"] is None


def test_missing_word_times_are_estimated_and_labelled(monkeypatch):
    _stub(
        monkeypatch,
        {
            "text": "hello world",
            "segments": [{"start": 0.0, "end": 2.0, "text": "hello world"}],
            "words": [],
            "timings": {"audio_seconds": 2.0},
        },
    )
    out = engine.transcribe(b"x", Path("."))
    assert out["timing"] == "estimated"
    assert len(out["words"]) == 2


def test_text_without_segments_becomes_one_segment(monkeypatch):
    _stub(
        monkeypatch,
        {
            "text": "just text",
            "segments": [],
            "words": [],
            "timings": {"audio_seconds": 3.0},
        },
    )
    out = engine.transcribe(b"x", Path("."))
    assert out["segments"] == [{"start": 0.0, "end": 3.0, "text": "just text"}]


def test_a_missing_binary_says_how_to_build_it(monkeypatch):
    monkeypatch.setenv("SAMAA_TRANSCRIBER", "/nonexistent/samaa-transcriber")
    with pytest.raises(engine.EngineError, match="cargo build"):
        engine.binary_path()
