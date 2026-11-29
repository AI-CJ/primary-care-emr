"""Add dated documents received from outside providers."""
from alembic import op
import sqlalchemy as sa

revision = "ac4a2d40ee13"
down_revision = "9e25c4b7d810"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "outside_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("service_on", sa.Date(), nullable=False),
        sa.Column("received_on", sa.Date(), nullable=False),
        sa.Column("organization", sa.String(160), nullable=False),
        sa.Column("author", sa.String(120), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("kind", sa.String(60), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("findings", sa.Text(), nullable=False),
        sa.Column("plan", sa.Text(), nullable=False),
        sa.CheckConstraint("received_on >= service_on", name="ck_outside_record_receipt"),
    )
    op.create_index("ix_outside_records_patient_date", "outside_records", ["patient_id", "service_on"])


def downgrade():
    if op.get_bind().execute(sa.text("SELECT 1 FROM outside_records LIMIT 1")).first():
        raise RuntimeError("Refusing to drop populated outside records")
    op.drop_table("outside_records")
