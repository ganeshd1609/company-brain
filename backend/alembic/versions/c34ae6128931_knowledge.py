"""Record ingestion runs and identify published document revisions."""

import sqlalchemy as sa
from alembic import op

revision = "c34ae6128931"
down_revision = "b72c983a0124"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "ingestion_runs",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("started_at", sa.DateTime, nullable=False),
        sa.Column("finished_at", sa.DateTime),
        sa.Column("processed", sa.Integer, nullable=False),
        sa.Column("failures", sa.JSON, nullable=False),
        if_not_exists=True,
    )
    op.add_column("documents", sa.Column("source_key", sa.Text), if_not_exists=True)
    op.add_column("documents", sa.Column("published", sa.Boolean, nullable=False, server_default="false"), if_not_exists=True)
    op.add_column("documents", sa.Column("revision", sa.Integer, nullable=False, server_default="1"), if_not_exists=True)


def downgrade():
    for field in ("revision", "published", "source_key"):
        op.drop_column("documents", field)
    op.drop_table("ingestion_runs")
