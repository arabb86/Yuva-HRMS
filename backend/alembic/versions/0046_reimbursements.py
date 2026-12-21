"""Reimbursements: claims and receipts tables (Part E).

Revision ID: 0046
Revises: 0045
Create Date: 2026-12-20
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0046"
down_revision = "0045"
branch_labels = None
depends_on = None


def upgrade() -> None:
    type_enum = postgresql.ENUM(
        "mobile_internet", "business_travel", "client_meeting", "other_pre_approved",
        name="reimbursement_type", create_type=False,
    )
    status_enum = postgresql.ENUM(
        "submitted", "manager_approved", "returned", "rejected", "verified", "paid", "withdrawn",
        name="reimbursement_status", create_type=False,
    )
    payout_enum = postgresql.ENUM(
        "payroll", "separate",
        name="reimbursement_payout_mode", create_type=False,
    )
    bind = op.get_bind()
    type_enum.create(bind, checkfirst=True)
    status_enum.create(bind, checkfirst=True)
    payout_enum.create(bind, checkfirst=True)

    op.create_table(
        "reimbursement_claims",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("employee_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False),
        sa.Column("claim_type", type_enum, nullable=False),
        sa.Column("expense_date", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("business_purpose", sa.String(500), nullable=False),
        sa.Column("project_client", sa.String(200), nullable=False),
        sa.Column("pre_approved_by", sa.String(120), nullable=True),
        sa.Column("pre_approved_on", sa.Date(), nullable=True),
        sa.Column("status", status_enum, nullable=False, server_default="submitted"),
        sa.Column("manager_reviewer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("manager_reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("manager_note", sa.String(500), nullable=True),
        sa.Column("finance_reviewer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("finance_reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finance_note", sa.String(500), nullable=True),
        sa.Column("payout_mode", payout_enum, nullable=True),
        sa.Column("payroll_month", sa.Date(), nullable=True),
        sa.Column("payroll_component_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("salary_components.id", ondelete="SET NULL"), nullable=True),
        sa.Column("payroll_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("payroll_runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("paid_by_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("payment_date", sa.Date(), nullable=True),
        sa.Column("bank_reference", sa.String(100), nullable=True),
        sa.CheckConstraint("amount > 0", name="reimbursement_amount_positive"),
    )
    op.create_index("ix_reimbursement_claims_employee_id", "reimbursement_claims", ["employee_id"])
    op.create_index("ix_reimbursement_claims_status", "reimbursement_claims", ["status"])

    op.create_table(
        "reimbursement_receipts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("claim_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("reimbursement_claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column("file_key", sa.String(300), nullable=False),
        sa.Column("file_name", sa.String(200), nullable=False),
        sa.Column("file_type", sa.String(80), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
    )
    op.create_index("ix_reimbursement_receipts_claim_id", "reimbursement_receipts", ["claim_id"])


def downgrade() -> None:
    op.drop_index("ix_reimbursement_receipts_claim_id", table_name="reimbursement_receipts")
    op.drop_table("reimbursement_receipts")
    op.drop_index("ix_reimbursement_claims_status", table_name="reimbursement_claims")
    op.drop_index("ix_reimbursement_claims_employee_id", table_name="reimbursement_claims")
    op.drop_table("reimbursement_claims")
    bind = op.get_bind()
    sa.Enum(name="reimbursement_payout_mode").drop(bind, checkfirst=True)
    sa.Enum(name="reimbursement_status").drop(bind, checkfirst=True)
    sa.Enum(name="reimbursement_type").drop(bind, checkfirst=True)
