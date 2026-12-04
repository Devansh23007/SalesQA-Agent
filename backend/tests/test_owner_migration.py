import importlib.util
from pathlib import Path

import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations


def test_single_owner_migration_backfills_existing_rows_and_removes_org_fields():
    engine = sa.create_engine("sqlite://")
    with engine.begin() as connection:
        connection.exec_driver_sql("CREATE TABLE users (id VARCHAR(36) PRIMARY KEY, created_at DATETIME, role VARCHAR(30), team_id VARCHAR(36))")
        connection.exec_driver_sql("CREATE TABLE teams (id VARCHAR(36) PRIMARY KEY, name VARCHAR(120))")
        connection.exec_driver_sql("CREATE TABLE representatives (id VARCHAR(36) PRIMARY KEY, team_id VARCHAR(36), name VARCHAR(160))")
        connection.exec_driver_sql("INSERT INTO users VALUES ('first', '2020-01-01', 'admin', NULL)")
        connection.exec_driver_sql("INSERT INTO users VALUES ('second', '2021-01-01', 'qa', NULL)")
        connection.exec_driver_sql("CREATE TABLE calls (id VARCHAR(36) PRIMARY KEY, representative_id VARCHAR(36))")
        connection.exec_driver_sql("CREATE TABLE audits (id VARCHAR(36) PRIMARY KEY)")
        connection.exec_driver_sql("CREATE TABLE scorecards (id VARCHAR(36) PRIMARY KEY)")
        connection.exec_driver_sql("CREATE TABLE compliance_rules (id VARCHAR(36) PRIMARY KEY)")
        connection.exec_driver_sql("CREATE TABLE knowledge_documents (id VARCHAR(36) PRIMARY KEY)")
        connection.exec_driver_sql("CREATE TABLE processing_jobs (id VARCHAR(36) PRIMARY KEY, call_id VARCHAR(36), job_type VARCHAR(24), idempotency_key VARCHAR(128))")
        for table in ("calls", "audits", "scorecards", "compliance_rules", "knowledge_documents", "processing_jobs"):
            connection.exec_driver_sql(f"INSERT INTO {table} (id) VALUES ('{table}-row')")
        connection.exec_driver_sql("CREATE UNIQUE INDEX uq_processing_job_idempotency ON processing_jobs (call_id, job_type, idempotency_key)")
        migration_path = Path(__file__).parents[1] / "migrations" / "versions" / "0004_single_owner_workspaces.py"
        spec = importlib.util.spec_from_file_location("single_owner_migration", migration_path)
        migration = importlib.util.module_from_spec(spec)
        assert spec and spec.loader
        spec.loader.exec_module(migration)
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()
        inspector = sa.inspect(connection)
        for table in ("calls", "audits", "scorecards", "compliance_rules", "knowledge_documents", "processing_jobs"):
            assert connection.execute(sa.text(f"SELECT owner_id FROM {table}")).scalar_one() == "first"
            owner = next(col for col in inspector.get_columns(table) if col["name"] == "owner_id")
            assert owner["nullable"] is False
        assert "teams" not in inspector.get_table_names()
        assert "representatives" not in inspector.get_table_names()
        assert "role" not in {c["name"] for c in inspector.get_columns("users")}
        assert "team_id" not in {c["name"] for c in inspector.get_columns("users")}
        assert "representative_id" not in {c["name"] for c in inspector.get_columns("calls")}
        assert {c["name"] for c in inspector.get_columns("calls")} >= {"owner_id", "label"}
    engine.dispose()
