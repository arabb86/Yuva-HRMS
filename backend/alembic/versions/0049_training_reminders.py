"""Training: overdue reminder and escalation timestamps (F3).

Revision ID: 0049
Revises: 0048
Create Date: 2026-12-20
"""

import sqlalchemy as sa
from alembic import op

revision = "0049"
down_revision = "0048"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("training_assignments", sa.Column("overdue_reminded_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("training_assignments", sa.Column("overdue_escalated_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("training_assignments", "overdue_escalated_at")
    op.drop_column("training_assignments", "overdue_reminded_at")
