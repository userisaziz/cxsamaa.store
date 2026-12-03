"""Allow word confidence to be empty for models that do not report it.

Revision ID: l2m3n4o5p6q7
Revises: k1l2m3n4o5p6
"""

import sqlalchemy as sa
from alembic import op

revision = "l2m3n4o5p6q7"
down_revision = "k1l2m3n4o5p6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("word_transcripts", "confidence", existing_type=sa.Float(), nullable=True)


def downgrade() -> None:
    op.execute("UPDATE word_transcripts SET confidence = 0 WHERE confidence IS NULL")
    op.alter_column("word_transcripts", "confidence", existing_type=sa.Float(), nullable=False)
