"""Leave types: each one its own colour (11 Nov 2026).

Revision ID: 0011
Revises: 0010
Create Date: 2026-11-11

Every type used to start as the same blue (#2563eb). Types still on that blue get the validated colour set in
order, so Casual, Sick and Earned leave stop looking alike. Colours HR picked themselves are left alone.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0011'
down_revision: Union[str, Sequence[str], None] = '0010'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLORS = ("#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948")


def upgrade() -> None:
    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT id, color FROM leave_types ORDER BY position, created_at")).all()
    used = {r.color for r in rows if r.color != "#2563eb"}
    free = [c for c in COLORS if c not in used]
    i = 0
    for r in rows:
        if r.color == "#2563eb":
            conn.execute(sa.text("UPDATE leave_types SET color = :c WHERE id = :id"), {"c": free[i % len(free)] if free else COLORS[i % len(COLORS)], "id": r.id})
            i += 1


def downgrade() -> None:
    pass  # colours are cosmetic; nothing to undo
