"""Record financial documents and the sharing date of outside records."""
from alembic import op
import sqlalchemy as sa

revision = "b1ea112af004"
down_revision = "b1ea112af003"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("outside_records", sa.Column("shared_on", sa.Date()))
    op.create_table("financial_documents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("issued_on", sa.Date(), nullable=False), sa.Column("title", sa.String(160), nullable=False),
        sa.Column("body", sa.Text(), nullable=False), sa.Column("shared_on", sa.Date()))
    op.create_index("ix_financial_documents_patient_id", "financial_documents", ["patient_id"])


def downgrade():
    if op.get_bind().execute(sa.text("SELECT 1 FROM financial_documents LIMIT 1")).first():
        raise RuntimeError("Refusing to drop financial documents")
    if op.get_bind().execute(sa.text("SELECT 1 FROM outside_records WHERE shared_on IS NOT NULL LIMIT 1")).first():
        raise RuntimeError("Refusing to discard sharing history")
    op.drop_table("financial_documents")
    op.drop_column("outside_records", "shared_on")
