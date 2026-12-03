"""Track clinician responses and deduplicate patient medication renewal requests."""
import sqlalchemy as sa
from alembic import op

revision = "b1ea112af016"
down_revision = "b1ea112af015"
branch_labels = depends_on = None


def upgrade():
    op.create_table("medication_renewals",
        sa.Column("thread_id", sa.Integer(), sa.ForeignKey("portal_threads.id"), primary_key=True),
        sa.Column("medication_id", sa.Integer(), sa.ForeignKey("medications.id"), nullable=False),
        sa.Column("medication_label", sa.String(320), nullable=False),
        sa.Column("review_message_id", sa.Integer(), sa.ForeignKey("portal_messages.id")))
    op.create_index("uq_medication_renewal_pending", "medication_renewals", ["medication_id"], unique=True,
                    postgresql_where=sa.text("review_message_id IS NULL"), sqlite_where=sa.text("review_message_id IS NULL"))
    op.create_table("medication_renewal_attempts",
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("user_accounts.id"), primary_key=True),
        sa.Column("reference", sa.String(36), primary_key=True),
        sa.Column("thread_id", sa.Integer(), sa.ForeignKey("medication_renewals.thread_id"), nullable=False))


def downgrade():
    op.drop_table("medication_renewal_attempts")
    op.drop_table("medication_renewals")
