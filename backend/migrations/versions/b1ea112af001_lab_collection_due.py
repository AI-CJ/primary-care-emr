"""Store due on for lab orders."""
from alembic import op
import sqlalchemy as sa

revision = "b1ea112af001"
down_revision = "ac4a2d40ee13"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("lab_orders", sa.Column("due_on", sa.Date(), nullable=True))


def downgrade():
    if op.get_bind().execute(sa.text("SELECT 1 FROM lab_orders WHERE due_on IS NOT NULL LIMIT 1")).first():
        raise RuntimeError("Refusing to discard recorded dates")
    op.drop_column("lab_orders", "due_on")
