"""Version existing and newly created encounter drafts."""
import sqlalchemy as sa
from alembic import op

revision = "b1ea112af013"
down_revision = "b1ea112af012"
branch_labels = depends_on = None


def upgrade():
    op.add_column("encounters", sa.Column("revision", sa.Integer(), nullable=False, server_default="1"))


def downgrade():
    op.drop_column("encounters", "revision")
