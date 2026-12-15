"""Payroll: store late mark count and penalty days on payroll lines.

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-12
"""

import sqlalchemy as sa
from alembic import op

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("payroll_lines", sa.Column("late_count", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("payroll_lines", sa.Column("late_penalty_days", sa.Numeric(5, 2), nullable=False, server_default="0"))


def downgrade() -> None:
    op.drop_column("payroll_lines", "late_penalty_days")
    op.drop_column("payroll_lines", "late_count")
