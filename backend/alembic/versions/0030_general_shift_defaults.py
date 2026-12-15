"""Attendance: update General shift defaults (30 min grace, 9h weekday full day).

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-12
"""

from alembic import op

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "UPDATE shifts SET grace_minutes = 30 "
        "WHERE is_default = true AND lower(name) = 'general' AND grace_minutes = 15"
    )
    op.execute(
        "UPDATE shift_days SET full_day_minutes = 540 "
        "WHERE shift_id IN (SELECT id FROM shifts WHERE is_default = true AND lower(name) = 'general') "
        "AND weekday BETWEEN 0 AND 4 AND full_day_minutes = 480"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE shift_days SET full_day_minutes = 480 "
        "WHERE shift_id IN (SELECT id FROM shifts WHERE is_default = true AND lower(name) = 'general') "
        "AND weekday BETWEEN 0 AND 4 AND full_day_minutes = 540"
    )
    op.execute(
        "UPDATE shifts SET grace_minutes = 15 "
        "WHERE is_default = true AND lower(name) = 'general' AND grace_minutes = 30"
    )
