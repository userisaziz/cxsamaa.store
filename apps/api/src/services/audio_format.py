"""Short audio format names for the recordings.format column (varchar 10)."""

from __future__ import annotations

import os

KNOWN = {"wav", "mp3", "m4a", "mp4", "aac", "ogg", "opus", "webm", "flac", "amr"}


def short_format(content_type: str | None, filename: str | None = None) -> str:
    """'audio/x-wav' -> 'wav'. Falls back to the file extension, then 'unknown'."""
    if content_type and "/" in content_type:
        sub = content_type.split("/", 1)[1].split(";")[0].strip().lower()
        sub = sub.removeprefix("x-").removeprefix("vnd.").strip()
        if sub in KNOWN:
            return sub
        if sub == "mpeg":
            return "mp3"
    ext = os.path.splitext(filename or "")[1].lstrip(".").lower()
    if ext in KNOWN:
        return ext
    return ext[:10] or "unknown"
