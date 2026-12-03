"""NVIDIA Streaming Sortformer 4spk v2 diarization on CPU, through ONNX Runtime.

No NeMo and no PyTorch. The model file is an ONNX export of
``nvidia/diar_streaming_sortformer_4spk-v2`` (CC-BY-4.0). Fetch it ahead of time
with ``python -m src.ai.model_downloads``; this module never downloads.

How it is run here, so the limits are clear:

* The recording is cut into windows of 30 seconds. Each window runs with an
  empty speaker cache and an empty FIFO, which is how the model starts every
  stream. NVIDIA's own runner keeps a cache across windows; this one does not.
* The model names up to four speakers per window, and slot numbers mean nothing
  from one window to the next. To tie windows together this module measures a
  CAM++ voice vector for each slot and clusters those vectors with the same
  reconciliation used for audio chunks. Identity across windows therefore comes
  from CAM++, not from NVIDIA's cache.
* More than four people speaking inside one window cannot be separated.
"""

from __future__ import annotations

import logging
import threading
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)

MODEL_FILE = Path(__file__).resolve().parents[2] / "models" / "diarization" / "diar_streaming_sortformer_4spk-v2.onnx"
SAMPLE_RATE = 16000
N_FFT, WIN_LENGTH, HOP, N_MELS = 512, 400, 160, 128
PREEMPH = 0.97
LOG_GUARD = 2.0**-24
SUBSAMPLING = 8  # mel frames per model frame
FRAME_SECONDS = HOP * SUBSAMPLING / SAMPLE_RATE  # 0.08 s
WINDOW_SECONDS = 30  # long enough for a stable voice vector per slot, short enough for the model
# Slot vectors come from a few seconds of speech, so they scatter more than the
# whole-chunk vectors the 0.2 threshold was set on. Chosen on one 5 minute recording.
WINDOW_RECONCILIATION_THRESHOLD = 0.4
ONSET = 0.5
MIN_SPEECH_SECONDS = 0.3
MIN_SLOT_SECONDS = 0.8  # slots with less speech in a window get no voice vector
MIN_SPEAKER_SECONDS = 4.0  # a speaker with less speech overall is folded into the nearest one
MIN_SPEAKER_SHARE = 0.05

_lock = threading.Lock()
_session = None


def release() -> None:
    global _session
    with _lock:
        _session = None


def _get_session():
    global _session
    import onnxruntime as ort

    from src.ai.model_downloads import require

    with _lock:
        if _session is None:
            options = ort.SessionOptions()
            options.intra_op_num_threads = 4
            _session = ort.InferenceSession(
                str(require(MODEL_FILE)), options, providers=["CPUExecutionProvider"]
            )
        return _session


