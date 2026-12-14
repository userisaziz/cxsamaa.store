"""One catalog row per repository and file, so a multi-model repository can hold several.

Revision ID: p6q7r8s9t0u1
Revises: o5p6q7r8s9t0
"""

from alembic import op

revision = "p6q7r8s9t0u1"
down_revision = "o5p6q7r8s9t0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("speech_models_source_repo_key", "speech_models", type_="unique")
    op.create_unique_constraint("uq_speech_models_repo_file", "speech_models", ["source_repo", "file"])


def downgrade() -> None:
    op.drop_constraint("uq_speech_models_repo_file", "speech_models", type_="unique")
    op.create_unique_constraint("speech_models_source_repo_key", "speech_models", ["source_repo"])
