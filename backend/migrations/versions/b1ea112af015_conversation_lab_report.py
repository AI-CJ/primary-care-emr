"""Link a conversation to the specific shared report that prompted it."""
import sqlalchemy as sa
from alembic import op

revision = "b1ea112af015"
down_revision = "b1ea112af014"
branch_labels = depends_on = None


def upgrade():
    op.add_column("portal_threads", sa.Column(
        "lab_order_id", sa.Integer(), sa.ForeignKey("lab_orders.id", ondelete="RESTRICT"),
    ))


def downgrade():
    op.drop_column("portal_threads", "lab_order_id")
