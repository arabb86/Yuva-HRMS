"""Offboarding: a fixed key for the Final settlement checklist item, so HR's Home alert doesn't rely on its title.

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-12
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0028"
down_revision: Union[str, Sequence[str], None] = "0027"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    for table in ("exit_checklist_template", "exit_checklist_items"):
        op.add_column(table, sa.Column("system_key", sa.String(30)))
        op.execute(f"UPDATE {table} SET system_key = 'final_settlement' WHERE lower(title) LIKE 'final settlement%'")


def downgrade() -> None:
    op.drop_column("exit_checklist_items", "system_key")
    op.drop_column("exit_checklist_template", "system_key")
