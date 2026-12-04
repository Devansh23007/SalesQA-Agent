"""Move existing data into independent user workspaces."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0004_single_owner_workspaces"
down_revision = "0003_transcript_revisions"
branch_labels = None
depends_on = None

OWNED = ("calls", "audits", "scorecards", "compliance_rules", "knowledge_documents", "processing_jobs")


def _columns(table: str) -> set[str]:
    return {item["name"] for item in inspect(op.get_bind()).get_columns(table)}


def _indexes(table: str) -> set[str]:
    return {item["name"] for item in inspect(op.get_bind()).get_indexes(table)}


def _foreign_keys(table: str) -> set[tuple[str, tuple[str, ...]]]:
    return {(item.get("referred_table"), tuple(item.get("constrained_columns", [])))
            for item in inspect(op.get_bind()).get_foreign_keys(table)}


def upgrade() -> None:
    bind = op.get_bind()
    user_id = bind.execute(sa.text("SELECT id FROM users ORDER BY created_at, id LIMIT 1")).scalar()
    if user_id is None:
        raise RuntimeError("Cannot assign existing workspace data: create at least one user before migrating.")

    for table in OWNED:
        if "owner_id" not in _columns(table):
            op.add_column(table, sa.Column("owner_id", sa.String(36), nullable=True))
        bind.execute(sa.text(f"UPDATE {table} SET owner_id = :owner WHERE owner_id IS NULL"), {"owner": user_id})
        needs_fk = ("users", ("owner_id",)) not in _foreign_keys(table)
        if op.get_bind().dialect.name == "sqlite":
            with op.batch_alter_table(table) as batch:
                batch.alter_column("owner_id", existing_type=sa.String(36), nullable=False)
                if needs_fk:
                    batch.create_foreign_key(f"fk_{table}_owner_id_users", "users", ["owner_id"], ["id"])
        else:
            op.alter_column(table, "owner_id", existing_type=sa.String(36), nullable=False)
            if needs_fk:
                op.create_foreign_key(f"fk_{table}_owner_id_users", table, "users", ["owner_id"], ["id"])
        if f"ix_{table}_owner_id" not in _indexes(table):
            op.create_index(f"ix_{table}_owner_id", table, ["owner_id"])

    if "label" not in _columns("calls"):
        op.add_column("calls", sa.Column("label", sa.String(120), nullable=True))

    indexes = _indexes("processing_jobs")
    if "uq_processing_job_idempotency" in indexes:
        op.drop_index("uq_processing_job_idempotency", table_name="processing_jobs")
    op.create_index("uq_processing_job_idempotency", "processing_jobs", ["owner_id", "idempotency_key"], unique=True)

    # Remove columns carrying foreign keys before dropping their referenced
    # organizational tables (PostgreSQL rejects dropping a referenced table).
    for table, column in (("calls", "representative_id"), ("users", "team_id"), ("users", "role")):
        if column in _columns(table):
            if bind.dialect.name == "sqlite":
                with op.batch_alter_table(table) as batch:
                    batch.drop_column(column)
            else:
                op.drop_column(table, column)

    tables = set(inspect(bind).get_table_names())
    # representatives depends on teams, so drop it first.
    for table in ("representatives", "teams"):
        if table in tables:
            op.drop_table(table)


def downgrade() -> None:
    bind = op.get_bind()
    # Legacy organizational records cannot be reconstructed from owner IDs;
    # recreate empty tables and nullable links for a practical schema rollback.
    if "teams" not in inspect(bind).get_table_names():
        op.create_table("teams", sa.Column("id", sa.String(36), primary_key=True), sa.Column("name", sa.String(120), nullable=False))
    if "representatives" not in inspect(bind).get_table_names():
        op.create_table("representatives", sa.Column("id", sa.String(36), primary_key=True),
                        sa.Column("name", sa.String(160), nullable=False),
                        sa.Column("team_id", sa.String(36), sa.ForeignKey("teams.id"), nullable=True))
    for table, column, type_ in (("calls", "representative_id", sa.String(36)), ("users", "team_id", sa.String(36)), ("users", "role", sa.String(30))):
        if column not in _columns(table):
            op.add_column(table, sa.Column(column, type_, nullable=True))
    if "uq_processing_job_idempotency" in _indexes("processing_jobs"):
        op.drop_index("uq_processing_job_idempotency", table_name="processing_jobs")
    op.create_index("uq_processing_job_idempotency", "processing_jobs", ["call_id", "job_type", "idempotency_key"], unique=True)
    if "label" in _columns("calls"):
        op.drop_column("calls", "label")
    for table in reversed(OWNED):
        if "ix_{}_owner_id".format(table) in _indexes(table):
            op.drop_index(f"ix_{table}_owner_id", table_name=table)
        if "owner_id" in _columns(table):
            op.drop_column(table, "owner_id")
