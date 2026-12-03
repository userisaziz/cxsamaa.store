"""Conversation segmentation worker — splits recording into discrete conversations."""
import logging
import uuid

from src.ai.segmenter import segment_conversations as segment_conversations_ai
from src.config import settings
from src.models.conversation import Conversation
from src.models.recording import RecordingStatus
from src.models.transcript import TranscriptSegment
from src.workers.pipeline_control import PipelineHalted
from src.workers.preprocessing import (
    _get_recording_sync,
    _update_recording_status_sync,
)

logger = logging.getLogger(__name__)

# Module-level engine — reused across task invocations in the same worker process.
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

_engine = create_engine(settings.database_url_sync, pool_pre_ping=True)
_SessionLocal = sessionmaker(bind=_engine)


def _get_labeled_segments_sync(recording_id: str) -> list[dict]:
    """Load transcript segments with speaker labels from DB."""
    with _SessionLocal() as session:
        rows = (
            session.query(TranscriptSegment)
            .filter(TranscriptSegment.recording_id == uuid.UUID(recording_id))
            .order_by(TranscriptSegment.start_time)
            .all()
        )
        return [
            {
                "start": row.start_time,
                "end": row.end_time,
                "text": row.text,
                "speaker": row.speaker_label,
            }
            for row in rows
        ]


def _get_silence_gaps_sync(recording_id: str) -> list[tuple[float, float]]:
    """Load silence gaps from recording.silence_gaps JSONB field."""
    from src.models.recording import Recording

    with _SessionLocal() as session:
        recording = session.query(Recording).filter(Recording.id == uuid.UUID(recording_id)).first()
        if recording and recording.silence_gaps:
            # Convert from list of dicts back to list of tuples
            return [(g["start"], g["end"]) for g in recording.silence_gaps]
    return []


def _store_conversations_sync(recording_id: str, conversations: list[dict]):
    """Store conversation records in DB."""
    from src.models.conversation import ConversationAnalysis
    from src.models.recording import Recording

    with _SessionLocal() as session:
        # Look up the parent recording to copy denormalized fields
        recording = session.query(Recording).filter(
            Recording.id == uuid.UUID(recording_id)
        ).first()
        salesperson_id = recording.salesperson_id if recording else None
        recorded_at = recording.recorded_at if recording else None

        # Clear any existing conversations and their analysis (cascade manually)
        conv_ids = [c.id for c in session.query(Conversation.id).filter(
            Conversation.recording_id == uuid.UUID(recording_id)
        ).all()]
        if conv_ids:
            session.query(ConversationAnalysis).filter(
                ConversationAnalysis.conversation_id.in_(conv_ids)
            ).delete(synchronize_session=False)
        session.query(Conversation).filter(
            Conversation.recording_id == uuid.UUID(recording_id)
        ).delete(synchronize_session=False)

        for conv in conversations:
            conversation = Conversation(
                recording_id=uuid.UUID(recording_id),
                salesperson_id=salesperson_id,
                start_time=conv["start_time"],
                end_time=conv["end_time"],
                duration_seconds=conv["end_time"] - conv["start_time"],
                segment_count=conv["segment_count"],
                recorded_at=recorded_at,
            )
            session.add(conversation)

        session.commit()
        logger.info("[%s] Stored %d conversations", recording_id, len(conversations))


from src.workers.retry import pipeline_retry


