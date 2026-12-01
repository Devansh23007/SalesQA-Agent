from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Audit, Call, Representative, User, UserRole


def accessible_call(db: Session, call_id: str, user: User) -> Call:
    query = select(Call).where(Call.id == call_id)
    if user.role == UserRole.sales_manager:
        if not user.team_id:
            raise HTTPException(403, "Sales manager has no assigned team")
        query = query.join(Representative, Call.representative_id == Representative.id).where(Representative.team_id == user.team_id)
    call = db.scalar(query)
    if not call:
        raise HTTPException(404, "Call not found")
    return call


def accessible_audit(db: Session, audit_id: str, user: User) -> Audit:
    audit = db.get(Audit, audit_id)
    if not audit:
        raise HTTPException(404, "Audit not found")
    accessible_call(db, audit.call_id, user)
    return audit
