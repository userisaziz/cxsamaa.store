"""voiceprint consent table, and the salesperson link for mobile users

Revision ID: j0k1l2m3n4o5
Revises: i9j0k1l2m3n4
Create Date: 2026-12-02 13:00:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "j0k1l2m3n4o5"
down_revision: Union[str, None] = "i9j0k1l2m3n4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "salesperson_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("salespeople.id"),
            nullable=True,
        ),
    )
    op.create_table(
        "voiceprint_consents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "salesperson_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("salespeople.id"),
            nullable=False,
        ),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("consent_text_version", sa.String(40), nullable=False),
        sa.Column(
            "recorded_by",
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
    )
    op.create_index(
        "ix_voiceprint_consents_salesperson_id",
        "voiceprint_consents",
        ["salesperson_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_voiceprint_consents_salesperson_id", table_name="voiceprint_consents"
    )
    op.drop_table("voiceprint_consents")
    op.drop_column("users", "salesperson_id")
