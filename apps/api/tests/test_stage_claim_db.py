"""Stage claims against real Postgres: duplicates refused, dead holders taken over."""

import uuid

import pytest

pytestmark = pytest.mark.requires_db


@pytest.fixture
def recording_id():
    from src.models.brand import Brand
    from src.models.recording import Recording
    from src.models.salesperson import Salesperson
    from src.models.store import Store
    from src.services.pipeline_state import _sync_session

    ids = {k: uuid.uuid4() for k in ("brand", "store", "sp", "rec")}
    with _sync_session() as s:
        s.add(Brand(id=ids["brand"], name="claim-test"))
        s.flush()
        s.add(Store(id=ids["store"], brand_id=ids["brand"], name="s"))
        s.flush()
        s.add(Salesperson(id=ids["sp"], store_id=ids["store"], name="p"))
        s.flush()
        s.add(Recording(id=ids["rec"], salesperson_id=ids["sp"], file_url="x", format="m4a"))
        s.commit()
    yield str(ids["rec"])
    with _sync_session() as s:
        s.query(Recording).filter(Recording.id == ids["rec"]).delete()
        s.query(Salesperson).filter(Salesperson.id == ids["sp"]).delete()
        s.query(Store).filter(Store.id == ids["store"]).delete()
        s.query(Brand).filter(Brand.id == ids["brand"]).delete()
        s.commit()


def test_second_delivery_is_refused_while_claim_is_live(recording_id):
    from src.services.pipeline_state import claim_stage_sync

    assert claim_stage_sync(recording_id, "stt", token="a")
    assert not claim_stage_sync(recording_id, "stt", token="b")


def test_expired_claim_is_taken_over(recording_id):
    """A worker killed mid-stage stops renewing; a retry must take over."""
    from src.services.pipeline_state import claim_stage_sync, renew_stage_claim_sync

    assert claim_stage_sync(recording_id, "stt", token="dead")
    assert claim_stage_sync(recording_id, "stt", token="retry", lease_seconds=0)
    # The dead holder can no longer renew a claim it lost.
    assert not renew_stage_claim_sync(recording_id, "stt", "dead")
    assert renew_stage_claim_sync(recording_id, "stt", "retry")


def test_release_only_drops_own_claim(recording_id):
    from src.services.pipeline_state import claim_stage_sync, get_state_sync, release_stage_sync

    assert claim_stage_sync(recording_id, "stt", token="mine")
    release_stage_sync(recording_id, "stt", token="someone-else")
    assert get_state_sync(recording_id)["running_stage"]["token"] == "mine"
    release_stage_sync(recording_id, "stt", token="mine")
    assert get_state_sync(recording_id)["running_stage"] is None


def test_a_different_stage_is_not_blocked(recording_id):
    from src.services.pipeline_state import claim_stage_sync

    assert claim_stage_sync(recording_id, "stt", token="a")
    assert claim_stage_sync(recording_id, "diarization", token="b")
