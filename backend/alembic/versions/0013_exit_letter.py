"""Offboarding: the relieving and experience letter (19 Nov 2026).

Revision ID: 0013
Revises: 0012
Create Date: 2026-11-19

HR releases one combined letter by hand, from the last working day on; it is emailed to the leaver's
personal email as a PDF and kept on the exit and in the employee's documents.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0013'
down_revision: Union[str, Sequence[str], None] = '0012'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE document_category ADD VALUE IF NOT EXISTS 'exit_letter'")
    op.add_column("exit_cases", sa.Column("letter_doc_id", postgresql.UUID(as_uuid=True),
                                          sa.ForeignKey("employee_documents.id", name="fk_exit_cases_letter", ondelete="SET NULL")))
    op.add_column("exit_cases", sa.Column("letter_released_at", sa.DateTime(timezone=True)))
    op.add_column("exit_cases", sa.Column("letter_released_by_id", postgresql.UUID(as_uuid=True),
                                          sa.ForeignKey("users.id", name="fk_exit_cases_letter_by", ondelete="SET NULL")))
    op.add_column("exit_cases", sa.Column("letter_emailed_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    for c in ("letter_emailed_at", "letter_released_by_id", "letter_released_at", "letter_doc_id"):
        op.drop_column("exit_cases", c)
