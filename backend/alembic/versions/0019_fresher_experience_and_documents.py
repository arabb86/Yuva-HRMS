"""Onboarding: fresher/experienced fields, address-differs flag, and required documents list (2 Dec 2026).

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-02
"""

from typing import Sequence, Union
import uuid

import sqlalchemy as sa
from alembic import op

revision: str = "0019"
down_revision: Union[str, Sequence[str], None] = "0018"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

DOCUMENT_SPECS = [
    ("Passport-size photograph", "A recent passport-size photograph.", "photo", True, False, False),
    ("Aadhaar card", "Front and back copy of your Aadhaar card.", "id_proof", True, False, False),
    ("PAN card", "A clear copy of your PAN card.", "id_proof", True, False, False),
    ("Address proof (only if different from Aadhaar)", "Utility bill, rental agreement or passport page if your current address differs from Aadhaar.", "address_proof", False, False, True),
    ("10th marks sheet", "Class 10 / SSC marks sheet.", "education", True, False, False),
    ("12th / Diploma marks sheet", "Class 12 / Intermediate / Diploma marks sheet.", "education", True, False, False),
    ("Graduation degree and marks sheets", "Degree certificate and consolidated or semester marks sheets.", "education", True, False, False),
    ("Post-graduation degree and marks sheets", "Post-graduation degree and marks sheets, if applicable.", "education", False, False, False),
    ("Previous company offer / appointment letter", "Offer or appointment letter from your previous employer.", "experience", True, True, False),
    ("Previous company relieving and experience letter", "Relieving and experience letter from your previous employer.", "experience", True, True, False),
    ("Last 3 months' payslips", "Payslips for the last 3 months from your previous employer.", "experience", True, True, False),
    ("Bank proof (cancelled cheque or passbook)", "Cancelled cheque or first page of bank passbook showing account number and IFSC.", "other", True, False, False),
    ("UAN number", "Universal Account Number (EPFO) card or screenshot, if you have one.", "other", False, False, False),
    ("Passport", "Copy of passport, if you have one.", "id_proof", False, False, False),
]

LEGACY_NAMES = ("Address proof", "Education certificate", "Photo", "Previous employment letter")


def upgrade() -> None:
    op.add_column("employees", sa.Column("is_fresher", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column("employees", sa.Column("experience_years", sa.Integer()))
    op.add_column("employees", sa.Column("experience_months", sa.Integer()))
    op.add_column("employees", sa.Column("address_differs_from_aadhaar", sa.Boolean(), nullable=False, server_default=sa.text("false")))

    op.add_column("document_types", sa.Column("experienced_only", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column("document_types", sa.Column("mandatory_when_address_differs", sa.Boolean(), nullable=False, server_default=sa.text("false")))

    conn = op.get_bind()
    for legacy in LEGACY_NAMES:
        conn.execute(
            sa.text("UPDATE document_types SET is_active = false WHERE lower(name) = lower(:name)"),
            {"name": legacy},
        )

    for pos, (name, desc, cat, mand, exp_only, addr_diff) in enumerate(DOCUMENT_SPECS):
        existing_id = conn.execute(
            sa.text("SELECT id FROM document_types WHERE lower(name) = lower(:name)"),
            {"name": name},
        ).scalar()
        if existing_id is not None:
            conn.execute(
                sa.text(
                    "UPDATE document_types SET description = :desc, category = CAST(:cat AS document_category), "
                    "is_mandatory = :mand, experienced_only = :exp_only, mandatory_when_address_differs = :addr_diff, "
                    "is_active = true, position = :pos WHERE id = :id"
                ),
                {"id": existing_id, "desc": desc, "cat": cat, "mand": mand, "exp_only": exp_only, "addr_diff": addr_diff, "pos": pos},
            )
        else:
            conn.execute(
                sa.text(
                    "INSERT INTO document_types (id, name, description, category, is_mandatory, experienced_only, "
                    "mandatory_when_address_differs, is_active, position) "
                    "VALUES (:id, :name, :desc, CAST(:cat AS document_category), :mand, :exp_only, :addr_diff, true, :pos)"
                ),
                {"id": uuid.uuid4(), "name": name, "desc": desc, "cat": cat, "mand": mand, "exp_only": exp_only, "addr_diff": addr_diff, "pos": pos},
            )


def downgrade() -> None:
    op.drop_column("document_types", "mandatory_when_address_differs")
    op.drop_column("document_types", "experienced_only")
    op.drop_column("employees", "address_differs_from_aadhaar")
    op.drop_column("employees", "experience_months")
    op.drop_column("employees", "experience_years")
    op.drop_column("employees", "is_fresher")
