"""Onboarding: 7-day document retention tracking for cancelled candidates (2 Dec 2026).

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-02
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: Union[str, Sequence[str], None] = "0019"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("employees", sa.Column("onboarding_docs_warned_at", sa.DateTime(timezone=True)))
    op.add_column("employees", sa.Column("onboarding_docs_purged_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    op.drop_column("employees", "onboarding_docs_purged_at")
    op.drop_column("employees", "onboarding_docs_warned_at")
