"""Track transcript corrections and the transcript version used by audits."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0003_transcript_revisions"
down_revision = "0002_audit_jobs"
branch_labels = None
depends_on = None


def _columns(table: str) -> set[str]:
    return {column["name"] for column in inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    if "transcript_revision" not in _columns("calls"):
        op.add_column("calls", sa.Column("transcript_revision", sa.Integer(), nullable=False, server_default="1"))
    if "transcript_revision" not in _columns("audits"):
        op.add_column("audits", sa.Column("transcript_revision", sa.Integer(), nullable=False, server_default="1"))
    if "transcript_revisions" not in inspect(op.get_bind()).get_table_names():
        op.create_table(
            "transcript_revisions",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("call_id", sa.String(36), sa.ForeignKey("calls.id"), nullable=False),
            sa.Column("revision", sa.Integer(), nullable=False),
            sa.Column("transcript_json", sa.Text(), nullable=False),
            sa.Column("changed_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("note", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_transcript_revisions_call_id", "transcript_revisions", ["call_id"])


def downgrade() -> None:
    tables = set(inspect(op.get_bind()).get_table_names())
    if "transcript_revisions" in tables:
        op.drop_index("ix_transcript_revisions_call_id", table_name="transcript_revisions")
        op.drop_table("transcript_revisions")
    if "transcript_revision" in _columns("audits"):
        op.drop_column("audits", "transcript_revision")
    if "transcript_revision" in _columns("calls"):
        op.drop_column("calls", "transcript_revision")
