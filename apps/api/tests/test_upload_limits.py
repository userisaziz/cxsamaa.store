"""Server-proxied uploads refuse unknown types and oversized files."""

import io
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import UploadFile
from starlette.datastructures import Headers

from src.services import recording as svc


def _file(name: str, data: bytes) -> UploadFile:
    return UploadFile(
        file=io.BytesIO(data),
        filename=name,
        headers=Headers({"content-type": "audio/mpeg"}),
    )


@pytest.mark.asyncio
async def test_unknown_extension_is_refused():
    with pytest.raises(ValueError, match="Unsupported file type"):
        await svc.upload_recording(MagicMock(), _file("evil.exe", b"x"), str(uuid.uuid4()))


@pytest.mark.asyncio
async def test_oversized_upload_is_refused_before_storage(monkeypatch):
    monkeypatch.setattr(svc.settings, "max_upload_mb", 1)
    storage = MagicMock(upload=AsyncMock())
    monkeypatch.setattr(svc, "get_storage", lambda: storage)
    with pytest.raises(svc.UploadTooLarge):
        await svc.upload_recording(
            MagicMock(), _file("big.m4a", b"0" * (2 * 1024 * 1024)), str(uuid.uuid4())
        )
    storage.upload.assert_not_called()


@pytest.mark.asyncio
async def test_empty_upload_is_refused():
    with pytest.raises(ValueError, match="empty"):
        await svc.upload_recording(MagicMock(), _file("a.m4a", b""), str(uuid.uuid4()))
