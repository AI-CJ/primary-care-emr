"""Track follow-up ownership, priority and assignment changes."""
import sqlalchemy as sa
from alembic import op

revision = "b1ea112af014"
down_revision = "b1ea112af013"
branch_labels = depends_on = None


def upgrade():
    op.add_column("follow_up_tasks", sa.Column("team", sa.String(20)))
    op.add_column("follow_up_tasks", sa.Column("priority", sa.String(20), nullable=False, server_default="routine"))
    op.create_table("follow_up_assignment_changes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("task_id", sa.Integer(), sa.ForeignKey("follow_up_tasks.id"), nullable=False),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("user_accounts.id"), nullable=False),
        sa.Column("previous_team", sa.String(20)), sa.Column("team", sa.String(20)),
        sa.Column("previous_priority", sa.String(20), nullable=False),
        sa.Column("priority", sa.String(20), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_follow_up_assignment_changes_task_id", "follow_up_assignment_changes", ["task_id"])


def downgrade():
    connection = op.get_bind()
    if connection.execute(sa.text("SELECT 1 FROM follow_up_assignment_changes LIMIT 1")).first() or connection.execute(
        sa.text("SELECT 1 FROM follow_up_tasks WHERE team IS NOT NULL OR priority <> 'routine' LIMIT 1")
    ).first():
        raise RuntimeError("Cannot remove recorded follow-up assignments")
    op.drop_table("follow_up_assignment_changes")
    op.drop_column("follow_up_tasks", "priority")
    op.drop_column("follow_up_tasks", "team")
