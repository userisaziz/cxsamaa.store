"""Catalog kind (which pipeline step a model is for) and an optional file name.

Revision ID: o5p6q7r8s9t0
Revises: n4o5p6q7r8s9
"""

import sqlalchemy as sa
from alembic import op

revision = "o5p6q7r8s9t0"
down_revision = "n4o5p6q7r8s9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("speech_models", sa.Column("kind", sa.String(20), nullable=False, server_default="stt"))
    op.add_column("speech_models", sa.Column("file", sa.String(200), nullable=True))


def downgrade() -> None:
    op.drop_column("speech_models", "file")
    op.drop_column("speech_models", "kind")
