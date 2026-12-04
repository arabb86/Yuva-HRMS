"""Onboarding: change joining date and cancel onboarding (2 Dec 2026).

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-02
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: Union[str, Sequence[str], None] = "0016"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE onboarding_status ADD VALUE IF NOT EXISTS 'cancelled'")
    op.add_column("employees", sa.Column("onboarding_cancelled_at", sa.DateTime(timezone=True)))
    op.add_column("employees", sa.Column("onboarding_cancel_reason", sa.Text()))


def downgrade() -> None:
    for col in ("onboarding_cancel_reason", "onboarding_cancelled_at"):
        op.drop_column("employees", col)
