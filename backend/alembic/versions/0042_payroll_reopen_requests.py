"""Payroll: add payroll_reopen_requests and adjustment records (D3).

Revision ID: 0042
Revises: 0041
Create Date: 2026-12-20
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0042"
down_revision = "0041"
branch_labels = None
depends_on = None


def upgrade() -> None:
    status_enum = postgresql.ENUM("pending", "approved", "refused", name="payroll_reopen_status", create_type=False)
    status_enum.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "payroll_reopen_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("payroll_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version_before", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("requested_by_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", status_enum, nullable=False, server_default="pending"),
        sa.Column("decided_by_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_note", sa.String(500), nullable=True),
        sa.Column("changed_employees", postgresql.JSONB(), nullable=True),
    )
    op.create_index("ix_payroll_reopen_requests_run_id", "payroll_reopen_requests", ["run_id"])


def downgrade() -> None:
    op.drop_index("ix_payroll_reopen_requests_run_id", table_name="payroll_reopen_requests")
    op.drop_table("payroll_reopen_requests")
    sa.Enum(name="payroll_reopen_status").drop(op.get_bind(), checkfirst=True)
