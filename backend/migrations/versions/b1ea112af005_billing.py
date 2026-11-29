"""Create billing ledger, insurance coverage and assistance applications."""
from alembic import op
import sqlalchemy as sa

revision = "b1ea112af005"
down_revision = "b1ea112af004"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("billing_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("patients.id"), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False), sa.Column("description", sa.String(200), nullable=False),
        sa.Column("service_on", sa.Date(), nullable=False), sa.Column("posted_on", sa.Date(), nullable=False),
        sa.Column("amount_cents", sa.Integer(), nullable=False), sa.Column("reference", sa.String(80), nullable=False),
        sa.CheckConstraint("amount_cents > 0", name="ck_billing_positive"),
        sa.CheckConstraint("kind IN ('charge','insurance','adjustment','payment','assistance')", name="ck_billing_kind"),
        sa.UniqueConstraint("patient_id","reference",name="uq_billing_reference"))
    op.create_index("ix_billing_entries_patient_id","billing_entries",["patient_id"])
    op.create_table("insurance_coverage",
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("patients.id"), primary_key=True),
        sa.Column("payer", sa.String(120), nullable=False), sa.Column("member_id", sa.String(80), nullable=False),
        sa.Column("group_number", sa.String(80), nullable=False), sa.Column("subscriber", sa.String(120), nullable=False),
        sa.Column("relationship", sa.String(16), nullable=False), sa.Column("effective_on", sa.Date(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False))
    op.create_table("assistance_applications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("patients.id"), nullable=False),
        sa.Column("household_size", sa.Integer(), nullable=False), sa.Column("annual_income", sa.Integer(), nullable=False),
        sa.Column("note", sa.String(1000), nullable=False), sa.Column("submitted_on", sa.Date(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False), sa.Column("decided_on", sa.Date()),
        sa.Column("decision_note", sa.String(500)), sa.Column("award_cents", sa.Integer(), nullable=False),
        sa.Column("reviewed_by",sa.Integer(),sa.ForeignKey("user_accounts.id")))
    op.create_index("ix_assistance_applications_patient_id","assistance_applications",["patient_id"])
    op.create_index("uq_one_pending_assistance","assistance_applications",["patient_id"],unique=True,
                    postgresql_where=sa.text("status = 'pending'"), sqlite_where=sa.text("status = 'pending'"))


def downgrade():
    tables = ("assistance_applications", "insurance_coverage", "billing_entries")
    for name in tables:
        if op.get_bind().execute(sa.text(f"SELECT 1 FROM {name} LIMIT 1")).first():
            raise RuntimeError("Refusing to drop populated billing records")
    for name in tables:
        op.drop_table(name)
