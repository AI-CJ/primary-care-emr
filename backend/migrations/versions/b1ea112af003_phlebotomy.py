"""Record in-office lab visits and specimen collections."""
from alembic import op
import sqlalchemy as sa

revision = "b1ea112af003"
down_revision = "b1ea112af002"
branch_labels = None
depends_on = None

def role_constraint(roles):
    op.drop_constraint("ck_user_accounts_role_scope", "user_accounts", type_="check")
    op.create_check_constraint("ck_user_accounts_role_scope", "user_accounts",
        f"(account_type = 'staff' AND staff_role IS NOT NULL AND staff_role IN ({roles}) AND patient_id IS NULL) "
        "OR (account_type = 'patient' AND staff_role IS NULL AND patient_id IS NOT NULL)")

def upgrade():
    role_constraint("'admin','clinician','front_desk','phlebotomist'")
    op.create_table("lab_visits",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("checked_in_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("checked_out_at", sa.DateTime(timezone=True)),
        sa.Column("checked_in_by", sa.Integer(), sa.ForeignKey("user_accounts.id"), nullable=False),
        sa.Column("checked_out_by", sa.Integer(), sa.ForeignKey("user_accounts.id")))
    op.create_index("uq_open_lab_visit", "lab_visits", ["patient_id"], unique=True,
                    postgresql_where=sa.text("checked_out_at IS NULL"))
    op.add_column("lab_orders", sa.Column("lab_visit_id", sa.Integer(), sa.ForeignKey("lab_visits.id")))
    op.create_index("ix_lab_orders_lab_visit_id", "lab_orders", ["lab_visit_id"])
    op.add_column("lab_orders", sa.Column("specimen_collected_on", sa.Date()))
    op.add_column("lab_orders", sa.Column("collected_by", sa.Integer(), sa.ForeignKey("user_accounts.id")))

def downgrade():
    if op.get_bind().execute(sa.text("SELECT 1 FROM lab_visits LIMIT 1")).first():
        raise RuntimeError("Refusing to discard lab visits")
    role_constraint("'admin','clinician','front_desk'")
    op.drop_column("lab_orders", "collected_by")
    op.drop_column("lab_orders", "specimen_collected_on")
    op.drop_index("ix_lab_orders_lab_visit_id", table_name="lab_orders")
    op.drop_column("lab_orders", "lab_visit_id")
    op.drop_table("lab_visits")
