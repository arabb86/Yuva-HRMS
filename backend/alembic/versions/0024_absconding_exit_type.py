"""Offboarding: add absconding exit type (task 4).

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-05
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0024"
down_revision: Union[str, Sequence[str], None] = "0023"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE exit_type ADD VALUE IF NOT EXISTS 'absconding'")


def downgrade() -> None:
    # PostgreSQL does not support removing an enum value in place.
    pass
