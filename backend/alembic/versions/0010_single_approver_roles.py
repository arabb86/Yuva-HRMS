"""Three roles and HR-only approvals (11 Nov 2026): no reporting manager, no manager-owned exit tasks.

Revision ID: 0010
Revises: 0009
Create Date: 2026-11-11

The Manager role itself is removed by the seed (sync_roles), which keeps everyone's other roles.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0010'
down_revision: Union[str, Sequence[str], None] = '0009'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_index(op.f('ix_employees_manager_id'), table_name='employees')
    op.drop_constraint(op.f('fk_employees_manager_id_employees'), 'employees', type_='foreignkey')
    op.drop_column('employees', 'manager_id')  # also drops the "not own manager" check
    op.drop_column('exit_checklist_items', 'owner')
    op.drop_column('exit_checklist_template', 'owner')
    sa.Enum(name='checklist_owner').drop(op.get_bind(), checkfirst=True)
    op.drop_column('leave_requests', 'decided_by_hr')
    op.drop_column('timesheets', 'decided_by_hr')


def downgrade() -> None:
    owner = postgresql.ENUM('hr', 'manager', name='checklist_owner')
    owner.create(op.get_bind(), checkfirst=True)
    op.add_column('timesheets', sa.Column('decided_by_hr', sa.BOOLEAN(), nullable=False, server_default=sa.false()))
    op.add_column('leave_requests', sa.Column('decided_by_hr', sa.BOOLEAN(), nullable=False, server_default=sa.false()))
    op.add_column('exit_checklist_template', sa.Column('owner', postgresql.ENUM(name='checklist_owner', create_type=False),
                                                       nullable=False, server_default='hr'))
    op.add_column('exit_checklist_items', sa.Column('owner', postgresql.ENUM(name='checklist_owner', create_type=False),
                                                    nullable=False, server_default='hr'))
    op.add_column('employees', sa.Column('manager_id', sa.UUID(), nullable=True))
    op.create_foreign_key(op.f('fk_employees_manager_id_employees'), 'employees', 'employees', ['manager_id'], ['id'], ondelete='RESTRICT')
    op.create_index(op.f('ix_employees_manager_id'), 'employees', ['manager_id'], unique=False)
    op.create_check_constraint('not_own_manager', 'employees', 'manager_id IS NULL OR manager_id <> id')
