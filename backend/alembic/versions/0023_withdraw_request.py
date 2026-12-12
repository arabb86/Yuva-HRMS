"""Offboarding: post-acceptance withdrawal request tracking (task 3).

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-05
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0023"
down_revision: Union[str, Sequence[str], None] = "0022"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("exit_cases", sa.Column("withdraw_request_status", sa.String(20), nullable=False, server_default="none"))
    op.add_column("exit_cases", sa.Column("withdraw_request_reason", sa.String(500)))
    op.add_column("exit_cases", sa.Column("withdraw_requested_at", sa.DateTime(timezone=True)))
    op.add_column("exit_cases", sa.Column("withdraw_decided_by_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")))
    op.add_column("exit_cases", sa.Column("withdraw_decided_at", sa.DateTime(timezone=True)))
    op.add_column("exit_cases", sa.Column("withdraw_decline_reason", sa.String(500)))


def downgrade() -> None:
    op.drop_column("exit_cases", "withdraw_decline_reason")
    op.drop_column("exit_cases", "withdraw_decided_at")
    op.drop_column("exit_cases", "withdraw_decided_by_id")
    op.drop_column("exit_cases", "withdraw_requested_at")
    op.drop_column("exit_cases", "withdraw_request_reason")
    op.drop_column("exit_cases", "withdraw_request_status")
