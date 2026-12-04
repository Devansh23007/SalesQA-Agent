"""Add soft deletion and explicit compliance rule types."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0005_retention_compliance"
down_revision = "0004_single_owner_workspaces"
branch_labels = None
depends_on = None


def upgrade() -> None:
    calls = {item["name"] for item in inspect(op.get_bind()).get_columns("calls")}
    if "deleted_at" not in calls:
        op.add_column("calls", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    rules = {item["name"] for item in inspect(op.get_bind()).get_columns("compliance_rules")}
    if "rule_type" not in rules:
        op.add_column("compliance_rules", sa.Column("rule_type", sa.String(20), nullable=False, server_default="required"))


def downgrade() -> None:
    for table, column in (("compliance_rules", "rule_type"), ("calls", "deleted_at")):
        names = {item["name"] for item in inspect(op.get_bind()).get_columns(table)}
        if column in names:
            op.drop_column(table, column)
