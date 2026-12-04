from urllib.parse import urljoin

import httpx
from fastapi import APIRouter, Depends, HTTPException
from redis import Redis
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.core.config import settings

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/ready")
def ready(db: Session = Depends(get_db)) -> dict[str, str]:
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    return {"status": "ready", "database": "ok"}


@router.get("/health/components")
def components(db: Session = Depends(get_db)) -> dict[str, dict[str, str]]:
    result = {"api": {"status": "ok"}, "database": {"status": "ok"},
              "worker": {"status": "unavailable"}, "chroma": {"status": "unavailable"},
              "redis": {"status": "unavailable"},
              "llm": {"status": "configured" if settings.llm_api_key and settings.llm_provider != "none" else "missing"}}
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        result["database"]["status"] = "unavailable"
    try:
        Redis.from_url(settings.redis_url, socket_connect_timeout=1, socket_timeout=1).ping()
        result["redis"]["status"] = "ok"
        from app.workers.celery_app import celery_app
        workers = celery_app.control.inspect(timeout=1).ping() or {}
        result["worker"]["status"] = "ok" if workers else "unavailable"
    except Exception:
        pass
    try:
        base = settings.chroma_url.rstrip("/") + "/"
        response = httpx.get(urljoin(base, "api/v2/heartbeat"), timeout=1.5)
        response.raise_for_status()
        result["chroma"]["status"] = "ok"
    except Exception:
        pass
    return result
