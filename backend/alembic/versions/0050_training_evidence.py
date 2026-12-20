"""Training: HR completion evidence file columns (F5).

Revision ID: 0050
Revises: 0049
Create Date: 2026-12-20
"""

import sqlalchemy as sa
from alembic import op

revision = "0050"
down_revision = "0049"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("training_assignments", sa.Column("evidence_key", sa.String(300), nullable=True))
    op.add_column("training_assignments", sa.Column("evidence_name", sa.String(255), nullable=True))
    op.add_column("training_assignments", sa.Column("evidence_type", sa.String(120), nullable=True))
    op.add_column("training_assignments", sa.Column("evidence_size", sa.BigInteger(), nullable=True))


def downgrade() -> None:
    op.drop_column("training_assignments", "evidence_size")
    op.drop_column("training_assignments", "evidence_type")
    op.drop_column("training_assignments", "evidence_name")
    op.drop_column("training_assignments", "evidence_key")
