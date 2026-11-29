"""Keep the dated correspondence for an assistance application."""
from alembic import op
import sqlalchemy as sa

revision = "b1ea112af008"
down_revision = "b1ea112af007"
branch_labels = depends_on = None


def upgrade():
    op.create_table("assistance_messages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("application_id", sa.Integer(), sa.ForeignKey("assistance_applications.id"), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("operator_id", sa.Integer(), sa.ForeignKey("user_accounts.id"), nullable=False),
        sa.Column("from_staff", sa.Boolean(), nullable=False), sa.Column("body", sa.String(500), nullable=False),
        sa.Column("due_on", sa.Date()), sa.Column("sent_on", sa.Date(), nullable=False),
        sa.Column("reference", sa.String(36), nullable=False),
        sa.UniqueConstraint("application_id", "reference", name="uq_assistance_message"),
        sa.UniqueConstraint("application_id", "sequence", name="uq_assistance_sequence"))


def downgrade():
    if op.get_bind().execute(sa.text("SELECT 1 FROM assistance_messages LIMIT 1")).first():
        raise RuntimeError("Refusing to drop assistance correspondence")
    op.drop_table("assistance_messages")
