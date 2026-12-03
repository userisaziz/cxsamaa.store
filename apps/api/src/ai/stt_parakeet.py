"""NVIDIA Parakeet TDT speech recognition through sherpa-onnx (no NeMo, no PyTorch).

The model is downloaded through the admin Models panel (services/stt_models.py)
and read from the Hugging Face cache. Output uses the same shape as the other
engines: segments and words with timestamps and confidence.

Confidence is exp(mean token log-probability) over the word's tokens. sherpa
reports token log-probabilities only when the model provides them; without
them, word confidence is reported as None rather than guessed.
"""

from __future__ import annotations

import logging
import math
import subprocess
import threading
from typing import Any, Optional

logger = logging.getLogger(__name__)

PARAKEET_REPO = "csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8"
SENTENCE_END = (".", "?", "!")
PUNCTUATION = set(".,?!;:")
MAX_WORD_TAIL = 0.4  # seconds a word may run past its last token

_recognizer = None
_lock = threading.Lock()


def model_dir(local_files_only: bool = True) -> str:
    from huggingface_hub import snapshot_download

    return snapshot_download(PARAKEET_REPO, local_files_only=local_files_only)


def get_recognizer(num_threads: int = 4):
    """Return the shared recognizer, loading the model on first use."""
    global _recognizer
    with _lock:
        if _recognizer is None:
            import sherpa_onnx

            d = model_dir()
            _recognizer = sherpa_onnx.OfflineRecognizer.from_transducer(
                encoder=f"{d}/encoder.int8.onnx",
                decoder=f"{d}/decoder.int8.onnx",
                joiner=f"{d}/joiner.int8.onnx",
                tokens=f"{d}/tokens.txt",
                model_type="nemo_transducer",
                num_threads=num_threads,
                decoding_method="greedy_search",
            )
        return _recognizer


def _to_pcm16k(audio_bytes: bytes):
    """Decode any container to 16 kHz mono float32 with ffmpeg."""
    import numpy as np

    proc = subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-i",
            "pipe:0",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-f",
            "s16le",
            "pipe:1",
        ],
        input=audio_bytes,
        capture_output=True,
        check=True,
    )
    return np.frombuffer(proc.stdout, dtype=np.int16).astype(np.float32) / 32768.0


def _is_punctuation(text: str) -> bool:
    return bool(text) and all(c in PUNCTUATION for c in text)


def group_words(
    tokens: list[str],
    times: list[float],
    logprobs: list[float] | None,
    end_time: float,
) -> list[dict]:
    """Merge sentencepiece tokens into words. A leading space starts a new word."""
    words: list[dict] = []
    for i, tok in enumerate(tokens):
        starts_word = tok.startswith(" ") or not words
        text = tok.lstrip(" ")
        if not text:
            continue
        if starts_word:
            words.append(
                {"word": text, "start": times[i], "end": times[i], "logps": []}
            )
        else:
            words[-1]["word"] += text
            if _is_punctuation(text):
                # The model stamps trailing punctuation when speech next resumes,
                # which can be long after the word. It must not move the word's end.
                if logprobs is not None:
                    words[-1]["logps"].append(logprobs[i])
                continue
        if logprobs is not None:
            words[-1]["logps"].append(logprobs[i])
        nxt = times[i + 1] if i + 1 < len(times) else end_time
        # A word lasts until the next token, but never longer than MAX_WORD_TAIL
        # past its own last token. Without the cap, a word before a long silence
        # would stretch across the whole silence.
        words[-1]["end"] = max(words[-1]["end"], min(nxt, times[i] + MAX_WORD_TAIL))
    out = []
    for w in words:
        conf = None
        if w["logps"]:
            conf = float(math.exp(sum(w["logps"]) / len(w["logps"])))
        out.append(
            {
                "word": w["word"],
                "start": float(w["start"]),
                "end": float(w["end"]),
                "confidence": conf,
            }
        )
    return out


def split_segments(words: list[dict]) -> list[dict]:
    """Start a new segment after each sentence-ending word."""
    segments: list[dict] = []
    current: list[dict] = []
    for w in words:
        current.append(w)
        if w["word"].endswith(SENTENCE_END):
            segments.append(current)
            current = []
    if current:
        segments.append(current)
    return [
        {
            "start": s[0]["start"],
            "end": s[-1]["end"],
            "text": " ".join(w["word"] for w in s),
        }
        for s in segments
    ]


def transcribe_audio_parakeet(
    audio_bytes: bytes,
    filename: str = "audio.wav",
    *,
    language: Optional[str] = None,
) -> dict[str, Any]:
    """Transcribe with Parakeet TDT. Language is fixed to English by the model."""
    if language and not language.lower().startswith("en"):
        raise ValueError("Parakeet TDT 0.6B v2 transcribes English only")
    recognizer = get_recognizer()
    samples = _to_pcm16k(audio_bytes)
    duration = len(samples) / 16000
    stream = recognizer.create_stream()
    stream.accept_waveform(16000, samples)
    recognizer.decode_streams([stream])
    result = stream.result
    tokens = list(result.tokens or [])
    times = [float(t) for t in (result.timestamps or [])]
    raw_logprobs = getattr(result, "ys_log_probs", None)
    logprobs = list(raw_logprobs) if raw_logprobs else None
    if logprobs is not None and len(logprobs) != len(tokens):
        logprobs = None
    words = group_words(tokens, times, logprobs, duration)
    segments = split_segments(words)
    return {
        "segments": segments,
        "words": [
            {
                "word": w["word"],
                "start": w["start"],
                "end": w["end"],
                "confidence": w["confidence"],
            }
            for w in words
        ],
    }
