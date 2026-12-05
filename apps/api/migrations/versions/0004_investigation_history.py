"""Preserve investigation history and committed verification responses."""
import sqlalchemy as sa
from alembic import op

revision = "0004_investigation_history"
down_revision = "0003_execution_once"
branch_labels = None
depends_on = None


def upgrade():
    schema = sa.inspect(op.get_bind())
    if not schema.has_table("investigation_revisions"):
        op.create_table(
            "investigation_revisions",
            sa.Column("id", sa.String(64), primary_key=True),
            sa.Column("incident_id", sa.String(64), sa.ForeignKey("incidents.id"), nullable=False),
            sa.Column("snapshot", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_investigation_revisions_incident_id", "investigation_revisions", ["incident_id"])
        op.create_index("ix_investigation_revisions_created_at", "investigation_revisions", ["created_at"])
    if "result" not in {column["name"] for column in schema.get_columns("verifications")}:
        op.add_column("verifications", sa.Column("result", sa.JSON(), nullable=True))


def downgrade():
    op.drop_column("verifications", "result")
    op.drop_table("investigation_revisions")
