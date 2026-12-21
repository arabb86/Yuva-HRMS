"""Training: quiz steps, pass mark, attempts and assignment events (F2).

Revision ID: 0048
Revises: 0047
Create Date: 2026-12-20
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0048"
down_revision = "0047"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("training_programs", sa.Column("pass_mark_percent", sa.Integer(), nullable=False, server_default="80"))
    op.add_column("training_programs", sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"))
    op.add_column("training_steps", sa.Column("quiz_questions", postgresql.JSONB(), nullable=True))
    op.add_column("training_assignments", sa.Column("extra_attempts", sa.Integer(), nullable=False, server_default="0"))

    op.create_table(
        "training_quiz_attempts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("assignment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("training_assignments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("step_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("training_steps.id", ondelete="CASCADE"), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("score_percent", sa.Integer(), nullable=False),
        sa.Column("passed", sa.Boolean(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_training_quiz_attempts_assignment_id", "training_quiz_attempts", ["assignment_id"])

    op.create_table(
        "training_assignment_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("assignment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("training_assignments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("note", sa.String(500), nullable=True),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_training_assignment_events_assignment_id", "training_assignment_events", ["assignment_id"])


def downgrade() -> None:
    op.drop_index("ix_training_assignment_events_assignment_id", table_name="training_assignment_events")
    op.drop_table("training_assignment_events")
    op.drop_index("ix_training_quiz_attempts_assignment_id", table_name="training_quiz_attempts")
    op.drop_table("training_quiz_attempts")
    op.drop_column("training_assignments", "extra_attempts")
    op.drop_column("training_steps", "quiz_questions")
    op.drop_column("training_programs", "max_attempts")
    op.drop_column("training_programs", "pass_mark_percent")
