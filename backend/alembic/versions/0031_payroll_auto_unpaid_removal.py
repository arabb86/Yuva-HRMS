"""Payroll: track auto-counted unpaid days and HR removal with reason.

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
    op.add_column("payroll_lines", sa.Column("auto_unpaid_days", sa.Numeric(5, 2), nullable=False, server_default="0"))
    op.add_column("payroll_lines", sa.Column("auto_unpaid_removed_days", sa.Numeric(5, 2), nullable=False, server_default="0"))
    op.add_column("payroll_lines", sa.Column("auto_unpaid_remove_reason", sa.String(300), nullable=True))
    op.add_column(
        "payroll_lines",
        sa.Column("auto_unpaid_removed_by_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("payroll_lines", "auto_unpaid_removed_by_id")
    op.drop_column("payroll_lines", "auto_unpaid_remove_reason")
    op.drop_column("payroll_lines", "auto_unpaid_removed_days")
    op.drop_column("payroll_lines", "auto_unpaid_days")
