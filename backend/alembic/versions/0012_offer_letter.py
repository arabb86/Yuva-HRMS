"""Onboarding: offer letter round before a new hire becomes active (19 Nov 2026).

Revision ID: 0012
Revises: 0011
Create Date: 2026-11-19

After HR verifies a new hire's details and documents, HR releases the offer letter (emailed as a PDF).
The new hire signs it digitally and uploads it; HR approves the signed copy and only then is the account active.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0012'
down_revision: Union[str, Sequence[str], None] = '0011'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE onboarding_status ADD VALUE IF NOT EXISTS 'offer_released' AFTER 'submitted'")
        op.execute("ALTER TYPE onboarding_status ADD VALUE IF NOT EXISTS 'offer_signed' AFTER 'offer_released'")
        op.execute("ALTER TYPE document_category ADD VALUE IF NOT EXISTS 'offer_letter'")
    fk = dict(ondelete="SET NULL")
    op.add_column("employees", sa.Column("offer_letter_id", postgresql.UUID(as_uuid=True),
                                         sa.ForeignKey("employee_documents.id", name="fk_employees_offer_letter", **fk)))
    op.add_column("employees", sa.Column("signed_offer_id", postgresql.UUID(as_uuid=True),
                                         sa.ForeignKey("employee_documents.id", name="fk_employees_signed_offer", **fk)))
    op.add_column("employees", sa.Column("offer_released_at", sa.DateTime(timezone=True)))
    op.add_column("employees", sa.Column("offer_signed_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    for c in ("offer_signed_at", "offer_released_at", "signed_offer_id", "offer_letter_id"):
        op.drop_column("employees", c)
    # Enum values can't be removed in PostgreSQL; they stay unused.
