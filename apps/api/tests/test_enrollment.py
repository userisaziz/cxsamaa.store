"""Voiceprint enrollment, consent, match outcomes, and the enrollment API."""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest

from src.api.deps import get_current_user
from src.main import app
from src.models.enrollment import CONSENT_GRANTED
from src.models.user import UserRole
from src.services import enrollment as svc
from src.services import voiceprint_matching as vm
from src.workers.enrollment_worker import average_embedding

BASE = "/api/v1/enrollment"


# ----- rules ---------------------------------------------------------------


def test_sample_keys_stay_inside_the_salesperson_folder():
    sp = uuid.uuid4()
    key = svc.sample_key(sp)
    assert svc.key_belongs_to(key, sp)
    assert not svc.key_belongs_to(key, uuid.uuid4())
    assert not svc.key_belongs_to(f"enrollment/{sp}/../other.wav", sp)
    assert not svc.key_belongs_to("raw/x.wav", sp)


def test_sample_keys_round_trip_through_the_row():
    vp = MagicMock(notes="enrollment/a/1.wav\nenrollment/a/2.wav")
    assert svc.sample_keys_of(vp) == ["enrollment/a/1.wav", "enrollment/a/2.wav"]


@pytest.mark.asyncio
async def test_enrollment_needs_granted_consent():
    db = AsyncMock()
    with patch.object(svc, "current_consent", new=AsyncMock(return_value=None)):
        with pytest.raises(svc.EnrollmentError, match="Consent must be granted"):
            await svc.create_pending_voiceprint(
                db, uuid.uuid4(), ["enrollment/x/a.wav"]
            )


@pytest.mark.asyncio
async def test_enrollment_rejects_samples_from_another_salesperson():
    sp = uuid.uuid4()
    db = AsyncMock()
    with patch.object(
        svc, "current_consent", new=AsyncMock(return_value=CONSENT_GRANTED)
    ):
        with pytest.raises(svc.EnrollmentError, match="must belong"):
            await svc.create_pending_voiceprint(
                db, sp, [f"enrollment/{uuid.uuid4()}/a.wav"]
            )


@pytest.mark.asyncio
async def test_enrollment_caps_sample_count():
    sp = uuid.uuid4()
    with patch.object(
        svc, "current_consent", new=AsyncMock(return_value=CONSENT_GRANTED)
    ):
        keys = [svc.sample_key(sp) for _ in range(svc.MAX_SAMPLES + 1)]
        with pytest.raises(svc.EnrollmentError, match="between 1 and"):
            await svc.create_pending_voiceprint(AsyncMock(), sp, keys)


@pytest.mark.asyncio
async def test_withdraw_without_consent_is_refused():
    with patch.object(svc, "current_consent", new=AsyncMock(return_value="withdrawn")):
        with pytest.raises(svc.EnrollmentError, match="No granted consent"):
            await svc.withdraw_consent(AsyncMock(), uuid.uuid4(), None)


# ----- voiceprint math ------------------------------------------------------


def test_average_embedding_is_unit_length_and_float32():
    a = np.array([1.0, 0.0, 0.0])
    b = np.array([0.0, 1.0, 0.0])
    out = average_embedding([a, b])
    assert out.dtype == np.float32
    assert abs(np.linalg.norm(out) - 1.0) < 1e-6


def test_average_embedding_needs_input():
    with pytest.raises(ValueError):
        average_embedding([])


# ----- match outcomes -------------------------------------------------------


def test_clear_match_is_emp_id():
    out = vm.decide_outcome({"sp1": 0.85, "sp2": 0.40}, threshold=0.6)
    assert out.kind == vm.EMP_ID and out.salesperson_id == "sp1"


def test_no_enrolled_voices_is_customer():
    assert vm.decide_outcome({}).kind == vm.CUSTOMER


def test_far_below_threshold_is_customer():
    assert vm.decide_outcome({"sp1": 0.20}, threshold=0.6).kind == vm.CUSTOMER


def test_close_runner_up_is_review_not_a_guess():
    out = vm.decide_outcome({"sp1": 0.80, "sp2": 0.78}, threshold=0.6, margin=0.05)
    assert out.kind == vm.REVIEW and out.salesperson_id is None


def test_borderline_score_is_review():
    assert vm.decide_outcome({"sp1": 0.55}, threshold=0.6).kind == vm.REVIEW


def test_store_mic_threshold_overrides_default():
    assert vm.threshold_for({"front": 0.7}, "front") == 0.7
    assert vm.threshold_for({"front": 0.7}, "back") == vm.DEFAULT_THRESHOLD


