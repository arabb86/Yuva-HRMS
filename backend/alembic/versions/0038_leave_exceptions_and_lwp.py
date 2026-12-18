"""Leave: exception_reason and unpaid_days (LWP) on leave_requests (B4).

Revision ID: 0038
Revises: 0037
Create Date: 2026-12-18
"""

import sqlalchemy as sa
from alembic import op

revision = "0038"
down_revision = "0037"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("leave_requests", sa.Column("exception_reason", sa.String(length=120), nullable=True))
    op.add_column(
        "leave_requests",
        sa.Column("unpaid_days", sa.Numeric(6, 2), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("leave_requests", "unpaid_days")
    op.drop_column("leave_requests", "exception_reason")
