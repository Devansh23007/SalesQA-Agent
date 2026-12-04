from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Audit, Call, User


def accessible_call(db: Session, call_id: str, user: User) -> Call:
    return get_owned_or_404(db, Call, call_id, user)


def accessible_audit(db: Session, audit_id: str, user: User) -> Audit:
    return get_owned_or_404(db, Audit, audit_id, user)


def get_owned_or_404(db: Session, model, record_id: str, user: User):
    record = db.scalar(select(model).where(model.id == record_id, model.owner_id == user.id))
    if record is None or getattr(record, "deleted_at", None) is not None:
        raise HTTPException(404, f"{model.__name__} not found")
    return record