def test_review_is_queued_and_never_raises():
    review = vm.decide_outcome({"sp1": 0.55}, threshold=0.6)
    with patch(
        "src.services.review_queue.open_review_item_sync",
        side_effect=RuntimeError("db down"),
    ):
        out = vm.route_outcome(review, None)  # must not raise
    assert out.kind == vm.REVIEW


def test_review_is_written_to_the_queue():
    review = vm.decide_outcome({"sp1": 0.55}, threshold=0.6)
    with patch("src.services.review_queue.open_review_item_sync") as write:
        vm.route_outcome(review, None)
    write.assert_called_once()
    assert write.call_args.kwargs["kind"] == "voiceprint_match"


def test_emp_id_outcome_is_not_queued():
    clear = vm.decide_outcome({"sp1": 0.9}, threshold=0.6)
    with patch("src.services.review_queue.open_review_item_sync") as write:
        vm.route_outcome(clear, None)
    write.assert_not_called()


# ----- API -------------------------------------------------------------------


@pytest.fixture
def as_user():
    def _set(role, salesperson_id=None, store_id=None):
        user = MagicMock(
            id=uuid.uuid4(),
            role=role,
            is_active=True,
            salesperson_id=salesperson_id,
            store_id=store_id,
        )
        app.dependency_overrides[get_current_user] = lambda: user
        return user

    yield _set
    app.dependency_overrides.pop(get_current_user, None)


def test_salesperson_cannot_enroll_someone_else(test_client, as_user, mock_db):
    own = uuid.uuid4()
    as_user(UserRole.SALESPERSON, salesperson_id=own)
    resp = test_client.post(
        f"{BASE}/upload-url", json={"salesperson_id": str(uuid.uuid4())}
    )
    assert resp.status_code == 403


def test_upload_url_requires_consent(test_client, as_user, mock_db):
    sp = uuid.uuid4()
    as_user(UserRole.SALESPERSON, salesperson_id=sp)
    with patch(
        "src.api.v1.enrollment.svc.current_consent", new=AsyncMock(return_value=None)
    ):
        resp = test_client.post(f"{BASE}/upload-url", json={"salesperson_id": str(sp)})
    assert resp.status_code == 409


def test_upload_url_returns_key_inside_enrollment_folder(test_client, as_user, mock_db):
    sp = uuid.uuid4()
    as_user(UserRole.SALESPERSON, salesperson_id=sp)
    fake_storage = MagicMock()
    fake_storage.generate_presigned_upload_url_sync.return_value = (
        "https://upload.example/x"
    )
    with (
        patch(
            "src.api.v1.enrollment.svc.current_consent",
            new=AsyncMock(return_value=CONSENT_GRANTED),
        ),
        patch("src.storage.local.get_storage", return_value=fake_storage),
    ):
        resp = test_client.post(f"{BASE}/upload-url", json={"salesperson_id": str(sp)})
    assert resp.status_code == 200
    body = resp.json()
    assert body["key"].startswith(f"enrollment/{sp}/")
    assert body["upload_url"] == "https://upload.example/x"


def test_store_manager_is_limited_to_their_store(test_client, as_user, mock_db):
    store = uuid.uuid4()
    as_user(UserRole.STORE_MANAGER, store_id=store)
    other_store_sp = MagicMock(store_id=uuid.uuid4())
    mock_db.execute.return_value = MagicMock()
    mock_db.execute.return_value.scalar_one_or_none.return_value = other_store_sp
    resp = test_client.post(
        f"{BASE}/consent", json={"salesperson_id": str(uuid.uuid4())}
    )
    assert resp.status_code == 403


def test_operator_cannot_manage_enrollment(test_client, as_user, mock_db):
    as_user(UserRole.OPERATOR)
    resp = test_client.post(
        f"{BASE}/consent", json={"salesperson_id": str(uuid.uuid4())}
    )
    assert resp.status_code == 403


def test_consistent_samples_pass_the_voice_check():
    import numpy as np

    from src.workers.enrollment_worker import consistency_check

    base = np.array([1.0, 0.0, 0.0])
    vectors = [base + np.array([0, 0.05 * i, 0]) for i in range(5)]
    ok, scores = consistency_check(vectors)
    assert ok
    assert min(scores) > 0.95


def test_one_different_voice_fails_the_voice_check():
    import numpy as np

    from src.workers.enrollment_worker import consistency_check

    same = np.array([1.0, 0.0, 0.0])
    other = np.array([0.0, 1.0, 0.0])
    ok, scores = consistency_check([same, same, same, same, other])
    assert not ok
    assert scores[-1] < 0.85
