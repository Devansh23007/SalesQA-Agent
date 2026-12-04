"""Wait until API database migrations are current before starting Celery."""
import logging
import os
import sys
import time
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text

from app.database.session import engine

logger = logging.getLogger("salesqa.worker_bootstrap")


def wait_for_migrations(timeout_seconds: int = 600) -> None:
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    expected = set(ScriptDirectory.from_config(config).get_heads())
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        try:
            with engine.connect() as connection:
                current = set(connection.execute(text("SELECT version_num FROM alembic_version")).scalars())
            if current == expected:
                logger.info("Database migrations are current (%s)", ", ".join(sorted(current)))
                return
        except Exception as exc:
            logger.info("Waiting for database migrations (%s)", type(exc).__name__)
        time.sleep(2)
    raise TimeoutError("Database migrations did not reach the current revision before worker startup timeout")


def main() -> None:
    service = sys.argv[1] if len(sys.argv) > 1 else "worker"
    if service not in {"worker", "beat"}:
        raise SystemExit("usage: python -m app.worker_bootstrap [worker|beat]")
    logging.basicConfig(level=logging.INFO)
    wait_for_migrations()
    celery_command = ["celery", "-A", "app.workers.celery_app.celery_app", service, "--loglevel=info"]
    os.execvp(celery_command[0], celery_command)


if __name__ == "__main__":
    main()
