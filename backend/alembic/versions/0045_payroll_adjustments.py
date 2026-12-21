"""Payroll: late-correction adjustments for next month's payroll (D6).

Revision ID: 0045
Revises: 0044
Create Date: 2026-12-20
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0045"
down_revision = "0044"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "payroll_adjustments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("employee_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_month", sa.Date(), nullable=False),
        sa.Column("days", sa.Numeric(5, 2), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("cause_type", sa.String(40), nullable=False),
        sa.Column("cause_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reason", sa.String(300), nullable=False),
        sa.Column("settled_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("payroll_runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("settled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("settled_by_hand", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("settled_by_hand_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("settled_by_hand_by_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("settled_by_hand_note", sa.String(300), nullable=True),
    )
    op.create_index("ix_payroll_adjustments_employee_id", "payroll_adjustments", ["employee_id"])
    op.create_index("ix_payroll_adjustments_settled_run_id", "payroll_adjustments", ["settled_run_id"])


def downgrade() -> None:
    op.drop_index("ix_payroll_adjustments_settled_run_id", table_name="payroll_adjustments")
    op.drop_index("ix_payroll_adjustments_employee_id", table_name="payroll_adjustments")
    op.drop_table("payroll_adjustments")
