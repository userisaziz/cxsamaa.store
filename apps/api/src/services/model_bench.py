"""Measure a speech model's speed and word error rate on a short reference clip.

The clip is an 18 second synthetic dialogue (src/ai/bench/clip.wav) with its exact
text next to it. The numbers are a quick, repeatable check, not a benchmark: one
clip, one voice pair, clean audio. They show whether a model works and roughly how
fast it is on this machine. They say little about accuracy on noisy store audio.
"""

from __future__ import annotations

import re
import time
from pathlib import Path

CLIP = Path(__file__).resolve().parents[1] / "ai" / "bench" / "clip.wav"
REFERENCE = CLIP.with_suffix(".txt")
NOTE = "Measured on an 18 s clean synthetic clip"


def _words(text: str) -> list[str]:
    return re.sub(r"[^a-z0-9' ]+", " ", text.lower()).split()


def word_error_rate(reference: str, hypothesis: str) -> float:
    """Word-level edit distance divided by the reference length (0.0 is perfect)."""
    ref, hyp = _words(reference), _words(hypothesis)
    if not ref:
        return 0.0 if not hyp else 1.0
    prev = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        cur = [i]
        for j, h in enumerate(hyp, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (r != h)))
        prev = cur
    return prev[-1] / len(ref)


def measure(model_name: str) -> dict:
    """Run the catalog model on the clip. The first run warms the model up."""
    from src.ai.stt_local import transcribe_local

    audio = CLIP.read_bytes()
    transcribe_local(audio, name=model_name)  # load and warm up, not timed
    started = time.perf_counter()
    result = transcribe_local(audio, name=model_name)
    elapsed = time.perf_counter() - started
    text = " ".join(s["text"] for s in result["segments"])
    seconds = (len(audio) - 44) / 2 / 16000  # 16 kHz mono 16-bit WAV
    return {
        "rtf": round(seconds / elapsed, 1) if elapsed > 0 else None,
        "wer": round(word_error_rate(REFERENCE.read_text(), text), 4),
        "note": NOTE,
    }
