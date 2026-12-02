"""add pipeline_settings (versioned) and admin_audit_log

Seeds version 1 with the providers the code runs today, so the pipeline keeps
its current behaviour after this migration.

Revision ID: h8i9j0k1l2m3
Revises: g7h8i9j0k1l2
Create Date: 2026-12-02 00:00:00.000000
"""

import json
import uuid
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "h8i9j0k1l2m3"
down_revision: Union[str, None] = "g7h8i9j0k1l2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Mirrors what the code runs today. Keep in sync with PipelineSettings only
# through a new migration, never by editing this one.
SEED_SETTINGS = {
    "denoise_provider": "none",
    "vad_provider": "silero_v5",
    "target_sample_rate": 16000,
    "target_lufs": -23.0,
    "stt_provider": "deepgram",
    "diarization_provider": "none",
    "voiceprint_provider": "pyannote_embedding",
    "segmentation_signal_provider": "none",
    "llm_provider": "deepseek",
    "allow_hosted_closed_providers": True,
}


def upgrade() -> None:
    op.create_table(
        "pipeline_settings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("version", sa.Integer(), nullable=False, unique=True),
        sa.Column("settings", postgresql.JSONB(), nullable=False),
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index(
        "uq_pipeline_settings_one_active",
        "pipeline_settings",
        ["is_active"],
        unique=True,
        postgresql_where=sa.text("is_active"),
    )

    op.create_table(
        "admin_audit_log",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "actor_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id"),
            nullable=True,
        ),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("entity", sa.String(100), nullable=False),
        sa.Column("entity_id", sa.String(100), nullable=True),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )

    op.execute(
        sa.text(
            "INSERT INTO pipeline_settings (id, version, settings, is_active) "
            "VALUES (CAST(:id AS uuid), 1, CAST(:settings AS jsonb), true)"
        ).bindparams(id=str(uuid.uuid4()), settings=json.dumps(SEED_SETTINGS))
    )
    op.execute(
        sa.text(
            "INSERT INTO admin_audit_log (id, action, entity, entity_id, payload) "
            "VALUES (CAST(:id AS uuid), 'seed', 'pipeline_settings', '1', "
            "CAST(:payload AS jsonb))"
        ).bindparams(id=str(uuid.uuid4()), payload=json.dumps({"settings": SEED_SETTINGS}))
    )


def downgrade() -> None:
    op.drop_table("admin_audit_log")
    op.drop_index("uq_pipeline_settings_one_active", table_name="pipeline_settings")
    op.drop_table("pipeline_settings")
