"""Link postings, retain reversal history and store monthly installment terms."""
import sqlalchemy as sa
from alembic import op

revision = "b1ea112af007"
down_revision = "b1ea112af006"
branch_labels = depends_on = None


def upgrade():
    op.add_column("billing_entries", sa.Column("target_charge_id", sa.Integer(), sa.ForeignKey("billing_entries.id")))
    op.add_column("billing_entries", sa.Column("reversal_of", sa.Integer(), sa.ForeignKey("billing_entries.id")))
    op.add_column("billing_entries", sa.Column("posted_by", sa.Integer(), sa.ForeignKey("user_accounts.id")))
    op.create_unique_constraint("uq_billing_reversal", "billing_entries", ["reversal_of"])
    op.create_table("installment_plans",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("charge_id", sa.Integer(), sa.ForeignKey("billing_entries.id"), nullable=False, unique=True),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("patients.id"), nullable=False),
        sa.Column("first_due", sa.Date(), nullable=False), sa.Column("months", sa.Integer(), nullable=False),
        sa.Column("principal_cents", sa.Integer(), nullable=False), sa.Column("reference", sa.String(36), nullable=False),
        sa.Column("operator_id", sa.Integer(), sa.ForeignKey("user_accounts.id"), nullable=False))
    op.create_index("ix_installment_plans_patient_id", "installment_plans", ["patient_id"])


def downgrade():
    for query in ("SELECT 1 FROM installment_plans LIMIT 1", "SELECT 1 FROM billing_entries WHERE "
                  "target_charge_id IS NOT NULL OR reversal_of IS NOT NULL OR posted_by IS NOT NULL LIMIT 1"):
        if op.get_bind().execute(sa.text(query)).first():
            raise RuntimeError("Refusing to remove populated billing history")
    op.drop_table("installment_plans")
    for field in ("target_charge_id", "reversal_of", "posted_by"):
        op.drop_column("billing_entries", field)
