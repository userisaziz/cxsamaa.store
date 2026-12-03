"""Widen speaker_voiceprints.notes so sample paths plus an error message fit.

Revision ID: n4o5p6q7r8s9
Revises: m3n4o5p6q7r8
"""

import sqlalchemy as sa
from alembic import op

revision = "n4o5p6q7r8s9"
down_revision = "m3n4o5p6q7r8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("speaker_voiceprints", "notes", existing_type=sa.String(500), type_=sa.Text(), existing_nullable=True)


def downgrade() -> None:
    op.alter_column("speaker_voiceprints", "notes", existing_type=sa.Text(), type_=sa.String(500), existing_nullable=True)
