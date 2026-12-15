"""Document requests: HR deletes a document and the employee is asked for a new one, or HR asks for one never uploaded (15 Dec 2026).

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-15
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0029"
down_revision: Union[str, Sequence[str], None] = "0028"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    status = postgresql.ENUM("open", "uploaded", "done", "cancelled", name="document_request_status")
    category = postgresql.ENUM(name="document_category", create_type=False)
    op.create_table(
        "document_requests",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("employee_id", sa.UUID(), sa.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_type_id", sa.UUID(), sa.ForeignKey("document_types.id", ondelete="RESTRICT")),
        sa.Column("category", category, nullable=False),
        sa.Column("title", sa.String(150), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("status", status, nullable=False),
        sa.Column("document_id", sa.UUID(), sa.ForeignKey("employee_documents.id", ondelete="SET NULL")),
        sa.Column("requested_by_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("uploaded_at", sa.DateTime(timezone=True)),
        sa.Column("closed_by_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_document_requests_employee_id", "document_requests", ["employee_id"])
    op.create_index("uq_document_requests_one_open", "document_requests", ["employee_id", sa.text("lower(title)")], unique=True,
                    postgresql_where=sa.text("status IN ('open', 'uploaded')"))


def downgrade() -> None:
    op.drop_index("uq_document_requests_one_open", table_name="document_requests")
    op.drop_index("ix_document_requests_employee_id", table_name="document_requests")
    op.drop_table("document_requests")
    postgresql.ENUM(name="document_request_status").drop(op.get_bind(), checkfirst=True)