@pipeline_retry
def _signal_hints(recording_id: str, segments: list[dict]) -> list:
    """Boundary hints from the run's segmentation signal, or none.

    The signal only adds evidence, so a failure here is logged and the run goes on
    with the base rules.
    """
    from src.ai.segmentation_signal import hints_from_audio, hints_from_text
    from src.services.pipeline_settings import get_run_settings_sync
    from src.storage.local import get_storage

    cfg = get_run_settings_sync(recording_id)
    provider = cfg.segmentation_signal_provider
    if provider == "none":
        return []
    try:
        if provider == "pyannote_segmentation_3":
            audio = get_storage().download_sync(f"preprocessed/{recording_id}/audio.wav")
            hints = hints_from_audio(audio, segments, cfg.segmentation_min_pause_seconds)
        elif provider == "sentence_transformers_multilingual":
            hints = hints_from_text(segments, cfg.segmentation_topic_threshold)
        else:
            return []
    except Exception:
        logger.warning("[%s] Segmentation signal %s failed; using base rules", recording_id, provider, exc_info=True)
        return []
    logger.info("[%s] Segmentation signal %s gave %d hints: %s", recording_id, provider, len(hints), [(h.after_index, h.reason) for h in hints])
    return hints


def segment_conversations(recording_id: str) -> str:
    """Segment recording into discrete customer conversations.

    Uses silence gaps, greeting detection, and farewell detection to identify
    conversation boundaries per PRD AI-05.

    Returns:
        recording_id for the next pipeline stage
    """
    logger.info("[%s] Starting conversation segmentation", recording_id)
    _update_recording_status_sync(recording_id, RecordingStatus.SEGMENTING)

    try:
        recording = _get_recording_sync(recording_id)
        if not recording:
            raise ValueError(f"Recording {recording_id} not found")

        # Load labeled transcript segments
        labeled_segments = _get_labeled_segments_sync(recording_id)
        if not labeled_segments:
            logger.warning("[%s] No transcript segments found — cannot segment", recording_id)
            _update_recording_status_sync(recording_id, RecordingStatus.FAILED, "No transcript segments")
            return recording_id

        logger.info("[%s] Segmenting %d transcript segments", recording_id, len(labeled_segments))

        # Load silence gaps from preprocessing
        silence_gaps = _get_silence_gaps_sync(recording_id)
        if silence_gaps:
            logger.info("[%s] Using %d silence gaps from preprocessing", recording_id, len(silence_gaps))

        # Run segmentation
        hints = _signal_hints(recording_id, labeled_segments)
        conversations = segment_conversations_ai(
            labeled_segments,
            silence_gaps=silence_gaps if silence_gaps else None,
            boundary_hints=hints,
        )

        if not conversations:
            logger.warning("[%s] No conversations detected after segmentation", recording_id)
            # Halt pipeline — no conversations means segmentation failed.
            # This ensures the recording shows as FAILED in the ops view
            # with the ability to retry from the segmentation stage.
            _update_recording_status_sync(
                recording_id,
                RecordingStatus.FAILED,
                "Segmentation produced 0 conversations. Check transcript quality or retry segmentation.",
            )
            from src.services.pipeline_state import mark_stage_failed_sync
            mark_stage_failed_sync(
                recording_id,
                "segmentation",
                "Segmentation produced 0 conversations. Check transcript quality or retry segmentation.",
            )
            raise PipelineHalted(
                f"No conversations detected for recording {recording_id}. "
                "Segmentation could not identify conversation boundaries."
            )

        # Store conversations in DB
        _store_conversations_sync(recording_id, conversations)

        logger.info(
            "[%s] Segmentation complete: %d conversations detected",
            recording_id,
            len(conversations),
        )
        
        # Mark stage complete in pipeline_state
        from src.services.pipeline_state import mark_stage_complete_sync
        mark_stage_complete_sync(recording_id, "segmentation")

        return recording_id

    except PipelineHalted:
        # PipelineHalted already marked recording FAILED and stage failed.
        # Re-raise so the pipeline orchestrator knows to stop.
        raise

    except Exception as exc:
        logger.error("[%s] Segmentation failed: %s", recording_id, exc, exc_info=True)
        _update_recording_status_sync(recording_id, RecordingStatus.FAILED, str(exc))
        
        # Mark stage failed in pipeline_state
        from src.services.pipeline_state import mark_stage_failed_sync
        mark_stage_failed_sync(recording_id, "segmentation", str(exc))
        raise
