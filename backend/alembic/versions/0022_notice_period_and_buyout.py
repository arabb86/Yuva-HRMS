"""Offboarding: 60-day notice period and buy-out request tracking (task 2).

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-05
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0022"
down_revision: Union[str, Sequence[str], None] = "0021"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("exit_cases", sa.Column("buyout_status", sa.String(20), nullable=False, server_default="none"))
    op.add_column("exit_cases", sa.Column("buyout_decided_by_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")))
    op.add_column("exit_cases", sa.Column("buyout_decided_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    op.drop_column("exit_cases", "buyout_decided_at")
    op.drop_column("exit_cases", "buyout_decided_by_id")
    op.drop_column("exit_cases", "buyout_status")
