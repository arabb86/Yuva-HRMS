"""Attendance: Saturday is a full day (10:00-19:00, 540m full, 240m half) on default General shift.

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-18
"""

from alembic import op

revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "UPDATE shift_days "
        "SET end_time = '19:00:00', full_day_minutes = 540, half_day_minutes = 240 "
        "WHERE shift_id IN (SELECT id FROM shifts WHERE is_default = true AND lower(name) = 'general') "
        "AND weekday = 5 "
        "AND start_time = '10:00:00' AND end_time = '14:00:00' "
        "AND full_day_minutes = 240 AND half_day_minutes = 120"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE shift_days "
        "SET end_time = '14:00:00', full_day_minutes = 240, half_day_minutes = 120 "
        "WHERE shift_id IN (SELECT id FROM shifts WHERE is_default = true AND lower(name) = 'general') "
        "AND weekday = 5 "
        "AND start_time = '10:00:00' AND end_time = '19:00:00' "
        "AND full_day_minutes = 540 AND half_day_minutes = 240"
    )
