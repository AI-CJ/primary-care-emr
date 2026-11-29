"""Persist attributed encounter claim events without changing historical postings."""
import sqlalchemy as sa
from alembic import op

revision = "b1ea112af006"
down_revision = "b1ea112af005"
branch_labels = depends_on = None


def upgrade():
    op.create_table("claim_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("encounter_id", sa.Integer(), sa.ForeignKey("encounters.id"), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("stage", sa.String(20), nullable=False),
        sa.Column("reference", sa.String(36), nullable=False),
        sa.Column("request", sa.JSON(), nullable=False),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("user_accounts.id"), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("encounter_id", "sequence", name="uq_claim_sequence"),
        sa.UniqueConstraint("encounter_id", "reference", name="uq_claim_request"))


def downgrade():
    if op.get_bind().execute(sa.text("SELECT 1 FROM claim_events LIMIT 1")).first():
        raise RuntimeError("Refusing to drop populated claim history")
    op.drop_table("claim_events")
