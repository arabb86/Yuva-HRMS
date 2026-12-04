"""Onboarding: 3-month probation end date and HR reminder tracking (2 Dec 2026).

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-02
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0019"
down_revision: Union[str, Sequence[str], None] = "0018"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("employees", sa.Column("probation_end_date", sa.Date()))
    op.add_column("employees", sa.Column("probation_reminder_sent_at", sa.DateTime(timezone=True)))
    op.execute(
        "UPDATE employees SET probation_end_date = (date_of_joining + INTERVAL '3 months')::date "
        "WHERE date_of_joining IS NOT NULL "
        "AND (onboarding_status <> 'active' OR offer_released_at IS NOT NULL)"
    )


def downgrade() -> None:
    op.drop_column("employees", "probation_reminder_sent_at")
    op.drop_column("employees", "probation_end_date")
