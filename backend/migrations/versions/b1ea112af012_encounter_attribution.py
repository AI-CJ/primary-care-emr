"""Preserve the authenticated identity at encounter signing and addendum creation."""
import sqlalchemy as sa
from alembic import op

revision = "b1ea112af012"
down_revision = "b1ea112af011"
branch_labels = depends_on = None

fields = (("encounters", "signer"), ("encounter_addenda", "author"))


def upgrade():
    for table, role in fields:
        op.add_column(table, sa.Column(f"{role}_account_id", sa.Integer(), sa.ForeignKey("user_accounts.id")))
        op.add_column(table, sa.Column(f"{role}_name", sa.String(80)))


def downgrade():
    for table, role in fields:
        if op.get_bind().execute(sa.text(
            f"SELECT 1 FROM {table} WHERE {role}_account_id IS NOT NULL LIMIT 1"
        )).first():
            raise RuntimeError("Cannot remove recorded clinical attribution")
        op.drop_column(table, f"{role}_account_id")
        op.drop_column(table, f"{role}_name")