def _mel_basis() -> np.ndarray:
    """Slaney-scale, Slaney-normalised mel filterbank (librosa's default), 128 x 257."""
    f_sp = 200.0 / 3
    min_log_hz, logstep = 1000.0, np.log(6.4) / 27.0
    min_log_mel = min_log_hz / f_sp

    def hz_to_mel(f):
        f = np.asarray(f, dtype=np.float64)
        return np.where(f >= min_log_hz, min_log_mel + np.log(np.maximum(f, 1e-10) / min_log_hz) / logstep, f / f_sp)

    def mel_to_hz(m):
        m = np.asarray(m, dtype=np.float64)
        return np.where(m >= min_log_mel, min_log_hz * np.exp(logstep * (m - min_log_mel)), f_sp * m)

    fft_freqs = np.linspace(0, SAMPLE_RATE / 2, N_FFT // 2 + 1)
    mel_pts = mel_to_hz(np.linspace(hz_to_mel(0.0), hz_to_mel(SAMPLE_RATE / 2), N_MELS + 2))
    fdiff = np.diff(mel_pts)
    ramps = mel_pts[:, None] - fft_freqs[None, :]
    lower = -ramps[:-2] / fdiff[:-1, None]
    upper = ramps[2:] / fdiff[1:, None]
    weights = np.maximum(0, np.minimum(lower, upper))
    weights *= (2.0 / (mel_pts[2 : N_MELS + 2] - mel_pts[:N_MELS]))[:, None]
    return weights.astype(np.float32)


_MEL = None


def log_mel(samples: np.ndarray) -> np.ndarray:
    """(frames, 128) log-mel features the way NeMo makes them for Sortformer."""
    global _MEL
    if _MEL is None:
        _MEL = _mel_basis()
    x = samples.astype(np.float32)
    x = np.concatenate([x[:1], x[1:] - PREEMPH * x[:-1]]) if len(x) else x
    # periodic=False Hann, zero-padded to n_fft and centred, like torch.stft(center=True)
    hann = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(WIN_LENGTH) / (WIN_LENGTH - 1))
    window = np.zeros(N_FFT, dtype=np.float32)
    off = (N_FFT - WIN_LENGTH) // 2
    window[off : off + WIN_LENGTH] = hann
    padded = np.pad(x, N_FFT // 2)
    frames = (len(padded) - N_FFT) // HOP + 1
    idx = np.arange(N_FFT)[None, :] + HOP * np.arange(frames)[:, None]
    spec = np.abs(np.fft.rfft(padded[idx] * window, axis=1)) ** 2
    return np.log(spec @ _MEL.T + LOG_GUARD).astype(np.float32)


def window_predictions(feats: np.ndarray) -> np.ndarray:
    """Speaker activity (model frames, 4) for one window of features, empty cache."""
    session = _get_session()
    frames = feats.shape[0]
    zero = np.zeros((1, 0, 512), dtype=np.float32)
    out = session.run(
        ["spkcache_fifo_chunk_preds"],
        {
            "chunk": feats[None],
            "chunk_lengths": np.array([frames], dtype=np.int64),
            "spkcache": zero,
            "spkcache_lengths": np.array([0], dtype=np.int64),
            "fifo": zero,
            "fifo_lengths": np.array([0], dtype=np.int64),
        },
    )[0][0]
    return out  # caches are empty, so every output frame belongs to this window


def _runs(active: np.ndarray) -> list[tuple[int, int]]:
    runs, start = [], None
    for i, a in enumerate(active):
        if a and start is None:
            start = i
        elif not a and start is not None:
            runs.append((start, i))
            start = None
    if start is not None:
        runs.append((start, len(active)))
    return runs


def window_regions(preds: np.ndarray, offset_seconds: float) -> dict[int, list[tuple[float, float]]]:
    """Speech spans per slot, in seconds from the start of the recording."""
    spans: dict[int, list[tuple[float, float]]] = {}
    for slot in range(preds.shape[1]):
        for a, b in _runs(preds[:, slot] > ONSET):
            start, end = offset_seconds + a * FRAME_SECONDS, offset_seconds + b * FRAME_SECONDS
            if end - start >= MIN_SPEECH_SECONDS:
                spans.setdefault(slot, []).append((start, end))
    return spans


def _fold_small_speakers(windows: list[list[dict]], mapping: dict[str, str]) -> dict[str, str]:
    """Send speakers with very little speech to the real speaker whose voice is closest.

    Windows often produce a stray slot for a cough or an overlap. Left alone, each
    becomes its own "speaker" and breaks turns and roles.
    """
    total: dict[str, float] = {}
    vectors: dict[str, list[np.ndarray]] = {}
    for w, segs in enumerate(windows):
        for seg in segs:
            label = mapping.get(f"{w}:{seg['speaker']}")
            if label is None or label == "UNKNOWN":
                continue
            total[label] = total.get(label, 0.0) + seg["end"] - seg["start"]
            vectors.setdefault(label, []).append(np.asarray(seg["embedding"], dtype=np.float32))
    if not total:
        return mapping
    floor = max(MIN_SPEAKER_SECONDS, MIN_SPEAKER_SHARE * sum(total.values()))
    big = [label for label, t in total.items() if t >= floor]
    if not big or len(big) == len(total):
        return mapping

    def unit(label: str) -> np.ndarray:
        v = np.mean(vectors[label], axis=0)
        return v / (np.linalg.norm(v) + 1e-8)

    target = {
        label: max(big, key=lambda b: float(unit(label) @ unit(b)))
        for label in total if label not in big
    }
    return {key: target.get(label, label) for key, label in mapping.items()}


def diarize_samples(samples: np.ndarray, *, return_embeddings: bool = False) -> list[dict]:
    """Speaker segments ``{start, end, speaker, [embedding]}`` for 16 kHz mono audio."""
    from src.ai import diarization_sherpa as cam
    from src.ai.speaker_reconciliation import (
        apply_speaker_mapping,
        reconcile_speakers_across_chunks,
    )

    cam.ensure_models()
    feats = log_mel(samples)
    step = WINDOW_SECONDS * SAMPLE_RATE // HOP
    windows: list[list[dict]] = []
    offsets: list[float] = []
    for start in range(0, len(feats), step):
        chunk = feats[start : start + step]
        if len(chunk) < SUBSAMPLING * 4:
            break
        offset = start * HOP / SAMPLE_RATE
        spans = window_regions(window_predictions(chunk), offset)
        # one CAM++ vector per slot that spoke long enough in this window
        regions = [
            cam.Region(a, b, slot) for slot, lst in spans.items() for a, b in lst
            if sum(y - x for x, y in lst) >= MIN_SLOT_SECONDS
        ]
        vectors = cam.speaker_embeddings(samples, regions) if regions else {}
        segs = [
            {"start": r.start - offset, "end": r.end - offset, "speaker": f"S{r.speaker}", "embedding": vectors[r.speaker]}
            for r in regions if r.speaker in vectors
        ]
        windows.append(segs)
        offsets.append(offset)

    mapping = reconcile_speakers_across_chunks(windows, offsets, threshold=WINDOW_RECONCILIATION_THRESHOLD)
    mapping = _fold_small_speakers(windows, mapping)
    merged = apply_speaker_mapping(windows, mapping, offsets)
    ids: dict[str, int] = {}
    out = []
    for seg in sorted(merged, key=lambda s: s["start"]):
        if seg["speaker"] == "UNKNOWN":
            continue
        n = ids.setdefault(seg["speaker"], len(ids))
        out.append({"start": round(seg["start"], 3), "end": round(seg["end"], 3), "speaker": f"SPEAKER_{n}"})
    if return_embeddings and out:
        regions = [cam.Region(s["start"], s["end"], int(s["speaker"].split("_")[1])) for s in out]
        vectors = cam.speaker_embeddings(samples, regions)
        for s in out:
            v = vectors.get(int(s["speaker"].split("_")[1]))
            if v is not None:
                s["embedding"] = v
    return out


def diarize_segments(audio_bytes: bytes, *, return_embeddings: bool = False) -> list[dict]:
    from src.ai.stt_parakeet import _to_pcm16k

    return diarize_samples(_to_pcm16k(audio_bytes), return_embeddings=return_embeddings)
