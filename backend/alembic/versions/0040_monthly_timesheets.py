"""Timesheets: add monthly_timesheets and monthly_timesheet_events (Part C).

Revision ID: 0040
Revises: 0039
Create Date: 2026-12-18
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0040"
down_revision = "0039"
branch_labels = None
depends_on = None


def upgrade() -> None:
    status_enum = postgresql.ENUM(
        "draft", "submitted", "manager_approved", "returned", "approved",
        name="monthly_timesheet_status", create_type=False,
    )
    status_enum.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "monthly_timesheets",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("employee_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("employees.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("month", sa.Date(), nullable=False),
        sa.Column("status", status_enum, nullable=False, server_default="draft"),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("submitted_by_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("manager_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("manager_action_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("manager_note", sa.String(length=500), nullable=True),
        sa.Column("reviewed_by_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_note", sa.String(length=500), nullable=True),
        sa.Column("reopened_by_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reopened_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reopen_reason", sa.String(length=500), nullable=True),
        sa.Column("day_rows_snapshot", postgresql.JSONB(), nullable=True),
        sa.Column("deadline_reminded_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("employee_id", "month", name="uq_monthly_timesheets_employee_month"),
    )
    op.create_index("ix_monthly_timesheets_status_month", "monthly_timesheets", ["status", "month"])

    op.create_table(
        "monthly_timesheet_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("monthly_timesheet_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("monthly_timesheets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_monthly_timesheet_events_monthly_timesheet_id",
                    "monthly_timesheet_events", ["monthly_timesheet_id"])


def downgrade() -> None:
    op.drop_index("ix_monthly_timesheet_events_monthly_timesheet_id", table_name="monthly_timesheet_events")
    op.drop_table("monthly_timesheet_events")
    op.drop_index("ix_monthly_timesheets_status_month", table_name="monthly_timesheets")
    op.drop_table("monthly_timesheets")
    postgresql.ENUM(name="monthly_timesheet_status").drop(op.get_bind(), checkfirst=True)
