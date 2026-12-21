"""Training: add is_mandatory to programs and quiz to step kind (F1).

Revision ID: 0047
Revises: 0046
Create Date: 2026-12-20
"""

import sqlalchemy as sa
from alembic import op

revision = "0047"
down_revision = "0046"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE training_step_kind ADD VALUE IF NOT EXISTS 'quiz'")
    op.add_column("training_programs", sa.Column("is_mandatory", sa.Boolean(), nullable=False, server_default=sa.text("false")))


def downgrade() -> None:
    op.drop_column("training_programs", "is_mandatory")
