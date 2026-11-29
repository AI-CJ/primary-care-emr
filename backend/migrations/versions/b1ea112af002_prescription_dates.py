"""Store prescribed on for medications."""
from alembic import op
import sqlalchemy as sa

revision = "b1ea112af002"
down_revision = "b1ea112af001"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("encounter_medications", sa.Column("prescribed_on_at_link", sa.Date(), nullable=True))
    op.add_column("medications", sa.Column("prescribed_on", sa.Date(), nullable=True))


def downgrade():
    if op.get_bind().execute(sa.text("SELECT 1 FROM medications WHERE prescribed_on IS NOT NULL LIMIT 1")).first():
        raise RuntimeError("Refusing to discard recorded dates")
    if op.get_bind().execute(sa.text("SELECT 1 FROM encounter_medications WHERE prescribed_on_at_link IS NOT NULL LIMIT 1")).first():
        raise RuntimeError("Refusing to discard signed prescription dates")
    op.drop_column("encounter_medications", "prescribed_on_at_link")
    op.drop_column("medications", "prescribed_on")
