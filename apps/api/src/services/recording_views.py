"""Read models for the admin's recording views: chunk list and waveform peaks.

Waveform peaks are computed from the original upload by decoding it with
ffmpeg to 8 kHz mono PCM, then taking the largest absolute sample per bin.
Nothing is stored; the result is cheap to recompute for one recording.
"""

from __future__ import annotations

import subprocess

import numpy as np

SAMPLE_RATE = 8000
MAX_BINS = 2000
DEFAULT_BINS = 600


def clamp_bins(bins: int) -> int:
    return max(10, min(int(bins), MAX_BINS))


def peaks_from_pcm(pcm: bytes, bins: int) -> list[float]:
    """Largest absolute amplitude per bin, normalised to 0..1, from signed 16-bit mono PCM."""
    bins = clamp_bins(bins)
    samples = np.frombuffer(pcm[: len(pcm) - (len(pcm) % 2)], dtype="<i2")
    if samples.size == 0:
        return [0.0] * bins
    magnitude = np.abs(samples.astype(np.int32))
    edges = np.linspace(0, magnitude.size, bins + 1, dtype=np.int64)
    peaks = np.array(
        [magnitude[a:b].max() if b > a else 0 for a, b in zip(edges[:-1], edges[1:])],
        dtype=np.float64,
    )
    if peaks.max() <= 0:
        return [0.0] * bins
    return [round(float(p / 32768.0), 4) for p in peaks]


def decode_to_pcm(path: str) -> bytes:
    """Decode any audio ffmpeg understands to 8 kHz mono signed 16-bit PCM."""
    result = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            path,
            "-ac",
            "1",
            "-ar",
            str(SAMPLE_RATE),
            "-f",
            "s16le",
            "-",
        ],
        capture_output=True,
        check=False,
        timeout=300,
    )
    if result.returncode != 0:
        raise RuntimeError(
            result.stderr.decode(errors="replace")[:300] or "ffmpeg failed"
        )
    return result.stdout


def chunk_rows(manifest: dict | None) -> list[dict]:
    """Chunk list for display, without the per-chunk speech segments."""
    if not manifest:
        return []
    rows = []
    for chunk in manifest.get("chunks", []):
        start_ms = int(chunk.get("start_ms", 0))
        end_ms = int(chunk.get("end_ms", start_ms))
        rows.append(
            {
                "index": int(chunk.get("index", len(rows))),
                "file": chunk.get("file"),
                "start_seconds": round(start_ms / 1000, 3),
                "end_seconds": round(end_ms / 1000, 3),
                "duration_seconds": round(max(0, end_ms - start_ms) / 1000, 3),
                "speech_segments": len(chunk.get("vad_segments", []) or []),
            }
        )
    return rows
