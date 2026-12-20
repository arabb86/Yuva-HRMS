"""Leave: schedule credit_method change from next leave year (B2).

Revision ID: 0037
Revises: 0036
Create Date: 2026-12-18
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0037"
down_revision = "0036"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "leave_types",
        sa.Column(
            "next_credit_method",
            postgresql.ENUM("yearly", "quarterly", "monthly", "none", name="leave_credit_method", create_type=False),
            nullable=True,
        ),
    )
    op.add_column("leave_types", sa.Column("next_credit_from_year", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("leave_types", "next_credit_from_year")
    op.drop_column("leave_types", "next_credit_method")
