"""One committed execution per simulation. Existing duplicates require operator review."""
from alembic import op
from sqlalchemy import inspect

revision = "0003_execution_once"
down_revision = "0002_tenant_isolation"
branch_labels = None
depends_on = None


def upgrade():
    if "uq_execution_simulation" not in {i["name"] for i in inspect(op.get_bind()).get_indexes("executions")}:
        op.create_index("uq_execution_simulation", "executions", ["simulation_id"], unique=True)


def downgrade():
    op.drop_index("uq_execution_simulation", table_name="executions")
