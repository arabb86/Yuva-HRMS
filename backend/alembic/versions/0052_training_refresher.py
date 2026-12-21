"""Training: drop unique constraint on (program_id, employee_id) for refreshers (F7).

Revision ID: 0052
Revises: 0051
Create Date: 2026-12-20
"""

import sqlalchemy as sa
from alembic import op

revision = "0052"
down_revision = "0051"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("uq_training_assignment", "training_assignments", type_="unique")
    op.add_column("training_assignments", sa.Column("refresher_reason", sa.String(500), nullable=True))


def downgrade() -> None:
    op.drop_column("training_assignments", "refresher_reason")
    op.create_unique_constraint("uq_training_assignment", "training_assignments", ["program_id", "employee_id"])
