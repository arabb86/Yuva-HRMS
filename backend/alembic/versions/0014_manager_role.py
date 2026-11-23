"""Add Manager role, reporting manager, and two-step approval statuses (20 Nov 2026).

Revision ID: 0014
Revises: 0013
Create Date: 2026-11-20

Adds employees.reporting_manager_id, manager approval columns and manager_approved status
on leave_requests, timesheets, and attendance_requests.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0014'
down_revision: Union[str, Sequence[str], None] = '0013'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Add manager_approved enum value to leave_status, timesheet_status, attendance_request_status
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE leave_status ADD VALUE IF NOT EXISTS 'manager_approved'")
        op.execute("ALTER TYPE timesheet_status ADD VALUE IF NOT EXISTS 'manager_approved'")
        op.execute("ALTER TYPE attendance_request_status ADD VALUE IF NOT EXISTS 'manager_approved'")

    # 2. Add reporting_manager_id to employees
    op.add_column("employees", sa.Column("reporting_manager_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        "fk_employees_reporting_manager",
        "employees",
        "employees",
        ["reporting_manager_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_employees_reporting_manager_id", "employees", ["reporting_manager_id"])
    op.create_check_constraint(
        "ck_employees_not_own_manager",
        "employees",
        "reporting_manager_id IS NULL OR reporting_manager_id <> id",
    )

    # 3. Add manager approval columns to leave_requests
    op.add_column("leave_requests", sa.Column("manager_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        "fk_leave_requests_manager_id_users",
        "leave_requests",
        "users",
        ["manager_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.add_column("leave_requests", sa.Column("manager_action_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("leave_requests", sa.Column("manager_note", sa.String(500), nullable=True))
    op.create_index("ix_leave_requests_manager_id", "leave_requests", ["manager_id"])

    # 4. Add manager approval columns to timesheets
    op.add_column("timesheets", sa.Column("manager_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        "fk_timesheets_manager_id_users",
        "timesheets",
        "users",
        ["manager_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.add_column("timesheets", sa.Column("manager_action_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("timesheets", sa.Column("manager_note", sa.String(500), nullable=True))
    op.create_index("ix_timesheets_manager_id", "timesheets", ["manager_id"])

    # 5. Add manager approval columns to attendance_requests
    op.add_column("attendance_requests", sa.Column("manager_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        "fk_attendance_requests_manager_id_users",
        "attendance_requests",
        "users",
        ["manager_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.add_column("attendance_requests", sa.Column("manager_action_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("attendance_requests", sa.Column("manager_note", sa.String(500), nullable=True))
    op.create_index("ix_attendance_requests_manager_id", "attendance_requests", ["manager_id"])


def downgrade() -> None:
    # 5. Attendance requests
    op.drop_index("ix_attendance_requests_manager_id", table_name="attendance_requests")
    op.drop_constraint("fk_attendance_requests_manager_id_users", "attendance_requests", type_="foreignkey")
    op.drop_column("attendance_requests", "manager_note")
    op.drop_column("attendance_requests", "manager_action_at")
    op.drop_column("attendance_requests", "manager_id")

    # 4. Timesheets
    op.drop_index("ix_timesheets_manager_id", table_name="timesheets")
    op.drop_constraint("fk_timesheets_manager_id_users", "timesheets", type_="foreignkey")
    op.drop_column("timesheets", "manager_note")
    op.drop_column("timesheets", "manager_action_at")
    op.drop_column("timesheets", "manager_id")

    # 3. Leave requests
    op.drop_index("ix_leave_requests_manager_id", table_name="leave_requests")
    op.drop_constraint("fk_leave_requests_manager_id_users", "leave_requests", type_="foreignkey")
    op.drop_column("leave_requests", "manager_note")
    op.drop_column("leave_requests", "manager_action_at")
    op.drop_column("leave_requests", "manager_id")

    # 2. Employees
    op.drop_constraint("ck_employees_not_own_manager", "employees", type_="check")
    op.drop_index("ix_employees_reporting_manager_id", table_name="employees")
    op.drop_constraint("fk_employees_reporting_manager", "employees", type_="foreignkey")
    op.drop_column("employees", "reporting_manager_id")
