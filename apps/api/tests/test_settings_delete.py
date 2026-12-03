"""Deleting a saved pipeline settings version: active, in-use and missing cases."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from src.models.pipeline_settings import PipelineSettingsVersion
from src.services.pipeline_settings import SettingsError, delete_version


def _db(row, used=0):
    db = AsyncMock()
    first = MagicMock()
    first.scalar_one_or_none.return_value = row
    second = MagicMock()
    second.scalar_one.return_value = used
    db.execute.side_effect = [first, second]
    db.add = MagicMock()
    return db


def _version(active: bool) -> PipelineSettingsVersion:
    settings = {"stt_provider": "faster_whisper"}
    return PipelineSettingsVersion(version=3, settings=settings, is_active=active)


@pytest.mark.asyncio
async def test_active_version_is_never_deleted():
    db = _db(_version(active=True))
    with pytest.raises(SettingsError, match="active version"):
        await delete_version(db, 3, actor_id=None)
    db.delete.assert_not_called()


@pytest.mark.asyncio
async def test_version_used_by_a_recording_is_kept():
    db = _db(_version(active=False), used=2)
    with pytest.raises(SettingsError, match="2 recording"):
        await delete_version(db, 3, actor_id=None)
    db.delete.assert_not_called()


@pytest.mark.asyncio
async def test_missing_version_is_a_lookup_error():
    db = _db(None)
    with pytest.raises(LookupError):
        await delete_version(db, 9, actor_id=None)


@pytest.mark.asyncio
async def test_unused_inactive_version_is_deleted_and_audited():
    row = _version(active=False)
    db = _db(row, used=0)
    await delete_version(db, 3, actor_id=None)
    db.delete.assert_awaited_once_with(row)
    audit = db.add.call_args.args[0]
    assert audit.action == "delete"
    assert audit.entity == "pipeline_settings"
    assert audit.entity_id == "3"
