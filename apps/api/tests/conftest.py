"""Shared test fixtures and configuration for all test modules."""
import pytest
import uuid
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient
from src.main import app
from src.database import get_db
from src.models.user import UserRole


@pytest.fixture
def mock_db():
    """Mock async database session for API tests."""
    mock = AsyncMock()
    # Default return values for common query patterns
    mock.execute.return_value = MagicMock()
    mock.execute.return_value.scalar_one_or_none.return_value = None
    mock.execute.return_value.scalar.return_value = None
    mock.execute.return_value.scalars.return_value.all.return_value = []
    mock.execute.return_value.all.return_value = []
    return mock


@pytest.fixture
def test_client(mock_db):
    """Test client with mocked database dependency."""
    def override_get_db():
        yield mock_db
    
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client
    
    # Cleanup: remove dependency override
    app.dependency_overrides.clear()


@pytest.fixture
def sample_user():
    """Create sample user object for authentication tests."""
    user = MagicMock()
    user.id = uuid.uuid4()
    user.email = "test@example.com"
    user.full_name = "Test User"
    user.role = UserRole.SALESPERSON
    user.brand_id = uuid.uuid4()
    user.store_id = uuid.uuid4()
    user.salesperson_id = uuid.uuid4()
    user.password_hash = "$2b$12$LQvRlCUmKJz.0XyRz3qWGOvBvQ8xYz9kR0pLmN2oQ3rS4tU5vW6x"
    user.is_active = True
    return user


@pytest.fixture
def sample_recording():
    """Create sample recording object."""
    from src.models.recording import Recording, RecordingStatus
    
    recording = MagicMock(spec=Recording)
    recording.id = uuid.uuid4()
    recording.salesperson_id = uuid.uuid4()
    recording.status = RecordingStatus.COMPLETED
    recording.format = "mp3"
    recording.duration_seconds = 1800.0
    recording.file_size = 5242880  # 5MB
    recording.uploaded_at = "2024-01-15T10:30:00"
    recording.processed_at = "2024-01-15T10:35:00"
    recording.recorded_at = None
    recording.error_message = None
    recording.file_url = "recordings/sample.mp3"
    recording.pipeline_state = {}
    return recording


@pytest.fixture
def sample_conversation():
    """Create sample conversation object."""
    from src.models.conversation import Conversation
    
    conversation = MagicMock(spec=Conversation)
    conversation.id = uuid.uuid4()
    conversation.recording_id = uuid.uuid4()
    conversation.start_time = 0.0
    conversation.end_time = 300.0
    conversation.segment_count = 15
    return conversation


@pytest.fixture
def pipeline_no_db():
    """Run legacy ``run_stage`` without Postgres.

    Patches the database touch-points that are not the subject of the
    orchestration tests: the run's active stage list, settings pinning and the
    duplicate-delivery stage claim.
    """
    from src.workers import pipeline

    with patch.object(pipeline, "get_active_stages", side_effect=lambda *_a, **_k: list(pipeline.STAGES)), \
         patch("src.services.pipeline_settings.pin_settings_version_sync"), \
         patch("src.services.pipeline_state.claim_stage_sync", return_value=True), \
         patch("src.services.pipeline_state.release_stage_sync"), \
         patch("src.services.pipeline_state.StageHeartbeat"):
        yield


_DB_REACHABLE: bool | None = None


def _db_reachable() -> bool:
    global _DB_REACHABLE
    if _DB_REACHABLE is None:
        try:
            from sqlalchemy import create_engine, text

            from src.config import settings

            engine = create_engine(settings.database_url_sync, connect_args={"connect_timeout": 2})
            with engine.connect() as conn:
                conn.execute(text("select 1"))
            engine.dispose()
            _DB_REACHABLE = True
        except Exception:
            _DB_REACHABLE = False
    return _DB_REACHABLE


def _redis_reachable() -> bool:
    try:
        import redis

        from src.config import settings

        redis.from_url(settings.redis_url, socket_connect_timeout=2).ping()
        return True
    except Exception:
        return False


def pytest_collection_modifyitems(config, items):
    """Skip ``requires_db``/``requires_redis`` tests when the service is not
    reachable. CI provides both, so there they always run."""
    checks = {
        "requires_db": (_db_reachable, "Postgres not reachable at DATABASE_URL_SYNC"),
        "requires_redis": (_redis_reachable, "Redis not reachable at REDIS_URL"),
    }
    for marker, (reachable, reason) in checks.items():
        marked = [i for i in items if i.get_closest_marker(marker)]
        if marked and not reachable():
            for item in marked:
                item.add_marker(pytest.mark.skip(reason=reason))
