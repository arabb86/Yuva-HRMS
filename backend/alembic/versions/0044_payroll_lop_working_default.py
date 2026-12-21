"""Payroll: switch default lop_basis to working days (D5).

Revision ID: 0044
Revises: 0043
Create Date: 2026-12-20
"""

from alembic import op

revision = "0044"
down_revision = "0043"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "UPDATE app_settings "
        "SET value = jsonb_set(value, '{lop_basis}', '\"working\"') "
        "WHERE key = 'payroll' AND value->>'lop_basis' = 'calendar'"
    )


def downgrade() -> None:
    pass
