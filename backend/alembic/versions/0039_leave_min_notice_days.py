"""Leave: add min_notice_days to leave_types (B5).

Revision ID: 0039
Revises: 0038
Create Date: 2026-12-18
"""

import sqlalchemy as sa
from alembic import op

revision = "0039"
down_revision = "0038"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("leave_types", sa.Column("min_notice_days", sa.Integer(), nullable=False, server_default="0"))
    op.create_check_constraint("ck_leave_types_min_notice_range", "leave_types", "min_notice_days BETWEEN 0 AND 365")


def downgrade() -> None:
    op.drop_constraint("ck_leave_types_min_notice_range", "leave_types", type_="check")
    op.drop_column("leave_types", "min_notice_days")
