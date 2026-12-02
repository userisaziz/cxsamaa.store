"""Admin operations: audit log, review queue, store thresholds, schedule and tick."""

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.api.deps import get_current_user
from src.config import settings
from src.main import app
from src.models.admin_ops import PipelineSchedule, ReviewItem
from src.models.user import UserRole
from src.services import schedule as sch
from src.services import store_thresholds as th
from src.services.review_queue import ALLOWED_RESOLUTIONS, ReviewError, resolve_item

BASE = "/api/v1/admin"
NOW = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def operator():
    user = MagicMock(id=uuid.uuid4(), role=UserRole.OPERATOR, is_active=True)
    app.dependency_overrides[get_current_user] = lambda: user
    yield user
    app.dependency_overrides.pop(get_current_user, None)


@pytest.fixture
def token_configured(monkeypatch):
    monkeypatch.setattr(settings, "schedule_tick_token", "secret-token")


# ----- thresholds ----------------------------------------------------------


def test_thresholds_accept_valid_mics():
    assert th.validate_thresholds({"front-counter": 0.62}) == {"front-counter": 0.62}


@pytest.mark.parametrize(
    "bad", [{"": 0.5}, {"mic": 1.5}, {"mic": -0.1}, {"x" * 65: 0.5}]
)
def test_thresholds_reject_bad_values(bad):
    with pytest.raises(th.ThresholdError):
        th.validate_thresholds(bad)


def test_thresholds_limit_mic_count():
    with pytest.raises(th.ThresholdError):
        th.validate_thresholds({f"m{i}": 0.5 for i in range(th.MAX_MICS + 1)})


# ----- review queue --------------------------------------------------------


@pytest.mark.asyncio
async def test_resolve_closes_item_and_records_actor():
    item = ReviewItem(id=uuid.uuid4(), kind="voiceprint", payload={}, status="open")
    db = session_returning(item)
    actor = uuid.uuid4()
    out = await resolve_item(db, item.id, "confirmed", actor, "checked audio")
    assert out.status == "resolved"
    assert out.resolution == "confirmed"
    assert out.resolved_by == actor
    assert out.resolved_at is not None


@pytest.mark.asyncio
async def test_resolve_twice_is_rejected():
    item = ReviewItem(id=uuid.uuid4(), kind="voiceprint", payload={}, status="resolved")
    with pytest.raises(ReviewError, match="already resolved"):
        await resolve_item(session_returning(item), item.id, "dismissed", None)


@pytest.mark.asyncio
async def test_resolve_rejects_unknown_resolution():
    with pytest.raises(ReviewError):
        await resolve_item(session_returning(None), uuid.uuid4(), "maybe", None)


def test_allowed_resolutions_are_the_three_decisions():
    assert ALLOWED_RESOLUTIONS == {"confirmed", "rejected", "dismissed"}


def session_returning(obj):
    db = AsyncMock()
    db.execute.return_value = MagicMock()
    db.execute.return_value.scalar_one_or_none.return_value = obj
    return db


def test_review_endpoint_rejects_bad_status(test_client, operator):
    resp = test_client.get(f"{BASE}/review-queue?status_filter=bogus")
    assert resp.status_code == 400


def test_resolve_endpoint_validates_body(test_client, operator):
    resp = test_client.post(
        f"{BASE}/review-queue/{uuid.uuid4()}/resolve", json={"resolution": "maybe"}
    )
    assert resp.status_code == 422


# ----- schedule ------------------------------------------------------------


def test_valid_cron_is_accepted_and_normalised():
    assert sch.validate_cron("  0   2 * * *  ") == "0 2 * * *"


@pytest.mark.parametrize("bad", ["every day", "0 2 * *", "61 * * * *"])
def test_invalid_cron_is_rejected(bad):
    with pytest.raises(sch.ScheduleError):
        sch.validate_cron(bad)


def test_next_run_is_the_next_utc_occurrence():
    assert sch.next_run_after("0 2 * * *", NOW) == datetime(
        2026, 12, 3, 2, 0, tzinfo=timezone.utc
    )


