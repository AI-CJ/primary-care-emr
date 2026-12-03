"""Identify retried submissions within a signed encounter."""
from alembic import op
import sqlalchemy as sa

revision = "b1ea112af011"
down_revision = "b1ea112af010"
branch_labels = depends_on = None


def upgrade():
    op.add_column("encounter_addenda", sa.Column("reference", sa.String(36)))
    op.create_unique_constraint(
        "uq_encounter_addendum_reference", "encounter_addenda", ["encounter_id", "reference"]
    )


def downgrade():
    op.drop_constraint("uq_encounter_addendum_reference", "encounter_addenda", type_="unique")
    op.drop_column("encounter_addenda", "reference")
