"""Revision, checksum verification and bench results on speech models.

Revision ID: m3n4o5p6q7r8
Revises: l2m3n4o5p6q7
"""

import sqlalchemy as sa
from alembic import op

revision = "m3n4o5p6q7r8"
down_revision = "l2m3n4o5p6q7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("speech_models", sa.Column("revision", sa.String(64), nullable=True))
    op.add_column("speech_models", sa.Column("verified", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("speech_models", sa.Column("bench_rtf", sa.Float(), nullable=True))
    op.add_column("speech_models", sa.Column("bench_wer", sa.Float(), nullable=True))
    op.add_column("speech_models", sa.Column("bench_note", sa.String(200), nullable=True))


def downgrade() -> None:
    for col in ("bench_note", "bench_wer", "bench_rtf", "verified", "revision"):
        op.drop_column("speech_models", col)
