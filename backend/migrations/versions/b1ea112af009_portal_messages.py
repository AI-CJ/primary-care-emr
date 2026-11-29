"""Add patient conversations with role-routed recipients."""
from alembic import op
import sqlalchemy as sa

revision = "b1ea112af009"
down_revision = "b1ea112af008"
branch_labels = depends_on = None


def upgrade():
    op.create_table("portal_threads", sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("patients.id"), nullable=False),
        sa.Column("recipient", sa.String(12), nullable=False), sa.Column("subject", sa.String(120), nullable=False),
        sa.CheckConstraint("recipient IN ('office','provider','billing')", name="ck_thread_recipient"))
    op.create_index("ix_portal_threads_patient_id", "portal_threads", ["patient_id"])
    op.create_table("portal_messages", sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("thread_id", sa.Integer(), sa.ForeignKey("portal_threads.id"), nullable=False),
        sa.Column("sender_id", sa.Integer(), sa.ForeignKey("user_accounts.id"), nullable=False),
        sa.Column("reference", sa.String(36), nullable=False), sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("body", sa.String(4000), nullable=False),
        sa.UniqueConstraint("sender_id", "reference", name="uq_portal_message_reference"))
    op.create_index("ix_portal_messages_thread_id", "portal_messages", ["thread_id"])


def downgrade():
    if op.get_bind().execute(sa.text("SELECT 1 FROM portal_threads LIMIT 1")).first():
        raise RuntimeError("Refusing to drop patient conversations")
    op.drop_table("portal_messages")
    op.drop_table("portal_threads")
