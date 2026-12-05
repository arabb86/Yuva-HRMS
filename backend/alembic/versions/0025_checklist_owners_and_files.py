"""Offboarding: 8-item checklist with owners and file attachments (task 5).

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-05
"""

import uuid
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0025"
down_revision: Union[str, Sequence[str], None] = "0024"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW_ITEMS = [
    ("Work handover (manager assigns someone to take the knowledge transfer)", None, "manager", "Handover note"),
    ("Return laptop, charger, company SIM, phone and other assets", None, "hr", None),
    ("Return ID card and access card", None, "hr", None),
    ("Remove system, email and tool access", None, "hr", None),
    ("Exit interview", None, "hr", "Exit interview form"),
    ("Manager sign-off", None, "manager", None),
    ("Accounts and finance clearance (advances, dues)", None, "hr_finance", "No-dues form"),
    ("Final settlement (salary)", None, "hr_finance", None),
]


def upgrade() -> None:
    op.add_column("exit_checklist_template", sa.Column("owner_role", sa.String(20), nullable=False, server_default="hr"))
    op.add_column("exit_checklist_template", sa.Column("file_required_label", sa.String(100)))

    op.add_column("exit_checklist_items", sa.Column("owner_role", sa.String(20), nullable=False, server_default="hr"))
    op.add_column("exit_checklist_items", sa.Column("file_required_label", sa.String(100)))
    op.add_column("exit_checklist_items", sa.Column("file_storage_key", sa.String(300)))
    op.add_column("exit_checklist_items", sa.Column("file_name", sa.String(255)))
    op.add_column("exit_checklist_items", sa.Column("file_content_type", sa.String(100)))

    conn = op.get_bind()
    existing_count = conn.execute(sa.text("SELECT count(*) FROM exit_checklist_template")).scalar() or 0
    if existing_count > 0:
        conn.execute(sa.text("UPDATE exit_checklist_template SET is_active = false"))
        max_pos = conn.execute(sa.text("SELECT COALESCE(MAX(position), 0) FROM exit_checklist_template")).scalar() or 0
        for idx, (title, desc, owner_role, file_label) in enumerate(NEW_ITEMS, start=1):
            conn.execute(
                sa.text(
                    "INSERT INTO exit_checklist_template (id, title, description, position, is_active, owner_role, file_required_label) "
                    "VALUES (:id, :title, :desc, :pos, true, :owner, :flabel)"
                ),
                {"id": str(uuid.uuid4()), "title": title, "desc": desc, "pos": max_pos + idx, "owner": owner_role, "flabel": file_label},
            )


def downgrade() -> None:
    op.drop_column("exit_checklist_items", "file_content_type")
    op.drop_column("exit_checklist_items", "file_name")
    op.drop_column("exit_checklist_items", "file_storage_key")
    op.drop_column("exit_checklist_items", "file_required_label")
    op.drop_column("exit_checklist_items", "owner_role")
    op.drop_column("exit_checklist_template", "file_required_label")
    op.drop_column("exit_checklist_template", "owner_role")
