"""Offboarding: split relieving and experience letters (task 6).

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-05
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0026"
down_revision: Union[str, Sequence[str], None] = "0025"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("exit_cases", sa.Column("relieving_letter_doc_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("employee_documents.id", ondelete="SET NULL")))
    op.add_column("exit_cases", sa.Column("relieving_letter_released_at", sa.DateTime(timezone=True)))
    op.add_column("exit_cases", sa.Column("relieving_letter_released_by_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")))
    op.add_column("exit_cases", sa.Column("relieving_letter_emailed_at", sa.DateTime(timezone=True)))

    op.add_column("exit_cases", sa.Column("experience_letter_doc_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("employee_documents.id", ondelete="SET NULL")))
    op.add_column("exit_cases", sa.Column("experience_letter_released_at", sa.DateTime(timezone=True)))
    op.add_column("exit_cases", sa.Column("experience_letter_released_by_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")))
    op.add_column("exit_cases", sa.Column("experience_letter_emailed_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    for col in (
        "experience_letter_emailed_at",
        "experience_letter_released_by_id",
        "experience_letter_released_at",
        "experience_letter_doc_id",
        "relieving_letter_emailed_at",
        "relieving_letter_released_by_id",
        "relieving_letter_released_at",
        "relieving_letter_doc_id",
    ):
        op.drop_column("exit_cases", col)
