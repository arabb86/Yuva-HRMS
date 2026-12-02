"""Leave: days the person came to work after all (25 Nov 2026).

Revision ID: 0015
Revises: 0014
Create Date: 2026-11-25

Checking in on a day of approved full-day leave gives that day back. leave_requests.worked_dates records which
days of the request were given back, so attendance and payroll do not count them as leave.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0015"
down_revision: Union[str, Sequence[str], None] = "0014"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("leave_requests", sa.Column("worked_dates", postgresql.ARRAY(sa.Date()), nullable=False,
                                              server_default=sa.text("'{}'")))


def downgrade() -> None:
    op.drop_column("leave_requests", "worked_dates")
