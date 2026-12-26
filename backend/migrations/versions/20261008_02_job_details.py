"""Keep job information on items and restorable quality decisions."""

import sqlalchemy as sa
from alembic import op

revision = "20261008_02"
down_revision = "20261008_01"
branch_labels = None
depends_on = None

TABLES = ("intelligence_items", "hermes_quality_decisions")


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    for table in TABLES:
        if "job_details_json" not in {c["name"] for c in inspector.get_columns(table)}:
            op.add_column(table, sa.Column("job_details_json", sa.Text(), nullable=False, server_default="{}"))


def downgrade() -> None:
    for table in reversed(TABLES):
        op.drop_column(table, "job_details_json")
