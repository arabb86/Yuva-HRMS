"""Attendance: store approver_mode on attendance_requests (A3).

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-18
"""

import sqlalchemy as sa
from alembic import op

revision = "0035"
down_revision = "0034"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "attendance_requests",
        sa.Column("approver_mode", sa.String(length=20), nullable=False, server_default="either"),
    )


def downgrade() -> None:
    op.drop_column("attendance_requests", "approver_mode")