def test_due_and_advance():
    row = PipelineSchedule(
        cron_expr="0 2 * * *", enabled=True, next_run_at=NOW - timedelta(minutes=1)
    )
    assert sch.is_due(row, NOW)
    sch.advance(row, NOW)
    assert row.last_run_at == NOW
    assert row.next_run_at == datetime(2026, 12, 3, 2, 0, tzinfo=timezone.utc)
    assert not sch.is_due(row, NOW)


def test_disabled_schedule_is_never_due():
    row = PipelineSchedule(
        cron_expr="0 2 * * *", enabled=False, next_run_at=NOW - timedelta(days=1)
    )
    assert not sch.is_due(row, NOW)


def test_tick_token_rules(token_configured):
    sch.verify_tick_token("secret-token", "secret-token")
    with pytest.raises(PermissionError):
        sch.verify_tick_token("wrong", "secret-token")
    with pytest.raises(PermissionError):
        sch.verify_tick_token(None, "secret-token")
    with pytest.raises(sch.ScheduleError):
        sch.verify_tick_token("anything", "")


def test_tick_is_403_without_the_token(test_client, token_configured):
    resp = test_client.post(f"{BASE}/schedule/tick")
    assert resp.status_code == 403


def test_tick_is_503_when_not_configured(test_client, monkeypatch):
    monkeypatch.setattr(settings, "schedule_tick_token", "")
    resp = test_client.post(f"{BASE}/schedule/tick", headers={"X-Schedule-Token": "x"})
    assert resp.status_code == 503


def test_tick_does_nothing_when_not_due(test_client, token_configured, mock_db):
    row = PipelineSchedule(
        cron_expr="0 2 * * *", enabled=True, next_run_at=datetime.now(timezone.utc) + timedelta(hours=5)
    )
    with patch(
        "src.api.v1.admin_ops.schedule_svc.get_schedule",
        new=AsyncMock(return_value=row),
    ):
        resp = test_client.post(
            f"{BASE}/schedule/tick", headers={"X-Schedule-Token": "secret-token"}
        )
    assert resp.status_code == 200
    assert resp.json()["due"] is False
    assert resp.json()["started"] == 0


def test_tick_starts_uploaded_recordings_when_due(
    test_client, token_configured, mock_db
):
    row = PipelineSchedule(
        cron_expr="0 2 * * *", enabled=True, next_run_at=NOW - timedelta(minutes=1)
    )
    ids = [uuid.uuid4(), uuid.uuid4()]
    mock_db.execute.return_value = MagicMock()
    mock_db.execute.return_value.scalars.return_value.all.return_value = ids
    with (
        patch(
            "src.api.v1.admin_ops.schedule_svc.get_schedule",
            new=AsyncMock(return_value=row),
        ),
        patch("src.api.v1.admin_ops._start_recording") as start,
    ):
        resp = test_client.post(
            f"{BASE}/schedule/tick", headers={"X-Schedule-Token": "secret-token"}
        )
    assert resp.status_code == 200
    assert resp.json()["started"] == 2
    assert start.call_count == 2


# ----- audit log and raw listing ------------------------------------------


def test_audit_log_endpoint_clamps_limit(test_client, operator):
    with patch(
        "src.api.v1.admin_ops.list_audit", new=AsyncMock(return_value=[])
    ) as listed:
        resp = test_client.get(f"{BASE}/audit-log?limit=99999")
    assert resp.status_code == 200
    assert listed.await_args.kwargs["limit"] == 200


def test_raw_listing_marks_reupload_as_new(test_client, operator, mock_db):
    fake_storage = MagicMock()
    fake_storage.list_objects_sync.return_value = [
        {
            "key": "raw/a.m4a",
            "etag": "new-etag",
            "size": 1,
            "last_modified": "2026-12-02T10:00:00+00:00",
        }
    ]
    rec_id = uuid.uuid4()
    mock_db.execute.return_value = MagicMock(
        all=MagicMock(return_value=[("raw/a.m4a", rec_id, "old-etag")])
    )
    with patch("src.api.v1.admin_runs.get_storage", return_value=fake_storage):
        body = test_client.get(f"{BASE}/runs/raw-objects").json()
    assert body[0]["recording_id"] == str(rec_id)
    assert body[0]["is_new"] is True
