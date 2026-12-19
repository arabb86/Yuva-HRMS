"""Leave: add quarterly credit method (B1).

Revision ID: 0036
Revises: 0035
Create Date: 2026-12-18
"""

from alembic import op

revision = "0036"
down_revision = "0035"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE leave_credit_method ADD VALUE IF NOT EXISTS 'quarterly'")


def downgrade() -> None:
    # PostgreSQL does not support removing an enum value in place.
    pass
