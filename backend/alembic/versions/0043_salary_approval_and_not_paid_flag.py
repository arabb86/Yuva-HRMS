"""Payroll: Director approves pay changes and not_paid_through_payroll flag (D4).

Revision ID: 0043
Revises: 0042
Create Date: 2026-12-20
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0043"
down_revision = "0042"
branch_labels = None
depends_on = None


def upgrade() -> None:
    status_enum = postgresql.ENUM("waiting", "approved", "returned", name="salary_approval_status", create_type=False)
    status_enum.create(op.get_bind(), checkfirst=True)

    op.add_column("employee_salaries", sa.Column("approval_status", status_enum, nullable=False, server_default="waiting"))
    op.add_column("employee_salaries", sa.Column("reviewed_by_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
    op.add_column("employee_salaries", sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("employee_salaries", sa.Column("review_note", sa.String(500), nullable=True))

    op.execute("UPDATE employee_salaries SET approval_status = 'approved'")

    op.add_column("employees", sa.Column("not_paid_through_payroll", sa.Boolean(), nullable=False, server_default=sa.text("false")))


def downgrade() -> None:
    op.drop_column("employees", "not_paid_through_payroll")
    op.drop_column("employee_salaries", "review_note")
    op.drop_column("employee_salaries", "reviewed_at")
    op.drop_column("employee_salaries", "reviewed_by_id")
    op.drop_column("employee_salaries", "approval_status")
    sa.Enum(name="salary_approval_status").drop(op.get_bind(), checkfirst=True)
