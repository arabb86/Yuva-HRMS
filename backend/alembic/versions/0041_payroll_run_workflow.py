"""Payroll: add verify, approve, return and pay run workflow (D2).

Revision ID: 0041
Revises: 0040
Create Date: 2026-12-20
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0041"
down_revision = "0040"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        for val in ("submitted", "verified", "approved", "paid", "returned"):
            op.execute(f"ALTER TYPE payroll_run_status ADD VALUE IF NOT EXISTS '{val}'")

    op.add_column("payroll_runs", sa.Column("submitted_by_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
    op.add_column("payroll_runs", sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("payroll_runs", sa.Column("verified_by_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
    op.add_column("payroll_runs", sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("payroll_runs", sa.Column("approved_by_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
    op.add_column("payroll_runs", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("payroll_runs", sa.Column("paid_by_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
    op.add_column("payroll_runs", sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("payroll_runs", sa.Column("transfer_date", sa.Date(), nullable=True))
    op.add_column("payroll_runs", sa.Column("bank_reference", sa.String(100), nullable=True))

    op.execute(
        "UPDATE payroll_runs SET status = 'paid', paid_by_id = finalized_by_id, paid_at = finalized_at "
        "WHERE status = 'finalized'"
    )


def downgrade() -> None:
    op.execute("UPDATE payroll_runs SET status = 'finalized' WHERE status = 'paid'")
    for col in (
        "bank_reference",
        "transfer_date",
        "paid_at",
        "paid_by_id",
        "approved_at",
        "approved_by_id",
        "verified_at",
        "verified_by_id",
        "submitted_at",
        "submitted_by_id",
    ):
        op.drop_column("payroll_runs", col)
