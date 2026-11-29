"""Store patient-supplied record files and their review decisions."""
from alembic import op
import sqlalchemy as sa

revision = "b1ea112af010"
down_revision = "b1ea112af009"
branch_labels = depends_on = None


def upgrade():
    op.create_table("submitted_records", sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("patients.id"), nullable=False),
        sa.Column("submitted_by", sa.Integer(), sa.ForeignKey("user_accounts.id"), nullable=False),
        sa.Column("submitted_on", sa.Date(), nullable=False), sa.Column("reference", sa.String(36), nullable=False),
        sa.Column("title", sa.String(160), nullable=False), sa.Column("organization", sa.String(160), nullable=False),
        sa.Column("service_on", sa.Date()), sa.Column("filename", sa.String(185), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False), sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False), sa.Column("status", sa.String(10), nullable=False),
        sa.Column("reviewed_by", sa.Integer(), sa.ForeignKey("user_accounts.id")),
        sa.Column("reviewed_on", sa.Date()), sa.Column("review_note", sa.String(500)),
        sa.UniqueConstraint("patient_id", "reference", name="uq_submitted_record_reference"),
        sa.CheckConstraint("status IN ('received','filed','returned')", name="ck_submitted_record_status"))
    for field in ("patient_id", "status"):
        op.create_index("ix_submitted_records_" + field, "submitted_records", [field])


def downgrade():
    if op.get_bind().execute(sa.text("SELECT 1 FROM submitted_records LIMIT 1")).first():
        raise RuntimeError("Refusing to remove submitted files")
    op.drop_table("submitted_records")
