"""Attendance: optional supporting document on attendance requests.

Revision ID: 0032
Revises: 0031
Create Date: 2026-12-12
"""

import sqlalchemy as sa
from alembic import op

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("attendance_requests", sa.Column("document_key", sa.String(255), nullable=True))
    op.add_column("attendance_requests", sa.Column("document_name", sa.String(255), nullable=True))
    op.add_column("attendance_requests", sa.Column("document_type", sa.String(80), nullable=True))
    op.add_column("attendance_requests", sa.Column("document_size", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("attendance_requests", "document_size")
    op.drop_column("attendance_requests", "document_type")
    op.drop_column("attendance_requests", "document_name")
    op.drop_column("attendance_requests", "document_key")
