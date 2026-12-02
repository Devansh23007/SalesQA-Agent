"""Persist audit job attempts, idempotency, and audit job linkage."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

from app.database.base import Base
from app import models  # noqa: F401

revision = "0002_audit_jobs"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def _columns(table: str) -> set[str]:
    return {column["name"] for column in inspect(op.get_bind()).get_columns(table)}


def _indexes(table: str) -> set[str]:
    return {index["name"] for index in inspect(op.get_bind()).get_indexes(table)}


def upgrade() -> None:
    processing_columns = _columns("processing_jobs")
    additions = [
        sa.Column("idempotency_key", sa.String(128), nullable=True),
        sa.Column("request_fingerprint", sa.String(64), nullable=True),
        sa.Column("scorecard_id", sa.String(36), nullable=True),
        sa.Column("scorecard_version", sa.Integer(), nullable=True),
        sa.Column("requested_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("retryable", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("celery_task_id", sa.String(100), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    ]
    for column in additions:
        if column.name not in processing_columns:
            op.add_column("processing_jobs", column)

    indexes = _indexes("processing_jobs")
    if "uq_processing_job_idempotency" not in indexes:
        op.create_index("uq_processing_job_idempotency", "processing_jobs",
                        ["call_id", "job_type", "idempotency_key"], unique=True)

    if "processing_job_id" not in _columns("audits"):
        op.add_column("audits", sa.Column("processing_job_id", sa.String(36),
                                           sa.ForeignKey("processing_jobs.id"), nullable=True))
    audit_indexes = _indexes("audits")
    if "uq_audit_processing_job" not in audit_indexes:
        op.create_index("uq_audit_processing_job", "audits", ["processing_job_id"], unique=True)


def downgrade() -> None:
    audit_indexes = _indexes("audits")
    if "uq_audit_processing_job" in audit_indexes:
        op.drop_index("uq_audit_processing_job", table_name="audits")
    if "processing_job_id" in _columns("audits"):
        op.drop_column("audits", "processing_job_id")

    indexes = _indexes("processing_jobs")
    if "uq_processing_job_idempotency" in indexes:
        op.drop_index("uq_processing_job_idempotency", table_name="processing_jobs")
    for name in ("updated_at", "finished_at", "started_at", "celery_task_id", "retryable",
                 "attempt_count", "requested_by", "scorecard_version", "scorecard_id",
                 "request_fingerprint", "idempotency_key"):
        if name in _columns("processing_jobs"):
            op.drop_column("processing_jobs", name)
